"""Full Receipt Line-Item Distillation using Qwen/Qwen3-VL-8B-Instruct on Kaggle GPU.

Supports both datasets with crash-safe per-image JSONL append + resume:
1. MC-OCR dev (~811 images, with ground-truth total from split.jsonl; 313 test images untouched)
2. UIT-MLReceipts train (1,000 images: 250 labeled + 750 unlabeled)

Set DATASET_TARGET to "mcocr_dev", "uit_train", or "both" (default "both").
Outputs in /kaggle/working/distill_qwen3/:
- qwen3_mcocr_dev.jsonl
- qwen3_uit_train.jsonl
- qwen3_summary.json
"""

import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

WORK_DIR = Path("/kaggle/working")
INPUT_ROOT = Path("/kaggle/input")
OUT_DIR = WORK_DIR / "distill_qwen3"
OUT_DIR.mkdir(parents=True, exist_ok=True)

MODEL_ID = "Qwen/Qwen3-VL-4B-Instruct"
DATASET_TARGET = os.environ.get("DATASET_TARGET", "both")  # "mcocr_dev", "uit_train", or "both"
MAX_IMAGES_PER_SET = int(os.environ.get("MAX_IMAGES_PER_SET", "0"))  # 0 = all
EVEN_ONLY = os.environ.get("EVEN_ONLY", "1") == "1"  # 1 = run only i % 2 == 0 (missing half from v2)

VALID_CATEGORIES = {
    "food_drink",
    "groceries",
    "transport",
    "utilities",
    "shopping",
    "health",
    "education",
    "other",
}

PROMPT = """Bạn là hệ thống trích xuất hóa đơn Việt Nam chính xác tuyệt đối.
Hãy đọc kỹ ảnh hóa đơn (kể cả nếu ảnh bị xoay ngang/ngược) và trả về DUY NHẤT một đối tượng JSON hợp lệ (không giải thích, không markdown thừa) theo đúng schema:
{
  "seller": "tên cửa hàng có dấu tiếng Việt",
  "date": "YYYY-MM-DD hoặc null",
  "lines": [
    {
      "name": "tên mặt hàng/dịch vụ tiếng Việt có dấu",
      "qty": 1,
      "unit_price": 0,
      "amount": 0,
      "category": "một trong: food_drink, groceries, transport, utilities, shopping, health, education, other"
    }
  ],
  "subtotal": 0,
  "discount": 0,
  "tax": 0,
  "total": 0
}
Quy tắc bắt buộc:
- Mọi số tiền là số nguyên VND (ví dụ 32.500 -> 32500, 16,200.00 -> 16200).
- Chỉ liệt kê các dòng hàng hóa/dịch vụ thực tế trong hóa đơn, KHÔNG đưa dòng Tổng cộng / Tiền khách đưa / Tiền thừa vào mảng lines.
- Giữ đúng dấu tiếng Việt và tên mặt hàng như in trên hóa đơn."""


def run(cmd: list[str]) -> None:
    print(f"[RUN] {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, check=True)


def install_deps() -> None:
    run([
        sys.executable, "-m", "pip", "install", "-q", "--upgrade",
        "transformers>=4.57.0", "accelerate", "bitsandbytes", "qwen-vl-utils", "pillow",
    ])


def find_first(pattern: str) -> Path:
    matches = sorted(INPUT_ROOT.rglob(pattern))
    if not matches:
        raise FileNotFoundError(f"Cannot find {pattern} under {INPUT_ROOT}")
    return matches[0]


def find_mcocr_original_dir() -> Path:
    sample_id = "mcocr_public_145013ddcph.jpg"
    for p in sorted(INPUT_ROOT.rglob(sample_id)):
        if "train_images" in str(p.parent) or "mcocr_train_data" in str(p.parent):
            return p.parent
    raise FileNotFoundError("Original MC-OCR train_images directory not found")


def parse_vnd_from_text(text: str) -> list[int]:
    cleaned = re.sub(r"\b\d{1,2}[/:.-]\d{1,2}[/:.-]\d{2,4}\b", " ", text)
    cleaned = re.sub(r"(vnđ|vnd|đ)", " ", cleaned, flags=re.IGNORECASE)
    vals = []
    for m in re.findall(r"(?<![0-9])(\d{1,3}(?:[., ]\d{3})+(?:[.,]00)?|\d{4,9}(?:[.,]00)?)(?![0-9])", cleaned):
        s = re.sub(r"[.,]00$", "", m.strip())
        digits = re.sub(r"[^0-9]", "", s)
        if digits and not digits.startswith("0"):
            v = int(digits)
            if 1000 <= v <= 500_000_000 and v not in (2019, 2020, 2021, 2022, 2023):
                vals.append(v)
    return vals


def extract_json_object(raw_text: str) -> dict | None:
    text = raw_text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except Exception:
        return None


def to_int(val, default: int = 0) -> int:
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return int(round(val))
    s = re.sub(r"[.,]00$", "", str(val).strip())
    digits = re.sub(r"[^0-9\-]", "", s)
    try:
        return int(digits)
    except Exception:
        return default


def verify_receipt(parsed: dict, gt_total: int | None) -> dict:
    raw_lines = parsed.get("lines")
    clean_lines = []
    sum_amount = 0
    if isinstance(raw_lines, list):
        for item in raw_lines:
            if not isinstance(item, dict):
                continue
            name = unicodedata.normalize("NFC", str(item.get("name", "")).strip())
            amount = to_int(item.get("amount"), 0)
            qty_raw = item.get("qty", 1)
            qty = float(qty_raw) if isinstance(qty_raw, (int, float)) else 1.0
            unit_price = to_int(item.get("unit_price"), amount)
            cat = str(item.get("category", "other")).strip().lower()
            if cat not in VALID_CATEGORIES:
                cat = "other"
            if not name or amount <= 0:
                continue
            sum_amount += amount
            clean_lines.append({
                "name": name,
                "qty": qty,
                "unit_price": unit_price,
                "amount": amount,
                "category": cat,
            })

    pred_total = to_int(parsed.get("total"), 0)
    discount = abs(to_int(parsed.get("discount"), 0))
    tax = abs(to_int(parsed.get("tax"), 0))

    def matches_target(target: int) -> bool:
        if target <= 0 or not clean_lines:
            return False
        tol = max(500, int(0.005 * target))
        return (
            abs(sum_amount - target) <= tol
            or abs((sum_amount - discount + tax) - target) <= tol
            or abs((sum_amount - discount) - target) <= tol
            or abs((sum_amount + tax) - target) <= tol
        )

    self_consistent = matches_target(pred_total)
    gt_total_ok = gt_total is not None and abs(pred_total - gt_total) <= 100
    gt_sum_ok = gt_total is not None and matches_target(gt_total)

    # Verified if: (with GT) sum of lines matches GT; (without GT) internal arithmetic is self-consistent
    verified = gt_sum_ok if gt_total is not None else self_consistent

    return {
        "seller": unicodedata.normalize("NFC", str(parsed.get("seller") or "").strip()) or None,
        "date": parsed.get("date"),
        "gt_total": gt_total,
        "pred_total": pred_total,
        "sum_lines": sum_amount,
        "discount": discount,
        "tax": tax,
        "lines": clean_lines,
        "self_consistent": self_consistent,
        "gt_total_matches": gt_total_ok,
        "gt_lines_sum_matches": gt_sum_ok,
        "verified": verified,
    }


def load_qwen3_vl():
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig

    rank = os.environ.get("WORKER_RANK", "0")
    world_size = os.environ.get("WORLD_SIZE", "1")
    n_gpus = torch.cuda.device_count()
    total_vram_gb = sum(torch.cuda.get_device_properties(i).total_memory for i in range(n_gpus)) / (1024 ** 3)
    print(f"[GPU{rank}] {n_gpus} GPU(s) visible, total VRAM = {total_vram_gb:.1f} GB", flush=True)

    dev_map = {"": 0} if world_size != "1" else "auto"
    processor = AutoProcessor.from_pretrained(MODEL_ID)
    if total_vram_gb >= 14.0:
        model = AutoModelForImageTextToText.from_pretrained(
            MODEL_ID, torch_dtype=torch.float16, device_map=dev_map
        )
    else:
        bnb_cfg = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16,
        )
        model = AutoModelForImageTextToText.from_pretrained(
            MODEL_ID, quantization_config=bnb_cfg, device_map=dev_map
        )
    model.eval()
    return model, processor


def load_done_ids(jsonl_path: Path) -> set[str]:
    done = set()
    if jsonl_path.is_file():
        for line in jsonl_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                done.add(json.loads(line)["image_id"])
            except Exception:
                pass
    return done


def run_dataset(
    name: str,
    items: list[tuple[str, Path, int | None]],
    out_jsonl: Path,
    model,
    processor,
    rank: int = 0,
    world_size: int = 1,
) -> dict:
    import torch
    from PIL import Image, ImageOps

    if EVEN_ONLY:
        items = [it for i, it in enumerate(items) if i % 2 == 0]
    write_jsonl = out_jsonl if world_size == 1 else out_jsonl.with_name(f"{out_jsonl.stem}.part{rank}.jsonl")
    done_ids = load_done_ids(out_jsonl) | load_done_ids(write_jsonl)
    shard_items = [it for i, it in enumerate(items) if i % world_size == rank]
    remaining = [it for it in shard_items if it[0] not in done_ids]
    if MAX_IMAGES_PER_SET > 0:
        remaining = remaining[:MAX_IMAGES_PER_SET]
    print(
        f"[GPU{rank}][{name}] Shard={len(shard_items)}/{len(items)}, already_done={len(done_ids)}, to_run={len(remaining)}",
        flush=True,
    )

    times_s = []
    verified_cnt = 0
    with write_jsonl.open("a", encoding="utf-8") as fh:
        for idx, (img_id, img_path, gt_total) in enumerate(remaining, 1):
            if not img_path.is_file():
                continue
            image = ImageOps.exif_transpose(Image.open(img_path)).convert("RGB")
            image.thumbnail((1024, 1024))

            messages = [{"role": "user", "content": [{"type": "image", "image": image}, {"type": "text", "text": PROMPT}]}]
            text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            inputs = processor(text=[text], images=[image], padding=True, return_tensors="pt").to(model.device)

            t0 = time.perf_counter()
            with torch.no_grad():
                gen_ids = model.generate(**inputs, max_new_tokens=1024, do_sample=False)
            dt = time.perf_counter() - t0
            times_s.append(dt)

            trimmed = gen_ids[:, inputs.input_ids.shape[1]:]
            raw_out = processor.batch_decode(trimmed, skip_special_tokens=True)[0]
            parsed = extract_json_object(raw_out)

            if parsed is None:
                rec = {
                    "dataset": name,
                    "teacher": MODEL_ID,
                    "image_id": img_id,
                    "gt_total": gt_total,
                    "json_valid": False,
                    "verified": False,
                    "raw": raw_out[:400],
                    "latency_s": round(dt, 2),
                }
            else:
                v = verify_receipt(parsed, gt_total)
                if v["verified"]:
                    verified_cnt += 1
                rec = {
                    "dataset": name,
                    "teacher": MODEL_ID,
                    "image_id": img_id,
                    "json_valid": True,
                    **v,
                    "latency_s": round(dt, 2),
                }

            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()

            if idx == 1 or idx % 20 == 0 or idx == len(remaining):
                print(
                    f"  [GPU{rank}][{name} {idx}/{len(remaining)}] verified={verified_cnt} avg_s={sum(times_s)/len(times_s):.1f}s",
                    flush=True,
                )

    return summarize_jsonl(write_jsonl)


def summarize_jsonl(jsonl_path: Path) -> dict:
    if not jsonl_path.is_file():
        return {
            "total_processed": 0,
            "json_valid": 0,
            "verified_receipts": 0,
            "verified_pct": 0.0,
            "verified_line_items": 0,
            "avg_latency_s": 0.0,
        }
    all_recs = [json.loads(l) for l in jsonl_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    v_recs = [r for r in all_recs if r.get("verified")]
    return {
        "total_processed": len(all_recs),
        "json_valid": sum(1 for r in all_recs if r.get("json_valid")),
        "verified_receipts": len(v_recs),
        "verified_pct": round(len(v_recs) / max(len(all_recs), 1) * 100, 2),
        "verified_line_items": sum(len(r.get("lines", [])) for r in v_recs),
        "avg_latency_s": round(sum(r.get("latency_s", 0) for r in all_recs) / max(len(all_recs), 1), 2),
    }


def merge_shards(out_jsonl: Path, world_size: int) -> dict:
    seen = {}
    for src in [out_jsonl] + [out_jsonl.with_name(f"{out_jsonl.stem}.part{r}.jsonl") for r in range(world_size)]:
        if not src.is_file():
            continue
        for line in src.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                seen[rec["image_id"]] = rec
            except Exception:
                pass
    with out_jsonl.open("w", encoding="utf-8") as fh:
        for rec in seen.values():
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return summarize_jsonl(out_jsonl)


def collect_mcocr_dev() -> list[tuple[str, Path, int | None]]:
    split_file = find_first("split.jsonl")
    mc_dir = find_mcocr_original_dir()
    rows = [json.loads(l) for l in split_file.read_text(encoding="utf-8").splitlines()]
    items = []
    for r in rows:
        if r["split"] != "dev":
            continue
        vals = []
        for ann in r["lines"]:
            if ann["label"] == "TOTAL_COST":
                vals.extend(parse_vnd_from_text(ann["text"]))
        gt_total = vals[-1] if vals else None
        items.append((r["image_id"], mc_dir / r["image_id"], gt_total))
    return items


def collect_uit_train() -> list[tuple[str, Path, int | None]]:
    train_json = find_first("train.json")
    uit_root = train_json.parent
    data = json.loads(train_json.read_text(encoding="utf-8"))
    cat_names = {c["id"]: c["name"] for c in data.get("categories", [])}
    totals_by_img = defaultdict(list)
    for ann in data["annotations"]:
        if cat_names.get(ann["category_id"]) == "TOTAL_COST":
            txt = str(ann.get("text", "")).strip()
            if txt not in {"", "a", "###"}:
                totals_by_img[ann["image_id"]].extend(parse_vnd_from_text(txt))

    items = []
    for img in data["images"]:
        fname = img["file_name"]
        vals = totals_by_img.get(img["id"], [])
        gt_total = vals[-1] if vals else None
        items.append((fname, uit_root / "train" / fname, gt_total))
    return items


def run_worker(rank: int, world_size: int) -> None:
    if world_size > 1:
        os.environ["CUDA_VISIBLE_DEVICES"] = str(rank)
    os.environ["WORKER_RANK"] = str(rank)
    os.environ["WORLD_SIZE"] = str(world_size)

    import torch
    assert torch.cuda.is_available(), f"[GPU{rank}] CUDA GPU not available!"
    model, processor = load_qwen3_vl()

    summary = {"teacher": MODEL_ID, "target": DATASET_TARGET, "datasets": {}}
    if DATASET_TARGET in {"mcocr_dev", "both"}:
        summary["datasets"]["mcocr_dev"] = run_dataset(
            "mcocr_dev", collect_mcocr_dev(), OUT_DIR / "qwen3_mcocr_dev.jsonl", model, processor, rank, world_size
        )
    if DATASET_TARGET in {"uit_train", "both"}:
        summary["datasets"]["uit_train"] = run_dataset(
            "uit_train", collect_uit_train(), OUT_DIR / "qwen3_uit_train.jsonl", model, processor, rank, world_size
        )

    if world_size == 1:
        (OUT_DIR / "qwen3_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print("\n===== QWEN3-VL-4B FULL DISTILLATION SUMMARY =====")
        print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


def main() -> None:
    install_deps()
    import multiprocessing as mp
    import torch
    from huggingface_hub import snapshot_download

    assert torch.cuda.is_available(), "CUDA GPU not available!"
    print(f"[MASTER] Pre-downloading {MODEL_ID} once before spawning workers...", flush=True)
    snapshot_download(MODEL_ID)
    n_gpus = torch.cuda.device_count()

    if n_gpus >= 2:
        print(f"[MASTER] Detected {n_gpus} GPUs -> launching {n_gpus} data-parallel workers", flush=True)
        ctx = mp.get_context("spawn")
        procs = [ctx.Process(target=run_worker, args=(rank, n_gpus)) for rank in range(n_gpus)]
        for rank, p in enumerate(procs):
            if rank > 0:
                time.sleep(20)
            p.start()
        for p in procs:
            p.join()
        exit_codes = [p.exitcode for p in procs]
        if any(rc != 0 for rc in exit_codes):
            raise RuntimeError(f"Worker failed with exit codes: {exit_codes}")

        summary = {"teacher": MODEL_ID, "target": DATASET_TARGET, "workers": n_gpus, "datasets": {}}
        if DATASET_TARGET in {"mcocr_dev", "both"}:
            summary["datasets"]["mcocr_dev"] = merge_shards(OUT_DIR / "qwen3_mcocr_dev.jsonl", n_gpus)
        if DATASET_TARGET in {"uit_train", "both"}:
            summary["datasets"]["uit_train"] = merge_shards(OUT_DIR / "qwen3_uit_train.jsonl", n_gpus)

        (OUT_DIR / "qwen3_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print("\n===== QWEN3-VL-4B 2xT4 PARALLEL SUMMARY =====")
        print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
        return

    run_worker(0, 1)


if __name__ == "__main__":
    main()

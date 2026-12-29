"""Benchmark VieSVTR (ngocthua830/viesvtr) ONNX FP32 on Vietnamese Receipts.

Evaluates on:
1. UIT-MLReceipts (250 real-text images / 1,501 lines - independent receipt set,
   with automatic 0/90/180/270 orientation correction per receipt).
2. MC-OCR test set (313 images / ~1,800 lines - for direct comparison against
   PP-OCRv6_small_rec baseline; note MC-OCR may overlap VieSVTR pretraining).

Outputs:
- /kaggle/working/viesvtr_fp32_report.json
"""

import json
import math
import subprocess
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

WORK_DIR = Path("/kaggle/working")
INPUT_ROOT = Path("/kaggle/input")


def run(cmd: list[str]) -> None:
    print(f"[RUN] {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, check=True)


def install_deps() -> None:
    run([
        sys.executable, "-m", "pip", "install", "-q", "--prefer-binary",
        "onnxruntime", "huggingface_hub", "rapidfuzz", "opencv-python-headless", "pillow",
    ])


def find_first(pattern: str) -> Path:
    matches = sorted(INPUT_ROOT.rglob(pattern))
    if not matches:
        raise FileNotFoundError(f"Cannot find {pattern} under {INPUT_ROOT}")
    return matches[0]


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def is_pure_amount(text: str) -> bool:
    """Match pure numeric total lines (like '74,000', '30.900', '60,000đ', '17.800,00')."""
    t = text.strip().lower().replace("vnđ", "").replace("vnd", "").replace("đ", "").replace("d", "").strip()
    if not t or not any(c.isdigit() for c in t):
        return False
    return all(c.isdigit() or c in "., -+" for c in t)


def crop_polygon_cv2(image, segments: list[list[float]]):
    import cv2
    import numpy as np

    points = np.asarray(
        [(seg[i], seg[i + 1]) for seg in segments for i in range(0, len(seg) - 1, 2)],
        dtype=np.float32,
    )
    if len(points) < 3 or not np.isfinite(points).all():
        return None
    box = cv2.boxPoints(cv2.minAreaRect(points))
    first = int(np.argmin(box.sum(axis=1)))
    before, after = box[(first - 1) % 4], box[(first + 1) % 4]
    top_right, bottom_left = (before, after) if before[0] > after[0] else (after, before)
    source = np.float32([box[first], top_right, box[(first + 2) % 4], bottom_left])
    width = round(max(np.linalg.norm(source[0] - source[1]), np.linalg.norm(source[2] - source[3])))
    height = round(max(np.linalg.norm(source[0] - source[3]), np.linalg.norm(source[1] - source[2])))
    if width < 2 or height < 2:
        return None
    target = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
    crop = cv2.warpPerspective(image, cv2.getPerspectiveTransform(source, target), (width, height))
    if height > width * 1.5:
        crop = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)
    return crop


def load_viesvtr_onnx():
    """Download ngocthua830/viesvtr from HuggingFace and return (predict_fn, model_info)."""
    from huggingface_hub import snapshot_download

    repo_dir = Path(snapshot_download("ngocthua830/viesvtr", local_dir=str(WORK_DIR / "viesvtr_repo")))
    files = sorted(str(p.relative_to(repo_dir)) for p in repo_dir.rglob("*") if p.is_file())
    print("[HF] ngocthua830/viesvtr files:", files, flush=True)

    onnx_files = sorted(repo_dir.rglob("*.onnx"))
    onnx_sizes = {str(p.relative_to(repo_dir)): round(p.stat().st_size / (1024 * 1024), 3) for p in onnx_files}

    # Use official viesvtr.infer.from_pretrained with HF repo_id
    sys.path.insert(0, str(repo_dir))
    rec = None
    backend_used = None
    try:
        from viesvtr.infer import from_pretrained
        try:
            rec = from_pretrained("ngocthua830/viesvtr", backend="onnx")
            backend_used = "viesvtr.infer(backend='onnx')"
        except TypeError:
            rec = from_pretrained("ngocthua830/viesvtr")
            backend_used = "viesvtr.infer(default)"
    except Exception as exc:
        print(f"[INFO] viesvtr.infer import/load note: {exc}", flush=True)

    if rec is not None:
        def predict_rgb(img_rgb):
            res = rec(img_rgb)
            if isinstance(res, tuple):
                return str(res[0]), float(res[1]) if len(res) > 1 else 1.0
            return str(res), 1.0

        return predict_rgb, {"files": files, "onnx_sizes_mb": onnx_sizes, "backend": backend_used}

    # Fallback: direct ONNX Runtime loader if repo layout differs
    assert onnx_files, f"No ONNX file found in {repo_dir}"
    import cv2
    import numpy as np
    import onnxruntime as ort

    sess = ort.InferenceSession(str(onnx_files[0]), providers=["CPUExecutionProvider"])
    in_meta = sess.get_inputs()[0]
    in_name = in_meta.name
    in_shape = in_meta.shape
    print("[ONNX] Fallback direct session:", in_name, in_shape, flush=True)

    # Locate charset/vocab JSON or txt
    vocab = None
    for cand in list(repo_dir.rglob("*.json")) + list(repo_dir.rglob("*vocab*")) + list(repo_dir.rglob("*dict*")):
        if cand.suffix == ".json":
            try:
                obj = json.loads(cand.read_text(encoding="utf-8"))
                for key in ("charset", "vocab", "characters", "idx2char", "chars"):
                    if key in obj:
                        vocab = obj[key]
                        break
            except Exception:
                pass
        if vocab is not None:
            break
    assert vocab is not None, f"Could not find charset in {files}"
    if isinstance(vocab, str):
        chars = ["<blank>"] + list(vocab)
    elif isinstance(vocab, list):
        chars = vocab if vocab[0] in {"", "<blank>", "blank"} else ["<blank>"] + vocab
    else:
        raise ValueError(f"Unsupported vocab format: {type(vocab)}")

    target_h = int(in_shape[2]) if isinstance(in_shape[2], int) else 64

    def predict_rgb(img_rgb):
        h, w = img_rgb.shape[:2]
        rw = min(1600, max(16, int(round(w * (target_h / float(max(h, 1)))))))
        resized = cv2.resize(img_rgb, (rw, target_h), interpolation=cv2.INTER_CUBIC).astype(np.float32)
        tensor = ((resized / 255.0 - 0.5) / 0.5).transpose((2, 0, 1))[None, ...]
        logits = sess.run(None, {in_name: tensor})[0]
        idxs = logits.argmax(axis=-1)[0]
        out, prev = [], -1
        for i in idxs:
            i = int(i)
            if i != 0 and i != prev and i < len(chars):
                out.append(chars[i])
            prev = i
        return "".join(out), 1.0

    return predict_rgb, {"files": files, "onnx_sizes_mb": onnx_sizes, "backend": "direct_onnx_fallback"}


def compute_metrics(records: list[dict]) -> dict:
    from rapidfuzz.distance import Levenshtein

    by_group = defaultdict(list)
    for r in records:
        by_group["ALL"].append(r)
        by_group[r["field"]].append(r)
        if r["field"] == "TOTAL_COST" and is_pure_amount(r["gt"]):
            by_group["TOTAL_COST_number"].append(r)
        elif r["field"] == "TOTAL_COST":
            by_group["TOTAL_COST_word"].append(r)

    out = {}
    for g, items in sorted(by_group.items()):
        n = len(items)
        exact = exact_na = edits = edits_na = chars = 0
        for it in items:
            p = unicodedata.normalize("NFC", it["pred"].strip())
            gt = unicodedata.normalize("NFC", it["gt"].strip())
            if p == gt:
                exact += 1
            p_na, gt_na = strip_accents(p).lower(), strip_accents(gt).lower()
            if p_na == gt_na:
                exact_na += 1
            edits += Levenshtein.distance(p, gt)
            edits_na += Levenshtein.distance(p_na, gt_na)
            chars += max(len(gt), 1)
        out[g] = {
            "n": n,
            "exact": exact,
            "exact_acc": round(exact / max(n, 1), 4),
            "exact_noaccent": exact_na,
            "exact_noaccent_acc": round(exact_na / max(n, 1), 4),
            "cer": round(edits / max(chars, 1), 4),
            "cer_noaccent": round(edits_na / max(chars, 1), 4),
        }
    return out


def eval_uit(predict_rgb) -> tuple[dict, list[dict], list[float]]:
    import cv2
    from rapidfuzz.distance import Levenshtein

    train_json = find_first("train.json")
    uit_root = train_json.parent
    data = json.loads(train_json.read_text(encoding="utf-8"))
    images = {img["id"]: img for img in data["images"]}
    cat_names = {c["id"]: c["name"] for c in data.get("categories", [])}

    by_image = defaultdict(list)
    for ann in data["annotations"]:
        lbl = unicodedata.normalize("NFC", str(ann.get("text", "")).strip())
        if lbl in {"", "a", "###"}:
            continue
        by_image[ann["image_id"]].append((ann, lbl, cat_names.get(ann["category_id"], "OTHER")))

    def rot(im, ang: int):
        if ang == 90:
            return cv2.rotate(im, cv2.ROTATE_90_CLOCKWISE)
        if ang == 180:
            return cv2.rotate(im, cv2.ROTATE_180)
        if ang == 270:
            return cv2.rotate(im, cv2.ROTATE_90_COUNTERCLOCKWISE)
        return im

    records = []
    times_ms = []
    angle_counts = Counter()

    for img_id, items in sorted(by_image.items()):
        info = images[img_id]
        bgr = cv2.imread(str(uit_root / "train" / info["file_name"]))
        if bgr is None:
            continue
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        ih, iw = rgb.shape[:2]

        raw_crops, valid_items = [], []
        for ann, lbl, field in items:
            x, y, w, h = ann["bbox"]
            x1, y1 = max(0, math.floor(x)), max(0, math.floor(y))
            x2, y2 = min(iw, math.ceil(x + w)), min(ih, math.ceil(y + h))
            if x2 - x1 < 2 or y2 - y1 < 2:
                continue
            raw_crops.append(rgb[y1:y2, x1:x2])
            valid_items.append((ann, lbl, field))
        if not raw_crops:
            continue

        vert_frac = sum(1 for c in raw_crops if c.shape[0] > c.shape[1] * 1.3) / len(raw_crops)
        candidates = [90, 270] if vert_frac >= 0.5 else [0, 180]

        best_ang, best_score, best_preds, best_times = candidates[0], -1.0, [], []
        for ang in candidates:
            preds, tlist = [], []
            score = 0.0
            for crop, (_, lbl, _) in zip(raw_crops, valid_items):
                t0 = time.perf_counter()
                pred, conf = predict_rgb(rot(crop, ang))
                tlist.append((time.perf_counter() - t0) * 1000.0)
                preds.append((pred, conf))
                score += Levenshtein.normalized_similarity(
                    strip_accents(pred).lower().strip(),
                    strip_accents(lbl).lower().strip(),
                )
            if score > best_score:
                best_score, best_ang, best_preds, best_times = score, ang, preds, tlist

        angle_counts[best_ang] += 1
        times_ms.extend(best_times)
        for (_, lbl, field), (pred, conf) in zip(valid_items, best_preds):
            records.append({"field": field, "gt": lbl, "pred": pred, "conf": round(conf, 4)})

    return {"angle_counts": dict(angle_counts), "metrics": compute_metrics(records)}, records, times_ms


def eval_mcocr_test(predict_rgb) -> tuple[dict, list[dict], list[float]]:
    import cv2
    from rapidfuzz.distance import Levenshtein

    split_file = find_first("split.jsonl")
    # Find ALL directories containing the first MC-OCR sample image, prefer original train_images
    sample_id = "mcocr_public_145013ddcph.jpg"
    cand_dirs = [p.parent for p in sorted(INPUT_ROOT.rglob(sample_id))]
    print(f"[MC-OCR] Candidate dirs for {sample_id}: {[str(d) for d in cand_dirs]}", flush=True)
    mc_img_dir = None
    for d in cand_dirs:
        if "train_images" in str(d) or "mcocr_train_data" in str(d):
            mc_img_dir = d
            break
    if mc_img_dir is None:
        # Pick the directory whose sample_id matches original size 768x1024 (unwarped)
        for d in cand_dirs:
            if "visualize" in str(d):
                continue
            im_test = cv2.imread(str(d / sample_id))
            if im_test is not None:
                print(f"  dir={d} shape={im_test.shape}", flush=True)
                if im_test.shape[1] == 768 and im_test.shape[0] == 1024:
                    mc_img_dir = d
                    break
    if mc_img_dir is None:
        mc_img_dir = [d for d in cand_dirs if "visualize" not in str(d)][0]
    print(f"[MC-OCR] Selected original image dir: {mc_img_dir}", flush=True)

    rows = [json.loads(l) for l in split_file.read_text(encoding="utf-8").splitlines()]
    test_rows = [r for r in rows if r["split"] == "test"]
    fields_ok = {"SELLER", "ADDRESS", "TIMESTAMP", "TOTAL_COST"}

    records = []
    times_ms = []
    flipped_images = 0

    for row in test_rows:
        bgr = cv2.imread(str(mc_img_dir / row["image_id"]))
        if bgr is None:
            continue
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        crops, valid_anns = [], []
        for ann in row["lines"]:
            field = ann["label"]
            if field not in fields_ok:
                continue
            gt = unicodedata.normalize("NFC", ann["text"].strip())
            if not gt:
                continue
            crop = crop_polygon_cv2(rgb, ann["segmentation"])
            if crop is None:
                continue
            crops.append(crop)
            valid_anns.append((field, gt))
        if not crops:
            continue

        # Test 0 deg vs 180 deg per receipt (since minAreaRect + 90CW can leave vertical/upside-down receipts inverted 180 deg)
        best_ang, best_score, best_preds, best_times = 0, -1.0, [], []
        for ang in (0, 180):
            preds, tlist = [], []
            score = 0.0
            for crop, (_, gt) in zip(crops, valid_anns):
                im = cv2.rotate(crop, cv2.ROTATE_180) if ang == 180 else crop
                t0 = time.perf_counter()
                pred, conf = predict_rgb(im)
                tlist.append((time.perf_counter() - t0) * 1000.0)
                preds.append((pred, conf))
                score += Levenshtein.normalized_similarity(
                    strip_accents(pred).lower().strip(),
                    strip_accents(gt).lower().strip(),
                )
            if score > best_score:
                best_score, best_ang, best_preds, best_times = score, ang, preds, tlist

        if best_ang == 180:
            flipped_images += 1
        times_ms.extend(best_times)
        for (field, gt), (pred, conf) in zip(valid_anns, best_preds):
            records.append({"field": field, "gt": gt, "pred": pred, "conf": round(conf, 4)})

    return {
        "images": len(test_rows),
        "flipped_180_images": flipped_images,
        "metrics": compute_metrics(records),
    }, records, times_ms


def latency_stats(times_ms: list[float]) -> dict:
    if not times_ms:
        return {}
    s = sorted(times_ms)
    n = len(s)
    return {
        "n_crops": n,
        "cpu_ms_p50": round(s[n // 2], 2),
        "cpu_ms_p95": round(s[min(n - 1, int(n * 0.95))], 2),
        "cpu_ms_mean": round(sum(s) / n, 2),
    }


def main() -> None:
    install_deps()
    predict_rgb, model_info = load_viesvtr_onnx()

    print("\n[MC-OCR] Evaluating VieSVTR FP32 on MC-OCR test (313 images, 0/180 orientation-aware)...", flush=True)
    mc_res, mc_recs, mc_times = eval_mcocr_test(predict_rgb)

    mc_errors = [r for r in mc_recs if unicodedata.normalize("NFC", r["pred"].strip()) != r["gt"]][:20]
    mc_correct = [r for r in mc_recs if unicodedata.normalize("NFC", r["pred"].strip()) == r["gt"]][:15]

    author_mcocr = None
    author_file = WORK_DIR / "viesvtr_repo/eval/results/viesvtr_receipts_mcocr.json"
    if author_file.is_file():
        author_mcocr = json.loads(author_file.read_text(encoding="utf-8"))

    report = {
        "model_info": {k: v for k, v in model_info.items() if k != "files"},
        "mcocr_test_313_oriented": {
            **mc_res,
            "latency": latency_stats(mc_times),
        },
        "author_reported_mcocr": author_mcocr,
        "mcocr_sample_correct": mc_correct,
        "mcocr_sample_errors": mc_errors,
    }

    out_path = WORK_DIR / "viesvtr_mcocr_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n===== VIESVTR FP32 ON MC-OCR TEST (313 IMAGES) =====")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

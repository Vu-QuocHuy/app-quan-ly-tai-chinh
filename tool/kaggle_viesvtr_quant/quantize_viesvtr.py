"""Quantize VieSVTR (ngocthua830/viesvtr) ONNX model and benchmark all variants.

Exports:
- /kaggle/working/quantized/viesvtr_fp32.onnx         (original FP32)
- /kaggle/working/quantized/viesvtr_fp16.onnx         (FP16, keep_io_types=True)
- /kaggle/working/quantized/viesvtr_int8_dyn.onnx     (INT8 Dynamic QUInt8)
- /kaggle/working/quantized/viesvtr_int8_static.onnx  (INT8 Static QDQ calibrated on MC-OCR dev)
- /kaggle/working/quantized/viesvtr_quant_report.json

Benchmarks all 4 models on identical pre-oriented crops from:
1. UIT-MLReceipts (250 images / 1,501 lines - independent)
2. MC-OCR test (313 original train_images / 1,800 lines)
"""

import json
import math
import random
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

WORK_DIR = Path("/kaggle/working")
INPUT_ROOT = Path("/kaggle/input")
OUT_DIR = WORK_DIR / "quantized"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def run(cmd: list[str]) -> None:
    print(f"[RUN] {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, check=True)


def install_deps() -> None:
    run([
        sys.executable, "-m", "pip", "install", "-q", "--prefer-binary", "--only-binary=:all:",
        "onnx", "onnxruntime", "onnxconverter-common",
        "huggingface_hub", "rapidfuzz", "opencv-python-headless", "pillow",
    ])


def find_first(pattern: str) -> Path:
    matches = sorted(INPUT_ROOT.rglob(pattern))
    if not matches:
        raise FileNotFoundError(f"Cannot find {pattern} under {INPUT_ROOT}")
    return matches[0]


def find_mcocr_original_dir() -> Path:
    sample_id = "mcocr_public_145013ddcph.jpg"
    cand_dirs = [p.parent for p in sorted(INPUT_ROOT.rglob(sample_id))]
    for d in cand_dirs:
        if "train_images" in str(d) or "mcocr_train_data" in str(d):
            return d
    raise FileNotFoundError(f"Original MC-OCR train_images not found in {cand_dirs}")


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def is_pure_amount(text: str) -> bool:
    t = text.strip().lower().replace("vnđ", "").replace("vnd", "").replace("đ", "").replace("d", "").strip()
    if not t or not any(c.isdigit() for c in t):
        return False
    return all(c.isdigit() or c in "., -+" for c in t)


def parse_vnd_int(text: str) -> int | None:
    """Simple rule-based post-processor for VND receipt totals."""
    t = text.strip().lower().replace("vnđ", "").replace("vnd", "").replace("đ", "").replace("d", "").strip()
    # Strip trailing decimal zeros like ,00 or .00
    t = re.sub(r"[.,]00$", "", t)
    digits = re.sub(r"[^0-9]", "", t)
    return int(digits) if digits else None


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


def make_onnx_recognizer(repo_dir: Path, onnx_path: Path):
    """Build a recognizer using the exact preprocessing/postprocessing from viesvtr.infer."""
    import onnxruntime as ort

    sys.path.insert(0, str(repo_dir))
    from viesvtr.infer import from_pretrained

    # Load official wrapper once to inspect & swap its ORT session cleanly
    rec = from_pretrained("ngocthua830/viesvtr", backend="onnx")
    sess_opts = ort.SessionOptions()
    sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    new_sess = ort.InferenceSession(str(onnx_path), sess_options=sess_opts, providers=["CPUExecutionProvider"])

    # Replace underlying InferenceSession attribute on the wrapper
    replaced = False
    for attr in dir(rec):
        if attr.startswith("__"):
            continue
        val = getattr(rec, attr, None)
        if isinstance(val, ort.InferenceSession):
            setattr(rec, attr, new_sess)
            replaced = True
            break
        # Handle nested backend object
        if val is not None and hasattr(val, "__dict__"):
            for sub_k, sub_v in val.__dict__.items():
                if isinstance(sub_v, ort.InferenceSession):
                    setattr(val, sub_k, new_sess)
                    replaced = True
                    break
            if replaced:
                break
    assert replaced, f"Could not locate InferenceSession attribute inside {type(rec)}: {vars(rec).keys()}"
    return rec, new_sess


def capture_sample_tensors(rec, rgb_crops: list) -> tuple[str, list]:
    """Capture exact preprocessed numpy input tensors produced by viesvtr's own pipeline."""
    import onnxruntime as ort

    captured = []
    sess_holder = None
    sess_attr = None
    for attr in dir(rec):
        if attr.startswith("__"):
            continue
        val = getattr(rec, attr, None)
        if isinstance(val, ort.InferenceSession):
            sess_holder, sess_attr = rec, attr
            break
        if val is not None and hasattr(val, "__dict__"):
            for sub_k, sub_v in val.__dict__.items():
                if isinstance(sub_v, ort.InferenceSession):
                    sess_holder, sess_attr = val, sub_k
                    break
            if sess_holder is not None:
                break

    orig_sess = getattr(sess_holder, sess_attr)
    input_name = orig_sess.get_inputs()[0].name

    class CaptureProxy:
        def __getattr__(self, name):
            return getattr(orig_sess, name)

        def run(self, output_names, input_feed, run_options=None):
            captured.append(input_feed[input_name].copy())
            return orig_sess.run(output_names, input_feed, run_options)

    setattr(sess_holder, sess_attr, CaptureProxy())
    try:
        for crop in rgb_crops:
            rec(crop)
    finally:
        setattr(sess_holder, sess_attr, orig_sess)
    return input_name, captured


def prepare_mcocr_crops(split_name: str, max_images: int | None = None) -> list[dict]:
    import cv2

    split_file = find_first("split.jsonl")
    mc_img_dir = find_mcocr_original_dir()
    rows = [json.loads(l) for l in split_file.read_text(encoding="utf-8").splitlines()]
    target_rows = [r for r in rows if r["split"] == split_name]
    if max_images is not None:
        rng = random.Random(42)
        rng.shuffle(target_rows)
        target_rows = target_rows[:max_images]

    fields_ok = {"SELLER", "ADDRESS", "TIMESTAMP", "TOTAL_COST"}
    items = []
    for row in target_rows:
        bgr = cv2.imread(str(mc_img_dir / row["image_id"]))
        if bgr is None:
            continue
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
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
            items.append({"field": field, "gt": gt, "rgb": crop})
    return items


def prepare_uit_oriented_crops(fp32_rec) -> list[dict]:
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

    items = []
    for img_id, anns in sorted(by_image.items()):
        info = images[img_id]
        bgr = cv2.imread(str(uit_root / "train" / info["file_name"]))
        if bgr is None:
            continue
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        ih, iw = rgb.shape[:2]

        raw_crops, valid = [], []
        for ann, lbl, field in anns:
            x, y, w, h = ann["bbox"]
            x1, y1 = max(0, math.floor(x)), max(0, math.floor(y))
            x2, y2 = min(iw, math.ceil(x + w)), min(ih, math.ceil(y + h))
            if x2 - x1 < 2 or y2 - y1 < 2:
                continue
            raw_crops.append(rgb[y1:y2, x1:x2])
            valid.append((lbl, field))
        if not raw_crops:
            continue

        vert_frac = sum(1 for c in raw_crops if c.shape[0] > c.shape[1] * 1.3) / len(raw_crops)
        candidates = [90, 270] if vert_frac >= 0.5 else [0, 180]
        best_ang, best_score = candidates[0], -1.0
        for ang in candidates:
            score = 0.0
            for crop, (lbl, _) in zip(raw_crops, valid):
                pred = fp32_rec(rot(crop, ang))
                pred_str = pred[0] if isinstance(pred, tuple) else str(pred)
                score += Levenshtein.normalized_similarity(
                    strip_accents(pred_str).lower().strip(),
                    strip_accents(lbl).lower().strip(),
                )
            if score > best_score:
                best_score, best_ang = score, ang

        for crop, (lbl, field) in zip(raw_crops, valid):
            items.append({"field": field, "gt": lbl, "rgb": rot(crop, best_ang)})
    return items


def quantize_models(fp32_path: Path, fp32_rec, calib_crops: list) -> dict[str, Path]:
    import onnx
    from onnxconverter_common import float16
    from onnxruntime.quantization import (
        CalibrationDataReader,
        QuantFormat,
        QuantType,
        quantize_dynamic,
        quantize_static,
    )
    from onnxruntime.quantization.shape_inference import quant_pre_process

    models = {"fp32": fp32_path}

    # 1. FP16
    try:
        fp16_path = OUT_DIR / "viesvtr_fp16.onnx"
        m = onnx.load(str(fp32_path))
        m_fp16 = float16.convert_float_to_float16(m, keep_io_types=True)
        onnx.save(m_fp16, str(fp16_path))
        models["fp16"] = fp16_path
        print(f"[QUANT] FP16 saved: {fp16_path.stat().st_size / 1e6:.2f} MB", flush=True)
    except Exception as exc:
        print(f"[WARN] FP16 failed: {exc}", flush=True)

    # 2. INT8 Dynamic (QUInt8 weights)
    try:
        int8_dyn = OUT_DIR / "viesvtr_int8_dyn.onnx"
        quantize_dynamic(
            model_input=str(fp32_path),
            model_output=str(int8_dyn),
            weight_type=QuantType.QUInt8,
        )
        models["int8_dyn"] = int8_dyn
        print(f"[QUANT] INT8-Dynamic saved: {int8_dyn.stat().st_size / 1e6:.2f} MB", flush=True)
    except Exception as exc:
        print(f"[WARN] INT8-Dynamic failed: {exc}", flush=True)

    # 3. INT8 Static (QDQ, per-channel, calibrated on MC-OCR dev crops)
    try:
        prep_path = WORK_DIR / "viesvtr_prep.onnx"
        quant_pre_process(str(fp32_path), str(prep_path), skip_symbolic_shape=False)
        input_name, calib_tensors = capture_sample_tensors(fp32_rec, calib_crops)
        print(f"[QUANT] Captured {len(calib_tensors)} calibration tensors for input '{input_name}'", flush=True)

        class CapturedReader(CalibrationDataReader):
            def __init__(self, tensors):
                self._iter = iter(tensors)

            def get_next(self):
                t = next(self._iter, None)
                return {input_name: t} if t is not None else None

        int8_static = OUT_DIR / "viesvtr_int8_static.onnx"
        quantize_static(
            model_input=str(prep_path),
            model_output=str(int8_static),
            calibration_data_reader=CapturedReader(calib_tensors),
            quant_format=QuantFormat.QDQ,
            activation_type=QuantType.QUInt8,
            weight_type=QuantType.QInt8,
            per_channel=True,
        )
        models["int8_static"] = int8_static
        print(f"[QUANT] INT8-Static QDQ saved: {int8_static.stat().st_size / 1e6:.2f} MB", flush=True)
    except Exception as exc:
        print(f"[WARN] INT8-Static failed: {exc}", flush=True)

    return models


def eval_variant(rec, items: list[dict]) -> dict:
    from rapidfuzz.distance import Levenshtein

    by_group = defaultdict(list)
    times_ms = []
    for it in items:
        t0 = time.perf_counter()
        res = rec(it["rgb"])
        times_ms.append((time.perf_counter() - t0) * 1000.0)
        pred = res[0] if isinstance(res, tuple) else str(res)
        rec_item = {"field": it["field"], "gt": it["gt"], "pred": pred}
        by_group["ALL"].append(rec_item)
        by_group[it["field"]].append(rec_item)
        if it["field"] == "TOTAL_COST" and is_pure_amount(it["gt"]):
            by_group["TOTAL_COST_number"].append(rec_item)
        elif it["field"] == "TOTAL_COST":
            by_group["TOTAL_COST_word"].append(rec_item)

    metrics = {}
    for g, grp in sorted(by_group.items()):
        n = len(grp)
        exact = exact_na = edits = edits_na = chars = vnd_match = 0
        for r in grp:
            p = unicodedata.normalize("NFC", r["pred"].strip())
            gt = unicodedata.normalize("NFC", r["gt"].strip())
            if p == gt:
                exact += 1
            p_na, gt_na = strip_accents(p).lower(), strip_accents(gt).lower()
            if p_na == gt_na:
                exact_na += 1
            edits += Levenshtein.distance(p, gt)
            edits_na += Levenshtein.distance(p_na, gt_na)
            chars += max(len(gt), 1)
            if g == "TOTAL_COST_number":
                pg, pp = parse_vnd_int(gt), parse_vnd_int(p)
                if pg is not None and pg == pp:
                    vnd_match += 1
        entry = {
            "n": n,
            "exact_acc": round(exact / max(n, 1), 4),
            "exact_noaccent_acc": round(exact_na / max(n, 1), 4),
            "cer": round(edits / max(chars, 1), 4),
            "cer_noaccent": round(edits_na / max(chars, 1), 4),
        }
        if g == "TOTAL_COST_number":
            entry["vnd_int_exact_acc"] = round(vnd_match / max(n, 1), 4)
        metrics[g] = entry

    times_ms.sort()
    nt = len(times_ms)
    return {
        "latency": {
            "n_crops": nt,
            "cpu_ms_p50": round(times_ms[nt // 2], 2) if nt else 0,
            "cpu_ms_p95": round(times_ms[min(nt - 1, int(nt * 0.95))], 2) if nt else 0,
            "cpu_ms_mean": round(sum(times_ms) / max(nt, 1), 2),
        },
        "metrics": metrics,
    }


def main() -> None:
    install_deps()
    from huggingface_hub import snapshot_download

    repo_dir = Path(snapshot_download("ngocthua830/viesvtr", local_dir=str(WORK_DIR / "viesvtr_repo")))
    src_onnx = repo_dir / "weights/viesvtr_v7.onnx"
    assert src_onnx.is_file(), f"Missing {src_onnx}"

    fp32_path = OUT_DIR / "viesvtr_fp32.onnx"
    shutil.copy2(src_onnx, fp32_path)
    for extra in ("weights/config.json", "viesvtr/charset.py"):
        if (repo_dir / extra).is_file():
            shutil.copy2(repo_dir / extra, OUT_DIR / Path(extra).name)

    fp32_rec, _ = make_onnx_recognizer(repo_dir, fp32_path)

    print("[1/4] Preparing 250 MC-OCR dev calibration crops (zero test leakage)...", flush=True)
    dev_items = prepare_mcocr_crops("dev", max_images=60)
    calib_crops = [it["rgb"] for it in dev_items[:250]]

    print("[2/4] Quantizing VieSVTR -> FP16, INT8-Dynamic, INT8-Static QDQ...", flush=True)
    models = quantize_models(fp32_path, fp32_rec, calib_crops)

    print("[3/4] Preparing evaluation crops (UIT-MLReceipts + MC-OCR test)...", flush=True)
    uit_items = prepare_uit_oriented_crops(fp32_rec)
    mc_test_items = prepare_mcocr_crops("test")
    print(f"Prepared UIT={len(uit_items)} crops, MC-OCR test={len(mc_test_items)} crops", flush=True)

    print("[4/4] Benchmarking all quantized variants...", flush=True)
    results = {}
    for name, mpath in models.items():
        size_mb = round(mpath.stat().st_size / (1024 * 1024), 3)
        print(f"\n--- Evaluating {name} ({size_mb} MB) ---", flush=True)
        try:
            rec, _ = make_onnx_recognizer(repo_dir, mpath)
            uit_eval = eval_variant(rec, uit_items)
            mc_eval = eval_variant(rec, mc_test_items)
            results[name] = {
                "file": mpath.name,
                "size_mb": size_mb,
                "uit_mlreceipts": uit_eval,
                "mcocr_test_313": mc_eval,
            }
        except Exception as exc:
            print(f"[WARN] Eval failed for {name}: {exc}", flush=True)
            results[name] = {"file": mpath.name, "size_mb": size_mb, "error": str(exc)}

    report_path = OUT_DIR / "viesvtr_quant_report.json"
    report_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n===== VIESVTR QUANTIZATION BENCHMARK SUMMARY =====")
    print(json.dumps(results, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

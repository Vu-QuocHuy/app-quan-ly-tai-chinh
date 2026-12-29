"""End-to-End Receipt OCR Benchmark: PP-OCRv6_tiny_det + VieSVTR (INT8-Static vs INT8-Dynamic vs FP16).

Runs on FULL raw receipt images (MC-OCR test, 313 original images) without ground-truth boxes:
1. Downloads official PaddlePaddle/PP-OCRv6_tiny_det_onnx (inference.onnx) and saves to e2e_out/.
2. Runs DBNet detection once on all 313 images -> extracts ordered text-line crops + boxes.
3. Recognizes all detected boxes with:
   - viesvtr_int8_static.onnx (7.63 MB)
   - viesvtr_int8_dyn.onnx    (7.47 MB)
   - viesvtr_fp16.onnx        (14.68 MB)
4. Applies coordinate-aware receipt field extraction rules (Total VND, Date, Seller)
   and compares end-to-end accuracy & full-receipt latency across all 3 models.
"""

import json
import math
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

WORK_DIR = Path("/kaggle/working")
INPUT_ROOT = Path("/kaggle/input")
OUT_DIR = WORK_DIR / "e2e_out"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def run(cmd: list[str]) -> None:
    print(f"[RUN] {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, check=True)


def install_deps() -> None:
    run([
        sys.executable, "-m", "pip", "install", "-q", "--prefer-binary",
        "onnxruntime", "huggingface_hub", "rapidfuzz", "opencv-python-headless",
        "pillow", "pyclipper", "shapely",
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


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


class PPOCRDetONNX:
    """Minimal pure-ONNX DBNet detector matching PaddleOCR PP-OCRv6_tiny_det_onnx."""

    def __init__(self, onnx_path: Path, limit_side_len: int = 960, thresh: float = 0.3, box_thresh: float = 0.5, unclip_ratio: float = 1.6):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(str(onnx_path), sess_options=opts, providers=["CPUExecutionProvider"])
        self.in_name = self.sess.get_inputs()[0].name
        self.limit_side_len = limit_side_len
        self.thresh = thresh
        self.box_thresh = box_thresh
        self.unclip_ratio = unclip_ratio

    def detect(self, bgr) -> list:
        import cv2
        import numpy as np
        import pyclipper
        from shapely.geometry import Polygon

        oh, ow = bgr.shape[:2]
        ratio = 1.0
        if max(oh, ow) > self.limit_side_len:
            ratio = self.limit_side_len / float(max(oh, ow))
        rh = max(32, int(round(oh * ratio / 32.0)) * 32)
        rw = max(32, int(round(ow * ratio / 32.0)) * 32)

        img = cv2.resize(bgr, (rw, rh)).astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        img = (img - mean) / std
        tensor = img.transpose((2, 0, 1))[None, ...]

        pred = self.sess.run(None, {self.in_name: tensor})[0][0, 0]  # [rh, rw]
        bitmap = (pred > self.thresh).astype(np.uint8)
        contours, _ = cv2.findContours(bitmap, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

        boxes = []
        for cnt in contours[:1000]:
            if len(cnt) < 4:
                continue
            pts = cnt.reshape(-1, 2)
            # Fast box score
            x_min, x_max = max(0, int(pts[:, 0].min())), min(rw - 1, int(pts[:, 0].max()))
            y_min, y_max = max(0, int(pts[:, 1].min())), min(rh - 1, int(pts[:, 1].max()))
            if x_max - x_min < 2 or y_max - y_min < 2:
                continue
            mask = np.zeros((y_max - y_min + 1, x_max - x_min + 1), dtype=np.uint8)
            shifted = pts.copy()
            shifted[:, 0] -= x_min
            shifted[:, 1] -= y_min
            cv2.fillPoly(mask, [shifted.astype(np.int32)], 1)
            score = float(cv2.mean(pred[y_min:y_max + 1, x_min:x_max + 1], mask)[0])
            if score < self.box_thresh:
                continue

            poly = Polygon(pts)
            if not poly.is_valid or poly.area < 4:
                continue
            distance = poly.area * self.unclip_ratio / max(poly.length, 1e-6)
            offset = pyclipper.PyclipperOffset()
            offset.AddPath(pts.tolist(), pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
            expanded = offset.Execute(distance)
            if not expanded:
                continue
            exp_pts = np.array(expanded[0], dtype=np.float32)
            rect = cv2.minAreaRect(exp_pts)
            if min(rect[1]) < 3:
                continue
            box = cv2.boxPoints(rect)
            # Order points: top-left, top-right, bottom-right, bottom-left
            s = box.sum(axis=1)
            diff = np.diff(box, axis=1).reshape(-1)
            ordered = np.array([
                box[np.argmin(s)],
                box[np.argmin(diff)],
                box[np.argmax(s)],
                box[np.argmax(diff)],
            ], dtype=np.float32)
            ordered[:, 0] = np.clip(ordered[:, 0] * (ow / float(rw)), 0, ow)
            ordered[:, 1] = np.clip(ordered[:, 1] * (oh / float(rh)), 0, oh)
            boxes.append(ordered)

        # Sort top-to-bottom, left-to-right
        boxes.sort(key=lambda b: (round(float(b[:, 1].mean()) / 15.0), float(b[:, 0].mean())))
        return boxes


def warp_box_rgb(rgb, box):
    import cv2
    import numpy as np

    w = int(round(max(np.linalg.norm(box[0] - box[1]), np.linalg.norm(box[2] - box[3]))))
    h = int(round(max(np.linalg.norm(box[0] - box[3]), np.linalg.norm(box[1] - box[2]))))
    if w < 2 or h < 2:
        return None
    dst = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    crop = cv2.warpPerspective(rgb, cv2.getPerspectiveTransform(box.astype(np.float32), dst), (w, h))
    if h > w * 1.5:
        crop = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)
    return crop


def make_viesvtr_rec(repo_dir: Path, onnx_path: Path):
    import onnxruntime as ort

    sys.path.insert(0, str(repo_dir))
    from viesvtr.infer import from_pretrained

    rec = from_pretrained("ngocthua830/viesvtr", backend="onnx")
    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    new_sess = ort.InferenceSession(str(onnx_path), sess_options=opts, providers=["CPUExecutionProvider"])

    replaced = False
    for attr in dir(rec):
        if attr.startswith("__"):
            continue
        val = getattr(rec, attr, None)
        if isinstance(val, ort.InferenceSession):
            setattr(rec, attr, new_sess)
            replaced = True
            break
        if val is not None and hasattr(val, "__dict__"):
            for k, v in val.__dict__.items():
                if isinstance(v, ort.InferenceSession):
                    setattr(val, k, new_sess)
                    replaced = True
                    break
            if replaced:
                break
    assert replaced, "Could not swap InferenceSession in VieSVTR wrapper"
    return rec


def parse_amounts_from_text(text: str) -> list[int]:
    """Extract plausible VND amounts (>= 1000 and <= 500_000_000) from a line."""
    # Remove dates/times/phone-like patterns first
    cleaned = re.sub(r"\b\d{1,2}[/:.-]\d{1,2}[/:.-]\d{2,4}\b", " ", text)
    cleaned = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", " ", cleaned)
    # Match formatted numbers like 74,000 / 322.800 / 16,200.00 / 75 000
    matches = re.findall(r"(?<![0-9])(\d{1,3}(?:[., ]\d{3})+(?:[.,]00)?|\d{4,9}(?:[.,]00)?)(?![0-9])", cleaned)
    vals = []
    for m in matches:
        s = re.sub(r"[.,]00$", "", m.strip())
        digits = re.sub(r"[^0-9]", "", s)
        if not digits:
            continue
        # Reject phone numbers starting with 0
        if digits.startswith("0"):
            continue
        v = int(digits)
        if 1000 <= v <= 500_000_000:
            vals.append(v)
    return vals


def extract_receipt_fields(lines: list[dict], img_h: int) -> dict:
    """Coordinate-aware rule extractor for Seller, Date, and Total VND."""
    total_kw = re.compile(
        r"(tong\s*(so\s*)?(tien|cong|thanh\s*toan|phai\s*(tra|t\.?toan))|thanh\s*toan|phai\s*tra|tien\s*hang|total|grand\s*total|amount\s*due|net\s*amount)",
        re.IGNORECASE,
    )
    exclude_kw = re.compile(
        r"(khach\s*dua|tien\s*dua|tien\s*thua|tien\s*tra\s*lai|tra\s*lai|thoi\s*lai|chiet\s*khau|giam\s*gia|khuyen\s*mai|vat|thue|change|cash\s*tendered|discount)",
        re.IGNORECASE,
    )

    # 1. Total VND: look for keyword lines and same-row / nearby amounts
    best_total = None
    keyword_candidates = []
    for i, ln in enumerate(lines):
        norm = strip_accents(ln["text"]).lower()
        if total_kw.search(norm) and not exclude_kw.search(norm):
            # Priority: stronger for "thanh toan" / "phai tra" / "tong cong"
            prio = 2 if re.search(r"(thanh\s*toan|phai\s*tra|tong\s*cong|tong\s*tien)", norm) else 1
            # Check same box first
            amts = parse_amounts_from_text(ln["text"])
            if amts:
                keyword_candidates.append((prio, ln["yc"], amts[-1]))
                continue
            # Check boxes on roughly the same row (within 1.2 * box height) to the right
            row_h = max(ln["h"], 16.0)
            same_row = []
            for j, other in enumerate(lines):
                if i == j:
                    continue
                if abs(other["yc"] - ln["yc"]) <= row_h * 1.1 and other["xc"] >= ln["xc"] - 10:
                    o_amts = parse_amounts_from_text(other["text"])
                    if o_amts:
                        same_row.append((abs(other["yc"] - ln["yc"]), other["xc"], o_amts[-1]))
            if same_row:
                same_row.sort()
                keyword_candidates.append((prio, ln["yc"], same_row[0][2]))
                continue
            # Check immediately below (within 2.2 * box height)
            below = []
            for j, other in enumerate(lines):
                if i == j:
                    continue
                dy = other["yc"] - ln["yc"]
                if 0 < dy <= row_h * 2.2:
                    o_amts = parse_amounts_from_text(other["text"])
                    if o_amts:
                        below.append((dy, o_amts[-1]))
            if below:
                below.sort()
                keyword_candidates.append((prio, ln["yc"], below[0][1]))

    if keyword_candidates:
        # Highest priority, then lowest on receipt (final total usually below subtotal)
        keyword_candidates.sort(key=lambda x: (x[0], x[1]))
        best_total = keyword_candidates[-1][2]
    else:
        # Fallback: largest plausible amount in bottom 60% of receipt (excluding cash tendered / change)
        fallback = []
        for ln in lines:
            norm = strip_accents(ln["text"]).lower()
            if exclude_kw.search(norm):
                continue
            if ln["yc"] >= img_h * 0.35:
                for v in parse_amounts_from_text(ln["text"]):
                    fallback.append(v)
        if fallback:
            best_total = max(fallback)

    # 2. Date (dd/mm/yyyy or dd-mm-yyyy or dd.mm.yyyy or dd/mm/yy)
    best_date = None
    for ln in lines:
        t = re.sub(r"\s*([/.-])\s*", r"\1", ln["text"])
        m = re.search(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\b", t)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if y < 100:
                y += 2000
            if 1 <= d <= 31 and 1 <= mo <= 12 and 2015 <= y <= 2030:
                best_date = f"{y:04d}-{mo:02d}-{d:02d}"
                break

    # 3. Seller: top lines in upper 30% of receipt
    top_texts = [ln["text"].strip() for ln in lines if ln["yc"] <= img_h * 0.30 and len(ln["text"].strip()) >= 3]
    best_seller = top_texts[0] if top_texts else (lines[0]["text"].strip() if lines else "")

    return {"total": best_total, "date": best_date, "seller": best_seller, "all_text": "\n".join(l["text"] for l in lines)}


def parse_gt_total(row: dict) -> int | None:
    vals = []
    for ann in row["lines"]:
        if ann["label"] == "TOTAL_COST":
            vals.extend(parse_amounts_from_text(ann["text"]))
    return vals[-1] if vals else None


def parse_gt_date(row: dict) -> str | None:
    for ann in row["lines"]:
        if ann["label"] == "TIMESTAMP":
            t = re.sub(r"\s*([/.-])\s*", r"\1", ann["text"])
            m = re.search(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\b", t)
            if m:
                d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
                if y < 100:
                    y += 2000
                if 1 <= d <= 31 and 1 <= mo <= 12 and 2015 <= y <= 2030:
                    return f"{y:04d}-{mo:02d}-{d:02d}"
    return None


def parse_gt_seller(row: dict) -> str | None:
    sellers = [unicodedata.normalize("NFC", ann["text"].strip()) for ann in row["lines"] if ann["label"] == "SELLER" and ann["text"].strip()]
    return sellers[0] if sellers else None


def main() -> None:
    install_deps()
    import cv2
    from huggingface_hub import hf_hub_download, snapshot_download
    from rapidfuzz import fuzz

    # 1. Download official PP-OCRv6_tiny_det_onnx
    det_onnx_dl = Path(hf_hub_download(repo_id="PaddlePaddle/PP-OCRv6_tiny_det_onnx", filename="inference.onnx"))
    det_path = OUT_DIR / "ppocrv6_tiny_det.onnx"
    shutil.copy2(det_onnx_dl, det_path)
    det_size_mb = round(det_path.stat().st_size / (1024 * 1024), 3)
    print(f"[DET] Saved PP-OCRv6_tiny_det.onnx: {det_size_mb} MB", flush=True)

    # 2. Locate quantized VieSVTR models from previous Kaggle kernel output
    quant_models = {}
    for key, fname in [
        ("int8_static", "viesvtr_int8_static.onnx"),
        ("int8_dyn", "viesvtr_int8_dyn.onnx"),
        ("fp16", "viesvtr_fp16.onnx"),
    ]:
        p = find_first(fname)
        quant_models[key] = p
        print(f"[REC] Found {key}: {p} ({p.stat().st_size / (1024*1024):.3f} MB)", flush=True)

    repo_dir = Path(snapshot_download("ngocthua830/viesvtr", local_dir=str(WORK_DIR / "viesvtr_repo")))

    # 3. Run PP-OCRv6_tiny_det once on all 313 MC-OCR test images
    split_file = find_first("split.jsonl")
    mc_img_dir = find_mcocr_original_dir()
    rows = [json.loads(l) for l in split_file.read_text(encoding="utf-8").splitlines()]
    test_rows = [r for r in rows if r["split"] == "test"]
    print(f"[DATA] MC-OCR test images: {len(test_rows)} from {mc_img_dir}", flush=True)

    det = PPOCRDetONNX(det_path, limit_side_len=960)
    cached_images = []
    det_times_ms = []
    boxes_counts = []

    for row in test_rows:
        bgr = cv2.imread(str(mc_img_dir / row["image_id"]))
        if bgr is None:
            continue
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        t0 = time.perf_counter()
        boxes = det.detect(bgr)
        det_ms = (time.perf_counter() - t0) * 1000.0
        det_times_ms.append(det_ms)
        boxes_counts.append(len(boxes))

        box_crops = []
        for b in boxes:
            crop = warp_box_rgb(rgb, b)
            if crop is None:
                continue
            box_crops.append({
                "rgb": crop,
                "xc": float(b[:, 0].mean()),
                "yc": float(b[:, 1].mean()),
                "h": float(b[:, 1].max() - b[:, 1].min()),
            })
        cached_images.append({
            "image_id": row["image_id"],
            "img_h": bgr.shape[0],
            "det_ms": det_ms,
            "gt_total": parse_gt_total(row),
            "gt_date": parse_gt_date(row),
            "gt_seller": parse_gt_seller(row),
            "crops": box_crops,
        })

    det_times_ms.sort()
    boxes_counts.sort()
    nd = len(det_times_ms)
    det_summary = {
        "det_model": "PP-OCRv6_tiny_det_onnx",
        "det_size_mb": det_size_mb,
        "images": nd,
        "det_ms_p50": round(det_times_ms[nd // 2], 1),
        "det_ms_p95": round(det_times_ms[min(nd - 1, int(nd * 0.95))], 1),
        "boxes_p50": boxes_counts[nd // 2],
    }
    print("[DET SUMMARY]", json.dumps(det_summary), flush=True)

    # 4. Evaluate each VieSVTR variant end-to-end on the exact same detected boxes
    e2e_results = {}
    for name, mpath in quant_models.items():
        rec_size_mb = round(mpath.stat().st_size / (1024 * 1024), 3)
        print(f"\n--- E2E Evaluating PP-OCRv6_tiny_det + VieSVTR {name} ({det_size_mb + rec_size_mb:.2f} MB total) ---", flush=True)
        rec = make_viesvtr_rec(repo_dir, mpath)

        total_n = total_present = total_answered = total_correct = 0
        date_n = date_present = date_correct = 0
        seller_n = seller_sim90 = seller_sim80 = 0
        rec_times_ms = []
        full_times_ms = []

        for item in cached_images:
            t0 = time.perf_counter()
            lines = []
            for c in item["crops"]:
                out = rec(c["rgb"])
                txt = out[0] if isinstance(out, tuple) else str(out)
                txt = unicodedata.normalize("NFC", txt.strip())
                if txt:
                    lines.append({"text": txt, "xc": c["xc"], "yc": c["yc"], "h": c["h"]})
            rec_ms = (time.perf_counter() - t0) * 1000.0
            rec_times_ms.append(rec_ms)
            full_times_ms.append(item["det_ms"] + rec_ms)

            pred = extract_receipt_fields(lines, item["img_h"])
            all_nums = set(parse_amounts_from_text(pred["all_text"]))

            if item["gt_total"] is not None:
                total_n += 1
                if item["gt_total"] in all_nums:
                    total_present += 1
                if pred["total"] is not None:
                    total_answered += 1
                    if pred["total"] == item["gt_total"]:
                        total_correct += 1

            if item["gt_date"] is not None:
                date_n += 1
                # Check if date appears anywhere or matches extracted date
                if pred["date"] == item["gt_date"]:
                    date_correct += 1
                    date_present += 1
                else:
                    gt_y, gt_m, gt_d = item["gt_date"].split("-")
                    if f"{gt_d}/{gt_m}/{gt_y}" in pred["all_text"] or f"{gt_d}-{gt_m}-{gt_y}" in pred["all_text"]:
                        date_present += 1

            if item["gt_seller"] is not None:
                seller_n += 1
                gt_s = strip_accents(item["gt_seller"]).lower()
                # Best fuzzy match among all detected lines (same metric style as ocr_step1)
                best_sim = max(
                    (fuzz.partial_ratio(gt_s, strip_accents(l["text"]).lower()) for l in lines),
                    default=0.0,
                )
                if best_sim >= 90.0:
                    seller_sim90 += 1
                if best_sim >= 80.0:
                    seller_sim80 += 1

        rec_times_ms.sort()
        full_times_ms.sort()
        ni = len(full_times_ms)
        e2e_results[name] = {
            "total_pipeline_mb": round(det_size_mb + rec_size_mb, 3),
            "rec_size_mb": rec_size_mb,
            "total_n": total_n,
            "total_present": total_present,
            "total_present_pct": round(total_present / max(total_n, 1) * 100, 2),
            "rule_answered": total_answered,
            "rule_correct": total_correct,
            "rule_correct_pct": round(total_correct / max(total_n, 1) * 100, 2),
            "rule_precision_pct": round(total_correct / max(total_answered, 1) * 100, 2),
            "date_n": date_n,
            "date_correct": date_correct,
            "date_correct_pct": round(date_correct / max(date_n, 1) * 100, 2),
            "seller_n": seller_n,
            "seller_sim90": seller_sim90,
            "seller_sim90_pct": round(seller_sim90 / max(seller_n, 1) * 100, 2),
            "rec_ms_p50": round(rec_times_ms[ni // 2], 1),
            "full_ms_p50": round(full_times_ms[ni // 2], 1),
            "full_ms_p95": round(full_times_ms[min(ni - 1, int(ni * 0.95))], 1),
        }

    report = {"detector": det_summary, "e2e_mcocr_test_313": e2e_results}
    (OUT_DIR / "e2e_mcocr_test_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n===== END-TO-END MC-OCR TEST (313 IMAGES) =====")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

"""Mirror of Android LocalReceiptOcrEngine.kt (same det/rec pre- and post-processing) for offline evaluation.

Writes one JSON object per image: {image_id, ocr:{imageWidth,imageHeight,detMs,recMs,totalMs,modelName,lines:[{text,confidence,x1,y1,x2,y2}]}}
that LocalOcrResponse.fromMap() can read. Resumable (skips ids already in the output file); supports --shard i/n.

Usage:
  python tool/ocr_mirror_dump.py --det DET.onnx --rec REC.onnx --images DIR --out out.jsonl [--ids ids.txt] [--shard 0/4]
                                 [--auto-rotate]

--auto-rotate (default off) enables the orientation step mirrored in Kotlin (LocalReceiptOcrEngine.chooseRotation):
sideways receipts (90/270 deg) and upside-down receipts (180 deg) are rotated upright before the final detector+recognizer pass; the
output then carries the rotated image size and an extra "rotation" (degrees clockwise applied) in the "ocr" object.
"""

import argparse
import json
import math
import time
import unicodedata
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort


VOCAB = (
    "aAàÀảẢãÃáÁạẠăĂằẰẳẲẵẴắẮặẶâÂầẦẩẨẫẪấẤậẬbBcCdDđĐeEèÈẻẺẽẼéÉẹẸêÊềỀểỂễỄếẾệỆ"
    "fFgGhHiIìÌỉỈĩĨíÍịỊjJkKlLmMnNoOòÒỏỎõÕóÓọỌôÔồỒổỔỗỖốỐộỘơƠờỜởỞỡỠớỚợỢpPqQrR"
    "sStTuUùÙủỦũŨúÚụỤưƯừỪửỬữỮứỨựỰvVwWxXyYỳỲỷỶỹỸýÝỵỴzZ0123456789"
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~ "
)


def make_session(path: Path, threads: int = 1) -> ort.InferenceSession:
    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opts.intra_op_num_threads = threads
    return ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])


DET_MAX_SIDE = 960.0  # Android LocalReceiptOcrEngine.DET_LIMIT_SIDE


def detect_boxes(det_sess: ort.InferenceSession, bgr: np.ndarray) -> list[tuple[int, int, int, int]]:
    oh, ow = bgr.shape[:2]
    max_side = max(oh, ow)
    ratio = DET_MAX_SIDE / max_side if max_side > DET_MAX_SIDE else 1.0
    rh = max(32, int(round((oh * ratio) / 32.0)) * 32)
    rw = max(32, int(round((ow * ratio) / 32.0)) * 32)

    resized = cv2.resize(bgr, (rw, rh)).astype(np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    tensor = ((resized - mean) / std).transpose((2, 0, 1))[None, ...]

    in_name = det_sess.get_inputs()[0].name
    prob = det_sess.run(None, {in_name: tensor})[0][0, 0]

    # Exact mirror of Kotlin LocalReceiptOcrEngine.extractBoxesFromProbMap (connected components)
    bitmap = (prob > 0.30).astype(np.uint8)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(bitmap, connectivity=4)
    scale_x = ow / float(rw)
    scale_y = oh / float(rh)

    boxes = []
    for lbl in range(1, num_labels):
        area = int(stats[lbl, cv2.CC_STAT_AREA])
        if area < 12:
            continue
        x = int(stats[lbl, cv2.CC_STAT_LEFT])
        y = int(stats[lbl, cv2.CC_STAT_TOP])
        bw = int(stats[lbl, cv2.CC_STAT_WIDTH])
        bh = int(stats[lbl, cv2.CC_STAT_HEIGHT])
        if bw < 3 or bh < 3:
            continue
        roi_mask = labels[y:y + bh, x:x + bw] == lbl
        mean_score = float(prob[y:y + bh, x:x + bw][roi_mask].mean())
        if mean_score < 0.45:
            continue

        pad_y = max(2, int(round(bh * 0.32)))
        pad_x = max(3, int(round(min(bw, bh) * 0.38)))
        x1 = max(0, min(ow - 1, int(round(max(0, x - pad_x) * scale_x))))
        y1 = max(0, min(oh - 1, int(round(max(0, y - pad_y) * scale_y))))
        x2 = max(x1 + 1, min(ow, int(round(min(rw, x + bw + pad_x) * scale_x))))
        y2 = max(y1 + 1, min(oh, int(round(min(rh, y + bh + pad_y) * scale_y))))
        boxes.append((x1, y1, x2, y2))

    boxes.sort(key=lambda b: (((b[1] + b[3]) // 2) // 15, (b[0] + b[2]) // 2))
    return boxes


def recognize_crop(rec_sess: ort.InferenceSession, rgb: np.ndarray) -> tuple[str, float]:
    h, w = rgb.shape[:2]
    if h > w * 1.5:
        rgb = cv2.rotate(rgb, cv2.ROTATE_90_CLOCKWISE)
        h, w = rgb.shape[:2]
    ratio = w / float(max(h, 1))
    raw_w = int(round(64 * ratio))
    target_w = max(32, min(1600, ((raw_w + 3) // 4) * 4))

    resized = cv2.resize(rgb, (target_w, 64), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    tensor = (resized * (2.0 / 255.0) - 1.0).transpose((2, 0, 1))[None, ...]

    in_name = rec_sess.get_inputs()[0].name
    logits = rec_sess.run(None, {in_name: tensor})[0]
    if logits.ndim == 3:
        logits = logits[0] if logits.shape[0] == 1 else logits[:, 0, :]

    idxs = logits.argmax(axis=-1)
    out = []
    confs = []
    prev = -1
    for t, idx in enumerate(idxs):
        idx = int(idx)
        if idx != 0 and idx != prev and (idx - 1) < len(VOCAB):
            out.append(VOCAB[idx - 1])
            row = logits[t]
            m = float(row.max())
            exps = np.exp(row - m)
            confs.append(float(1.0 / exps.sum()))
        prev = idx
    text = unicodedata.normalize("NFC", "".join(out).strip())
    conf = float(sum(confs) / len(confs)) if confs else 0.0
    return text, conf


# ---- orientation handling (mirror of LocalReceiptOcrEngine.chooseRotation) ----
ROT_MIN_BOXES = 3          # need at least this many boxes for the tall-box test
ROT_TALL_RATIO = 1.2       # a box is "tall" when height > 1.2 * width
ROT_TALL_FRACTION = 0.5    # image is sideways when >= 50% of the boxes are tall
ROT_SCORE_BOXES = 6        # score an orientation on the 6 longest boxes
ROT_UPRIGHT_TRIGGER = 0.80 # upright path: only test 180 deg when the char-weighted confidence of those boxes is below this
ROT_FLIP_MARGIN = 0.15     # ... and flip only when the 180 deg score beats the original by this margin

_CROP_ROT = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


def is_sideways(boxes: list[tuple[int, int, int, int]]) -> bool:
    if len(boxes) < ROT_MIN_BOXES:
        return False
    tall = sum(1 for x1, y1, x2, y2 in boxes if (y2 - y1) > ROT_TALL_RATIO * (x2 - x1))
    return tall >= ROT_TALL_FRACTION * len(boxes)


def longest_boxes(boxes, tall_only: bool = False):
    cand = [b for b in boxes if (not tall_only) or (b[3] - b[1]) > (b[2] - b[0])]
    cand.sort(key=lambda b: -max(b[2] - b[0], b[3] - b[1]))
    return cand[:ROT_SCORE_BOXES]


def weighted_conf(results: list[tuple[str, float]]) -> float:
    """Character-weighted mean recognizer confidence (empty results are ignored)."""
    num = 0.0
    den = 0
    for text, conf in results:
        n = len(text)
        if n > 0:
            num += conf * n
            den += n
    return num / den if den else 0.0


def score_orientation(rec_sess, rgb: np.ndarray, boxes, degrees: int) -> float:
    ih, iw = rgb.shape[:2]
    results = []
    for x1, y1, x2, y2 in longest_boxes(boxes, tall_only=degrees in (90, 270)):
        crop = rgb[y1:y2, x1:x2]
        if crop.shape[0] < 3 or crop.shape[1] < 3:
            continue
        results.append(recognize_crop(rec_sess, cv2.rotate(crop, _CROP_ROT[degrees])))
    return weighted_conf(results)


def recognize_boxes(rec_sess, rgb: np.ndarray, boxes):
    """Returns (lines, per-box (text, conf) aligned with boxes; empty text for skipped boxes)."""
    lines = []
    per_box = []
    for x1, y1, x2, y2 in boxes:
        crop = rgb[y1:y2, x1:x2]
        if crop.shape[0] < 3 or crop.shape[1] < 3:
            per_box.append(("", 0.0))
            continue
        txt, conf = recognize_crop(rec_sess, crop)
        per_box.append((txt, conf))
        if txt:
            lines.append({"text": txt, "confidence": round(conf, 4), "x1": float(x1), "y1": float(y1), "x2": float(x2), "y2": float(y2)})
    return lines, per_box


def rotate_image(img: np.ndarray, degrees: int) -> np.ndarray:
    return img if degrees == 0 else cv2.rotate(img, _CROP_ROT[degrees])


def run_ocr(det_sess, rec_sess, bgr: np.ndarray, auto_rotate: bool) -> dict:
    """Detector + recognizer on one image. With auto_rotate, first decides a clockwise rotation (0/90/180/270)."""
    det_ms = 0.0
    rec_ms = 0.0
    rotation = 0
    t0 = time.perf_counter()
    boxes = detect_boxes(det_sess, bgr)
    det_ms += time.perf_counter() - t0
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    lines = None
    per_box = None
    if auto_rotate and boxes:
        t1 = time.perf_counter()
        if is_sideways(boxes):
            s90 = score_orientation(rec_sess, rgb, boxes, 90)
            s270 = score_orientation(rec_sess, rgb, boxes, 270)
            rotation = 90 if s90 >= s270 else 270
        else:
            lines, per_box = recognize_boxes(rec_sess, rgb, boxes)
            top = longest_boxes(boxes)
            q0 = weighted_conf([per_box[boxes.index(b)] for b in top])
            if q0 < ROT_UPRIGHT_TRIGGER:
                q180 = score_orientation(rec_sess, rgb, boxes, 180)
                if q180 >= q0 + ROT_FLIP_MARGIN:
                    rotation = 180
        rec_ms += time.perf_counter() - t1
        if rotation != 0:
            bgr = rotate_image(bgr, rotation)
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            t0 = time.perf_counter()
            boxes = detect_boxes(det_sess, bgr)
            det_ms += time.perf_counter() - t0
            lines = None
    if lines is None:
        t1 = time.perf_counter()
        lines, _ = recognize_boxes(rec_sess, rgb, boxes)
        rec_ms += time.perf_counter() - t1
    oh, ow = bgr.shape[:2]
    out = {"imageWidth": ow, "imageHeight": oh, "detMs": int(round(det_ms * 1000)), "recMs": int(round(rec_ms * 1000)), "lines": lines}
    out["totalMs"] = out["detMs"] + out["recMs"]
    if auto_rotate:
        out["rotation"] = rotation
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--det", required=True)
    ap.add_argument("--rec", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ids", help="text file with one image file name per line (default: all images in --images)")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--det-max-side", type=float, default=960.0, help="detector input long-side limit (app uses 960)")
    ap.add_argument("--name", default="ppocrv6_tiny_det+viesvtr")
    ap.add_argument("--auto-rotate", action="store_true", help="detect sideways / upside-down receipts and rotate them upright (default off)")
    args = ap.parse_args()

    global DET_MAX_SIDE
    DET_MAX_SIDE = args.det_max_side
    si, sn = (int(x) for x in args.shard.split("/"))
    img_dir = Path(args.images)
    ids = (
        [l.strip() for l in Path(args.ids).read_text().splitlines() if l.strip()]
        if args.ids
        else sorted(p.name for p in img_dir.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    )
    ids = [x for k, x in enumerate(ids) if k % sn == si]
    out_path = Path(args.out)
    done = set()
    if out_path.exists():
        for l in out_path.read_text(encoding="utf-8").splitlines():
            if l.strip():
                done.add(json.loads(l)["image_id"])
    det_sess = make_session(Path(args.det), args.threads)
    rec_sess = make_session(Path(args.rec), args.threads)
    todo = [x for x in ids if x not in done]
    print(f"shard {si}/{sn}: {len(todo)} to do ({len(done)} done)", flush=True)
    with out_path.open("a", encoding="utf-8") as fh:
        for n, iid in enumerate(todo, 1):
            bgr = cv2.imread(str(img_dir / iid))
            if bgr is None:
                continue
            ocr = run_ocr(det_sess, rec_sess, bgr, args.auto_rotate)
            ocr["modelName"] = args.name
            fh.write(json.dumps({"image_id": iid, "ocr": ocr}, ensure_ascii=False) + "\n")
            fh.flush()
            if n % 50 == 0:
                print(f"  {n}/{len(todo)}", flush=True)


if __name__ == "__main__":
    main()

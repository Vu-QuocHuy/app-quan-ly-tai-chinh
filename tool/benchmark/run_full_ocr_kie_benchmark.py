#!/usr/bin/env python3
"""
Full-Dataset Offline OCR + KIE Benchmark on Local CPU (3 threads):
  1. Live End-to-End ONNX Timing (Det + Rec + KIE INT8) on 200 stratified POS receipts
     (100 MC-OCR + 100 UIT POS) using the exact production assets in
     android/app/src/main/assets/ocr/.
  2. Full-Dataset KIE INT8 inference across ALL 1,405 labeled receipts
     (942 MC-OCR dev + 213 MC-OCR locked_test + 250 UIT [241 POS + 9 non-POS]),
     exporting kieProbs-enriched JSONLs for exact Dart ReceiptFieldExtractor
     evaluation via tool/eval_fields_test.dart.
"""

import json
import os
import platform
import random
import re
import sys
import time
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "3"
os.environ["MKL_NUM_THREADS"] = "3"
os.environ["OPENBLAS_NUM_THREADS"] = "3"

import cv2
import numpy as np
import onnxruntime as ort

ROOT = Path("/home/vuquochuy/Project/Android-Improve")
sys.path.insert(0, str(ROOT / "tool"))
import ocr_mirror_dump as om  # noqa: E402

OCR_DIR = ROOT / "android/app/src/main/assets/ocr"
DATA_DIR = ROOT / "tool/kaggle_layout_kie/dataset"
TRAIN_IMAGES = ROOT / "train_images"
UIT_IMAGES = ROOT / "artifacts/ocr4/uit_train"
OUT_TMP = Path("/tmp/ocr_kie_bench")
OUT_TMP.mkdir(parents=True, exist_ok=True)
OUT_JSON = ROOT / "artifacts/full_ocr_kie_timing.json"

INTRA_THREADS = 3
MAX_SEQ_LEN = 512
SEED = 42

with open(OCR_DIR / "layout_kie_vocab.json", encoding="utf-8") as fh:
    PV = json.load(fh)
TOK2ID = PV["token2id"]
SP = PV["special_ids"]
CLS_ID, SEP_ID, PAD_ID, UNK_ID = SP["cls"], SP["sep"], SP["pad"], SP["unk"]


def encode_sp_greedy(text: str):
    if not text:
        return []
    s = "\u2581" + re.sub(r"\s+", "\u2581", text.strip())
    ids = []
    i, n = 0, len(s)
    while i < n:
        end = min(n, i + 14)
        matched = None
        while end > i:
            sub = s[i:end]
            if sub in TOK2ID:
                matched = TOK2ID[sub]
                break
            end -= 1
        if matched is not None:
            ids.append(matched)
            i = end
        else:
            ids.append(UNK_ID)
            i += 1
    return ids


def sort_reading_order(boxes: list[dict]) -> list[dict]:
    if len(boxes) <= 1:
        return boxes
    by_y = sorted(boxes, key=lambda b: ((b["y1"] + b["y2"]) * 0.5, b["x1"]))
    rows = []
    for b in by_y:
        byc = (b["y1"] + b["y2"]) * 0.5
        bh = max(1.0, abs(b["y2"] - b["y1"]))
        placed = False
        for row in rows:
            ref = row[-1]
            ryc = (ref["y1"] + ref["y2"]) * 0.5
            rh = max(1.0, abs(ref["y2"] - ref["y1"]))
            if abs(byc - ryc) <= 0.55 * min(bh, rh):
                inter = max(0.0, min(ref["x2"], b["x2"]) - max(ref["x1"], b["x1"]))
                min_w = max(1.0, min(abs(ref["x2"] - ref["x1"]), abs(b["x2"] - b["x1"])))
                if inter / min_w < 0.30:
                    row.append(b)
                    placed = True
                    break
        if not placed:
            rows.append([b])
    out = []
    for row in rows:
        row.sort(key=lambda b: b["x1"])
        out.extend(row)
    return out


def softmax(logits: np.ndarray) -> np.ndarray:
    m = logits.max(axis=-1, keepdims=True)
    e = np.exp(logits - m)
    return e / e.sum(axis=-1, keepdims=True)


def run_kie_on_ocr(kie_sess: ort.InferenceSession, ocr: dict) -> tuple[list[dict], float]:
    lines = [l for l in ocr.get("lines", []) if (l.get("text") or "").strip()]
    if not lines:
        return lines, 0.0
    ordered = sort_reading_order(lines)
    w = max(1.0, float(ocr.get("imageWidth") or max(l["x2"] for l in ordered)))
    h = max(1.0, float(ocr.get("imageHeight") or max(l["y2"] for l in ordered)))

    seq_ids = [CLS_ID]
    seq_bbox = [[0, 0, 0, 0]]
    seq_box_idx = [-1]

    for b_idx, l in enumerate(ordered):
        tids = encode_sp_greedy(l["text"])
        if not tids:
            continue
        bx = [
            int(np.clip(round(l["x1"] / w * 1000.0), 0, 1000)),
            int(np.clip(round(l["y1"] / h * 1000.0), 0, 1000)),
            int(np.clip(round(l["x2"] / w * 1000.0), 0, 1000)),
            int(np.clip(round(l["y2"] / h * 1000.0), 0, 1000)),
        ]
        for tid in tids:
            seq_ids.append(tid)
            seq_bbox.append(bx)
            seq_box_idx.append(b_idx)

    if len(seq_ids) > MAX_SEQ_LEN - 1:
        half = (MAX_SEQ_LEN - 2) // 2
        tail = (MAX_SEQ_LEN - 2) - half
        seq_ids = [CLS_ID] + seq_ids[1 : 1 + half] + seq_ids[-tail:]
        seq_bbox = [[0, 0, 0, 0]] + seq_bbox[1 : 1 + half] + seq_bbox[-tail:]
        seq_box_idx = [-1] + seq_box_idx[1 : 1 + half] + seq_box_idx[-tail:]

    seq_ids.append(SEP_ID)
    seq_bbox.append([1000, 1000, 1000, 1000])
    seq_box_idx.append(-1)

    t0 = time.perf_counter()
    in_ids = np.array([seq_ids], dtype=np.int64)
    in_mask = np.ones_like(in_ids, dtype=np.int64)
    in_bbox = np.array([seq_bbox], dtype=np.int64)
    logits = kie_sess.run(None, {"input_ids": in_ids, "attention_mask": in_mask, "bbox": in_bbox})[0][0]
    kie_ms = (time.perf_counter() - t0) * 1000.0

    probs = softmax(logits.astype(np.float64))
    box_acc = np.zeros((len(ordered), 6), dtype=np.float64)
    box_cnt = np.zeros(len(ordered), dtype=np.int32)
    for tok_i, b_idx in enumerate(seq_box_idx):
        if b_idx >= 0:
            box_acc[b_idx] += probs[tok_i]
            box_cnt[b_idx] += 1

    out_lines = []
    for b_idx, l in enumerate(ordered):
        nl = dict(l)
        if box_cnt[b_idx] > 0:
            p = (box_acc[b_idx] / box_cnt[b_idx]).tolist()
        else:
            p = [1.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        nl["kieProbs"] = [round(float(v), 5) for v in p]
        out_lines.append(nl)
    return out_lines, kie_ms


def run_live_e2e_timing(det_sess, rec_sess, kie_sess):
    with open(ROOT / "artifacts/ocr4/uit_pos_ids.json", encoding="utf-8") as fh:
        uit_pos = set(json.load(fh)["uit_pos"])

    mc_imgs = sorted(TRAIN_IMAGES.glob("*.jpg"))
    uit_imgs = sorted(p for p in UIT_IMAGES.glob("*.jpg") if p.name in uit_pos)
    rng = random.Random(SEED)
    if len(mc_imgs) < 100 or len(uit_imgs) < 100:
        raise ValueError(f"Need 100 images per set, found {len(mc_imgs)} in {TRAIN_IMAGES} and {len(uit_imgs)} in {UIT_IMAGES}")
    mc_sample = rng.sample(mc_imgs, 100)
    uit_sample = rng.sample(uit_imgs, 100)
    sample = [("mcocr", p) for p in mc_sample] + [("uit_pos", p) for p in uit_sample]

    # Warmup
    bgr0 = cv2.imread(str(sample[0][1]))
    b0 = om.detect_boxes(det_sess, bgr0)
    if b0:
        x1, y1, x2, y2 = b0[0]
        om.recognize_crop(rec_sess, cv2.cvtColor(bgr0[y1:y2, x1:x2], cv2.COLOR_BGR2RGB))

    det_ms_list, rec_ms_list, kie_ms_list, tot_ms_list, boxes_list = [], [], [], [], []
    per_ds = {"mcocr": [], "uit_pos": []}

    t_all = time.perf_counter()
    for i, (ds, img_path) in enumerate(sample, 1):
        bgr = cv2.imread(str(img_path))
        if bgr is None:
            continue
        oh, ow = bgr.shape[:2]
        t0 = time.perf_counter()
        boxes = om.detect_boxes(det_sess, bgr)
        t1 = time.perf_counter()
        lines = []
        for (x1, y1, x2, y2) in boxes:
            crop = cv2.cvtColor(bgr[y1:y2, x1:x2], cv2.COLOR_BGR2RGB)
            txt, conf = om.recognize_crop(rec_sess, crop)
            if txt.strip():
                lines.append({"text": txt, "confidence": conf, "x1": x1, "y1": y1, "x2": x2, "y2": y2})
        t2 = time.perf_counter()
        _, kie_ms = run_kie_on_ocr(kie_sess, {"imageWidth": ow, "imageHeight": oh, "lines": lines})
        det_ms = (t1 - t0) * 1000.0
        rec_ms = (t2 - t1) * 1000.0
        tot_ms = det_ms + rec_ms + kie_ms

        det_ms_list.append(det_ms)
        rec_ms_list.append(rec_ms)
        kie_ms_list.append(kie_ms)
        tot_ms_list.append(tot_ms)
        boxes_list.append(len(lines))
        per_ds[ds].append(tot_ms)

        if i % 50 == 0 or i == len(sample):
            print(f"  [LIVE E2E] {i}/{len(sample)} ({time.perf_counter()-t_all:.1f}s) | "
                  f"p50={np.percentile(tot_ms_list, 50):.0f}ms", flush=True)

    return {
        "n_images": len(tot_ms_list),
        "mcocr_n": len(per_ds["mcocr"]),
        "uit_pos_n": len(per_ds["uit_pos"]),
        "boxes_mean": round(float(np.mean(boxes_list)), 1),
        "det_mean_ms": round(float(np.mean(det_ms_list)), 1),
        "det_p50_ms": round(float(np.percentile(det_ms_list, 50)), 1),
        "det_p95_ms": round(float(np.percentile(det_ms_list, 95)), 1),
        "rec_mean_ms": round(float(np.mean(rec_ms_list)), 1),
        "rec_p50_ms": round(float(np.percentile(rec_ms_list, 50)), 1),
        "rec_p95_ms": round(float(np.percentile(rec_ms_list, 95)), 1),
        "kie_mean_ms": round(float(np.mean(kie_ms_list)), 1),
        "kie_p50_ms": round(float(np.percentile(kie_ms_list, 50)), 1),
        "kie_p95_ms": round(float(np.percentile(kie_ms_list, 95)), 1),
        "total_mean_ms": round(float(np.mean(tot_ms_list)), 1),
        "total_p50_ms": round(float(np.percentile(tot_ms_list, 50)), 1),
        "total_p95_ms": round(float(np.percentile(tot_ms_list, 95)), 1),
    }


def enrich_dump_with_kie(kie_sess, in_jsonl: Path, out_jsonl: Path) -> tuple[int, list[float]]:
    kie_times = []
    count = 0
    with open(in_jsonl, encoding="utf-8") as fi, open(out_jsonl, "w", encoding="utf-8") as fo:
        for line in fi:
            if not line.strip():
                continue
            row = json.loads(line)
            ocr = row["ocr"]
            enriched_lines, kms = run_kie_on_ocr(kie_sess, ocr)
            ocr["lines"] = enriched_lines
            ocr["kieMs"] = int(round(kms))
            kie_times.append(kms)
            fo.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    return count, kie_times


def main():
    det_sess = om.make_session(OCR_DIR / "ppocrv6_tiny_det.onnx", threads=INTRA_THREADS)
    rec_sess = om.make_session(OCR_DIR / "viesvtr_int8_static.onnx", threads=INTRA_THREADS)
    kie_sess = om.make_session(OCR_DIR / "layout_kie_int8.onnx", threads=INTRA_THREADS)

    print("[1/2] Live E2E ONNX Timing (200 stratified POS receipts)...", flush=True)
    e2e_timing = run_live_e2e_timing(det_sess, rec_sess, kie_sess)

    print("[2/2] Running KIE INT8 across all 1,405 labeled receipts...", flush=True)
    all_kie_ms = []
    counts = {}
    for name, src in [
        ("mcocr_dev_kie.jsonl", DATA_DIR / "dev_full_autorot.jsonl"),
        ("mcocr_locked_kie.jsonl", DATA_DIR / "locked_autorot_int8_orig.jsonl"),
        ("uit_all_kie.jsonl", DATA_DIR / "uit_autorot_int8_orig.jsonl"),
    ]:
        n, kms = enrich_dump_with_kie(kie_sess, src, OUT_TMP / name)
        counts[name] = n
        all_kie_ms.extend(kms)
        print(f"  {name}: n={n}, KIE p50={np.percentile(kms, 50):.1f}ms", flush=True)

    # Combine MC-OCR dev + locked = 1155 full MC-OCR
    with open(OUT_TMP / "mcocr_full_kie.jsonl", "w", encoding="utf-8") as fo:
        for part in ("mcocr_dev_kie.jsonl", "mcocr_locked_kie.jsonl"):
            fo.write((OUT_TMP / part).read_text(encoding="utf-8"))

    # Also copy non-KIE dumps for Rule v17 comparison on MC-OCR full
    with open(OUT_TMP / "mcocr_full_rule.jsonl", "w", encoding="utf-8") as fo:
        for src in (DATA_DIR / "dev_full_autorot.jsonl", DATA_DIR / "locked_autorot_int8_orig.jsonl"):
            fo.write(src.read_text(encoding="utf-8"))

    summary = {
        "system": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "ort_version": ort.__version__,
            "ort_providers": ort.get_available_providers(),
            "intra_op_threads": INTRA_THREADS,
            "models": ["ppocrv6_tiny_det.onnx", "viesvtr_int8_static.onnx", "layout_kie_int8.onnx"],
        },
        "live_e2e_timing_200": e2e_timing,
        "full_kie_counts": counts,
        "full_kie_latency_ms": {
            "n": len(all_kie_ms),
            "mean": round(float(np.mean(all_kie_ms)), 2),
            "p50": round(float(np.percentile(all_kie_ms, 50)), 2),
            "p95": round(float(np.percentile(all_kie_ms, 95)), 2),
        },
    }
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
    print(f"[SAVED] {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()

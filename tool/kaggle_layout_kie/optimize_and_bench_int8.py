#!/usr/bin/env python3
"""
Local 3-Core Graph Optimization & True ~15 MB INT8 Quantization Benchmark
for Layout-mMiniLM v2 Vietnamese Receipt KIE.

Compares on fixed rotation + X-overlap reading-order GT evaluation:
  - FP32 (orig 60.55 MB) vs FP32-Opt (Transformer fused Attention/LayerNorm/Gelu)
  - FP16 (orig 30.38 MB) vs FP16-Opt
  - INT8 (old 30.27 MB MatMul-only)
  - INT8 Full-15MB candidates (MatMul + Gemm + Gather + Attention):
      * QUInt8 + per_channel=True (unfused & fused)
      * QInt8 + per_channel=True + reduce_range=True (unfused & fused)
      * Static QDQ calibrated on 150 dev receipts
"""

import os
os.environ["OMP_NUM_THREADS"] = "3"
os.environ["MKL_NUM_THREADS"] = "3"
os.environ["OPENBLAS_NUM_THREADS"] = "3"

import json
import re
import shutil
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnxruntime.quantization import (
    CalibrationDataReader,
    QuantFormat,
    QuantType,
    quantize_dynamic,
    quantize_static,
)

try:
    from onnxruntime.transformers.optimizer import optimize_model
except Exception as e:
    optimize_model = None
    print(f"[WARN] onnxruntime.transformers.optimizer unavailable: {e}", flush=True)

ROOT = Path("/home/vuquochuy/Project/Android-Improve")
OUT_ORIG = ROOT / "artifacts/layout_kie_v2/layout_kie_out"
OPT_DIR = ROOT / "artifacts/layout_kie_v2/optimized"
OPT_DIR.mkdir(parents=True, exist_ok=True)

DATA_DIR = ROOT / "tool/kaggle_layout_kie/dataset"
FP32_ORIG = OUT_ORIG / "layout_kie_fp32.onnx"
FP16_ORIG = OUT_ORIG / "layout_kie_fp16.onnx"
INT8_ORIG = OUT_ORIG / "layout_kie_int8.onnx"
VOCAB_JSON = OUT_ORIG / "pruned_vocab.json"

# ---------------------------------------------------------------------------
# 1. Greedy SentencePiece tokenizer from pruned_vocab.json
# ---------------------------------------------------------------------------
with open(VOCAB_JSON, encoding="utf-8") as fh:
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

# ---------------------------------------------------------------------------
# 2. Normalization, Parsers, Fixed Reading Order & Rotated GT Address
# ---------------------------------------------------------------------------
def strip_vi_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfkd if unicodedata.category(ch) != "Mn")

def norm_text(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", strip_vi_accents(s or "").lower()).strip()

def levenshtein(x: str, y: str) -> int:
    if len(x) < len(y):
        x, y = y, x
    prev = list(range(len(y) + 1))
    for i, cx in enumerate(x, 1):
        cur = [i] + [0] * len(y)
        for j, cy in enumerate(y, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (0 if cx == cy else 1))
        prev = cur
    return prev[-1]

def text_sim(a: str, b: str) -> float:
    x, y = norm_text(a), norm_text(b)
    if not x and not y:
        return 1.0
    if not x or not y:
        return 0.0
    return 1.0 - levenshtein(x, y) / max(len(x), len(y))

AMOUNT_RE = re.compile(
    r"(?<!\d)(\d{1,3}(?:[.,\s]\d{3})+|\d{4,9})(?:[.,]00)?(?=\s*(?:d|đ|vnd|vnđ)?(?:\D|$))",
    re.IGNORECASE,
)

def extract_vnd_amounts(text: str):
    if not text:
        return []
    cleaned = re.sub(r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b", " ", text)
    cleaned = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", " ", cleaned)
    cleaned = re.sub(r"\b0\d{8,10}\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{10,}\b", " ", cleaned)
    vals = []
    for m in AMOUNT_RE.finditer(cleaned):
        raw = m.group(1)
        digits = re.sub(r"[^\d]", "", raw)
        if not digits or len(digits) > 9:
            continue
        v = int(digits)
        if 1000 <= v <= 500_000_000:
            if 1990 <= v <= 2035 and not any(c in raw for c in "., "):
                continue
            vals.append(v)
    return vals

def _valid_date(y, mo, d):
    if not (2000 <= y <= 2035 and 1 <= mo <= 12 and 1 <= d <= 31):
        return ""
    if mo in (4, 6, 9, 11) and d > 30:
        return ""
    if mo == 2 and d > 29:
        return ""
    return f"{y:04d}-{mo:02d}-{d:02d}"

DATE_P_DMY4 = re.compile(r"(?<!\d)(\d{1,2})\s*[/\-.:,]\s*(\d{1,2})\s*[/\-.:,]\s*(20\d{2}|19\d{2})")
DATE_P_YMD4 = re.compile(r"(?<!\d)(20\d{2}|19\d{2})\s*[/\-.:,]\s*(\d{1,2})\s*[/\-.:,]\s*(\d{1,2})(?!\d)")
DATE_P_DMY2 = re.compile(r"(?<!\d)(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{2})(?!\d)")
DATE_P_VN = re.compile(r"ngay\s*(\d{1,2})\s*thang\s*(\d{1,2})\s*nam\s*(20\d{2}|19\d{2}|\d{2})")
DATE_P_SLASH1 = re.compile(r"(?<!\d)(\d{2})1(\d{2})\s*[/\-.]\s*(20\d{2})")

def parse_date_iso(text: str):
    if not text:
        return ""
    for m in DATE_P_DMY4.finditer(text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        res = _valid_date(y, mo, d) or _valid_date(y, d, mo)
        if res:
            return res
    for m in DATE_P_YMD4.finditer(text):
        res = _valid_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if res:
            return res
    m = DATE_P_VN.search(norm_text(text))
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        res = _valid_date(y + 2000 if y < 100 else y, mo, d)
        if res:
            return res
    for m in DATE_P_DMY2.finditer(text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3)) + 2000
        res = _valid_date(y, mo, d) or _valid_date(y, d, mo)
        if res:
            return res
    for m in DATE_P_SLASH1.finditer(text):
        res = _valid_date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if res:
            return res
    return ""

TOTAL_POS_KW = (
    "tong cong", "tong tien", "thanh toan", "phai tra", "khach phai tra",
    "tong thanh toan", "tien thanh toan", "tong hoa don", "total", "grand total",
    "cong tien", "so tien phai tra", "can thanh toan", "tong so tien",
)
TOTAL_NEG_KW = (
    "khach dua", "tien khach dua", "tien mat", "tien thua", "tra lai",
    "thoi lai", "change", "cash", "chiet khau", "giam gia", "khuyen mai",
    "discount", "diem tich", "tich luy", "tien thue", "vat", "thue gtgt",
)

def x_overlap_ratio(a, b):
    ax1, ax2 = float(a["x1"]), float(a["x2"])
    bx1, bx2 = float(b["x1"]), float(b["x2"])
    inter = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    min_w = max(1.0, min(ax2 - ax1, bx2 - bx1))
    return inter / min_w

def sort_reading_order_v2(lines):
    if not lines:
        return []
    heights = [max(1.0, float(l["y2"]) - float(l["y1"])) for l in lines]
    th = max(6.0, 0.50 * float(np.median(heights)))
    indexed = sorted([
        (0.5 * (float(l["y1"]) + float(l["y2"])), float(l["x1"]), i, l)
        for i, l in enumerate(lines)
    ])
    rows = []
    for item in indexed:
        if rows and abs(item[0] - rows[-1][0]) <= th and all(
            x_overlap_ratio(item[3], prev[3]) < 0.30 for prev in rows[-1][1]
        ):
            rows[-1][1].append(item)
            rows[-1][0] = sum(x[0] for x in rows[-1][1]) / len(rows[-1][1])
        else:
            rows.append([item[0], [item]])
    out = []
    for _, items in rows:
        items.sort(key=lambda t: t[1])
        out.extend(t[3] for t in items)
    return out

def seg_to_bbox(seg):
    if not seg or not seg[0] or len(seg[0]) < 4:
        return None
    pts = seg[0]
    xs = [float(pts[i]) for i in range(0, len(pts) - 1, 2)]
    ys = [float(pts[i + 1]) for i in range(0, len(pts) - 1, 2)]
    return (min(xs), min(ys), max(xs), max(ys))

def rotate_bbox(box, rot, w_rot, h_rot):
    x1, y1, x2, y2 = box
    if rot == 0:
        return (x1, y1, x2, y2)
    if rot == 90:
        nx1, nx2 = w_rot - y2, w_rot - y1
        return (min(nx1, nx2), min(x1, x2), max(nx1, nx2), max(x1, x2))
    if rot == 180:
        nx1, nx2 = w_rot - x2, w_rot - x1
        ny1, ny2 = h_rot - y2, h_rot - y1
        return (min(nx1, nx2), min(ny1, ny2), max(nx1, nx2), max(ny1, ny2))
    if rot == 270:
        ny1, ny2 = h_rot - x2, h_rot - x1
        return (min(y1, y2), min(ny1, ny2), max(y1, y2), max(ny1, ny2))
    return box

def gt_address_v2(gt_rec, ocr_rec):
    ocr = ocr_rec["ocr"]
    rot = int(ocr.get("rotation", 0)) % 360
    w = float(ocr.get("imageWidth", 1000))
    h = float(ocr.get("imageHeight", 1000))
    boxes = []
    for l in gt_rec.get("lines", []):
        if l.get("label") != "ADDRESS":
            continue
        bb = seg_to_bbox(l.get("segmentation"))
        if bb is None:
            continue
        rbb = rotate_bbox(bb, rot, w, h)
        boxes.append({
            "x1": rbb[0], "y1": rbb[1], "x2": rbb[2], "y2": rbb[3],
            "text": str(l.get("text", "")).strip(),
        })
    return " ".join(b["text"] for b in sort_reading_order_v2(boxes))

def encode_receipt(ocr_rec):
    ocr = ocr_rec["ocr"]
    w = max(1.0, float(ocr.get("imageWidth", 1000)))
    h = max(1.0, float(ocr.get("imageHeight", 1000)))
    lines = sort_reading_order_v2(ocr.get("lines", []))
    boxes_norm, all_ids, all_bb, all_bid = [], [], [], []
    for bi, l in enumerate(lines):
        x1 = int(np.clip(round(float(l["x1"]) / w * 1000.0), 0, 1000))
        y1 = int(np.clip(round(float(l["y1"]) / h * 1000.0), 0, 1000))
        x2 = int(np.clip(round(float(l["x2"]) / w * 1000.0), 0, 1000))
        y2 = int(np.clip(round(float(l["y2"]) / h * 1000.0), 0, 1000))
        bb = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
        boxes_norm.append(bb)
        tids = encode_sp_greedy(str(l.get("text", "")).strip())
        if tids:
            all_ids.extend(tids)
            all_bb.extend([bb] * len(tids))
            all_bid.extend([bi] * len(tids))
    if len(all_ids) > 510:
        all_ids = all_ids[:240] + all_ids[-270:]
        all_bb = all_bb[:240] + all_bb[-270:]
        all_bid = all_bid[:240] + all_bid[-270:]
    input_ids = [CLS_ID] + all_ids + [SEP_ID]
    bbox = [(0, 0, 0, 0)] + all_bb + [(1000, 1000, 1000, 1000)]
    box_ids = [-1] + all_bid + [-1]
    return lines, boxes_norm, input_ids, bbox, box_ids

def decode_4_fields_hybrid(lines, boxes_norm, box_probs):
    n = len(lines)
    if n == 0:
        return {"seller": "", "address": "", "date": "", "total": 0, "total_conf": "none"}

    sidx = [i for i in range(n) if box_probs[i, 1] >= 0.40 or (np.argmax(box_probs[i]) == 1 and box_probs[i, 1] >= 0.25)]
    if not sidx and np.max(box_probs[:, 1]) >= 0.15:
        sidx = [int(np.argmax(box_probs[:, 1]))]
    seller = " ".join(str(lines[i].get("text", "")).strip() for i in sidx).strip()

    aidx = [i for i in range(n) if box_probs[i, 2] >= 0.40 or (np.argmax(box_probs[i]) == 2 and box_probs[i, 2] >= 0.25)]
    address = " ".join(str(lines[i].get("text", "")).strip() for i in aidx).strip()

    pred_date = ""
    for i in np.argsort(-box_probs[:, 3]):
        d = parse_date_iso(str(lines[i].get("text", "")))
        if d:
            pred_date = d
            break

    nlines = [norm_text(str(l.get("text", ""))) for l in lines]
    key_boxes = [(i, boxes_norm[i], float(box_probs[i, 4])) for i in range(n) if box_probs[i, 4] >= 0.20]
    best_total, best_score = 0, -999.0
    for i in range(n):
        vals = extract_vnd_amounts(str(lines[i].get("text", "")))
        if not vals:
            continue
        x1, y1, x2, y2 = boxes_norm[i]
        yc = 0.5 * (y1 + y2)
        kb = max(
            [0.40 * kp for ki, (kx1, ky1, kx2, ky2), kp in key_boxes if abs(yc - 0.5 * (ky1 + ky2)) <= 38 and x1 >= kx1 - 25],
            default=0.0,
        )
        rnt = " ".join(
            [nlines[i]] + [
                nlines[j]
                for j in range(n)
                if j != i and abs(yc - 0.5 * (boxes_norm[j][1] + boxes_norm[j][3])) <= 32 and boxes_norm[j][0] <= x1 + 20
            ]
        )
        pk = any(k in rnt for k in TOTAL_POS_KW)
        nk = any(k in rnt for k in TOTAL_NEG_KW)
        score = float(box_probs[i, 5]) + kb + (0.15 if pk else 0.0) - (0.35 if (nk and not pk) else 0.0)
        if score > best_score:
            best_score = score
            best_total = vals[-1]

    if best_total == 0:
        conf = "none"
    elif best_score >= 0.75:
        conf = "high"
    elif best_score >= 0.40:
        conf = "medium"
    else:
        conf = "low"
    return {"seller": seller, "address": address, "date": pred_date, "total": best_total, "total_conf": conf}

# ---------------------------------------------------------------------------
# 3. Load Datasets
# ---------------------------------------------------------------------------
def load_jsonl_map(p):
    res = {}
    with open(p, encoding="utf-8") as fh:
        for l in fh:
            if l.strip():
                obj = json.loads(l)
                res[obj["image_id"]] = obj
    return res

mcocr_gt = load_jsonl_map(DATA_DIR / "split.jsonl")
uit_gt = load_jsonl_map(DATA_DIR / "uit_gt.jsonl")
dev_dumps = load_jsonl_map(DATA_DIR / "dev_full_autorot.jsonl")
locked_dumps = load_jsonl_map(DATA_DIR / "locked_autorot_int8_orig.jsonl")
uit_dumps = load_jsonl_map(DATA_DIR / "uit_autorot_int8_orig.jsonl")
with open(DATA_DIR / "split4.json", encoding="utf-8") as fh:
    split4 = json.load(fh)
with open(DATA_DIR / "uit_pos_ids.json", encoding="utf-8") as fh:
    uit_pos_ids = json.load(fh)

locked_ids = sorted(locked_dumps.keys())
uit_locked_ids = sorted([i for i in split4["uit_locked"] if i in uit_dumps and i in uit_gt])
uit_locked_pos_ids = sorted([i for i in uit_locked_ids if i in set(uit_pos_ids["uit_pos_chains"])])

# Pre-encode evaluation sets once so benchmark measures pure ONNX Runtime speed
PRE_MC = [(img_id, encode_receipt(locked_dumps[img_id]), mcocr_gt[img_id], locked_dumps[img_id]) for img_id in locked_ids]
PRE_UIT_POS = [(img_id, encode_receipt(uit_dumps[img_id]), uit_gt[img_id], uit_dumps[img_id]) for img_id in uit_locked_pos_ids]
PRE_UIT_ALL = [(img_id, encode_receipt(uit_dumps[img_id]), uit_gt[img_id], uit_dumps[img_id]) for img_id in uit_locked_ids]

def make_session(onnx_path: Path):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    opts.inter_op_num_threads = 1
    return ort.InferenceSession(str(onnx_path), sess_options=opts, providers=["CPUExecutionProvider"])

def eval_onnx_session(sess, pre_list):
    # Warmup 5 runs
    for _, (_, _, input_ids, bbox, _), _, _ in pre_list[:5]:
        inp = np.array([input_ids], dtype=np.int64)
        sess.run(["logits"], {
            "input_ids": inp,
            "attention_mask": np.ones_like(inp),
            "bbox": np.array([bbox], dtype=np.int64),
        })

    stats = {k: [0, 0, 0] for k in ("total", "date", "seller", "seller_lenient", "address")}
    tiers = defaultdict(lambda: [0, 0])
    lat_ms = []

    for img_id, (lines, boxes_norm, input_ids, bbox, box_ids), g, ocr_rec in pre_list:
        inp = np.array([input_ids], dtype=np.int64)
        msk = np.ones_like(inp)
        bbn = np.array([bbox], dtype=np.int64)
        t0 = time.perf_counter()
        logits = sess.run(["logits"], {"input_ids": inp, "attention_mask": msk, "bbox": bbn})[0][0]
        lat_ms.append((time.perf_counter() - t0) * 1000.0)

        ex = np.exp(logits - logits.max(axis=-1, keepdims=True))
        probs = ex / ex.sum(axis=-1, keepdims=True)
        n = len(lines)
        bp = np.zeros((n, 6), dtype=np.float32)
        bc = np.zeros(n, dtype=np.float32)
        for ti, bi in enumerate(box_ids):
            if 0 <= bi < n:
                bp[bi] += probs[ti]
                bc[bi] += 1.0
        for bi in range(n):
            if bc[bi] > 0:
                bp[bi] /= bc[bi]
            else:
                bp[bi, 0] = 1.0

        pred = decode_4_fields_hybrid(lines, boxes_norm, bp)

        gt_tot = g.get("total")
        if gt_tot is not None and int(gt_tot) > 0:
            s = stats["total"]
            s[0] += 1
            if pred["total"] > 0: s[1] += 1
            ok = (pred["total"] == int(gt_tot))
            if ok: s[2] += 1
            tiers[pred["total_conf"]][0] += 1
            if ok: tiers[pred["total_conf"]][1] += 1

        gd = g.get("date") or ""
        if gd:
            s = stats["date"]
            s[0] += 1
            if pred["date"]: s[1] += 1
            if pred["date"] == gd: s[2] += 1

        gs = (g.get("seller") or "").strip()
        if gs:
            s = stats["seller"]
            sl = stats["seller_lenient"]
            s[0] += 1
            sl[0] += 1
            if pred["seller"]:
                s[1] += 1
                sl[1] += 1
            sim = text_sim(pred["seller"], gs)
            if sim >= 0.90: s[2] += 1
            x, y = norm_text(pred["seller"]), norm_text(gs)
            if sim >= 0.75 or (len(x) >= 4 and x in y) or (len(y) >= 4 and y in x):
                sl[2] += 1

        ga = gt_address_v2(g, ocr_rec)
        if ga:
            s = stats["address"]
            s[0] += 1
            if pred["address"]: s[1] += 1
            if text_sim(pred["address"], ga) >= 0.80: s[2] += 1

    out = {}
    for k, (n, ans, cor) in stats.items():
        out[k] = {
            "n": n, "answered": ans, "correct": cor,
            "accuracy_pct": round(100.0 * cor / n, 2) if n else None,
        }
    lat_ms_sorted = sorted(lat_ms)
    out["kie_ms_p50"] = round(lat_ms_sorted[len(lat_ms_sorted) // 2], 2)
    out["kie_ms_mean"] = round(float(np.mean(lat_ms)), 2)
    return out

# ---------------------------------------------------------------------------
# 4. Graph Optimization (FP32-Opt & FP16-Opt)
# ---------------------------------------------------------------------------
fp32_opt_path = OPT_DIR / "layout_kie_fp32_opt.onnx"
fp16_opt_path = OPT_DIR / "layout_kie_fp16_opt.onnx"

if optimize_model is not None:
    print("[OPT] Running ORT_ENABLE_BASIC + bert transformer fusion (heads=12, hidden=384)...", flush=True)
    so = ort.SessionOptions()
    so.intra_op_num_threads = 3
    so.inter_op_num_threads = 1
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    tmp_basic = OPT_DIR / "_tmp_basic.onnx"
    so.optimized_model_filepath = str(tmp_basic)
    _ = ort.InferenceSession(str(FP32_ORIG), sess_options=so, providers=["CPUExecutionProvider"])

    opt_model = optimize_model(
        str(tmp_basic),
        model_type="bert",
        num_heads=12,
        hidden_size=384,
        opt_level=0,
        only_onnxruntime=False,
        use_gpu=False,
    )
    print(f"[OPT] Fused operator stats: {opt_model.get_fused_operator_statistics()}", flush=True)
    opt_model.save_model_to_file(str(fp32_opt_path))

    # Verify numerical parity FP32 vs FP32-Opt on 5 samples
    s_orig = make_session(FP32_ORIG)
    s_opt = make_session(fp32_opt_path)
    max_diff = 0.0
    for _, (_, _, input_ids, bbox, _), _, _ in PRE_MC[:5]:
        inp = np.array([input_ids], dtype=np.int64)
        feed = {"input_ids": inp, "attention_mask": np.ones_like(inp), "bbox": np.array([bbox], dtype=np.int64)}
        y0 = s_orig.run(["logits"], feed)[0]
        y1 = s_opt.run(["logits"], feed)[0]
        max_diff = max(max_diff, float(np.max(np.abs(y0 - y1))))
    print(f"[OPT] Max logit diff FP32 vs FP32-Opt (5 samples): {max_diff:.2e}", flush=True)

    # Generate FP16-Opt
    opt_model_fp16 = optimize_model(
        str(tmp_basic),
        model_type="bert",
        num_heads=12,
        hidden_size=384,
        opt_level=0,
        only_onnxruntime=False,
        use_gpu=False,
    )
    opt_model_fp16.convert_float_to_float16(keep_io_types=True)
    opt_model_fp16.save_model_to_file(str(fp16_opt_path))
    if tmp_basic.exists():
        tmp_basic.unlink()
else:
    shutil.copy2(FP32_ORIG, fp32_opt_path)
    shutil.copy2(FP16_ORIG, fp16_opt_path)

# ---------------------------------------------------------------------------
# 5. Build True ~15 MB INT8 Variants (quantizing Gather + MatMul + Gemm [+ Attention])
# ---------------------------------------------------------------------------
def classifier_excludes(onnx_path: Path):
    m = onnx.load(str(onnx_path))
    return [n.name for n in m.graph.node if "classifier" in n.name.lower()]

unfused_excl = classifier_excludes(FP32_ORIG)
fused_excl = classifier_excludes(fp32_opt_path)
print(f"[QUANT] classifier excludes: unfused={unfused_excl}, fused={fused_excl}", flush=True)

candidates = []

# Candidate A1: Unfused + Gather + QUInt8 + per_channel=True
p_u_uint8 = OPT_DIR / "int8_unfused_uint8_full.onnx"
quantize_dynamic(
    model_input=str(FP32_ORIG),
    model_output=str(p_u_uint8),
    weight_type=QuantType.QUInt8,
    per_channel=True,
    op_types_to_quantize=["MatMul", "Gemm", "Gather"],
    nodes_to_exclude=unfused_excl,
)
candidates.append(("int8_unfused_uint8_full", p_u_uint8))

# Candidate A2: Unfused + Gather + QInt8 + per_channel=True + reduce_range=True
p_u_qint8 = OPT_DIR / "int8_unfused_qint8_pc_rr.onnx"
quantize_dynamic(
    model_input=str(FP32_ORIG),
    model_output=str(p_u_qint8),
    weight_type=QuantType.QInt8,
    per_channel=True,
    reduce_range=True,
    op_types_to_quantize=["MatMul", "Gemm", "Gather"],
    nodes_to_exclude=unfused_excl,
)
candidates.append(("int8_unfused_qint8_pc_rr", p_u_qint8))

# Candidate B1 & B2: Fused Opt + Gather + Attention
p_f_uint8 = OPT_DIR / "int8_fused_uint8_full.onnx"
try:
    quantize_dynamic(
        model_input=str(fp32_opt_path),
        model_output=str(p_f_uint8),
        weight_type=QuantType.QUInt8,
        per_channel=True,
        op_types_to_quantize=["MatMul", "Gemm", "Gather", "Attention"],
        nodes_to_exclude=fused_excl,
        extra_options={"DefaultTensorType": onnx.TensorProto.FLOAT},
    )
    candidates.append(("int8_fused_uint8_full", p_f_uint8))
except Exception as e:
    print(f"[WARN] int8_fused_uint8_full failed: {e}", flush=True)

p_f_qint8 = OPT_DIR / "int8_fused_qint8_pc_rr.onnx"
try:
    quantize_dynamic(
        model_input=str(fp32_opt_path),
        model_output=str(p_f_qint8),
        weight_type=QuantType.QInt8,
        per_channel=True,
        reduce_range=True,
        op_types_to_quantize=["MatMul", "Gemm", "Gather", "Attention"],
        nodes_to_exclude=fused_excl,
        extra_options={"DefaultTensorType": onnx.TensorProto.FLOAT},
    )
    candidates.append(("int8_fused_qint8_pc_rr", p_f_qint8))
except Exception as e:
    print(f"[WARN] int8_fused_qint8_pc_rr failed: {e}", flush=True)

# Candidate D1: Mixed INT8 keeping ONLY 2D spatial embeddings + classifier in FP32 (~16.6 MB)
m_fp32_nodes = [n.name for n in onnx.load(str(FP32_ORIG)).graph.node]
spatial_keep_excl = [
    n for n in m_fp32_nodes
    if any(k in n.lower() for k in ("classifier", "x1_emb", "y1_emb", "x2_emb", "y2_emb", "w_emb", "h_emb"))
]
p_m_sp = OPT_DIR / "int8_mixed_keep_spatial.onnx"
quantize_dynamic(
    model_input=str(FP32_ORIG),
    model_output=str(p_m_sp),
    weight_type=QuantType.QInt8,
    per_channel=True,
    reduce_range=True,
    op_types_to_quantize=["MatMul", "Gemm", "Gather"],
    nodes_to_exclude=spatial_keep_excl,
)
candidates.append(("int8_keep_spatial", p_m_sp))

# Candidate D2: Mixed INT8 keeping 2D spatial + layer.0 attention + classifier in FP32 (~17.8 MB)
spatial_l0_excl = [
    n for n in m_fp32_nodes
    if any(k in n.lower() for k in ("classifier", "x1_emb", "y1_emb", "x2_emb", "y2_emb", "w_emb", "h_emb", "layer.0/attention"))
]
p_m_spl0 = OPT_DIR / "int8_mixed_keep_spatial_l0attn.onnx"
quantize_dynamic(
    model_input=str(FP32_ORIG),
    model_output=str(p_m_spl0),
    weight_type=QuantType.QInt8,
    per_channel=True,
    reduce_range=True,
    op_types_to_quantize=["MatMul", "Gemm", "Gather"],
    nodes_to_exclude=spatial_l0_excl,
)
candidates.append(("int8_keep_spatial_l0attn", p_m_spl0))

# Candidate C: Static QDQ on calibrated 150 dev receipts (unfused graph, Gather+MatMul+Gemm)
class ReceiptCalibReader(CalibrationDataReader):
    def __init__(self, n_calib=150):
        locked_set = set(locked_ids)
        mc_dev_ids = sorted([i for i in dev_dumps if i not in locked_set])[:110]
        uit_dev_ids = sorted([i for i in split4["uit_dev"] if i in uit_dumps])[:40]
        self.items = []
        for i in mc_dev_ids:
            _, _, input_ids, bbox, _ = encode_receipt(dev_dumps[i])
            inp = np.array([input_ids], dtype=np.int64)
            self.items.append({
                "input_ids": inp,
                "attention_mask": np.ones_like(inp),
                "bbox": np.array([bbox], dtype=np.int64),
            })
        for i in uit_dev_ids:
            _, _, input_ids, bbox, _ = encode_receipt(uit_dumps[i])
            inp = np.array([input_ids], dtype=np.int64)
            self.items.append({
                "input_ids": inp,
                "attention_mask": np.ones_like(inp),
                "bbox": np.array([bbox], dtype=np.int64),
            })
        self.items = self.items[:n_calib]
        self.idx = 0

    def get_next(self):
        if self.idx >= len(self.items):
            return None
        d = self.items[self.idx]
        self.idx += 1
        return d

p_qdq = OPT_DIR / "int8_static_qdq.onnx"
try:
    m_fp32 = onnx.load(str(FP32_ORIG))
    qdq_excl = [
        n.name for n in m_fp32.graph.node
        if any(k in n.name.lower() for k in ("classifier", "layernorm", "softmax", "erf"))
    ]
    quantize_static(
        model_input=str(FP32_ORIG),
        model_output=str(p_qdq),
        calibration_data_reader=ReceiptCalibReader(150),
        quant_format=QuantFormat.QDQ,
        per_channel=True,
        reduce_range=True,
        weight_type=QuantType.QInt8,
        activation_type=QuantType.QUInt8,
        op_types_to_quantize=["MatMul", "Gemm", "Gather"],
        nodes_to_exclude=qdq_excl,
    )
    candidates.append(("int8_static_qdq", p_qdq))
except Exception as e:
    print(f"[WARN] int8_static_qdq failed: {e}", flush=True)

# ---------------------------------------------------------------------------
# 6. Evaluate All Variants on 3-Core CPU
# ---------------------------------------------------------------------------
all_models = [
    ("fp32_orig", FP32_ORIG),
    ("fp32_opt", fp32_opt_path),
    ("fp16_orig", FP16_ORIG),
    ("fp16_opt", fp16_opt_path),
    ("int8_orig_30mb", INT8_ORIG),
    *candidates,
]

report = {"threads": 3, "models": {}}

print("\n" + "=" * 105, flush=True)
print(f"{'Model Variant':26s} | {'Size':7s} | {'MC-OCR locked (213) [T / D / S / A | p50]':39s} | {'UIT POS (95) [T / D / S / A | p50]':36s}", flush=True)
print("-" * 105, flush=True)

best_15mb_name = None
best_15mb_path = None
best_15mb_score = -1.0

for name, path in all_models:
    sz_mb = round(path.stat().st_size / (1024 * 1024), 2)
    try:
        sess = make_session(path)
        r_mc = eval_onnx_session(sess, PRE_MC)
        r_up = eval_onnx_session(sess, PRE_UIT_POS)
        r_ua = eval_onnx_session(sess, PRE_UIT_ALL)
    except Exception as e:
        print(f"{name:26s} | {sz_mb:5.2f}MB | FAILED: {e}", flush=True)
        continue

    report["models"][name] = {
        "path": str(path),
        "size_mb": sz_mb,
        "mcocr_locked_test": r_mc,
        "uit_locked_pos": r_up,
        "uit_locked_all": r_ua,
    }
    mc_s = f"{r_mc['total']['accuracy_pct']:5.2f}/{r_mc['date']['accuracy_pct']:5.2f}/{r_mc['seller_lenient']['accuracy_pct']:5.2f}/{r_mc['address']['accuracy_pct']:5.2f} | {r_mc['kie_ms_p50']:5.1f}ms"
    up_s = f"{r_up['total']['accuracy_pct']:5.2f}/{r_up['date']['accuracy_pct']:5.2f}/{r_up['seller_lenient']['accuracy_pct']:5.2f}/{r_up['address']['accuracy_pct']:5.2f} | {r_up['kie_ms_p50']:5.1f}ms"
    print(f"{name:26s} | {sz_mb:5.2f}MB | {mc_s:39s} | {up_s:36s}", flush=True)

    if sz_mb < 20.0:
        avg_acc = (
            r_mc["total"]["accuracy_pct"] + r_mc["date"]["accuracy_pct"] + r_mc["seller_lenient"]["accuracy_pct"] + r_mc["address"]["accuracy_pct"]
            + r_up["total"]["accuracy_pct"] + r_up["date"]["accuracy_pct"] + r_up["seller_lenient"]["accuracy_pct"] + r_up["address"]["accuracy_pct"]
        ) / 8.0
        # Slight speed bonus among equal-accuracy variants
        score = avg_acc - 0.02 * r_mc["kie_ms_p50"]
        if score > best_15mb_score:
            best_15mb_score = score
            best_15mb_name = name
            best_15mb_path = path

print("=" * 105, flush=True)
report["best_int8_15mb"] = best_15mb_name
if best_15mb_path is not None:
    dst = OUT_ORIG / "layout_kie_int8_15mb.onnx"
    shutil.copy2(best_15mb_path, dst)
    print(f"[WINNER <20MB] {best_15mb_name} ({dst.stat().st_size / (1024*1024):.2f} MB) -> {dst}", flush=True)

out_json = OPT_DIR / "quant_benchmark_v2_fixed.json"
with open(out_json, "w", encoding="utf-8") as fh:
    json.dump(report, fh, ensure_ascii=False, indent=2)
print(f"[SAVED] {out_json}", flush=True)

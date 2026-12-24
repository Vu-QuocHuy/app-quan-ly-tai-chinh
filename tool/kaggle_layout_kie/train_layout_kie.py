#!/usr/bin/env python3
"""
2D Layout-mMiniLM Vietnamese Receipt KIE v2 (Hybrid + MC-OCR & UIT Multi-Domain).
- Backbone: nreimers/mMiniLMv2-L6-H384-distilled-from-XLMR-Large (6 layers, H=384)
- Vocab Pruning: 250,002 -> ~12,000 Vietnamese/English/numeric tokens (100% pretrained weights)
- 2D Spatial Embeddings: (x1, y1, x2, y2, w, h) in [0..1000] -> 6x64=384 dim + LayerNorm
- Smart Head+Tail Truncation (<= 512 tokens) so long receipts never lose bottom TOTAL/DATE
- Zero Leakage Split:
    Train: MC-OCR dev_train (801) + UIT uit_dev (125, oversampled 2x -> 250)
    Val  : MC-OCR dev_val (141)
    Held-out Test (100% untouched):
      - MC-OCR locked_test (213 imgs)
      - UIT uit_locked_pos (95 POS chain imgs)
      - UIT uit_locked     (125 imgs)
- Exports & benchmarks ONNX FP32, FP16, and INT8 (excluding classifier head).
"""

import inspect
import json
import os
import random
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# 0. Install lightweight deps if missing
# ---------------------------------------------------------------------------
def ensure_packages():
    pkgs = []
    for mod, pkg in [
        ("onnx", "onnx"),
        ("onnxruntime", "onnxruntime"),
        ("onnxconverter_common", "onnxconverter-common"),
    ]:
        try:
            __import__(mod)
        except ImportError:
            pkgs.append(pkg)
    if pkgs:
        print(f"[SETUP] Installing {pkgs} ...", flush=True)
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *pkgs])

ensure_packages()

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from transformers import AutoConfig, AutoModel, AutoTokenizer, get_cosine_schedule_with_warmup
import onnx
import onnxruntime as ort
from onnxruntime.quantization import quantize_dynamic, QuantType

# ---------------------------------------------------------------------------
# 1. Config & Paths
# ---------------------------------------------------------------------------
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
torch.cuda.manual_seed_all(SEED)

DATA_DIR = Path("/kaggle/input/receipt-kie-layout-data")
if not (DATA_DIR / "split.jsonl").exists():
    found = list(Path("/kaggle/input").rglob("split.jsonl")) if Path("/kaggle/input").exists() else []
    if found:
        DATA_DIR = found[0].parent
    else:
        DATA_DIR = Path("tool/kaggle_layout_kie/dataset")

OUT_DIR = Path("/kaggle/working/layout_kie_out")
OUT_DIR.mkdir(parents=True, exist_ok=True)

MODEL_NAME = "nreimers/mMiniLMv2-L6-H384-distilled-from-XLMR-Large"
MAX_SEQ_LEN = 512
TARGET_VOCAB_SIZE = 12000
EPOCHS = 24
BATCH_SIZE = 16
LR_BACKBONE = 6e-5
LR_NEW = 6e-4
WEIGHT_DECAY = 0.01

LABELS = ["OTHER", "SELLER", "ADDRESS", "TIMESTAMP", "TOTAL_KEY", "TOTAL_VAL"]
LABEL2ID = {l: i for i, l in enumerate(LABELS)}
NUM_LABELS = len(LABELS)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"[ENV v2-hybrid-r2] Device={DEVICE}, DATA_DIR={DATA_DIR}, OUT_DIR={OUT_DIR}", flush=True)
if torch.cuda.is_available():
    print(f"[GPU] {torch.cuda.get_device_name(0)}", flush=True)

# ---------------------------------------------------------------------------
# 2. Text normalization & exact eval_fields_test.dart metrics
# ---------------------------------------------------------------------------
def strip_vi_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfkd if unicodedata.category(ch) != "Mn")

def norm_text(s: str) -> str:
    t = strip_vi_accents(s or "").lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()

def levenshtein(x: str, y: str) -> int:
    if len(x) < len(y):
        x, y = y, x
    prev = list(range(len(y) + 1))
    for i, cx in enumerate(x, 1):
        cur = [i] + [0] * len(y)
        for j, cy in enumerate(y, 1):
            cost = 0 if cx == cy else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[-1]

def text_sim(a: str, b: str) -> float:
    x, y = norm_text(a), norm_text(b)
    if not x and not y:
        return 1.0
    if not x or not y:
        return 0.0
    return 1.0 - levenshtein(x, y) / max(len(x), len(y))

# ---------------------------------------------------------------------------
# 3. Upgraded VND Amount & Date Parsers (aligned with Dart ReceiptFieldExtractor)
# ---------------------------------------------------------------------------
AMOUNT_RE = re.compile(r"(?<!\d)(\d{1,3}(?:[.,\s]\d{3})+|\d{4,9})(?:[.,]00)?(?=\s*(?:d|đ|vnd|vnđ)?(?:\D|$))", re.IGNORECASE)

def extract_vnd_amounts(text: str):
    if not text:
        return []
    # Strip dates, times, phones, tax codes / long IDs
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
            if 1990 <= v <= 2035 and "." not in raw and "," not in raw and " " not in raw:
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
# OCR error where '/' is misread as '1' e.g. '13108/2020'
DATE_P_SLASH1 = re.compile(r"(?<!\d)(\d{2})1(\d{2})\s*[/\-.]\s*(20\d{2})")

def parse_date_iso(text: str):
    if not text:
        return ""
    # 1. dd/mm/yyyy (allows glued time like 11/08/202018:06 or ':' separator like 13:08/2020)
    for m in DATE_P_DMY4.finditer(text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        res = _valid_date(y, mo, d)
        if res:
            return res
        res = _valid_date(y, d, mo)
        if res:
            return res
    # 2. yyyy-mm-dd
    for m in DATE_P_YMD4.finditer(text):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        res = _valid_date(y, mo, d)
        if res:
            return res
    # 3. Vietnamese text date: "Ngày 11 tháng 08 năm 2020"
    nt = norm_text(text)
    m = DATE_P_VN.search(nt)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        res = _valid_date(y, mo, d)
        if res:
            return res
    # 4. dd/mm/yy
    for m in DATE_P_DMY2.finditer(text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3)) + 2000
        res = _valid_date(y, mo, d)
        if res:
            return res
        res = _valid_date(y, d, mo)
        if res:
            return res
    # 5. OCR slash-as-1 fallback: "13108/2020"
    for m in DATE_P_SLASH1.finditer(text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        res = _valid_date(y, mo, d)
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

def has_any_kw(nt: str, kws) -> bool:
    return any(kw in nt for kw in kws)

# ---------------------------------------------------------------------------
# 4. Reading-order sorting & GT-to-OCR Alignment
# ---------------------------------------------------------------------------
def x_overlap_ratio(a, b):
    ax1, ax2 = float(a["x1"]), float(a["x2"])
    bx1, bx2 = float(b["x1"]), float(b["x2"])
    inter = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    min_w = max(1.0, min(ax2 - ax1, bx2 - bx1))
    return inter / min_w

def sort_reading_order(lines):
    if not lines:
        return []
    heights = [max(1.0, float(l["y2"]) - float(l["y1"])) for l in lines]
    med_h = float(np.median(heights)) if heights else 20.0
    row_thresh = max(6.0, 0.50 * med_h)

    indexed = []
    for idx, l in enumerate(lines):
        yc = 0.5 * (float(l["y1"]) + float(l["y2"]))
        xc = 0.5 * (float(l["x1"]) + float(l["x2"]))
        indexed.append((yc, float(l["x1"]), xc, idx, l))
    indexed.sort(key=lambda t: (t[0], t[1]))

    rows = []
    for item in indexed:
        can_merge = (
            rows
            and abs(item[0] - rows[-1][0]) <= row_thresh
            and all(x_overlap_ratio(item[4], prev[4]) < 0.30 for prev in rows[-1][1])
        )
        if not can_merge:
            rows.append([item[0], [item]])
        else:
            r = rows[-1]
            r[1].append(item)
            r[0] = sum(x[0] for x in r[1]) / len(r[1])

    ordered = []
    for _, items in rows:
        items.sort(key=lambda t: t[1])
        ordered.extend([t[4] for t in items])
    return ordered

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
        h_orig = w_rot
        nx1, nx2 = h_orig - y2, h_orig - y1
        ny1, ny2 = x1, x2
        return (min(nx1, nx2), min(ny1, ny2), max(nx1, nx2), max(ny1, ny2))
    if rot == 180:
        nx1, nx2 = w_rot - x2, w_rot - x1
        ny1, ny2 = h_rot - y2, h_rot - y1
        return (min(nx1, nx2), min(ny1, ny2), max(nx1, nx2), max(ny1, ny2))
    if rot == 270:
        w_orig = h_rot
        nx1, nx2 = y1, y2
        ny1, ny2 = w_orig - x2, w_orig - x1
        return (min(nx1, nx2), min(ny1, ny2), max(nx1, nx2), max(ny1, ny2))
    return box

def box_ioa_iou(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0:
        return 0.0, 0.0
    area_a = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / area_a, inter / (area_a + area_b - inter)

def align_ocr_to_gt(ocr_rec, gt_rec):
    ocr = ocr_rec["ocr"]
    w = max(1.0, float(ocr.get("imageWidth", 1000)))
    h = max(1.0, float(ocr.get("imageHeight", 1000)))
    lines = sort_reading_order(ocr.get("lines", []))
    ocr_boxes = [(float(l["x1"]), float(l["y1"]), float(l["x2"]), float(l["y2"])) for l in lines]

    gt_items = []
    for gl in gt_rec.get("lines", []):
        lbl = gl.get("label", "")
        if lbl not in ("SELLER", "ADDRESS", "TIMESTAMP", "TOTAL_COST"):
            continue
        bb = seg_to_bbox(gl.get("segmentation"))
        if bb is not None:
            gt_items.append((bb, lbl, gl.get("text", "")))

    best_rot = int(ocr.get("rotation", 0)) % 360
    best_score = -1.0
    for rot in (0, 90, 180, 270):
        score = 0.0
        for gbb, _, gtxt in gt_items:
            rbb = rotate_bbox(gbb, rot, w, h)
            best_m = 0.0
            for obb, ol in zip(ocr_boxes, lines):
                ioa, iou = box_ioa_iou(obb, rbb)
                if ioa > 0.05:
                    s = ioa + 0.5 * iou
                    if text_sim(ol.get("text", ""), gtxt) >= 0.5:
                        s += 0.5
                    if s > best_m:
                        best_m = s
            score += best_m
        if rot == int(ocr.get("rotation", 0)) % 360:
            score += 0.05
        if score > best_score:
            best_score = score
            best_rot = rot

    gt_rot = [(rotate_bbox(bb, best_rot, w, h), lbl, txt) for bb, lbl, txt in gt_items]
    gt_total = gt_rec.get("total")
    gt_total = int(gt_total) if gt_total is not None else None

    labels = ["OTHER"] * len(lines)
    for i, (obb, ol) in enumerate(zip(ocr_boxes, lines)):
        otxt = ol.get("text", "")
        best_lbl = "OTHER"
        best_s = 0.0
        for gbb, glbl, gtxt in gt_rot:
            ioa, iou = box_ioa_iou(obb, gbb)
            sim = text_sim(otxt, gtxt)
            if ioa >= 0.35 or iou >= 0.25 or (ioa >= 0.15 and sim >= 0.50):
                s = ioa + 0.5 * iou + 0.3 * sim
                if s > best_s:
                    best_s = s
                    best_lbl = glbl
        if best_lbl == "TOTAL_COST":
            vals = extract_vnd_amounts(otxt)
            if gt_total and gt_total in vals:
                labels[i] = "TOTAL_VAL"
            else:
                labels[i] = "TOTAL_KEY"
        else:
            labels[i] = best_lbl

    if gt_total and gt_total > 0 and "TOTAL_VAL" not in labels:
        key_ys = [
            0.5 * (ocr_boxes[i][1] + ocr_boxes[i][3])
            for i, lb in enumerate(labels)
            if lb == "TOTAL_KEY"
        ]
        cands = []
        for i, ol in enumerate(lines):
            vals = extract_vnd_amounts(ol.get("text", ""))
            if gt_total in vals:
                yc = 0.5 * (ocr_boxes[i][1] + ocr_boxes[i][3])
                dist = min((abs(yc - ky) for ky in key_ys), default=9999.0)
                cands.append((dist, -yc, i))
        if cands:
            cands.sort()
            best_i = cands[0][2]
            if not key_ys or cands[0][0] <= 0.12 * h:
                labels[best_i] = "TOTAL_VAL"

    return lines, labels, w, h

# ---------------------------------------------------------------------------
# 5. Load datasets (Zero Leakage!)
# ---------------------------------------------------------------------------
def load_jsonl_map(path):
    res = {}
    with open(path, encoding="utf-8") as fh:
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

locked_ids = set(split4["locked_test"])
dev_ids = sorted([i for i in dev_dumps.keys() if i in mcocr_gt and i not in locked_ids])
uit_dev_ids = sorted([i for i in split4["uit_dev"] if i in uit_dumps and i in uit_gt])
uit_locked_ids = sorted([i for i in split4["uit_locked"] if i in uit_dumps and i in uit_gt])
uit_pos_set = set(uit_pos_ids["uit_pos_chains"])
uit_locked_pos_ids = sorted([i for i in uit_locked_ids if i in uit_pos_set])

assert len(set(dev_ids) & locked_ids) == 0, "MC-OCR LEAKAGE DETECTED!"
assert len(set(uit_dev_ids) & set(uit_locked_ids)) == 0, "UIT LEAKAGE DETECTED!"

rng = random.Random(SEED)
shuffled_dev = list(dev_ids)
rng.shuffle(shuffled_dev)
n_val = int(round(0.15 * len(shuffled_dev)))
val_ids = sorted(shuffled_dev[:n_val])
train_mcocr_ids = sorted(shuffled_dev[n_val:])

print(
    f"[DATA] train_mcocr={len(train_mcocr_ids)}, train_uit_dev={len(uit_dev_ids)} (2x oversampled), "
    f"val_mcocr={len(val_ids)} | HELD-OUT: mcocr_locked={len(locked_dumps)}, "
    f"uit_locked={len(uit_locked_ids)}, uit_locked_pos={len(uit_locked_pos_ids)}",
    flush=True,
)

def build_samples(ids, dumps_map, gt_map):
    samples = []
    label_counts = Counter()
    for img_id in ids:
        lines, labels, w, h = align_ocr_to_gt(dumps_map[img_id], gt_map[img_id])
        if not lines:
            continue
        label_counts.update(labels)
        boxes_norm = []
        texts = []
        for l in lines:
            x1 = int(np.clip(round(float(l["x1"]) / w * 1000.0), 0, 1000))
            y1 = int(np.clip(round(float(l["y1"]) / h * 1000.0), 0, 1000))
            x2 = int(np.clip(round(float(l["x2"]) / w * 1000.0), 0, 1000))
            y2 = int(np.clip(round(float(l["y2"]) / h * 1000.0), 0, 1000))
            if x2 < x1: x1, x2 = x2, x1
            if y2 < y1: y1, y2 = y2, y1
            boxes_norm.append((x1, y1, x2, y2))
            texts.append(str(l.get("text", "")).strip())
        samples.append({
            "image_id": img_id,
            "texts": texts,
            "boxes": boxes_norm,
            "labels": [LABEL2ID[lb] for lb in labels],
        })
    return samples, label_counts

train_mcocr_samples, mc_lc = build_samples(train_mcocr_ids, dev_dumps, mcocr_gt)
train_uit_samples, uit_lc = build_samples(uit_dev_ids, uit_dumps, uit_gt)
val_samples, val_lc = build_samples(val_ids, dev_dumps, mcocr_gt)

# Oversample uit_dev 2x so UIT represents ~24% of training steps
train_samples = train_mcocr_samples + train_uit_samples + train_uit_samples
print(f"[ALIGN] train_mcocr={dict(mc_lc)}", flush=True)
print(f"[ALIGN] train_uit  ={dict(uit_lc)}", flush=True)

# ---------------------------------------------------------------------------
# 6. Load mMiniLMv2 & Prune Vocabulary (Zero Leakage: only train/val + VI/EN charset)
# ---------------------------------------------------------------------------
print(f"[MODEL] Loading tokenizer & backbone: {MODEL_NAME}", flush=True)
base_tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
base_config = AutoConfig.from_pretrained(MODEL_NAME)
base_model = AutoModel.from_pretrained(MODEL_NAME, dtype=torch.float32).float()

keep_ids = set(base_tokenizer.all_special_ids)
for tid in range(min(256, base_config.vocab_size)):
    keep_ids.add(tid)

for s in train_mcocr_samples + train_uit_samples + val_samples:
    for txt in s["texts"]:
        if txt:
            for tid in base_tokenizer.encode(txt, add_special_tokens=False):
                keep_ids.add(tid)

VI_LATIN_RE = re.compile(r"^[\u2581]?[A-Za-zÀ-ỹà-ỹ0-9.,:/\-+#%&()\[\]'\"₫đĐ]+$")
vocab = base_tokenizer.get_vocab()
id2tok = {i: t for t, i in vocab.items()}

for tid in range(base_config.vocab_size):
    if len(keep_ids) >= TARGET_VOCAB_SIZE:
        break
    if tid in keep_ids:
        continue
    tok = id2tok.get(tid, "")
    if tok and len(tok) <= 14 and VI_LATIN_RE.match(tok):
        keep_ids.add(tid)

sorted_keep_ids = sorted(keep_ids)
old2new = {old_id: new_id for new_id, old_id in enumerate(sorted_keep_ids)}
new_vocab_size = len(sorted_keep_ids)
UNK_NEW_ID = old2new[base_tokenizer.unk_token_id]
PAD_NEW_ID = old2new[base_tokenizer.pad_token_id]
CLS_NEW_ID = old2new[base_tokenizer.cls_token_id]
SEP_NEW_ID = old2new[base_tokenizer.sep_token_id]

print(f"[PRUNE] Vocab pruned: {base_config.vocab_size:,} -> {new_vocab_size:,}", flush=True)

pruned_vocab = {id2tok[old_id]: new_id for new_id, old_id in enumerate(sorted_keep_ids)}
with open(OUT_DIR / "pruned_vocab.json", "w", encoding="utf-8") as fh:
    json.dump({
        "model_name": MODEL_NAME,
        "vocab_size": new_vocab_size,
        "labels": LABELS,
        "special_ids": {
            "cls": CLS_NEW_ID,
            "sep": SEP_NEW_ID,
            "pad": PAD_NEW_ID,
            "unk": UNK_NEW_ID,
        },
        "old2new": {str(k): v for k, v in old2new.items()},
        "token2id": pruned_vocab,
    }, fh, ensure_ascii=False)

def encode_text_pruned(text: str):
    old_ids = base_tokenizer.encode(text, add_special_tokens=False)
    return [old2new.get(i, UNK_NEW_ID) for i in old_ids]

def pack_head_tail(texts, boxes, labels=None, max_len=MAX_SEQ_LEN):
    """
    Pack box tokens into <= max_len.
    If total tokens exceed max_len-2, keep first 240 tokens (header: SELLER/ADDRESS/DATE)
    and last 270 tokens (footer: TOTAL/DATE) so long receipts never lose bottom totals!
    """
    all_ids, all_bb, all_lb, all_bid = [], [], [], []
    for b_idx, (t, bb) in enumerate(zip(texts, boxes)):
        t_ids = encode_text_pruned(t)
        if not t_ids:
            continue
        lb = labels[b_idx] if labels is not None else -100
        all_ids.extend(t_ids)
        all_bb.extend([bb] * len(t_ids))
        all_lb.extend([lb] * len(t_ids))
        all_bid.extend([b_idx] * len(t_ids))

    budget = max_len - 2
    if len(all_ids) > budget:
        head_k = 240
        tail_k = budget - head_k
        all_ids = all_ids[:head_k] + all_ids[-tail_k:]
        all_bb = all_bb[:head_k] + all_bb[-tail_k:]
        all_lb = all_lb[:head_k] + all_lb[-tail_k:]
        all_bid = all_bid[:head_k] + all_bid[-tail_k:]

    input_ids = [CLS_NEW_ID] + all_ids + [SEP_NEW_ID]
    bbox = [(0, 0, 0, 0)] + all_bb + [(1000, 1000, 1000, 1000)]
    tok_labels = [-100] + all_lb + [-100]
    box_ids = [-1] + all_bid + [-1]
    return input_ids, bbox, tok_labels, box_ids

# ---------------------------------------------------------------------------
# 7. Dataset with 2D Coordinate Augmentation
# ---------------------------------------------------------------------------
class ReceiptLayoutDataset(Dataset):
    def __init__(self, samples, augment=False):
        self.samples = samples
        self.augment = augment

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        s = self.samples[idx]
        texts = s["texts"]
        boxes = list(s["boxes"])
        labels = list(s["labels"])

        if self.augment:
            sx = random.uniform(0.96, 1.04)
            sy = random.uniform(0.96, 1.04)
            dx = random.uniform(-25, 25)
            dy = random.uniform(-25, 25)
            new_texts, new_boxes, new_labels = [], [], []
            for t, (x1, y1, x2, y2), lb in zip(texts, boxes, labels):
                if lb == 0 and random.random() < 0.06:
                    continue
                nx1 = int(np.clip(round(x1 * sx + dx + random.uniform(-6, 6)), 0, 1000))
                ny1 = int(np.clip(round(y1 * sy + dy + random.uniform(-6, 6)), 0, 1000))
                nx2 = int(np.clip(round(x2 * sx + dx + random.uniform(-6, 6)), 0, 1000))
                ny2 = int(np.clip(round(y2 * sy + dy + random.uniform(-6, 6)), 0, 1000))
                if nx2 < nx1: nx1, nx2 = nx2, nx1
                if ny2 < ny1: ny1, ny2 = ny2, ny1
                new_texts.append(t)
                new_boxes.append((nx1, ny1, nx2, ny2))
                new_labels.append(lb)
            if new_texts:
                texts, boxes, labels = new_texts, new_boxes, new_labels

        input_ids, bbox, tok_labels, box_ids = pack_head_tail(texts, boxes, labels)
        return {
            "input_ids": input_ids,
            "bbox": bbox,
            "labels": tok_labels,
            "box_ids": box_ids,
        }

def collate_fn(batch):
    max_len = max(len(b["input_ids"]) for b in batch)
    bsz = len(batch)
    input_ids = torch.full((bsz, max_len), PAD_NEW_ID, dtype=torch.long)
    attention_mask = torch.zeros((bsz, max_len), dtype=torch.long)
    bbox = torch.zeros((bsz, max_len, 4), dtype=torch.long)
    labels = torch.full((bsz, max_len), -100, dtype=torch.long)

    for i, b in enumerate(batch):
        L = len(b["input_ids"])
        input_ids[i, :L] = torch.tensor(b["input_ids"], dtype=torch.long)
        attention_mask[i, :L] = 1
        bbox[i, :L] = torch.tensor(b["bbox"], dtype=torch.long)
        labels[i, :L] = torch.tensor(b["labels"], dtype=torch.long)

    return {
        "input_ids": input_ids,
        "attention_mask": attention_mask,
        "bbox": bbox,
        "labels": labels,
    }

# ---------------------------------------------------------------------------
# 8. 2D Layout-mMiniLM Architecture
# ---------------------------------------------------------------------------
class LayoutMiniLMForKIE(nn.Module):
    def __init__(self, pretrained_model, keep_token_ids, num_labels=NUM_LABELS):
        super().__init__()
        self.encoder = pretrained_model
        hidden = self.encoder.config.hidden_size  # 384

        old_w = self.encoder.embeddings.word_embeddings.weight.data
        new_w = old_w[keep_token_ids].clone()
        new_emb = nn.Embedding(len(keep_token_ids), hidden, padding_idx=PAD_NEW_ID)
        new_emb.weight.data.copy_(new_w)
        self.encoder.embeddings.word_embeddings = new_emb
        self.encoder.config.vocab_size = len(keep_token_ids)

        sp_dim = hidden // 6  # 64
        self.x1_emb = nn.Embedding(1002, sp_dim)
        self.y1_emb = nn.Embedding(1002, sp_dim)
        self.x2_emb = nn.Embedding(1002, sp_dim)
        self.y2_emb = nn.Embedding(1002, sp_dim)
        self.w_emb = nn.Embedding(1002, sp_dim)
        self.h_emb = nn.Embedding(1002, sp_dim)
        self.spatial_norm = nn.LayerNorm(hidden)
        self.spatial_scale = nn.Parameter(torch.tensor(0.25))

        for emb in (self.x1_emb, self.y1_emb, self.x2_emb, self.y2_emb, self.w_emb, self.h_emb):
            nn.init.normal_(emb.weight, mean=0.0, std=0.02)

        self.dropout = nn.Dropout(0.15)
        self.classifier = nn.Linear(hidden, num_labels)

    def forward(self, input_ids, attention_mask, bbox):
        bb = torch.clamp(bbox, 0, 1000)
        x1, y1, x2, y2 = bb[:, :, 0], bb[:, :, 1], bb[:, :, 2], bb[:, :, 3]
        bw = torch.clamp(x2 - x1, 0, 1000)
        bh = torch.clamp(y2 - y1, 0, 1000)

        spatial = torch.cat([
            self.x1_emb(x1), self.y1_emb(y1),
            self.x2_emb(x2), self.y2_emb(y2),
            self.w_emb(bw), self.h_emb(bh),
        ], dim=-1)
        spatial = self.spatial_norm(spatial) * self.spatial_scale

        word_embeds = self.encoder.embeddings.word_embeddings(input_ids)
        inputs_embeds = word_embeds + spatial
        outputs = self.encoder(inputs_embeds=inputs_embeds, attention_mask=attention_mask)
        logits = self.classifier(self.dropout(outputs.last_hidden_state))
        return logits

model = LayoutMiniLMForKIE(base_model, sorted_keep_ids, NUM_LABELS).to(DEVICE)
total_params = sum(p.numel() for p in model.parameters())
print(f"[MODEL] Total params: {total_params:,} ({total_params * 4 / 1e6:.2f} MB FP32)", flush=True)

# ---------------------------------------------------------------------------
# 9. Hybrid Inference & End-to-End 4-Field Evaluation
# ---------------------------------------------------------------------------
def encode_receipt_for_inference(ocr_rec):
    ocr = ocr_rec["ocr"]
    w = max(1.0, float(ocr.get("imageWidth", 1000)))
    h = max(1.0, float(ocr.get("imageHeight", 1000)))
    lines = sort_reading_order(ocr.get("lines", []))

    boxes_norm = []
    texts = []
    for l in lines:
        x1 = int(np.clip(round(float(l["x1"]) / w * 1000.0), 0, 1000))
        y1 = int(np.clip(round(float(l["y1"]) / h * 1000.0), 0, 1000))
        x2 = int(np.clip(round(float(l["x2"]) / w * 1000.0), 0, 1000))
        y2 = int(np.clip(round(float(l["y2"]) / h * 1000.0), 0, 1000))
        if x2 < x1: x1, x2 = x2, x1
        if y2 < y1: y1, y2 = y2, y1
        boxes_norm.append((x1, y1, x2, y2))
        texts.append(str(l.get("text", "")).strip())

    input_ids, bbox, _, box_ids = pack_head_tail(texts, boxes_norm, labels=None)
    return lines, boxes_norm, input_ids, bbox, box_ids

def decode_4_fields_hybrid(lines, boxes_norm, box_probs):
    """
    Hybrid decoder combining 2D Layout-mMiniLM probabilities with lightweight
    VND / Date / Row-context verification.
    Classes: 0=OTHER, 1=SELLER, 2=ADDRESS, 3=TIMESTAMP, 4=TOTAL_KEY, 5=TOTAL_VAL
    """
    n = len(lines)
    if n == 0:
        return {"seller": "", "address": "", "date": "", "total": 0, "total_conf": "none"}

    # 1. SELLER
    seller_idxs = [i for i in range(n) if box_probs[i, 1] >= 0.40 or (np.argmax(box_probs[i]) == 1 and box_probs[i, 1] >= 0.25)]
    if not seller_idxs:
        best_s = int(np.argmax(box_probs[:, 1]))
        if box_probs[best_s, 1] >= 0.15:
            seller_idxs = [best_s]
    seller = " ".join(str(lines[i].get("text", "")).strip() for i in seller_idxs).strip()

    # 2. ADDRESS
    addr_idxs = [i for i in range(n) if box_probs[i, 2] >= 0.40 or (np.argmax(box_probs[i]) == 2 and box_probs[i, 2] >= 0.25)]
    address = " ".join(str(lines[i].get("text", "")).strip() for i in addr_idxs).strip()

    # 3. TIMESTAMP (rank all boxes by P(TIMESTAMP), parse with upgraded Vietnamese date parser)
    ts_order = np.argsort(-box_probs[:, 3])
    pred_date = ""
    for i in ts_order:
        d = parse_date_iso(str(lines[i].get("text", "")))
        if d:
            pred_date = d
            break

    # 4. TOTAL (Hybrid: P(TOTAL_VAL) + same-row P(TOTAL_KEY) + keyword/anti-keyword guard)
    norm_lines = [norm_text(str(l.get("text", ""))) for l in lines]
    key_boxes = [(i, boxes_norm[i], float(box_probs[i, 4])) for i in range(n) if box_probs[i, 4] >= 0.20]

    best_total = 0
    best_score = -999.0
    for i in range(n):
        txt = str(lines[i].get("text", ""))
        vals = extract_vnd_amounts(txt)
        if not vals:
            continue
        p_val = float(box_probs[i, 5])
        x1, y1, x2, y2 = boxes_norm[i]
        yc = 0.5 * (y1 + y2)

        # Gather same-row text (left of or including current box)
        row_nt_parts = [norm_lines[i]]
        key_bonus = 0.0
        for ki, (kx1, ky1, kx2, ky2), kp in key_boxes:
            kyc = 0.5 * (ky1 + ky2)
            if abs(yc - kyc) <= 38 and x1 >= kx1 - 25:
                key_bonus = max(key_bonus, 0.40 * kp)
        for j in range(n):
            if j == i:
                continue
            jx1, jy1, jx2, jy2 = boxes_norm[j]
            jyc = 0.5 * (jy1 + jy2)
            if abs(yc - jyc) <= 32 and jx1 <= x1 + 20:
                row_nt_parts.append(norm_lines[j])
        row_nt = " ".join(row_nt_parts)

        pos_kw = has_any_kw(row_nt, TOTAL_POS_KW)
        neg_kw = has_any_kw(row_nt, TOTAL_NEG_KW)
        kw_adj = (0.15 if pos_kw else 0.0) - (0.35 if (neg_kw and not pos_kw) else 0.0)

        score = p_val + key_bonus + kw_adj
        if score > best_score:
            best_score = score
            best_total = vals[-1]

    if best_total == 0:
        total_conf = "none"
    elif best_score >= 0.75:
        total_conf = "high"
    elif best_score >= 0.40:
        total_conf = "medium"
    else:
        total_conf = "low"

    return {
        "seller": seller,
        "address": address,
        "date": pred_date,
        "total": best_total,
        "total_conf": total_conf,
    }

def gt_address_str(gt_rec, ocr_rec):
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
            "x1": rbb[0],
            "y1": rbb[1],
            "x2": rbb[2],
            "y2": rbb[3],
            "text": str(l.get("text", "")).strip(),
        })
    return " ".join(b["text"] for b in sort_reading_order(boxes))

def evaluate_predictor(predict_logits_fn, ids, dumps_map, gt_map):
    stats = {k: [0, 0, 0] for k in ("total", "date", "seller", "seller_lenient", "address")}
    tiers = defaultdict(lambda: [0, 0])
    lat_ms = []

    for img_id in ids:
        if img_id not in dumps_map or img_id not in gt_map:
            continue
        lines, boxes_norm, input_ids, bbox, box_ids = encode_receipt_for_inference(dumps_map[img_id])
        t0 = time.perf_counter()
        logits = predict_logits_fn(input_ids, bbox)
        lat_ms.append((time.perf_counter() - t0) * 1000.0)

        ex = np.exp(logits - logits.max(axis=-1, keepdims=True))
        probs = ex / ex.sum(axis=-1, keepdims=True)
        n_boxes = len(lines)
        box_probs = np.zeros((n_boxes, NUM_LABELS), dtype=np.float32)
        box_cnt = np.zeros(n_boxes, dtype=np.float32)
        for tok_i, b_i in enumerate(box_ids):
            if 0 <= b_i < n_boxes:
                box_probs[b_i] += probs[tok_i]
                box_cnt[b_i] += 1.0
        for b_i in range(n_boxes):
            if box_cnt[b_i] > 0:
                box_probs[b_i] /= box_cnt[b_i]
            else:
                box_probs[b_i, 0] = 1.0

        pred = decode_4_fields_hybrid(lines, boxes_norm, box_probs)
        g = gt_map[img_id]

        g_total = g.get("total")
        if g_total is not None and int(g_total) > 0:
            s = stats["total"]
            s[0] += 1
            if pred["total"] > 0: s[1] += 1
            ok = (pred["total"] == int(g_total))
            if ok: s[2] += 1
            tiers[pred["total_conf"]][0] += 1
            if ok: tiers[pred["total_conf"]][1] += 1

        g_date = g.get("date") or ""
        if g_date:
            s = stats["date"]
            s[0] += 1
            if pred["date"]: s[1] += 1
            if pred["date"] == g_date: s[2] += 1

        g_seller = (g.get("seller") or "").strip()
        if g_seller:
            s = stats["seller"]
            sl = stats["seller_lenient"]
            s[0] += 1
            sl[0] += 1
            if pred["seller"]:
                s[1] += 1
                sl[1] += 1
            sim = text_sim(pred["seller"], g_seller)
            if sim >= 0.90: s[2] += 1
            x, y = norm_text(pred["seller"]), norm_text(g_seller)
            if sim >= 0.75 or (len(x) >= 4 and x in y) or (len(y) >= 4 and y in x):
                sl[2] += 1

        g_addr = gt_address_str(g, dumps_map[img_id])
        if g_addr:
            s = stats["address"]
            s[0] += 1
            if pred["address"]: s[1] += 1
            if text_sim(pred["address"], g_addr) >= 0.80: s[2] += 1

    out = {"images": len(lat_ms)}
    for k, (n, ans, cor) in stats.items():
        out[k] = {
            "n": n, "answered": ans, "correct": cor,
            "accuracy_pct": round(100.0 * cor / n, 2) if n else None,
        }
    out["total_by_confidence"] = {
        k: {"n": v[0], "correct": v[1], "precision_pct": round(100.0 * v[1] / v[0], 2) if v[0] else None}
        for k, v in tiers.items()
    }
    lat_ms.sort()
    out["kie_ms_p50"] = round(lat_ms[len(lat_ms) // 2], 2) if lat_ms else None
    return out

def torch_predict_fn(m):
    m.eval()
    @torch.no_grad()
    def _fn(input_ids, bbox):
        ids_t = torch.tensor([input_ids], dtype=torch.long, device=DEVICE)
        mask_t = torch.ones_like(ids_t)
        bb_t = torch.tensor([bbox], dtype=torch.long, device=DEVICE)
        return m(ids_t, mask_t, bb_t)[0].detach().cpu().numpy()
    return _fn

# ---------------------------------------------------------------------------
# 10. Train on Kaggle GPU
# ---------------------------------------------------------------------------
train_ds = ReceiptLayoutDataset(train_samples, augment=True)
train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True, collate_fn=collate_fn)

class_weights = torch.tensor([0.35, 1.5, 1.3, 1.5, 1.2, 2.5], dtype=torch.float32, device=DEVICE)
criterion = nn.CrossEntropyLoss(weight=class_weights, ignore_index=-100)

backbone_params = list(model.encoder.parameters())
new_params = [p for n, p in model.named_parameters() if not n.startswith("encoder.")]
optimizer = torch.optim.AdamW([
    {"params": backbone_params, "lr": LR_BACKBONE},
    {"params": new_params, "lr": LR_NEW},
], weight_decay=WEIGHT_DECAY)

total_steps = len(train_loader) * EPOCHS
scheduler = get_cosine_schedule_with_warmup(optimizer, int(0.1 * total_steps), total_steps)

best_val_score = -1.0
best_ckpt_path = OUT_DIR / "best_layout_minilm.pt"
t_train_start = time.time()

print(f"[TRAIN] Starting {EPOCHS} epochs ({total_steps} steps) on {len(train_samples)} samples...", flush=True)
for epoch in range(1, EPOCHS + 1):
    model.train()
    ep_loss = 0.0
    for batch in train_loader:
        optimizer.zero_grad()
        logits = model(
            batch["input_ids"].to(DEVICE),
            batch["attention_mask"].to(DEVICE),
            batch["bbox"].to(DEVICE),
        )
        loss = criterion(logits.view(-1, NUM_LABELS), batch["labels"].to(DEVICE).view(-1))
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        scheduler.step()
        ep_loss += loss.item()
    ep_loss /= max(1, len(train_loader))

    if epoch in (1, 4, 8, 12, 16, 18, 20, 22, 24):
        val_res = evaluate_predictor(torch_predict_fn(model), val_ids, dev_dumps, mcocr_gt)
        t_acc = val_res["total"]["accuracy_pct"] or 0.0
        d_acc = val_res["date"]["accuracy_pct"] or 0.0
        s_acc = val_res["seller_lenient"]["accuracy_pct"] or 0.0
        a_acc = val_res["address"]["accuracy_pct"] or 0.0
        avg4 = 0.35 * t_acc + 0.25 * d_acc + 0.20 * s_acc + 0.20 * a_acc
        print(
            f"[EP {epoch:02d}/{EPOCHS}] loss={ep_loss:.4f} | val: "
            f"total={t_acc:.2f}% date={d_acc:.2f}% seller={s_acc:.2f}% addr={a_acc:.2f}% (score={avg4:.2f})",
            flush=True,
        )
        if avg4 > best_val_score:
            best_val_score = avg4
            torch.save(model.state_dict(), best_ckpt_path)

print(f"[TRAIN] Done in {time.time() - t_train_start:.1f}s. Best val score={best_val_score:.2f}", flush=True)
model.load_state_dict(torch.load(best_ckpt_path, map_location=DEVICE))
model.eval()

# ---------------------------------------------------------------------------
# 11. Export ONNX FP32 -> FP16 -> INT8 (excluding classifier head for stability)
# ---------------------------------------------------------------------------
model_cpu = model.to("cpu").eval()
fp32_path = OUT_DIR / "layout_kie_fp32.onnx"
fp16_path = OUT_DIR / "layout_kie_fp16.onnx"
int8_path = OUT_DIR / "layout_kie_int8.onnx"

dummy_ids = torch.randint(0, new_vocab_size, (1, 64), dtype=torch.long)
dummy_mask = torch.ones((1, 64), dtype=torch.long)
dummy_bbox = torch.randint(0, 1000, (1, 64, 4), dtype=torch.long)

print("[ONNX] Exporting FP32...", flush=True)
onnx_kwargs = dict(
    input_names=["input_ids", "attention_mask", "bbox"],
    output_names=["logits"],
    dynamic_axes={
        "input_ids": {0: "batch", 1: "seq"},
        "attention_mask": {0: "batch", 1: "seq"},
        "bbox": {0: "batch", 1: "seq"},
        "logits": {0: "batch", 1: "seq"},
    },
    opset_version=17,
    do_constant_folding=True,
)
if "dynamo" in inspect.signature(torch.onnx.export).parameters:
    onnx_kwargs["dynamo"] = False

torch.onnx.export(model_cpu, (dummy_ids, dummy_mask, dummy_bbox), str(fp32_path), **onnx_kwargs)

print("[ONNX] Converting FP16 (with Transformer graph fusion if available)...", flush=True)
from onnxconverter_common import float16
fp32_proto = onnx.load(str(fp32_path))
try:
    from onnxruntime.transformers.optimizer import optimize_model
    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    tmp_basic = OUT_DIR / "_tmp_basic.onnx"
    so.optimized_model_filepath = str(tmp_basic)
    _ = ort.InferenceSession(str(fp32_path), sess_options=so, providers=["CPUExecutionProvider"])
    opt_m = optimize_model(
        str(tmp_basic),
        model_type="bert",
        num_heads=12,
        hidden_size=384,
        opt_level=0,
        only_onnxruntime=False,
        use_gpu=False,
    )
    opt_m.convert_float_to_float16(keep_io_types=True)
    opt_m.save_model_to_file(str(fp16_path))
    if tmp_basic.exists():
        tmp_basic.unlink()
except Exception as e:
    print(f"[ONNX] Graph fusion skipped ({e}); using float16 conversion", flush=True)
    fp16_proto = float16.convert_float_to_float16(fp32_proto, keep_io_types=True)
    onnx.save(fp16_proto, str(fp16_path))

# Quantize MatMul + Gemm + Gather (word & pos embeddings) using per-channel QInt8 reduce_range,
# keeping 2D spatial embeddings and classifier head in FP32 (~16.6 MB total).
int8_excludes = [
    n.name for n in fp32_proto.graph.node
    if any(k in n.name.lower() for k in ("classifier", "x1_emb", "y1_emb", "x2_emb", "y2_emb", "w_emb", "h_emb"))
]
print(f"[ONNX] Quantizing INT8 (~16.6 MB, MatMul+Gemm+Gather, keeping spatial+classifier FP32)...", flush=True)
quantize_dynamic(
    model_input=str(fp32_path),
    model_output=str(int8_path),
    weight_type=QuantType.QInt8,
    per_channel=True,
    reduce_range=True,
    op_types_to_quantize=["MatMul", "Gemm", "Gather"],
    nodes_to_exclude=int8_excludes,
)

sizes_mb = {
    "fp32": round(fp32_path.stat().st_size / (1024 * 1024), 2),
    "fp16": round(fp16_path.stat().st_size / (1024 * 1024), 2),
    "int8": round(int8_path.stat().st_size / (1024 * 1024), 2),
}
print(f"[ONNX] Model sizes (MB): {sizes_mb}", flush=True)

# ---------------------------------------------------------------------------
# 12. Evaluate ALL 3 ONNX variants on CPU (100% Held-out Test Sets!)
# ---------------------------------------------------------------------------
def make_ort_predictor(onnx_path):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    sess = ort.InferenceSession(str(onnx_path), sess_options=opts, providers=["CPUExecutionProvider"])
    def _fn(input_ids, bbox):
        ids_np = np.array([input_ids], dtype=np.int64)
        mask_np = np.ones_like(ids_np, dtype=np.int64)
        bb_np = np.array([bbox], dtype=np.int64)
        return sess.run(["logits"], {
            "input_ids": ids_np,
            "attention_mask": mask_np,
            "bbox": bb_np,
        })[0][0]
    return _fn

locked_eval_ids = sorted(locked_dumps.keys())

report = {
    "version": "v2-hybrid-multidomain",
    "model": MODEL_NAME,
    "vocab_size": new_vocab_size,
    "total_params": total_params,
    "sizes_mb": sizes_mb,
    "splits": {
        "train_mcocr": len(train_mcocr_ids),
        "train_uit_dev": len(uit_dev_ids),
        "val_mcocr": len(val_ids),
        "mcocr_locked_test": len(locked_eval_ids),
        "uit_locked_pos": len(uit_locked_pos_ids),
        "uit_locked_all": len(uit_locked_ids),
    },
    "results": {},
}

for tag, path in [("fp32", fp32_path), ("fp16", fp16_path), ("int8", int8_path)]:
    print(f"\n[EVAL] Running ONNX {tag.upper()} ({sizes_mb[tag]} MB) on CPU...", flush=True)
    pred_fn = make_ort_predictor(path)
    res_val = evaluate_predictor(pred_fn, val_ids, dev_dumps, mcocr_gt)
    res_locked = evaluate_predictor(pred_fn, locked_eval_ids, locked_dumps, mcocr_gt)
    res_uit_lpos = evaluate_predictor(pred_fn, uit_locked_pos_ids, uit_dumps, uit_gt)
    res_uit_lall = evaluate_predictor(pred_fn, uit_locked_ids, uit_dumps, uit_gt)
    report["results"][tag] = {
        "mcocr_val": res_val,
        "mcocr_locked_test": res_locked,
        "uit_locked_pos": res_uit_lpos,
        "uit_locked_all": res_uit_lall,
    }
    for name, r in [
        ("mcocr_locked_test", res_locked),
        ("uit_locked_pos", res_uit_lpos),
        ("uit_locked_all", res_uit_lall),
    ]:
        print(
            f"  [{tag.upper()} | {name:17s}] "
            f"total={r['total']['accuracy_pct']}% "
            f"date={r['date']['accuracy_pct']}% "
            f"seller_len={r['seller_lenient']['accuracy_pct']}% "
            f"seller_str={r['seller']['accuracy_pct']}% "
            f"addr={r['address']['accuracy_pct']}% "
            f"p50={r['kie_ms_p50']}ms",
            flush=True,
        )

report_path = OUT_DIR / "kie_report_v2.json"
with open(report_path, "w", encoding="utf-8") as fh:
    json.dump(report, fh, ensure_ascii=False, indent=2)

if best_ckpt_path.exists():
    best_ckpt_path.unlink()

print(f"\n[DONE] Saved v2 report & ONNX models to {OUT_DIR}", flush=True)

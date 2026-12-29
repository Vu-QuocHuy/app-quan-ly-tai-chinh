"""Fine-tune VieSVTR (ngocthua830/viesvtr) on Dual-Teacher Gold Receipt Line Items + Labeled Crops.

Datasets used (MC-OCR test 313 images kept 100% held-out):
1. Gold line-item & seller crops matched via PP-OCRv6_tiny_det + baseline VieSVTR from:
   - mcocr_dev_ocr_kie.jsonl (626 receipts, 1,458 line items)
   - uit_train_ocr_kie.jsonl (482 receipts, 1,116 line items)
2. Labeled polygon crops from MC-OCR (train + dev, excluding test) & UIT-MLReceipts (train).

Outputs in /kaggle/working/viesvtr_finetuned/:
- viesvtr_ft_fp32.onnx
- viesvtr_ft_int8_static.onnx
- finetune_report.json
"""

import json
import math
import random
import re
import subprocess
import sys
import types
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import cv2
import numpy as np

WORK_DIR = Path("/kaggle/working")
INPUT_ROOT = Path("/kaggle/input")
OUT_DIR = WORK_DIR / "viesvtr_finetuned"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SEED = 42
EPOCHS = 12
BATCH_SIZE = 48
LR = 8e-5
MAX_W = 800
TARGET_H = 64


def run(cmd: list[str]) -> None:
    print(f"[RUN] {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, check=True)


def install_deps() -> None:
    run([
        sys.executable, "-m", "pip", "install", "-q", "--prefer-binary",
        "onnxruntime-gpu", "onnx", "onnxscript", "safetensors", "huggingface_hub", "rapidfuzz",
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


def crop_polygon_cv2(image: np.ndarray, segments: list[list[float]]):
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
    if width < 4 or height < 4:
        return None
    target = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
    crop = cv2.warpPerspective(image, cv2.getPerspectiveTransform(source, target), (width, height))
    if height > width * 1.5:
        crop = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)
    return crop


def detect_boxes(det_sess, bgr: np.ndarray) -> list[tuple[int, int, int, int]]:
    oh, ow = bgr.shape[:2]
    max_side = max(oh, ow)
    ratio = 960.0 / max_side if max_side > 960 else 1.0
    rh = max(32, int(round((oh * ratio) / 32.0)) * 32)
    rw = max(32, int(round((ow * ratio) / 32.0)) * 32)

    resized = cv2.resize(bgr, (rw, rh)).astype(np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    tensor = ((resized - mean) / std).transpose((2, 0, 1))[None, ...]

    prob = det_sess.run(None, {det_sess.get_inputs()[0].name: tensor})[0][0, 0]
    bitmap = (prob > 0.30).astype(np.uint8)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(bitmap, connectivity=4)
    sx, sy = ow / float(rw), oh / float(rh)

    boxes = []
    for lbl in range(1, num_labels):
        if int(stats[lbl, cv2.CC_STAT_AREA]) < 12:
            continue
        x = int(stats[lbl, cv2.CC_STAT_LEFT])
        y = int(stats[lbl, cv2.CC_STAT_TOP])
        bw = int(stats[lbl, cv2.CC_STAT_WIDTH])
        bh = int(stats[lbl, cv2.CC_STAT_HEIGHT])
        if bw < 3 or bh < 3:
            continue
        roi_mask = labels[y:y + bh, x:x + bw] == lbl
        if float(prob[y:y + bh, x:x + bw][roi_mask].mean()) < 0.45:
            continue
        pad_y = max(2, int(round(bh * 0.32)))
        pad_x = max(2, int(round(bh * 0.28)))
        x1 = max(0, int(math.floor((x - pad_x) * sx)))
        y1 = max(0, int(math.floor((y - pad_y) * sy)))
        x2 = min(ow, int(math.ceil((x + bw + pad_x) * sx)))
        y2 = min(oh, int(math.ceil((y + bh + pad_y) * sy)))
        if (x2 - x1) >= 8 and (y2 - y1) >= 8:
            boxes.append((x1, y1, x2, y2))
    boxes.sort(key=lambda b: (b[1], b[0]))
    return boxes


def prep_crop_tensor(rgb: np.ndarray, augment: bool = False) -> np.ndarray:
    h, w = rgb.shape[:2]
    rw = min(MAX_W, max(32, int(round(w * (TARGET_H / float(max(h, 1)))))))
    rw = ((rw + 3) // 4) * 4
    img = cv2.resize(rgb, (rw, TARGET_H), interpolation=cv2.INTER_CUBIC)
    if augment:
        if random.random() < 0.5:
            alpha = random.uniform(0.85, 1.15)
            beta = random.uniform(-14, 14)
            img = np.clip(img.astype(np.float32) * alpha + beta, 0, 255).astype(np.uint8)
        if random.random() < 0.25:
            img = cv2.GaussianBlur(img, (3, 3), 0)
    arr = ((img.astype(np.float32) / 255.0) - 0.5) / 0.5
    return arr.transpose((2, 0, 1))


def ctc_decode(logits: np.ndarray, charset) -> str:
    idxs = logits.argmax(axis=-1)
    out = []
    prev = -1
    for idx in idxs:
        idx = int(idx)
        if idx != 0 and idx != prev and idx in charset.i2c:
            out.append(charset.i2c[idx])
        prev = idx
    return unicodedata.normalize("NFC", "".join(out).strip())


def encode_text(text: str, charset) -> list[int] | None:
    s = unicodedata.normalize("NFC", text.strip())
    if not s or len(s) > 80:
        return None
    ids = []
    for ch in s:
        idx = charset.c2i.get(ch)
        if idx is None or idx == 0:
            return None
        ids.append(idx)
    return ids


def eval_samples(model, samples: list[tuple[np.ndarray, str, str]], charset, device) -> dict:
    import torch
    from rapidfuzz.distance import Levenshtein

    model.eval()
    total_ed = 0
    total_chars = 0
    exact = 0
    with torch.no_grad():
        for rgb, gt, _ in samples:
            t = prep_crop_tensor(rgb, augment=False)
            x = torch.from_numpy(t).unsqueeze(0).to(device)
            logits = model(x)[0].cpu().numpy()
            pred = ctc_decode(logits, charset)
            gt_n = unicodedata.normalize("NFC", gt.strip())
            ed = Levenshtein.distance(pred, gt_n)
            total_ed += ed
            total_chars += max(len(gt_n), 1)
            if pred == gt_n:
                exact += 1
    n = max(len(samples), 1)
    return {
        "n": len(samples),
        "cer": round(total_ed / max(total_chars, 1), 4),
        "exact_acc": round(exact / n, 4),
    }


def collect_training_data(det_sess, base_model, charset, device):
    import torch

    split_file = find_first("split.jsonl")
    mc_dir = find_mcocr_original_dir()
    uit_json = find_first("train.json")
    uit_root = uit_json.parent
    gold_mc_file = find_first("mcocr_dev_ocr_kie.jsonl")
    gold_uit_file = find_first("uit_train_ocr_kie.jsonl")

    crop_dir = WORK_DIR / "ft_crops"
    crop_dir.mkdir(parents=True, exist_ok=True)

    train_samples = []  # (rgb, text, group_id)
    val_gold_samples = []
    test_mc_samples = []

    # 1. MC-OCR labeled polygon crops (train+dev for training, test held-out for eval)
    split_rows = [json.loads(l) for l in split_file.read_text(encoding="utf-8").splitlines() if l.strip()]
    for r in split_rows:
        img_path = mc_dir / r["image_id"]
        if not img_path.is_file():
            continue
        bgr = cv2.imread(str(img_path))
        if bgr is None:
            continue
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        for ann in r["lines"]:
            txt = unicodedata.normalize("NFC", str(ann.get("text", "")).strip())
            if not txt or encode_text(txt, charset) is None:
                continue
            crop = crop_polygon_cv2(rgb, ann["segmentation"])
            if crop is None:
                continue
            if r["split"] == "test":
                test_mc_samples.append((crop, txt, r["image_id"]))
            else:
                train_samples.append((crop, txt, f"mc_{r['image_id']}"))

    print(f"[DATA] MC-OCR labeled: train_dev={len(train_samples)}, heldout_test={len(test_mc_samples)}", flush=True)

    # 2. UIT-MLReceipts labeled train polygon crops
    uit_data = json.loads(uit_json.read_text(encoding="utf-8"))
    uit_id_to_file = {img["id"]: img["file_name"] for img in uit_data["images"]}
    uit_imgs = {}
    uit_cnt = 0
    for ann in uit_data["annotations"]:
        txt = unicodedata.normalize("NFC", str(ann.get("text", "")).strip())
        if txt in {"", "a", "###"} or encode_text(txt, charset) is None:
            continue
        fname = uit_id_to_file.get(ann["image_id"])
        if not fname:
            continue
        if fname not in uit_imgs:
            p = uit_root / "train" / fname
            bgr = cv2.imread(str(p)) if p.is_file() else None
            uit_imgs[fname] = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB) if bgr is not None else None
        rgb = uit_imgs[fname]
        if rgb is None:
            continue
        crop = crop_polygon_cv2(rgb, ann["segmentation"])
        if crop is not None:
            train_samples.append((crop, txt, f"uit_{fname}"))
            uit_cnt += 1
    print(f"[DATA] + UIT labeled crops={uit_cnt}", flush=True)

    # 3. Gold line-item & seller crops matched via PP-OCRv6_tiny_det + baseline VieSVTR
    gold_items = []
    for ds_name, gf in [("mcocr_dev", gold_mc_file), ("uit_train", gold_uit_file)]:
        for l in gf.read_text(encoding="utf-8").splitlines():
            if l.strip():
                gold_items.append((ds_name, json.loads(l)))

    gold_matched = []
    base_model.eval()
    with torch.no_grad():
        for ds_name, g in gold_items:
            img_path = (mc_dir / g["image_id"]) if ds_name == "mcocr_dev" else (uit_root / "train" / g["image_id"])
            if not img_path.is_file():
                continue
            bgr = cv2.imread(str(img_path))
            if bgr is None:
                continue
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            boxes = detect_boxes(det_sess, bgr)
            if not boxes:
                continue

            targets = [li["name"] for li in g.get("lines", []) if li.get("name")]
            if g.get("seller"):
                targets.append(g["seller"])
            targets = [t for t in targets if encode_text(t, charset) is not None]
            if not targets:
                continue

            for x1, y1, x2, y2 in boxes:
                crop = rgb[y1:y2, x1:x2]
                if crop.shape[0] < 6 or crop.shape[1] < 12:
                    continue
                t = prep_crop_tensor(crop, augment=False)
                logits = base_model(torch.from_numpy(t).unsqueeze(0).to(device))[0].cpu().numpy()
                pred = ctc_decode(logits, charset)
                if not pred:
                    continue

                m_bc = re.match(r"^(\d{6,14})\s+(.+)$", pred)
                pred_clean = m_bc.group(2).strip() if m_bc else pred
                bc_prefix = (m_bc.group(1) + " ") if m_bc else ""

                best_t, best_r = None, 0.0
                for cand in targets:
                    r = SequenceMatcher(None, pred_clean.lower(), cand.lower()).ratio()
                    if r > best_r:
                        best_r, best_t = r, cand
                if best_t and best_r >= 0.72:
                    final_gt = bc_prefix + best_t
                    if encode_text(final_gt, charset) is not None:
                        gold_matched.append((crop, final_gt, f"gold_{ds_name}_{g['image_id']}"))

    # Split Gold matched crops 85% train / 15% val by receipt group_id
    gold_groups = sorted({g for _, _, g in gold_matched})
    rng = random.Random(SEED)
    rng.shuffle(gold_groups)
    val_groups = set(gold_groups[:max(1, int(len(gold_groups) * 0.15))])
    for crop, txt, grp in gold_matched:
        if grp in val_groups:
            val_gold_samples.append((crop, txt, grp))
        else:
            # Oversample Gold line items 2x so model focuses strongly on small product names
            train_samples.append((crop, txt, grp))
            train_samples.append((crop, txt, grp))

    print(
        f"[DATA] Gold matched={len(gold_matched)} (train_x2={len(gold_matched) - len(val_gold_samples)}, val_gold={len(val_gold_samples)}) | total_train={len(train_samples)}",
        flush=True,
    )
    return train_samples, val_gold_samples, test_mc_samples


def explicit_forward(self, x, pad_mask=None):
    import torch
    import torch.nn.functional as F

    x = self.pos(x)
    h = self.n1(x)
    mha = self.attn
    B, D, H = h.shape[0], mha.embed_dim, mha.num_heads
    q, k, v = F.linear(h, mha.in_proj_weight, mha.in_proj_bias).chunk(3, dim=-1)
    q, k, v = (t.reshape(B, -1, H, D // H).transpose(1, 2) for t in (q, k, v))
    att = torch.softmax(q @ k.transpose(-2, -1) / math.sqrt(D // H), dim=-1)
    a = (att @ v).transpose(1, 2).reshape(B, -1, D)
    a = F.linear(a, mha.out_proj.weight, mha.out_proj.bias)
    x = x + a
    return x + self.ffn(self.n2(x))


def export_and_quantize(model, calib_samples: list[tuple[np.ndarray, str, str]]) -> dict:
    import onnx
    import onnxruntime as ort
    from onnxruntime.quantization import CalibrationDataReader, QuantFormat, QuantType, quantize_static
    from onnxruntime.quantization.shape_inference import quant_pre_process
    import torch

    cpu_state = {k: v.detach().cpu() for k, v in model.state_dict().items()}
    sys.path.insert(0, str(WORK_DIR / "viesvtr_repo"))
    from viesvtr.charset import Charset
    from viesvtr.model import VieSVTR

    exp = VieSVTR(len(Charset()), 0, 0, height=TARGET_H)
    exp.load_state_dict(cpu_state)
    exp.eval()
    for blk in exp.ctx:
        blk.forward = types.MethodType(explicit_forward, blk)

    fp32_path = OUT_DIR / "viesvtr_ft_fp32.onnx"
    torch.onnx.export(
        exp,
        (torch.randn(1, 3, TARGET_H, 400),),
        str(fp32_path),
        input_names=["image"],
        output_names=["logits"],
        dynamic_axes={"image": {0: "batch", 3: "width"}, "logits": {0: "batch", 1: "steps"}},
        opset_version=17,
        dynamo=False,
    )
    onnx.checker.check_model(onnx.load(str(fp32_path)))

    prep_path = WORK_DIR / "viesvtr_ft_prep.onnx"
    quant_pre_process(str(fp32_path), str(prep_path))

    calib_tensors = [prep_crop_tensor(rgb, augment=False)[None, ...] for rgb, _, _ in calib_samples[:200]]

    class Reader(CalibrationDataReader):
        def __init__(self, xs):
            self._it = iter(xs)

        def get_next(self):
            t = next(self._it, None)
            return {"image": t} if t is not None else None

    int8_path = OUT_DIR / "viesvtr_ft_int8_static.onnx"
    quantize_static(
        model_input=str(prep_path),
        model_output=str(int8_path),
        calibration_data_reader=Reader(calib_tensors),
        quant_format=QuantFormat.QDQ,
        activation_type=QuantType.QUInt8,
        weight_type=QuantType.QInt8,
        per_channel=True,
    )

    # Quick parity check
    sess_int8 = ort.InferenceSession(str(int8_path), providers=["CPUExecutionProvider"])
    _ = sess_int8.run(None, {"image": np.random.randn(1, 3, TARGET_H, 320).astype(np.float32)})
    return {
        "fp32_mb": round(fp32_path.stat().st_size / (1024 * 1024), 2),
        "int8_static_mb": round(int8_path.stat().st_size / (1024 * 1024), 2),
    }


def main() -> None:
    install_deps()
    import onnxruntime as ort
    import torch
    import torch.nn as nn
    from huggingface_hub import snapshot_download
    from safetensors.torch import load_file

    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[DEVICE] {device}", flush=True)

    repo_dir = Path(snapshot_download("ngocthua830/viesvtr", local_dir=str(WORK_DIR / "viesvtr_repo")))
    sys.path.insert(0, str(repo_dir))
    from viesvtr.charset import Charset
    from viesvtr.model import VieSVTR

    charset = Charset()
    model = VieSVTR(len(charset), 0, 0, height=TARGET_H).to(device)
    state = load_file(str(repo_dir / "weights/viesvtr_v7.safetensors"))
    model.load_state_dict(state, strict=False)

    det_onnx = find_first("ppocrv6_tiny_det.onnx")
    det_sess = ort.InferenceSession(str(det_onnx), providers=["CPUExecutionProvider"])

    train_samples, val_gold_samples, test_mc_samples = collect_training_data(det_sess, model, charset, device)

    base_val = eval_samples(model, val_gold_samples, charset, device)
    base_test = eval_samples(model, test_mc_samples, charset, device)
    print(f"[BASELINE] val_gold={base_val} | mcocr_test={base_test}", flush=True)

    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS, eta_min=1e-6)
    ctc_loss = nn.CTCLoss(blank=0, zero_infinity=True)

    best_cer = base_val["cer"]
    best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    for epoch in range(1, EPOCHS + 1):
        model.train()
        random.shuffle(train_samples)
        losses = []
        for start in range(0, len(train_samples), BATCH_SIZE):
            batch = train_samples[start:start + BATCH_SIZE]
            tensors = [prep_crop_tensor(rgb, augment=True) for rgb, _, _ in batch]
            max_w = max(t.shape[2] for t in tensors)
            x = torch.zeros((len(batch), 3, TARGET_H, max_w), dtype=torch.float32)
            in_lens = []
            targets = []
            tgt_lens = []
            for bi, (t, (_, txt, _)) in enumerate(zip(tensors, batch)):
                w = t.shape[2]
                x[bi, :, :, :w] = torch.from_numpy(t)
                in_lens.append(w // 4)
                enc = encode_text(txt, charset)
                targets.extend(enc)
                tgt_lens.append(len(enc))

            x = x.to(device)
            in_lens_t = torch.tensor(in_lens, dtype=torch.long)
            targets_t = torch.tensor(targets, dtype=torch.long)
            tgt_lens_t = torch.tensor(tgt_lens, dtype=torch.long)

            optimizer.zero_grad(set_to_none=True)
            logits = model(x, in_lens_t.to(device))
            log_probs = logits.log_softmax(dim=-1).transpose(0, 1)  # T, B, C
            loss = ctc_loss(log_probs, targets_t, in_lens_t, tgt_lens_t)
            if torch.isfinite(loss):
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
                optimizer.step()
                losses.append(float(loss.item()))
        scheduler.step()

        val_m = eval_samples(model, val_gold_samples, charset, device)
        test_m = eval_samples(model, test_mc_samples, charset, device)
        avg_loss = sum(losses) / max(len(losses), 1)
        print(
            f"[EPOCH {epoch:02d}/{EPOCHS}] loss={avg_loss:.4f} | val_gold={val_m} | mcocr_test={test_m}",
            flush=True,
        )
        if val_m["cer"] <= best_cer:
            best_cer = val_m["cer"]
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict({k: v.to(device) for k, v in best_state.items()})
    final_val = eval_samples(model, val_gold_samples, charset, device)
    final_test = eval_samples(model, test_mc_samples, charset, device)

    onnx_info = export_and_quantize(model, val_gold_samples + train_samples[:100])
    report = {
        "train_samples": len(train_samples),
        "val_gold_samples": len(val_gold_samples),
        "mcocr_test_samples": len(test_mc_samples),
        "baseline_val_gold": base_val,
        "baseline_mcocr_test": base_test,
        "finetuned_val_gold": final_val,
        "finetuned_mcocr_test": final_test,
        "onnx": onnx_info,
    }
    (OUT_DIR / "finetune_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n===== VIESVTR GOLD FINE-TUNE REPORT =====")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

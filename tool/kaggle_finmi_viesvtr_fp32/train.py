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
EPOCHS = 6
BATCH_SIZE = 48
LR = 1e-5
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



import hashlib
groups = {}
def holdout(i):
    i = groups.get(i, i)
    return int(hashlib.sha256(i.encode()).hexdigest()[:8],16) % 100 < 15

def collect_training_data(charset):
    data = find_first("split4.json").parent
    split = json.loads((data/"split4.json").read_text())
    mc = find_mcocr_original_dir()
    uit = find_first("train.json").parent / "train"
    train, val = [], []
    for source, folder, key in [("split.jsonl", mc, "dev"), ("uit_gt.jsonl", uit, "uit_dev")]:
        ids = set(split[key])
        assert ids.isdisjoint(split["locked_test"] + split["uit_locked"])
        before = len(train)
        for row in map(json.loads, (data/source).read_text().splitlines()):
            i = row["image_id"]
            if i not in ids or (key == "dev" and row["split"] != "dev"): continue
            groups[i] = row.get("group") or i
            image = cv2.imread(str(folder/i))
            if image is None: continue
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            for line in row["lines"]:
                if line["label"] not in {"TOTAL_COST","TIMESTAMP","SELLER"}: continue
                text = unicodedata.normalize("NFC",line["text"].strip())
                if not text or not encode_text(text,charset): continue
                crop = crop_polygon_cv2(rgb,line["segmentation"])
                if crop is None: continue
                (val if holdout(i) else train).append((crop,text,i))
        assert len(train)>before, source
    assert val and not {x[2] for x in val}.intersection(x[2] for x in train)
    (OUT_DIR/"validation_ids.json").write_text(json.dumps(sorted({x[2] for x in val})))
    return train,val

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


def export_fp32(model):
    import onnx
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

    onnx.checker.check_model(str(fp32_path))
    return {"fp32_mb":fp32_path.stat().st_size/1048576}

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


    train_samples, validation_samples = collect_training_data(charset)
    base_val = eval_samples(model, validation_samples, charset, device)
    print("Baseline", base_val, flush=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS, eta_min=1e-6)
    ctc_loss = nn.CTCLoss(blank=0, zero_infinity=True)

    best_exact = base_val["exact_acc"]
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

        val_m = eval_samples(model, validation_samples, charset, device)
        avg_loss = sum(losses) / max(len(losses), 1)
        print(
            f"[EPOCH {epoch:02d}/{EPOCHS}] loss={avg_loss:.4f} | validation={val_m}",
            flush=True,
        )
        if val_m["cer"] <= best_cer and val_m["exact_acc"] >= best_exact:
            best_exact = val_m["exact_acc"]
            best_cer = val_m["cer"]
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict({k: v.to(device) for k, v in best_state.items()})
    final_val = eval_samples(model, validation_samples, charset, device)

    torch.save(best_state, OUT_DIR/"best_viesvtr_fp32.pt")
    report = dict(train=len(train_samples), baseline=base_val, validation=final_val, onnx=export_fp32(model))
    (OUT_DIR/"validation.json").write_text(json.dumps(report,indent=2))
    print(report,flush=True)

if __name__ == "__main__":
    main()

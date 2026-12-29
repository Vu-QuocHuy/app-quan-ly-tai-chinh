"""Step 2 (v3): PP-OCRv6_small_rec Vietnamese Receipt Fine-tune with Head Weight Transfer.

Key fixes over v2:
1. Vocabulary Pruning / Head Weight Transfer:
   Copies matching character weights & biases from official 18,710-char
   PP-OCRv6_small_rec_pretrained.pdparams into the compact 230-char Vietnamese head
   instead of randomly re-initializing the head from scratch.
2. Evaluates Epoch 0 (before training) on receipt_val to verify zero-shot transfer.
3. Disables RecConAug (which concatenated long receipt lines) and uses balanced
   2-stage fine-tuning (Stage 1: 12 epochs lr=2e-4; Stage 2: 10 epochs lr=5e-5).
4. Runs Paddle eval separately on ALL, SELLER, TIMESTAMP, TOTAL_COST, TOTAL_AMOUNTS
   of the untouched MC-OCR test set (313 images) and exports clean paddle_infer/.
"""

import json
import math
import random
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

WORK_DIR = Path("/kaggle/working")
INPUT_ROOT = Path("/kaggle/input")
RELEASE_DIR = WORK_DIR / "release"
RELEASE_DIR.mkdir(parents=True, exist_ok=True)

PRETRAINED_URL = (
    "https://paddle-model-ecology.bj.bcebos.com/"
    "paddlex/official_pretrained_model/PP-OCRv6_small_rec_pretrained.pdparams"
)

BASE_VI_CHARS = (
    "áàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệóòỏõọôốồổỗộơớờởỡợíìỉĩịúùủũụưứừửữựýỳỷỹỵđ"
    "ÁÀẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬÉÈẺẼẸÊẾỀỂỄỆÓÒỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÍÌỈĨỊÚÙỦŨỤƯỨỪỬỮỰÝỲỶỸỴĐ"
    "0123456789"
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~°₫"
)

MAX_TEXT_LEN = 68


def run(cmd: list[str], cwd: Path | None = None, capture: bool = False) -> str:
    print(f"[RUN] {' '.join(cmd)}", flush=True)
    if capture:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(proc.stdout, flush=True)
        return proc.stdout
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=True)
    return ""


def install_deps() -> Path:
    run([
        sys.executable, "-m", "pip", "install", "-q",
        "--timeout", "120", "--retries", "5",
        "paddlepaddle-gpu==3.2.0",
        "-i", "https://www.paddlepaddle.org.cn/packages/stable/cu118/",
    ])
    run([
        sys.executable, "-m", "pip", "install", "-q", "--prefer-binary",
        "lmdb", "rapidfuzz", "pyyaml", "opencv-python-headless",
    ])
    repo = WORK_DIR / "PaddleOCR"
    if not repo.exists():
        run(["git", "clone", "--depth", "1", "https://github.com/PaddlePaddle/PaddleOCR.git", str(repo)])
    return repo


def find_first(pattern: str) -> Path:
    matches = sorted(INPUT_ROOT.rglob(pattern))
    if not matches:
        raise FileNotFoundError(f"Cannot find {pattern} under {INPUT_ROOT}")
    return matches[0]


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def transfer_head_weights(repo: Path, pretrained_path: Path, target_dict_path: Path, out_ckpt_path: Path) -> dict:
    """Prune 18,710-char pretrained head to target_dict_path while preserving matching weights."""
    import numpy as np
    import paddle
    import yaml

    v6_cfgs = list(repo.rglob("*PP-OCRv6_small_rec*.yml")) + list(repo.rglob("*PP-OCRv6_small_rec*.yaml"))
    assert v6_cfgs, "Cannot find official PP-OCRv6_small_rec config in PaddleOCR repo"
    cfg = yaml.safe_load(v6_cfgs[0].read_text(encoding="utf-8"))
    orig_dict_path = repo / cfg["Global"]["character_dict_path"]
    assert orig_dict_path.is_file(), f"Missing official dict: {orig_dict_path}"

    orig_chars = orig_dict_path.read_text(encoding="utf-8").splitlines()
    target_chars = target_dict_path.read_text(encoding="utf-8").splitlines()

    # PaddleOCR CTCLabelDecode layout: [blank] + dict_chars + [space]
    # PaddleOCR NRTRLabelDecode layout: [sos, eos] + dict_chars + [space, unk]
    orig_ctc_vocab = ["<blank>"] + orig_chars + [" "]
    orig_ctc_idx = {ch: i for i, ch in enumerate(orig_ctc_vocab)}

    target_ctc_vocab = ["<blank>"] + target_chars + [" "]
    ctc_src_idx = []
    matched = 0
    missing_chars = []
    for ch in target_ctc_vocab:
        if ch in orig_ctc_idx:
            ctc_src_idx.append(orig_ctc_idx[ch])
            if ch not in {"<blank>", " "}:
                matched += 1
        else:
            # Try accent-stripped fallback for rare missing Vietnamese chars
            base = strip_accents(ch)
            if base in orig_ctc_idx:
                ctc_src_idx.append(orig_ctc_idx[base])
            else:
                ctc_src_idx.append(0)
            if ch not in {"<blank>", " "}:
                missing_chars.append(ch)

    state = paddle.load(str(pretrained_path))
    ctc_w = state["head.ctc_head.fc.weight"].numpy()  # [120, 18710]
    ctc_b = state["head.ctc_head.fc.bias"].numpy()    # [18710]
    assert ctc_w.shape[1] == len(orig_ctc_vocab), f"Unexpected CTC width {ctc_w.shape[1]} vs {len(orig_ctc_vocab)}"

    state["head.ctc_head.fc.weight"] = paddle.to_tensor(ctc_w[:, ctc_src_idx].astype(np.float32))
    state["head.ctc_head.fc.bias"] = paddle.to_tensor(ctc_b[ctc_src_idx].astype(np.float32))

    # NRTR head: [0=sos, 1=eos] + chars + [space, unk]
    orig_nrtr_len = len(orig_chars) + 4
    nrtr_src_idx = [0, 1]
    for ch in target_chars:
        if ch in orig_ctc_idx:
            # In NRTR, dict chars start at index 2 while CTC starts at index 1 (+1 offset)
            nrtr_src_idx.append(orig_ctc_idx[ch] + 1)
        else:
            base = strip_accents(ch)
            nrtr_src_idx.append((orig_ctc_idx[base] + 1) if base in orig_ctc_idx else orig_nrtr_len - 1)
    nrtr_src_idx.extend([orig_nrtr_len - 2, orig_nrtr_len - 1])  # space, unk

    gtc_emb = state["head.gtc_head.embedding.embedding.weight"].numpy()  # [18714, 384]
    gtc_prj_w = state["head.gtc_head.tgt_word_prj.weight"].numpy()       # [384, 18714]
    state["head.gtc_head.embedding.embedding.weight"] = paddle.to_tensor(gtc_emb[nrtr_src_idx, :].astype(np.float32))
    state["head.gtc_head.tgt_word_prj.weight"] = paddle.to_tensor(gtc_prj_w[:, nrtr_src_idx].astype(np.float32))
    if "head.gtc_head.tgt_word_prj.bias" in state:
        gtc_prj_b = state["head.gtc_head.tgt_word_prj.bias"].numpy()
        state["head.gtc_head.tgt_word_prj.bias"] = paddle.to_tensor(gtc_prj_b[nrtr_src_idx].astype(np.float32))

    paddle.save(state, str(out_ckpt_path))
    info = {
        "orig_dict_size": len(orig_chars),
        "target_dict_size": len(target_chars),
        "matched_chars": matched,
        "missing_chars": missing_chars,
        "new_ctc_shape": list(state["head.ctc_head.fc.weight"].shape),
    }
    print("[HEAD TRANSFER]", json.dumps(info, ensure_ascii=False), flush=True)
    return info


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


def prepare_mcocr(out_dir: Path, valid_chars: set[str]) -> dict:
    import cv2

    split_file = find_first("split.jsonl")
    mc_img_dir = INPUT_ROOT / "datasets/domixi1989/vietnamese-receipts-mc-ocr-2021/kie_data/kie_data/images"
    if not mc_img_dir.is_dir():
        mc_img_dir = INPUT_ROOT / "vietnamese-receipts-mc-ocr-2021/kie_data/kie_data/images"
    if not mc_img_dir.is_dir():
        for p in sorted(INPUT_ROOT.rglob("mcocr_public_145013*.jpg")):
            if "visualize" not in str(p):
                mc_img_dir = p.parent
                break
    assert mc_img_dir.is_dir(), f"MC-OCR images not found: {mc_img_dir}"

    rows = [json.loads(line) for line in split_file.read_text(encoding="utf-8").splitlines()]
    dev_ids = sorted(r["image_id"] for r in rows if r["split"] == "dev")
    rng = random.Random(42)
    rng.shuffle(dev_ids)
    val_from_dev = set(dev_ids[:81])

    fields_ok = {"SELLER", "ADDRESS", "TIMESTAMP", "TOTAL_COST"}
    lists = {"train": [], "val": [], "test": []}
    test_by_field = defaultdict(list)
    test_total_amounts = []
    skipped = 0

    for split in lists:
        (out_dir / split).mkdir(parents=True, exist_ok=True)

    for row in rows:
        raw_split = row["split"]
        if raw_split == "test":
            split = "test"
        elif raw_split == "used" or row["image_id"] in val_from_dev:
            split = "val"
        else:
            split = "train"

        img_path = mc_img_dir / row["image_id"]
        image = cv2.imread(str(img_path))
        if image is None:
            skipped += 1
            continue

        for idx, ann in enumerate(row["lines"]):
            field = ann["label"]
            if field not in fields_ok:
                continue
            label = unicodedata.normalize("NFC", ann["text"].strip())
            if not label or "\t" in label or "\n" in label or len(label) > MAX_TEXT_LEN:
                skipped += 1
                continue
            if any(ch not in valid_chars and ch != " " for ch in label):
                skipped += 1
                continue
            crop = crop_polygon_cv2(image, ann["segmentation"])
            if crop is None:
                skipped += 1
                continue
            rel = Path("mcocr") / split / f"{img_path.stem}_{idx:02d}.jpg"
            abs_path = out_dir.parent / rel
            cv2.imwrite(str(abs_path), crop, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            entry = f"{rel.as_posix()}\t{label}\n"
            lists[split].append(entry)
            if split == "test":
                test_by_field[field].append(entry)
                if field == "TOTAL_COST" and any(c.isdigit() for c in label):
                    test_total_amounts.append(entry)

    for split, entries in lists.items():
        (out_dir / f"{split}_list.txt").write_text("".join(entries), encoding="utf-8")
    for field, entries in test_by_field.items():
        (out_dir / f"test_{field.lower()}_list.txt").write_text("".join(entries), encoding="utf-8")
    (out_dir / "test_total_amounts_list.txt").write_text("".join(test_total_amounts), encoding="utf-8")

    return {
        "train": len(lists["train"]),
        "val": len(lists["val"]),
        "test": len(lists["test"]),
        "test_by_field": {k: len(v) for k, v in test_by_field.items()},
        "skipped": skipped,
    }


def fix_and_prepare_uit(out_dir: Path, valid_chars: set[str], repo: Path, pretrained_path: Path) -> dict:
    """Fix 0/90/180/270 orientation per image in UIT-MLReceipts using pretrained PP-OCRv6_small_rec."""
    import cv2
    import numpy as np
    import paddle
    import yaml
    from rapidfuzz.distance import Levenshtein

    train_json = find_first("train.json")
    uit_root = train_json.parent
    data = json.loads(train_json.read_text(encoding="utf-8"))
    images = {img["id"]: img for img in data["images"]}

    by_image = defaultdict(list)
    for ann in data["annotations"]:
        lbl = unicodedata.normalize("NFC", str(ann.get("text", "")).strip())
        if lbl in {"", "a", "###"} or "\t" in lbl or "\n" in lbl or len(lbl) > MAX_TEXT_LEN:
            continue
        if any(ch not in valid_chars and ch != " " for ch in lbl):
            continue
        by_image[ann["image_id"]].append((ann, lbl))

    sys.path.insert(0, str(repo))
    from ppocr.modeling.architectures import build_model
    from ppocr.postprocess import build_post_process
    from ppocr.utils.save_load import load_model

    v6_cfgs = list(repo.rglob("*PP-OCRv6_small_rec*.yml")) + list(repo.rglob("*PP-OCRv6_small_rec*.yaml"))
    cfg = yaml.safe_load(v6_cfgs[0].read_text(encoding="utf-8"))
    orig_dict = repo / cfg["Global"]["character_dict_path"]
    cfg["Global"]["character_dict_path"] = str(orig_dict)
    cfg["Global"]["pretrained_model"] = str(pretrained_path)
    cfg["Global"]["checkpoints"] = None
    post_cfg = cfg["PostProcess"]
    post_cfg["character_dict_path"] = str(orig_dict)
    post_cfg["use_space_char"] = cfg["Global"].get("use_space_char", True)
    post_op = build_post_process(post_cfg, cfg["Global"])
    char_num = len(getattr(post_op, "character"))
    cfg["Architecture"]["Head"]["out_channels_list"] = {
        "CTCLabelDecode": char_num,
        "SARLabelDecode": char_num + 2,
        "NRTRLabelDecode": char_num + 3,
    }
    model = build_model(cfg["Architecture"])
    load_model(cfg, model)
    model.eval()

    def predict_batch(crops_bgr: list) -> list[str]:
        if not crops_bgr:
            return []
        max_w = 320
        batch = np.zeros((len(crops_bgr), 3, 48, max_w), dtype=np.float32)
        for i, im in enumerate(crops_bgr):
            h, w = im.shape[:2]
            ratio = w / float(max(h, 1))
            rw = min(max_w, max(1, int(math.ceil(48 * ratio))))
            resized = cv2.resize(im, (rw, 48)).astype(np.float32)
            resized = (resized.transpose((2, 0, 1)) / 255.0 - 0.5) / 0.5
            batch[i, :, :, :rw] = resized
        with paddle.no_grad():
            preds = model(paddle.to_tensor(batch))
        return [d[0] for d in post_op(preds)]

    def rotate_crop(im, angle: int):
        if angle == 90:
            return cv2.rotate(im, cv2.ROTATE_90_CLOCKWISE)
        if angle == 180:
            return cv2.rotate(im, cv2.ROTATE_180)
        if angle == 270:
            return cv2.rotate(im, cv2.ROTATE_90_COUNTERCLOCKWISE)
        return im

    ids = sorted(by_image.keys())
    random.Random(42).shuffle(ids)
    val_ids = set(ids[:35])

    lists = {"train": [], "val": []}
    for s in lists:
        (out_dir / s).mkdir(parents=True, exist_ok=True)

    angle_counts = Counter()
    skipped = 0

    for img_id in ids:
        info = images[img_id]
        image = cv2.imread(str(uit_root / "train" / info["file_name"]))
        if image is None:
            skipped += len(by_image[img_id])
            continue
        ih, iw = image.shape[:2]
        raw_crops, valid_items = [], []
        for ann, lbl in by_image[img_id]:
            x, y, w, h = ann["bbox"]
            x1, y1 = max(0, math.floor(x)), max(0, math.floor(y))
            x2, y2 = min(iw, math.ceil(x + w)), min(ih, math.ceil(y + h))
            if x2 - x1 < 2 or y2 - y1 < 2:
                skipped += 1
                continue
            raw_crops.append(image[y1:y2, x1:x2])
            valid_items.append((ann, lbl))

        if not raw_crops:
            continue

        vert_frac = sum(1 for c in raw_crops if c.shape[0] > c.shape[1] * 1.3) / len(raw_crops)
        candidate_angles = [90, 270] if vert_frac >= 0.5 else [0, 180]

        best_angle, best_score = candidate_angles[0], -1.0
        for ang in candidate_angles:
            preds = predict_batch([rotate_crop(c, ang) for c in raw_crops])
            score = sum(
                Levenshtein.normalized_similarity(
                    strip_accents(p).lower().strip(),
                    strip_accents(lbl).lower().strip(),
                )
                for p, (_, lbl) in zip(preds, valid_items)
            )
            if score > best_score:
                best_score = score
                best_angle = ang

        angle_counts[best_angle] += 1
        split = "val" if img_id in val_ids else "train"
        for crop, (ann, lbl) in zip(raw_crops, valid_items):
            fixed = rotate_crop(crop, best_angle)
            rel = Path("uit") / split / f"{img_id}_{ann['id']}.jpg"
            cv2.imwrite(str(out_dir.parent / rel), fixed, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            lists[split].append(f"{rel.as_posix()}\t{lbl}\n")

    for split, entries in lists.items():
        (out_dir / f"{split}_list.txt").write_text("".join(entries), encoding="utf-8")

    del model
    paddle.device.cuda.empty_cache()
    return {"train": len(lists["train"]), "val": len(lists["val"]), "angle_counts": dict(angle_counts), "skipped": skipped}


def build_train_config(
    save_dir: Path,
    pretrained_model: str,
    dict_path: Path,
    data_root: Path,
    train_list: Path,
    val_list: Path,
    epochs: int,
    lr: float,
    warmup_epoch: int,
    batch_size: int = 64,
) -> dict:
    return {
        "Global": {
            "model_name": "PP-OCRv6_small_rec",
            "debug": False,
            "use_gpu": True,
            "epoch_num": epochs,
            "log_smooth_window": 20,
            "print_batch_step": 50,
            "save_model_dir": str(save_dir),
            "save_epoch_step": max(1, epochs // 3),
            "eval_batch_step": [0, 300],
            "cal_metric_during_train": True,
            "pretrained_model": pretrained_model,
            "checkpoints": None,
            "save_inference_dir": None,
            "use_visualdl": False,
            "character_dict_path": str(dict_path),
            "max_text_length": MAX_TEXT_LEN,
            "infer_mode": False,
            "use_space_char": True,
            "distributed": False,
            "d2s_train_image_shape": [3, 48, 640],
        },
        "Optimizer": {
            "name": "Adam",
            "beta1": 0.9,
            "beta2": 0.999,
            "lr": {"name": "Cosine", "learning_rate": lr, "warmup_epoch": warmup_epoch},
            "regularizer": {"name": "L2", "factor": 3.0e-5},
        },
        "Architecture": {
            "model_type": "rec",
            "algorithm": "SVTR_LCNet",
            "Transform": None,
            "Backbone": {"name": "PPLCNetV4", "model_size": "small"},
            "Head": {
                "name": "MultiHead",
                "head_list": [
                    {
                        "CTCHead": {
                            "Neck": {"name": "lightsvtr", "dims": 120, "depth": 2, "mlp_ratio": 2.0, "local_kernel": 7},
                            "Head": {"fc_decay": 1.0e-5},
                        }
                    },
                    {"NRTRHead": {"nrtr_dim": 384, "max_text_length": MAX_TEXT_LEN}},
                ],
            },
        },
        "Loss": {"name": "MultiLoss", "loss_config_list": [{"CTCLoss": None}, {"NRTRLoss": None}]},
        "PostProcess": {"name": "CTCLabelDecode"},
        "Metric": {"name": "RecMetric", "main_indicator": "acc"},
        "Train": {
            "dataset": {
                "name": "MultiScaleDataSet",
                "ds_width": False,
                "data_dir": str(data_root),
                "ext_op_transform_idx": 1,
                "label_file_list": [str(train_list)],
                "transforms": [
                    {"DecodeImage": {"img_mode": "BGR", "channel_first": False}},
                    {"RecAug": None},
                    {"MultiLabelEncode": {"gtc_encode": "NRTRLabelEncode"}},
                    {"KeepKeys": {"keep_keys": ["image", "label_ctc", "label_gtc", "length", "valid_ratio"]}},
                ],
            },
            "sampler": {
                "name": "MultiScaleSampler",
                "scales": [[640, 32], [640, 48], [640, 64]],
                "first_bs": batch_size,
                "fix_bs": False,
                "divided_factor": [8, 16],
                "is_training": True,
            },
            "loader": {"shuffle": True, "batch_size_per_card": batch_size, "drop_last": True, "num_workers": 4},
        },
        "Eval": {
            "dataset": {
                "name": "SimpleDataSet",
                "data_dir": str(data_root),
                "label_file_list": [str(val_list)],
                "transforms": [
                    {"DecodeImage": {"img_mode": "BGR", "channel_first": False}},
                    {"MultiLabelEncode": {"gtc_encode": "NRTRLabelEncode"}},
                    {"RecResizeImg": {"image_shape": [3, 48, 640]}},
                    {"KeepKeys": {"keep_keys": ["image", "label_ctc", "label_gtc", "length", "valid_ratio"]}},
                ],
            },
            "loader": {"shuffle": False, "drop_last": False, "batch_size_per_card": 64, "num_workers": 2},
        },
    }


def eval_split_paddle(repo: Path, base_cfg_path: Path, ckpt: Path, list_file: Path, tag: str) -> dict:
    import yaml

    cfg = yaml.safe_load(base_cfg_path.read_text(encoding="utf-8"))
    cfg["Global"]["pretrained_model"] = None
    cfg["Global"]["checkpoints"] = str(ckpt)
    cfg["Eval"]["dataset"]["label_file_list"] = [str(list_file)]
    cfg_path = WORK_DIR / f"eval_{tag}.yml"
    cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    out = run([sys.executable, "tools/eval.py", "-c", str(cfg_path)], cwd=repo, capture=True)
    acc_m = re.findall(r"acc:([0-9.]+)", out)
    ned_m = re.findall(r"norm_edit_dis:([0-9.]+)", out)
    return {
        "n": len(list_file.read_text(encoding="utf-8").splitlines()),
        "acc": round(float(acc_m[-1]), 4) if acc_m else None,
        "norm_edit_dis": round(float(ned_m[-1]), 4) if ned_m else None,
    }


def main() -> None:
    repo = install_deps()
    import paddle
    import yaml

    assert paddle.device.is_compiled_with_cuda(), "GPU not available!"

    dict_path = RELEASE_DIR / "vi_receipt_dict.txt"
    dict_path.write_text("\n".join(BASE_VI_CHARS) + "\n", encoding="utf-8")
    valid_chars = set(BASE_VI_CHARS)

    raw_pretrained = WORK_DIR / "PP-OCRv6_small_rec_pretrained.pdparams"
    if not raw_pretrained.is_file():
        urllib.request.urlretrieve(PRETRAINED_URL, str(raw_pretrained))

    # Transfer matching char weights from 18,710-char official head -> 230-char Vietnamese head
    pruned_pretrained = WORK_DIR / "PP-OCRv6_small_rec_vi_init.pdparams"
    transfer_info = transfer_head_weights(repo, raw_pretrained, dict_path, pruned_pretrained)

    data_root = WORK_DIR / "datasets"
    data_root.mkdir(parents=True, exist_ok=True)
    mcocr_dir = data_root / "mcocr"
    mc_stats = prepare_mcocr(mcocr_dir, valid_chars)
    uit_dir = data_root / "uit"
    uit_stats = fix_and_prepare_uit(uit_dir, valid_chars, repo, raw_pretrained)

    vt_root = find_first("train_list.txt").parent
    vt_link = data_root / "vintext"
    if not vt_link.exists():
        vt_link.symlink_to(vt_root)

    def prefix_list(src_list: Path, prefix: str) -> list[str]:
        out = []
        for line in src_list.read_text(encoding="utf-8").splitlines():
            rel, lbl = line.rsplit("\t", 1)
            lbl = unicodedata.normalize("NFC", lbl.strip())
            if lbl and len(lbl) <= MAX_TEXT_LEN and not any(ch not in valid_chars and ch != " " for ch in lbl):
                out.append(f"{prefix}/{rel}\t{lbl}\n")
        return out

    vt_train = prefix_list(vt_root / "train_list.txt", "vintext")
    mc_train = (mcocr_dir / "train_list.txt").read_text(encoding="utf-8").splitlines(keepends=True)
    mc_val = (mcocr_dir / "val_list.txt").read_text(encoding="utf-8").splitlines(keepends=True)
    uit_train = (uit_dir / "train_list.txt").read_text(encoding="utf-8").splitlines(keepends=True)
    uit_val = (uit_dir / "val_list.txt").read_text(encoding="utf-8").splitlines(keepends=True)

    rng = random.Random(42)
    s1_train = vt_train + mc_train * 4 + uit_train * 4
    rng.shuffle(s1_train)
    receipt_val = mc_val + uit_val

    s1_train_file = data_root / "stage1_train.txt"
    val_file = data_root / "receipt_val.txt"
    s1_train_file.write_text("".join(s1_train), encoding="utf-8")
    val_file.write_text("".join(receipt_val), encoding="utf-8")

    # Stage 1 Config & Epoch-0 Baseline Check (before any training)
    s1_dir = WORK_DIR / "stage1_model"
    s1_cfg = build_train_config(
        save_dir=s1_dir,
        pretrained_model=str(pruned_pretrained),
        dict_path=dict_path,
        data_root=data_root,
        train_list=s1_train_file,
        val_list=val_file,
        epochs=12,
        lr=2.0e-4,
        warmup_epoch=1,
        batch_size=64,
    )
    s1_cfg_path = WORK_DIR / "stage1_train.yml"
    s1_cfg_path.write_text(yaml.safe_dump(s1_cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")

    print("\n===== EPOCH 0 (TRANSFERRED HEAD BEFORE TRAINING) =====", flush=True)
    epoch0_cfg = yaml.safe_load(s1_cfg_path.read_text(encoding="utf-8"))
    epoch0_cfg["Global"]["checkpoints"] = str(pruned_pretrained)
    epoch0_cfg["Global"]["pretrained_model"] = None
    epoch0_cfg_path = WORK_DIR / "epoch0_eval.yml"
    epoch0_cfg_path.write_text(yaml.safe_dump(epoch0_cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    run([sys.executable, "tools/eval.py", "-c", str(epoch0_cfg_path)], cwd=repo)

    # Stage 1 Train
    run([sys.executable, "tools/train.py", "-c", str(s1_cfg_path)], cwd=repo)
    s1_best = s1_dir / "best_accuracy"
    assert s1_best.with_suffix(".pdparams").is_file()

    # Stage 2 Train (Receipt-focused polishing)
    vt_replay = rng.sample(vt_train, min(3000, len(vt_train)))
    s2_train = mc_train * 4 + uit_train * 3 + vt_replay
    rng.shuffle(s2_train)
    s2_train_file = data_root / "stage2_train.txt"
    s2_train_file.write_text("".join(s2_train), encoding="utf-8")

    s2_dir = WORK_DIR / "stage2_model"
    s2_cfg = build_train_config(
        save_dir=s2_dir,
        pretrained_model=str(s1_best),
        dict_path=dict_path,
        data_root=data_root,
        train_list=s2_train_file,
        val_list=val_file,
        epochs=10,
        lr=5.0e-5,
        warmup_epoch=1,
        batch_size=64,
    )
    s2_cfg_path = WORK_DIR / "stage2_train.yml"
    s2_cfg_path.write_text(yaml.safe_dump(s2_cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    run([sys.executable, "tools/train.py", "-c", str(s2_cfg_path)], cwd=repo)
    s2_best = s2_dir / "best_accuracy"
    assert s2_best.with_suffix(".pdparams").is_file()

    shutil.copy2(s2_best.with_suffix(".pdparams"), RELEASE_DIR / "best_accuracy.pdparams")
    shutil.copy2(s2_cfg_path, RELEASE_DIR / "stage2_train.yml")

    # Export clean Paddle inference model
    infer_dir = RELEASE_DIR / "paddle_infer"
    run(
        [
            sys.executable, "tools/export_model.py",
            "-c", str(s2_cfg_path),
            "-o", f"Global.pretrained_model={s2_best}",
            f"Global.save_inference_dir={infer_dir}",
        ],
        cwd=repo,
    )

    # Per-field evaluation on untouched MC-OCR test set (313 images)
    field_tests = {
        "ALL": mcocr_dir / "test_list.txt",
        "SELLER": mcocr_dir / "test_seller_list.txt",
        "ADDRESS": mcocr_dir / "test_address_list.txt",
        "TIMESTAMP": mcocr_dir / "test_timestamp_list.txt",
        "TOTAL_COST": mcocr_dir / "test_total_cost_list.txt",
        "TOTAL_AMOUNTS": mcocr_dir / "test_total_amounts_list.txt",
    }
    test_results = {}
    for name, lf in field_tests.items():
        if lf.is_file() and lf.stat().st_size > 0:
            print(f"\n===== TEST EVAL: {name} =====", flush=True)
            test_results[name] = eval_split_paddle(repo, s2_cfg_path, s2_best, lf, name.lower())

    summary = {
        "head_transfer": transfer_info,
        "mcocr_stats": mc_stats,
        "uit_stats": uit_stats,
        "mcocr_test_per_field": test_results,
    }
    (RELEASE_DIR / "eval_test_report.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("\n===== FINAL PER-FIELD REPORT (MC-OCR TEST) =====")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""LoRA-adapt PhoWhisper-tiny on Vietnamese speech from several domains."""

from __future__ import annotations

import asyncio
import csv
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tarfile
import time
import unicodedata
import zipfile
from collections import defaultdict
from functools import partial
from pathlib import Path, PurePosixPath


def install_if_missing(module: str, package: str) -> None:
    try:
        __import__(module)
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", package])


for _module, _package in (
    ("transformers", "transformers==4.46.3"),
    ("peft", "peft==0.13.2"),
    ("soundfile", "soundfile"),
    ("librosa", "librosa"),
    ("edge_tts", "edge-tts"),
    ("jiwer", "jiwer"),
):
    install_if_missing(_module, _package)

import librosa
import jiwer
import numpy as np
import soundfile as sf
import torch
import torch.distributed as dist
from peft import LoraConfig, PeftModel, TaskType, get_peft_model
from torch.nn.parallel import DistributedDataParallel as DDP
from torch.utils.data import DataLoader, Dataset, DistributedSampler
from transformers import WhisperForConditionalGeneration, WhisperProcessor, get_cosine_schedule_with_warmup


SEED = 4219
BASE_MODEL = "vinai/PhoWhisper-tiny"
SAMPLE_RATE = 16000
MAX_DEC_LEN = 128
EPOCHS = 3
BATCH_PER_GPU = 8
GRAD_ACCUM = 2
LR = 8e-5
INPUT_ROOT = Path("/kaggle/input")
OUT_DIR = Path("/kaggle/working/stt_multiset_lora")
WORK_DIR = Path("/kaggle/working/stt_multiset_work")

VI_NUM_WORDS = {
    "không": 0, "linh": 0, "lẻ": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3,
    "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "nhăm": 5, "sáu": 6, "bảy": 7,
    "tám": 8, "chín": 9, "mười": 10, "chục": 10, "mươi": 10, "trăm": 100,
    "rưỡi": 0.5,
}
SCALE_MULT = {"nghìn": 1_000, "ngàn": 1_000, "k": 1_000, "triệu": 1_000_000, "củ": 1_000_000, "tỷ": 1_000_000_000}
PUNCT = re.compile(r"[^\w\sÀ-ỹ]")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", (text or "").lower())
    return re.sub(r"\s+", " ", PUNCT.sub(" ", text)).strip()


def parse_small_vi_num(tokens: list[str]) -> int | None:
    if not tokens:
        return None
    total = cur = 0
    has_num = False
    for token in tokens:
        if token == "trăm":
            total += (cur or 1) * 100
            cur = 0
            has_num = True
        elif token in ("mươi", "chục"):
            total += (cur or 1) * 10
            cur = 0
            has_num = True
        elif token == "mười":
            total += 10
            cur = 0
            has_num = True
        elif token in VI_NUM_WORDS:
            cur = int(VI_NUM_WORDS[token])
            has_num = True
        else:
            break
    return total + cur if has_num else None


def normalize_vi_numbers_for_wer(text: str) -> str:
    tokens = normalize(text).split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        if tokens[i] not in VI_NUM_WORDS and tokens[i] not in ("mươi", "trăm"):
            out.append(tokens[i])
            i += 1
            continue
        j = i
        while j < len(tokens) and (tokens[j] in VI_NUM_WORDS or tokens[j] in ("mươi", "trăm")):
            j += 1
        value = parse_small_vi_num(tokens[i:j])
        has_scale = j < len(tokens) and tokens[j] in SCALE_MULT
        is_date = i > 0 and tokens[i - 1] in ("ngày", "tháng", "năm")
        if value is not None and ((j - i) >= 2 or has_scale or is_date):
            out.append(str(int(value)))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    return " ".join(out)


def wer_metrics(refs: list[str], hyps: list[str]) -> dict[str, float | int]:
    refs_raw, hyps_raw = [normalize(x) for x in refs], [normalize(x) for x in hyps]
    refs_num = [normalize_vi_numbers_for_wer(x) for x in refs]
    hyps_num = [normalize_vi_numbers_for_wer(x) for x in hyps]
    return {
        "samples": len(refs),
        "raw_WER_pct": round(100 * jiwer.wer(refs_raw, hyps_raw), 3) if refs else 0.0,
        "number_normalized_WER_pct": round(100 * jiwer.wer(refs_num, hyps_num), 3) if refs else 0.0,
    }


def find_one(pattern: str) -> Path:
    matches = list(INPUT_ROOT.rglob(pattern))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one {pattern}, found {matches}")
    return matches[0]


def stable_mod(text: str, modulus: int) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16) % modulus


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def resolve_audio_dir(manifest: Path, cache: Path) -> Path:
    audio_dir = manifest.parent / "audio"
    if audio_dir.is_dir():
        return audio_dir
    archive = manifest.parent / "audio.zip"
    if not archive.is_file():
        raise RuntimeError(f"Neither audio directory nor audio.zip exists beside {manifest}")
    cache.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zipped:
        for member in zipped.infolist():
            if member.is_dir() or Path(member.filename).suffix.lower() != ".wav":
                continue
            target = cache / Path(member.filename).name
            if not target.is_file():
                with zipped.open(member) as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
    return cache


def extract_vivos(root: Path) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    train_prompts = root / "train" / "prompts.txt"
    test_prompts = root / "test" / "prompts.txt"
    if not train_prompts.is_file() or not test_prompts.is_file():
        raise RuntimeError(f"VIVOS train/test prompts.txt not found under {root}")
    wavs = {p.stem: p for p in root.rglob("*.wav")}
    train: list[dict[str, str]] = []
    dev: list[dict[str, str]] = []
    test: list[dict[str, str]] = []
    for split, prompt_path in (("train", train_prompts), ("test", test_prompts)):
        for line in prompt_path.read_text(encoding="utf-8").splitlines():
            parts = line.strip().split(maxsplit=1)
            if len(parts) != 2:
                continue
            utt, text = parts
            wav = wavs.get(utt)
            if wav is None:
                raise RuntimeError(f"Missing VIVOS wav for {utt}")
            row = {"wav": str(wav), "text": text, "dataset": "vivos"}
            if split == "test":
                test.append(row)
            elif int(utt.split("_")[0].removeprefix("VIVOSSPK")) % 10 == 7:
                dev.append(row)
            else:
                train.append(row)
    assert len(test) == 760 and len(train) > 9_000 and len(dev) > 500
    return train, dev, test


def load_pcm(path: str) -> np.ndarray:
    pcm, rate = sf.read(path, dtype="float32")
    if pcm.ndim == 2:
        pcm = pcm.mean(axis=1)
    if rate != SAMPLE_RATE:
        pcm = librosa.resample(pcm, orig_sr=rate, target_sr=SAMPLE_RATE)
    return np.asarray(pcm, dtype=np.float32)


def make_finvoice_texts(n: int, seed: int) -> list[dict[str, str]]:
    names = ["Nam", "Minh", "Hùng", "Lan", "Hoa", "Tuấn", "Hải", "Trang"]
    groups = ["Du lịch Đà Lạt", "Ăn trưa văn phòng", "Tiền nhà", "Sinh nhật"]
    amounts = ["35 nghìn", "50 nghìn", "65 nghìn", "120 nghìn", "250 nghìn", "500 nghìn", "1 triệu 2", "2 triệu", "3 triệu rưỡi", "10 triệu", "45 ngàn", "80 nghìn", "150 nghìn"]
    foods = ["ăn trưa", "cà phê sữa", "bún bò", "cơm tấm", "đổ xăng", "mua thuốc", "đi siêu thị", "gửi xe"]
    rng = random.Random(seed)
    out = []
    for i in range(n):
        person, group, amount, food = rng.choice(names), rng.choice(groups), rng.choice(amounts), rng.choice(foods)
        day, month, template = rng.randint(1, 28), rng.randint(1, 12), i % 8
        text = (
            f"Hôm nay tôi chi {amount} tiền {food}", f"Ghi khoản {food} hết {amount}",
            f"Tôi vay {person} {amount}", f"Tôi cho {person} vay {amount}",
            f"Thu quỹ nhóm {group} {amount}", f"Chi quỹ nhóm {group} {amount}",
            f"Tạo lịch nhắc chi hàng tháng {amount} từ ngày {day:02d} tháng {month:02d}",
            f"Tháng này tôi đã tiêu bao nhiêu tiền {food}",
        )[template]
        out.append({"id": f"ft_{seed}_{i:04d}", "text": text})
    return out


async def synthesize_finvoice(items: list[dict[str, str]], directory: Path) -> list[dict[str, str]]:
    import edge_tts

    directory.mkdir(parents=True, exist_ok=True)
    voices = [("vi-VN-HoaiMyNeural", "+0%", "+0Hz"), ("vi-VN-NamMinhNeural", "+0%", "+0Hz"),
              ("vi-VN-HoaiMyNeural", "+10%", "+2Hz"), ("vi-VN-NamMinhNeural", "-8%", "-2Hz")]
    sem = asyncio.Semaphore(6)
    failed = []

    async def one(i: int, item: dict[str, str]) -> None:
        wav_path = directory / f"{item['id']}.wav"
        item["wav"] = str(wav_path)
        if wav_path.is_file() and wav_path.stat().st_size > 1000:
            return
        mp3_path = directory / f"{item['id']}.mp3"
        voice, rate, pitch = voices[i % len(voices)]
        async with sem:
            for attempt in range(3):
                try:
                    await edge_tts.Communicate(item["text"], voice, rate=rate, pitch=pitch).save(str(mp3_path))
                    pcm, _ = librosa.load(str(mp3_path), sr=SAMPLE_RATE, mono=True)
                    rng = np.random.default_rng(SEED + i)
                    pcm = np.concatenate((np.zeros(int(rng.uniform(.3, 1.0) * SAMPLE_RATE), dtype=np.float32), pcm.astype(np.float32),
                                          np.zeros(int(rng.uniform(.3, 1.0) * SAMPLE_RATE), dtype=np.float32)))
                    pcm = np.clip(pcm * rng.uniform(.75, 1.05) + rng.normal(0, .002, len(pcm)), -.99, .99)
                    sf.write(wav_path, pcm, SAMPLE_RATE)
                    mp3_path.unlink(missing_ok=True)
                    return
                except Exception:
                    await asyncio.sleep(.5 * (attempt + 1))
            failed.append(item["id"])

    await asyncio.gather(*(one(i, item) for i, item in enumerate(items)))
    if failed:
        print(f"[TTS] failed={len(failed)} / {len(items)}", flush=True)
    return [it for it in items if Path(it.get("wav", "")).is_file()]


def build_all_data(need_synthesize: bool) -> dict[str, list[dict[str, str]]]:
    life_manifest = find_one("manifest.csv")
    aux_manifest = find_one("aux_manifest.csv")
    vivos_root = find_one("vivos")
    life_audio = resolve_audio_dir(life_manifest, WORK_DIR / "lifemate_audio")
    aux_audio = resolve_audio_dir(aux_manifest, WORK_DIR / "aux_audio")
    life_rows = read_csv(life_manifest)
    life_train, life_dev, life_test = [], [], []
    for row in life_rows:
        wav = str(life_audio / Path(row["file"]).name)
        item = {"wav": wav, "text": row["text"], "dataset": "lifemate", "finance_task": row.get("finance_task", "0")}
        if row["eval_split"] == "holdout":
            life_test.append(item)
        elif stable_mod(row["task_id"], 5) == 1:
            life_dev.append(item)
        else:
            life_train.append(item)
    assert len(life_test) == 1067 and len(life_train) > 2_800 and len(life_dev) > 500

    vivos_train, vivos_dev, vivos_test = extract_vivos(vivos_root)
    aux_rows = read_csv(aux_manifest)
    g_train, g_test, finvoice_test = [], [], []
    for row in aux_rows:
        wav = str(aux_audio / Path(row["file"]).name)
        item = {"wav": wav, "text": row["text"], "dataset": row["dataset"]}
        if row["dataset"] == "g_group_finance":
            (g_test if row["split"] == "holdout" else g_train).append(item)
        elif row["dataset"] == "finvoice_test":
            finvoice_test.append(item)
    assert len(g_train) > 350 and len(g_test) > 80 and len(finvoice_test) == 120

    fv_train: list[dict[str, str]] = []
    fv_dev: list[dict[str, str]] = []
    if need_synthesize:
        train_meta = make_finvoice_texts(540, SEED + 111)
        fv_train = asyncio.run(synthesize_finvoice(train_meta[:480], WORK_DIR / "finvoice_train"))
        fv_dev = asyncio.run(synthesize_finvoice(train_meta[480:], WORK_DIR / "finvoice_dev"))
        assert len(fv_train) >= 400 and len(fv_dev) >= 45

    result = {
        "train_lifemate": life_train, "dev_lifemate": life_dev, "test_lifemate": life_test,
        "train_vivos": vivos_train, "dev_vivos": vivos_dev, "test_vivos": vivos_test,
        "train_ggroup": g_train, "test_ggroup": g_test,
        "train_finvoice": fv_train, "dev_finvoice": fv_dev, "test_finvoice": finvoice_test,
    }
    print("[DATA] " + json.dumps({k: len(v) for k, v in result.items()}, ensure_ascii=False), flush=True)
    return result


def sample_epoch(data: dict[str, list[dict[str, str]]], epoch: int) -> list[dict[str, str]]:
    rng = random.Random(SEED + epoch)
    quotas = {"train_lifemate": 6000, "train_vivos": 5000, "train_ggroup": 500, "train_finvoice": 500}
    sampled = []
    for key, amount in quotas.items():
        pool = data[key]
        if key == "train_vivos" and len(pool) >= amount:
            sampled.extend(rng.sample(pool, amount))
        elif pool:
            sampled.extend(rng.choices(pool, k=amount))
    rng.shuffle(sampled)
    assert len(sampled) == sum(quotas.values())
    return sampled


def eval_groups(data: dict[str, list[dict[str, str]]]) -> dict[str, list[dict[str, str]]]:
    return {
        "lifemate_holdout": data["test_lifemate"],
        "lifemate_finance_holdout": [x for x in data["test_lifemate"] if x["finance_task"] == "1"],
        "vivos_test": data["test_vivos"],
        "g_group_holdout": data["test_ggroup"],
        "finvoice_test": data["test_finvoice"],
    }


class SpeechDataset(Dataset):
    def __init__(self, rows: list[dict[str, str]]):
        self.rows = rows

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> dict[str, str]:
        return self.rows[index]


def build_batch(items: list[dict[str, str]], processor: WhisperProcessor, augment: bool) -> dict[str, torch.Tensor]:
    # Feature extraction across the whole batch avoids padded singleton work.
    tok = processor.tokenizer
    eot = tok.convert_tokens_to_ids("<|endoftext|>")
    sot, vi, transcribe, nots = [tok.convert_tokens_to_ids(t) for t in ("<|startoftranscript|>", "<|vi|>", "<|transcribe|>", "<|notimestamps|>")]
    waves, drows, lrows = [], [], []
    for item in items:
        pcm = load_pcm(item["wav"])
        if augment:
            rng = np.random.default_rng()
            pcm = pcm * rng.uniform(.75, 1.15)
            if rng.random() < .6:
                pcm += rng.normal(0, rng.uniform(.001, .005), len(pcm)).astype(np.float32)
            pcm = np.clip(pcm, -1, 1)
        waves.append(pcm[:30 * SAMPLE_RATE])
        ids = tok.encode(item["text"], add_special_tokens=False)[:MAX_DEC_LEN - 8]
        drows.append([sot, vi, transcribe, nots] + ids)
        lrows.append([-100, -100, -100] + ids + [eot])
    feats = processor.feature_extractor(waves, sampling_rate=SAMPLE_RATE, return_tensors="pt").input_features
    width = max(map(len, drows))
    dec = torch.full((len(items), width), eot, dtype=torch.long)
    labels = torch.full((len(items), width), -100, dtype=torch.long)
    for i, (drow, lrow) in enumerate(zip(drows, lrows)):
        dec[i, :len(drow)] = torch.tensor(drow)
        labels[i, :len(lrow)] = torch.tensor(lrow)
    return {"input_features": feats, "decoder_input_ids": dec, "labels": labels}


@torch.no_grad()
def validation_loss(model: torch.nn.Module, processor: WhisperProcessor, groups: dict[str, list[dict[str, str]]], device: torch.device) -> float:
    model.eval()
    losses = []
    for key in ("dev_lifemate", "dev_vivos", "dev_finvoice"):
        rows = groups.get(key, [])
        if not rows:
            continue
        rows = rows[:256]
        per_batch = []
        for start in range(0, len(rows), 8):
            batch = build_batch(rows[start:start + 8], processor, augment=False)
            batch = {k: v.to(device) for k, v in batch.items()}
            with torch.autocast("cuda", dtype=torch.float16):
                per_batch.append(float(model(**batch).loss.item()))
        losses.append(float(np.mean(per_batch)))
    model.train()
    return float(np.mean(losses))


def train_worker() -> None:
    rank = int(os.environ["RANK"])
    local_rank = int(os.environ["LOCAL_RANK"])
    world = int(os.environ["WORLD_SIZE"])
    dist.init_process_group("nccl")
    torch.cuda.set_device(local_rank)
    device = torch.device("cuda", local_rank)
    torch.manual_seed(SEED + rank)
    np.random.seed(SEED + rank)
    random.seed(SEED + rank)

    data = json.loads((WORK_DIR / "items.json").read_text(encoding="utf-8"))
    for rows in data.values():
        for row in rows:
            row["wav"] = str(Path(row["wav"]))
    processor = WhisperProcessor.from_pretrained(BASE_MODEL)
    base = WhisperForConditionalGeneration.from_pretrained(BASE_MODEL)
    base.config.use_cache = False
    model = get_peft_model(base, LoraConfig(
        r=8, lora_alpha=16, lora_dropout=0.05, bias="none",
        target_modules=["q_proj", "v_proj"], task_type=TaskType.SEQ_2_SEQ_LM,
    )).to(device)
    if rank == 0:
        model.print_trainable_parameters()
    model = DDP(model, device_ids=[local_rank], output_device=local_rank, find_unused_parameters=False)
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR, weight_decay=.01)
    scaler = torch.amp.GradScaler("cuda")
    steps_per_epoch = math.ceil(math.ceil(12000 / (BATCH_PER_GPU * world)) / GRAD_ACCUM)
    total_steps = steps_per_epoch * EPOCHS
    scheduler = get_cosine_schedule_with_warmup(optimizer, max(1, int(total_steps * .1)), total_steps)
    best_loss = float("inf")
    best_path = OUT_DIR / "best_adapter"
    if rank == 0:
        OUT_DIR.mkdir(parents=True, exist_ok=True)

    for epoch in range(EPOCHS):
        rows = sample_epoch(data, epoch)
        dataset = SpeechDataset(rows)
        sampler = DistributedSampler(dataset, num_replicas=world, rank=rank, shuffle=True, seed=SEED + epoch)
        loader = DataLoader(dataset, batch_size=BATCH_PER_GPU, sampler=sampler, num_workers=2,
                            pin_memory=True, collate_fn=partial(build_batch, processor=processor, augment=True), persistent_workers=True)
        sampler.set_epoch(epoch)
        model.train()
        optimizer.zero_grad(set_to_none=True)
        running_loss = 0.0
        optimizer_steps = 0
        for step, batch in enumerate(loader):
            batch = {k: v.to(device, non_blocking=True) for k, v in batch.items()}
            sync = (step + 1) % GRAD_ACCUM == 0 or step + 1 == len(loader)
            context = torch.enable_grad() if sync else model.no_sync()
            with context:
                with torch.autocast("cuda", dtype=torch.float16):
                    loss = model(**batch).loss
                scaler.scale(loss / GRAD_ACCUM).backward()
            running_loss += float(loss.detach())
            if sync:
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimizer)
                scaler.update()
                scheduler.step()
                optimizer.zero_grad(set_to_none=True)
                optimizer_steps += 1
            if rank == 0 and (step + 1) % 100 == 0:
                print(f"[TRAIN] epoch={epoch+1}/{EPOCHS} step={step+1}/{len(loader)} loss={running_loss/(step+1):.4f}", flush=True)

        dist.barrier()
        val_tensor = torch.zeros(1, device=device)
        if rank == 0:
            val_tensor[0] = validation_loss(model.module, processor, data, device)
        dist.broadcast(val_tensor, src=0)
        val_loss = float(val_tensor.item())
        if rank == 0:
            print(f"[EPOCH] {epoch+1}/{EPOCHS} train_loss={running_loss/max(1,len(loader)):.4f} val_loss={val_loss:.4f} steps={optimizer_steps}", flush=True)
            if val_loss < best_loss:
                best_loss = val_loss
                model.module.save_pretrained(best_path)
                processor.save_pretrained(OUT_DIR / "processor")
                (OUT_DIR / "training.json").write_text(json.dumps({"best_val_loss": best_loss, "epoch": epoch + 1, "train_samples_per_epoch": len(rows), "world_size": world}, indent=2) + "\n")
        dist.barrier()

    dist.destroy_process_group()


@torch.no_grad()
def transcribe_items(model: WhisperForConditionalGeneration, processor: WhisperProcessor, rows: list[dict[str, str]], device: torch.device) -> list[str]:
    model.eval()
    forced = processor.tokenizer.get_decoder_prompt_ids(language="vi", task="transcribe")
    result: list[str] = []
    for start in range(0, len(rows), 8):
        batch = rows[start:start + 8]
        waves = [load_pcm(x["wav"])[:30 * SAMPLE_RATE] for x in batch]
        features = processor.feature_extractor(waves, sampling_rate=SAMPLE_RATE, return_tensors="pt").input_features.to(device)
        with torch.autocast("cuda", dtype=torch.float16):
            tokens = model.generate(features, forced_decoder_ids=forced, max_new_tokens=MAX_DEC_LEN,
                                    num_beams=1, do_sample=False)
        result.extend(x.strip() for x in processor.tokenizer.batch_decode(tokens, skip_special_tokens=True))
    return result


def save_predictions(base_preds: dict[str, list[str]], tuned_preds: dict[str, list[str]], groups: dict[str, list[dict[str, str]]]) -> None:
    out_csv = OUT_DIR / "predictions.csv"
    with out_csv.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["dataset", "split", "file", "reference", "base_hypothesis", "tuned_hypothesis"])
        writer.writeheader()
        for key, rows in groups.items():
            for i, row in enumerate(rows):
                writer.writerow({"dataset": row["dataset"], "split": key, "file": row["wav"].split("/")[-1],
                                 "reference": row["text"], "base_hypothesis": base_preds[key][i], "tuned_hypothesis": tuned_preds[key][i]})


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    if "--worker" in sys.argv:
        if torch.cuda.device_count() != 2:
            raise RuntimeError(f"Expected two T4 GPUs, found {torch.cuda.device_count()}")
        print(f"[GPU] workers={torch.cuda.device_count()} {torch.cuda.get_device_name(0)} + {torch.cuda.get_device_name(1)}", flush=True)
        train_worker()
        return

    if not torch.cuda.is_available() or torch.cuda.device_count() != 2:
        raise RuntimeError(f"Kaggle must provide T4 x2. GPUs visible={torch.cuda.device_count()}")
    print(f"[GPU] {torch.cuda.get_device_name(0)} + {torch.cuda.get_device_name(1)}", flush=True)
    aux_manifest = find_one("aux_manifest.csv")
    data = build_all_data(need_synthesize=True)
    # Keep only paths/text and metadata serializable for the distributed worker.
    (WORK_DIR / "items.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    processor = WhisperProcessor.from_pretrained(BASE_MODEL)
    device = torch.device("cuda:0")
    base = WhisperForConditionalGeneration.from_pretrained(BASE_MODEL).to(device).half()
    holdouts = eval_groups(data)
    base_preds: dict[str, list[str]] = {}
    for key, rows in holdouts.items():
        base_preds[key] = transcribe_items(base, processor, rows, device)
        print(f"[BASE] {key} {wer_metrics([x['text'] for x in rows], base_preds[key])}", flush=True)
    del base
    torch.cuda.empty_cache()

    train_cmd = [sys.executable, "-m", "torch.distributed.run", "--standalone", "--nnodes=1", "--nproc_per_node=2", __file__, "--worker"]
    print("[TRAIN] starting DDP LoRA on both T4 GPUs", flush=True)
    subprocess.run(train_cmd, check=True)

    base = WhisperForConditionalGeneration.from_pretrained(BASE_MODEL).to(device).half()
    peft_model = PeftModel.from_pretrained(base, OUT_DIR / "best_adapter")
    tuned = peft_model.merge_and_unload()
    tuned.config.use_cache = True
    tuned_preds: dict[str, list[str]] = {}
    summary: dict[str, object] = {"base_model": BASE_MODEL, "train_method": "LoRA r=8 on q/v projections, two T4 GPUs",
                                  "train_counts": {k: len(data[k]) for k in ("train_lifemate", "train_vivos", "train_ggroup", "train_finvoice")},
                                  "metrics": {}}
    for key, rows in holdouts.items():
        tuned_preds[key] = transcribe_items(tuned, processor, rows, device)
        base_metrics = wer_metrics([x["text"] for x in rows], base_preds[key])
        tuned_metrics = wer_metrics([x["text"] for x in rows], tuned_preds[key])
        summary["metrics"][key] = {"base": base_metrics, "tuned": tuned_metrics}
        print(f"[TUNED] {key} {tuned_metrics}", flush=True)
    save_predictions(base_preds, tuned_preds, holdouts)
    final_model = OUT_DIR / "merged_model"
    tuned.save_pretrained(final_model, safe_serialization=True)
    processor.save_pretrained(final_model)
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()

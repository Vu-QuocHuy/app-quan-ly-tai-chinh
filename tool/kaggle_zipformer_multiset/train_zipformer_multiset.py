#!/usr/bin/env python3
"""Fine-tune the app's Vietnamese Zipformer on its actual ASR datasets."""

from __future__ import annotations

import csv
import io
import tempfile
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path
from typing import Any

os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                  HF_HUB_DOWNLOAD_TIMEOUT="180", HF_HUB_DISABLE_XET="1")
import librosa
import numpy as np
import soundfile as sf
import torch
import torchaudio
import torch.distributed as dist
from huggingface_hub import hf_hub_download
from torch.nn.parallel import DistributedDataParallel as DDP
from torch.utils.data import DataLoader, Dataset
from torch.utils.data.distributed import DistributedSampler


MODEL_ID = "hynt/Zipformer-30M-RNNT-6000h"
INPUT_ROOT = Path("/kaggle/input")
OUT_DIR = Path("/kaggle/working/zipformer_multiset")
WORK_DIR = Path("/kaggle/working/zipformer_v4_final_work")
SAMPLE_RATE = 16000
FEATURE_DIM = 80
EPOCHS = 3
PATIENCE = 2
BATCH_PER_GPU = 2
GRAD_ACCUM = 2
LR = 1e-6
SEED = 4219
BLANK_ID = 0
MAX_TARGET_TOKENS = 120


def hz_to_mel(hz: float) -> float:
    return 1127.0 * math.log(1.0 + hz / 700.0)


def make_mel_banks() -> np.ndarray:
    n_fft_bins = 512 // 2
    mel_low, mel_high = hz_to_mel(20.0), hz_to_mel(7600.0)
    delta = (mel_high - mel_low) / (FEATURE_DIM + 1)
    banks = np.zeros((FEATURE_DIM, n_fft_bins + 1), dtype=np.float32)
    for b in range(FEATURE_DIM):
        left, center, right = (mel_low + b * delta, mel_low + (b + 1) * delta,
                               mel_low + (b + 2) * delta)
        for k in range(n_fft_bins + 1):
            mel = hz_to_mel(16000.0 / 512 * k)
            if left < mel < right:
                banks[b, k] = ((mel - left) / (center - left) if mel <= center
                               else (right - mel) / (right - center))
    return banks


MEL_BANKS = make_mel_banks()
POVEY = np.power(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399), 0.85).astype(np.float32)


def extract_fbank(pcm: np.ndarray) -> np.ndarray:
    """Same 16 kHz, 80-bin Kaldi-compatible fbank used by the Android engine."""
    n = len(pcm)
    frames = (n + 80) // 160
    if frames <= 0:
        return np.zeros((1, FEATURE_DIM), dtype=np.float32)
    out = np.empty((frames, FEATURE_DIM), dtype=np.float32)
    for t in range(frames):
        start = t * 160 + 80 - 200
        idx = np.arange(start, start + 400)
        while np.any((idx < 0) | (idx >= n)):
            idx = np.where(idx < 0, -idx - 1, idx)
            idx = np.where(idx >= n, 2 * n - 1 - idx, idx)
        frame = pcm[idx].astype(np.float32, copy=True)
        frame -= frame.mean()
        pre = np.empty_like(frame)
        pre[0] = frame[0] * 0.03
        pre[1:] = frame[1:] - 0.97 * frame[:-1]
        fft_in = np.zeros(512, dtype=np.float32)
        fft_in[:400] = pre * POVEY
        spec = np.fft.rfft(fft_in)
        power = (spec.real ** 2 + spec.imag ** 2).astype(np.float32)
        out[t] = np.log(np.maximum(MEL_BANKS @ power, 1.1920929e-7))
    return out


def load_pcm(path: str) -> np.ndarray:
    pcm, rate = sf.read(path, dtype="float32")
    if pcm.ndim == 2:
        pcm = pcm.mean(axis=1)
    if rate != SAMPLE_RATE:
        pcm = librosa.resample(pcm, orig_sr=rate, target_sr=SAMPLE_RATE)
    pcm = np.asarray(pcm, dtype=np.float32)[: 30 * SAMPLE_RATE]
    return np.pad(pcm, (0, 4800))


def find_one(pattern: str) -> Path:
    matches = list(INPUT_ROOT.rglob(pattern))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one {pattern} under {INPUT_ROOT}, found {matches}")
    return matches[0]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def resolve_audio_dir(manifest: Path, cache: Path) -> Path:
    audio = manifest.parent / "audio"
    if audio.is_dir():
        return audio
    archive = manifest.parent / "audio.zip"
    if not archive.is_file():
        raise RuntimeError(f"No audio directory or audio.zip beside {manifest}")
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


def stable_mod(value: str, modulus: int) -> int:
    return int(hashlib.sha256(value.encode()).hexdigest()[:8], 16) % modulus


def load_tokenizer() -> tuple[Any, dict[str, int], list[str]]:
    try:
        import sentencepiece as spm
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "sentencepiece"], check=True)
        import sentencepiece as spm
    bpe_path = hf_hub_download(MODEL_ID, "bpe.model")
    token_path = hf_hub_download(MODEL_ID, "config.json")  # this repo stores tokens.txt under this name
    piece_to_id: dict[str, int] = {}
    id_to_piece: list[str] = []
    for line in Path(token_path).read_text(encoding="utf-8").splitlines():
        fields = line.rsplit(maxsplit=1)
        if len(fields) == 2:
            piece, index = fields
            idx = int(index)
            piece_to_id[piece] = idx
            if len(id_to_piece) <= idx:
                id_to_piece.extend([""] * (idx + 1 - len(id_to_piece)))
            id_to_piece[idx] = piece
    return spm.SentencePieceProcessor(model_file=bpe_path), piece_to_id, id_to_piece


def encode_text(text: str, sp: Any, piece_to_id: dict[str, int]) -> list[int]:
    # The model has no '?' piece. Do not train it to emit <unk> after questions.
    target = unicodedata.normalize("NFC", text).upper().replace("?", " ")
    pieces = sp.encode(target, out_type=str)
    ids = [piece_to_id.get(piece, 2) for piece in pieces[:MAX_TARGET_TOKENS]]
    if not ids:
        raise RuntimeError(f"Empty BPE target for text: {text!r}")
    return ids


def extract_vivos(root: Path, sp: Any, piece_to_id: dict[str, int]) -> tuple[list[dict], list[dict], list[dict]]:
    wavs = {p.stem: p for p in root.rglob("*.wav")}
    train, dev, test = [], [], []
    for split in ("train", "test"):
        prompts = root / split / "prompts.txt"
        if not prompts.is_file():
            raise RuntimeError(f"Missing {prompts}")
        for line in prompts.read_text(encoding="utf-8").splitlines():
            fields = line.strip().split(maxsplit=1)
            if len(fields) != 2:
                continue
            utt, text = fields
            wav = wavs.get(utt)
            if wav is None:
                raise RuntimeError(f"Missing VIVOS wav {utt}")
            row = {"wav": str(wav), "text": text, "dataset": "vivos",
                   "tokens": encode_text(text, sp, piece_to_id)}
            if split == "test":
                test.append(row)
            elif int(utt.split("_")[0].removeprefix("VIVOSSPK")) % 10 == 7:
                dev.append(row)
            else:
                train.append(row)
    assert len(test) == 760 and len(train) > 9000 and len(dev) > 500
    return train, dev, test


V2_TRAIN_HASHES = ""  # Embedded by interactive.py for the Kaggle notebook.
HF = {"vietspeech": "NhutP/VietSpeech", "bud500": "linhtran92/viet_bud500",
      "vivoice": "capleaf/viVoice"}


def add_sources(data, sp, vocab):
    from huggingface_hub import HfApi
    import pyarrow.parquet as pq

    token = os.environ["HF_TOKEN"]
    api = HfApi(token=token)
    for repo in HF.values():
        print("[ACCESS]", repo, flush=True)
        api.auth_check(repo_id=repo, repo_type="dataset")
    seen = {" ".join(norm(r["text"])) for group in data.values() for r in group}
    revisions = dict(vietspeech="0f18688afa9b64ea515d3fdaad850999b86a0f52",
                     bud500="4b30571f395781fddc3a4946fb378648f8572714",
                     vivoice="693e9882c8e73b31e96a723741fa1861c3252b75")
    import base64
    if V2_TRAIN_HASHES:
        packed = base64.b64decode(V2_TRAIN_HASHES)
    else:
        raise RuntimeError("Generate the notebook with interactive.py to embed the V2 exclusion list")
    old = {packed[i:i+8] for i in range(0, len(packed), 8)}
    assert len(old) == 45000
    # Rebuild all three original splits before introducing any new references.
    for name, fresh in [(key, phase) for phase in (False, True) for key in HF]:
        if fresh:
            seen.update(" ".join(norm(finvoice_reference(r["text"]))) for r in data["test_finvoice"])
        repo = HF[name]
        limit = 3600 if fresh else 3200
        info = api.dataset_info(repo, revision=revisions[name])
        files = sorted(f.rfilename for f in info.siblings
                       if "train" in f.rfilename and f.rfilename.endswith(".parquet"))
        random.Random(SEED).shuffle(files)
        if fresh:
            files.reverse()
        folder = Path("/kaggle/temp") / (name + "_fresh" if fresh else name)
        folder.mkdir(parents=True, exist_ok=True)
        rows = []
        for filename in files[:24]:
            print("[DOWNLOAD]", repo, filename, flush=True)
            with tempfile.TemporaryDirectory(dir=folder) as cache:
                path = hf_hub_download(repo, filename, repo_type="dataset", token=token,
                                       revision=info.sha, cache_dir=cache)
                table = pq.ParquetFile(path)
                cols = table.schema_arrow.names
                label = next((k for k in ("transcription", "text", "sentence", "transcript") if k in cols), None)
                if not label or "audio" not in cols:
                    raise RuntimeError(f"{repo} unexpected schema {cols}")
                for batch in table.iter_batches(batch_size=8, use_threads=False, columns=["audio", label]):
                    for row in batch.to_pylist():
                        sentence = " ".join(norm(row[label]))
                        if not sentence or sentence in seen or any(c.isdigit() for c in sentence):
                            continue
                        if fresh and (not vietnamese(sentence) or hashlib.sha256(sentence.encode()).digest()[:8] in old):
                            continue
                        audio = row["audio"]
                        raw = audio.get("bytes") if isinstance(audio, dict) else audio
                        if not raw:
                            continue
                        ids = encode_text(sentence, sp, vocab)
                        if 2 in ids or len(ids) >= MAX_TARGET_TOKENS:
                            continue
                        try:
                            pcm, rate = sf.read(io.BytesIO(raw), dtype="float32")
                        except RuntimeError:
                            continue
                        if fresh and (not np.isfinite(pcm).all() or np.max(np.abs(pcm), initial=0) < 1e-5):
                            continue
                        if not rate <= len(pcm) <= 16 * rate:
                            continue
                        wav = folder / f"{len(rows)}.wav"
                        sf.write(wav, pcm, rate)
                        seen.add(sentence)
                        rows.append(dict(wav=str(wav), dataset=name, text=sentence, tokens=ids))
                        if len(rows) == limit:
                            break
                    if len(rows) == limit:
                        break
                table.close()
            if len(rows) == limit:
                break
        if len(rows) != limit:
            raise RuntimeError(f"{repo}: only {len(rows)} usable clips")
        random.Random(SEED).shuffle(rows)
        if fresh:
            data["train_" + name] = rows
            print("[NEW]", name, len(rows), "new transcript hashes", flush=True)
            continue
        data["test_" + name] = rows[:100]
        data["dev_" + name] = rows[100:200]
        print("[HF]", repo, info.sha, "100 dev, 100 holdout", flush=True)


def build_all_data() -> dict[str, list[dict]]:
    sp, piece_to_id, _ = load_tokenizer()
    life_manifest = find_one("manifest.csv")
    aux_manifest = find_one("aux_manifest.csv")
    vivos_candidates = [p for p in INPUT_ROOT.rglob("vivos") if p.is_dir()]
    if len(vivos_candidates) != 1:
        raise RuntimeError(f"Expected one VIVOS root, found {vivos_candidates}")
    life_audio = resolve_audio_dir(life_manifest, WORK_DIR / "lifemate_audio")
    aux_audio = resolve_audio_dir(aux_manifest, WORK_DIR / "aux_audio")

    life_train, life_dev, life_test = [], [], []
    for row in read_csv(life_manifest):
        item = {"wav": str(life_audio / Path(row["file"]).name), "text": row["text"],
                "dataset": "lifemate", "tokens": encode_text(row["text"], sp, piece_to_id)}
        if row["eval_split"] == "holdout":
            life_test.append({**item, "finance_task": row.get("finance_task", "0")})
        elif stable_mod(row["task_id"], 5) == 1:
            life_dev.append(item)
        else:
            life_train.append(item)
    assert len(life_test) == 1067 and len(life_train) > 2800 and len(life_dev) > 500

    vivos_train, vivos_dev, vivos_test = extract_vivos(vivos_candidates[0], sp, piece_to_id)
    g_train, g_test, finvoice_test = [], [], []
    for row in read_csv(aux_manifest):
        item = {"wav": str(aux_audio / Path(row["file"]).name), "text": row["text"],
                "dataset": row["dataset"], "tokens": encode_text(row["text"], sp, piece_to_id)}
        if row["dataset"] == "g_group_finance":
            (g_test if row["split"] == "holdout" else g_train).append(item)
        elif row["dataset"] == "finvoice_test":
            finvoice_test.append(item)
    assert len(g_train) > 350 and len(g_test) > 80 and len(finvoice_test) == 120
    data = {"train_lifemate": life_train, "dev_lifemate": life_dev, "test_lifemate": life_test,
            "train_vivos": vivos_train, "dev_vivos": vivos_dev, "test_vivos": vivos_test,
            "train_ggroup": g_train, "test_ggroup": g_test, "test_finvoice": finvoice_test}
    add_sources(data, sp, piece_to_id)
    for key in list(data):
        if key.startswith("train_"):
            data[key] = [r for r in data[key] if 2 not in r["tokens"] and len(r["tokens"]) < MAX_TARGET_TOKENS]
            assert data[key], key
    for rows in data.values():
        for row in rows:
            if not Path(row["wav"]).is_file():
                raise RuntimeError(f"Missing input WAV: {row['wav']}")
    print("[INPUT DATA] " + json.dumps({k: len(v) for k, v in data.items()}), flush=True)
    return data


# Fixed reference-only filter used in the 1,991-clip V2 comparison.
MIXED_WORDS = frozenset("""
add advanced agency alpha altcoin anchoring and app arbitrage autopay band beta bill bitcoin blockfolio
bollinger book booking bright building bully business call camera cameraman cancel case cash championship
chat check chill client cloud club coin combo communications concert contribution cred cyber deadline demo
design done dotcom double drama draw education email empire entry ethereum example exchange explorer feedback
fiber file fitness forget french global gold government gym happy holdstation homestay hotel inbox income
interiors investing invoice labs lantern laptop leaf level life list lofi low lucky mail maple mapping margin
marketing maximum meeting menu minimum mix money move mr near nights note ocean off offline offset ok on one
online ops order out park partners past perfume platform playlist plus podcast portal proposal python real
remind return rich river robot roll rooftop sale sell share shipper short sideway skyline slide solutions
speaking sport sprint street studio sum sunset super target task tax taxi team terminal test thanks time token
tour track train vendor video voucher wall welcome win workshop amber andrew bci ben berkshire bin bnb
brightwave buffett cardano cardiff casey cd collins cpi david donald edura emily felix gates grab grace
grant greenhill hathaway hayden isabel jamie julia kate kevin lara laura liam london lucas lumina mark
martin mia michael nathan nda nexora nimbus oliver orbitcloud peter pvd pvs qr reed remitnow rsi sarah
scott shaw sms snp sophie spdr taylor thomas tony us usd victor vip walsh warren welsh zenith toronto trump
""".split())


def vietnamese(text):
    return MIXED_WORDS.isdisjoint(re.findall(r"\b[a-z]+\b", text.lower()))


def prepare_splits(data):
    # Freeze evaluation first. Exclude repeated transcripts from new training only.
    blocked = {tuple(norm(row["text"])) for k, rows in data.items()
               if k.startswith("test_") for row in rows}
    for prefix in ("dev_", "train_"):
        for key in list(data):
            if not key.startswith(prefix):
                continue
            data[key] = [r for r in data[key] if vietnamese(r["text"])
                         and tuple(norm(r["text"])) not in blocked]
        if prefix == "dev_":
            blocked.update(tuple(norm(r["text"])) for k, rows in data.items()
                           if k.startswith(prefix) for r in rows)
    del data["train_ggroup"]


def sample_epoch(data, epoch):
    selected = list(data["train_lifemate"])
    for name in [*HF, "vivos"]:
        pool = list(data["train_" + name])
        random.Random(f"{SEED}-{name}").shuffle(pool)
        size = 8000 - len(selected) if name == "vivos" else 1200
        assert 0 < size <= len(pool) // EPOCHS, name
        selected.extend(pool[epoch * size:(epoch + 1) * size])
    random.Random(SEED + epoch).shuffle(selected)
    assert len(selected) == len({r["wav"] for r in selected}) == 8000
    return selected


class SpeechDataset(Dataset):
    def __init__(self, rows: list[dict]):
        self.rows = rows

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> dict:
        return self.rows[index]


def collate_batch(items: list[dict], augment: bool = True) -> dict[str, torch.Tensor]:
    features, token_rows = [], []
    for item in items:
        pcm = load_pcm(item["wav"])
        mode = random.randrange(6) if augment else 0
        if mode == 3:
            from scipy.signal import resample_poly
            pcm = resample_poly(pcm, 100, random.choice([95, 105]))
        elif mode == 4:
            pcm *= random.uniform(0.8, 1.2)
            pcm += np.random.normal(0, np.std(pcm) * 0.05, len(pcm)).astype(np.float32)
            np.clip(pcm, -1, 1, out=pcm)
        feat = torch.from_numpy(extract_fbank(pcm))
        if mode == 5:
            mean = feat.mean()
            for axis, width in ((0, min(12, len(feat) // 12)), (1, 5)):
                start = random.randint(0, feat.size(axis) - width)
                feat.narrow(axis, start, width).fill_(mean)
        features.append(feat)
        token_rows.append(item["tokens"])
    max_frames = max(x.shape[0] for x in features)
    max_tokens = max(map(len, token_rows))
    x = torch.zeros(len(items), max_frames, FEATURE_DIM, dtype=torch.float32)
    x_lens = torch.empty(len(items), dtype=torch.int32)
    targets = torch.zeros(len(items), max_tokens, dtype=torch.int32)
    target_lens = torch.empty(len(items), dtype=torch.int32)
    for i, (feature, tokens) in enumerate(zip(features, token_rows)):
        x[i, :len(feature)] = feature
        x_lens[i] = len(feature)
        targets[i, :len(tokens)] = torch.tensor(tokens, dtype=torch.int32)
        target_lens[i] = len(tokens)
    return {"features": x, "feature_lengths": x_lens, "targets": targets, "target_lengths": target_lens}


class TrainableZipformer(torch.nn.Module):
    def __init__(self, model: torch.jit.ScriptModule):
        super().__init__()
        self.model = model
        for p in self.model.parameters():
            p.requires_grad_(False)
        for module in (self.model.decoder, self.model.joiner):
            for p in module.parameters():
                p.requires_grad_(True)

    def forward(self, features: torch.Tensor, feature_lengths: torch.Tensor,
                targets: torch.Tensor, target_lengths: torch.Tensor) -> torch.Tensor:
        encoder_out, encoder_lens = self.model.encoder(features, feature_lengths)
        sos = torch.full((targets.size(0), 1), BLANK_ID, dtype=torch.long, device=targets.device)
        decoder_in = torch.cat((sos, targets.long()), dim=1)
        decoder_out = self.model.decoder(decoder_in, need_pad=True)
        logits = self.model.joiner(encoder_out.unsqueeze(2), decoder_out.unsqueeze(1))
        return torchaudio.functional.rnnt_loss(
            logits=logits.float().contiguous(), targets=targets.int(),
            logit_lengths=encoder_lens.int(), target_lengths=target_lengths.int(),
            blank=BLANK_ID, reduction="mean")


def norm(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", (text or "")).lower()
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return text.split()


def edit_count(ref: list[str], hyp: list[str]) -> int:
    prev = list(range(len(hyp) + 1))
    for i, a in enumerate(ref, 1):
        cur = [i]
        for j, b in enumerate(hyp, 1):
            cur.append(min(cur[-1] + 1, prev[j] + 1, prev[j - 1] + (a != b)))
        prev = cur
    return prev[-1]


def wer_metrics(refs: list[str], hyps: list[str]) -> dict[str, float | int]:
    assert refs and len(refs) == len(hyps)
    errors = sum(edit_count(norm(a), norm(b)) for a, b in zip(refs, hyps))
    words = sum(len(norm(x)) for x in refs)
    return {"samples": len(refs), "word_errors": errors,
            "WER_pct": round(100 * errors / max(words, 1), 3)}


@torch.no_grad()
def transcribe_rows(model: torch.jit.ScriptModule, rows: list[dict], id_to_piece: list[str],
                    device: torch.device) -> list[str]:
    model.eval()
    hyps_text = []
    for i, row in enumerate(rows, 1):
        feats = torch.from_numpy(extract_fbank(load_pcm(row["wav"])))[None].to(device)
        lengths = torch.tensor([feats.shape[1]], dtype=torch.int32, device=device)
        enc, enc_lens = model.encoder(feats, lengths)
        hyp = [BLANK_ID, BLANK_ID]
        dec = model.decoder(torch.tensor([hyp], dtype=torch.long, device=device), need_pad=False)
        for t in range(int(enc_lens[0])):
            logits = model.joiner(enc[:, t:t + 1].unsqueeze(2), dec.unsqueeze(1))[0, 0, 0]
            token = int(logits.argmax())
            if token != BLANK_ID:
                hyp.append(token)
                dec = model.decoder(torch.tensor([hyp[-2:]], dtype=torch.long, device=device), need_pad=False)
        pieces = [id_to_piece[x] for x in hyp[2:] if 2 < x < len(id_to_piece)]
        text = "".join(pieces).replace("▁", " ").strip()
        hyps_text.append(text)
        if i % 100 == 0:
            print(f"[DECODE] {i}/{len(rows)}", flush=True)
    return hyps_text


def eval_groups(data: dict[str, list[dict]]) -> dict[str, list[dict]]:
    return {**{name: data["test_" + name] for name in HF if "test_" + name in data},
            "lifemate_holdout": data["test_lifemate"],
            "lifemate_finance_holdout": [x for x in data["test_lifemate"] if x.get("finance_task") == "1"],
            "vivos_test": data["test_vivos"], "g_group_holdout": data["test_ggroup"],
            "finvoice_test": data["test_finvoice"]}


def load_base_model(device: torch.device) -> tuple[torch.jit.ScriptModule, list[str]]:
    checkpoint = str(find_one("zipformer_jit_finetuned.pt"))
    token_path = hf_hub_download(MODEL_ID, "config.json")
    id_to_piece = [""] * 2000
    for line in Path(token_path).read_text(encoding="utf-8").splitlines():
        fields = line.rsplit(maxsplit=1)
        if len(fields) == 2:
            piece, idx = fields
            id_to_piece[int(idx)] = piece
    model = torch.jit.load(checkpoint, map_location="cpu").to(device)
    return model, id_to_piece


def train_worker() -> None:
    rank, local_rank = int(os.environ["RANK"]), int(os.environ["LOCAL_RANK"])
    world = int(os.environ["WORLD_SIZE"])
    from datetime import timedelta
    dist.init_process_group("nccl", timeout=timedelta(minutes=45))
    torch.cuda.set_device(local_rank)
    device = torch.device("cuda", local_rank)
    torch.manual_seed(SEED + rank)
    np.random.seed(SEED + rank)
    random.seed(SEED + rank)
    data = json.loads((WORK_DIR / "items_no_question.json").read_text(encoding="utf-8"))
    data = {k:v for k,v in data.items() if not k.startswith("test_")}
    base, pieces = load_base_model(device)
    model = DDP(TrainableZipformer(base).to(device), device_ids=[local_rank],
                output_device=local_rank, find_unused_parameters=True)
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR, weight_decay=0.01)
    assert all(p.dtype == torch.float32 for p in base.parameters())
    OUT_DIR.mkdir(parents=True, exist_ok=True) if rank == 0 else None

    epoch_losses = []
    best_epoch = 0
    stop = torch.zeros(1, dtype=torch.int32, device=device)
    history = []
    dev = {k: rows for k, rows in data.items() if k.startswith("dev_")}

    def validate():
        scores = {}
        errors = words = 0
        for key, group in dev.items():
            refs = [r["text"] for r in group]
            metrics = wer_metrics(refs, transcribe_rows(base, group, pieces, device))
            scores[key] = metrics["WER_pct"]
            errors += metrics["word_errors"]
            words += sum(len(norm(t)) for t in refs)
        score = 100 * errors / words
        scores["overall"] = score
        history.append(scores)
        print("[VALIDATION]", scores, score, flush=True)
        return score

    if rank == 0:
        best = validate()
        initial_life = history[0]["dev_lifemate"]
        torch.jit.save(base, str(OUT_DIR / "zipformer_jit_finetuned.pt"))
    dist.barrier()
    for epoch in range(EPOCHS):
        rows = sample_epoch(data, epoch)
        dataset = SpeechDataset(rows)
        sampler = DistributedSampler(dataset, num_replicas=world, rank=rank, shuffle=True, seed=SEED + epoch)
        loader = DataLoader(dataset, batch_size=BATCH_PER_GPU, sampler=sampler, num_workers=1, prefetch_factor=1,
                            pin_memory=False, collate_fn=collate_batch, persistent_workers=False)
        sampler.set_epoch(epoch)
        model.train()
        base.encoder.eval()
        optimizer.zero_grad(set_to_none=True)
        loss_total = 0.0
        for step, batch in enumerate(loader):
            batch = {k: v.to(device, non_blocking=True) for k, v in batch.items()}
            sync = (step + 1) % GRAD_ACCUM == 0 or step + 1 == len(loader)
            context = torch.enable_grad() if sync else model.no_sync()
            with context:
                loss = model(batch["features"], batch["feature_lengths"], batch["targets"], batch["target_lengths"])
                (loss / GRAD_ACCUM).backward()
            loss_total += float(loss.detach())
            if sync:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)
            if rank == 0 and (step + 1) % 100 == 0:
                import psutil
                print("[RAM] available GiB", round(psutil.virtual_memory().available / 2**30, 1), flush=True)
                print(f"[TRAIN] epoch={epoch + 1}/{EPOCHS} step={step + 1}/{len(loader)} loss={loss_total / (step + 1):.4f}", flush=True)
        dist.barrier()
        avg_loss = loss_total / max(1, len(loader))
        if rank == 0:
            epoch_losses.append(avg_loss)
            print(f"[EPOCH] {epoch + 1}/{EPOCHS} loss={avg_loss:.4f}", flush=True)
            score = validate()
            if score < best and history[-1]["dev_lifemate"] <= initial_life:
                best = score
                best_epoch = epoch + 1
                torch.jit.save(base, str(OUT_DIR / "zipformer_jit_finetuned.pt"))
            model.module.model.train()
            stop.fill_(int(epoch + 1 - best_epoch >= PATIENCE))
            (OUT_DIR / "training.json").write_text(json.dumps({"epoch_losses": epoch_losses,
                "epochs": epoch + 1, "max_epochs": EPOCHS, "patience": PATIENCE,
                "train_samples_per_epoch": len(rows), "world_size": world,
                "best_epoch": best_epoch, "dev_wer": history}, indent=2) + "\n")
        dist.broadcast(stop, src=0)
        if stop.item():
            if rank == 0:
                print(f"[STOP] epoch={epoch + 1} best_epoch={best_epoch} WER={best:.3f}", flush=True)
            break
    dist.destroy_process_group()


def finvoice_reference(text):
    # Older Kaggle manifests and V2 predictions store the ten test amounts as digits.
    numbers = {"28": "hai mươi tám", "40": "bốn mươi", "75": "bảy mươi lăm",
               "180": "một trăm tám mươi", "320": "ba trăm hai mươi", "600": "sáu trăm",
               "1": "một", "4": "bốn", "5": "năm", "12": "mười hai"}
    return re.sub(r"\d+", lambda match: numbers[match[0]], text)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    if not os.environ.get("HF_TOKEN"):
        raise RuntimeError("Attach HF_TOKEN to the notebook before running V4")
    if "--worker" in sys.argv:
        if torch.cuda.device_count() != 2:
            raise RuntimeError(f"Expected two T4 GPUs, found {torch.cuda.device_count()}")
        train_worker()
        return
    if not torch.cuda.is_available() or torch.cuda.device_count() != 2:
        raise RuntimeError(f"Expected two T4 GPUs, found {torch.cuda.device_count()}")
    print(f"[GPU] {torch.cuda.get_device_name(0)} + {torch.cuda.get_device_name(1)}", flush=True)

    import psutil
    print("[RAM] available GiB", round(psutil.virtual_memory().available / 2**30, 1), flush=True)
    cache = WORK_DIR / "items_no_question.json"
    data = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    if "--prepared" in sys.argv and data and bool(data.get("train_vivoice")) == bool(os.environ.get("HF_TOKEN")) and all(
            Path(r["wav"]).is_file() for rows in data.values() for r in rows):
        print("[CACHE] Reusing WAVs and splits", flush=True)
    else:
        data = build_all_data()
        for item in data["test_finvoice"]:
            item["text"] = finvoice_reference(item["text"])
        prepare_splits(data)
        cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    if "--prepared" not in sys.argv:
        os.execv(sys.executable, [sys.executable, "-u", __file__, "--prepared"])
    groups = eval_groups(data)
    if len(groups) != 8:
        raise RuntimeError("V4 requires all HF holdouts")
    previous = read_csv(find_one("predictions.csv"))
    baseline = {(r["split"], r["file"]): r for r in previous}
    for r in previous:
        if r["split"] == "finvoice_test":
            r["reference"] = finvoice_reference(r["reference"])
        r["tuned_hypothesis"] = r["tuned_hypothesis"].replace("<unk>", "").replace("<sos/eos>", "")
    for key, group in groups.items():
        assert len(group) == sum(r["split"] == key for r in previous)
        for r in group:
            assert baseline[key, Path(r["wav"]).name]["reference"] == r["text"], key
    checkpoint = find_one("zipformer_jit_finetuned.pt")
    if hashlib.sha256(checkpoint.read_bytes()).hexdigest() != "98ce055ecf97ca7cac027f616c130cb6e5ef84e5deb7e39b85852bdb14ff87a9":
        raise RuntimeError("Unexpected V2 checkpoint")
    print("[V4] V2 holdouts and checkpoint verified", flush=True)
    device = torch.device("cuda:0")
    base, id_to_piece = load_base_model(device)
    batch = collate_batch([data["train_vivos"][0]], augment=False)
    loss = TrainableZipformer(base.eval())(**{k: v.to(device) for k, v in batch.items()})
    loss.backward()
    assert torch.isfinite(loss) and any(p.grad is not None for p in base.joiner.parameters())
    print("[REAL WAV] RNNT backward OK", float(loss.detach()), flush=True)
    del loss
    base.zero_grad(set_to_none=True)
    base_preds = {key: [baseline[key, Path(r["wav"]).name]["tuned_hypothesis"] for r in rows]
                  for key, rows in groups.items()}
    for key, rows in groups.items():
        print(f"[BASE] {key} {wer_metrics([x['text'] for x in rows], base_preds[key])}", flush=True)
    ids = [(key, i) for key in groups if key not in ("lifemate_finance_holdout", "g_group_holdout")
           for i, row in enumerate(groups[key]) if vietnamese(row["text"])]
    refs = [groups[k][i]["text"] for k, i in ids]
    count = sum(len(norm(t)) for t in refs)
    assert (len(ids), count) == (1991, 23541)
    assert wer_metrics(refs, [base_preds[k][i] for k, i in ids])["word_errors"] == 1574
    print("[V4] baseline verified", len(ids), count, flush=True)
    from collections import Counter
    plan = []
    for epoch in range(EPOCHS):
        rows = sample_epoch(data, epoch)
        plan.append(Counter(r["dataset"] for r in rows))
        print("[PLAN]", epoch + 1, plan[-1], flush=True)
    del base
    torch.cuda.empty_cache()
    cmd = [sys.executable, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
           "--nproc_per_node=2", __file__, "--worker"]
    print("[TRAIN] Zipformer V4 FP32", flush=True)
    del data
    import gc
    gc.collect()
    subprocess.run(cmd, check=True)
    data = json.loads(cache.read_text(encoding="utf-8"))
    tuned, id_to_piece = load_base_model_from_file(OUT_DIR / "zipformer_jit_finetuned.pt", device)
    tuned_preds = {key: transcribe_rows(tuned, rows, id_to_piece, device) for key, rows in groups.items()}
    metrics = {key: {"base": wer_metrics([x['text'] for x in rows], base_preds[key]),
                     "tuned": wer_metrics([x['text'] for x in rows], tuned_preds[key])}
               for key, rows in groups.items()}
    save_predictions(groups, base_preds, tuned_preds)
    unique = [k for k in metrics if k != "lifemate_finance_holdout"]
    words = sum(len(norm(r["text"])) for k in unique for r in groups[k])
    accuracy = {v: 100 * (1 - sum(metrics[k][v]["word_errors"] for k in unique) / words)
                for v in ("base", "tuned")}
    vi = {"clips": len(ids), "words": count}
    for label, predictions in [("base", base_preds), ("tuned", tuned_preds)]:
        errors = wer_metrics(refs, [predictions[k][i] for k, i in ids])["word_errors"]
        vi[label] = {"errors": errors, "accuracy_pct": 100 * (1 - errors / count)}
    vi["groups"] = {}
    for key in unique + ["lifemate_finance_holdout"]:
        if key == "g_group_holdout":
            continue
        selected = [i for i, row in enumerate(groups[key]) if vietnamese(row["text"])]
        texts = [groups[key][i]["text"] for i in selected]
        vi["groups"][key] = {
            label: wer_metrics(texts, [predictions[key][i] for i in selected])
            for label, predictions in [("base", base_preds), ("tuned", tuned_preds)]}
    summary = {"vi": vi, "full_suite": len(unique) == 7, "accuracy_pct": accuracy, "base_model": MODEL_ID + " V2", "method": "V4 FP32 decoder and joiner, frozen encoder",
               "train_counts": {k: len(data[k]) for k in data if k.startswith("train_")},
               "metrics": metrics}
    chosen = json.loads((OUT_DIR / "training.json").read_text())["best_epoch"]
    summary["planned_epochs"] = plan
    summary["best_epoch"] = chosen
    finance = vi["groups"]["lifemate_finance_holdout"]
    promote = (chosen > 0 and vi["tuned"]["accuracy_pct"] > 93
               and vi["tuned"]["errors"] < vi["base"]["errors"]
               and finance["tuned"]["word_errors"] <= finance["base"]["word_errors"])
    summary["fp32_default"] = "V4" if promote else "V2"
    source = OUT_DIR / "zipformer_jit_finetuned.pt" if summary["fp32_default"] == "V4" else checkpoint
    shutil.copyfile(source, OUT_DIR / "default_fp32.pt")
    print("[VI]", vi, summary["fp32_default"], flush=True)
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[RESULT] " + json.dumps(summary, ensure_ascii=False), flush=True)


def load_base_model_from_file(path: Path, device: torch.device) -> tuple[torch.jit.ScriptModule, list[str]]:
    token_path = hf_hub_download(MODEL_ID, "config.json")
    id_to_piece = [""] * 2000
    for line in Path(token_path).read_text(encoding="utf-8").splitlines():
        fields = line.rsplit(maxsplit=1)
        if len(fields) == 2:
            id_to_piece[int(fields[1])] = fields[0]
    return torch.jit.load(str(path), map_location="cpu").to(device), id_to_piece


def save_predictions(groups: dict[str, list[dict]], base: dict[str, list[str]], tuned: dict[str, list[str]]) -> None:
    with (OUT_DIR / "predictions.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["dataset", "split", "file", "reference", "base_hypothesis", "tuned_hypothesis"])
        writer.writeheader()
        for key, rows in groups.items():
            for i, row in enumerate(rows):
                writer.writerow({"dataset": row["dataset"], "split": key, "file": Path(row["wav"]).name,
                                 "reference": row["text"], "base_hypothesis": base[key][i],
                                 "tuned_hypothesis": tuned[key][i]})


if __name__ == "__main__":
    if "__file__" in globals():
        main()
    else:
        # Kaggle may execute a script as a notebook cell. Keep execv in a child.
        source = next(cell for cell in reversed(In)
                      if "def train_worker(" in cell and "def build_all_data(" in cell)
        script = Path("/kaggle/working/train_zipformer_multiset.py")
        script.write_text(source, encoding="utf-8")
        subprocess.run([sys.executable, "-u", str(script)], check=True)

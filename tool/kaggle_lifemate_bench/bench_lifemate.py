#!/usr/bin/env python3
"""Measure the app's production Zipformer INT8 model on LifeMate TRAIN WAVs."""

from __future__ import annotations

import csv
import importlib.util
import json
import re
import subprocess
import sys
import time
import unicodedata
import wave
import zipfile
from pathlib import Path


def install_if_missing(module: str, package: str) -> None:
    if importlib.util.find_spec(module) is None:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", package])


install_if_missing("onnxruntime", "onnxruntime")
install_if_missing("kaldi_native_fbank", "kaldi-native-fbank")
install_if_missing("jiwer", "jiwer")

import jiwer
import kaldi_native_fbank as knf
import numpy as np
import onnxruntime as ort


SAMPLE_RATE = 16000
INPUT_ROOT = Path("/kaggle/input")
OUT_DIR = Path("/kaggle/working/lifemate_benchmark")
OUT_DIR.mkdir(parents=True, exist_ok=True)
manifest_paths = list(INPUT_ROOT.rglob("manifest.csv"))
assert len(manifest_paths) == 1, f"Expected one manifest, found {manifest_paths}"
DATA = manifest_paths[0].parent
def materialize_zip(archive_name: str, out_dir: Path, suffixes: set[str]) -> Path:
    archive = DATA / archive_name
    assert archive.is_file(), f"Missing dataset archive: {archive}"
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zipped:
        for info in zipped.infolist():
            if info.is_dir() or Path(info.filename).suffix.lower() not in suffixes:
                continue
            target = out_dir / Path(info.filename).name
            with zipped.open(info) as src, target.open("wb") as dst:
                dst.write(src.read())
    return out_dir


AUDIO = DATA / "audio"
if not AUDIO.is_dir():
    AUDIO = materialize_zip("audio.zip", OUT_DIR / "audio", {".wav"})
MODEL = DATA / "model"
if not MODEL.is_dir():
    MODEL = materialize_zip("model.zip", OUT_DIR / "model", {".onnx", ".txt"})
assert all((MODEL / name).is_file() for name in (
    "zipformer_encoder_int8.onnx", "zipformer_decoder_int8.onnx",
    "zipformer_joiner_int8.onnx", "silero_vad.onnx", "tokens.txt",
))

with (DATA / "manifest.csv").open(encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
assert len(rows) >= 5000 and all((AUDIO / Path(r["file"]).name).is_file() and r["text"].strip() for r in rows)

tokens = {}
with (MODEL / "tokens.txt").open(encoding="utf-8") as f:
    for line in f:
        parts = line.strip().split()
        if len(parts) == 2:
            tokens[int(parts[1])] = parts[0]
assert tokens.get(0) == "<blk>" or 0 in tokens

options = ort.SessionOptions()
options.intra_op_num_threads = 3
options.inter_op_num_threads = 1
enc = ort.InferenceSession(str(MODEL / "zipformer_encoder_int8.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
dec = ort.InferenceSession(str(MODEL / "zipformer_decoder_int8.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
joi = ort.InferenceSession(str(MODEL / "zipformer_joiner_int8.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
vad = ort.InferenceSession(str(MODEL / "silero_vad.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
enc_names = [item.name for item in enc.get_inputs()]
dec_name = dec.get_inputs()[0].name
joi_names = [item.name for item in joi.get_inputs()]
context_size = int(dec.get_inputs()[0].shape[1])


def load_pcm(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, SAMPLE_RATE), path
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    return pcm


def trim_vad(pcm: np.ndarray) -> tuple[np.ndarray, bool]:
    if len(pcm) < 512:
        return pcm, False
    state = np.zeros((2, 1, 128), dtype=np.float32)
    context = np.zeros((1, 64), dtype=np.float32)
    sr = np.array(16000, dtype=np.int64)
    chunks = []
    for start in range(0, len(pcm), 512):
        chunk = pcm[start : start + 512]
        if len(chunk) < 512:
            chunk = np.pad(chunk, (0, 512 - len(chunk)))
        joined = np.concatenate([context, chunk[None, :]], axis=1)
        context = joined[:, -64:]
        out, state = vad.run(None, {"input": joined, "state": state, "sr": sr})
        chunks.append((start, min(len(pcm), start + 512), float(out[0, 0])))
    speech = [i for i, item in enumerate(chunks) if item[2] >= 0.35]
    if not speech:
        if max((item[2] for item in chunks), default=0.0) < 0.18:
            return np.zeros(0, dtype=np.float32), False
        return pcm, True
    pad = int(250 * SAMPLE_RATE / 1000)
    return pcm[max(0, chunks[speech[0]][0] - pad) : min(len(pcm), chunks[speech[-1]][1] + pad)], True


def extract_fbank(pcm: np.ndarray) -> np.ndarray:
    opts = knf.FbankOptions()
    opts.frame_opts.dither = 0.0
    opts.frame_opts.snip_edges = False
    opts.frame_opts.samp_freq = SAMPLE_RATE
    opts.mel_opts.num_bins = 80
    opts.mel_opts.high_freq = -400
    fbank = knf.OnlineFbank(opts)
    fbank.accept_waveform(SAMPLE_RATE, pcm.tolist())
    fbank.input_finished()
    count = fbank.num_frames_ready
    if count == 0:
        return np.zeros((1, 80), dtype=np.float32)
    return np.stack([fbank.get_frame(i) for i in range(count)]).astype(np.float32)


def transcribe(pcm: np.ndarray) -> str:
    pcm, has_speech = trim_vad(pcm)
    if not has_speech or len(pcm) < 800:
        return ""
    pcm = np.pad(pcm, (0, int(0.3 * SAMPLE_RATE)))
    features = extract_fbank(pcm)
    encoded, lengths = enc.run(None, {
        enc_names[0]: features[None, :, :],
        enc_names[1]: np.array([features.shape[0]], dtype=np.int64),
    })
    frame_count = int(lengths[0])
    hyp_ids = [0] * context_size
    dec_out = dec.run(None, {dec_name: np.array([hyp_ids[-context_size:]], dtype=np.int64)})[0]
    if dec_out.ndim == 3:
        dec_out = dec_out[:, 0, :]
    for t in range(frame_count):
        logits = joi.run(None, {joi_names[0]: encoded[:, t, :], joi_names[1]: dec_out})[0]
        token = int(np.argmax(logits[0]))
        if token != 0:
            hyp_ids.append(token)
            dec_out = dec.run(None, {dec_name: np.array([hyp_ids[-context_size:]], dtype=np.int64)})[0]
            if dec_out.ndim == 3:
                dec_out = dec_out[:, 0, :]
    return "".join(tokens.get(token, "") for token in hyp_ids[context_size:]).replace("▁", " ").strip()


PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", (text or "").lower())
    return re.sub(r"\s+", " ", PUNCT_RE.sub(" ", text)).strip()


def metric(items: list[dict[str, str]]) -> dict[str, object]:
    refs = [normalize(row["text"]) for row in items]
    hyps = [normalize(row["hypothesis"]) for row in items]
    return {
        "samples": len(items),
        "WER_pct": round(100 * jiwer.wer(refs, hyps), 3) if items else None,
        "CER_pct": round(100 * jiwer.cer(refs, hyps), 3) if items else None,
    }


predictions = []
audio_seconds = 0.0
inference_seconds = 0.0
latencies = []
started_all = time.perf_counter()
out_csv = OUT_DIR / "predictions.csv"
with out_csv.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["file", "task_id", "turn", "finance_task", "eval_split", "reference", "hypothesis", "wall_ms"])
    writer.writeheader()
    for index, row in enumerate(rows, 1):
        pcm = load_pcm(AUDIO / Path(row["file"]).name)
        audio_seconds += len(pcm) / SAMPLE_RATE
        started = time.perf_counter()
        hypothesis = transcribe(pcm)
        wall = time.perf_counter() - started
        inference_seconds += wall
        latencies.append(wall * 1000)
        result = {**row, "hypothesis": hypothesis, "wall_ms": round(wall * 1000, 2)}
        predictions.append(result)
        writer.writerow({
            "file": row["file"], "task_id": row["task_id"], "turn": row["turn"],
            "finance_task": row["finance_task"], "eval_split": row["eval_split"],
            "reference": row["text"], "hypothesis": hypothesis, "wall_ms": result["wall_ms"],
        })
        if index % 250 == 0:
            print(f"{index}/{len(rows)}", flush=True)

def select(predicate) -> list[dict[str, str]]:
    return [row for row in predictions if predicate(row)]

summary = {
    "model": "app packaged Zipformer-30M Vietnamese INT8 + Silero VAD",
    "dataset": "LifeMate TRAIN only; 20% deterministic task-id holdout",
    "all": metric(predictions),
    "heldout": metric(select(lambda row: row["eval_split"] == "holdout")),
    "finance_tasks": metric(select(lambda row: row["finance_task"] == "1")),
    "finance_tasks_heldout": metric(select(lambda row: row["finance_task"] == "1" and row["eval_split"] == "holdout")),
    "audio_hours": round(audio_seconds / 3600, 3),
    "inference_seconds": round(inference_seconds, 2),
    "wall_seconds": round(time.perf_counter() - started_all, 2),
    "latency_p50_ms": round(float(np.percentile(latencies, 50)), 2),
    "latency_p95_ms": round(float(np.percentile(latencies, 95)), 2),
    "rtf": round(inference_seconds / max(audio_seconds, 1e-9), 4),
}
(OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)

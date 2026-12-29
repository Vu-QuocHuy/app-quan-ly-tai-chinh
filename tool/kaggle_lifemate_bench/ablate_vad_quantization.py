#!/usr/bin/env python3
"""Ablate VAD and INT8 quantization on the fixed LifeMate TRAIN holdout."""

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
OUT_DIR = Path("/kaggle/working/lifemate_ablation")
OUT_DIR.mkdir(parents=True, exist_ok=True)
manifests = list(INPUT_ROOT.rglob("manifest.csv"))
assert len(manifests) == 1, f"Expected one LifeMate manifest: {manifests}"
DATA = manifests[0].parent


def unpack_flat(archive: Path, target: Path, suffixes: set[str]) -> Path:
    assert archive.is_file(), archive
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zipped:
        for info in zipped.infolist():
            if info.is_dir() or Path(info.filename).suffix.lower() not in suffixes:
                continue
            with zipped.open(info) as src, (target / Path(info.filename).name).open("wb") as dst:
                dst.write(src.read())
    return target


AUDIO = DATA / "audio"
if not AUDIO.is_dir():
    AUDIO = unpack_flat(DATA / "audio.zip", OUT_DIR / "audio", {".wav"})
MODEL_INT8 = DATA / "model"
if not MODEL_INT8.is_dir():
    MODEL_INT8 = unpack_flat(DATA / "model.zip", OUT_DIR / "model_int8", {".onnx", ".txt"})
fp32_encoders = list(INPUT_ROOT.rglob("zipformer_encoder_fp32.onnx"))
if fp32_encoders:
    assert len(fp32_encoders) == 1, f"Expected one FP32 encoder: {fp32_encoders}"
    MODEL_FP32 = fp32_encoders[0].parent
else:
    fp32_archives = list(INPUT_ROOT.rglob("model_fp32.zip"))
    assert len(fp32_archives) == 1, f"Expected FP32 model files or archive under {list(INPUT_ROOT.rglob('*'))[:30]}"
    MODEL_FP32 = unpack_flat(fp32_archives[0], OUT_DIR / "model_fp32", {".onnx"})

with (DATA / "manifest.csv").open(encoding="utf-8-sig", newline="") as f:
    rows = [r for r in csv.DictReader(f) if r["eval_split"] == "holdout"]
assert len(rows) == 1067 and all((AUDIO / Path(r["file"]).name).is_file() for r in rows)

tokens = {}
with (MODEL_INT8 / "tokens.txt").open(encoding="utf-8") as f:
    for line in f:
        parts = line.strip().split()
        if len(parts) == 2:
            tokens[int(parts[1])] = parts[0]
assert 0 in tokens

opts = ort.SessionOptions()
opts.intra_op_num_threads = 3
opts.inter_op_num_threads = 1
vad = ort.InferenceSession(str(MODEL_INT8 / "silero_vad.onnx"), sess_options=opts, providers=["CPUExecutionProvider"])
model_paths = {
    "int8": (MODEL_INT8 / "zipformer_encoder_int8.onnx", MODEL_INT8 / "zipformer_decoder_int8.onnx", MODEL_INT8 / "zipformer_joiner_int8.onnx"),
    "fp32": (MODEL_FP32 / "zipformer_encoder_fp32.onnx", MODEL_FP32 / "zipformer_decoder_fp32.onnx", MODEL_FP32 / "zipformer_joiner_fp32.onnx"),
}
sessions = {}
for model_name, paths in model_paths.items():
    enc = ort.InferenceSession(str(paths[0]), sess_options=opts, providers=["CPUExecutionProvider"])
    dec = ort.InferenceSession(str(paths[1]), sess_options=opts, providers=["CPUExecutionProvider"])
    joi = ort.InferenceSession(str(paths[2]), sess_options=opts, providers=["CPUExecutionProvider"])
    sessions[model_name] = (enc, dec, joi, [x.name for x in enc.get_inputs()], dec.get_inputs()[0].name, [x.name for x in joi.get_inputs()], int(dec.get_inputs()[0].shape[1]))


def load_pcm(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, SAMPLE_RATE), path
        return np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768.0


def trim_vad(pcm: np.ndarray) -> tuple[np.ndarray, bool]:
    if len(pcm) < 512:
        return pcm, False
    state = np.zeros((2, 1, 128), dtype=np.float32)
    context = np.zeros((1, 64), dtype=np.float32)
    sr = np.array(SAMPLE_RATE, dtype=np.int64)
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


def fbank(pcm: np.ndarray) -> np.ndarray:
    conf = knf.FbankOptions()
    conf.frame_opts.dither = 0.0
    conf.frame_opts.snip_edges = False
    conf.frame_opts.samp_freq = SAMPLE_RATE
    conf.mel_opts.num_bins = 80
    conf.mel_opts.high_freq = -400
    stream = knf.OnlineFbank(conf)
    stream.accept_waveform(SAMPLE_RATE, pcm.tolist())
    stream.input_finished()
    if stream.num_frames_ready == 0:
        return np.zeros((1, 80), dtype=np.float32)
    return np.stack([stream.get_frame(i) for i in range(stream.num_frames_ready)]).astype(np.float32)


def transcribe(pcm: np.ndarray, model_name: str, use_vad: bool) -> str:
    enc, dec, joi, enc_names, dec_name, joi_names, context_size = sessions[model_name]
    if use_vad:
        pcm, speech = trim_vad(pcm)
        if not speech or len(pcm) < 800:
            return ""
    pcm = np.pad(pcm, (0, int(0.3 * SAMPLE_RATE)))
    feat = fbank(pcm)
    encoded, lengths = enc.run(None, {enc_names[0]: feat[None, :, :], enc_names[1]: np.array([len(feat)], dtype=np.int64)})
    out_len = int(lengths[0])
    ids = [0] * context_size
    dec_out = dec.run(None, {dec_name: np.array([ids[-context_size:]], dtype=np.int64)})[0]
    if dec_out.ndim == 3:
        dec_out = dec_out[:, 0, :]
    for frame in range(out_len):
        logits = joi.run(None, {joi_names[0]: encoded[:, frame, :], joi_names[1]: dec_out})[0]
        token = int(np.argmax(logits[0]))
        if token != 0:
            ids.append(token)
            dec_out = dec.run(None, {dec_name: np.array([ids[-context_size:]], dtype=np.int64)})[0]
            if dec_out.ndim == 3:
                dec_out = dec_out[:, 0, :]
    return "".join(tokens.get(token, "") for token in ids[context_size:]).replace("▁", " ").strip()


PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def norm(text: str) -> str:
    text = unicodedata.normalize("NFC", (text or "").lower())
    return re.sub(r"\s+", " ", PUNCT.sub(" ", text)).strip()


variants = [("int8_vad", "int8", True), ("int8_no_vad", "int8", False), ("fp32_vad", "fp32", True), ("fp32_no_vad", "fp32", False)]
latency = {name: [] for name, _, _ in variants}
elapsed = {name: 0.0 for name, _, _ in variants}
predictions = []
started_all = time.perf_counter()
with (OUT_DIR / "predictions.csv").open("w", encoding="utf-8-sig", newline="") as f:
    fields = ["file", "finance_task", "eval_split", "reference"] + [name for name, _, _ in variants]
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    for i, row in enumerate(rows, 1):
        pcm = load_pcm(AUDIO / Path(row["file"]).name)
        result = {"file": row["file"], "finance_task": row["finance_task"], "eval_split": row["eval_split"], "reference": row["text"]}
        for tag, model_name, use_vad in variants:
            t0 = time.perf_counter()
            hyp = transcribe(pcm, model_name, use_vad)
            dt = time.perf_counter() - t0
            result[tag] = hyp
            elapsed[tag] += dt
            latency[tag].append(dt * 1000)
        predictions.append(result)
        writer.writerow(result)
        f.flush()
        if i % 100 == 0:
            print(f"{i}/{len(rows)}", flush=True)


def score(items: list[dict[str, str]], tag: str) -> dict[str, object]:
    refs = [norm(row["reference"]) for row in items]
    hyps = [norm(row[tag]) for row in items]
    return {
        "samples": len(items),
        "WER_pct": round(100 * jiwer.wer(refs, hyps), 3),
        "CER_pct": round(100 * jiwer.cer(refs, hyps), 3),
        "exact_sentence_pct": round(100 * sum(a == b for a, b in zip(refs, hyps)) / max(1, len(items)), 2),
    }


summary = {"dataset": "LifeMate TRAIN task-id holdout only", "variants": {}}
for tag, _, _ in variants:
    finance = [row for row in predictions if row["finance_task"] == "1"]
    summary["variants"][tag] = {
        "all": score(predictions, tag),
        "finance": score(finance, tag),
        "inference_seconds": round(elapsed[tag], 2),
        "latency_p50_ms": round(float(np.percentile(latency[tag], 50)), 2),
        "latency_p95_ms": round(float(np.percentile(latency[tag], 95)), 2),
    }
summary["wall_seconds"] = round(time.perf_counter() - started_all, 2)
(OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)

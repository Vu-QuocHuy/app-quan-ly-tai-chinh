#!/usr/bin/env python3
"""
Download hynt/Zipformer-30M-RNNT-6000h FP32 ONNX locally, quantize to INT8
(QInt8 per-channel + reduce_range), inspect exact IO signatures, and verify
a pure-math Kaldi 80-bin Fbank extractor (exact mirror of Kotlin code) on
real FinVoice test WAVs!
"""

import math
import os
import time
import urllib.request
import wave
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "3"
os.environ["MKL_NUM_THREADS"] = "3"

import numpy as np
import onnxruntime as ort
from onnxruntime.quantization import QuantType, quantize_dynamic

ROOT = Path("/home/vuquochuy/Project/Android-Improve")
WORK = ROOT / "artifacts/zipformer_int8_local"
WORK.mkdir(parents=True, exist_ok=True)
ASSETS_VOICE = ROOT / "android/app/src/main/assets/voice"
ASSETS_VOICE.mkdir(parents=True, exist_ok=True)

HF_BASE = "https://huggingface.co/hynt/Zipformer-30M-RNNT-6000h/resolve/main"
DOWNLOADS = {
    "tokens.txt": f"{HF_BASE}/config.json",
    "encoder_fp32.onnx": f"{HF_BASE}/encoder-epoch-20-avg-10.onnx",
    "decoder_fp32.onnx": f"{HF_BASE}/decoder-epoch-20-avg-10.onnx",
    "joiner_fp32.onnx": f"{HF_BASE}/joiner-epoch-20-avg-10.onnx",
}

for fname, url in DOWNLOADS.items():
    dst = WORK / fname
    if not dst.exists() or dst.stat().st_size < 10_000:
        print(f"[DL] {fname}...", flush=True)
        urllib.request.urlretrieve(url, str(dst))
    print(f"  {fname}: {dst.stat().st_size / (1024*1024):.2f} MB", flush=True)

# Quantize to INT8 (QInt8 per-channel + reduce_range)
for comp in ("encoder", "decoder", "joiner"):
    src = WORK / f"{comp}_fp32.onnx"
    dst = WORK / f"zipformer_{comp}_int8.onnx"
    if not dst.exists():
        print(f"[QUANT] {comp} -> {dst.name}...", flush=True)
        quantize_dynamic(
            model_input=str(src),
            model_output=str(dst),
            weight_type=QuantType.QInt8,
            per_channel=True,
            reduce_range=True,
            op_types_to_quantize=["MatMul", "Gemm", "Gather"],
        )
    print(f"  {dst.name}: {dst.stat().st_size / (1024*1024):.2f} MB", flush=True)

# Inspect exact IO names & shapes for Kotlin
for comp in ("encoder", "decoder", "joiner"):
    p = WORK / f"zipformer_{comp}_int8.onnx"
    s = ort.InferenceSession(str(p), providers=["CPUExecutionProvider"])
    print(
        f"[IO] {comp}: ins={[(i.name, i.shape, i.type) for i in s.get_inputs()]} | "
        f"outs={[(o.name, o.shape, o.type) for o in s.get_outputs()]}",
        flush=True,
    )

# ---------------------------------------------------------------------------
# Pure-math Kaldi 80-bin Fbank (100% identical to Kotlin implementation!)
#   samp_freq = 16000, frame_length = 400 (25ms), frame_shift = 160 (10ms)
#   snip_edges = False, dither = 0.0, preemph = 0.97, remove_dc = True
#   window = povey: (0.5 - 0.5*cos(2*pi*n/(N-1)))^0.85
#   fft_size = 512, num_mel_bins = 80, low_freq = 20.0, high_freq = 7600.0 (-400)
# ---------------------------------------------------------------------------
def hz_to_mel(f: float) -> float:
    return 1127.0 * math.log(1.0 + f / 700.0)

def build_kaldi_mel_banks(num_bins=80, fft_size=512, sr=16000, low_freq=20.0, high_freq=7600.0):
    num_fft_bins = fft_size // 2  # 256 (0..255; bin 256 is Nyquist)
    fft_bin_width = sr / fft_size
    mel_low = hz_to_mel(low_freq)
    mel_high = hz_to_mel(high_freq)
    mel_delta = (mel_high - mel_low) / (num_bins + 1)
    banks = np.zeros((num_bins, num_fft_bins + 1), dtype=np.float32)
    for b in range(num_bins):
        left_mel = mel_low + b * mel_delta
        center_mel = mel_low + (b + 1) * mel_delta
        right_mel = mel_low + (b + 2) * mel_delta
        for k in range(num_fft_bins):
            mel = hz_to_mel(fft_bin_width * k)
            if left_mel < mel < right_mel:
                if mel <= center_mel:
                    w = (mel - left_mel) / (center_mel - left_mel)
                else:
                    w = (right_mel - mel) / (right_mel - center_mel)
                banks[b, k] = w
    return banks

POVEY_WIN = np.power(0.5 - 0.5 * np.cos(2.0 * math.pi * np.arange(400) / 399.0), 0.85).astype(np.float32)
MEL_BANKS = build_kaldi_mel_banks(80, 512, 16000, 20.0, 7600.0)

def extract_kaldi_fbank_pure(pcm: np.ndarray) -> np.ndarray:
    """Exact pure-math mirror of Kaldi OnlineFbank (snip_edges=False, 80 bins)."""
    n_samples = len(pcm)
    frame_len = 400
    frame_shift = 160
    num_frames = (n_samples + frame_shift // 2) // frame_shift
    if num_frames <= 0:
        return np.zeros((1, 80), dtype=np.float32)

    feats = np.zeros((num_frames, 80), dtype=np.float32)
    for t in range(num_frames):
        # Kaldi snip_edges=False centered window with reflection
        start = t * frame_shift + (frame_shift // 2) - (frame_len // 2)
        frame = np.empty(frame_len, dtype=np.float32)
        for i in range(frame_len):
            idx = start + i
            while idx < 0 or idx >= n_samples:
                if idx < 0:
                    idx = -idx - 1
                if idx >= n_samples:
                    idx = 2 * n_samples - 1 - idx
                if n_samples == 1:
                    idx = 0
                    break
            frame[i] = pcm[idx]
        # Remove DC offset
        frame -= float(np.mean(frame))
        # Pre-emphasis (0.97)
        pre = np.empty(frame_len, dtype=np.float32)
        pre[0] = frame[0] - 0.97 * frame[0]
        pre[1:] = frame[1:] - 0.97 * frame[:-1]
        # Povey window + 512-point zero-padded FFT
        win_frame = np.zeros(512, dtype=np.float32)
        win_frame[:frame_len] = pre * POVEY_WIN
        spec = np.fft.rfft(win_frame)
        power = (spec.real ** 2 + spec.imag ** 2).astype(np.float32)
        mel = MEL_BANKS @ power
        feats[t] = np.log(np.maximum(mel, 1.1920929e-07))
    return feats

# Load tokens
id2tok = {}
with open(WORK / "tokens.txt", encoding="utf-8") as fh:
    for l in fh:
        p = l.strip().split()
        if len(p) == 2:
            id2tok[int(p[1])] = p[0]

# Run end-to-end test on 8 real FinVoice test WAVs!
opts = ort.SessionOptions()
opts.intra_op_num_threads = 3
opts.inter_op_num_threads = 1
enc_s = ort.InferenceSession(str(WORK / "zipformer_encoder_int8.onnx"), sess_options=opts, providers=["CPUExecutionProvider"])
dec_s = ort.InferenceSession(str(WORK / "zipformer_decoder_int8.onnx"), sess_options=opts, providers=["CPUExecutionProvider"])
joi_s = ort.InferenceSession(str(WORK / "zipformer_joiner_int8.onnx"), sess_options=opts, providers=["CPUExecutionProvider"])

enc_ins = [i.name for i in enc_s.get_inputs()]
dec_in = dec_s.get_inputs()[0].name
joi_ins = [i.name for i in joi_s.get_inputs()]

print("\n[TEST] Running Zipformer-30M INT8 + Pure Kaldi Fbank on 8 FinVoice WAVs (3 CPU cores):", flush=True)
for k in range(8):
    wp = ROOT / f"artifacts/voice_asr_logs/finvoice_audio/fv_test_{k:04d}.wav"
    if not wp.exists():
        continue
    with wave.open(str(wp), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    pcm_pad = np.pad(pcm, (0, 4800))  # 0.3s tail flush
    t0 = time.perf_counter()
    feats = extract_kaldi_fbank_pure(pcm_pad)
    enc_out, enc_lens = enc_s.run(None, {enc_ins[0]: feats[None, :, :], enc_ins[1]: np.array([feats.shape[0]], dtype=np.int64)})
    T_out = int(enc_lens[0])
    hyps = [0, 0]
    dec_out = dec_s.run(None, {dec_in: np.array([hyps[-2:]], dtype=np.int64)})[0]
    if dec_out.ndim == 3:
        dec_out = dec_out[:, 0, :]
    for t in range(T_out):
        lg = joi_s.run(None, {joi_ins[0]: enc_out[:, t, :], joi_ins[1]: dec_out})[0]
        y = int(np.argmax(lg[0]))
        if y != 0:
            hyps.append(y)
            dec_out = dec_s.run(None, {dec_in: np.array([hyps[-2:]], dtype=np.int64)})[0]
            if dec_out.ndim == 3:
                dec_out = dec_out[:, 0, :]
    ms = (time.perf_counter() - t0) * 1000.0
    txt = "".join(id2tok.get(i, "") for i in hyps[2:]).replace("\u2581", " ").strip()
    if txt:
        txt = txt[0].upper() + txt[1:].lower()
    print(f"  fv_test_{k:04d} ({len(pcm)/16000:.1f}s) | {ms:5.0f}ms | {txt}", flush=True)

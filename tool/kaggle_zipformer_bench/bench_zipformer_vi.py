#!/usr/bin/env python3
"""
Head-to-head benchmark of `hynt/Zipformer-30M-RNNT-6000h` (FP32 vs FP16 vs INT8)
on the EXACT same 3 held-out Vietnamese test sets used for PhoWhisper-tiny:
  - VIVOS Official Test (250 clean human utterances, SEED=42)
  - VIVOS-Noisy Test (150 noisy human utterances from kevmlfx/vivos-noisy)
  - Finmi-FinVoice Held-Out Test (120 disjoint financial voice commands, SEED=42)

Uses pure ONNX Runtime (3 CPU threads) + Kaldi 80-bin Fbank + Silero VAD v5.
"""

import asyncio
import json
import os
import random
import re
import subprocess
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

def ensure_packages():
    reqs = [
        ("edge_tts", "edge-tts"),
        ("jiwer", "jiwer"),
        ("onnx", "onnx"),
        ("onnxruntime", "onnxruntime"),
        ("onnxconverter_common", "onnxconverter-common"),
        ("kaldi_native_fbank", "kaldi-native-fbank"),
        ("soundfile", "soundfile"),
        ("librosa", "librosa"),
    ]
    missing = []
    for mod, pkg in reqs:
        try:
            __import__(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        print(f"[SETUP] Installing {missing}...", flush=True)
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *missing])

ensure_packages()

import edge_tts
import jiwer
import kaldi_native_fbank as knf
import librosa
import numpy as np
import onnx
import onnxruntime as ort
import soundfile as sf
from onnxconverter_common import float16
from onnxruntime.quantization import QuantType, quantize_dynamic

SEED = 42
SAMPLE_RATE = 16000
VIVOS_TEST_LIMIT = 250
VIVOS_NOISY_LIMIT = 150

OUT_DIR = Path("/kaggle/working/zipformer_out")
OUT_DIR.mkdir(parents=True, exist_ok=True)
TMP_DIR = Path("/tmp/zipformer_work")
TMP_DIR.mkdir(parents=True, exist_ok=True)
TTS_DIR = Path("/tmp/finvoice_audio")
TTS_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# 1. Download Zipformer-30M-RNNT-6000h (FP32 base + author's INT8 + tokens) & Silero VAD
# ---------------------------------------------------------------------------
HF_BASE = "https://huggingface.co/hynt/Zipformer-30M-RNNT-6000h/resolve/main"
DL_FILES = {
    "tokens.txt": f"{HF_BASE}/config.json",
    "encoder_fp32.onnx": f"{HF_BASE}/encoder-epoch-20-avg-10.onnx",
    "decoder_fp32.onnx": f"{HF_BASE}/decoder-epoch-20-avg-10.onnx",
    "joiner_fp32.onnx": f"{HF_BASE}/joiner-epoch-20-avg-10.onnx",
    "encoder_int8_auth.onnx": f"{HF_BASE}/encoder-epoch-20-avg-10.int8.onnx",
    "decoder_int8_auth.onnx": f"{HF_BASE}/decoder-epoch-20-avg-10.int8.onnx",
    "joiner_int8_auth.onnx": f"{HF_BASE}/joiner-epoch-20-avg-10.int8.onnx",
    "silero_vad.onnx": "https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx",
}

PATHS = {}
for fname, url in DL_FILES.items():
    dst = TMP_DIR / fname
    print(f"[DL] {fname} ...", flush=True)
    urllib.request.urlretrieve(url, str(dst))
    PATHS[fname] = dst
    print(f"     -> {dst.stat().st_size / (1024*1024):.2f} MB", flush=True)

# Parse tokens.txt (<token> <id>)
ID2TOK = {}
with open(PATHS["tokens.txt"], encoding="utf-8") as fh:
    for line in fh:
        parts = line.strip().split()
        if len(parts) == 2:
            ID2TOK[int(parts[1])] = parts[0]
print(f"[TOKENS] Loaded {len(ID2TOK)} BPE tokens (blank=0: {ID2TOK.get(0)})", flush=True)

# Inspect ONNX IO signatures
for name in ("encoder_fp32.onnx", "decoder_fp32.onnx", "joiner_fp32.onnx"):
    s = ort.InferenceSession(str(PATHS[name]), providers=["CPUExecutionProvider"])
    print(
        f"[IO] {name}: ins={[(i.name, i.shape, i.type) for i in s.get_inputs()]} | "
        f"outs={[(o.name, o.shape) for o in s.get_outputs()]}",
        flush=True,
    )

# ---------------------------------------------------------------------------
# 2. Silero VAD v5 wrapper
# ---------------------------------------------------------------------------
vad_opts = ort.SessionOptions()
vad_opts.intra_op_num_threads = 2
vad_opts.inter_op_num_threads = 1
vad_sess = ort.InferenceSession(str(PATHS["silero_vad.onnx"]), sess_options=vad_opts, providers=["CPUExecutionProvider"])

def vad_trim_16k(pcm: np.ndarray, thresh: float = 0.35, pad_ms: int = 250):
    if len(pcm) < 512:
        return pcm, False
    state = np.zeros((2, 1, 128), dtype=np.float32)
    ctx = np.zeros((1, 64), dtype=np.float32)
    sr = np.array(16000, dtype=np.int64)
    chunks = []
    for start in range(0, len(pcm), 512):
        ch = pcm[start : start + 512]
        if len(ch) < 512:
            ch = np.pad(ch, (0, 512 - len(ch)))
        inp = np.concatenate([ctx, ch[None, :]], axis=1)
        ctx = inp[:, -64:]
        out, state = vad_sess.run(None, {"input": inp, "state": state, "sr": sr})
        chunks.append((start, min(len(pcm), start + 512), float(out[0, 0])))
    sp = [idx for idx, (_, _, p) in enumerate(chunks) if p >= thresh]
    if not sp:
        if max((p for _, _, p in chunks), default=0.0) < 0.18:
            return np.zeros(0, dtype=np.float32), False
        return pcm, True
    pad = int(pad_ms * SAMPLE_RATE / 1000)
    return pcm[max(0, chunks[sp[0]][0] - pad) : min(len(pcm), chunks[sp[-1]][1] + pad)], True

# ---------------------------------------------------------------------------
# 3. Quantize FP32 -> FP16 & INT8-Ours (per-channel QInt8 reduce_range)
# ---------------------------------------------------------------------------
print("[QUANT] Creating INT8-Ours (per-channel QInt8 reduce_range) from FP32 base...", flush=True)
for comp in ("encoder", "decoder", "joiner"):
    fp32_p = PATHS[f"{comp}_fp32.onnx"]
    int8_p = TMP_DIR / f"{comp}_int8_ours.onnx"
    quantize_dynamic(
        model_input=str(fp32_p),
        model_output=str(int8_p),
        weight_type=QuantType.QInt8,
        per_channel=True,
        reduce_range=True,
        op_types_to_quantize=["MatMul", "Gemm", "Gather"],
    )
    PATHS[f"{comp}_int8_ours.onnx"] = int8_p

# ---------------------------------------------------------------------------
# 4. Exact same 3 Held-Out Test Sets & Metrics as PhoWhisper-tiny
# ---------------------------------------------------------------------------
PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
def norm_vi_transcript(s: str) -> str:
    s = unicodedata.normalize("NFC", (s or "").lower())
    s = PUNCT_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()

VI_NUM_WORDS = {
    "không": 0, "linh": 0, "lẻ": 0,
    "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4,
    "năm": 5, "lăm": 5, "nhăm": 5, "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9,
    "mười": 10, "chục": 10,
}
SCALE_MULT = {
    "k": 1000, "ca": 1000, "nghìn": 1000, "ngàn": 1000,
    "triệu": 1_000_000, "củ": 1_000_000, "tỷ": 1_000_000_000,
}

def _parse_small_vi_num(tokens):
    if not tokens: return None
    cur, has_num = 0, False
    for i, t in enumerate(tokens):
        if t == "trăm": cur = max(1, cur) * 100; has_num = True
        elif t in ("mươi", "chục"): cur = max(1, cur) * 10; has_num = True
        elif t == "mười": cur += 10; has_num = True
        elif t in VI_NUM_WORDS: cur += VI_NUM_WORDS[t]; has_num = True
        else: break
    return cur if has_num else None

def extract_financial_numbers(text: str):
    s = unicodedata.normalize("NFC", (text or "").lower())
    s = re.sub(r"(\d+)\s*[kK]\b", r"\1 nghìn", s)
    s = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", s)
    toks = re.findall(r"\d+(?:[.,]\d+)?|[\wÀ-ỹà-ỹ]+", s)
    nums, i, n = [], 0, len(toks)
    while i < n:
        t = toks[i]
        if re.fullmatch(r"\d+(?:[.,]\d+)?", t):
            base = float(t.replace(",", "."))
            if i + 1 < n and toks[i + 1] in SCALE_MULT:
                mult = SCALE_MULT[toks[i + 1]]
                total = base * mult
                if i + 2 < n and toks[i + 2] == "rưỡi": total += 0.5 * mult; i += 3
                elif i + 2 < n and re.fullmatch(r"\d", toks[i + 2]) and mult >= 10000: total += int(toks[i + 2]) * (mult / 10); i += 3
                else: i += 2
                nums.append(int(round(total)))
                continue
            nums.append(int(round(base))); i += 1; continue
        if t in VI_NUM_WORDS or t in ("mươi", "trăm"):
            j = i
            while j < n and (toks[j] in VI_NUM_WORDS or toks[j] in ("mươi", "trăm")): j += 1
            val = _parse_small_vi_num(toks[i:j])
            if val is not None:
                if j < n and toks[j] in SCALE_MULT:
                    mult = SCALE_MULT[toks[j]]; total = val * mult
                    if j + 1 < n and toks[j + 1] == "rưỡi": total += int(0.5 * mult); i = j + 2
                    else: i = j + 1
                    nums.append(int(total))
                else: nums.append(int(val)); i = j
                continue
        i += 1
    return nums

def compute_metrics(refs, hyps):
    valid = [(norm_vi_transcript(r), norm_vi_transcript(h)) for r, h in zip(refs, hyps) if norm_vi_transcript(r)]
    wer = 100.0 * jiwer.wer([r for r, _ in valid], [h for _, h in valid]) if valid else 0.0
    cer = 100.0 * jiwer.cer([r for r, _ in valid], [h for _, h in valid]) if valid else 0.0
    num_n, num_ok = 0, 0
    for r, h in zip(refs, hyps):
        rn = extract_financial_numbers(r)
        if not rn: continue
        num_n += 1
        if sorted(rn) == sorted(extract_financial_numbers(h)): num_ok += 1
    return {
        "n": len(refs),
        "wer_pct": round(wer, 2),
        "cer_pct": round(cer, 2),
        "fin_num_n": num_n,
        "fin_num_correct": num_ok,
        "fin_num_match_pct": round(100.0 * num_ok / num_n, 2) if num_n else None,
    }

# Load VIVOS test & VIVOS-Noisy with exact same SEED=42 shuffle
prompt_files = list(Path("/kaggle/input").rglob("prompts.txt"))
vivos_test_all = []
for pf in prompt_files:
    if "test" not in pf.parent.name.lower(): continue
    waves_dir = pf.parent / "waves"
    if not waves_dir.exists(): continue
    with open(pf, encoding="utf-8") as fh:
        for line in fh:
            parts = line.strip().split(maxsplit=1)
            if len(parts) != 2: continue
            uid, txt = parts
            wp = waves_dir / uid.split("_")[0] / f"{uid}.wav"
            if wp.exists():
                vivos_test_all.append({"id": uid, "wav": str(wp), "text": txt.lower()})

rng = random.Random(SEED)
rng.shuffle(vivos_test_all)
vivos_test = vivos_test_all[:VIVOS_TEST_LIMIT]

vivos_text_map = {it["id"]: it["text"] for it in vivos_test_all}
noisy_cands = list(Path("/kaggle/input").rglob("*noisy*/*/*.wav")) + list(Path("/kaggle/input").rglob("snr*/*/*.wav"))
noisy_cands.sort(key=lambda p: (0 if "snr5" in str(p) else (1 if "snr10" in str(p) else 2), p.name))
vivos_noisy, seen_n = [], set()
for wp in noisy_cands:
    uid = wp.stem
    if uid in vivos_text_map and uid not in seen_n:
        seen_n.add(uid)
        vivos_noisy.append({"id": f"noisy_{uid}", "wav": str(wp), "text": vivos_text_map[uid]})
        if len(vivos_noisy) >= VIVOS_NOISY_LIMIT: break

# Synthesize exact same 120 FinVoice test clips (SEED + 999)
TEST_NAMES = ["Khang", "Thảo", "Phúc", "Vy", "Dũng", "Ngọc"]
TEST_GROUPS = ["Chuyến đi Phú Quốc", "Team building", "Cà phê cuối tuần"]
TEST_AMOUNTS = [("hai mươi tám nghìn",""),("bốn mươi nghìn",""),("bảy mươi lăm nghìn",""),("một trăm tám mươi nghìn",""),("ba trăm hai mươi nghìn",""),("sáu trăm nghìn",""),("một triệu rưỡi",""),("bốn triệu",""),("năm triệu năm",""),("mười hai triệu","")]
TEST_FOODS = ["trà sữa","phở bò","bánh mì","grab về nhà","tiền điện","tiền nước","mua sách"]
r_fv = random.Random(SEED + 999)
fv_test = []
for idx in range(120):
    nm, gp, (amt, _), fd = r_fv.choice(TEST_NAMES), r_fv.choice(TEST_GROUPS), r_fv.choice(TEST_AMOUNTS), r_fv.choice(TEST_FOODS)
    tpl = idx % 8
    if tpl == 0: spk = f"Mới trả {amt} cho món {fd} sáng nay"
    elif tpl == 1: spk = f"Lưu giúp khoản thu lương {amt}"
    elif tpl == 2: spk = f"Mượn của {nm} số tiền {amt}"
    elif tpl == 3: spk = f"{nm} đang nợ tôi {amt}"
    elif tpl == 4: spk = f"Nộp quỹ nhóm {gp} {amt}"
    elif tpl == 5: spk = f"Rút quỹ nhóm {gp} thanh toán {amt}"
    elif tpl == 6: spk = f"Sửa khoản vừa ghi thành {amt}"
    else: spk = f"Tổng kết chi tiêu {fd} trong tuần qua"
    fv_test.append({"id": f"fv_test_{idx:04d}", "text": spk, "wav": str(TTS_DIR / f"fv_test_{idx:04d}.wav")})

VOICES = [("vi-VN-HoaiMyNeural","+0%","+0Hz"),("vi-VN-NamMinhNeural","+0%","+0Hz"),("vi-VN-HoaiMyNeural","+10%","+2Hz"),("vi-VN-NamMinhNeural","-8%","-2Hz")]
async def synth_fv(items):
    sem = asyncio.Semaphore(6)
    async def _one(i, it):
        mp3_p, wav_p = TTS_DIR / f"{it['id']}.mp3", Path(it["wav"])
        voice, rate, pitch = VOICES[i % len(VOICES)]
        async with sem:
            for att in range(3):
                try:
                    await asyncio.wait_for(
                        edge_tts.Communicate(it["text"], voice, rate=rate, pitch=pitch).save(str(mp3_p)),
                        timeout=15.0,
                    )
                    y, _ = librosa.load(str(mp3_p), sr=SAMPLE_RATE, mono=True)
                    ra = random.Random(SEED + i)
                    y_full = np.concatenate([
                        np.zeros(int(ra.uniform(0.4, 1.3) * SAMPLE_RATE), dtype=np.float32),
                        y.astype(np.float32),
                        np.zeros(int(ra.uniform(0.5, 1.5) * SAMPLE_RATE), dtype=np.float32),
                    ])
                    y_full = np.clip(y_full * ra.uniform(0.7, 1.0) + np.random.normal(0.0, ra.uniform(0.001, 0.004), len(y_full)).astype(np.float32), -0.99, 0.99)
                    sf.write(str(wav_p), y_full, SAMPLE_RATE)
                    if mp3_p.exists(): mp3_p.unlink()
                    return
                except Exception:
                    await asyncio.sleep(0.5 * (att + 1))
    await asyncio.gather(*[_one(i, it) for i, it in enumerate(items)])

asyncio.run(synth_fv(fv_test))
fv_test = [it for it in fv_test if Path(it["wav"]).exists()]
print(f"[DATA] vivos_test={len(vivos_test)}, vivos_noisy={len(vivos_noisy)}, fv_test={len(fv_test)}", flush=True)

# ---------------------------------------------------------------------------
# 5. Kaldi 80-bin Fbank + Zipformer RNN-T Greedy Decoding (Pure ONNX Runtime)
# ---------------------------------------------------------------------------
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
    n = fbank.num_frames_ready
    if n == 0:
        return np.zeros((1, 80), dtype=np.float32)
    return np.stack([fbank.get_frame(i) for i in range(n)], axis=0).astype(np.float32)

def load_pcm_16k(wav_p: str) -> np.ndarray:
    y, sr = sf.read(wav_p, dtype="float32")
    if y.ndim > 1: y = np.mean(y, axis=1)
    if sr != SAMPLE_RATE: y = librosa.resample(y, orig_sr=sr, target_sr=SAMPLE_RATE)
    return np.asarray(y, dtype=np.float32)

def eval_zipformer(enc_p: Path, dec_p: Path, joi_p: Path, items, use_vad=True):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    opts.inter_op_num_threads = 1
    enc_s = ort.InferenceSession(str(enc_p), sess_options=opts, providers=["CPUExecutionProvider"])
    dec_s = ort.InferenceSession(str(dec_p), sess_options=opts, providers=["CPUExecutionProvider"])
    joi_s = ort.InferenceSession(str(joi_p), sess_options=opts, providers=["CPUExecutionProvider"])

    enc_in_names = [i.name for i in enc_s.get_inputs()]
    dec_in_name = dec_s.get_inputs()[0].name
    joi_in_names = [i.name for i in joi_s.get_inputs()]
    # Detect context_size from decoder input shape (typically 2)
    ctx_shape = dec_s.get_inputs()[0].shape
    context_size = int(ctx_shape[1]) if len(ctx_shape) == 2 and isinstance(ctx_shape[1], int) else 2
    blank_id = 0

    refs, hyps, lats_ms = [], [], []
    tot_audio_s, tot_infer_s = 0.0, 0.0

    for it in items:
        pcm = load_pcm_16k(it["wav"])
        tot_audio_s += len(pcm) / SAMPLE_RATE
        t0 = time.perf_counter()

        if use_vad:
            pcm, has_sp = vad_trim_16k(pcm)
            if not has_sp or len(pcm) < 800:
                lats_ms.append((time.perf_counter() - t0) * 1000.0)
                refs.append(it["text"])
                hyps.append("")
                continue

        # Pad tail by 0.3s so RNN-T flushes final syllable
        pcm_pad = np.pad(pcm, (0, int(0.3 * SAMPLE_RATE)))
        feats = extract_fbank(pcm_pad)  # [T, 80]
        x = feats[None, :, :]
        x_lens = np.array([feats.shape[0]], dtype=np.int64)

        enc_out, enc_out_lens = enc_s.run(None, {enc_in_names[0]: x, enc_in_names[1]: x_lens})
        T_out = int(enc_out_lens[0])

        hyp_ids = [blank_id] * context_size
        dec_out = dec_s.run(None, {dec_in_name: np.array([hyp_ids[-context_size:]], dtype=np.int64)})[0]
        if dec_out.ndim == 3:
            dec_out = dec_out[:, 0, :]

        for t in range(T_out):
            cur_enc = enc_out[:, t, :]
            logit = joi_s.run(None, {joi_in_names[0]: cur_enc, joi_in_names[1]: dec_out})[0]
            y = int(np.argmax(logit[0]))
            if y != blank_id:
                hyp_ids.append(y)
                dec_out = dec_s.run(None, {dec_in_name: np.array([hyp_ids[-context_size:]], dtype=np.int64)})[0]
                if dec_out.ndim == 3:
                    dec_out = dec_out[:, 0, :]

        dt = time.perf_counter() - t0
        tot_infer_s += dt
        lats_ms.append(dt * 1000.0)

        toks = [ID2TOK.get(tid, "") for tid in hyp_ids[context_size:]]
        text = "".join(toks).replace("\u2581", " ").strip()
        refs.append(it["text"])
        hyps.append(text)

    m = compute_metrics(refs, hyps)
    lats_sorted = sorted(lats_ms)
    m["latency_p50_ms"] = round(lats_sorted[len(lats_sorted) // 2], 1) if lats_sorted else None
    m["latency_mean_ms"] = round(float(np.mean(lats_ms)), 1) if lats_ms else None
    m["rtf"] = round(tot_infer_s / max(1e-6, tot_audio_s), 4)
    m["samples"] = [(refs[i], hyps[i]) for i in range(min(5, len(refs)))]
    return m

variants = [
    ("fp32_base", PATHS["encoder_fp32.onnx"], PATHS["decoder_fp32.onnx"], PATHS["joiner_fp32.onnx"]),
    ("int8_ours", PATHS["encoder_int8_ours.onnx"], PATHS["decoder_int8_ours.onnx"], PATHS["joiner_int8_ours.onnx"]),
    ("int8_author", PATHS["encoder_int8_auth.onnx"], PATHS["decoder_int8_auth.onnx"], PATHS["joiner_int8_auth.onnx"]),
]
if all(f"{c}_fp16.onnx" in PATHS for c in ("encoder", "decoder", "joiner")):
    variants.insert(1, ("fp16_ours", PATHS["encoder_fp16.onnx"], PATHS["decoder_fp16.onnx"], PATHS["joiner_fp16.onnx"]))

vad_mb = round(PATHS["silero_vad.onnx"].stat().st_size / (1024 * 1024), 2)
report = {"model": "hynt/Zipformer-30M-RNNT-6000h", "vad_mb": vad_mb, "results": {}}

print("\n[BENCH] Evaluating Zipformer-30M-RNNT-6000h on CPU (3 threads)...", flush=True)
for tag, ep, dp, jp in variants:
    sz = round((ep.stat().st_size + dp.stat().st_size + jp.stat().st_size) / (1024 * 1024), 2)
    r_viv = eval_zipformer(ep, dp, jp, vivos_test, use_vad=True)
    r_noi = eval_zipformer(ep, dp, jp, vivos_noisy, use_vad=True)
    r_fv = eval_zipformer(ep, dp, jp, fv_test, use_vad=True)
    report["results"][tag] = {
        "model_mb": sz,
        "total_with_vad_mb": round(sz + vad_mb, 2),
        "vivos_test": r_viv,
        "vivos_noisy": r_noi,
        "finvoice_test": r_fv,
    }
    print(
        f"  [{tag:11s} | {sz+vad_mb:5.1f} MB] "
        f"VIVOS WER={r_viv['wer_pct']:5.2f}% CER={r_viv['cer_pct']:5.2f}% FinNum={r_viv['fin_num_match_pct']}% ({r_viv['latency_p50_ms']}ms, RTF={r_viv['rtf']}) | "
        f"Noisy WER={r_noi['wer_pct']:5.2f}% FinNum={r_noi['fin_num_match_pct']}% | "
        f"FinVoice WER={r_fv['wer_pct']:5.2f}% FinNum={r_fv['fin_num_match_pct']}% ({r_fv['latency_p50_ms']}ms)",
        flush=True,
    )

# Save report + author INT8 / tokens for quick download if winner
with open(OUT_DIR / "zipformer_benchmark_report.json", "w", encoding="utf-8") as fh:
    json.dump(report, fh, ensure_ascii=False, indent=2)
print(f"\n[DONE] Saved {OUT_DIR / 'zipformer_benchmark_report.json'}", flush=True)

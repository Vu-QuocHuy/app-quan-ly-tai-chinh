#!/usr/bin/env python3
"""
Full-Dataset Offline Voice Benchmark (Silero VAD v5 + Zipformer-30M-RNNT-6000h INT8)
using the exact production ONNX assets in android/app/src/main/assets/voice/
and pure-math Kaldi 80-bin Fbank (exact mirror of LocalSpeechToTextEngine.kt).

Evaluates on:
  1. VIVOS Official Test (all available utterances, 760)
  2. VIVOS-Noisy Test (all available SNR utterances, e.g. 2280)
  3. Finmi-FinVoice Full (all 660 utterances: 540 train/val + 120 held-out test)
"""

import json
import math
import os
import platform
import random
import re
import time
import unicodedata
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "3"
os.environ["MKL_NUM_THREADS"] = "3"
os.environ["OPENBLAS_NUM_THREADS"] = "3"

import jiwer
import numpy as np
import onnxruntime as ort
import soundfile as sf

ROOT = Path("/home/vuquochuy/Project/Android-Improve")
VOICE_DIR = ROOT / "android/app/src/main/assets/voice"
FINVOICE_DIR = ROOT / "artifacts/voice_asr_logs/finvoice_audio"
VIVOS_DIR = Path("/tmp/voice_bench_data/vivos")
VIVOS_NOISY_DIR = Path("/tmp/voice_bench_data/vivos_noisy")
OUT_JSON = ROOT / "artifacts/full_voice_benchmark.json"

SEED = 42
SAMPLE_RATE = 16000
INTRA_THREADS = 3

# ---------------------------------------------------------------------------
# 1. Pure-math Kaldi 80-bin Fbank (exact mirror of LocalSpeechToTextEngine.kt)
# ---------------------------------------------------------------------------
def _hz_to_mel(f: float) -> float:
    return 1127.0 * math.log(1.0 + f / 700.0)


def _build_kaldi_mel_banks(num_bins=80, fft_size=512, sr=16000, low_freq=20.0, high_freq=7600.0):
    num_fft_bins = fft_size // 2
    fft_bin_width = sr / fft_size
    mel_low = _hz_to_mel(low_freq)
    mel_high = _hz_to_mel(high_freq)
    mel_delta = (mel_high - mel_low) / (num_bins + 1)
    banks = np.zeros((num_bins, num_fft_bins + 1), dtype=np.float32)
    for b in range(num_bins):
        left_mel = mel_low + b * mel_delta
        center_mel = mel_low + (b + 1) * mel_delta
        right_mel = mel_low + (b + 2) * mel_delta
        for k in range(num_fft_bins):
            mel = _hz_to_mel(fft_bin_width * k)
            if left_mel < mel < right_mel:
                if mel <= center_mel:
                    w = (mel - left_mel) / (center_mel - left_mel)
                else:
                    w = (right_mel - mel) / (right_mel - center_mel)
                banks[b, k] = w
    return banks


POVEY_WIN = np.power(0.5 - 0.5 * np.cos(2.0 * math.pi * np.arange(400) / 399.0), 0.85).astype(np.float32)
MEL_BANKS = _build_kaldi_mel_banks(80, 512, 16000, 20.0, 7600.0)


def extract_kaldi_fbank(pcm: np.ndarray) -> np.ndarray:
    n_samples = len(pcm)
    frame_len = 400
    frame_shift = 160
    num_frames = (n_samples + frame_shift // 2) // frame_shift
    if num_frames <= 0:
        return np.zeros((1, 80), dtype=np.float32)

    # Vectorized frame indexing with reflection padding
    starts = np.arange(num_frames) * frame_shift + (frame_shift // 2) - (frame_len // 2)
    idx = starts[:, None] + np.arange(frame_len)[None, :]
    # Reflect out-of-bounds indices
    while np.any((idx < 0) | (idx >= n_samples)):
        idx = np.where(idx < 0, -idx - 1, idx)
        idx = np.where(idx >= n_samples, 2 * n_samples - idx - 1, idx)
    frames = pcm[idx].astype(np.float32)
    frames = frames - frames.mean(axis=1, keepdims=True)
    # Pre-emphasis 0.97
    prev = np.concatenate([frames[:, :1], frames[:, :-1]], axis=1)
    frames = frames - 0.97 * prev
    frames = frames * POVEY_WIN[None, :]
    spec = np.fft.rfft(frames, n=512, axis=1)
    power = (spec.real ** 2 + spec.imag ** 2).astype(np.float32)
    mel_energies = np.maximum(power @ MEL_BANKS.T, 1e-10)
    return np.log(mel_energies).astype(np.float32)


# ---------------------------------------------------------------------------
# 2. Silero VAD v5 + Zipformer RNNT ONNX Engine
# ---------------------------------------------------------------------------
def make_sess(path: Path) -> ort.InferenceSession:
    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opts.intra_op_num_threads = INTRA_THREADS
    return ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])


ID2TOK = {}
with open(VOICE_DIR / "tokens.txt", encoding="utf-8") as fh:
    for line in fh:
        parts = line.strip().split()
        if len(parts) == 2:
            ID2TOK[int(parts[1])] = parts[0]

VAD_SESS = make_sess(VOICE_DIR / "silero_vad.onnx")
ENC_SESS = make_sess(VOICE_DIR / "zipformer_encoder_int8.onnx")
DEC_SESS = make_sess(VOICE_DIR / "zipformer_decoder_int8.onnx")
JOIN_SESS = make_sess(VOICE_DIR / "zipformer_joiner_int8.onnx")

ENC_IN_NAME = ENC_SESS.get_inputs()[0].name
ENC_LEN_NAME = ENC_SESS.get_inputs()[1].name
DEC_IN_NAME = DEC_SESS.get_inputs()[0].name
JOIN_ENC_NAME = JOIN_SESS.get_inputs()[0].name
JOIN_DEC_NAME = JOIN_SESS.get_inputs()[1].name


def run_silero_vad(pcm: np.ndarray, threshold: float = 0.25) -> np.ndarray:
    """Keep speech frames + 200ms padding; fall back to full audio if nothing passes."""
    state = np.zeros((2, 1, 128), dtype=np.float32)
    sr_arr = np.array(SAMPLE_RATE, dtype=np.int64)
    ctx = np.zeros(64, dtype=np.float32)
    win = 512
    probs = []
    for start in range(0, len(pcm), win):
        chunk = pcm[start : start + win]
        if len(chunk) < win:
            chunk = np.pad(chunk, (0, win - len(chunk)))
        x = np.concatenate([ctx, chunk])[None, :].astype(np.float32)
        out, state = VAD_SESS.run(None, {"input": x, "state": state, "sr": sr_arr})
        probs.append(float(out[0][0]))
        ctx = chunk[-64:]

    active = [i for i, p in enumerate(probs) if p >= threshold]
    if not active:
        return pcm
    pad_chunks = 6  # ~192ms
    s_idx = max(0, active[0] - pad_chunks) * win
    e_idx = min(len(pcm), (active[-1] + 1 + pad_chunks) * win)
    sliced = pcm[s_idx:e_idx]
    return sliced if len(sliced) >= 1600 else pcm


def zipformer_transcribe(pcm: np.ndarray, use_vad: bool = True) -> tuple[str, float, float]:
    t0 = time.perf_counter()
    if use_vad:
        pcm = run_silero_vad(pcm)
    t_vad = time.perf_counter()

    feats = extract_kaldi_fbank(pcm)
    x = feats[None, :, :].astype(np.float32)
    x_len = np.array([feats.shape[0]], dtype=np.int64)
    enc_out, enc_len = ENC_SESS.run(None, {ENC_IN_NAME: x, ENC_LEN_NAME: x_len})
    T = int(enc_len[0])

    context_size = 2
    hyp = [0] * context_size
    dec_out = DEC_SESS.run(None, {DEC_IN_NAME: np.array([hyp], dtype=np.int64)})[0]
    tokens = []
    for t in range(T):
        enc_t = enc_out[:, t : t + 1, :].squeeze(1)
        if dec_out.ndim == 3:
            dec_t = dec_out.squeeze(1)
        else:
            dec_t = dec_out
        for _ in range(4):
            logits = JOIN_SESS.run(None, {JOIN_ENC_NAME: enc_t, JOIN_DEC_NAME: dec_t})[0]
            y = int(np.argmax(logits[0]))
            if y == 0:
                break
            tokens.append(y)
            hyp = hyp[1:] + [y]
            dec_out = DEC_SESS.run(None, {DEC_IN_NAME: np.array([hyp], dtype=np.int64)})[0]
            dec_t = dec_out.squeeze(1) if dec_out.ndim == 3 else dec_out

    text = "".join(ID2TOK.get(tid, "") for tid in tokens).replace("\u2581", " ").strip()
    t_end = time.perf_counter()
    return text, (t_vad - t0) * 1000.0, (t_end - t0) * 1000.0


# ---------------------------------------------------------------------------
# 3. Metrics (WER, CER, FinNum Match) - identical to bench_zipformer_vi.py
# ---------------------------------------------------------------------------
VI_NUM_WORDS = {
    "không": 0, "linh": 0, "lẻ": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3,
    "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "nhăm": 5, "sáu": 6, "bảy": 7,
    "tám": 8, "chín": 9, "mười": 10, "chục": 10, "mươi": 10, "trăm": 100,
    "rưỡi": 0.5,
}
SCALE_MULT = {
    "nghìn": 1_000, "ngàn": 1_000, "k": 1_000,
    "triệu": 1_000_000, "củ": 1_000_000, "tỷ": 1_000_000_000,
}


def norm_vi_transcript(s: str) -> str:
    s = unicodedata.normalize("NFC", (s or "").lower())
    s = re.sub(r"[^\w\sÀ-ỹ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_small_vi_num(tokens):
    if not tokens:
        return None
    total = 0
    cur = 0
    has_num = False
    for t in tokens:
        if t == "trăm":
            total += (cur if cur > 0 else 1) * 100
            cur = 0
            has_num = True
        elif t in ("mươi", "chục"):
            total += (cur if cur > 0 else 1) * 10
            cur = 0
            has_num = True
        elif t == "mười":
            total += 10
            cur = 0
            has_num = True
        elif t in VI_NUM_WORDS:
            cur = int(VI_NUM_WORDS[t])
            has_num = True
        else:
            break
    return (total + cur) if has_num else None


def normalize_vi_numbers_for_wer(text: str) -> str:
    """Normalize spoken Vietnamese numbers ('một trăm tám mươi nghìn') -> '180 nghìn' for fair WER."""
    s = norm_vi_transcript(text)
    toks = s.split()
    out = []
    i, n = 0, len(toks)
    while i < n:
        t = toks[i]
        if t in VI_NUM_WORDS or t in ("mươi", "trăm"):
            j = i
            while j < n and (toks[j] in VI_NUM_WORDS or toks[j] in ("mươi", "trăm")):
                j += 1
            # Only convert multi-token numbers or numbers before scale/date words
            val = _parse_small_vi_num(toks[i:j])
            has_scale_ctx = (j < n and toks[j] in SCALE_MULT) or (i > 0 and toks[i - 1] in ("ngày", "tháng", "năm"))
            if val is not None and ((j - i) >= 2 or has_scale_ctx):
                out.append(str(int(val)))
                i = j
                continue
        out.append(t)
        i += 1
    return " ".join(out)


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
                if i + 2 < n and toks[i + 2] == "rưỡi":
                    total += 0.5 * mult
                    i += 3
                elif i + 2 < n and re.fullmatch(r"\d", toks[i + 2]) and mult >= 10000:
                    total += int(toks[i + 2]) * (mult / 10)
                    i += 3
                else:
                    i += 2
                nums.append(int(round(total)))
                continue
            nums.append(int(round(base)))
            i += 1
            continue
        if t in VI_NUM_WORDS or t in ("mươi", "trăm"):
            j = i
            while j < n and (toks[j] in VI_NUM_WORDS or toks[j] in ("mươi", "trăm")):
                j += 1
            val = _parse_small_vi_num(toks[i:j])
            if val is not None:
                if j < n and toks[j] in SCALE_MULT:
                    mult = SCALE_MULT[toks[j]]
                    total = val * mult
                    if j + 1 < n and toks[j + 1] == "rưỡi":
                        total += int(0.5 * mult)
                        i = j + 2
                    else:
                        i = j + 1
                    nums.append(int(total))
                else:
                    nums.append(int(val))
                    i = j
                continue
        i += 1
    return nums


# ---------------------------------------------------------------------------
# 4. Load All Datasets
# ---------------------------------------------------------------------------
def load_vivos_test():
    items = []
    for pf in VIVOS_DIR.rglob("prompts.txt"):
        if "test" not in pf.parent.name.lower():
            continue
        waves_dir = pf.parent / "waves"
        if not waves_dir.exists():
            continue
        with open(pf, encoding="utf-8") as fh:
            for line in fh:
                parts = line.strip().split(maxsplit=1)
                if len(parts) != 2:
                    continue
                uid, txt = parts
                wp = waves_dir / uid.split("_")[0] / f"{uid}.wav"
                if wp.exists():
                    items.append({"id": uid, "wav": str(wp), "text": txt.lower()})
    items.sort(key=lambda x: x["id"])
    return items


def load_vivos_noisy(vivos_items):
    text_map = {it["id"]: it["text"] for it in vivos_items}
    by_snr = {}
    all_noisy = []
    for wp in sorted(VIVOS_NOISY_DIR.rglob("*.wav")):
        uid = wp.stem
        if uid not in text_map:
            continue
        snr = "unknown"
        for part in wp.parts:
            if part.startswith("snr"):
                snr = part
                break
        rec = {"id": f"{snr}_{uid}", "wav": str(wp), "text": text_map[uid], "snr": snr}
        all_noisy.append(rec)
        by_snr.setdefault(snr, []).append(rec)
    return all_noisy, by_snr


def build_finvoice_texts(is_test: bool, n_items: int):
    r = random.Random(SEED + (999 if is_test else 111))
    names = ["Khang", "Thảo", "Phúc", "Vy", "Dũng", "Ngọc"] if is_test else ["Nam", "Minh", "Hùng", "Lan", "Hoa", "Tuấn", "Hải", "Trang"]
    groups = ["Chuyến đi Phú Quốc", "Team building", "Cà phê cuối tuần"] if is_test else ["Du lịch Đà Lạt", "Ăn trưa văn phòng", "Tiền nhà", "Sinh nhật"]
    amts = (
        [("hai mươi tám nghìn", "28k"), ("bốn mươi nghìn", "40k"), ("bảy mươi lăm nghìn", "75k"), ("một trăm tám mươi nghìn", "180k"),
         ("ba trăm hai mươi nghìn", "320k"), ("sáu trăm nghìn", "600k"), ("một triệu rưỡi", "1 triệu rưỡi"),
         ("bốn triệu", "4 triệu"), ("năm triệu năm", "5 triệu 5"), ("mười hai triệu", "12 triệu")]
        if is_test else
        [("35 nghìn", "35k"), ("50 nghìn", "50k"), ("65 nghìn", "65k"), ("120 nghìn", "120k"),
         ("250 nghìn", "250k"), ("500 nghìn", "500k"), ("1 triệu 2", "1 triệu 2"),
         ("2 triệu", "2 triệu"), ("3 triệu rưỡi", "3 triệu rưỡi"), ("10 triệu", "10 triệu"),
         ("45 ngàn", "45k"), ("80 nghìn", "80k"), ("150 nghìn", "150k")]
    )
    foods = ["trà sữa", "phở bò", "bánh mì", "grab về nhà", "tiền điện", "tiền nước", "mua sách"] if is_test else ["ăn trưa", "cà phê sữa", "bún bò", "cơm tấm", "đổ xăng", "mua thuốc", "đi siêu thị", "gửi xe"]
    out = []
    for idx in range(n_items):
        nm = r.choice(names)
        gp = r.choice(groups)
        spk_amt, _ = r.choice(amts)
        fd = r.choice(foods)
        day = r.randint(1, 28)
        mon = r.randint(1, 12)
        tpl = idx % 8
        if not is_test:
            if tpl == 0: spk = f"Hôm nay tôi chi {spk_amt} tiền {fd}"
            elif tpl == 1: spk = f"Ghi khoản {fd} hết {spk_amt}"
            elif tpl == 2: spk = f"Tôi vay {nm} {spk_amt}"
            elif tpl == 3: spk = f"Tôi cho {nm} vay {spk_amt}"
            elif tpl == 4: spk = f"Thu quỹ nhóm {gp} {spk_amt}"
            elif tpl == 5: spk = f"Chi quỹ nhóm {gp} {spk_amt}"
            elif tpl == 6: spk = f"Tạo lịch nhắc chi hàng tháng {spk_amt} từ ngày {day:02d} tháng {mon:02d}"
            else: spk = f"Tháng này tôi đã tiêu bao nhiêu tiền {fd}"
        else:
            if tpl == 0: spk = f"Mới trả {spk_amt} cho món {fd} sáng nay"
            elif tpl == 1: spk = f"Lưu giúp khoản thu lương {spk_amt}"
            elif tpl == 2: spk = f"Mượn của {nm} số tiền {spk_amt}"
            elif tpl == 3: spk = f"{nm} đang nợ tôi {spk_amt}"
            elif tpl == 4: spk = f"Nộp quỹ nhóm {gp} {spk_amt}"
            elif tpl == 5: spk = f"Rút quỹ nhóm {gp} thanh toán {spk_amt}"
            elif tpl == 6: spk = f"Sửa khoản vừa ghi thành {spk_amt}"
            else: spk = f"Tổng kết chi tiêu {fd} trong tuần qua"
        fid = f"{'fv_test' if is_test else 'fv_train'}_{idx:04d}"
        wp = FINVOICE_DIR / f"{fid}.wav"
        if wp.exists():
            out.append({"id": fid, "wav": str(wp), "text": spk})
    return out


def eval_split(name: str, items: list[dict]):
    if not items:
        return None
    refs, hyps = [], []
    vad_ms_list, total_ms_list, dur_s_list = [], [], []
    num_n, num_ok = 0, 0
    t_start = time.perf_counter()
    for i, it in enumerate(items, 1):
        pcm, sr = sf.read(it["wav"], dtype="float32")
        if pcm.ndim > 1:
            pcm = pcm[:, 0]
        dur_s = len(pcm) / float(sr)
        hyp, vad_ms, tot_ms = zipformer_transcribe(pcm, use_vad=True)
        refs.append(it["text"])
        hyps.append(hyp)
        vad_ms_list.append(vad_ms)
        total_ms_list.append(tot_ms)
        dur_s_list.append(dur_s)

        rn = extract_financial_numbers(it["text"])
        if rn:
            num_n += 1
            if sorted(rn) == sorted(extract_financial_numbers(hyp)):
                num_ok += 1

        if i % 200 == 0 or i == len(items):
            print(f"  [{name}] {i}/{len(items)} done ({time.perf_counter()-t_start:.1f}s)", flush=True)

    valid = [(norm_vi_transcript(r), norm_vi_transcript(h)) for r, h in zip(refs, hyps) if norm_vi_transcript(r)]
    wer = 100.0 * jiwer.wer([r for r, _ in valid], [h for _, h in valid]) if valid else 0.0
    cer = 100.0 * jiwer.cer([r for r, _ in valid], [h for _, h in valid]) if valid else 0.0
    valid_num = [(normalize_vi_numbers_for_wer(r), normalize_vi_numbers_for_wer(h)) for r, h in zip(refs, hyps) if norm_vi_transcript(r)]
    wer_num_norm = 100.0 * jiwer.wer([r for r, _ in valid_num], [h for _, h in valid_num]) if valid_num else 0.0
    cer_num_norm = 100.0 * jiwer.cer([r for r, _ in valid_num], [h for _, h in valid_num]) if valid_num else 0.0
    tot_audio_s = float(sum(dur_s_list))
    tot_proc_s = float(sum(total_ms_list)) / 1000.0

    res = {
        "name": name,
        "n": len(items),
        "total_audio_s": round(tot_audio_s, 1),
        "wer_pct": round(wer, 2),
        "cer_pct": round(cer, 2),
        "wer_num_norm_pct": round(wer_num_norm, 2),
        "cer_num_norm_pct": round(cer_num_norm, 2),
        "fin_num_n": num_n,
        "fin_num_correct": num_ok,
        "fin_num_match_pct": round(100.0 * num_ok / num_n, 2) if num_n else None,
        "vad_mean_ms": round(float(np.mean(vad_ms_list)), 1),
        "latency_mean_ms": round(float(np.mean(total_ms_list)), 1),
        "latency_p50_ms": round(float(np.percentile(total_ms_list, 50)), 1),
        "latency_p95_ms": round(float(np.percentile(total_ms_list, 95)), 1),
        "rtf": round(tot_proc_s / tot_audio_s, 4) if tot_audio_s > 0 else 0.0,
    }
    print(f"=> {name} (n={res['n']}): WER={res['wer_pct']}% CER={res['cer_pct']}% "
          f"FinNum={res['fin_num_match_pct']}% p50={res['latency_p50_ms']}ms p95={res['latency_p95_ms']}ms RTF={res['rtf']}", flush=True)
    return res


def main():
    vivos_all = load_vivos_test()
    noisy_all, noisy_by_snr = load_vivos_noisy(vivos_all)
    fv_tv = build_finvoice_texts(is_test=False, n_items=540)
    fv_test = build_finvoice_texts(is_test=True, n_items=120)
    fv_all = fv_tv + fv_test

    print(f"[DATA] VIVOS Test={len(vivos_all)}, VIVOS-Noisy={len(noisy_all)} "
          f"({{k: len(v) for k, v in noisy_by_snr.items()}}), FinVoice={len(fv_all)} (tv={len(fv_tv)}, test={len(fv_test)})", flush=True)

    # Warmup ORT
    _ = zipformer_transcribe(np.zeros(16000, dtype=np.float32), use_vad=True)

    results = {
        "system": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "ort_version": ort.__version__,
            "ort_providers": ort.get_available_providers(),
            "intra_op_threads": INTRA_THREADS,
            "models": ["silero_vad.onnx", "zipformer_encoder_int8.onnx", "zipformer_decoder_int8.onnx", "zipformer_joiner_int8.onnx"],
        },
        "splits": {},
    }

    results["splits"]["vivos_official_test_all"] = eval_split("VIVOS Official Test (Full)", vivos_all)
    for snr, snr_items in sorted(noisy_by_snr.items()):
        results["splits"][f"vivos_noisy_{snr}"] = eval_split(f"VIVOS-Noisy ({snr})", snr_items)
    results["splits"]["vivos_noisy_all"] = eval_split("VIVOS-Noisy (All)", noisy_all)
    results["splits"]["finvoice_test_120"] = eval_split("Finmi-FinVoice Held-Out Test (120)", fv_test)
    results["splits"]["finvoice_all_660"] = eval_split("Finmi-FinVoice Full (660)", fv_all)

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2)
    print(f"[SAVED] {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()

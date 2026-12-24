"""Tổng hợp kết quả đo trên máy (file zip hoặc thư mục phiên do app ghi).

  python tool/device_bench/summarize_device_bench.py finmi_bench_<máy>_<thời gian>.zip [--json out.json]

In bảng Markdown (dấu phẩy thập phân) cho báo cáo:
  - Thiết bị (manifest.json)
  - OCR theo cấu hình (số luồng × recognizer): p50/p95, từng bước, RAM đỉnh,
    độ đúng tổng tiền / ngày / cửa hàng so với labels.csv, kèm khoảng Wilson 95%
  - Nhiệt: độ trôi thời gian giữa 3 lượt đầu và 3 lượt cuối, nhiệt độ pin
  - Giọng nói theo số luồng: p50/p95, RTF, WER, CER, khớp số tiền, tuyến router
  - Chat (chat_40.csv / chat_100.csv): bảng của summarize_chat.py
Các lượt cold start (lần đầu tạo engine) và lượt lỗi không tính vào độ trễ.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))
import summarize_chat  # noqa: E402


# ---------------------------------------------------------------------------
# Đọc phiên
# ---------------------------------------------------------------------------
def load_bundle(path: Path) -> dict[str, str]:
    """{tên tệp: nội dung} của một phiên (zip hoặc thư mục)."""
    files: dict[str, str] = {}
    if path.is_dir():
        for child in path.iterdir():
            if child.is_file() and child.suffix in (".csv", ".json", ".jsonl"):
                files[child.name] = child.read_text(encoding="utf-8")
        return files
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            name = info.filename.rsplit("/", 1)[-1]
            if name and not info.is_dir():
                files[name] = archive.read(info).decode("utf-8")
    return files


def read_csv(text: str | None) -> list[dict]:
    if not text:
        return []
    return list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))


def _num(value) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def percentile(values: list[float], p: float) -> float | None:
    return summarize_chat.percentile(values, p) if values else None


def median(values: list[float]) -> float | None:
    return percentile(values, 50)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    phat = k / n
    denom = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    half = z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _valid(row: dict) -> bool:
    return not row.get("error") and row.get("cold_start", "").lower() != "true"


# ---------------------------------------------------------------------------
# So khớp văn bản
# ---------------------------------------------------------------------------
def strip_accents(text: str) -> str:
    text = (text or "").replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def norm_loose(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", strip_accents(text).lower()).strip()


def _levenshtein(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, y in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y))
        prev = cur
    return prev[-1]


def similarity(a: str, b: str) -> float:
    x, y = norm_loose(a), norm_loose(b)
    if not x and not y:
        return 1.0
    if not x or not y:
        return 0.0
    return 1.0 - _levenshtein(x, y) / max(len(x), len(y))


def seller_match(pred: str, gold: str) -> bool:
    x, y = norm_loose(pred), norm_loose(gold)
    if not x:
        return False
    return similarity(pred, gold) >= 0.75 or (len(x) >= 4 and x in y) or (len(y) >= 4 and y in x)


def norm_transcript(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", (text or "").lower()).split())


_DIGITS = {
    "không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5,
    "lăm": 5, "nhăm": 5, "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9,
}
_SCALES = {"nghìn": 1_000, "ngàn": 1_000, "k": 1_000, "triệu": 1_000_000, "tr": 1_000_000,
           "củ": 1_000_000, "tỷ": 1_000_000_000, "tỉ": 1_000_000_000}


def extract_amounts(text: str) -> list[int]:
    """Các số tiền trong câu nói: "ba mươi lăm nghìn", "35k", "1 triệu rưỡi"."""
    tokens = re.findall(r"\d+(?:[.,]\d{3})*|\w+", (text or "").lower().replace("k ", " k ") + " ")
    numbers: list[int] = []
    total = hundreds = rest = 0
    active = False
    last_scale = 0

    def flush():
        nonlocal total, hundreds, rest, active, last_scale
        if active:
            numbers.append(int(total + hundreds + rest))
        total = hundreds = rest = 0
        active = False
        last_scale = 0

    for token in tokens:
        if re.fullmatch(r"\d+(?:[.,]\d{3})*", token):
            if active and (hundreds or rest):
                flush()
            rest = int(re.sub(r"[.,]", "", token))
            active = True
        elif re.fullmatch(r"\d+k", token):
            flush()
            numbers.append(int(token[:-1]) * 1000)
        elif token in _DIGITS:
            if active and rest % 10 and token not in ("lăm", "nhăm", "mốt", "tư"):
                flush()
            rest += _DIGITS[token]
            active = True
        elif token == "mười":
            rest += 10
            active = True
        elif token == "mươi" and active:
            rest *= 10
        elif token == "trăm" and active:
            hundreds += (rest or 1) * 100
            rest = 0
        elif token in ("linh", "lẻ") and active:
            continue
        elif token in _SCALES and active:
            scale = _SCALES[token]
            total += (hundreds + rest or 1) * scale
            hundreds = rest = 0
            last_scale = scale
        elif token == "rưỡi" and active and last_scale:
            total += last_scale // 2
        else:
            flush()
    flush()
    return numbers


_UNITS = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín")
_DATE = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")


def _read_below_1000(n: int, full: bool) -> list[str]:
    """Đọc 0..999; full=True khi nhóm này đứng sau nhóm lớn hơn (đọc cả "không trăm")."""
    hundreds, tens, units = n // 100, n // 10 % 10, n % 10
    words: list[str] = []
    if hundreds or full:
        words += [_UNITS[hundreds], "trăm"]
    if tens == 0:
        if units and words:
            words.append("linh")
        if units:
            words.append(_UNITS[units])
        return words
    if tens == 1:
        words.append("mười")
    else:
        words += [_UNITS[tens], "mươi"]
    if units == 1 and tens > 1:
        words.append("mốt")
    elif units == 5:
        words.append("lăm")
    elif units:
        words.append(_UNITS[units])
    return words


def number_words(n: int) -> str:
    """35000 -> "ba mươi lăm nghìn"; 2026 -> "hai nghìn không trăm hai mươi sáu"."""
    if n == 0:
        return "không"
    words: list[str] = []
    groups = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    names = ("", "nghìn", "triệu", "tỷ")
    for index in range(len(groups) - 1, -1, -1):
        group = groups[index]
        if group == 0:
            continue
        words += _read_below_1000(group, full=bool(words))
        if names[index]:
            words.append(names[index])
    return " ".join(words)


def spoken_form(text: str) -> str:
    """Viết số trong câu gốc thành chữ như khi đọc, để chấm WER với bản nhận dạng:
    "35k" -> "ba mươi lăm nghìn", "10 triệu", "320.000đ" -> "... nghìn đồng",
    "05/11/2026" -> "năm tháng mười một năm hai nghìn không trăm hai mươi sáu"."""
    def date(match: re.Match) -> str:
        parts = [int(x) for x in match.group(0).split("/")]
        out = f"{number_words(parts[0])} tháng {number_words(parts[1])}"
        return out + (f" năm {number_words(parts[2])}" if len(parts) > 2 else "")

    text = _DATE.sub(date, text or "")

    def amount(match: re.Match) -> str:
        value = int(re.sub(r"[.,]", "", match.group(1)))
        suffix = (match.group(2) or "").lower()
        scale = {"k": " nghìn", "tr": " triệu", "đ": " đồng"}.get(suffix, f" {suffix}" if suffix else "")
        return number_words(value) + scale

    return re.sub(r"(\d{1,3}(?:[.,]\d{3})+|\d+)(k|tr|đ)?(?![\w])", amount, text, flags=re.IGNORECASE)


def money_amounts(text: str, *, reference: bool) -> list[int]:
    """Số tiền (từ 1.000) trong câu; ở câu gốc bỏ ngày tháng trước khi đọc."""
    if reference:
        text = _DATE.sub(" ", text or "")
    return sorted(v for v in extract_amounts(text) if v >= 1000)


# ---------------------------------------------------------------------------
# Các bảng
# ---------------------------------------------------------------------------
def gold_labels(bundle: dict[str, str]) -> dict[str, dict]:
    labels: dict[str, dict] = {}
    for line in (bundle.get("split.jsonl") or "").splitlines():
        if line.strip():
            row = json.loads(line)
            labels[row["image_id"]] = {k: row.get(k) or "" for k in ("total", "date", "seller")}
    for row in read_csv(bundle.get("labels.csv")):
        labels[row["file"]] = {k: row.get(k) or "" for k in ("total", "date", "seller")}
    return labels


def _rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "pct": 100.0 * k / n if n else None, "wilson95": wilson(k, n)}


def summarize_ocr(rows: list[dict], labels: dict[str, dict]) -> list[dict]:
    configs: dict[str, list[dict]] = {}
    for row in rows:
        configs.setdefault(row["config"], []).append(row)
    out = []
    for config, items in configs.items():
        ok = [r for r in items if _valid(r)]
        series = {key: [v for r in ok if (v := _num(r[key])) is not None]
                  for key in ("wall_ms", "total_ms", "det_ms", "rec_ms", "kie_ms")}
        peaks = [v for r in items if (v := _num(r.get("peak_rss_kb"))) is not None]
        temps = [v for r in items if (v := _num(r.get("battery_temp_c"))) is not None]
        result = {
            "config": config,
            "threads": items[0].get("threads"),
            "recognizer": items[0].get("recognizer"),
            "runs": len(items),
            "errors": sum(1 for r in items if r.get("error")),
            "wall_p50": median(series["wall_ms"]),
            "wall_p95": percentile(series["wall_ms"], 95),
            "total_p50": median(series["total_ms"]),
            "total_p95": percentile(series["total_ms"], 95),
            "det_p50": median(series["det_ms"]),
            "rec_p50": median(series["rec_ms"]),
            "kie_p50": median(series["kie_ms"]),
            "peak_rss_mb": max(peaks) / 1024 if peaks else None,
            "temp_start_c": temps[0] if temps else None,
            "temp_end_c": temps[-1] if temps else None,
        }
        # Accuracy counts each image once (its first good run): repeated runs of the
        # same image are not independent samples and would narrow the Wilson interval.
        first: dict[str, dict] = {}
        for r in items:
            if r["file"] in labels and not r.get("error"):
                first.setdefault(r["file"], r)
        scored = [(r, labels[name]) for name, r in first.items()]
        total_pairs = [(r, g) for r, g in scored if _num(g["total"])]
        date_pairs = [(r, g) for r, g in scored if g["date"]]
        seller_pairs = [(r, g) for r, g in scored if g["seller"]]
        if scored:
            result["total_acc"] = _rate(
                sum(1 for r, g in total_pairs if _num(r["total_minor"]) == _num(g["total"])), len(total_pairs))
            high = [(r, g) for r, g in total_pairs if r.get("total_confidence") == "high"]
            result["total_high_precision"] = _rate(
                sum(1 for r, g in high if _num(r["total_minor"]) == _num(g["total"])), len(high))
            result["date_acc"] = _rate(sum(1 for r, g in date_pairs if r["date"] == g["date"]), len(date_pairs))
            result["seller_acc"] = _rate(
                sum(1 for r, g in seller_pairs if seller_match(r["seller"], g["seller"])), len(seller_pairs))
        out.append(result)
    return out


def summarize_thermal(rows: list[dict]) -> dict | None:
    ok = [r for r in rows if not r.get("error") and _num(r.get("wall_ms")) is not None]
    if len(ok) < 2:
        return None
    walls = [_num(r["wall_ms"]) for r in ok]
    temps = [v for r in ok if (v := _num(r.get("battery_temp_c"))) is not None]
    statuses = [v for r in ok if (v := _num(r.get("thermal_status"))) is not None]
    first, last = median(walls[:3]), median(walls[-3:])
    return {
        "passes": len(rows),
        "first3_ms": first,
        "last3_ms": last,
        "drift_pct": 100.0 * (last - first) / first if first else None,
        "temp_start_c": temps[0] if temps else None,
        "temp_end_c": temps[-1] if temps else None,
        "max_thermal_status": max(statuses) if statuses else None,
        "elapsed_s": _elapsed_total(ok),
        "runs": max(1, sum(1 for r in rows if r.get("pass") == "1")),
    }


def _elapsed_total(rows: list[dict]) -> float | None:
    """Seconds over every run: `elapsed_s` restarts at pass 1 when the test is run again."""
    total, last = 0.0, None
    for r in rows:
        value = _num(r.get("elapsed_s"))
        if value is None:
            continue
        if last is not None and value < last:
            total += last
        last = value
    return None if last is None else total + last


def summarize_voice(rows: list[dict]) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        key = (row.get("model") or "legacy/default", row["threads"])
        groups.setdefault(key, []).append(row)
    out = []
    for (model, threads), items in groups.items():
        ok = [r for r in items if _valid(r)]
        totals = [v for r in ok if (v := _num(r["total_ms"])) is not None]
        audio = sum(_num(r["audio_ms"]) or 0 for r in ok)
        word_edits = word_count = char_edits = char_count = 0
        raw_edits = raw_count = 0
        num_n = num_ok = 0
        route_n = route_ok = expected_n = expected_ok = 0
        for r in items:
            if r.get("error"):
                continue
            raw = norm_transcript(r.get("reference", ""))
            ref = norm_transcript(spoken_form(r.get("reference", "")))
            hyp = norm_transcript(r.get("hypothesis", ""))
            if ref:
                raw_edits += _levenshtein(raw.split(), hyp.split())
                raw_count += len(raw.split())
                word_edits += _levenshtein(ref.split(), hyp.split())
                word_count += len(ref.split())
                char_edits += _levenshtein(ref, hyp)
                char_count += len(ref)
                amounts = money_amounts(r["reference"], reference=True)
                if amounts:
                    num_n += 1
                    num_ok += amounts == money_amounts(r["hypothesis"], reference=False)
                route_n += 1
                route_ok += r.get("route_hypothesis") == r.get("route_reference")
            if r.get("expected_route"):
                expected_n += 1
                expected_ok += r.get("route_hypothesis") == r["expected_route"]
        out.append({
            "model": model,
            "threads": threads,
            "clips": len(items),
            "errors": sum(1 for r in items if r.get("error")),
            "total_p50": median(totals),
            "total_p95": percentile(totals, 95),
            "wall_p50": median([v for r in ok if (v := _num(r.get("wall_ms"))) is not None]),
            "wall_p95": percentile([v for r in ok if (v := _num(r.get("wall_ms"))) is not None], 95),
            "rtf": sum(totals) / audio if audio else None,
            "wer_pct": 100.0 * word_edits / word_count if word_count else None,
            "cer_pct": 100.0 * char_edits / char_count if char_count else None,
            "wer_raw_pct": 100.0 * raw_edits / raw_count if raw_count else None,
            "amount_match": _rate(num_ok, num_n),
            "route_same_as_reference": _rate(route_ok, route_n),
            "route_expected": _rate(expected_ok, expected_n),
            "mean_rss_mb": (sum(m) / len(m) / 1024) if (m := [v for r in ok if (v := _num(r.get("rss_kb")))]) else None,
            "peak_rss_mb": (max(p) / 1024) if (p := [v for r in items if (v := _num(r.get("peak_rss_kb")))]) else None,
        })
    return out


def summarize_bundle(bundle: dict[str, str]) -> dict:
    manifest = json.loads(bundle["manifest.json"]) if "manifest.json" in bundle else {}
    chat = {}
    for name in sorted(bundle):
        if name.startswith("chat") and name.endswith(".csv"):
            chat[name] = summarize_chat.summarize(summarize_chat.read_rows(io.StringIO(bundle[name])))
    return {
        "manifest": manifest,
        "ocr": summarize_ocr(read_csv(bundle.get("ocr.csv")), gold_labels(bundle)),
        "thermal": summarize_thermal(read_csv(bundle.get("thermal.csv"))),
        "voice": summarize_voice(read_csv(bundle.get("voice.csv"))),
        "chat": chat,
    }


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------
def fmt(value, digits: int = 0) -> str:
    if value is None:
        return "–"
    return f"{value:.{digits}f}".replace(".", ",")


def fmt_rate(rate: dict | None) -> str:
    if not rate or not rate["n"]:
        return "–"
    low, high = rate["wilson95"]
    return f"{rate['k']}/{rate['n']} ({fmt(rate['pct'], 1)}%; {fmt(100 * low, 1)}–{fmt(100 * high, 1)})"


def is_emulator(manifest: dict) -> bool:
    device = manifest.get("device", {}) or {}
    if device.get("isEmulator") is True:
        return True
    text = " ".join(str(device.get(k, "")) for k in ("model", "hardware", "device")).lower()
    return any(mark in text for mark in ("sdk_gphone", "emulator", "ranchu", "goldfish"))


def to_markdown(summary: dict) -> str:
    out: list[str] = []
    manifest = summary["manifest"]
    device = manifest.get("device", {})
    if manifest:
        out.append(f"### Thiết bị: {device.get('manufacturer', '')} {device.get('model', '')}")
        out.append("")
        out.append(
            f"SoC {device.get('socModel', '–')}, Android {device.get('androidRelease', '–')} "
            f"(API {device.get('sdkInt', '–')}), {device.get('cpuCores', '–')} nhân, "
            f"RAM {fmt((device.get('totalRamMb') or 0) / 1024, 1)} GB. "
            f"App: {device.get('packageName', '–')}. Bản build: {manifest.get('buildMode', '–')}, phiên {manifest.get('session', '–')}."
        )
        out.append("")
        if is_emulator(manifest):
            out.append("> **Máy ảo Android.** Độ trễ, RAM và nhiệt đo trên máy ảo không đại diện cho điện thoại thật: "
                       "chỉ dùng phiên này để kiểm tra chạy được, độ chính xác và số liệu chat.")
            out.append("")
    if summary["ocr"]:
        out.append("#### OCR hóa đơn (ms, bỏ lượt cold start)")
        out.append("")
        out.append("| Cấu hình | Lượt | Lỗi | p50 | p95 | det | rec | KIE | RAM đỉnh (MB) | Tổng tiền đúng | Ngày đúng | Cửa hàng đúng |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in summary["ocr"]:
            out.append(
                f"| {r['config']} | {r['runs']} | {r['errors']} | {fmt(r['wall_p50'])} | {fmt(r['wall_p95'])} "
                f"| {fmt(r['det_p50'])} | {fmt(r['rec_p50'])} | {fmt(r['kie_p50'])} | {fmt(r['peak_rss_mb'])} "
                f"| {fmt_rate(r.get('total_acc'))} | {fmt_rate(r.get('date_acc'))} | {fmt_rate(r.get('seller_acc'))} |"
            )
        out.append("")
        out.append("Khoảng trong ngoặc là khoảng tin cậy Wilson 95%. p50/p95 tính trên thời gian cả lần gọi native (wall).")
        out.append("")
    thermal = summary["thermal"]
    if thermal:
        out.append("#### Chạy liên tục (nhiệt)")
        out.append("")
        out.append(
            f"{thermal['passes']} lượt ({thermal['runs']} lần bấm liền nhau) trong {fmt(thermal['elapsed_s'], 0)} s: 3 lượt đầu {fmt(thermal['first3_ms'])} ms, "
            f"3 lượt cuối {fmt(thermal['last3_ms'])} ms (trôi {fmt(thermal['drift_pct'], 1)}%). "
            f"Pin {fmt(thermal['temp_start_c'], 1)} → {fmt(thermal['temp_end_c'], 1)} °C, "
            f"trạng thái nhiệt cao nhất {fmt(thermal['max_thermal_status'])}."
        )
        out.append("")
    if summary["voice"]:
        out.append("#### Giọng nói (ms, bỏ lượt cold start)")
        out.append("")
        out.append("WER/CER chấm sau khi đọc số trong câu gốc thành chữ (35k -> ba mươi lăm nghìn); "
                   "cột \"chưa đọc số\" là so nguyên văn. Khớp số tiền chỉ xét số từ 1.000, bỏ ngày tháng.")
        out.append("")
        out.append("| Mô hình | Luồng encoder | Đoạn | Lỗi | Xử lý p50 | Xử lý p95 | Toàn lệnh p50 | Toàn lệnh p95 | RTF | WER % | CER % | WER % chưa đọc số | Khớp số tiền | Tuyến giống câu gốc | Tuyến đúng kỳ vọng | RAM trung bình (MB) | RAM đỉnh (MB) |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in summary["voice"]:
            out.append(
                f"| {r['model']} | {r['threads']} | {r['clips']} | {r['errors']} | {fmt(r['total_p50'])} | {fmt(r['total_p95'])} "
                f"| {fmt(r['wall_p50'])} | {fmt(r['wall_p95'])} | {fmt(r['rtf'], 3)} | {fmt(r['wer_pct'], 1)} | {fmt(r['cer_pct'], 1)} | {fmt(r['wer_raw_pct'], 1)} | {fmt_rate(r['amount_match'])} "
                f"| {fmt_rate(r['route_same_as_reference'])} | {fmt_rate(r['route_expected'])} | {fmt(r['mean_rss_mb'])} | {fmt(r['peak_rss_mb'])} |"
            )
        out.append("")
    for name, chat in summary["chat"].items():
        out.append(f"#### Chat ({name})")
        out.append("")
        out.append(summarize_chat.to_markdown(chat))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("sessions", nargs="+", help="file zip hoặc thư mục phiên")
    parser.add_argument("--json", help="ghi số liệu chi tiết ra file JSON")
    args = parser.parse_args(argv)
    summaries = {}
    for name in args.sessions:
        summary = summarize_bundle(load_bundle(Path(name)))
        summaries[name] = summary
        print(to_markdown(summary))
    if args.json:
        Path(args.json).write_text(json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

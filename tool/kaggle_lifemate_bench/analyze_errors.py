#!/usr/bin/env python3
"""Summarize LifeMate ASR errors without dumping the full transcripts."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
import wave
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "build/device_bench/kaggle_lifemate_bench_20261219"
PREDICTIONS = DATA / "output/lifemate_benchmark/predictions.csv"
PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", (text or "").lower())
    return re.sub(r"\s+", " ", PUNCT.sub(" ", text)).strip()


ALIASES = {
    "hông": "không", "dùm": "giùm", "tui": "tôi",
    "hoà": "hòa", "hoá": "hóa", "khoá": "khóa", "huỷ": "hủy",
    "tỉ": "tỷ", "0": "không", "1": "một", "2": "hai", "3": "ba",
    "4": "bốn", "5": "năm", "6": "sáu", "7": "bảy", "8": "tám", "9": "chín",
}


TIME_WORDS = set("sáng chiều tối hôm tháng tuần bữa trưa dạo giờ mùa đêm năm".split())


def equivalent_words(words: list[str]) -> list[str]:
    # Only fold regional "ni" after a time expression, never in e.g. "bài ni".
    result = []
    for i, word in enumerate(words):
        if word == "ni" and i and words[i - 1] in TIME_WORDS:
            word = "nay"
        elif word == "hông" and i and words[i - 1] in {"đau", "bên", "vùng", "khớp"}:
            pass
        elif not word.isdigit():
            word = ALIASES.get(word, word)
        result.append(word)
    return result


def align(ref: list[str], hyp: list[str]) -> list[tuple[str, str, str]]:
    d = [[0] * (len(hyp) + 1) for _ in range(len(ref) + 1)]
    back = [[""] * (len(hyp) + 1) for _ in range(len(ref) + 1)]
    for i in range(1, len(ref) + 1):
        d[i][0], back[i][0] = i, "D"
    for j in range(1, len(hyp) + 1):
        d[0][j], back[0][j] = j, "I"
    for i in range(1, len(ref) + 1):
        for j in range(1, len(hyp) + 1):
            same = ref[i - 1] == hyp[j - 1]
            choices = [
                (d[i - 1][j - 1] + (0 if same else 1), "M" if same else "S"),
                (d[i - 1][j] + 1, "D"),
                (d[i][j - 1] + 1, "I"),
            ]
            d[i][j], back[i][j] = min(choices, key=lambda item: item[0])
    ops = []
    i, j = len(ref), len(hyp)
    while i or j:
        op = back[i][j]
        if op in ("M", "S"):
            ops.append((op, ref[i - 1], hyp[j - 1]))
            i -= 1
            j -= 1
        elif op == "D":
            ops.append((op, ref[i - 1], ""))
            i -= 1
        else:
            ops.append((op, "", hyp[j - 1]))
            j -= 1
    return list(reversed(ops))


def summarize(rows: list[dict[str, str]]) -> dict[str, object]:
    edits = Counter()
    ref_words = 0
    ref_chars = hyp_chars = 0
    groups = defaultdict(lambda: [0, 0])
    substitutions = Counter()
    numeric_cues = {"không", "một", "mốt", "hai", "ba", "bốn", "tư", "năm", "lăm", "sáu", "bảy", "tám", "chín", "mười", "trăm", "mươi", "nghìn", "ngàn", "triệu", "tỷ", "rưỡi", "đồng", "k", "vnd"}
    lengths = Counter()
    durations = Counter()
    final_deletions = 0
    worst = []
    exact = Counter()
    bucket_errors = defaultdict(lambda: [0, 0, 0])
    alias_errors = alias_ref_words = 0
    equivalent_errors = equivalent_exact = 0
    exact_denominators = {
        "all": len(rows),
        "main": sum(row["eval_split"] == "main" for row in rows),
        "holdout": sum(row["eval_split"] == "holdout" for row in rows),
        "finance": sum(row["finance_task"] == "1" for row in rows),
        "other": sum(row["finance_task"] != "1" for row in rows),
    }
    for row in rows:
        ref, hyp = normalize(row["reference"]), normalize(row["hypothesis"])
        rw, hw = ref.split(), hyp.split()
        er, eh = equivalent_words(rw), equivalent_words(hw)
        equivalent_errors += sum(op != "M" for op, _, _ in align(er, eh))
        equivalent_exact += er == eh
        arw = [ALIASES.get(token, token) for token in rw]
        ahw = [ALIASES.get(token, token) for token in hw]
        alias_ops = align(arw, ahw)
        alias_errors += sum(op != "M" for op, _, _ in alias_ops)
        alias_ref_words += len(arw)
        ref_words += len(rw)
        ref_chars += len(ref.replace(" ", ""))
        hyp_chars += len(hyp.replace(" ", ""))
        ops = align(rw, hw)
        row_edits = sum(op != "M" for op, _, _ in ops)
        exact["finance" if row["finance_task"] == "1" else "other"] += int(rw == hw)
        exact["all"] += int(rw == hw)
        exact[row["eval_split"]] += int(rw == hw)
        tag = "finance" if row["finance_task"] == "1" else "other"
        groups[tag][0] += row_edits
        groups[tag][1] += len(rw)
        for op, a, b in ops:
            if op != "M":
                edits[op] += 1
            if op == "S":
                substitutions[(a, b)] += 1
        cues = {w.strip(".,!?;:") for w in rw} & numeric_cues
        if cues:
            groups["number_cue"][0] += row_edits
            groups["number_cue"][1] += len(rw)
        else:
            groups["no_number_cue"][0] += row_edits
            groups["no_number_cue"][1] += len(rw)
        lengths["1-5" if len(rw) <= 5 else "6-10" if len(rw) <= 10 else "11-20" if len(rw) <= 20 else "21+"] += 1
        wav = DATA / "audio" / Path(row["file"]).name
        with wave.open(str(wav), "rb") as f:
            seconds = f.getnframes() / f.getframerate()
        length_tag = "1-5" if len(rw) <= 5 else "6-10" if len(rw) <= 10 else "11-20" if len(rw) <= 20 else "21+"
        duration_tag = "<=3s" if seconds <= 3 else "3-5s" if seconds <= 5 else "5-10s" if seconds <= 10 else ">10s"
        durations[duration_tag] += 1
        bucket_errors[("word_count", length_tag)][0] += row_edits
        bucket_errors[("word_count", length_tag)][1] += len(rw)
        bucket_errors[("word_count", length_tag)][2] += 1
        bucket_errors[("duration", duration_tag)][0] += row_edits
        bucket_errors[("duration", duration_tag)][1] += len(rw)
        bucket_errors[("duration", duration_tag)][2] += 1
        if rw and (not hw or rw[-1] not in hw[-3:]):
            final_deletions += 1
        worst.append((row_edits / max(1, len(rw)), row["file"], len(rw), row["finance_task"], row["eval_split"]))
    total_edits = sum(edits.values())
    return {
        "samples": len(rows),
        "word_errors": total_edits,
        "reference_words": ref_words,
        "WER_pct": round(100 * total_edits / max(1, ref_words), 3),
        "equivalent_WER_pct": round(100 * equivalent_errors / max(1, ref_words), 3),
        "equivalent_exact_pct": round(100 * equivalent_exact / max(1, len(rows)), 2),
        "S_D_I": {"substitutions": edits["S"], "deletions": edits["D"], "insertions": edits["I"]},
        "exact_sentence_match_pct": {k: round(100 * v / max(1, exact_denominators[k]), 2) for k, v in exact.items()},
        "WER_after_diagnostic_alias_normalization_pct": round(100 * alias_errors / max(1, alias_ref_words), 3),
        "finance_and_other_WER_pct": {k: round(100 * v[0] / max(1, v[1]), 3) for k, v in groups.items()},
        "reference_numeric_cue_rows": sum(1 for row in rows if set(normalize(row["reference"]).split()) & numeric_cues),
        "word_count_buckets": dict(lengths),
        "audio_duration_buckets": dict(durations),
        "WER_by_word_count_and_duration": {f"{kind}:{bucket}": {"samples": v[2], "WER_pct": round(100 * v[0] / max(1, v[1]), 3)} for (kind, bucket), v in bucket_errors.items()},
        "rows_missing_last_reference_word_in_hyp_last3": final_deletions,
        "top_substitution_pairs": [{"ref": a, "hyp": b, "count": n} for (a, b), n in substitutions.most_common(20)],
        "worst_samples_metadata_only": [
            {"file": f, "word_count": n, "finance_task": finance, "eval_split": split, "sample_WER_pct": round(100 * wer, 1)}
            for wer, f, n, finance, split in sorted(worst, reverse=True)[:20]
        ],
    }


def main() -> None:
    with PREDICTIONS.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 5036 and all((DATA / "audio" / Path(row["file"]).name).is_file() for row in rows)
    print(json.dumps(summarize(rows), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

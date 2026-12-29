#!/usr/bin/env python3
"""Prepare labeled LifeMate TRAIN audio and the app's exact Zipformer assets."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import zipfile
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[2]
TRAIN_JSONL = "train+public_test/train/train.jsonl"
FINANCE_APPS = {"banking", "ewallet", "bill_payment"}
MODEL_FILES = {
    "zipformer_encoder_int8.onnx": ROOT / "android/app/src/main/assets/voice/zipformer_encoder_int8.onnx",
    "zipformer_decoder_int8.onnx": ROOT / "android/app/src/main/assets/voice/zipformer_decoder_int8.onnx",
    "zipformer_joiner_int8.onnx": ROOT / "android/app/src/main/assets/voice/zipformer_joiner_int8.onnx",
    "silero_vad.onnx": ROOT / "android/app/src/main/assets/voice/silero_vad.onnx",
    "tokens.txt": ROOT / "android/app/src/main/assets/voice/tokens.txt",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Official train+public_test.zip")
    parser.add_argument("output", type=Path, help="Private Kaggle dataset directory")
    args = parser.parse_args()
    if not args.archive.is_file():
        raise SystemExit(f"Missing source archive: {args.archive}")
    for path in MODEL_FILES.values():
        if not path.is_file():
            raise SystemExit(f"Missing app model asset: {path}")

    args.output.mkdir(parents=True, exist_ok=True)
    audio_dir = args.output / "audio"
    model_dir = args.output / "model"
    audio_dir.mkdir(exist_ok=True)
    model_dir.mkdir(exist_ok=True)

    with zipfile.ZipFile(args.archive) as source:
        if TRAIN_JSONL not in source.namelist():
            raise SystemExit(f"Archive lacks {TRAIN_JSONL}")
        tasks = [json.loads(line) for line in source.open(TRAIN_JSONL)]
        records: dict[str, dict[str, object]] = {}
        source_refs = 0
        for task in tasks:
            task_id = str(task["id"])
            finance = any(
                str(call.get("name", "")).split(".", 1)[0] in FINANCE_APPS
                for call in task.get("label", {}).get("tool_calls", [])
            )
            turns = [("latest", task.get("audio"), task.get("audio_text"))]
            turns.extend(
                ("history", item.get("audio"), item.get("audio_text"))
                for item in task.get("history", [])
                if item.get("role") == "user"
            )
            for turn, member, text in turns:
                if not member or not text:
                    continue
                source_refs += 1
                name = PurePosixPath(str(member)).name
                if not name.lower().endswith(".wav"):
                    raise SystemExit(f"Not a WAV path: {member}")
                entry = {
                    "file": f"audio/{name}",
                    "text": str(text),
                    "task_id": task_id,
                    "turn": turn,
                    "finance_task": "1" if finance else "0",
                    "eval_split": "holdout"
                    if int(hashlib.sha256(task_id.encode()).hexdigest()[:8], 16) % 5 == 0
                    else "main",
                }
                if name in records:
                    old = records[name]
                    if old["text"] != entry["text"] or old["task_id"] != task_id:
                        raise SystemExit(f"Conflicting/duplicate audio filename: {name}")
                    if finance:
                        old["finance_task"] = "1"
                    continue
                records[name] = entry
                source_member = f"train+public_test/train/{member}"
                if source_member not in source.namelist():
                    raise SystemExit(f"Missing labeled WAV: {source_member}")
                with source.open(source_member) as src, (audio_dir / name).open("wb") as dst:
                    shutil.copyfileobj(src, dst)

    manifest = args.output / "manifest.csv"
    fields = ["file", "text", "task_id", "turn", "finance_task", "eval_split"]
    with manifest.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records[name] for name in sorted(records))

    for name, path in MODEL_FILES.items():
        shutil.copy2(path, model_dir / name)

    (args.output / "README.txt").write_text(
        "LifeMate TRAIN-only ASR benchmark data.\n"
        "Contains unique user WAVs with their provided audio_text references.\n"
        "No public_test audio or labels are included.\n"
        "Private, non-commercial educational benchmark use only; do not redistribute.\n",
        encoding="utf-8",
    )
    (args.output / "dataset-metadata.json").write_text(
        json.dumps(
            {
                "title": "Finmi LifeMate Voice Benchmark 20261219",
                "id": "tuananhnguyendinh/finmi-lifemate-voice-bench-20261219",
                "licenses": [{"name": "other"}],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    finance_count = sum(row["finance_task"] == "1" for row in records.values())
    holdout_count = sum(row["eval_split"] == "holdout" for row in records.values())
    assert len(tasks) == 1545 and source_refs >= len(records) >= 5000
    assert all((audio_dir / name).is_file() for name in records)
    assert finance_count > 0 and holdout_count > 0
    print(
        json.dumps(
            {
                "tasks": len(tasks),
                "source_user_turn_refs": source_refs,
                "unique_wavs": len(records),
                "finance_task_wavs": finance_count,
                "holdout_wavs": holdout_count,
                "dataset_dir": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

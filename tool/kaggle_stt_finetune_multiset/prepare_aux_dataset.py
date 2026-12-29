#!/usr/bin/env python3
"""Package the held-out G-Group and FinVoice audio for the private Kaggle run."""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build/device_bench/kaggle_stt_finetune_20261219/aux_dataset"
SUITES = ROOT / "build/device_bench/suites"


def add_suite(name: str, split: str, rows: list[dict[str, str]]) -> list[dict[str, str]]:
    source = SUITES / name / "voice"
    result = []
    for row in rows:
        filename = row["file"]
        src = source / filename
        if not src.is_file() or not row["text"].strip():
            raise RuntimeError(f"Missing audio or transcript: {src}")
        target = OUT / "audio" / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file():
            shutil.copyfile(src, target)
        dataset_split = split
        if name == "g_group_finance":
            key = Path(filename).stem
            dataset_split = "holdout" if int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) % 5 == 0 else "train"
        result.append({"file": f"audio/{filename}", "dataset": name, "split": dataset_split, "text": row["text"]})
    return result


def read_manifest(name: str) -> list[dict[str, str]]:
    path = SUITES / name / "voice" / "transcripts.csv"
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    g_group = add_suite("g_group_finance", "train", read_manifest("g_group_finance"))
    finvoice_test = add_suite("finvoice_test", "holdout", read_manifest("finvoice_test"))
    rows = g_group + finvoice_test
    with (OUT / "aux_manifest.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["file", "dataset", "split", "text"])
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "dataset-metadata.json").write_text(
        json.dumps(
            {
                "title": "Finmi STT Multiset Auxiliary Audio 20261219",
                "id": "tuananhnguyendinh/finmi-stt-multiset-aux-20261219",
                "licenses": [{"name": "other"}],
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    counts = {(dataset, split): sum(r["dataset"] == dataset and r["split"] == split for r in rows)
              for dataset in {r["dataset"] for r in rows} for split in {r["split"] for r in rows}}
    assert len(g_group) == 529 and sum(r["split"] == "holdout" for r in g_group) > 90
    assert len(finvoice_test) == 120 and all((OUT / r["file"]).is_file() for r in rows)
    print(json.dumps({"rows": len(rows), "counts": {f"{k[0]}:{k[1]}": v for k, v in counts.items()}}, indent=2))


if __name__ == "__main__":
    main()

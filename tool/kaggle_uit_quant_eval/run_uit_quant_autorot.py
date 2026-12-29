"""Benchmark FP32, FP16, INT8-Static (orig) and INT8-Static (fine-tuned) on UIT-MLReceipts 250 labeled images
with --auto-rotate enabled (mirrors Android LocalReceiptOcrEngine.kt), using 3 CPU workers."""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/kaggle/input")
WORK = Path("/kaggle/working")
OUT_DIR = WORK / "uit_quant_dumps"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def first(pat: str) -> Path:
    matches = sorted(ROOT.rglob(pat))
    assert matches, f"Missing {pat} under {ROOT}"
    return matches[0]


def main() -> None:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "--prefer-binary", "onnxruntime", "opencv-python-headless"],
        check=True,
    )
    det = first("ppocrv6_tiny_det.onnx")
    script = first("ocr_mirror_dump.py")
    ids = first("uit_ids.txt")
    img_dir = first("000001.jpg").parent

    models = [
        ("fp32", first("viesvtr_fp32.onnx"), "ppocrv6_tiny_det+viesvtr_fp32"),
        ("fp16", first("viesvtr_fp16.onnx"), "ppocrv6_tiny_det+viesvtr_fp16"),
        ("int8_orig", first("viesvtr_int8_static.onnx"), "ppocrv6_tiny_det+viesvtr_int8_static"),
        ("int8_ft", first("viesvtr_ft_int8_static.onnx"), "ppocrv6_tiny_det+viesvtr_ft_int8_static"),
    ]

    n_workers = 3
    for tag, rec, name in models:
        t0 = time.perf_counter()
        print(f"[START] UIT {tag} ({rec.name}) with {n_workers} workers + --auto-rotate", flush=True)
        shards = [WORK / f"_tmp_{tag}_s{i}.jsonl" for i in range(n_workers)]
        procs = [
            subprocess.Popen([
                sys.executable, str(script),
                "--det", str(det),
                "--rec", str(rec),
                "--images", str(img_dir),
                "--ids", str(ids),
                "--out", str(sf),
                "--shard", f"{i}/{n_workers}",
                "--threads", "1",
                "--name", name,
                "--auto-rotate",
            ])
            for i, sf in enumerate(shards)
        ]
        codes = [p.wait() for p in procs]
        if any(c != 0 for c in codes):
            raise RuntimeError(f"UIT {tag} failed with {codes}")
        final_p = OUT_DIR / f"uit_autorot_{tag}.jsonl"
        with final_p.open("w", encoding="utf-8") as fh:
            for sf in shards:
                fh.write(sf.read_text(encoding="utf-8"))
                sf.unlink()
        dt = time.perf_counter() - t0
        cnt = len(final_p.read_text(encoding="utf-8").splitlines())
        print(f"[DONE] UIT {tag}: {cnt} images in {dt:.1f}s", flush=True)


if __name__ == "__main__":
    main()

"""Kaggle kernel: run tool/ocr_mirror_dump.py (Android-mirror OCR, INT8 ONNX) over the labeled UIT-MLReceipts train images.

Inputs (attached datasets): quchuy2k4/uit-mlreceipts (images), tuananhnguyendinh/uit-eval-models-int8
(ppocrv6_tiny_det.onnx, viesvtr_int8_static.onnx, ocr_mirror_dump.py, ids.txt). Output: /kaggle/working/uit_int8.jsonl
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path("/kaggle/input")
W = Path("/kaggle/working")


def first(pat):
    m = sorted(ROOT.rglob(pat))
    if not m:
        raise FileNotFoundError(pat)
    return m[0]


subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--prefer-binary", "onnxruntime", "opencv-python-headless"], check=True)
det, rec, script, ids = first("ppocrv6_tiny_det.onnx"), first("viesvtr_int8_static.onnx"), first("ocr_mirror_dump.py"), first("ids.txt")
imgdir = first("000001.jpg").parent
print("images:", imgdir, "n_ids:", len(ids.read_text().split()), "cpus:", os.cpu_count(), flush=True)
n = min(4, os.cpu_count() or 1)
procs = [
    subprocess.Popen([sys.executable, str(script), "--det", str(det), "--rec", str(rec), "--images", str(imgdir), "--out", str(W / f"s{i}.jsonl"),
                      "--ids", str(ids), "--shard", f"{i}/{n}", "--threads", "1", "--name", "ppocrv6_tiny_det+viesvtr_int8_static"])
    for i in range(n)
]
for p in procs:
    assert p.wait() == 0
rows = {}
for i in range(n):
    for l in (W / f"s{i}.jsonl").read_text(encoding="utf-8").splitlines():
        if l.strip():
            r = json.loads(l)
            rows[r["image_id"]] = r
order = [x.strip() for x in ids.read_text().splitlines() if x.strip()]
with (W / "uit_int8.jsonl").open("w", encoding="utf-8") as fh:
    for k in order:
        if k in rows:
            fh.write(json.dumps(rows[k], ensure_ascii=False) + "\n")
for i in range(n):
    (W / f"s{i}.jsonl").unlink()
print("done", len(rows), "of", len(order), flush=True)

"""Kaggle kernel: OCR mirror on the labeled UIT images at several detector resolutions (experiment: does a larger
detector input recover totals that the 960 px limit loses?). Output: uit_int8_<side>.jsonl per side."""
import json, os, subprocess, sys
from pathlib import Path

ROOT, W = Path("/kaggle/input"), Path("/kaggle/working")
first = lambda pat: sorted(ROOT.rglob(pat))[0]
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--prefer-binary", "onnxruntime", "opencv-python-headless"], check=True)
det, rec, script, ids = first("ppocrv6_tiny_det.onnx"), first("viesvtr_int8_static.onnx"), first("ocr_mirror_dump.py"), first("ids.txt")
src = script.read_text()
if "--det-max-side" not in src:  # dataset copy predates the option: patch the constant
    src = src.replace("960.0 / max_side if max_side > 960", "SIDE / max_side if max_side > SIDE").replace("def detect_boxes", f"SIDE = float(os.environ.get('DET_SIDE', '960'))\n\ndef detect_boxes", 1)
    if "import os" not in src: src = "import os\n" + src
patched = W / "mirror.py"; patched.write_text(src)
imgdir = first("000001.jpg").parent
n = min(4, os.cpu_count() or 1)
for side in (1280, 1600):
    env = dict(os.environ, DET_SIDE=str(side))
    procs = [subprocess.Popen([sys.executable, str(patched), "--det", str(det), "--rec", str(rec), "--images", str(imgdir), "--out", str(W / f"s{side}_{i}.jsonl"),
                               "--ids", str(ids), "--shard", f"{i}/{n}", "--threads", "1", "--name", f"det{side}"], env=env) for i in range(n)]
    for p in procs: assert p.wait() == 0
    with (W / f"uit_int8_{side}.jsonl").open("w", encoding="utf-8") as fh:
        for i in range(n):
            f = W / f"s{side}_{i}.jsonl"; fh.write(f.read_text(encoding="utf-8")); f.unlink()
    print("done", side, flush=True)

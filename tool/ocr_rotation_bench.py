"""Interleaved old-vs-new (auto-rotate off/on) run, one process, so per-image latencies are comparable.

Usage: python tool/ocr_rotation_bench.py --det D --rec R --images DIR --ids ids.txt --out-old old.jsonl --out-new new.jsonl [--threads 1]
"""
import argparse
import json
from pathlib import Path

import cv2

from ocr_mirror_dump import make_session, run_ocr


def main() -> None:
    ap = argparse.ArgumentParser()
    for k in ("--det", "--rec", "--images", "--ids", "--out-old", "--out-new"):
        ap.add_argument(k, required=True)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--name", default="ppocrv6_tiny_det+viesvtr_int8_static")
    a = ap.parse_args()
    ids = [l.strip() for l in Path(a.ids).read_text().splitlines() if l.strip()]
    det = make_session(Path(a.det), a.threads)
    rec = make_session(Path(a.rec), a.threads)
    with open(a.out_old, "w", encoding="utf-8") as fo, open(a.out_new, "w", encoding="utf-8") as fn:
        for n, iid in enumerate(ids, 1):
            bgr = cv2.imread(str(Path(a.images) / iid))
            for auto, fh in ((False, fo), (True, fn)):
                o = run_ocr(det, rec, bgr, auto)
                o["modelName"] = a.name
                fh.write(json.dumps({"image_id": iid, "ocr": o}, ensure_ascii=False) + "\n")
                fh.flush()
            if n % 10 == 0:
                print(n, flush=True)


if __name__ == "__main__":
    main()

"""Detector-only pass over images: stores detector boxes (no recognition) so the orientation test can be tuned/counted offline.

Usage: python tool/ocr_rotation_scan.py --det DET.onnx --images DIR --ids ids.txt --out boxes.jsonl [--shard 0/2] [--threads 2]
Output line: {image_id, w, h, detMs, boxes:[[x1,y1,x2,y2],...]}  (resumable)
"""
import argparse
import json
import time
from pathlib import Path

import cv2

from ocr_mirror_dump import detect_boxes, make_session


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--det", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--ids", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--threads", type=int, default=1)
    a = ap.parse_args()
    si, sn = (int(x) for x in a.shard.split("/"))
    ids = [l.strip() for l in Path(a.ids).read_text().splitlines() if l.strip()]
    ids = [x for k, x in enumerate(ids) if k % sn == si]
    out = Path(a.out)
    done = {json.loads(l)["image_id"] for l in out.read_text().splitlines() if l.strip()} if out.exists() else set()
    det = make_session(Path(a.det), a.threads)
    with out.open("a", encoding="utf-8") as fh:
        for n, iid in enumerate([x for x in ids if x not in done], 1):
            bgr = cv2.imread(str(Path(a.images) / iid))
            if bgr is None:
                continue
            t0 = time.perf_counter()
            boxes = detect_boxes(det, bgr)
            ms = int(round((time.perf_counter() - t0) * 1000))
            fh.write(json.dumps({"image_id": iid, "w": bgr.shape[1], "h": bgr.shape[0], "detMs": ms, "boxes": [list(b) for b in boxes]}) + "\n")
            fh.flush()
            if n % 100 == 0:
                print(f"  {n}", flush=True)


if __name__ == "__main__":
    main()

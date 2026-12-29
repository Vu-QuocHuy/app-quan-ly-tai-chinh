"""Make PP-OCR recognition crops for MC-OCR seller names.

Usage: python tool/prepare_mcocr_seller.py SPLIT_JSONL IMAGE_DIR OUTPUT_DIR
The split JSONL is artifacts/ocr_step1/split.jsonl from this project.
"""

import argparse
import json
import unicodedata
from pathlib import Path

import cv2
import numpy as np


def crop_seller(image: np.ndarray, segments: list[list[float]]) -> np.ndarray | None:
    points = np.asarray(
        [(segment[i], segment[i + 1]) for segment in segments for i in range(0, len(segment) - 1, 2)],
        dtype=np.float32,
    )
    if len(points) < 3 or not np.isfinite(points).all():
        return None
    box = cv2.boxPoints(cv2.minAreaRect(points))
    first = int(np.argmin(box.sum(axis=1)))
    before, after = box[(first - 1) % 4], box[(first + 1) % 4]
    top_right, bottom_left = (before, after) if before[0] > after[0] else (after, before)
    source = np.float32([box[first], top_right, box[(first + 2) % 4], bottom_left])
    width = round(max(np.linalg.norm(source[0] - source[1]), np.linalg.norm(source[2] - source[3])))
    height = round(max(np.linalg.norm(source[0] - source[3]), np.linalg.norm(source[1] - source[2])))
    if width < 2 or height < 2:
        return None
    target = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
    crop = cv2.warpPerspective(image, cv2.getPerspectiveTransform(source, target), (width, height))
    if height > width * 1.5:
        crop = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)
    return crop


def convert(split_file: Path, images: Path, output: Path) -> dict[str, int]:
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    mapping = {"dev": "train", "used": "val", "test": "test"}
    lists = {split: [] for split in mapping.values()}
    counts = {split: 0 for split in mapping.values()}
    counts["skipped"] = 0
    for line in split_file.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        split = mapping[row["split"]]
        image_path = images / row["image_id"]
        image = cv2.imread(str(image_path))
        if image is None:
            raise ValueError(f"Cannot read image: {image_path}")
        for index, annotation in enumerate(row["lines"]):
            if annotation["label"] != "SELLER":
                continue
            label = unicodedata.normalize("NFC", annotation["text"].strip())
            if not label or "\t" in label or "\n" in label:
                counts["skipped"] += 1
                continue
            crop = crop_seller(image, annotation["segmentation"])
            if crop is None:
                counts["skipped"] += 1
                continue
            relative = Path(split) / f"{image_path.stem}_{index:02d}.jpg"
            (output / split).mkdir(exist_ok=True)
            if not cv2.imwrite(str(output / relative), crop):
                raise OSError(f"Cannot write crop: {output / relative}")
            lists[split].append(f"{relative.as_posix()}\t{label}\n")
            counts[split] += 1
    for split, labels in lists.items():
        (output / f"{split}_list.txt").write_text("".join(labels), encoding="utf-8")
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split_file", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(convert(args.split_file, args.images, args.output))


if __name__ == "__main__":
    main()

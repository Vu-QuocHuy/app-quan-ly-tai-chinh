"""Convert the official VinText original archive to PaddleOCR recognition crops.

Usage: python tool/prepare_vintext.py /path/to/vietnamese /path/to/output
Requires opencv-python and numpy. Keep the output private: VinText is research-only.
"""

import argparse
import hashlib
import re
import unicodedata
from pathlib import Path

import cv2
import numpy as np


def crop_quad(image: np.ndarray, values: list[float]) -> np.ndarray | None:
    points = np.asarray(values, dtype=np.float32).reshape(4, 2)
    if not np.isfinite(points).all():
        return None
    width = round(max(np.linalg.norm(points[0] - points[1]), np.linalg.norm(points[2] - points[3])))
    height = round(max(np.linalg.norm(points[0] - points[3]), np.linalg.norm(points[1] - points[2])))
    if width < 2 or height < 2:
        return None
    target = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
    crop = cv2.warpPerspective(image, cv2.getPerspectiveTransform(points, target), (width, height))
    if height > width * 1.5:
        crop = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)
    return crop


def convert(source: Path, output: Path) -> dict[str, int]:
    root = source / "vietnamese" if (source / "vietnamese").is_dir() else source
    labels_dir = root / "labels"
    train_dir = root / "train_images"
    test_dir = root / "test_image"
    for directory in (labels_dir, train_dir, test_dir):
        if not directory.is_dir():
            raise ValueError(f"Missing VinText directory: {directory}")
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    rows = {name: [] for name in ("train", "val", "test")}
    counts = {name: 0 for name in ("train", "val", "test")}
    counts["skipped"] = 0

    for image_dir, official_split in ((train_dir, "train"), (test_dir, "test")):
        for image_path in sorted(image_dir.iterdir()):
            if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                continue
            image_id_match = re.search(r"\d+", image_path.stem)
            if image_id_match is None:
                raise ValueError(f"Cannot identify image: {image_path}")
            image_id = int(image_id_match.group())
            label_path = labels_dir / f"gt_{image_id}.txt"
            if not label_path.is_file():
                raise ValueError(f"Missing annotation: {label_path}")
            image = cv2.imread(str(image_path))
            if image is None:
                raise ValueError(f"Cannot read image: {image_path}")
            # Split by source image, never by crop, to keep related words together.
            split = "val" if official_split == "train" and int(hashlib.sha256(image_path.name.encode()).hexdigest(), 16) % 10 == 0 else official_split
            for index, line in enumerate(label_path.read_text(encoding="utf-8-sig").splitlines()):
                parts = line.split(",", 8)
                if len(parts) != 9:
                    counts["skipped"] += 1
                    continue
                label = unicodedata.normalize("NFC", parts[8].strip())
                if not label or label == "###" or "\t" in label or len(label) > 25:
                    counts["skipped"] += 1
                    continue
                try:
                    coordinates = [float(value) for value in parts[:8]]
                except ValueError:
                    counts["skipped"] += 1
                    continue
                crop = crop_quad(image, coordinates)
                if crop is None:
                    counts["skipped"] += 1
                    continue
                relative_path = Path(split) / f"{image_path.stem}_{index:03d}.jpg"
                (output / split).mkdir(exist_ok=True)
                if not cv2.imwrite(str(output / relative_path), crop):
                    raise OSError(f"Cannot write crop: {output / relative_path}")
                rows[split].append(f"{relative_path.as_posix()}\t{label}\n")
                counts[split] += 1

    for split, lines in rows.items():
        (output / f"{split}_list.txt").write_text("".join(lines), encoding="utf-8")
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Extracted VinText Original folder")
    parser.add_argument("output", type=Path, help="Empty output directory")
    args = parser.parse_args()
    print(convert(args.source, args.output))


if __name__ == "__main__":
    main()

"""Step 1: Audit VinText, MC-OCR, and UIT-MLReceipts on Kaggle (CPU-only).

Outputs:
- /kaggle/working/step1_report.json
- /kaggle/working/vi_receipt_dict.txt
- /kaggle/working/uit_crops_preview.jpg
"""

import json
import math
import random
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

INPUT_ROOT = Path("/kaggle/input")
WORK_DIR = Path("/kaggle/working")

BASE_VI_CHARS = (
    "áàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệóòỏõọôốồổỗộơớờởỡợíìỉĩịúùủũụưứừửữựýỳỷỹỵđ"
    "ÁÀẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬÉÈẺẼẸÊẾỀỂỄỆÓÒỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÍÌỈĨỊÚÙỦŨỤƯỨỪỬỮỰÝỲỶỸỴĐ"
    "0123456789"
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~°₫"
)


def find_first(pattern: str) -> Path | None:
    matches = sorted(INPUT_ROOT.rglob(pattern))
    return matches[0] if matches else None


def percentiles(values: list[int]) -> dict[str, int]:
    if not values:
        return {}
    s = sorted(values)
    n = len(s)
    return {
        "min": s[0],
        "p50": s[n // 2],
        "p95": s[min(n - 1, int(n * 0.95))],
        "p99": s[min(n - 1, int(n * 0.99))],
        "max": s[-1],
    }


def audit_vintext() -> dict:
    train_list = find_first("train_list.txt")
    if train_list is None:
        return {"error": "vintext train_list.txt not found"}
    root = train_list.parent
    result = {"root": str(root), "splits": {}, "chars": Counter()}
    lengths = []
    nfd_count = 0
    for split in ("train", "val", "test"):
        fp = root / f"{split}_list.txt"
        if not fp.is_file():
            continue
        lines = fp.read_text(encoding="utf-8").splitlines()
        missing = 0
        for i, line in enumerate(lines):
            rel, label = line.rsplit("\t", 1)
            if i < 200 and not (root / rel).is_file():
                missing += 1
            if label != unicodedata.normalize("NFC", label):
                nfd_count += 1
            label = unicodedata.normalize("NFC", label)
            lengths.append(len(label))
            result["chars"].update(label)
        result["splits"][split] = {"count": len(lines), "sample_missing_in_first_200": missing}
    result["len_stats"] = percentiles(lengths)
    result["nfd_count"] = nfd_count
    result["unique_chars"] = len(result["chars"])
    return result


def audit_mcocr() -> dict:
    split_file = find_first("split.jsonl")
    if split_file is None:
        return {"error": "split.jsonl not found"}

    # Locate MC-OCR image directories under /kaggle/input
    img_dirs = []
    for candidate in sorted(INPUT_ROOT.rglob("mcocr_public_145013*.jpg")):
        if candidate.parent not in img_dirs:
            img_dirs.append(candidate.parent)
        if len(img_dirs) >= 5:
            break

    rows = [json.loads(line) for line in split_file.read_text(encoding="utf-8").splitlines()]
    dir_hits = {}
    for d in img_dirs:
        hits = sum(1 for r in rows if (d / r["image_id"]).is_file())
        dir_hits[str(d)] = hits

    best_dir = max(dir_hits, key=dir_hits.get) if dir_hits else None
    lengths = []
    fields = Counter()
    chars = Counter()
    vertical_count = 0
    for r in rows:
        for ann in r["lines"]:
            lbl = unicodedata.normalize("NFC", ann["text"].strip())
            fields[(r["split"], ann["label"])] += 1
            lengths.append(len(lbl))
            chars.update(lbl)
            segs = ann.get("segmentation", [])
            pts = [(s[i], s[i + 1]) for s in segs for i in range(0, len(s) - 1, 2)]
            if pts:
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                w = max(xs) - min(xs)
                h = max(ys) - min(ys)
                if w > 0 and h > w * 1.5:
                    vertical_count += 1

    return {
        "split_file": str(split_file),
        "total_images": len(rows),
        "dir_hits": dir_hits,
        "best_dir": best_dir,
        "fields": {f"{k[0]}:{k[1]}": v for k, v in sorted(fields.items())},
        "len_stats": percentiles(lengths),
        "vertical_boxes": vertical_count,
        "chars": chars,
    }


def audit_uit_mlreceipts() -> dict:
    train_json = find_first("train.json")
    if train_json is None:
        return {"error": "UIT-MLReceipts train.json not found"}
    root = train_json.parent
    data = json.loads(train_json.read_text(encoding="utf-8"))
    images = {img["id"]: img for img in data["images"]}

    by_image = defaultdict(list)
    skipped_placeholder = 0
    for ann in data["annotations"]:
        raw = str(ann.get("text", "")).strip()
        lbl = unicodedata.normalize("NFC", raw)
        if lbl in {"", "a", "###"}:
            skipped_placeholder += 1
            continue
        by_image[ann["image_id"]].append((ann, lbl))

    exif_orientations = Counter()
    size_mismatch_raw = 0
    size_mismatch_transposed = 0
    vertical_boxes = 0
    oob_boxes = 0
    has_seg = 0
    lengths = []
    chars = Counter()
    cat_names = {c["id"]: c["name"] for c in data.get("categories", [])}
    cat_counts = Counter()

    preview_samples = []
    for img_id, items in sorted(by_image.items()):
        info = images[img_id]
        img_path = root / "train" / info["file_name"]
        if not img_path.is_file():
            continue
        with Image.open(img_path) as im:
            exif = im.getexif()
            orient = exif.get(274, 1) if exif else 1
            exif_orientations[orient] += 1
            raw_w, raw_h = im.size
            im_t = ImageOps.exif_transpose(im)
            t_w, t_h = im_t.size
            if (raw_w, raw_h) != (info["width"], info["height"]):
                size_mismatch_raw += 1
            if (t_w, t_h) != (info["width"], info["height"]):
                size_mismatch_transposed += 1

            for ann, lbl in items:
                lengths.append(len(lbl))
                chars.update(lbl)
                cat_counts[cat_names.get(ann["category_id"], str(ann["category_id"]))] += 1
                if ann.get("segmentation"):
                    has_seg += 1
                x, y, w, h = ann["bbox"]
                if w > 0 and h > w * 1.5:
                    vertical_boxes += 1
                if x < -2 or y < -2 or x + w > info["width"] + 2 or y + h > info["height"] + 2:
                    oob_boxes += 1
                preview_samples.append((img_path, info, orient, ann, lbl))

    # Build visual contact sheet of 24 samples to inspect crop quality
    rng = random.Random(42)
    chosen = rng.sample(preview_samples, min(24, len(preview_samples)))
    tile_w, tile_h = 420, 96
    cols = 2
    rows_n = math.ceil(len(chosen) / cols)
    sheet = Image.new("RGB", (cols * tile_w, rows_n * tile_h), (245, 245, 245))
    draw = ImageDraw.Draw(sheet)

    for idx, (img_path, info, orient, ann, lbl) in enumerate(chosen):
        r, c = divmod(idx, cols)
        ox, oy = c * tile_w, r * tile_h
        with Image.open(img_path) as im:
            im = im.convert("RGB")
            x, y, w, h = ann["bbox"]
            crop = im.crop((
                max(0, math.floor(x)),
                max(0, math.floor(y)),
                min(im.width, math.ceil(x + w)),
                min(im.height, math.ceil(y + h)),
            ))
            if crop.height > crop.width * 1.5:
                crop = crop.rotate(-90, expand=True)
            crop.thumbnail((tile_w - 16, tile_h - 32))
            sheet.paste(crop, (ox + 8, oy + 26))
        header = f"[o={orient} {int(w)}x{int(h)}] {lbl[:42]}"
        draw.text((ox + 8, oy + 6), header.encode("ascii", "replace").decode("ascii"), fill=(10, 10, 10))
        draw.rectangle([ox, oy, ox + tile_w - 1, oy + tile_h - 1], outline=(180, 180, 180))

    sheet.save(WORK_DIR / "uit_crops_preview.jpg", quality=92)

    return {
        "root": str(root),
        "total_images_in_json": len(images),
        "real_text_images": len(by_image),
        "real_text_annotations": sum(len(v) for v in by_image.values()),
        "skipped_placeholder_annotations": skipped_placeholder,
        "exif_orientations": dict(exif_orientations),
        "size_mismatch_raw_vs_json": size_mismatch_raw,
        "size_mismatch_transposed_vs_json": size_mismatch_transposed,
        "vertical_boxes": vertical_boxes,
        "oob_boxes": oob_boxes,
        "annotations_with_segmentation": has_seg,
        "categories": dict(cat_counts),
        "len_stats": percentiles(lengths),
        "sample_labels": [lbl for _, _, _, _, lbl in chosen[:12]],
        "chars": chars,
    }


def main() -> None:
    print("Input root contents:", [p.name for p in sorted(INPUT_ROOT.rglob("*")) if p.parent == INPUT_ROOT or p.parent.parent == INPUT_ROOT][:30])

    vt = audit_vintext()
    mc = audit_mcocr()
    uit = audit_uit_mlreceipts()

    all_chars = Counter()
    for d in (vt, mc, uit):
        if "chars" in d:
            all_chars.update(d["chars"])

    base_set = set(BASE_VI_CHARS)
    oov = {ch: cnt for ch, cnt in all_chars.items() if ch not in base_set and ch != " "}
    oov_sorted = sorted(oov.items(), key=lambda kv: -kv[1])

    # Build unified dict: BASE_VI_CHARS + any OOV char occurring >= 3 times (excluding control/whitespace)
    extra_chars = [ch for ch, cnt in oov_sorted if cnt >= 3 and not ch.isspace() and unicodedata.category(ch)[0] != "C"]
    final_dict = list(BASE_VI_CHARS) + extra_chars
    (WORK_DIR / "vi_receipt_dict.txt").write_text("\n".join(final_dict) + "\n", encoding="utf-8")

    report = {
        "vintext": {k: v for k, v in vt.items() if k != "chars"},
        "mcocr": {k: v for k, v in mc.items() if k != "chars"},
        "uit_mlreceipts": {k: v for k, v in uit.items() if k != "chars"},
        "dict_size": len(final_dict),
        "extra_chars_added": extra_chars,
        "top_oov_chars_vs_base": oov_sorted[:40],
    }
    (WORK_DIR / "step1_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

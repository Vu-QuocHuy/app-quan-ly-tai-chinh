"""Dựng thư mục dữ liệu đo trên máy (bench/) để đẩy vào điện thoại bằng adb.

Kết quả (mặc định build/device_bench/bench):
  ocr/<ảnh>          ảnh hóa đơn được chọn
  ocr/labels.csv     file,total,date,seller (nhãn chuẩn hóa để chấm điểm)
  ocr/split.jsonl    chép nguyên nếu đưa vào --split (có nhãn ADDRESS)
  models/*.onnx      recognizer thêm để so sánh (FP32, FP16...)
  voice/*.wav        PCM16 mono 16 kHz
  voice/transcripts.csv  file,text,expected_route

Ví dụ:
  python tool/device_bench/prepare_dataset.py \
      --images D:/mcocr/train_images --mcocr-csv D:/mcocr/mcocr_train_df.csv \
      --voice-dir D:/finvoice/test --transcripts D:/finvoice/test.csv \
      --model D:/models/viesvtr_fp32.onnx

Nhãn ảnh nhận một trong ba dạng:
  --labels   CSV có cột file (hoặc image_id/img_id), total, date (YYYY-MM-DD), seller
  --mcocr-csv  bảng MC-OCR: img_id, anno_texts, anno_labels (tách bằng |||)
  --split    split.jsonl của nhóm: {image_id, total, date, seller, lines}
Ảnh được chọn theo --ids-from (mặc định 30 ảnh của bảng đo B0/B1 trong
docs/ai-optimization/data/ocr_latency_b0_b1.csv), hoặc --all, có thể thêm --limit.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_IDS = ROOT / "docs" / "ai-optimization" / "data" / "ocr_latency_b0_b1.csv"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
SAMPLE_RATE = 16000
LABEL_COLUMNS = ("file", "total", "date", "seller")


# ---------------------------------------------------------------------------
# Nhãn
# ---------------------------------------------------------------------------
def parse_total(text: str) -> int | None:
    """Số tiền VND trong một chuỗi nhãn TOTAL_COST ("Tổng: 133.000đ" -> 133000)."""
    best = None
    for raw in re.findall(r"\d[\d.,\s]*\d|\d", text or ""):
        token = re.sub(r"\s", "", raw)
        token = re.sub(r"[.,]\d{2}$", "", token) if re.search(r"\d{3}[.,]\d{2}$", token) else token
        digits = re.sub(r"[.,]", "", token)
        if digits:
            best = int(digits)
    return best


def parse_date(text: str) -> str:
    """Ngày dạng YYYY-MM-DD từ "Ngày 20/08/2020 10:20", "20-08-20"; rỗng nếu không thấy."""
    match = re.search(r"(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{2,4})", text or "")
    if not match:
        return ""
    day, month, year = (int(part) for part in match.groups())
    if year < 100:
        year += 2000
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return ""
    return f"{year:04d}-{month:02d}-{day:02d}"


def labels_from_mcocr(path: Path) -> dict[str, dict]:
    """Bảng MC-OCR -> {ảnh: {total, date, seller}}."""
    result: dict[str, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            image = (row.get("img_id") or row.get("image_id") or "").strip()
            if not image:
                continue
            texts = (row.get("anno_texts") or "").split("|||")
            labels = (row.get("anno_labels") or "").split("|||")
            by_label: dict[str, list[str]] = {}
            for text, label in zip(texts, labels):
                by_label.setdefault(label.strip().upper(), []).append(text.strip())
            totals = [parse_total(t) for t in by_label.get("TOTAL_COST", [])]
            totals = [t for t in totals if t]
            dates = [parse_date(t) for t in by_label.get("TIMESTAMP", [])]
            dates = [d for d in dates if d]
            result[image] = {
                "total": max(totals) if totals else "",
                "date": dates[0] if dates else "",
                "seller": " ".join(by_label.get("SELLER", [])),
            }
    return result


def labels_from_csv(path: Path) -> dict[str, dict]:
    result: dict[str, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            image = (row.get("file") or row.get("image_id") or row.get("img_id") or "").strip()
            if image:
                result[image] = {
                    "total": (row.get("total") or "").strip(),
                    "date": (row.get("date") or "").strip(),
                    "seller": (row.get("seller") or "").strip(),
                }
    return result


def labels_from_split(path: Path) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        result[row["image_id"]] = {
            "total": row.get("total") or "",
            "date": row.get("date") or "",
            "seller": row.get("seller") or "",
        }
    return result


def read_ids(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [row["image_id"].strip() for row in csv.DictReader(handle) if row.get("image_id")]


def write_labels(path: Path, images: list[str], labels: dict[str, dict]) -> int:
    written = 0
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(LABEL_COLUMNS)
        for image in images:
            label = labels.get(image)
            if label is None:
                continue
            writer.writerow([image, label["total"], label["date"], label["seller"]])
            written += 1
    return written


# ---------------------------------------------------------------------------
# Âm thanh
# ---------------------------------------------------------------------------
def wav_ok(path: Path) -> bool:
    """PCM16 mono 16 kHz: định dạng engine trên máy đọc được."""
    try:
        with wave.open(str(path), "rb") as handle:
            return (
                handle.getnchannels() == 1
                and handle.getsampwidth() == 2
                and handle.getframerate() == SAMPLE_RATE
                and handle.getcomptype() == "NONE"
            )
    except (wave.Error, EOFError, OSError):
        return False


def copy_wav(source: Path, target: Path) -> str:
    """Chép (hoặc đổi định dạng bằng ffmpeg). Trả về 'copied' / 'converted' / 'skipped'."""
    if source.suffix.lower() == ".wav" and wav_ok(source):
        shutil.copyfile(source, target)
        return "copied"
    if shutil.which("ffmpeg") is None:
        return "skipped"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(source),
         "-ac", "1", "-ar", str(SAMPLE_RATE), "-sample_fmt", "s16", str(target)],
        check=True,
    )
    return "converted"


def read_transcripts(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = []
        for row in csv.DictReader(handle):
            name = (row.get("file") or row.get("path") or row.get("audio") or "").strip()
            text = (row.get("text") or row.get("transcript") or "").strip()
            if name:
                rows.append({"file": name, "text": text, "expected_route": (row.get("expected_route") or "").strip()})
        return rows


# ---------------------------------------------------------------------------
def _find_images(folder: Path) -> dict[str, Path]:
    return {p.name: p for p in folder.rglob("*") if p.suffix.lower() in IMAGE_EXTENSIONS}


def build(args: argparse.Namespace) -> dict:
    out = Path(args.out)
    report: dict = {"out": str(out)}
    if args.clean and out.exists():
        shutil.rmtree(out)

    if args.images:
        found = _find_images(Path(args.images))
        if args.all:
            wanted = sorted(found)
        else:
            wanted = read_ids(Path(args.ids_from))
        if args.limit:
            wanted = wanted[: args.limit]
        missing = [name for name in wanted if name not in found]
        chosen = [name for name in wanted if name in found]
        ocr_dir = out / "ocr"
        ocr_dir.mkdir(parents=True, exist_ok=True)
        for name in chosen:
            shutil.copyfile(found[name], ocr_dir / name)
        labels: dict[str, dict] = {}
        if args.split:
            labels.update(labels_from_split(Path(args.split)))
            shutil.copyfile(args.split, ocr_dir / "split.jsonl")
        if args.mcocr_csv:
            labels.update(labels_from_mcocr(Path(args.mcocr_csv)))
        if args.labels:
            labels.update(labels_from_csv(Path(args.labels)))
        labelled = write_labels(ocr_dir / "labels.csv", chosen, labels) if labels else 0
        report["ocr"] = {"images": len(chosen), "labelled": labelled, "missing": missing}

    if args.model:
        models = out / "models"
        models.mkdir(parents=True, exist_ok=True)
        for model in args.model:
            shutil.copyfile(model, models / Path(model).name)
        report["models"] = [Path(m).name for m in args.model]

    if args.voice_dir:
        voice_in = Path(args.voice_dir)
        voice_out = out / "voice"
        voice_out.mkdir(parents=True, exist_ok=True)
        if args.transcripts:
            items = read_transcripts(Path(args.transcripts))
        else:
            items = [{"file": p.name, "text": "", "expected_route": ""}
                     for p in sorted(voice_in.glob("*.wav"))]
        if args.voice_limit:
            items = items[: args.voice_limit]
        status: dict[str, int] = {}
        kept = []
        for item in items:
            source = voice_in / item["file"]
            if not source.exists():
                status["missing"] = status.get("missing", 0) + 1
                continue
            target_name = Path(item["file"]).with_suffix(".wav").name
            result = copy_wav(source, voice_out / target_name)
            status[result] = status.get(result, 0) + 1
            if result != "skipped":
                kept.append({**item, "file": target_name})
        with (voice_out / "transcripts.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=("file", "text", "expected_route"), lineterminator="\n")
            writer.writeheader()
            writer.writerows(kept)
        report["voice"] = {"clips": len(kept), **status}
    return report


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default=str(ROOT / "build" / "device_bench" / "bench"))
    parser.add_argument("--clean", action="store_true", help="xóa thư mục đích trước")
    parser.add_argument("--images", help="thư mục ảnh hóa đơn (tìm cả thư mục con)")
    parser.add_argument("--ids-from", default=str(DEFAULT_IDS), help="CSV có cột image_id")
    parser.add_argument("--all", action="store_true", help="lấy mọi ảnh thay vì --ids-from")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--labels", help="CSV file,total,date,seller")
    parser.add_argument("--mcocr-csv", help="bảng MC-OCR (img_id, anno_texts, anno_labels)")
    parser.add_argument("--split", help="split.jsonl của nhóm")
    parser.add_argument("--model", action="append", help="recognizer .onnx thêm (lặp lại được)")
    parser.add_argument("--voice-dir", help="thư mục ghi âm")
    parser.add_argument("--transcripts", help="CSV file,text[,expected_route]")
    parser.add_argument("--voice-limit", type=int, default=0)
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    report = build(parse_args(argv))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report.get("ocr", {}).get("missing"):
        print(f"Thiếu {len(report['ocr']['missing'])} ảnh trong --images.", file=sys.stderr)
    if report.get("voice", {}).get("skipped"):
        print("Có tệp âm thanh sai định dạng và không có ffmpeg để đổi: đã bỏ qua.", file=sys.stderr)
    print(f"\nĐẩy lên máy: python tool/device_bench/adb_sync.py push --src {report['out']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Lấy bản ghi âm thẳng từ điện thoại vào thư mục đo giọng nói của app.

Ghi 30 câu bằng app Ghi âm của điện thoại, theo đúng thứ tự in ra bởi
`--list`; không cần đổi tên tệp. Script tìm các bản ghi mới nhất trong thư mục
ghi âm (Redmi/HyperOS: /sdcard/Android/data/com.android.soundrecorder/files), xếp theo giờ ghi, gán lần lượt cho
Q01, Q02, ... (tệp đã đặt tên theo mã câu, ví dụ Q05.m4a, thì giữ đúng mã),
đổi sang WAV 16 kHz rồi đẩy vào bench/voice của app kèm transcripts.csv.

  python tool/device_bench/pull_voice.py --list         # in 30 câu cần đọc
  python tool/device_bench/pull_voice.py --dry-run      # xem tệp nào gán cho câu nào
  python tool/device_bench/pull_voice.py                # kéo, đổi định dạng, đẩy vào app

Tùy chọn: --since "2026-12-17 15:00" chỉ lấy bản ghi từ giờ đó; --dir để chỉ
thư mục ghi âm khác; --speaker tv4 để lưu riêng bản ghi của từng người.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adb_sync import check_remote, device_dir  # noqa: E402
from prepare_dataset import AUDIO_EXTENSIONS, QUESTIONS, ROOT, copy_wav  # noqa: E402

# 10 câu tra cứu trả lời trên máy, 5 câu gửi server, 15 lệnh ghi có số tiền.
VOICE_IDS = (
    "Q01", "Q02", "Q03", "Q04", "Q05", "Q06", "Q07", "Q08", "Q09", "Q10",
    "Q13", "Q14", "Q17", "Q18", "Q20",
    "Q21", "Q22", "Q23", "Q24", "Q25", "Q26", "Q27", "Q28",
    "Q75", "Q76", "Q77", "Q78", "Q79", "Q80", "Q81",
)
RECORDER_DIRS = (
    # MIUI/HyperOS mới: thư mục riêng của app Ghi âm, chỉ adb đọc được.
    "/sdcard/Android/data/com.android.soundrecorder/files",
    "/sdcard/MIUI/sound_recorder",
    "/sdcard/Recordings",
    "/sdcard/Recordings/Voice Recorder",
    "/sdcard/Music/Recordings",
    "/sdcard/Recorder",
    "/sdcard/Sounds",
)
ID_PATTERN = re.compile(r"^(Q\d{2,3})$", re.IGNORECASE)


def questions(path: Path = QUESTIONS) -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))["questions"]
    return {q["id"].upper(): q for q in data}


def adb_cmd(serial: str | None) -> list[str]:
    return ["adb"] + (["-s", serial] if serial else [])


def list_remote(adb: list[str], folders: list[str]) -> list[tuple[int, str]]:
    """(giờ sửa, đường dẫn) của các tệp âm thanh, chỉ tầng đầu của mỗi thư mục."""
    found: dict[str, int] = {}
    for folder in folders:
        out = subprocess.run(
            adb + ["shell", f"find '{folder}' -maxdepth 1 -type f -exec stat -c '%Y|%n' {{}} + 2>/dev/null"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        ).stdout
        for line in out.splitlines():
            stamp, _, path = line.strip().partition("|")
            if path.lower().endswith(AUDIO_EXTENSIONS) and stamp.isdigit():
                found[path] = int(stamp)
    return sorted(((t, p) for p, t in found.items()), key=lambda item: (item[0], item[1]))


def assign(files: list[tuple[int, str]], ids: tuple[str, ...] = VOICE_IDS) -> list[tuple[str, int, str]]:
    """Gán mã câu: tệp tên Qxx giữ mã đó, các tệp còn lại theo thứ tự giờ ghi."""
    named: dict[str, tuple[int, str]] = {}
    unnamed: list[tuple[int, str]] = []
    for stamp, path in files:
        match = ID_PATTERN.match(Path(path).stem)
        qid = match.group(1).upper() if match else None
        if qid in ids:
            named[qid] = (stamp, path)  # bản sau (mới hơn) ghi đè bản trước
        else:
            unnamed.append((stamp, path))
    free = [qid for qid in ids if qid not in named]
    pairs = {qid: named[qid] for qid in named}
    for qid, item in zip(free, unnamed):
        pairs[qid] = item
    return [(qid, *pairs[qid]) for qid in ids if qid in pairs]


MAX_GAP_S = 15 * 60


def largest_gap(files: list[tuple[int, str]]) -> int:
    stamps = [stamp for stamp, _ in files]
    return max((b - a for a, b in zip(stamps, stamps[1:])), default=0)


def pick(files: list[tuple[int, str]], since: datetime | None, count: int) -> list[tuple[int, str]]:
    if since is not None:
        cutoff = int(since.timestamp())
        return [item for item in files if item[0] >= cutoff]
    return files[-count:]


def run(args: argparse.Namespace) -> int:
    by_id = questions()
    if args.list:
        for index, qid in enumerate(VOICE_IDS, 1):
            print(f"{index:2}. {qid}  {by_id[qid]['text']}")
        return 0

    adb = adb_cmd(args.serial)
    if shutil.which("adb") is None:
        print("Không thấy adb trong PATH.", file=sys.stderr)
        return 2
    folders = [args.dir] if args.dir else list(RECORDER_DIRS)
    files = list_remote(adb, folders)
    if not files:
        print("Không thấy bản ghi nào trong: " + ", ".join(folders), file=sys.stderr)
        return 3
    since = datetime.strptime(args.since, "%Y-%m-%d %H:%M") if args.since else None
    chosen = pick(files, since, len(VOICE_IDS))
    gap = largest_gap(chosen)
    if since is None and gap > MAX_GAP_S:
        print(f"Giữa các bản ghi có quãng nghỉ {gap // 60} phút: có thể lẫn bản ghi cũ. "
              'Chạy lại với --since "YYYY-MM-DD HH:MM" (giờ bắt đầu ghi 30 câu).', file=sys.stderr)
        for stamp, path in chosen:
            print(f"  {datetime.fromtimestamp(stamp):%Y-%m-%d %H:%M:%S}  {Path(path).name}", file=sys.stderr)
        return 6
    pairs = assign(chosen)
    for qid, stamp, path in pairs:
        when = datetime.fromtimestamp(stamp).strftime("%H:%M:%S")
        print(f"{qid}  {when}  {Path(path).name:40}  {by_id[qid]['text']}")
    missing = [qid for qid in VOICE_IDS if qid not in {p[0] for p in pairs}]
    if missing:
        print(f"Thiếu {len(missing)} câu: {', '.join(missing)}")
    if len(chosen) > len(pairs):
        print(f"Bỏ qua {len(chosen) - len(pairs)} bản ghi thừa.")
    if args.dry_run or not pairs:
        return 0

    raw = Path(args.raw) / args.speaker
    voice = Path(args.out) / "voice"
    for folder in (raw, voice):
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
    rows = []
    for qid, _, path in pairs:
        local = raw / f"{qid}{Path(path).suffix.lower()}"
        subprocess.run(adb + ["pull", path, str(local)], check=True, capture_output=True)
        target = voice / f"{qid}.wav"
        if copy_wav(local, target) == "skipped":
            print("Cần ffmpeg để đổi định dạng âm thanh.", file=sys.stderr)
            return 4
        rows.append({"file": target.name, "text": by_id[qid]["text"],
                     "expected_route": by_id[qid].get("expected_route_b1", "")})
    with (voice / "transcripts.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("file", "text", "expected_route"), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Đã lưu {len(rows)} bản ghi gốc ở {raw} và bản WAV ở {voice}.")
    if args.no_push:
        return 0

    problem = check_remote(args.flavor, args.serial)
    if problem:
        print(problem, file=sys.stderr)
        return 5
    remote = f"{device_dir(args.flavor)}/voice"
    subprocess.run(adb + ["shell", f"rm -f '{remote}'/*.wav '{remote}/transcripts.csv'"], check=False)
    for item in sorted(voice.iterdir()):
        subprocess.run(adb + ["push", str(item), f"{remote}/{item.name}"], check=True, capture_output=True)
    print(f"Đã đẩy {len(rows)} câu vào {remote}. Trên điện thoại: AI Lab > Đo trên máy > Quét lại > Giọng nói.")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--list", action="store_true", help="in 30 câu cần đọc rồi thoát")
    parser.add_argument("--dry-run", action="store_true", help="chỉ in cách gán, không kéo tệp")
    parser.add_argument("--since", help='chỉ lấy bản ghi từ giờ này, dạng "YYYY-MM-DD HH:MM"')
    parser.add_argument("--dir", help="thư mục ghi âm trên điện thoại (mặc định tự dò)")
    parser.add_argument("--speaker", default="tv4", help="tên thư mục lưu bản gốc")
    parser.add_argument("--raw", default=str(ROOT / "build" / "device_bench" / "voice_raw"))
    parser.add_argument("--out", default=str(ROOT / "build" / "device_bench" / "bench"))
    parser.add_argument("--no-push", action="store_true", help="không đẩy lên điện thoại")
    parser.add_argument("--flavor", default="", help="dev / staging / production (mặc định: không flavor)")
    parser.add_argument("--serial")
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(run(parse_args(sys.argv[1:])))

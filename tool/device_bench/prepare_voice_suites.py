"""Prepare the existing voice benchmark sets for AI Lab > Đo trên máy.

Run with build/device_bench/.venv/bin/python for the G-Group Parquet set.
Each suite gets its own bench/voice directory and transcripts.csv so results
can be measured and reported separately.
"""

import argparse
import csv
import random
import shutil
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "build/device_bench/datasets"
SUITES = ROOT / "build/device_bench/suites"


def write_suite(name, clips):
    voice = SUITES / name / "voice"
    voice.mkdir(parents=True, exist_ok=True)
    rows = []
    for filename, text, audio in clips:
        target = voice / filename
        if not target.exists():
            if isinstance(audio, Path):
                shutil.copyfile(audio, target)
            else:
                subprocess.run(
                    ["ffmpeg", "-y", "-loglevel", "error", "-i", "pipe:0",
                     "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(target)],
                    input=audio, check=True,
                )
        rows.append((filename, text, ""))
    with (voice / "transcripts.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(("file", "text", "expected_route"))
        writer.writerows(rows)
    print(f"{name}: {len(rows)} clips -> {voice}")


def finvoice_test():
    # Same held-out generator and seed as kaggle_voice_asr/train_and_optimize_voice.py.
    rng = random.Random(42 + 999)
    names = ["Khang", "Thảo", "Phúc", "Vy", "Dũng", "Ngọc"]
    groups = ["Chuyến đi Phú Quốc", "Team building", "Cà phê cuối tuần"]
    amounts = ["hai mươi tám nghìn", "bốn mươi nghìn", "bảy mươi lăm nghìn", "một trăm tám mươi nghìn", "ba trăm hai mươi nghìn",
               "sáu trăm nghìn", "một triệu rưỡi", "bốn triệu", "năm triệu năm", "mười hai triệu"]
    foods = ["trà sữa", "phở bò", "bánh mì", "grab về nhà", "tiền điện",
             "tiền nước", "mua sách"]
    clips = []
    for i in range(120):
        person, group, amount, food = (rng.choice(names), rng.choice(groups),
                                       rng.choice(amounts), rng.choice(foods))
        rng.randint(1, 28)
        rng.randint(1, 12)
        text = (
            f"Mới trả {amount} cho món {food} sáng nay",
            f"Lưu giúp khoản thu lương {amount}",
            f"Mượn của {person} số tiền {amount}",
            f"{person} đang nợ tôi {amount}",
            f"Nộp quỹ nhóm {group} {amount}",
            f"Rút quỹ nhóm {group} thanh toán {amount}",
            f"Sửa khoản vừa ghi thành {amount}",
            f"Tổng kết chi tiêu {food} trong tuần qua",
        )[i % 8]
        name = f"fv_test_{i:04d}.wav"
        clips.append((name, text, ROOT / "artifacts/voice_asr_logs/finvoice_audio" / name))
    assert len(clips) == 120 and all(audio.is_file() for _, _, audio in clips)
    write_suite("finvoice_test", clips)


def g_group_finance():
    import pyarrow.parquet as pq

    table = pq.read_table(DATA / "g_group_finance/test.parquet")
    clips = [
        (f"finance_{row['id']}.wav", row["text"], row["audio"]["bytes"])
        for row in table.to_pylist()
    ]
    assert len(clips) == 529 and all(text and audio for _, text, audio in clips)
    write_suite("g_group_finance", clips)


def vivos_test():
    archive = DATA / "vivos/vivos.tar.gz"
    audio = {}
    prompts = None
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            if not member.isfile() or "/test/" not in f"/{member.name.lower()}":
                continue
            if member.name.endswith("/test/prompts.txt"):
                prompts = tar.extractfile(member).read().decode("utf-8")
            elif member.name.lower().endswith(".wav"):
                audio[Path(member.name).name] = tar.extractfile(member).read()
    if prompts is None:
        raise RuntimeError("VIVOS test/prompts.txt not found")
    clips = []
    for line in prompts.splitlines():
        utterance, text = line.split(maxsplit=1)
        data = audio.get(f"{utterance}.wav")
        if data is None:
            raise RuntimeError(f"Missing VIVOS audio: {utterance}")
        clips.append((f"vivos_{utterance}.wav", text, data))
    assert len(clips) == 760
    write_suite("vivos_test", clips)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("finvoice_test", "g_group_finance", "vivos_test"))
    suite = parser.parse_args().suite
    {"finvoice_test": finvoice_test, "g_group_finance": g_group_finance,
     "vivos_test": vivos_test}[suite]()

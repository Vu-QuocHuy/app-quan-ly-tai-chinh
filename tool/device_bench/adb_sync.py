"""Đẩy dữ liệu đo lên điện thoại và kéo kết quả về bằng adb.

  python tool/device_bench/adb_sync.py push [--src build/device_bench/bench] [--flavor dev]
  python tool/device_bench/adb_sync.py pull [--dest build/device_bench/results] [--flavor dev]

Thư mục trên máy: /sdcard/Android/data/<package>/files/bench, với package
vn.hoadoninsight.hoadon_insight (+ .dev / .staging theo flavor). Mở app một lần
và mở AI Lab > "Đo trên máy" trước khi push: app tự tạo thư mục bench/ocr,
voice, models, results. Thư mục do adb tạo thì app không đọc được (Android 11+).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE_PACKAGE = "vn.hoadoninsight.hoadon_insight"


def package_name(flavor: str) -> str:
    return BASE_PACKAGE if flavor in ("", "production") else f"{BASE_PACKAGE}.{flavor}"


def device_dir(flavor: str) -> str:
    return f"/sdcard/Android/data/{package_name(flavor)}/files/bench"


def commands(action: str, flavor: str, local: Path, serial: str | None) -> list[list[str]]:
    adb = ["adb"] + (["-s", serial] if serial else [])
    remote = device_dir(flavor)
    if action == "push":
        # The app creates bench/{ocr,voice,models,results} itself (AI Lab >
        # "Đo trên máy"). Folders made by the adb shell user are unreadable for
        # the app on Android 11+, so only files are pushed, into those folders.
        steps = []
        for child in sorted(local.iterdir()):
            if child.name == "results":
                continue
            if child.is_dir():
                for item in sorted(child.iterdir()):
                    if item.is_file():
                        steps.append(adb + ["push", str(item), f"{remote}/{child.name}/{item.name}"])
            else:
                steps.append(adb + ["push", str(child), f"{remote}/{child.name}"])
        return steps
    return [adb + ["pull", f"{remote}/results", str(local)]]


APP_FOLDERS = ("ocr", "voice", "models", "results")


def check_remote(flavor: str, serial: str | None) -> str | None:
    """None when the app-made folders exist; otherwise what the user must do."""
    adb = ["adb"] + (["-s", serial] if serial else [])
    remote = device_dir(flavor)
    paths = [remote] + [f"{remote}/{name}" for name in APP_FOLDERS]
    listing = subprocess.run(adb + ["shell", "ls", "-lnd", *paths],
                             capture_output=True, text=True).stdout
    owners = {}
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0].startswith("d"):
            owners[parts[-1]] = parts[2]
    missing = [p for p in paths if p not in owners]
    if missing:
        return ("Chưa có thư mục của app trên máy. Mở app > AI Lab > mục \"Đo trên máy\" "
                "(hoặc bấm Quét lại) rồi chạy lại lệnh này.")
    if any(uid == "2000" for uid in owners.values()):
        return ("Thư mục bench do adb tạo nên app không đọc được. Chạy:\n"
                f"  adb shell rm -rf {remote}\n"
                "rồi mở app > AI Lab > Quét lại, sau đó chạy lại lệnh này.")
    return None


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=("push", "pull"))
    parser.add_argument("--flavor", default="", help="dev / staging / production (mặc định: không flavor)")
    parser.add_argument("--src", default=str(ROOT / "build" / "device_bench" / "bench"))
    parser.add_argument("--dest", default=str(ROOT / "build" / "device_bench"))
    parser.add_argument("--serial", help="adb -s <serial> khi cắm nhiều máy")
    args = parser.parse_args(argv)

    if shutil.which("adb") is None:
        print("Không thấy adb trong PATH (Android SDK platform-tools).", file=sys.stderr)
        return 2
    local = Path(args.src if args.action == "push" else args.dest)
    if args.action == "push" and not local.is_dir():
        print(f"Không có {local}: chạy prepare_dataset.py trước.", file=sys.stderr)
        return 2
    local.mkdir(parents=True, exist_ok=True)
    if args.action == "push":
        problem = check_remote(args.flavor, args.serial)
        if problem:
            print(problem, file=sys.stderr)
            return 3
    for step in commands(args.action, args.flavor, local, args.serial):
        print("$", " ".join(step))
        subprocess.run(step, check=True)
    if args.action == "pull":
        print(f"\nKết quả ở {local / 'results'}. Tổng hợp:")
        print(f"  python tool/device_bench/summarize_device_bench.py {local / 'results'}/<phiên>.zip")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

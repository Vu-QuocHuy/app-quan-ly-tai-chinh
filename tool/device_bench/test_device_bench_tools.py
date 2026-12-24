"""Test các script đo trên máy: python -m unittest discover tool/device_bench"""

import csv
import io
import json
import sys
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import adb_sync  # noqa: E402
import prepare_dataset as prep  # noqa: E402
import pull_voice  # noqa: E402
import summarize_device_bench as sdb  # noqa: E402

ROOT = HERE.parents[1]


def _csv_text(columns, rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c, "") for c in columns})
    return buffer.getvalue()


def _dart_columns(name: str) -> list[str]:
    """Danh sách cột trong device_bench_runner.dart (hợp đồng CSV hai phía)."""
    source = (ROOT / "lib/features/ai_lab/bench/device_bench_runner.dart").read_text(encoding="utf-8")
    start = source.index(f"const {name} = [")
    block = source[start:source.index("];", start)]
    return [line.strip().strip("',") for line in block.splitlines()[1:] if line.strip().startswith("'")]


OCR_COLUMNS = _dart_columns("ocrBenchColumns")
VOICE_COLUMNS = _dart_columns("voiceBenchColumns")
THERMAL_COLUMNS = _dart_columns("thermalBenchColumns")


class ContractTest(unittest.TestCase):
    def test_columns_read_by_summarizer_exist_in_dart(self):
        for column in ("config", "threads", "recognizer", "file", "cold_start", "wall_ms",
                       "total_ms", "det_ms", "rec_ms", "kie_ms", "total_minor",
                       "total_confidence", "date", "seller", "peak_rss_kb",
                       "battery_temp_c", "error"):
            self.assertIn(column, OCR_COLUMNS)
        for column in ("threads", "audio_ms", "total_ms", "hypothesis", "reference",
                       "route_hypothesis", "route_reference", "expected_route", "error"):
            self.assertIn(column, VOICE_COLUMNS)
        for column in ("pass", "elapsed_s", "wall_ms", "battery_temp_c", "thermal_status", "error"):
            self.assertIn(column, THERMAL_COLUMNS)


class MathTest(unittest.TestCase):
    def test_wilson_matches_known_value(self):
        low, high = sdb.wilson(27, 30)
        self.assertAlmostEqual(low, 0.7438, places=3)
        self.assertAlmostEqual(high, 0.9654, places=3)
        self.assertEqual(sdb.wilson(0, 0), None)

    def test_extract_amounts(self):
        cases = {
            "hôm nay ăn trưa hết ba mươi lăm nghìn": [35000],
            "mua cà phê 35k": [35000],
            "tiền nhà hai triệu rưỡi": [2_500_000],
            "đổ xăng một trăm hai mươi nghìn và gửi xe năm nghìn": [120_000, 5000],
            "chi 1.500.000 đồng": [1_500_000],
            "tháng này tôi chi bao nhiêu": [],
            "mười lăm nghìn": [15000],
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(sdb.extract_amounts(text), expected)

    def test_seller_match_is_lenient(self):
        self.assertTrue(sdb.seller_match("Bách Hóa Xanh", "BÁCH HÓA XANH - CN 123"))
        self.assertFalse(sdb.seller_match("", "Coopmart"))
        self.assertFalse(sdb.seller_match("Circle K", "Coopmart"))


def _ocr_rows():
    base = {"threads": "4", "recognizer": "int8", "config": "int8, 4 luồng", "total_confidence": "high",
            "peak_rss_kb": "307200", "battery_temp_c": "30.0", "date": "2020-08-20", "seller": "Bách Hóa Xanh"}
    return [
        {**base, "file": "a.jpg", "cold_start": "true", "wall_ms": "2000", "total_ms": "1900", "total_minor": "50000"},
        {**base, "file": "b.jpg", "cold_start": "false", "wall_ms": "400", "total_ms": "380",
         "det_ms": "100", "rec_ms": "200", "kie_ms": "80", "total_minor": "99000"},
        {**base, "file": "c.jpg", "cold_start": "false", "error": "boom"},
    ]


class OcrSummaryTest(unittest.TestCase):
    def test_latency_skips_cold_start_and_errors_accuracy_counts_all_answers(self):
        labels = {
            "a.jpg": {"total": "50000", "date": "2020-08-20", "seller": "BÁCH HÓA XANH"},
            "b.jpg": {"total": "100000", "date": "2020-08-21", "seller": ""},
        }
        [row] = sdb.summarize_ocr(_ocr_rows(), labels)
        self.assertEqual(row["runs"], 3)
        self.assertEqual(row["errors"], 1)
        self.assertEqual(row["wall_p50"], 400)
        self.assertEqual(row["det_p50"], 100)
        self.assertEqual(row["peak_rss_mb"], 300)
        self.assertEqual((row["total_acc"]["k"], row["total_acc"]["n"]), (1, 2))
        self.assertEqual((row["date_acc"]["k"], row["date_acc"]["n"]), (1, 2))
        self.assertEqual((row["seller_acc"]["k"], row["seller_acc"]["n"]), (1, 1))


class ThermalSummaryTest(unittest.TestCase):
    def test_drift_between_first_and_last_three(self):
        rows = [{"pass": str(i), "elapsed_s": str(i * 2), "wall_ms": str(ms), "battery_temp_c": str(t),
                 "thermal_status": "0" if i < 5 else "2"}
                for i, (ms, t) in enumerate([(400, 30), (410, 31), (400, 31), (450, 33), (480, 34), (500, 36)], 1)]
        result = sdb.summarize_thermal(rows)
        self.assertEqual(result["first3_ms"], 400)
        self.assertEqual(result["last3_ms"], 480)
        self.assertAlmostEqual(result["drift_pct"], 20.0)
        self.assertEqual((result["temp_start_c"], result["temp_end_c"]), (30, 36))
        self.assertEqual(result["max_thermal_status"], 2)


class VoiceSummaryTest(unittest.TestCase):
    def test_models_are_not_mixed_and_mean_ram(self):
        base = {"threads": "4", "cold_start": "false", "audio_ms": "1000", "total_ms": "100", "wall_ms": "100"}
        rows = [
            {**base, "model": "fp32", "rss_kb": "1024", "peak_rss_kb": "4096"},
            {**base, "model": "fp32", "rss_kb": "3072", "peak_rss_kb": "4096"},
            {**base, "model": "int8+v5c", "rss_kb": "1024", "peak_rss_kb": "2048"},
        ]
        before, after = sdb.summarize_voice(rows)
        self.assertEqual((before["model"], before["mean_rss_mb"], before["peak_rss_mb"]), ("fp32", 2, 4))
        self.assertEqual((after["model"], after["mean_rss_mb"], after["peak_rss_mb"]), ("int8+v5c", 1, 2))

    def test_wer_rtf_amount_and_route(self):
        rows = [
            {"threads": "4", "cold_start": "false", "audio_ms": "2000", "total_ms": "400", "wall_ms": "450",
             "reference": "Hôm nay ăn trưa hết 35k", "hypothesis": "hôm nay ăn trưa hết ba mươi lăm nghìn",
             "route_reference": "command", "route_hypothesis": "command", "expected_route": "command"},
            {"threads": "4", "cold_start": "false", "audio_ms": "3000", "total_ms": "600", "wall_ms": "650",
             "reference": "tháng này tôi chi bao nhiêu", "hypothesis": "tháng này tôi chi bao nhiêu",
             "route_reference": "local", "route_hypothesis": "local", "expected_route": "local"},
        ]
        [row] = sdb.summarize_voice(rows)
        self.assertAlmostEqual(row["rtf"], 0.2)
        self.assertEqual(row["wall_p50"], 550)
        self.assertIsNone(row["mean_rss_mb"])
        self.assertEqual(row["amount_match"]["k"], 1)
        self.assertEqual(row["route_expected"]["k"], 2)
        # Câu gốc được đọc số thành chữ trước khi chấm: "35k" = "ba mươi lăm nghìn".
        self.assertAlmostEqual(row["wer_pct"], 0.0)
        # So nguyên văn: 1 thay + 3 chèn trên 12 từ gốc.
        self.assertAlmostEqual(row["wer_raw_pct"], 100 * 4 / 12)


class BundleTest(unittest.TestCase):
    def test_zip_session_to_markdown(self):
        chat_csv = (ROOT / "tool/benchmark/fixtures").glob("*.csv")
        chat_text = next(iter(sorted(chat_csv))).read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "finmi_bench_x.zip"
            with zipfile.ZipFile(path, "w") as archive:
                prefix = "finmi_bench_x/"
                archive.writestr(prefix + "manifest.json", json.dumps({
                    "session": "finmi_bench_x", "buildMode": "profile",
                    "device": {"manufacturer": "Acme", "model": "X1", "totalRamMb": 6144, "cpuCores": 8},
                }))
                archive.writestr(prefix + "ocr.csv", _csv_text(OCR_COLUMNS, _ocr_rows()))
                archive.writestr(prefix + "labels.csv", "file,total,date,seller\nb.jpg,99000,,\n")
                archive.writestr(prefix + "chat_40.csv", chat_text)
            summary = sdb.summarize_bundle(sdb.load_bundle(path))
        md = sdb.to_markdown(summary)
        self.assertIn("### Thiết bị: Acme X1", md)
        self.assertIn("RAM 6,0 GB", md)
        self.assertIn("| int8, 4 luồng | 3 | 1 | 400 |", md)
        self.assertIn("1/1 (100,0%;", md)
        self.assertIn("#### Chat (chat_40.csv)", md)


def _write_wav(path: Path, rate=16000, channels=1):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\0\0" * channels * 160)


class EmulatorTest(unittest.TestCase):
    def test_emulator_is_flagged(self):
        self.assertTrue(sdb.is_emulator({"device": {"isEmulator": True}}))
        self.assertTrue(sdb.is_emulator({"device": {"model": "sdk_gphone64_x86_64"}}))
        self.assertFalse(sdb.is_emulator({"device": {"model": "Redmi Note 11", "hardware": "qcom"}}))
        md = sdb.to_markdown({"manifest": {"device": {"model": "sdk_gphone64_x86_64", "isEmulator": True}},
                              "ocr": [], "thermal": None, "voice": [], "chat": {}})
        self.assertIn("Máy ảo Android", md)


class SpokenFormTest(unittest.TestCase):
    def test_numbers_read_as_words(self):
        self.assertEqual(sdb.spoken_form("hết 35k"), "hết ba mươi lăm nghìn")
        self.assertEqual(sdb.spoken_form("650k"), "sáu trăm năm mươi nghìn")
        self.assertEqual(sdb.spoken_form("320.000đ"), "ba trăm hai mươi nghìn đồng")
        self.assertEqual(sdb.spoken_form("1 triệu"), "một triệu")
        self.assertEqual(sdb.number_words(105), "một trăm linh năm")
        self.assertEqual(sdb.number_words(21), "hai mươi mốt")
        self.assertEqual(sdb.number_words(2026), "hai nghìn không trăm hai mươi sáu")

    def test_dates_are_not_money(self):
        text = "Tạo lịch thu lương 10 triệu bắt đầu ngày 05/11/2026"
        self.assertEqual(sdb.money_amounts(text, reference=True), [10_000_000])
        self.assertIn("năm tháng mười một", sdb.spoken_form(text))

    def test_spoken_amount_matches_written(self):
        self.assertEqual(sdb.money_amounts("Ghi chi 120k tiền xăng", reference=True),
                         sdb.money_amounts("ghi chi một trăm hai mươi nghìn tiền xăng", reference=False))


class PullVoiceTest(unittest.TestCase):
    def test_every_voice_id_is_in_the_question_set(self):
        known = pull_voice.questions()
        self.assertEqual(len(pull_voice.VOICE_IDS), 30)
        self.assertTrue(all(qid in known for qid in pull_voice.VOICE_IDS))

    def test_assign_keeps_named_files_and_fills_in_recording_order(self):
        files = [(10, "/r/rec 1.m4a"), (11, "/r/Q03.m4a"), (12, "/r/rec 2.m4a"), (13, "/r/rec 3.m4a")]
        pairs = pull_voice.assign(files, ("Q01", "Q02", "Q03"))
        self.assertEqual([(q, p) for q, _, p in pairs],
                         [("Q01", "/r/rec 1.m4a"), ("Q02", "/r/rec 2.m4a"), ("Q03", "/r/Q03.m4a")])

    def test_rerecorded_named_file_wins(self):
        pairs = pull_voice.assign([(1, "/r/q01.m4a"), (2, "/r/Q01.m4a")], ("Q01",))
        self.assertEqual(pairs[0][2], "/r/Q01.m4a")

    def test_largest_gap_flags_old_recordings(self):
        self.assertEqual(pull_voice.largest_gap([(100, "a"), (107, "b"), (2000, "c")]), 1893)
        self.assertEqual(pull_voice.largest_gap([(100, "a")]), 0)

    def test_pick_newest_or_since(self):
        from datetime import datetime
        base = 1_800_000_000
        files = [(base + t, f"/r/{t}.m4a") for t in range(40)]
        self.assertEqual(len(pull_voice.pick(files, None, 30)), 30)
        self.assertEqual(pull_voice.pick(files, None, 30)[0][0], base + 10)
        since = datetime.fromtimestamp(base + 35)
        self.assertEqual([t - base for t, _ in pull_voice.pick(files, since, 30)], [35, 36, 37, 38, 39])


class PrepareTest(unittest.TestCase):
    def test_voice_named_by_question_id_gets_text_and_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            voice = Path(tmp)
            (voice / "Q01.m4a").write_bytes(b"x")
            (voice / "ghi_chu.txt").write_text("x")
            (voice / "q77.wav").write_bytes(b"x")
            rows = prep.transcripts_from_questions(voice)
            self.assertEqual([r["file"] for r in rows], ["Q01.m4a", "q77.wav"])
            self.assertTrue(all(r["text"] and r["expected_route"] for r in rows))
            self.assertEqual(prep.find_audio(voice, "Q01.wav"), voice / "Q01.m4a")
            self.assertIsNone(prep.find_audio(voice, "Q02.wav"))

    def test_parse_total_and_date(self):
        self.assertEqual(prep.parse_total("Tổng tiền: 133.000đ"), 133000)
        self.assertEqual(prep.parse_total("50,000.00"), 50000)
        self.assertEqual(prep.parse_total("TỔNG 1 234 000"), 1234000)
        self.assertEqual(prep.parse_total("23.600 23.600"), 23600)
        self.assertEqual(prep.parse_total("Tổng 85000"), 85000)
        self.assertIsNone(prep.parse_total("không có"))
        self.assertEqual(prep.parse_date("Thời gian: 18:55:02 - 09/08/2020"), "2020-08-09")
        self.assertEqual(prep.parse_date("Ngày: 16/08/2020-14:51"), "2020-08-16")
        self.assertEqual(prep.parse_date("Ngày: 20/08/2020 10:20"), "2020-08-20")
        self.assertEqual(prep.parse_date("05-09-20"), "2020-09-05")
        self.assertEqual(prep.parse_date("99/99/2020"), "")

    def test_build_from_mcocr_and_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            images = tmp / "img" / "sub"
            images.mkdir(parents=True)
            for name in ("x1.jpg", "x2.jpg", "x3.jpg"):
                (images / name).write_bytes(b"jpg")
            (tmp / "ids.csv").write_text("image_id\nx2.jpg\nx1.jpg\nmissing.jpg\n", encoding="utf-8")
            (tmp / "mcocr.csv").write_text(_csv_text(
                ["img_id", "anno_texts", "anno_labels"],
                [{"img_id": "x1.jpg", "anno_texts": "Coopmart|||Ngày 01/02/2021|||Tổng: 45.000",
                  "anno_labels": "SELLER|||TIMESTAMP|||TOTAL_COST"}],
            ), encoding="utf-8")
            voice = tmp / "voice"
            voice.mkdir()
            _write_wav(voice / "ok.wav")
            _write_wav(voice / "bad.wav", rate=44100)
            (tmp / "tr.csv").write_text(
                "file,text,expected_route\nok.wav,tháng này tôi chi bao nhiêu,local\nbad.wav,xin chào,\n",
                encoding="utf-8")
            out = tmp / "bench"
            args = prep.parse_args([
                "--out", str(out), "--images", str(tmp / "img"), "--ids-from", str(tmp / "ids.csv"),
                "--mcocr-csv", str(tmp / "mcocr.csv"), "--voice-dir", str(voice),
                "--transcripts", str(tmp / "tr.csv"),
            ])
            original = prep.shutil.which
            prep.shutil.which = lambda name: None  # không có ffmpeg: tệp sai định dạng bị bỏ qua
            try:
                report = prep.build(args)
            finally:
                prep.shutil.which = original
            self.assertEqual(report["ocr"], {"images": 2, "labelled": 1, "missing": ["missing.jpg"]})
            self.assertEqual(sorted(p.name for p in (out / "ocr").glob("*.jpg")), ["x1.jpg", "x2.jpg"])
            self.assertEqual((out / "ocr" / "labels.csv").read_text(encoding="utf-8"),
                             "file,total,date,seller\nx1.jpg,45000,2021-02-01,Coopmart\n")
            self.assertEqual(report["voice"], {"clips": 1, "copied": 1, "skipped": 1})
            self.assertIn("ok.wav,tháng này tôi chi bao nhiêu,local",
                          (out / "voice" / "transcripts.csv").read_text(encoding="utf-8"))


class ThermalTest(unittest.TestCase):
    def test_repeated_runs_add_up_elapsed_time(self):
        rows = []
        for run in range(3):
            for p in (1, 2):
                rows.append({"pass": str(p), "elapsed_s": str(10.0 * p), "wall_ms": "3000",
                             "battery_temp_c": "33", "thermal_status": "0", "error": ""})
        t = sdb.summarize_thermal(rows)
        self.assertEqual(t["runs"], 3)
        self.assertEqual(t["elapsed_s"], 60.0)


class AdbCheckTest(unittest.TestCase):
    def _run(self, listing):
        original = adb_sync.subprocess.run
        adb_sync.subprocess.run = lambda *a, **k: type("R", (), {"stdout": listing})()
        try:
            return adb_sync.check_remote("", None)
        finally:
            adb_sync.subprocess.run = original

    def _line(self, uid, path):
        return f"drwxrws--- 2 {uid} 1078 4096 2026-12-16 12:17 {path}"

    def test_app_owned_folders_pass(self):
        remote = adb_sync.device_dir("")
        paths = [remote] + [f"{remote}/{n}" for n in adb_sync.APP_FOLDERS]
        self.assertIsNone(self._run("\n".join(self._line(10194, p) for p in paths)))

    def test_missing_or_shell_owned_folders_are_reported(self):
        remote = adb_sync.device_dir("")
        self.assertIn("Mở app", self._run(""))
        paths = [remote] + [f"{remote}/{n}" for n in adb_sync.APP_FOLDERS]
        listing = "\n".join(self._line(2000 if p.endswith("ocr") else 10194, p) for p in paths)
        self.assertIn("rm -rf", self._run(listing))


class AdbTest(unittest.TestCase):
    def test_package_paths_follow_flavor(self):
        self.assertEqual(adb_sync.device_dir(""),
                         "/sdcard/Android/data/vn.hoadoninsight.hoadon_insight/files/bench")
        self.assertIn("hoadon_insight.dev/files", adb_sync.device_dir("dev"))
        self.assertIn("hoadon_insight/files", adb_sync.device_dir("production"))

    def test_push_skips_results_and_pull_targets_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("ocr", "voice", "results"):
                (Path(tmp) / name).mkdir()
            (Path(tmp) / "ocr" / "a.jpg").write_bytes(b"x")
            (Path(tmp) / "results" / "old.zip").write_bytes(b"x")
            steps = adb_sync.commands("push", "dev", Path(tmp), "SER1")
            remote = adb_sync.device_dir("dev")
            # Files only, never `mkdir`: shell-made folders lock the app out.
            self.assertEqual(steps, [["adb", "-s", "SER1", "push", str(Path(tmp) / "ocr" / "a.jpg"),
                                      f"{remote}/ocr/a.jpg"]])
            [pull] = adb_sync.commands("pull", "", Path(tmp), None)
            self.assertTrue(pull[2].endswith("/files/bench/results"))


if __name__ == "__main__":
    unittest.main()

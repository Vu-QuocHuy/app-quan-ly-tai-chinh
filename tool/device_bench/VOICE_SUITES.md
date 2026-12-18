# Đo voice trên điện thoại với bốn bộ dữ liệu

Mỗi bộ được chạy thành **một phiên riêng** trong AI Lab. Không gộp WER hoặc độ trễ của các bộ khác miền dữ liệu. App đo hai cấu hình encoder 4 và 2 luồng trên cùng tệp; các cột `voice.csv` gồm lời nhận dạng, lời chuẩn, thời gian xử lý, RTF, RSS và peak RSS. `summarize_device_bench.py` tính WER/CER, p50/p95, RTF và RAM từ phiên đo.

**APK nhánh `feat/voice-ocr-fp32-device-bench`:** bộ đo giọng nói chạy Zipformer FP32 (4 rồi 2 luồng); `voice.csv` ghi tên model. OCR tự chép VieSVTR FP32 vào `bench/models` khi quét dữ liệu, nên nút OCR đo được cả recognizer INT8 trong app và FP32 đóng gói. App thường vẫn dùng INT8. Đối chiếu voice INT8 bằng APK từ nhánh cũ trên cùng điện thoại, cùng WAV và cùng quy trình. Chưa có bộ FP16 Zipformer được kiểm tra trên CPU Android.

## Dữ liệu đã chuẩn bị

| Bộ | Nguồn | Đầu vào của app |
|---|---|---|
| Finmi-FinVoice test, 120 câu TTS | `artifacts/voice_asr_logs/finvoice_audio/fv_test_*.wav`; nhãn dựng bằng cùng seed và mẫu câu trong `tool/kaggle_voice_asr/train_and_optimize_voice.py` | `build/device_bench/suites/finvoice_test/voice/` |
| G-Group Finance Test, 529 đoạn giọng thật | [Kho dữ liệu](https://huggingface.co/datasets/g-group-ai-lab/vi-asr-finance-test), giấy phép CC BY-NC 4.0. Tệp Parquet SHA-256 `d45f8d32c981118d16c4f1b4b336d4a6ea08a6d4f8c0cb0a6f15757ef709244f` | `build/device_bench/suites/g_group_finance/voice/` |
| VIVOS official test, 760 đoạn giọng thật | [Zenodo](https://zenodo.org/records/7068130), giấy phép CC BY-NC-SA 4.0. Chỉ lấy split test từ archive | `build/device_bench/suites/vivos_test/voice/` |
| Redmi 30 câu tự ghi | Bản ghi trên điện thoại; zip phiên cũ chỉ có `voice.csv` và `transcripts.csv`, không chứa WAV | `build/device_bench/suites/redmi30/voice/` sau khi kéo bản ghi |

Ba bộ đầu đều có lời chuẩn trong `voice/transcripts.csv` và âm thanh WAV PCM16 mono 16 kHz. Tái tạo đầu vào:

```bash
python3 -m venv build/device_bench/.venv
build/device_bench/.venv/bin/pip install pyarrow
python3 tool/device_bench/prepare_voice_suites.py finvoice_test
build/device_bench/.venv/bin/python tool/device_bench/prepare_voice_suites.py g_group_finance
python3 tool/device_bench/prepare_voice_suites.py vivos_test
```

Tệp nguồn tải về nằm ở `build/device_bench/datasets/g_group_finance/test.parquet` và `build/device_bench/datasets/vivos/vivos.tar.gz`. Nếu dựng trên máy khác, tải tệp từ hai liên kết ở bảng trên trước khi chạy script; VIVOS là archive khoảng 1,5 GB.

## Chạy từng bộ trên điện thoại

1. Cắm điện thoại, bật USB debugging; kiểm tra `adb devices`. Cài APK profile build từ nhánh FP32 nếu máy chưa có app. Mở **AI Lab → Đo trên máy** để app tự tạo thư mục và chép model OCR FP32. APK này có cùng package với flavor `production`, nên không thêm `--flavor dev`.
2. Trước **mỗi bộ**, đóng gói và kéo kết quả phiên trước về PC, rồi chỉ xóa **bản sao đầu vào trong thư mục bench/voice của app**:

   ```bash
   adb shell 'rm -f /sdcard/Android/data/vn.hoadoninsight.hoadon_insight/files/bench/voice/*.wav /sdcard/Android/data/vn.hoadoninsight.hoadon_insight/files/bench/voice/transcripts.csv'
   ```

3. Đẩy **một** bộ lên máy, ví dụ G-Group:

   ```bash
   python3 tool/device_bench/adb_sync.py push --src build/device_bench/suites/g_group_finance
   ```

   Đổi `g_group_finance` thành `finvoice_test`, `vivos_test` hoặc `redmi30` cho các phiên còn lại. Trong app bấm **Quét lại**, đối chiếu số tệp 529/120/760/30, rồi bấm **Giọng nói**. APK nhánh FP32 sẽ chạy model FP32. Giữ màn hình sáng và không cắm sạc trong lúc đo.
4. Bấm **Đóng gói kết quả**, rồi kéo zip về:

   ```bash
   python3 tool/device_bench/adb_sync.py pull --dest build/device_bench
   python3 tool/device_bench/summarize_device_bench.py build/device_bench/results/<tên-phiên>.zip
   ```

   Đổi tên hoặc lưu zip theo tên bộ để không lẫn phiên. Bảng tổng hợp cần báo riêng từng bộ: WER/CER, p50/p95 thời gian xử lý (`total_ms`) và toàn lệnh (`wall_ms`), RTF, RSS/peak RSS; ghi rõ máy, bản APK, số câu hợp lệ và số câu lỗi. Ứng dụng chạy 4 luồng trước 2 luồng, nên ghi thứ tự này khi giải thích chênh lệch nhiệt.

## Bộ Redmi 30 câu

Điện thoại phải còn 30 bản ghi gốc. `pull_voice.py` sẽ lấy 30 bản ghi mới nhất và gán lời chuẩn theo mã câu; chạy `--dry-run` để kiểm tra cách gán trước:

```bash
python3 tool/device_bench/pull_voice.py --dry-run
python3 tool/device_bench/pull_voice.py --no-push --out build/device_bench/suites/redmi30
```

Nếu máy có thêm bản ghi mới, dùng `--since "YYYY-MM-DD HH:MM"` theo giờ bắt đầu buổi ghi âm cũ hoặc chuyển đúng 30 tệp vào một thư mục riêng trên máy rồi dùng `--dir`. Không dùng zip kết quả cũ thay cho âm thanh gốc.

Phiên Redmi đã đo trước đây ở `docs/ai-optimization/data/device_redmi_note11/finmi_bench_2201117TG_20261217_154040.zip`; có thể tổng hợp lại ngay bằng `summarize_device_bench.py`, nhưng zip không chứa WAV để chạy lại cùng âm thanh trên một bản APK khác.

## Phạm vi kết luận

WER/CER chỉ đánh giá lời nhận dạng so với lời chuẩn; tỷ lệ hiểu đúng lệnh và số tiền là phép đo khác. G-Group nói về thị trường tài chính, VIVOS là tiếng Việt tổng quát, Finmi-FinVoice là TTS lệnh chi tiêu. RAM trong CSV là RSS của tiến trình app được lấy sau mỗi câu, không phải RAM riêng của mô hình. So sánh trước/sau chỉ hợp lệ khi dùng cùng tệp, cùng thiết bị, cùng quy trình và báo rõ bản APK cho mỗi cấu hình.

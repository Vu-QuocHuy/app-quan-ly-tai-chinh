# Đo trên điện thoại thật (OCR, giọng nói, nhiệt, chat B0/B1)

App tự đo ngay trên máy và ghi mọi kết quả của một lần ngồi đo vào **một file zip**.
Đo xong chỉ cần gửi file zip đó; trên PC chạy `summarize_device_bench.py` là có bảng số liệu cho báo cáo.

## 1. Build APK có AI Lab

```powershell
flutter build apk --profile --flavor production --dart-define=AI_LAB=true --dart-define=APP_ENV=dev --dart-define-from-file=config/supabase.local.json
```

- Dùng `--profile` để số đo gần với bản phát hành. Bản `--release` tắt AI Lab, nên không đo được.
- Trên nhánh `feat/voice-ocr-fp32-device-bench`, APK profile dùng Zipformer FP32 riêng trong bộ đo giọng nói; nhận dạng giọng nói thường trong app vẫn dùng INT8. Khi quét dữ liệu, app tự chép VieSVTR FP32 vào `bench/models` để bài OCR chạy thêm cấu hình FP32. `voice.csv` ghi tên model; so sánh voice với INT8 bằng APK nhánh cũ trên cùng thiết bị và bộ WAV.
- Muốn chạy song song với bản đang cài thì dùng `--flavor dev`. Package khi đó là `vn.hoadoninsight.hoadon_insight.dev`.
- Lỗi "Java 25 incompatible with Gradle 8.14" là do Flutter đang dùng JDK của Android Studio. Sửa một lần cho máy bằng `flutter config --jdk-dir="C:\Program Files\Java\jdk-17"`, hoặc không đổi cấu hình máy mà build thẳng bằng Gradle (chạy trong `android/` sau một lần `flutter build` để có `gradlew`):

```powershell
$env:JAVA_HOME = "C:\Program Files\Java\jdk-17"; .\gradlew.bat app:assembleProductionProfile -Ptarget=lib/main.dart "-Pdart-defines=QUlfTEFCPXRydWU=,QVBQX0VOVj1kZXY="
```

  Hai chuỗi base64 là `AI_LAB=true` và `APP_ENV=dev`. Bản này không có cấu hình Supabase nên không đăng nhập được: đo được OCR, giọng nói, nhiệt; chưa đo được chat.

Phần OCR, giọng nói và nhiệt chạy hoàn toàn trên máy, không cần server. Riêng phần chat thì server `ai-api` của môi trường dev phải bật:

- `AI_EXPOSE_USAGE_META=true` để CSV có cột token (`input_tokens`, `cached_tokens`, `truncated_calls`...);
- `AI_ALLOW_DEBUG_HEADERS=true` để chế độ "B0 rồi B1" đổi được cờ phía server.

## 2. Chuẩn bị dữ liệu trên PC

```powershell
python tool/device_bench/prepare_dataset.py --clean --images D:\mcocr\images --mcocr-csv D:\mcocr\mcocr_train_df.csv --voice-dir D:\finvoice\test --transcripts D:\finvoice\test.csv --model D:\models\viesvtr_fp32.onnx
```

- Ảnh: mặc định lấy đúng 30 ảnh của bảng B0/B1 (`docs/ai-optimization/data/ocr_latency_b0_b1.csv`). Dùng `--all` để lấy cả thư mục, thêm `--limit N` để giới hạn số ảnh.
- Nhãn để chấm điểm: chọn `--mcocr-csv` (bảng MC-OCR), `--labels` (CSV có cột `file,total,date,seller`) hoặc `--split` (`split.jsonl` của nhóm).
- Âm thanh: ghi bằng app ghi âm của điện thoại cũng được (`.m4a`, `.mp3`, `.aac`, `.ogg`, `.amr`...). Script đổi sang WAV PCM16 mono 16 kHz bằng `ffmpeg`; máy không có `ffmpeg` thì chỉ nhận WAV đúng định dạng.
- Ghi thẳng trên điện thoại: đọc lần lượt 30 câu của `python tool/device_bench/pull_voice.py --list` bằng app Ghi âm, rồi chạy `python tool/device_bench/pull_voice.py` (thêm `--dry-run` để xem trước). Script kéo 30 bản ghi mới nhất, gán mã câu theo giờ ghi, đổi sang WAV và đẩy thẳng vào `bench/voice`, không cần `prepare_dataset.py` hay `adb_sync.py push`.
- Đặt tên tệp theo mã câu trong bộ 100 câu (`Q76.m4a`) thì không cần `--transcripts`: lời và tuyến kỳ vọng tự lấy từ `assets/ai_lab/chat_questions_100.json`. Tên khác thì truyền `transcripts.csv` có cột `file,text` và cột tùy chọn `expected_route` (`local`, `cloud` hoặc `command`).
- `--model`: recognizer thêm để đo cùng các recognizer đã có trong `bench/models`; trên nhánh FP32 này, VieSVTR FP32 đã được APK chép vào thư mục đó tự động.

## 3. Đẩy dữ liệu lên máy

Mở app, bấm **AI Lab** ở góc dưới và kéo xuống mục **Đo trên máy**. App tự tạo các thư mục `bench/ocr`, `voice`, `models`, `results`. Sau đó mới chạy:

```powershell
python tool/device_bench/adb_sync.py push
```

Nếu build bằng flavor dev thì thêm `--flavor dev`. Dữ liệu nằm ở `/sdcard/Android/data/<package>/files/bench`. Đẩy xong, quay lại app và bấm **Quét lại**.

Không tự tạo thư mục bằng `adb shell mkdir` hoặc `adb push` cả thư mục. Từ Android 11, thư mục do adb tạo thuộc người dùng shell và app không mở được (lỗi `Permission denied`). Nếu đã lỡ tạo, xóa đi rồi làm lại từ đầu bước này:

```powershell
adb shell rm -rf /sdcard/Android/data/vn.hoadoninsight.hoadon_insight/files/bench
```

## 4. Đo trên máy

Mở bảng **AI Lab** và kéo xuống mục **Đo trên máy**. Trước khi đo: sạc pin trên 50%, tắt chế độ tiết kiệm pin, để máy nguội và không cắm sạc.

| Nút | Việc làm | Thời gian ước tính (30 ảnh) |
|---|---|---|
| OCR nhanh | INT8 trong APK, 4 luồng, 3 lượt khởi động, mỗi ảnh 1 lượt | khoảng 1 phút |
| OCR 1/2/4 luồng | mỗi recognizer × 1, 2, 4 luồng | khoảng 3 đến 6 phút |
| OCR từng dòng/song song | 4 luồng: cách cũ (nhận dạng từng dòng một, 4 luồng mỗi dòng) rồi cách mới (4 dòng cùng lúc, 1 luồng mỗi dòng). Chữ đọc ra giống hệt nhau, chỉ khác tốc độ. Cách cũ chạy trước, nên nếu máy nóng dần thì cách mới chịu thiệt | khoảng 3 phút |
| Nhiệt 20 lượt | 20 lượt liên tiếp trên ảnh đầu tiên | khoảng 1 phút |
| Giọng nói | mọi đoạn ghi âm, encoder 4 rồi 2 luồng | tùy số đoạn |

Ở mục **Chạy 40 câu**, mở màn Chat, chọn "40 câu" hoặc "100 câu" và "B0 rồi B1", bấm **Chạy**. Chạy xong bấm **Lưu vào phiên đo**.

Đo xong mọi phần thì bấm **Đóng gói kết quả**. App ghi ra `bench/results/finmi_bench_<máy>_<thời gian>.zip`.

## 5. Lấy file kết quả

Có hai cách:

- Bấm **Lưu bản sao…** rồi chọn Downloads hoặc Drive. Cách này không cần cáp.
- Cắm cáp và chạy `python tool/device_bench/adb_sync.py pull`. File về `build/device_bench/results/`.

**Gửi lại đúng file `.zip` đó.** Trong zip có:

| Tệp | Nội dung |
|---|---|
| `manifest.json` | máy, SoC, RAM, Android, chế độ build, cờ, các bài đã chạy |
| `ocr.csv` | mỗi lượt một dòng: thời gian det/rec/KIE/wall, trường trích ra, RAM, nhiệt, lỗi |
| `ocr_dumps.jsonl` | kết quả OCR thô để chấm lại bằng `tool/eval_fields_test.dart` |
| `thermal.csv`, `voice.csv` | bài nhiệt và bài giọng nói |
| `chat_40.csv` / `chat_100.csv` | cùng định dạng CSV của bộ chạy câu hỏi, có thêm cột token |
| `labels.csv`, `transcripts.csv` | nhãn đã dùng khi đo |

## 6. Tổng hợp

```powershell
python tool/device_bench/summarize_device_bench.py build/device_bench/results/finmi_bench_X_20261216_090000.zip --json build/device_bench/summary.json
```

Script in ra các bảng Markdown, số thập phân viết bằng dấu phẩy:

- OCR: p50/p95, từng bước, RAM đỉnh, tỷ lệ đúng tổng tiền, ngày và cửa hàng, kèm khoảng Wilson 95%;
- nhiệt: độ trôi giữa 3 lượt đầu và 3 lượt cuối;
- giọng nói: RTF, WER, CER, tỷ lệ khớp số tiền và tuyến router;
- chat: bảng của `summarize_chat.py`.

Lượt cold start (lần đầu nạp model) và lượt lỗi không được tính vào độ trễ.

Test của các script: `python -m unittest discover -s tool/device_bench`.

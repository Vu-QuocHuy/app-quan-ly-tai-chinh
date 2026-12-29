# Bàn giao đo Zipformer V1 INT8 trên điện thoại Android

## Nhiệm vụ cho AI tiếp theo

Triển khai ba graph V1 INT8 đã có vào bản đo Android, chạy trên điện thoại thật, đối chiếu với Kaggle và trả lại số liệu đo cùng bằng chứng model đã nạp. Ưu tiên tiết kiệm thời gian. Không train lại, không đổi checkpoint, không chọn lại mẫu theo kết quả. Chỉ xử lý phần giọng nói. Chưa thay model trong bản phát hành.

**Trạng thái bàn giao** — Đã đo trên CPU Kaggle. Chưa đo V1 INT8 trên Android. Hai rủi ro đầu tiên là AI Lab đang ép FP32 và bộ nhớ đệm Android có thể giữ file cũ cùng kích thước.

## Mốc so sánh đã kiểm tra

[Kaggle FP32 phiên 20](https://www.kaggle.com/code/tuananhnguyendinh/finmi-zipformer-multiset-20261219/versions/20) · [Kaggle ONNX phiên 2](https://www.kaggle.com/code/tuananhnguyendinh/finmi-v1-int8-2500/versions/2)

| Tập | Clip | Từ | Lỗi FP32 | Lỗi INT8 | INT8, 100% − WER |
|---|---:|---:|---:|---:|---:|
| LifeMate | 600 | 7.887 | 760 | 843 | 89,31% |
| VIVOS | 600 | 6.069 | 298 | 332 | 94,53% |
| VietSpeech | 400 | 5.651 | 211 | 230 | 95,93% |
| BUD500 | 400 | 3.652 | 66 | 64 | 98,25% |
| ViVoice | 392 | 6.492 | 225 | 238 | 96,53% |
| FinVoice | 108 | 1.024 | 2 | 7 | 99,32% |
| **Toàn bộ** | **2.500** | **30.775** | **1.562** | **1.714** | **94,43%** |
| Riêng LifeMate Finance | 117 | 1.522 | 133 | 153 | 89,95% |

117 câu tài chính nằm trong LifeMate. Không cộng lại. FP32 đạt 94,92%. TorchScript và ONNX FP32 trùng cả 2.500 dự đoán sau chuẩn hóa. ONNX INT8 động trên MatMul, Gemm và Gather giảm 0,49 điểm phần trăm, từ 101.453.681 xuống 30.041.169 byte cho ba graph. Chưa tính Silero VAD và tokenizer. Mốc mong muốn trên máy là trên 93%, cần báo cả khi thấp hơn.

Đây là benchmark đã lọc G-Group, từ ngoại ngữ theo từ khóa và một số nhãn nghi thiếu. Không loại thêm câu khó. Kaggle dùng greedy một token mỗi frame, không VAD, mono 16 kHz, 80 bins, đệm cuối 4.800 mẫu. Android dùng Silero VAD và có thể resample khác. Chênh lệch giữa máy và Kaggle có thể đến từ tiền xử lý.

## Tệp và cách khôi phục

Chạy tại gốc repo Android-Improve. Các tệp trong `artifacts/` có thể không đi theo Git. Nếu thiếu, tải đúng hai phiên sau bằng tài khoản Kaggle có quyền. Không đưa khóa hoặc audio riêng tư lên repo công khai.

```bash
rtk kaggle kernels output tuananhnguyendinh/finmi-zipformer-multiset-20261219/20 -p artifacts/voice_asr/v1_fp32_v20
rtk kaggle kernels output tuananhnguyendinh/finmi-v1-int8-2500/2 -p artifacts/voice_asr/v1_int8_kaggle
```

- `artifacts/voice_asr/v1_int8_kaggle/` chứa ba ONNX INT8, `onnx_predictions.csv` và `int8_summary.json`. ZIP tiện dụng `V1_INT8.zip` được đóng gói cục bộ. Lấy trực tiếp ba ONNX khi tải từ Kaggle.
- `artifacts/voice_asr/v1_fp32_v20/audio2500.zip` và `predictions2500.csv` cố định đầu vào, đường dẫn, nhãn và cờ finance. Dùng cột `path` làm khóa đối chiếu.
- Giữ nguyên `android/app/src/main/assets/voice/tokens.txt` và `silero_vad.onnx`. Mã nguồn tạo bản đo Kaggle nằm ở `build/kaggle_v1_int8/quantize.py` hoặc lấy từ phiên 2.

### SHA-256 của ba graph V1 INT8

```text
b6587a6b675ea3dcd4766edc0a759568b7434f79885d7d88bf75d29185cf4717  zipformer_decoder_int8.onnx
db9bfbf26095047c11f17a045b65d48b9ea4b839ccebcdb2de656a4151bd49a0  zipformer_encoder_int8.onnx
3abfda46ff45debf116519ef51863a6e9dec861942e7bc3ec806b1e99d48b5f0  zipformer_joiner_int8.onnx
```

## 1. Chọn đúng model trong Android

1. Kiểm tra thay đổi sẵn có bằng `rtk git status --short`. Trong `android/app/src/main/kotlin/vn/hoadoninsight/hoadon_insight/DeviceBench.kt`, đường đo STT đang truyền `benchmarkFp32 = true`. Chuyển cấu hình đo sang INT8. Kiểm tra cả nhãn FP32 ghi cứng trong `lib/features/ai_lab/bench/device_bench_runner.dart` và màn hình AI Lab.
2. Ưu tiên đặt ba graph vào source set `android/app/src/profile/assets/voice/` cùng tên với asset INT8 trong main để chỉ ghi đè bản profile. Kiểm tra SHA-256 từng file `assets/voice/zipformer_*_int8.onnx` trong APK sau build. Đổi cờ mà không thay asset sẽ chạy INT8 cũ.
3. Trong `LocalSpeechToTextEngine.kt`, `copyAssetToCache` có thể trả lại file cùng chiều dài trong `cacheDir/voice_models`. Đặt tên cache theo phiên bản hoặc hash model, kiểm tra hash file thực sự nạp một lần ngoài thời gian đo. Không xóa dữ liệu ứng dụng. Ghi nhận V1 INT8, VAD và số luồng trong kết quả.
4. Kiểm tra runtime nạp được cả encoder, decoder và joiner. Giữ nguyên greedy, token và đệm cuối. Bắt đầu với đường chạy thực tế có VAD. Chỉ đo thêm không VAD trên các câu lệch nếu cần tìm nguyên nhân.

## 2. Chuẩn bị dữ liệu đúng một lần

`adb_sync.py` chỉ đẩy file một cấp. Đoạn sau tạo thư mục phẳng, chống trùng tên giữa các dataset, giữ nguyên WAV, tạo CSV ánh xạ ở ngoài thư mục push. Nếu thư mục đã tồn tại, kiểm tra trước khi chạy lại. Không ghi đè bộ đo khác.

```python
import csv, io, wave, zipfile
from collections import Counter
from pathlib import Path

src = Path("artifacts/voice_asr/v1_fp32_v20")
suite = Path("build/device_bench/suites/v1_2500")
voice = suite / "voice"
with (src / "predictions2500.csv").open(encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
assert len(rows) == len({r["path"] for r in rows}) == 2500
assert sum(int(r["words"]) for r in rows) == 30775
assert sum(r["finance"] == "True" for r in rows) == 117
rates = Counter()
with zipfile.ZipFile(src / "audio2500.zip") as z:
    assert set(z.namelist()) == {r["path"] for r in rows}
    voice.mkdir(parents=True, exist_ok=False)
    with (voice / "transcripts.csv").open("w", encoding="utf-8", newline="") as f, (suite.parent / "v1_2500_map.csv").open("x", encoding="utf-8", newline="") as m:
        labels, mapping = csv.writer(f), csv.writer(m)
        labels.writerow(["file", "text", "expected_route"])
        mapping.writerow(["file", "path", "split", "finance"])
        for i, r in enumerate(rows, 1):
            name = f"v1_{i:04}.wav"
            data = z.read(r["path"])
            with wave.open(io.BytesIO(data)) as wav:
                rates[wav.getframerate()] += 1
            (voice / name).write_bytes(data)
            labels.writerow([name, r["reference"], ""])
            mapping.writerow([name, r["path"], r["split"], r["finance"]])
assert rates == {16000: 2108, 24000: 392}
```

392 WAV ViVoice có tần số 24 kHz. Android có xử lý đổi tần số. Nếu riêng ViVoice giảm nhiều, đối chiếu với resample của librosa trên Kaggle.

## 3. Build, chạy và lấy số liệu

Ưu tiên flavor dev để cài song song. Xem thêm [hướng dẫn AI Lab](../../tool/device_bench/README.md) và [quy trình voice](../../tool/device_bench/VOICE_SUITES.md). Kiểm tra JDK 17, Flutter, ADB và thiết bị đã cấp quyền. Nếu có nhiều máy, chọn đúng serial cho mọi lệnh.

```bash
rtk adb devices -l
rtk flutter build apk --profile --flavor dev --dart-define=AI_LAB=true --dart-define=APP_ENV=dev --dart-define-from-file=config/supabase.local.json
rtk adb install -r build/app/outputs/flutter-apk/app-dev-profile.apk
```

Mở app một lần, vào **AI Lab → Đo trên máy** để app tự tạo `bench/voice` và `bench/results`. Xác nhận không lẫn WAV cũ. Sao lưu bộ cũ nếu cần. Thử nhanh vài câu có cả 16 và 24 kHz, kiểm tra transcript, tên model và hash rồi mới chạy đủ. Giữ kết quả thử riêng.

```bash
rtk python3 tool/device_bench/adb_sync.py push --flavor dev --src build/device_bench/suites/v1_2500
```

Quét lại và xác nhận đúng 2.500 WAV. Chạy bài giọng nói, xuất ZIP trong AI Lab. Nếu giao diện chạy 4 rồi 2 luồng, chấm riêng từng cấu hình, không cộng thành 5.000 câu. Ghi thiết bị, Android, APK, nhiệt độ đầu/cuối, chế độ nguồn và thời gian khởi động. Tránh đo tính năng khác đồng thời.

```bash
rtk python3 tool/device_bench/adb_sync.py pull --flavor dev --dest build/device_bench
rtk python3 tool/device_bench/summarize_device_bench.py build/device_bench/results/TEN_PHIEN.zip
```

Thay TEN_PHIEN bằng tên file thực tế. Nếu không tìm thấy adb trong PATH, dùng Android SDK platform-tools. Không gỡ app đang có để xử lý lỗi chữ ký.

## 4. Đối chiếu và bàn giao kết quả

- Ghép `voice.csv` với `v1_2500_map.csv` theo tên WAV, sau đó ghép `onnx_predictions.csv` theo path. Mỗi cấu hình cần đủ 2.500 khóa duy nhất. Báo thiếu, trùng, lỗi runtime và câu VAD trả rỗng. Chấm chuỗi rỗng như lỗi xóa toàn bộ từ. Nếu thiếu bản ghi, ghi rõ phiên chưa hoàn tất.
- Dùng cùng quy tắc `words(text, 2)` của `tool/kaggle_zipformer_multiset/rescore.py` trên cả nhãn và dự đoán, rồi tính khoảng cách chỉnh sửa theo từ. File này có mã chạy ở cấp module, cần tách hàm khi tái sử dụng. Không tự đồng nhất từ địa phương. Kiểm thử bộ chấm trên dự đoán INT8 Kaggle phải ra đúng 1.714 lỗi / 30.775 từ. Công thức điểm là 100 × (1 − tổng lỗi / tổng từ), không lấy trung bình phần trăm từng bộ.
- Báo điểm toàn tập, từng bộ, 117 LifeMate Finance và 108 FinVoice. Ghi số lỗi liên quan số tiền nếu kiểm được, không suy từ WER. Liệt kê câu tụt nhiều nhất so với INT8 Kaggle. Kiểm tra VAD cắt đầu/cuối, tần số lấy mẫu, token, model cache và greedy trước khi kết luận model sai.
- Báo p50/p95 thời gian mỗi câu, RTF (thời gian xử lý / thời lượng audio), RSS và peak RSS theo số luồng. Nêu rõ phép đo WAV trên máy chưa đại diện đầy đủ cho thu microphone trực tiếp.
- Trả lại đường dẫn APK, ZIP phiên đo, CSV đối chiếu, bảng kết quả và thay đổi mã. Nếu bị chặn, nêu chính xác bước và lỗi. Không tự chuyển sang training hoặc công bố kết quả Kaggle là kết quả điện thoại.

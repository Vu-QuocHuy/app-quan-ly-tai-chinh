# V4 • Một lần chạy trên POCO C40

Từ gốc dự án sau khi điện thoại đã cho phép USB debugging, chạy

```bash
rtk python3 tool/device_bench/run_voice_v1.py v4
```

Giữ cáp và ứng dụng ở phía trước. Xác nhận cài lại qua USB nếu MIUI hỏi. Cần giữ build/voice_v1/results/20261220_222432/V3 làm đối chứng. APK riêng là build/voice_v1/voice-v4.apk, dùng cùng package dev.voicebench. Không chạy flutter clean.

1. Tune thử 4 cấu hình trên cùng 12 clip cố định (hai clip mỗi tập). Bốn chữ số là số luồng VAD, encoder, decoder và joiner. Chọn trung bình thấp nhất trong các cấu hình khớp transcript V3. Nếu không có cấu hình khớp, chạy 2422 và kiểm tra changed. Phép chọn nhanh không chứng minh cấu hình tối ưu trên mọi máy.
2. V4 đo trọn 2.500 WAV đúng một lượt. Tạo báo cáo ngay khi kéo đủ dữ liệu về.
3. Live chạy 108 câu FinVoice theo đồng hồ thực với PCM từ WAV, VAD trong lúc cấp mẫu và ngưỡng im lặng 1.500 ms. Dữ liệu được cấp theo khối tối đa 32 ms. Mốc cuối tiếng là mẫu cuối vượt -40 dBFS. Đây là phép phát lại native với model đã nạp, không đo microphone, Flutter hay chi phí nạp chồng lúc thu. Chat Android trong APK này dùng stream PCM qua MethodChannel với cấu hình 1411 cố định.

Trong build/voice_v1/results/<phiên>, tuning.csv ghi các lần thử, summary.csv ghi trung bình/p50/p95, comparison.csv so từng câu với V3. ms của Live gồm cả thời gian phát, không so trực tiếp với ms Offline. postStopMs tính từ khi dừng cấp PCM, responseMs từ mốc cuối tiếng. Thống kê responseMs loại các ca early và noStop, WER vẫn tính tất cả. initMs bao gồm chép model. VAD đo theo ms nguyên. Các công đoạn không cộng chính xác về tổng do chi phí khác và làm tròn. V3 chỉ có thời gian ghép Fbank + encoder và decoder + joiner.

Để build lại V4 sau khi chuẩn bị assets như phần dưới, dùng

```bash
FINMI_VOICE_BENCH=1 rtk flutter build apk --profile --flavor dev --dart-define=AI_LAB=true --dart-define=APP_ENV=dev --dart-define=VOICE_PCM_BENCH=true --dart-define-from-file=config/supabase.local.json
rtk cp build/app/outputs/flutter-apk/app-dev-profile.apk build/voice_v1/voice-v4.apk
```

# Đo Zipformer V1 trên Android

Từ gốc Android-Improve, mở khóa điện thoại, bật USB debugging và chấp nhận khóa ADB. Giữ cáp kết nối, màn hình mở và ứng dụng ở phía trước. Chạy một lần lệnh sau.

```bash
rtk python3 tool/device_bench/run_voice_v1.py
```

Nếu có nhiều điện thoại, đặt ANDROID_SERIAL trước khi chạy. Script cài APK dev profile riêng (.dev.voicebench), đẩy 2.500 WAV, thử hai clip INT8 16 và 24 kHz, rồi chạy V1, V2, V3. Không cần đăng nhập hoặc bấm trong AI Lab. Không chạy flutter clean trước khi đo vì APK và đầu vào nằm trong build/voice_v1. File WAV và transcript được giữ trong thư mục ứng dụng benchmark trên điện thoại.

| Lượt | Graph V1 | Ngưỡng tự dừng mô phỏng | Tensor decoder |
|---|---|---|---|
| V1 | FP32 | 2.500 ms | Tạo theo frame |
| V2 | INT8 | 2.500 ms | Tạo theo frame |
| V3 | INT8 | 1.500 ms | Dùng lại khi context không đổi |

Mỗi lượt khởi động tiến trình mới, chép lại và nạp graph, ghi SHA-256 file cache, làm nóng một câu rồi đo cùng 2.500 WAV với Silero VAD và encoder 4 luồng. Các bước chuẩn hóa token dùng chung. Thời gian ms đo quanh transcribeWav, loại đọc file và khởi tạo. init_with_copy_ms gồm chép model. RSS lấy sau mỗi câu, peak là VmHWM toàn tiến trình. Nhiệt độ là nhiệt độ pin. Thứ tự cố định có thể gây ảnh hưởng nhiệt.

File endpoint.csv mô phỏng VoiceActivity của app bằng đỉnh biên độ PCM mỗi 200 ms và thêm khoảng lặng cuối. Đây là phép tính trên máy tính. last_active_ms là cuối cửa sổ vượt ngưỡng cuối cùng, có thể gồm nhiễu. Các trường simulated_* không phải độ trễ microphone thực. WER chấm WAV đầy đủ, chưa tính mất từ do tự dừng. Kiểm tra riêng v1_1352.wav.

Kết quả trong build/voice_v1/results/<thời điểm>/ và ZIP cùng tên. summary.csv gồm toàn tập, từng tập và nhóm tài chính. comparison.csv có từng dự đoán, lỗi, chênh lệch lỗi với Kaggle, thời điểm mô phỏng và cờ changed của V2/V3. Kiểm tra failed, empty và changed trước khi kết luận. File lỗi runtime được chấm như dự đoán rỗng và loại khỏi thống kê tốc độ. Có thể tạo lại báo cáo bằng lệnh sau.

```bash
rtk python3 tool/device_bench/run_voice_v1.py report build/voice_v1/results/TEN_PHIEN
```

## Dựng lại khi mất build

Cần hai thư mục artifacts/voice_asr/v1_fp32_v20 và v1_int8_kaggle theo tài liệu bàn giao, model gốc jit_script.pt và checkpoint V1. Dùng Python có torch, numpy, onnx và onnxruntime cho bước xuất. Script kiểm tra hash hai checkpoint và đối chiếu từng tensor lượng tử hóa. Dùng ba graph INT8 Kaggle trong APK.

```bash
rtk python3 tool/device_bench/export_voice_v1.py /tmp/zipformer_jit_script.pt build/finmi-v1-1912/zipformer_jit_finetuned.pt
rtk python3 tool/device_bench/prepare_voice_v1.py
FINMI_VOICE_BENCH=1 rtk flutter build apk --profile --flavor dev --dart-define=AI_LAB=true --dart-define=APP_ENV=dev --dart-define-from-file=config/supabase.local.json
rtk cp build/app/outputs/flutter-apk/app-dev-profile.apk build/voice_v1/voice-v1.apk
```

# V5 — Bộ nhớ suy luận Zipformer INT8 trên POCO C40

Chạy ở gốc dự án với đúng điện thoại của phiên V4. Giữ nguyên thư mục build/voice_v1, bao gồm asset, APK, WAV, paired/20261221_130637/plan.json và results/20261221_121111/V4. Các tệp này không nằm trong Git.

```bash
FINMI_VOICE_BENCH=1 rtk flutter build apk --profile --flavor dev --dart-define=AI_LAB=true --dart-define=APP_ENV=dev --dart-define-from-file=config/supabase.local.json --dart-define=VOICE_PCM_BENCH=true --no-pub
rtk cp build/app/outputs/flutter-apk/app-dev-profile.apk build/voice_v1/voice-v5.apk
rtk python3 tool/device_bench/memory_voice_v5.py
```

Thêm mã phiên YYYYMMDD_HHMMSS sau tên script để tiếp tục các cấu hình còn thiếu hoặc tạo lại báo cáo khi có đủ bốn tệp done.json. Dữ liệu nằm trong build/voice_v1/memory/<phiên>.

| Lượt | CPU Arena | Bộ đệm bổ sung |
|---|---|---|
| Control | Mặc định | Không |
| V5A | Tắt cho 4 session | Không |
| V5B | Mặc định | Có |
| V5C | Tắt cho 4 session | Có |

Tái sử dụng mảng FFT, vùng nhớ trực tiếp của Fbank cho đầu vào encoder và hai tensor đầu vào cùng tensor đầu ra Joiner. Các cờ V5 mặc định tắt. Cấu hình luồng VAD, encoder, decoder, joiner là 2, 4, 2, 2. Mỗi lượt chạy tiến trình mới, khởi động bằng câu đầu, sau đó xử lý cùng 120 WAV theo thứ tự đã cố định. Mỗi tập đóng góp 20 câu nên không so trực tiếp trung bình với bộ 2.500 câu.

- summary.csv ghi RSS trung bình sau câu, RSS đỉnh tiến trình (VmHWM), PSS, native heap, CPU time của tiến trình trong lúc nhận dạng, latency, lỗi từ và số câu khác Control. Các cột bộ nhớ dùng MiB, thời gian dùng ms. Phần trăm thay đổi âm nghĩa là giảm.
- stages.csv đo bộ nhớ nền, sau khi nạp lần lượt VAD (gồm tokenizer), encoder, decoder và joiner, sau khởi động, ngay sau đóng engine và sau 1,5 giây. Chênh lệch bao gồm cả runtime, cache và bộ cấp phát. Không ép GC.
- clips.csv giữ thứ tự, độ dài, thời gian và bộ nhớ từng câu để xem ảnh hưởng của câu dài. Lấy mẫu PSS ngoài thời gian suy luận. CPU time có thể vượt thời gian thực do đa luồng.

Giữ ứng viên khi transcript khớp toàn bộ Control, không lỗi hoặc rỗng, RSS trung bình hoặc đỉnh giảm ít nhất 10% và latency trung bình tăng không quá 3%. So sánh một lượt mỗi cấu hình chỉ dùng để sàng lọc, không khẳng định khác biệt nhỏ có ý nghĩa thống kê.

## Xác nhận một ứng viên

Bản Activity hỗ trợ cờ full. Từ bản build hiện tại, sao chép APK sang tên riêng trước khi chạy. Chọn duy nhất cấu hình đã đạt tiêu chí sàng lọc.

```bash
rtk cp build/app/outputs/flutter-apk/app-dev-profile.apk build/voice_v1/voice-v5-full.apk
rtk python3 tool/device_bench/full_voice_v5.py 20261221_154346 V5C
```

Khi gián đoạn ADB, chạy lại cùng lệnh để nối vào phiên ghi trong full/token. Kết quả, hash APK và bảng so sánh nằm ở thư mục full bên trong phiên sàng lọc. Lệnh đối chiếu cùng WAV với V4 phiên 20261221_121111. V4 lịch sử dùng luồng 1-4-2-1 và không lấy mẫu PSS. Dùng bốn lượt 120 câu cùng điều kiện để phân tích tác động của từng kỹ thuật.

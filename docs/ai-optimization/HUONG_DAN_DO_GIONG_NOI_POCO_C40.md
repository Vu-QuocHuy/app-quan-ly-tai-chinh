# Bàn giao đo benchmark giọng nói trên POCO C40

Tài liệu này để AI khác tiếp tục lượt benchmark trên điện thoại thật. Không cần tải lại hoặc chép lại dữ liệu trừ khi bước kiểm tra báo thiếu.

## Trạng thái đã chuẩn bị

- Nhánh repo: `feat/voice-ocr-fp32-device-bench`.
- APK profile đã cài: `build/app/outputs/flutter-apk/app-arm64-v8a-production-profile.apk`.
- Package: `vn.hoadoninsight.hoadon_insight`.
- Điện thoại: POCO C40, Android 11, ABI `arm64-v8a`; ADB serial lần gần nhất là `4d19921a`.
- App đã mở ở AI Lab → **Đo trên máy**; sau khi quét, UI báo `0 ảnh · 1409 đoạn ghi âm · 1 recognizer thêm`. Nút **Giọng nói** bật.
- Dữ liệu đã có trong thư mục riêng do app tạo: `/sdcard/Android/data/vn.hoadoninsight.hoadon_insight/files/bench/voice/`.
- Bản nguồn trên máy tính: `build/device_bench/bench/voice/` (1.409 WAV và `transcripts.csv`). Tên WAV giữ tiền tố để phân nhóm: `fv_test_` = FinVoice, `finance_` = G-Group, `vivos_` = VIVOS.
- Số mẫu: FinVoice 120, G-Group 529, VIVOS 760. **Không đưa Redmi30 vào**: bản hiện có chỉ có transcript, không có WAV; 30 bản ghi đó không cần thiết cho lượt chính.
- Lần kiểm tra pin gần nhất: 37%, đang sạc USB, nhiệt độ pin 28,7°C, còn khoảng 1,8 GB. Hãy kiểm tra lại vì trạng thái có thể đã đổi.

## Điều kiện trước khi chạy

Theo `tool/device_bench/README.md`: sạc pin trên 50% (nên sạc đầy vì lượt này dài), tắt Battery Saver, để máy nguội và rút sạc trước khi đo. Giữ app ở foreground, không dùng điện thoại trong lúc chạy. Nếu tháo USB làm mất ADB, hãy chạm **Giọng nói** trên màn hình sau khi rút cáp; cắm lại sau khi benchmark hoàn tất.

Trước khi bấm chạy, kiểm tra lại đúng thiết bị bằng `adb devices`, xác nhận app vẫn mở và bấm **Quét lại** nếu số clip không phải 1.409.

## Phép đo

1. Trong AI Lab → **Đo trên máy**, bấm **Giọng nói** một lần và để chạy đến `Xong`.
2. Runner chạy lần lượt toàn bộ 1.409 WAV ở 4 rồi 2 luồng encoder: tổng cộng 2.818 lượt đo, cộng lượt khởi động mô hình. Các clip không chạy song song.
3. Đây là benchmark **FP32**. Mức 4 luồng là cấu hình encoder mặc định của STT thường trong app; mức 2 là phép so sánh để xem có giảm thời gian, RAM hoặc nhiệt hay không. `threads` là số luồng ONNX intra-op của encoder; VAD, decoder và joiner giữ 2 luồng.
4. STT thường trong app vẫn dùng model **INT8**; số latency của lượt này không được trình bày như latency INT8. APK profile dùng model FP32 riêng cho benchmark.
5. Không bấm đóng gói giữa chừng. Khi chạy xong, bấm **Đóng gói kết quả** để lưu ZIP.

## Lấy và tổng hợp kết quả

Sau khi hoàn tất, nối lại USB và kiểm tra `adb devices`. Kéo ZIP về máy tính:

```bash
python3 tool/device_bench/adb_sync.py pull --serial 4d19921a
```

Kết quả nằm trong `build/device_bench/results/`. Tổng hợp một ZIP:

```bash
python3 tool/device_bench/summarize_device_bench.py build/device_bench/results/<ten-file.zip> --json build/device_bench/summary.json
```

Báo cáo phải tách theo **dataset × số luồng**. Script tổng hợp mặc định nhóm theo model và threads, vì vậy cần nhóm thêm từ `voice.csv` theo tiền tố tên tệp. Các số cần báo cáo: số clip/lỗi, WER/CER, độ khớp số tiền và tuyến, `wall_ms` p50/p95 (độ trễ end-to-end), `total_ms` p50/p95, RTF và RAM đỉnh (`peak_rss_kb`). Loại lượt lỗi và cold-start khỏi thống kê latency; nêu rõ nếu bất kỳ nhóm nào còn thiếu mẫu.

## Giới hạn của lượt này

- Trong UI hiện có 0 ảnh; đây là lượt benchmark giọng nói, chưa đo OCR dù APK đã có recognizer OCR FP32.
- Tổng hợp trực tiếp của script không tách FinVoice/G-Group/VIVOS; phải phân nhóm bằng tiền tố tệp như trên.
- Nếu thiết bị mất kết nối sau khi rút USB, người dùng cần chạm **Giọng nói** để bắt đầu; sau khi chạy xong mới nối lại cáp để lấy ZIP.

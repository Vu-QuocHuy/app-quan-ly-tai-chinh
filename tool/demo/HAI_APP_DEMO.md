# Demo bằng hai app trên điện thoại

Hai app có giao diện và chức năng như Finmi bình thường. Số đo của từng thao tác được gửi qua cáp USB sang trang theo dõi trên laptop.

| | Trước tối ưu (dải xám) | Sau tối ưu (dải vàng) |
|---|---|---|
| Giọng nói | Zipformer FP32, 101,5 MB, cách chạy ban đầu (V1) | Zipformer INT8, 30,0 MB, tối ưu bộ nhớ V5C |
| Hóa đơn | VieSVTR FP32, đọc từng dòng | VieSVTR INT8, đọc 4 dòng cùng lúc |
| Chatbot | Tắt mọi tối ưu (B0) | Bật mọi tối ưu (B1) |

Hai app dùng chung một code, cài song song được, không đụng tới app Finmi đang có. "Trước" là bản trước khi nén, không phải bản gốc gọi Gemini và Groq.

## 1. Cài lên điện thoại

```powershell
powershell -ExecutionPolicy Bypass -File tool/demo/build_two_apps.ps1 -Install
```

Muốn bắt đầu sạch (xóa kết quả lần chạy cũ và mọi dữ liệu của hai app demo), gỡ hai app trước khi cài:

```powershell
adb uninstall vn.hoadoninsight.hoadon_insight.demo.before
```

```powershell
adb uninstall vn.hoadoninsight.hoadon_insight.demo.after
```

Máy Xiaomi sẽ hỏi trước khi cài, bấm đồng ý trên điện thoại. Hai app là bản profile, chỉ chạy trên máy ARM 64-bit.

## 2. Mở trang theo dõi

Cắm cáp USB, bật gỡ lỗi USB trên điện thoại, rồi chạy trên laptop:

```powershell
python tool/demo/monitor/monitor.py
```

Trình duyệt tự mở `http://127.0.0.1:8765/`. Góc trên phải ghi **Đã kết nối điện thoại** là dùng được. Mở app nào thì cột của app đó hiện **Đang mở** và biểu đồ RAM bắt đầu chạy. Kết quả được giữ khi đổi app, bấm **Xóa kết quả** để làm lại từ đầu.

Số đo chỉ đi từ điện thoại sang laptop, không gửi lên mạng. Rút cáp thì app vẫn chạy, kết quả được gửi bù khi cắm lại nếu chưa đóng app.

Đăng nhập trước mỗi app một tài khoản demo riêng, xem [README.md](README.md).

## 3. Trước buổi demo

- Sạc trên 50%, tắt tiết kiệm pin, để máy nguội, đóng các app khác.
- Chạy thử đủ kịch bản trên đúng máy sẽ dùng và quay video dự phòng.
- Chiếu màn hình bằng Device Mirroring của Android Studio. Tắt chiếu khi đo số cho báo cáo.

## 4. Kịch bản (khoảng 7 phút)

Trước buổi demo: cấp quyền micro và camera cho cả hai app, và chụp sẵn một hóa đơn bằng app Máy ảnh của điện thoại.

Làm trọn các bước ở **Trước tối ưu**, đóng hẳn app, rồi làm lại đúng thứ tự đó ở **Sau tối ưu**:

| Bước | Thao tác trong app | Chỉ trên trang theo dõi |
|---|---|---|
| Hóa đơn | Nhập ảnh hóa đơn đã chụp, làm hai lần. Lần đầu có thêm thời gian mở mô hình | Thời gian, tổng tiền đọc được |
| Giọng nói | Mở trợ lý, bấm micro, nói "Hôm nay ăn trưa hết 35 nghìn". Nói hai lần, cùng một câu | Mức RAM tiêu thụ tối đa, dung lượng mô hình |
| Trợ lý | Gửi câu vừa nói, rồi hỏi "Tháng này tôi chi bao nhiêu?" và "Tại sao tháng này tôi chi nhiều?" | Thời gian, số lần gọi AI, lượng token |

Muốn chứng minh đọc hóa đơn chạy trên máy: bật chế độ máy bay ở app **Sau tối ưu** rồi chụp hóa đơn của người xem. Cáp USB vẫn gửi được số đo.

Kết thúc: mở mục **Kết quả đã đo trên nhiều mẫu** ở cuối trang.

## 5. Đọc số cho đúng

- Lần đầu sau khi mở app có tính cả thời gian mở mô hình, trang ghi rõ điều này. Chỉ so từ lần thứ hai.
- RAM là của **cả app**, và app giữ cả mô hình hóa đơn lẫn giọng nói sau khi dùng. Hai app phải làm cùng thứ tự thì mới so được RAM, trang sẽ nhắc khi thứ tự khác nhau.
- **Đừng nói tối ưu OCR giảm RAM.** Đo 30 ảnh trên Redmi, RAM đỉnh tăng từ 434 lên 458 MB. Lợi ích là thời gian (7,16 xuống 3,70 s) và kích thước mô hình.
- **Đừng nói giọng nói nhanh hơn trên Redmi.** Đo 30 câu, thời gian gần bằng nhau (382 và 396 ms). Lợi ích là RAM trung bình (368 xuống 199 MB) và kích thước. Trên POCO C40 thì có nhanh hơn (929 xuống 746 ms).
- RAM khi chạy vài câu có thể khác bảng đo 2.500 câu, vì bảng đó đo sau thời gian chạy dài.
- Số giọng nói trong bảng kết quả (RAM trung bình 549 xuống 251 MB, từ nhận đúng 94,88%) đo trên POCO C40 với 2.500 câu. Hai app dùng đúng bộ mô hình đó, `check_apks.py` kiểm tra bằng mã SHA-256 mỗi lần build. Số trên máy khác sẽ khác, nên luôn nói kèm tên máy.

## 6. Đo số cho báo cáo

Phần này không cần cho buổi demo. Nút đo hàng loạt chỉ có trong bản build riêng, thêm nút **AI Lab** ở góc màn hình:

```powershell
powershell -ExecutionPolicy Bypass -File tool/demo/build_two_apps.ps1 -Tools -Install
```

Mở mỗi app một lần để tạo thư mục, rồi chép dữ liệu (`ocr\` có ảnh và `labels.csv`, `voice\` có WAV 16 kHz mono và `transcripts.csv`). Không đưa bản ghi âm vào repo:

```powershell
powershell -ExecutionPolicy Bypass -File tool/demo/push_demo_data.ps1 -Source build/device_bench/bench
```

Dùng bộ 30 ảnh và 30 bản ghi âm đã có. Làm trọn các bước với **Trước tối ưu**, để máy nguội khoảng 10 phút, rồi làm lại y hệt với **Sau tối ưu**:

1. Sạc trên 50%, rút sạc, tắt tiết kiệm pin và chiếu màn hình. Đóng hẳn cả hai app, mở app cần đo.
2. Bấm **AI Lab**, kéo tới **Đo trên máy**, bấm **Quét lại**. Phải thấy đủ 30 ảnh và 30 đoạn ghi âm.
3. Bấm **Giọng nói**, chờ **Xong**, rồi **Đóng gói kết quả**.
4. Đóng hẳn app, mở lại, bấm **OCR nhanh**, chờ **Xong**, rồi **Đóng gói kết quả**. Đo riêng để RAM hai phần không lẫn.
5. Nếu còn thời gian: đóng hẳn app, mở lại, bấm **OCR từng dòng/song song** rồi đóng gói. Phép đo này tách phần lợi do nén và phần lợi do đọc song song.

Giữ màn hình sáng và không dùng máy khi đang đo. Cắm cáp, lấy kết quả:

```powershell
python tool/device_bench/adb_sync.py pull --flavor demo.before --dest build/device_bench/truoc
```

```powershell
python tool/device_bench/adb_sync.py pull --flavor demo.after --dest build/device_bench/sau
```

Tổng hợp từng file zip:

```powershell
python tool/device_bench/summarize_device_bench.py build/device_bench/truoc/results/TEN_FILE.zip
```

Bảng in ra ghi tên app và mô hình nên không lẫn hai bản. So giọng nói ở dòng **4 luồng**, là cấu hình của app. 30 câu và 30 ảnh đủ để so thời gian và RAM; độ chính xác vẫn lấy từ bộ 2.500 câu và 454 ảnh.

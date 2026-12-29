# Kết quả OCR 454 ảnh trên Redmi Note 11 (22/12/2026) và câu hỏi cho TV1

Máy: Redmi Note 11 (SM6225, Android 13, RAM 3,6 GB), bản profile 1.0.3, INT8 tĩnh, 4 dòng song song, mỗi ảnh một lượt. Log đủ 213/213 và 241/241 ảnh, không có lỗi khi chạy.

## 1. Độ đúng

| Trường | MC-OCR tập khóa (213) | UIT POS (241) | Gộp 454, khoảng Wilson 95% | Máy tính (báo cáo TV1): khóa / UIT |
|---|---|---|---|---|
| Tổng tiền | 165/180 (91,7%) | 221/241 (91,7%) | 386/421 (91,7%; 88,7–94,0) | 168/180 / 224/241 |
| Ngày | 183/193 (94,8%) | 212/237 (89,5%) | 395/430 (91,9%; 88,9–94,1) | 183/193 / 210/237 |
| Cửa hàng, khớp lỏng | 187/201 (93,0%) | 221/241 (91,7%) | 408/442 (92,3%; 89,4–94,4) | 185/201 / 222/241 |
| Cửa hàng, khớp chặt | 173/201 (86,1%) | 165/241 (68,5%) | 338/442 (76,5%) | 170/201 / 166/241 |
| Địa chỉ | 176/201 (87,6%) | 163/193 (84,5%) | 339/394 (86,0%; 82,3–89,1) | 176/201 / 160/193 |

Mức tin cậy "high" phủ 400/421 ảnh (95,0%) và đúng 370/400 (92,5%). Ở mức này vẫn có 30 ảnh sai tổng tiền.

## 2. Tốc độ: ảnh xoay chậm hơn khoảng 4 lần

| Nhóm | Ảnh | p50 | p95 |
|---|---|---|---|
| Ảnh thẳng | 327 | 3,4 giây | 6,2 giây |
| Ảnh app phải tự xoay | 127 | 14,2 giây | 20,2 giây |
| Tất cả | 454 | 4,1 giây | 18,0 giây |

RAM đỉnh 537 MB. UIT chậm hơn MC-OCR vì có 113/241 ảnh phải xoay, so với 14/213.

## 3. 35 ảnh sai tổng tiền (xem ảnh sơ bộ, chờ TV1 xác nhận)

| Kết luận sơ bộ | Ảnh |
|---|---|
| Nhãn sai, app đọc đúng | 7 (6 MC-OCR, 1 UIT) |
| Chưa thống nhất định nghĩa: "Tổng tiền" hay "Thanh toán (đã làm tròn)" | 5 (UIT) |
| App sai: chọn tiền khách đưa | 6 |
| App sai: chọn tiền giảm giá hoặc chiết khấu | 6 |
| App sai: chọn số khác | 8 |
| App sai: OCR không đọc được số đúng | 3 |

Trong 23 ảnh app sai thật, 20 ảnh có số đúng trong văn bản OCR. Phần lớn lỗi nằm ở bước chọn số.

Số chính vẫn là 386/421. Mới soát nhãn ở các ảnh bị chấm sai, chưa soát ảnh được chấm đúng, nên chưa được dùng số đã sửa nhãn. Danh sách từng ảnh: `data/device_redmi_note11/ocr_454_20261222/loi_tong_tien_35_anh.csv`.

## 4. Câu hỏi cho TV1

1. **Nhãn:** 7 ảnh ghi "nhãn sai, app đúng" có đúng là nhãn sai không? Nếu sửa thì cần soát nhãn cả 421 ảnh theo cùng quy tắc, rồi chấm lại cả số trên máy tính.
2. **Định nghĩa tổng tiền:** với hóa đơn có cả "Tổng tiền" và "Thanh toán (đã làm tròn)", lấy số nào? Nhãn UIT đang không nhất quán: ảnh 000206 lấy số làm tròn, bốn ảnh 000068, 000179, 000231, 000246 lấy số chưa làm tròn.
3. **Lệch giữa máy tính và điện thoại:** tổng tiền trên điện thoại ít hơn 3 ảnh ở mỗi bộ. Xin tệp dump OCR hoặc danh sách ảnh sai của lần đạt 168/180 và 224/241 (báo cáo ngày 14/12) để so từng ảnh. Lần đó dùng mô hình nào, đọc ảnh và thu nhỏ bằng thư viện gì, có tự xoay ảnh không?
4. **Tính độc lập:** có ảnh nào trong 454 ảnh từng dùng để huấn luyện KIE, huấn luyện bộ nhận dạng, chọn ngưỡng hoặc sửa luật không? `split.jsonl` ghi 811 dev, 313 test, 31 used, còn báo cáo ghi 942 dev và 213 khóa. 100 ảnh test còn lại đã dùng vào việc gì?
5. **Ảnh xoay:** bước dò hướng (`scoreOrientation`) đọc thử lần lượt 6 dòng dài nhất ở hai hướng, chưa dùng 4 luồng song song như bước nhận dạng chính. TV4 dự định cho 12 lần đọc thử này chạy song song, giữ nguyên cách chấm điểm. TV1 có đang sửa đoạn này không?
6. **Luật chọn tổng tiền:** có sửa lỗi chọn "Tiền khách đưa" và "Đã giảm" không? Nếu sửa, chỉ dùng tập dev để chỉnh. Vì đã xem lỗi của 454 ảnh, kết quả sau khi sửa trên bộ này phải ghi rõ là không còn độc lập.

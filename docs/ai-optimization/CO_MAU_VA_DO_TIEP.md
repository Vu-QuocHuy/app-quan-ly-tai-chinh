# Cỡ mẫu đã đủ chưa, và có nên đo thêm không (18/12/2026)

Tài liệu này trả lời câu hỏi nhóm đang bàn: **có cần đo OCR thêm 300–400 ảnh, và có dùng máy ảo Android 17 để đo được không?** Mục 1 là câu trả lời ngắn. Các mục sau giải thích lý do bằng số, để cả nhóm cùng xem và quyết định.

## 1. Trả lời ngắn

1. **Độ đúng OCR đã có mẫu đủ lớn:** 180 và 191 ảnh có nhãn, đo trên máy tính bằng đúng mô hình trong app. Đo thêm 300 ảnh trên điện thoại chỉ làm khoảng tin cậy hẹp thêm khoảng 2 điểm phần trăm, không đổi kết luận.
2. **Độ trễ OCR phải đo trên điện thoại thật.** 30 ảnh × 2 lượt trên Redmi là đủ cho p50. p95 thì chỉ nên coi là số tham khảo.
3. **Máy ảo Android 17 dùng được, nhưng chỉ để kiểm độ đúng và tính tương thích,** không dùng được cho độ trễ, RAM hay nhiệt. Việc đáng làm nhất trên máy ảo là chạy lại 213 ảnh tập khóa bằng chính app, rồi so với kết quả của script trên máy tính.
4. **Chat:** số lượt gọi, token và độ trễ đã khác biệt rõ ràng về mặt thống kê. Riêng độ đúng (33/37 so với 37/37) thì **chưa đủ mẫu** để nói B1 đúng hơn B0, chỉ nói được là "không giảm".
5. Việc thật sự cần thêm cho báo cáo là **TV2 chấm tay 30 câu suy luận**. Đo thêm ảnh không giúp gì cho phần này.

## 2. Đọc khoảng tin cậy thế nào

Khi đo 30 ảnh và đúng 28 ảnh, tỉ lệ đúng là 93,3%. Nhưng nếu lấy 30 ảnh khác, con số có thể là 90% hoặc 97%. **Khoảng tin cậy 95%** là vùng mà tỉ lệ thật nhiều khả năng nằm trong đó. Ví dụ 28/30 cho khoảng 78,7% đến 98,2%, nghĩa là với 30 ảnh, nhóm chỉ dám nói tỉ lệ đúng thật đâu đó giữa khoảng 79% và 98%.

Ba quy tắc dùng trong tài liệu này:
- **Mẫu càng lớn, khoảng càng hẹp,** nhưng hẹp lại chậm dần: muốn khoảng hẹp đi một nửa thì phải đo gấp khoảng bốn lần số mẫu.
- **Hai khoảng chồng nhau** thì chưa đủ bằng chứng để nói cấu hình này tốt hơn cấu hình kia.
- **Đo trên máy nào thì kết luận cho máy đó.** Độ đúng của cùng một mô hình ONNX gần như không đổi giữa các máy. Độ trễ thì đổi hoàn toàn.

Báo cáo dùng khoảng Wilson, cách tính hợp với tỉ lệ gần 100% và mẫu nhỏ.

## 3. Cỡ mẫu và độ rộng khoảng tin cậy

Giả sử tỉ lệ đúng khoảng 90%:

| Số ảnh có nhãn | Khoảng tin cậy 95% | Độ rộng |
|---:|---|---:|
| 30 | 74,4% – 96,5% | 22,1 điểm |
| 50 | 78,6% – 95,7% | 17,1 điểm |
| 100 | 82,6% – 94,5% | 11,9 điểm |
| 200 | 85,1% – 93,4% | 8,3 điểm |
| 300 | 86,1% – 92,9% | 6,8 điểm |
| 400 | 86,7% – 92,6% | 5,9 điểm |

Từ 30 lên 200 ảnh thì khoảng hẹp đi gần 14 điểm, rất đáng làm. Từ 200 lên 400 ảnh chỉ hẹp thêm 2,4 điểm. **Nhóm đã ở mức khoảng 200 ảnh** cho độ đúng (xem mục 4), nên đo thêm không mang lại nhiều.

## 4. OCR: số hiện có và có nên đo thêm

### 4.1. Số hiện có

| Số đo | Ở đâu | Mẫu | Kết quả | Khoảng tin cậy 95% | Đủ chưa |
|---|---|---:|---|---|---|
| Tổng tiền đúng, INT8 tĩnh | Máy tính, MC-OCR tập khóa | 180 ảnh có nhãn | 163/180 (90,6%) | 85,4% – 94,0% | Đủ |
| Tổng tiền đúng, INT8 tĩnh | Máy tính, UIT-POS | 191 ảnh | 170/191 (89,0%) | 83,8% – 92,7% | Đủ |
| Tổng tiền đúng | Redmi, 30 ảnh | 30 | 30/30 | 88,6% – 100% | Chỉ để đối chiếu |
| Tổng tiền đúng | Máy tính, cùng 30 ảnh | 30 | 28/30 | 78,7% – 98,2% | Chỉ để đối chiếu |
| p50 đọc một hóa đơn | Redmi, 30 ảnh × 2 lượt | 60 lượt | 3,69 s | | Đủ |
| p95 đọc một hóa đơn | Redmi | 60 lượt | 7,44 s | | Tham khảo: p95 chỉ dựa vào 3 lượt chậm nhất |

### 4.2. Có nên đo 300–400 ảnh trên điện thoại thật không

**Không nên.**
- **Về độ đúng:** điện thoại và máy tính chạy cùng tệp mô hình ONNX, nên độ đúng gần như không phụ thuộc máy. Trên máy tính nhóm đã có 180–191 ảnh có nhãn. Thêm 300 ảnh chỉ hẹp khoảng tin cậy từ khoảng 9 xuống khoảng 7 điểm.
- **Về độ trễ:** 30 ảnh khác nhau đã phủ đủ các loại hóa đơn ngắn và dài. Lý do p95 chưa vững là số **lượt chạy** còn ít, không phải thiếu loại ảnh. Nếu muốn p95 chắc hơn, chạy cùng 30 ảnh thêm 2–3 lượt (khoảng 5 phút mỗi lượt, không cần ngồi canh) sẽ hiệu quả hơn nạp 300 ảnh mới.
- **Chi phí:** 300 ảnh × khoảng 3,7 giây, cộng thời gian chép ảnh và nghỉ máy cho nguội, mất khoảng 30–40 phút cho mỗi cấu hình. Trong lúc đó không dùng được điện thoại.

Lưu ý về tệp `archive (1).zip` trên Drive: nhiều khả năng đây chính là MC-OCR. **Không dùng ảnh tập dev**, vì mô hình KIE đã học tập đó, đo trên đó sẽ cho số đẹp hơn thực tế.

## 5. Máy ảo Android 17: dùng được gì

| Dùng được | Không dùng được |
|---|---|
| Độ đúng của cả luồng OCR trong app | Độ trễ (máy ảo chạy bằng CPU máy tính) |
| Kiểm tra app chạy được trên Android 17 và trang bộ nhớ 16 KB | RAM đỉnh |
| Chạy chat B0/B1 (độ đúng, số lượt gọi) | Nhiệt, pin |

Bộ tổng hợp kết quả tự cảnh báo khi một phiên đo chạy trên máy ảo, để số độ trễ không lọt vào báo cáo.

### 5.1. Việc đề xuất trên máy ảo (TV3 hoặc thành viên có máy ảo)

Đây là việc **thêm, không bắt buộc**. Mất khoảng 1 giờ, phần lớn là chờ máy chạy.

**V1. Chạy lại 213 ảnh tập khóa bằng app (khoảng 15 phút chạy).**
- Mục đích: chứng minh luồng OCR **trong app** (Kotlin cộng phần trích trường bằng Dart) cho cùng kết quả với script đánh giá trên máy tính. Hiện số 163/180 đến từ script, không phải từ app.
- Xong khi: tỉ lệ tổng tiền, ngày, cửa hàng đúng của app trên 213 ảnh, đặt cạnh số của script.

**V2. Chạy lại đúng 30 ảnh đã đo trên Redmi (khoảng 3 phút).**
- Mục đích: tìm lý do Redmi đúng 30/30 còn máy tính 28/30. Nếu máy ảo cũng 30/30, chênh lệch nằm ở script trên máy tính, không ở phần cứng. Khi đó báo cáo bỏ được chữ "con số thận trọng".

**V3. Kiểm tra trang bộ nhớ 16 KB.**
- Tạo máy ảo bằng system image Android 17 có ghi "16 KB page size". Cài APK, mở app, chạy OCR một ảnh và nói một câu. App chạy không lỗi là đạt.
- Xong khi: tệp `manifest.json` của phiên đo ghi `pageSizeBytes: 16384`, kèm kết quả OCR của ảnh đó.

**Cách chạy V1, V2:**
1. Cài `finmi_ailab_supabase_profile.apk` lên máy ảo. APK đã có sẵn bản x86_64 cho máy ảo.
2. Trên máy tính, chuẩn bị ảnh:
   - V2 (30 ảnh): `python tool/device_bench/prepare_dataset.py --images <thư mục ảnh MC-OCR> --clean`
   - V1: thêm `--all --split <split.jsonl tập khóa>` (hỏi TV1 đường dẫn).
3. `python tool/device_bench/adb_sync.py push` để đẩy ảnh lên máy ảo.
4. Trong app: AI Lab → Đo trên máy → **OCR nhanh**. Không chạy các nút đo nhiệt hay số luồng.
5. `python tool/device_bench/adb_sync.py pull`, gửi thư mục kết quả cho TV4.

## 6. Chat: số hiện có đã đủ chưa

| Số đo | B0 | B1 | Kiểm định | Kết luận |
|---|---|---|---|---|
| Lượt gọi LLM (100 câu) | 223 | 49 | Số lượt do luật định tuyến quyết định, gần như không đổi giữa các lần chạy | Đủ |
| Tổng token | 313.509 | 59.789 | Theo số lượt gọi | Đủ |
| p50 câu có gọi mạng | 12,8 s (12,3 – 13,9) | 6,9 s (5,3 – 7,8) | Mann-Whitney p < 0,001; khoảng không chồng | **Khác biệt rõ** |
| p95 toàn bộ | 17,1 s (16,4 – 18,5) | 10,9 s (8,8 – 11,5) | Khoảng không chồng | **Khác biệt rõ** |
| Đúng số liệu (37 câu) | 33/37 | 37/37 | McNemar: 4 cặp lệch, p = 0,125 | **Chưa đủ** để nói B1 đúng hơn |

Số trong ngoặc là khoảng tin cậy 95% tính bằng lấy mẫu lại (bootstrap) trên chính 100 câu.

**Vì sao độ đúng chưa đủ:** chỉ có 4 câu mà B0 sai còn B1 đúng, và không có câu nào ngược lại. Với 4 cặp như vậy, khả năng hai cấu hình thật ra ngang nhau vẫn là 12,5%. Cần ít nhất **6 cặp lệch cùng một chiều** thì mới xuống dưới 5%.

Nhóm có ba lựa chọn:
1. **Giữ kết luận "B1 không làm giảm độ đúng"** (báo cáo đang viết vậy). Đây là kết luận đúng với dữ liệu hiện có. **Khuyên chọn.**
2. **TV2 chấm tay 30 câu suy luận** (việc C5). Phần này cho biết chất lượng của những câu vẫn phải gọi mạng, đúng chỗ mà CH-2 tác động. Đây là việc bắt buộc.
3. **Đo chat lượt thứ hai vào một ngày khác.** Lượt này cho biết số lượt gọi, token và độ trễ có ổn định không. Không giúp nhiều cho độ đúng, vì vẫn là 37 câu đó. Hạn mức chỉ đủ một lượt B0 mỗi tài khoản mỗi ngày.

## 7. Đề xuất việc làm tiếp

| Ưu tiên | Việc | Ai | Thời gian | Ghi chú |
|---|---|---|---|---|
| 1 | Chấm tay 30 câu suy luận (C5) | TV2 | 1 giờ | Bắt buộc cho báo cáo |
| 2 | Tỉ lệ ảnh sai tổng tiền do chọn nhầm dòng (B5), Hình 3.5 (B6) | TV1 | 1–2 giờ | Lấp ô trống trong báo cáo |
| 3 | V2: chạy lại 30 ảnh trên máy ảo | Ai có máy ảo | 15 phút | Giải thích 30/30 so với 28/30 |
| 4 | V3: kiểm tra trang 16 KB trên Android 17 | Ai có máy ảo | 15 phút | Lấp dòng máy ảo ở Bảng 2.3 |
| 5 | V1: chạy 213 ảnh tập khóa bằng app | Ai có máy ảo | 30 phút | Thêm bằng chứng app khớp script |
| 6 | Chạy thêm 2 lượt OCR 30 ảnh trên Redmi | TV4 | 10 phút | p95 OCR chắc hơn |
| 7 | Đo chat lượt thứ hai | TV4 | 1 giờ, ngày khác | Kiểm độ ổn định |
| Không làm | Đo 300–400 ảnh trên điện thoại thật | | | Tốn công, không đổi kết luận |

## 8. Câu mẫu cho báo cáo

- OCR: "Độ đúng tổng tiền được đo trên 180 ảnh MC-OCR và 191 ảnh UIT-POS bằng cùng tệp mô hình đóng gói trong ứng dụng (khoảng tin cậy 95% lần lượt là 85,4–94,0% và 83,8–92,7%). Điện thoại chỉ dùng để đo độ trễ, RAM và nhiệt trên 30 ảnh."
- Chat: "Số lượt gọi, token và độ trễ của B1 thấp hơn B0 rõ rệt (kiểm định Mann-Whitney cho độ trễ, p < 0,001). Về độ đúng, B1 trả lời đúng cả 37 câu có đáp án so với 33 câu của B0, nhưng với 4 cặp lệch, khác biệt này chưa có ý nghĩa thống kê (McNemar, p = 0,125). Nhóm chỉ kết luận định tuyến không làm giảm độ đúng."

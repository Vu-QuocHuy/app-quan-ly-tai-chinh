# Khung đề xuất rút gọn V8

**Mục tiêu:** báo cáo đủ bối cảnh, cách làm, kết quả và giới hạn trong tối đa 30 trang. Bản này giữ cấu trúc bốn chương của khung V8, gộp phần lý thuyết trùng lặp và dành thêm chỗ cho kết quả.

## Phân bổ trang

| Phần | Trang mục tiêu | Nội dung chính |
|---|---:|---|
| Bìa | 1 | Theo mẫu môn học |
| Mục lục và danh mục hình/bảng | 2 | Có thể gộp danh mục hình và bảng nếu mẫu cho phép |
| Lời nói đầu | 1 | Bối cảnh, mục tiêu và bố cục; không lặp lại Chương 1 |
| Chương 1. Tổng quan đề tài | 2 | Vấn đề, câu hỏi, phạm vi và đóng góp |
| Chương 2. Cơ sở lý thuyết và kiến trúc | 4 | Chỉ trình bày khái niệm dùng để giải thích các lựa chọn của nhóm |
| Chương 3. Phương pháp và triển khai | 6 | Năm gói tối ưu, mô tả vừa đủ để hiểu cách tích hợp |
| Chương 4. Thực nghiệm và đánh giá | 8 | Thiết kế phép đo, kết quả từng hệ thống, đánh đổi và giới hạn |
| Kết luận | 1 | Trả lời câu hỏi nghiên cứu và nêu bước tiếp theo |
| Tài liệu tham khảo | 2 | Chỉ giữ nguồn được trích trong bài |
| Phụ lục | 2 | Cấu hình, ảnh minh họa hoặc chi tiết kết quả cần tra cứu |
| **Tổng mục tiêu** | **29** | Chừa 1 trang dự phòng để tránh vượt trần 30 trang |

## Bố cục đề xuất

### Lời nói đầu — 1 trang

Giới thiệu ngắn bài toán AI trên điện thoại, mục tiêu của nhóm và bố cục bốn chương. Không trình bày lại danh sách khó khăn, câu hỏi nghiên cứu hay đóng góp kỹ thuật; các nội dung đó thuộc Chương 1.

### Chương 1. Tổng quan đề tài — 2 trang

**1.1. Bối cảnh và vấn đề:** gộp đặt vấn đề với thách thức của thiết bị di động. Nêu một bảng nhỏ về giới hạn CPU, RAM, mạng và chi phí.

**1.2. Mục tiêu, câu hỏi và phạm vi:** giữ bốn câu hỏi nghiên cứu nhưng viết mỗi câu một dòng. Gắn mỗi câu với phép đo và mục kết quả sẽ trả lời câu hỏi đó.

**1.3. Phương pháp và đóng góp:** nêu quy trình đo, chọn kỹ thuật, triển khai, kiểm tra chất lượng. Ghi rõ nhóm điều chỉnh và tích hợp kỹ thuật đã có, không tuyên bố đề xuất thuật toán mới.

### Chương 2. Cơ sở lý thuyết và kiến trúc hệ thống — 4 trang

**2.1. Kiến trúc Finmi và vị trí xử lý:** một sơ đồ cho Flutter, xử lý cục bộ, backend và dữ liệu. Nêu rõ phần nào chạy trên Android, phần nào gọi dịch vụ từ xa.

**2.2. Nguyên lý cần dùng:** lượng tử hóa; xử lý nhiều dòng OCR đồng thời; kết hợp KIE với luật; định tuyến cục bộ; gộp lời gọi và rút gọn prompt. Mỗi nguyên lý tối đa một đoạn ngắn. Các phương pháp không được triển khai như cắt tỉa, chưng cất hay dùng NPU chỉ cần nhắc trong một câu hoặc bỏ.

**2.3. Thiết kế đánh giá:** định nghĩa các chỉ số theo tác vụ: field/joint accuracy và p50/p95 cho OCR; WER, độ trễ và RSS cho giọng nói; số lượt gọi, token, p95 và độ đúng câu trả lời số cho chatbot. Chỉ nêu khoảng tin cậy ở những kết quả đã tính thực sự.

Giữ một bảng duy nhất nối **điểm nghẽn → kỹ thuật được chọn → chỉ số kiểm tra**. Không cần hai bảng khảo sát và lựa chọn nếu nội dung lặp nhau.

### Chương 3. Nghiên cứu và triển khai — 6 trang

Mở đầu bằng một sơ đồ quy trình tối ưu chung. Với mỗi gói, dùng cùng bốn ý: **vấn đề, cách làm, vị trí tích hợp, đánh đổi**. Không viết thuật toán giả cho cả năm gói; chỉ dùng sơ đồ hoặc đoạn mã ngắn khi nó giúp giải thích phần nhóm tự tích hợp.

| Mục | Gói kỹ thuật | Trang gợi ý |
|---|---|---:|
| 3.1 | Quy trình và nguyên tắc đo | 0,5 |
| 3.2 | KT1: lượng tử hóa mô hình; trình bày riêng kết quả OCR và voice | 1,25 |
| 3.3 | KT1b: tối ưu runtime voice trong V5C, tách khỏi tác động riêng của lượng tử hóa | 0,75 |
| 3.4 | KT2: chạy nhận dạng nhiều dòng OCR đồng thời | 0,75 |
| 3.5 | KT3: KIE lai, luật nghiệp vụ và chọn trường hóa đơn | 1 |
| 3.6 | KT4: định tuyến cục bộ và chốt an toàn cho lệnh ghi | 0,75 |
| 3.7 | KT5: đọc trước dữ kiện, gộp lượt gọi và rút gọn ngữ cảnh | 0,75 |
| 3.8 | Bảng tổng hợp kỹ thuật và vị trí mã nguồn | 0,25 |

Nếu nhóm muốn tiếp tục gọi đây là **năm gói tối ưu**, KT1 có thể gồm hai nhánh con là lượng tử hóa và runtime. Khi báo cáo kết quả, vẫn phải tách hai nhánh để không quy toàn bộ thay đổi latency/RAM của V5C cho lượng tử hóa.

### Chương 4. Thực nghiệm và đánh giá — 8 trang

**4.1. Thiết bị, dữ liệu và cách đo — 1 trang.** Gộp thiết bị và tập dữ liệu vào một bảng. Với từng phép đo ghi thiết bị, số mẫu, số lần chạy, phiên bản mô hình/app và cách tính RAM. Phân biệt RSS, PSS, RAM trung bình và RAM đỉnh.

**4.2. OCR — 3 trang.** Tách thành ba kết quả: lượng tử hóa trên bộ 454 ảnh; song song hóa trên bộ 30 ảnh; KIE lai trên bộ dữ liệu dùng để chấm KIE. Dùng một bảng kết quả gọn cho mỗi phép đo, không gộp các benchmark khác máy hoặc khác cỡ mẫu.

**4.3. Voice — 1,5 trang.** Dùng một bảng V1 FP32, V2 INT8, V5C. So sánh V1→V2 để nói về lượng tử hóa; so sánh V2→V5C để nói về runtime. Ghi WER, trung bình/p50/p95, RTF và RSS nếu bảng còn vừa trang.

**4.4. Chatbot — 1 trang.** Một bảng B0/B1 với số câu, lượt gọi, token, p95 và độ đúng. Ghi rõ đây là một lượt đo mỗi cấu hình, ba thay đổi được bật cùng lúc nên chưa thể quy kết nhân quả riêng cho từng thay đổi.

**4.5. Tổng hợp, đánh đổi và giới hạn — 1,5 trang.** Một bảng tổng hợp lợi ích và cái giá của từng gói. Nêu giới hạn dữ liệu, thiết bị, độ độc lập của tập đánh giá và những phép đo chưa chạy lại.

### Kết luận — 1 trang

Trả lời bốn câu hỏi nghiên cứu, mỗi câu một đến hai dòng. Chỉ nêu kết quả đã đo, không lặp lại toàn bộ bảng số.

### Tài liệu tham khảo — 2 trang

Giữ khoảng 8–12 nguồn học thuật/chính thức thật sự được dùng trong phần lý thuyết, cộng các hồ sơ benchmark nội bộ cần thiết. Không đưa nguồn vào danh sách nếu không trích trong nội dung.

### Phụ lục — 2 trang

Ưu tiên ma trận phiên bản/mô hình/thiết bị và một số chi tiết kết quả phụ. Chỉ giữ đoạn mã hoặc ảnh demo nếu giảng viên yêu cầu; phụ lục vẫn tính vào giới hạn 30 trang.

## Cắt hoặc gộp để giữ giới hạn

- Gộp 1.1 với 1.2; gộp hai bảng so sánh tài liệu và lựa chọn kỹ thuật thành một bảng.
- Bỏ mô tả dài về các hướng không triển khai. Phần nền tảng chỉ giải thích các kỹ thuật thực sự xuất hiện trong Chương 3.
- Chỉ giữ khoảng 5 hình chính: kiến trúc, luồng OCR/KIE, song song hóa, định tuyến chatbot và một biểu đồ kết quả. Các hình có cùng thông điệp không cần lặp.
- Gộp các bảng môi trường/dữ liệu, bảng so sánh tổng thể và bảng đánh đổi nếu trùng cột.
- Dời log theo từng ảnh, trích mã, toàn bộ confusion/error cases và bảng phụ sang hồ sơ nội bộ; chỉ đưa một vài ví dụ đại diện vào báo cáo.
- Không dành một trang riêng cho mỗi thuật toán giả. Đây là báo cáo triển khai/tối ưu hệ thống, nên mô tả luồng tích hợp và bằng chứng đo là trọng tâm.

## Những điểm cần chốt trước khi viết nội dung

1. **Tên thiết bị OCR:** benchmark 454 ảnh trong hồ sơ `real-device-ocr-454-report.md` ghi Xiaomi `220333QPG`, Android 11. Không gọi phép đo này là POCO C40; POCO C40 là benchmark voice 2.500 câu.
2. **Mẫu số OCR:** 454 là số ảnh đã chạy; 421 là số ảnh có nhãn tổng tiền; 438 là tập đủ nhãn ba trường cho joint accuracy trong lần replay sau sửa decoder. Ghi rõ tên metric và phiên bản kết quả cạnh từng mẫu số.
3. **Các phép đo OCR không gộp:** p50 13,83→4,91 giây thuộc benchmark 454 ảnh; 5,24→3,69 giây thuộc benchmark song song 30 ảnh trên Redmi Note 11; 7,16→3,70 giây thuộc demo so sánh toàn app trên 30 ảnh. Mỗi kết quả cần ghi đúng thiết bị và mục đích.
4. **Tác động lượng tử hóa voice:** V1 FP32→V2 INT8 là so sánh trực tiếp lượng tử hóa; V2→V5C còn có các tối ưu runtime. Trên Redmi, phép thử 30 câu cho 382→396 ms, tức không cho thấy voice nhanh hơn ở cấu hình đó.
5. **Chatbot:** ghi rõ một lần chạy cho mỗi cấu hình B0/B1 và ba thay đổi bật cùng lúc. Số lượt gọi/token cho thấy lượng xử lý thay đổi, không tự chứng minh mọi thay đổi đều làm câu trả lời tốt hơn.
6. **Độc lập dữ liệu:** các luật OCR được chỉnh sau khi xem lỗi của tập đánh giá phải được mô tả là giới hạn về khả năng tổng quát. Không gọi kết quả đó là kiểm chứng độc lập trên dữ liệu mới.
7. **Kiểm soát phiên bản:** trước khi chốt bảng, ghi build/commit, model hash, thiết bị và run ID. Không ghép accuracy replay sau sửa decoder với latency/PSS từ benchmark trước sửa như thể cùng một lượt chạy.


# Đối chiếu OCR Redmi Note 11 ngày 22/12/2026

[Tra cứu 35 ảnh sai tổng tiền](data/OCR_REDMI_35_DOI_CHIEU.csv). Giữ nguyên nhãn và tệp gốc của TV4. Cột PC là kết quả cũ, suy ra từ nhãn nếu ảnh được chấm đúng trong báo cáo PC.

## Tổng tiền theo nhãn gốc

| Tập | Số ảnh | Trước sửa | Phát lại sau sửa |
|---|---:|---:|---:|
| MC-OCR locked_test | 213 | 165/180 | 170/180 |
| UIT POS thuộc uit_dev | 121 | 112/121 | 116/121 |
| UIT POS thuộc uit_locked | 120 | 109/120 | 110/120 |
| Tổng | 454 | 386/421 | 396/421 |
| MC-OCR dev ngoài 454 ảnh | 942 | 734/792 | 738/792 |

33 ảnh MC-OCR khóa không có nhãn tổng dương. Trên cả 1.396 log, 1.120/1.213 tăng lên 1.134/1.213, không có mẫu đúng chuyển thành sai. Đây là kiểm tra hồi quy sau khi đã xem lỗi. Chưa đo lại toàn bộ ứng dụng trên điện thoại.

Để tái lập, lấy hai ocr_dumps.jsonl trong log_goc của GUI_TV1_OCR_454_22-12.zip. Đặt OCR_DUMPS bằng hai đường dẫn cách nhau bằng dấu phẩy, SPLIT trỏ tới bản nối artifacts/ocr_step1/split.jsonl và artifacts/ocr4/uit_gt.jsonl. Chạy `flutter test --no-pub tool/eval_fields_test.dart` với OUT riêng cho từng phiên bản. Lọc lỗi total theo split4.json và uit_pos_ids.json. Phát lại giữ nguyên chữ, tọa độ và xác suất KIE.

## Điều đã xác minh

- KIE có thể ghép số tiền của dòng kế bên vào dòng tổng trên ảnh nghiêng. Dùng phép kiểm tra tiền khách đưa trừ tiền thừa khi KIE chọn chính tiền khách đưa. Với giảm giá, chỉ ưu tiên ứng viên tổng có nhãn rõ, lớn hơn khoản giảm và không thuộc nhóm giảm giá. Sửa được 6 ca tiền khách đưa và 4 ca giảm giá trên 454 ảnh.
- Trong 25 ảnh còn lệch, 7 ảnh có số in ủng hộ app, 5 ảnh liên quan làm tròn và 13 ảnh cần xử lý khác. Riêng onrob có cả lỗi nhãn lẫn chọn nhầm bảng kê. Đề xuất dùng số cuối cùng phải thanh toán sau làm tròn khi ghi chi tiêu. Cần soát cả các ảnh đang đúng trước khi thay bộ nhãn. Không tự suy đoán chữ số bị mất.
- 35 lỗi ngày và 34 lỗi tên cửa hàng trong CSV của TV4 được phân loại tự động. 25 ngày không đọc được, 10 ngày sai ký tự. 27 tên bị nghi chọn nhầm, 7 sai ký tự. Chưa xác minh bằng mắt từng trường này. CSV 104 lỗi không bao gồm địa chỉ.
- PC đạt 392/421 theo report_kie_mcocr_locked.json và report_kie_uit_pos.json. Có 11 ca chỉ Redmi sai, 5 ca chỉ PC sai (000013, 000030, 000168, shwyh, zibrj). Đối chiếu dump autorot_int8_orig với Redmi cho thấy 16/16 cùng góc xoay, 8/16 khác số hộp chữ. Cả 11 ca chỉ Redmi sai đều tìm thấy chuỗi chữ số nhãn trong một hộp sau khi bỏ ký tự không phải số. PC dùng OpenCV, Android dùng Bitmap. Chưa tách riêng hiệu ứng nội suy, phát hiện hộp và KIE.
- Chạy song song các dòng thử trong từng hướng bằng recognizeAll, giữ thứ tự chấm điểm. Chưa có số tốc độ mới. Tệp full_ocr_kie_timing.json cũ chỉ có 100 MC-OCR và 0 UIT do data0.7 chứa MC-OCR. Script giờ đọc artifacts/ocr4/uit_train từ gói 454 và dừng nếu thiếu mẫu.

## Tính độc lập

Theo split4.json, 942 ảnh phát triển gồm 811 dev, 100 test đã xem và 31 used. 213 ảnh khóa không giao với 942 ảnh này. Mã train_layout_kie.py và log layout_kie_v2 ghi 801 MC-OCR huấn luyện, 141 xác thực và 125 UIT dev huấn luyện. SHA-256 của KIE trong app khớp layout_kie_int8_15mb.onnx. Trong 241 UIT POS có 121 ảnh thuộc tập huấn luyện KIE. 120 ảnh còn lại và 213 ảnh MC-OCR khóa có kết quả gộp 274/300 trước sửa, 280/300 sau sửa.

Theo viesvtr-quantization-report.md, nhóm từng so sánh các biến thể nhận dạng trên tập khóa để chọn mô hình. Vì vậy ngay cả tập ngoài huấn luyện KIE cũng không bảo đảm độc lập với lựa chọn mô hình. Dùng một tập mới chưa xem để báo cáo khả năng tổng quát hóa.

## Đúng đồng thời bốn trường

[Bảng đối chiếu từng hóa đơn](data/OCR_REDMI_454_BON_TRUONG.csv) dùng 1 cho đúng, 0 cho sai và để trống nếu thiếu nhãn. Cột trước là bản đã sửa tổng tiền. Cột sau bổ sung xử lý năm bị lỗi OCR, định dạng tháng/ngày rõ ràng có nhãn Date, mảnh logo độ tin cậy thấp cạnh tên rõ và số liên hệ lẫn trong địa chỉ.

| Chỉ số | Sau sửa tổng tiền | Sau sửa ba trường còn lại |
|---|---:|---:|
| Tổng tiền | 396/421 (94,06%) | 396/421 (94,06%) |
| Ngày | 395/430 (91,86%) | 405/430 (94,19%) |
| Địa chỉ | 339/394 (86,04%) | 342/394 (86,80%) |
| Tên cửa hàng chặt | 338/442 (76,47%) | 349/442 (78,96%) |
| Tên cửa hàng lỏng | 408/442 (92,31%) | 410/442 (92,76%) |
| Cả bốn, tên chặt | 238/343 (69,39%) | 256/343 (74,64%) |
| Cả bốn, tên lỏng | 254/343 (74,05%) | 266/343 (77,55%) |

343/454 ảnh có đủ bốn nhãn. Ngày và tổng phải khớp chính xác, độ tương tự địa chỉ tối thiểu 80%. Tên chặt yêu cầu tối thiểu 90%, tên lỏng yêu cầu 75% hoặc một tên chứa tên kia với chuỗi con dài ít nhất 4 ký tự sau chuẩn hóa. Công cụ tool/eval_fields_test.dart xuất all_four, all_four_lenient và per_image.

Trong 266 ảnh đạt cả bốn theo tiêu chí lỏng, MC-OCR khóa đạt 127/154, UIT POS khóa đạt 66/93 và UIT POS dev đạt 73/96. Gộp hai phần nằm ngoài huấn luyện KIE đạt 193/247 theo tiêu chí lỏng và 187/247 theo tiêu chí chặt. Đây là kết quả phát lại, không phải phép thử độc lập.

Trong 77 ảnh còn sai theo tiêu chí lỏng, 24 chỉ sai địa chỉ, 13 chỉ sai tổng, 11 chỉ sai tên, 7 chỉ sai ngày và 22 sai nhiều trường. Ưu tiên kiểm tra các dòng địa chỉ bị thiếu hoặc lẫn tên chi nhánh trên tập phát triển.

# Số liệu thực nghiệm dùng trong báo cáo Nhóm 12

Các CSV trong thư mục này lưu kết quả theo từng mẫu và bảng tổng hợp cho phần OCR và nhận dạng giọng nói trên POCO C40. Chúng chỉ chứa mã mẫu, số đo và kết quả chấm. Văn bản nhận dạng và ảnh gốc không được xuất vào đây.

## OCR

- `ocr_438_samples.csv` có 438 ảnh cho mỗi cấu hình A–F. `total_ms` gồm phát hiện dòng, nhận dạng chữ và trích xuất. `pss_mb` và `native_heap_mb` được đổi từ KiB sang MB bằng cách nhân `0,001024`.
- `ocr_438_summary.csv` là bảng tổng hợp từ các mẫu trên. p50 là trung vị của 438 giá trị, p95 được nội suy tuyến tính. `complete_3` nghĩa là có dự đoán cho cả tên cửa hàng, ngày và tổng tiền. `correct_3` nghĩa là cả ba trường đều đúng.
- A là FP32 tuần tự, B là INT8 tuần tự, C là INT8 song song, D là INT8 song song có KT3, E là FP32 song song và F là FP16 song song.
- Sáu lượt đo gốc được lưu tại `artifacts/pss_202701011340/ocrFull` và `artifacts/device_ocr_454`. Bảng này chọn cùng 438 mã ảnh có đủ nhãn từ những lượt đo đó. Mẫu đo bộ nhớ vẫn có thể chịu ảnh hưởng của những ảnh khác trong cùng lượt chạy.
- Kết quả chất lượng được chấm lại ngoại tuyến bằng `tool/eval_fields_test.dart` và `LocalReceiptRuleParser`. Bản nhãn dùng để chấm sửa tổng tiền ảnh `000053.jpg` thành số thực trả 10.500 đồng theo ảnh gốc. Quy tắc đối sánh tên cửa hàng được mô tả trong báo cáo.
- Accuracy và Recall bằng số hóa đơn đúng chia cho 438. Precision bằng số hóa đơn đúng chia cho số hóa đơn dự đoán đủ ba trường. F1 là trung bình điều hòa của Precision và Recall.

## Nhận dạng giọng nói

- `voice_2500_samples.csv` lưu thời gian, PSS, số từ chuẩn và số lỗi từ cho từng câu. Không chứa bản chép lời hay âm thanh.
- `voice_2500_summary.csv` tổng hợp 2.500 câu cho mỗi cấu hình. WER bằng tổng lỗi từ chia cho 30.775 từ chuẩn. p50 là trung vị và p95 được nội suy tuyến tính. PSS được đổi từ KiB sang MB như với OCR.
- V1 FP32 và V2 INT8 được đo lại ngày 01/01/2027 tại `artifacts/pss_202701011340`. V5C dùng lượt đo trước tại `build/voice_v1/memory/20261221_154346/full/V5C`. Ba cấu hình cùng bộ câu. Số lỗi từ được đối chiếu với các bảng chấm tại `build/voice_v1/results/20261220_222432` và lượt V5C.

Bản báo cáo sử dụng số liệu này nằm tại `report/Báo cáo Tối ưu Phần mềm - Nhóm 12.docx`.

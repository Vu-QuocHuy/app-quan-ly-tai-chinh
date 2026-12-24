# Bàn giao công việc OCR hóa đơn

Cập nhật ngày 23/12/2026. Tài liệu này dành cho agent tiếp tục phân tích và cải thiện trích xuất ba trường tổng tiền, ngày và cửa hàng trên tập 454 hóa đơn.

## Mục tiêu

Ưu tiên giá trị thực in trên hóa đơn. Khi trường không xuất hiện hoặc ảnh không đủ căn cứ, để trống thay vì đoán. Mục tiêu dự án là đạt ít nhất 93% hóa đơn đúng đồng thời tổng tiền, ngày và cửa hàng trên tập 454 ảnh.

Không thay nhãn chỉ để làm điểm số tốt hơn. Khi sửa nhãn, phải xem ảnh gốc, lưu giá trị trước/sau và lý do. Chấm riêng theo nhãn gốc và nhãn đã kiểm chứng nếu cần.

## Trạng thái dữ liệu và kết quả

- `artifacts/ocr4/ocr_benchmark_454_reviewed.zip` chứa 213 MC-OCR và 241 UIT POS. Các trường top-level `seller`, `date`, `total` đã được sửa 19 nhãn trên 15 ảnh sau khi đối chiếu ảnh.
- `artifacts/ocr4/labels454.jsonl` là split đang dùng cho benchmark cục bộ.
- `artifacts/ocr4/labels454_original.jsonl` là bản dự phòng trước các sửa nhãn.
- `docs/ai-optimization/data/OCR_454_LABEL_AUDIT.csv` ghi 19 thay đổi, giá trị cũ/mới và căn cứ.
- `docs/ai-optimization/data/OCR_454_REVIEWED.csv` là kết quả tương ứng với bộ nhãn đã rà.
- 454 là tổng số ảnh, nhưng chỉ 396 có đủ ba nhãn để chấm exact joint accuracy.

Mốc tốt nhất trên nhãn đã rà là 360/396 = 90,91% lenient joint accuracy. Strict joint là 298/396 = 75,25%. Lenient seller chấp nhận tương đồng/chuỗi con theo `tool/eval_fields_test.dart`. Trên 93% cần ít nhất 369/396 ảnh đúng cả ba trường, tức cải thiện tối thiểu 9 ảnh so với mốc 360.

Kết quả `artifacts/ocr4/evidence454.json` được chạy trong lượt phân tích mới nhất với một thay đổi chẩn đoán bổ sung. Dùng trường `total_evidence` để biết bộ trích xuất dựa vào KIE hay luật. Đừng dùng file này làm mốc chất lượng, vì phép thử nhận dạng mềm nhãn `thanhtoan` tạm thời làm điểm giảm xuống 90,40%. Mã thử nghiệm đó đã được gỡ.

## Code chính và phạm vi

- `lib/features/ingestion/domain/receipt_field_extractor.dart`
  - `_extractWithKieHybrid` chọn ứng viên KIE cho tổng, cộng điểm theo `TOTAL_KEY`, từ khóa và nhãn gần đó.
  - `_extractTotal` ghép nhãn với số qua `_matchRows` và `_linkAmount`, rồi chấm điểm nhãn tổng, tổng phụ, tiền khách đưa, tiền thừa, giảm giá và VAT.
  - Nguồn lỗi đang điều tra là KIE thắng ứng viên sai, cộng với OCR làm méo nhãn khiến parser luật không tạo được liên kết nhãn-số hữu ích.
- `tool/eval_fields_test.dart` hiện ghi `total_evidence` vào từng dòng của kết quả benchmark. Đây là thay đổi chẩn đoán còn giữ lại.
- Có caller production của `ReceiptFieldExtractor` trong `lib/features/ingestion/domain/local_receipt_rule_parser.dart`, cùng các bài test trong `test/features/ingestion/`.

Workspace có nhiều thay đổi chưa commit từ các việc OCR và voice trước đó. Không revert file hoặc dọn workspace rộng. Chỉ chỉnh phần cần cho nhiệm vụ này.

## Các ca đã xem

1. `000194.jpg`, The Coffee House.
   - Ảnh có Thành tiền 38.000, Giảm giá 3.000, Thanh toán 35.000, khách đưa 50.000, tiền thừa 2.500.
   - OCR có riêng box “Giảm giá” và `3 000`, box “hani Toấm” (OCR méo của Thanh toán) và `35000`.
   - KIE trả 3.000 với `p_val=0.75`, trong khi dòng phải trả bị OCR méo nên điểm KIE cho 35.000 thấp hơn. Kết quả hiện sai là 3.000.
2. `000214.jpg`.
   - Tổng hàng 65.000, giảm 13.000, voucher 0, Tiền phải trả 52.000. Hiện đúng 52.000 sau một sửa trước đó.
3. `000083.jpg`.
   - Tổng hàng 784.000, VAT 78.400, tổng sau VAT 862.400. Mốc reviewed cũ chọn 784.000, cần kiểm tra lại kết quả sau các thay đổi khác.
4. `000180.jpg`.
   - Nhãn ngày 19/11/2020; kết quả 18/11/2020. Có vẻ OCR đọc nhầm ngày, cần xem crop rõ hơn trước khi chỉnh parser hoặc nhãn.
5. Các kết quả ở `artifacts/ocr4/evidence454.json` có trường `total_evidence`, hữu ích để phân nhóm ca KIE và luật.

## Thử nghiệm đã làm và kết luận

- Loại cứng mọi ứng viên KIE có box cùng hàng với discount/VAT. Accuracy rơi xuống 84,34%, do ghép hàng quá rộng và loại nhầm giá trị thật. Đã bỏ.
- Mở rộng fuzzy matching cho nhãn `thanhtoan` lên hai lỗi ký tự. Accuracy 90,40%, có ca “THANH CONG” bị nhận thành tổng; không sửa được `000194`. Đã bỏ.
- Bộ test receipt field extractor và hybrid KIE chạy đạt trước lúc thử nghiệm hai hướng trên. Sau khi gỡ fuzzy, test chưa chạy lại trong bước cuối cùng. Chạy lại trước khi kết thúc việc.

## Cách benchmark cục bộ

Từ root repo:

```bash
OCR_DUMPS=/tmp/rmc.jsonl,/tmp/ruit.jsonl \\
SPLIT=artifacts/ocr4/labels454.jsonl \\
OUT=artifacts/ocr4/next_run.json \\
flutter test --no-pub tool/eval_fields_test.dart --reporter expanded
```

`/tmp/rmc.jsonl` và `/tmp/ruit.jsonl` là OCR dumps đã cache trong môi trường này. Nếu chúng không còn, benchmark cần tái tạo dump từ pipeline đã sinh chúng. Không benchmark chỉ một phần rồi gọi là 454.

Chạy regression tests:

```bash
flutter test --no-pub test/features/ingestion/receipt_field_extractor_test.dart test/features/ingestion/receipt_kie_hybrid_decoder_test.dart --reporter expanded
```

## Bước tiếp theo khuyến nghị

1. Dùng `evidence454.json` và OCR boxes tại `/tmp/rmc.jsonl`, `/tmp/ruit.jsonl` để ghi bảng chẩn đoán cho tất cả ca total sai. Mỗi hàng nên có GT, prediction, evidence, OCR text, tọa độ, `kieProbs`, parser kind và box nhãn/giá trị gần nhất.
2. Với `000194`, instrument `_extractTotal` để log các `links`, `labelledDiscounts`, `cands` và KIE best candidate ngay trước arbitration. Chưa biết chính xác vì sao fallback không ghi đè KIE, vì `totalEvidence` hiện tại chỉ nêu KIE khi KIE thắng.
3. Tạo test tổng hợp với bố cục y tương tự ảnh thật: discount và amount cùng hàng, payable và amount ở hàng tiếp, tender/change sau đó. Test cả OCR méo `Thanh toán` và trường hợp KIE p cao cho discount.
4. Chỉ áp dụng heuristic nếu cải thiện joint accuracy trên 454 và không gây regressions trên các họ mẫu discount/VAT/cash.
5. Sau khi sửa total, làm tương tự cho các lỗi ngày và seller còn lại. Không tối ưu riêng tổng tiền vì mục tiêu là cả ba trường.

## Quy tắc đánh giá

- Không tính trường không có nhãn là đúng; báo mẫu số cho từng trường và joint.
- Giữ nguyên ảnh/JSONL nguồn của split. Bản nhãn rà phải có audit log và backup.
- Báo cả exact và seller lenient.
- Không đưa số từ dev subset thay cho 454.
- Chưa cần chạy thiết bị thật cho thay đổi parser Dart. Chỉ chạy device benchmark nếu cần đánh giá pipeline OCR Android hoặc latency.

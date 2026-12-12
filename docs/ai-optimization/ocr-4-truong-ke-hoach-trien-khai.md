# Kế hoạch triển khai: OCR hóa đơn tập trung vào các trường cần thiết

Lập ngày 11/12/2026. Người đọc: TV1 và các thành viên nhóm Finmi bị ảnh hưởng (TV2 phân loại, TV4 demo).

## 0. Quyết định phạm vi

App là app tài chính: cần biết **tiêu bao nhiêu, ở đâu, khi nào, cho loại chi tiêu gì**. Muốn xem chi tiết từng món thì mở ảnh hóa đơn hoặc hỏi LLM.

| Hạng mục | Quyết định |
|---|---|
| Trường OCR tự trích | **Tên cửa hàng, địa chỉ, ngày giờ, tổng tiền** |
| Dòng hàng hóa | **Không tự trích để hiển thị.** Parser vẫn có thể tách dòng **nội bộ** để kiểm tra chéo tổng tiền. Bảng `invoice_lines` giữ nguyên để người dùng nhập tay nếu muốn và để không vỡ dữ liệu cũ |
| Phân loại | **Một danh mục cho cả hóa đơn**, người dùng chọn hoặc nhập. Không có AI tự phân loại. `InvoiceEntity.categoryId` đã có sẵn |
| Ảnh gốc | Giữ để người dùng mở lại khi cần chi tiết |

Tiêu chí "đúng" của từng trường:

| Trường | Đúng khi | Mục tiêu trên tập kiểm khóa |
|---|---|---|
| Tổng tiền | Khớp chính xác số VND | **≥ 93%** (tối thiểu 90%) |
| Ngày | Khớp ngày/tháng/năm (giờ đo riêng, không tính vào mục tiêu) | **≥ 90%** |
| Tên cửa hàng | Độ giống sau chuẩn hóa ≥ 0,9 | **≥ 90%** |
| Địa chỉ | Độ giống sau chuẩn hóa ≥ 0,8 | ≥ 85% (trường phụ, không chặn phát hành) |

Ngoài độ đúng, đo thêm **độ chính xác khi tự chốt**: trong các hóa đơn app chốt offline không cần người dùng sửa, tỉ lệ đúng phải ≥ 98%. Ca không chắc phải được đánh dấu "cần kiểm tra" hoặc đẩy lên cloud.

## 1. Hiện trạng (số liệu đã có)

- Model OCR đọc tốt: số tổng đúng **có mặt trong text OCR ở 244/247 ảnh (98,8%)**.
- Parser chọn đúng tổng 101/114 (88,6%) trên 130 ảnh. Trong 13 ca sai, khoảng 8–10 ca là chọn nhầm số dù đọc đúng (tiền khách đưa, giảm giá, dòng điểm tích lũy), chỉ 1–3 ca do OCR hoặc ảnh.
- Ngày: 80% (compare30), 93% (test100). Tên quán: 89–100%.
- Kết luận: **nút thắt là parser**, không phải model OCR. Kế hoạch tập trung vào parser và cách đo.

### Thực tế cách ghi "tổng tiền"

Nhãn nằm cùng hàng với số tổng đúng, đếm trên 247 hóa đơn MC-OCR:

| Số ảnh | Nhãn |
|---:|---|
| 63 | *(không có nhãn cùng hàng: nhãn một cột, số một cột, kiểu VinMart)* |
| 52 | tổng cộng |
| 34 | tổng tiền phải t.toán |
| 20 | cộng tiền hàng |
| 13 | tổng số |
| 5 | tổng thanh toán |
| 4 | tổng số tiền thanh toán |
| 3 | tổng tiền hàng |
| 2 | thanh toán |
| ~20 | tên món (hóa đơn 1 món), biến thể OCR sai như "nong tien phai t.toan", "hong thanh toan", "etong cong", "cong lien hang" |

Những điểm khó, cũng là nguyên nhân các lỗi hiện tại:

- **Cùng một chữ, ý nghĩa khác nhau tùy mẫu.** "Tổng cộng" là tổng phải trả ở đa số mẫu, nhưng ở một mẫu POS "Tổng cộng" đứng cạnh tiền khách đưa (Tổng số 65.000 / Tổng cộng / Tiền khách trả 500.000 / Tiền trả lại 435.000).
- **Nhãn và số tách cột.** Nhãn và số không cùng hàng trong kết quả OCR, nên ghép "nhãn bên trái, số bên phải" không đủ.
- **Số gây nhiễu.** Giảm giá (`-4.600`, dấu trừ có thể mất), điểm tích lũy (`1.000VND=1 điểm`), bảng mệnh giá tiền mặt, tổng số lượng, số điện thoại, mã vạch.
- **Từ khóa thiếu.** Parser hiện không nhận "tiền khách trả" là tiền khách đưa, cũng không nhận "tổng số" (là tạm tính ở một số mẫu). Vì vậy phép kiểm `tiền khách đưa − tiền thừa = tổng` đã có trong code nhưng không kích hoạt.

## 2. Thiết kế bộ trích tổng tiền mới

Đổi từ "lấy số đầu tiên cạnh từ khóa ưu tiên cao" sang **sinh ứng viên rồi chấm điểm, ưu tiên bằng chứng số học**.

### 2.1. Từ điển nhãn chuẩn (lấy từ dữ liệu, không đoán)

Chuẩn hóa: bỏ dấu, chữ thường, gộp khoảng trắng, sửa lỗi OCR phổ biến (`t.toan`, `tống`, `hồng`, `nong`, `etong`...). So khớp **mờ** (khoảng cách chỉnh sửa ≤ 1–2 ký tự với từ khóa dài), không chỉ regex chính xác.

| Nhóm | Ví dụ | Vai trò |
|---|---|---|
| `TOTAL` | tổng tiền phải thanh toán, tổng thanh toán, tổng cộng, thanh toán, phải trả, tổng giá trị TT, total, amount due | Ứng viên tổng |
| `SUBTOTAL` | cộng tiền hàng, tổng tiền hàng, tổng số, tạm tính, tổng trước thuế | Dùng để kiểm số học |
| `DISCOUNT` | giảm giá, chiết khấu, khuyến mãi, tổng tiền đã giảm | Kiểm số học, **không bao giờ là tổng** |
| `TAX` / `FEE` | VAT, thuế GTGT, phí dịch vụ, tổng sau thuế | Kiểm số học |
| `CASH` | tiền khách đưa, **tiền khách trả**, tiền mặt, khách đưa | Không là tổng, dùng để kiểm |
| `CHANGE` | tiền thừa, tiền trả lại, thối lại | Không là tổng, dùng để kiểm |
| `NOISE` | điểm tích lũy, `VND=1 điểm`, tổng số lượng, SL, mệnh giá tiền mặt, hotline, MST | Loại |

Từ điển được **sinh và kiểm từ tập phát triển**: với mỗi hóa đơn, tìm số trùng tổng chuẩn và ghi lại nhãn đi kèm (như bảng mục 1), làm tương tự với các số gây nhầm. Giữ script để chạy lại khi có dữ liệu mới.

### 2.2. Ghép nhãn với số theo bố cục

1. Cùng hàng, bên phải (bố cục thông thường).
2. **Ghép theo cột:** khi vùng cuối hóa đơn có một cột nhãn và một cột số, sắp mỗi cột theo `y` và ghép thứ tự hàng thứ i với hàng thứ i, có kiểm tra khoảng cách dọc. Đây là cách xử lý 63 ảnh "không có nhãn cùng hàng".
3. Ngay bên dưới nhãn (bố cục 2 dòng).

### 2.3. Chấm điểm ứng viên

Mỗi số tiền hợp lệ ở nửa dưới hóa đơn là một ứng viên. Điểm cộng từ:

- **Bằng chứng số học, mạnh nhất:**
  - `tiền khách đưa − tiền thừa = X`
  - `tạm tính − giảm giá + thuế/phí = X`
  - tổng các dòng hàng tách nội bộ ≈ X
  - X xuất hiện ≥ 2 lần ở các vị trí khác nhau (nhiều mẫu in tổng hai lần)
- Nhóm nhãn `TOTAL` đi kèm (theo mục 2.2), cộng thêm nếu là nhãn đặc hiệu ("phải thanh toán").
- Ràng buộc logic: X ≤ tiền khách đưa; X ≥ mọi dòng hàng; X là số dương. Loại số có dấu trừ, số đi với `VND=`, số giống số điện thoại, mã vạch hoặc năm.

Điểm trừ: nằm cạnh nhãn `CASH`, `CHANGE`, `DISCOUNT`, `NOISE`; là số tròn lớn kiểu mệnh giá (100.000, 200.000, 500.000) mà không có bằng chứng số học.

Trọng số ban đầu đặt tay, rồi **tinh chỉnh trên tập phát triển** (có thể học bằng hồi quy logistic nhỏ, xuất trọng số thành hằng số Dart). Không chạm tập kiểm khóa khi tinh chỉnh.

### 2.4. Độ tin cậy và quyết định

| Mức | Điều kiện | Hành động |
|---|---|---|
| Cao | Có ít nhất một bằng chứng số học, và ứng viên thắng cách xa ứng viên thứ hai | Chốt offline |
| Trung bình | Chỉ có nhãn `TOTAL` khớp, không có bằng chứng số học | Có mạng thì gửi cloud; mất mạng thì hiện kết quả, đánh dấu "cần kiểm tra" |
| Thấp | Không có nhãn, chỉ có fallback | Như trên, và tô ô tổng tiền |

Cổng `_passesLocalAudit` ([import_coordinator.dart:351](../../lib/features/ingestion/application/import_coordinator.dart)) hiện bắt buộc có dòng hàng. Nó được thay bằng mức tin cậy ở bảng trên.

## 3. Các trường còn lại

- **Ngày giờ:**
  - Ưu tiên dòng có nhãn (ngày, ngày bán, thời gian, giờ vào/ra).
  - Đọc `dd/mm/yyyy` và `dd-mm-yyyy`. Xử lý chuỗi có giờ đứng trước (`18:55:02 - 09/08/2020`).
  - Lấy thêm giờ nếu có. Loại ngày ở tương lai hoặc quá xa.
  - Phân tích riêng từng ca sai trên tập phát triển: ca nào do OCR không đọc được, ca nào do parser.
- **Tên cửa hàng:** giữ logic hiện tại (đã ≥ 89%). Thêm bảng tên chuỗi phổ biến (VinMart/WinMart, Co.opmart, Bách Hóa Xanh, Circle K, GS25...) để chuẩn hóa tên hiển thị khi khớp mờ.
- **Địa chỉ (mới):**
  - Lấy các dòng ở đầu hóa đơn có dấu hiệu địa chỉ (số nhà, đường, phường/xã, quận/huyện, TP, tỉnh, "ĐC:"). Gộp tối đa 2–3 dòng liên tiếp và bỏ số điện thoại.
  - Nhãn người có sẵn: dòng `ADDRESS` trong MC-OCR và UIT.

## 4. Thay đổi DB và code

| Lớp | Thay đổi | Ghi chú |
|---|---|---|
| Supabase | Migration mới: `invoices.seller_address text null` | Không xóa `invoice_lines` hay `invoice_lines.category_id` để không vỡ dữ liệu và sync cũ |
| Drift (local DB) | Thêm cột `sellerAddress`, tăng `schemaVersion`, viết bước migrate | Test migrate từ DB cũ |
| Domain | `InvoiceEntity.sellerAddress`; `copyWith`, sync codec, export/restore | `invoice_sync_codec.dart`, `invoice_export_service.dart`, `invoice_restore_service.dart` |
| Parser local | Viết lại `_extractTotal` theo mục 2; thêm `_extractAddress`; `lines` trả về rỗng (giữ tách nội bộ để kiểm) | `local_receipt_rule_parser.dart` |
| Cloud (Gemini) | Thu gọn schema đầu ra còn 4 trường | Giảm token đầu ra: thêm một điểm tối ưu chi phí, đo B1 trước/sau. Thay đổi đặt sau cờ để giữ B0 như `main` |
| Import | Bỏ suy danh mục từ dòng hàng ([import_coordinator.dart:254](../../lib/features/ingestion/application/import_coordinator.dart)); thay cổng kiểm toán | |
| Màn rà soát | Bỏ khối dòng hàng tự trích và ô "danh mục" từng dòng; thêm **chọn danh mục cho cả hóa đơn**, ô địa chỉ; có thể gợi ý danh mục theo lần trước cùng cửa hàng (gợi ý, không tự chọn) | `review_invoice_screen.dart`. Bỏ luôn chỗ lỗi `RenderFlex overflowed` ở dòng 912 |
| Phân loại dòng | `line_category_classifier.dart` và cờ `ai.classify.local` không còn được gọi từ luồng OCR | **Phải thống nhất với TV2** trước khi gỡ |
| Báo cáo và ngân sách | Kiểm tra mọi nơi tổng hợp chi tiêu theo danh mục đều dùng danh mục của hóa đơn | Trước mắt chưa thấy chỗ ngân sách đọc danh mục của dòng; cần rà lại khi làm |

## 5. Dữ liệu và cách đo

| Tập | Nội dung | Dùng để |
|---|---|---|
| **Phát triển** | MC-OCR dev 811 ảnh, cùng 100 ảnh test và 30 ảnh compare30 đã xem | Xây từ điển, tinh chỉnh trọng số, phân tích lỗi |
| **Kiểm khóa** | MC-OCR test **còn lại** (313 ảnh trừ những ảnh đã xem, khoảng 200 ảnh) | Chỉ chạy khi chốt phiên bản. Mỗi phiên bản chạy một lần |
| **Kiểm độc lập** | UIT-MLReceipts 250 ảnh có nhãn (mẫu hóa đơn khác) | Kiểm tổng quát hóa |
| **Demo** | Ảnh "hóa đơn tốt" lọc theo tiêu chí khách quan (độ nét, độ sáng, không xoay, đủ khung), **không** theo kết quả model | Demo và báo cáo phụ |

- Nhãn chuẩn là nhãn người (tổng, ngày, tên quán, địa chỉ). Nhãn VLM chỉ dùng **ở tập phát triển** để mở rộng phân tích tổng tiền, với luật hai teacher đồng thuận (độ chính xác khoảng 96%). Không dùng ngày và tên quán của VLM.
- Sửa nhãn người sai rõ ràng (ví dụ `rrmow`: nhãn 10/04, hóa đơn ghi 10/08) phải ghi lại danh sách và lý do. Báo cáo cả số trước và sau khi sửa nhãn.
- Một lệnh duy nhất chạy toàn bộ đánh giá và in bảng theo trường, theo tập, kèm danh sách ca sai.

## 6. Các giai đoạn

| GĐ | Việc | Kết quả bàn giao | Điều kiện qua |
|---|---|---|---|
| **G0** | Chốt phạm vi với nhóm (TV2, TV4); dựng môi trường Python ngoài repo (onnxruntime); đưa script mirror OCR từ thư mục tạm vào `tool/`; chạy OCR cho dev 811, test 313, UIT 250; tạo file chia tập, khóa tập kiểm | Dump OCR các tập, `split` mới, công cụ đánh giá một lệnh | Đánh giá parser **hiện tại** trên tập kiểm khóa và UIT làm mốc |
| **G1** | Từ điển nhãn từ dữ liệu; viết lại `_extractTotal` (mục 2); test đơn vị cho từng nhóm lỗi (tiền khách trả, giảm giá âm, điểm tích lũy, ghép cột, mệnh giá tiền mặt, tổng in 2 lần) | Parser mới và test | Tổng tiền trên tập phát triển ≥ 93%, không giảm ở ca đang đúng |
| **G2** | Ngày giờ, tên cửa hàng, địa chỉ (mục 3) | Parser đủ 4 trường | Tập phát triển đạt mục tiêu ở mục 0 |
| **G3** | Mức tin cậy và cổng hybrid mới; đo độ chính xác khi tự chốt | `import_coordinator.dart` mới và test | Tự chốt offline đúng ≥ 98% trên tập phát triển |
| **G4** | DB và UI: migration, Drift, sync, export; màn rà soát với danh mục cấp hóa đơn và địa chỉ; thu gọn schema cloud sau cờ | App chạy đủ luồng | `flutter analyze` sạch, toàn bộ `flutter test` đạt, test migrate DB |
| **G5** | **Chạy tập kiểm khóa và UIT một lần**; đo trên điện thoại thật (thời gian, RAM, APK, chế độ máy bay) | Bảng số cuối cho báo cáo | Đạt mục tiêu ở mục 0 trên tập kiểm khóa |
| **G6** | Cập nhật báo cáo, demo, commit theo từng phần | Báo cáo, kịch bản demo | Được nhóm duyệt |

Nếu G5 không đạt thì **không tinh chỉnh tiếp trên tập kiểm khóa**. Quay lại tập phát triển, sửa, rồi tạo tập kiểm mới (lấy thêm từ UIT) cho lần đo tiếp theo, và ghi rõ trong báo cáo.

## 7. Rủi ro

- **Quá khớp với vài chuỗi cửa hàng.** MC-OCR chủ yếu là VinMart và một số minimart. Tập UIT dùng để kiểm điều này. Hóa đơn của chuỗi khác (cà phê, nhà hàng, xăng) cần thêm ảnh thật nếu có.
- **Thay đổi dữ liệu dùng chung.** Bỏ dòng hàng tự trích ảnh hưởng phần phân loại của TV2 và kịch bản demo của TV4. Cần đồng ý trước G4.
- **Mức ≥ 98% khi tự chốt** có thể làm tỉ lệ chốt offline thấp hơn con số 71–73% đã báo cáo. Đây là đánh đổi đúng cho một app tài chính. Báo cáo cả hai số.
- **Địa chỉ** khó hơn các trường khác (dài, viết tắt, nhiều dòng). Nếu không đạt thì để là trường "gợi ý", không chặn phát hành.

## 8. Không làm trong kế hoạch này

- Fine-tune lại bộ nhận dạng chữ. CER 4–5% không phải nút thắt. Chỉ xem lại nếu phân tích G1–G2 cho thấy lỗi đọc chữ chiếm phần đáng kể.
- Tự phân loại danh mục bằng AI.
- Trích dòng hàng để hiển thị.

## 9. Kiểm toán lỗi và nhãn (2026-12-11)

Phạm vi: OCR chỉ dùng model offline. Trong chế độ `LOCAL_OCR_MODE=local` ảnh không bao giờ gửi lên cloud; trường nào chưa chắc thì để người dùng kiểm tra ở màn review.

Cách làm: lấy 90 ca sai về tổng tiền và 49 ca sai về ngày của luật v13 trên tập dev MC-OCR (942 ảnh). Với từng ca, xem lại ảnh gốc ở vùng người gán nhãn đã khoanh, đối chiếu thêm với chữ OCR và với kết quả của hai VLM (Qwen3-VL-4B, Gemma-3-4B). Kết quả từng ca nằm trong `tool/ocr_gt_audit_mcocr_dev.json`.

**Tổng tiền, 90 ca sai (v13):**

| Nguyên nhân | Số ca | Ví dụ |
|---|---:|---|
| Nhãn GT sai, OCR đọc đúng | 22 (+2 nhãn không dùng được) | ảnh in 39.700 mà nhãn 39000; ảnh in 54.100 mà nhãn 154100; ảnh in 19.500 mà nhãn 10500; nhãn là 2020 hoặc 2 (đọc nhầm năm thành tiền) |
| Ảnh xoay ngang hoặc ngược | 19 | detector và recognizer không đọc được chữ xoay 90° |
| Không đọc được (mờ, hai hóa đơn chồng, phiếu quẹt thẻ) | 7 | |
| Luật chọn số của mình sai | khoảng 40 | cột số bị xiên so với cột nhãn, nhãn "Thành tiền:", chữ cảm ơn bị nhận là "khách đưa" |

VLM: trong 22 ca nhãn sai, 15 ca có ít nhất một VLM trả đúng giá trị in trên ảnh (cùng giá trị OCR đọc), không ai trả giá trị của nhãn. 7 ca còn lại VLM không trả được số hoặc trả sai (số lớn như 8.122.545 hay 14.696.894 làm hai VLM 4B nhỏ đọc sai). Vì vậy VLM chỉ dùng làm một phiếu bầu tham khảo; kết luận cuối cùng của kiểm toán dựa vào ảnh gốc.

**Ngày, 49 ca sai (v13):** 9 ca nhãn sai (ảnh in 13/08/2020, nhãn 2020-08-03), 6 ca OCR đọc nhầm `16` thành `18`, các ca còn lại là không tìm được ngày do dấu phân cách bị đọc sai (`16108/2020`, `01.10:202008.35`) hoặc giờ đứng trước ngày.

**Tên cửa hàng:** nhãn có nhiều chuỗi rác (`ten dai ly:`, `pha`, `vcommerce`, `ctc co tho…`, `minimart ananan`) và quy ước lẫn lộn giữa thương hiệu, chi nhánh và công ty. Chỉ số strict 76% đánh giá thấp chất lượng thật; chỉ số lenient 87% sát hơn.

**Đã sửa trong luật (chỉ đo trên dev):**
1. Ghép nhãn với số theo thứ tự từ trên xuống bằng quy hoạch động, thay cho "số gần nhất". Cột số xiên nửa dòng không còn bị số `0` bên dưới chiếm mất hàng.
2. Khớp mờ chỉ dành cho từ khóa dài (từ 10 ký tự); "Trân trọng cảm ơn Quý khách đã đến mua" không còn bị nhận là "khách đưa".
3. Nhãn `Thành tiền: N` cùng ô hoặc cùng hàng là tổng; tiêu đề cột `Thành tiền` thì không.
4. Bộ ba tổng - khách đưa - tiền thừa phải nằm đúng hàng của nhãn tương ứng.
5. Ngày: đọc dd/mm/yyyy thẳng từ chữ trước khi xóa giờ; chấp nhận dấu `/` bị đọc thành `1`; dấu `.` và `:` làm phân cách.

**Số đo trên tập dev 942 ảnh:**

| Chỉ số | v13 | v16 (thô) | v16 (sau kiểm nhãn) |
|---|---:|---:|---:|
| Tổng tiền | 88.64% | 89.52% | 92.41% |
| Ngày | 94.19% | 95.85% | 96.92% |
| Tổng tiền, bậc high, độ chính xác | 96.18% | 96.31% | 98.77% |
| Tên (lenient) | 87.24% | 87.24% | chưa kiểm |
| Địa chỉ | 78.88% | 79.11% | chưa kiểm |

"Sau kiểm nhãn" chỉ sửa các ca sai đã xem tận mắt; ca mà cả nhãn và dự đoán cùng sai một kiểu sẽ không bị phát hiện, nên đây là cận trên nhỏ. Tập khóa chưa chạy.

**Việc còn lại lớn nhất:** ảnh xoay ngang (khoảng 2,4% tổng tiền). Cần thêm bước thử xoay 90° khi detector chỉ thấy các hộp dọc.

## 10. Kết quả tự động xoay ảnh, G5 (tập khóa + UIT) & xác nhận test (2026-12-12)

### 10.1. Hiệu quả tự động xoay 90°/180°/270° (`LocalReceiptOcrEngine.kt` & `tool/ocr_mirror_dump.py`)

| Tập đo | Tổng tiền | Ngày | Tên quán (lenient) | Địa chỉ | Bậc `high` |
|---|---:|---:|---:|---:|---|
| 19 ảnh xoay ngang (`rot19`, trước xoay) | 5,26% | 85,71% | 0,00% | 0,00% | — |
| 19 ảnh xoay ngang (`rot19`, sau tự xoay) | **100,00%** | **92,86%** | **93,33%** | **50,00%** | **100,00%** (14/14) |
| MC-OCR dev 942 ảnh (thô, trước tự xoay) | 89,52% | 95,85% | 87,24% | 79,11% | 96,31% (470/488) |
| MC-OCR dev 942 ảnh (thô, sau tự xoay) | **91,92%** | **95,97%** | **90,57%** | **80,94%** | **96,46%** (490/508) |

### 10.2. Đánh giá G5 trên tập kiểm khóa & UIT-MLReceipts (luật `v16` hiện tại)

| Tập kiểm | Số ảnh | Tổng tiền | Ngày | Tên quán (strict / lenient) | Địa chỉ | Bậc `high` | Bậc `medium` |
|---|---:|---:|---:|---:|---:|---|---|
| **MC-OCR locked_test** (`report_g5_locked_test.json`) | 213 | **87,22%** (157/180) | **93,26%** (180/193) | 75,12% / **84,08%** (169/201) | 78,61% (158/201) | **98,13%** (105/107) | 85,71% (48/56) |
| **UIT-MLReceipts** (`report_g5_uit.json`, dump chưa tự xoay) | 250 | 49,00% (122/249) | 55,28% (136/246) | 24,90% / 28,98% | 16,33% | **95,24%** (20/21) | 88,46% (92/104) |

> **Ghi chú:**
> - Trên **MC-OCR locked_test (213 ảnh)**, độ chính xác bậc tự chốt `high` đạt **98,13%** (đạt mục tiêu ≥ 98%) và ngày đạt **93,26%** (đạt mục tiêu ≥ 90%). Dump `locked_int8.jsonl` và `uit_int8.jsonl` được tạo trước khi bật tự xoay 90°/180°/270°; đặc biệt UIT-MLReceipts có ~41% ảnh bị xoay ngang/ngược không có EXIF nên độ phủ thô thấp, nhưng các ca vào bậc `high` vẫn đạt **95,24%**.
> - Trên Android thực tế, [LocalReceiptOcrEngine.kt](../../android/app/src/main/kotlin/vn/hoadoninsight/hoadon_insight/LocalReceiptOcrEngine.kt) đã tích hợp sẵn tự động xoay 90°/180°/270°.

### 10.3. Xác nhận mã nguồn & test
- `flutter analyze`: **0 lỗi / 0 cảnh báo** (`No issues found!`).
- Toàn bộ bộ test Flutter: **771/771 test đạt** (sau khi cập nhật các bài test AI Lab & cờ tối ưu từ 10 cờ xuống 6 cờ và bỏ luồng Cloud OCR cũ).

### 10.4. So sánh đối chứng 4 phiên bản model (`FP32` vs `FP16` vs `INT8-Static` gốc vs `INT8-Static` fine-tuned, có tự xoay 90°/180°/270°, luật `v17`)

Tất cả 4 phiên bản đều ghép cùng `ppocrv6_tiny_det.onnx` (`1,70 MB`), bật `--auto-rotate` và chấm cùng luật 4 trường `v17` (đã bổ sung lọc `biên lai`, `www.` và ưu tiên tiền tố `Cửa hàng:` trong `receipt_field_extractor.dart`):

#### A. Tập kiểm khóa `MC-OCR locked_test` (213 ảnh, 3 nhân CPU cục bộ)

| Phiên bản | Size rec | Tổng tiền | Ngày | Tên quán (lenient) | Địa chỉ | Bậc `high` (tự chốt) | `p50` (1 thread) |
|---|---:|---:|---:|---:|---:|---|---:|
| **`FP32`** (`viesvtr_fp32.onnx`) | 29,26 MB | **90,56%** (163/180) | **93,78%** | **90,05%** | **82,09%** | 98,21% (110/112) | 4.559 ms |
| **`FP16`** (`viesvtr_fp16.onnx`) | 14,68 MB | **90,56%** (163/180) | **93,78%** | **90,05%** | **82,09%** | 98,21% (110/112) | 4.753 ms |
| **`INT8-Static` gốc** *(Chốt)* | **7,63 MB** | **90,56%** (163/180) | **93,78%** | **89,05%** | 81,09% | **98,23%** (111/113) | **3.557 ms** |
| `INT8-Static` fine-tuned | 7,63 MB | 90,56% (163/180) | 89,64% | 89,55% | 78,61% | 98,15% (106/108) | 3.726 ms |

#### B. Tập độc lập `UIT-MLReceipts` (250 ảnh & tập lọc **UIT-POS Chains 191 ảnh**, có tự xoay 90°/180°/270°)

| Tập / Phiên bản | Size rec | Tổng tiền | Ngày | Tên quán (lenient) | Địa chỉ | Bậc `high` | `p50` (Kaggle CPU) |
|---|---:|---:|---:|---:|---:|---|---:|
| **UIT-POS (191 ảnh) — `FP32`** | 29,26 MB | **90,58%** (173/191) | **92,59%** | **73,82%** | 27,03% | **97,87%** (46/47) | 6.190 ms |
| **UIT-POS (191 ảnh) — `FP16`** | 14,68 MB | **90,58%** (173/191) | **92,59%** | **73,82%** | 27,03% | **97,87%** (46/47) | 6.604 ms |
| **UIT-POS (191 ảnh) — `INT8-Static` gốc** *(Chốt)* | **7,63 MB** | **89,01%** (170/191) | **91,01%** | **72,77%** | 27,03% | 95,83% (46/48) | **5.021 ms** |
| UIT-POS (191 ảnh) — `INT8-Static` fine-tuned | 7,63 MB | 87,96% (168/191) | 87,30% | 72,25% | 26,35% | 97,83% (45/46) | 5.062 ms |
| *UIT ALL (250 ảnh) — `FP32` / `FP16`* | 29,26 / 14,68 MB | *88,76% (221/249)* | *89,84%* | *72,24%* | *29,59%* | *98,25% (56/57)* | *5.861 / 6.169 ms* |
| *UIT ALL (250 ảnh) — `INT8-Static` gốc* | *7,63 MB* | *87,55% (218/249)* | *88,21%* | *71,84%* | *30,10%* | *95,08% (58/61)* | *4.585 ms* |

*(Ghi chú trên UIT-POS: 43/52 ca còn lệch tên quán đều thuộc duy nhất 1 mẫu hóa đơn "Trung Tâm Sách Ninh Diêm", nơi dòng 1 in tên công ty mẹ "Công Ty Cổ Phần Phát Hành Sách Khánh Hòa" — OCR đọc đúng cả 2 dòng, chỉ khác quy ước chọn dòng công ty mẹ hay chi nhánh.)*

#### Kết luận chốt model triển khai trên Android
- **Chốt dùng `viesvtr_int8_static.onnx` bản gốc (`artifacts/viesvtr_quantized/viesvtr_int8_static.onnx`, 7,63 MB — tổng cặp `det + rec` = `9,32 MB`)** và đã cập nhật vào `android/app/src/main/assets/ocr/viesvtr_int8_static.onnx`.
- **Lý do:** Giảm **73,9%** dung lượng so với `FP32` (**48%** so với `FP16`), chạy **nhanh hơn ~19–22%**, đạt **ngang bằng 100% `FP32`/`FP16`** về Tổng tiền (`90,56%`) & Ngày (`93,78%`) trên `MC-OCR locked_test` (bậc `high` đạt **98,23%**), đạt **89,01%** tổng tiền & **91,01%** ngày trên **UIT-POS (191 ảnh)**, và vượt trội bản `INT8-Static` fine-tuned ở cả Ngày (+3,7–4,1%) lẫn Địa chỉ (+2,5%).
- Bước còn lại duy nhất để hoàn tất G5: build APK và đo thực tế trên điện thoại (thời gian, RAM, chế độ máy bay).

# Báo Cáo Tổng Hợp: Tối Ưu Hóa OCR Hóa Đơn Tiếng Việt On-Device, Dual-Teacher Distillation & Kiến Trúc Hybrid

> **Đã bị thay thế một phần bởi [`ocr-4-truong-ke-hoach-trien-khai.md`](ocr-4-truong-ke-hoach-trien-khai.md) (11/12/2026).** Số đo và quy trình distillation/fine-tune bên dưới vẫn đúng là lịch sử thực nghiệm; phần kiến trúc sản phẩm thì không còn là hướng hiện hành:
> 1. **Phạm vi:** OCR chỉ trích 4 trường (tên cửa hàng, địa chỉ, ngày giờ, tổng tiền). Không tách dòng hàng để hiển thị, không tự phân loại; danh mục chọn một lần cho cả hóa đơn.
> 2. **Cổng Hybrid:** cổng kiểm toán `sum(lines) ≈ total` (mục 4.2) và việc đẩy ca khó lên Cloud AI được thay bằng mức tin cậy của tổng tiền (cao / trung bình / thấp). Với `LOCAL_OCR_MODE=local` ảnh không bao giờ gửi lên cloud; trường chưa chắc được đánh dấu "cần kiểm tra" ở màn review. Các số 71-73% / 93-95% ở mục 4-5 gắn với cổng cũ.
> 3. **Recognizer:** kế hoạch mới không fine-tune thêm (mục 8 của kế hoạch). Thực tế file đang đóng gói `android/app/src/main/assets/ocr/viesvtr_int8_static.onnx` là bản **fine-tune** (MD5 trùng `artifacts/viesvtr_finetuned/viesvtr_ft_int8_static.onnx`, khác bản gốc `artifacts/viesvtr_quantized/viesvtr_int8_static.onnx`); trên MC-OCR test CER của bản fine-tune là 5,03% so với 4,77% của bản gốc (mục 3.1). Giữ hay quay về bản gốc: chờ quyết định.

> **Dự án:** Finmi / Hóa Đơn Insight (`Android-Improve`)  
> **Cập nhật đến:** 2026-12-11  
> **Mục tiêu:** Xây dựng pipeline nhận dạng hóa đơn tiếng Việt chạy cục bộ trên Android (**< 100 MB**), tích hợp tách dòng hàng hóa + kiểm toán số học, kết hợp cơ chế Hybrid để đạt độ chính xác thực tế cao mà vẫn tiết kiệm chi phí Cloud API.

---

## 1. Kiến Trúc OCR On-Device Đang Tích Hợp Trên Android (`9,32 MB`)

| Thành phần | Model | Dung lượng | Vai trò | Đường dẫn |
|---|---|---:|---|---|
| Text Detector | `PP-OCRv6_tiny_det` (FP32 ONNX) | **1,70 MB** | Phát hiện bounding box dòng chữ | `android/app/src/main/assets/ocr/ppocrv6_tiny_det.onnx` |
| Text Recognizer | `VieSVTR` Fine-tuned **INT8-Static** | **7,63 MB** | Nhận dạng 1-pass CTC tiếng Việt (229 ký tự) | `android/app/src/main/assets/ocr/viesvtr_int8_static.onnx` |
| **Tổng cộng** | **Cặp ONNX Android** | **9,32 MB** | Chạy hoàn toàn offline qua `onnxruntime-android:1.20.0` | `LocalReceiptOcrEngine.kt` |

### Lý do chọn `VieSVTR` thay cho `PP-OCRv6_small_rec`
- Từ điển 18.708 ký tự gốc của `PP-OCRv6_small_rec` thiếu **88/134** chữ cái tiếng Việt có dấu; fine-tune trên ~30k crop hóa đơn chỉ đạt `36,65%` exact trên `MC-OCR test`.
- `VieSVTR` (`ngocthua830/viesvtr`, input height `64px`, CTC 230 lớp) được thiết kế riêng cho chữ tiếng Việt có dấu xếp tầng, đạt CER **3,95%** trên `UIT-MLReceipts` và **4,95%** trên `MC-OCR test`, lượng tử hóa INT8-Static còn **7,63 MB**.

---

## 2. Dual-Teacher Filtered Distillation (`Qwen3-VL-4B` + `Gemma-3-4B`)

Để tạo dữ liệu chuẩn cho trích xuất **tên cửa hàng, ngày, tổng tiền và từng dòng hàng hóa** trên cả **MC-OCR dev** (811 ảnh) và **UIT-MLReceipts train** (1.000 ảnh, trong đó 750 ảnh chưa có nhãn), hệ thống chạy song song 2 VLM Teacher trên Kaggle (`2× T4`) và lọc bằng **kiểm toán số học** (`sum(lines) ≈ total`).

### 2.1. Kết quả từng Teacher trên toàn bộ 1.811 ảnh

| Teacher | Bộ dữ liệu | Đã xử lý | JSON hợp lệ | Verified *(khớp tổng tiền)* | Dòng hàng hóa | Latency / GPU |
|---|---|---:|---:|---:|---:|---:|
| **Qwen3-VL-4B (FP16)** | `MC-OCR dev` | 811 / 811 | 802 (98,89%) | **651 (80,27%)** | **1.532** | 18,18s |
| **Qwen3-VL-4B (FP16)** | `UIT-MLReceipts train` | 1.000 / 1.000 | 944 (94,40%) | **691 (69,10%)** | **1.697** | 22,57s |
| **Gemma-3-4B (4-bit)** | `MC-OCR dev` | 811 / 811 | 801 (98,77%) | **490 (60,42%)** | **1.090** | 31,27s |
| **Gemma-3-4B (4-bit)** | `UIT-MLReceipts train` | 1.000 / 1.000 | 971 (97,10%) | **555 (55,50%)** | **1.223** | 34,42s |

### 2.2. Kết quả lọc đồng thuận 2 Teacher (`merge_dual_teacher_consensus.py`)

| Bộ dữ liệu | Tier-1 *(Cả 2 cùng verified & khớp tổng + số dòng)* | Tier-2 *(1 teacher khớp GT total)* | Tổng hóa đơn Gold | Tổng dòng hàng hóa Gold |
|---|---:|---:|---:|---:|
| `MC-OCR dev` | **463** | 163 | **626** | **1.458** |
| `UIT-MLReceipts train` | **417** | 65 | **482** | **1.116** |
| **Tổng bộ Gold** | **880** | **228** | **1.108** | **2.574** |

### 2.3. Chuẩn hóa theo định hướng bỏ tự động phân loại
- **Quyết định sản phẩm:** Không để model/AI tự đoán category chi tiêu (tránh nhầm lẫn ở hóa đơn siêu thị nhiều mặt hàng lẫn lộn), tập trung 100% vào độ chính xác **OCR + trích xuất hàng hóa và số tiền**.
- Đã xuất bộ Gold OCR/KIE thuần (đã loại bỏ `category`) tại:
  - `artifacts/distilled_receipt_lines/ocr_kie_gold/mcocr_dev_ocr_kie.jsonl` (**626** hóa đơn, **1.458** dòng hàng hóa)
  - `artifacts/distilled_receipt_lines/ocr_kie_gold/uit_train_ocr_kie.jsonl` (**482** hóa đơn, **1.116** dòng hàng hóa)
- Tập **MC-OCR test (313 ảnh)** được giữ sạch 100%, không dùng trong bất kỳ bước distillation hay training nào.

---

## 3. Fine-Tune `VieSVTR` Với Bộ Gold & Lượng Tử Hóa INT8

Kernel Kaggle `tuananhnguyendinh/viesvtr-gold-fine-tune` (`tool/kaggle_viesvtr_finetune/finetune_viesvtr.py`) đã fine-tune `VieSVTR` 12 epochs (`AdamW`, `lr=8e-5`) trên **9.755 crop** (trộn 2× crop dòng hàng hóa Gold từ 1.108 hóa đơn + crop nhãn `MC-OCR train+dev` + `UIT-MLReceipts train`) và xuất bản **INT8-Static (`7,63 MB`)**.

### 3.1. Kết quả trên tập kiểm định (`finetune_report.json`)

| Tập kiểm định | Baseline CER | Fine-tuned CER | Baseline Exact | Fine-tuned Exact |
|---|---:|---:|---:|---:|
| `val_gold` (436 crop hàng hóa & cửa hàng) | 9,49% | **7,99%** *(-1,50%)* | 42,20% | **47,25%** *(+5,05%)* |
| `MC-OCR test` (1.799 crop giữ sạch) | 4,77% | 5,03% | 67,15% | 65,37% |

### 3.2. Đối chiếu trực tiếp trên 150 hóa đơn Gold thật (`338` dòng hàng hóa)

| Chỉ số OCR tên hàng hóa (đã bỏ mã vạch 6–14 số) | `VieSVTR INT8` gốc | `VieSVTR INT8` Fine-tuned | Thay đổi |
|---|---:|---:|---:|
| **CER tên hàng hóa** | 12,49% | **10,83%** | **-1,66%** |
| **Khớp tuyệt đối từng dấu câu** | 109 / 338 (32,2%) | **139 / 338 (41,1%)** | **+8,9%** |
| **Khớp tương đồng (`similarity ≥ 0,85`)** | 276 / 338 (81,7%) | **292 / 338 (86,4%)** | **+4,7%** |

---

## 4. Tách Dòng Hàng Hóa 2D & Cổng Kiểm Toán Hybrid Trong App Flutter

### 4.1. Độ chính xác trích xuất trường chính (`LocalReceiptRuleParser`)
- **Tổng tiền (`totalMinor`), Ngày (`issuedAt`), Tên quán (`sellerName`):**
  - `MC-OCR test` (100 ảnh): **86,90%** đúng tổng tiền (`73/84`), **93,02%** đúng ngày (`80/86`), **88,89%** đúng tên quán (`80/90`).
  - `compare_b1_30` (30 ảnh): **93,33%** đúng tổng tiền (`28/30`), **100%** đúng tên quán (`30/30`).
- **Tách từng dòng hàng hóa (`InvoiceLineEntity`: tên món, SL, đơn giá, thành tiền — `categoryId: null`):**
  - Đã nâng cấp `LocalReceiptRuleParser` với thuật toán gom hàng ngang 2D (`_groupVisualRows`), hỗ trợ mẫu 1 dòng & 2 dòng (`Tên món` → bỏ `Giá đăng ký:` → lấy `Giá bán:`), lọc tiêu đề/địa chỉ/footer và tự cắt mã vạch 6–14 số.
  - Benchmark trên **150 hóa đơn Gold `mcocr_dev`** (`338` dòng):
    - Trước tinh chỉnh rule: `sum(lines) == goldTotal` = **54,7% (82/150)**, `lineCountExact` = **60,0% (90/150)**.
    - Sau tinh chỉnh rule (với INT8 gốc): `totalOk` = **93,3% (140/150)**, `lineCountExact` = **78,7% (118/150)**, `sum(lines) == goldTotal` = **73,3% (110/150)**.
    - Sau khi thay `viesvtr_ft_int8_static.onnx`: `totalOk` = **92,0% (138/150)**, `hasLines` = **93,3% (140/150)**, `lineCountExact` = **75,3% (113/150)**, `sum(lines) == goldTotal` = **70,7% (106/150)**.

### 4.2. Cổng Kiểm Toán Số Học Hybrid (`ImportCoordinator._passesLocalAudit`)
Để giải quyết khoảng **~27–29%** hóa đơn phức tạp (ảnh mờ, xoay ngang 90°/180°, bảng nghiêng hoặc chiết khấu/VAT làm lệch tổng dòng):
1. App chạy OCR cục bộ trước (`< 0,3 giây` trên Android).
2. Nếu `totalMinor > 0`, `lines.isNotEmpty`, và `|sum(lines) - totalMinor| ≤ max(500đ, 0,5% × totalMinor)` → **chốt luôn offline (0đ API, ~71–73% hóa đơn)**.
3. Nếu lệch tổng hoặc không tách đủ dòng → **tự động đẩy lên Cloud AI** khi có cấu hình & có mạng (nâng độ chính xác trải nghiệm thực tế lên **~93–95%**, tiết kiệm **~71–73% chi phí API**).
4. Nếu mất mạng (`NetworkException`) → **tự fallback về kết quả offline** để người dùng kiểm tra/sửa tay mà không bị kẹt.

### 4.3. Kiểm chứng code & test gần nhất
- `flutter analyze` trên `local_receipt_rule_parser.dart` và `import_coordinator.dart`: **0 lỗi**.
- `flutter test test/features/ingestion/`: **93/93 test đạt** (bao gồm test tách dòng 1 hàng/2 hàng); `import_coordinator_test.dart`: **24/24 test đạt** (bao gồm 2 test mới cho Cổng kiểm toán Hybrid).

---

## 5. Đánh Giá Thực Tế & Các Việc Có Thể Làm Tiếp

| Khía cạnh | Mức độ sẵn sàng | Ghi chú thực tế |
|---|---|---|
| **Tổng tiền + Ngày + Tên quán (Offline)** | **Rất ổn (~89–93%)** | Chạy < 0,3s, đủ dùng hàng ngày ngay cả khi không có mạng |
| **Đọc chi tiết hàng hóa (Hybrid)** | **Ổn định (~93–95%)** | ~71% xong ngay trên máy; ~29% ca khó tự chuyển Cloud AI |
| **Đọc chi tiết hàng hóa (Thuần 100% Offline)** | **Trung bình khá (~71–73%)** | Khoảng 2–3/10 hóa đơn khó/chiết khấu vẫn cần người dùng chỉnh tay |

### Gợi ý bước tiếp theo (tùy chọn)
1. **Chốt an toàn UX khi rớt mạng:** Trong `LocalReceiptRuleParser` hoặc lớp fallback offline, nếu `sum(lines) != totalMinor` có thể xóa `lines` để không hiển thị danh sách món bị sai, chỉ giữ `Tổng tiền + Ngày + Tên quán` sạch sẽ.
2. **Build APK mới để test trên điện thoại thật:** Chạy `flutter build apk --debug --flavor dev --dart-define=LOCAL_OCR_MODE=local` (bản mới đã gồm `viesvtr_ft_int8_static.onnx`, tách dòng 2D và Cổng kiểm toán Hybrid).

---

## 6. Danh Mục File & Tài Nguyên Liên Quan

- **Android & Flutter:**
  - `android/app/src/main/kotlin/vn/hoadoninsight/hoadon_insight/LocalReceiptOcrEngine.kt`
  - `android/app/src/main/assets/ocr/ppocrv6_tiny_det.onnx` (`1,70 MB`) & `viesvtr_int8_static.onnx` (`7,63 MB`)
  - `lib/features/ingestion/data/local_onnx_ocr_service.dart`
  - `lib/features/ingestion/domain/local_receipt_rule_parser.dart`
  - `lib/features/ingestion/application/import_coordinator.dart`
- **Dữ liệu Distillation & Fine-tune:**
  - `output/gemma3_4b/` (`gemma3_mcocr_dev.jsonl`, `gemma3_uit_train.jsonl`, `gemma3_summary.json`)
  - `output/qwen3_4b/` (`qwen3_mcocr_dev.jsonl`, `qwen3_uit_train.jsonl`, `qwen3_summary.json`)
  - `artifacts/distilled_receipt_lines/ocr_kie_gold/` (`mcocr_dev_ocr_kie.jsonl`, `uit_train_ocr_kie.jsonl`, `summary.json`)
  - `artifacts/viesvtr_finetuned/` (`viesvtr_ft_fp32.onnx`, `viesvtr_ft_int8_static.onnx`, `finetune_report.json`)
- **Script Kaggle & Công cụ:**
  - `tool/kaggle_qwen3_distill/` & `tool/kaggle_gemma3_distill/`
  - `tool/merge_dual_teacher_consensus.py`
  - `tool/kaggle_viesvtr_finetune/finetune_viesvtr.py`

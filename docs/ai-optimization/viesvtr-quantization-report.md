# Báo cáo thực nghiệm: Tối ưu & Lượng tử hóa OCR tiếng Việt On-Device (`VieSVTR` vs `PP-OCRv6_small`)

> **Chốt model 12/12/2026:** Đã chạy đối chứng End-to-End 4 trường (`FP32` vs `FP16` vs `INT8-Static` gốc vs `INT8-Static` fine-tuned, có bật tự xoay 90°/180°/270°) trên cả `MC-OCR locked_test` (213 ảnh) và `UIT-POS` (191 ảnh). **Chốt triển khai bản `viesvtr_int8_static.onnx` gốc (`artifacts/viesvtr_quantized/`, 7,63 MB)** vào `android/app/src/main/assets/ocr/viesvtr_int8_static.onnx` vì ngang bằng `FP32`/`FP16` trên `locked_test` (90,56% tổng tiền, 93,78% ngày, 98,23% bậc `high`), nhanh hơn ~22% và vượt bản fine-tune +3,7–4,1% ở trường Ngày. Chi tiết bảng so sánh ở mục 10.4 của `ocr-4-truong-ke-hoach-trien-khai.md`.


Tài liệu tổng hợp toàn bộ các phiên bản model OCR đã xuất và bảng đo đối chứng (ngày `2026-12-03`) để nhóm lựa chọn bản triển khai trên Android và đưa vào báo cáo.

---

## 1. Tóm tắt lý do chọn `VieSVTR` thay cho fine-tune `PP-OCRv6_small_rec`

- `PP-OCRv6_small_rec` gốc (từ điển 18.708 ký tự) **thiếu 88/134 chữ cái tiếng Việt có dấu** → trên hóa đơn chỉ đạt **25.53% exact có dấu** (`CER ≈ 14.9%`). Tự fine-tune chỉ với ~30.000 mẫu thật không đủ độ phủ cho 88 ký tự mới (cần sinh thêm hàng trăm nghìn dòng synthetic).
- **`VieSVTR`** (`ngocthua830/viesvtr`, MLCV Lab – UIT) là kiến trúc **Single-pass CTC** (không vòng lặp autoregressive), đủ **229 ký tự tiếng Việt có dấu**, được huấn luyện sẵn trên ~3.1 triệu dòng chữ, file ONNX FP32 chỉ **29.26 MB**.
- Ghép cùng detector nhẹ **`PP-OCRv6_tiny_det` (~2–3 MB)** → toàn bộ pipeline OCR hóa đơn tiếng Việt chạy offline 100% trên Android chỉ nặng **~10 MB (INT8)** đến **~17 MB (FP16)**.

---

## 2. Kết quả đối chứng 4 phiên bản `VieSVTR` ONNX

- **Calibration `INT8-Static (QDQ)`**: 250 dòng từ `MC-OCR dev` (không chạm tập test hay UIT-MLReceipts).
- **Hậu xử lý số tiền (`VND int exact`)**: bỏ khoảng trắng, bỏ `đ`/`VNĐ`, chuẩn hóa `.`/`,` → parse số nguyên VND.

### 2.1. Tập độc lập `UIT-MLReceipts` (250 ảnh / 1.501 dòng)

| Phiên bản | File model | Dung lượng | Giảm size | CPU `p50` | Exact `ALL` | **CER `ALL`** | `SELLER` Exact | `TIMESTAMP` Exact | `TOTAL_COST_number` Exact | **`VND int` đúng** |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **FP32** | `viesvtr_fp32.onnx` | 29.26 MB | 0.0% | 59.8 ms | 72.29% | **3.95%** | 74.62% | 80.43% | 83.53% | **98.80%** |
| **FP16** | `viesvtr_fp16.onnx` | **14.68 MB** | **-49.8%** | 36.2 ms | 72.22% | **3.96%** | 74.62% | 80.43% | 83.53% | **98.80%** |
| **INT8-Dynamic** | `viesvtr_int8_dyn.onnx` | **7.47 MB** | **-74.5%** | 68.3 ms | 71.89% | **3.97%** | 74.62% | 79.71% | 83.13% | **98.39%** |
| **INT8-Static (QDQ)** | `viesvtr_int8_static.onnx` | **7.63 MB** | **-73.9%** | **31.4 ms** | 69.95% | **4.41%** | 73.46% | 77.29% | 82.73% | **97.99%** |

### 2.2. Tập `MC-OCR test` (313 ảnh gốc `train_images/` / 1.800 dòng)

| Phiên bản | File model | Dung lượng | CPU `p50` | Exact `ALL` | **CER `ALL`** | `SELLER` Exact | `TIMESTAMP` Exact | `TOTAL_COST_number` Exact | **`VND int` đúng** |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **FP32** | `viesvtr_fp32.onnx` | 29.26 MB | 43.8 ms | 67.11% | **4.95%** | 86.16% | 61.41% | 84.36% | **95.64%** |
| **FP16** | `viesvtr_fp16.onnx` | **14.68 MB** | 62.4 ms | 67.11% | **4.95%** | 86.16% | 61.41% | 84.36% | **95.64%** |
| **INT8-Dynamic** | `viesvtr_int8_dyn.onnx` | **7.47 MB** | 59.7 ms | 66.89% | **5.00%** | **86.48%** | 61.41% | 84.73% | **95.64%** |
| **INT8-Static (QDQ)** | `viesvtr_int8_static.onnx` | **7.63 MB** | **38.8 ms** | 66.44% | **5.25%** | 85.53% | 60.33% | **85.45%** | **95.64%** |

*(Ghi chú minh bạch cho báo cáo: `MC-OCR` có xuất hiện trong tập pretraining của `VieSVTR`, nên `UIT-MLReceipts` là mốc đánh giá độc lập chính và `MC-OCR test` dùng để so trực tiếp với mốc cũ của dự án).*

---

## 3. Kết quả End-to-End toàn hóa đơn (`PP-OCRv6_tiny_det` + `VieSVTR`) trên 313 ảnh `MC-OCR test`

Chạy trực tiếp trên ảnh hóa đơn gốc (không dùng tọa độ box từ dataset): `PP-OCRv6_tiny_det.onnx` (**1.70 MB**, `det_ms_p50 = 106.6 ms`, `boxes_p50 = 38 dòng/ảnh`) → `VieSVTR` → rule chọn trường.

| Pipeline (`det + rec`) | Tổng size | Tổng tiền có trong text (`present`) | Đúng Tổng tiền (rule) | Đúng Ngày | Đúng Người bán (`sim>=90`) | **Tổng thời gian / hóa đơn (`p50` / `p95`)** |
|---|---:|---:|---:|---:|---:|---:|
| **`PP-OCRv6_tiny_det` + `INT8-Static`** | **9.32 MB** | **97.05%** (`263/271`) | **76.75%** (`208/271`) | 93.96% (`249/265`) | **96.91%** (`282/291`) | **1.28 s** / **2.37 s** *(Nhanh nhất)* |
| **`PP-OCRv6_tiny_det` + `INT8-Dynamic`** | **9.17 MB** | 96.68% (`262/271`) | **76.75%** (`208/271`) | **94.34%** (`250/265`) | **96.91%** (`282/291`) | 1.68 s / 3.15 s |
| **`PP-OCRv6_tiny_det` + `FP16`** | **16.38 MB** | 96.68% (`262/271`) | **76.75%** (`208/271`) | **94.34%** (`250/265`) | **96.91%** (`282/291`) | 1.58 s / 2.94 s |

*(Chi tiết trong `artifacts/viesvtr_quantized/e2e_mcocr_test_report.json`; nhận xét: `total_present` đạt tới **97.05%**, tức độ chính xác OCR đã rất cao — phần chênh giữa `97.05%` và `76.75%` nằm ở bộ rule chọn dòng tổng tiền và có thể tối ưu thêm ở tầng Dart).*

---

## 4. Khuyến nghị chốt cho nhóm

- **Chốt triển khai mặc định**: **`PP-OCRv6_tiny_det.onnx` (1.70 MB) + `viesvtr_int8_static.onnx` (7.63 MB) = tổng 9.32 MB**.
  - Lý do: Độ chính xác toàn hóa đơn **ngang bằng 100%** `INT8-Dynamic` và `FP16` (`208/271` tổng tiền, `282/291` người bán, chỉ lệch đúng 1/265 tờ ở ngày), nhưng **nhanh hơn `INT8-Dynamic` tới 24%** (`1.28 s` vs `1.68 s`/hóa đơn) và nhẹ hơn `FP16` **43%**.
- **Phương án dự phòng**: `viesvtr_int8_dyn.onnx` (`7.47 MB`) hoặc `viesvtr_fp16.onnx` (`14.68 MB`) nếu muốn test thêm tốc độ trên CPU ARM64 / GPU delegate của điện thoại thật.

---

## 5. Vị trí toàn bộ file model & báo cáo đã xuất

- **Bộ model ONNX hoàn chỉnh (`det + rec`)**: `artifacts/viesvtr_quantized/`
  - `ppocrv6_tiny_det.onnx` (1.70 MB)
  - `viesvtr_fp32.onnx` (29.26 MB)
  - `viesvtr_fp16.onnx` (14.68 MB)
  - `viesvtr_int8_dyn.onnx` (7.47 MB)
  - `viesvtr_int8_static.onnx` (7.63 MB)
  - `charset.py`, `config.json`, `viesvtr_quant_report.json`, `e2e_mcocr_test_report.json`
- **Bản thử nghiệm fine-tune `PP-OCRv6_small_rec` (đối chứng ablation)**: `artifacts/ppocrv6_vi_release/`
- **Bảng số liệu CSV**: `docs/ai-optimization/data/viesvtr_quantization_summary.csv`

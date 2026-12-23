# Báo Cáo Benchmark Máy Thật 454 Hóa Đơn: INT8 vs FP16 vs FP32 (OCR + KIE)

> **Mục đích**: Đánh giá toàn diện trên **điện thoại Android thật** toàn bộ tập **454 hóa đơn** (`213` MC-OCR + `241` UIT POS) để so sánh trực tiếp 3 phiên bản mô hình **`INT8` (đang tích hợp production)**, **`FP16`**, và **`FP32` (chưa lượng tử hóa)** về độ chính xác, tốc độ, RAM, kích thước mô hình và nhiệt độ/pin.

---

## 1. Cấu Hình Thiết Bị Thật & Môi Trường Đo

| Thông số | Giá trị thực tế từ thiết bị |
|---|---|
| **Thiết bị** | **Xiaomi `220333QPG`** (`frost`, `arm64-v8a`) |
| **SoC / CPU** | `JLQ` (`8` nhân CPU) |
| **RAM hệ thống** | `3,684 MB` (~4 GB RAM vật lý) |
| **Hệ điều hành** | Android `11` (SDK `30`, MIUI `V13.0.20.0.RGFMIXM`) |
| **Runtime** | `onnxruntime-android:1.20.0` (chạy hoàn toàn trên CPU thiết bị) |
| **Cấu hình luồng** | `threads = 4`, `recWorkers = 4` (Det `4` luồng, Rec song song `4` dòng × `1` luồng, KIE `4` luồng) |
| **Harness đo** | `OcrBenchActivity` (tách biệt theo `FINMI_OCR_BENCH=1`, đo nối tiếp 454 ảnh/lượt, `am force-stop` trước mỗi lượt để đo sạch `Base` / `Loaded` / `Peak` RAM) |
| **Run ID** | `full454_20261223` (`processedCount = 454/454`, `errorCount = 0` ở cả 3 lượt) |

---

## 2. So Sánh Dung Lượng, Tốc Độ, RAM & Nhiệt Độ (454 Ảnh / Lượt)

### 2.1. Dung lượng mô hình & Thời gian khởi tạo (`Det` chung `1.70 MB` FP32)

| Thành phần | **`INT8` (Production)** | **`FP16`** | **`FP32` (Gốc)** |
|---|---:|---:|---:|
| `PP-OCRv6 Tiny Det` | `1.70 MB` | `1.70 MB` | `1.70 MB` |
| `VieSVTR` (Recognition) | **`7.63 MB`** | `14.68 MB` | `29.26 MB` |
| `Layout-mMiniLM v2` (KIE) | **`16.62 MB`** *(+0.35 MB vocab)* | `30.38 MB` *(+0.35 MB)* | `60.55 MB` *(+0.35 MB)* |
| **Tổng dung lượng OCR+KIE** | **`26.30 MB`** | `47.11 MB` (`1.79×`) | `91.86 MB` (`3.49×`) |
| **Thời gian nạp model (`initMs`)** | `1,561 ms` | `1,846 ms` | `1,567 ms` |

### 2.2. Thời gian xử lý trên mỗi hóa đơn (`mean / p50 / p95`)

| Giai đoạn (ms) | **`INT8` (Production)** | **`FP16`** | **`FP32` (Gốc)** | Tốc độ `INT8` vs `FP32` (`p50`) |
|---|---:|---:|---:|---:|
| **Detection (`detMs`)** | `1,119 / 921 / 1,880` | `1,129 / 930 / 1,894` | `1,126 / 916 / 1,927` | `~1.0×` (dùng chung Det) |
| **Recognition (`recMs`)** | **`4,677 / 3,876 / 9,977`** | `12,084 / 10,186 / 25,268` | `15,301 / 12,540 / 32,665` | **Nhanh hơn `3.24×`** |
| **KIE 2D (`kieMs`)** | **`172 / 156 / 344`** | `446 / 398 / 876` | `310 / 282 / 608` | **Nhanh hơn `1.81×`** *(vs FP16: `2.55×`)* |
| **Tổng OCR+KIE (`totalMs`)** | **`5,968 / 4,906 / 12,019`** | `13,660 / 11,496 / 27,778` | `16,738 / 13,831 / 35,005` | **Nhanh hơn `2.82×`** *(vs FP16: `2.34×`)* |
| **Wall time / ảnh (`wallMs`)** | **`6,167 / 4,947 / 12,805`** | `13,858 / 11,561 / 28,427` | `16,936 / 13,877 / 35,654` | **Nhanh hơn `2.81×`** |
| **Tổng thời gian chạy 454 ảnh** | **`47.1 phút`** | `105.3 phút` | `128.6 phút` | Tiết kiệm `81.5 phút` |

### 2.3. Tiêu thụ RAM, Pin & Nhiệt độ

| Mốc đo bộ nhớ / thiết bị | **`INT8` (Production)** | **`FP16`** | **`FP32` (Gốc)** |
|---|---:|---:|---:|
| **Base** (`RSS / PSS / NativeHeap`) | `146.3 / 61.8 / 15.2 MB` | `140.6 / 68.8 / 16.8 MB` | `180.8 / 77.1 / 18.0 MB` |
| **Loaded (sau nạp model)** (`RSS / PSS / NativeHeap`) | **`245.3 / 151.7 / 105.9 MB`** | `264.9 / 189.0 / 155.3 MB` | `365.1 / 260.7 / 334.6 MB` |
| **Mức tăng RAM khi nạp model (`Δ PSS / Δ NativeHeap`)** | **`+89.9 / +90.7 MB`** | `+120.2 / +138.5 MB` | `+183.6 / +316.6 MB` |
| **Peak `VmHWM` (`End`)** | `699.9 MB` | `725.4 MB` | `671.1 MB` |
| **Max `PSS` / Max `NativeHeap` (trong 454 ảnh)** | **`594.3 / 867.0 MB`** | `691.6 / 1,024.0 MB` | `645.8 / 912.5 MB` |
| **Nhiệt độ pin (`Start → Max → End`)** | `30.6°C → 38.7°C → 38.5°C` | `36.3°C → 39.9°C → 36.2°C` | `34.6°C → 34.8°C → 33.6°C` |
| **Pin (`Start → End`, có cắm USB)** | `27% → 24%` (`-3%` / `47p`) | `25% → 17%` (`-8%` / `105p`) | `41% → 28%` (`-13%` / `129p`) |

> **Giải thích chỉ số RAM trên Android 3.7 GB**: Khi `FP32` giữ tới `912.5 MB` `NativeHeap` (hoặc `FP16` tới `1,024 MB`), nhân Linux trên máy RAM thấp tự nén các trang nhớ ít dùng sang `zRAM`/swap nên `End RSS` nhìn thấp (`482.9 MB`), trong khi `Loaded PSS` và `NativeHeap` phản ánh đúng mức chiếm dụng thực tế (`INT8` tiết kiệm **`109 MB` PSS** và **`228.7 MB` NativeHeap** ngay lúc nạp model so với `FP32`).

---

## 3. Độ Chính Xác Trên 454 Hóa Đơn (Chấm Bằng Output Máy Thật)

Đánh giá bằng `tool/eval_fields_test.dart` trên hai bộ nhãn:
- **Nhãn đã kiểm chứng tiền thực trả (`labels454.jsonl`)**: gồm `50` hóa đơn Bách Hóa Xanh được sửa về đúng dòng `Thanh toán (Đã làm tròn)` (khớp tiền khách thực trả).
- **Nhãn gốc (`labels454_original.jsonl`)**: mốc gốc trước audit nhãn làm tròn.

### 3.1. Trên bộ nhãn tiền thực trả (`labels454.jsonl`)

| Chỉ số | **`INT8` (Production)** | **`FP16`** | **`FP32` (Gốc)** |
|---|---:|---:|---:|
| **Joint 3 trường (lenient, `n=396`)** | **`93.18%`** (`369/396`) | `91.41%` (`362/396`) | `91.41%` (`362/396`) |
| **Joint 3 trường (strict, `n=396`)** | **`77.27%`** (`306/396`) | `73.99%` (`293/396`) | `74.24%` (`294/396`) |
| **Joint 4 trường (lenient, `n=345`)** | **`84.35%`** (`291/345`) | `81.74%` (`282/345`) | `81.74%` (`282/345`) |
| **Tổng tiền (`Total`, `n=421`)** | **`97.39%`** (`410/421`) | `96.91%` (`408/421`) | `97.15%` (`409/421`) |
| **Total `high`-conf precision** | **`98.75%`** (`394/399`) | `98.50%` (`395/401`) | **`98.75%`** (`395/400`) |
| **Ngày (`Date`, `n=432`)** | **`96.06%`** (`415/432`) | **`96.06%`** (`415/432`) | `95.83%` (`414/432`) |
| **Cửa hàng (`Seller lenient`, `n=442`)** | **`96.83%`** (`428/442`) | `95.70%` (`423/442`) | `95.70%` (`423/442`) |
| **Địa chỉ (`Address`, `n=394`)** | `86.80%` (`342/394`) | **`87.31%`** (`344/394`) | **`87.31%`** (`344/394`) |

### 3.2. Trên bộ nhãn gốc (`labels454_original.jsonl`)

| Chỉ số | **`INT8` (Production)** | **`FP16`** | **`FP32` (Gốc)** |
|---|---:|---:|---:|
| **Joint 3 trường (lenient, `n=394`)** | **`79.70%`** (`314/394`) | `78.68%` (`310/394`) | `78.43%` (`309/394`) |
| **Tổng tiền (`Total`, `n=421`)** | **`85.75%`** (`361/421`) | **`85.75%`** (`361/421`) | `85.51%` (`360/421`) |
| **Ngày (`Date`, `n=430`)** | **`95.58%`** (`411/430`) | **`95.58%`** (`411/430`) | **`95.58%`** (`411/430`) |
| **Cửa hàng (`Seller lenient`, `n=442`)** | **`95.48%`** (`422/442`) | `94.57%` (`418/442`) | `94.57%` (`418/442`) |

---

## 4. Kết Luận

1. **`INT8` thắng toàn diện trên thiết bị thật**:
   - **Nhanh hơn `2.82×`** so với `FP32` (`4.91s` vs `13.83s` median/ảnh) và **`2.34×`** so với `FP16` (`11.50s`).
   - **Nhẹ dung lượng hơn `3.49×`** (`26.3 MB` vs `91.9 MB`) và tiết kiệm **`109 MB` PSS / `228.7 MB` NativeHeap** ngay lúc nạp model.
   - **Độ chính xác cao hơn** cả `FP32` và `FP16` (`93.18%` vs `91.41%` Joint 3 trường lenient) nhờ `VieSVTR INT8-Static` (được hiệu chuẩn QDQ trên hóa đơn tiếng Việt) giữ nét chữ tốt hơn khi kết hợp với `Layout-mMiniLM KIE INT8`.
2. **`FP16` không phù hợp cho CPU Android (và không phải lỗi do pin yếu)**:
   - Kiểm chứng `detMs p50` (dùng chung 1 model `FP32` ở cả 3 lượt): `INT8 = 921 ms`, `FP16 = 930 ms`, `FP32 = 916 ms` — cho thấy xung nhịp CPU hoàn toàn ổn định, không bị bóp do pin (`17%–25%`). Ngoài ra 50 ảnh cuối của `FP16` (`det = 914 ms`, `kie = 431.5 ms`) thậm chí không chậm hơn 50 ảnh đầu (`det = 1,043 ms`, `kie = 438.5 ms`).
   - Nguyên nhân kỹ thuật: trên thiết bị không có NPU/FP16 vector kernel chuyên dụng (`arm64-v8a` `JLQ`), ONNX Runtime trên CPU phải tự chèn các node `Cast` (FP16 ↔ FP32) ở mọi tầng Transformer/Attention, khiến KIE `FP16` (`398 ms`) chậm hơn cả `FP32` (`282 ms`), đồng thời phát sinh buffer FP32 trung gian khiến `Max PSS` (`691.6 MB`) và `Max NativeHeap` (`1,024 MB`) cao hơn cả `FP32`. **`FP16` chỉ giảm được dung lượng lưu trữ (`47.1 MB`), không tối ưu cho suy luận CPU.**

---

## 5. Dữ Liệu Thô Để Đối Chiếu

- `artifacts/device_ocr_454/full454_20261223/{int8,fp16,fp32}/results.jsonl`
- `artifacts/device_ocr_454/full454_20261223/{int8,fp16,fp32}/meta.json`
- `artifacts/device_ocr_454/full454_20261223/eval_{int8,fp16,fp32}_{payable,original}.json`

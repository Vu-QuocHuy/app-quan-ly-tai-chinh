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

### 2.4. Đối chứng KT2 trên cùng 454 ảnh (`INT8`): Tuần tự (`1 dòng × 4 luồng`) vs Song song (`4 dòng × 1 luồng`)

Để loại bỏ hoàn toàn sự phụ thuộc vào tập mẫu nhỏ (`30` ảnh trên Redmi Note 11) và thống nhất toàn bộ đánh giá OCR trên cùng một thiết bị (`Xiaomi 220333QPG` — POCO C40) và cùng tập **454 ảnh**, nhóm chạy thêm lượt đối chứng **`kt2_seq_454_20261228`** với đúng cấu hình `INT8` và `threads = 4`, chỉ đổi `recWorkers = 1` (đọc tuần tự từng dòng) so với `recWorkers = 4` (đọc song song 4 dòng, lượt `full454_20261223/int8`):

| Chỉ số (POCO C40, 454 ảnh, INT8, 4 luồng) | Tuần tự (`recWorkers = 1`) | Song song (`recWorkers = 4`) | Thay đổi (Song song vs Tuần tự) |
|---|---:|---:|---:|
| **Số ảnh hoàn tất / Lỗi** | `454/454` (`0` lỗi) | `454/454` (`0` lỗi) | — |
| **Detection `detMs` (`mean / p50 / p95`)** *(mốc CPU)* | `1,120 / 923 / 1,890 ms` | `1,119 / 921 / 1,880 ms` | `-0.2%` (`1.00×`, CPU ổn định) |
| **Recognition `recMs` (`mean / p50 / p95`)** | `6,617 / 5,731 / 13,099 ms` | **`4,677 / 3,876 / 9,977 ms`** | **`-32.4%` (`1.48×` p50)** / `-23.8%` p95 |
| **KIE 2D `kieMs` (`mean / p50 / p95`)** | `161 / 141 / 333 ms` | `172 / 156 / 344 ms` | `+10.6%` p50 |
| **Tổng OCR+KIE `totalMs` (`mean / p50 / p95`)** | `7,899 / 6,753 / 15,090 ms` | **`5,968 / 4,906 / 12,019 ms`** | **`-27.4%` (`1.38×` p50)** / **`-20.3%` p95** |
| **Wall time / ảnh (`mean / p50 / p95`)** | `8,095 / 6,770 / 15,677 ms` | **`6,167 / 4,947 / 12,805 ms`** | **`-26.9%` (`1.37×` p50)** |
| **Tổng thời gian chạy trọn 454 ảnh** | `61.62 phút` | **`47.07 phút`** | **Tiết kiệm `14.55 phút`** |
| **RAM `Loaded PSS` / `Max PSS` (454 ảnh)** | `165.9 / 503.9 MiB` | `151.7 / 594.3 MiB` | **`+90.4 MiB` Max PSS (`+17.9%`)** |
| **Peak `VmHWM` / `Max NativeHeap`** | `572.4 / 623.8 MiB` | `699.9 / 867.0 MiB` | `+127.5 / +243.2 MiB` |
| **Nhiệt độ pin (`Start → Max → End`)** | `25.6°C → 30.4°C → 30.4°C` | `30.6°C → 38.7°C → 38.5°C` | `thermalStatus = 0` cả hai lượt |
| **Khớp nguyên văn chuỗi chữ đầu ra** | — | **`454/454` ảnh (`100%`)** | **Bảo toàn tuyệt đối** |

- **Độ ổn định trên từng ảnh**: Bản song song nhanh hơn trên **`451/454` ảnh (`99.3%`)**, trung vị tỷ lệ tăng tốc `1.34×` (phân vị 5%–95%: `1.16×`–`1.49×`).
- **Đánh đổi RAM trong ngưỡng an toàn**: `Max PSS` tăng `+90.4 MiB` do 4 luồng giữ đồng thời 4 vùng đệm giải mã, nhưng đỉnh `594.3 MiB` vẫn thấp hơn cả bản `FP32` (`645.8 MiB`) và `FP16` (`691.6 MiB`).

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

### 3.3. Đối chứng KT3 trên cùng 454 ảnh máy thật (`INT8`, `labels454.jsonl`): Chỉ dùng luật vs Kết hợp bố cục 2D (`Hybrid KIE`)

Tắt hoàn toàn xác suất `kieProbs` từ `Layout-mMiniLM v2 INT8` trên đúng tệp đầu ra `full454_20261223/int8/results.jsonl` rồi chấm lại bằng cùng bộ giải mã Dart và cùng bộ nhãn `labels454.jsonl`:

| Trường (454 ảnh POCO C40, INT8) | Chỉ dùng luật | Kết hợp bố cục 2D (`Hybrid KIE INT8`) | Cải thiện |
|---|---:|---:|---:|
| **Tổng tiền (`n=421`)** | `345/421` (`81.95%`) | **`410/421` (`97.39%`)** | **`+15.44 đ%`** |
| **Ngày (`n=432`)** | `413/432` (`95.60%`) | **`415/432` (`96.06%`)** | `+0.46 đ%` |
| **Cửa hàng (`n=442`)** | `363/442` (`82.13%`) | **`428/442` (`96.83%`)** | **`+14.71 đ%`** |
| **Địa chỉ (`n=394`)** | `249/394` (`63.20%`) | **`342/394` (`86.80%`)** | **`+23.60 đ%`** |
| **Đúng đồng thời 3 trường (`n=396`)** | `251/396` (`63.38%`) | **`369/396` (`93.18%`)** | **`+29.80 đ%`** |
| **Tổng tiền mức tin cậy cao** | `155/175` (`88.57%`) | **`394/399` (`98.75%`)** | **`+10.18 đ%`** |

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

## 5. Phân Tích Các Ca Sai Còn Lại Của Bản `INT8` (27/396 Joint)

Trên toàn bộ 454 ảnh (chấm theo bộ nhãn tiền thực trả `labels454.jsonl`), bản `INT8` đạt **369/396 (`93.18%`)** đúng đồng thời cả 3 trường. **27 ca joint sai** (tổng hợp chi tiết từng ảnh tại `docs/ai-optimization/data/OCR_454_FINAL_ERRORS_INT8.csv`) phân thành 3 nhóm nguyên nhân chính:

1. **Tổng tiền (`11/421` sai — `97.39%` đúng)**:
   - **OCR đọc sai / mất chữ số (`5` ca)**: `000053` (`10,723 → 10,732`), `000123` (`54.100d → 54.1000`), `000136` (`.386,000` mất số `1` đầu của `1,386,000`), `mcocr_public_145014onrob` (`119,014 → 3,119,014`), `mcocr_public_145014pyikk` (`6,146,619 → 6,122,619`).
   - **Chứng từ đặc biệt / không có nhãn tổng (`3` ca)**: `mcocr_public_145014glqgm` (tem cân ký chỉ có 1 mặt hàng), `mcocr_public_145014mvpzk` (báo cáo tổng kết ca nhiều bill, không có dòng tổng cuối), `mcocr_public_145014ncpxq` (lấy `90,000` thay vì `900,000`).
   - **BHX làm tròn chưa bắt được qua nhánh `useKie` (`3` ca)**: `000033`, `000158`, `000209` (lấy số `Tổng tiền` chưa làm tròn thay vì `Thanh toán (Đã làm tròn)`, chênh `< 500đ`).
2. **Ngày (`17/432` sai — `96.06%` đúng)**:
   - **Không đọc được ngày (`9` ca)**: ảnh mờ/mất vùng ngày hoặc OCR méo nặng (`0000010`, `000078`, `000090`, `000123`, `000162`, `000188`, `hcsva`, `imncc`, `nwfmm`).
   - **OCR nhầm chữ số ngày/tháng (`7` ca)**: `000012` (`03 → 08`), `000180` (`19 → 18`), `bqpcb` (`08 → 05`), `egqdh` (`08 → 04`), `emqom` (`16/08 → 18/03`), `udqjt` (`06 → 05`), `vdyar` (`05 → 06`).
   - **2 liên trên cùng 1 ảnh (`1` ca)**: `zxdlo` (`10/04` vs `30/04`).
3. **Cửa hàng (`14/442` sai lenient — `96.83%` đúng)**:
   - **OCR sai chính tả tên/logo (`8` ca)**: `000018` (`ccncuns`), `000090` (`-CON NL PU24`), `000197` (`Trng Tâm Sách Ninh Diêm`), `000242` (`ALOIA CHÂU ĐỘC - TỪ SƠN`), `bqpcb` (`W6K VINMAR1`), `kbcho` (`Inomerce`), `000130` (`atrafoods`), `000092` / `000188` (dính thêm tên công ty phát hành phía trên).
   - **Phiếu ngân hàng / logo tách chữ (`6` ca)**: `udqjt` (`Vietcombank` thay vì `VINMART`), `mvpzk` (`TỔNG KET GINO DỊCH`), `000145` (`TRÀ SỮA THAN TRE` thay vì logo `YAM`), `aqeur` / `jqtcw` (`Thanh Xuân` thay vì `Tiệm trà`).

---

## 6. Dữ Liệu Thô, Script & Đối Chiếu

- **Dữ liệu đo thô trên máy thật (`Xiaomi 220333QPG`)**:
  - KT1 (`INT8` / `FP16` / `FP32`, `recWorkers = 4`): `artifacts/device_ocr_454/full454_20261223/{int8,fp16,fp32}/{results.jsonl,meta.json}` và `eval_{int8,fp16,fp32}_{payable,original}.json`
  - KT2 (`INT8` tuần tự, `recWorkers = 1`): `artifacts/device_ocr_454/kt2_seq_454_20261228/int8/{results.jsonl,meta.json}`
- **Bảng phân tích 27+ ca sai bản `INT8`**: `docs/ai-optimization/data/OCR_454_FINAL_ERRORS_INT8.csv`
- **Script lượng tử hóa VieSVTR**: `tool/kaggle_viesvtr_quant/quantize_viesvtr.py`
- **Script huấn luyện & tối ưu Layout-mMiniLM KIE**: `tool/kaggle_layout_kie/train_layout_kie.py`, `tool/kaggle_layout_kie/optimize_and_bench_int8.py`
- *(Các file model `FP16`/`FP32` dùng để benchmark đã được chuyển khỏi `android/app/src/main/assets/` trước khi merge để không làm phình APK thường).*


# Báo Cáo Benchmark Toàn Diện Các Model AI Offline (OCR + KIE & Voice STT + VAD)

> **Mục đích**: Đo lường độ chính xác và thời gian xử lý thực tế của toàn bộ cụm AI offline tích hợp trong ứng dụng **Finmi / Hóa Đơn Insight** trên tập dữ liệu quy mô lớn, phục vụ báo cáo và đối chiếu cho các thành viên trong nhóm.

---

## 1. Cấu Hình Môi Trường Thực Nghiệm

| Thành phần | Thông số đo thực tế |
|---|---|
| **CPU** | `Intel(R) Core(TM) i5-7300U CPU @ 2.60GHz` (x86_64, 4 logical cores) |
| **Giới hạn luồng suy luận** | **`OMP_NUM_THREADS=3`**, `intra_op_num_threads = 3` (tương đương cấu hình giới hạn 3 nhân trên thiết bị di động tầm trung) |
| **RAM** | `15 GiB` |
| **Hệ điều hành** | Linux `7.0.0-44-generic` (x86_64) |
| **Inference Engine** | **ONNX Runtime `1.32.0`** (`CPUExecutionProvider`) — cùng kiến trúc ONNX chạy trên `onnxruntime-android:1.20.0` |
| **Bộ giải mã OCR 4 trường** | **Dart `ReceiptFieldExtractor`** (Hybrid KIE INT8 + fallback Rule v17) chạy qua `flutter test tool/eval_fields_test.dart` |

---

## 2. Danh Sách Model Offline Đang Tích Hợp (`~57.4 MB`)

| Cụm chức năng | Model | File Asset trong Android | Dung lượng |
|---|---|---|---:|
| **OCR Detection** | PP-OCRv6 Tiny Det | `android/app/src/main/assets/ocr/ppocrv6_tiny_det.onnx` | `1.70 MB` |
| **OCR Recognition** | VieSVTR (INT8 Static) | `android/app/src/main/assets/ocr/viesvtr_int8_static.onnx` | `7.63 MB` |
| **OCR KIE (4 trường)** | 2D Layout-mMiniLM v2 (INT8 Keep-Spatial) | `android/app/src/main/assets/ocr/layout_kie_int8.onnx` (+ `layout_kie_vocab.json` `0.35 MB`) | `16.97 MB` |
| **Voice VAD** | Silero VAD v5 | `android/app/src/main/assets/voice/silero_vad.onnx` | `2.10 MB` |
| **Voice STT** | Zipformer-30M-RNNT-6000h (INT8) | `zipformer_{encoder,decoder,joiner}_int8.onnx` + `tokens.txt` | `29.02 MB` |
| **Tổng dung lượng AI Offline** | **5 model** | `android/app/src/main/assets/{ocr,voice}/` | **`57.42 MB`** |

---

## 3. Benchmark Cụm 1: Quét Hóa Đơn Offline (OCR + Hybrid KIE INT8)

### 3.1. Độ chính xác trích xuất 4 trường trên toàn bộ 1,405 hóa đơn có nhãn

Đánh giá bằng chính bộ giải mã production **Dart `ReceiptFieldExtractor`** (`Hybrid KIE INT8` so với `Rule v17` cũ) trên:
- **MC-OCR 2021 Full (`1,155` hóa đơn POS)**: `942 dev` + `213 locked_test`
- **UIT-MLReceipts POS (`241` hóa đơn POS)** và **UIT-MLReceipts All (`250` hóa đơn có nhãn người)**

| Tập dữ liệu | Phương pháp | Total Exact | Date Exact | Seller (Lenient) | Seller (Strict) | Address (`sim >= 0.80`) |
|---|---|---:|---:|---:|---:|---:|
| **MC-OCR Full (`n=1,155`)** | Rule v17 (cũ) | `91.67%` (`891/972`) | `95.56%` (`991/1037`) | `90.38%` (`968/1071`) | `79.18%` (`848/1071`) | `81.62%` (`879/1077`) |
| **MC-OCR Full (`n=1,155`)** | **Hybrid KIE INT8 (mới)** | **`93.83%`** (`912/972`) | **`95.66%`** (`992/1037`) | **`94.02%`** (`1007/1071`) | **`86.09%`** (`922/1071`) | **`85.79%`** (`924/1077`) |
| **MC-OCR Locked (`n=213`)** | Rule v17 (cũ) | `90.56%` (`163/180`) | `93.78%` (`181/193`) | `89.05%` (`179/201`) | `79.60%` (`160/201`) | `83.08%` (`167/201`) |
| **MC-OCR Locked (`n=213`)** | **Hybrid KIE INT8 (mới)** | **`93.33%`** (`168/180`) | **`94.82%`** (`183/193`) | **`92.04%`** (`185/201`) | **`84.58%`** (`170/201`) | **`87.56%`** (`176/201`) |
| **UIT POS (`n=241`)** | Rule v17 (cũ) | `87.97%` (`212/241`) | `88.61%` (`210/237`) | `72.61%` (`175/241`) | `66.80%` (`161/241`) | `41.97%` (`81/193`) |
| **UIT POS (`n=241`)** | **Hybrid KIE INT8 (mới)** | **`92.95%`** (`224/241`) | **`88.61%`** (`210/237`) | **`92.12%`** (`222/241`) | **`68.88%`** (`166/241`) | **`82.90%`** (`160/193`) |
| **UIT All (`n=250`)** | **Hybrid KIE INT8 (mới)** | **`91.97%`** (`229/249`) | **`88.21%`** (`217/246`) | **`91.43%`** (`224/245`) | **`68.16%`** (`167/245`) | **`82.14%`** (`161/196`) |

> **Nhận xét chính**:
> - Trên **1,155 hóa đơn MC-OCR**, **Hybrid KIE INT8** vượt Rule v17 ở cả 4 trường: Total `+2.16%`, Seller (Lenient) `+3.64%`, Seller (Strict) `+6.91%`, Address `+4.17%`.
> - Trên **241 hóa đơn POS đa dạng của UIT**, **Hybrid KIE INT8** cải thiện vượt bậc: Total `+4.98%` (`92.95%`), Seller (Lenient) **`+19.51%`** (`92.12%`), Address **`+40.93%`** (`82.90%`).
> - Độ tin cậy `High` của `Total` trên MC-OCR Full đạt precision **`94.75%`** (`884/933`) và trên UIT POS đạt **`94.27%`** (`214/227`).

### 3.2. Thời gian xử lý End-to-End (Live ONNX trên CPU 3 luồng)

Đo trực tiếp toàn bộ pipeline `PP-OCRv6_tiny_det` -> `VieSVTR INT8` -> `Layout-mMiniLM KIE INT8` trên **100 hóa đơn MC-OCR ngẫu nhiên** (`SEED=42`, trung bình `44.2` khung chữ/hóa đơn), và đo riêng `Layout-mMiniLM KIE INT8` trên toàn bộ **1,405 hóa đơn**:

| Bước xử lý | Mean (ms) | Median p50 (ms) | p95 (ms) | Ghi chú |
|---|---:|---:|---:|---|
| **1. Text Detection (`ppocrv6_tiny_det`)** | `178.8` | `175.9` | `239.5` | `n = 100` ảnh |
| **2. Text Recognition (`viesvtr_int8_static`)** | `1,511.5` | `1,312.7` | `3,032.7` | `n = 100` ảnh (`44.2` box/ảnh) |
| **3. KIE 2D (`layout_kie_int8`) — Live 100 ảnh** | `104.3` | `97.6` | `209.0` | `n = 100` ảnh |
| **3b. KIE 2D (`layout_kie_int8`) — Toàn bộ 1,405 ảnh** | `58.4` | **`51.7`** | `133.6` | `n = 1,405` hóa đơn |
| **Tổng End-to-End (Det + Rec + KIE)** | **`1,794.7`** | **`1,581.3`** (~`1.58s`) | **`3,406.3`** | `n = 100` ảnh |

---

## 4. Benchmark Cụm 2: Nhập Liệu Giọng Nói Offline (Silero VAD v5 + Zipformer-30M INT8)

Đo trực tiếp trên toàn bộ **5,220 file âm thanh (~5.4 giờ audio)** bằng pipeline `Silero VAD v5` -> `Pure-math Kaldi 80-bin Fbank` -> `Zipformer-30M-RNNT-6000h INT8` (`3` luồng CPU):
- **VIVOS Official Test (Full)**: toàn bộ `760` câu người thật đọc (`2,685.5s` ≈ `44.8 phút`)
- **VIVOS-Noisy (Full)**: toàn bộ `3,800` câu có nhiễu nền ở 5 mức SNR `0/5/10/15/20 dB` (`13,427.7s` ≈ `3.73 giờ`)
- **Finmi-FinVoice**: toàn bộ `660` câu lệnh chi tiêu tài chính tiếng Việt (`120 held-out test` + `540 train/val`, `3,335.9s` ≈ `55.6 phút`)

| Tập dữ liệu | Số mẫu (`n`) | Thời lượng audio | WER (%) | CER (%) | Khớp số tiền (`FinNum`) | VAD Mean (ms) | Latency Mean (ms) | Latency p50 (ms) | Latency p95 (ms) | RTF |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **VIVOS Official Test (Full)** | `760` | `2,685.5s` | **`4.57%`** | **`2.19%`** | **`98.08%`** (`255/260`) | `51.4` | `243.9` | **`248.5`** | `337.0` | **`0.0690`** |
| VIVOS-Noisy (`snr20`) | `760` | `2,685.5s` | `4.55%` | `2.15%` | `98.46%` (`256/260`) | `51.2` | `245.7` | `249.7` | `346.2` | `0.0695` |
| VIVOS-Noisy (`snr15`) | `760` | `2,685.5s` | `4.51%` | `2.13%` | `98.46%` (`256/260`) | `48.4` | `241.0` | `244.2` | `329.9` | `0.0682` |
| VIVOS-Noisy (`snr10`) | `760` | `2,685.5s` | `4.65%` | `2.22%` | `98.46%` (`256/260`) | `51.8` | `248.2` | `251.1` | `339.9` | `0.0702` |
| VIVOS-Noisy (`snr5`) | `760` | `2,685.5s` | `5.01%` | `2.43%` | `98.46%` (`256/260`) | `53.3` | `251.8` | `257.1` | `340.8` | `0.0713` |
| VIVOS-Noisy (`snr0` — nhiễu nặng) | `760` | `2,685.5s` | `6.07%` | `3.16%` | `97.69%` (`254/260`) | `52.9` | `254.7` | `257.2` | `333.4` | `0.0721` |
| **VIVOS-Noisy (All 5 mức SNR)** | **`3,800`** | `13,427.7s` | **`4.96%`** | **`2.42%`** | **`98.31%`** (`1278/1300`) | `52.0` | `249.9` | **`252.6`** | `337.1` | **`0.0707`** |
| **Finmi-FinVoice Held-Out Test** | `120` | `608.1s` | **`2.58%`**\* | **`1.37%`**\* | **`91.43%`** (`96/105`) | `65.8` | `238.0` | **`241.6`** | `319.1` | **`0.0470`** |
| **Finmi-FinVoice Full** | `660` | `3,335.9s` | **`5.99%`**\* | **`2.36%`**\* | **`89.97%`** (`520/578`) | `65.7` | `236.1` | **`238.7`** | `304.6` | **`0.0467`** |

*\*Ghi chú FinVoice WER/CER*: Văn bản tham chiếu của `FinVoice` viết dạng chữ số (vd `"180 nghìn"`, `"4 triệu"`), trong khi Zipformer xuất dạng chữ tiếng Việt (`"một trăm tám mươi nghìn"`, `"bốn triệu"`). Bảng trên báo cáo WER/CER sau khi chuẩn hóa số nói↔số viết (raw WER trước chuẩn hóa là `26.42%` cho `Test 120` và `32.92%` cho `Full 660`).

> **Nhận xét chính**:
> - Trên **4,560 mẫu giọng người thật (`760 VIVOS sạch + 3,800 VIVOS nhiễu`)**, Zipformer INT8 đạt **WER `4.57% – 4.96%`** và giữ vững **WER `6.07%`** ngay cả ở mức nhiễu nặng `SNR = 0 dB`.
> - Khả năng nhận diện **con số tài chính đạt `98.08% – 98.31%`** trên giọng người thật và `89.97% – 91.43%` trên câu lệnh tổng hợp FinVoice.
> - Tốc độ phản hồi rất nhanh: **p50 ~ `239 – 253 ms`**, **RTF `0.047 – 0.071`** (xử lý nhanh hơn **14–21 lần** thời gian thực trên CPU 3 luồng).

---

## 5. Tài Liệu & Kết Quả Chi Tiết Đính Kèm

- Script benchmark OCR+KIE: `tool/benchmark/run_full_ocr_kie_benchmark.py`
- Script benchmark Voice STT+VAD: `tool/benchmark/run_full_voice_benchmark.py`
- JSON kết quả Voice (5,220 mẫu): `artifacts/full_voice_benchmark.json`
- JSON kết quả Timing OCR+KIE: `artifacts/full_ocr_kie_timing.json`
- Các báo cáo Dart `eval_fields_test.dart`: `artifacts/ocr4/report_kie_{mcocr_full,mcocr_locked,uit_pos,uit_all}.json` và `artifacts/ocr4/report_rule_{mcocr_full,mcocr_locked,uit_pos}.json`

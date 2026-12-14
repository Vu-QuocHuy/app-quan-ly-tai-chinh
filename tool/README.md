# Công cụ trong `tool/`

Tất cả lệnh chạy **từ thư mục gốc repo**. Cột "Loại": **OCR** = nằm trong quy trình OCR hiện hành (model chạy trên thiết bị, trích 4 trường: tên cửa hàng, địa chỉ, ngày giờ, tổng tiền; xem `docs/ai-optimization/ocr-4-truong-ke-hoach-trien-khai.md`); **TN** = thí nghiệm, giữ lại để tái lập kết quả; **Dev** = công cụ phát triển chung.

## Dữ liệu cục bộ cần có (không nằm trong git)

Các đường dẫn sau bị gitignore hoặc chưa được theo dõi; máy mới phải tự chuẩn bị:

| Đường dẫn | Nội dung | Dùng bởi |
|---|---|---|
| `train_images/` | Ảnh hóa đơn MC-OCR (`mcocr_public_*.jpg`, 1.155 file) | `ocr_mirror_dump.py`, `benchmark_*`, `prepare_mcocr_*` |
| `data0.7/` | Một bản ảnh MC-OCR khác (1.044 file, nội dung ảnh không trùng byte với `train_images/`) | thí nghiệm cũ; chưa rõ script nào còn dùng |
| `mcocr_train_df.csv` | Nhãn gốc MC-OCR | chuẩn bị nhãn |
| `artifacts/ocr4/` | Dump OCR (`dumps/*.jsonl`), `split4.json`, `locked_ids.txt`, `uit_gt.jsonl`, các `report_*.json` | `eval_fields_test.dart`, `debug_one_test.dart` |
| `artifacts/ocr_step1/` | Kết quả đo giai đoạn 1 (dev150, `compare_b1_30.json`). `eval_fields_test.dart` mặc định đọc `artifacts/ocr_step1/split.jsonl`; file này hiện **không có** trên máy, truyền `SPLIT=` trỏ tới file nhãn khác (ví dụ `artifacts/ocr4/split4.json`, kiểm tra schema trước) | `eval_fields_test.dart` |
| `artifacts/tv1/` | Mẫu và kết quả benchmark B0/B1 (cloud) | `benchmark_tv1_receipts.py`, `replay_tv1_warnings_test.dart` |
| `artifacts/distilled_receipt_lines/`, `artifacts/viesvtr_finetuned/`, `artifacts/viesvtr_quantized/` | Bộ Gold distillation và các bản model ONNX | kernel fine-tune/quant, `merge_dual_teacher_consensus.py` |
| `output/` | Đầu ra thô của hai teacher VLM (`gemma3_4b/`, `qwen3_4b/`...) | `merge_dual_teacher_consensus.py` |
| `android/app/src/main/assets/ocr/` | `ppocrv6_tiny_det.onnx`, `viesvtr_int8_static.onnx` (bản đang đóng gói) | `ocr_mirror_dump.py` (làm `--det`, `--rec`) |
| `config/supabase.local.json` | Cấu hình Supabase thật (gitignore, không mở/in) | các script gọi cloud |

## 1. Đánh giá OCR (loại OCR)

| Tệp | Mục đích | Cách chạy | Vào / ra |
|---|---|---|---|
| `ocr_mirror_dump.py` | Bản Python mô phỏng `LocalReceiptOcrEngine.kt` (cùng tiền/hậu xử lý) để chạy OCR hàng loạt ngoài điện thoại | `python tool/ocr_mirror_dump.py --det DET.onnx --rec REC.onnx --images train_images --out artifacts/ocr4/dumps/x.jsonl [--ids ids.txt] [--shard 0/4] [--det-max-side 960]` (cần `onnxruntime`, `opencv-python`) | Vào: ảnh + 2 file ONNX. Ra: JSONL `{image_id, ocr:{lines,...}}`, chạy tiếp được nếu bị ngắt |
| `eval_fields_test.dart` | Đo từng trường (tổng, ngày, tên, địa chỉ) của parser Dart trên dump OCR; bảng theo độ tin cậy | `OCR_DUMPS=artifacts/ocr4/dumps/dev_full.jsonl OUT=artifacts/ocr4/report_x.json flutter test tool/eval_fields_test.dart --no-pub` (biến `SPLIT`, `IDS`, `IDS_KEY` xem đầu file) | Vào: dump + nhãn. Ra: `report_*.json`. Tập khóa chỉ chạy khi chốt phiên bản |
| `debug_one_test.dart` | In các trường trích được cho vài ảnh để gỡ lỗi parser | `OCR_DUMPS=... DBG_IDS=id1,id2 flutter test tool/debug_one_test.dart --no-pub` | Vào: dump. Ra: stdout |
| `ocr_gt_audit_mcocr_dev.json` | Kết quả kiểm toán nhãn tổng tiền/ngày trên MC-OCR dev (không phải script) | Đọc trực tiếp; mô tả ở mục 9 của kế hoạch OCR 4 trường | Dữ liệu tham chiếu |
| `eval_local_receipt_rules_test.dart` | Bản đánh giá parser cũ, đọc dump ở đường dẫn tuyệt đối trên máy cá nhân (`~/.gemini/...`) | Không chạy được trên máy khác. **Lỗi thời**, đã được `eval_fields_test.dart` thay thế | TN (đề xuất xóa) |
| `kaggle_uit_eval/build_uit_gt.py` | Dựng file nhãn UIT-MLReceipts (`uit_gt.jsonl`) từ `train.json` COCO | `python -I tool/kaggle_uit_eval/build_uit_gt.py --train-json ... --out artifacts/ocr4/uit_gt.jsonl --meta artifacts/ocr4/uit_gt_meta.jsonl` | Ra: nhãn UIT (khoảng 250 ảnh có chữ người gán) |

## 2. Kernel Kaggle

Mỗi thư mục có `kernel-metadata.json` (id kernel, dataset đính kèm). Đẩy bằng Kaggle CLI (`kaggle kernels push -p tool/<thư mục>`); kết quả tải về `artifacts/` hoặc `output/`. Cần tài khoản Kaggle và quyền truy cập dataset đã khai báo.

| Thư mục | Mục đích | Loại |
|---|---|---|
| `kaggle_uit_eval/` | `run_uit_dump.py`: chạy `ocr_mirror_dump.py` với model INT8 trên ảnh UIT có nhãn, ra `uit_int8.jsonl` | OCR |
| `kaggle_uit_eval_res/` | `run_uit_res.py`: cùng việc trên nhưng đổi cạnh dài detector (1280, 1600) để xem độ phân giải lớn có cứu được tổng tiền không | TN |
| `kaggle_e2e_benchmark/` | `e2e_benchmark.py`: det + VieSVTR (INT8 static, INT8 dynamic, FP16) trên 313 ảnh MC-OCR test, đo độ đúng toàn hóa đơn và thời gian | TN |
| `kaggle_viesvtr_eval/` | `eval_viesvtr.py`: đo VieSVTR FP32 trên UIT (1.501 dòng) và MC-OCR test (CER, exact) | TN |
| `kaggle_ppocrv6_vi/` | Huấn luyện `PP-OCRv6_small_rec` cho tiếng Việt: `step1_check` (kiểm dữ liệu VinText/MC-OCR/UIT, GPU không cần), `step2_train` và `v3_head_transfer` (fine-tune, GPU). Hướng này đã bị bỏ để chuyển sang VieSVTR (xem `docs/ai-optimization/viesvtr-quantization-report.md` mục 1) | TN |
| `kaggle_viesvtr_quant/` | Xem mục 4 | OCR |
| `kaggle_viesvtr_finetune/` + `kaggle_viesvtr_finetune_dataset/` | Xem mục 3 | TN |
| `kaggle_qwen3_distill/`, `kaggle_qwen3_uit_distill/`, `kaggle_gemma3_distill/`, `kaggle_gemma3_uit_distill/` | Xem mục 3 | TN |

## 3. Distillation và fine-tune (thí nghiệm)

Các bước này sinh nhãn dòng hàng bằng hai VLM và fine-tune recognizer. Kế hoạch OCR 4 trường **không** trích dòng hàng và không fine-tune thêm (mục 8 của kế hoạch), nhưng file ONNX đang đóng gói là sản phẩm của bước fine-tune; giữ lại để tái lập.

| Tệp / thư mục | Mục đích | Vào / ra |
|---|---|---|
| `kaggle_qwen3_distill/distill_receipt_lines.py`, `kaggle_qwen3_uit_distill/` | Teacher Qwen3-VL: đọc tên cửa hàng, ngày, tổng, dòng hàng trên MC-OCR dev / UIT train (GPU, ghi nối tiếp, chạy tiếp được) | Ra: `output/qwen3_4b/*.jsonl` |
| `kaggle_gemma3_distill/distill_gemma3_lines.py`, `kaggle_gemma3_uit_distill/` | Teacher Gemma-3, cùng prompt và schema | Ra: `output/gemma3_4b/*.jsonl` |
| `merge_dual_teacher_consensus.py` | Gộp hai teacher theo đồng thuận số học (tier-1 / tier-2) | `python3 tool/merge_dual_teacher_consensus.py --qwen ... --gemma ... --out artifacts/distilled_receipt_lines/` |
| `kaggle_viesvtr_finetune/finetune_viesvtr.py` | Fine-tune VieSVTR trên crop Gold + nhãn MC-OCR/UIT, xuất FP32 và INT8 static, `finetune_report.json` | Vào: dataset `kaggle_viesvtr_finetune_dataset/` (JSONL Gold + detector). Ra: `artifacts/viesvtr_finetuned/` |
| `kaggle_viesvtr_finetune_dataset/` | Gói dữ liệu đưa lên Kaggle (`dataset-metadata.json`, 2 JSONL Gold, `ppocrv6_tiny_det.onnx`) | Không phải script |
| `prepare_mcocr_receipt_text.py`, `prepare_mcocr_seller.py` | Cắt crop dòng chữ MC-OCR (tên cửa hàng, ngày, tổng) cho huấn luyện/đo recognizer | `python tool/prepare_mcocr_receipt_text.py SPLIT_JSONL IMAGE_DIR OUTPUT_DIR` (tương tự cho seller) |
| `prepare_vintext.py`, `test_prepare_vintext.py` | Chuyển VinText gốc thành crop cho PaddleOCR (dữ liệu chỉ cho nghiên cứu, không công bố) | `python tool/prepare_vintext.py /đường/dẫn/vietnamese /đầu/ra`; test: `cd tool && python -m unittest test_prepare_vintext` (file test import `prepare_vintext` cùng thư mục) |

## 4. Lượng tử hóa model

| Tệp | Mục đích | Vào / ra |
|---|---|---|
| `kaggle_viesvtr_quant/quantize_viesvtr.py` | Xuất VieSVTR FP32, FP16, INT8 dynamic, INT8 static (QDQ, hiệu chỉnh trên MC-OCR dev) và đo trên UIT + MC-OCR test | Ra: `artifacts/viesvtr_quantized/`, bảng trong `docs/ai-optimization/viesvtr-quantization-report.md`. Thuộc quy trình OCR vì chọn ra INT8 static đang dùng |

## 5. Benchmark AI trên cloud (B0/B1) và chat

Đường cloud (Gemini, 9Router). Còn dùng cho báo cáo tối ưu AI; script gọi `ai-api` thật nên tiêu hao hạn mức, dùng tài khoản thử và không in khóa.

| Tệp | Mục đích | Cách chạy / vào / ra | Loại |
|---|---|---|---|
| `benchmark_vlm_receipts.py` | Thư viện dùng chung (đọc nhãn Gold, đăng nhập, gọi API) cho `benchmark_tv1_receipts.py`; cũng chạy độc lập | `python3 tool/benchmark_vlm_receipts.py --help` | TN |
| `export_ocr_payloads_test.dart` | Xuất đúng byte ảnh app gửi đi cho một mẫu cố định | `FINMI_BENCH_SAMPLE=... FINMI_BENCH_PAYLOAD_DIR=... flutter test tool/export_ocr_payloads_test.dart` | TN |
| `replay_tv1_warnings_test.dart` | Phát lại kết quả B1 đã lưu để đếm cảnh báo tổng tiền | `flutter test tool/replay_tv1_warnings_test.dart --no-pub` (đọc `artifacts/tv1/`) | TN |
| `benchmark/` | Đo chat 40 câu, failover 429, vẽ biểu đồ báo cáo (`make_charts.py`, `summarize_chat.py`, `validate_chat_questions.py`, `failover.ts`, test và fixture) | Ví dụ: `python tool/benchmark/summarize_chat.py chat_b0.csv chat_b1.csv`; `deno run ... tool/benchmark/failover.ts` | TN |
| `eval_finmi_ai.mjs` | Đánh giá ngữ nghĩa bộ phân tích câu lệnh trên backend đã deploy (chỉ gọi endpoint planner, không ghi sổ) | `deno run ... tool/eval_finmi_ai.mjs` với `FINMI_AI_URL`, `FINMI_AI_ACCESS_TOKEN`, `FINMI_AI_PUBLISHABLE_KEY` | TN |
| `ai_lab/make_sample_receipts.py` | Sinh hai hóa đơn mẫu tổng hợp cho AI Lab (`assets/ai_lab/`) | `python tool/ai_lab/make_sample_receipts.py` (cần Pillow) | Dev |

## 6. Demo, dev và khác

| Tệp | Mục đích | Cách chạy | Loại |
|---|---|---|---|
| `demo/` | Bộ điều khiển web, SQL nạp/reset tài khoản demo B0/B1, kiểm tra kỳ vọng seed (xem `demo/README.md`; còn là bản nháp, chưa chạy trên Supabase thật) | `npm run start-controller`, `npm run test-demo-web`; `python tool/demo/check_seed_expectations.py` | Dev |
| `run_dual_instances.bat`, `run_dual_instances.ps1`, `preview.bat`, `preview.ps1` | Mở hai instance web (cổng 8080 và 8081) trong khung điện thoại để demo hai máy (`web/preview.html`) | `npm run start-dual` / `npm run start-dual-ps` (Windows) | Dev |
| `benchmark_local_database.dart` | Đo tìm kiếm SQLite với 10k-100k dòng giả lập (CI cũng chạy) | `flutter test tool/benchmark_local_database.dart` | Dev |
| `test_ai_fund_migration.mjs` | Kiểm tra migration quỹ AI trên PostgreSQL cô lập (PGlite, không nối Supabase) | `deno run ... tool/test_ai_fund_migration.mjs` | Dev |
| `generate_finmi_icons.ps1` | Sinh các cỡ icon từ `assets/branding/finmi/icon.png` | Chạy bằng PowerShell trên Windows | Dev |

## Ghi chú

- Thư mục `__pycache__/` sinh tự động, đã gitignore (`*.pyc`).
- Chưa có tệp nào ở đây được đánh dấu xóa ngoài `eval_local_receipt_rules_test.dart` (đề xuất, chờ quyết định của người phụ trách).

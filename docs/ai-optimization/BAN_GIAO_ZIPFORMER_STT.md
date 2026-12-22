# Bàn giao công việc fine-tune Zipformer STT

Tài liệu này mô tả trạng thái hiện tại để AI khác có thể tiếp tục công việc trong repo mà không phải dựng lại lịch sử. Hãy đọc phần trạng thái Kaggle trước khi tạo phiên train mới.

## Mục tiêu

Tăng độ chính xác STT tiếng Việt của Zipformer 30M đang dùng trong app, ưu tiên dữ liệu hội thoại và tài chính cá nhân của LifeMate, sau đó xác nhận trên cùng tập benchmark. Mốc người dùng đặt ra là trên 93%.

Chưa thay model Android bằng checkpoint mới. Không báo con số đã chuẩn hóa như độ chính xác triển khai. Mọi kết quả cần ghi rõ decoder, lượng tử hóa, tập clip, chuẩn hóa transcript và mẫu số.

## Model và app hiện tại

- Model upstream: `hynt/Zipformer-30M-RNNT-6000h`, file `jit_script.pt`, tokenizer SentencePiece và bảng token 2.000 ID.
- App Android dùng Silero VAD và ba graph ONNX INT8 cho encoder, decoder, joiner. Fbank 16 kHz, 80 bins. Decoder RNNT hiện greedy, beam width 1.
- Token reserved là `<blk>` ID 0, `<sos/eos>` ID 1, `<unk>` ID 2. File bảng token của app nằm tại `android/app/src/main/assets/voice/tokens.txt`.
- Luồng Android nằm trong `android/app/src/main/kotlin/vn/hoadoninsight/hoadon_insight/LocalSpeechToTextEngine.kt`.

## Trạng thái chạy hiện tại

Kaggle kernel:

- ID `tuananhnguyendinh/finmi-zipformer-multiset-20261219`
- URL https://www.kaggle.com/code/tuananhnguyendinh/finmi-zipformer-multiset-20261219
- Lần kiểm tra gần nhất trong phiên làm việc này báo `RUNNING`, tương ứng Version 11.
- Log khởi động đã thấy hai Tesla T4, RAM khả dụng 29,7 GiB và truy cập được VietSpeech, VietBud500, viVoice. V3 chưa có kết quả khi ghi tài liệu.
- Theo dõi bằng `kaggle kernels status tuananhnguyendinh/finmi-zipformer-multiset-20261219`, `kaggle kernels logs ...`, `kaggle kernels files ...`.

Không submit thêm phiên chỉ để kiểm tra. Trước khi làm gì với Version 11, lấy status, logs và output mới nhất.

### Cấu hình V3 đang chạy

- Khởi tạo từ checkpoint V2.
- Tối đa 4 epoch, early stopping patience 2, learning rate 3e-6, batch 2/GPU và gradient accumulation 2.
- Mỗi epoch lấy 4.500 LifeMate, 3.000 VIVOS, 1.000 G-Group và 500 mẫu từ mỗi bộ VietSpeech, VietBud500, viVoice nếu có HF token. Tổng là 10.000 mẫu/epoch khi đủ dữ liệu.
- Mỗi nguồn HF chuẩn bị 3.200 mẫu, chia 100 validation, 100 holdout, phần còn lại train. V3 bỏ dấu hỏi trong transcript train vì tokenizer không có piece `?`.
- Validation cho LifeMate trọng số 50%, trung bình validation các nhóm khác trọng số 50%.
- Nếu không lấy được HF token, mã V3 cho chạy partial suite. Khi đó summary phải có `full_suite=false` và không được dùng làm kết luận so với mục tiêu 93%.

V3 source hiện ở `tool/kaggle_zipformer_multiset/train_zipformer_multiset.py`, notebook sinh ở `tool/kaggle_zipformer_multiset/Zipformer_Run_All.ipynb`, metadata ở `tool/kaggle_zipformer_multiset/kernel-metadata.json`.

## Datasets và cách chia

Input Kaggle gồm LifeMate, VIVOS, bộ phụ trợ G-Group/FinVoice và dataset checkpoint V2. Ba nguồn HF được tải bằng secret `HF_TOKEN`.

Các count V2 đã ghi trong summary:

| Nguồn train | Số mẫu |
|---|---:|
| LifeMate | 2.943 |
| VIVOS | 10.735 |
| G-Group | 430 |
| VietSpeech | 15.000 |
| VietBud500 | 15.000 |
| viVoice | 15.000 |

Tập đánh giá V1/V2 có 2.346 clip:

| Nhóm | Clip |
|---|---:|
| LifeMate holdout | 1.067 |
| VIVOS official test | 760 |
| G-Group holdout | 99 |
| FinVoice | 120 |
| VietSpeech, VietBud500, viVoice | 100 mỗi bộ |

LifeMate Finance 142 clip là tập con của LifeMate holdout, không cộng thêm vào tổng. V3 dùng cùng dự đoán V2 để xác nhận khóa split và reference trước khi báo kết quả. Kiểm tra summary có đủ bảy nhóm chính sau khi bỏ tập con LifeMate Finance.

## Kết quả đã đo

### WER TorchScript trên toàn bộ holdout

WER nguyên bản, punctuation/case normalization đơn giản của script train:

| Checkpoint | Clip | Lỗi từ | Accuracy quy đổi |
|---|---:|---:|---:|
| Model gốc | 2.346 | 3.990 | 86,29% |
| V1 | 2.346 | 3.057 | 89,50% |
| V2 | 2.346 | 2.997 | 89,70% |

V2 chỉ giảm thêm 60 lỗi từ so với V1. Validation chọn epoch 1, dù training loss giảm qua epoch 3. Early stopping dừng V2 sau epoch 3. Chi tiết ở `artifacts/voice_asr/zipformer_v2_20/zipformer_multiset/training.json`.

### Các phép chuẩn hóa khi rescore

Script `tool/kaggle_zipformer_multiset/rescore.py` tái tính từ prediction đã lưu:

| Quy tắc | V2 accuracy theo từ |
|---|---:|
| WER thô | 89,70% |
| Chuẩn hóa số tiếng Việt giới hạn, giữ chữ số khác nguyên trạng | 90,66% |
| Thêm chuẩn hóa dấu trên một số tổ hợp nguyên âm | 90,77% |
| Thêm quy đổi hông/không | 90,84% |
| Chuẩn hóa số, dấu và bỏ `<unk>` cuối câu | 91,74% |

91,74% là điểm đã chuẩn hóa từ prediction offline. Đây không phải WER nguyên bản, không phải độ chính xác của app trên điện thoại và không được báo thiếu phần mô tả chuẩn hóa.

### ONNX INT8 V2 và beam search trên CPU

Đã thay initializers FP32 trong các graph Android bằng trọng số V2, sau đó dynamic quantize. Sai lệch logits FP32 so với TorchScript ở ba WAV kiểm tra thấp nhất khoảng 2,7e-5. Chưa kiểm tra đầy đủ graph parity trên Android.

Trên 1.286 WAV local thuộc LifeMate, G-Group, FinVoice, cùng Fbank và decoder greedy tương thích:

| Model/decoder | Accuracy WER thô | Accuracy sau chuẩn hóa số và dấu |
|---|---:|---:|
| ONNX INT8 hiện tại, greedy | 80,00% | 82,59% |
| ONNX INT8 V2, greedy | 86,43% | 88,23% |
| ONNX INT8 V2, beam 3 | 86,74% | 88,74% |

Beam 3 giúp khoảng 0,51 điểm trên tập con 1.286 WAV. G-Group vẫn yếu. Chưa chạy trên toàn bộ 2.346 clip vì HF audio chưa có bản local. CPU benchmark không bao gồm VAD và không thay thế phép đo end-to-end app.

### Nguyên nhân token `<unk>`

Tokenizer không có piece dấu hỏi. Trước sửa, `encode_text` ánh xạ piece lạ sang ID 2, khiến dấu hỏi cuối transcript train trở thành `<unk>`. V2 có 289 câu LifeMate holdout với `<unk>` cuối câu. V1 có 293.

Đã thử chặn ID 2 trực tiếp trong joiner trên 296 câu hỏi. Kết quả hơi xấu hơn greedy, 90,944% so với 90,978%. V3 bỏ dấu hỏi khỏi target train, decoder Python bỏ các ID reserved khi dựng text, còn Android bỏ token reserved ở bước hiển thị. Không chặn blank hoặc reserved ID trong logits nếu chưa có phép đo mới.

Local Android edit lọc `<unk>`, `<sos/eos>`, `<blk>` trong `LocalSpeechToTextEngine.kt`. Chưa chạy compile Android hoặc POCO C40 sau sửa. Lần kiểm tra ADB trước đó không thấy thiết bị.

## Files và outputs

| File | Nội dung |
|---|---|
| `tool/kaggle_zipformer_multiset/train_zipformer_multiset.py` | Tạo dữ liệu, RNNT fine-tune, validation và so kết quả |
| `tool/kaggle_zipformer_multiset/interactive.py` | Sinh notebook Kaggle và xử lý HF token |
| `tool/kaggle_zipformer_multiset/Zipformer_Run_All.ipynb` | Notebook Kaggle |
| `tool/kaggle_zipformer_multiset/rescore.py` | WER raw và quy tắc chuẩn hóa |
| `tool/kaggle_zipformer_multiset/export_v2.py` | Thay weights V2 vào graph FP32 app rồi lượng tử hóa |
| `tool/kaggle_zipformer_multiset/compare_cpu.py` | Greedy, beam 3 và baseline CPU |
| `tool/kaggle_zipformer_multiset/evaluate_mask.py` | Thử chặn token reserved trong joiner |
| `artifacts/voice_asr/zipformer_v2_20/zipformer_multiset/zipformer_jit_finetuned.pt` | Checkpoint V2 TorchScript |
| `artifacts/voice_asr/zipformer_v2_20/zipformer_multiset/predictions.csv` | Prediction V2 2.488 dòng, gồm tập LifeMate Finance con |
| `artifacts/voice_asr/zipformer_v2_20/zipformer_multiset/summary.json` | WER raw của V2 |
| `artifacts/voice_asr/zipformer_v2_20/zipformer_multiset/training.json` | Loss, validation, epoch tốt nhất |
| `artifacts/voice_asr/zipformer_v2_20/zipformer_v2_work/items.json` | Manifest/count data V2 đã cache, không chứa audio HF portable |
| `artifacts/voice_asr/zipformer_v2_20/android_voice_v2.zip` | Ba ONNX INT8 V2, tokens và VAD |
| `artifacts/voice_asr/zipformer_v2_20/cpu_metrics.csv` | Kết quả CPU 1.286 clip |
| `artifacts/voice_asr/zipformer_v2_20/rescore/metrics.csv` | Bảng rescore tổng |
| `artifacts/voice_asr/zipformer_v2_20/rescore/lifemate_errors.csv` | Các lỗi LifeMate V2 |
| `build/finmi-v1-1912/` | Checkpoint V1 và predictions |
| Kaggle dataset `tuananhnguyendinh/finmi-zipformer-v2-2012` | Bản riêng tư chứa checkpoint V2 và predictions để V3 lấy |

## Tiếp tục từ đây

1. Theo dõi Version 11 cho đến khi COMPLETE hoặc ERROR. Tải `summary.json`, `training.json`, `predictions.csv`, checkpoint và log.
2. Kiểm tra `full_suite=true), đúng 2.346 clip, tất cả reference trùng V2 và V3 thực sự dùng checkpoint V2. Khi log thiếu HF, đánh dấu partial và không suy diễn điểm toàn bộ.
3. Chạy rescore với V3 predictions, ví dụ `python3 tool/kaggle_zipformer_multiset/rescore.py <path-to-v3-predictions.csv>`. So raw WER trước, sau đó normalized WER với quy tắc ghi rõ. Không dùng cùng file làm train và test.
4. Nếu V3 vượt mục tiêu mà không làm hỏng nhóm yếu, export ONNX bằng logic `export_v2.py`, chỉnh script để trỏ checkpoint V3 và thư mục output riêng.
5. Kiểm tra shape, graph, finite values, parity TorchScript/ONNX và dynamic quantization. Chạy CPU benchmark tất cả WAV local. Không thay model trong app trước khi kiểm chứng.
6. Sau đó compile app, cài lên POCO C40, benchmark cùng 1.409 WAV theo tài liệu `HUONG_DAN_DO_GIONG_NOI_POCO_C40.md`. Đo riêng WER/CER, khớp số, latency p50/p95, RTF và RAM.
7. Nếu V3 không cải thiện, dùng `lifemate_errors.csv` và V3 predictions để phân nhóm lỗi. Nhóm cần tập trung gồm chèn `unk`, số, tên riêng/viết tắt, từ khẩu ngữ và G-Group. Chọn phương án xử lý theo validation, giữ holdout untouched.

Không claim trên 93% đạt được nếu chỉ có V2 normalized score 91,74%, hoặc score của nhóm dữ liệu nhỏ. Model app chưa được thay và thiết bị thật chưa đo.

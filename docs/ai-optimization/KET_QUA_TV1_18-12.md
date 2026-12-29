# Kết quả TV1, 18/12/2026

Theo B1, B3, B4 trong `PHAN_CONG_NHOM4_17-12.md`. Chỉ dùng số đã có nguồn; các ô chưa đo giữ trống.

## B1. Tệp KIE

Lệnh kiểm: `python3 -c 'import hashlib,pathlib; print(hashlib.md5(pathlib.Path("<tệp>").read_bytes()).hexdigest())'`.

| Tệp | MD5 |
|---|---|
| `artifacts/layout_kie/layout_kie_out/layout_kie_int8.onnx` (bản v1) | `0a84c0dde2b2fdf38c62ea4c784f8f7f` |
| `artifacts/layout_kie_v2/layout_kie_out/layout_kie_int8.onnx` (bản v2 ban đầu) | `32555d285e9ab324a67de46e3ab48ebc` |
| `artifacts/layout_kie_v2/layout_kie_out/layout_kie_int8_15mb.onnx` (bản v2 tối ưu) | `0fcc131669577049bbfdafb7343aa04e` |
| `android/app/src/main/assets/ocr/layout_kie_int8.onnx` | `0fcc131669577049bbfdafb7343aa04e` |
| `finmi_ailab_supabase_profile.apk` → `assets/ocr/layout_kie_int8.onnx` | `0fcc131669577049bbfdafb7343aa04e` |

**Kết luận B1: đúng tệp.** APK nhóm cung cấp chứa bản v2 tối ưu 15 MB, trùng asset nguồn, khác bản v1 và v2 ban đầu. Không cần B2. SHA-256 của toàn APK: `b8be45989fb138755b03d3077c14e71aa3232df7b2e11e7a2a75e064f3ba8436` (để nhận diện đúng bản đã kiểm).

## B3. Số mô hình

Trên Finmi-FinVoice held-out 120 câu, kết quả đã lưu trong `artifacts/zipformer_bench/zipformer_out/zipformer_benchmark_report.json`:

| Mô hình | p50 | Số tiền đúng |
|---|---:|---:|
| Zipformer INT8 bản tác giả | 270,9 ms | 76/105 (72,38%) |

Lệnh gốc tạo kết quả: `python tool/kaggle_zipformer_bench/bench_zipformer_vi.py` trên môi trường Kaggle của nhóm, ONNX Runtime CPU 3 luồng, Silero VAD v5. Số tiền đúng ở đây là tiêu chí thô của script này; không ghép với 96/105 (91,43%) của `artifacts/full_voice_benchmark.json`, vì đó là pipeline và cách chuẩn hóa số khác.

Các số **p50 Whisper-tiny FP32, p50 PhoWhisper-tiny FP32 và CER PP-OCRv6 tinh chỉnh** chưa có trong artifact. `artifacts/voice_asr_base/voice_out/voice_benchmark_report.json` chỉ ghi độ đúng của hai bản PyTorch, không ghi độ trễ. `artifacts/ppocrv6_vi_release/eval_test_report.json` có `onnx_eval_mcocr_test: {}`. Không lấy số từ bài viết hoặc mô hình khác để điền các ô này. Script gốc cho hai Whisper: `python tool/kaggle_voice_asr/train_and_optimize_voice.py`; phần `eval_pytorch_whisper` hiện chạy batch 16 và không lưu thời gian từng câu, nên cần đo riêng từng câu trên cùng PC 3 luồng trước khi điền p50.

**Nguồn VieSVTR:** [model card VieSVTR v7 của MLCV Lab, UIT](https://huggingface.co/ngocthua830/viesvtr), mục Citation có thông tin trích dẫn bản phát hành 2026; [bài SVTR gốc, IJCAI 2022](https://ijcai.org/proceedings/2022/124) là nguồn kiến trúc, không phải bài công bố riêng của VieSVTR.

## B4. OCR song song

Đã đọc `LocalReceiptOcrEngine.kt`: mặc định `recWorkers = threads = 4`; crop được tạo theo thứ tự box, `Future.get()` thu kết quả theo đúng thứ tự; mỗi phiên nhận dạng dùng một luồng ONNX, còn cấu hình 1 worker giữ đường đo cũ. Kết quả 30 ảnh trong `TONG_HOP_TV4_DO_DAC_VA_VIEC_CON_LAI.md` cho đầu ra giống 30/30 và p50 giảm từ 5,24 s xuống 3,69 s.

Phát hiện một lỗi giải phóng bitmap khi hủy OCR sau khi worker bắt đầu nhưng trước khi nhận dạng crop. Đã chuyển `checkCancelled()` vào `recognizeCrop` bên trong `try/finally` để crop của worker được recycle. Lệnh `./gradlew :app:compileDevDebugKotlin` chạy thành công; không có thay đổi thuật toán nhận dạng. Chưa thử hủy OCR trên thiết bị thật.

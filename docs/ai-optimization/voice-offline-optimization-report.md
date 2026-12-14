# Báo cáo Tối ưu hóa Nhận diện Giọng nói Offline (On-Device ASR + Neural VAD)

**Ngày hoàn thành:** 2026-12-13  
**Nền tảng đích:** Android ONNX Runtime Mobile (`com.microsoft.onnxruntime:onnxruntime-android:1.20.0`, **0 MB** thư viện native bổ sung)  
**Bộ dữ liệu kiểm thử (100% Held-out, cố định `SEED=42`):**
- `VIVOS Official Test`: **250 câu** giọng người thật tiếng Việt sạch
- `VIVOS-Noisy`: **150 câu** giọng người thật có nhiễu nền (`kevmlfx/vivos-noisy`)
- `Finmi-FinVoice Held-Out`: **120 câu** lệnh tài chính tách biệt hoàn toàn mẫu câu/số tiền/tên người/nhóm (`grab`, `40 nghìn`, `1 triệu rưỡi`, `quỹ nhóm`, `nợ`)

**Artifacts nguồn:**
- [zipformer_benchmark_report.json](file:///home/vuquochuy/Project/Android-Improve/artifacts/zipformer_bench/zipformer_out/zipformer_benchmark_report.json) (`Zipformer-30M-RNNT-6000h` FP32 / INT8-Ours / INT8-Author)
- [voice_benchmark_report.json (PhoWhisper gốc)](file:///home/vuquochuy/Project/Android-Improve/artifacts/voice_asr_base/voice_out/voice_benchmark_report.json)
- [voice_benchmark_report.json (Ablation Fine-tune)](file:///home/vuquochuy/Project/Android-Improve/artifacts/voice_asr/voice_out/voice_benchmark_report.json)

---

## 1. Bối cảnh & Mục tiêu
Trước tối ưu, tính năng nhập giọng nói trong `ChatScreen` mã hóa WAV 16 kHz sang Base64 (+33% dung lượng) và gửi lên Supabase Edge Function `ai-api` → **Groq Cloud Whisper API**. Kiến trúc này phụ thuộc mạng/API key, tốn độ trễ truyền tải và phải gửi bản ghi âm người dùng ra máy chủ ngoài.

**Mục tiêu:** Chuyển tầng **VAD + Speech-to-Text** trên Android sang **100% offline trên thiết bị**, dung lượng gọn (~30–35 MB), độ trễ thấp (`< 0,3 giây/câu`), độ chính xác thực tế cao ngay cả khi có nhiễu nền; Web giữ fallback `ai-api/transcribe`.

---

## 2. Quá trình Nghiên cứu & So sánh 3 Thế hệ Kiến trúc (từ Model gốc → Tối ưu INT8)

### 2.1. Bảng so sánh toàn diện (cùng Silero VAD v5, CPU 3 luồng)
| Mô hình & Phiên bản | Tổng Size (gồm VAD) | VIVOS Clean WER / CER | VIVOS FinNum | VIVOS-Noisy WER / CER | Noisy FinNum | FinVoice p50 / RTF |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **B0**: `openai/whisper-tiny` (FP32 gốc) | ~151 MB | 54,67% / 27,33% | 50,00% | 77,38% / 47,14% | 56,82% | — |
| **B1**: `vinai/PhoWhisper-tiny` (PyTorch FP32) | ~151 MB | 11,82% / 5,21% | 95,12% | 20,15% / 9,35% | 93,18% | — |
| Ablation Fine-tune `PhoWhisper-tiny` (2k VIVOS + 480 TTS) | ~151 MB | 16,67% / 7,55% | 85,37% | 25,54% / 11,98% | 88,64% | — |
| `PhoWhisper-tiny` ONNX `FP32` (Pruned 16k + KV-Cache) | 118,94 MB | 12,69% / 5,71% | 91,46% | 20,31% / 9,49% | 90,91% | 538 ms / 0,108 |
| `PhoWhisper-tiny` ONNX `FP16` | 61,94 MB | 12,73% / 5,77% | 90,24% | 20,23% / 9,53% | 90,91% | 678 ms / 0,135 |
| `PhoWhisper-tiny` ONNX `INT8` | 35,55 MB | 14,11% / 6,61% | 87,80% | 27,54% / 16,08% | 77,27% | 496 ms / 0,098 |
| **`Zipformer-30M-RNNT-6000h` ONNX `FP32` (gốc)** | 98,85 MB | **4,46%** / **1,99%** | **97,56%** | **8,69%** / **3,99%** | **95,45%** | 288 ms / 0,058 |
| **`Zipformer-30M-RNNT-6000h` ONNX `INT8` (ta tự lượng tử)** ⭐ | **31,12 MB (`-68,5%`)** | **4,46%** / **2,05%** | **97,56%** | **8,85%** / **3,95%** | **95,45%** | **265 ms / 0,053** |
| `Zipformer-30M-RNNT-6000h` ONNX `INT8` (tác giả sẵn) | 30,75 MB | 4,77% / 2,32% | 97,56% | 9,08% / 4,41% | 95,45% | 271 ms / 0,054 |

### 2.2. Các phát hiện kỹ thuật cốt lõi
1. **Tại sao `Zipformer-30M-RNNT-6000h` vượt trội `PhoWhisper-tiny` trên mobile?**
   - **Chính xác hơn gấp 3×**: Trên giọng sạch `VIVOS`, `WER` giảm từ `14,11% →` **`4,46%`** (**đúng 95,54% từ / 97,95% ký tự / 97,56% số tiền**); trên môi trường ồn `VIVOS-Noisy`, `WER` giảm từ `27,54% →` **`8,85%`** (**đúng 95,45% số tiền** ngay cả khi có nhiễu nền).
   - **Không đệm 30 giây cứng như Whisper**: Zipformer chỉ tính đúng số khung âm thanh thực tế sau khi **Silero VAD v5** cắt khoảng lặng, giúp tốc độ đạt **`258–265 ms/câu`** (`RTF = 0,053` — nhanh gấp **~19× thời gian thực**).
   - **Cực kỳ bền với lượng tử hóa `INT8`**: Áp dụng công thức **`QuantType.QInt8` + `per_channel=True` + `reduce_range=True`** trên `MatMul`, `Gemm`, `Gather` giúp giảm dung lượng **`-68,5%`** (`98,85 MB → 31,12 MB`) với **0,00% hao hụt WER trên VIVOS Clean (`4,46% → 4,46%`)** và chỉ `+0,16%` trên `VIVOS-Noisy` (`8,69% → 8,85%`) — thậm chí tốt hơn cả bản `INT8` gốc của tác giả (`4,77% / 9,08%`).
2. **Ablation Silero Neural VAD v5 (`2,10 MB`)**:
   - Lọc khoảng lặng đầu/cuối (`±250 ms`), bỏ qua bản ghi rỗng trong `< 15 ms`, giúp cải thiện `VIVOS-Noisy FinNum` (`+4,55%` trên PhoWhisper) và giảm độ dài chuỗi khung Mel đầu vào cho Zipformer.
3. **Ablation Fine-tune nhỏ (`PhoWhisper`)**:
   - Fine-tune toàn bộ trọng số trên tập nhỏ (~2 giờ VIVOS + 480 câu TTS) gây *catastrophic forgetting* (`VIVOS WER` tăng `11,82% → 16,67%`), khẳng định việc dùng trực tiếp mô hình đã huấn luyện trên 6.000 giờ tiếng Việt thật (`Zipformer-30M-RNNT-6000h`) + tối ưu hóa lượng tử `INT8` là lựa chọn tối ưu.

---

## 3. Tích hợp vào Android / Flutter & Kiểm chứng

- **Assets Android** (`android/app/src/main/assets/voice/`, tổng **`31,12 MB`**):
  - `silero_vad.onnx` (`2,10 MB`)
  - `zipformer_encoder_int8.onnx` (`26,77 MB`)
  - `zipformer_decoder_int8.onnx` (`1,25 MB`)
  - `zipformer_joiner_int8.onnx` (`1,00 MB`)
  - `tokens.txt` (`20 KB`, 2.000 token SentencePiece tiếng Việt)
- **Native Kotlin Engine**: [LocalSpeechToTextEngine.kt](file:///home/vuquochuy/Project/Android-Improve/android/app/src/main/kotlin/vn/hoadoninsight/hoadon_insight/LocalSpeechToTextEngine.kt) triển khai hoàn chỉnh:
  - Bộ đọc WAV 16 kHz mono + **Silero VAD v5** (`512` mẫu + `64` mẫu context).
  - Bộ trích **Kaldi 80-bin Log-Mel Fbank thuần Kotlin** (cửa sổ Povey, pre-emphasis `0,97`, Radix-2 Cooley-Tukey 512-point FFT, `20–7600 Hz`, đã kiểm chứng khớp trên 8 mẫu `FinVoice` thật bằng [build_local_zipformer_int8.py](file:///home/vuquochuy/Project/Android-Improve/tool/kaggle_zipformer_bench/build_local_zipformer_int8.py)).
  - Vòng lặp giải mã **RNN-T Greedy** (`encoder` + `decoder` + `joiner`, tự động chuyển sang chữ thường/viết hoa đầu câu tiếng Việt).
  - Đăng ký qua `MethodChannel("hoadoninsight/local_stt")` trong [MainActivity.kt](file:///home/vuquochuy/Project/Android-Improve/android/app/src/main/kotlin/vn/hoadoninsight/hoadon_insight/MainActivity.kt).
- **Flutter Service & UI**: [local_onnx_speech_service.dart](file:///home/vuquochuy/Project/Android-Improve/lib/features/chat/data/local_onnx_speech_service.dart) + [chat_screen.dart](file:///home/vuquochuy/Project/Android-Improve/lib/features/chat/presentation/chat_screen.dart) (Android chạy 100% offline không cần `Supabase`/`GROQ_API_KEY`; Web giữ fallback `ai-api/transcribe`).
- **Kiểm chứng**:
  - `./gradlew :app:compileDevDebugKotlin`: **BUILD SUCCESSFUL**
  - `flutter analyze`: **0 issues**
  - `flutter test test/features/chat/`: **All tests passed** (bao gồm [local_onnx_speech_service_test.dart](file:///home/vuquochuy/Project/Android-Improve/test/features/chat/local_onnx_speech_service_test.dart) và [chat_voice_input_test.dart](file:///home/vuquochuy/Project/Android-Improve/test/features/chat/chat_voice_input_test.dart)).

# Đối chứng Whisper trên G-Group và FinVoice (19/12/2026)

Chạy cùng 529 WAV G-Group và 120 WAV FinVoice đã dùng trong phiên POCO C40 `finmi_bench_220333QPG_20261219_114315`. Whisper chạy trên Kaggle GPU; Zipformer là kết quả FP32 đã đo trên POCO C40. WER/CER được tính từ cùng nhãn, chuẩn hóa số thành chữ ở **cả** nhãn và dự đoán. Các số dưới đây chỉ so độ đúng; độ trễ GPU Kaggle không thể so với độ trễ điện thoại.

| Model | G-Group WER / CER | FinVoice WER / CER |
|---|---:|---:|
| Zipformer FP32 | 27,61% / 18,09% | 1,40% / 0,58% |
| Whisper Tiny đa ngôn ngữ | 111,82% / 85,93% | 62,87% / 34,74% |
| Whisper Base đa ngôn ngữ, cố định tiếng Việt | 89,76% / 63,36% | 26,88% / 12,28% |

Đủ 649/649 dự đoán ở mỗi model, không có dòng rỗng. WER có thể vượt 100% khi model chèn/lặp nhiều từ. Trên 99 câu được lọc sơ bộ là pha Anh–Việt bằng danh sách thuật ngữ, WER lần lượt là Zipformer 32,0%, Whisper Tiny 113,78%, Whisper Base 83,54%. Nhóm 99 câu không phải nhãn ngôn ngữ đã kiểm định.

Lọc rộng hơn cả thuật ngữ Anh, tên sản phẩm/tổ chức/người và mã cổ phiếu được ghi bằng chữ Latin (ví dụ Vietstock, CafeF, MetaTrader, Elon Musk, PVS/PVD) loại 196/529 clip G-Group. 333 clip còn lại có Zipformer WER 24,71%, CER 16,96%; nhóm bị loại WER 32,53%, CER 19,87%. Đây vẫn là phép lọc bằng từ khóa: tên được phiên âm như “ví chớt” có thể còn sót, và một số câu chứa từ vay mượn được loại dù chủ yếu là tiếng Việt.

So từng clip G-Group theo số lỗi từ: Zipformer tốt hơn Whisper Base ở 505 clip, bằng nhau ở 13 clip, Whisper Base tốt hơn ở 11 clip. Vì vậy fallback sang Whisper Base không có lợi cho bộ này.

Whisper Tiny chạy nhận dạng tự chọn ngôn ngữ; Whisper Base được cố định `vi` để tránh chọn sai ngôn ngữ. PhoWhisper Tiny chưa chạy trên Kaggle vì kho `vinai/PhoWhisper-tiny` trả `401` (cần quyền truy cập). Bản PhoWhisper cũ trong repo đã có số đo VIVOS/FinVoice ở [báo cáo tối ưu](voice-offline-optimization-report.md), nhưng chưa có phép đo G-Group cùng bộ WAV này.

Nguồn: [notebook Kaggle riêng tư](https://www.kaggle.com/code/tuananhnguyendinh/finmi-whisper-compare-g-group), `build/device_bench/kaggle_compare_20261219/output/{whisper_tiny,whisper_base}.csv`, ZIP kết quả POCO C40 ở `build/device_bench/results/`. Model và dữ liệu G-Group chỉ được dùng để đánh giá; giấy phép G-Group là CC BY-NC 4.0.

Kết luận hiện tại: không thay Zipformer bằng Whisper Tiny/Base, cũng không thêm fallback cho G-Group. Chưa kiểm tra nhãn G-Group bằng nghe WAV và chưa đo Whisper trên POCO C40.

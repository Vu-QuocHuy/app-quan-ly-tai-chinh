# Nghiệm thu nhận dạng giọng nói tiếng Việt trên POCO C40

**Đề xuất chọn V5C.** Trên 2.500 câu, V5C giữ nguyên toàn bộ văn bản nhận dạng của V2. So với V1, dung lượng mô hình giảm **70,39%**, RAM trung bình giảm **54,19%** và thời gian xử lý giảm **19,68%**.

## 1. Thiết lập và cách đo

Nhóm đo ngày 20–21/12/2026 trên POCO C40, Android 11, RAM 4 GB. APK dev profile chạy Zipformer V1 bằng ONNX Runtime 1.20.0 trên CPU. Số luồng cho VAD, encoder, decoder và joiner lần lượt là 2, 4, 2 và 2.

| Phiên bản | Thay đổi chính |
|---|---|
| V1 – FP32 | Dùng mô hình FP32 làm mốc đo ban đầu. |
| V2 – INT8 | Lượng tử hóa động ba thành phần encoder, decoder và joiner từ cùng checkpoint để giảm dung lượng và chi phí tính toán. |
| V5C – INT8 tối ưu | Giữ model V2, tắt CPU Memory Arena, tái sử dụng tensor và bộ đệm, tính trước hệ số FFT và bỏ qua trọng số Mel bằng 0. |

Nhóm dùng ADB để cài APK và chuyển cùng 2.500 WAV vào điện thoại. Mỗi phiên bản chạy trong tiến trình riêng, kiểm tra mã SHA-256 của model, làm nóng một câu rồi chạy đủ bộ theo cùng thứ tự. Điện thoại xử lý âm thanh, nhận dạng và ghi số liệu. Máy tính ghép kết quả với nhãn theo từng tệp.

Thời gian đo bắt đầu khi WAV đã có trong bộ nhớ và kết thúc khi trả văn bản. Phép đo gồm xử lý âm thanh, phát hiện tiếng nói và suy luận, không gồm thu micro hay chờ người dùng ngừng nói. RAM là RSS của toàn tiến trình đo.

## 2. Dữ liệu và kết quả theo từng bộ

Bộ đo cố định gồm **2.500 câu, 30.775 từ**. Có 2.108 WAV 16 kHz và 392 WAV viVoice 24 kHz được đổi về 16 kHz trên máy. Điểm được tính bằng **100% − WER**, trong đó WER là tổng số từ bị thay, xóa hoặc chèn chia cho tổng số từ tham chiếu.

| Bộ dữ liệu | Câu | Từ | V1 | V2 | V5C |
|---|---:|---:|---:|---:|---:|
| LifeMate | 600 | 7.887 | 90,03% | 90,06% | 90,06% |
| VIVOS | 600 | 6.069 | 95,17% | 95,21% | 95,21% |
| VietSpeech | 400 | 5.651 | 96,35% | 96,34% | 96,34% |
| VietBud500 | 400 | 3.652 | 98,19% | 98,19% | 98,19% |
| viVoice | 392 | 6.492 | 96,53% | 96,55% | 96,55% |
| FinVoice | 108 | 1.024 | 99,51% | 99,51% | 99,51% |
| **Tổng** | **2.500** | **30.775** | **94,86%** | **94,88%** | **94,88%** |

**Vì sao LifeMate có điểm thấp hơn?** LifeMate có nhiều câu hội thoại, từ địa phương và cách nói khác nhau như “hông/không”, “tui/tôi”, “bữa ni/hôm nay”. Cách chấm vẫn tính lỗi khi từ khác nhãn dù ý nghĩa gần nhau. Câu nhiều ý, tên riêng và dãy số cũng dễ bị nhận sai. Nói nhanh hoặc nuốt âm có thể làm tăng độ khó, nhưng nhóm chưa đo riêng ảnh hưởng của tốc độ nói.

Trong 600 câu LifeMate có 117 câu thuộc nhóm tài chính, đạt 90,34% ở V5C. FinVoice dùng giọng tổng hợp theo mẫu lệnh tài chính, đạt 99,51%. Điểm này phản ánh độ khớp từ, chưa cho biết tỷ lệ giao dịch đúng số tiền.

## 3. Hiệu năng trên điện thoại

| Chỉ số | V1 FP32 | V2 INT8 | V5C INT8 |
|---|---:|---:|---:|
| Tổng lỗi từ | 1.581 | 1.577 | 1.577 |
| Lỗi thực thi / đầu ra rỗng | 0 / 0 | 0 / 0 | 0 / 0 |
| Dung lượng ba graph (MB) | 101,45 | 30,04 | 30,04 |
| RSS trung bình (MiB) | 548,90 | 453,56 | **251,43** |
| RSS đỉnh tiến trình (MiB) | 575,83 | 507,83 | **350,07** |
| Thời gian trung bình (ms/câu) | 928,77 | 813,68 | **745,96** |
| P50 (ms) | 825,11 | 724,68 | 663,54 |
| P95 (ms) | 1.748,29 | 1.528,06 | 1.389,72 |
| RTF | 0,2435 | 0,2133 | 0,1956 |

V5C tiết kiệm trung bình **297,47 MiB RAM và 182,81 ms/câu** so với V1. Cả ba phiên bản đều vượt mục tiêu 93%. V5C đạt mục tiêu RAM trung bình dưới 350 MiB, nhưng vẫn cao hơn mục tiêu 700 ms/câu khoảng 46 ms.

## 4. Cơ sở chọn V5C

Trước khi chạy đủ bộ, nhóm thử cùng 120 câu, mỗi nguồn 20 câu. Khi chỉ tắt CPU Memory Arena, RAM trung bình giảm từ 349,01 xuống 259,03 MiB. Khi chỉ bổ sung tái sử dụng bộ đệm, RAM tăng lên 382,55 MiB. Kết hợp cả hai đạt **258,12 MiB**, với RAM đỉnh thấp nhất trong bốn cấu hình. Như vậy, tắt Arena đóng góp chính vào mức giảm RAM trong thử nghiệm này.

**Phạm vi nghiệm thu** · Kết quả áp dụng cho nhận dạng WAV offline trên POCO C40. V5C là ứng viên tích hợp, chưa được đặt làm mặc định trong bản phát hành.

[Thiết lập phép đo](../../tool/device_bench/VOICE_V5.md) · [Số liệu V1 và V2](../../build/voice_v1/results/20261220_222432/summary.csv) · [Đối chứng 120 câu](../../build/voice_v1/memory/20261221_154346/summary.csv) · [Số liệu V5C](../../build/voice_v1/memory/20261221_154346/full/summary.csv)

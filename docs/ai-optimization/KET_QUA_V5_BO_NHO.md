# Bộ nhớ suy luận Zipformer V1 INT8 trên POCO C40

## Sàng lọc ngày 21/12/2026

Chọn V5C để xác nhận trên toàn bộ 2.500 WAV. So với Control, V5C giảm RSS trung bình 26,04%, RSS đỉnh 12,01% và thời gian trung bình 7,40%. V5A cũng đạt tiêu chí. Chưa có đủ số lần lặp độc lập để khẳng định V5C ổn định hơn V5A.

Mỗi lượt dùng 120 câu từ phiên đối chứng 20261221_130637, gồm 20 câu mỗi tập. Cả bốn lượt đều có 69 lỗi trên 1.523 từ, tương ứng 95,47% theo 100% − WER. Không có lỗi runtime, chuỗi rỗng hay khác biệt transcript. Từng cấu hình chạy một lần theo thứ tự bảng trong tiến trình riêng. Giữ cố định 2 luồng VAD, 4 encoder, 2 decoder và 2 joiner. Nhiệt độ pin tăng từ 28,9 lên 30,7°C qua bốn lượt.

| Lượt | CPU Arena | Tái sử dụng bổ sung | RSS TB (MiB) | RSS đỉnh (MiB) | PSS TB (MiB) | TB (ms) | P95 (ms) | CPU TB (ms) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Control | Mặc định | Không | 349,01 | 386,26 | 286,32 | 864,66 | 1.738,99 | 2.646,98 |
| V5A | Tắt | Không | 259,03 | 352,95 | 184,76 | 810,15 | 1.589,65 | 2.532,88 |
| V5B | Mặc định | Có | 382,55 | 397,38 | 309,68 | 793,64 | 1.665,68 | 2.463,89 |
| V5C | Tắt | Có | 258,12 | 339,89 | 186,96 | 800,64 | 1.588,64 | 2.505,42 |

Khi tắt Arena, RSS trung bình giảm 89,98 MiB nếu không thêm buffer và giảm 124,43 MiB khi có buffer. Chỉ bổ sung tái sử dụng buffer làm RSS tăng 33,54 MiB với Arena mặc định. Với Arena tắt, chênh lệch RSS trung bình giữa V5A và V5C chỉ 0,91 MiB. Vì vậy bằng chứng về giảm RAM chủ yếu đến từ việc tắt Arena. Mức tăng tốc cần kiểm tra thêm do thứ tự chạy cố định.

## RSS theo giai đoạn (MiB)

| Mốc | Control | V5A | V5B | V5C |
|---|---:|---:|---:|---:|
| Nền | 131,35 | 129,09 | 132,68 | 135,91 |
| Sau VAD và tokenizer | 194,80 | 182,90 | 183,89 | 182,86 |
| Sau encoder | 269,65 | 240,78 | 261,45 | 240,25 |
| Sau decoder | 272,09 | 242,85 | 264,70 | 243,22 |
| Sau joiner | 275,21 | 243,68 | 266,73 | 243,36 |
| Sau khởi động | 298,51 | 259,99 | 284,48 | 248,94 |
| Sau đóng 1,5 giây | 343,84 | 247,64 | 377,00 | 249,54 |

RSS trung bình trừ nền giảm từ 217,66 xuống 122,21 MiB giữa Control và V5C. Đây là ước lượng phần tăng của toàn tiến trình, gồm runtime, cache và bộ cấp phát. RAM sau đóng còn cao hơn nền chưa chứng minh có rò rỉ bộ nhớ.

Câu dài nhất là v1_1078.wav (12,458 giây), vị trí 65. RSS trung bình của 5 câu trước và 5 câu sau là 342,27 → 350,23 MiB cho Control và 262,96 → 259,96 MiB cho V5C. Mẫu này chỉ mô tả diễn biến bộ nhớ quanh một câu dài.

[Dữ liệu sàng lọc](../../build/voice_v1/memory/20261221_154346.zip) · [Quy trình](../../tool/device_bench/VOICE_V5.md)

## Xác nhận V5C trên 2.500 WAV

Phiên 20261221_155245 đã chạy đủ 2.500 câu, 30.775 từ, không lỗi runtime, không transcript rỗng và không có câu nào đổi văn bản so với V4. Điểm 100% − WER đạt 94,8757% (1.577 lỗi). Riêng FinVoice đạt 99,51% (5 lỗi/1.024 từ), LifeMate Finance đạt 90,34% (147 lỗi/1.522 từ).

| Chỉ số | V4 lịch sử | V5C |
|---|---:|---:|
| RSS trung bình (MiB) | 409,25 | 251,43 |
| RSS đỉnh tiến trình (MiB) | 458,59 | 350,07 |
| Thời gian trung bình (ms) | 815,05 | 745,96 |
| P50 (ms) | 725,90 | 663,54 |
| P95 (ms) | 1.535,07 | 1.389,72 |
| RTF | 0,2137 | 0,1956 |

PSS trung bình V5C là 193,89 MiB. RSS nền 141,92 MiB, sau nạp đủ bốn session 254,49 MiB, sau khởi động 269,71 MiB và 1,5 giây sau khi đóng 239,59 MiB. Thời gian CPU trung bình là 2.336,28 ms/câu tính gộp các luồng.

V4 lịch sử dùng 1-4-2-1 và V5C dùng 2-4-2-2, cách lấy mẫu tài nguyên cũng khác. Mức giảm RSS trung bình 38,56% và thời gian 8,48% là chênh lệch quan sát giữa hai phiên bản. Dùng thí nghiệm 120 câu để đánh giá ảnh hưởng của hai kỹ thuật bộ nhớ. V5C đạt mục tiêu RAM nhưng chưa đạt mục tiêu 700 ms và RTF 0,185. Chưa đánh giá phản hồi microphone thực tế của V5C.

[ZIP đầy đủ](../../build/voice_v1/memory/20261221_154346/full.zip) · [Bảng kết quả](../../build/voice_v1/memory/20261221_154346/full/summary.csv) · [Đối chiếu từng câu](../../build/voice_v1/memory/20261221_154346/full/comparison.csv)

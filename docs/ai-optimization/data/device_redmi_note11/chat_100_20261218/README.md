# Đo chat 100 câu trên Redmi Note 11, 18/12/2026

Hai lượt đo sạch, dùng cho Bảng 4.1 của báo cáo.

| Tệp | Cấu hình | Tài khoản | Phiên |
|---|---|---|---|
| `chat_100_b0.csv` | B0, tắt mọi cờ tối ưu chat ("Chỉ B0") | `demo-before` | `finmi_bench_2201117TG_20261218_170305` |
| `chat_100_b1.csv` | B1, bật `ai.chat.local_router`, `ai.chat.merge_calls`, `ai.chat.prompt_v2` ("Chỉ B1") | `demo-after` | `finmi_bench_2201117TG_20261218_171814` |

`summary.md` là kết quả của `tool/benchmark/summarize_chat.py` trên hai tệp này.

## Điều kiện đo

- Máy: Redmi Note 11 (SM6225, 4 GB RAM, Android 13), APK profile có AI Lab, build từ nhánh `feat/tv4-d2-chat`.
- Máy chủ: `ai-api` trên Supabase, mô hình GPT qua 9Router, không có nhà cung cấp dự phòng.
- Dữ liệu: mỗi tài khoản được reset và nạp lại bằng `tool/demo/seed_demo_account.sql`, xóa dữ liệu app, rồi tạo tay 3 khoản nợ (mình nợ Anh Minh 2.000.000, mình nợ Chị Lan 1.200.000, Bạn Hùng nợ mình 800.000).
- Bộ câu hỏi: `tool/benchmark/chat_questions_100.json`, mỗi câu hỏi 1 lần. Câu đọc chạy trước, 24 câu ghi chạy cuối để không làm bẩn dữ liệu của câu đọc.
- Cả hai lượt đo cùng ngày, cách nhau 15 phút.

## Kết quả chính

| Chỉ số | B0 | B1 |
|---|---:|---:|
| Tổng lượt gọi LLM | 223 | 49 |
| Câu không gọi mạng | 7 | 58 (40 tra cứu, 11 lệnh ghi, 7 câu cố định) |
| Tổng token (vào + ra) | 313.509 | 59.789 |
| Token vào trung bình mỗi lượt gọi | 1.302 | 1.048 |
| p50 các câu có gọi mạng | 12,8 s | 6,9 s |
| p95 toàn bộ | 17,1 s | 10,9 s |
| Đúng số liệu (37 câu có đáp án tự động) | 33/37 | 37/37 |
| Lệnh ghi bị định tuyến nhầm | 0 | 0 |
| Lượt bị cắt ở giới hạn token | 0 | 0 |
| Token lấy từ bộ đệm | 0 | 0 |

## Lưu ý khi dùng số

- Chỉ đo một lần mỗi cấu hình. Mỗi tài khoản có hạn mức 500 request và 1.000 đơn vị mỗi ngày (giờ UTC), một lượt B0 tốn khoảng 450 đơn vị.
- Cột `contains_expected` chỉ chấm 37 câu có đáp án tự động (33 tra cứu, 4 câu mơ hồ). Câu suy luận cần chấm tay qua cột `answer`.
- Q81 ("Tôi trả nợ anh Minh 1 triệu") ở cả hai cấu hình đều tạo khoản nợ mới: chat chưa có lệnh ghi trả nợ.
- Q75 ở B1 đi qua `assistant_command` vì câu trước đó (Q28) trùng số tiền và ngày với Q21, app đang chờ người dùng xác nhận ghi trùng.

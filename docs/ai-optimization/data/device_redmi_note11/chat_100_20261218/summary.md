| Cấu hình | Số lượt | M6 lượt gọi LLM TB | Tra cứu: lượt gọi TB | M7 tỉ lệ cục bộ | M9 p50 (ms) | M9 p95 (ms) | Lệnh ghi bị định tuyến nhầm | Trả lời đúng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| b0 | 100 | 2,23 | 3,00 | 0,0% | 12627 | 17131 | 0 | 89,2% |
| b1 | 100 | 0,49 | 0,00 | 40,0% | 45 | 10855 | 0 | 100,0% |

| Cấu hình | Lượt có token / lượt gọi mạng | Token TB mỗi câu (cục bộ = 0) | Token vào TB (lượt gọi mạng) | Token ra TB | Tỉ lệ token vào lấy từ cache | Lượt bị cắt |
|---|---:|---:|---:|---:|---:|---:|
| b0 | 93/93 | 3135 | 3123 | 248 | 0,0% | 0 |
| b1 | 42/42 | 598 | 1223 | 200 | 0,0% | 0 |

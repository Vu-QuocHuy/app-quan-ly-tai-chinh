# TV1: rà soát nhánh tích hợp và dữ liệu bàn giao

Lập ngày 30/11/2026, cập nhật 01/12/2026. Gốc rà soát: `integration/ai-opt` @ 19d15f4. Bản sửa nằm trên nhánh `fix/tv1-integration-review`.

## 1. B0 so với `main` (luồng OCR)

Cách kiểm: so diff với `main` @ 69bc60a, kèm test hai chiều của cờ. Chưa chạy trên app thật hay Supabase từ xa.

| Phần | Khi tắt cờ |
| --- | --- |
| Ảnh gửi lên | Giống `main`: ≤2 MB gửi nguyên, lớn hơn thì 2048 px, q85 |
| Chặn ảnh trùng, validator | Không chạy |
| Prompt, schema, `generationConfig` của `extract` | Giống `main` nếu không đặt biến override ở mục 3. Không có `thinkingConfig` |
| `requestId` | **Đã sửa:** trước đây B0 vẫn dùng lại ID của tác vụ khi retry, nên server có thể phát lại kết quả đã lưu |
| Cảnh báo ngày ở tương lai | **Đã sửa:** trước đây B0 vẫn hiện cảnh báo này |
| Phân loại dòng hàng | **Đã sửa:** commit 64509a0 (phần TV2) đổi bộ từ khóa và cách so khớp mà không qua cờ. Giờ bộ mới chỉ chạy khi bật `ai.classify.local`; tắt cờ thì dùng lại từ khóa và cách so khớp chuỗi con của `main`. Không thêm cờ mới. **TV2 cần biết thay đổi này** |

Khác `main` và được giữ theo quyết định trong plan:

- Server luôn gọi RPC `ocr_replay`. Thiếu migration `20261122000000` thì OCR trả 503.
- Phản hồi `MAX_TOKENS` luôn bị từ chối.

Phạm vi rà soát này không bao gồm luồng chat.

## 2. Bổ sung cho O5

- Ngày hóa đơn trống hoặc ở tương lai: thêm evidence `invoiceDate` với confidence 0.50. Chỉ chạy khi bật `ai.extract.validator`. Người dùng đổi ngày thì evidence được đánh dấu `correctedByUser`.
- Ô bị gắn cờ (người bán, ngày, các ô tiền) dùng màu cảnh báo của theme (hổ phách ngả nâu) cho viền và dòng nhắc. Trước đây chỉ có dòng chữ xám, trong khi runbook cảnh 6 mô tả là "tô vàng".
- Sửa lỗi có sẵn từ `main`: bấm ô ngày khi ngày OCR vượt quá ngày mai thì `showDatePicker` vi phạm assert. Bộ chọn giờ mở ở hôm nay. Ngày trước năm 2000 mở ở 01/01/2000.

Trên 30 kết quả B1 đã lưu: không kết quả nào thiếu ngày hoặc có ngày ở tương lai, nên **quy tắc ngày báo nhầm 0/30**. Nó cũng **không bắt được** ca sai ngày duy nhất (`mcocr_public_145013rrmow.jpg`, đọc ra 2020-08-10), vì đó là một ngày hợp lệ trong quá khứ.

Không sửa `requestId` ở luồng web và quét hóa đơn nhóm: hai luồng này không tự thử lại.

## 3. Lưu ý khi deploy và đo

Bốn biến sau áp cho **mọi request, kể cả B0**: `AI_EXTRACT_THINKING_LOW`, `AI_EXTRACT_MAX_OUTPUT_TOKENS`, `AI_EXTRACT_MEDIA_RESOLUTION`, `GEMINI_MODEL`.

- Khi demo hoặc đo B0 so với B1: **không đặt** biến nào. O1 bật bằng cờ `ai.extract.thinking_low`.
- Sau mỗi thử nghiệm: gỡ biến đã đặt, trừ khi nhóm quyết định áp dụng cho cả hai cấu hình.

## 4. Dữ liệu độ trễ cho TV4

| File trong `docs/ai-optimization/data/` | Nội dung |
| --- | --- |
| `ocr_latency_b0_b1.csv` | 30 cặp ảnh: độ trễ, token, đúng/sai, file nguồn |
| `ocr_latency_b0.json`, `ocr_latency_b1.json` | Mảng độ trễ (ms) đúng định dạng `make_charts.py` cần |

```bash
python3 tool/benchmark/make_charts.py \
  --latency-b0 docs/ai-optimization/data/ocr_latency_b0.json \
  --latency-b1 docs/ai-optimization/data/ocr_latency_b1.json \
  --out docs/ai-optimization/figures/latency_box_b0_b1.png
```

Lệnh này cần matplotlib 3.9 trở lên (đã thử bằng 3.10.7).

Quy tắc chọn: lần thành công đầu tiên của mỗi ảnh. Trung bình, p50, p95, token và số ca đúng khớp `docs/TV1_OPTIMIZATION_REPORT.md`.

**Phải ghi cạnh biểu đồ:** chỉ gồm request thành công; độ trễ đo từ script, không lấy từ `ai_request_metrics`. Trong các file nguồn đã dùng:

| | Số dòng | Lỗi | HTTP 429 | HTTP 504 |
| --- | ---: | ---: | ---: | ---: |
| B0 | 86 | 39 | 26 | 13 |
| B1 | 45 | 14 | 7 | 7 |

Số lần thử của hai cấu hình không bằng nhau và các đợt đo khác thời điểm, nên **không so tỉ lệ lỗi** giữa B0 và B1 từ bảng này.

## 5. T3.6: `media_resolution=medium`

**Vị trí tham số** (kiểm ngày 30/11/2026): [REST discovery v1beta](https://generativelanguage.googleapis.com/$discovery/rest?version=v1beta) liệt kê `GenerationConfig.mediaResolution` với các enum `MEDIA_RESOLUTION_LOW`, `_MEDIUM`, `_HIGH`. `ai-api` dùng `generateContent`, nên cách đặt ở `extract_config.ts` khớp schema, không cần sửa. [Tài liệu media resolution](https://ai.google.dev/gemini-api/docs/media-resolution) còn mô tả cách đặt theo từng phần nội dung.

**Cách đo:** Supabase local, `gemini-3.6-flash`, `thinking_low` bật, 30 ảnh với payload B1. Lấy lần thành công đầu tiên của mỗi ảnh. 38 request để có đủ 30 kết quả; 8 request lỗi được thử lại. Từng ảnh: `docs/ai-optimization/data/ocr_media_resolution.csv`. File gốc: `artifacts/tv1/t36_*.jsonl` (bị gitignore); 30 dòng CSV đã đối chiếu khớp.

| Chỉ số | B1 mặc định | `medium` |
| --- | ---: | ---: |
| Tổng tiền đúng | 30/30 | 30/30 |
| Ngày đúng | 29/30 | 29/30 |
| Token tổng trung bình | 2.285,9 | 1.770,3 |
| Token ảnh trung bình | file B1 cũ không ghi | 537,4 (527–544) |
| Chi phí ước tính/ảnh, giá đến 31/12/2026 | 0,0022876 USD | 0,0019635 USD (−14,2%) |

**Giới hạn:**

- Mốc B1 là số đo cũ, khác thời điểm với lượt `medium`.
- Token ảnh mặc định không có trong mốc B1. Lượt chạy lại ở mục 7 (16 ảnh, một lượt khác) cho trung bình 1.077 (1.064–1.100).
- File kết quả gốc không ghi cấu hình server. Bằng chứng `medium` có tác dụng là token ảnh trong `usageMetadata`.
- 30 ảnh, trong đó không có ảnh nào bị đọc sai tổng. Kết quả không bảo đảm cho mọi hóa đơn.

**Quyết định:** đạt quy tắc chấp nhận trên 30 ảnh, **chưa áp dụng vào B1**. Tham số mới chỉ bật được bằng biến môi trường, mà biến này đổi cả B0. Muốn áp dụng phải thêm cờ riêng và đo lại B1.

### Đơn giá dùng để ước tính

[Trang giá Gemini API](https://aistudio.google.com/docs/pricing), tra ngày 01/12/2026, gói trả phí Standard, USD cho 1 triệu token. Hai model `gemini-3.6-flash` và `gemini-3.8-flash` cùng giá.

| Giai đoạn | Đầu vào | Đầu ra, gồm suy luận | B0 → B1 mỗi ảnh (30 cặp) |
| --- | ---: | ---: | ---: |
| Đến 31/12/2026 | 0,75 | 3,75 | 0,00611 → 0,00229 USD (−62,6%) |
| Từ 01/01/2027 | 1,50 | 7,50 | 0,01222 → 0,00458 USD (−62,6%) |

Công thức: `(token đầu vào × giá vào + (token tổng − token đầu vào) × giá ra) / 1.000.000`. Các lượt đo dùng gói miễn phí, nên đây là chi phí ước tính, không phải hóa đơn thật.

## 6. T3.5: Gemini 3.8 Flash

**Chưa đo được, chưa hoàn thành.** Yêu cầu ngắn gửi thẳng tới `gemini-3.8-flash` trả HTTP 503 `UNAVAILABLE` (quá tải) ngày 30/11 và ngày 01/12/2026. Một lượt thử qua `ai-api` trả 504. App tiếp tục dùng 3.6.

Hai model đang cùng đơn giá, nên 3.8 chỉ rẻ hơn cho mỗi ảnh nếu dùng ít token hơn. Điều này chưa được đo. Các con số "3.8 rẻ bằng một nửa" hoặc "khoảng 27 USD/tháng" trong tài liệu kế hoạch không khớp trang giá hiện tại.

## 7. Chạy lại trên bản tích hợp bằng Gemini thật

Ngày 30/11/2026. Server là Supabase **local** dựng mới trên máy (toàn bộ migration chạy được từ đầu), không phải project dev. 10 cờ `ai.*` bật trên server, không đặt biến override. Ảnh do code tại thời điểm đo xuất ra. Model `gemini-3.6-flash`, gói miễn phí.

| Chỉ số (16 ảnh thành công) | Kết quả |
| --- | --- |
| Tổng tiền đúng | 16/16 |
| Ngày đúng | 15/16, sai ở `mcocr_public_145013rrmow.jpg` (ca sai đã biết) |
| Đúng/sai từng ảnh so với số B1 cũ | Không ảnh nào đổi |
| Token trung bình | 2.269; số B1 cũ trên cùng 16 ảnh là 2.268 |
| Token ảnh | Trung bình 1.077 (1.064–1.100) |

Mục "chạy lại 5 ảnh" đã đạt. Đây không phải lượt đo đủ 30 ảnh.

Các file đã lưu có 46 request: 16 thành công, 21 lỗi HTTP 504, 7 lỗi 429, 2 lỗi 502. Ngoài ra có 3 request thử một ảnh (1 lỗi 504). **Tỉ lệ 504 cao** (server chờ tối đa 30 giây), chưa rõ nguyên nhân; đây là rủi ro khi demo. Độ trễ đo qua máy local nên không so với số đo cũ. File gốc ở `artifacts/tv1/integrated/flash36/` (bị gitignore).

Hạn mức gói miễn phí là 20 request mỗi ngày (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`), [tính theo project](https://aistudio.google.com/docs/rate-limits). [Điều khoản API của Google](https://developers.google.com/terms) mục 2.d không cho phép lách giới hạn. Theo cách chúng tôi hiểu, việc luân phiên key của nhiều project hoặc tài khoản để vượt hạn mức thuộc trường hợp này. Đo tiếp bằng một key qua nhiều ngày, hoặc dùng key trả phí.

Công cụ đo đã sửa:

- `export_ocr_payloads_test.dart` không truyền cờ ảnh 1600 px, nên trên bản tích hợp không xuất được ảnh B1. Giờ dùng `FINMI_BENCH_IMAGE_1600=true`. Trên 30 ảnh mẫu (đều ≤1600 px), ảnh B0 và B1 trùng từng byte với ảnh đã đo trước đây. Trên 8 ảnh lớn, dung lượng giảm từ 2.548.222 xuống 1.251.592 byte.
- `benchmark_tv1_receipts.py` ghi thêm `image_tokens` (để kiểm T3.6) và `requested_model` (tham số `--model`, để kiểm T3.5).
- `README_tv1_benchmark.md`: bật low thinking bằng cờ, không dùng biến môi trường khi so B0 với B1.

## 8. Kiểm tra đã chạy (01/12/2026)

| Kiểm tra | Kết quả |
| --- | --- |
| `flutter analyze` | Không có lỗi |
| `flutter test` | 784/784 |
| `flutter test tool/replay_tv1_warnings_test.dart` | Báo nhầm 0/30, bắt 30/30 lỗi tổng tiền mô phỏng |
| `deno test` cho `supabase/functions/_shared/` và `tool/benchmark/failover_test.ts` (Deno 2.9.6) | 35/35 |
| `deno check` ba function `ai-api`, `ai-worker`, `health` | Đạt |
| `python -m unittest` cho `tool/benchmark`, `tool/demo` | 46/46, 19/19 |
| `tool/demo/controller`: kiểm hợp đồng (Python), `node --test` | 38 đạt (1 bỏ qua), 20/20 |

Ảnh chụp màn rà soát được dựng bằng widget test ở khổ 390 dp với theme sáng. Chưa thử trên điện thoại thật hay trình duyệt thật.

## 9. Còn lại

| Việc | Trạng thái |
| --- | --- |
| T3.5 (Gemini 3.8) | Chưa đo được, xem mục 6 |
| Gửi dữ liệu độ trễ cho TV4 | File đã có, chờ commit và push |
| Thử app thật: cảnh 4–6, 5 ảnh trùng (M10), token `extract` trong `ai_request_metrics` | Chưa làm. Cảnh demo là việc của TV4 (T2.7); thử thêm để kiểm phần code TV1 đã sửa |
| T6.1 (P2) đo bộ nhớ và thời gian xử lý ảnh | Cần điện thoại Android thật |
| Đoạn TV1 trong báo cáo (T5.3) | TV1 viết lại bằng giọng của mình |

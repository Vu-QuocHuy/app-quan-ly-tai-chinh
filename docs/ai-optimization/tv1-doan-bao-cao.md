# TV1: dàn ý và bảng số cho đoạn báo cáo (T5.3)

Lập ngày 01/12/2026. **Đây không phải đoạn báo cáo hoàn chỉnh.** TV1 tự viết lại bằng giọng của mình. Chưa có bản nháp v2 của báo cáo, nên cột của các bảng dưới đây là đề xuất; có bản nháp thì làm theo cột của bản đó.

Viết tắt nguồn: `BC` = `docs/TV1_OPTIMIZATION_REPORT.md`; `RS` = `docs/ai-optimization/tv1-ra-soat.md`; các file CSV nằm trong `docs/ai-optimization/data/`.

## Bảng 5.3: `media_resolution`

30 ảnh, `gemini-3.6-flash`, `thinkingLevel=low`. Nguồn: `ocr_media_resolution.csv`, RS mục 5.

| Chỉ số | B1 mặc định | `medium` |
| --- | ---: | ---: |
| Tổng tiền đúng | 30/30 | 30/30 |
| Ngày đúng | 29/30 | 29/30 |
| Token tổng trung bình/ảnh | 2.285,9 | 1.770,3 (−22,6%) |
| Token ảnh trung bình | file B1 này không ghi | 537,4 (527–544) |
| Chi phí ước tính/ảnh, giá đến 31/12/2026 | 0,0022876 USD | 0,0019635 USD (−14,2%) |

Phải ghi kèm:

- **`medium` không nằm trong B1.** Nó đạt quy tắc trên mẫu này nhưng chưa được áp dụng.
- Số B1 mặc định đo ở thời điểm khác với lượt `medium`.
- Token ảnh mặc định, trung bình 1.077 (1.064–1.100), lấy từ một lượt khác trên 16 ảnh (RS mục 7). Không đặt chung một cột như đo cặp.
- 38 request để có đủ 30 kết quả; 8 request lỗi được thử lại.

## Bảng 6.4: B0 so với B1

30 cặp ảnh, `gemini-3.6-flash`, lấy lần thành công đầu tiên của mỗi ảnh. Nguồn: `ocr_latency_b0_b1.csv`, BC phần 1.

| Chỉ số | B0 | B1 | Thay đổi | Kỳ vọng trong phân công |
| --- | ---: | ---: | ---: | --- |
| Token/hóa đơn, trung bình (M1) | 3.305,2 | 2.285,9 | −30,8% | Giảm 35–55%: **chưa đạt** |
| Token suy luận, trung bình | 1.024,8 | 0 | −100% | |
| Token đầu ra, trung bình | 185,6 | 191,1 | +2,9% | |
| Độ trễ trung bình | 14.457 ms | 7.022 ms | −51,4% | |
| Độ trễ p50 (M3) | 11.252 ms | 6.020 ms | −46,5% | |
| Độ trễ p95 (M3), xem chú thích | 27.204 ms | 13.642 ms | −49,9% | p95 giảm 25–40% |
| Tổng tiền đúng (M4) | 30/30 | 30/30 | | Không kém B0 |
| Ngày đúng (M4) | 29/30 | 29/30 | | |
| Chi phí ước tính/hóa đơn, giá đến 31/12/2026 | 0,0061102 USD | 0,0022876 USD | −62,6% | |
| Chi phí ước tính/hóa đơn, giá từ 01/01/2027 | 0,0122205 USD | 0,0045752 USD | −62,6% | |

B1 tốn ít token hơn ở 30/30 ảnh và nhanh hơn ở 27/30 ảnh.

**Chú thích p95, cần chọn một:** bảng trên dùng nội suy tuyến tính, giống p50, script đo và view trong database. BC đang ghi 27.302 → 14.404 ms (−47,2%) theo cách lấy hạng gần nhất. Đổi hay giữ thì BC và báo cáo chung phải khớp nhau (RS mục 4).

Đơn giá (USD cho 1 triệu token, vào / ra, gói trả phí Standard, [trang giá](https://aistudio.google.com/docs/pricing) tra ngày 01/12/2026): 0,75 / 3,75 đến 31/12/2026; 1,50 / 7,50 từ 01/01/2027. Token suy luận tính theo giá đầu ra.

Phải ghi kèm:

- Mức giảm token và độ trễ trên 30 ảnh đến **hoàn toàn từ `thinkingLevel=low`** (O1). Ảnh trong mẫu đều ≤1600 px nên B0 và B1 gửi ảnh giống hệt nhau.
- Độ trễ **chỉ tính request thành công**, đo từ script, không lấy từ `ai_request_metrics`. Các đợt đo khác thời điểm. p95 trên 30 ảnh chỉ mang tính mô tả.
- Không so tỉ lệ lỗi B0 với B1: số lần thử không bằng nhau và đo khác thời điểm (RS mục 4).
- Chi phí là **ước tính theo giá niêm yết**. Các lượt đo dùng gói miễn phí, không có hóa đơn thật.
- 30/30 tổng đúng không chứng minh tỉ lệ lỗi bằng 0.

**Gemini 3.8 Flash: chưa đo.** Request thử trả 503 (quá tải) ngày 30/11 và 01/12/2026; một lượt qua `ai-api` trả 504 (RS mục 6). TV1 đã quyết định ngừng thử và giữ 3.6; chưa ghi nhận xác nhận của nhóm về việc bỏ T3.5. Không viết 3.8 rẻ hơn: hai model cùng đơn giá, và số token của 3.8 chưa được đo.

## Bảng 6.6: chi phí OCR mỗi hóa đơn

TV1 chỉ cung cấp số này. Bảng cho 100 và 200 người dùng thuộc TV4, vì cần cả số đo chat.

| Giai đoạn giá | B0 | B1 |
| --- | ---: | ---: |
| Đến 31/12/2026 | 0,0061102 USD | 0,0022876 USD |
| Từ 01/01/2027 | 0,0122205 USD | 0,0045752 USD |

Không gồm: request lỗi hoặc thử lại, và ảnh trùng bị chặn.

## O1–O5

### O1: giảm suy luận của model

- **Vấn đề:** ở B0, trung bình 1.024,8 trong 3.305,2 token mỗi hóa đơn là token suy luận.
- **Cách làm:** đặt `thinkingLevel=low`, bật bằng cờ `ai.extract.thinking_low`.
- **Kết quả:** xem bảng 6.4. Tổng và ngày đúng/sai không đổi trên từng ảnh.
- **Giới hạn:** 30 ảnh; số đo gắn với `gemini-3.6-flash`, không chuyển sang model khác.

### O2: ảnh đầu vào 1600 px và EXIF

- **Vấn đề:** bản cũ gửi nguyên ảnh ≤2 MB, kể cả ảnh có cạnh dài hơn 1600 px.
- **Cách làm:** xoay theo EXIF, thu cạnh dài về 1600 px, JPEG chất lượng 80; cờ `ai.extract.image_1600`.
- **Kết quả (M2):** 14 ảnh thật trên 1600 px: 4.874.337 → 2.235.041 byte (−54,15%). **30 ảnh mẫu chính: giảm 0%.** 8 cặp gọi Gemini sau khi thử lại: hai cấu hình cùng đúng tổng 8/8, ngày 7/8. Nguồn: BC phần 2.
- **Giới hạn:** chưa chứng minh resize làm giảm token Gemini (3.200,9 → 3.128,8 trên 8 ảnh). Ảnh −69,47% trong BC là ảnh được phóng to để mô phỏng; không trình bày như ảnh thật. Chưa đo bộ nhớ và thời gian xử lý ảnh trên điện thoại (T6.1).

### O3: trần token đầu ra

- **Vấn đề:** phản hồi bị cắt vì hết token có thể làm hóa đơn thiếu dòng.
- **Cách làm:** từ chối phản hồi `MAX_TOKENS` (áp cho cả B0, khác `main`, RS mục 1). Trần 4096 chỉ đặt được bằng biến môi trường, **không mặc định và không nằm trong cấu hình B1**.
- **Kết quả:** với trần 4096, hóa đơn thật 20 dòng và văn bản mô phỏng 45 dòng đủ dòng, đúng tổng và ngày. Nguồn: BC mục "Kiểm tra trần output".
- **Giới hạn:** chỉ một ảnh thật nhiều dòng; chưa tạo được ca Gemini thật trả `MAX_TOKENS`.

### O4: chặn ảnh trùng và chống xử lý lặp

- **Vấn đề:** đường cũ gọi model trước rồi mới phát hiện hóa đơn trùng.
- **Cách làm:** tra SHA-256 trên máy trước khi gọi (cờ `ai.extract.precheck_dedup`); server lưu kết quả theo `requestId` và hash nội dung.
- **Kết quả (M10):** kiểm tra tự động 0/5 lượt gọi. Trên app web ngày 01/12/2026: 5 ảnh đã lưu, chọn lại, **0 lượt `extract`** (RS mục 10). Phát lại ở backend: 83 ms, lượt gốc 9.491 ms, một lần đo trên Supabase local (BC phần 3).
- **Giới hạn:** chỉ chặn ảnh **đã lưu** và **trùng từng byte**. Ảnh chụp lại hoặc mã hóa lại không bị chặn. Đường web không truyền `requestId`; phần này chỉ kiểm bằng test tự động và phép phát lại. Chưa thử trên điện thoại.

### O5: cảnh báo theo quy tắc

- **Vấn đề:** backend luôn trả confidence 0,75 cho tổng tiền, đúng bằng ngưỡng tô cảnh báo, nên ô Tổng không bao giờ được tô.
- **Cách làm:** kiểm số học (tổng, thuế, giảm giá, dòng hàng) và ngày (trống hoặc ở tương lai); trường vi phạm hạ xuống 0,50; cờ `ai.extract.validator`. 0,50 là mức cờ theo quy tắc, **không phải xác suất** do model ước lượng.
- **Kết quả (M5):** bắt 30/30 lỗi tổng tiền **mô phỏng** (cộng thêm 10.000 đồng); báo nhầm 0/30. Trên app web: ô Tổng được tô khi bóp méo, ô ngày được tô với ngày ở tương lai (RS mục 10).
- **Giới hạn:** **chưa đo được trên lỗi thật** vì mẫu không có tổng nào đọc sai, nên không so được với kỳ vọng >80%. Quy tắc ngày **không bắt được** ca sai ngày duy nhất, vì ngày đọc sai vẫn là ngày hợp lệ trong quá khứ. Ca thiếu ngày chỉ có test tự động.

## Độ ổn định (nên nêu ở phần hạn chế)

- Lượt chạy lại trên bản tích hợp ngày 30/11: trong 46 request đã lưu có 16 thành công, 21 lỗi 504, 7 lỗi 429, 2 lỗi 502 (RS mục 7).
- Ngày 01/12, khi thử app: 1 lỗi 504 trong 13 request, thuộc B0 (RS mục 10).
- Chưa rõ nguyên nhân. Server chờ Gemini tối đa 30 giây, giống `main`. Không suy ra tỉ lệ lỗi từ hai đợt này.

## Quy tắc khi viết

- Không tuyên bố kỹ thuật nào là mới.
- Không dùng con số khoảng 27 USD/tháng hay câu "3.8 rẻ bằng một nửa": không khớp trang giá tra ngày 01/12.
- Bảng 3.2 (cấu hình) và việc sửa định dạng chung thuộc TV4.
- **Trước khi trình bày:** BC phần 1 ghi các đợt đo 16–18/11 đã dùng nhiều key. Hạn mức tính theo project, và điều khoản API của Google không cho phép lách giới hạn (RS mục 7). Giữ nguyên ghi chép, và chuẩn bị trả lời nếu được hỏi.

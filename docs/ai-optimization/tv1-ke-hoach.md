# TV1: danh sách việc chuẩn và kế hoạch hoàn thiện

Lập ngày 30/11/2026, nhánh `fix/tv1-integration-review` (gốc `integration/ai-opt` @ 19d15f4, trùng remote lúc lập).

## 0. Nguồn và thứ tự ưu tiên

Khi các nguồn khác nhau, theo thứ tự: mục "Quyết định" của plan → `BAN_GIAO.md` mục TV1 → plan `2026-11-27-ai-optimization-finalization-demo.md` → `KE_HOACH_HOAN_THIEN_VA_DEMO.md` → phân công gốc (`ph_ng_ph_p_t_i_u_ai_cho_finmi (1).md`). Hai file đề xuất (`DE_XUAT...`, `TONG_HOP...`) không giao việc theo thành viên: VG-Cascade, ROI, chỉ số thiết bị là **việc mới**, không thuộc danh sách này.

Chưa có trong repo: **bản nháp báo cáo v2** (có Bảng 3.2, 5.3, 6.4, 6.6). Hai file `.docx` ở gốc repo không có đoạn nào khớp từ khóa tối ưu OCR.

> **Cập nhật 01/12/2026.** Số liệu và trạng thái mới nhất ở `tv1-ra-soat.md`; các mục dưới đây là kế hoạch lúc lập. Đã làm: B2 (QĐ3 xong, bộ phân loại dòng hàng sau cờ `ai.classify.local`), B3 (kiểm thử đạt), B4 (hồ sơ đã chuẩn hóa). QĐ1: chưa đưa `medium` vào B1. T3.5: chưa đo được (3.8 trả 503). Đính chính: giải mã ảnh native có trong T6.1 (TV1, P2, chỉ khi bộ nhớ đỉnh >150 MB); cảnh demo 4–6 thuộc T2.7 của TV4, TV1 xử lý khi có lỗi. Còn: commit, push, thử app thật, T6.1, đoạn báo cáo.

## 1. Code theo phân công gốc

| Mã | Yêu cầu | Trạng thái |
| --- | --- | --- |
| O1 | `thinkingLevel: low` sau cờ `ai.extract.thinking_low` | Xong |
| O3 | Giới hạn `maxOutputTokens` | Khác bản gốc theo plan: trần là tùy chọn qua biến môi trường, không đặt mặc định; từ chối `MAX_TOKENS` đã có |
| O2 | 1600 px, q75–80, xoay EXIF, sau cờ | Xong (q80) |
| O4 | Hash trước khi gọi, giữ `requestId` khi thử lại | Xong; đã sửa B0 trong bản chưa commit |
| O5 | Lệch tổng/dòng hàng, ngày không hợp lệ → 0.50, UI cảnh báo | Xong; phần ngày và màu cảnh báo trong bản chưa commit |

## 2. Chỉ số phải bàn giao cho TV4

| Mã | Kỳ vọng trong phân công | Đã đo | Điều phải nói rõ |
| --- | --- | --- | --- |
| M1 token/hóa đơn | Giảm 35–55% | 3305 → 2286 (−30,8%) | **Thấp hơn kỳ vọng.** `medium` (1770) chưa thuộc B1 |
| M2 KB ảnh | Giảm 30–45% | −54,15% trên 14 ảnh >1600 px | Trên 30 ảnh mẫu: giảm 0% vì ảnh đều ≤1600 px |
| M3 p50/p95 | p95 giảm 25–40% | p50 11252 → 6020; p95 27302 → 14404 ms | Chỉ lượt thành công, đo từ script, không lấy từ `ai_request_metrics` |
| M4 đúng tổng/ngày | Tổng không kém B0 | 30/30, ngày 29/30 ở cả hai | Đạt |
| M5 cảnh báo trường sai | >80% | 30/30 lỗi **mô phỏng**, báo nhầm 0/30 | Chưa đo được trên lỗi thật (mẫu có 0 tổng sai). Không bắt được ca sai ngày hợp lệ |
| M10 chặn ảnh trùng | 5 ảnh, tiết kiệm 100% token | 0/5 lượt gọi trong bài kiểm tra | Chưa thử trên app thật/điện thoại |

Chưa kiểm: token của `extract` có được ghi đúng vào `ai_request_metrics` hay không.

## 3. Việc sau tích hợp

| Việc | Trạng thái | Còn thiếu |
| --- | --- | --- |
| Rà soát B0 = `main` | Làm xong phần OCR | `line_category_classifier.dart` không sau cờ nên B0 khác `main` (QĐ3). Hai khác biệt được plan giữ: `ocr_replay`, từ chối `MAX_TOKENS` |
| Chạy lại 5 ảnh | Xong (16 ảnh, Supabase local) | Không đo trên project dev |
| T3.5: 3.8 so với 3.6 | **Chưa đo** | 30 ảnh 3.8, `ocr_model_compare.csv`, quyết định; nếu nhận 3.8 thì tính lại chi phí 200 người dùng |
| T3.6: `media_resolution` | Đã đo 30 ảnh; số liệu CSV khớp kết quả gốc 30/30 | Xem mục 4 |
| Dữ liệu độ trễ cho TV4 | File đã có | Chưa push |
| T6.1 RAM/thời gian ảnh 12 MP (P2) | Chưa làm | Cần điện thoại thật (QĐ4) |

## 4. Hồ sơ cần chuẩn hóa

- T3.6: plan yêu cầu tên `ocr_media_resolution.csv`, file hiện là `ocr_media_resolution_compare.csv`.
- T3.6: chi phí chỉ ghi "giá Standard", **thiếu URL và ngày tra giá**.
- T3.6: ghi rõ mốc B1 là số đo cũ (khác thời điểm), token ảnh mặc định lấy từ 16 ảnh đo lại; file kết quả gốc không lưu cấu hình server; nguồn tài liệu tham số phải có trong commit.
- Plan, mục "Quyết định": hai dòng T3.5, T3.6 còn `…`.
- `tv1-ra-soat.md`: mục 7 còn ghi 10 ảnh (thực tế 16); phần T3.6 nằm trong "Còn chờ"; bảng chờ đã cũ; câu "chấp nhận medium" phải khớp QĐ1.
- `TV1_OPTIMIZATION_REPORT.md`: cập nhật bảng tóm tắt đầu file, mục 2 ở trên, kết quả tích hợp.
- `BAN_GIAO.md`: tích ô theo đúng trạng thái.
- `demo-runbook.md`: dòng chờ số của TV1 (chi phí cảnh 4, dữ liệu độ trễ).

## 5. Quyết định phải chốt trước (đổi muộn sẽ phải làm lại)

| Mã | Câu hỏi | Đề xuất | Nếu chọn khác thì phải làm lại |
| --- | --- | --- | --- |
| QĐ1 | Có đưa `medium` vào B1? | **Không.** Ghi "đạt trên 30 ảnh, chưa áp dụng". Không đặt biến môi trường vì nó áp cả B0 | Thêm cách gate bằng cờ, test, đổi số B1 trong báo cáo, runbook, slide, demo |
| QĐ2 | Hạn cuối cho T3.5? | Chọn một ngày; quá hạn thì giữ 3.6, ghi "chưa đo". Giữ 3.6 cho bản demo | Đổi sang 3.8 thì phải đo lại `medium` trên 3.8, tính lại chi phí, cập nhật số và demo |
| QĐ3 | Bộ phân loại dòng hàng làm B0 khác `main` | Đọc diff rồi đưa thay đổi sau cờ phân loại sẵn có, không thêm cờ mới | Nếu giữ nguyên: ghi rõ ngoại lệ trong báo cáo |
| QĐ4 | Làm T6.1? | Chỉ làm khi có điện thoại thật, và đo **trước** khi đóng băng code | Nếu đỉnh >150 MB, plan yêu cầu thêm cờ và migration |

## 6. Thứ tự thực hiện

| Bước | Việc | Điều kiện qua bước |
| --- | --- | --- |
| B1 | Chốt QĐ1–QĐ4; lấy bản nháp báo cáo v2 và hạn nộp | Có đủ câu trả lời |
| B2 | Sửa code còn lại (QĐ3; QĐ4 nếu làm), có test hai chiều của cờ | Hết thay đổi code dự kiến |
| B3 | Kiểm một lượt: `flutter analyze`, `flutter test`, replay cảnh báo, test Deno, test Python (matplotlib ≥3.9), `git diff --check`, quét key | Tất cả đạt |
| B4 | Chuẩn hóa dữ liệu và hồ sơ (mục 4) | Các file nói cùng một bộ số |
| B5 | Commit (cần đồng ý) | Không có key và file riêng |
| B6 | Thử app thật B0/B1: cảnh 4–6, M10 với 5 ảnh, token trong `ai_request_metrics`, theo dõi lỗi 504. Cần backend; deploy từ xa cần đồng ý, migration `20261122000000` trước function | Lỗi tìm được → sửa rồi quay lại B3 |
| B7 | Push, mở PR vào `integration/ai-opt` (cần đồng ý) | TV4 lấy được dữ liệu |
| B8 | T3.5 trong hạn QĐ2: thử 1 ảnh trước, còn quá tải thì dừng | Có CSV và quyết định, hoặc ghi "chưa đo" |
| B9 | Đoạn TV1 và Bảng 5.3, 6.4, 6.6; TV1 viết lại bằng giọng của mình | Số khớp mục 2 |

B8 chạy song song được vì không đổi code. Mọi lượt đo dùng một key trong hạn mức của nó.

## 7. Định nghĩa "TV1 xong"

- [ ] Code O1–O5 đã commit, B3 đạt, các ngoại lệ B0 ≠ `main` được ghi
- [ ] M1–M5, M10 có số hoặc ghi rõ chưa đo được, kèm giới hạn
- [ ] T3.5 và T3.6 có CSV và quyết định trong plan (T3.5 quá hạn: ghi chưa hoàn thành)
- [ ] TV4 nhận được dữ liệu độ trễ
- [ ] Cảnh 4–6 đã chạy trên app thật, hoặc ghi rõ chưa thử
- [ ] Đoạn báo cáo TV1 đã nộp

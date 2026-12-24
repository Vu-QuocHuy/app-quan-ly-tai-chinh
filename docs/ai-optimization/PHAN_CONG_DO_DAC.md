# Phân công việc còn lại (nhóm 4), cập nhật 18/12/2026

Đây là **tài liệu duy nhất** để chia việc. Bản trước (17/12) đã xong gần hết; mục 1 ghi những gì đã có, mục 3 là việc còn lại.

## 1. Đã xong

| Phần | Kết quả | Ai |
|---|---|---|
| Đo chat 100 câu B0 và B1 trên Redmi (D2) | Lượt gọi LLM 223 xuống 49 (−78%), token −81%, p95 17,1 s xuống 10,9 s, đúng số liệu 33/37 lên 37/37, 0 lệnh ghi định tuyến nhầm. Dữ liệu: [chat_100_20261218](data/device_redmi_note11/chat_100_20261218/README.md) | TV4 |
| Cải thiện chat trước khi đo (nhánh `feat/tv4-d2-chat`) | Bỏ lượt gọi thừa cho 10 câu chỉ đọc; ghi khoản chi/thu đơn giản ngay trên máy; đọc số bằng chữ ("ba mươi lăm nghìn"); từ chối ngay câu ngoài phạm vi; "hóa đơn gần đây" sắp theo ngày hóa đơn; bộ đo chạy câu đọc trước, câu ghi sau | TV4 |
| Giá trị kỳ vọng tháng 12 (D3) | Đã sửa Q03, Q12 trong `seed_expectations.json` | TV4 |
| Tệp mô hình trong APK (B1) | KIE đúng bản v2 (TV1). Nhận dạng chữ là bản INT8 gốc, MD5 `42ebb461…`, thay lại ngày 12/12 (TV4 kiểm) | TV1, TV4 |
| B3, B4 | Theo đề xuất của TV1, các ô Whisper, PhoWhisper, PP-OCRv6 ghi "không đo". Đã rà code OCR song song | TV1 |
| Báo cáo bản v3 | Đã điền Bảng 4.1, 5.1, Hình 3.3; sửa phần 9Router (không còn dự phòng Gemini); bỏ các chỗ ghi "thẻ xác nhận" cho lệnh ghi vì app đang ghi ngay | TV4 |

Báo cáo v3 còn **2 ô `{{...}}`** trong nội dung (B5, C5), tên thành viên ở trang bìa (D5) và 1 hình chờ (B6).

## 2. Có cần đo thêm không

Lý do chi tiết, kèm khoảng tin cậy và hướng dẫn đo trên máy ảo Android 17: [CO_MAU_VA_DO_TIEP.md](CO_MAU_VA_DO_TIEP.md).

| Phép đo | Cần không | Lý do |
|---|---|---|
| Chấm tay 30 câu suy luận và mơ hồ (C5) | **Bắt buộc** | Chấm tự động chỉ phủ 37 câu số liệu. Không có C5 thì không chứng minh được CH-2 không làm giảm chất lượng câu trả lời |
| Đo chat lượt thứ hai | Nên làm nếu còn 1 ngày | Hiện mỗi cấu hình chỉ 1 lượt. Lượt thứ hai cho biết số có ổn định không. Mỗi tài khoản chỉ đủ hạn mức cho 1 lượt B0 mỗi ngày |
| OCR trên 313 ảnh MC-OCR test bằng điện thoại | Không bắt buộc | Độ đúng đã đo trên máy tính với tập lớn; Redmi đo 30 ảnh cho độ trễ. Chỉ làm nếu thừa thời gian |
| Máy ảo Android 17 (A4 và V1–V3) | Không bắt buộc, nên làm nếu có người có máy ảo | Chỉ dùng cho độ đúng và tương thích trang 16 KB, không dùng cho độ trễ. Chi tiết ở mục 5 của tài liệu cỡ mẫu |

## 3. Việc còn lại

```
Làm ngay, song song
  TV2  C5 Chấm tay 30 câu              ─┐
  TV2  C6 Review PR feat/tv4-d2-chat     │
  TV1  B5 Số liệu phân tích lỗi tổng tiền │
  TV1  B6 Hình 3.5 (hoặc bỏ)             │
  TV3  A5 Đổi mật khẩu demo, xóa khỏi repo
  TV4  D5 Tên thành viên ở trang bìa     │
                                         ▼
Sau C5, B5, B6
  TV4  D6 Điền nốt, gửi báo cáo bản cuối
  Cả nhóm  E1 Soát, E2 merge, E3 tập demo
Sau khi chốt số (không đo lại)
  TV2  C7 Sửa lỗi chat: xác nhận trước khi ghi, trả nợ, báo hết hạn mức
```

### TV1

**B5. Tỉ lệ sai tổng tiền do chọn nhầm dòng** (ô tô vàng ở Mục 3.2.1). Chờ: không.
- Từ kết quả chấm MC-OCR trên máy tính, đếm trong các ảnh sai tổng tiền: bao nhiêu ảnh có số đúng nằm trong văn bản OCR (lỗi chọn dòng), bao nhiêu ảnh đọc sai chữ.
- Xong khi: gửi "x/y ảnh sai tổng tiền có số đúng trong văn bản OCR" kèm tên tệp kết quả. Không có số thì báo để TV4 viết lại câu đó không dùng tỉ lệ.

**B6. Hình 3.5: đường cong độ phủ và độ chính xác theo mức tin cậy.** Chờ: không.
- Trục ngang: tỉ lệ ảnh được tự chốt. Trục dọc: độ đúng tổng tiền của phần được tự chốt. Mỗi cấu hình một đường (trước và sau khi thêm bằng chứng số học) nếu có số.
- Xong khi: gửi ảnh PNG và tệp số liệu. Không kịp thì báo để TV4 bỏ hình.

**B7. Mở PR bản sửa giải phóng bitmap** (từ B4). Không chặn báo cáo.

### TV2

**C5. Chấm tay 30 câu suy luận và mơ hồ.** Chờ: không. **Việc chặn báo cáo.**
- Mở [cham_tay_suy_luan.csv](data/device_redmi_note11/chat_100_20261218/cham_tay_suy_luan.csv) (Excel đọc được). Mỗi dòng có câu hỏi, câu trả lời B0 và B1 đặt cạnh nhau.
- Điền `diem_b0`, `diem_b1` theo thang: **2** đúng số liệu và trả lời đúng ý; **1** đúng một phần hoặc lan man; **0** sai số liệu, từ chối nhầm, hoặc không trả lời câu hỏi. Đối chiếu số liệu với `tool/demo/seed_expectations.json` (tháng 12/2026).
- Ghi lý do ngắn ở cột `ghi_chu` cho mọi câu dưới 2 điểm.
- Xong khi: gửi lại file đã điền. TV4 tính tổng điểm và điền ô "chấm tay" ở Bảng 5.1.

**C6. Review PR `feat/tv4-d2-chat` vào `feat/optimization`.** Chờ: TV4 tạo PR.
- Phần chat là việc của TV2. Đọc kỹ `chat_routing_rules.dart` (luật chỉ đọc mới), `local_write_parser.dart` (ghi trên máy) và `chat_screen.dart` (chỗ nối vào luồng). Thử vài câu trên app.
- Xong khi: approve hoặc ghi góp ý trên PR.

**C7. Sửa lỗi chat phát hiện khi đo.** Chờ: báo cáo đã chốt số. Các sửa này đổi hành vi chat, nên làm sau khi chốt số và **không đo lại**.
1. Lệnh ghi qua chat được lưu ngay, không hỏi xác nhận (cả B0 và B1).
2. "Tôi trả nợ anh Minh 1 triệu" tạo thêm khoản nợ mới. Cần loại lệnh trả nợ gọi `recordPayment` của `debt_repository`, và sửa cả prompt trong `supabase/functions/ai-api`.
3. Hết hạn mức (`AI_COST_BUDGET_EXCEEDED`) thì app báo "ngoại tuyến". Nên báo rõ "đã hết lượt AI hôm nay".

**C3. Demo web B0/B1** (từ bản 17/12). Không kịp thì demo chat B0/B1 bằng AI Lab trên điện thoại.

### TV3

**A5. Đổi mật khẩu hai tài khoản demo.** Chờ: không.
- Mật khẩu đang nằm trong `PHAN_CONG_NHOM4_17-12.md` ở gốc repo (commit `e56b1db`). Đổi mật khẩu trên Supabase, xóa mật khẩu khỏi tệp đó bằng một commit mới, gửi mật khẩu mới riêng cho TV4.

**A6. Ghi chú hạn mức cho lần đo sau.** Máy chủ có **hai** lớp hạn mức mỗi tài khoản mỗi ngày (giờ UTC, đặt lại lúc 7:00 giờ Việt Nam): `ai_usage_daily` (500 request) và `ai_cost_usage` (1.000 đơn vị, mỗi lượt chat tốn 2). Muốn đo lại trong ngày thì xóa dòng hôm nay của tài khoản demo ở **cả hai** bảng.

**A4. Máy ảo Android 16/17 trang 16 KB** (không bắt buộc).

### TV4 (Dương)

**D5. Tên và mã sinh viên ở trang bìa.** Chờ: không.

**D6. Báo cáo bản cuối.** Chờ: C5, B5, B6.
- Điền điểm chấm tay, câu B5, Hình 3.5 (hoặc bỏ), rồi gửi Word và PDF.

### Cả nhóm

- **E1. Soát báo cáo v3:** TV1 chương 3 và Mục 4.3; TV2 Mục 4.1, 4.2 và Bảng 4.1; TV3 Mục 2.5 và 5.2. Góp ý bằng bình luận trong Word.
- **E2. Merge:** `feat/tv4-d2-chat` vào `feat/optimization` sau khi TV2 review.
- **E3. Tập demo:** OCR trước/sau trên Redmi (chế độ máy bay), chat B0/B1, nhập giọng nói ("chi ba mươi lăm nghìn cà phê" giờ được ghi ngay trên máy).

## 4. Tóm tắt theo người

| Người | Làm ngay | Làm sau |
|---|---|---|
| TV1 | B5 số phân tích lỗi, B6 Hình 3.5 | B7 PR bitmap, E1 |
| TV2 | **C5 chấm tay 30 câu**, C6 review PR | C7 sửa lỗi chat, C3 demo, E1 |
| TV3 | A5 đổi mật khẩu demo | A4 máy ảo (nếu kịp), E1 |
| TV4 | D5 trang bìa | D6 báo cáo bản cuối, E3 |

## 5. Quy ước

- **Code:** nhánh `feat/tvX-<việc>` tách từ `feat/optimization`, PR vào `feat/optimization`.
- **Bí mật:** không commit `config/supabase.local.json`, khóa API, `.env`, mật khẩu.
- **APK:** `finmi_ailab_supabase_profile.apk` (build 18/12, có các thay đổi chat mới) trên Drive nhóm.
- **Đo chat lại:** làm đúng quy trình trong [README của dữ liệu đo](data/device_redmi_note11/chat_100_20261218/README.md): reset tài khoản, xóa dữ liệu app, tạo 3 khoản nợ, chạy "Chỉ B0" và "Chỉ B1" trên hai tài khoản trong cùng một ngày. Không đóng màn chat khi đang chạy.

# Phân công việc còn lại (nhóm 4), cập nhật 17/12/2026

Đây là **tài liệu duy nhất** để chia việc. Kết quả đo đã có nằm ở [TONG_HOP_TV4_DO_DAC_VA_VIEC_CON_LAI.md](TONG_HOP_TV4_DO_DAC_VA_VIEC_CON_LAI.md); hướng dẫn kỹ thuật bộ đo ở [tool/device_bench/README.md](../../tool/device_bench/README.md).

## 1. Đã xong (không cần làm lại)

| Phần | Kết quả | Ai |
|---|---|---|
| Bộ đo trong app (AI Lab → Đo trên máy) và các script đo | Đã merge vào `feat/optimization` (PR #13) | TV4 |
| OCR trên Redmi Note 11, 30 ảnh MC-OCR | p50 3,69 s, p95 7,44 s, tổng tiền 30/30, ngày 28/30, cửa hàng 30/30 | TV4 |
| Tối ưu mới: nhận dạng chữ song song 4 dòng | p50 5,24 s xuống 3,69 s, kết quả giống hệt 30/30 ảnh; chạy 60 lượt không giảm xung | TV4 |
| Giọng nói trên Redmi, 30 câu tự ghi | p50 306 ms, RTF 0,103, WER 3,2% trên 28 câu tiếng Việt, RAM 318 MB | TV4 |
| Màn **Demo trước/sau: đọc hóa đơn** trong AI Lab | Chạy cách cũ và cách mới trên cùng ảnh, hiện thời gian, kết quả và đúng/sai | TV4 |
| Cấu hình Supabase, APK có đăng nhập | `finmi_ailab_supabase_profile.apk`, đã cài lên Redmi | TV4 |
| Báo cáo Word | Đã điền số OCR, giọng nói trên Redmi; viết mục 3.1.6 và Bảng 4.4 | TV4 |

Báo cáo còn **20 ô `{{...}}`**. Các việc dưới đây lấp hết các ô đó.

## 1b. Bàn giao 18/12/2026 (TV3 xong; việc còn lại theo từng người)

**Đã xong trên project Supabase `finmi` (`fgcurpoahfsnyubnrpcp`), nhánh `feat/optimization`, commit `4ef1741`:**

| Việc | Kết quả |
|---|---|
| A1 | 76/76 migration đã áp (mới nhất `20261217100000`, 7 cờ cũ đã xóa). Secrets `NINER_ROUTER_BASE_URL/API_KEY/MODEL`, `AI_EXPOSE_USAGE_META`, `AI_ALLOW_DEBUG_HEADERS`, `AI_FLAG_ENVIRONMENT=dev` đã đặt. `ai-api` đã deploy (v1). Hàm `health` chưa deploy (không bắt buộc). |
| A2 | Hai tài khoản demo đã seed, mã băm hóa đơn, thu nhập, ngân sách của hai bên **giống hệt** (mỗi bên 46 hóa đơn). |
| A4 | **Bỏ** (không làm). TV4 ghi dòng máy ảo ở Bảng 2.3 là "không thử" và nêu lý do trong báo cáo. |

**Tài khoản demo** (B0 = trước tối ưu, B1 = sau tối ưu; mật khẩu giống nhau):

| Bản | Email | Mật khẩu | UUID |
|---|---|---|---|
| B0, trước tối ưu | `demo-before@example.com` | `password123` | `186b406d-9802-4430-b330-31d8612108b3` |
| B1, sau tối ưu | `demo-after@example.com` | `password123` | `c96a2a74-c105-4632-9818-cd264b4c6a4d` |

> Mật khẩu đơn giản, chỉ dùng cho demo. Không dùng lại ở nơi khác. Đừng commit tệp này lên repo công khai.

**Bảng kết quả seed (chạy ngày 18/12/2026, giống nhau cho cả hai tài khoản), cho D3:**

| Khóa | Giá trị | Kỳ vọng cũ (tháng 11) |
|---|---|---|
| `expense_total_current` | 10.545.000 | 10.545.000 |
| `expense_total_previous` | 9.315.000 | 9.315.000 |
| `expense_total_prev_prev` (Q06 hiển thị là "tháng trước") | 10.545.000 | cùng giá trị |
| `expense_total_2026_10` (Q12) | **10.545.000** | 9.315.000 (đổi) |
| `income_total_current` | 18.500.000 | 18.500.000 |
| `budget_limit_current` | 12.000.000 | 12.000.000 |
| `forecast_month_end` (Q07) | **18.160.833** | 11.298.214 (đổi) |
| `scenario_saving_500k` (Q11) | **839.167** | 7.701.786 (đổi) |

Ghi chú: seed chạy bằng bản sao tạm có UUID gán thẳng (`db query` không giữ được `set_config` giữa các câu lệnh); file trong repo giữ nguyên. Hai khoản nợ (mục 8 của [tool/demo/README.md](tool/demo/README.md)) vẫn phải tạo tay trên từng bản app.

**Việc còn lại, theo người:**

| Người | Việc | Trạng thái |
|---|---|---|
| TV4 | D1 merge PR `feat/tv4-demo-voice` (đã merge, PR #15), gửi APK và tài liệu cho nhóm | gửi tệp |
| TV4 | D2 đo chat 40 rồi 100 câu, B0 rồi B1 trên Redmi (đăng nhập `demo-after@example.com`) | sẵn sàng làm: A1, A2 đã xong |
| TV4 | D3 sửa `seed_expectations.json` theo bảng trên (Q07, Q11, Q12), chạy `check_seed_expectations.py`, chấm lại | sẵn sàng |
| TV4 | D4 điền nốt báo cáo | chờ D2, B1, B3 |
| TV1 | B1 MD5 tệp KIE (việc chặn), B2 nếu sai tệp, B3 số mô hình, B4 review code OCR song song | làm ngay |
| TV2 | C1 đọc lại PR, C2 phân tích câu sai (chờ file zip của D2), C3 demo web (cần `config/supabase.local.json` do TV4 gửi riêng), C4 đổi số chữ thành số | C3 mở khóa |
| TV3 | Xong A1, A2. Còn E1 soát Mục 2.5, 5.2 của báo cáo. Có thể nhắn nhóm "đã deploy, commit `4ef1741`" | chờ nhắn |
| Cả nhóm | E1 soát báo cáo, E2 merge (thống nhất commit revert `0b29cc3` trước khi gộp vào `main`), E3 tập demo | bước 4 |

## 2. Gửi gì cho ai (TV4 làm trước khi giao việc)

| Người | Nhận |
|---|---|
| Cả nhóm | Tài liệu này; link Drive có `finmi_ailab_supabase_profile.apk`; nhánh `feat/optimization` đã gồm PR `feat/tv4-demo-voice` |
| TV2 | Thêm `supabase.local.json` (gửi riêng) cho C3 |
| TV3 | Quyền vào Supabase Dashboard của dự án dev (TV3 đang giữ) |
| TV1 | Không cần thêm gì |

Sau khi kéo code mới: `git checkout feat/optimization && git pull`, rồi mới tách nhánh `feat/tvX-<việc>`.

## 3. Thứ tự làm

Việc ở bước sau **chờ** việc ở bước trước có ghi trong cột "Chờ". Việc không ghi "Chờ" thì làm ngay, song song.

```
BƯỚC 1 (làm ngay, song song)
  TV3  A1 Kiểm tra/deploy server ai-api + biến môi trường ─┐
  TV3  A2 Tạo 2 tài khoản demo, chạy seed, gửi bảng kết quả ┤
  TV1  B1 Xác nhận MD5 tệp KIE                              │
  TV4  D1 Merge PR feat/tv4-demo-voice, gửi APK và tài liệu  │
                                                            ▼
BƯỚC 2 (sau A1, A2)
  TV4  D2 Chạy thử 40 câu, rồi đo chat 100 câu B0 rồi B1 trên Redmi
  TV4  D3 Cập nhật giá trị kỳ vọng tháng 12 (seed_expectations.json)
  TV1  B2 Nếu B1 sai tệp: thay tệp KIE → TV4 đo lại OCR 30 ảnh
                                                            ▼
BƯỚC 3 (sau D2; việc của TV1 và máy ảo làm được từ bước 1)
  TV2  C2 Phân tích câu chat trả lời sai
  TV2  C3 Chạy thử demo web B0/B1 cho buổi báo cáo
  TV1  B3 Đo p50 Whisper/PhoWhisper/Zipformer bản tác giả, ô PP-OCRv6
  TV1  B4 Xem lại code OCR song song
  TV3  A4 Thử APK trên máy ảo Android 16/17 trang 16 KB
                                                            ▼
BƯỚC 4 (khi mọi số đã có)
  TV4  D4 Điền nốt báo cáo, gửi bản cuối
  Cả nhóm  E1 Soát phần mình, E2 merge PR, E3 tập demo
```

## 4. Việc của từng người

Mỗi việc có **Chờ** (phải có gì trước) và **Xong khi** (gửi lại gì để coi là xong). Gửi kết quả vào nhóm chat và thư mục Drive "Do dac".

### TV3: nền tảng (việc chặn, làm đầu tiên)

**A1. Kiểm tra và deploy `ai-api` lên dự án Supabase dev**. Chờ: không.
- Hàm `ai-api` đang chạy (đã kiểm tra: trả "Chỉ hỗ trợ POST"), nhưng chưa rõ là bản mới hay cũ. Deploy lại từ `feat/optimization`, bản này có commit `bbf3cd1` thêm số token vào phản hồi:
  ```powershell
  supabase functions deploy ai-api --project-ref <project-ref của dev>
  ```
- Áp các migration còn thiếu (`supabase db push`), nhất là `20261112100000_ai_optimization_platform.sql`, `20261128100000_ai_flags_unify.sql` và `20261217100000_cleanup_unused_feature_flags.sql`.
- Đặt secrets bằng tệp env: sao chép `supabase/functions/.env.example` thành `supabase/functions/.env` (không commit), điền `NINER_ROUTER_BASE_URL`, `NINER_ROUTER_API_KEY`, `NINER_ROUTER_MODEL`, giữ `AI_EXPOSE_USAGE_META=true` và `AI_ALLOW_DEBUG_HEADERS=true`, rồi:
  ```powershell
  supabase secrets set --env-file supabase/functions/.env --project-ref <project-ref của dev>
  ```
  Chat hiện gọi GPT qua **9Router** (commit `97ad1f8`, `4ef1741`), nên không cần `GEMINI_API_KEY`.
- Xong khi: nhắn nhóm "đã deploy, commit `<mã>`" để TV4 chạy thử (D2).

**A2. Tạo tài khoản demo và nạp dữ liệu mẫu.** Chờ: không (làm cùng lúc A1).
- Supabase Dashboard → Authentication → Add user: `demo-before@example.com` và `demo-after@example.com`, bật Auto Confirm. Email **phải bắt đầu bằng `demo-`**.
- Với từng tài khoản: mở `tool/demo/seed_demo_account.sql`, thay UUID ở dòng `EDIT HERE`, dán **toàn bộ** file vào SQL editor, chạy một lần.
- Xong khi: gửi **riêng** cho TV4 email + mật khẩu hai tài khoản, và chụp/chép **bảng kết quả cuối** của script (cột `key | vnd_digits`) cho cả hai lần chạy.
- Chi tiết: [tool/demo/README.md](../../tool/demo/README.md).

**A4. Thử tương thích Android 16/17, trang bộ nhớ 16 KB.** Chờ: không (cần máy đủ mạnh và tải ảnh máy ảo vài GB; ai có máy mạnh thì làm thay).
- Android Studio → Device Manager → tạo máy ảo Android 16 (API 36) chọn ảnh hệ thống có chữ **"16 KB Page Size"**. Cài `finmi_ailab_supabase_profile.apk` (kéo thả tệp vào cửa sổ máy ảo). Không cần đăng nhập: bấm **AI Lab** ở góc dưới.
- Kéo thả một ảnh hóa đơn bất kỳ vào cửa sổ máy ảo (ảnh vào thư mục Download). Mở AI Lab → **Demo trước/sau: đọc hóa đơn** → **Thư viện** → chọn ảnh → **Chạy so sánh**. Thử thêm nút **Giọng nói** trong màn Chat nếu đã đăng nhập.
- Xong khi: gửi tên ảnh máy ảo, kết quả `adb shell getconf PAGE_SIZE`, file zip phiên đo và ảnh chụp màn hình (hoặc mô tả lỗi). Dùng cho dòng máy ảo ở Bảng 2.3.

### TV1: OCR và mô hình

**B1. Xác nhận tệp KIE đóng gói trong APK.** Chờ: không. **Việc chặn.**
- So MD5 của tệp KIE trong `assets` của APK với bản gốc và bản tinh chỉnh.
- Xong khi: gửi 3 mã MD5 và kết luận "đúng tệp" hoặc "sai tệp". Dùng cho đoạn tô vàng ở Mục 3.1 và Bảng 5.3.

**B2. Nếu B1 là sai tệp: thay tệp.** Chờ: B1.
- Mở PR thay tệp vào `feat/optimization`, báo TV4 để build lại APK và đo lại OCR 30 ảnh trên Redmi (mất khoảng 15 phút).

**B3. Điền số mô hình trên máy tính.** Chờ: không.
- p50 của Whisper-tiny FP32, PhoWhisper-tiny FP32 và Zipformer INT8 bản tác giả trên Finmi-FinVoice 120 câu, cùng máy và cách đo như các dòng đã có (3 luồng). Thêm "Số tiền đúng" cho Zipformer bản tác giả.
- CER của PP-OCRv6 tinh chỉnh (ô trống ở Bảng 3.1).
- Thông tin bài báo hoặc kho mã gốc của VieSVTR để đưa vào tài liệu tham khảo.
- Xong khi: gửi bảng số kèm lệnh đã chạy.

**B4. Xem lại code OCR song song.** Chờ: không.
- Đọc `LocalReceiptOcrEngine.kt` (hàm `recognizeAll`, pool 4 luồng), đã merge qua PR #14. Đây là phần TV1 phụ trách nên cần TV1 xác nhận.
- Xong khi: nhắn "đồng ý" hoặc mở PR sửa.

### TV2: chat

**C1. Đọc lại phần chat trong PR đã merge.** Chờ: D1.
- Xem nhanh màn demo, `pull_voice.py` và cách chấm giọng nói mới trong PR `feat/tv4-demo-voice`; góp ý nếu thấy sai. Không chặn ai.

**C2. Phân tích câu chat trả lời sai.** Chờ: D2 (TV4 gửi file zip chat).
- Lọc các dòng `contains_expected=false` trong `chat_100.csv`, phân loại: do định tuyến, do mô hình, hay do dữ liệu mẫu.
- Xong khi: gửi bảng ngắn: mã câu, B0 hay B1, nguyên nhân, đề xuất sửa nếu có.

**C3. Chạy thử demo web B0/B1 cho buổi báo cáo.** Chờ: A1, A2.
- Cần: `config/supabase.local.json` (TV4 gửi riêng), Flutter, Python, Chrome.
- Chạy `powershell -File tool/run_dual_instances.ps1 -Metrics` ở thư mục gốc repo: mở bản B0 (cổng 8080), B1 (cổng 8081), trang điều khiển `http://localhost:8090/` và trang số liệu `metrics.html`. Chờ hai bản biên dịch xong rồi tải lại trang.
- Đăng nhập `demo-before@example.com` ở khung B0, `demo-after@example.com` ở khung B1 (xem [tool/demo/README.md](../../tool/demo/README.md)), gửi cùng một câu từ trang điều khiển.
- Xong khi: gửi ảnh chụp hai bản trả lời cùng một câu, kèm độ trễ và token. Nếu không chạy được thì ghi rõ lỗi để cả nhóm quyết định chỉ demo trên điện thoại.

**C4 (nên làm nếu kịp). Đổi số đọc thành chữ số sau nhận dạng giọng nói.** Chờ: không.
- Đo trên Redmi cho thấy mô hình trả "ba mươi lăm nghìn", còn `quick_transaction_parser.dart` chỉ đọc "35k". Thêm bước đổi số dạng chữ thành chữ số trước khi đưa câu vào ô chat, nhận cả "ca"/"ka" là nghìn. Có thể dùng lại logic `extract_amounts` trong `tool/device_bench/summarize_device_bench.py`.
- Xong khi: PR có test cho các câu Q21 đến Q81 trong bộ 30 câu ghi âm.

### TV4: Dương (giữ Redmi, tổng hợp báo cáo)

**D1. Merge PR `feat/tv4-demo-voice` → `feat/optimization`, gửi tệp theo mục 2.** Chờ: không.

**D2. Đo chat B0/B1 trên Redmi.** Chờ: A1, A2.
1. Đăng nhập bằng `demo-after@example.com` trên Redmi, chờ đồng bộ xong.
2. Chạy thử: Chat → AI Lab → **40 câu**, **1 lần**, **B0 rồi B1** → Chạy. Sau vài câu, ô **Token** phải tăng. Nếu vẫn 0: báo TV3 kiểm tra lại A1.
3. Đo thật: **100 câu**, **B0 rồi B1**. Giữ màn hình sáng, có mạng (20 đến 40 phút).
4. **Lưu vào phiên đo** → Đo trên máy → **Đóng gói kết quả** → `python tool/device_bench/adb_sync.py pull`, gửi file zip cho TV2.

**D3. Cập nhật giá trị kỳ vọng tháng 12.** Chờ: A2 (bảng kết quả seed).
- Sửa `tool/demo/seed_expectations.json` theo bảng (nhất là Q06, Q12 so với tháng trước), chạy `python tool/demo/check_seed_expectations.py`, rồi chấm lại chat.

**D4. Điền nốt báo cáo.** Chờ: D2, B1, B3.
- Bảng 4.1, dòng CH-1, CH-2 (Bảng 5.1); Bảng 4.3; Bảng 2.3 dòng máy ảo; Bảng 5.3 dòng tệp KIE.
- Xong khi: báo cáo không còn ô `{{...}}`, gửi bản Word và PDF cho cả nhóm.

### Cả nhóm (bước 4)

- **E1. Soát báo cáo:** mỗi người đọc phần mình phụ trách (TV1: chương 3 và Mục 4.3; TV2: Mục 4.1, 4.2; TV3: Mục 2.5, 5.2), góp ý bằng bình luận trong Word. TV4 sửa.
- **E2. Merge:** các PR vào `feat/optimization` sau khi có người review; thống nhất về commit revert `0b29cc3` trên `main` trước khi gộp `feat/optimization` vào `main`.
- **E3. Tập demo:** OCR trước/sau trên Redmi (chiếu bằng `scrcpy`, bật chế độ máy bay), chat B0/B1 trên web (nếu C3 chạy được), nhập giọng nói trực tiếp.

## 5. Tóm tắt theo người

| Người | Làm ngay | Làm sau |
|---|---|---|
| TV1 | B1 MD5 KIE, B3 số mô hình | B2 thay tệp (nếu sai), B4 review code OCR, E1 |
| TV2 | C1 đọc lại PR, C4 (nếu kịp) | C2 phân tích câu sai, C3 demo web, E1 |
| TV3 | A1 deploy server, A2 tài khoản demo | E1 |
| TV4 | D1 merge PR, gửi tệp | D2 đo chat, D3 giá trị kỳ vọng, D4 điền báo cáo, E3 |

## 6. Tệp và quy ước

| Tệp | Dùng cho | Lấy ở đâu |
|---|---|---|
| `finmi_ailab_supabase_profile.apk` | Mọi việc trên Android: đăng nhập, chat, AI Lab, đo trên máy, màn demo. Chạy trên máy thật và máy ảo; AI Lab dùng được cả khi chưa đăng nhập | Drive nhóm (không đưa lên git) |
| `config/supabase.local.json` | Chạy bản web (C3) hoặc tự build APK | Gửi riêng, **không commit** |

Bản `finmi_ailab_profile.apk` cũ (không đăng nhập) không cần dùng nữa.

- **Kết quả đo:** file zip do app tạo, đổi tên `finmi_bench_<TVx>_<máy>.zip`, để vào thư mục Drive "Do dac". Không sửa nội dung trong zip.
- **Code:** nhánh `feat/tvX-<việc>` tách từ `feat/optimization`, PR vào `feat/optimization`. Không đẩy thẳng vào `main`.
- **Bí mật:** không commit `config/supabase.local.json`, khóa API, `.env`; mật khẩu tài khoản demo chỉ gửi riêng.
- **Máy ảo:** số độ trễ, RAM, nhiệt trên máy ảo không dùng cho báo cáo (CPU máy ảo là CPU máy tính); độ đúng, chat, tương thích thì dùng được.

## 7. Lỗi hay gặp

| Hiện tượng | Cách xử lý |
|---|---|
| Cài APK qua cáp trên Xiaomi báo `INSTALL_FAILED_USER_RESTRICTED` | Bấm "Cài đặt" trên điện thoại khi hộp thoại hiện ra (bật "Cài đặt qua USB" trong Tùy chọn nhà phát triển nếu chưa bật) |
| Mở app báo "Cần cấu hình tài khoản" | Đang dùng APK không có Supabase; dùng `finmi_ailab_supabase_profile.apk` |
| Mục "Đo trên máy" báo 0 ảnh | Mở AI Lab → Đo trên máy trước khi push (app tự tạo thư mục), push xong bấm "Quét lại" |
| Báo `Permission denied` ở thư mục bench | `adb shell rm -rf /sdcard/Android/data/vn.hoadoninsight.hoadon_insight/files/bench`, mở lại "Đo trên máy", push lại |
| Chat chạy nhưng ô Token vẫn 0 | Server chưa có bản mới hoặc chưa bật `AI_EXPOSE_USAGE_META` (A1) |
| Banner báo LỆCH CỜ, hoặc "B0 rồi B1" không đổi được cờ | Server chưa bật `AI_ALLOW_DEBUG_HEADERS` (A1) |
| `pull_voice.py` báo không thấy bản ghi | Mở app Ghi âm ghi ít nhất một câu; trên HyperOS tệp nằm ở `/sdcard/Android/data/com.android.soundrecorder/files` (script đã dò thư mục này) |

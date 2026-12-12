# Phân tích & đánh giá bảo vệ dữ liệu — Finmi (Chương 3.1)

Áp dụng phương pháp Chương 3.1 (Học viện Kỹ thuật Mật mã) cho ứng dụng Finmi
(Flutter + Drift/SQLite + Supabase). Mỗi nhận định ghi rõ mức căn cứ:

- **[Xác định]** thấy trực tiếp trong code/cấu hình.
- **[Cần kiểm chứng]** suy ra từ hành vi mặc định của thư viện/hệ điều hành; cần thử trên máy thật.

Phạm vi: chỉ đọc code, chưa chạy dynamic test (chưa `adb`, chưa root).

---

## 3.1.1 Phân loại dữ liệu

| Dữ liệu | Chức năng | Mức nhạy cảm | Vòng đời | Phạm vi | Vận hành |
|---|---|---|---|---|---|
| Tài khoản (email, mật khẩu) | Xác thực | Cao | Đến khi xóa TK | Backend (Supabase Auth, lưu hash) | Online lần đầu |
| Token phiên (access/refresh) | Duy trì đăng nhập | Cao | Ngắn/trung hạn, thu hồi được | Thiết bị | Offline dùng được |
| Hóa đơn, dòng hàng, thu nhập, ngân sách, nợ | Nghiệp vụ lõi | Cao (tài chính cá nhân) | Dài hạn | Thiết bị + cloud sync | Offline-first |
| Ảnh hóa đơn gốc | Chứng từ | Cao (có thể chứa MST, tên, địa chỉ) | Dài hạn | Thiết bị (BLOB) + bucket private | Cần mạng khi OCR |
| Lịch sử chat, transcript giọng nói | Trợ lý AI | Trung bình–Cao | Tùy người dùng | Thiết bị + cloud | Cần mạng |
| Dữ liệu nhóm / chia sẻ hóa đơn | Cộng tác | Cao (nhiều chủ thể) | Theo nhóm | Cloud (RLS) | Online |
| Thông tin QR ngân hàng (người nhận, STK) | Thanh toán | Cao | Theo session | Cloud (RPC owner-scoped) | Online |
| Backup `.hdbak` | Phục hồi | Cao | Người dùng giữ | Cloud private + tệp ngoài | — |
| Theme, cảnh báo ngân sách, app ngân hàng gần nhất | Tùy chọn | Thấp | Dài hạn | Thiết bị + hồ sơ TK | — |
| Cache SharedPreferences (backup catalog, anomaly feedback) | Phụ trợ | Thấp–Trung bình | Prune 90 ngày | Thiết bị | — |

## 3.1.2 – 3.1.3 Phương thức lưu trữ & phân chia Android / Backend

| Dữ liệu | Android | Backend | Nguồn chuẩn |
|---|---|---|---|
| Hóa đơn/thu chi/ngân sách | Drift/SQLite, DB riêng từng user (`local_database_scope.dart`) + outbox đồng bộ | Postgres qua RPC `auth.uid()`, kiểm revision/kích thước | Hai phía, đồng bộ bằng outbox + `InvoiceConflicts` |
| Ảnh gốc | BLOB `InvoiceOriginalImages` (≤15 MB) | Bucket `receipt-images` private, prefix user, SHA-256 | Thiết bị tạo, cloud là bản sao |
| Token phiên | `supabase_flutter` (mặc định SharedPreferences) | Supabase Auth phát hành/thu hồi | Backend |
| Tùy chọn nhỏ | SharedPreferences | Hồ sơ TK qua RPC hẹp | Hồ sơ TK |
| Backup | Tệp `.hdbak` do người dùng chọn nơi lưu | Bucket private, policy theo `auth.uid()` | Người dùng |
| Khóa AI (Gemini, 9Router, Groq) | **Không có** | Supabase Secrets | Backend |

Nhận xét: phân chia hợp lý — secret chỉ ở backend, `SupabaseBootstrap` còn chủ động từ chối `service_role`/`sb_secret_` (`supabase_bootstrap.dart:96-117`).

## 3.1.4 Kiến trúc lưu trữ

Offline-first: Drift là bản làm việc, outbox + RPC đồng bộ lên Postgres, xung đột không ghi đè mù (có bảng `InvoiceConflicts`) — đúng tinh thần "baseVersion ≠ serverVersion thì không ghi đè mù" trong slide.
Bản sao tồn tại đồng thời: RAM → SQLite → Postgres → bucket/backup → **dịch vụ AI bên thứ ba** (ảnh/OCR text gửi Gemini, câu hỏi chat gửi 9Router, giọng nói gửi Groq). Chính sách dọn: job AI thành công xóa ngay, lỗi giữ ≤7 ngày, cancel ≤1 ngày, kết quả ≤30 ngày (`docs/SECURITY.md`).

## 3.1.5 Nguy cơ mất an toàn từ Android

Mã | Dữ kiện | Điểm yếu? | Điều kiện | Hậu quả | Căn cứ
---|---|---|---|---|---
A01 | `AndroidManifest.xml` không khai báo `android:allowBackup` / `dataExtractionRules` (mặc định **true**) | Có: sandbox DB + SharedPreferences nằm trong phạm vi Auto Backup / `adb backup` | Máy bật Google backup, hoặc kẻ tấn công có ADB + màn hình mở khóa | Bản sao DB tài chính, ảnh hóa đơn và (có thể) token nằm ngoài sandbox | [Xác định] manifest; hành vi mặc định [Cần kiểm chứng] |
A02 | SQLite không mã hóa: `driftDatabase(...)` thường, không SQLCipher (`app_database.dart:267`); lưu cả ảnh hóa đơn dạng BLOB | Có: dữ liệu at-rest ở dạng rõ | Thiết bị root / mất máy chưa mã hóa đầy đủ / lấy được bản backup A01 | Đọc toàn bộ lịch sử tài chính, ảnh chứng từ | [Xác định] |
A03 | Phiên Supabase: `Supabase.initialize` không truyền `authOptions.localStorage` (`supabase_bootstrap.dart:73`) → mặc định `SharedPreferencesLocalStorage` | Có thể: refresh token ở SharedPreferences dạng rõ, không qua Keystore | Như A02 | Chiếm phiên tới khi bị thu hồi | [Cần kiểm chứng] bằng `adb run-as … shared_prefs` |
A04 | Bản sao ngoài sandbox: xuất JSON/CSV/PDF (`BackupArtifactType`) qua `FilePicker.saveFile` | Chưa đủ kết luận | Người dùng lưu vào Download/SD, app khác có quyền đọc | Bản rõ tồn tại lâu, không có TTL (backup `.hdbak` thì đã mã hóa) | [Xác định] có luồng xuất rõ; mức rủi ro tùy người dùng |
A05 | Thông báo ngân sách/đến hạn hiển thị tiêu đề + nội dung (`budget_notification_service.dart`) | Chưa đủ kết luận | Màn hình khóa cho phép hiện nội dung | Lộ số tiền/tên hóa đơn cho người nhìn qua vai | [Cần kiểm chứng] `visibility` |
A06 | Không có `FLAG_SECURE` | Có (mức thấp) | Screen record / recent-apps thumbnail / malware có quyền chụp màn hình | Lộ màn hình tài chính | [Xác định] (grep không thấy) |
A07 | Custom URL scheme `hoadoninsight://` cho OAuth và `payment-return` | Chưa đủ kết luận | App độc hại đăng ký cùng scheme; với OAuth thì PKCE giảm rủi ro | Chặn/giả callback; `payment-return` chỉ chuyển sang `/qr-payment` (không mang dữ liệu nhạy cảm) → rủi ro thấp | [Xác định] router; PKCE [Cần kiểm chứng] |
A08 | Log/telemetry: `AppErrorReporter` gửi `message` + `stack_trace` | Chưa đủ kết luận | Nội dung `message` chứa dữ liệu người dùng | Lộ dữ liệu qua `client_error_events` | [Cần kiểm chứng] nội dung sanitize (SECURITY.md nói không log OCR/merchant/token) |

**Điểm làm tốt:** voice `.wav` tạm có dọn (`voice_file_cleanup_io.dart`); import tạm có `pending_import_store` dọn; XML từ chối DTD/entity; giới hạn 15 MB/100 trang; link mở file là signed URL 120 giây.

## 3.1.6 Nguy cơ mất an toàn từ Backend

Mã | Dữ kiện | Đánh giá
---|---|---
B01 | RLS: 18/70 migration có `enable row level security`; bucket private, policy theo `auth.uid()`; RPC ghi sync/QR/settings kiểm identity, thu hồi quyền ghi trực tiếp | **Tốt.** Việc cần làm: liệt kê bảng ở schema `public` và đối chiếu từng bảng đều bật RLS (script SQL `pg_tables.rowsecurity`) thay vì đếm file migration
B02 | Edge Function dùng `SUPABASE_SERVICE_ROLE_KEY` cho xóa tài khoản | Chấp nhận được (cần thiết), nhưng đây là điểm tập trung quyền: bảo đảm function luôn xác thực JWT và chỉ xóa theo `auth.uid()` — SECURITY.md cho thấy đã có JWT + rate limit
B03 | Quota AI nguyên tử trong Postgres, từ chối khi RPC quota lỗi (fail-closed) | **Tốt**, chống lạm dụng chi phí
B04 | Dữ liệu gửi bên thứ ba (Gemini/9Router/Groq) | Rủi ro riêng tư/tuân thủ: cần ghi rõ cho người dùng, đã có cơ chế dọn input; nên có màn hình đồng ý rõ ràng (opt-in) — SECURITY.md nói "khi người dùng bật luồng AI online"
B05 | Secret repo: `config/*.local.json` đã `.gitignore`, chỉ chứa URL + publishable key (không phải secret); `*.jks`, `key.properties`, `.env*` đã ignore | **Tốt.** Lưu ý: thư mục untracked `data0.7/`, `train_images/`, `mcocr_train_df.csv`, `supabase/.branches/`, các file `.docx/.pptx` chưa nằm trong `.gitignore`; nếu chứa hóa đơn thật thì là dữ liệu cá nhân → không `git add` nhầm

## 3.1.7 Biện pháp bảo vệ — defense in depth

| Lớp | Đã có | Còn thiếu / đề xuất |
|---|---|---|
| 01 Giảm dữ liệu | Whitelist facts gửi LLM; input AI dọn sau xử lý; không log OCR/MST/token | Cân nhắc không lưu ảnh gốc BLOB trong SQLite (lưu tệp mã hóa), cho tùy chọn "không lưu ảnh gốc" |
| 02 Cô lập & quyền tối thiểu | RLS, bucket private theo prefix user, RPC hẹp, DB local riêng từng user, key ứng dụng không phải `service_role` | `allowBackup="false"` hoặc `dataExtractionRules` loại trừ DB/prefs |
| 03 Mã hóa theo rủi ro | Backup AES-256-GCM + PBKDF2, có AAD, HTTPS tới Supabase (`_isSafeUrl` chỉ cho http với localhost) | (a) SQLCipher cho DB local, khóa trong Android Keystore; (b) `flutter_secure_storage` làm `LocalStorage` cho session Supabase; (c) tăng PBKDF2 lên ≥600.000 vòng (khuyến nghị OWASP cho HMAC-SHA256) hoặc dùng Argon2id — lưu ý hiện `decrypt` chặn `iterations > 500000` (`encrypted_backup_service.dart`) nên phải nâng trần tương ứng; (d) checksum ngoài không xác thực — đã được GCM tag bù, chấp nhận được |
| 04 Quản lý bản sao | Dọn voice tạm, import tạm, job AI, retention 7/30 ngày, xóa tài khoản dọn Storage | Cảnh báo/mã hóa khi xuất JSON/CSV/PDF rõ; `FLAG_SECURE` ở màn hình nhạy cảm; `visibility=private` cho notification |
| 05 Giám sát & phục hồi | `client_error_events`, view theo ngày cho `service_role`, checklist release | Kiểm thử phục hồi backup định kỳ; cảnh báo bất thường đăng nhập |

Lưu ý "các lớp cùng phụ thuộc một bí mật không độc lập": mật khẩu backup do người dùng chọn là điểm duy nhất bảo vệ `.hdbak` — độ mạnh tối thiểu hiện 8 ký tự.

## 3.1.8 Đánh giá kiến trúc

Quy trình 5 bước theo slide:

1. **Tài sản & yêu cầu:** dữ liệu tài chính cá nhân/nhóm, ảnh chứng từ; offline-first, đồng bộ nhiều thiết bị.
2. **Rủi ro:** mất máy, backup/malware đọc sandbox, rò rỉ qua dịch vụ AI, lạm dụng chi phí AI, lộ backup bằng mật khẩu yếu.
3. **Lựa chọn:** local + cloud (đúng với R1, R2); secret chỉ ở backend (đúng).
4. **Quy định:** nguồn chuẩn/xung đột có outbox + conflict; xóa/retention có chính sách; phục hồi qua `.hdbak`.
5. **Kiểm chứng:** thử mất mạng, mất máy, sửa đồng thời — phần *mất máy* chưa được bảo vệ bằng mã hóa at-rest (A02/A03).

**Kết luận:** phía backend và chuỗi cung ứng secret khá chắc. Khoảng trống chính nằm ở **dữ liệu at-rest trên Android**.

### Ưu tiên (giả định: kẻ tấn công có quyền đọc sandbox/backup của máy)

| # | Việc | Công sức | Lý do |
|---|---|---|---|
| 1 | Đặt `android:allowBackup="false"` (hoặc `dataExtractionRules` loại trừ `database`/`sharedpref`) | Rất thấp | Đóng đường sao chép DB + token ra khỏi sandbox |
| 2 | Chuyển lưu phiên Supabase sang `flutter_secure_storage` (Keystore) | Thấp | Token là tài sản nhạy cảm nhất, thu hồi khó hơn dữ liệu |
| 3 | Mã hóa SQLite bằng SQLCipher, khóa sinh ngẫu nhiên lưu trong Keystore | Trung bình | Bảo vệ ảnh hóa đơn + lịch sử tài chính khi mất máy/root |
| 4 | Nâng PBKDF2 ≥600k (nâng trần decrypt), thêm kiểm tra độ mạnh mật khẩu | Thấp | Backup `.hdbak` có thể bị tấn công offline |
| 5 | `FLAG_SECURE`, notification `visibility=private`, cảnh báo khi xuất tệp rõ | Thấp | Giảm rò rỉ qua màn hình/thông báo/tệp ngoài sandbox |

### Cách kiểm chứng các mục [Cần kiểm chứng] (để đưa vào báo cáo thực nghiệm)

```bash
# A01: kiểm tra cờ backup trong APK
aapt dump badging app-dev-release.apk | grep -i backup
apkanalyzer manifest print app-dev-release.apk | grep -i allowBackup
# A03: xem token trong SharedPreferences (bản debug / máy root)
adb shell run-as vn.hoadoninsight.hoadon_insight.dev cat shared_prefs/FlutterSharedPreferences.xml
# A02: kiểm tra DB đọc được bằng sqlite3
adb shell run-as vn.hoadoninsight.hoadon_insight.dev ls app_flutter/
```

> Gợi ý trình bày: đặt `docs/BAO_MAT_DU_LIEU_CHUONG_3_1.md` cạnh `docs/SECURITY.md`; mỗi mục A0x kèm ảnh chụp lệnh kiểm chứng ở trên làm bằng chứng.

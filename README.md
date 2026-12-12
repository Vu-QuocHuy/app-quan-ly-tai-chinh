# Quản lý Tài chính

Ứng dụng Flutter offline-first để quản lý thu chi cá nhân và nhóm: ghi khoản thu bằng số tiền, ghi khoản chi thủ công, OCR hóa đơn từ camera/thư viện (chỉ trích tên cửa hàng, địa chỉ, ngày giờ và tổng tiền; người dùng chọn một danh mục cho cả hóa đơn), quét VietQR để mở app ngân hàng rồi tự xác nhận kết quả; kiểm tra dữ liệu trước khi lưu; tự phân loại; phát hiện trùng; theo dõi thu, chi, ngân sách và xu hướng tài chính. Giao diện hiện không cung cấp XML/PDF như nguồn nhập hóa đơn; parser cũ vẫn được giữ trong repo để kiểm thử tương thích. Người dùng phải đăng nhập Supabase trước khi vào ứng dụng; sau lần đăng nhập đầu tiên, dữ liệu vẫn dùng được offline và sẽ đồng bộ lại khi có mạng.

## Kiến trúc

- Flutter + Material 3, Riverpod, GoRouter.
- Drift/SQLite; tiền lưu bằng số nguyên theo đơn vị nhỏ nhất.
- Adapter ingestion thống nhất cho XML, PDF text và OCR.
- OCR ảnh hóa đơn dùng model ONNX tự xây, đã lượng tử hóa INT8, chạy hoàn toàn trên thiết bị Android (xem mục *OCR hóa đơn*). Chatbot và bản nháp giao dịch dùng 9Router và cần kết nối mạng.
- Khóa 9router chỉ được lưu trong Supabase Secrets.
- Trợ lý tài chính gửi câu hỏi và facts được whitelist từ dữ liệu local tới LLM để trả lời; ảnh hóa đơn được xử lý trong luồng OCR riêng.
- Connector tỷ giá chỉ gọi provider allowlist ở backend, có timeout và hiển thị nguồn cập nhật.
- Nhóm chi tiêu dùng Supabase RLS: tạo/tham gia bằng mã mời, chia đều/theo số tiền/theo phần trăm, gán từng dòng hàng (nhập tay) cho thành viên và ghi nhận tất toán.
- Có thể chia sẻ hóa đơn cá nhân vào team hoặc cho tài khoản khác bằng snapshot tối thiểu; hóa đơn gốc không bị công khai. Chia sẻ trực tiếp có hộp thư chờ chấp nhận và hỗ trợ thu hồi.

## Chạy app một lượt

Yêu cầu Flutter `3.47.1`, Dart `3.12+`, Android SDK và JDK 17.

```bash
flutter pub get
dart run build_runner build
dart format lib test
flutter analyze
flutter test
flutter run --dart-define=APP_ENV=dev \
  --dart-define-from-file=config/supabase.local.json
```

Bản build không có cấu hình Supabase chỉ hiển thị hướng dẫn cấu hình và không
cho vào dữ liệu ứng dụng. Lần đăng nhập đầu cần online; các lần mở sau có thể
dùng phiên đã lưu và dữ liệu local khi offline.

## Bật Supabase Auth và đồng bộ

Project Supabase được quản lý bằng migration trong `supabase/migrations`. Cấu hình
dev thật nằm ở `config/supabase.local.json` và đã được gitignore; file mẫu có tại
`config/supabase.example.json`.

```bash
flutter run \
  --dart-define=APP_ENV=dev \
  --dart-define-from-file=config/supabase.local.json
```

Trong app, đăng ký hoặc đăng nhập ở cổng tài khoản trước khi vào ứng dụng.
SQLite và các hóa đơn đã lưu vẫn hoạt động offline sau khi đã đăng nhập. Quét ảnh
hóa đơn không cần mạng trên Android (OCR trên thiết bị); nhập thủ công luôn dùng được offline. Các thay đổi được giữ
trong outbox. App đồng bộ khi khởi động/mở lại, thử lại mỗi 15 phút khi đang mở,
và có tác vụ nền bị ràng buộc mạng; người dùng cũng có thể bấm **Đồng bộ ngay**.
Dữ liệu cloud mới được tải theo
cursor delta dùng timestamp do server sở hữu và không tạo vòng lặp outbox. Danh mục, ngân sách và quy tắc merchant
cũng đi qua outbox, được áp dụng atomically bằng RPC riêng và tải ngược theo
cursor delta có tombstone.

Checklist deploy staging/production nằm tại
`docs/PRODUCTION_RELEASE_CHECKLIST.md`; không đưa secret vào file hoặc Git.

Migration `20260918160000_bill_sharing.sql` bổ sung RPC/RLS cho chia sẻ hóa đơn;
cần chạy `supabase db push` trước khi bật nút **Chia sẻ hóa đơn** ở production.

Trên Android/iOS, app đăng ký tác vụ nền định kỳ khoảng 15 phút với ràng buộc có
mạng và đủ bộ nhớ để đồng bộ outbox/pull dữ liệu và kiểm tra cảnh báo ngân sách.
Khi app đang mở, tác vụ foreground cũng thử lại theo chu kỳ 15 phút và khi app
được mở lại. Hệ điều hành vẫn có thể trì hoãn tác vụ nền; người dùng có thể bấm
**Đồng bộ ngay** để chạy tức thì.
OCR/import vẫn tiếp tục ở foreground và chỉ hoàn tất sau khi người dùng xem lại,
xác nhận.
Khi cloud được cấu hình, dữ liệu Drift local được mở trong database riêng theo
tài khoản; phiên đã đăng xuất dùng một database cô lập để không lộ dữ liệu của
tài khoản trước.

Nếu hai thiết bị sửa cùng một hóa đơn ở cùng `revision`, app giữ bản local,
lưu snapshot cloud và đánh dấu `conflict` để không âm thầm ghi đè dữ liệu. Mở
**Cài đặt → Xung đột dữ liệu** để chọn bản cloud hoặc giữ bản trên máy; lựa chọn
giữ bản local sẽ tạo revision mới và xếp lại outbox.

Thay đổi schema cloud phải tạo migration mới, kiểm tra rồi mới đẩy:

```bash
npx supabase db push --dry-run
npx supabase db push
```

Đo hiệu năng SQLite với dữ liệu giả lập trước khi quyết định bật FTS5 hoặc
archive dữ liệu cũ:

```bash
flutter test tool/benchmark_local_database.dart
```

## OCR hóa đơn

Luồng quét ảnh chỉ trích **bốn trường**: tên cửa hàng, địa chỉ, ngày giờ và tổng tiền. Không tự trích dòng hàng để hiển thị và không có AI tự phân loại; người dùng chọn một danh mục cho cả hóa đơn ở màn hình kiểm tra. Kế hoạch và số đo: [`docs/ai-optimization/ocr-4-truong-ke-hoach-trien-khai.md`](docs/ai-optimization/ocr-4-truong-ke-hoach-trien-khai.md).

Ảnh hóa đơn được đọc **hoàn toàn bằng model OCR chạy trên thiết bị** (mặc định `LOCAL_OCR_MODE=local`); ảnh không rời máy và không dùng Gemini cho OCR. Trường nào model chưa chắc được đánh dấu để người dùng kiểm tra ở màn hình review. Hiện chỉ có engine Android. Giá trị `fallback` (gửi ảnh lên backend, dùng OCR trên thiết bị khi lỗi mạng) chỉ còn là đường cũ để so sánh, không dùng trong sản phẩm.

OCR trên thiết bị gồm detector `PP-OCRv6_tiny_det` (FP32) và recognizer `VieSVTR` INT8 static, chạy bằng ONNX Runtime trong `LocalReceiptOcrEngine.kt`; model nằm ở `android/app/src/main/assets/ocr/`. File `viesvtr_int8_static.onnx` đang đóng gói là bản fine-tune (trùng mã băm MD5 với `artifacts/viesvtr_finetuned/viesvtr_ft_int8_static.onnx`, khác bản gốc trong `artifacts/viesvtr_quantized/`); việc giữ bản fine-tune hay quay về bản gốc đang chờ quyết định. Các script huấn luyện/đo nằm trong `tool/` (xem [`tool/README.md`](tool/README.md)).

Thư mục `ml/receipt_ocr` (pipeline nghiên cứu fine-tune `PP-OCRv5_mobile_rec`) không được app sử dụng và hiện đã bị xóa khỏi working tree; nhóm chưa quyết định có commit việc xóa hay không (bản cũ còn trong lịch sử git).

## Bật backend AI bằng Supabase Edge Function

AI chỉ được gọi khi người dùng đã đăng nhập Supabase. 9router API key không nằm trong APK; key được lưu trong Supabase Secrets.

Đăng nhập Supabase CLI, liên kết project và đặt secret:

```bash
supabase link --project-ref YOUR_PROJECT_REF
supabase db push
supabase secrets set NINER_ROUTER_API_KEY=your_9router_key
supabase secrets set NINER_ROUTER_BASE_URL=https://finmi.ddns.net/v1
supabase secrets set NINER_ROUTER_ALLOWED_HOSTS=finmi.ddns.net
supabase secrets set AI_FLAG_ENVIRONMENT=production  # dev/staging cho project thử nghiệm
supabase secrets set GEMINI_API_KEY=your_gemini_api_key
supabase secrets set AI_MAX_REQUESTS_PER_MINUTE=30
supabase secrets set AI_MAX_REQUESTS_PER_DAY=500
supabase secrets set AI_WORKER_SECRET=at-least-32-random-characters
supabase secrets set HEALTHCHECK_SECRET=another-at-least-32-random-characters
supabase functions deploy ai-api
supabase functions deploy delete-account
supabase functions deploy ai-worker
supabase functions deploy health
```

Chạy app:

```bash
flutter run --dart-define-from-file=config/supabase.local.json
```

Mặc định lệnh trên chạy flavor `dev`. Với staging hoặc production, dùng thêm
`--flavor staging`/`--flavor production` và đặt `APP_ENV` tương ứng.

Chat và bản nháp giao dịch dùng model `NINER_ROUTER_MODEL` (mặc định `cx/gpt-5.6-luna[1m]`) qua 9Router; phiên âm dùng `openai/gpt-4o-transcribe`. Chat gửi câu hỏi cùng facts đã whitelist từ dữ liệu local cho LLM trả lời.

API chat được gọi trực tiếp từ màn hình trợ lý.

Function `ai-api` bật `verify_jwt = true`; chỉ phiên Supabase hợp lệ mới được gọi AI proxy.
Khi đưa web lên production, có thể khóa origin bằng `AI_ALLOWED_ORIGINS`, ví dụ
`https://app.example.com`; nên đặt thêm `AI_REQUIRE_ORIGIN_ALLOWLIST=true` và
`DELETE_ACCOUNT_REQUIRE_ORIGIN_ALLOWLIST=true` cùng allowlist tương ứng.
Không đặt API key 9router hoặc service role vào Flutter.
Luồng trích xuất bất đồng bộ dùng `extract_submit/status/cancel/retry`, lưu input
trong bucket private `ai-inputs`, và cần scheduler gọi `ai-worker` bằng secret nội bộ.
Có thể dùng GitHub Actions định kỳ trong `.github/workflows/ai-worker.yml`; hãy
đặt `SUPABASE_FUNCTION_URL` và `AI_WORKER_SECRET` trong GitHub Actions Secrets.
Workflow `.github/workflows/production-health.yml` kiểm tra endpoint health và
readiness mỗi 15 phút; cần cấu hình GitHub Secrets `SUPABASE_FUNCTION_URL` và
`HEALTHCHECK_SECRET` trùng Supabase secret. URL và secret không được ghi vào log.

Feature flags được quản lý trong bảng `app_feature_flags` sau khi chạy migration.
Ví dụ rollout AI cho 25% user production:

```sql
insert into public.app_feature_flags (environment, key, enabled, rollout_percentage)
values ('production', 'online_ai', true, 25)
on conflict (environment, key) do update set
  enabled = excluded.enabled,
  rollout_percentage = excluded.rollout_percentage,
  updated_at = now();
```

### Đăng nhập và quản lý tài khoản

Ứng dụng hỗ trợ email/mật khẩu và Google OAuth. Màn hình tài khoản cho phép đổi
mật khẩu, gửi email khôi phục, liên kết/gỡ liên kết Google, đăng xuất và yêu cầu
xóa tài khoản cùng dữ liệu cloud. Để bật Google, cấu hình OAuth client trong
Google Cloud rồi bật Google tại Supabase Dashboard → Authentication → Providers.
Google Cloud dùng callback URL do Supabase hiển thị (thường là
`https://<project-ref>.supabase.co/auth/v1/callback`).

Thêm URI quay lại ứng dụng vào Supabase Dashboard → Authentication → URL
Configuration → Redirect URLs:

```text
hoadoninsight://login-callback
```

Khi chạy Android/iOS, truyền redirect URI cho OAuth và khôi phục mật khẩu (đây
không phải secret):

```bash
flutter run --dart-define-from-file=config/supabase.local.json \
  --dart-define=SUPABASE_OAUTH_REDIRECT_URI=hoadoninsight://login-callback \
  --dart-define=SUPABASE_AUTH_REDIRECT_URI=hoadoninsight://login-callback
```

Nếu Google Provider chưa được cấu hình, email/mật khẩu vẫn dùng được; thao tác
Google sẽ báo lỗi cấu hình. Hãy đảm bảo Redirect URLs cho phép URI của app để
OAuth và khôi phục mật khẩu quay lại đúng nơi.

## Nguồn nhập hỗ trợ

- XML hóa đơn: parse trực tiếp, namespace-tolerant, ưu tiên độ chính xác.
- PDF có text layer: đọc tối đa 100 trang; PDF scan được hướng sang camera/ảnh OCR.
- Ảnh/camera: trích tên cửa hàng, địa chỉ, ngày giờ, tổng tiền bằng OCR trên thiết bị (xem mục *OCR hóa đơn*); người dùng kiểm tra, chọn danh mục và sửa trước khi lưu.
- Nhập tay: luôn sẵn sàng khi không có file/ảnh.

## Quản lý dữ liệu và vận hành

- Export toàn bộ dữ liệu hóa đơn ra JSON đầy đủ, CSV tương thích Excel/Google Sheets hoặc PDF báo cáo tham khảo gồm tổng quan, ngân sách, danh mục và danh sách hóa đơn.
- Có thể xuất backup mã hóa `.hdbak` bằng mật khẩu người dùng (AES-256-GCM + PBKDF2-HMAC-SHA256); khi khôi phục, ứng dụng kiểm tra checksum/integrity trước khi ghi dữ liệu.
- Có thể tải backup `.hdbak` đã mã hóa lên bucket private `invoice-backups` của Supabase; app hỗ trợ xem danh sách, tải để xem trước/khôi phục, xóa và tự dọn bản quá 90 ngày hoặc vượt 20 file. Đường dẫn được giới hạn theo user và không upload plaintext.
- Có thể xóa vĩnh viễn tài khoản; backend xóa Auth, dữ liệu cloud liên quan và tệp private, sau đó ứng dụng dọn dữ liệu local, lịch sử chat và hàng đợi import.
- Có thể thêm/sửa danh sách hàng hóa/dịch vụ bằng tay trong màn hình kiểm tra trước khi xác nhận (OCR ảnh không tự trích dòng hàng; hóa đơn XML/PDF có cấu trúc vẫn giữ dòng hàng).
- Import nhiều file chạy tuần tự, có tiến độ, tiếp tục các file còn dang dở sau khi app bị đóng và có thể hủy giữa chừng.
- Dashboard cảnh báo khi đã dùng từ 80% ngân sách hoặc vượt ngân sách.
- Android/iOS có local notification cho cảnh báo ngân sách, chống gửi lặp theo tháng/mức cảnh báo; chạm notification mở thẳng màn hình Ngân sách. Quyền thông báo chỉ được xin khi người dùng bật tùy chọn.
- Merchant chưa có quy tắc local có thể được phân loại qua Supabase Edge Function khi đã đăng nhập; lỗi mạng vẫn giữ luồng offline-first.
- Supabase Auth email/password, PostgreSQL RLS theo người dùng và bucket riêng tư `receipt-images`; đồng bộ push/pull áp dụng hóa đơn, dòng hàng, evidence, danh mục, ngân sách và quy tắc merchant.
- Dữ liệu nhóm chỉ hiển thị cho thành viên nhóm; các RPC kiểm tra membership, tổng phần chia và yêu cầu user xác nhận trước khi ghi khoản chi. Thành viên có vai trò owner/member và lịch sử hoạt động append-only.
- Quota AI theo user được ghi atomically ở Supabase sau khi deploy migration; log vận hành chỉ giữ action, trạng thái, mã lỗi và latency đã redact.
- AI có cost units theo tác vụ (`classify=1`, `chat=2`, `extract=5`), giới hạn ngày/tháng và override từng user trong bảng private; async job cũng bị khóa ngay tại RPC.
- Sync có metric vận hành private chỉ gồm hướng, aggregate, trạng thái, latency và batch size; không ghi payload hóa đơn. SLO daily chỉ dành cho `service_role`.
- Remote flags chỉ là cơ chế rollout, không phải security boundary; RLS, JWT và secret backend vẫn luôn phải bật.

## Chất lượng và bảo mật

CI chạy format, analyze, unit/widget tests, Android debug build và kiểm tra Supabase Edge Function. Xem [security baseline](docs/SECURITY.md), [implementation plan](IMPLEMENTATION_PLAN.md) và [quyết định UI](design-system/hoadon-insight/IMPLEMENTATION.md).

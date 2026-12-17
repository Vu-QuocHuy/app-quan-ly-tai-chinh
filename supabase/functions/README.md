# Supabase Edge Functions

`ai-api` chỉ cung cấp chatbot online và tạo bản nháp giao dịch. Chatbot gọi GPT
qua 9Router; OCR hóa đơn, phân loại merchant và nhận dạng giọng nói chạy local, không
gửi ảnh hoặc âm thanh lên API. Các action được hỗ trợ:

- `chat`: GPT trả lời câu hỏi từ facts được whitelist.
- `assistant_command`: GPT trích xuất lệnh trợ lý cho các thao tác được hỗ trợ.
- `draft_transaction`: trích xuất bản nháp thu/chi từ tin nhắn; không ghi dữ liệu cho tới khi người dùng xác nhận trong app.

Ảnh hóa đơn chỉ được đọc bằng model ONNX trên thiết bị; backend không còn nhận
hay lưu ảnh hóa đơn. Các action job `extract_submit`, `extract_status`,
`extract_cancel`, `extract_retry` đã bị gỡ và trả `400 UNKNOWN_ACTION`.

`delete-account` xác minh JWT, xóa các tệp theo thư mục user trong các bucket
private rồi xóa tài khoản Auth bằng `SUPABASE_SERVICE_ROLE_KEY` của môi trường
Edge Function. Secret này không được đưa vào app hoặc Git.

`ai-worker` là worker bảo trì nội bộ, không còn xử lý job trích xuất. Worker
không dùng JWT của người dùng; endpoint chỉ nhận `X-Worker-Secret` và được
`.github/workflows/ai-worker.yml` gọi định kỳ. Worker dùng service role để dọn dữ
liệu vận hành theo thời hạn lưu trữ: metrics AI (30 ngày), metrics sync (30
ngày), cost usage (400 ngày), report lỗi client và sự kiện AI client (30 ngày).
`cleanup_ai_extraction_inputs`/`cleanup_ai_extraction_jobs` được giữ tạm để xóa
nốt input và job cũ còn lại của luồng cloud đã gỡ; các lệnh này bỏ qua lỗi nên
không ảnh hưởng nếu migration dọn dẹp sau này xóa bảng/RPC tương ứng.

`health` là endpoint GET/HEAD công khai, chỉ trả trạng thái sống tối giản và
không kiểm tra hay tiết lộ secret. Khi đặt `HEALTHCHECK_SECRET` tối thiểu 32 ký
tự, thêm `?check=readiness` cùng header `X-Health-Secret` để kiểm tra migration
metrics, cấu hình 9Router, worker secret và Supabase anon
key; readiness cũng kiểm tra sync metrics, feature flags, cost budget/usage, hai
private Storage bucket (`receipt-images`, `invoice-backups`) và telemetry lỗi
client; readiness production bắt buộc
bật origin allowlist cho AI và xóa tài khoản kèm danh sách origin không rỗng.
Readiness không trả secret. Workflow production luôn gọi readiness và sẽ fail
nếu GitHub Secret này chưa được cấu hình.
Workflow `.github/workflows/production-health.yml` dùng endpoint này làm smoke
check production định kỳ sau khi cấu hình `SUPABASE_FUNCTION_URL`.

Chatbot trong ứng dụng giữ tin nhắn trong bộ nhớ của phiên hiện tại; đóng trợ lý
hoặc thoát app sẽ bỏ phiên và app không ghi tin nhắn mới vào thiết bị hay Supabase.
Các bản chat cũ trên Supabase được giữ nguyên để tránh xóa dữ liệu không thể phục hồi,
nhưng app không tải hoặc hiển thị chúng. Chat online chỉ gửi facts được whitelist:
số liệu tổng hợp, tối đa 3 khoản định kỳ và tối đa 5 hóa đơn gần đây (tên, ngày,
số tiền). Invoice ID, dòng hóa đơn, kết quả tìm kiếm và danh mục tùy chỉnh không
được gửi. Câu hỏi tài chính được trả lời bằng GPT qua 9Router. Khi nhận diện câu mô tả giao dịch, action
`draft_transaction` gửi nội dung câu đó cùng ngày hiện tại và tên/mã danh mục cần
thiết tới GPT qua 9Router; bản nháp không được lưu trong chat hay database. App chỉ ghi
khoản thu/chi vào local outbox sau khi người dùng xác nhận.

Ảnh và âm thanh không được gửi đến Edge Function. OCR hóa đơn và nhận dạng
giọng nói chạy bằng model local trên thiết bị, không cần secret.

## Deploy

Không ghi API key vào file hoặc Git:

```bash
supabase login
supabase link --project-ref YOUR_PROJECT_REF
supabase secrets set AI_FLAG_ENVIRONMENT=production  # dev/staging cho project thử nghiệm
supabase secrets set NINER_ROUTER_BASE_URL=https://finmi.ddns.net/v1
supabase secrets set NINER_ROUTER_API_KEY=your_9router_api_key
supabase secrets set NINER_ROUTER_MODEL=your_9router_model_id
supabase secrets set AI_WORKER_SECRET=at-least-32-random-characters
supabase secrets set HEALTHCHECK_SECRET=another-at-least-32-random-characters
supabase functions deploy ai-api
supabase functions deploy delete-account
supabase functions deploy ai-worker
supabase functions deploy health
```

Đặt `DELETE_ACCOUNT_ALLOWED_ORIGINS` thành danh sách origin web production phân
tách bằng dấu phẩy để khóa CORS riêng cho endpoint xóa tài khoản. Khi bỏ trống,
mobile và môi trường local vẫn được phép như mặc định. Khi production đã có
allowlist, đặt thêm `DELETE_ACCOUNT_REQUIRE_ORIGIN_ALLOWLIST=true`; native request
không có `Origin` vẫn được phép, còn browser origin không nằm trong allowlist sẽ
bị từ chối.

`verify_jwt = true` được khai báo trong `supabase/config.toml`, vì vậy app phải
đăng nhập Supabase mới gọi được AI online và mở các route dữ liệu khi cloud đã
cấu hình. Bản build không có cloud vẫn giữ OCR trên máy và SQLite; các tính năng AI
cần kết nối Supabase.

Giới hạn mặc định là 30 yêu cầu AI mỗi user mỗi phút. Sau khi deploy migration,
quota được ghi atomically trong bảng Supabase và có thể thay đổi bằng Secret
`AI_MAX_REQUESTS_PER_MINUTE` với giá trị từ 1 đến 120 và
`AI_MAX_REQUESTS_PER_DAY` với giá trị từ 1 đến 5000. Nếu môi trường local
chưa có bảng quota hoặc RPC tương ứng, AI request sẽ bị từ chối an toàn; cần
deploy đầy đủ migration trước khi đưa lên production.
`AI_MAX_BODY_BYTES` giới hạn tổng JSON request (mặc định 24 MB, tối đa 25 MB),
còn `AI_ALLOWED_ORIGINS` nhận danh sách origin web phân tách bằng dấu phẩy để
khóa CORS theo domain production. Đặt `AI_REQUIRE_ORIGIN_ALLOWLIST=true` ở
production để fail-closed nếu allowlist bị bỏ quên; request mobile không có
`Origin` vẫn được phép.
Các action online dùng thêm cost units để phản ánh chi phí tương đối:
`chat=2`, `draft_transaction=2`. Mặc định mỗi user được tối đa 1.000
units/ngày và 10.000 units/tháng; có thể đổi mặc định bằng
giá trị server-side trong migration, hoặc override riêng user bằng quyền
quản trị trong bảng private `ai_cost_budgets`.
Các Edge Function log chỉ ghi action, mã lỗi, trạng thái và thời gian xử lý;
không ghi câu hỏi, token, ảnh hoặc dữ liệu hóa đơn.

Sau khi deploy migration `20260917110000_ai_request_metrics.sql`, `ai-api` ghi
best-effort các metric `action`, `status_code`, `duration_ms`, model và mã lỗi
vào bảng private `ai_request_metrics`. Bảng chỉ cho Edge Function ghi qua RPC,
RLS không cho client đọc trực tiếp và dữ liệu cũ hơn 30 ngày được dọn định kỳ
qua worker theo từng batch giới hạn. Có thể dùng Supabase Dashboard/SQL Editor với quyền quản trị để
theo dõi p95 latency, tỷ lệ lỗi và phân bổ action; nội dung prompt, OCR, ảnh và
response không được lưu.

View `ai_request_metrics_hourly` chỉ tổng hợp số request, lỗi và p95 theo giờ;
view này cũng không cấp quyền cho client.
View `ai_request_slo_daily` tổng hợp theo ngày và action, gồm số request, lỗi
server, tỷ lệ lỗi và p95 latency; view chỉ dành cho `service_role` để theo dõi
SLO mà không lộ dữ liệu từng người dùng.

View `ai_cost_usage_summary` chỉ tổng hợp số user hoạt động và cost units theo
ngày/tháng, không chứa user ID và chỉ cấp cho `service_role`.

View `sync_request_slo_daily` tổng hợp push/pull theo aggregate, còn bảng
`sync_request_metrics` chỉ giữ trạng thái, latency và batch size. Cả bảng và
view đều private; worker dọn metrics sync sau 30 ngày và cost usage sau 400 ngày.

Migration `20260918090000_client_error_monitoring.sql` nhận report lỗi fatal đã
redact từ app qua RPC `record_client_error`; migration `20260918130000` lặp lại
redaction ở server trước khi lưu. Report không chứa user ID, prompt, invoice hay
token; client không có quyền đọc bảng `client_error_events`, mỗi user
bị giới hạn 20 report/phút và worker dọn report quá 30 ngày. Dashboard vận hành
có thể đọc view `client_error_events_daily` bằng `service_role` để đặt cảnh báo
lỗi crash mà không cần truy cập event theo user.

Feature flags nằm trong bảng `app_feature_flags`, chỉ cho role `authenticated`
đọc và được cache trên thiết bị tối đa 24 giờ. Các key hiện có là
`online_ai`, `cloud_sync`, `ai.chat.local_router`, `ai.chat.merge_calls`,
`ai.chat.prompt_v2`, `ai.telemetry.upload`; rollout được tính ổn
định theo user ID. Khi bảng chưa được deploy hoặc mạng lỗi, ứng dụng dùng cấu
hình mặc định và vẫn giữ luồng offline.

RPC tham gia nhóm giới hạn 10 lần thử mỗi user trong một phút; bảng rate limit
không cho client đọc. Các group security-definer function dùng `search_path`
cố định để tránh shadowing object khi chạy quyền cao.
RPC tạo khoản chi nhóm giới hạn 100 thành viên/phần chia và kiểm tra kiểu JSON,
UUID, tổng tiền cùng overflow ngay trên server; giới hạn này không phụ thuộc
validation ở Flutter.

Sau migration `20260917130000_sync_write_guard.sql`, role `authenticated` chỉ
đọc các bảng dữ liệu đồng bộ; mọi ghi cloud phải đi qua RPC đã kiểm tra user,
revision và outbox. Các constraint giới hạn độ dài, số tiền và số lượng tag giúp
chặn payload bất thường ngay tại PostgreSQL.

Migration `20260917290000_sync_identity_guard.sql` thêm wrapper kiểm tra
`expected_user_id` ngay trong cùng request với RPC ghi dữ liệu. Gateway Flutter
dùng wrapper này để từ chối request nếu phiên đăng nhập đổi giữa lúc bắt đầu và
kết thúc sync.

Migration `20260918040000_sync_rpc_payload_hardening.sql` buộc wrapper chạy với
quyền server, giới hạn kích thước payload và số lượng line/evidence/tag, kiểm tra
kiểu nested record rồi thu hồi quyền gọi trực tiếp RPC ghi dữ liệu. Client chỉ
được gọi wrapper đã kiểm tra.

Migration `20260918000000_sync_request_metrics.sql` ghi metric sync tối giản gồm
hướng push/pull, loại aggregate, trạng thái, thời gian và kích thước batch. Metric
không chứa payload hoặc dữ liệu hóa đơn, chỉ ghi qua RPC theo phiên hiện tại và
được worker dọn sau 30 ngày. View `sync_request_slo_daily` chỉ cấp cho
`service_role` để theo dõi lỗi và p95 theo ngày.

Migration `20260917170000_server_owned_sync_timestamp.sql` dùng thời gian server
cho `invoices.updated_at`, tránh đồng hồ thiết bị lệch làm mất delta khi pull.

Khi một thành viên xóa tài khoản, phần chia của họ trong nhóm được giữ lại với
nhãn `Tài khoản đã xóa` thay vì xóa số tiền khỏi khoản chi; dữ liệu nhận diện
tài khoản vẫn bị xóa theo khóa ngoại. Nếu họ từng là người trả một khoản chi,
khoản chi vẫn giữ nguyên nhưng `payer_id` được đặt rỗng để không chặn xóa
tài khoản.

Nếu tài khoản là chủ nhóm, migration `20260917150000_group_owner_deletion_safety.sql`
tự chuyển quyền cho thành viên tham gia sớm nhất để không xóa dữ liệu chung của
cả nhóm. Nhóm không còn thành viên sẽ được xóa cùng dữ liệu của nhóm đó.

## Local smoke test

```bash
supabase functions serve ai-api
```

Lệnh local cần Docker theo yêu cầu của Supabase CLI. Gửi yêu cầu bằng phiên đăng
nhập Supabase như khi chạy ứng dụng. Cấu hình `NINER_ROUTER_API_KEY`,
`NINER_ROUTER_MODEL` và `NINER_ROUTER_BASE_URL` để gọi GPT qua 9Router.
OCR và nhận dạng giọng nói local không cần secret. Không commit
`.env`.

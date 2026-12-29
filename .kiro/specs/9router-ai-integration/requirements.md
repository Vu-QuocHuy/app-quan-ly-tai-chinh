# Requirements Document

## Introduction

Tính năng này tích hợp **9router** — một provider AI tương thích chuẩn OpenAI — vào hai luồng xử lý hiện có của ứng dụng HoaDon Insight/Finmi:

1. **Chatbot thông minh**: Khi thiết bị có kết nối mạng, Flutter app gọi backend Supabase Edge Function (`ai-api`) với action `chat`, sử dụng 9router để tạo câu trả lời tự nhiên bằng tiếng Việt dựa trên câu hỏi và dữ liệu tài chính của người dùng (facts). Khi offline, hệ thống fallback về `LocalChatAssistant` (rule-based hiện tại).

2. **OCR/Trích xuất hóa đơn**: Supabase Edge Function `ai-api` hỗ trợ thêm 9router làm provider thay thế cho Gemini trong luồng `extract`/`extractInvoice`. Việc chọn provider được điều khiển bởi biến môi trường `OCR_AI_PROVIDER`.

9router sử dụng format OpenAI-compatible (`/v1/chat/completions`) và được cấu hình qua Supabase Secrets, không hardcode trong code.

---

## Glossary

- **9router**: Provider AI tương thích chuẩn OpenAI, base URL `http://103.199.18.103:20128/v1`, được dùng thay thế/song song với Gemini.
- **AI_Api_Function**: Supabase Edge Function `ai-api` — xử lý các action `chat`, `extract`, `transcribe`, `draft_transaction`, v.v.
- **LocalChatAssistant**: Lớp Dart hiện có (`local_chat_assistant.dart`), xử lý câu hỏi bằng rule-based pattern matching tiếng Việt khi không có mạng.
- **AIChatAssistant**: Thành phần mới phía Flutter, gọi `AI_Api_Function` với action `chat` khi có mạng, nhận câu trả lời từ AI.
- **ConnectivityService**: Thành phần Flutter kiểm tra trạng thái kết nối mạng (online/offline).
- **NinerRouterClient**: Hàm/module TypeScript mới trong `AI_Api_Function`, thực hiện gọi API 9router theo chuẩn OpenAI `/v1/chat/completions`.
- **ChatOrchestrator**: Logic trong Flutter quyết định dùng `AIChatAssistant` hay `LocalChatAssistant` dựa theo trạng thái mạng.
- **Supabase Secrets**: Cơ chế lưu trữ bí mật của Supabase Edge Functions, không lộ ra code.
- **OCR_AI_PROVIDER**: Biến môi trường trong `AI_Api_Function` quyết định provider cho luồng OCR (`gemini` hoặc `niner_router`).
- **NINER_ROUTER_API_KEY**: Biến môi trường Supabase Secrets chứa API key 9router.
- **NINER_ROUTER_BASE_URL**: Biến môi trường chứa base URL 9router (mặc định `http://103.199.18.103:20128/v1`).
- **NINER_ROUTER_MODEL**: Biến môi trường chứa tên model 9router (mặc định `gpt-4o`).
- **ChatFact**: Cặp key-value tổng hợp từ dữ liệu tài chính của người dùng, được gửi kèm câu hỏi lên `AI_Api_Function`.
- **OpenAI-compatible format**: Format request/response theo chuẩn `/v1/chat/completions` của OpenAI.

---

## Requirements

### Requirement 1: Cấu Hình Biến Môi Trường 9router

**User Story:** Là DevOps/Backend developer, tôi muốn cấu hình 9router qua biến môi trường Supabase Secrets, để API key và endpoint không bị hardcode trong code và có thể thay đổi mà không cần deploy lại.

#### Acceptance Criteria

1. WHEN `AI_Api_Function` khởi tạo, THE `AI_Api_Function` SHALL đọc `NINER_ROUTER_API_KEY` từ Supabase Secrets.
2. WHEN `AI_Api_Function` đọc `NINER_ROUTER_BASE_URL` từ Supabase Secrets và giá trị tồn tại, THE `AI_Api_Function` SHALL dùng giá trị đó làm base URL.
3. IF `NINER_ROUTER_BASE_URL` không được đặt trong Supabase Secrets, THEN THE `AI_Api_Function` SHALL dùng giá trị mặc định `http://103.199.18.103:20128/v1`.
4. WHEN `AI_Api_Function` đọc `NINER_ROUTER_MODEL` từ Supabase Secrets và giá trị tồn tại, THE `AI_Api_Function` SHALL dùng giá trị đó làm tên model.
5. IF `NINER_ROUTER_MODEL` không được đặt trong Supabase Secrets, THEN THE `AI_Api_Function` SHALL dùng giá trị mặc định `gpt-4o`.
6. IF `OCR_AI_PROVIDER` có giá trị là `gemini`, `groq`, hoặc `niner_router`, THEN THE `AI_Api_Function` SHALL dùng giá trị đó làm provider OCR.
7. IF `OCR_AI_PROVIDER` không được đặt hoặc có giá trị không hợp lệ (không phải `gemini`, `groq`, hoặc `niner_router`), THEN THE `AI_Api_Function` SHALL dùng giá trị mặc định `gemini`.
8. IF `NINER_ROUTER_API_KEY` không được cấu hình khi `AI_Api_Function` nhận request yêu cầu gọi 9router, THEN THE `AI_Api_Function` SHALL trả về HTTP 503 với error code `AI_NOT_CONFIGURED`.
9. THE `AI_Api_Function` SHALL không ghi giá trị của `NINER_ROUTER_API_KEY` vào log ở bất kỳ cấp độ nào.

---

### Requirement 2: NinerRouterClient — Gọi API 9router Theo Chuẩn OpenAI

**User Story:** Là backend developer, tôi muốn có một module gọi API 9router theo chuẩn OpenAI `/v1/chat/completions`, để tái sử dụng được cho cả luồng chat và luồng OCR.

#### Acceptance Criteria

1. WHEN `NinerRouterClient` gửi request, THE `NinerRouterClient` SHALL gửi HTTP POST đến `{NINER_ROUTER_BASE_URL}/chat/completions` với header `Authorization: Bearer {NINER_ROUTER_API_KEY}` và `Content-Type: application/json`.
2. THE `NinerRouterClient` SHALL gửi body JSON với các trường bắt buộc `model`, `messages`, và `response_format` theo chuẩn OpenAI chat completions; không gửi thêm trường nào ngoài danh sách đã định nghĩa.
3. WHEN `NinerRouterClient` nhận phản hồi HTTP 200 từ 9router, THE `NinerRouterClient` SHALL trích xuất nội dung text từ `choices[0].message.content`.
4. IF `NinerRouterClient` nhận phản hồi HTTP 429 từ 9router, THEN THE `NinerRouterClient` SHALL ném lỗi với mã `MODEL_RATE_LIMITED` và HTTP status 429 mà không thử lại.
5. IF `NinerRouterClient` nhận phản hồi HTTP 5xx từ 9router lần đầu, THEN THE `NinerRouterClient` SHALL thử lại đúng 1 lần sau khoảng dừng 500ms; IF lần thử lại cũng thất bại, THEN THE `NinerRouterClient` SHALL ném lỗi với mã `MODEL_ERROR` và HTTP status 502.
6. IF request đến 9router vượt quá thời gian chờ được cấu hình (mặc định 30 giây), THEN THE `NinerRouterClient` SHALL hủy request và ném lỗi với mã `MODEL_TIMEOUT` và HTTP status 504.
7. IF `choices[0].message.content` vắng mặt hoặc là chuỗi rỗng trong phản hồi HTTP 200 từ 9router, THEN THE `NinerRouterClient` SHALL ném lỗi với mã `EMPTY_MODEL_RESPONSE` và HTTP status 502.
8. WHEN `NinerRouterClient` chuẩn bị ghi log thông báo lỗi, THE `NinerRouterClient` SHALL thay thế bất kỳ chuỗi nào khớp pattern `sk-[A-Za-z0-9]{10,}` trong thông báo đó bằng chuỗi `[redacted]` trước khi ghi log.

---

### Requirement 3: Tích Hợp 9router Cho Luồng Chat (Backend)

**User Story:** Là backend developer, tôi muốn `AI_Api_Function` sử dụng 9router để trả lời câu hỏi tài chính trong action `chat`, để chatbot có thể phản hồi thông minh hơn so với rule-based.

#### Acceptance Criteria

1. WHEN `AI_Api_Function` nhận action `chat` và vượt qua validation `parseChat`, THE `AI_Api_Function` SHALL gọi `NinerRouterClient` với prompt được xây dựng từ `question` và `facts` của request.
2. THE `AI_Api_Function` SHALL gửi system prompt chứa chỉ thị: trả lời bằng tiếng Việt, tối đa 300 ký tự, chỉ dựa trên `FACTS` được cung cấp, không thêm số liệu ngoài `FACTS`.
3. THE `AI_Api_Function` SHALL gửi `response_format: { type: "json_object" }` trong mọi request đến 9router cho action `chat`.
4. WHEN 9router trả về JSON hợp lệ chứa trường `answer` là chuỗi không rỗng, THE `AI_Api_Function` SHALL trả về response với `answer` từ JSON đó, `usedExternalData: false`, `citations: []`, và `modelVersion` bằng giá trị `NINER_ROUTER_MODEL` đang được dùng.
5. IF phản hồi từ 9router không phải JSON hợp lệ hoặc thiếu trường `answer`, THEN THE `AI_Api_Function` SHALL trả về HTTP 502 với error code `INVALID_CHAT_RESPONSE`.
6. THE `AI_Api_Function` SHALL thực thi toàn bộ validation `parseChat` (bao gồm `isPersonalFinanceQuestion` và kiểm tra facts) trước khi gọi `NinerRouterClient`; `NinerRouterClient` không được gọi nếu validation thất bại.
7. IF `NinerRouterClient` ném lỗi do 9router không khả dụng (mã `MODEL_ERROR` hoặc `MODEL_TIMEOUT`), THEN THE `AI_Api_Function` SHALL trả về HTTP 503 với error code `AI_PROVIDER_UNAVAILABLE`.
8. THE `AI_Api_Function` SHALL không đưa giá trị `NINER_ROUTER_API_KEY` vào bất kỳ trường nào của HTTP response trả về client.

---

### Requirement 4: Tích Hợp 9router Cho Luồng OCR (Backend)

**User Story:** Là backend developer, tôi muốn `AI_Api_Function` hỗ trợ 9router làm provider thay thế Gemini trong luồng trích xuất hóa đơn, để có thêm lựa chọn provider linh hoạt.

#### Acceptance Criteria

1. WHEN `OCR_AI_PROVIDER` được đặt thành `niner_router` và `AI_Api_Function` nhận action `extract`, THE `AI_Api_Function` SHALL gọi `NinerRouterClient` thay vì Gemini để thực hiện luồng `extractInvoice`.
2. WHEN `OCR_AI_PROVIDER` được đặt thành `gemini` hoặc không được đặt, THE `AI_Api_Function` SHALL tiếp tục gọi Gemini cho luồng `extractInvoice` như hiện tại.
3. THE `AI_Api_Function` SHALL truyền toàn bộ nội dung prompt trích xuất hóa đơn hiện có tới `NinerRouterClient`, bao gồm ảnh base64 và mimeType nếu request có kèm ảnh.
4. WHEN `NinerRouterClient` trả về JSON cho luồng OCR, THE `AI_Api_Function` SHALL áp dụng tuần tự: `normalizeInvoiceItemFields`, `normalizeInvoiceCategories`, rồi `validateInvoice` trên JSON đó trước khi trả về client.
5. IF `OCR_AI_PROVIDER` có giá trị không phải `gemini`, `groq`, hoặc `niner_router`, THEN THE `AI_Api_Function` SHALL trả về HTTP 503 với error code `AI_PROVIDER_NOT_SUPPORTED`.
6. IF `NinerRouterClient` ném lỗi trong luồng OCR, THEN THE `AI_Api_Function` SHALL trả về HTTP 503 với error code `AI_PROVIDER_UNAVAILABLE`.
7. IF `NinerRouterClient` trả về nội dung không phải JSON hợp lệ trong luồng OCR, THEN THE `AI_Api_Function` SHALL trả về HTTP 502 với error code `INVALID_OCR_RESPONSE`.
8. WHEN `OCR_AI_PROVIDER` là `niner_router`, THE `ocrModelVersion` function SHALL trả về chuỗi định danh model 9router đang được cấu hình (giá trị của `NINER_ROUTER_MODEL`).

---

### Requirement 5: Phát Hiện Kết Nối Mạng Trong Flutter App

**User Story:** Là người dùng Flutter app, tôi muốn app tự động phát hiện khi nào tôi đang online hay offline, để biết sử dụng AI chat hay fallback về rule-based.

#### Acceptance Criteria

1. WHEN người dùng gửi câu hỏi đến chatbot, THE `ConnectivityService` SHALL kiểm tra trạng thái kết nối mạng của thiết bị trước khi xử lý câu hỏi.
2. WHEN thiết bị có kết nối mạng hoạt động tại thời điểm kiểm tra, THE `ConnectivityService` SHALL trả về trạng thái `online`.
3. WHEN thiết bị không có kết nối mạng tại thời điểm kiểm tra, THE `ConnectivityService` SHALL trả về trạng thái `offline`.
4. THE `ConnectivityService` SHALL hoàn thành kiểm tra và trả về kết quả trong vòng 2 giây kể từ khi được gọi.
5. IF `ConnectivityService` không thể xác định được trạng thái mạng trong vòng 2 giây, THEN THE `ConnectivityService` SHALL trả về trạng thái `offline` như trạng thái an toàn mặc định.

---

### Requirement 6: ChatOrchestrator — Chọn AI hay Rule-Based

**User Story:** Là người dùng, tôi muốn chatbot tự động chuyển sang AI khi online và fallback về rule-based khi offline, để luôn nhận được câu trả lời dù có mạng hay không.

#### Acceptance Criteria

1. WHEN `ConnectivityService` trả về trạng thái `online`, THE `ChatOrchestrator` SHALL gọi `AIChatAssistant` để xử lý câu hỏi.
2. WHEN `ConnectivityService` trả về trạng thái `offline`, THE `ChatOrchestrator` SHALL gọi `LocalChatAssistant` để xử lý câu hỏi mà không gọi `AIChatAssistant`.
3. IF `AIChatAssistant` ném lỗi mạng hoặc nhận HTTP 5xx hoặc timeout (sau 30 giây), THEN THE `ChatOrchestrator` SHALL gọi `LocalChatAssistant` và trả về `ChatReply` từ `LocalChatAssistant`.
4. IF `AIChatAssistant` nhận HTTP 400, 401, hoặc 403, THEN THE `ChatOrchestrator` SHALL trả về `ChatReply` với `text` là thông báo lỗi bằng tiếng Việt và không gọi `LocalChatAssistant`.
5. IF `AIChatAssistant` nhận HTTP 429, THEN THE `ChatOrchestrator` SHALL trả về `ChatReply` với `text` thông báo hệ thống đang bận, không gọi `LocalChatAssistant`.
6. THE `ChatOrchestrator` SHALL gọi `LocalChatAssistant` qua interface `answer(String question)` hiện có mà không thay đổi signature hoặc hành vi của phương thức đó.

---

### Requirement 7: AIChatAssistant — Gọi Backend Từ Flutter

**User Story:** Là người dùng, tôi muốn chatbot gọi AI backend với câu hỏi và dữ liệu tài chính của tôi, để nhận câu trả lời tự nhiên và chính xác hơn.

#### Acceptance Criteria

1. WHEN `AIChatAssistant` được gọi với một câu hỏi, THE `AIChatAssistant` SHALL gửi HTTP POST đến `AI_Api_Function` với body JSON chứa các trường: `action: "chat"`, `question`, `facts`, `requestId` (UUID v4 mới mỗi request), và `locale: "vi-VN"`.
2. THE `AIChatAssistant` SHALL thu thập `facts` bằng cách: truy vấn `InvoiceRepository` để lấy tổng hợp hóa đơn tháng hiện tại, và truy vấn `IncomeRepository` để lấy tổng hợp thu nhập tháng hiện tại — hai nguồn được truy vấn độc lập.
3. WHEN `AI_Api_Function` trả về HTTP 200 với JSON chứa trường `answer` không rỗng, THE `AIChatAssistant` SHALL trả về `ChatReply` với `text` bằng giá trị `answer` và `citations` bằng mảng `citations` từ response (hoặc mảng rỗng nếu thiếu).
4. THE `AIChatAssistant` SHALL áp dụng timeout 30 giây cho mỗi HTTP request đến `AI_Api_Function`; IF timeout xảy ra, THEN `AIChatAssistant` SHALL ném lỗi để `ChatOrchestrator` xử lý.
5. IF `AI_Api_Function` trả về HTTP 422 với error code `CHAT_OUT_OF_SCOPE`, THEN THE `AIChatAssistant` SHALL trả về `ChatReply` với `text` là `"Mình chỉ có thể trả lời các câu hỏi về tài chính cá nhân. Bạn thử hỏi về chi tiêu, thu nhập, hoặc ngân sách nhé!"`.
6. IF `AI_Api_Function` trả về HTTP 422 với error code `CHAT_FACTS_REQUIRED`, THEN THE `AIChatAssistant` SHALL trả về `ChatReply` với `text` là `"Bạn chưa có đủ dữ liệu tài chính để mình phân tích. Hãy thêm một vài hóa đơn trước nhé!"`.
7. THE `AIChatAssistant` SHALL không ghi bất kỳ dữ liệu nào của câu trả lời AI vào local database hoặc shared preferences.

---

### Requirement 8: Bảo Mật và Không Tiết Lộ Thông Tin Nhạy Cảm

**User Story:** Là security engineer, tôi muốn API key và cấu hình nội bộ không bao giờ bị lộ ra ngoài, để bảo vệ hệ thống khỏi bị lạm dụng.

#### Acceptance Criteria

1. THE `AI_Api_Function` SHALL chỉ đọc `NINER_ROUTER_API_KEY` từ `Deno.env.get("NINER_ROUTER_API_KEY")`; giá trị này không được xuất hiện dưới dạng literal string trong bất kỳ file TypeScript nào của `AI_Api_Function`.
2. THE `AI_Api_Function` SHALL không đưa các trường `ninerRouterApiKey`, `ninerRouterBaseUrl`, `ninerRouterModel`, hoặc bất kỳ biến thể tên tương tự nào vào JSON response trả về client.
3. WHEN `NinerRouterClient` chuẩn bị ghi log bất kỳ chuỗi nào, THE `NinerRouterClient` SHALL quét chuỗi đó và thay thế mọi đoạn khớp regex `sk-[A-Za-z0-9]{10,}` bằng `[redacted]` trước khi ghi.
4. THE `AI_Api_Function` SHALL thực thi `isPersonalFinanceQuestion` cho mọi request action `chat` trước khi gọi 9router; IF hàm này trả về `false`, THEN `AI_Api_Function` SHALL trả về HTTP 422 với error code `CHAT_OUT_OF_SCOPE` mà không gọi `NinerRouterClient`.
5. THE `AIChatAssistant` SHALL chỉ đưa vào trường `facts` các giá trị số tổng hợp từ `InvoiceRepository` và `IncomeRepository`; không được đưa tên merchant cụ thể, địa chỉ, số điện thoại, email, hoặc chuỗi văn bản tự do của người dùng vào `facts`.

---

### Requirement 9: Khả Năng Quan Sát và Ghi Log

**User Story:** Là backend engineer, tôi muốn hệ thống ghi log đầy đủ cho mọi lần gọi 9router, để có thể debug và monitor hiệu suất.

#### Acceptance Criteria

1. WHEN `NinerRouterClient` hoàn thành một request thành công, THE `AI_Api_Function` SHALL ghi log JSON với ít nhất các trường: `provider: "niner_router"`, `action`, `durationMs` (số nguyên ms), `status: 200`.
2. WHEN `NinerRouterClient` kết thúc với lỗi, THE `AI_Api_Function` SHALL ghi log JSON với ít nhất các trường: `provider: "niner_router"`, `upstreamStatus` (HTTP status từ 9router hoặc 0 nếu không kết nối được), `errorCode`, `durationMs`.
3. WHEN một request sử dụng 9router hoàn thành thành công, THE `AI_Api_Function` SHALL ghi log thêm trường `modelVersion` bằng giá trị `NINER_ROUTER_MODEL` đang được dùng trong request đó.
4. WHEN `AI_Api_Function` xử lý bất kỳ request nào sử dụng 9router (thành công hay thất bại), THE `AI_Api_Function` SHALL gọi `recordAiMetric` với tham số `model` bằng giá trị `NINER_ROUTER_MODEL`.
5. THE `AI_Api_Function` SHALL không ghi toàn bộ nội dung chuỗi `question` hoặc toàn bộ đối tượng `facts` của người dùng vào log ở bất kỳ cấp độ nào; chỉ được ghi metadata như độ dài hoặc số lượng facts.

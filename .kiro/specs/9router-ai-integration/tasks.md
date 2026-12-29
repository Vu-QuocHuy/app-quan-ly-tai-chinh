# Tasks

## Task 1: Thêm NinerRouterClient và cấu hình backend [backend]

Tạo module `generateNinerRouterClient` trong `supabase/functions/ai-api/index.ts` để gọi API 9router theo chuẩn OpenAI.

### Subtasks
- Thêm biến môi trường module-level: `ninerRouterApiKey()`, `ninerRouterBaseUrl`, `ninerRouterModel`
- Implement hàm `generateNinerRouterJson(prompt, schema, temperature, timeoutMs, image?)` với logic:
  - Kiểm tra API key: ném `AI_NOT_CONFIGURED` (503) nếu chưa cấu hình
  - Build request body theo OpenAI format với `model`, `messages`, `response_format`, `temperature`
  - Hỗ trợ image: khi có `image`, dùng content array với `text` + `image_url` (data URI)
  - POST đến `{baseUrl}/chat/completions` với header `Authorization: Bearer {key}`
  - Timeout 30s bằng `AbortSignal.timeout(timeoutMs)`
  - Retry logic: HTTP 5xx → retry 1 lần sau 500ms → thất bại ném `MODEL_ERROR` (502)
  - HTTP 429 → ném `MODEL_RATE_LIMITED` (429) không retry
  - HTTP 200 → parse JSON, extract `choices[0].message.content`
  - Content rỗng → ném `EMPTY_MODEL_RESPONSE` (502)
  - Content không parse được JSON → ném `INVALID_MODEL_JSON` (502)
- Implement hàm `redactApiKey(message: string): string` để thay thế pattern `sk-[A-Za-z0-9]{10,}` bằng `[redacted]`
- Wrap mọi log call với `redactApiKey` trước khi ghi

### Acceptance Criteria
- `generateNinerRouterJson` gửi request đến đúng endpoint với đúng format OpenAI
- Retry đúng 1 lần khi 5xx, không retry khi 429
- Timeout ném `MODEL_TIMEOUT` (504)
- Log không chứa API key thật (tất cả đều `[redacted]`)

---

## Task 2: Tích hợp 9router vào luồng Chat backend [backend]

Sửa đổi hàm `answerChat` để sử dụng `generateNinerRouterJson` thay vì Gemini.

### Subtasks
- Thay thế lời gọi `generateJson` trong `answerChat` bằng `generateNinerRouterJson`
- Đảm bảo system prompt giữ nguyên nội dung tiếng Việt, FACTS, và giới hạn 300 ký tự
- Thêm `response_format: { type: "json_object" }` vào request
- Parse JSON response và validate có trường `answer` (string không rỗng) và `usedExternalData` (boolean)
- Nếu JSON không hợp lệ hoặc thiếu `answer`, ném `INVALID_CHAT_RESPONSE` (502)
- Trả về response với: `answer`, `usedExternalData: false`, `citations: []`, `modelVersion: ninerRouterModel`

### Acceptance Criteria
- Chat action gọi 9router với đúng prompt và format
- Response mapping đúng schema
- Validation `parseChat` (bao gồm `isPersonalFinanceQuestion`) vẫn chạy trước khi gọi AI

---

## Task 3: Tích hợp 9router vào luồng OCR backend [backend]

Cập nhật `generateOcrJson` và `ocrModelVersion` để hỗ trợ 9router cho OCR.

### Subtasks
- Sửa `generateOcrJson`: thêm branch kiểm tra `ocrProvider === "niner_router"` → gọi `generateNinerRouterJson`
- Giữ nguyên branch `gemini` và `groq` không thay đổi
- Thêm else ném `AI_PROVIDER_NOT_SUPPORTED` (503) cho provider không hợp lệ
- Sửa `ocrModelVersion()`: thêm branch trả về `ninerRouterModel` khi `ocrProvider === "niner_router"`
- Đảm bảo prompt trích xuất hóa đơn được truyền nguyên vẹn, bao gồm ảnh base64 nếu có

### Acceptance Criteria
- Khi `OCR_AI_PROVIDER=niner_router`, action `extract` gọi 9router
- Khi `OCR_AI_PROVIDER=gemini` hoặc `groq`, logic cũ không bị ảnh hưởng
- `ocrModelVersion()` trả đúng model cho từng provider

---

## Task 4: Cập nhật recordAiMetric cho 9router [backend]

Sửa hàm `recordAiMetric` để ghi đúng model khi dùng 9router.

### Subtasks
- Sửa logic chọn `p_model` trong `recordAiMetric`:
  - `action === "chat"` → dùng `ninerRouterModel` (thay vì `model`)
  - `action === "extract"` → dùng `ocrModelVersion()` (đã hỗ trợ 9router ở Task 3)
  - Giữ nguyên các action khác
- Gọi `recordAiMetric` sau mỗi request thành công hoặc thất bại với đúng provider và model

### Acceptance Criteria
- Metric ghi đúng `model` khi dùng 9router cho chat và OCR
- Metric log có đủ `provider`, `action`, `durationMs`, `status`

---

## Task 5: Tạo ConnectivityService [flutter]

Tạo service phát hiện kết nối mạng trong Flutter.

### Subtasks
- Tạo file `lib/core/network/connectivity_service.dart`
- Implement class `ConnectivityService` với method `Future<bool> isOnline()`
- Dùng package `connectivity_plus` (đã có trong pubspec.yaml version 7.3.1)
- Logic: kiểm tra `ConnectivityResult` không phải `none`
- Thêm timeout 2 giây: nếu không xác định được → trả `false` (safe default)
- Dùng `Future.any([check, Future.delayed(Duration(seconds: 2)).then((_) => false)])`

### Acceptance Criteria
- `isOnline()` trả `true` khi có wifi/mobile data
- `isOnline()` trả `false` khi không có mạng hoặc timeout
- Hoàn thành trong 2 giây

---

## Task 6: Tạo AIChatAssistant [flutter]

Tạo assistant gọi backend AI cho chat.

### Subtasks
- Tạo file `lib/features/chat/domain/ai_chat_assistant.dart`
- Implement class `AIChatAssistant` với dependencies: `SupabaseFunctionClient`, `InvoiceRepository`, `IncomeRepository`, `Uuid`
- Implement method `Future<ChatReply> answer(String question)`
- Thu thập facts song song bằng `Future.wait`:
  - Query `InvoiceRepository.watchDashboard(currentMonthKey).first` → `DashboardSnapshot`
  - Query `IncomeRepository.getAll()` → filter tháng hiện tại → tính tổng
- Build facts array theo schema trong design.md (chỉ aggregate numbers)
- Gọi `SupabaseFunctionClient.invoke` với body: `{action: "chat", requestId: uuid.v4(), locale: "vi-VN", question, facts}`
- Timeout 30 giây bằng `.timeout(Duration(seconds: 30))`
- Parse response → map sang `ChatReply(text: answer, citations: ...)`
- Xử lý HTTP 422:
  - `CHAT_OUT_OF_SCOPE` → trả `ChatReply` với text: "Mình chỉ có thể trả lời các câu hỏi về tài chính cá nhân. Bạn thử hỏi về chi tiêu, thu nhập, hoặc ngân sách nhé!"
  - `CHAT_FACTS_REQUIRED` → trả `ChatReply` với text: "Bạn chưa có đủ dữ liệu tài chính để mình phân tích. Hãy thêm một vài hóa đơn trước nhé!"

### Acceptance Criteria
- Facts chỉ chứa giá trị số tổng hợp từ dashboard và income, không có sellerName hay chuỗi tự do
- Request body có đủ `action`, `requestId` (UUID v4), `locale`, `question`, `facts`
- Timeout 30s hoạt động đúng
- HTTP 422 được xử lý với thông báo đúng

---

## Task 7: Tạo ChatOrchestrator [flutter]

Tạo orchestrator điều phối giữa AI và rule-based chat.

### Subtasks
- Tạo file `lib/features/chat/domain/chat_orchestrator.dart`
- Implement class `ChatOrchestrator` với dependencies: `ConnectivityService`, `AIChatAssistant`, `LocalChatAssistant`
- Implement method `Future<ChatReply> answer(String question, {DateTime? now})`
- Logic điều phối:
  1. Gọi `connectivity.isOnline()`
  2. Nếu offline → gọi `localAssistant.answer(question, now: now)` và return
  3. Nếu online → gọi `aiAssistant.answer(question)` trong try-catch:
     - Success → return kết quả AI
     - `NetworkException`, `TimeoutException`, hoặc HTTP 5xx → fallback: gọi `localAssistant.answer(question, now: now)`
     - HTTP 400/401/403 → return `ChatReply` với text: "Không thể kết nối dịch vụ AI. Hãy thử lại sau."
     - HTTP 429 → return `ChatReply` với text: "Hệ thống đang bận, vui lòng thử lại sau ít phút."

### Acceptance Criteria
- Online → gọi AI, không gọi local (trừ khi AI lỗi)
- Offline → chỉ gọi local, không gọi AI
- AI error (network/5xx) → fallback về local
- HTTP 4xx (ngoại trừ 422) hoặc 429 → trả error message, không fallback

---

## Task 8: Tích hợp ChatOrchestrator vào UI [flutter]

Thay thế `LocalChatAssistant` bằng `ChatOrchestrator` ở presentation layer.

### Subtasks
- Tìm tất cả file trong `lib/features/chat/presentation/` đang inject `LocalChatAssistant`
- Thay thế dependency injection bằng `ChatOrchestrator` (inject `ConnectivityService`, `AIChatAssistant`, `LocalChatAssistant` vào orchestrator)
- Cập nhật DI container (ví dụ: Riverpod providers nếu dùng) để tạo các instance mới
- Giữ nguyên signature `answer(String question, {DateTime? now})` nên không cần đổi logic UI
- Test manually với tài khoản `testapp2@gmail.com` / `Password123@`

### Acceptance Criteria
- Chat UI gọi `ChatOrchestrator` thay vì trực tiếp `LocalChatAssistant`
- Khi online, nhận câu trả lời từ AI
- Khi offline hoặc AI lỗi, nhận câu trả lời rule-based
- UI không cần đổi logic render

---

## Task 9: Viết unit tests cho backend [backend, testing]

Viết unit tests cho NinerRouterClient và routing logic.

### Subtasks
- Test `generateNinerRouterJson`:
  - Mock fetch để simulate HTTP 200 với valid JSON → verify content extraction
  - Mock HTTP 429 → verify error `MODEL_RATE_LIMITED`, không retry
  - Mock HTTP 5xx lần 1 → 5xx lần 2 → verify 1 retry và error `MODEL_ERROR`
  - Mock timeout > 30s → verify error `MODEL_TIMEOUT`
  - Mock HTTP 200 với content rỗng → verify error `EMPTY_MODEL_RESPONSE`
- Test `redactApiKey`:
  - Input chứa `sk-abc123xyz456` → verify output không chứa pattern đó, thay bằng `[redacted]`
- Test routing:
  - `generateOcrJson` với `OCR_AI_PROVIDER=niner_router` → verify gọi `generateNinerRouterJson`
  - `generateOcrJson` với `OCR_AI_PROVIDER=gemini` → verify gọi `generateJson`
  - `ocrModelVersion()` với từng provider → verify trả đúng model

### Acceptance Criteria
- Tất cả unit tests pass
- Code coverage >= 80% cho các functions mới

---

## Task 10: Viết property-based tests cho backend [backend, testing]

Viết PBT tests cho các properties trong design.md.

### Subtasks
- Install `fast-check` nếu chưa có trong project
- Viết test cho Property 1: `fc.string()` làm baseUrl và model, verify request URL và body
- Viết test cho Property 2: `fc.string()` chứa `sk-*` patterns, verify redact
- Viết test cho Property 3: `fc.integer({min: 500, max: 599})`, verify retry logic
- Viết test cho Property 4: `fc.string({minLength: 1})` làm content, verify extraction / empty verify error
- Viết test cho Property 5: `fc.string({minLength: 1})` làm model, verify `ocrModelVersion()`
- Viết test cho Property 10: `fc.anything()` làm request, verify response không chứa config fields
- Viết test cho Property 11: verify `recordAiMetric` call với đúng model parameter
- Mỗi test chạy tối thiểu 100 iterations
- Tag mỗi test: `// Feature: 9router-ai-integration, Property N: <text>`

### Acceptance Criteria
- Mỗi property test chạy >= 100 iterations
- Tất cả PBT tests pass
- Tests catch edge cases (empty strings, special chars, boundary values)

---

## Task 11: Viết unit tests cho Flutter [flutter, testing]

Viết unit tests cho `AIChatAssistant` và `ChatOrchestrator`.

### Subtasks
- Test `AIChatAssistant`:
  - Mock `SupabaseFunctionClient`, `InvoiceRepository`, `IncomeRepository`
  - Test facts collection: verify facts chỉ chứa aggregate numbers
  - Test request body structure: verify có đủ fields và requestId là UUID mới mỗi lần
  - Test response mapping: mock HTTP 200 → verify `ChatReply` đúng
  - Test HTTP 422 CHAT_OUT_OF_SCOPE → verify message tiếng Việt
  - Test HTTP 422 CHAT_FACTS_REQUIRED → verify message tiếng Việt
  - Test timeout: mock slow response → verify throws after 30s
- Test `ChatOrchestrator`:
  - Mock `ConnectivityService`, `AIChatAssistant`, `LocalChatAssistant`
  - Test online routing: `isOnline()` true → verify gọi AI, không gọi local
  - Test offline routing: `isOnline()` false → verify gọi local, không gọi AI
  - Test AI error fallback: AI throws `NetworkException` → verify gọi local
  - Test HTTP 400 → verify error message, không fallback
  - Test HTTP 429 → verify error message, không fallback

### Acceptance Criteria
- Tất cả unit tests pass
- Coverage >= 80% cho các classes mới

---

## Task 12: Viết property-based tests cho Flutter [flutter, testing]

Viết PBT tests cho Flutter components.

### Subtasks
- Install package PBT cho Dart (ví dụ: `fast_check` hoặc tương đương)
- Viết test cho Property 7: với bất kỳ question nào, verify online/offline routing đúng
- Viết test cho Property 8: với bất kỳ AI error nào, verify fallback behavior
- Viết test cho Property 9: với bất kỳ invoice/income data nào, verify facts không chứa PII
- Viết test cho Property 12: với bất kỳ question nào, verify request body structure
- Mỗi test chạy tối thiểu 100 iterations

### Acceptance Criteria
- Mỗi property test chạy >= 100 iterations
- Tests cover wide range of inputs (empty, very long, special chars, unicode)
- Tất cả PBT tests pass

---

## Task 13: Integration test end-to-end [flutter, testing]

Viết integration test cho toàn bộ luồng chat và OCR với 9router.

### Subtasks
- Setup Supabase local hoặc mock Supabase Edge Function
- Test chat flow:
  - Inject mock `ConnectivityService` trả `true` (online)
  - Mock backend response với valid `answer` JSON
  - Gọi `ChatOrchestrator.answer(question)` → verify nhận `ChatReply` từ AI
- Test offline fallback:
  - Inject mock `ConnectivityService` trả `false`
  - Verify nhận `ChatReply` từ `LocalChatAssistant`
- Test OCR flow:
  - Mock `OCR_AI_PROVIDER=niner_router`
  - Gọi `AiExtractionClient.extractImage(input)` → verify pipeline hoàn chỉnh: 9router → normalize → validate

### Acceptance Criteria
- Integration tests pass trên cả online và offline modes
- OCR với 9router hoạt động đúng với cả text-only và image inputs

---

## Task 14: Smoke test và manual testing [testing]

Kiểm tra thủ công với tài khoản test trên thiết bị thật hoặc emulator.

### Subtasks
- Cấu hình Supabase Secrets:
  - Set `NINER_ROUTER_API_KEY=sk-4e70035f5f25dd58-au4qpy-89a17ab5`
  - Set `NINER_ROUTER_BASE_URL=http://103.199.18.103:20128/v1`
  - Set `NINER_ROUTER_MODEL=gpt-4o`
  - Set `OCR_AI_PROVIDER=niner_router`
- Deploy Edge Function `ai-api` lên Supabase
- Login vào app với `testapp2@gmail.com` / `Password123@`
- Test chat:
  - Hỏi câu hỏi tài chính đơn giản: "Chi tiêu tháng này bao nhiêu?"
  - Verify nhận câu trả lời tiếng Việt từ AI
  - Tắt mạng → hỏi lại → verify fallback về rule-based
- Test OCR:
  - Chụp/upload ảnh hóa đơn
  - Verify trích xuất thành công với model `gpt-4o`
- Kiểm tra logs:
  - Verify không có API key thật trong logs (tất cả `[redacted]`)
  - Verify metric ghi đúng `provider: niner_router` và `model: gpt-4o`

### Acceptance Criteria
- Chat trả lời AI khi online, rule-based khi offline
- OCR hoạt động với 9router
- Logs không lộ API key
- Metrics ghi đúng provider và model

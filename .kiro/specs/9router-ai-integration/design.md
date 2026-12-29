# Design Document: 9router AI Integration

## Overview

Tích hợp **9router** — provider AI tương thích chuẩn OpenAI — vào hai luồng xử lý của HoaDon Insight/Finmi:

1. **Chat thông minh**: Flutter app phát hiện kết nối mạng, gọi Supabase Edge Function `ai-api` với action `chat`, backend gọi 9router để tạo câu trả lời tiếng Việt từ dữ liệu tài chính người dùng. Khi offline, fallback về `LocalChatAssistant` (rule-based hiện có).

2. **OCR hóa đơn**: `ai-api` hỗ trợ thêm 9router làm provider thay thế Gemini trong luồng `extract`, được điều khiển bởi biến môi trường `OCR_AI_PROVIDER=niner_router`.

9router được cấu hình qua Supabase Secrets và giao tiếp theo chuẩn OpenAI `/v1/chat/completions`.

---

## Architecture

### Sơ Đồ Thành Phần

```mermaid
graph TB
    subgraph Flutter App
        UI[Chat UI / OCR UI]
        CS[ConnectivityService]
        CO[ChatOrchestrator]
        ACA[AIChatAssistant]
        LCA[LocalChatAssistant\nexisting]
        SFC[SupabaseFunctionClient\nexisting]
        AEC[AiExtractionClient\nexisting]
        IR[InvoiceRepository]
        ICR[IncomeRepository]
    end

    subgraph Supabase Edge Function: ai-api
        EP[Request Router]
        PC[parseChat / parseExtraction]
        NRC[NinerRouterClient\nnew]
        GEM[generateJson\nGemini - existing]
        GOJ[generateOcrJson\nextended]
        GRQ[generateGroqJson\nexisting]
        AC[answerChat\nmodified]
        EI[extractInvoice\nmodified]
        NF[normalizeInvoiceItemFields]
        NC[normalizeInvoiceCategories]
        VI[validateInvoice]
        RM[recordAiMetric]
    end

    subgraph External AI
        NR9[9router API\nhttp://103.199.18.103:20128/v1]
        GEMAPI[Gemini API]
        GROQAPI[Groq API]
    end

    UI -->|question| CO
    CO --> CS
    CS -->|online/offline| CO
    CO -->|online| ACA
    CO -->|offline or AI error| LCA
    ACA --> SFC
    ACA --> IR
    ACA --> ICR
    SFC -->|action:chat| EP
    AEC -->|action:extract| EP
    EP --> PC
    PC -->|valid| AC
    PC -->|valid| EI
    AC --> NRC
    EI --> GOJ
    GOJ -->|OCR_AI_PROVIDER=niner_router| NRC
    GOJ -->|OCR_AI_PROVIDER=gemini| GEM
    GOJ -->|OCR_AI_PROVIDER=groq| GRQ
    EI --> NF
    EI --> NC
    EI --> VI
    NRC -->|POST /chat/completions| NR9
    GEM --> GEMAPI
    GRQ --> GROQAPI
    AC --> RM
    EI --> RM
```

### Nguyên Tắc Thiết Kế Chính

- **Parallel implementation**: `NinerRouterClient` là module độc lập song song với `generateJson` (Gemini) và `generateGroqJson` (Groq), không sửa đổi logic hiện có.
- **Feature flag qua env var**: `OCR_AI_PROVIDER` và `NINER_ROUTER_*` điều khiển toàn bộ hành vi — không hardcode provider trong business logic.
- **Graceful degradation**: `ChatOrchestrator` tự động fallback về `LocalChatAssistant` khi AI backend không khả dụng.
- **Zero data persistence**: `AIChatAssistant` không ghi kết quả chat vào database hay shared preferences.

---

## Components and Interfaces

### Backend: NinerRouterClient (TypeScript/Deno)

**Vị trí**: `supabase/functions/ai-api/index.ts` — thêm vào cuối file, trước các helper functions.

**Signature**:
```typescript
async function generateNinerRouterJson(
  prompt: string,
  schema: unknown,
  temperature: number,
  timeoutMs: number,
  image?: { mimeType: string; data: string },
): Promise<JsonObject>
```

**Biến môi trường đọc tại module-level** (song song với Gemini/Groq):
```typescript
const ninerRouterApiKey = () => Deno.env.get("NINER_ROUTER_API_KEY")?.trim();
const ninerRouterBaseUrl = (Deno.env.get("NINER_ROUTER_BASE_URL")?.trim() || "http://103.199.18.103:20128/v1");
const ninerRouterModel = (Deno.env.get("NINER_ROUTER_MODEL")?.trim() || "gpt-4o");
```

> **Lưu ý**: `ninerRouterApiKey` là function (không là constant) để tránh lưu giá trị vào closure — đọc mới mỗi lần cần dùng.

### Backend: Sửa đổi `generateOcrJson`

```typescript
async function generateOcrJson(...): Promise<JsonObject> {
  if (ocrProvider === "gemini") { return generateJson(...); }
  if (ocrProvider === "groq")   { return generateGroqJson(...); }
  if (ocrProvider === "niner_router") { return generateNinerRouterJson(...); }
  throw new FunctionError(503, "AI_PROVIDER_NOT_SUPPORTED", "OCR_AI_PROVIDER không được hỗ trợ.");
}
```

### Backend: Sửa đổi `answerChat`

Thay thế lời gọi `generateJson` bằng `generateNinerRouterJson` với `response_format: { type: "json_object" }`. System prompt giữ nguyên nội dung, chỉ thêm trường `response_format` vào request.

### Backend: Sửa đổi `ocrModelVersion`

```typescript
function ocrModelVersion(): string {
  if (ocrProvider === "groq") return groqModel;
  if (ocrProvider === "niner_router") return ninerRouterModel;
  return model; // gemini
}
```

### Backend: Sửa đổi `recordAiMetric`

Cập nhật logic chọn `p_model` để bao gồm 9router:
```typescript
p_model: action === "extract"
  ? ocrModelVersion()
  : action === "chat"
  ? ninerRouterModel       // ← mới
  : action === "transcribe"
  ? transcriptionModel
  : model,
```

### Flutter: ConnectivityService

**Vị trí**: `lib/core/network/connectivity_service.dart` (file mới)

```dart
import 'package:connectivity_plus/connectivity_plus.dart';

class ConnectivityService {
  const ConnectivityService();

  /// Trả về true nếu thiết bị có kết nối mạng hoạt động.
  /// Fallback về false nếu không xác định được trong 2 giây.
  Future<bool> isOnline() async { ... }
}
```

Dùng `connectivity_plus` (đã có trong `pubspec.yaml` version 7.3.1). Kiểm tra `ConnectivityResult` không phải `none` + timeout 2 giây bằng `Future.any([check, Future.delayed(...).then((_) => false)])`.

### Flutter: AIChatAssistant

**Vị trí**: `lib/features/chat/domain/ai_chat_assistant.dart` (file mới)

```dart
class AIChatAssistant {
  const AIChatAssistant({
    required SupabaseFunctionClient functions,
    required InvoiceRepository invoices,
    required IncomeRepository incomes,
    Uuid uuid = const Uuid(),
  });

  Future<ChatReply> answer(String question) async { ... }
}
```

**Trách nhiệm**:
- Thu thập `facts` từ `InvoiceRepository` (dashboard tháng hiện tại) và `IncomeRepository` (tổng thu nhập tháng hiện tại) — hai query song song bằng `Future.wait`.
- Gọi `SupabaseFunctionClient.invoke` với `action: "chat"`, `question`, `facts`, `requestId` (UUID v4), `locale: "vi-VN"`.
- Xử lý HTTP 422 `CHAT_OUT_OF_SCOPE` và `CHAT_FACTS_REQUIRED` với thông báo cụ thể.
- Timeout 30 giây bằng `.timeout(Duration(seconds: 30))`.

### Flutter: ChatOrchestrator

**Vị trí**: `lib/features/chat/domain/chat_orchestrator.dart` (file mới)

```dart
class ChatOrchestrator {
  const ChatOrchestrator({
    required ConnectivityService connectivity,
    required AIChatAssistant aiAssistant,
    required LocalChatAssistant localAssistant,
  });

  Future<ChatReply> answer(String question, {DateTime? now}) async { ... }
}
```

**Logic điều phối**:
- Gọi `connectivity.isOnline()` trước.
- Nếu offline → gọi `localAssistant.answer(question, now: now)`.
- Nếu online → gọi `aiAssistant.answer(question)`.
  - Nếu thành công → trả về kết quả AI.
  - Nếu network error, timeout, hoặc HTTP 5xx → fallback về `localAssistant.answer(question, now: now)`.
  - Nếu HTTP 400/401/403 → trả về `ChatReply` với thông báo lỗi tiếng Việt (không fallback).
  - Nếu HTTP 429 → trả về `ChatReply` thông báo hệ thống đang bận (không fallback).

---

## Data Models

**Flutter → Backend (Request body)**:
```json
{
  "action": "chat",
  "requestId": "uuid-v4",
  "locale": "vi-VN",
  "question": "Chi tiêu tháng này bao nhiêu?",
  "facts": [
    { "key": "period", "value": "Tháng 6/2025" },
    { "key": "invoice_count", "value": "12" },
    { "key": "total_minor_vnd", "value": "2450000" },
    { "key": "previous_total_minor_vnd", "value": "1980000" }
  ]
}
```

**Backend → 9router (Request body)**:
```json
{
  "model": "gpt-4o",
  "messages": [
    {
      "role": "system",
      "content": "Bạn là trợ lý tài chính...\nFACTS: [...]\nQUESTION: ..."
    },
    {
      "role": "user",
      "content": "Chi tiêu tháng này bao nhiêu?"
    }
  ],
  "response_format": { "type": "json_object" },
  "temperature": 0.15
}
```

**9router → Backend (Response)**:
```json
{
  "choices": [{
    "message": {
      "content": "{\"answer\": \"Tháng 6/2025 bạn đã chi 2.450.000đ.\", \"usedExternalData\": false}"
    }
  }]
}
```

**Backend → Flutter (Response)**:
```json
{
  "answer": "Tháng 6/2025 bạn đã chi 2.450.000đ.",
  "usedExternalData": false,
  "citations": [{ "label": "Dữ liệu cá nhân Tháng 6/2025", "sourceType": "local", "sourceId": "2025-06" }],
  "modelVersion": "gpt-4o"
}
```

### Request/Response: Action `extract` với 9router

**Backend → 9router (Request body có ảnh)**:
```json
{
  "model": "gpt-4o",
  "messages": [{
    "role": "user",
    "content": [
      { "type": "text", "text": "<extraction prompt>" },
      {
        "type": "image_url",
        "image_url": { "url": "data:image/jpeg;base64,<base64data>" }
      }
    ]
  }],
  "response_format": { "type": "json_object" },
  "temperature": 0.1
}
```

> Khi không có ảnh (text-only), `content` là chuỗi văn bản đơn giản.

### Facts Schema (Flutter → Backend)

`AIChatAssistant` thu thập facts từ 2 nguồn độc lập:

| key | Nguồn | Kiểu | Mô tả |
|-----|-------|------|-------|
| `period` | `DashboardSnapshot` | string | Tháng hiện tại, ví dụ `"Tháng 6/2025"` |
| `invoice_count` | `DashboardSnapshot.invoiceCount` | integer string | Số hóa đơn tháng này |
| `total_minor_vnd` | `DashboardSnapshot.totalMinor` | integer string | Tổng chi tháng này (VND minor) |
| `previous_total_minor_vnd` | `DashboardSnapshot.previousMonthTotalMinor` | integer string | Tổng chi tháng trước |
| `budget_count` | `DashboardSnapshot` (nếu có budget) | integer string | Số ngân sách đang theo dõi |
| `budget_limit_minor_vnd` | `DashboardSnapshot.budgetLimitMinor` | integer string | Hạn mức ngân sách |

Facts về thu nhập (từ `IncomeRepository`):
- Lọc `IncomeEntry` theo tháng hiện tại, tính `total`, thêm fact dạng: `{ key: "income_total_minor_vnd", value: "<sum>" }` (nếu tổng > 0).

**Ràng buộc bảo mật**: Chỉ gửi các giá trị số tổng hợp. Không đưa `sellerName`, địa chỉ, số điện thoại, email, hay bất kỳ chuỗi văn bản tự do nào vào `facts`.

### ChatReply Mapping

`AIChatAssistant` map response backend → `ChatReply`:
```dart
ChatReply(
  text: response['answer'] as String,
  citations: (response['citations'] as List?)
      ?.whereType<Map>()
      .map((c) => ChatCitation.fromJson(Map<String, Object?>.from(c)))
      .toList() ?? const [],
)
```

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: NinerRouterClient — Cấu hình URL và Model

*For any* valid base URL string và model name được set trong environment, `NinerRouterClient` gửi request đến `{baseUrl}/chat/completions` với field `model` trong body bằng giá trị đã cấu hình.

**Validates: Requirements 1.2, 1.4, 2.1, 2.2**

### Property 2: Log Redaction của API Key

*For any* chuỗi log chứa pattern `sk-[A-Za-z0-9]{10,}`, sau khi đi qua hàm redact, chuỗi kết quả không còn chứa bất kỳ đoạn nào khớp pattern đó và thay bằng `[redacted]`.

**Validates: Requirements 2.8, 8.3**

### Property 3: NinerRouterClient — Retry trên 5xx

*For any* HTTP 5xx status code trả về từ 9router ở lần đầu, `NinerRouterClient` thực hiện đúng 1 lần retry; nếu lần retry cũng nhận 5xx, exception cuối cùng có code `MODEL_ERROR` và HTTP status 502.

**Validates: Requirements 2.5**

### Property 4: NinerRouterClient — Response content extraction

*For any* HTTP 200 response hợp lệ từ 9router có `choices[0].message.content` là chuỗi không rỗng, `NinerRouterClient` trả về chính xác nội dung đó mà không thay đổi.

**Validates: Requirements 2.3**

*For any* HTTP 200 response có `choices[0].message.content` vắng mặt hoặc là chuỗi rỗng, `NinerRouterClient` ném lỗi `EMPTY_MODEL_RESPONSE`.

**Validates: Requirements 2.7**

### Property 5: OCR Model Version

*For any* model name được cấu hình qua `NINER_ROUTER_MODEL` khi `OCR_AI_PROVIDER=niner_router`, `ocrModelVersion()` trả về chính xác giá trị đó.

**Validates: Requirements 4.8**

### Property 6: Chat — Response mapping

*For any* valid 9router response chứa trường `answer` là chuỗi không rỗng, `answerChat` trả về object có `answer` bằng giá trị đó, `usedExternalData: false`, và `modelVersion` bằng `ninerRouterModel`.

**Validates: Requirements 3.4**

### Property 7: ChatOrchestrator — Routing theo connectivity

*For any* câu hỏi hợp lệ khi `ConnectivityService` trả `online`, `ChatOrchestrator` gọi `AIChatAssistant` và không gọi `LocalChatAssistant` (trừ khi AI thất bại). *For any* câu hỏi hợp lệ khi `ConnectivityService` trả `offline`, `ChatOrchestrator` gọi `LocalChatAssistant` và không gọi `AIChatAssistant`.

**Validates: Requirements 6.1, 6.2**

### Property 8: ChatOrchestrator — Fallback khi AI lỗi

*For any* lỗi mạng, timeout, hoặc HTTP 5xx từ `AIChatAssistant`, `ChatOrchestrator` fallback về `LocalChatAssistant` và trả về `ChatReply` từ `LocalChatAssistant`.

**Validates: Requirements 6.3**

### Property 9: AIChatAssistant — Facts chỉ chứa giá trị số tổng hợp

*For any* tập dữ liệu hóa đơn và thu nhập, mảng `facts` mà `AIChatAssistant` gửi lên backend chỉ chứa các cặp key-value với key nằm trong `chatFactKeys` đã định nghĩa và value là chuỗi số nguyên (ngoại trừ `period`), không chứa tên merchant, địa chỉ, hay chuỗi tự do từ dữ liệu người dùng.

**Validates: Requirements 8.5**

### Property 10: Response không chứa thông tin cấu hình nhạy cảm

*For any* request đến `ai-api`, response trả về không chứa các field `ninerRouterApiKey`, `ninerRouterBaseUrl`, `ninerRouterModel`, hay bất kỳ biến thể tên tương tự nào.

**Validates: Requirements 8.2**

### Property 11: recordAiMetric — model parameter khi dùng 9router

*For any* request xử lý qua `NinerRouterClient`, `recordAiMetric` được gọi với tham số `model` bằng giá trị `ninerRouterModel` đang được cấu hình.

**Validates: Requirements 9.4**

### Property 12: AIChatAssistant — Request body structure

*For any* câu hỏi hợp lệ, HTTP request mà `AIChatAssistant` gửi đến `ai-api` có body JSON chứa đầy đủ các trường `action`, `requestId`, `locale`, `question`, `facts` — và `requestId` là UUID v4 duy nhất mỗi request.

**Validates: Requirements 7.1**

---

## Error Handling

### Backend — Bảng Mã Lỗi

| Tình huống | HTTP Status | Error Code |
|-----------|-------------|------------|
| `NINER_ROUTER_API_KEY` không được cấu hình | 503 | `AI_NOT_CONFIGURED` |
| `OCR_AI_PROVIDER` không hợp lệ | 503 | `AI_PROVIDER_NOT_SUPPORTED` |
| 9router trả HTTP 429 | 429 | `MODEL_RATE_LIMITED` |
| 9router trả HTTP 5xx (sau retry) | 502 | `MODEL_ERROR` |
| Request đến 9router timeout | 504 | `MODEL_TIMEOUT` |
| `choices[0].message.content` rỗng/vắng | 502 | `EMPTY_MODEL_RESPONSE` |
| Content từ 9router không parse được JSON | 502 | `INVALID_MODEL_JSON` |
| Chat response thiếu trường `answer` | 502 | `INVALID_CHAT_RESPONSE` |
| OCR response JSON không hợp lệ | 502 | `INVALID_OCR_RESPONSE` |
| 9router không khả dụng (MODEL_ERROR/TIMEOUT) | 503 | `AI_PROVIDER_UNAVAILABLE` |

### Backend — Chuỗi Xử Lý Lỗi `answerChat` với 9router

```
parseChat (validation)
  → CHAT_OUT_OF_SCOPE (422) nếu không phải finance question
  → CHAT_FACTS_REQUIRED (422) nếu facts rỗng
generateNinerRouterJson
  → AI_NOT_CONFIGURED (503) nếu không có API key
  → MODEL_RATE_LIMITED (429) nếu 9router 429
  → MODEL_ERROR (502) / MODEL_TIMEOUT (504) nếu thất bại sau retry
  → EMPTY_MODEL_RESPONSE (502) nếu content rỗng
answerChat — parse JSON response
  → INVALID_CHAT_RESPONSE (502) nếu JSON sai schema
```

### Frontend — Xử Lý Lỗi trong ChatOrchestrator

```
ConnectivityService.isOnline()
  → offline: LocalChatAssistant (immediate fallback)
  → online: AIChatAssistant.answer()
    → NetworkException / timeout / HTTP 5xx: LocalChatAssistant (graceful fallback)
    → HTTP 429: ChatReply("Hệ thống đang bận, vui lòng thử lại sau ít phút.")
    → HTTP 400/401/403: ChatReply("Không thể kết nối dịch vụ AI. Hãy thử lại sau.")
    → HTTP 422 CHAT_OUT_OF_SCOPE: ChatReply("Mình chỉ có thể trả lời các câu hỏi về tài chính cá nhân...")
    → HTTP 422 CHAT_FACTS_REQUIRED: ChatReply("Bạn chưa có đủ dữ liệu tài chính để mình phân tích...")
```

---

## Luồng Dữ Liệu Chi Tiết

### Luồng Chat (Online)

```mermaid
sequenceDiagram
    actor User
    participant UI as Chat UI
    participant CO as ChatOrchestrator
    participant CS as ConnectivityService
    participant ACA as AIChatAssistant
    participant IR as InvoiceRepository
    participant ICR as IncomeRepository
    participant SFC as SupabaseFunctionClient
    participant EF as ai-api Edge Function
    participant NR as 9router API

    User->>UI: Nhập câu hỏi
    UI->>CO: answer(question)
    CO->>CS: isOnline()
    CS-->>CO: true (online)
    CO->>ACA: answer(question)
    ACA->>IR: watchDashboard(currentMonthKey).first
    ACA->>ICR: getAll() [filter tháng hiện tại]
    IR-->>ACA: DashboardSnapshot
    ICR-->>ACA: List<IncomeEntry>
    ACA->>ACA: buildFacts(snapshot, incomes)
    ACA->>SFC: invoke({action:chat, question, facts, requestId, locale})
    SFC->>EF: POST /functions/v1/ai-api
    EF->>EF: parseChat (validation + isPersonalFinanceQuestion)
    EF->>NR: POST /v1/chat/completions
    NR-->>EF: {choices:[{message:{content:"{\"answer\":\"...\"}"}}]}
    EF->>EF: parse JSON content → validate schema
    EF-->>SFC: {answer, usedExternalData, citations, modelVersion}
    SFC-->>ACA: Map<String, dynamic>
    ACA-->>CO: ChatReply(text, citations)
    CO-->>UI: ChatReply
    UI-->>User: Hiển thị câu trả lời
```

### Luồng Chat (Offline / AI Error Fallback)

```mermaid
sequenceDiagram
    actor User
    participant UI as Chat UI
    participant CO as ChatOrchestrator
    participant CS as ConnectivityService
    participant ACA as AIChatAssistant
    participant LCA as LocalChatAssistant

    User->>UI: Nhập câu hỏi
    UI->>CO: answer(question)
    CO->>CS: isOnline()
    CS-->>CO: false (offline) OR ACA throws error
    CO->>LCA: answer(question, now: now)
    LCA-->>CO: ChatReply (rule-based)
    CO-->>UI: ChatReply
    UI-->>User: Hiển thị câu trả lời (rule-based)
```

### Luồng OCR với 9router

```mermaid
sequenceDiagram
    participant AEC as AiExtractionClient
    participant EF as ai-api Edge Function
    participant GOJ as generateOcrJson
    participant NRC as NinerRouterClient\n(generateNinerRouterJson)
    participant NR as 9router API

    AEC->>EF: POST {action:extract, imageBase64, mimeType, requestId}
    EF->>EF: parseExtraction (validation)
    EF->>EF: buildExtractionPrompt + image
    EF->>GOJ: generateOcrJson(prompt, schema, 0.1, 30000, image)
    GOJ->>GOJ: check OCR_AI_PROVIDER == "niner_router"
    GOJ->>NRC: generateNinerRouterJson(prompt, schema, 0.1, 30000, image)
    NRC->>NR: POST /v1/chat/completions\n(content array với text + image_url)
    NR-->>NRC: {choices:[{message:{content:"{...invoice JSON...}"}}]}
    NRC-->>GOJ: JsonObject (parsed)
    GOJ-->>EF: JsonObject
    EF->>EF: normalizeInvoiceItemFields
    EF->>EF: normalizeInvoiceCategories
    EF->>EF: validateInvoice
    EF-->>AEC: {requestId, invoice, evidence, modelVersion}
```

---

## Các File Cần Thay Đổi

### Backend

| File | Loại thay đổi | Mô tả |
|------|---------------|-------|
| `supabase/functions/ai-api/index.ts` | Sửa đổi | Thêm `generateNinerRouterJson`, biến môi trường 9router, cập nhật `generateOcrJson`, `answerChat`, `ocrModelVersion`, `recordAiMetric` |

### Flutter

| File | Loại thay đổi | Mô tả |
|------|---------------|-------|
| `lib/core/network/connectivity_service.dart` | **Tạo mới** | `ConnectivityService` dùng `connectivity_plus` |
| `lib/features/chat/domain/ai_chat_assistant.dart` | **Tạo mới** | `AIChatAssistant` gọi backend với facts |
| `lib/features/chat/domain/chat_orchestrator.dart` | **Tạo mới** | `ChatOrchestrator` điều phối AI vs Local |
| `lib/features/chat/domain/local_chat_assistant.dart` | **Không thay đổi** | Giữ nguyên hoàn toàn |
| `lib/features/chat/presentation/` (widget/provider dùng chat) | Sửa đổi nhỏ | Thay thế trực tiếp `LocalChatAssistant` bằng `ChatOrchestrator` |
| `pubspec.yaml` | Kiểm tra | `connectivity_plus: 7.3.1` đã có — không cần thêm dependency |

---

## API Contract Giữa Flutter và Backend

### Endpoint

```
POST https://mjirsdljxrikuhimbkrn.supabase.co/functions/v1/ai-api
Authorization: Bearer <supabase-jwt>
Content-Type: application/json
```

### Action: `chat`

**Request**:
```typescript
{
  action: "chat",
  requestId: string,       // UUID v4, 8-128 ký tự [A-Za-z0-9._:-]
  locale: "vi-VN",
  question: string,        // Tối đa 2000 ký tự, không rỗng
  facts: Array<{           // Tối đa 40 items
    key: string,           // Phải nằm trong chatFactKeys
    value: string          // Số nguyên string hoặc "Tháng M/YYYY"
  }>
}
```

**Response thành công (200)**:
```typescript
{
  answer: string,           // Câu trả lời tiếng Việt, 1-8000 ký tự
  usedExternalData: false,  // Luôn false với 9router (dùng FACTS nội bộ)
  citations: Array<{
    label: string,
    sourceType: "local",
    sourceId: string
  }>,
  modelVersion: string      // Giá trị NINER_ROUTER_MODEL
}
```

**Response lỗi**:
```typescript
// HTTP 4xx/5xx
{
  code: string,    // Xem bảng mã lỗi phía trên
  message: string  // Thông báo tiếng Việt
}
```

**Các trường hợp lỗi đặc biệt**:
- `422 CHAT_OUT_OF_SCOPE` — câu hỏi ngoài phạm vi tài chính cá nhân
- `422 CHAT_FACTS_REQUIRED` — chưa có đủ dữ liệu tài chính
- `429 RATE_LIMITED` — quá nhiều request

---

## Testing Strategy

**Unit tests cho `generateNinerRouterJson`** (dùng mock fetch):
- Retry logic: mock 5xx → 5xx, verify 1 retry và error `MODEL_ERROR`
- Rate limit: mock 429, verify no retry và error `MODEL_RATE_LIMITED`
- Timeout: mock slow response > 30s, verify `MODEL_TIMEOUT`
- Content extraction: verify `choices[0].message.content` parsing
- Log redaction: verify `sk-...` bị redact trong mọi log message

**Unit tests cho routing**:
- `generateOcrJson` với `OCR_AI_PROVIDER=niner_router` → gọi `generateNinerRouterJson`
- `generateOcrJson` với `OCR_AI_PROVIDER=gemini` → gọi `generateJson` (không thay đổi)
- `ocrModelVersion()` với từng provider

**Property-based tests** (dùng [fast-check](https://github.com/dubzzz/fast-check) — TypeScript PBT library):

Mỗi property test chạy tối thiểu 100 iterations. Mỗi test được tag theo format:
`// Feature: 9router-ai-integration, Property N: <property text>`

- **Property 1** — `fc.string()` làm base URL và model name, verify request URL và model field trong body
- **Property 2** — `fc.string()` chứa `sk-` patterns, verify redact function
- **Property 3** — `fc.integer({min: 500, max: 599})` làm HTTP status, verify retry + final error
- **Property 4** — `fc.string({minLength: 1})` làm content, verify extraction / empty string verify error
- **Property 5** — `fc.string({minLength: 1})` làm model name, verify `ocrModelVersion()`
- **Property 6** — `fc.string({minLength: 1})` làm answer, verify response mapping
- **Property 10** — `fc.anything()` làm request, verify response fields
- **Property 11** — `fc.string()` làm model name, verify `recordAiMetric` call args

### Kiểm Tra Flutter (Dart)

**Unit tests** cho `AIChatAssistant` (dùng `mocktail` hoặc `mockito`):
- Facts collection từ cả 2 repository
- Request body structure với các câu hỏi khác nhau
- Response mapping sang `ChatReply`
- Xử lý HTTP 422 với 2 error codes
- Timeout behavior

**Unit tests** cho `ChatOrchestrator`:
- Online → `AIChatAssistant` được gọi
- Offline → `LocalChatAssistant` được gọi, `AIChatAssistant` không được gọi
- AI error → fallback về `LocalChatAssistant`
- HTTP 400/401/403/429 → error reply, không fallback

**Property-based tests** (dùng [dart_test](https://pub.dev/packages/test) với [fast_check](https://pub.dev/packages/fast_check) hoặc tương đương):

- **Property 7** — Với bất kỳ câu hỏi nào: online routing và offline routing đều đúng
- **Property 8** — Với bất kỳ AI error nào: fallback behavior nhất quán
- **Property 9** — Với bất kỳ invoice/income data nào: facts chỉ chứa aggregate numbers
- **Property 12** — Với bất kỳ câu hỏi nào: request body có đủ required fields và UUID mới

**Integration tests** (chạy với Supabase local hoặc mocked):
- End-to-end: câu hỏi từ Flutter → response từ backend với 9router mocked
- OCR với `OCR_AI_PROVIDER=niner_router`: image extraction pipeline hoàn chỉnh

### Kiểm Tra Cấu Hình (Smoke Tests)

- Xác nhận `NINER_ROUTER_API_KEY` được đọc đúng key name
- Xác nhận default values khi env vars không được set
- Xác nhận API key không xuất hiện trong log output

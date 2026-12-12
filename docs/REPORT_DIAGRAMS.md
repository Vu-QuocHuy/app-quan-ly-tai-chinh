# Sơ đồ và thuyết minh cho báo cáo Quản lý Tài chính

Tài liệu bổ sung cho [REPORT_APP_CONTENT.md](REPORT_APP_CONTENT.md). Mỗi sơ đồ có một đoạn thuyết minh để đưa vào Chương 2 hoặc Chương 3 và một chú thích hình gợi ý. Báo cáo mẫu `BÁO CÁO LẬP TRÌNH ANDROID (1).docx` dùng use case tổng quát, các luồng tuần tự, sơ đồ dữ liệu và kiến trúc; các hình dưới đây giữ cách trình bày đó nhưng dùng đúng chức năng và công nghệ của ứng dụng này. Mã PlantUML/Mermaid là **nguồn sơ đồ**, cần kết xuất thành ảnh trước khi chèn vào Word.

## 2.1. Biểu đồ use case

### 2.1.1. Use case tổng quát

Người dùng là tác nhân chính của ứng dụng. Sau khi đăng nhập, họ có thể ghi thu chi, xử lý hóa đơn, xem báo cáo, quản lý ngân sách, quét VietQR, đồng bộ và tham gia nhóm. Supabase Auth, VLM và ứng dụng ngân hàng là các hệ thống bên ngoài tham gia vào một số luồng. Dự án không có màn hình quản trị viên như báo cáo mẫu, nên sơ đồ không đặt tác nhân quản trị viên.

**Hình 2.1 — Biểu đồ use case tổng quát của ứng dụng.**

```plantuml
@startuml
left to right direction
actor "Người dùng" as User
actor "Supabase Auth" as Auth
actor "Dịch vụ VLM" as VLM
actor "Ứng dụng ngân hàng" as Bank

rectangle "Quản lý Tài chính" {
  usecase "Đăng ký / đăng nhập" as Login
  usecase "Ghi thu / chi" as Entry
  usecase "Nhập ảnh hóa đơn" as Import
  usecase "Kiểm tra và sửa\nhóa đơn" as Review
  usecase "Xem giao dịch\nvà tổng quan" as Dashboard
  usecase "Quản lý ngân sách\nvà kế hoạch" as Budget
  usecase "Quét VietQR và\nquản lý lịch sử" as QR
  usecase "Đồng bộ dữ liệu" as Sync
  usecase "Quản lý nhóm và\nchia khoản chi" as Group
  usecase "Sao lưu / khôi phục" as Backup
}

User --> Login
User --> Entry
User --> Import
User --> Review
User --> Dashboard
User --> Budget
User --> QR
User --> Sync
User --> Group
User --> Backup
Auth --> Login
VLM --> Import
Bank --> QR
Import ..> Review : <<include>>
@enduml
```

### 2.1.2. Phân rã use case nhập hóa đơn

Luồng nhập hóa đơn tách rõ việc lấy dữ liệu từ ảnh và việc người dùng xác nhận. Sau khi chọn ảnh, hệ thống kiểm tra kích thước, gọi backend AI, phân tích kết quả, phân loại mặt hàng và kiểm tra trùng. Người dùng có thể sửa bản nháp hoặc hủy; chỉ thao tác xác nhận mới lưu hóa đơn với trạng thái đã xác nhận. Nếu AI lỗi, người dùng có thể chuyển sang nhập tay.

**Hình 2.2 — Use case nhập và xác nhận hóa đơn.**

```plantuml
@startuml
left to right direction
actor "Người dùng" as User
actor "Dịch vụ VLM" as VLM
rectangle "Quản lý Tài chính" {
  usecase "Chọn / chụp ảnh" as Select
  usecase "Kiểm tra ảnh" as Validate
  usecase "Trích xuất dữ liệu" as Extract
  usecase "Kiểm tra trùng và\nphân loại" as Enrich
  usecase "Xem và sửa bản nháp" as Review
  usecase "Xác nhận lưu" as Save
  usecase "Nhập khoản chi thủ công" as Manual
}
User --> Select
User --> Review
User --> Save
User --> Manual
Select ..> Validate : <<include>>
Select ..> Extract : <<include>>
Extract ..> Enrich : <<include>>
Extract ..> Review : <<include>>
VLM --> Extract
Save ..> Review : <<include>>
@enduml
```

**Đặc tả ngắn:** tiền điều kiện là người dùng có phiên hợp lệ và backend AI khả dụng. Hậu điều kiện thành công là hóa đơn đã xác nhận được lưu local cùng sự kiện chờ đồng bộ. Nhánh lỗi không tự tạo giao dịch đã xác nhận. Luồng nhập tay không gọi VLM.

## 2.2. Biểu đồ tuần tự

### 2.2.1. Đăng nhập và khôi phục phiên

GoRouter kiểm tra cấu hình Supabase và người dùng hiện tại trước khi mở trang dữ liệu. Khi chưa có phiên, ứng dụng chuyển tới trang tài khoản và gửi thông tin đăng nhập cho Supabase Auth. Sau khi nhận phiên hợp lệ, router mở trang Tổng quan. Khi mở lại ứng dụng, phiên đã lưu cho phép truy cập dữ liệu local; thao tác cloud sẽ thực hiện khi có mạng.

**Hình 2.3 — Trình tự đăng nhập và mở ứng dụng.**

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant App as Flutter và GoRouter
    participant Auth as Supabase Auth
    participant DB as SQLite local
    U->>App: Mở ứng dụng
    App->>App: Kiểm tra cấu hình và phiên hiện tại
    alt Chưa có phiên
        App-->>U: Hiển thị trang tài khoản
        U->>App: Nhập email và mật khẩu
        App->>Auth: signInWithPassword
        Auth-->>App: Phiên đăng nhập hoặc lỗi
        alt Đăng nhập thành công
            App->>DB: Mở dữ liệu local theo tài khoản
            App-->>U: Chuyển tới Tổng quan
        else Có lỗi
            App-->>U: Hiển thị thông báo lỗi
        end
    else Đã có phiên lưu
        App->>DB: Mở dữ liệu local theo tài khoản
        App-->>U: Chuyển tới Tổng quan
    end
```

### 2.2.2. Nhận dạng ảnh hóa đơn và xác nhận

Đường đi từ nút chụp/chọn ảnh trong giao diện hiện dùng `ImportCoordinator.importImage` và `AiExtractionClient.extractImage`. Client gửi action `extract` tới Edge Function, backend gọi VLM rồi trả dữ liệu để ứng dụng phân tích. Sau khi phân loại và phát hiện trùng, app mở màn hình review. `saveInvoice` chỉ được gọi sau khi người dùng xác nhận; repository ghi hóa đơn và outbox trong một giao dịch SQLite. Mã nguồn còn có `AiExtractionJobClient` cho job bất đồng bộ, nhưng sơ đồ này mô tả luồng nhập ảnh đang nối với giao diện.

**Hình 2.4 — Trình tự xử lý hóa đơn từ ảnh.**

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant UI as Giao diện Flutter
    participant Import as ImportCoordinator
    participant AI as AiExtractionClient
    participant Edge as Edge Function ai-api
    participant VLM as Gemini hoặc Groq
    participant Review as Màn hình review
    participant DB as Drift và SQLite
    U->>UI: Chụp hoặc chọn ảnh
    UI->>Import: importImage ảnh và tên tệp
    Import->>Import: Kiểm tra kích thước ảnh
    Import->>AI: extractImage
    AI->>Edge: action extract, ảnh và phiên xác thực
    Edge->>VLM: Yêu cầu trích xuất có cấu trúc
    VLM-->>Edge: Dữ liệu hóa đơn
    Edge-->>AI: Kết quả trích xuất
    AI-->>Import: InvoiceEntity trạng thái needsReview
    Import->>Import: Phân loại và kiểm tra trùng
    Import-->>UI: Bản nháp
    UI->>Review: Mở màn hình kiểm tra
    alt Người dùng xác nhận
        U->>Review: Sửa trường và nhấn lưu
        Review->>Review: Kiểm tra dữ liệu
        Review->>DB: saveInvoice hóa đơn đã xác nhận
        DB->>DB: Ghi hóa đơn và outbox trong giao dịch
        Review-->>U: Trở về danh sách
    else AI hoặc dữ liệu không hợp lệ
        UI-->>U: Hiển thị lỗi, cho phép nhập tay
    end
```

### 2.2.3. Đồng bộ và xử lý xung đột

Thay đổi hóa đơn được lưu local trước, kèm outbox. `SyncCoordinator.runOnce` đẩy các sự kiện chờ lên cloud, sau đó tải hóa đơn và dữ liệu tham chiếu theo cursor. Khi hai bản sửa không thể tự hợp nhất, ứng dụng lưu thông tin xung đột để người dùng chọn bản giữ lại; việc tải từ cloud không tạo lại outbox. Nếu mất mạng, sự kiện vẫn ở local để thử lại.

**Hình 2.5 — Trình tự đồng bộ local và cloud.**

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant UI as Giao diện Flutter
    participant DB as Drift SQLite
    participant Sync as SyncCoordinator
    participant Cloud as Supabase PostgreSQL
    U->>UI: Sửa giao dịch
    UI->>DB: Lưu dữ liệu và sự kiện outbox
    UI-->>U: Hiển thị dữ liệu local
    Sync->>DB: Đọc lô outbox chờ gửi
    loop Từng sự kiện chờ
        Sync->>Cloud: Đẩy thay đổi với phiên hợp lệ
        alt Gửi thành công
            Cloud-->>Sync: Đã áp dụng
            Sync->>DB: Đánh dấu sự kiện hoàn tất
        else Mạng hoặc server lỗi
            Cloud-->>Sync: Lỗi
            Sync->>DB: Giữ sự kiện để thử lại
        end
    end
    Sync->>Cloud: Tải thay đổi sau cursor
    Cloud-->>Sync: Dữ liệu mới và tombstone
    alt Có xung đột revision
        Sync->>DB: Lưu snapshot xung đột
        UI-->>U: Cho chọn bản local hoặc cloud
    else Không xung đột
        Sync->>DB: Áp dụng dữ liệu cloud, cập nhật cursor
    end
```

### 2.2.4. Quét VietQR

Mã VietQR chỉ chứa thông tin để chuẩn bị chuyển khoản. Ứng dụng phân tích mã và có thể mở app ngân hàng, nhưng trạng thái thanh toán được ghi theo lựa chọn của người dùng khi quay lại, không phải phản hồi xác nhận từ ngân hàng.

**Hình 2.6 — Trình tự quét và xác nhận thanh toán QR.**

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant App as Ứng dụng
    participant Parser as VietQR parser
    participant Bank as Ứng dụng ngân hàng
    participant DB as Lịch sử QR
    U->>App: Quét mã QR
    App->>Parser: Phân tích dữ liệu mã
    Parser-->>App: Ngân hàng, tài khoản, số tiền nếu có
    App-->>U: Hiển thị thông tin để kiểm tra
    U->>App: Mở ứng dụng ngân hàng
    App->>Bank: Mở liên kết thanh toán
    Bank-->>U: Người dùng thực hiện hoặc hủy
    U->>App: Quay lại và tự chọn kết quả
    alt Xác nhận đã thanh toán
        App->>DB: Lưu lịch sử đã xác nhận
    else Chưa thanh toán
        App-->>U: Không ghi là đã thanh toán
    end
```

## 2.3. Thiết kế cơ sở dữ liệu

### 2.3.1. Sơ đồ kết nối các bảng

#### a. ERD SQLite trên thiết bị

Sơ đồ tập trung vào bảng nghiệp vụ chính. `invoices` có các dòng hàng, bằng chứng trích xuất, lần thử trích xuất và bản ghi xung đột. `categories` liên kết hóa đơn, dòng hàng, ngân sách và quy tắc cửa hàng. `incomes` và `plans` là bảng độc lập. `sync_outbox_events` dùng `aggregate_type/aggregate_id`, không có khóa ngoại trực tiếp tới một bảng nghiệp vụ, nên không vẽ quan hệ FK giả. Các bảng `sync_cursors` và `import_jobs` cũng thuộc phần vận hành.

**Hình 2.7 — Quan hệ các bảng SQLite local.**

```mermaid
erDiagram
    CATEGORIES {
        text id PK
        text name
        bool is_system
    }
    INVOICES {
        text id PK
        text category_id FK
        text seller_name
        integer total_minor
        text status
        integer revision
    }
    INVOICE_LINES {
        text id PK
        text invoice_id FK
        text category_id FK
        integer total_minor
    }
    FIELD_EVIDENCES {
        text id PK
        text invoice_id FK
        text field_name
        text normalized_value
    }
    EXTRACTION_ATTEMPTS {
        text id PK
        text invoice_id FK
        text state
    }
    INVOICE_CONFLICTS {
        text invoice_id PK, FK
        integer remote_revision
    }
    BUDGETS {
        text id PK
        text category_id FK
        text month_key
        integer limit_minor
    }
    MERCHANT_RULES {
        text id PK
        text category_id FK
        text normalized_merchant
    }
    INCOMES {
        text id PK
        integer amount_minor
        datetime received_at
    }
    PLANS {
        text id PK
        text kind
        text payload_json
    }
    CATEGORIES o|--o{ INVOICES : category_id
    CATEGORIES o|--o{ INVOICE_LINES : category_id
    CATEGORIES ||--o{ BUDGETS : category_id
    CATEGORIES ||--o{ MERCHANT_RULES : category_id
    INVOICES ||--o{ INVOICE_LINES : invoice_id
    INVOICES ||--o{ FIELD_EVIDENCES : invoice_id
    INVOICES ||--o{ EXTRACTION_ATTEMPTS : invoice_id
    INVOICES ||--o| INVOICE_CONFLICTS : invoice_id
```

#### b. ERD dữ liệu cloud

Cloud dùng `user_id` gắn với `auth.users` và RLS. Các bảng hóa đơn, dòng hàng và bằng chứng dùng khóa ghép `(user_id, id)`; bảng ngân sách tham chiếu danh mục bằng `(user_id, category_id)`. Cột `category_id` của `invoices` là liên kết nghiệp vụ trong schema đầu tiên, không khai báo khóa ngoại, nên không biểu diễn như FK trong hình. `income_entries` và `planning_entries` là dữ liệu thu nhập/kế hoạch theo tài khoản.

**Hình 2.8 — Quan hệ dữ liệu cá nhân trên Supabase PostgreSQL.**

```mermaid
erDiagram
    AUTH_USERS {
        uuid id PK
    }
    PROFILES {
        uuid user_id PK, FK
        text display_name
    }
    INVOICES {
        uuid user_id PK, FK
        text id PK
        text seller_name
        bigint total_minor
        int revision
    }
    INVOICE_LINES {
        uuid user_id PK, FK
        text id PK
        text invoice_id FK
        bigint total_minor
    }
    FIELD_EVIDENCES {
        uuid user_id PK, FK
        text id PK
        text invoice_id FK
        text field_name
    }
    CATEGORIES {
        uuid user_id PK, FK
        text id PK
        text name
    }
    BUDGETS {
        uuid user_id PK, FK
        text id PK
        text category_id FK
        text month_key
    }
    INCOME_ENTRIES {
        uuid user_id PK, FK
        text id PK
        bigint amount_minor
    }
    PLANNING_ENTRIES {
        uuid user_id PK, FK
        text id PK
        text kind
    }
    AUTH_USERS ||--o| PROFILES : user_id
    AUTH_USERS ||--o{ INVOICES : user_id
    AUTH_USERS ||--o{ CATEGORIES : user_id
    AUTH_USERS ||--o{ INCOME_ENTRIES : user_id
    AUTH_USERS ||--o{ PLANNING_ENTRIES : user_id
    INVOICES ||--o{ INVOICE_LINES : user_id_invoice_id
    INVOICES ||--o{ FIELD_EVIDENCES : user_id_invoice_id
    CATEGORIES ||--o{ BUDGETS : user_id_category_id
```

#### c. ERD nhóm và quỹ chung

Nhóm có chủ sở hữu, danh sách thành viên, khoản chi chung và các phần chia theo thành viên. `group_fund_entries` lưu dòng nạp hoặc chi của quỹ, gắn với nhóm và người thực hiện. Sơ đồ này là phần mở rộng; trước khi ghi là chức năng đã triển khai trên môi trường demo, cần xác nhận migration nhóm/quỹ đã chạy.

**Hình 2.9 — Quan hệ dữ liệu nhóm và quỹ chung.**

```mermaid
erDiagram
    EXPENSE_GROUPS {
        uuid id PK
        uuid owner_id FK
        text name
        text invite_code
    }
    EXPENSE_GROUP_MEMBERS {
        uuid group_id PK, FK
        uuid user_id PK, FK
        text role
    }
    GROUP_EXPENSES {
        uuid id PK
        uuid group_id FK
        uuid payer_id FK
        bigint total_minor
    }
    GROUP_EXPENSE_SPLITS {
        uuid expense_id PK, FK
        uuid user_id PK, FK
        bigint amount_minor
        timestamptz settled_at
    }
    GROUP_FUND_ENTRIES {
        uuid id PK
        uuid group_id FK
        uuid actor_id FK
        text kind
        bigint amount_minor
    }
    EXPENSE_GROUPS ||--o{ EXPENSE_GROUP_MEMBERS : group_id
    EXPENSE_GROUPS ||--o{ GROUP_EXPENSES : group_id
    GROUP_EXPENSES ||--o{ GROUP_EXPENSE_SPLITS : expense_id
    EXPENSE_GROUPS ||--o{ GROUP_FUND_ENTRIES : group_id
```

### 2.3.2. Mô tả các bảng chính

**Bảng 2.1 — Vai trò và ràng buộc chính của dữ liệu local.** Kiểu `integer` cho tiền là số nguyên theo đơn vị nhỏ nhất; các cột trong bảng dưới là cột tiêu biểu để thuyết minh, không phải toàn bộ schema.

| Bảng SQLite | Khóa và ràng buộc tiêu biểu | Nội dung lưu |
| --- | --- | --- |
| `invoices` | `id` PK; `category_id` FK có thể rỗng; `source_hash` duy nhất khi có giá trị | Đầu giao dịch/hóa đơn, tổng tiền, trạng thái, revision. |
| `invoice_lines` | `id` PK; `invoice_id` FK xóa theo hóa đơn | Dòng hàng, số lượng, đơn giá, thành tiền. |
| `field_evidences` | `id` PK; `invoice_id` FK xóa theo hóa đơn | Giá trị trích xuất và thông tin người dùng đã sửa. |
| `categories` | `id` PK | Danh mục dùng cho giao dịch và ngân sách. |
| `budgets` | `id` PK; `category_id` FK; duy nhất `(month_key, category_id)` | Hạn mức tháng theo danh mục. |
| `incomes` | `id` PK | Số tiền thu và ngày nhận. |
| `plans` | `id` PK; `payload_json` chứa chi tiết | Kế hoạch định kỳ hoặc mục tiêu. |
| `sync_outbox_events` | `id` PK; `aggregate_type`, `aggregate_id` không phải FK | Thay đổi local đang chờ đồng bộ. |
| `invoice_conflicts` | `invoice_id` vừa là PK vừa là FK | Bản cloud và revision cần người dùng xử lý. |

**Bảng 2.2 — Vai trò và ràng buộc chính của dữ liệu cloud.** Các bảng cá nhân được giới hạn bằng `user_id` và chính sách RLS. `auth.users` là bảng do Supabase Auth quản lý, không phải bảng tài khoản tự thiết kế trong schema ứng dụng.

| Bảng PostgreSQL | Khóa và ràng buộc tiêu biểu | Nội dung lưu |
| --- | --- | --- |
| `profiles` | `user_id` PK/FK tới `auth.users` | Tên hiển thị và thời điểm cập nhật. |
| `invoices` | PK `(user_id, id)`; `cloud_id` duy nhất | Bản hóa đơn đồng bộ theo tài khoản. |
| `invoice_lines` | PK `(user_id, id)`; FK `(user_id, invoice_id)` | Dòng hàng của hóa đơn cloud. |
| `field_evidences` | PK `(user_id, id)`; FK `(user_id, invoice_id)` | Bằng chứng trường hóa đơn. |
| `categories` | PK `(user_id, id)` | Danh mục của tài khoản. |
| `budgets` | PK `(user_id, id)`; FK tới danh mục; duy nhất `(user_id, month_key, category_id)` | Hạn mức tháng. |
| `income_entries` | PK `(user_id, id)` | Khoản thu đồng bộ. |
| `planning_entries` | PK `(user_id, id)`; `kind` là `bill` hoặc `goal` khi chưa xóa | Kế hoạch đồng bộ. |
| `expense_groups` | `id` PK; `owner_id` FK | Nhóm và mã mời. |
| `expense_group_members` | PK `(group_id, user_id)` | Thành viên và vai trò. |
| `group_expenses` / `group_expense_splits` | Khóa theo khoản chi; phần chia tham chiếu khoản chi | Khoản chi nhóm, người trả và phần từng người. |
| `group_fund_entries` | `id` PK; `group_id` và `actor_id` FK | Dòng nạp hoặc chi của quỹ chung. |

## 3.1. Kiến trúc triển khai

Flutter hiển thị giao diện và xử lý trạng thái qua Riverpod/GoRouter. Repository đọc ghi Drift/SQLite để các thao tác thường ngày phản hồi từ dữ liệu local. Bộ đồng bộ đẩy outbox và tải dữ liệu từ Supabase PostgreSQL. Supabase Auth quản lý phiên; Edge Function giữ secret và gọi VLM cho ảnh hóa đơn. Những mũi tên tới VLM thể hiện xử lý trên backend, không phải mô hình chạy trong APK.

**Hình 3.1 — Kiến trúc tổng thể của ứng dụng.**

```mermaid
flowchart LR
    User["Người dùng"] --> UI["Flutter UI<br/>Material 3"]
    subgraph Device["Thiết bị Android"]
        UI --> State["Riverpod và GoRouter"]
        State --> App["Nghiệp vụ và repository"]
        App <--> Local["Drift / SQLite<br/>hóa đơn, ngân sách, outbox"]
        App --> Sync["Bộ đồng bộ"]
    end
    subgraph Supabase["Supabase"]
        Auth["Auth"]
        DB["PostgreSQL và RLS"]
        Edge["Edge Function ai-api"]
    end
    State --> Auth
    Sync <--> DB
    App --> Edge
    Edge --> VLM["Gemini hoặc Groq VLM<br/>theo cấu hình demo"]
```

## Cách đưa sơ đồ vào bản Word

1. Dùng trình kết xuất Mermaid/PlantUML để xuất SVG hoặc PNG; giữ mã nguồn sơ đồ trong phụ lục hoặc repository.
2. Chèn mỗi ảnh cạnh đoạn thuyết minh và thêm chú thích theo số hình của chương. Số hình trong tài liệu này là gợi ý; đánh lại sau khi chốt thứ tự ảnh giao diện.
3. ERD nên xuất ngang trang hoặc tách thành các hình như trên để chữ vẫn đọc được khi in.
4. Đối chiếu bản build và migration của môi trường nộp trước khi biến sơ đồ quỹ chung hay cấu hình VLM thành khẳng định triển khai thực tế.

**Nguồn đối chiếu trong mã:** `lib/app/router/auth_redirect.dart`, `lib/features/ingestion/application/import_coordinator.dart`, `lib/features/ingestion/data/ai_extraction_client.dart`, `lib/features/review/presentation/review_invoice_screen.dart`, `lib/features/sync/application/sync_coordinator.dart`, `lib/core/database/app_database.dart`, `supabase/migrations/20260831040000_initial_cloud_schema.sql`, `supabase/migrations/20260916050000_shared_expense_groups.sql`, `supabase/migrations/20261008100000_income_entries.sql`, `supabase/migrations/20261008110000_planning_entries.sql` và `supabase/migrations/20261008120000_group_fund.sql`.

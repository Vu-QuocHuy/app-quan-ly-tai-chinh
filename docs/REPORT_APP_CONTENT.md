# Tư liệu nội dung báo cáo: ứng dụng Quản lý Tài chính

> Bản nháp để biên tập báo cáo môn **Lập trình Android nâng cao**. Nội dung bám theo
> khung của `BÁO CÁO LẬP TRÌNH ANDROID NÂNG CAO.docx`, kế thừa
> `REPORT_CONTENT_PLAN.md` và `REPORT_PROJECT_DESCRIPTION.md`, đối chiếu thêm
> mã nguồn và README ngày 09/10/2026. Những chỗ ghi **[Cần bổ sung]** không phải
> kết quả đã kiểm chứng.

Các use case, sequence diagram, ERD và sơ đồ kiến trúc kèm thuyết minh nằm trong
[REPORT_DIAGRAMS.md](REPORT_DIAGRAMS.md).

## Thông tin chung

- **Tên đề tài đề xuất:** Xây dựng ứng dụng quản lý thu chi cá nhân và nhóm trên Android, hỗ trợ trích xuất thông tin hóa đơn bằng AI.
- **Tên ứng dụng:** Quản lý Tài chính (`hoadon_insight`).
- **Nhóm thực hiện theo mẫu:** Châu Tùng Dương (CT070117), Dương Thế Duy (CT070213), Vũ Quốc Huy (CT070131), Võ Hồng An (CT070301).
- **Giảng viên hướng dẫn theo mẫu:** TS. Lê Anh Tiến.
- **Phạm vi nền tảng báo cáo:** Android. Giao diện và logic chính viết bằng Flutter/Dart; mã Kotlin là phần host Android.

Tên đề tài cần được nhóm thống nhất trước khi đưa lên bìa. Phần dưới mô tả khả năng có trong mã nguồn; khi trình bày là kết quả hoàn thành, cần xác nhận tính năng đã hoạt động trên bản demo.

## Lời nói đầu — đoạn nháp

Việc ghi lại từng khoản thu chi giúp người dùng nhìn rõ thói quen sử dụng tiền và chủ động đặt giới hạn theo tháng. Tuy nhiên, nhập tay dữ liệu từ hóa đơn mất thời gian, còn thông tin nằm rải rác giữa hóa đơn giấy, ứng dụng ngân hàng và ghi chú cá nhân. Nhóm xây dựng ứng dụng Quản lý Tài chính trên Android để tập hợp giao dịch, ngân sách và thông tin hóa đơn vào một nơi. Người dùng có thể ghi khoản thu, tạo khoản chi thủ công, chụp hoặc chọn ảnh hóa đơn để AI đề xuất dữ liệu, sau đó xem lại và sửa trước khi lưu.

Ứng dụng lưu dữ liệu trên thiết bị để tiếp tục sử dụng sau khi đã đăng nhập, đồng bộ với Supabase khi có kết nối, và cung cấp tổng quan bằng biểu đồ. Các chức năng liên quan đến mã VietQR và nhóm chi tiêu được thiết kế để hỗ trợ những tình huống chi tiêu thường gặp. Báo cáo trình bày yêu cầu, thiết kế, cách triển khai và kết quả kiểm thử; kết quả nhận dạng hóa đơn sẽ chỉ được đánh giá định lượng khi có tập ảnh và nhãn chuẩn.

# Chương 1. Tổng quan đề tài

## 1.1. Đặt vấn đề

Người dùng thường cần biết đã chi bao nhiêu trong tháng, khoản nào vượt ngân sách và hóa đơn nào tạo ra một giao dịch. Nếu ghi chép thủ công, dữ liệu dễ thiếu ngày, danh mục hoặc chi tiết mặt hàng. Hóa đơn lại có nhiều kiểu bố cục và chất lượng ảnh khác nhau, khiến việc trích xuất tự động có thể sai. Vì vậy ứng dụng dùng mô hình thị giác ngôn ngữ để tạo **bản nháp** dữ liệu hóa đơn và yêu cầu người dùng kiểm tra trước khi xác nhận. Dữ liệu đã lưu được giữ trong SQLite trên thiết bị; các tác vụ AI và đồng bộ cloud cần mạng.

Từ những vấn đề đó, đề tài hướng đến một công cụ ghi chép thu chi có thể dùng thường xuyên trên điện thoại. Ứng dụng kết hợp nhập thủ công, trích xuất hóa đơn bằng AI, phân loại giao dịch và tổng hợp theo tháng. Dữ liệu nhận từ AI không được xem là chính xác tuyệt đối; người dùng được kiểm tra và chỉnh sửa trước khi xác nhận.

### Mục tiêu

1. Xây dựng ứng dụng Android cho phép ghi, tìm kiếm và xem lại khoản thu chi.
2. Hỗ trợ nhập ảnh hóa đơn và đề xuất các trường dữ liệu để giảm thao tác nhập tay.
3. Cho phép người dùng kiểm tra, sửa và xác nhận dữ liệu hóa đơn trước khi lưu.
4. Cung cấp danh mục, ngân sách, biểu đồ và kế hoạch tài chính để theo dõi tình hình chi tiêu.
5. Lưu dữ liệu local và đồng bộ theo tài khoản khi dịch vụ cloud cùng kết nối mạng sẵn sàng.
6. Hỗ trợ thêm các luồng VietQR và quản lý chi tiêu nhóm trong phạm vi đã được kiểm thử.

### Đối tượng và phạm vi

Đối tượng hướng tới là cá nhân muốn ghi lại các khoản thu chi và theo dõi ngân sách; nhóm nhỏ có thể dùng chức năng chia khoản chi nếu cấu hình cloud đã được triển khai. Báo cáo tập trung vào ứng dụng Flutter chạy trên Android. Các module iOS/web trong repository không phải trọng tâm đánh giá.

Luồng ảnh hóa đơn gọi backend AI và cần Internet; ứng dụng không chạy mô hình OCR nghiên cứu `ml/receipt_ocr` trên điện thoại. Sau khi người dùng đăng nhập và phiên được lưu, một số thao tác dữ liệu local có thể tiếp tục khi offline. Đồng bộ, đăng nhập lần đầu và xử lý ảnh qua AI phụ thuộc dịch vụ mạng. VietQR chỉ giúp đọc thông tin và mở ngân hàng; app không tự xác minh tiền đã chuyển.

## 1.2. Yêu cầu ứng dụng

| Mã | Yêu cầu chức năng | Biểu hiện trong ứng dụng |
| --- | --- | --- |
| FR-01 | Tài khoản và phiên | Đăng nhập/đăng ký bằng Supabase Auth; cổng xác thực trước các tab chính. |
| FR-02 | Ghi thu chi | Nhập khoản thu bằng số tiền; thêm khoản chi thủ công hoặc từ ảnh hóa đơn. |
| FR-03 | Xử lý hóa đơn | Chụp/chọn ảnh, gửi qua Supabase Edge Function tới VLM, nhận dữ liệu có cấu trúc. |
| FR-04 | Kiểm tra trước lưu | Sửa các trường và mặt hàng trên màn hình review rồi mới xác nhận. |
| FR-05 | Tra cứu | Danh sách giao dịch có tìm kiếm/bộ lọc; xem chi tiết hóa đơn. |
| FR-06 | Phân tích | Tổng quan thu chi, biểu đồ theo ngày, cơ cấu theo danh mục và xu hướng nhiều tháng. |
| FR-07 | Ngân sách, kế hoạch | Ngân sách theo danh mục/tháng; khoản định kỳ và mục tiêu tiết kiệm có màn hình riêng. |
| FR-08 | VietQR | Đọc thông tin mã, mở ứng dụng ngân hàng, người dùng tự xác nhận và xem lịch sử. |
| FR-09 | Đồng bộ | Ghi thay đổi local vào outbox, đẩy/lấy dữ liệu cloud và hỗ trợ xử lý xung đột. |
| FR-10 | Nhóm | Tạo/tham gia nhóm, chia khoản chi, ghi nhận tất toán; quỹ chung có màn hình riêng trong mã hiện tại. |
| FR-11 | Công cụ bổ sung | Trợ lý chi tiêu, xuất/khôi phục dữ liệu, quản lý tài khoản và thông báo ngân sách. |

### Yêu cầu phi chức năng

| Nhóm | Yêu cầu trong thiết kế | Giới hạn cần trình bày |
| --- | --- | --- |
| Bảo mật | Phiên Supabase xác thực yêu cầu; dữ liệu cloud giới hạn theo người dùng bằng RLS; API key AI lưu ở backend. | Cần kiểm tra cấu hình thật của môi trường demo; không ghi secret hoặc dữ liệu cá nhân vào báo cáo. |
| Toàn vẹn dữ liệu | Tiền lưu dạng số nguyên; đầu vào được kiểm tra; giao dịch có trạng thái và revision; dữ liệu cloud tải vào local không tạo vòng lặp outbox. | AI có thể đọc sai; người dùng phải kiểm tra trước khi xác nhận. |
| Khả năng dùng khi offline | Sau khi phiên được thiết lập, các chức năng đọc/ghi local vẫn hoạt động và dữ liệu chờ được giữ trong outbox. | Đăng nhập lần đầu, OCR ảnh và đồng bộ cloud cần mạng. |
| Khả năng phục hồi | Lỗi đồng bộ được giữ để thử lại; xung đột hóa đơn được lưu để người dùng chọn bản cần giữ. | Tác vụ nền phụ thuộc chính sách tiết kiệm pin của Android. |
| Khả năng sử dụng | Giao diện tiếng Việt, tìm kiếm/lọc giao dịch, tổng quan theo tháng và bước review dữ liệu AI. | Đánh giá mức dễ sử dụng cần có kiểm thử người dùng; không suy ra chỉ từ việc ứng dụng chạy. |
| Hiệu năng | Truy vấn local, danh sách cuộn và phân trang; giới hạn kích thước ảnh đầu vào. | Chỉ ghi số đo thời gian hoặc tải khi nhóm đã đo trên thiết bị xác định. |

**Tiêu chí nghiệm thu:** mỗi yêu cầu chức năng cần có ít nhất một ca kiểm thử hoặc ảnh minh chứng. Những tính năng có mã nguồn nhưng chưa bật hoặc chưa kiểm tra trên bản demo phải được ghi là đang hoàn thiện, không ghi như kết quả đã đạt.

## 1.3. Công nghệ sử dụng

| Công nghệ | Vai trò trong dự án |
| --- | --- |
| Flutter, Dart, Material 3 | Xây dựng giao diện và logic ứng dụng Android. |
| Riverpod, GoRouter | Quản lý trạng thái/phụ thuộc và điều hướng kèm cổng đăng nhập. |
| Drift, SQLite | Lưu dữ liệu local, truy vấn giao dịch và hàng đợi đồng bộ. |
| Supabase Auth, PostgreSQL, RLS, Storage | Phiên người dùng, dữ liệu cloud và tệp riêng tư. |
| Supabase Edge Functions (TypeScript/Deno) | Cổng gọi AI và xử lý các yêu cầu phía server. |
| Gemini/Groq VLM | Trích xuất dữ liệu ảnh hóa đơn theo cấu hình backend; **[Cần xác minh provider/model của bản demo]**. |
| fl_chart, mobile_scanner | Biểu đồ và quét mã QR. |

Backend của dự án là Supabase Edge Functions, **không phải Spring Boot**. Không dùng Kotlin làm ngôn ngữ triển khai phần lớn ứng dụng. Pipeline nghiên cứu `ml/receipt_ocr` là thử nghiệm độc lập; app hiện gửi ảnh tới VLM qua backend, không chạy mô hình OCR riêng này trên thiết bị.

Flutter và Dart tạo giao diện Android dùng chung với các nền tảng Flutter khác. Material 3 cung cấp thành phần giao diện và chủ đề. Riverpod cấp dữ liệu/trạng thái cho màn hình; GoRouter tổ chức tab, route chi tiết và chuyển người dùng chưa xác thực tới trang tài khoản.

Drift ánh xạ các bảng SQLite thành kiểu dữ liệu Dart và quản lý thao tác cơ sở dữ liệu. Supabase Auth quản lý phiên; PostgreSQL lưu dữ liệu cloud; RLS kiểm soát hàng dữ liệu mà tài khoản được phép xem. Edge Function làm lớp trung gian gọi mô hình VLM để khóa API không được nhúng vào APK. Gemini hoặc Groq được chọn bởi cấu hình của backend, vì vậy nhóm cần ghi đúng provider/model được sử dụng khi chạy thử.

# Chương 2. Phân tích và thiết kế hệ thống

## 2.1. Use case

**Tác nhân chính:** người dùng. Người dùng đăng nhập để vào các tab dữ liệu. **Hệ thống bên ngoài:** Supabase Auth xác thực phiên; dịch vụ VLM phân tích ảnh qua Edge Function; ứng dụng ngân hàng được mở từ luồng VietQR. Ứng dụng không có vai trò quản trị viên với màn hình riêng như báo cáo mẫu về ứng dụng đọc sách.

Biểu đồ use case tổng quát và biểu đồ phân rã luồng hóa đơn có trong [REPORT_DIAGRAMS.md](REPORT_DIAGRAMS.md), mục 2.1. Các nhóm use case gồm tài khoản, thu chi, hóa đơn, tổng quan, ngân sách/kế hoạch, VietQR, đồng bộ và nhóm. Sao lưu, trợ lý và các chức năng mở rộng chỉ nên giữ trong phạm vi nghiệm thu nếu nhóm có thể demo.

**Use case đọc hóa đơn từ ảnh:** người dùng chọn nguồn ảnh → app kiểm tra đầu vào → gửi yêu cầu có phiên xác thực tới Edge Function → backend xử lý yêu cầu trích xuất bằng VLM → app nhận bản nháp → người dùng sửa → xác nhận lưu local → thay đổi được đồng bộ khi có mạng. Nếu dịch vụ lỗi hoặc hết hạn mức, app báo lỗi và người dùng có thể nhập thủ công. Không coi dữ liệu VLM là giao dịch đã xác nhận trước bước review.

**Use case QR:** app phân tích dữ liệu trong VietQR và hỗ trợ mở app ngân hàng; khi quay lại, người dùng tự xác nhận trạng thái. Ứng dụng không nhận xác nhận thanh toán tự động từ ngân hàng.

**Use case nhóm:** thành viên tạo hoặc tham gia nhóm bằng mã mời, thêm khoản chi và phân bổ phần trả, xem số dư và đánh dấu tất toán. Phần quỹ chung đang có mã màn hình và migration mới; **[Cần xác nhận migration đã áp dụng và kiểm thử trên bản demo]** trước khi đưa vào kết quả hoàn thành.

### Đặc tả use case nhập ảnh hóa đơn

- **Tiền điều kiện:** người dùng đã đăng nhập; kết nối và backend AI sẵn sàng; ảnh thỏa giới hạn đầu vào.
- **Luồng chính:** người dùng chọn/chụp ảnh; ứng dụng gửi ảnh tới backend; nhận kết quả cấu trúc; phân loại, kiểm tra trùng; hiển thị màn hình review; người dùng sửa nếu cần và xác nhận; repository lưu local.
- **Luồng thay thế:** nếu ảnh không hợp lệ, backend lỗi hoặc kết quả không đạt kiểm tra, ứng dụng hiển thị lỗi và không lưu một hóa đơn đã xác nhận. Người dùng có thể thử lại hoặc nhập thủ công.
- **Hậu điều kiện:** hóa đơn được xác nhận lưu trong SQLite; thay đổi chờ đồng bộ qua outbox khi có mạng.

## 2.2. Biểu đồ tuần tự

1. **Đăng nhập:** Người dùng → Flutter → Supabase Auth → phiên lưu trên máy → GoRouter mở tab chính.
2. **Đọc hóa đơn:** Người dùng → Flutter → Edge Function `ai-api` → VLM → kết quả có cấu trúc → màn hình review → Drift/SQLite → outbox. Luồng nhập ảnh đang nối với giao diện gọi action `extract` trực tiếp; mã job bất đồng bộ `extract_submit/status/cancel/retry` là đường khác.
3. **Đồng bộ:** Thao tác local → Drift/outbox → bộ đồng bộ đẩy thay đổi → PostgreSQL/RLS → tải delta theo cursor → cập nhật local. Nếu phát sinh xung đột cùng revision, app giữ thông tin để người dùng chọn bản cần giữ.
4. **QR:** Camera → parser VietQR → màn hình xác nhận → app ngân hàng → người dùng quay lại và chọn kết quả → lịch sử QR.

Sơ đồ và đoạn diễn giải đặt sẵn ở các mục 2.2.1–2.2.4 của [REPORT_DIAGRAMS.md](REPORT_DIAGRAMS.md).

## 2.3. Thiết kế cơ sở dữ liệu

SQLite local phục vụ hiển thị và ghi dữ liệu trên thiết bị. Các bảng lõi gồm `categories`, `invoices`, `invoice_lines`, `incomes`, `plans` và `budgets`. Một hóa đơn có thể có nhiều dòng hàng, bằng chứng trích xuất và lần xử lý. Hóa đơn và dòng hàng có thể tham chiếu danh mục. Ngân sách gắn với tháng và danh mục; một cặp tháng/danh mục không được lặp. Khoản thu được lưu riêng trong `incomes`; kế hoạch được lưu trong `plans`.

Các bảng `sync_outbox_events`, `sync_cursors`, `invoice_conflicts` và `import_jobs` phục vụ vận hành. Outbox giữ những thay đổi cần đẩy; cursor ghi mốc tải dữ liệu cloud; invoice conflict giữ snapshot cloud cần người dùng xử lý; import job theo dõi tác vụ nhập. Đây không phải tất cả bảng giao dịch mà ERD chính cần thể hiện.

PostgreSQL cloud lưu bản đồng bộ theo tài khoản. Các bảng dữ liệu cá nhân dùng `user_id` và RLS để giới hạn truy cập; dòng hàng và bằng chứng gắn với hóa đơn bằng khóa gồm user và invoice. Migration mới bổ sung `income_entries` và `planning_entries`. Schema nhóm dùng các bảng nhóm/thành viên/khoản chi/phần chia, cùng `group_fund_entries` cho quỹ. ERD và bảng mô tả các bảng chính có trong [REPORT_DIAGRAMS.md](REPORT_DIAGRAMS.md), mục 2.3. Trước khi báo cáo trạng thái triển khai cloud, cần xác minh migrations liên quan đã chạy trên project demo.

# Chương 3. Triển khai ứng dụng

## 3.1. Kiến trúc và môi trường

Ứng dụng chia mã theo tính năng, mỗi tính năng có phần giao diện, nghiệp vụ và truy cập dữ liệu tùy nhu cầu. Riverpod cung cấp trạng thái cho giao diện; GoRouter điều hướng và kiểm tra phiên. Drift quản lý SQLite trên máy. Supabase cung cấp xác thực, PostgreSQL, Storage và Edge Functions. Ảnh hóa đơn được gửi tới backend để gọi VLM; khóa API không nằm trong ứng dụng. Thay đổi dữ liệu được ghi local trước, sau đó đồng bộ qua outbox khi kết nối và tài khoản cho phép.

### 3.1.1. Kiến trúc ứng dụng Android

Phần Flutter đảm nhiệm giao diện, điều hướng và các thao tác nghiệp vụ. Mã được chia theo feature như xác thực, hóa đơn, ngân sách, nhập liệu, nhóm, thanh toán và đồng bộ. Lớp presentation hiển thị trạng thái; lớp domain mô hình hóa dữ liệu/quy tắc; lớp data làm việc với SQLite, Supabase hoặc dịch vụ ngoài. Riverpod nối dữ liệu vào giao diện. Trên Android, `MainActivity.kt` là điểm host khởi chạy Flutter engine, không phải nơi triển khai các màn hình chính.

Repository đọc/ghi SQLite để màn hình có thể dùng dữ liệu local. Khi ghi hóa đơn, thao tác lưu và tạo sự kiện outbox nằm trong giao dịch cơ sở dữ liệu. `SyncCoordinator` đẩy outbox lên cloud rồi tải các thay đổi theo cursor. Nếu phát hiện hai revision xung đột, app lưu snapshot và đưa người dùng tới màn hình giải quyết. Sơ đồ kiến trúc và các luồng chính nằm trong [REPORT_DIAGRAMS.md](REPORT_DIAGRAMS.md), mục 3.1 và 2.2.

### 3.1.1.1. Kiến trúc backend

Backend dựa trên Supabase. Auth cấp phiên; PostgreSQL lưu dữ liệu; RLS giới hạn dữ liệu theo người dùng/thành viên nhóm; Edge Function `ai-api` kiểm tra yêu cầu và gọi provider VLM theo cấu hình. Ứng dụng gửi access token cùng yêu cầu, còn khóa nhà cung cấp AI được giữ trong Supabase Secrets. Vì cấu hình backend có thể khác giữa môi trường, báo cáo cần ghi provider/model thực tế và ngày kiểm tra, không suy luận từ giá trị mặc định trong mã nguồn.

### 3.1.2. Môi trường phát triển

**Môi trường mã nguồn:** Flutter 3.47.1 theo `.fvmrc`; README yêu cầu Dart 3.12+, Android SDK và JDK 17. **[Cần bổ sung từ lần chạy bản nộp]** thiết bị/máy ảo, phiên bản Android, flavor, ngày chạy, phiên bản backend và cấu hình provider/model. Không chép URL riêng tư, khóa API hoặc tài khoản demo vào báo cáo.

## 3.2. Các giao diện chính của ứng dụng

| Hình đề xuất | Màn hình | Nội dung cần mô tả |
| --- | --- | --- |
| 3.2 | Đăng nhập/tài khoản | Cổng đăng nhập, trạng thái phiên và phương thức xác thực đã bật trong demo. |
| 3.3 | Tổng quan | Tháng đang chọn, tổng thu chi, biểu đồ theo ngày, danh mục và xu hướng. |
| 3.4 | Giao dịch | Danh sách thu/chi, tìm kiếm, lọc theo tháng/danh mục/trạng thái và mở chi tiết. |
| 3.5 | Thêm khoản thu/chi | Nhập thủ công và chọn nguồn ảnh/QR nếu đưa vào demo. |
| 3.6 | Review hóa đơn | Trường AI đề xuất, dòng hàng, cảnh báo kiểm tra và thao tác sửa/xác nhận. |
| 3.7 | Ngân sách/kế hoạch | Hạn mức theo danh mục, số đã chi; khoản định kỳ/mục tiêu nếu đã kiểm tra. |
| 3.8 | Nhóm hoặc QR | Một luồng hoàn chỉnh từ thao tác đầu tới kết quả; chỉ giữ tính năng đã chạy. |
| 3.9 | Cài đặt/đồng bộ | Trạng thái đồng bộ, xử lý xung đột hoặc sao lưu. |

Mỗi hình cần có câu dẫn trong nội dung, số thứ tự và chú thích dưới hình. Chụp từ bản build sẽ nộp, dùng dữ liệu giả hoặc che email, số tài khoản và nội dung hóa đơn thật. Không dùng mockup để minh họa một kết quả triển khai nếu có thể chụp app thật.

## 3.3. Kiểm thử và đánh giá

Kiểm thử chức năng cần ghi rõ phiên bản app, thiết bị, Android, cấu hình backend, điều kiện mạng, bước thực hiện, dữ liệu đầu vào, kết quả mong đợi và kết quả quan sát. Bảng dưới là bộ ca tối thiểu; cột kết quả thực tế để trống cho lần kiểm tra bản nộp. Các ca cần được lặp lại trên môi trường mà nhóm sẽ trình bày.

| Ca kiểm thử | Bước chính | Kết quả mong đợi | Kết quả thực tế |
| --- | --- | --- | --- |
| Đăng nhập/khôi phục phiên | Đăng nhập, đóng và mở lại app | Vào đúng tài khoản, dữ liệu local đúng người dùng | **[Cần bổ sung]** |
| Thêm khoản chi thủ công | Nhập số tiền/ngày/danh mục, lưu | Giao dịch xuất hiện trong danh sách/tổng quan | **[Cần bổ sung]** |
| OCR và review | Chọn ảnh, chờ xử lý, sửa một trường, xác nhận | Lưu giá trị sau khi sửa, không tự xác nhận trước review | **[Cần bổ sung]** |
| Offline và đồng bộ lại | Ngắt mạng sau đăng nhập, nhập thủ công, bật mạng | Dữ liệu local còn nguyên và được đồng bộ lại | **[Cần bổ sung]** |
| QR | Quét VietQR, quay lại app, xác nhận | Chỉ ghi lịch sử theo lựa chọn của người dùng | **[Cần bổ sung]** |
| Nhóm/quỹ chung | Tạo nhóm, thêm khoản chi, chia và tất toán | Số dư/phần trả đúng, thành viên chỉ thấy dữ liệu được phép | **[Cần bổ sung]** |

Với OCR, lập tập ảnh có nhãn chuẩn và ghi rõ cỡ mẫu, chất lượng ảnh, nhà cung cấp/model, ngày chạy, thời gian xử lý và tỷ lệ lỗi. Chấm riêng ngày, tổng tiền, tên cửa hàng và dòng hàng; chỉ tính tỷ lệ cho trường có nhãn. Có thể tính exact match cho ngày/tổng tiền sau khi chuẩn hóa định dạng; với tên cửa hàng và danh sách mặt hàng cần mô tả quy tắc chuẩn hóa hoặc mức khớp được chấp nhận. Báo cáo trung vị thời gian xử lý và số trường người dùng phải sửa nếu thu thập được.

`data0.7/`, `train_images/` và `mcocr_train_df.csv` là nguồn nghiên cứu tiềm năng, chưa mặc nhiên là tập test của luồng VLM trong app. Cần kiểm tra quyền sử dụng, đối chiếu ảnh với nhãn, loại thông tin cá nhân và tách dữ liệu đã dùng khi phát triển prompt khỏi tập đánh giá. Không đưa phần trăm độ chính xác nếu phép đo chưa có thể lặp lại.

## Kết quả đạt được — đoạn nháp để đối chiếu test

Mã nguồn hiện có các luồng ghi thu chi, lưu local, tra cứu giao dịch, tổng quan theo tháng, ngân sách, kế hoạch, nhận dạng ảnh hóa đơn và màn hình review. Repository cũng có phần tài khoản, đồng bộ, VietQR, nhóm, sao lưu và trợ lý. Khi hoàn tất kiểm thử, nhóm nên đánh dấu từng yêu cầu chức năng đạt/chưa đạt và chỉ trình bày các chức năng đã chạy thành công trên bản demo. **[Cần điền số ca kiểm thử đạt, thiết bị, ngày và phiên bản build]**.

## Hạn chế

Luồng AI phụ thuộc Internet, hạn mức và độ sẵn sàng của provider. Ảnh mờ, nghiêng, thiếu sáng hoặc hóa đơn có bố cục khác biệt có thể làm sai trường hoặc bỏ sót dòng hàng; vì vậy người dùng cần rà soát kết quả. QR chỉ cung cấp dữ liệu mã và mở app ngân hàng, không nhận xác nhận chuyển tiền tự động. Tác vụ nền đồng bộ phụ thuộc lịch chạy của hệ điều hành. Chức năng nhóm/quỹ cần migration cloud và kiểm thử trên tài khoản thành viên trước khi công bố đã triển khai. **[Bổ sung hạn chế thực tế phát hiện trong lần test]**.

## Hướng phát triển

Có thể mở rộng tập đánh giá OCR và phân tích lỗi theo trường; cải thiện hướng dẫn chụp ảnh và phát hiện đầu vào khó đọc; bổ sung kiểm tra nhất quán giữa tổng hóa đơn và dòng hàng; tiếp tục kiểm thử xung đột trên nhiều thiết bị; cải thiện hướng dẫn trạng thái đồng bộ. Với QR, chỉ phát triển đối soát ngân hàng khi có API hoặc cơ chế ủy quyền phù hợp. Các hướng trên là đề xuất, không phải kết quả đã hoàn thành.

## Tài liệu tham khảo đề xuất

Chỉ giữ tài liệu được trích dẫn thực sự và ghi ngày truy cập theo quy định môn học. Thay tài liệu Kotlin/Spring Boot của biểu mẫu nếu nhóm không dùng các công nghệ đó.

1. Flutter, *Flutter documentation*, https://docs.flutter.dev/
2. Dart, *Dart documentation*, https://dart.dev/guides
3. Riverpod, *Riverpod documentation*, https://riverpod.dev/docs/introduction/getting_started
4. Drift, *Drift documentation*, https://drift.simonbinder.eu/
5. Supabase, *Flutter quickstart*, https://supabase.com/docs/guides/getting-started/quickstarts/flutter
6. Supabase, *Edge Functions*, https://supabase.com/docs/guides/functions
7. PostgreSQL Global Development Group, *PostgreSQL documentation*, https://www.postgresql.org/docs/
8. Google AI for Developers, *Gemini API documentation*, https://ai.google.dev/gemini-api/docs — giữ nếu môi trường demo dùng Gemini.
9. Groq, *Vision documentation*, https://console.groq.com/docs/vision — giữ nếu môi trường demo dùng Groq.
10. Android Developers, *Android documentation*, https://developer.android.com/docs — dùng cho phần host/tích hợp Android nếu có viện dẫn.

## Việc cần điền trước khi chuyển sang DOCX

- [ ] Chốt tên đề tài và thông tin bìa.
- [ ] Chụp ảnh màn hình từ bản demo; thêm số hình và chú thích.
- [ ] Kết xuất sơ đồ trong `REPORT_DIAGRAMS.md` thành ảnh và chèn theo số thứ tự; rà lại ERD với schema môi trường demo.
- [ ] Xác nhận provider/model VLM và migrations trên môi trường demo.
- [ ] Chạy và ghi bảng test case, thiết bị, ngày chạy, số ca đạt/không đạt.
- [ ] Đánh giá OCR bằng tập có nhãn; không dùng số liệu ước lượng.
- [ ] Thay tài liệu Kotlin/Spring Boot trong mẫu bằng tài liệu công nghệ thực dùng; cập nhật mục lục tự động sau khi dàn trang.

## Nguồn trong repository để đối chiếu

- Khung báo cáo: `BÁO CÁO LẬP TRÌNH ANDROID NÂNG CAO.docx`.
- Tư liệu cũ: `docs/REPORT_CONTENT_PLAN.md`, `docs/REPORT_PROJECT_DESCRIPTION.md`.
- Chức năng và hướng dẫn chạy: `README.md`, `pubspec.yaml`, `.fvmrc`.
- Điều hướng/giao diện: `lib/app/router/app_router.dart`, `lib/app/shell/app_shell.dart`, `lib/features/`.
- Dữ liệu: `lib/core/database/app_database.dart`, `supabase/migrations/`.
- AI và đồng bộ: `supabase/functions/ai-api/index.ts`, `lib/features/ingestion/`, `lib/features/sync/`.
- Kiểm thử tự động: `test/`; kết quả chạy phải được ghi riêng cho bản nộp.
- Mã sơ đồ và thuyết minh: `docs/REPORT_DIAGRAMS.md`.

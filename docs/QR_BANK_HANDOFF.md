# Chuyển thông tin QR sang app ngân hàng

Đối chiếu ngày 19/10/2026 với tài liệu của nhà cung cấp:

- [VietQR deeplink](https://www.vietqr.io/deeplink): `app`, `ba` (tài khoản@ngân hàng nhận), `am`, `tn`, `url` là các tham số bắt buộc; `bn` không bắt buộc.
- [Danh sách Android](https://api.vietqr.io/v2/android-app-deeplinks) và [iOS](https://api.vietqr.io/v2/ios-app-deeplinks) có trường `autofill`. Chỉ app có `autofill=1` được nhà cung cấp công bố hỗ trợ điền sẵn. Android tại thời điểm kiểm tra gồm ICB, BIDV, OCB, ACB và MB. Danh sách lấy theo nền tảng, không cố định trong mã.
- [Điều kiện dịch vụ miễn phí](https://dl.vietqr.io/term): phải mở trang trung gian cho người dùng tương tác. Khi bị giới hạn tần suất, dịch vụ có thể chỉ mở app mà không điền thông tin. Không trích xuất link đã ký hoặc bỏ qua trang trung gian.
- [Casso Deeplink API](https://cas.so/product/deeplink/): muốn chuyển thẳng app sang app cần tích hợp dịch vụ đối tác, có thông tin xác thực ở backend. Chưa triển khai dịch vụ trả phí trong dự án.

Luồng hiện tại giữ dữ liệu đã quét, ưu tiên app hỗ trợ tự điền, truyền đủ tham số và dùng callback `hoadoninsight://payment-return/qr-payment` trên mobile. Web quay về trang QR cùng origin. App không mở link thiếu ngân hàng nhận hoặc số tiền hợp lệ. Với app không hỗ trợ tự điền, người dùng được báo trước khi tiếp tục.

Callback chỉ đưa người dùng về bản nháp và hỏi kết quả; không được xem callback hoặc việc app mở thành công là bằng chứng đã chuyển tiền. Người dùng vẫn xác nhận giao dịch trong ngân hàng và xác nhận khoản chi trong ứng dụng.

Cần kiểm tra trên Android/iOS thật với app ngân hàng đã cài: QR tĩnh có bổ sung số tiền, QR có sẵn số tiền/nội dung, đăng nhập ngân hàng trước/sau khi mở link, hủy giao dịch, quay về app, app không hỗ trợ tự điền và dịch vụ bị giới hạn. Unit test chỉ xác minh khả năng đọc danh sách và nội dung link; không chứng minh app ngân hàng đã điền sẵn.

## Sửa nhận diện Android (1.0.2)

- Chỉ hiển thị app đã cài và đang bật; kiểm tra lại mỗi lần chọn, không dùng cache trạng thái cài đặt. Danh mục nhận diện hiện gồm MB, VietinBank, BIDV, ACB, OCB OMNI mới, Vietcombank và Techcombank. Các package lấy từ trang Google Play chính thức. Chưa có nhận diện cài đặt trên iOS/web.
- Khai báo từng package trong Android queries, không yêu cầu QUERY_ALL_PACKAGES.
- Mở dịch vụ miễn phí bằng Custom Tabs nếu có; nếu không, mở bằng một trình duyệt phổ biến đã cài và ghim đích để tránh hộp chọn ứng dụng của Android. Trang VietQR vẫn hiển thị cho người dùng. Không trích xuất, giả lập hay bỏ qua bước xác minh của dịch vụ.
- Việc mở trang thành công chỉ có nghĩa là trang chuyển tiếp đã mở. Chưa thể xác nhận ngân hàng đã nhận dữ liệu hoặc đã tạo giao dịch. Muốn bỏ hoàn toàn bước web phải tích hợp API đối tác ở backend với thông tin xác thực dịch vụ; dự án chưa có thông tin xác thực này.

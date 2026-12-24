# Thiết kế: hai app demo "Trước tối ưu" và "Sau tối ưu"

> Cập nhật 23/12/2026: bỏ màn demo và thanh tên trong app. Hai app giữ nguyên giao diện Finmi, số đo gửi sang trang theo dõi trên laptop (`tool/demo/monitor`). Các đoạn dưới đây nói về màn demo là thiết kế cũ.

Ngày 22/12/2026. Đã duyệt hướng làm: hai app riêng.

## Mục đích
Cho người xem thấy tối ưu có hiệu quả thật trên điện thoại: cùng một đầu vào, hai app, thông số hiện to ngay dưới kết quả. Thay cho bảng AI Lab nhỏ ở góc màn hình khi demo.

## Các cách đã xét
| Cách | Được | Mất |
|---|---|---|
| **Hai app riêng (đã chọn)** | Hai bản tách biệt rõ, RAM không lẫn, so được dung lượng app | Phải chuyển app |
| Một app, nút đổi phiên bản | Ít thao tác | RAM bản cũ còn sót, app chứa cả hai bộ mô hình |
| Một app chạy lần lượt trong hai tiến trình | Hiện kết quả cạnh nhau | Phải viết thêm phần tách tiến trình |

## Hai bản
| | Trước tối ưu | Sau tối ưu |
|---|---|---|
| Flavor Android | `demoBefore` | `demoAfter` |
| `DEMO_VARIANT` | `before` | `after` |
| `AI_FLAG_PROFILE` | `b0` | `b1` |
| Giọng nói | Zipformer FP32 | Zipformer INT8 với engine V5C (thêm ngày 23/12) |
| Nhận dạng chữ | VieSVTR FP32, đọc từng dòng | VieSVTR INT8, đọc 4 dòng cùng lúc |

Phát hiện chữ, KIE và VAD giống nhau ở hai bản. Cấu hình áp dụng cho cả app, không riêng màn demo. Ba flavor cũ giữ nguyên.

## Giao diện
- Thanh trên cùng: tên phiên bản và nút qua lại giữa màn demo và app. Thanh chiếm chỗ riêng, không che nội dung app.
- Màn demo có bốn mục: Giọng nói, Hóa đơn, Chatbot, Bảng số.
- Giọng nói và Hóa đơn: chọn tệp, bấm một nút, hiện kích thước mô hình, RAM đỉnh, thời gian và kết quả. Kết quả lần chạy gần nhất được lưu, mở lại app vẫn còn.
- Chatbot: câu hỏi mẫu, mở màn chat thật; dưới mỗi câu trả lời có thời gian, số lượt gọi LLM, token.
- Bảng số: số đã đo trên tập lớn, ghi rõ thiết bị và số mẫu.
- Công cụ đo cũ nằm sau nút "Công cụ đo".

## Quy tắc đo
- Lần nạp mô hình không tính vào thời gian.
- RAM đỉnh là RSS của cả app, đặt lại bộ đếm trước mỗi lần đo. Máy không cho đặt lại thì báo rõ.
- Đã chạy phần khác trong cùng lần mở app thì cảnh báo RAM có thể lẫn.
- Cấu hình Dart và Android lệch nhau thì báo lỗi, không cho đo.
- Không hiện số nào chưa đo như thể đã đo.

## Ngoài phạm vi
Đặt V5C làm mặc định cho app thường, hai cột cạnh nhau trên điện thoại, đăng lên cửa hàng.

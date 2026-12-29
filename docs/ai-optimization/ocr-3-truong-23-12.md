# OCR ba trường ngày 23/12/2026

Chạy lại parser Dart trên văn bản OCR INT8 đã lưu từ APK. Chỉ tính ảnh đủ nhãn tổng tiền, ngày và cửa hàng. Ngày và tiền phải khớp chính xác. Tên linh hoạt dùng độ tương đồng từ 0,75 hoặc chuỗi con dài ít nhất 4 ký tự. Tên nghiêm ngặt dùng ngưỡng 0,90.

| Tập | Ảnh có dữ liệu | Đủ nhãn | Đúng cả ba với tên linh hoạt |
|---|---:|---:|---:|
| Dev nhãn gốc | 932 | 717 | 649 (90,52%) |
| Dev hiệu chỉnh tiền và ngày | 932 | 717 | 668 (93,17%) |
| MC-OCR locked | 213 | 157 | 139 (88,54%) |
| UIT POS locked | 120 | 119 | 98 (82,35%) |
| Test gộp nhãn gốc | 333 | 276 | 237 (85,87%) |

Dev hiệu chỉnh tăng từ 656 lên 668 nhưng với tên nghiêm ngặt giảm từ 597 xuống 586. Tên rút gọn có thể mất mã chi nhánh. Test nghiêm ngặt đạt 202/276. Tập test không trùng ID với dev. 121 ảnh UIT POS khác thuộc dev. 82 ảnh UIT test cũng có trong dữ liệu thử nghiệm fine-tune cũ nên không dùng tập này để tuyên bố kết quả độc lập cho bản fine-tune đó.

Trong [39 ảnh sai](data/OCR_LOCKED_39.csv), 13 chỉ sai tiền, 11 chỉ sai ngày, 8 chỉ sai tên, 7 sai hai trường. Cột kiểm tra ngày chỉ tìm dd/mm/yyyy đủ chữ số trên một dòng, có chấp nhận dấu phân cách khác. Cột tiền tìm dãy chữ số có thể ngăn bằng dấu chấm, phẩy hoặc khoảng trắng. Hai cột chỉ giúp sàng lọc, chưa xác minh nhãn hay vị trí trên ảnh.

Cần 257/276 để vượt 93%. Ưu tiên thử trên dev cách nhận diện riêng vùng ngày và đối chiếu các số tiền có sẵn. Nếu dùng các ca test để chỉnh thuật toán, cần bộ ảnh mới để đo độc lập.

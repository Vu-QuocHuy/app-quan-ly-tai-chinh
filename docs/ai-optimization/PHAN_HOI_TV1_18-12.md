# Phản hồi phần việc TV1

Ngày 18/12/2026. Căn cứ `PHAN_CONG_NHOM4_17-12.md` và mục tiêu của đề tài: cải thiện hệ thống hiện có, đánh giá trước và sau trên cùng dữ liệu, cùng thiết bị.

## Đã làm

| Mục | Kết quả |
|---|---|
| B1 — xác nhận tệp KIE | Đã mở `finmi_ailab_supabase_profile.apk` và tính MD5 của `assets/ocr/layout_kie_int8.onnx`: `0fcc131669577049bbfdafb7343aa04e`. Mã này trùng bản v2 tối ưu và asset nguồn; khác bản v1 (`0a84c0dde2b2fdf38c62ea4c784f8f7f`) và bản v2 ban đầu (`32555d285e9ab324a67de46e3ab48ebc`). **Kết luận: APK đóng gói đúng tệp KIE.** |
| B3 — kiểm tra số và nguồn đã có | Đối chiếu artifact hiện có: Zipformer INT8 bản tác giả trên Finmi-FinVoice 120 câu có p50 270,9 ms và số tiền đúng 76/105. Đã xác minh model card VieSVTR để trích dẫn nguồn mô hình, phân biệt với bài báo kiến trúc SVTR. Không dùng số của pipeline khác để lấp ô trống. |
| B4 — rà OCR song song | Đã kiểm tra pool 4 worker, thứ tự kết quả và cấu hình 1 worker để đối chứng. Bộ đo 30 ảnh đã ghi nhận kết quả giống 30/30, p50 từ 5,24 s xuống 3,69 s. Đã sửa đường giải phóng bitmap khi hủy nhận dạng trong `LocalReceiptOcrEngine.kt`; `./gradlew :app:compileDevDebugKotlin` thành công. |

Chi tiết mã băm, nguồn số liệu và thay đổi mã: [KET_QUA_TV1_18-12.md](KET_QUA_TV1_18-12.md).

## Không làm và lý do

| Mục | Lý do |
|---|---|
| B2 — thay tệp KIE | B1 xác nhận APK đã chứa đúng bản v2 tối ưu; thay tệp sẽ không giải quyết lỗi nào. |
| B3 — đo p50 Whisper-tiny, PhoWhisper-tiny và CER PP-OCRv6 tinh chỉnh | Đây là các mô hình không dùng trong cấu hình ứng dụng đang được tối ưu. Phép đo thêm không chứng minh mức cải thiện trước/sau của chính cấu hình đang chạy. Artifact hiện có cũng không ghi đủ ba số này; không điền số suy đoán. Nên bỏ các dòng/ô so sánh tương ứng khỏi báo cáo, giữ phần lý do chọn mô hình ngắn gọn và các số trước/sau đã đo. |
| E1 — soát chương 3 và mục 4.3 của bản cuối | Chưa có bản báo cáo đã bỏ các ô B3 để soát lần cuối. Cần rà lại các bảng, đoạn kết luận và tài liệu tham khảo sau khi cập nhật phạm vi báo cáo. |

## Trạng thái bàn giao

Bản sửa B4 và tệp kết quả hiện nằm trong workspace, chưa mở PR. Chưa thử thao tác hủy OCR trên thiết bị thật. Cần cập nhật báo cáo Word để loại các ô B3 không còn thuộc phạm vi, rồi TV1 soát lại chương 3 và mục 4.3.

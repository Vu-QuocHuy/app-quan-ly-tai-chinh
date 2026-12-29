# Tổng hợp các phần sửa đổi báo cáo V11 (Nhóm 12)

- **Ngày cập nhật:** 27/12/2026
- **Các tệp đã cập nhật:**
  - `report/BAO_CAO_V11.md`
  - `report/BaoCao_ToiUuAI_Finmi_Nhom12_v11.docx`
  - `report/BaoCao_ToiUuAI_Finmi_Nhom12_v11.pdf` (**29 trang A4**, 0 lỗi mục lục `PAGEREF`)

---

## 1. Đồng bộ định dạng sang mẫu chuẩn của nhóm (`Nhom12_Bao_cao_Toi_uu_suy_luan_AI.docx`)

- **Trang bìa:** Chuyển sang bìa chuẩn của Học viện Kỹ thuật Mật mã (khung viền đôi, logo học viện, tên môn học, tên đề tài, danh sách 4 thành viên Nhóm 12, giảng viên hướng dẫn ThS. Lê Bá Cường, `Hà Nội, 2026`).
- **Phần đầu báo cáo (đánh số trang La Mã `i` – `iv`):**
  - Trang `i`: `MỤC LỤC` (cấp 1 `12pt` in đậm, cấp 2 `12pt` thường, cấp 3 `11pt` in nghiêng; đồng bộ số trang tự động `misses = 0`).
  - Trang `ii`: `DANH MỤC HÌNH ẢNH` (tách trang riêng, cỡ chữ `12pt`, 7 hình).
  - Trang `iii`: `DANH MỤC BẢNG` (tách trang riêng, cỡ chữ `12pt`, 10 bảng).
  - Trang `iv`: Bổ sung `DANH MỤC TỪ VIẾT TẮT` (21 thuật ngữ viết tắt chuẩn, đã đưa vào `MỤC LỤC`).
- **Cỡ chữ, giãn dòng và căn chỉnh nội dung (đánh số trang `1` – `24` từ `LỜI NÓI ĐẦU`):**
  - Văn bản nội dung: `Times New Roman`, cỡ chữ **12pt**, giãn dòng **1,15×** (`line = 276`), căn đều hai bên (`justify`), thụt đầu dòng thống nhất `720 twips`.
  - Tiêu đề `Heading 1 / 2 / 3`: kế thừa chuẩn đánh số tự động `abstractNum 9`, thẳng lề trái giữa tất cả các chương (không còn lỗi thò thụt).
  - Bảng biểu (10 bảng): khung chuẩn viền `#1E3A5F`, nền tiêu đề `#E4ECF5`, tự lặp dòng tiêu đề nếu sang trang, không tách đôi dòng.
  - Khối thuật toán (3 khối `KT2`, `KT3`, `KT4`): đóng khung nền `#F8FAFC` có thanh tiêu đề `#E4ECF5`, căn trái thẳng hàng, không bị thụt dòng đầu.
- **Phần Phụ lục:** Đã bỏ hoàn toàn theo yêu cầu.

---

## 2. Đặt lại tên 5 kỹ thuật theo hướng tổng quát, mạch lạc

Tên 5 kỹ thuật được chuẩn hóa và đồng bộ trên toàn bộ báo cáo (Bảng 3.1, các mục `3.3`–`3.7`, Bảng 3.8, Chương 4 và `MỤC LỤC`):

| Mã | Tên cũ trong bản thảo trước | Tên mới đã chuẩn hóa |
|---|---|---|
| **KT1** | Lượng tử hóa sau huấn luyện và kiểm soát vùng nhớ suy luận | **Lượng tử hóa mô hình và tối ưu quản lý bộ nhớ suy luận** |
| **KT2** | Song song hóa suy luận ở mức đơn vị công việc | **Song song hóa suy luận mức tác vụ trên CPU đa nhân** |
| **KT3** | Trích xuất thông tin lai kết hợp phân tầng độ tin cậy | **Trích xuất thông tin lai theo bố cục 2D và phân tầng độ tin cậy** |
| **KT4** | Định tuyến truy vấn phân tầng ưu tiên xử lý cục bộ | **Định tuyến truy vấn phân tầng ưu tiên xử lý cục bộ** *(giữ nguyên)* |
| **KT5** | Hợp nhất lượt gọi LLM bằng nạp trước ngữ cảnh và tinh gọn prompt | **Hợp nhất lượt gọi LLM bằng nạp trước ngữ cảnh (prefetch) và tối ưu prompt** |

---

## 3. Chỉnh sửa văn phong và cách dùng thuật ngữ

- **Mượt câu chữ, chuẩn ngữ pháp tiếng Việt:** Tách các câu quá dài nhiều mệnh đề (60–70 từ) ở Lời nói đầu và Chương 1–4 thành các câu gọn, rõ ý, dễ đọc hơn.
- **Dùng thuật ngữ tự nhiên, không dịch cứng 100% thuần Việt:**
  - Dùng trực tiếp các thuật ngữ phổ biến như `AI`, `OCR`, `STT`, `KIE`, `LLM`, `API`, `APK`, `CPU`, `RAM`, `PSS`, `VmRSS`, `ONNX Runtime`, `Memory Arena`, `thread pool`, `padding`, `prompt`, `token`, `tool calling`, `prefetch` kèm chú thích gọn ở lần đầu xuất hiện và giải thích đầy đủ trong `DANH MỤC TỪ VIẾT TẮT`.
  - Ví dụ: bỏ cách lặp cụm *"mô hình ngôn ngữ lớn"*, *"đọc chữ trong ảnh"*, *"bộ cấp phát vùng nhớ giữ sẵn"* ở các đoạn sau khi đã giải thích để câu văn tự nhiên và chuyên nghiệp hơn.

---

## 4. Củng cố mạch dẫn dắt lựa chọn tác vụ, kỹ thuật và ứng dụng demo

- **Mục 1.5 (Lý do chọn 3 tác vụ đại diện):** Bổ sung lập luận rõ ràng rằng 3 tác vụ (*OCR + KIE*, *Nhận dạng giọng nói STT*, *Trợ lý hội thoại*) đại diện trọn vẹn 3 mô thức dữ liệu cốt lõi (*Thị giác – Âm thanh – Ngôn ngữ*) và 3 điểm nghẽn hoàn toàn khác nhau (*CPU đa suy luận ngắn*, *RAM/dung lượng chuỗi*, *số lượt gọi mạng/token*), giải thích thuyết phục vì sao không chọn chỉnh ảnh hay phát hiện vật thể đơn khung hình.
- **Mục 3.1 (Quy trình sàng lọc kỹ thuật):** Làm rõ 2 vòng lọc (*khả thi trên máy 4 GB RAM* và *đúng điểm nghẽn*); nhấn mạnh phương án gom lô có đệm (`batching + padding`) không bị loại cảm tính mà đã được thử nghiệm thực tế và loại vì làm sai 55/1.441 dòng chữ.
- **Mục 3.2 & 3.8 (Lý do chọn ứng dụng Finmi và demo 2 bản APK):** Dẫn dắt tự nhiên rằng ứng dụng quản lý tài chính cá nhân hội tụ liền mạch cả 3 tác vụ quanh cùng một kho dữ liệu nhạy cảm, phản ánh đúng áp lực RAM chia sẻ thực tế với Flutter/SQLite; việc đóng gói 2 bản APK (*Trước tối ưu* và *Sau tối ưu*) từ cùng một nhánh mã nguồn giúp demo và đo đối chứng khách quan trên cùng một thiết bị.

---

## 5. Rà soát và xác nhận 2 điểm số liệu trọng yếu ở Chương 4 + Tài liệu tham khảo

- **Bảng 4.2a (Mục 4.2.1 – OCR 454 ảnh POCO C40):** Đã xác nhận và giữ đúng chỉ số **PSS** thay cho `VmRSS`:
  - `RAM PSS sau khi nạp mô hình`: `260,7 MB` (FP32) → `189,0 MB` (FP16) → **`151,7 MB`** (INT8, giảm `109,0 MB`).
  - `RAM PSS tối đa trong 454 ảnh`: `645,8 MB` (FP32) → `691,6 MB` (FP16) → **`594,3 MB`** (INT8, giảm `51,5 MB`).
  - Có đoạn giải thích rõ vì sao chọn `PSS` trên Android 4 GB RAM (tránh nhiễu chia sẻ thư viện và `zRAM` của `VmRSS`) và vì sao đỉnh `PSS` của `FP16` cao nhất (`691,6 MB`).
- **Mục 4.2c (Mục 4.2.3 – KT3 trích xuất lai):** Đã xác nhận và giữ đúng số liệu đối chứng trực tiếp trên **454 ảnh máy thật POCO C40** (cùng bộ nhãn tiền thực trả):
  - Tổng tiền: `345/421 (82,0%)` → **`410/421 (97,4%)`**
  - Cửa hàng: `363/442 (82,1%)` → **`428/442 (96,8%)`**
  - Địa chỉ: `249/394 (63,2%)` → **`342/394 (86,8%)`**
  - Đúng đồng thời 3 trường: `251/396 (63,4%)` → **`369/396 (93,2%)`**
  - Nhóm tin cậy cao: **`394/399 (98,7%)`** (bao phủ `94,8%` tổng số mẫu).
- **Tài liệu tham khảo:** Đã điền bổ sung nguồn `[21] ONNX Runtime` (thay thế placeholder `{{cần bổ sung nguồn ONNX Runtime}}`) và căn chỉnh để trọn 21 nguồn nằm gọn trên đúng 1 trang (`trang 24`).

---

## 6. Điểm duy nhất còn chờ bổ sung từ nhóm

- **Mục 4.5:** Chèn ảnh chụp màn hình theo dõi số đo thực tế khi chạy demo 2 phiên bản vào ô đánh dấu vàng `{{Chèn ảnh chụp màn hình demo thực tế của nhóm (nhóm chụp)}}`.

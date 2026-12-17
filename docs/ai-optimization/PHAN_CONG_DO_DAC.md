# Phân công đo đạc và hoàn thiện báo cáo (nhóm 4)

Nhánh: `feat/tv4-device-measure` (đã merge vào `feat/optimization`), phần mới ở `feat/tv4-ocr-parallel`. Hướng dẫn kỹ thuật chi tiết: [tool/device_bench/README.md](../../tool/device_bench/README.md). **Cập nhật 17/12:** kết quả đo Redmi và việc còn lại ở [TONG_HOP_TV4_DO_DAC_VA_VIEC_CON_LAI.md](TONG_HOP_TV4_DO_DAC_VA_VIEC_CON_LAI.md).

## 1. Hiện trạng

Phần code đã xong và đã kiểm tra (905 test Flutter, test Python/Node/Deno đều đạt). Những việc còn lại chủ yếu là **đo và điền số**, cộng ba việc không phải đo:

| Việc không phải đo | Ai | Vì sao quan trọng |
|---|---|---|
| Xác nhận tệp mô hình KIE đóng gói trong APK (MD5 bản gốc hay bản tinh chỉnh) | TV1 | Nếu sai tệp thì phải thay và đo lại số ở Mục 3.2, 3.3 |
| Deploy `ai-api` từ nhánh này lên dev, bật `AI_EXPOSE_USAGE_META=true` và `AI_ALLOW_DEBUG_HEADERS=true` | TV3 | Thiếu thì phần chat không có token và không đổi cờ phía server được |
| Gửi `config/supabase.local.json` (URL + publishable key bản dev) cho TV4 | Ai đang giữ | Cần để build APK có đăng nhập, dùng cho phần đo chat |

## 2. Máy thật và máy ảo đo được gì

Phần lớn thành viên chỉ có máy ảo Android, nên cần tách rõ:

| Loại số liệu | Máy thật (Redmi Note 11 của TV4) | Máy ảo |
|---|---|---|
| Độ trễ OCR, giọng nói (p50/p95), RAM đỉnh, nhiệt | **Có, đây là số đưa vào báo cáo** | Không dùng: CPU máy ảo là CPU máy tính |
| Độ đúng OCR (tổng tiền, ngày, cửa hàng), WER/CER giọng nói | Có | Có (cùng mã, cùng mô hình) |
| Chat B0/B1: số lượt LLM, token, tuyến, độ trễ mạng | Có | **Có, kết quả không phụ thuộc máy** |
| Tương thích Android 16/17, trang bộ nhớ 16 KB | Không | **Có, chỉ máy ảo làm được** |

Kết quả đo trên máy ảo được tự đánh dấu (`isEmulator` trong `manifest.json`); script tổng hợp in cảnh báo và không lấy số độ trễ của các phiên này.

## 3. APK

| Tệp | Dùng cho | Ghi chú |
|---|---|---|
| `finmi_ailab_profile.apk` (bản đo trên máy) | OCR, giọng nói, nhiệt, tương thích | Chạy cả trên máy thật (arm64) và máy ảo (x86_64). Không cần đăng nhập: mở app, mở panel AI Lab ở góc dưới. |
| Bản có đăng nhập | Chat B0/B1 | TV4 build khi có `supabase.local.json`. Cần TV3 deploy server trước. |

Cài lên máy ảo: kéo thả tệp APK vào cửa sổ máy ảo, hoặc `adb install -r finmi_ailab_profile.apk`. Sau khi cài: mở app, bấm **AI Lab** ở góc dưới, kéo xuống **Đo trên máy** (app tự tạo thư mục), rồi mới chạy `python tool/device_bench/adb_sync.py push --src <thư mục bench_data đã giải nén>`.

## 4. Việc của từng người

Mỗi việc có tiêu chí "xong khi". Ngày tính từ lúc nhận APK.

### TV1: OCR và giọng nói (ngày 1, việc chặn)

- [ ] **Xác nhận tệp KIE.** Gửi MD5 của tệp trong `assets` của APK và của bản gốc, kèm kết luận. Nếu sai: mở PR thay tệp vào `feat/optimization`.
- [ ] **Đóng gói bộ dữ liệu đo cho cả nhóm.** Chạy `tool/device_bench/prepare_dataset.py` với 30 ảnh MC-OCR kèm nhãn, khoảng 100 đoạn FinVoice kèm bản chép lời, thêm recognizer FP32 bằng `--model`. Nén `build/device_bench/bench` thành `bench_data.zip`, đưa lên Drive nhóm.
  Xong khi: người khác giải nén, chạy `adb_sync.py push --src <thư mục>`, mục "Đo trên máy" hiện đúng số ảnh và số đoạn ghi âm.
- [ ] Điền các ô `{{...}}` của bảng mô hình: PP-OCRv6 (Bảng 3.x), Whisper, PhoWhisper, Zipformer bản tác giả (Bảng 4.x); thêm bài báo gốc của VieSVTR vào tài liệu tham khảo.

### TV2: Chat (ngày 2 đến 3, sau khi TV3 deploy)

- [ ] **Chạy 100 câu, chế độ "B0 rồi B1"** (máy ảo được). Bấm "Lưu vào phiên đo", rồi "Đóng gói kết quả".
  Xong khi: file zip có `chat_100.csv` và các cột `input_tokens`, `output_tokens` có số.
- [ ] **Phân tích câu trả lời sai** (`contains_expected=false`): phân loại do định tuyến hay do mô hình. Gửi bảng ngắn: mã câu, nhóm, nguyên nhân.
- [ ] **Review phần chat của nhánh**: sửa lỗi "thu nhập", bộ 100 câu, bộ 60 lệnh ghi. Tuyến kỳ vọng lấy từ router nên cần người đọc lại xem có hợp lý.

### TV3: Nền tảng (ngày 1, việc chặn)

- [ ] **Deploy `ai-api`** từ nhánh `feat/tv4-device-measure` lên dev, bật hai biến môi trường ở mục 1.
  Xong khi: chạy vài câu chat trong AI Lab, CSV có cột token.
- [ ] **Chạy thử failover thật**: trong AI Lab chọn "Lỗi giả lập" 429, 500, timeout, mỗi loại 10 câu. Gửi số lần chuyển sang Gemini, số câu lỗi hẳn, độ trễ p50.
- [ ] **Tương thích Android 16 và 17** trên máy ảo, gồm ảnh hệ thống trang bộ nhớ 16 KB: cài APK, chạy "OCR nhanh" và "Giọng nói". Gửi file zip và ghi chú lỗi nếu có (manifest đã ghi kích thước trang).
- [ ] Thống nhất với nhóm về commit revert TV1 trên `main` (`0b29cc3`) trước khi gộp vào `main`.

### TV4: Dương (máy thật Redmi Note 11)

- [x] Code bộ đo, script, bộ câu hỏi; sửa các đoạn cũ trong báo cáo.
- [x] Build APK bản đo trên máy.
- [ ] Đo đủ trên Redmi: OCR nhanh, OCR 1/2/4 luồng, Giọng nói, Nhiệt 20 lượt (đo cuối), rồi chat 100 câu B0 rồi B1 khi có bản đăng nhập.
- [ ] Tổng hợp mọi file zip bằng `summarize_device_bench.py`, điền báo cáo, vẽ Hình 3.3.
- [ ] Mở PR `feat/tv4-device-measure` → `feat/optimization` sau khi TV2 review.

### Cả nhóm

- [ ] **Ghi âm giọng thật**: **một người là đủ** (TV4, vì đang giữ Redmi). Độ trễ, RTF và RAM không phụ thuộc người nói. Đọc 30 câu đã chọn sẵn ở mục 4.1 của [TONG_HOP_TV4_DO_DAC_VA_VIEC_CON_LAI.md](TONG_HOP_TV4_DO_DAC_VA_VIEC_CON_LAI.md). Muốn có thêm số WER giọng thật thì nhờ thêm **một** người khác vùng miền hoặc khác giới đọc cùng 30 câu; việc này không bắt buộc. Ghi bằng app ghi âm của điện thoại (m4a, mp3...), mỗi câu một tệp, tên tệp là mã câu (`Q41.m4a`). `prepare_dataset.py` tự lấy lời và tuyến kỳ vọng, và tự đổi sang WAV 16 kHz.
- [ ] Soát số liệu và mô tả kỹ thuật phần mình trong báo cáo. Góp ý bằng bình luận, TV4 sửa.

## 5. Quy ước nộp

- **Số liệu**: file zip do app tạo, đổi tên thành `finmi_bench_<TVx>_<máy>.zip` (ví dụ `finmi_bench_TV3_Pixel10a-API36.zip`), để vào thư mục Drive chung "Do dac". Không sửa nội dung trong zip.
- **Code**: nhánh `feat/tvX-<việc>` tách từ `feat/optimization`, PR vào `feat/optimization`. Không đẩy thẳng vào `main`.
- **Không commit** `config/supabase.local.json`, khóa API hay tệp `.env`.

## 6. Thứ tự

```
Ngày 1     TV3 deploy server   TV1 xác nhận KIE + bench_data.zip   TV4 gửi APK
Ngày 2-3   Cả nhóm đo (máy ảo: chat, độ đúng, tương thích; Redmi: độ trễ, RAM, nhiệt)
           TV4 ghi âm 30 câu (thêm 1 người nếu muốn WER giọng thật)
Ngày 4     TV4 tổng hợp, điền báo cáo; mọi người soát phần mình
```

## 7. Lỗi hay gặp

| Hiện tượng | Cách xử lý |
|---|---|
| Mục "Đo trên máy" báo 0 ảnh | Mở AI Lab > "Đo trên máy" trước khi push (app tự tạo thư mục), push xong bấm "Quét lại" |
| Báo `Permission denied` ở thư mục bench | Thư mục do adb tạo: `adb shell rm -rf /sdcard/Android/data/vn.hoadoninsight.hoadon_insight/files/bench`, mở lại "Đo trên máy", push lại |
| "B0 rồi B1" báo cần `AI_LAB=true` | Dùng đúng APK nhóm gửi, không dùng bản tự build thường |
| CSV chat không có token | Server dev chưa bật `AI_EXPOSE_USAGE_META` |
| Banner báo LỆCH CỜ | Server dev chưa bật `AI_ALLOW_DEBUG_HEADERS` |
| Không thấy nút "Đo trên máy" | Panel AI Lab thu gọn ở góc dưới: bấm để mở, kéo xuống cuối |

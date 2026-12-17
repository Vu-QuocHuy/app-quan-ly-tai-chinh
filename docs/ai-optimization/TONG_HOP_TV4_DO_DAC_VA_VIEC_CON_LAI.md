# TV4: tổng hợp đo đạc và việc còn lại (17/12/2026)

Tài liệu này dành cho cả nhóm. Mục 1 đến 3 là phần đã xong và số liệu đã đo. Mục 4 là việc còn lại, có ghi rõ ai làm và đang chờ gì. Chi tiết cách đo nằm ở [tool/device_bench/README.md](../../tool/device_bench/README.md), phân công theo ngày ở [PHAN_CONG_DO_DAC.md](PHAN_CONG_DO_DAC.md).

## 1. Đã làm xong

### 1.1. Bộ đo ngay trên điện thoại

- APK bản profile có panel **AI Lab > Đo trên máy**. Các nút: OCR nhanh, OCR 1/2/4 luồng, OCR từng dòng/song song, Nhiệt 20 lượt, Giọng nói, Chạy 40/100 câu chat (B0 rồi B1), Đóng gói kết quả.
- Mỗi lần đo ghi ra **một file zip** gồm `manifest.json` (máy, chip, RAM, Android), `ocr.csv`, `thermal.csv`, `voice.csv`, `chat_*.csv`. Trên máy tính chạy `summarize_device_bench.py` là ra bảng Markdown để dán vào báo cáo.
- Đo OCR, giọng nói và nhiệt không cần đăng nhập, không cần server. Riêng chat cần đăng nhập (xem mục 4.2).
- Script hỗ trợ:
  - `prepare_dataset.py`: lấy 30 ảnh MC-OCR kèm nhãn; nhận ghi âm m4a/mp3 từ điện thoại và tự đổi sang WAV 16 kHz; tự lấy lời câu theo mã câu (`Q12.m4a`).
  - `adb_sync.py`: đẩy dữ liệu lên máy và kéo kết quả về.
  - `summarize_device_bench.py`: tổng hợp kết quả; tự cảnh báo nếu phiên đo chạy trên máy ảo.

### 1.2. Tối ưu mới: nhận dạng chữ chạy song song nhiều dòng

- **Vấn đề.** Đo trên Redmi cho thấy bước nhận dạng chữ (rec) chiếm 90% thời gian OCR, khoảng 112 ms mỗi dòng, tăng tuyến tính theo số dòng. Mỗi dòng chạy một lần riêng trên 4 luồng. Một dòng chữ quá nhỏ nên 4 luồng không chia việc hiệu quả: chạy 4 luồng chỉ nhanh hơn 1 luồng 2,4 lần.
- **Cách sửa** (`LocalReceiptOcrEngine.kt`): cho 4 dòng chạy cùng lúc, mỗi dòng 1 luồng. Mỗi dòng vẫn chạy đúng kích thước của nó, nên chữ đọc ra giống hệt cách cũ.
- **Các cách khác đã thử trên máy tính và bị loại:**

| Cách | Nhanh hơn | Chữ đọc ra so với cách cũ | Kết luận |
|---|---|---|---|
| Gom 8 dòng một lượt, đệm cho bằng chiều rộng | 1,3 đến 1,6 lần | 55/1441 dòng khác, có dòng sai số tiền (`19.200` thành `9.200`) | Loại: phần đệm làm attention của SVTR đọc sai |
| Chỉ gom các dòng cùng chiều rộng | 1,1 lần | Giống hệt | Không đáng làm |
| **4 dòng song song, mỗi dòng 1 luồng** | **3,1 lần** trên máy tính, 1,43 lần trên Redmi | **Giống hệt** | **Chọn** |

- App thường cũng dùng cách mới (mặc định `recWorkers = threads = 4`). Bộ đo vẫn chạy được cách cũ để so sánh (`recWorkers = 1`).

### 1.3. Sửa lỗi ở phần chấm điểm (chỉ ảnh hưởng script trên máy tính, không ảnh hưởng app)

1. Nhãn tổng tiền MC-OCR dạng `23.600 23.600` bị đọc dính thành 2.360.023.600.
2. Nhãn ngày dạng `18:55:02 - 09/08/2020` bị đọc thành 02/09/2008. Sau khi sửa, ngày đúng tăng từ 24/28 lên 28/30.
3. Độ chính xác bị đếm hai lần cho cùng một ảnh (n=60 thay vì 30), làm khoảng tin cậy hẹp hơn thực tế. Giờ mỗi ảnh tính một lần.
4. App không đọc được thư mục do `adb` tạo trên Android 11 trở lên. Giờ app tự tạo thư mục, và `adb_sync.py` kiểm tra trước khi đẩy dữ liệu.
5. Nhiều lần bấm "Nhiệt 20 lượt" liên tiếp thì thời gian chỉ tính lần cuối. Giờ cộng dồn tất cả.

### 1.4. Báo cáo Word

`bao_cao/BaoCao_ToiUuAI_Finmi_Nhom4.docx` đã cập nhật bộ 100 câu, 60 lệnh ghi và mô tả bộ đo trên máy. Các số đo trên Redmi ở mục 2 **chưa** điền vào báo cáo.

## 2. Kết quả đo trên Redmi Note 11

Thiết bị: Xiaomi 2201117TG, Snapdragon 680 (SM6225), 8 nhân (4 nhân lớn A73 và 4 nhân nhỏ A53), RAM 4 GB, Android 13 (HyperOS). Bản build profile. Dữ liệu: 30 ảnh MC-OCR, cùng bộ ảnh đã dùng cho bảng B0/B1 của Gemini.

File gốc và bảng tổng hợp nằm ở [data/device_redmi_note11/](data/device_redmi_note11/).

### 2.1. OCR hóa đơn

| Cấu hình | p50 | p95 | Phát hiện / nhận dạng / trích trường (p50) | RAM đỉnh | Tổng tiền đúng | Ngày đúng | Cửa hàng đúng |
|---|---|---|---|---|---|---|---|
| Gemini, phiên bản gốc (để so sánh) | 11,3 s | 27,2 s | | | 30/30 | | |
| Trên máy, 1 luồng | 12,67 s | 27,38 s | 0,98 / 11,43 / 0,37 s | 397 MB | 30/30 | 28/30 | 30/30 |
| Trên máy, 2 luồng | 7,54 s | 16,23 s | 0,54 / 6,83 / 0,20 s | 420 MB | 30/30 | 28/30 | 30/30 |
| Trên máy, 4 luồng, từng dòng (cách cũ) | 5,24 s | 11,08 s | 0,37 / 4,75 / 0,13 s | 469 MB | 30/30 | 28/30 | 30/30 |
| **Trên máy, 4 luồng, 4 dòng song song (cách mới)** | **3,69 s** | **7,44 s** | 0,38 / 3,22 / 0,13 s | 497 MB | **30/30** | **28/30** | **30/30** |

Khoảng tin cậy Wilson 95% của 30/30 là 88,6–100%; của 28/30 là 78,7–98,2%.

Nhận xét:
- **Cách cũ so với cách mới** đo trong cùng một phiên, trên cùng 30 ảnh, cách cũ chạy trước. Kết quả trích ra (số dòng, tổng tiền, ngày, cửa hàng, địa chỉ, độ tin cậy) **giống hệt nhau ở cả 30 ảnh**. Ảnh nào cũng nhanh hơn: trung vị 1,43 lần, thấp nhất 1,28 lần, cao nhất 1,55 lần. p50 giảm 30%, p95 giảm 33%, đổi lại RAM tăng 28 MB. Số này thiên về phía thận trọng, vì lúc chạy cách mới pin đã nóng từ 30,0 lên 33,3 °C.
- **So với Gemini:** OCR trên máy nhanh hơn khoảng 3 lần ở p50 và 3,7 lần ở p95, không tốn token, không cần mạng. Lưu ý độ trễ Gemini là thời gian gọi API, đo ở môi trường khác.
- **So với máy tính** (p50 1,58 s): Redmi chậm hơn khoảng 2,3 lần, hợp lý với một chip tầm thấp đời 2022.
- p95 cao là do hóa đơn dài (99 đến 110 dòng). Hóa đơn trung vị có 41 dòng.
- 2 ảnh sai ngày: một ảnh nhãn ghi "10-04/2020" còn app đọc 10/08/2020 (nên xem lại ảnh gốc, có thể nhãn sai); một ảnh lệch ngày 16 và 18.
- Cột cửa hàng ít giá trị: phần lớn là VinCommerce, và cách so khớp khá dễ.

### 2.2. Nhiệt khi chạy liên tục (cách mới)

| Lần đo | Số lượt | Thời gian | 3 lượt đầu | 3 lượt cuối | Pin | Trạng thái nhiệt |
|---|---|---|---|---|---|---|
| Cách cũ, 1 lần bấm | 20 | 90 s | 4,50 s | 4,40 s | 33,9 → 33,9 °C | 0 |
| Cách mới, 3 lần bấm liền nhau | 60 | 197 s | 3,54 s | 3,11 s | 32,6 → 32,9 °C | 0 |

- Không thấy dấu hiệu hạ xung: từ lượt 2 trở đi mỗi lượt ổn định 3,09 đến 3,12 s cho tới lượt cuối, trạng thái nhiệt luôn là 0, pin chỉ tăng 0,3 °C trong khoảng 3,3 phút.
- Con số "trôi −12%" là do **lượt đầu tiên chậm** (5,25 s, CPU chưa tăng xung kịp), không phải máy chạy nhanh lên khi nóng. Khi viết báo cáo nên ghi "ổn định khoảng 3,1 s mỗi lượt, không hạ xung trong 3,3 phút".
- Nhiệt độ pin thay đổi chậm hơn nhiệt độ chip, nên chỉ kết luận được là không hạ xung, không kết luận được nhiệt độ chip.

### 2.3. Giọng nói (30 câu TV4 đọc, phiên `finmi_bench_2201117TG_20261217_154040`)

| Luồng encoder | p50 | p95 | RTF | WER | Số tiền đúng | Tuyến đúng | RAM đỉnh |
|---|---|---|---|---|---|---|---|
| 4 | 306 ms | 435 ms | 0,103 | 9,3% | 13/15 | 29/30 | 318 MB |
| 2 | 346 ms | 511 ms | 0,115 | 9,3% | 13/15 | 29/30 | 313 MB |

- WER chấm sau khi viết số trong câu gốc thành chữ ("35k" thành "ba mươi lăm nghìn"). So nguyên văn thì ra 32,3%, gần hết là do khác cách viết số; script chấm đã sửa để chấm đúng.
- 28 câu tiếng Việt: WER 3,2% (7/220 từ), gần với 4,46% trên máy tính. Lỗi nhận dạng thật duy nhất là "Đặt" thành "Đạt"; còn lại là khác cách đọc ("năm trăm ca", "hai không hai sáu", thêm "từ", bỏ "đồng").
- 2 câu tiếng Anh (Q18, Q28) nhận sai vì mô hình chỉ học tiếng Việt; Q18 còn bị định tuyến nhầm thành lệnh ghi.
- Phát hiện: mô hình trả số tiền bằng chữ, còn bộ tách giao dịch nhanh trên máy (`quick_transaction_parser.dart`) chỉ đọc chữ số. Nên thêm bước đổi số đọc thành chữ số sau nhận dạng, và nhận "ca"/"ka" là nghìn.

## 3. File và nhánh

- Nhánh code: `feat/tv4-ocr-parallel`, tách từ `feat/tv4-device-measure` (PR #13 đã merge vào `feat/optimization`). Mở PR vào `feat/optimization`.
- Kết quả đo: `docs/ai-optimization/data/device_redmi_note11/` (3 file zip gốc, bảng `.summary.md` và `.json` đã chấm lại bằng nhãn đã sửa, file nhãn `labels_mcocr30_fixed.csv`).
- APK: `finmi_ailab_supabase_profile.apk` (có đăng nhập, AI Lab, màn demo) và `finmi_ailab_profile.apk` (không đăng nhập, chỉ đo trên máy). Gửi qua Drive, không đưa lên git.

## 4. Việc còn lại

Danh sách việc, thứ tự và người làm ở **[PHAN_CONG_DO_DAC.md](PHAN_CONG_DO_DAC.md)** (bản duy nhất, cập nhật 17/12). Đã xong trong file này: ghi âm và đo giọng nói trên Redmi (mục 2.3), số Redmi trong báo cáo, mục tối ưu OCR song song. Các mục dưới đây giữ lại làm hướng dẫn chi tiết.

### 4.1. Ghi âm giọng nói (đã làm xong, giữ làm hướng dẫn nếu cần ghi thêm người)

- Cần đo trên Redmi: độ trễ (p50/p95), RTF và RAM của mô hình giọng nói. Những số này **không phụ thuộc người nói**, nên một người ghi khoảng 30 câu là đủ.
- WER của mô hình đã đo trên máy tính bằng tập VIVOS và FinVoice (Bảng 4.3). Trên điện thoại chạy đúng mô hình đó, nên ghi âm thêm nhiều người chủ yếu để có thêm số "giọng thật trong app". Việc này **không bắt buộc**.
- Đề xuất: TV4 ghi 30 câu dưới đây vì đang giữ Redmi, mất khoảng 15 phút. Nếu muốn có thêm số WER giọng thật, nhờ thêm **một** người khác vùng miền hoặc khác giới ghi cùng 30 câu đó. Không cần chia cho cả 4 người.
- Ghi âm này dùng để đo **giọng nói** (CH-3). Đo **chatbot** B0/B1 (mục 4.2) dùng câu gõ sẵn trong AI Lab, không cần ghi âm.

Các bước (không cần đổi tên tệp, không cần chép tay):

1. Mở app **Ghi âm** của điện thoại. Phòng yên tĩnh, cầm máy cách miệng khoảng 20 đến 30 cm, đọc tự nhiên như khi nói với app.
2. Đọc **lần lượt 30 câu theo đúng thứ tự** ở bảng dưới, **mỗi câu một bản ghi** (bấm ghi, đọc, chờ khoảng 1 giây, bấm dừng). In danh sách câu bằng:
   ```powershell
   python tool/device_bench/pull_voice.py --list
   ```
3. Đọc sai một câu: xóa bản ghi đó trên điện thoại rồi ghi lại ngay, để thứ tự không lệch. Nếu đã ghi tiếp các câu sau, đổi tên bản ghi lại thành mã câu (ví dụ `Q07`); script ưu tiên tệp có tên theo mã câu.
4. Cắm cáp, mở app → **AI Lab → Đo trên máy** một lần, rồi kiểm tra cách gán và chạy thật:
   ```powershell
   python tool/device_bench/pull_voice.py --dry-run
   python tool/device_bench/pull_voice.py
   ```
   Script lấy 30 bản ghi mới nhất trong thư mục ghi âm (Redmi HyperOS: `/sdcard/Android/data/com.android.soundrecorder/files`, chỉ adb đọc được nên trên máy tính không thấy tệp), xếp theo giờ ghi, gán cho Q01, Q02, ..., đổi sang WAV 16 kHz rồi đẩy thẳng vào `bench/voice` của app, kèm lời câu. Bản gốc được lưu ở `build/device_bench/voice_raw/tv4`. Nên luôn thêm `--since "YYYY-MM-DD HH:MM"` (giờ bắt đầu ghi) để không lẫn bản ghi cũ; nếu thiếu `--since` mà giữa các bản ghi có quãng nghỉ trên 15 phút, script dừng và báo.
5. Trên điện thoại: **Quét lại** → phải thấy 30 tệp giọng nói → bấm **Giọng nói** → **Đóng gói kết quả**. Lấy kết quả về bằng `python tool/device_bench/adb_sync.py pull`.

Bộ 30 câu gồm 10 câu tra cứu trả lời trên máy, 5 câu hỏi gửi lên server và 15 lệnh ghi có số tiền:

| Mã | Câu | Tuyến kỳ vọng |
|---|---|---|
| Q01 | Tháng này tôi chi bao nhiêu? | local |

| Q02 | Tổng thu tháng này là bao nhiêu? | local |

| Q03 | Ngân sách tháng này còn bao nhiêu? | local |

| Q04 | Tôi đang nợ ai? | local |

| Q05 | Danh mục nào chi nhiều nhất tháng này? | local |

| Q06 | So sánh chi tiêu tháng này với tháng trước | local |

| Q07 | Dự báo chi tiêu cuối tháng này | local |

| Q08 | Các khoản chi định kỳ của tôi | local |

| Q09 | Có khoản chi nào bất thường không? | local |

| Q10 | Cho tôi xem hóa đơn gần đây | local |

| Q13 | Tại sao tháng này tôi chi nhiều? | cloud |

| Q14 | Tôi nên cắt giảm khoản chi nào? | cloud |

| Q17 | Tháng nào tôi chi nhiều nhất trong năm? | cloud |

| Q18 | Why is my food spending so high this month? | cloud |

| Q20 | Quỹ nhóm Du lịch còn bao nhiêu? | cloud |

| Q21 | Hôm nay ăn trưa hết 35k | command |

| Q22 | Ghi chi 120k tiền xăng | command |

| Q23 | Tôi vay Nam 500k | command |

| Q24 | Tôi cho Nam vay 500k | command |

| Q25 | Thu lương 10 triệu hôm nay | command |

| Q26 | Đặt ngân sách ăn uống 3 triệu | command |

| Q27 | Tạo lịch thu lương 10 triệu hàng tháng bắt đầu ngày 05/11/2026 | command |

| Q28 | Record lunch, 35,000 VND today | command |

| Q75 | Chi 45k ăn sáng | command |

| Q76 | Mua xăng 80 nghìn | command |

| Q77 | Thêm khoản chi tiền điện 650k | command |

| Q78 | Ghi nhận thu nhập 5 triệu từ freelance | command |

| Q79 | Hôm qua đi siêu thị hết 320.000đ | command |

| Q80 | Lan trả tôi 200k | command |

| Q81 | Tôi trả nợ anh Minh 1 triệu | command |

### 4.2. Chat B0/B1: cần gì để chạy

1. **File cấu hình Supabase:** đã nhận (17/12), APK có đăng nhập đã build và cài lên Redmi. Không commit file này.
   ```json
   { "SUPABASE_URL": "https://<project-ref>.supabase.co", "SUPABASE_PUBLISHABLE_KEY": "<publishable key>" }
   ```
   Chỉ cần publishable key (khóa công khai của app), **không** gửi service role key.
2. **Server (TV3):**
   - Deploy `ai-api` từ nhánh có commit `bbf3cd1` (đã nằm trong `feat/optimization` sau PR #13). Commit này thêm số token vào response.
   - Áp các migration còn thiếu (`supabase db push`), nhất là `20261112100000_ai_optimization_platform.sql` và `20261128100000_ai_flags_unify.sql`.
   - Secrets: `AI_EXPOSE_USAGE_META=true`, `AI_ALLOW_DEBUG_HEADERS=true`, và `GEMINI_API_KEY` (máy chủ chỉ gọi Gemini từ commit `4a71619`).
3. **Tài khoản đo:**
   - Tạo user có email bắt đầu bằng `demo-`, bật Auto Confirm.
   - Chạy **toàn bộ** `tool/demo/seed_demo_account.sql` một lần, với UUID của user đó.
   - Gửi **bảng kết quả cuối** của script cho TV4. Giá trị kỳ vọng hiện tính cho tháng 11; chạy trong tháng 12 thì Q06 và Q12 lệch, cần cập nhật `seed_expectations.json` theo bảng này.
   - Gửi email và mật khẩu riêng cho TV4.
4. **TV4 làm tiếp:**
   - Build APK kèm `--dart-define-from-file=config/supabase.local.json` rồi tự đăng nhập trên điện thoại.
   - Mở Chat, vào AI Lab, chọn **100 câu** và **B0 rồi B1**, bấm **Chạy**. Giữ màn hình sáng và có mạng; mỗi lượt mất khoảng 20 đến 40 phút.
   - Bấm **Lưu vào phiên đo**, rồi **Đóng gói kết quả** như các lần đo trước.

### 4.3. Demo trực tiếp trước/sau (đọc hóa đơn)

APK mới có thêm màn **Demo trước/sau: đọc hóa đơn** (AI Lab → kéo xuống cuối). Màn này không cần đăng nhập hay mạng:

- Chọn một hóa đơn trong `bench/ocr` (ảnh có nhãn thì hiện đáp án), hoặc bấm **Chụp**/**Thư viện** để lấy hóa đơn thật.
- Khi mở màn, app tự nạp sẵn hai bộ máy đọc (nút hiện "Đang nạp mô hình…"), để lần bấm đầu tiên trước khán giả đã đo đúng thời gian đọc.
- Bấm **Chạy so sánh**: app đọc cùng ảnh bằng cách cũ (từng dòng) rồi cách mới (4 dòng cùng lúc), có đồng hồ chạy trực tiếp. Sau đó hiện thanh thời gian của cả hai cách, kèm mốc Gemini 11,3 s (số đã đo; luồng Gemini đã bỏ nên không chạy lại được).
- Bảng kết quả hiện tổng tiền, ngày, cửa hàng của hai cách, đánh dấu đúng/sai theo nhãn, và cho biết hai cách có cho kết quả giống hệt nhau không.
- Chọn **3 lần** để lấy trung vị, khi cần số ổn định hơn.
- Nên chiếu màn hình điện thoại bằng `scrcpy` qua cáp USB. Nên bật chế độ máy bay để cho thấy app không cần mạng.

Phần chat trước/sau dùng `tool/demo/controller` (hai bản web B0/B1 cạnh nhau, xem `tool/demo/README.md`), và cần đủ các điều kiện ở mục 4.2.

## 5. Kiểm tra trước khi đẩy code

- `flutter analyze`: không có lỗi. `flutter test test/features/ai_lab`: 143 test đạt.
- `python -m unittest discover -s tool/device_bench`: đạt.
- Kotlin biên dịch được, build APK profile thành công. Đã chạy thử trên máy ảo Android 14 và trên Redmi Note 11.

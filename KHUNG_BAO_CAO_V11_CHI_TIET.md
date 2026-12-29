# Khung chi tiết báo cáo (bản 4): Nghiên cứu các phương pháp tối ưu suy luận AI trên thiết bị di động

Nhóm 12. Môn Tối ưu phần mềm di động. Ngày 27/12/2026, chờ nhóm duyệt. Số liệu đối chiếu với nhánh `feat/optimization`, commit `9ee97ab`.

---

## A. Mạch lập luận và những gì đã rút gọn

**Ý xuyên suốt (giữ nguyên từ bản 3):**

> **Chi phí của một tính năng AI = số lần suy luận × chi phí mỗi lần suy luận, với điều kiện kết quả vẫn đủ đúng.**

Bài toán → ba tác vụ đại diện cho ba điểm nghẽn → bốn nhóm giải pháp trong các bài báo → sàng lọc còn năm kỹ thuật → triển khai → đo, so sánh, nhận xét.

| Tác vụ đại diện | Kiểu dùng AI | Điểm nghẽn | Kỹ thuật |
|---|---|---|---|
| Đọc chữ trong ảnh (OCR) | Chạy trên máy | Thời gian CPU | KT1, KT2, KT3 |
| Nhận dạng giọng nói | Chạy trên máy | RAM và dung lượng | KT1 |
| Trợ lý hội thoại | Gọi mô hình ngôn ngữ lớn qua mạng | Số lượt gọi và token | KT4, KT5 |

**Đã rút gọn**

| Thành phần | Bản 3 | Bản này |
|---|---|---|
| Hình | 10 | **7** |
| Bảng | 15 | **10** |
| Khối thuật toán | 5 | **3** (KT2, KT3, KT4) |
| Tài liệu tham khảo | 25 | **21** |
| Số trang nội dung | 30 | **28,5**, chừa 1,5 trang cho ngắt trang giữa các chương |

**Nguyên tắc chọn số liệu:** mỗi kỹ thuật chỉ có một phép đo chính, ưu tiên đo trên điện thoại thật và bộ dữ liệu lớn nhất.

| Phần đã bỏ | Lý do |
|---|---|
| So sánh OCR với Gemini, nhận dạng giọng nói với dịch vụ đám mây | Báo cáo so các phiên bản cùng chạy trên điện thoại |
| Bảng bốn biến thể VieSVTR đo trên máy tính (CER, p50 từng dòng) | Số cũ, TV1 đã xóa khỏi repo. Thay bằng kết quả 454 ảnh trên điện thoại |
| Số OCR tách riêng MC-OCR và UIT | Dùng một kết quả chung cho 454 ảnh |
| Mốc OCR 354/421 và 35 ảnh sai cũ | Đã thay bằng kết quả với bộ luật và nhãn hiện hành |
| Kết quả giọng nói trên máy tính, PhoWhisper, bảng sàng lọc 120 câu | Kết quả 2.500 câu trên điện thoại đã đủ. Chỉ giữ một câu về arena |
| Đo 1, 2, 4 luồng thành bảng; đo nhiệt 60 lượt | Chỉ giữ một câu làm lý do cho KT2 |
| Phân loại 11 ảnh sai tổng tiền | Bản phân tích của TV1 và lần rà trước chưa khớp nhau, chỉ nêu ví dụ lỗi |

---

## B. Quy ước và phân bổ trang

- Dùng file "Nhóm 12 - Báo cáo Tối ưu Phần Mềm.docx": giữ bìa và kiểu chữ, đổi khổ giấy sang A4. Tối đa 30 trang tính cả bìa.
- Hai phiên bản gọi là "Trước tối ưu" và "Sau tối ưu". Chú thích hình, bảng chưa đánh số.
- Số của tác giả bài báo ghi rõ là "tác giả công bố".
- Dung lượng tệp tính 1 MB bằng một triệu byte; RAM tính 1 MB bằng 1.024 KB. Một số tài liệu trong repo ghi MiB nên con số nhìn khác, ví dụ 7,63 MiB là 8,00 MB.
- Cuối mỗi chương có một đoạn ngắn chốt ý và dẫn sang chương sau.

| Phần | Số trang | Hình | Bảng |
|---|---|---|---|
| Bìa, mục lục, danh mục hình, bảng | 4 | | |
| Lời nói đầu | 0,75 | | |
| Chương 1. Bài toán tối ưu suy luận AI trên thiết bị di động | 3,5 | 1 | 2 |
| Chương 2. Nghiên cứu các giải pháp tối ưu hiện có | 5,5 | 0 | 1 |
| Chương 3. Lựa chọn và triển khai các kỹ thuật tối ưu | 7 | 3 | 2 |
| Chương 4. Thực nghiệm, so sánh và đánh giá | 5,5 | 3 | 5 |
| Kết luận | 0,75 | | |
| Tài liệu tham khảo | 1,25 | | |
| Phụ lục (nối tiếp trang tài liệu) | 0,25 | | |
| **Cộng** | **28,5** | **7** | **10** |
| Dự phòng cho ngắt trang | 1,5 | | |

**Nếu viết xong vẫn quá 30 trang, cắt theo thứ tự:** phụ lục; hình thời gian từng hóa đơn (mục 4.5); hai cách nén không dùng ở mục 2.2; khối thuật toán của KT3. Không thu nhỏ chữ hay lề.

---

## C. Nội dung chi tiết

## LỜI NÓI ĐẦU (0,75 trang)

1. AI đã quen thuộc trên ứng dụng di động, nhưng điện thoại có tài nguyên hạn chế.
2. Vấn đề: làm sao để tính năng AI chạy nhanh và nhẹ hơn mà kết quả vẫn dùng được.
3. Cách làm: phân tích bài toán, nghiên cứu bài báo, sàng lọc kỹ thuật, triển khai trên ba tác vụ đại diện, đo trên điện thoại thật.
4. Bố cục bốn chương. Ký tên: Nhóm sinh viên thực hiện.

---

## CHƯƠNG 1: BÀI TOÁN TỐI ƯU SUY LUẬN AI TRÊN THIẾT BỊ DI ĐỘNG (3,5 trang)

### 1.1 Suy luận AI và hai kiểu triển khai (0,5 trang)
- Phân biệt huấn luyện và suy luận.
- **Chạy trên máy:** dữ liệu ở lại điện thoại, dùng được khi mất mạng, nhưng dùng CPU, RAM và dung lượng của máy.
- **Gọi qua mạng:** dùng được mô hình lớn, nhưng có độ trễ, chi phí theo lượt gọi, dữ liệu rời khỏi máy.
- Nguồn: Wang và cộng sự.

### 1.2 AI trong các ứng dụng di động hiện nay (0,75 trang)
- **Bảng: Kết quả khảo sát AI trong ứng dụng Android.**

| Nội dung | Xu và cộng sự, 2019 | Almeida và cộng sự, 2021 |
|---|---|---|
| Phạm vi | 16.500 ứng dụng phổ biến | 16.653 ứng dụng |
| Mức sử dụng | 211 ứng dụng có học sâu, tăng 27,1% trong ba tháng | 342 ứng dụng có mô hình trên máy; 524 ứng dụng gọi AI qua đám mây, gấp 2,33 lần năm trước |
| Tác vụ liên quan | Nhận dạng chữ (11 ứng dụng), nhận dạng giọng nói (18 ứng dụng) | Nhận dạng chữ (185 mô hình), nhận dạng giọng nói (2 mô hình), chatbot qua đám mây |
| Mức tối ưu | Khoảng 6% mô hình được lượng tử hóa | Khoảng 20% mô hình dùng trọng số INT8 |

- Hai nhận xét: cả hai kiểu triển khai đều tăng; phần lớn mô hình trong ứng dụng thật chưa được tối ưu.
- Một câu về mô hình ngôn ngữ lớn: MELTing point (2024) cho thấy mô hình hội thoại chạy được trên máy cao cấp có RAM trên 6 GB, kèm hao pin và nóng máy.

### 1.3 Hạn chế của thiết bị di động (0,5 trang)
- Viết thành đoạn văn, mỗi ý gắn với một chỉ số đo:
  - CPU gồm nhân lớn, nhân nhỏ: thời gian xử lý.
  - RAM hạn chế, hệ điều hành có thể đóng ứng dụng: RAM trung bình và tối đa.
  - Dung lượng bộ cài: dung lượng mô hình và APK.
  - Mạng chập chờn, dịch vụ tính tiền theo token: số lượt gọi và token.
  - Pin, nhiệt và phần cứng phân mảnh: nêu là hạn chế, nói rõ báo cáo chưa đo điện năng.
- Mốc thử nghiệm: điện thoại phổ thông RAM 4 GB.

### 1.4 Phát biểu bài toán tối ưu (0,75 trang)
- Công thức chi phí ở phần A. Ràng buộc: độ đúng không giảm quá mức cho phép, lệnh ghi dữ liệu không bị xử lý nhầm.
- **Hình: Nơi phát sinh chi phí của hai kiểu triển khai AI.** *(vẽ mới)*
- Bài toán có nhiều mục tiêu nên đánh giá từng chỉ số riêng.

### 1.5 Ba tác vụ đại diện (0,75 trang)
- Tiêu chí: có trong ứng dụng thực tế; phủ đủ hai kiểu triển khai; điểm nghẽn khác nhau; đo được bằng dữ liệu tiếng Việt.
- **Bảng: Ba tác vụ đại diện và dạng tải.**

| Tác vụ | Kiểu triển khai | Dạng tải | Điểm nghẽn |
|---|---|---|---|
| Đọc chữ trong ảnh | Trên máy | Nhiều suy luận nhỏ, độc lập | Thời gian CPU |
| Nhận dạng giọng nói | Trên máy | Mô hình chuỗi nhiều thành phần, giữ bộ nhớ | RAM, dung lượng |
| Trợ lý hội thoại | Qua mạng | Ít lượt, mỗi lượt chậm và tốn token | Số lượt gọi |

- Nói rõ: chọn theo tính đại diện của dạng tải. Chỉnh ảnh và nhận dạng vật thể xuất hiện nhiều hơn trong khảo sát.

### 1.6 Câu hỏi nghiên cứu và phạm vi (0,25 trang)
- **CH1.** Nén mô hình thay đổi dung lượng, tốc độ, RAM và độ đúng ra sao?
- **CH2.** Nên tổ chức nhiều suy luận nhỏ trên CPU di động thế nào?
- **CH3.** Mô hình nhỏ cần thêm gì để kết quả đủ tin cậy?
- **CH4.** Giảm được bao nhiêu lượt gọi mô hình ngôn ngữ lớn mà câu trả lời vẫn đúng số liệu?
- Phạm vi: Android, CPU, dữ liệu tiếng Việt. Nhóm không đề xuất thuật toán mới.

---

## CHƯƠNG 2: NGHIÊN CỨU CÁC GIẢI PHÁP TỐI ƯU HIỆN CÓ (5,5 trang)

Mỗi bài báo chính viết theo thứ tự: **bài toán, ý tưởng, cách hoạt động, kết quả tác giả công bố, giới hạn trên điện thoại phổ thông**. Bài báo bổ trợ chỉ viết một đến hai câu.

### 2.1 Bốn nhóm giải pháp (0,5 trang)
- Suy ra từ công thức ở mục 1.4: giảm chi phí mỗi lần, tổ chức thực thi, giữ chất lượng, giảm số lần gọi.
- Giải thích ngắn ONNX Runtime, p50, p95, WER, token.

### 2.2 Nhóm 1: Nén mô hình (1,25 trang)
- **Bài chính: Jacob và cộng sự.** Công thức r = S(q − Z), một ví dụ số nhỏ; trọng số nhỏ hơn bốn lần về lý thuyết.
- **Bài chính: Gholami và cộng sự.** Lượng tử hóa tĩnh và động: thời điểm tính thang đo, có cần dữ liệu hiệu chỉnh không, khi nào phù hợp. Viết thành hai đoạn, không lập bảng.
- Bổ trợ: Deep Compression (cắt tỉa, cần huấn luyện lại); kiến trúc gọn như Zipformer.
- Câu hỏi còn mở: mức cải thiện trên mô hình tiếng Việt và điện thoại phổ thông.

### 2.3 Nhóm 2: Tổ chức thực thi trên phần cứng di động (1,25 trang)
- **Bài chính: AsyMo.** Thêm nhân CPU không tăng tốc tương ứng vì chia việc chưa hợp lý và tải không đều. Tác giả công bố hiệu năng tăng tới 46% và 97% tùy loại mô hình; phải sửa thư viện.
- Đối chiếu Almeida và cộng sự: số luồng tốt nhất là 2 hoặc 4 tùy máy, 8 luồng làm hiệu năng giảm rõ; NNAPI trung bình chỉ nhanh bằng 0,49 lần CPU.
- **Quản lý bộ nhớ:** arena của ONNX Runtime giữ bộ nhớ đã cấp để dùng lại, đổi RAM lấy thời gian cấp phát.
- **Gom lô:** phải chèn phần đệm khi đầu vào có kích thước khác nhau.

### 2.4 Nhóm 3: Giữ chất lượng khi dùng mô hình nhỏ (0,75 trang)
- **LayoutLM:** học cả chữ và vị trí; tác giả công bố điểm hiểu hóa đơn từ 94,02 lên 95,24.
- **Phân loại chọn lọc (Geifman và El-Yaniv):** cho phép từ chối mẫu không chắc; tác giả công bố lỗi top-5 còn 2% khi trả lời gần 60% số ảnh.
- Ý nghĩa: biết khi nào kết quả dễ sai thì mới yên tâm dùng mô hình nhỏ trên máy.

### 2.5 Nhóm 4: Giảm số lần gọi mô hình lớn (1,25 trang)
- **Bài chính: FrugalGPT và Hybrid LLM.** Dùng mô hình rẻ trước, hoặc đoán độ khó để chọn mô hình. Tác giả công bố giảm chi phí tới 98% và giảm tới 40% lượt gọi mô hình lớn. Cần dữ liệu để học bộ định tuyến.
- **Bài chính: LLMCompiler.** Lập kế hoạch rồi gọi công cụ song song; nhanh hơn tới 3,7 lần.
- Bổ trợ: Neurosurgeon (cắt mạng giữa máy và đám mây, phải kiểm soát mô hình ở cả hai đầu).

### 2.6 So sánh và nhận xét chung (0,5 trang)
- **Bảng: So sánh các giải pháp hiện có.** Cột: Giải pháp, Tác động vào đâu, Kết quả tác giả công bố, Yêu cầu khi áp dụng. Bảy dòng: Jacob, AsyMo, LayoutLM, phân loại chọn lọc, FrugalGPT, Hybrid LLM, LLMCompiler.
- Ba nhận xét dẫn sang Chương 3: mỗi giải pháp chỉ tác động một phần chi phí; kết quả gắn với mô hình và phần cứng cụ thể; nhiều giải pháp đòi hỏi sửa thư viện, dữ liệu gán nhãn hoặc phần cứng riêng.

---

## CHƯƠNG 3: LỰA CHỌN VÀ TRIỂN KHAI CÁC KỸ THUẬT TỐI ƯU (7 trang)

### 3.1 Sàng lọc và lựa chọn kỹ thuật (1 trang)
- Bước 1, **khả thi**: chạy được trên điện thoại RAM 4 GB bằng CPU, không sửa thư viện, không cần tập dữ liệu gán nhãn lớn.
- Bước 2, **đúng điểm nghẽn**: tác động vào thời gian CPU, RAM, số lượt gọi hoặc chất lượng của mô hình nhỏ, và đo được.
- **Bảng: Kết quả sàng lọc các kỹ thuật.**

| Kỹ thuật | Quyết định | Lý do |
|---|---|---|
| Lượng tử hóa sau huấn luyện, quản lý bộ nhớ | **KT1** | Giảm dung lượng và RAM, chạy trên CPU phổ thông |
| Song song ở mức ứng dụng | **KT2** | Lấy nhận định của AsyMo, không phải sửa thư viện |
| Dùng vị trí chữ kết hợp luật, có mức tin cậy | **KT3** | Bù chất lượng cho mô hình nhỏ |
| Định tuyến theo yêu cầu | **KT4** | Bỏ hẳn lượt gọi mạng cho câu đơn giản |
| Gộp lượt gọi, rút gọn prompt | **KT5** | Giảm chi phí cho câu vẫn phải gọi mạng |
| Gom lô có đệm | Thử rồi loại | Đổi kết quả 55/1.441 dòng chữ |
| Cắt tỉa | Không chọn | Cần huấn luyện lại |
| NPU, DSP | Không chọn | Phải tích hợp riêng cho từng hãng chip |
| Cắt mạng giữa máy và đám mây | Không chọn | Không can thiệp được vào mô hình gọi qua API |
| Mô hình ngôn ngữ lớn trên máy | Không chọn | Không phù hợp với máy RAM 4 GB |

### 3.2 Môi trường triển khai (0,75 trang)
- Một đoạn: ba tác vụ được ghép trong ứng dụng quản lý chi tiêu Finmi (chụp hóa đơn, nói khoản chi, hỏi về chi tiêu). Flutter, SQLite, ONNX Runtime 1.20.0; trợ lý gọi GPT qua máy chủ trung gian.
- Các mô hình trên máy: PP-OCRv6 tiny tìm dòng chữ, VieSVTR đọc chữ, mô hình bố cục, Silero VAD và Zipformer cho giọng nói.
- **Hình: Quy trình xử lý đa tầng và vị trí của năm kỹ thuật.** *(đã có)*

Mục 3.3 đến 3.7 theo cùng mẫu: **điểm nghẽn, cách giải quyết, triển khai, khác gì so với bài báo, cái giá**. Số đo đầy đủ để ở Chương 4.

### 3.3 KT1: Lượng tử hóa INT8 và quản lý bộ nhớ (1,25 trang)
- **Điểm nghẽn:** mô hình FP32 lớn; giọng nói dùng trung bình 368 MB RAM trên máy RAM 4 GB.
- **Cách giải quyết**, viết thành ba bước: xuất các kiểu số, đo trên cùng dữ liệu, loại bản làm giảm độ đúng quá mức rồi chọn bản nhanh nhất.
- **Triển khai:** VieSVTR dùng INT8 tĩnh, hiệu chỉnh bằng 250 dòng chữ. Zipformer dùng INT8 động, tắt arena và dùng lại vùng đệm (`disableArena`, `reuseBuffers`).
- **Khác bài báo:** Jacob và cộng sự mô phỏng lượng tử hóa khi huấn luyện, nhóm lượng tử hóa sau huấn luyện.
- **Cái giá:** mức tăng tốc phụ thuộc mô hình và thiết bị.

### 3.4 KT2: Đọc nhiều dòng chữ cùng lúc (1 trang)
- **Điểm nghẽn:** đọc chữ chiếm khoảng 90% thời gian; từ 1 lên 4 luồng cho mỗi dòng chỉ nhanh hơn 2,4 lần.
- **Cách giải quyết:** 4 dòng cùng lúc, mỗi dòng 1 luồng, giữ đúng thứ tự.
- **Thuật toán: Chạy song song theo đơn vị công việc.**
- **Hình: Hai cách dùng bốn luồng cho tám dòng chữ.** *(đã có)*
- **Triển khai:** `recognizeAll` trong `LocalReceiptOcrEngine.kt`.
- **Phương án đã loại:** gom lô có đệm làm "19.200" bị đọc thành "9.200".
- **Khác bài báo:** AsyMo điều phối bên trong thư viện, nhóm đổi cách giao việc ở ứng dụng.
- **Cái giá:** RAM tối đa tăng.

### 3.5 KT3: Trích xuất lai có mức tin cậy (1 trang)
- **Điểm nghẽn:** đọc đúng chữ vẫn có thể chọn nhầm số giữa tạm tính, giảm giá, tiền khách đưa.
- **Cách giải quyết:** mô hình bố cục nhỏ cho xác suất vai trò của từng dòng; luật chọn giá trị và gán mức tin cậy.
- **Thuật toán: Trích xuất lai có mức tin cậy.**
- **Triển khai:** `LocalReceiptKieEngine.kt`; `_extractWithKieHybrid` trong `receipt_field_extractor.dart`.
- **Khác bài báo:** mô hình nhỏ hơn LayoutLM và có luật hỗ trợ; mức tin cậy không kèm cam kết xác suất.
- **Cái giá:** luật phải viết riêng cho từng loại chứng từ.
- Ghi rõ: KT3 nhắm vào chất lượng và giống nhau ở cả hai phiên bản.

### 3.6 KT4: Trả lời trên máy trước, cần mới gọi mạng (1 trang)
- **Điểm nghẽn:** câu tra cứu đơn giản cũng gọi mô hình ba lượt, dù dữ liệu có sẵn trên máy.
- **Cách giải quyết:** luật nhận dạng câu tra cứu và lệnh thu chi đơn giản; không chắc thì chuyển lên mạng.
- **Thuật toán: Định tuyến có chốt an toàn cho lệnh ghi.**
- **Hình: Luồng xử lý câu hỏi trước và sau tối ưu.** *(đã có, dùng chung với 3.7)*
- **Triển khai:** `localIntent`, `LocalWriteParser`, `local_chat_router.dart`.
- **Khác bài báo:** tầng rẻ là truy vấn SQLite; bộ định tuyến là luật vì chưa có dữ liệu gán nhãn.
- **Cái giá:** chỉ hiểu một số dạng câu.

### 3.7 KT5: Gộp lượt gọi bằng cách đọc sẵn dữ liệu (0,5 trang)
- **Điểm nghẽn:** câu cần phân tích vẫn đi qua nhiều lượt gọi nối tiếp.
- **Cách giải quyết:** đoán tối đa hai loại dữ liệu cần đọc, gửi kèm câu hỏi trong một lượt; prompt từ 3.177 xuống 1.791 ký tự.
- **Triển khai:** `guessTools`, `prefetchChatFacts`.
- **Khác bài báo:** LLMCompiler để mô hình lập kế hoạch, nhóm đoán bằng từ khóa.
- **Cái giá:** đoán thiếu thì quay về luồng nhiều lượt.

### 3.8 Hai phiên bản để so sánh (0,5 trang)
- **Bảng: Khác biệt giữa hai phiên bản.**

| Kỹ thuật | Trước tối ưu | Sau tối ưu |
|---|---|---|
| KT1, đọc chữ | VieSVTR FP32 | VieSVTR INT8 tĩnh |
| KT1, giọng nói | Zipformer FP32, bật arena | Zipformer INT8, tắt arena, dùng lại vùng đệm |
| KT2 | Đọc từng dòng, 4 luồng mỗi dòng | 4 dòng cùng lúc, 1 luồng mỗi dòng |
| KT3 | Giống nhau | Giống nhau |
| KT4, KT5 | Câu nào cũng qua mô hình ngôn ngữ lớn, nhiều lượt | Trả lời trên máy trước, gộp lượt gọi |

- Build từ cùng mã nguồn, cài song song trên một điện thoại.

---

## CHƯƠNG 4: THỰC NGHIỆM, SO SÁNH VÀ ĐÁNH GIÁ (5,5 trang)

### 4.1 Thiết kế thực nghiệm (0,75 trang)
- **Bảng: Các phép đo chính.**

| Phép đo | Thiết bị | Dữ liệu | Trả lời |
|---|---|---|---|
| Kiểu số của mô hình đọc hóa đơn | POCO C40 | 454 ảnh hóa đơn | CH1, CH3 |
| Cách đọc nhiều dòng chữ | Redmi Note 11 | 30 ảnh | CH2 |
| Mô hình giọng nói | POCO C40 | 2.500 câu, 30.775 từ | CH1 |
| Trợ lý | Redmi Note 11 | 100 câu hỏi | CH4 |
| Hai phiên bản ứng dụng | Redmi Note 11 | 30 ảnh, 30 câu nói, 100 câu hỏi | Tổng hợp |

- Một đoạn: cả hai máy có RAM 4 GB; 454 ảnh lấy từ MC-OCR và UIT-MLReceipts; bỏ lượt chạy đầu; báo cáo p50, p95. Nói rõ nhãn: nhóm đối chiếu ảnh gốc và sửa 69 nhãn, tổng tiền lấy theo số khách thực trả.

### 4.2 Đọc chữ trong ảnh: thời gian CPU (1,5 trang)
**a) Nén mô hình (KT1)**
- **Bảng: Đọc hóa đơn trên POCO C40 với ba kiểu số, 454 ảnh.** Cả ba bản đều đọc bốn dòng cùng lúc nên khác biệt chỉ đến từ kiểu số.

| Chỉ số | FP32 | FP16 | INT8 |
|---|---|---|---|
| Dung lượng ba mô hình | 95,96 MB | 49,04 MB | **27,20 MB** |
| Thời gian p50 | 13,83 giây | 11,50 giây | **4,91 giây** |
| Thời gian p95 | 35,01 giây | 27,78 giây | **12,02 giây** |
| RAM sau khi nạp mô hình | 365 MB | 265 MB | **245 MB** |
| RAM tối đa | 671 MB | 725 MB | 700 MB |
| Tổng tiền đúng | 409/421 | 408/421 | 410/421 |
| Đúng cả tổng tiền, ngày, cửa hàng | 362/396 | 362/396 | 369/396 |

- Nhận xét: INT8 nhanh gấp 2,82 lần FP32; FP16 giảm dung lượng nhưng nhanh hơn không nhiều; RAM tối đa không giảm. Chênh 7 ảnh ở dòng cuối chưa đủ để nói INT8 đọc đúng hơn.

**b) Tổ chức thực thi (KT2)**, viết thành đoạn văn
- Cùng mô hình INT8, 30 ảnh trên Redmi: p50 từ 5,24 xuống 3,69 giây, p95 từ 11,08 xuống 7,44 giây, kết quả giống hệt trên 30/30 ảnh, RAM tối đa từ 469 lên 497 MB. **Trả lời CH2.**

**c) Giữ chất lượng (KT3)**, viết thành đoạn văn
- Trên 454 ảnh, so với chỉ dùng luật: tổng tiền đúng từ 375/421 (89,1%) lên 392/421 (93,1%); địa chỉ từ 248/394 (62,9%) lên 336/394 (85,3%).
- Ghi chú bắt buộc: phép so này chấm trên máy tính, theo nhãn gốc và bộ luật trước khi hoàn thiện, nên không ghép với con số 410/421 ở bảng trên.
- Mức tin cậy cao: 399/421 ảnh, đúng 394 ảnh (98,7%). **Trả lời CH3.**

### 4.3 Nhận dạng giọng nói: RAM và dung lượng (0,75 trang)
- **Hình: Dung lượng, RAM và thời gian nhận dạng giọng nói trên POCO C40.** *(đã có, thay cho bảng)*
- FP32 so với bản sau tối ưu, 2.500 câu: dung lượng 101,45 xuống 30,04 MB; RAM trung bình 548,90 xuống 251,43 MB; thời gian trung bình 928,77 xuống 745,96 ms; WER 5,14% và 5,12%.
- Một câu về nguyên nhân: thử riêng trên 120 câu, chỉ tắt arena đã giảm RAM trung bình từ 349 xuống 259 MB.
- **Trả lời CH1** (gộp với 4.2a): dung lượng giảm rõ ở cả hai mô hình; tốc độ và RAM phải đo từng trường hợp.

### 4.4 Trợ lý hội thoại: số lượt gọi (0,75 trang)
- **Bảng: Trợ lý trước và sau tối ưu, 100 câu trên Redmi Note 11.**

| Chỉ số | Trước tối ưu | Sau tối ưu |
|---|---|---|
| Số lượt gọi mô hình ngôn ngữ lớn | 223 | 49 |
| Tổng token | 313.509 | 59.789 |
| Câu không cần gọi mạng | 7/100 | 58/100 |
| Thời gian p95 | 17,1 giây | 10,9 giây |
| Câu trả lời đúng số liệu | 33/37 | 37/37 |
| Lệnh ghi bị định tuyến nhầm | 0/24 | 0/24 |

- Một câu tách phần đóng góp: theo log, KT4 bỏ được 131 lượt; KT5 giảm từ 92 xuống 49 lượt ở 42 câu còn gọi mạng.
- Một câu về 30 câu suy luận và mơ hồ: TV2 chấm theo thang 0 đến 2, tổng điểm từ 30/60 lên 42/60, chưa có người thứ hai chấm lại. **Trả lời CH4.**

### 4.5 So sánh tổng hợp (1 trang)
- **Bảng: Tổng hợp mức cải thiện trên Redmi Note 11.**

| Chỉ số | Tác vụ | Trước tối ưu | Sau tối ưu | Thay đổi |
|---|---|---|---|---|
| Thời gian | Đọc hóa đơn, p50 | 7,16 giây | 3,70 giây | −48,3% |
| | Giọng nói, trung bình | 382 ms | 396 ms | +3,7% |
| | Trợ lý, p95 | 17,1 giây | 10,9 giây | −36,6% |
| RAM | Giọng nói, trung bình | 368 MB | 199 MB | −45,9% |
| | Đọc hóa đơn, tối đa | 434 MB | 458 MB | +5,6% |
| Dung lượng | Mô hình đọc chữ và giọng nói | 132,1 MB | 38,0 MB | −71,2% |
| | Tệp APK | 220,9 MB | 129,0 MB | −41,6% |
| Lượt gọi mạng | Trợ lý, 100 câu | 223 | 49 | −78,0% |

- **Hình: Thời gian đọc từng hóa đơn trước và sau tối ưu.** *(đã có)*
- **Hình: Trang theo dõi số đo của hai phiên bản khi chạy demo.** *(nhóm chụp)*
- **Đối chiếu với bài báo**, viết thành đoạn văn, chỉ so xu hướng vì điều kiện đo khác nhau:
  1. Lý thuyết cho mức nhỏ hơn bốn lần; mô hình đọc chữ của nhóm nhỏ hơn 3,8 lần, giọng nói 3,4 lần.
  2. Thêm luồng không tăng tốc tương ứng, đúng nhận định của AsyMo; chia việc theo dòng chữ giảm thêm 30% p50.
  3. Hybrid LLM công bố giảm tới 40% lượt gọi mô hình lớn; nhóm giảm 78,0% vì miền câu hỏi hẹp và dữ liệu có sẵn trên máy.

### 4.6 Đánh đổi và hạn chế (0,75 trang)
- **Bảng: Đánh đổi và điều kiện áp dụng của từng kỹ thuật.**

| Kỹ thuật | Được gì | Mất gì | Nên dùng khi |
|---|---|---|---|
| KT1 | Dung lượng giảm khoảng 70 đến 74%, giọng nói giảm RAM | Tốc độ tùy máy: giọng nói không nhanh hơn trên Redmi | Cần giảm bộ cài hoặc RAM |
| KT2 | p50 giảm khoảng 30% | RAM tối đa tăng 28 MB | Có nhiều suy luận nhỏ, độc lập |
| KT3 | Chọn đúng trường hơn, biết ảnh nào cần xem lại | Viết luật cho từng loại chứng từ | Lấy vài trường cố định, có người xác nhận |
| KT4 | Câu tra cứu trả lời trong khoảng 20 ms | Chỉ hiểu một số dạng câu | Câu hỏi lặp theo mẫu, dữ liệu trên máy |
| KT5 | Còn khoảng một lượt gọi mỗi câu | Phụ thuộc việc đoán đúng dữ liệu | Đoán được dữ liệu cần đọc |

- Hạn chế, viết gọn thành một đoạn: luật được hoàn thiện trên chính 454 ảnh đánh giá; so hai phiên bản mới làm trên một máy với mẫu nhỏ; KT4 và KT5 đo cùng lúc; trợ lý mỗi cấu hình chạy một lượt; chưa đo điện năng.

---

## KẾT LUẬN (0,75 trang)

1. Quay lại công thức chi phí: mỗi điểm nghẽn cần một cách tác động khác nhau.
2. Kết quả chính và câu trả lời ngắn cho CH1 đến CH4.
3. Bài học: tìm đúng điểm nghẽn, đo trên thiết bị thật, chấp nhận có chỉ số không cải thiện.
4. Hướng phát triển: hóa đơn mới, thêm thiết bị, đo điện năng, tự điều chỉnh số dòng đọc cùng lúc theo RAM còn trống.

---

## TÀI LIỆU THAM KHẢO (1,25 trang, 21 nguồn)

| Nhóm | Nguồn |
|---|---|
| Hiện trạng AI trên di động (4) | Wang 2025; Xu 2019; Almeida 2021; MELTing point 2024 |
| Bài báo chính về giải pháp (8) | Jacob; Gholami; AsyMo; LayoutLM; Geifman; FrugalGPT; Hybrid LLM; LLMCompiler |
| Bài báo bổ trợ (2) | Deep Compression; Neurosurgeon |
| Mô hình sử dụng (4) | PP-OCRv6; VieSVTR; Zipformer; Silero VAD |
| Dữ liệu (2) | MC-OCR; UIT-MLReceipts |
| Tài liệu kỹ thuật (1) | ONNX Runtime (arena, số luồng), cần bổ sung |

## PHỤ LỤC (0,25 trang)

- Cách cài và chạy hai phiên bản cùng trang theo dõi (4 đến 5 dòng).

---

## D. Danh sách hình và bảng

| Hình (7) | Vị trí | Trạng thái |
|---|---|---|
| Nơi phát sinh chi phí của hai kiểu triển khai AI | 1.4 | Vẽ mới |
| Quy trình xử lý đa tầng và vị trí của năm kỹ thuật | 3.2 | Đã có |
| Hai cách dùng bốn luồng cho tám dòng chữ | 3.4 | Đã có |
| Luồng xử lý câu hỏi trước và sau tối ưu | 3.6 | Đã có |
| Dung lượng, RAM và thời gian nhận dạng giọng nói trên POCO C40 | 4.3 | Đã có |
| Thời gian đọc từng hóa đơn trước và sau tối ưu | 4.5 | Đã có |
| Trang theo dõi số đo của hai phiên bản khi chạy demo | 4.5 | Nhóm chụp |

| Bảng (10) | Vị trí |
|---|---|
| Kết quả khảo sát AI trong ứng dụng Android | 1.2 |
| Ba tác vụ đại diện và dạng tải | 1.5 |
| So sánh các giải pháp hiện có | 2.6 |
| Kết quả sàng lọc các kỹ thuật | 3.1 |
| Khác biệt giữa hai phiên bản | 3.8 |
| Các phép đo chính | 4.1 |
| Đọc hóa đơn trên POCO C40 với ba kiểu số, 454 ảnh | 4.2 |
| Trợ lý trước và sau tối ưu, 100 câu trên Redmi Note 11 | 4.4 |
| Tổng hợp mức cải thiện trên Redmi Note 11 | 4.5 |
| Đánh đổi và điều kiện áp dụng của từng kỹ thuật | 4.6 |

## E. Nguồn của từng số liệu chính

| Số liệu | Nguồn |
|---|---|
| 454 ảnh, ba kiểu số | `docs/ai-optimization/real-device-ocr-454-report.md` |
| So với chỉ dùng luật | `docs/ai-optimization/full-offline-benchmark-report.md`, mục 3.1, cộng hai dòng MC-OCR Locked và UIT POS |
| Đọc nhiều dòng cùng lúc | `docs/ai-optimization/TONG_HOP_TV4_DO_DAC_VA_VIEC_CON_LAI.md`, mục 2.1 (bỏ dòng Gemini) |
| Giọng nói, 2.500 câu | `docs/ai-optimization/NGHIEM_THU_VOICE_V1_V2_V5C.md` |
| Trợ lý, 100 câu | `docs/ai-optimization/data/device_redmi_note11/chat_100_20261218/` |
| Hai phiên bản trên Redmi | Phiên đo ngày 23/12 của TV4; số tóm tắt có trong `tool/demo/HAI_APP_DEMO.md` và trang theo dõi |

## F. Việc cần làm

| Người | Việc | Dùng cho |
|---|---|---|
| Cả nhóm | Duyệt khung | Bắt đầu viết |
| TV4 | Chụp trang theo dõi khi cả hai cột đã có số | Mục 4.5 |
| Người viết | Đọc lại bản gốc các bài báo chính, bổ sung nguồn ONNX Runtime | Chương 2 |
| Cả nhóm | Đánh số hình, bảng và cập nhật mục lục trong Word | Bước cuối |

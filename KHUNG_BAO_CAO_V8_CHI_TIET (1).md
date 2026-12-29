# Khung chi tiết báo cáo: Nghiên cứu các phương pháp tối ưu suy luận AI trên thiết bị di động

Nhóm 12. Môn Tối ưu phần mềm di động. Bản khung ngày 27/12/2026, chờ nhóm duyệt.

## Quy ước chung

| Nội dung | Quy ước |
|---|---|
| Mẫu trình bày | Dùng file "Nhóm 12 - Báo cáo Tối ưu Phần Mềm.docx", giữ nguyên bìa, kiểu chữ và tên 4 chương |
| Độ dài | Tối đa 30 trang, tính cả bìa và phụ lục |
| Khổ giấy | A4 (mẫu đang là Letter) |
| Tên hai phiên bản | "Trước tối ưu" và "Sau tối ưu" |
| Chú thích hình, bảng | Chưa đánh số, ví dụ "Hình: Luồng đọc hóa đơn trước và sau tối ưu". Trong bài viết "hình dưới đây", "bảng dưới đây" để nhóm thay số sau |
| Bảng | Điền số liệu thật |
| Hình | Hình đã có thì chèn luôn, hình chưa có thì để khung trống kèm chú thích |
| Chỗ chưa có thông tin | Để trong dấu `{{...}}` |

**Phân bổ trang**

| Phần | Số trang |
|---|---|
| Bìa, mục lục, danh mục hình, danh mục bảng | 4 |
| Lời nói đầu | 1 |
| Chương 1. Tổng quan đề tài | 3 |
| Chương 2. Cơ sở lý thuyết và kiến trúc hệ thống | 5 |
| Chương 3. Nghiên cứu và triển khai các phương pháp tối ưu | 7 |
| Chương 4. Thực nghiệm và đánh giá kết quả | 6,5 |
| Kết luận | 1 |
| Tài liệu tham khảo | 1,5 |
| Phụ lục | 1 |
| **Tổng** | **30** |

---

## LỜI NÓI ĐẦU (1 trang)

1. Các tính năng AI ngày càng phổ biến trên điện thoại: đọc chữ trong ảnh, nhận dạng giọng nói, trợ lý hội thoại.
2. Hai cách triển khai và nhược điểm: gọi mô hình trên đám mây (chờ mạng, tốn chi phí, dữ liệu rời khỏi máy) và chạy trên thiết bị (giới hạn CPU, RAM, pin, dung lượng).
3. Mục tiêu: khảo sát các phương pháp tối ưu, chọn và triển khai 5 kỹ thuật trên ứng dụng Finmi, đo trước và sau trên điện thoại thật.
4. Bố cục 4 chương, mỗi chương một câu.
5. Ký tên: Nhóm sinh viên thực hiện.

---

## CHƯƠNG 1: TỔNG QUAN ĐỀ TÀI (3 trang)

### 1.1 Đặt vấn đề (0,5 trang)
- Suy luận là gì, có thể đặt ở đâu: trên máy, trên đám mây hoặc kết hợp.
- Bốn chi phí khi gọi đám mây: tiền theo token, độ trễ, quyền riêng tư, phụ thuộc mạng.
- Dẫn tới câu hỏi chính: xử lý mỗi yêu cầu ở đâu và theo cách nào để nhanh hơn, tốn ít tài nguyên hơn mà độ đúng không giảm quá mức cho phép.

### 1.2 Thách thức trên thiết bị di động (0,75 trang)
- CPU có nhân lớn và nhân nhỏ, nên tăng số luồng không làm tốc độ tăng tương ứng.
- RAM hạn chế, pin và nhiệt, dung lượng bộ cài, phần cứng phân mảnh.
- **Bảng: Ràng buộc của thiết bị di động và chỉ số theo dõi.** Cột: Ràng buộc, Ảnh hưởng tới tính năng AI, Chỉ số trong báo cáo.

### 1.3 Mục tiêu và câu hỏi nghiên cứu (0,75 trang)
- Mục tiêu tối ưu: giảm độ trễ, chi phí đám mây, RAM và dung lượng mô hình.
- Ràng buộc: độ đúng không giảm quá mức cho phép, lệnh ghi dữ liệu không bị xử lý nhầm, ưu tiên giữ dữ liệu trên máy.
- Bốn câu hỏi nghiên cứu:

| Mã | Câu hỏi | Trả lời ở |
|---|---|---|
| CH1 | Lượng tử hóa thay đổi dung lượng, tốc độ, RAM và độ đúng ra sao? Mô hình nhỏ hơn có luôn nhanh hơn? | 4.2, 4.3 |
| CH2 | Với nhiều suy luận nhỏ, nên chia luồng trong từng suy luận hay chạy nhiều suy luận cùng lúc? | 4.2 |
| CH3 | Kết hợp mô hình nhỏ với luật cải thiện việc trích xuất ra sao, làm sao biết khi nào kết quả dễ sai? | 4.2 |
| CH4 | Giảm được bao nhiêu lượt gọi mô hình ngôn ngữ lớn mà câu trả lời vẫn đúng số liệu? | 4.4 |

### 1.4 Đối tượng, phạm vi và phương pháp nghiên cứu (0,5 trang)
- Đối tượng: ba chức năng AI của Finmi gồm đọc hóa đơn, nhập bằng giọng nói, trợ lý hội thoại.
- Phạm vi: Android, chạy bằng CPU. Không xét NPU và không chạy mô hình ngôn ngữ lớn trên máy.
- Phương pháp: khảo sát tài liệu; đo mốc ban đầu; tìm điểm nghẽn; áp dụng kỹ thuật; đo lại trên cùng dữ liệu.

### 1.5 Đóng góp của nhóm (0,5 trang)
- Nhóm không đề xuất thuật toán mới. Phần đóng góp là lựa chọn, điều chỉnh, kết hợp các kỹ thuật có sẵn và đánh giá trên điện thoại thật với dữ liệu tiếng Việt.
- **Bảng: Phần kế thừa và phần nhóm thực hiện.** Dòng: Mô hình, Chạy trên máy, Trích xuất, Hội thoại, Đánh giá.

---

## CHƯƠNG 2: CƠ SỞ LÝ THUYẾT VÀ KIẾN TRÚC HỆ THỐNG (5 trang)

### 2.1 Suy luận AI trên thiết bị (0,75 trang)
- ONNX Runtime, phiên suy luận, số luồng nội bộ, vùng nhớ arena.
- Các chỉ số: trung vị (p50), phân vị 95 (p95), RAM trung bình và tối đa, tỉ lệ lỗi ký tự (CER), tỉ lệ lỗi từ (WER), token.

### 2.2 Các nhóm phương pháp tối ưu (1,75 trang)

| Mục nhỏ | Nội dung | Nguồn chính |
|---|---|---|
| 2.2.1 Nén mô hình | Lượng tử hóa tĩnh và động, công thức r = S(q − Z); cắt tỉa; chưng cất; kiến trúc gọn | Jacob, Gholami, Deep Compression, MiniLM |
| 2.2.2 Tối ưu thực thi | Chia việc cho CPU không đồng nhất, bộ tăng tốc phần cứng | AsyMo, Gherasim, MLPerf Mobile |
| 2.2.3 Phối hợp thiết bị và đám mây | Chia theo tầng mạng, chia theo yêu cầu | Neurosurgeon, FrugalGPT, Hybrid LLM, RouteLLM |
| 2.2.4 Giảm chi phí mỗi yêu cầu | Gộp lượt gọi, rút gọn prompt | LLMCompiler, LLMLingua |
| 2.2.5 Kiểm soát độ tin cậy | Phân loại chọn lọc, kết hợp nội dung chữ và vị trí | Geifman, LayoutLM |

Mỗi nhóm viết theo trình tự: ý tưởng, kết quả tác giả công bố, giới hạn khi áp dụng trên di động.

### 2.3 So sánh và lựa chọn kỹ thuật (1 trang)
- Năm tiêu chí: đúng điểm nghẽn, không cần phần cứng riêng, không cần nhiều dữ liệu huấn luyện, giữ dữ liệu trên máy, đo được trước và sau.
- **Bảng: So sánh các công trình tiêu biểu.** Cột: Công trình, Ý tưởng, Kết quả công bố, Điều kiện khi dùng. Rút còn 7 đến 8 dòng.
- **Bảng: Từ khảo sát đến lựa chọn kỹ thuật.** Gồm 5 hướng được chọn (KT1 đến KT5) và 3 hướng không chọn kèm lý do.

### 2.4 Kiến trúc ứng dụng Finmi (0,75 trang)
- Giao diện và nghiệp vụ: Flutter. Dữ liệu: SQLite trên máy, đồng bộ lên Supabase.
- Phần AI trên máy: viết bằng Kotlin, chạy bằng ONNX Runtime 1.20.0.
- Phần AI trên đám mây: hàm máy chủ `ai-api` gọi mô hình GPT qua cổng 9Router.
- Các mô hình: PP-OCRv6 tiny (tìm dòng chữ), VieSVTR (đọc chữ), mô hình bố cục (gán vai trò cho dòng), Silero VAD và Zipformer (giọng nói).
- **Hình: Kiến trúc tổng thể của ứng dụng Finmi.** *(vẽ mới)*

### 2.5 Luồng xử lý trước tối ưu và điểm nghẽn (0,75 trang)
- **Bảng: Điểm nghẽn của ba chức năng trước tối ưu.**

| Chức năng | Cách làm trước tối ưu | Điểm nghẽn | Số đo |
|---|---|---|---|
| Đọc hóa đơn | Mô hình FP32, đọc lần lượt từng dòng | Khâu đọc chữ chiếm khoảng 90% thời gian | p50 là 7,16 giây (Redmi) |
| Giọng nói | Mô hình FP32, giữ vùng nhớ arena | RAM và dung lượng | RAM trung bình 368 MB (Redmi), ba tệp mô hình 101,45 MB |
| Trợ lý | Câu tra cứu cũng gọi AI ba lượt nối tiếp | Số lượt gọi thừa | 223 lượt cho 100 câu |

---

## CHƯƠNG 3: NGHIÊN CỨU VÀ TRIỂN KHAI CÁC PHƯƠNG PHÁP TỐI ƯU (7 trang)

Mục 3.2 đến 3.6 theo cùng một mẫu: **Vấn đề, Ý tưởng, Triển khai trong Finmi, Trước và sau, Điều kiện áp dụng và cái giá phải trả**. Số đo chi tiết để ở Chương 4, chương này chỉ dẫn kết quả chính.

### 3.1 Quy trình tối ưu tổng quát (0,75 trang)
- Vòng lặp: đo mốc, tìm điểm nghẽn, chọn kỹ thuật, áp dụng, kiểm tra độ đúng, đo lại.
- Nguyên tắc: mỗi yêu cầu được xử lý ở tầng ít tốn kém nhất có đủ khả năng.
- **Hình: Quy trình xử lý đa tầng và vị trí của năm kỹ thuật.** *(đã có)*

### 3.2 KT1: Lượng tử hóa INT8 và giảm bộ nhớ (1,5 trang)
- **Vấn đề:** mô hình FP32 lớn, tốn RAM; bản nhỏ nhất chưa chắc nhanh nhất.
- **Ý tưởng:** xuất nhiều biến thể, đo trên cùng tập đánh giá rồi mới chọn.
- **Thuật toán: Chọn biến thể lượng tử hóa.**
- **Triển khai:**
  - Đọc chữ: VieSVTR dùng INT8 tĩnh, hiệu chỉnh bằng 250 dòng của tập phát triển MC-OCR.
  - Giọng nói: Zipformer dùng INT8 động, tắt arena và dùng lại vùng đệm.
- **Trước và sau:** mô hình đọc chữ 30,68 xuống 8,00 MB; giọng nói 101,45 xuống 30,04 MB.
- **Cái giá:** CER tăng 0,30 đến 0,46 điểm phần trăm; tốc độ phụ thuộc thiết bị.

### 3.3 KT2: Đọc nhiều dòng chữ cùng lúc (1 trang)
- **Vấn đề:** một hóa đơn có hàng chục dòng, chia 4 luồng cho từng dòng nhỏ tốn công phối hợp.
- **Ý tưởng:** đọc 4 dòng cùng lúc, mỗi dòng 1 luồng, trả kết quả theo thứ tự ban đầu.
- **Thuật toán: Chạy song song theo đơn vị công việc.**
- **Hình: Hai cách dùng bốn luồng cho tám dòng chữ.** *(đã có)*
- **Triển khai:** hàm `recognizeAll` trong `LocalReceiptOcrEngine.kt`.
- **Vì sao không gom lô có đệm:** làm đổi 55/1.441 dòng, ví dụ "19.200" thành "9.200".
- **Cái giá:** RAM tối đa tăng.

### 3.4 KT3: Trích xuất lai có mức tin cậy (1 trang)
- **Vấn đề:** hóa đơn có nhiều số tiền cạnh tranh nhau như tạm tính, giảm giá, tiền khách đưa.
- **Ý tưởng:** mô hình bố cục gán xác suất vai trò cho từng dòng, luật kết hợp với từ khóa để chọn giá trị và gán mức tin cậy.
- **Thuật toán: Trích xuất lai có mức tin cậy.**
- **Hình: Luồng đọc hóa đơn trước và sau tối ưu.** *(đã có)*
- **Triển khai:** `LocalReceiptKieEngine.kt`, hàm `_extractWithKieHybrid` trong `receipt_field_extractor.dart`.
- **Lưu ý khi viết:** phần này so "chỉ dùng luật" với "kết hợp". Hai app demo giống nhau ở KT3.
- **Cái giá:** từ khóa và luật phải viết riêng cho từng loại chứng từ.

### 3.5 KT4: Định tuyến và trả lời trên máy (1 trang)
- **Vấn đề:** nhiều câu hỏi lặp theo mẫu, câu trả lời đã có trong SQLite.
- **Ý tưởng:** dùng luật nhận dạng câu tra cứu và lệnh thu chi đơn giản; không chắc thì chuyển cho AI.
- **Thuật toán: Định tuyến có chốt an toàn cho lệnh ghi.**
- **Hình: Luồng xử lý câu hỏi trước và sau tối ưu.** *(đã có, dùng chung với 3.6)*
- **Triển khai:** `chat_routing_rules.dart`, `local_chat_router.dart`, `local_write_parser.dart`.
- **Ví dụ phạm vi:** trên máy có "Tháng này tôi chi bao nhiêu?"; cần AI có "tôi nợ An 40k", "Tại sao tháng này tôi chi nhiều?".
- **Cái giá:** chỉ hiểu một số dạng câu.

### 3.6 KT5: Gộp lượt gọi bằng cách đọc sẵn dữ liệu (0,75 trang)
- **Vấn đề:** AI phải hiểu câu, chọn công cụ, chờ dữ liệu rồi mới trả lời, mỗi bước một lượt gọi.
- **Ý tưởng:** đoán tối đa hai loại dữ liệu cần đọc, gửi kèm câu hỏi trong một lượt; rút gọn prompt.
- **Thuật toán: Gộp lượt gọi.**
- **Triển khai:** `prefetchChatFacts`, `_answerWithLlm`, `ai-api/index.ts`; prompt từ 3.177 xuống 1.791 ký tự.
- **Cái giá:** đoán thiếu thì phải quay về luồng nhiều lượt.

### 3.7 Tổng hợp trước và sau tối ưu (1 trang)
- **Bảng: Vị trí của năm kỹ thuật trong mã nguồn.** Cột: Mã, Tệp và hàm chính, Trước tối ưu, Sau tối ưu.
- Hai ứng dụng build từ cùng một mã nguồn, khác nhau ở mô hình, cách chạy và các cờ của trợ lý.
- "Trước tối ưu" là bản trước khi nén mô hình.

---

## CHƯƠNG 4: THỰC NGHIỆM VÀ ĐÁNH GIÁ KẾT QUẢ (6,5 trang)

### 4.1 Môi trường, dữ liệu và cách đo (1 trang)
- **Bảng: Thiết bị đo.** Redmi Note 11 (Snapdragon 680, RAM 4 GB, Android 13); POCO C40 (RAM 4 GB, Android 11); máy tính Core i5-7300U.
- **Bảng: Dữ liệu thực nghiệm.** MC-OCR 213 ảnh, UIT-MLReceipts 241 ảnh, 30 ảnh so trước sau, 2.500 câu tiếng nói, 30 câu nhóm ghi âm, 100 câu hỏi trợ lý.
- Bỏ lượt chạy đầu khi mới nạp mô hình; báo cáo p50 và p95; tỉ lệ đúng kèm khoảng tin cậy 95%.

### 4.2 Đọc hóa đơn: KT1, KT2, KT3 (2 trang)

**a) Chọn kiểu số cho mô hình đọc chữ (CH1)**
- **Bảng: Bốn biến thể của VieSVTR trên máy tính.** FP32, FP16, INT8 động, INT8 tĩnh.
- **Hình: Dung lượng và thời gian của bốn biến thể VieSVTR.** *(đã có)*
- Ý chính: INT8 động nhỏ nhất (7,83 MB) nhưng chậm hơn FP32; INT8 tĩnh nhanh nhất trên cả hai bộ.
- Trên POCO C40, 454 ảnh: p50 từ 13,83 xuống 4,91 giây; tổng tiền đúng 409/421 và 410/421. Viết thành đoạn văn, không làm bảng riêng.

**b) Cách chạy song song (CH2)**
- **Bảng: Các cách đọc nhiều dòng chữ, cùng mô hình INT8 tĩnh.**
- Ý chính: p50 từ 5,24 xuống 3,69 giây, đầu ra không đổi trên 30/30 ảnh, RAM tối đa từ 469 lên 497 MB.

**c) Trích xuất lai (CH3)**
- **Bảng: Độ đúng trích xuất khi chỉ dùng luật và khi kết hợp.**
- Ý chính trên bộ UIT: địa chỉ 42,0% lên 82,9%; tổng tiền 88,0% lên 92,9%, khoảng tin cậy còn chồng lên nhau.
- Mức tin cậy cao: 399/421 ảnh, đúng 394 ảnh.
- Trong 11 ảnh sai tổng tiền: 7 ảnh sai ở bước chọn dòng, 2 ảnh sai ở bước đọc chữ, 2 ảnh do nhãn sai.

### 4.3 Giọng nói: KT1 và giảm bộ nhớ (1 trang)
- **Bảng: Zipformer trên POCO C40, bộ 2.500 câu.** FP32, INT8, INT8 kèm giảm bộ nhớ.
- Ý chính: RAM trung bình 548,90 xuống 251,43 MB; thời gian 928,77 xuống 745,96 ms; WER 5,14% và 5,12%.
- Phần lớn mức giảm RAM đến từ tắt arena: 349 xuống 259 MB trên bộ thử 120 câu.
- Trên Redmi: thời gian 382 và 396 ms, không nhanh hơn; RAM trung bình 368 xuống 199 MB.
- Nguyên nhân thời gian không giảm trên Redmi: chỉ ghi là dự đoán, vì nhóm chưa đo riêng từng công đoạn.

### 4.4 Trợ lý: KT4 và KT5 (1 trang)
- **Bảng: Trợ lý trước và sau tối ưu, bộ 100 câu.**

| Chỉ số | Trước | Sau |
|---|---|---|
| Lượt gọi mô hình ngôn ngữ | 223 | 49 |
| Tổng token | 313.509 | 59.789 |
| Câu không cần gọi mạng | 7/100 | 58/100 |
| p95 của 100 câu | 17,1 giây | 10,9 giây |
| Câu trả lời đúng số liệu | 33/37 | 37/37 |
| Lệnh ghi bị định tuyến nhầm | 0/24 | 0/24 |

- **Hình: Phần giảm được nhờ KT4 và KT5.** *(đã có)*
- 30 câu suy luận và mơ hồ: 30/60 lên 42/60 điểm, người chấm `{{TV2 xác nhận}}`.

### 4.5 So sánh toàn ứng dụng (0,75 trang)
- **Bảng: So sánh hai phiên bản ứng dụng trên Redmi Note 11.**

| Chức năng | Chỉ số | Trước | Sau |
|---|---|---|---|
| Đọc hóa đơn, 30 ảnh | Thời gian p50 | 7,16 giây | 3,70 giây |
| | RAM tối đa | 434 MB | 458 MB |
| Giọng nói, 30 câu | Thời gian trung bình | 382 ms | 396 ms |
| | RAM trung bình | 368 MB | 199 MB |
| Trợ lý, 100 câu | Lượt gọi mô hình ngôn ngữ | 223 | 49 |
| Bộ cài | Mô hình đọc chữ và giọng nói | 132,1 MB | 38,0 MB |
| | Tệp APK | 220,9 MB | 129,0 MB |

- **Hình: Thời gian đọc từng hóa đơn trước và sau tối ưu.** *(đã có)*
- **Hình: Trang theo dõi số đo của hai ứng dụng khi chạy demo.** *(nhóm chụp)*

### 4.6 Đánh đổi và hạn chế (0,75 trang)
- **Bảng: Lợi ích và cái giá của từng kỹ thuật.**

| Kỹ thuật | Được gì | Mất gì | Hướng cải thiện |
|---|---|---|---|
| KT1 | Mô hình nhỏ hơn khoảng 70 đến 74% | CER tăng nhẹ; giọng nói không nhanh hơn trên Redmi | Đo từng công đoạn trên Redmi, thử INT8 tĩnh cho giọng nói |
| KT2 | p50 giảm khoảng 30% | RAM tối đa tăng 28 MB | Tự giảm số dòng đọc cùng lúc trên máy ít RAM |
| KT3 | Trích xuất tốt hơn hoặc bằng luật ở mọi trường | Phải viết luật cho từng loại chứng từ | Thêm ràng buộc số học khi chọn tổng tiền |
| KT4 | Trả lời câu tra cứu trong khoảng 20 ms | Chỉ hiểu một số dạng câu; ghi nợ vẫn cần mạng | Mở rộng luật từ câu hỏi thật |
| KT5 | 42 câu còn gọi AI giảm từ 92 xuống 49 lượt | Phụ thuộc việc đoán đúng dữ liệu cần đọc | Theo dõi tỉ lệ đoán thiếu |

- Hạn chế về đánh giá:
  - Luật đọc hóa đơn được hoàn thiện trên chính 454 ảnh đánh giá, cần kiểm chứng trên hóa đơn mới.
  - So sánh trước và sau mới làm trên một máy, với 30 ảnh và 30 câu của một người đọc.
  - KT4 và KT5 được đo cùng lúc, phần đóng góp riêng tính từ log.
  - Chưa đo điện năng.
  - Bước xác nhận trước khi lưu và lệnh trả nợ đã được sửa sau đợt đo, trạng thái: `{{đã thử trên điện thoại / chưa đo lại}}`.

---

## KẾT LUẬN (1 trang)

1. Tóm tắt việc đã làm và ba kết quả chính: thời gian đọc hóa đơn, RAM của giọng nói, lượt gọi AI của trợ lý.
2. Trả lời ngắn CH1 đến CH4, mỗi câu 1 đến 2 dòng.
3. Bài học: phải đo trên đúng mô hình và thiết bị; mỗi chức năng ưu tiên một mục tiêu (hóa đơn: thời gian, giọng nói: bộ nhớ, trợ lý: số lượt gọi).
4. Hướng phát triển: hóa đơn mới, nhiều thiết bị hơn, đo điện năng, nhận biết ảnh xoay sớm hơn, thêm luật cho câu ghi nợ.

---

## TÀI LIỆU THAM KHẢO (1,5 trang, 24 nguồn)

| Nhóm | Nguồn giữ lại |
|---|---|
| Tổng quan và nền tảng | Wang (khảo sát AI trên thiết bị), tài liệu Android về NNAPI, MLPerf Mobile |
| Nén mô hình | Jacob, Gholami, Deep Compression, MiniLM |
| Thực thi | AsyMo, Gherasim |
| Phối hợp và LLM | Neurosurgeon, FrugalGPT, Hybrid LLM, RouteLLM, LLMCompiler, LLMLingua |
| Trích xuất và độ tin cậy | Geifman, LayoutLM, Hemmer |
| Mô hình sử dụng | PP-OCRv6, VieSVTR, Zipformer, Silero VAD |
| Dữ liệu | MC-OCR, UIT-MLReceipts |

Mỗi nguồn trong danh sách phải được trích ít nhất một lần trong bài.

---

## PHỤ LỤC (1 trang)

- **Phụ lục A.** Trích mã KT2 (khoảng 8 dòng), có thể thêm nhánh trả lời trên máy của KT4.
- **Phụ lục B.** Cách cài và chạy hai ứng dụng demo cùng trang theo dõi.

---

## Danh sách hình và bảng

| Hình | Vị trí | Trạng thái |
|---|---|---|
| Kiến trúc tổng thể của ứng dụng Finmi | 2.4 | Vẽ mới |
| Quy trình xử lý đa tầng và vị trí của năm kỹ thuật | 3.1 | Đã có |
| Hai cách dùng bốn luồng cho tám dòng chữ | 3.3 | Đã có |
| Luồng đọc hóa đơn trước và sau tối ưu | 3.4 | Đã có |
| Luồng xử lý câu hỏi trước và sau tối ưu | 3.5 | Đã có |
| Dung lượng và thời gian của bốn biến thể VieSVTR | 4.2 | Đã có |
| Phần giảm được nhờ KT4 và KT5 | 4.4 | Đã có |
| Thời gian đọc từng hóa đơn trước và sau tối ưu | 4.5 | Đã có |
| Trang theo dõi số đo của hai ứng dụng khi chạy demo | 4.5 | Nhóm chụp |

| Bảng | Vị trí |
|---|---|
| Ràng buộc của thiết bị di động và chỉ số theo dõi | 1.2 |
| Phần kế thừa và phần nhóm thực hiện | 1.5 |
| So sánh các công trình tiêu biểu | 2.3 |
| Từ khảo sát đến lựa chọn kỹ thuật | 2.3 |
| Điểm nghẽn của ba chức năng trước tối ưu | 2.5 |
| Vị trí của năm kỹ thuật trong mã nguồn | 3.7 |
| Thiết bị đo | 4.1 |
| Dữ liệu thực nghiệm | 4.1 |
| Bốn biến thể của VieSVTR trên máy tính | 4.2 |
| Các cách đọc nhiều dòng chữ, cùng mô hình INT8 tĩnh | 4.2 |
| Độ đúng trích xuất khi chỉ dùng luật và khi kết hợp | 4.2 |
| Zipformer trên POCO C40, bộ 2.500 câu | 4.3 |
| Trợ lý trước và sau tối ưu, bộ 100 câu | 4.4 |
| So sánh hai phiên bản ứng dụng trên Redmi Note 11 | 4.5 |
| Lợi ích và cái giá của từng kỹ thuật | 4.6 |

## Việc nhóm cần làm

| Người | Việc | Ảnh hưởng |
|---|---|---|
| Cả nhóm | Duyệt khung và phân bổ trang | Bắt đầu viết |
| TV2 | Cho biết ai chấm 30 câu suy luận và mơ hồ | Mục 4.4 |
| TV4 | Thử lệnh trả nợ và bước xác nhận trên điện thoại | Mục 4.6 |
| TV4 | Chụp trang theo dõi khi cả hai cột đã có số | Mục 4.5 |
| TV1 | Báo nếu có sửa thêm nhãn trong bộ 454 ảnh | Mục 4.2, các số phải tính lại |
| Cả nhóm | Đánh số hình, bảng và cập nhật mục lục trong Word | Bước cuối |

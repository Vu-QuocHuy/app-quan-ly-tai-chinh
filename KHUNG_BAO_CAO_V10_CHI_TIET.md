# Khung chi tiết báo cáo (bản 3): Nghiên cứu các phương pháp tối ưu suy luận AI trên thiết bị di động

Nhóm 12. Môn Tối ưu phần mềm di động. Ngày 27/12/2026, chờ nhóm duyệt.

---

## A. Mạch lập luận của cả báo cáo

Toàn bộ báo cáo đi theo một ý xuyên suốt:

> **Chi phí của một tính năng AI = số lần suy luận × chi phí mỗi lần suy luận, với điều kiện kết quả vẫn đủ đúng.**

Chi phí ở đây gồm thời gian, RAM, dung lượng và tiền gọi dịch vụ. Muốn tối ưu thì có bốn cách tác động: giảm chi phí mỗi lần, tổ chức việc chạy tốt hơn, giữ chất lượng khi dùng mô hình nhỏ, giảm số lần gọi. Bốn cách này trở thành bốn nhóm giải pháp ở Chương 2, bốn câu hỏi nghiên cứu và cách sắp xếp năm kỹ thuật ở Chương 3.

| Bước | Câu hỏi cần trả lời | Kết luận dẫn sang bước sau |
|---|---|---|
| 1. Bài toán | AI trên điện thoại đang được dùng thế nào, bị giới hạn ở đâu? | Có hai kiểu triển khai: chạy trên máy và gọi qua mạng. Mỗi kiểu tốn kém ở một chỗ khác nhau |
| 2. Tác vụ đại diện | Cần thử nghiệm trên tác vụ nào để bao quát cả hai kiểu? | Đọc chữ trong ảnh, nhận dạng giọng nói, trợ lý hội thoại. Ba tác vụ có ba điểm nghẽn khác nhau |
| 3. Nghiên cứu | Các bài báo đã giải quyết bằng cách nào? | Bốn nhóm giải pháp, mỗi nhóm có điều kiện áp dụng riêng |
| 4. Lựa chọn | Kỹ thuật nào hợp với điện thoại phổ thông và với ba điểm nghẽn trên? | Sàng lọc còn năm kỹ thuật |
| 5. Triển khai | Áp dụng thế nào, khác bài báo ở đâu? | Hai phiên bản để so sánh |
| 6. Đánh giá | Cải thiện bao nhiêu, mất gì, có khớp với bài báo không? | Nhận xét và điều kiện nên dùng từng kỹ thuật |

**Ba tác vụ được chọn vì chúng đại diện cho ba dạng tải khác nhau:**

| Tác vụ | Kiểu triển khai | Dạng tải | Điểm nghẽn |
|---|---|---|---|
| Đọc chữ trong ảnh (OCR) | Trên máy | Nhiều suy luận nhỏ, độc lập (mỗi dòng chữ một lần) | **Thời gian CPU** |
| Nhận dạng giọng nói | Trên máy | Mô hình chuỗi gồm nhiều thành phần, giữ bộ nhớ giữa các lượt | **RAM và dung lượng** |
| Trợ lý hội thoại | Gọi mô hình ngôn ngữ lớn qua mạng | Ít lượt nhưng mỗi lượt đắt và chậm | **Số lượt gọi và token** |

Ứng dụng quản lý tài chính chỉ xuất hiện từ Chương 3, với vai trò nơi ghép ba tác vụ để đo trong điều kiện sử dụng thật.

---

## B. Quy ước và phân bổ trang

- Dùng file "Nhóm 12 - Báo cáo Tối ưu Phần Mềm.docx": giữ bìa và kiểu chữ, đổi khổ giấy sang A4. Tối đa 30 trang tính cả bìa.
- Hai phiên bản gọi là "Trước tối ưu" và "Sau tối ưu". Chú thích hình, bảng chưa đánh số.
- Số của tác giả bài báo ghi rõ là "tác giả công bố", tách khỏi số nhóm tự đo.
- Cuối mỗi chương có một đoạn 3 đến 4 dòng chốt ý và dẫn sang chương sau.
- Chỗ chưa có thông tin để trong dấu `{{...}}`.

| Chương | Tên trong file mẫu | Tên đề xuất | Số trang |
|---|---|---|---|
| | Bìa, mục lục, danh mục | Giữ nguyên | 4 |
| | Lời nói đầu | Giữ nguyên | 0,75 |
| 1 | Tổng quan đề tài | **Bài toán tối ưu suy luận AI trên thiết bị di động** | 3,5 |
| 2 | Cơ sở lý thuyết và kiến trúc hệ thống | **Nghiên cứu các giải pháp tối ưu hiện có** | 6 |
| 3 | Nghiên cứu và triển khai các phương pháp tối ưu | **Lựa chọn và triển khai các kỹ thuật tối ưu** | 7,5 |
| 4 | Thực nghiệm và đánh giá kết quả | **Thực nghiệm, so sánh và đánh giá** | 6 |
| | Kết luận | Giữ nguyên | 0,75 |
| | Tài liệu tham khảo | Giữ nguyên | 1,25 |
| | Phụ lục | Giữ nguyên, đặt nối tiếp trang tài liệu | 0,25 |
| | | **Tổng** | **30** |

---

## C. Nội dung chi tiết

## LỜI NÓI ĐẦU (0,75 trang)

1. AI đã thành một phần quen thuộc của ứng dụng di động, nhưng điện thoại có tài nguyên hạn chế.
2. Vấn đề đặt ra: làm sao để tính năng AI chạy nhanh và nhẹ hơn mà kết quả vẫn dùng được.
3. Cách làm của nhóm: phân tích bài toán, nghiên cứu các bài báo, sàng lọc kỹ thuật, triển khai trên ba tác vụ đại diện, đo trên điện thoại thật.
4. Bố cục bốn chương, mỗi chương một câu. Ký tên: Nhóm sinh viên thực hiện.

---

## CHƯƠNG 1: BÀI TOÁN TỐI ƯU SUY LUẬN AI TRÊN THIẾT BỊ DI ĐỘNG (3,5 trang)

### 1.1 Suy luận AI và hai kiểu triển khai (0,5 trang)
- Phân biệt huấn luyện và suy luận. Trên điện thoại, phần người dùng chờ đợi hằng ngày là suy luận.
- Kiểu 1, **chạy trên máy**: dữ liệu ở lại điện thoại, dùng được khi mất mạng, nhưng dùng CPU, RAM và dung lượng của máy.
- Kiểu 2, **gọi qua mạng**: dùng được mô hình lớn, nhưng có độ trễ mạng, chi phí theo lượt gọi, dữ liệu rời khỏi máy.
- Dẫn khảo sát của Wang và cộng sự cho định nghĩa mô hình trên thiết bị.

### 1.2 AI trong các ứng dụng di động hiện nay (0,75 trang)
- Mục này dùng số liệu khảo sát ứng dụng thật trên Google Play để thấy AI đang được dùng vào việc gì.
- **Bảng: Kết quả khảo sát AI trong ứng dụng Android.**

| Nội dung | Xu và cộng sự, WWW 2019 | Almeida và cộng sự, IMC 2021 |
|---|---|---|
| Phạm vi | 16.500 ứng dụng phổ biến | 16.653 ứng dụng (đợt tháng 4/2021) |
| Mức sử dụng | 211 ứng dụng có học sâu, tăng 27,1% trong ba tháng | 342 ứng dụng có mô hình trên máy; 524 ứng dụng gọi AI qua đám mây, gấp 2,33 lần đợt 2020 |
| Ảnh | Nhóm nhiều nhất, trong đó có nhận dạng chữ (11 ứng dụng) | Trên 89% số mô hình; nhận dạng chữ có 185 mô hình, đứng thứ tư trong nhóm ảnh |
| Âm thanh | Nhận dạng giọng nói (18 ứng dụng) | Nhận dạng giọng nói (2 mô hình) |
| Hội thoại | Chưa có mục riêng | Chatbot là một trong các nhóm dùng AI qua đám mây |
| Mức tối ưu | Khoảng 6% mô hình được lượng tử hóa | Khoảng 20% mô hình dùng trọng số INT8; không thấy dấu hiệu cắt tỉa |

- **Nhận xét 1:** cả hai kiểu triển khai cùng tồn tại và đều đang tăng.
- **Nhận xét 2:** phần lớn mô hình trong ứng dụng thật chưa được tối ưu. Đây là lý do đề tài có ý nghĩa thực tế.
- Nói rõ giới hạn: hai khảo sát có trước giai đoạn mô hình ngôn ngữ lớn phổ biến. Dẫn thêm MELTing point (MobiCom 2024): mô hình hội thoại chạy được trên máy cao cấp có RAM trên 6 GB, kèm hao pin và nóng máy.

### 1.3 Các hạn chế của thiết bị di động (0,5 trang)
- **Bảng: Hạn chế của thiết bị di động và ảnh hưởng tới suy luận AI.** Dòng: CPU nhân lớn nhân nhỏ, RAM, pin và nhiệt, dung lượng, phần cứng phân mảnh, kết nối mạng. Cột cuối là chỉ số đo tương ứng.
- Chọn mốc là điện thoại phổ thông RAM 4 GB, vì đây là nhóm máy chịu hạn chế rõ nhất.

### 1.4 Phát biểu bài toán tối ưu (0,75 trang)
- Công thức chung: **chi phí = số lần suy luận × chi phí mỗi lần**. Ràng buộc: độ đúng không giảm quá mức cho phép, lệnh ghi dữ liệu không bị xử lý nhầm.
- Với kiểu chạy trên máy, chi phí mỗi lần là thời gian CPU và RAM. Với kiểu gọi qua mạng, chi phí mỗi lần gồm thời gian chờ và token.
- **Hình: Nơi phát sinh chi phí của hai kiểu triển khai AI.** *(vẽ mới)*
- Đây là bài toán nhiều mục tiêu, cải thiện chỉ số này có thể làm chỉ số khác kém đi. Báo cáo vì vậy đánh giá từng chỉ số riêng.

### 1.5 Ba tác vụ đại diện (0,75 trang)
- Bốn tiêu chí chọn: có mặt trong ứng dụng thực tế; phủ đủ hai kiểu triển khai; có điểm nghẽn khác nhau; đo được bằng dữ liệu tiếng Việt và chỉ số rõ ràng.
- **Bảng: Ba tác vụ đại diện và dạng tải.** Lấy từ bảng ở phần A, thêm cột "Dấu hiệu sử dụng trong thực tế".
- Lập luận: nếu chỉ chọn các tác vụ ảnh thì gần như chỉ gặp điểm nghẽn thời gian CPU. Thêm giọng nói để xét RAM của mô hình chuỗi, thêm trợ lý để xét kiểu gọi qua mạng.
- Nói thẳng: đây không phải ba tác vụ nhiều nhất trong khảo sát (chỉnh ảnh và nhận dạng vật thể nhiều hơn). Nhóm chọn theo tính đại diện của dạng tải.

### 1.6 Câu hỏi nghiên cứu và phạm vi (0,25 trang)

| Mã | Câu hỏi | Nhóm giải pháp |
|---|---|---|
| CH1 | Nén mô hình thay đổi dung lượng, tốc độ, RAM và độ đúng ra sao? Mô hình nhỏ hơn có luôn nhanh hơn không? | Giảm chi phí mỗi lần |
| CH2 | Nên tổ chức nhiều suy luận nhỏ trên CPU di động thế nào? | Tổ chức thực thi |
| CH3 | Mô hình nhỏ cần thêm gì để kết quả đủ tin cậy? | Giữ chất lượng |
| CH4 | Giảm được bao nhiêu lượt gọi mô hình ngôn ngữ lớn mà câu trả lời vẫn đúng số liệu? | Giảm số lần gọi |

- Phạm vi: Android, CPU, dữ liệu tiếng Việt. Nhóm không đề xuất thuật toán mới.
- **Câu dẫn sang Chương 2:** bốn câu hỏi ứng với bốn cách tác động vào công thức chi phí, Chương 2 tìm lời giải đã có cho từng cách.

---

## CHƯƠNG 2: NGHIÊN CỨU CÁC GIẢI PHÁP TỐI ƯU HIỆN CÓ (6 trang)

Mỗi bài báo chính trình bày theo cùng thứ tự: **bài toán, ý tưởng, cách hoạt động, kết quả tác giả công bố, giới hạn trên điện thoại phổ thông**. Chương này chưa nói tới ứng dụng của nhóm.

### 2.1 Bốn nhóm giải pháp (0,5 trang)
- Suy ra từ công thức ở mục 1.4: giảm chi phí mỗi lần, tổ chức thực thi, giữ chất lượng, giảm số lần gọi.
- Giới thiệu ngắn ONNX Runtime và các chỉ số p50, p95, CER, WER, token để người đọc theo dõi được số liệu.

### 2.2 Nhóm 1: Giảm chi phí mỗi lần suy luận bằng nén mô hình (1,5 trang)
- **Lượng tử hóa (Jacob và cộng sự):** công thức r = S(q − Z), kèm một ví dụ số nhỏ. Trọng số nhỏ hơn bốn lần về lý thuyết; phép nhân ma trận dùng số nguyên.
- **Tĩnh và động (khảo sát của Gholami và cộng sự).** **Bảng: So sánh lượng tử hóa tĩnh và động.**
- **Cắt tỉa (Deep Compression):** tác giả công bố nhỏ hơn 35 đến 49 lần; cần huấn luyện lại và thư viện hỗ trợ ma trận thưa.
- **Chưng cất (MiniLM) và kiến trúc gọn (PP-OCR, Zipformer):** cần dữ liệu huấn luyện, hoặc chọn mô hình nhỏ ngay từ đầu.
- Câu hỏi còn mở: các số liệu phần lớn đo trên mô hình phân loại ảnh và tiếng Anh, chưa rõ với mô hình tiếng Việt có dấu.

### 2.3 Nhóm 2: Tổ chức thực thi trên phần cứng di động (1,25 trang)
- **Chia luồng (AsyMo):** thêm nhân không tăng tốc tương ứng vì chia việc chưa hợp lý và tải không đều. Tác giả công bố hiệu năng tăng tới 46% và 97% tùy loại mô hình. Giới hạn: phải sửa thư viện.
- Đối chiếu Almeida và cộng sự: số luồng tốt nhất là 2 hoặc 4 tùy máy, dùng 8 luồng làm hiệu năng giảm rõ.
- **Bộ tăng tốc:** Almeida và cộng sự đo NNAPI trung bình chỉ nhanh bằng 0,49 lần CPU, trong khi thư viện riêng của hãng chip cho DSP nhanh gấp 5,72 lần. Gherasim và García Sánchez cũng kết luận phải đo từng tổ hợp. Lợi ích lớn nhưng gắn với từng dòng chip.
- **Quản lý bộ nhớ:** vùng nhớ arena của ONNX Runtime giữ lại bộ nhớ đã cấp để dùng cho lượt sau, đổi RAM lấy thời gian cấp phát.
- **Gom lô:** gộp nhiều đầu vào vào một lần chạy, phải chèn phần đệm khi kích thước khác nhau.

### 2.4 Nhóm 3: Giữ chất lượng khi dùng mô hình nhỏ (0,75 trang)
- **LayoutLM:** thêm vị trí chữ vào mô hình; tác giả công bố điểm hiểu hóa đơn từ 94,02 lên 95,24.
- **Phân loại chọn lọc (Geifman và El-Yaniv):** cho phép mô hình từ chối mẫu không chắc; tác giả công bố lỗi top-5 còn 2% khi trả lời gần 60% số ảnh. Giải thích độ phủ.
- Ý nghĩa với bài toán tối ưu: biết khi nào kết quả dễ sai thì mới yên tâm dùng mô hình nhỏ trên máy thay cho mô hình lớn.

### 2.5 Nhóm 4: Giảm số lần gọi mô hình lớn (1,5 trang)
- **Chia theo mạng nơ-ron (Neurosurgeon):** độ trễ giảm trung bình 3,1 lần; phải kiểm soát mô hình ở cả hai đầu.
- **Chia theo yêu cầu (FrugalGPT, Hybrid LLM):** dùng mô hình rẻ trước, hoặc đoán độ khó để chọn mô hình. Tác giả công bố giảm chi phí tới 98% và giảm tới 40% lượt gọi mô hình lớn. Giới hạn: cần dữ liệu để học bộ định tuyến, chưa xét thao tác ghi dữ liệu.
- **Gộp lượt gọi (LLMCompiler):** nhanh hơn tới 3,7 lần so với gọi công cụ tuần tự.
- **Rút gọn prompt (LLMLingua):** nén tới 20 lần; có thể làm mất quy tắc quan trọng.
- **Chạy mô hình ngôn ngữ trên máy (MELTing point):** kết quả phụ thuộc nhiều vào RAM và làm nóng máy.

### 2.6 So sánh và nhận xét chung (0,5 trang)
- **Bảng: So sánh các giải pháp hiện có.** Cột: Giải pháp, Tác động vào đâu, Kết quả tác giả công bố, Yêu cầu khi áp dụng. Khoảng 9 dòng.
- Ba nhận xét làm cơ sở cho Chương 3:
  1. Mỗi giải pháp chỉ tác động vào một phần của công thức chi phí, nên phải chọn theo điểm nghẽn.
  2. Kết quả công bố gắn với mô hình và phần cứng cụ thể, phải đo lại.
  3. Nhiều giải pháp cần sửa thư viện, dữ liệu gán nhãn hoặc phần cứng riêng, khó dùng ngay cho một nhóm phát triển nhỏ.

---

## CHƯƠNG 3: LỰA CHỌN VÀ TRIỂN KHAI CÁC KỸ THUẬT TỐI ƯU (7,5 trang)

### 3.1 Sàng lọc và lựa chọn kỹ thuật (1,25 trang)
- Hai bước sàng lọc:
  1. **Khả thi:** chạy được trên điện thoại RAM 4 GB bằng CPU, không phải sửa thư viện, không cần tập dữ liệu gán nhãn lớn.
  2. **Đúng điểm nghẽn:** giải quyết được thời gian CPU, RAM hoặc số lượt gọi, và đo được trước, sau.
- **Hình: Quá trình sàng lọc từ các giải pháp hiện có đến năm kỹ thuật.** *(vẽ mới)*
- **Bảng: Kết quả sàng lọc các kỹ thuật.**

| Kỹ thuật | Quyết định | Lý do |
|---|---|---|
| Lượng tử hóa sau huấn luyện | **KT1** | Giảm dung lượng rõ, chạy trên CPU phổ thông |
| Quản lý bộ nhớ khi suy luận | **KT1** (phần giọng nói) | RAM là điểm nghẽn của mô hình chuỗi, chỉ cần đổi cấu hình |
| Song song ở mức ứng dụng | **KT2** | Lấy nhận định của AsyMo, không phải sửa thư viện |
| Dùng vị trí chữ kết hợp luật, có mức tin cậy | **KT3** | Bù chất lượng cho mô hình nhỏ, giữ dữ liệu trên máy |
| Định tuyến theo yêu cầu | **KT4** | Bỏ hẳn lượt gọi mạng cho câu đơn giản |
| Gộp lượt gọi, rút gọn prompt | **KT5** | Giảm chi phí cho những câu vẫn phải gọi mạng |
| Gom lô có đệm | Thử rồi loại | Đổi kết quả 55/1.441 dòng chữ |
| Cắt tỉa | Không chọn | Cần huấn luyện lại và hỗ trợ ma trận thưa |
| NPU, DSP | Không chọn | Phải tích hợp riêng cho từng hãng chip |
| Cắt mạng giữa máy và đám mây | Không chọn | Không can thiệp được vào mô hình gọi qua API |
| Mô hình ngôn ngữ lớn trên máy | Không chọn | Không phù hợp với máy RAM 4 GB |

- Năm kỹ thuật bổ sung cho nhau: KT1 và KT2 giảm thời gian, RAM trên máy; KT3 giữ chất lượng; KT4 và KT5 giảm số lượt gọi mạng.

### 3.2 Môi trường triển khai (0,5 trang)
- Để đo trong điều kiện sử dụng thật, ba tác vụ cần nằm trong một ứng dụng. Quản lý chi tiêu là bối cảnh phù hợp: chụp hóa đơn, nói khoản chi, hỏi về chi tiêu; dữ liệu cá nhân nên có lý do xử lý trên máy.
- Giới thiệu Finmi trong một đoạn: Flutter, SQLite, ONNX Runtime 1.20.0 cho mô hình trên máy; trợ lý gọi GPT qua máy chủ trung gian.
- **Hình: Quy trình xử lý đa tầng và vị trí của năm kỹ thuật.** *(đã có)*

Mục 3.3 đến 3.7 theo cùng mẫu: **điểm nghẽn, cách giải quyết, thuật toán, triển khai, khác gì so với bài báo, cái giá**.

### 3.3 KT1: Lượng tử hóa INT8 và quản lý bộ nhớ (1,25 trang)
- **Điểm nghẽn:** ba tệp mô hình giọng nói 101,45 MB, mô hình đọc chữ 30,68 MB; RAM trung bình khi nhận dạng giọng nói 368 MB trên máy RAM 4 GB.
- **Cách giải quyết:** xuất FP32, FP16, INT8 động, INT8 tĩnh rồi chọn bằng số đo. Giọng nói còn tắt arena và dùng lại vùng đệm.
- **Thuật toán: Chọn biến thể lượng tử hóa.**
- **Triển khai:** VieSVTR dùng INT8 tĩnh, hiệu chỉnh bằng 250 dòng; Zipformer dùng INT8 động.
- **Khác bài báo:** Jacob và cộng sự mô phỏng lượng tử hóa khi huấn luyện, nhóm lượng tử hóa sau huấn luyện.
- **Cái giá:** CER tăng 0,30 đến 0,46 điểm phần trăm.

### 3.4 KT2: Đọc nhiều dòng chữ cùng lúc (1 trang)
- **Điểm nghẽn:** đọc chữ chiếm khoảng 90% thời gian; từ 1 lên 4 luồng cho mỗi dòng chỉ nhanh hơn 2,4 lần.
- **Cách giải quyết:** 4 dòng cùng lúc, mỗi dòng 1 luồng, giữ đúng thứ tự.
- **Thuật toán: Chạy song song theo đơn vị công việc.**
- **Hình: Hai cách dùng bốn luồng cho tám dòng chữ.** *(đã có)*
- **Phương án thử rồi loại:** gom lô có đệm, ví dụ "19.200" bị đọc thành "9.200".
- **Khác bài báo:** AsyMo điều phối bên trong thư viện, nhóm đổi cách giao việc ở ứng dụng.
- **Cái giá:** RAM tối đa tăng 28 MB.

### 3.5 KT3: Trích xuất lai có mức tin cậy (1 trang)
- **Điểm nghẽn:** đọc đúng chữ vẫn có thể chọn nhầm số, vì hóa đơn có tạm tính, giảm giá, tiền khách đưa.
- **Cách giải quyết:** mô hình bố cục nhỏ cho xác suất vai trò của từng dòng, luật chọn giá trị và gán mức tin cậy.
- **Thuật toán: Trích xuất lai có mức tin cậy.**
- **Hình: Luồng đọc hóa đơn trước và sau tối ưu.** *(đã có)*
- **Khác bài báo:** mô hình nhỏ hơn LayoutLM và có luật hỗ trợ; mức tin cậy không kèm cam kết xác suất như phân loại chọn lọc.
- **Cái giá:** luật phải viết riêng cho từng loại chứng từ.
- Ghi rõ: KT3 nhắm vào chất lượng, không làm giảm thời gian. Hai ứng dụng demo dùng chung KT3.

### 3.6 KT4: Trả lời trên máy trước, cần mới gọi mạng (1 trang)
- **Điểm nghẽn:** câu tra cứu đơn giản cũng gọi mô hình ba lượt, dù dữ liệu có sẵn trên máy.
- **Cách giải quyết:** luật nhận dạng câu tra cứu và lệnh thu chi đơn giản; không chắc thì chuyển lên mạng.
- **Thuật toán: Định tuyến có chốt an toàn cho lệnh ghi.**
- **Hình: Luồng xử lý câu hỏi trước và sau tối ưu.** *(đã có, dùng chung với 3.7)*
- **Khác bài báo:** tầng rẻ là truy vấn SQLite thay cho mô hình nhỏ; bộ định tuyến là luật vì chưa có dữ liệu gán nhãn.
- **Cái giá:** chỉ hiểu một số dạng câu.

### 3.7 KT5: Gộp lượt gọi bằng cách đọc sẵn dữ liệu (0,75 trang)
- **Điểm nghẽn:** những câu cần phân tích vẫn đi qua nhiều lượt gọi nối tiếp.
- **Cách giải quyết:** đoán tối đa hai loại dữ liệu cần đọc, gửi kèm câu hỏi trong một lượt; prompt từ 3.177 xuống 1.791 ký tự.
- **Thuật toán: Gộp lượt gọi.**
- **Khác bài báo:** LLMCompiler để mô hình lập kế hoạch, nhóm đoán bằng từ khóa; LLMLingua nén bằng mô hình, nhóm rút gọn bằng tay.
- **Cái giá:** đoán thiếu thì quay về luồng nhiều lượt.

### 3.8 Tổng hợp hai phiên bản (0,75 trang)
- **Bảng: Khác biệt giữa hai phiên bản và vị trí trong mã nguồn.** Cột: Mã, Trước tối ưu, Sau tối ưu, Tệp và hàm chính.
- Hai phiên bản build từ cùng mã nguồn, cài song song trên một điện thoại.

---

## CHƯƠNG 4: THỰC NGHIỆM, SO SÁNH VÀ ĐÁNH GIÁ (6 trang)

### 4.1 Thiết kế thực nghiệm (0,75 trang)
- **Bảng: Thiết bị và dữ liệu thực nghiệm.** Redmi Note 11, POCO C40, máy tính Core i5-7300U; MC-OCR 213 ảnh, UIT-MLReceipts 241 ảnh, 30 ảnh so trước sau, 2.500 câu tiếng nói, 30 câu nhóm ghi âm, 100 câu hỏi.
- Hai mức đo: riêng từng kỹ thuật và toàn chức năng trên điện thoại. Bỏ lượt chạy đầu, báo cáo p50 và p95.

### 4.2 Đọc chữ trong ảnh: điểm nghẽn thời gian CPU (1,75 trang)
**a) Nén mô hình (KT1)**
- **Bảng: Bốn biến thể của VieSVTR trên máy tính.** INT8 động nhỏ nhất (7,83 MB) nhưng chậm hơn FP32; INT8 tĩnh (8,00 MB) nhanh nhất trên cả hai bộ.
- POCO C40, 454 ảnh: p50 từ 13,83 xuống 4,91 giây; tổng tiền đúng 409/421 và 410/421. Viết thành đoạn văn.

**b) Tổ chức thực thi (KT2)**
- **Bảng: Các cách đọc nhiều dòng chữ, cùng mô hình INT8 tĩnh.** p50 từ 5,24 xuống 3,69 giây, đầu ra không đổi trên 30/30 ảnh, RAM tối đa từ 469 lên 497 MB.

**c) Giữ chất lượng (KT3)**
- **Bảng: Độ đúng trích xuất khi chỉ dùng luật và khi kết hợp.** Bộ UIT: địa chỉ từ 42,0% lên 82,9%; tổng tiền từ 88,0% lên 92,9%, khoảng tin cậy còn chồng lên nhau.
- Mức tin cậy cao: 399/421 ảnh, đúng 394 ảnh. Phân tích 11 ảnh sai: 7 ảnh sai ở bước chọn dòng, 2 ảnh sai ở bước đọc chữ, 2 ảnh do nhãn sai.
- **Nhận xét, trả lời CH2 và CH3.**

### 4.3 Nhận dạng giọng nói: điểm nghẽn RAM (0,75 trang)
- **Hình: Dung lượng, RAM và thời gian nhận dạng giọng nói trên POCO C40.** *(đã có, thay cho bảng)*
- 2.500 câu: RAM trung bình từ 548,90 xuống 251,43 MB; thời gian từ 928,77 xuống 745,96 ms; WER 5,14% và 5,12%.
- Phần lớn mức giảm RAM đến từ tắt arena (349 xuống 259 MB trên bộ thử 120 câu).
- Redmi Note 11: RAM trung bình từ 368 xuống 199 MB, thời gian 382 và 396 ms, tức không nhanh hơn.
- **Nhận xét, trả lời CH1** (gộp kết quả ở 4.2a).

### 4.4 Trợ lý hội thoại: điểm nghẽn số lượt gọi (0,75 trang)
- **Bảng: Trợ lý trước và sau tối ưu, bộ 100 câu.** Lượt gọi 223 xuống 49; token 313.509 xuống 59.789; câu không cần mạng 7 lên 58; p95 từ 17,1 xuống 10,9 giây; đúng số liệu 33/37 lên 37/37; lệnh ghi định tuyến nhầm 0/24 ở cả hai bản.
- **Hình: Phần giảm được nhờ KT4 và KT5.** *(đã có)*
- 30 câu suy luận và mơ hồ: từ 30/60 lên 42/60 điểm, người chấm `{{TV2 xác nhận}}`.
- **Nhận xét, trả lời CH4.**

### 4.5 So sánh tổng hợp (1,25 trang)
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
- **Bảng: Đối chiếu kết quả của nhóm với các bài báo.** Bảng này khép lại mạch từ Chương 2. Ghi rõ điều kiện đo khác nhau nên chỉ đối chiếu xu hướng.

| Bài báo nói gì | Nhóm quan sát được | Nhận xét |
|---|---|---|
| INT8 nhỏ hơn FP32 bốn lần về lý thuyết | Đọc chữ nhỏ hơn 3,8 lần, giọng nói 3,4 lần | Gần mức lý thuyết |
| Kiểu lượng tử hóa phù hợp phải tìm bằng cách đo | INT8 động làm VieSVTR chậm hơn trên máy tính, nhưng Zipformer nhanh hơn trên POCO C40 | Cùng nhận định |
| Thêm luồng không tăng tốc tương ứng | 4 luồng chỉ nhanh hơn 1 luồng 2,4 lần; chia theo dòng giảm thêm 30% p50 | Cùng nhận định |
| Từ chối mẫu khó để giảm lỗi | Nhóm tin cậy cao gồm 94,8% số ảnh, đúng 98,7% | Cùng xu hướng |
| Hybrid LLM giảm tới 40% lượt gọi mô hình lớn | Giảm 78,0% lượt gọi | Cao hơn vì miền câu hỏi hẹp, dữ liệu có sẵn trên máy |
| LLMCompiler nhanh hơn tới 3,7 lần | Câu suy luận: trung vị từ 15,2 xuống 7,7 giây, khoảng 2 lần | Cùng xu hướng |

- Demo, một đoạn: hai bản chạy cùng thao tác, trang theo dõi hiện thời gian và RAM. **Hình: Trang theo dõi số đo của hai phiên bản khi chạy demo.** *(nhóm chụp)*

### 4.6 Đánh đổi, điều kiện áp dụng và hạn chế (0,75 trang)
- **Bảng: Đánh đổi và điều kiện áp dụng của từng kỹ thuật.**

| Kỹ thuật | Được gì | Mất gì | Nên dùng khi |
|---|---|---|---|
| KT1 | Mô hình nhỏ hơn khoảng 70 đến 74%, giọng nói giảm RAM | CER tăng nhẹ, tốc độ tùy máy | Cần giảm bộ cài hoặc RAM, có tập đánh giá |
| KT2 | p50 giảm khoảng 30% | RAM tối đa tăng 28 MB | Có nhiều suy luận nhỏ, độc lập |
| KT3 | Tốt hơn hoặc bằng luật ở mọi trường | Viết luật cho từng loại chứng từ | Cần lấy vài trường cố định, có người xác nhận |
| KT4 | Câu tra cứu trả lời trong khoảng 20 ms | Chỉ hiểu một số dạng câu | Câu hỏi lặp theo mẫu, dữ liệu trên máy |
| KT5 | 42 câu còn gọi mạng giảm từ 92 xuống 49 lượt | Phụ thuộc việc đoán đúng dữ liệu | Đoán được dữ liệu cần đọc |

- Hạn chế: luật được hoàn thiện trên chính 454 ảnh đánh giá; so sánh hai phiên bản mới làm trên một máy với mẫu nhỏ; KT4 và KT5 đo cùng lúc; chưa đo điện năng; chưa rõ nguyên nhân giọng nói không nhanh hơn trên Redmi; lệnh trả nợ và bước xác nhận `{{TV4 xác nhận đã thử trên điện thoại}}`.

---

## KẾT LUẬN (0,75 trang)

1. Quay lại công thức chi phí: mỗi điểm nghẽn cần một cách tác động khác nhau. Thời gian CPU dùng KT1 và KT2, RAM dùng KT1, số lượt gọi dùng KT4 và KT5, chất lượng nhờ KT3.
2. Kết quả chính và câu trả lời ngắn cho CH1 đến CH4.
3. Bài học: không có một kỹ thuật tốt cho mọi trường hợp; phải tìm đúng điểm nghẽn và đo trên thiết bị thật.
4. Hướng phát triển: thêm thiết bị và hóa đơn mới, đo điện năng, thử NPU, tự điều chỉnh số dòng đọc cùng lúc theo RAM còn trống.

---

## TÀI LIỆU THAM KHẢO (1,25 trang, 25 nguồn)

| Nhóm | Nguồn |
|---|---|
| Hiện trạng AI trên di động (4) | Wang 2025; **Xu 2019 (mới)**; **Almeida 2021 (mới)**; **MELTing point 2024 (mới)** |
| Bài báo chính về giải pháp (9) | Jacob; Gholami; AsyMo; LayoutLM; Geifman; FrugalGPT; Hybrid LLM; LLMCompiler; LLMLingua |
| Bài báo bổ trợ (4) | Gherasim; Deep Compression; MiniLM; Neurosurgeon |
| Mô hình sử dụng (4) | PP-OCRv6; VieSVTR; Zipformer; Silero VAD |
| Dữ liệu (2) | MC-OCR; UIT-MLReceipts |
| Tài liệu kỹ thuật (2) | Android (NNAPI); ONNX Runtime (arena, số luồng), cần bổ sung |

Ba nguồn mới:
- M. Xu và cộng sự. A First Look at Deep Learning Apps on Smartphones. WWW 2019, arXiv:1812.05448.
- M. Almeida và cộng sự. Smart at what cost? Characterising Mobile Deep Neural Networks in the wild. IMC 2021, arXiv:2109.13963.
- S. Laskaridis và cộng sự. MELTing point: Mobile Evaluation of Language Transformers. MobiCom 2024, arXiv:2403.12844.

## PHỤ LỤC (0,25 trang)

- Cách cài và chạy hai phiên bản cùng trang theo dõi (4 đến 5 dòng).

---

## D. Danh sách hình và bảng

| Hình (10) | Vị trí | Trạng thái |
|---|---|---|
| Nơi phát sinh chi phí của hai kiểu triển khai AI | 1.4 | Vẽ mới |
| Quá trình sàng lọc từ các giải pháp hiện có đến năm kỹ thuật | 3.1 | Vẽ mới |
| Quy trình xử lý đa tầng và vị trí của năm kỹ thuật | 3.2 | Đã có |
| Hai cách dùng bốn luồng cho tám dòng chữ | 3.4 | Đã có |
| Luồng đọc hóa đơn trước và sau tối ưu | 3.5 | Đã có |
| Luồng xử lý câu hỏi trước và sau tối ưu | 3.6 | Đã có |
| Dung lượng, RAM và thời gian nhận dạng giọng nói trên POCO C40 | 4.3 | Đã có |
| Phần giảm được nhờ KT4 và KT5 | 4.4 | Đã có |
| Thời gian đọc từng hóa đơn trước và sau tối ưu | 4.5 | Đã có |
| Trang theo dõi số đo của hai phiên bản khi chạy demo | 4.5 | Nhóm chụp |

| Bảng (15) | Vị trí |
|---|---|
| Kết quả khảo sát AI trong ứng dụng Android | 1.2 |
| Hạn chế của thiết bị di động và ảnh hưởng tới suy luận AI | 1.3 |
| Ba tác vụ đại diện và dạng tải | 1.5 |
| So sánh lượng tử hóa tĩnh và động | 2.2 |
| So sánh các giải pháp hiện có | 2.6 |
| Kết quả sàng lọc các kỹ thuật | 3.1 |
| Khác biệt giữa hai phiên bản và vị trí trong mã nguồn | 3.8 |
| Thiết bị và dữ liệu thực nghiệm | 4.1 |
| Bốn biến thể của VieSVTR trên máy tính | 4.2 |
| Các cách đọc nhiều dòng chữ, cùng mô hình INT8 tĩnh | 4.2 |
| Độ đúng trích xuất khi chỉ dùng luật và khi kết hợp | 4.2 |
| Trợ lý trước và sau tối ưu, bộ 100 câu | 4.4 |
| Tổng hợp mức cải thiện trên Redmi Note 11 | 4.5 |
| Đối chiếu kết quả của nhóm với các bài báo | 4.5 |
| Đánh đổi và điều kiện áp dụng của từng kỹ thuật | 4.6 |

## E. Việc cần làm

| Người | Việc | Dùng cho |
|---|---|---|
| Cả nhóm | Duyệt khung và tên chương mới | Bắt đầu viết |
| Người viết | Đọc lại bản gốc của các bài báo chính trước khi viết | Chương 1 và 2 |
| TV2 | Cho biết ai chấm 30 câu suy luận và mơ hồ | Mục 4.4 |
| TV4 | Chụp trang theo dõi khi cả hai cột đã có số | Mục 4.5 |
| TV4 | Thử lệnh trả nợ và bước xác nhận trên điện thoại | Mục 4.6 |
| TV1 | Báo nếu có sửa thêm nhãn trong bộ 454 ảnh | Mục 4.2 |
| Cả nhóm | Đánh số hình, bảng và cập nhật mục lục trong Word | Bước cuối |

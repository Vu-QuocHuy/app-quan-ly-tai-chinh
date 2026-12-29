# LỜI NÓI ĐẦU

Các tính năng AI như OCR (nhận dạng ký tự quang học), nhận dạng giọng nói (STT) hay hỏi đáp bằng ngôn ngữ tự nhiên đã trở nên quen thuộc trên các ứng dụng di động hiện đại. Người dùng ngày càng kỳ vọng những tính năng này phản hồi nhanh, hoạt động ổn định và bảo vệ dữ liệu cá nhân ngay trên chiếc điện thoại hằng ngày. Tuy nhiên, phần lớn thiết bị phổ thông chỉ có CPU công suất vừa phải, dung lượng RAM hạn hẹp và nguồn pin phải chia sẻ cho toàn bộ hệ điều hành. Nếu đẩy toàn bộ việc xử lý lên máy chủ đám mây để giảm tải cho thiết bị, ứng dụng lại phụ thuộc vào kết nối mạng, phát sinh chi phí vận hành theo từng lượt gọi API và buộc dữ liệu nhạy cảm phải rời khỏi máy.

Từ mâu thuẫn đó, bài toán thực tiễn đặt ra cho người phát triển phần mềm di động là làm sao để các tính năng AI chạy nhanh và nhẹ hơn mà kết quả đầu ra vẫn đủ tin cậy cho nghiệp vụ thực tế. Để giải quyết vấn đề một cách có hệ thống, nhóm tiếp cận theo trình tự từ phân tích bản chất chi phí suy luận, khảo sát các công trình nghiên cứu đã công bố đến sàng lọc những kỹ thuật khả thi với phần cứng phổ thông. Năm kỹ thuật được lựa chọn sau đó được tích hợp vào một ứng dụng quản lý chi tiêu cá nhân tiếng Việt hội tụ đủ ba tác vụ đại diện, cho phép đóng gói hai phiên bản đối chứng trực tiếp và đo đạc khách quan trên điện thoại Android thật.

Nội dung báo cáo được tổ chức thành bốn chương có mạch lập luận liên kết chặt chẽ. Chương 1 làm rõ hai mô hình triển khai suy luận AI, phân tích các giới hạn tài nguyên trên thiết bị di động, phát biểu bài toán tối ưu và lý giải cơ sở chọn ba tác vụ đại diện cùng bốn câu hỏi nghiên cứu. Chương 2 tổng quan bốn nhóm giải pháp tối ưu trong các bài báo khoa học hiện có, chỉ ra điều kiện áp dụng cũng như giới hạn của từng phương pháp trên điện thoại phổ thông. Chương 3 trình bày quy trình sàng lọc, kiến trúc phối hợp đa tầng, cách triển khai năm kỹ thuật tối ưu trong mã nguồn và thiết kế hai phiên bản ứng dụng đối chứng. Cuối cùng, Chương 4 báo cáo kết quả thực nghiệm chi tiết trên thiết bị thật, phân tích các đánh đổi kỹ thuật và thảo luận những hạn chế của đề tài.

Nhóm sinh viên thực hiện

# CHƯƠNG 1: BÀI TOÁN TỐI ƯU SUY LUẬN AI TRÊN THIẾT BỊ DI ĐỘNG

## 1.1 Suy luận AI và hai kiểu triển khai

Trong vòng đời của một hệ thống học máy, quá trình xây dựng và vận hành mô hình được tách thành hai giai đoạn có bản chất tài nguyên rất khác nhau: huấn luyện (training) và suy luận (inference). Huấn luyện là giai đoạn tối ưu hóa tham số mô hình trên tập dữ liệu lớn; bước này tiêu tốn nhiều năng lực tính toán nhưng thường chỉ chạy định kỳ trên máy chủ chuyên dụng trước khi phát hành phần mềm. Ngược lại, suy luận là quá trình đưa dữ liệu mới phát sinh của người dùng qua mô hình đã huấn luyện để nhận kết quả dự đoán, chẳng hạn trích xuất thông tin từ một ảnh hóa đơn vừa chụp hoặc giải mã một câu lệnh thoại. Trên ứng dụng di động, suy luận diễn ra lặp đi lặp lại theo từng thao tác tương tác, nên quyết định trực tiếp độ trễ phản hồi, mức tiêu thụ tài nguyên máy và chi phí duy trì dịch vụ.

Qua tổng hợp các khảo sát gần đây về trí tuệ nhân tạo tại biên (Edge AI) của Wang và cộng sự, các ứng dụng di động hiện tổ chức suy luận theo hai kiểu triển khai chính: chạy trực tiếp trên thiết bị (on-device) và gọi dịch vụ qua đám mây (cloud-based). Với kiểu chạy trên máy, tệp mô hình được đóng gói hoặc tải sẵn về điện thoại nên dữ liệu cá nhân được giữ lại tại chỗ và tính năng vẫn hoạt động bình thường khi ngoại tuyến. Đổi lại, tiến trình suy luận phải cạnh tranh trực tiếp CPU, RAM và dung lượng lưu trữ hạn chế của thiết bị. Với kiểu gọi qua mạng, ứng dụng gửi đầu vào qua API lên máy chủ từ xa để khai thác các mô hình kích thước lớn như LLM mà phần cứng điện thoại chưa thể gánh nổi, nhưng phải đánh đổi bằng độ trễ đường truyền, chi phí theo lượt gọi và rủi ro quyền riêng tư khi dữ liệu rời khỏi máy.

## 1.2 AI trong các ứng dụng di động hiện nay

Để nhìn nhận khách quan bức tranh triển khai AI ngoài thực tế thương mại thay vì chỉ xét trên lý thuyết, nhóm tham khảo các nghiên cứu thực nghiệm quy mô lớn trên kho ứng dụng Android. Các công trình này giải nén và phân tích tĩnh hàng chục nghìn gói APK phổ biến để nhận diện sự hiện diện của các mô hình học sâu (deep learning) chạy trên máy cũng như các lời gọi dịch vụ AI đám mây. Bên cạnh mức độ phổ biến, các tác giả còn khảo sát tỷ lệ áp dụng lượng tử hóa (quantization) — kỹ thuật chuyển tham số mô hình sang kiểu biểu diễn ít bit như số nguyên 8 bit (INT8) nhằm thu gọn dung lượng và tăng tốc tính toán. Sự dịch chuyển giữa hai đợt khảo sát năm 2019 và 2021 theo số liệu tác giả công bố được tổng hợp ở bảng dưới đây.

Bảng: Kết quả khảo sát AI trong ứng dụng Android

| Nội dung | Xu và cộng sự, 2019 | Almeida và cộng sự, 2021 |
|---|---|---|
| Phạm vi | 16.500 ứng dụng phổ biến | 16.653 ứng dụng |
| Mức sử dụng | 211 ứng dụng có học sâu, tăng 27,1% trong ba tháng | 342 ứng dụng có mô hình trên máy; 524 ứng dụng gọi AI qua đám mây, gấp 2,33 lần năm trước |
| Tác vụ liên quan | OCR (11 ứng dụng), nhận dạng giọng nói (18 ứng dụng) | OCR (185 mô hình), nhận dạng giọng nói (2 mô hình), chatbot qua đám mây |
| Mức tối ưu | Khoảng 6% mô hình được lượng tử hóa | Khoảng 20% mô hình dùng trọng số INT8 |

Số liệu khảo sát cho thấy hai thực tế đáng chú ý đối với bài toán tối ưu phần mềm di động. Trước hết, cả hai hướng triển khai on-device lẫn cloud-based đều tăng trưởng mạnh, chứng tỏ xu hướng thực tế không phải là chọn một bỏ một mà là phối hợp cả hai tùy bản chất tác vụ. Tiếp đó, dù các khung suy luận di động đã hỗ trợ nén mô hình từ sớm, phần lớn mô hình nhúng trong ứng dụng thương mại vẫn giữ nguyên định dạng gốc chưa tối ưu, thường do nhà phát triển ưu tiên tốc độ ra mắt hoặc e ngại giảm độ chính xác khi thiếu quy trình đo kiểm. Đối với các mô hình hội thoại thế hệ mới, nghiên cứu thực nghiệm MELTing point (2024) cũng chỉ ra rằng các LLM thu gọn chỉ vận hành khả dĩ trên điện thoại cao cấp có trên 6 GB RAM, đi kèm tình trạng nóng máy và hao pin rõ rệt. Vì vậy, trên phân khúc thiết bị phổ thông, việc chạy LLM cục bộ vẫn chưa khả thi trong thực tế.

## 1.3 Hạn chế của thiết bị di động

Khoảng cách giữa nhu cầu tích hợp AI ngày càng lớn và tỷ lệ tối ưu còn thấp bắt nguồn trực tiếp từ những ràng buộc khắt khe của phần cứng di động. Mỗi ràng buộc cần được lượng hóa bằng các chỉ số đo cụ thể để đánh giá khách quan:

- **CPU đa nhân không đồng nhất**: vi xử lý điện thoại thường ghép cụm nhân lớn (hiệu năng cao) với cụm nhân nhỏ (tiết kiệm điện), khiến tốc độ thực thi rất nhạy cảm với cách phân bổ luồng và được phản ánh trực tiếp qua thời gian xử lý.
- **Bộ nhớ RAM hạn chế**: RAM vật lý phải chia sẻ cho hệ điều hành, giao diện và nhiều tiến trình nền; nếu ứng dụng cấp phát vượt ngưỡng an toàn, hệ thống sẽ buộc đóng tiến trình. Do đó, mức tiêu thụ bộ nhớ cần được theo dõi chặt qua chỉ số bộ nhớ thực phân bổ PSS và mức RAM trung bình, RAM tối đa.
- **Dung lượng bộ cài**: đóng gói nhiều mô hình trực tiếp vào ứng dụng làm phình kích thước gói cài đặt, cần kiểm soát qua tổng dung lượng tệp mô hình và dung lượng tệp APK.
- **Mạng di động và chi phí API**: ở nhánh gọi AI qua mạng, gánh nặng chuyển sang độ ổn định đường truyền và chi phí vận hành. Các nhà cung cấp API LLM hiện tính phí theo số lượng token (đơn vị văn bản tương ứng một từ hoặc mảnh từ ở cả chiều gửi vào và sinh ra), nên hiệu quả tối ưu được đo bằng tổng số lượt gọi mạng và tổng lượng token tiêu thụ.
- **Pin, nhiệt độ và phân mảnh phần cứng**: điện thoại còn chịu giới hạn bởi dung lượng pin, cơ chế tự hạ xung nhịp khi máy nóng và sự phân mảnh trình điều khiển giữa hàng trăm dòng chip khác nhau. Trong phạm vi đề tài, nhóm ghi nhận pin và nhiệt độ là ràng buộc hệ thống quan trọng nhưng chưa đo trực tiếp điện năng tiêu thụ (mWh) do chưa có thiết bị đo dòng phần cứng chuyên dụng.

Từ bức tranh phần cứng trên, báo cáo chọn phân khúc điện thoại Android phổ thông có **4 GB RAM** làm mốc thiết bị mục tiêu xuyên suốt, vì đây là nhóm máy chịu áp lực tài nguyên rõ rệt nhất.

## 1.4 Phát biểu bài toán tối ưu

Từ các ràng buộc tài nguyên ở cả hai nhánh triển khai, báo cáo khái quát hóa bài toán tối ưu qua mối quan hệ cốt lõi: **chi phí của một tính năng AI = số lần suy luận × chi phí mỗi lần suy luận, với điều kiện kết quả vẫn đủ đúng**.

Quan hệ này chỉ rõ hai đòn bẩy can thiệp trực tiếp trong thực tế. Khi quét một hóa đơn bán lẻ có khoảng 40 dòng chữ, mô hình OCR phải chạy lặp lại 40 lần nên tổng thời gian chờ phụ thuộc vào cả tốc độ đọc từng dòng lẫn cách điều phối 40 lần suy luận đó trên CPU. Tương tự, một câu tra cứu quen thuộc như "Tháng này tôi chi bao nhiêu?" sẽ gây lãng phí lớn nếu vẫn kích hoạt chuỗi ba lượt gọi LLM qua mạng thay vì truy vấn dữ liệu sẵn có trên máy. Mọi can thiệp giảm chi phí đều phải thỏa mãn hai ràng buộc chất lượng: độ chính xác không suy giảm quá ngưỡng chấp nhận được của nghiệp vụ và các lệnh ghi làm thay đổi dữ liệu không bị xử lý nhầm. Vị trí phát sinh chi phí dọc theo đường đi của hai kiểu triển khai được minh họa ở hình dưới đây.

![Nơi phát sinh chi phí của hai kiểu triển khai AI](hinh_v5/h1_4_chi_phi.png)
Hình: Nơi phát sinh chi phí của hai kiểu triển khai AI

Sơ đồ trên giải thích vì sao không thể dùng một kỹ thuật tối ưu duy nhất cho mọi tính năng AI di động. Ở nhánh chạy trên máy, chi phí phát sinh nối tiếp từ khâu đóng gói mô hình trong APK, khâu cấp phát RAM cho trọng số và vùng đệm đến khâu lặp phép tính trên các nhân CPU. Ngược lại, ở nhánh gọi qua mạng, điểm nghẽn chuyển hẳn sang số vòng trao đổi qua Internet và khối lượng token xử lý trên máy chủ. Hơn nữa, các mục tiêu tối ưu thường giằng co nhau — chẳng hạn tăng song song hóa giúp giảm thời gian chờ nhưng lại làm tăng đỉnh RAM tạm thời. Vì đây là bài toán tối ưu đa mục tiêu, báo cáo giữ nguyên và đánh giá độc lập từng chỉ số thay vì gộp thành một điểm số quy đổi chủ quan.

## 1.5 Ba tác vụ đại diện

Nếu chỉ thử nghiệm tối ưu trên một mô hình phân loại ảnh đơn lẻ với kích thước đầu vào cố định, thực nghiệm sẽ bỏ sót những điểm nghẽn hệ thống phổ biến nhất khi phát triển ứng dụng thật: xử lý hàng chục vùng ảnh nhỏ trên cùng một trang, quản lý bộ nhớ cho chuỗi âm thanh độ dài biến thiên, hay điều phối truy vấn giữa thiết bị và đám mây. Vì vậy, nhóm chọn bộ tác vụ thử nghiệm dựa trên bốn tiêu chí rõ ràng: (1) xuất hiện phổ biến trong ứng dụng thực tế; (2) bao phủ cả hai kiểu triển khai on-device và cloud-based; (3) đại diện cho ba dạng tải có điểm nghẽn hoàn toàn khác nhau; và (4) có sẵn dữ liệu tiếng Việt chuẩn để đo kiểm khách quan.

Đáp ứng trọn vẹn bốn tiêu chí đó, nhóm lựa chọn ba tác vụ đại diện cho ba mô thức dữ liệu cốt lõi (*Thị giác – Âm thanh – Ngôn ngữ*) gồm: OCR kết hợp trích xuất thông tin (KIE), nhận dạng giọng nói (STT) và trợ lý hội thoại. Cấu trúc tải và điểm nghẽn chính của từng tác vụ được tóm tắt ở bảng dưới đây.

Bảng: Ba tác vụ đại diện và dạng tải

| Tác vụ | Kiểu triển khai | Dạng tải | Điểm nghẽn |
|---|---|---|---|
| OCR và trích xuất thông tin (KIE) | Trên máy | Nhiều suy luận nhỏ, độc lập | Thời gian CPU |
| Nhận dạng giọng nói (STT) | Trên máy | Mô hình chuỗi nhiều thành phần, giữ bộ nhớ | RAM, dung lượng |
| Trợ lý hội thoại | Qua mạng | Ít lượt, mỗi lượt chậm và tốn token | Số lượt gọi |

Ba tác vụ này bổ trợ chặt chẽ cho nhau để bao phủ toàn bộ không gian bài toán. Dù cùng chạy cục bộ trên CPU điện thoại, OCR phải cắt một trang hóa đơn thành hàng chục dòng chữ rời nhau để đọc nên bị nghẽn chủ yếu ở thời gian tính toán và điều phối luồng. Trong khi đó, nhận dạng giọng nói phải duy trì đồng thời nhiều thành phần mạng xử lý chuỗi tín hiệu liên tục nên tạo áp lực lớn lên RAM và dung lượng bộ cài. Ở chiều ngược lại, trợ lý hội thoại qua mạng chỉ phát sinh vài lượt gọi cho mỗi câu hỏi nhưng mỗi lượt lại chịu độ trễ mạng cao và tiêu tốn nhiều token. Cần nói rõ rằng trong các khảo sát ở mục 1.2, chỉnh sửa ảnh hay phát hiện vật thể xuất hiện nhiều hơn về số lượng, nhưng chúng thường chỉ chạy một lượt suy luận khung hình đơn lẻ. Việc chọn ba tác vụ trên xuất phát từ tính đại diện của dạng tải, giúp báo cáo kiểm chứng đầy đủ các tầng tối ưu từ mô hình, luồng thực thi đến kiến trúc lai thiết bị – đám mây.

## 1.6 Câu hỏi nghiên cứu và phạm vi

Ba điểm nghẽn đại diện về thời gian CPU, bộ nhớ RAM và số lượt gọi mạng dẫn trực tiếp tới bốn câu hỏi nghiên cứu cần được trả lời bằng số liệu thực nghiệm trên thiết bị thật:

- CH1. Nén mô hình bằng lượng tử hóa làm thay đổi dung lượng, tốc độ, mức dùng RAM và độ chính xác ra sao trên thiết bị thật?
- CH2. Với tác vụ gồm nhiều suy luận nhỏ độc lập, nên tổ chức chia luồng trên CPU di động như thế nào để đạt hiệu quả cao?
- CH3. Khi dùng mô hình nhỏ chạy trên máy, cần kết hợp thêm cơ chế gì để kết quả trích xuất đủ tin cậy trong thực tế?
- CH4. Có thể cắt giảm bao nhiêu lượt gọi LLM qua mạng mà câu trả lời vẫn đảm bảo đúng số liệu và an toàn cho lệnh ghi?

Phạm vi thực nghiệm của đề tài giới hạn ở nền tảng Android phổ thông RAM 4 GB, chạy các mô hình cục bộ hoàn toàn trên CPU và đánh giá trên các bộ dữ liệu tiếng Việt. Nhóm không đề xuất kiến trúc mạng nơ-ron hay thuật toán lượng tử hóa mới, mà tập trung hệ thống hóa cơ sở lý thuyết, sàng lọc và điều chỉnh năm kỹ thuật khả thi để tích hợp thành quy trình hoàn chỉnh và đo kiểm nghiêm ngặt. Từ khung bài toán và bốn câu hỏi nghiên cứu này, Chương 2 sẽ khảo sát các nhóm giải pháp tối ưu hiện có trong tài liệu khoa học.

# CHƯƠNG 2: NGHIÊN CỨU CÁC GIẢI PHÁP TỐI ƯU HIỆN CÓ

## 2.1 Bốn nhóm giải pháp

Khung khảo sát của chương này bám sát công thức chi phí ở Chương 1: **chi phí = số lần suy luận × chi phí mỗi lần suy luận, với điều kiện kết quả vẫn đủ đúng**. Khi đối chiếu các công trình nghiên cứu hiện có vào quan hệ trên, các hướng tối ưu được phân thành bốn nhóm giải pháp rõ rệt: (1) can thiệp vào biểu diễn mô hình để giảm dung lượng và chi phí tính toán mỗi lần suy luận; (2) tối ưu tổ chức thực thi trên phần cứng di động để khai thác CPU và kiểm soát bộ nhớ lúc chạy; (3) bù đắp độ chính xác và ước lượng độ tin cậy khi dùng mô hình nhỏ; và (4) cắt giảm, hợp nhất các lượt gọi LLM trên đám mây.

Trước khi đi vào từng nhóm, cần thống nhất công cụ thực thi và các chỉ số đánh giá xuyên suốt báo cáo (chi tiết ký hiệu xem thêm ở Danh mục từ viết tắt). Ở tầng hệ thống, **ONNX Runtime** là thư viện suy luận đa nền tảng phổ biến giúp chạy các mô hình chuẩn ONNX trên CPU di động kèm các tùy chọn tinh chỉnh luồng và bộ nhớ. Với thời gian phản hồi trên dữ liệu có độ dài biến thiên, báo cáo dùng đồng thời trung vị (**p50**) và phân vị thứ 95 (**p95**) để phản ánh nhóm ca chậm mà không bị nhiễu bởi vài điểm ngoại lai. Với giọng nói, chất lượng giải mã được đo bằng tỷ lệ lỗi từ **WER** (tổng số từ thay thế, chèn thừa và bỏ sót chia cho tổng số từ chuẩn); với trợ lý đám mây, chi phí được đo qua số lượt gọi API và tổng lượng token.

## 2.2 Nhóm 1: Nén mô hình

Các mạng học sâu sau huấn luyện mặc định lưu trọng số và tính kích hoạt ở kiểu số thực 32 bit (FP32), gây áp lực lớn lên băng thông bộ nhớ di động. Hướng tiếp cận nền tảng nhất để thu gọn mô hình và tận dụng tập lệnh số nguyên trên CPU ARM là lượng tử hóa sang số nguyên 8 bit (INT8), tiêu biểu qua công trình của Jacob và cộng sự. Phương pháp ánh xạ tuyến tính mỗi giá trị thực $r$ sang số nguyên $q$ theo công thức $r = S(q - Z)$, trong đó $S$ là hệ số thang đo thực dương và $Z$ là điểm không nguyên. Chẳng hạn, với $S = 0,01$ và $Z = 0$, số nguyên $q = 25$ biểu diễn giá trị thực $r = 0,25$, cho phép thực hiện phép nhân tích lũy ma trận bằng số nguyên. Về lý thuyết, giảm từ 32 bit xuống 8 bit thu nhỏ dung lượng trọng số bốn lần; các tác giả công bố phương pháp cải thiện rõ rệt đường cong đánh đổi giữa độ chính xác và độ trễ trên CPU di động. Tuy nhiên, bài báo gốc sử dụng huấn luyện có nhận biết lượng tử hóa (QAT), đòi hỏi chèn nút mô phỏng làm tròn và huấn luyện lại trên toàn bộ tập dữ liệu gốc.

Để gỡ bỏ rào cản phải huấn luyện lại, khảo sát của Gholami và cộng sự phân tích sâu nhóm kỹ thuật lượng tử hóa sau huấn luyện (PTQ) với hai cơ chế chính là lượng tử hóa tĩnh và lượng tử hóa động. Với **lượng tử hóa tĩnh**, thang đo $S$ và điểm không $Z$ của cả trọng số lẫn tensor kích hoạt tại mọi tầng đều được cố định trước khi đóng gói ứng dụng. Người phát triển chỉ cần chạy suy luận thử mô hình gốc qua một tập hiệu chỉnh nhỏ gồm vài trăm mẫu đại diện mà không cần gán nhãn đầy đủ. Nhờ mọi hệ số quy đổi đã được khóa cứng, quá trình chạy trên điện thoại không tốn chi phí đo dải giá trị động, rất phù hợp với các mô hình thị giác có chiều cao ảnh đầu vào chuẩn hóa cố định.

Ngược lại, **lượng tử hóa động** chỉ nén trước ma trận trọng số sang INT8 lúc xuất mô hình, còn thang đo kích hoạt được tính trực tiếp theo từng lượt chạy dựa trên dữ liệu thực tế. Cách làm này không cần tập hiệu chỉnh và thích nghi tốt với mạng xử lý chuỗi âm thanh hoặc ngôn ngữ có độ dài biến thiên rộng. Theo tổng hợp tác giả công bố, chuyển sang số nguyên ít bit nhìn chung giúp giảm mạnh nhu cầu bộ nhớ và độ trễ trên phần cứng có tập lệnh vector số nguyên. Dù vậy, trên điện thoại phổ thông, chi phí quét tensor để tìm cực trị và ép kiểu ở mỗi lượt chạy đôi khi ngang ngửa phần thời gian tiết kiệm từ phép nhân INT8, khiến tốc độ tăng hay giảm phụ thuộc chặt vào từng kiến trúc mạng và dòng chip.

Bên cạnh lượng tử hóa, văn liệu nén mô hình còn có hướng cắt tỉa trọng số dư thừa kết hợp mã hóa (Deep Compression), giúp giảm rất mạnh kích thước tệp nhưng đòi hỏi tinh chỉnh lại mô hình và chỉ tăng tốc khi thư viện hỗ trợ phép toán ma trận thưa. Một hướng bổ trợ hiệu quả khác là chọn kiến trúc gọn ngay từ đầu, như Zipformer chủ động hạ tốc độ khung ở các tầng mã hóa giữa để giảm cả phép tính lẫn bộ nhớ kích hoạt. Tuy nhiên, tác động thực tế của các biến thể lượng tử hóa lên tiếng Việt có dấu trên CPU điện thoại giá rẻ vẫn là câu hỏi mở cần đo đạc trực tiếp.

## 2.3 Nhóm 2: Tổ chức thực thi trên phần cứng di động

Ngay cả khi mô hình đã gọn nhẹ, tốc độ thực tế trên điện thoại vẫn có thể thấp hơn kỳ vọng nếu cách chia luồng không phù hợp với kiến trúc phần cứng. Nghiên cứu trên CPU di động không đồng nhất (nhân lớn – nhân nhỏ), hệ thống **AsyMo** chỉ ra rằng cấp thêm nhân CPU cho một phiên suy luận nhiều khi không tăng tốc tương ứng. Nguyên nhân là các thư viện mặc định thường chia đều khối lượng tính toán mà bỏ qua chênh lệch năng lực giữa hai cụm nhân, khiến các nhân lớn liên tục phải dừng chờ nhân nhỏ đồng bộ. AsyMo xây dựng mô hình chi phí để chia khối nhân ma trận tỷ lệ thuận với năng lực từng cụm nhân kết hợp điều chỉnh xung nhịp, qua đó tác giả công bố hiệu năng tăng tới 46% với mô hình tích chập và tới 97% với mô hình kết nối đầy đủ. Rào cản lớn khi ứng dụng là AsyMo buộc phải sửa và biên dịch lại bộ lập lịch luồng cấp thấp bên trong thư viện suy luận.

Nhận định của AsyMo ăn khớp với kết quả đo thực địa quy mô lớn của Almeida và cộng sự trên thiết bị thương mại. Các tác giả công bố số luồng tối ưu thường chỉ ở mức 2 hoặc 4 luồng tùy chip, trong khi tăng lên 8 luồng lại làm hiệu năng giảm rõ rệt do chi phí đồng bộ và nghẽn ở cụm nhân nhỏ. Đáng chú ý hơn, khi chuyển suy luận sang giao diện tăng tốc phần cứng chung của Android là NNAPI, tốc độ trung bình mà tác giả công bố chỉ bằng 0,49 lần so với chạy trực tiếp trên CPU vì chi phí sao chép bộ nhớ và trình điều khiển thiếu đồng nhất giữa các hãng bán dẫn. Do đó, trên điện thoại phổ thông, tổ chức lại cách giao việc hợp lý trên CPU vẫn ổn định và khả thi hơn nhiều so với phụ thuộc vào bộ tăng tốc phần cứng chuyên biệt.

Bên cạnh phân luồng CPU, cơ chế quản lý bộ nhớ của thư viện thực thi cũng ảnh hưởng trực tiếp tới độ ổn định trên máy RAM thấp. Mặc định, ONNX Runtime bật bộ cấp phát **Memory Arena** để giữ lại các khối RAM đã xin từ hệ điều hành sau mỗi lượt chạy nhằm tái sử dụng nhanh cho lượt sau. Cơ chế này đổi dung lượng RAM thường trực lấy thời gian cấp phát, phát huy tốt khi kích thước đầu vào cố định. Thế nhưng, với mô hình chuỗi xử lý câu nói dài ngắn thất thường, vùng nhớ arena sẽ phình theo câu dài nhất rồi giữ chặt không trả lại hệ điều hành, đẩy RAM nền lên mức nguy hiểm trên máy 4 GB RAM.

Với các tác vụ phát sinh hàng chục suy luận nhỏ độc lập như đọc từng dòng chữ trên hóa đơn, kỹ thuật phổ biến trên máy chủ là gom lô (**batching**) để chạy nhiều dòng trong một lượt gọi. Tuy nhiên, các dòng chữ hóa đơn có chiều rộng rất chênh lệch, buộc phải chèn thêm vùng đệm trống (**padding**) cho bằng dòng dài nhất trong lô. Trên CPU di động, phần đệm nhân tạo này vừa tốn chu kỳ tính toán vô ích vừa dễ làm sai lệch cơ chế chú ý (attention) của các mạng nhận dạng chuỗi hiện đại.

## 2.4 Nhóm 3: Giữ chất lượng khi dùng mô hình nhỏ

Khi thu gọn mô hình để chạy mượt trên CPU điện thoại, giới hạn năng lực biểu diễn thường bộc lộ rõ ở bước hiểu ngữ nghĩa tài liệu như bài toán KIE trên hóa đơn. Nếu chỉ nhìn chuỗi chữ rời rạc theo một chiều, cả mô hình nhỏ lẫn biểu thức chính quy đều dễ nhầm giữa tổng tiền thanh toán thực tế với tiền hàng tạm tính, chiết khấu, thuế hay tiền khách đưa. Giải quyết vấn đề này, công trình **LayoutLM** nhúng trực tiếp tọa độ khung bao hai chiều (2D) của từng từ cùng với ngữ nghĩa văn bản ngay từ bước tiền huấn luyện. Trên bộ dữ liệu hóa đơn SROIE, tác giả công bố điểm F1 trích xuất tăng từ 94,02 lên 95,24. Giới hạn khi đưa xuống di động là LayoutLM nguyên bản vẫn chứa hàng trăm triệu tham số nên quá nặng cho máy phổ thông, gợi mở hướng dùng mô hình bố cục 2D thu gọn kết hợp với luật nghiệp vụ.

Ngay cả khi đã có thông tin bố cục 2D, mô hình nhỏ chạy cục bộ vẫn có thể sai khi gặp hóa đơn gấp nếp, nhòe mực, chụp nghiêng hoặc mẫu phiếu lạ. Thay vì buộc mô hình luôn xuất một quyết định cứng, Geifman và El-Yaniv đề xuất khung **phân loại chọn lọc** (selective classification), cho phép hệ thống từ chối kết luận ở các mẫu có độ tin cậy thấp hơn ngưỡng an toàn. Bằng cách chấp nhận giảm nhẹ độ phủ (tỷ lệ mẫu tự động xử lý), phương pháp kiểm soát chặt rủi ro sai sót trên tập mẫu được chấp nhận; trên bộ ImageNet, tác giả công bố lỗi top-5 giảm xuống còn 2% khi giữ độ phủ gần 60% số ảnh. Hạn chế thực tế là xác suất thô của mạng nhỏ thường chưa được hiệu chuẩn tốt, cần kết hợp thêm tín hiệu kiểm chứng chéo và giao diện nhắc người dùng rà soát các mẫu bị gắn cờ.

Sự kết hợp giữa mô hình hiểu bố cục 2D và phân tầng độ tin cậy đóng vai trò then chốt để AI cục bộ dùng được trong thực tế. Với ứng dụng tài chính cá nhân, việc tự động điền sai tổng tiền mà không cảnh báo gây khó chịu hơn nhiều so với vài giây chờ đợi. Khi mô hình bố cục nâng tỷ lệ trích xuất đúng và cơ chế độ tin cậy khoanh vùng chính xác nhóm ít ỏi hóa đơn khó để người dùng kiểm tra lại, việc chạy mô hình nhỏ trên điện thoại mới thực sự an toàn.

## 2.5 Nhóm 4: Giảm số lần gọi mô hình lớn

Ở nhánh trợ lý hội thoại qua đám mây, gửi mọi câu nhập của người dùng lên cùng một LLM kích thước lớn gây tốn token và độ trễ cao, dù phần lớn yêu cầu thường nhật chỉ là tra cứu số dư hoặc ghi giao dịch ngắn. Để giảm chi phí mà vẫn giữ chất lượng câu khó, khung **FrugalGPT** xếp tầng nhiều mô hình từ rẻ đến đắt: mỗi truy vấn đi qua mô hình rẻ trước rồi nhờ hàm chấm điểm quyết định trả lời ngay hay chuyển tiếp lên mô hình mạnh hơn, giúp giảm chi phí tới 98% theo công bố của tác giả. Tránh độ trễ nối tiếp nhiều chặng ở câu khó, **Hybrid LLM** huấn luyện một bộ định tuyến nhẹ dự đoán độ khó ngay tại cửa ngõ để chọn thẳng mô hình nhỏ hoặc lớn trong một bước, giảm tới 40% lượt gọi mô hình lớn theo công bố. Tuy nhiên, cả hai phương pháp đều đòi hỏi hàng nghìn câu hỏi gán nhãn để huấn luyện bộ định tuyến và chưa xét cơ chế bảo vệ riêng cho các lệnh ghi làm biến đổi dữ liệu người dùng.

Với các câu hỏi phân tích phức tạp buộc phải gọi LLM và tổng hợp nhiều nguồn số liệu, chi phí và độ trễ vẫn phình to nếu gọi công cụ (**tool calling**) tuần tự từng vòng như lối ReAct truyền thống. Mỗi lần LLM yêu cầu đọc thêm một bảng dữ liệu là một vòng khứ hồi qua mạng kèm toàn bộ phần prompt ngữ cảnh lặp lại. Khắc phục điểm nghẽn này, **LLMCompiler** yêu cầu LLM lập kế hoạch toàn bộ các hàm cần gọi ngay lượt đầu rồi thực thi song song các công cụ độc lập, giúp phản hồi nhanh hơn tới 3,7 lần theo công bố. Trên ứng dụng di động có miền dữ liệu xác định, ý tưởng này mở ra bước tiến xa hơn: nếu phía ứng dụng tự dự đoán và nạp trước (**prefetch**) các dữ kiện cần thiết từ SQLite trước khi gửi mạng, toàn bộ quy trình có thể rút gọn xuống đúng một lượt gọi LLM duy nhất.

Ngoài phân phối theo từng truy vấn, các nghiên cứu biên trước đây như **Neurosurgeon** đề xuất cắt mạng nơ-ron theo tầng để chạy phần đầu trên điện thoại rồi gửi tensor trung gian lên đám mây. Dù cân bằng tốt tải tính toán và băng thông cho mạng thị giác truyền thống, hướng này đòi hỏi kiểm soát toàn bộ kiến trúc và trọng số ở cả hai đầu. Với các ứng dụng di động gọi LLM thương mại qua API đóng, việc cắt tầng ẩn là bất khả thi; do đó định tuyến truy vấn kết hợp hợp nhất lượt gọi công cụ là con đường khả thi và hiệu quả nhất.

## 2.6 So sánh và nhận xét chung

Bốn nhóm công trình vừa khảo sát cho thấy mỗi phương pháp chọn một điểm đặt lực khác nhau trong công thức chi phí. Để làm cơ sở sàng lọc cho thiết bị mục tiêu, bảng dưới đây tổng hợp bảy giải pháp tiêu biểu cùng số liệu do tác giả công bố và điều kiện áp dụng.

Bảng: So sánh các giải pháp hiện có

| Giải pháp | Tác động vào đâu | Kết quả tác giả công bố | Yêu cầu khi áp dụng |
|---|---|---|---|
| Jacob và cộng sự | Chi phí tính toán và dung lượng mỗi lần suy luận | Trọng số nhỏ hơn 4 lần về lý thuyết; cải thiện cân bằng độ đúng và độ trễ trên CPU | Mô phỏng lượng tử hóa khi huấn luyện; thư viện hỗ trợ INT8 |
| AsyMo | Thời gian thực thi mỗi lần suy luận trên CPU di động | Hiệu năng tăng tới 46% và 97% tùy loại mô hình | Phải sửa bộ điều phối luồng bên trong thư viện |
| LayoutLM | Chất lượng trích xuất thông tin trên chứng từ | Điểm hiểu hóa đơn tăng từ 94,02 lên 95,24 | Mô hình gốc lớn, khó chạy nguyên bản trên máy phổ thông |
| Phân loại chọn lọc | Độ tin cậy của kết quả suy luận | Lỗi top-5 còn 2% khi trả lời gần 60% số ảnh | Cần dữ liệu kiểm định để chọn ngưỡng từ chối |
| FrugalGPT | Chi phí gọi LLM | Giảm chi phí tới 98% | Cần dữ liệu gán nhãn để học bộ chấm điểm |
| Hybrid LLM | Số lần gọi LLM | Giảm tới 40% lượt gọi mô hình lớn | Cần dữ liệu để huấn luyện bộ định tuyến |
| LLMCompiler | Số lượt gọi nối tiếp và độ trễ hội thoại | Nhanh hơn tới 3,7 lần | Các bước gọi công cụ phải độc lập nhau |

Từ bảng tổng hợp trên, nhóm rút ra ba nhận định làm nền tảng cho Chương 3. Thứ nhất, không có kỹ thuật đơn lẻ nào giải quyết trọn vẹn bài toán tối ưu AI di động vì mỗi phương pháp chỉ tác động vào một vế của công thức chi phí. Thứ hai, mức cải thiện các tác giả công bố gắn chặt với kiến trúc mạng, ngôn ngữ và phần cứng thí nghiệm gốc, nên bắt buộc phải đo kiểm lại với tiếng Việt trên máy phổ thông. Thứ ba, nhiều giải pháp nguyên bản đòi hỏi sửa mã nguồn thư viện, huấn luyện lại mô hình lớn hoặc thu thập kho dữ liệu gán nhãn lớn; vì vậy Chương 3 sẽ sàng lọc và điều chỉnh lại các ý tưởng này sao cho khả thi ngay ở tầng ứng dụng di động.

# CHƯƠNG 3: LỰA CHỌN VÀ TRIỂN KHAI CÁC KỸ THUẬT TỐI ƯU

## 3.1 Sàng lọc và lựa chọn kỹ thuật

Để hiện thực hóa công thức chi phí đã đặt ra, nhóm sàng lọc mười hướng kỹ thuật rút ra từ Chương 2 qua hai vòng tiêu chí rõ ràng. Ở **vòng khả thi**, kỹ thuật phải chạy ổn định bằng CPU trên điện thoại Android 4 GB RAM, tích hợp được trên thư viện chuẩn mà không phải sửa mã nguồn nội bộ của runtime, và không đòi hỏi tập dữ liệu gán nhãn lớn khó thu thập. Ở **vòng trúng điểm nghẽn**, kỹ thuật phải đánh trực tiếp vào một trong các nút thắt của ba tác vụ đại diện (thời gian CPU, RAM và dung lượng, độ tin cậy mô hình nhỏ, số lượt gọi LLM) và có thể bật tắt độc lập để đo đối chứng trước – sau. Kết quả sàng lọc cả mười hướng tiếp cận được tổng hợp ở bảng dưới đây.

Bảng: Kết quả sàng lọc các kỹ thuật

| Kỹ thuật | Quyết định | Lý do |
|---|---|---|
| Lượng tử hóa mô hình và tối ưu quản lý bộ nhớ suy luận | KT1 | Giảm mạnh dung lượng và RAM, chạy ổn định trên CPU phổ thông |
| Song song hóa suy luận mức tác vụ trên CPU đa nhân | KT2 | Kế thừa nhận định của AsyMo nhưng triển khai ngay ở tầng ứng dụng |
| Trích xuất thông tin lai theo bố cục 2D và phân tầng độ tin cậy | KT3 | Bù chất lượng và kiểm soát rủi ro sai cho mô hình nhỏ |
| Định tuyến truy vấn phân tầng ưu tiên xử lý cục bộ | KT4 | Loại bỏ hoàn toàn lượt gọi mạng cho câu tra cứu và lệnh đơn giản |
| Hợp nhất lượt gọi LLM bằng nạp trước ngữ cảnh và tối ưu prompt | KT5 | Giảm số vòng gọi mạng và lượng token cho câu hỏi phức tạp |
| Gom lô có chèn phần đệm (batching + padding) | Thử rồi loại | Làm thay đổi kết quả nhận dạng ở 55/1.441 dòng chữ |
| Cắt tỉa trọng số mạng (pruning) | Không chọn | Đòi hỏi huấn luyện lại và hỗ trợ phần cứng ma trận thưa |
| Tăng tốc phần cứng chuyên biệt (NPU, DSP) | Không chọn | Phân mảnh trình điều khiển, phải tích hợp riêng từng hãng chip |
| Cắt mạng nơ-ron giữa thiết bị và đám mây | Không chọn | Không thể can thiệp vào tầng ẩn của LLM gọi qua API đóng |
| Chạy trực tiếp LLM hội thoại trên điện thoại | Không chọn | Vượt quá ngân sách bộ nhớ của thiết bị phổ thông RAM 4 GB |

Kết quả sàng lọc cho thấy năm kỹ thuật từ KT1 đến KT5 không phải là các mẹo rời rạc mà khớp nối chặt chẽ vào từng mắt xích của bài toán: KT1 và KT2 giảm chi phí tài nguyên của suy luận cục bộ; KT3 giữ vững độ tin cậy nghiệp vụ khi dùng mô hình nhỏ; còn KT4 và KT5 phối hợp cắt giảm cả số lần gọi lẫn chi phí token mỗi lượt gọi đám mây. Đáng chú ý, nhóm không loại trừ cảm tính trên giấy mà đã hiện thực hóa thử nghiệm phương án gom lô có đệm, rồi quyết định loại bỏ bằng bằng chứng thực nghiệm do vùng đệm làm sai lệch 55/1.441 dòng chữ. Bốn hướng còn lại bị loại ngay từ vòng khả thi vì vượt ngân sách RAM 4 GB, phụ thuộc trình điều khiển từng hãng chip hoặc đòi hỏi quyền truy cập nội bộ vào API LLM đóng.

## 3.2 Môi trường triển khai

Nếu chỉ viết ba script đo kiểm rời rạc trong môi trường dòng lệnh, thực nghiệm sẽ bỏ qua áp lực thực tế khi các mô hình AI phải chạy cùng lúc trong một ứng dụng di động có giao diện, camera và cơ sở dữ liệu. Do đó, nhóm tích hợp toàn bộ năm kỹ thuật vào **Finmi** — một ứng dụng quản lý tài chính cá nhân tiếng Việt viết bằng Flutter — để làm môi trường kiểm chứng và demo sát thực tế nhất.

Việc chọn miền ứng dụng quản lý tài chính cá nhân hoàn toàn tự nhiên và có cơ sở kỹ thuật rõ ràng: (1) quy trình ghi chép thu chi hằng ngày hội tụ liền mạch cả ba tác vụ quanh cùng một kho dữ liệu giao dịch — chụp hóa đơn giấy (OCR + KIE), đọc nhanh khoản chi khi đang di chuyển (Voice STT) và hỏi đáp phân tích chi tiêu (trợ lý LLM); (2) khi nhúng trong ứng dụng hoàn chỉnh chạy ONNX Runtime 1.20.0, các mô hình phải chia sẻ trực tiếp 4 GB RAM với luồng dựng giao diện Flutter, bộ đệm ảnh chụp và cơ sở dữ liệu SQLite; (3) dữ liệu tài chính vừa nhạy cảm về quyền riêng tư (tạo lý do chính đáng để ưu tiên chạy trên máy) vừa đòi hỏi khắt khe về độ chính xác con số và an toàn lệnh ghi.

Trên thiết bị, ứng dụng triển khai năm mô hình gọn chạy hoàn toàn bằng CPU: **PP-OCRv6 tiny** phát hiện khung bao dòng chữ, **VieSVTR** nhận dạng chữ tiếng Việt có dấu, **Layout-mMiniLM** gán vai trò bố cục 2D, còn ở nhánh giọng nói thì **Silero VAD** lọc khoảng lặng trước khi **Zipformer** chuyển âm thanh thành văn bản. Văn bản đầu ra của Zipformer được chuẩn hóa đổi các cụm số đọc bằng lời sang chữ số để dùng chung luồng xử lý với câu gõ phím. Phía đám mây, chỉ các câu hỏi hội thoại phức tạp mới được gửi qua máy chủ trung gian tới mô hình GPT. Kiến trúc ghép nối năm kỹ thuật thành quy trình xử lý bốn tầng thống nhất được trình bày ở hình dưới đây.

![Quy trình xử lý đa tầng và vị trí của năm kỹ thuật](hinh_v5/h3_1_quy_trinh.png)
Hình: Quy trình xử lý đa tầng và vị trí của năm kỹ thuật

Sơ đồ kiến trúc thể hiện nguyên tắc phễu lọc chi phí tăng dần từ trái sang phải: mỗi yêu cầu dừng lại ngay tại tầng đầu tiên đủ khả năng giải quyết tin cậy. Tại tầng 1, KT4 xử lý dứt điểm các câu tra cứu chuẩn và lệnh ghi đơn giản ngay trên SQLite với 0 lượt gọi mạng. Với ảnh hóa đơn hoặc giọng nói, yêu cầu đi vào tầng 2 để chạy trên các mô hình đã nén và kiểm soát bộ nhớ theo KT1, kết hợp song song hóa theo KT2. Kết quả OCR tiếp tục qua tầng 3 của KT3 để kết hợp bố cục 2D với luật nghiệp vụ và gắn mức tin cậy cảnh báo người dùng. Chỉ các câu hỏi phân tích mở hoặc lệnh ghi đa nghĩa mới đi tới tầng 4 để gọi LLM đúng một lượt kèm dữ kiện nạp sẵn theo KT5.

## 3.3 KT1: Lượng tử hóa mô hình và tối ưu quản lý bộ nhớ suy luận

Điểm nghẽn đầu tiên khi đưa OCR và nhận dạng giọng nói xuống điện thoại là kích thước lớn của các tệp trọng số FP32. Không chỉ làm phình gói APK, việc nạp và chạy mô hình chuỗi nhiều thành phần ở độ chính xác 32 bit còn đẩy RAM thường trú lên rất cao — riêng luồng giọng nói đã chiếm trung bình 368 MB RAM trên thiết bị 4 GB RAM. Tuy nhiên, nếu áp dụng một kiểu lượng tử hóa duy nhất cho mọi mô hình mà bỏ qua đặc thù kiến trúc và cơ chế cấp phát bộ nhớ của runtime, ứng dụng dễ rơi vào tình huống mô hình nhỏ đi nhưng chạy chậm hơn hoặc RAM vẫn không giảm.

Vì vậy, nhóm thiết lập quy trình tuyển chọn cấu hình sau huấn luyện gồm ba bước dựa trên số đo thực tế: (1) xuất đầy đủ các biến thể khả dĩ (FP16, INT8 động, INT8 tĩnh) từ cùng một mô hình gốc; (2) đo đồng thời bốn chỉ số gồm dung lượng, độ trễ, RAM và độ chính xác trên cùng bộ dữ liệu tiếng Việt; (3) loại bỏ các biến thể vượt ngưỡng suy giảm chất lượng rồi chọn phương án tối ưu nhất trên phần cứng mục tiêu.

Áp dụng quy trình này cho ra hai cấu hình tối ưu phù hợp với đặc thù từng tác vụ. Với mô hình đọc chữ **VieSVTR** (nhận ảnh dòng chữ chiều cao cố định), nhóm chọn **INT8 tĩnh**, hiệu chỉnh biên độ kích hoạt trước bằng 250 dòng chữ trích từ tập phát triển riêng để loại bỏ chi phí tính thang đo lúc chạy. Ngược lại, với mô hình giọng nói **Zipformer** (xử lý câu nói độ dài biến thiên liên tục), nhóm chọn **INT8 động** kết hợp can thiệp bộ quản lý bộ nhớ của ONNX Runtime qua hai thiết lập `disableArena` (tắt vùng nhớ giữ sẵn Memory Arena) và `reuseBuffers` (tái sử dụng chủ động bộ đệm tensor vào ra). So với phương pháp QAT gốc của Jacob và cộng sự, cách làm này không phải huấn luyện lại mô hình, đổi lại biên độ tăng tốc sẽ phụ thuộc vào tập lệnh CPU của từng dòng máy.

## 3.4 KT2: Song song hóa suy luận mức tác vụ trên CPU đa nhân

Khi đo phân rã thời gian từng bước của luồng quét hóa đơn trên điện thoại, nhóm ghi nhận khâu phát hiện dòng và trích xuất trường chỉ chiếm tỷ trọng nhỏ, trong khi riêng bước nhận dạng ký tự VieSVTR lặp qua các dòng chữ chiếm tới khoảng 90% tổng thời gian chờ. Một hóa đơn siêu thị thường có 30 đến 50 dòng chữ ngắn, tương đương hàng chục suy luận nhỏ và độc lập. Ở cách chạy tuần tự mặc định (đọc từng dòng một với 4 luồng nội bộ ONNX Runtime cho mỗi dòng), tăng từ 1 lên 4 luồng chỉ giúp nhanh hơn 2,4 lần do mỗi dòng chữ quá ngắn khiến chi phí chia việc và chờ rào chắn đồng bộ lấn át thời gian tính toán thực.

Để triệt tiêu chi phí đồng bộ nội bộ này, nhóm chuyển trục song song từ bên trong từng phép toán ra mức tác vụ ở tầng ứng dụng. Cụ thể, mỗi phiên suy luận VieSVTR được khóa ở đúng 1 luồng nội bộ, đồng thời ứng dụng tổ chức một nhóm luồng xử lý (`thread pool`) cố định gồm 4 luồng để chạy song song 4 dòng chữ cùng lúc, rồi thu gom kết quả theo đúng thứ tự dòng ban đầu. Cơ chế này được mô tả trong thuật toán dưới đây.

Thuật toán: Chạy song song theo đơn vị công việc

```text
vào: danh sách đơn vị U, mô hình f, số nhân lớn P
tạo một phiên f với 1 luồng nội bộ; tạo nhóm P luồng công tác
với mỗi u trong U: gửi f(u) vào nhóm luồng, giữ nguyên kích thước của u
trả kết quả theo đúng thứ tự ban đầu của U
```

Ưu điểm cốt lõi của thuật toán là mỗi dòng chữ giữ nguyên kích thước chiều rộng tự nhiên nên không cần chèn phần đệm trống (`padding`), bảo đảm văn bản nhận dạng giống hệt chạy tuần tự. Sự khác biệt về mức độ lấp đầy bốn luồng CPU trên tám dòng chữ liên tiếp được minh họa ở hình dưới đây.

![Hai cách dùng bốn luồng cho tám dòng chữ](hinh_v5/h3_2_song_song.png)
Hình: Hai cách dùng bốn luồng cho tám dòng chữ

Hình đối chiếu cho thấy ở cách chia luồng nội bộ bên trái, cả bốn luồng CPU liên tục bị cắt vụn bởi các khoảng chờ đồng bộ sau mỗi dòng chữ ngắn. Ngược lại, ở cách song song mức tác vụ bên phải (cài đặt tại phương thức `recognizeAll` trong `LocalReceiptOcrEngine.kt`), mỗi luồng xử lý trọn một dòng độc lập từ đầu tới cuối rồi lập tức nhận dòng tiếp theo. Trước khi chốt hướng này, nhóm đã thử nghiệm gom lô có đệm nhưng phải loại bỏ vì phần đệm làm nhiễu cơ chế chú ý của VieSVTR, dẫn tới lỗi nghiêm trọng như giá tiền "19.200" bị đọc mất chữ số thành "9.200". Khác với AsyMo phải sửa bộ lập lịch bên trong thư viện, KT2 triển khai hoàn toàn ở tầng ứng dụng trên thư viện chuẩn, chấp nhận đánh đổi đỉnh RAM lúc quét tăng nhẹ do giữ đồng thời bốn vùng đệm giải mã.

## 3.5 KT3: Trích xuất thông tin lai theo bố cục 2D và phân tầng độ tin cậy

Trong bài toán số hóa hóa đơn, đọc đúng ký tự mới giải quyết được một nửa vấn đề; điểm nghẽn chất lượng thực sự nằm ở bước trích xuất đúng trường thông tin (KIE). Một hóa đơn bán lẻ tiếng Việt thường chứa nhiều con số cạnh tranh nằm sát nhau như tổng tiền hàng, chiết khấu, phụ phí, tổng thanh toán đã làm tròn, tiền khách đưa và tiền thối lại. Nếu chỉ dùng luật dò từ khóa tĩnh, hệ thống dễ chọn nhầm khi hóa đơn in lệch dòng, mất dấu hoặc chia hai cột; ngược lại, giao hoàn toàn cho mô hình nhỏ trên máy lại khó kiểm soát ràng buộc số học.

Để tận dụng ưu thế của cả hai hướng, nhóm xây dựng kiến trúc trích xuất lai kết hợp mô hình bố cục 2D siêu nhẹ chạy cục bộ với bộ luật nghiệp vụ và cơ chế phân tầng độ tin cậy. Mô hình bố cục nhận toàn bộ danh sách dòng chữ kèm tọa độ khung bao chuẩn hóa để dự đoán xác suất vai trò của từng dòng (cửa hàng, địa chỉ, ngày lập, nhãn tổng tiền, giá trị tổng tiền). Sau đó, bộ giải mã lai phối hợp điểm xác suất này với từ khóa, vị trí tương đối và ràng buộc số học để chọn trường kèm mức tin cậy theo thuật toán dưới đây.

Thuật toán: Trích xuất lai có mức tin cậy

```text
vào: các dòng chữ kèm tọa độ, mô hình bố cục g, bộ luật R
P ← g(các dòng)                       // xác suất vai trò của từng dòng
với mỗi trường t: điểm(dòng) ← kết hợp P(dòng, t) với từ khóa và vị trí theo R
nếu điểm cao nhất đủ lớn: chọn dòng đó
ngược lại: dùng kết quả của riêng bộ luật R
gán mức cao, trung bình hoặc thấp theo điểm; trường mức thấp chuyển cho người dùng xem lại
```

Trong mã nguồn, tầng suy luận ONNX của mô hình bố cục đặt tại `LocalReceiptKieEngine.kt`, còn bộ giải mã lai và phân tầng độ tin cậy nằm tại `_extractWithKieHybrid` trong `receipt_field_extractor.dart`. So với LayoutLM gốc ở Chương 2, mô hình của nhóm nhỏ hơn rất nhiều để chỉ tốn hơn 100 ms trên CPU điện thoại nên cần tập luật hỗ trợ các trường hợp biên; đồng thời ba mức tin cậy (cao, trung bình, thấp) đóng vai trò cờ cảnh báo thực dụng trên giao diện rà soát chứ không kèm cam kết xác suất thống kê chặt như phân loại chọn lọc của Geifman và El-Yaniv. Đánh đổi của kiến trúc này là tập luật phải thiết kế riêng cho đặc thù chứng từ mục tiêu. Vì KT3 nhắm tới bảo đảm chất lượng trích xuất chứ không giảm thời gian chạy, kỹ thuật này được giữ giống nhau ở cả hai phiên bản đối chứng để phép đo tài nguyên hoàn toàn công bằng.

## 3.6 KT4: Định tuyến truy vấn phân tầng ưu tiên xử lý cục bộ

Ở nhánh trợ lý hội thoại qua mạng, phân tích nhật ký vận hành trước tối ưu cho thấy sự lãng phí lớn nhất đến từ việc xử lý đồng loạt mọi câu nhập. Ngay cả một câu tra cứu số liệu hoàn toàn tường minh như "Tháng này tôi chi bao nhiêu?" cũng kích hoạt chuỗi ba lượt gọi LLM nối tiếp: phân loại lệnh, chọn công cụ đọc dữ liệu và diễn đạt câu trả lời. Chuỗi khứ hồi này khiến người dùng phải chờ hơn 10 giây và tiêu tốn hàng nghìn token cho một phép cộng đơn giản mà SQLite trên điện thoại tính xong trong vài mili-giây.

Để loại bỏ các lượt gọi mạng dư thừa mà không làm mất tính linh hoạt ở câu hỏi khó, nhóm xây dựng bộ định tuyến truy vấn tất định đặt ngay tại cửa ngõ ứng dụng. Chuỗi đầu vào được chuẩn hóa về chữ thường, bỏ dấu phụ để kháng lỗi gõ phím và đổi các cụm số đọc bằng lời (từ nhánh STT) sang chữ số. Tiếp đó, bộ định tuyến giải quyết ngay trên SQLite các câu tra cứu thống kê chuẩn và lệnh ghi thu chi rõ ràng, đồng thời giữ nguyên tắc bảo thủ là đẩy lên LLM mọi câu ghép, câu phân tích nguyên nhân hoặc lệnh ghi còn mơ hồ theo thuật toán dưới đây.

Thuật toán: Định tuyến có chốt an toàn cho lệnh ghi

```text
vào: câu q; cơ sở dữ liệu trên máy DB
q' ← chuẩn hóa q (chữ thường, bỏ dấu, đổi số đọc thành chữ số)
nếu q' là lệnh ghi đơn giản, đủ số tiền và không mơ hồ: ghi vào DB, kết thúc
nếu q' có dấu hiệu ghi, có từ phân tích hoặc ghép nhiều ý: chuyển lên LLM
nếu q' khớp một ý định tra cứu chuẩn: đọc DB rồi trả lời
nếu không khớp, đọc DB lỗi hoặc quá 2 giây: chuyển lên LLM
```

Điểm thiết kế then chốt của thuật toán là **chốt chặn bất đối xứng cho lệnh ghi**: chuyển nhầm một câu hỏi tra cứu lên đám mây chỉ tốn thêm một lượt API, nhưng nhận nhầm lệnh ghi phức tạp thành câu tra cứu hoặc ghi sai số tiền sẽ làm hỏng sổ sách tài chính của người dùng. Do đó, khi có dấu hiệu xung đột, hệ thống luôn chọn phương án an toàn là chuyển lên LLM. Đường đi của một yêu cầu hội thoại khi phối hợp KT4 và KT5 được minh họa ở hình dưới đây.

![Luồng xử lý câu hỏi trước và sau tối ưu](hinh_v5/h4_2_luong_tro_ly.png)
Hình: Luồng xử lý câu hỏi trước và sau tối ưu

Sơ đồ cho thấy chuỗi ba lượt gọi LLM tuần tự trước tối ưu đã được thay bằng luồng rẽ nhánh phân tầng gọn nhẹ, trong đó các câu tra cứu chuẩn và lệnh ghi rõ ràng đi theo nhánh trên cùng để kết thúc ngay tại máy với 0 lượt gọi mạng. Trong mã nguồn, bộ khớp ý định tra cứu nằm tại `localIntent`, bộ phân tích lệnh ghi nằm tại `LocalWriteParser` và bộ điều phối (kèm ngưỡng quá hạn 2 giây) nằm trong `local_chat_router.dart`. Khác với FrugalGPT hay Hybrid LLM cần mô hình nhỏ và kho dữ liệu gán nhãn lớn để huấn luyện bộ định tuyến, nhóm tận dụng trực tiếp truy vấn SQLite không tốn token cùng bộ luật tất định kiểm thử được bằng unit test. Sự đánh đổi là phạm vi xử lý cục bộ chỉ bao phủ các mẫu câu đã định nghĩa, còn cách diễn đạt tự do ngoài mẫu sẽ chuyển sang đám mây.

## 3.7 KT5: Hợp nhất lượt gọi LLM bằng nạp trước ngữ cảnh (prefetch) và tối ưu prompt

Với những câu hỏi phân tích, giải thích nguyên nhân hoặc lập kế hoạch chi tiêu mà KT4 chủ động chuyển lên đám mây, chi phí vẫn còn cao nếu duy trì lối gọi công cụ nhiều vòng giữa điện thoại và máy chủ. Mỗi lần LLM dừng lại yêu cầu đọc thêm dữ liệu là một vòng cộng dồn độ trễ mạng kèm toàn bộ phần `system prompt` lặp lại. Để rút ngắn nhánh đám mây xuống chỉ còn một lượt gọi LLM duy nhất, nhóm kết hợp cơ chế nạp trước dữ kiện (`prefetch`) phía máy khách với kỹ thuật tối ưu prompt phía máy chủ.

Cụ thể, với câu hỏi chỉ đọc cần gọi mạng, ứng dụng quét nhanh từ khóa chủ đề và mốc thời gian qua hàm `guessTools` để dự đoán tối đa hai nguồn số liệu liên quan nhất, rồi gọi `prefetchChatFacts` truy vấn sẵn bản tóm tắt từ SQLite đính kèm trực tiếp vào ngữ cảnh gửi lên LLM trong một lượt duy nhất. Song song đó, prompt hệ thống được biên tập lại theo bố cục đặt phần chỉ dẫn tĩnh cố định lên đầu (thân thiện với bộ nhớ đệm tiền tố), gộp quy tắc trùng lặp và đặt trần độ dài đầu ra, giúp giảm kích thước prompt tĩnh từ 3.177 xuống còn 1.791 ký tự mà vẫn giữ nguyên mọi chốt an toàn dữ liệu. Khác với LLMCompiler tốn riêng một lượt gọi LLM để sinh kế hoạch công cụ, cách nạp trước theo từ khóa tận dụng lược đồ bảng cố định của ứng dụng tài chính nên không phát sinh lượt gọi lập kế hoạch. Mọi truy vấn nạp trước đều chỉ đọc và chạy dưới vài chục mili-giây; nếu câu hỏi quá trừu tượng khiến ứng dụng đoán thiếu nguồn dữ liệu, hệ thống tự động quay về luồng gọi công cụ thông thường để bảo toàn chất lượng câu trả lời.

## 3.8 Hai phiên bản để so sánh

Để kiểm chứng minh bạch hiệu quả tổng hợp của năm kỹ thuật và phục vụ demo trực tiếp mà không gây nghi ngờ về khác biệt môi trường hay dữ liệu, nhóm đóng gói hai phiên bản APK độc lập là **"Trước tối ưu"** và **"Sau tối ưu"** từ cùng một nhánh mã nguồn. Cả hai bản dùng chung toàn bộ giao diện, lược đồ SQLite, dữ liệu mẫu khởi tạo và tầng trích xuất KT3, chỉ khác nhau ở cấu hình bật/tắt các kỹ thuật tối ưu lúc biên dịch như bảng dưới đây.

Bảng: Khác biệt giữa hai phiên bản

| Kỹ thuật | Trước tối ưu | Sau tối ưu |
|---|---|---|
| KT1 – OCR | VieSVTR FP32 | VieSVTR INT8 tĩnh |
| KT1 – Giọng nói (STT) | Zipformer FP32, bật Memory Arena | Zipformer INT8 động, tắt arena, dùng lại vùng đệm |
| KT2 – Điều phối CPU | Đọc tuần tự từng dòng, 4 luồng mỗi dòng | Song song 4 dòng cùng lúc, 1 luồng mỗi dòng |
| KT3 – Trích xuất KIE | Giống nhau (trích xuất lai có mức tin cậy) | Giống nhau (trích xuất lai có mức tin cậy) |
| KT4 và KT5 – Trợ lý | Câu nào cũng gọi LLM nối tiếp nhiều lượt | Định tuyến cục bộ trước, nạp sẵn ngữ cảnh gộp lượt |

Cách thiết kế đối chứng này giúp phép so sánh khách quan và thuyết phục: bản "Trước tối ưu" phản ánh đúng lối tích hợp AI mặc định phổ biến ngoài thực tế (trọng số FP32 gốc, Memory Arena mặc định, chạy tuần tự và gọi LLM nhiều lượt), còn bản "Sau tối ưu" kích hoạt đồng bộ tổ hợp kỹ thuật của nhóm. Hai bản APK có mã định danh gói riêng để cài đặt và chạy song song trên cùng một chiếc điện thoại thật, loại bỏ sai số do khác biệt phiên bản Android, nhiệt độ nền hay chất lượng mạng khi bước sang Chương 4.

# CHƯƠNG 4: THỰC NGHIỆM, SO SÁNH VÀ ĐÁNH GIÁ

## 4.1 Thiết kế thực nghiệm

Để trả lời thuyết phục bốn câu hỏi nghiên cứu ở Chương 1 mà không bị chồng chéo giữa nhiều phép đo nhỏ lẻ, nhóm tổ chức thực nghiệm theo hai cấp độ bổ trợ nhau. Cấp độ thứ nhất đo chuyên sâu từng kỹ thuật trên các bộ dữ liệu tiếng Việt quy mô lớn nhằm tách bạch tác động của lượng tử hóa, điều phối luồng, trích xuất lai và định tuyến hội thoại. Cấp độ thứ hai đo tích hợp đối chứng hai bản APK "Trước tối ưu" và "Sau tối ưu" trên cùng một máy để phản ánh trải nghiệm thực tế của người dùng cuối. Danh mục năm phép đo chính được tóm tắt ở bảng dưới đây.

Bảng: Các phép đo chính

| Phép đo | Thiết bị | Dữ liệu | Trả lời |
|---|---|---|---|
| Kiểu số của mô hình đọc hóa đơn | POCO C40 | 454 ảnh hóa đơn | CH1, CH3 |
| Cách đọc nhiều dòng chữ | Redmi Note 11 | 30 ảnh | CH2 |
| Mô hình giọng nói | POCO C40 | 2.500 câu, 30.775 từ | CH1 |
| Trợ lý hội thoại | Redmi Note 11 | 100 câu hỏi | CH4 |
| Hai phiên bản ứng dụng | Redmi Note 11 | 30 ảnh, 30 câu nói, 100 câu hỏi | Tổng hợp |

Cả hai thiết bị vật lý gồm Xiaomi POCO C40 (Android 11) và Redmi Note 11 (Android 13, Snapdragon 680 gồm 4 nhân lớn và 4 nhân nhỏ) đều thuộc đúng phân khúc điện thoại phổ thông 4 GB RAM. Tập 454 ảnh hóa đơn tiếng Việt được gộp từ hai nguồn công khai là MC-OCR (213 ảnh thuộc tập kiểm thử khóa) và UIT-MLReceipts (241 ảnh hóa đơn bán lẻ). Trước khi chấm tự động, nhóm đối chiếu từng ảnh gốc để hiệu đính 69 nhãn bị lệch và thống nhất quy ước trường tổng tiền theo đúng số tiền thực tế khách phải trả sau làm tròn. Ở toàn bộ phép đo độ trễ, lượt chạy đầu tiên ngay sau khi khởi tạo mô hình đều được loại trừ để không lẫn thời gian nạp tệp, và thời gian xử lý được báo cáo qua cả hai mốc phân vị p50 và p95.

## 4.2 Đọc chữ trong ảnh: thời gian CPU

### a) Lượng tử hóa mô hình (KT1)

Để cô lập ảnh hưởng của kiểu biểu diễn số đối với chuỗi OCR và KIE trên điện thoại thật, nhóm chạy trọn 454 ảnh hóa đơn trên POCO C40 qua ba lượt đo độc lập ứng với ba biến thể FP32, FP16 và INT8. Tiến trình ứng dụng được dừng sạch trước mỗi lượt để đo đúng bộ nhớ nền; cả ba cấu hình đều dùng chung mô hình phát hiện dòng chữ FP32 và bật song song 4 dòng chữ để mọi khác biệt chỉ đến từ kiểu số của VieSVTR và Layout-mMiniLM.

Đáng chú ý, mức tiêu thụ RAM trên Android được theo dõi bằng chỉ số **PSS** (Proportional Set Size — phần bộ nhớ riêng của tiến trình cộng phần thư viện dùng chung theo tỷ lệ thực) thay vì VmRSS, vì trên máy 4 GB RAM cơ chế chia sẻ thư viện hệ thống và nén trang nhớ zRAM thường làm VmRSS bị nhiễu, dễ gây hiểu nhầm về mức RAM mô hình thực sự chiếm giữ. Kết quả đo toàn diện trên 454 ảnh được trình bày ở bảng dưới đây.

Bảng: Đọc hóa đơn trên POCO C40 với ba kiểu số, 454 ảnh

| Chỉ số | FP32 | FP16 | INT8 |
|---|---|---|---|
| Dung lượng ba mô hình | 95,96 MB | 49,04 MB | 27,20 MB |
| Thời gian p50 | 13,83 giây | 11,50 giây | 4,91 giây |
| Thời gian p95 | 35,01 giây | 27,78 giây | 12,02 giây |
| RAM PSS sau khi nạp mô hình | 260,7 MB | 189,0 MB | 151,7 MB |
| RAM PSS tối đa trong 454 ảnh | 645,8 MB | 691,6 MB | 594,3 MB |
| Tổng tiền đúng | 409/421 | 408/421 | 410/421 |
| Đúng cả tổng tiền, ngày, cửa hàng | 362/396 | 362/396 | 369/396 |

Bảng kết quả trên thiết bị thật rút ra ba phát hiện quan trọng. Thứ nhất, biến thể INT8 rút ngắn trung vị p50 từ 13,83 giây xuống còn 4,91 giây (nhanh gấp 2,82 lần FP32), trong khi FP16 dù thu gọn gần một nửa dung lượng tệp nhưng tốc độ cải thiện rất ít. Thứ hai, đo bằng PSS cho thấy INT8 giảm vững chắc bộ nhớ ở cả trạng thái tĩnh ngay sau khi nạp mô hình (từ 260,7 MB xuống 151,7 MB, tiết kiệm 109,0 MB) lẫn đỉnh PSS suốt 454 ảnh (từ 645,8 MB xuống 594,3 MB, tiết kiệm 51,5 MB). Ngược lại, FP16 lại đẩy đỉnh PSS lên cao nhất tới 691,6 MB vì CPU ARM phổ thông của máy thiếu nhân tính FP16 nguyên bản cho các tầng Transformer, buộc ONNX Runtime phải chèn nhiều nút ép kiểu FP16 ↔ FP32 kèm vùng đệm trung gian 32 bit. Thứ ba, độ chính xác của INT8 hoàn toàn không suy giảm so với FP32 trên cả tổng tiền đơn lẻ (410/421, đạt 97,4%) lẫn khớp đồng thời ba trường chính (369/396, đạt 93,2%); do khoảng chênh 7 ảnh còn nhỏ, nhóm ghi nhận thận trọng là độ chính xác tương đương bản gốc.

### b) Song song hóa mức tác vụ trên CPU đa nhân (KT2)

Để tách riêng đóng góp của chiến lược chia luồng KT2 khỏi lượng tử hóa, nhóm giữ nguyên mô hình VieSVTR INT8 tĩnh và đo đối chứng hai cách phân bổ 4 luồng CPU trên Redmi Note 11 với 30 ảnh hóa đơn thực tế. Khi chuyển từ đọc tuần tự từng dòng (4 luồng nội bộ mỗi dòng) sang đọc song song 4 dòng cùng lúc (1 luồng mỗi dòng), thời gian trung vị p50 giảm từ 5,24 giây xuống 3,69 giây (-29,6%) và phân vị p95 giảm từ 11,08 giây xuống 7,44 giây (-32,9%). Chuỗi chữ nhận dạng và bốn trường thông tin trích xuất trùng khớp tuyệt đối trên cả 30/30 ảnh, đổi lại mức RAM tối đa tăng thêm 28 MB (từ 469 MB lên 497 MB) do bốn luồng giữ đồng thời bốn vùng đệm giải mã. Kết quả này trả lời dứt khoát cho câu hỏi CH2: với tác vụ gồm nhiều suy luận nhỏ độc lập trên CPU di động, song song hóa mức tác vụ hiệu quả hơn rõ rệt so với chia nhiều luồng bên trong từng suy luận đơn lẻ, đồng thời bảo toàn tuyệt đối độ chính xác.

### c) Trích xuất thông tin lai theo bố cục 2D và phân tầng độ tin cậy (KT3)

Nhằm đánh giá trực tiếp hiệu quả của KT3 ngay trên đầu ra điện thoại thật thay vì số đo gián tiếp trên máy tính, nhóm thực hiện phép đối chứng tắt và bật thành phần xác suất bố cục Layout-mMiniLM INT8 trên chính tập kết quả OCR 454 ảnh thu từ POCO C40 với cùng bộ nhãn tiền thực trả. Khi chỉ dùng bộ luật từ khóa và vị trí mà không có mô hình bố cục, tỷ lệ trích xuất đúng tổng tiền chỉ đạt 345/421 ảnh (82,0%), tên cửa hàng đạt 363/442 ảnh (82,1%), địa chỉ đạt 249/394 ảnh (63,2%) và đúng đồng thời cả ba trường chính chỉ dừng ở 251/396 ảnh (63,4%).

Khi bật cơ chế trích xuất lai của KT3 (chỉ tốn thêm trung vị 156 ms thời gian CPU mỗi ảnh trên POCO C40), độ chính xác tăng mạnh đồng loạt ở mọi trường: tổng tiền lên 410/421 ảnh (97,4%), cửa hàng lên 428/442 ảnh (96,8%), địa chỉ lên 342/394 ảnh (86,8%), ngày lập đạt 415/432 ảnh (96,1%) và đúng đồng thời cả ba trường chính tăng vọt lên 369/396 ảnh (93,2%). Xét riêng hiệu quả phân tầng độ tin cậy trên 421 hóa đơn có nhãn tổng tiền, nhóm tin cậy cao bao phủ 399/421 ảnh (94,8%) và đạt độ chính xác 394/399 ảnh (98,7%), còn 22 hóa đơn rơi vào nhóm tin cậy trung bình và thấp chỉ đạt 16/22 ảnh (72,7%) sẽ được giao diện tô cảnh báo để người dùng kiểm tra lại. Các con số này trả lời trọn vẹn câu hỏi CH3 về cách bảo đảm độ tin cậy khi chạy mô hình nhỏ trên thiết bị.

## 4.3 Nhận dạng giọng nói: RAM và dung lượng

Chuyển sang tác vụ nhận dạng giọng nói có điểm nghẽn chính ở dung lượng và bộ nhớ lúc chạy, nhóm đo kiểm mô hình chuỗi Zipformer trên POCO C40 với tập 2.500 câu nói tiếng Việt (30.775 từ ghép từ sáu nguồn ngữ liệu chuẩn và hội thoại tài chính). Phép đo đối chiếu ba cấu hình nối tiếp: bản gốc FP32 mặc định, bản chỉ áp dụng lượng tử hóa INT8 động, và bản tối ưu hoàn chỉnh kết hợp INT8 động với tắt Memory Arena và tái sử dụng vùng đệm. Biến chuyển của dung lượng mô hình, RAM trung bình và thời gian giải mã trung bình mỗi câu được thể hiện ở hình dưới đây.

![Dung lượng, RAM và thời gian nhận dạng giọng nói trên POCO C40](hinh_v5/h5_2_giong_noi_poco.png)
Hình: Dung lượng, RAM và thời gian nhận dạng giọng nói trên POCO C40

Biểu đồ trên tập 2.500 câu tách bạch rất rõ tác động của nén trọng số và quản lý bộ nhớ runtime. Từ bản gốc FP32 sang bản tối ưu hoàn chỉnh, tổng dung lượng ba tệp mô hình giảm hơn ba lần (101,45 MB xuống 30,04 MB), RAM trung bình giảm hơn một nửa (548,90 MB xuống 251,43 MB) và thời gian giải mã trung bình giảm từ 928,77 ms xuống 745,96 ms, trong khi tỷ lệ lỗi từ WER giữ gần như không đổi (5,14% và 5,12%). Quan sát cột giữa của biểu đồ RAM cho thấy nếu chỉ chuyển sang INT8 mà giữ nguyên Memory Arena mặc định thì RAM trung bình vẫn neo cao ở 453,56 MB; phép thử tách yếu tố trên tập con 120 câu xác nhận chính việc tắt Memory Arena đã kéo RAM trung bình từ 349 MB xuống 259 MB nhờ giải phóng kịp thời vùng đệm sau các câu nói dài. Tổng hợp kết quả này cùng mục 4.2a để trả lời câu hỏi CH1: lượng tử hóa INT8 mang lại mức giảm dung lượng ổn định khoảng 70% trên mọi kiến trúc, nhưng hiệu quả tốc độ và RAM lúc chạy phụ thuộc quyết định vào loại lượng tử hóa, dòng CPU và cấu hình cấp phát bộ nhớ của runtime.

## 4.4 Trợ lý hội thoại: số lượt gọi

Với tác vụ trợ lý hội thoại lai thiết bị – đám mây, nhóm đo tự động trên Redmi Note 11 với bộ 100 câu tiếng Việt phủ đủ năm nhóm tình huống: 36 câu tra cứu số liệu trực tiếp, 18 câu phân tích suy luận, 12 câu diễn đạt mơ hồ thiếu ngữ cảnh, 10 câu ngoài phạm vi tài chính và 24 lệnh ghi thu chi. Hai phiên bản chạy trên hai tài khoản độc lập được nạp cùng dữ liệu ban đầu; các câu chỉ đọc chạy trước rồi mới tới nhóm lệnh ghi để số dư không bị xáo trộn giữa chừng. Kết quả đo lường được tổng hợp ở bảng dưới đây.

Bảng: Trợ lý trước và sau tối ưu, 100 câu trên Redmi Note 11

| Chỉ số | Trước tối ưu | Sau tối ưu |
|---|---|---|
| Số lượt gọi LLM | 223 | 49 |
| Tổng token | 313.509 | 59.789 |
| Câu không cần gọi mạng | 7/100 | 58/100 |
| Thời gian p95 | 17,1 giây | 10,9 giây |
| Câu trả lời đúng số liệu | 33/37 | 37/37 |
| Lệnh ghi bị định tuyến nhầm | 0/24 | 0/24 |

Kết quả cho thấy sự dịch chuyển rõ rệt về nơi xử lý truy vấn: số câu giải quyết hoàn toàn trên điện thoại tăng từ 7/100 lên 58/100 câu, qua đó cắt giảm 78,0% tổng số lượt gọi LLM (từ 223 xuống 49 lượt), tiết kiệm 80,9% tổng lượng token và hạ độ trễ p95 từ 17,1 giây xuống 10,9 giây. Bóc tách nhật ký đường đi từng yêu cầu cho thấy tầng định tuyến cục bộ KT4 loại bỏ trọn 131 lượt gọi của các câu tra cứu và ghi đơn giản, còn kỹ thuật nạp trước ngữ cảnh kèm tối ưu prompt KT5 rút số lượt gọi của 42 câu phức tạp vẫn phải lên mạng từ 92 xuống còn 49 lượt (gần một lượt gọi mỗi câu). Về chất lượng, tỷ lệ trả lời khớp số liệu đạt tuyệt đối 37/37 câu kiểm định số (bản trước tối ưu đạt 33/37 do bốn lần LLM gọi thiếu công cụ rồi báo nhầm chưa có dữ liệu) và giữ an toàn tuyệt đối 0/24 lệnh ghi định tuyến sai. Riêng với 30 câu hỏi mở thuộc nhóm suy luận và mơ hồ do một thành viên chấm theo thang 0–2, tổng điểm tăng từ 30/60 lên 42/60 điểm (nhóm ghi nhận hạn chế là chưa có người chấm chéo thứ hai). Những bằng chứng trên trả lời thuyết phục câu hỏi CH4.

## 4.5 So sánh tổng hợp

Sau khi tách đo từng kỹ thuật, nhóm chạy phiên đo tổng hợp đặt hai bản APK "Trước tối ưu" và "Sau tối ưu" song song trên cùng điện thoại Redmi Note 11 để đánh giá trải nghiệm người dùng cuối trên một phần cứng thống nhất. Kịch bản gồm 30 ảnh hóa đơn, 30 câu ghi âm giọng nói thực tế và 100 câu hỏi trợ lý. Bức tranh cải thiện trên cả bốn chiều tài nguyên được tổng hợp ở bảng dưới đây.

Bảng: Tổng hợp mức cải thiện trên Redmi Note 11

| Chỉ số | Tác vụ | Trước tối ưu | Sau tối ưu | Thay đổi |
|---|---|---|---|---|
| Thời gian | Đọc hóa đơn, p50 | 7,16 giây | 3,70 giây | -48,3% |
| | Giọng nói, trung bình | 382 ms | 396 ms | +3,7% |
| | Trợ lý, p95 | 17,1 giây | 10,9 giây | -36,6% |
| RAM | Giọng nói, trung bình | 368 MB | 199 MB | -45,9% |
| | Đọc hóa đơn, tối đa | 434 MB | 458 MB | +5,6% |
| Dung lượng | Mô hình OCR và giọng nói | 132,1 MB | 38,0 MB | -71,2% |
| | Tệp APK | 220,9 MB | 129,0 MB | -41,6% |
| Lượt gọi mạng | Trợ lý, 100 câu | 223 | 49 | -78,0% |

Nhìn vào bảng tổng hợp, các điểm nghẽn mục tiêu đều được giải tỏa mạnh, song có hai chỉ số tăng nhẹ được nhóm giữ nguyên và giải thích thẳng thắn dưới góc độ đánh đổi hệ thống. Thứ nhất, RAM tối đa khi đọc hóa đơn trên Redmi Note 11 tăng 5,6% (434 MB lên 458 MB): đây là đánh đổi chủ động của KT2 khi chạy song song bốn dòng chữ để đổi lấy mức giảm gần một nửa thời gian p50 (7,16 giây xuống 3,70 giây), và ngưỡng 458 MB vẫn nằm gọn trong vùng an toàn của máy 4 GB RAM. Thứ hai, thời gian nhận dạng giọng nói trung bình trên Redmi Note 11 chậm hơn 3,7% (382 ms lên 396 ms, khác với POCO C40 vốn nhanh hơn gần 20%): trên chip Snapdragon 680 đã xử lý câu ngắn dưới 400 ms, chi phí tính thang đo kích hoạt mỗi lượt của INT8 động ngang ngửa phần thời gian tiết kiệm từ phép nhân số nguyên. Đổi lại, độ chênh 14 ms gần như không thể cảm nhận bằng tai này giúp giảm tới 45,9% RAM trung bình và cắt bỏ hơn 94 MB dung lượng bộ cài. Sự ổn định của mức cải thiện thời gian đọc hóa đơn trên từng ảnh được thể hiện ở hình dưới đây.

![Thời gian đọc từng hóa đơn trước và sau tối ưu](hinh_v5/h5_3_ocr_30_anh.png)
Hình: Thời gian đọc từng hóa đơn trước và sau tối ưu

Đồ thị phân bố theo từng ảnh cho thấy các điểm xanh của bản sau tối ưu luôn nằm thấp hơn hẳn các điểm cam của bản trước tối ưu trên toàn bộ 30/30 mẫu thử mà không có ca suy thoái cục bộ nào. Đặc biệt, khoảng cách giữa hai bản mở rộng rõ rệt khi tiến về bên phải trục hoành, chứng tỏ hóa đơn càng dài và nhiều dòng mặt hàng thì hiệu ứng cộng hưởng giữa KT1 và KT2 càng tiết kiệm nhiều giây chờ đợi. Để kiểm chứng trực quan khi demo, hai bản APK còn truyền số đo độ trễ và RAM theo thời gian thực qua USB về màn hình theo dõi đối chứng trên máy tính như hình dưới đây.

[HÌNH: nhóm chụp]
Hình: Trang theo dõi số đo của hai phiên bản khi chạy demo

Màn hình theo dõi hiển thị song song hai cột số liệu của hai phiên bản ngay khi người thao tác quét cùng một hóa đơn hoặc gửi cùng một câu hỏi, giúp kiểm chứng minh bạch sự đánh đổi giữa tốc độ, RAM và lượt gọi mạng trong điều kiện vận hành sống. Đối chiếu xu hướng thực nghiệm của nhóm với các công trình đã khảo sát ở Chương 2 (chỉ so xu hướng do khác biệt phần cứng và dữ liệu), kết quả có độ nhất quán khoa học cao: mức thu gọn dung lượng đạt 3,8 lần ở cụm OCR và 3,4 lần ở cụm giọng nói, tiệm cận ngưỡng lý thuyết 4 lần khi chuyển từ 32 bit sang 8 bit. Ở tầng lập lịch CPU, hiện tượng cấp 4 luồng cho một dòng chữ ngắn chỉ nhanh hơn 2,4 lần hoàn toàn khớp với luận điểm về chi phí đồng bộ của AsyMo, và chuyển sang song song mức tác vụ mang lại thêm 30% mức giảm p50. Riêng ở tầng hội thoại, trong khi Hybrid LLM công bố giảm tới 40% lượt gọi trên hội thoại mở đa chủ đề, kiến trúc phân tầng của nhóm giảm tới 78,0% nhờ khai thác miền dữ liệu tài chính cá nhân có cấu trúc rõ và nằm sẵn trong SQLite trên máy.

## 4.6 Đánh đổi và hạn chế

Toàn bộ chuỗi thực nghiệm cho thấy không có kỹ thuật tối ưu vạn năng nào cải thiện đồng thời mọi chỉ số trên mọi dòng máy. Bản chất của tối ưu phần mềm di động là xác định đúng tài nguyên đang làm nghẽn trải nghiệm để dùng tài nguyên còn dư bù đắp sang, hoặc tận dụng tri thức miền hẹp để loại bỏ phép tính tổng quát đắt đỏ. Phần lợi ích cốt lõi, đánh đổi và điều kiện áp dụng của năm kỹ thuật được đúc kết ở bảng dưới đây.

Bảng: Đánh đổi và điều kiện áp dụng của từng kỹ thuật

| Kỹ thuật | Được gì | Mất gì | Nên dùng khi |
|---|---|---|---|
| KT1 | Dung lượng giảm khoảng 70–74%, giảm rõ RAM PSS | Tốc độ tùy dòng chip (giọng nói chậm hơn 3,7% trên Redmi) | Cần thu gọn APK hoặc giảm áp lực RAM trên máy phổ thông |
| KT2 | Độ trễ p50 giảm khoảng 30%, đầu ra giữ nguyên | RAM tối đa lúc chạy tăng thêm 28 MB | Tác vụ gồm nhiều suy luận nhỏ, độc lập nhau |
| KT3 | Nâng mạnh độ đúng trích xuất, lọc riêng nhóm ảnh khó | Phải thiết kế tập luật riêng cho từng loại chứng từ | Trích xuất vài trường cố định và có bước người dùng xác nhận |
| KT4 | Câu tra cứu chuẩn phản hồi cục bộ trong khoảng 20 ms | Chỉ bao phủ được các cấu trúc câu đã định nghĩa mẫu | Truy vấn lặp lại theo mẫu và dữ liệu nằm sẵn trên máy |
| KT5 | Gộp các câu hỏi phức tạp còn khoảng một lượt gọi LLM | Phụ thuộc vào độ chính xác của bước đoán nguồn dữ liệu | Miền dữ liệu có cấu trúc rõ, đoán trước được bảng cần đọc |

Về khả năng tổng quát hóa, ba kỹ thuật KT1, KT2 và KT5 tác động vào tầng mô hình, điều phối luồng và quy trình gọi công cụ nên có thể áp dụng lại gần như nguyên vẹn sang các bài toán khác như đọc đơn thuốc, dịch thuật ngoại tuyến hay trợ lý lịch học; trong khi KT3 và KT4 gắn với ngữ nghĩa nghiệp vụ nên cần biên soạn lại từ khóa và luật cho miền mới.

Bên cạnh đó, báo cáo thẳng thắn ghi nhận năm hạn chế về phạm vi thực nghiệm: (1) tập luật hỗ trợ trong KT3 được tinh chỉnh trên chính bộ 454 ảnh hóa đơn nên tỷ lệ 97,4% có thể giảm nhẹ khi gặp mẫu phiếu của chuỗi cửa hàng hoàn toàn mới; (2) phép đối chứng hai bản APK mới chạy trên một máy Redmi Note 11 với cỡ mẫu 30 ảnh và 30 câu nói còn khiêm tốn; (3) KT4 và KT5 được bật đo đồng thời và tách đóng góp lượt gọi qua nhật ký thay vì chạy đủ bốn cấu hình tổ hợp; (4) kịch bản 100 câu hỏi trợ lý mới chạy một lượt mỗi bản do giới hạn hạn mức API; và (5) nhóm chưa đo được trực tiếp mức tiêu hao điện năng (mWh) trên pin.

# KẾT LUẬN

Toàn bộ nghiên cứu và thực nghiệm của đề tài xoay quanh mối quan hệ cốt lõi: **chi phí của một tính năng AI = số lần suy luận × chi phí mỗi lần suy luận, với điều kiện kết quả vẫn đủ đúng**. Thông qua việc triển khai trên ba tác vụ đại diện có dạng tải khác nhau trong cùng một ứng dụng quản lý tài chính cá nhân, báo cáo cho thấy mỗi điểm nghẽn tài nguyên trên di động đòi hỏi một hướng can thiệp đúng chỗ thay vì áp dụng rập khuôn một kỹ thuật duy nhất.

Kết quả đo kiểm trên điện thoại Android phổ thông RAM 4 GB đã giải đáp đầy đủ bốn câu hỏi nghiên cứu. Với **CH1**, lượng tử hóa INT8 kết hợp tối ưu bộ nhớ giúp thu gọn hơn 70% dung lượng mô hình và giảm rõ mức chiếm dụng bộ nhớ thực PSS mà vẫn giữ vững độ chính xác; tuy nhiên biên độ tăng tốc phụ thuộc mạnh vào kiến trúc mạng, dòng chip và đặc biệt vào việc tắt Memory Arena đối với mô hình chuỗi. Với **CH2**, khi tác vụ gồm hàng chục suy luận nhỏ độc lập như OCR đa dòng, song song hóa mức tác vụ (4 dòng × 1 luồng) rút ngắn khoảng 30% độ trễ p50 so với chia 4 luồng nội bộ mà không gây sai lệch ký tự như gom lô có đệm.

Với **CH3**, thực nghiệm trên 454 ảnh hóa đơn của POCO C40 khẳng định việc kết hợp mô hình bố cục 2D siêu nhẹ với bộ luật nghiệp vụ nâng tỷ lệ trích xuất đúng đồng thời ba trường chính từ 63,4% lên 93,2%, đồng thời phân tầng độ tin cậy đạt độ đúng 98,7% trên nhóm tin cậy cao (bao phủ 94,8% số mẫu) và tách riêng nhóm hóa đơn khó để người dùng rà soát. Với **CH4**, kiến trúc định tuyến ưu tiên SQLite kết hợp nạp trước ngữ cảnh và tối ưu prompt cắt giảm 78,0% số lượt gọi LLM cùng 80,9% tổng token trên bộ 100 câu, đạt 37/37 câu đúng số liệu và giữ an toàn tuyệt đối 0/24 lệnh ghi nhầm. Đặt hai bản ứng dụng chạy song song trên Redmi Note 11, quy trình năm kỹ thuật giảm 48,3% độ trễ p50 đọc hóa đơn, 45,9% RAM trung bình nhận dạng giọng nói, 36,6% độ trễ p95 trợ lý và thu gọn 41,6% kích thước APK.

Đề tài đúc kết ba bài học thực tiễn cho phát triển AI di động: luôn đo phân rã để tìm đúng điểm nghẽn trước khi tối ưu; bắt buộc kiểm chứng bằng chỉ số phù hợp (như PSS trên Android) trực tiếp trên thiết bị thật thay vì ngoại suy từ máy tính; và chấp nhận các đánh đổi hợp lý khi một vài chỉ số phụ đi ngược chiều (như đỉnh RAM quét hóa đơn tăng 5,6% hay độ trễ giọng nói trên Redmi tăng 3,7%). Hướng phát triển tiếp theo là thu thập tập hóa đơn hoàn toàn mới để kiểm định độc lập KT3, mở rộng phép đo sang nhiều dòng chip kèm thiết bị đo điện năng pin, và xây dựng cơ chế tự động co giãn số luồng đọc song song theo lượng RAM khả dụng lúc chạy.

# TÀI LIỆU THAM KHẢO

- X. Wang, Z. Tang, J. Guo, T. Meng, C. Wang, T. Wang, W. Jia. Empowering Edge Intelligence: A Comprehensive Survey on On-Device AI Models. arXiv:2503.06027, 2025.
- M. Xu và cộng sự. A First Look at Deep Learning Apps on Smartphones. WWW 2019, arXiv:1812.05448.
- M. Almeida và cộng sự. Smart at what cost? Characterising Mobile Deep Neural Networks in the wild. IMC 2021, arXiv:2109.13963.
- S. Laskaridis và cộng sự. MELTing point: Mobile Evaluation of Language Transformers. MobiCom 2024, arXiv:2403.12844.
- B. Jacob et al. Quantization and Training of Neural Networks for Efficient Integer-Arithmetic-Only Inference. arXiv:1712.05877, 2017.
- A. Gholami, S. Kim, Z. Dong, Z. Yao, M. W. Mahoney, K. Keutzer. A Survey of Quantization Methods for Efficient Neural Network Inference. arXiv:2103.13630, 2021.
- M. Wang, S. Ding, T. Cao, Y. Liu, F. Xu. AsyMo: Scalable and Efficient Deep-Learning Inference on Asymmetric Mobile CPUs. MobiCom 2021. DOI 10.1145/3447993.3448625.
- Y. Xu et al. LayoutLM: Pre-training of Text and Layout for Document Image Understanding. KDD 2020, arXiv:1912.13318.
- Y. Geifman, R. El-Yaniv. Selective Classification for Deep Neural Networks. arXiv:1705.08500, 2017.
- L. Chen, M. Zaharia, J. Zou. FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance. arXiv:2305.05176, 2023.
- D. Ding et al. Hybrid LLM: Cost-Efficient and Quality-Aware Query Routing. arXiv:2404.14618, 2024.
- S. Kim et al. An LLM Compiler for Parallel Function Calling. arXiv:2312.04511, 2023.
- S. Han, H. Mao, W. J. Dally. Deep Compression: Compressing Deep Neural Networks with Pruning, Trained Quantization and Huffman Coding. arXiv:1510.00149, 2015.
- Y. Kang et al. Neurosurgeon: Collaborative Intelligence Between the Cloud and Mobile Edge. ASPLOS 2017. DOI 10.1145/3037697.3037698.
- Y. Zhang et al. PP-OCRv6: From 1.5M to 34.5M Parameters, Surpassing Billion-Scale VLMs on OCR Tasks. arXiv:2606.13108, 2026.
- MLCV Lab, Trường Đại học Công nghệ Thông tin, ĐHQG TP.HCM. VieSVTR, mô hình nhận dạng chữ tiếng Việt. Kho mã ngocthua830/viesvtr.
- Z. Yao et al. Zipformer: A Faster and Better Encoder for Automatic Speech Recognition. arXiv:2310.11230, 2023.
- Silero Team. Silero VAD: pre-trained enterprise-grade Voice Activity Detector. Kho mã snakers4/silero-vad.
- X.-S. Vu et al. MC-OCR Challenge: Mobile-Captured Image Document Recognition for Vietnamese Receipts. RIVF 2021. DOI 10.1109/RIVF51545.2021.9642077.
- UIT-MLReceipts: A Multilingual Benchmark for Detecting and Recognizing Key Information in Receipts. REV Journal on Electronics and Communications, 2023. DOI 10.21553/rev-jec.330.
- ONNX Runtime. Memory optimizations (CPU Memory Arena) and Thread management. https://onnxruntime.ai/docs/performance/tune-performance/memory.html

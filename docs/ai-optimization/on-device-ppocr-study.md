# Thử nghiệm ưu tiên: PP-OCRv6 trực tiếp trong ứng dụng Android

## Bài toán đã thu hẹp

Ảnh hóa đơn → OCR trên điện thoại → chọn **người bán, ngày và tổng thanh toán** → tạo bản nháp để người dùng kiểm tra. Không tự nhận diện hay phân loại từng mặt hàng trong thử nghiệm này; người dùng có thể nhập mặt hàng và danh mục nếu cần. Bản nháp không tự lưu thành giao dịch đã xác nhận.

Đây là tối ưu AI ở **nơi chạy model** và **cấu hình suy luận**: giảm lượt gọi cloud và byte ảnh gửi đi, kiểm soát độ trễ/RAM trên điện thoại. Phần chọn trường bằng luật là hậu xử lý, không được trình bày như thuật toán AI mới.

## Cơ sở và khả năng tích hợp

- [Bài báo PP-OCRv6](https://arxiv.org/abs/2606.13108) mô tả các mức tiny/small/medium dành cho edge đến server. [Tài liệu model](https://www.paddleocr.ai/latest/en/version3.x/algorithm/PP-OCRv6/PP-OCRv6.html) ghi tiếng Việt trong nhóm ngôn ngữ hỗ trợ; chất lượng hóa đơn Việt Nam vẫn cần đo riêng.
- [Android SDK chính thức](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/inference_deployment/cross_platform/android_deployment.en.md) dùng ONNX Runtime, có module `ppocr-sdk`, hỗ trợ tiny/small, AAR hoặc source module và trả text, box, confidence, thời gian detection/recognition. SDK yêu cầu minSdk 26; app hiện lấy `minSdk` từ Flutter nên cần kiểm trước khi tích hợp.
- [ONNX Runtime Mobile](https://onnxruntime.ai/docs/get-started/with-mobile.html) hỗ trợ Android; [tài liệu lượng tử hóa](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html) nêu rõ INT8 có thể chậm hơn tùy thiết bị. Bởi vậy phải so trên điện thoại thật.

## Mốc đã có

- `artifacts/ocr_step1/split.jsonl`: 811 ảnh `dev`, 313 ảnh `test`, có nhãn người bán/ngày/tổng.
- `artifacts/ocr_step1/dev150/summary_960.json`: tiny FP32 trả tổng theo luật 129/150 ảnh và đúng 108/129; small FP32 128/150 và đúng 114/128. Số này đo trên môi trường thử hiện có, **không phải số Android**.
- `artifacts/ocr_step1/dev150_int8/summary_960.json`: tiny INT8 giảm tệp model từ 6,24 MB còn 2,02 MB nhưng p50 thử hiện có tăng từ 1.104 lên 1.162 ms, số tổng đúng giảm từ 108 còn 98. INT8 chưa thể được coi là tối ưu tốc độ hoặc chất lượng.
- `HeuristicTextExtractor` hiện có thể lấy một tổng/ngày từ văn bản, nhưng gán `subtotal = total`, `tax = 0`; phép cộng khớp trong trường hợp này không phải bằng chứng rằng tổng OCR đúng. Cần cải thiện chọn đúng dòng tổng và để người dùng xem lại.

## Thí nghiệm một tuần

1. **Ngày 1:** chạy SDK Android gốc với 10–20 ảnh thật và ảnh MC-OCR trên điện thoại; xác nhận model, dấu tiếng Việt, minSdk, thời gian và bộ nhớ. Nếu không chạy được trên thiết bị, dừng hướng tích hợp.
2. **Ngày 2–3:** tích hợp SDK qua Kotlin `MethodChannel` vào luồng `ImportCoordinator.importImage` sau cờ thử nghiệm. Trả kết quả OCR có box/confidence; chọn người bán/ngày/tổng bằng hậu xử lý; tạo bản nháp `needsReview` với `lines = []` và danh mục để người dùng chọn. Android chạy local; web/iOS giữ luồng hiện tại.
3. **Ngày 4:** so tiny FP32, small FP32, tiny INT8 trên **cùng điện thoại** và cùng ảnh. Chỉ thử số luồng CPU hoặc độ phân giải sau khi đã có mốc từng model; không quy tác động của nhiều thay đổi cho riêng INT8.
4. **Ngày 5:** chốt cấu hình bằng `dev`; đánh giá một lần trên 313 ảnh `test`. Đo tỷ lệ đúng người bán/ngày/tổng, tỷ lệ thiếu trường, tỷ lệ người dùng phải sửa, thời gian từ chọn ảnh tới bản nháp, p50/p95, peak RSS, kích thước APK, byte mạng và thời gian mất kết nối.
5. **Ngày 6–7:** đo đối chứng với Gemini B1 trên một tập ảnh ghép cặp đã có kết quả thật. Demo trên điện thoại ở chế độ máy bay; báo rõ đánh đổi chất lượng. Nếu chất lượng local không đủ, giữ local OCR như lựa chọn offline/bản nháp có kiểm tra, không tự thay đường cloud mặc định.

**Kết luận chỉ được phép ghi theo số đo:** Có thể khẳng định đã tối ưu mạng/khả năng offline nếu ảnh không rời máy và app vẫn tạo bản nháp; tối ưu tốc độ/RAM chỉ khi đo trên điện thoại thật tốt hơn mốc; tối ưu chất lượng chỉ khi độ đúng trường hoặc thời gian người dùng sửa được cải thiện. Bỏ mặt hàng khỏi đầu ra có thể làm công việc nhập tay tăng, nên phải ghi rõ trong so sánh UX và không gọi đó là cải thiện toàn bộ hóa đơn.

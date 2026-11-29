# Phiếu nội bộ chuẩn bị trả lời hội đồng

Tài liệu làm việc riêng của nhóm. Bản báo cáo tổng hợp trình bày phương pháp, kết quả và nguồn số liệu theo đề cương.

| Câu hỏi có thể gặp | Cách trả lời ngắn | Hướng cải thiện nếu có thêm thời gian |
|---|---|---|
| Vì sao chỉ một phần các tuyến trong danh mục có baseline? | Phân biệt phạm vi danh mục và phạm vi xử lý có dữ liệu. Khi bảo vệ, mở bảng số tuyến và độ phủ theo ngày; chỉ khẳng định nguyên nhân của từng tuyến nếu đã kiểm tra bản ghi. | Lập bảng độ phủ GPS theo tuyến và theo khung giờ để chọn tuyến cần bổ sung. |
| Điểm số ETA phản ánh tập nào? | Chỉ đúng manifest v3 và ngày đánh giá. Lần huấn luyện hiện tại dùng cùng phần dữ liệu để chọn vòng dừng và tính các điểm đã công bố. Manifest sinh **27/11** nên số là **tham chiếu**; bản tái đo **29/11** (bốn mốc trạm chính xác) ở `test-exact-hops.csv` — nêu rõ tập mẫu khi so. | Dành riêng một khoảng thời gian muộn hơn để đánh giá mô hình đã khóa. |
| Khi xe vừa xuất bến, “vận tốc 5 phút” có đủ 5 phút không? | Bộ tính dùng lịch sử khả dụng theo quy tắc cửa sổ và kiểm tra khoảng trống. Phân biệt giá trị thiếu, vận tốc bằng 0 và giá trị từ cửa sổ một phần. Có thể minh họa bằng lý trình và timestamp của một xe. | Phân tích sai số theo tuổi lịch sử để biết lúc nào hai feature có giá trị nhất. |
| Sao web vẫn trực tiếp truy vấn GPS dù có Speed? | ETA cần vị trí mới theo tuyến đang xem. Speed tích lũy chuỗi quan sát nhiều phút kể cả khi không có người xem, phục vụ trích xuất đặc trưng lúc web mở lại. | Đo riêng chất lượng ETA trong vài phút đầu cho xe có và thiếu lịch sử. |
| Làm sao chứng minh lợi ích Parquet hoặc xử lý phân tán? | Số tệp, byte, phân vùng và số dòng chứng minh cách tổ chức dữ liệu. Muốn công bố tăng tốc phải có phép đo cùng truy vấn và cùng dữ liệu. | Đo một truy vấn theo tuyến/ngày trên cùng snapshot, ghi cấu hình máy, số lần lặp và thời gian trung vị. |
| Wall-time từng stage batch lấy thế nào, phạm vi nào? | Gọi nguyên `run_local_batch_pipeline`, chỉ **bấm giờ hàm stage của adapter** trong tiến trình nên **không sửa source**. Số là **subset** 2 ngày/2 tuyến, `workers=2` — **không phải toàn cỗ**. `silver` chiếm ~92% vì phải quét/parse JSONL thô. | Chạy trên nhiều ngày/tuyến để tách `baseline`/`features` đáng tin hơn (hiện `baseline` mỏng, chỉ 1 ngày fit). |

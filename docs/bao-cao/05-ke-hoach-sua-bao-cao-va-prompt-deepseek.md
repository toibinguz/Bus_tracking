# Kế hoạch hoàn thiện các bản thảo thiết kế

## 1. Phạm vi hiện tại

Tạm thời tập trung viết cấu trúc, thiết kế và luồng dữ liệu để giảng viên hoặc sinh viên khác đọc và hiểu dự án. Phát triển đủ nội dung về kiến trúc Lambda, lưu trữ/xử lý dữ liệu và cách giải bài toán ETA. Hoàn thiện từng phần trong [ban-thao/README.md](ban-thao/README.md) trước khi ghép toàn văn.

Các bản thảo thành phần hiện chỉ trình bày thiết kế. Những kết quả đo, thống kê quy mô dữ liệu, điểm đánh giá mô hình, thời gian thực thi, kết quả kiểm thử và biểu đồ thực nghiệm được lưu ở kho số liệu và sổ tay. Sau khi thiết kế được duyệt, nhóm mới quyết định số liệu nào xuất hiện và đặt ở đâu trong báo cáo.

Tham số cấu hình như cửa sổ vận tốc, thời hạn lưu, chu kỳ thu và hạn mức request vẫn được dùng khi cần giải thích cơ chế hoặc quyết định kỹ thuật. Ghi rõ đó là cấu hình, phân biệt với kết quả đo khi chạy. Công thức, schema và sơ đồ tiếp tục phục vụ giải thích thiết kế. Ví dụ ưu tiên dùng quan hệ giữa các đại lượng và dữ liệu mô tả.

## 2. Chiều sâu cần có trong phần thiết kế

| Nội dung | Những gì người đọc cần hiểu |
|---|---|
| Kiến trúc Lambda | Yêu cầu về lịch sử và dữ liệu mới dẫn tới Batch/Speed/Serving thế nào, sản phẩm của mỗi lớp và lý do Speed/Serving có query độc lập. |
| Nguồn dữ liệu và TomTom | BusMap có độ trễ gì, TimBus bổ sung ở đâu, hạn mức request TomTom theo cấu hình dự án và lịch gọi API ảnh hưởng thế nào tới dữ liệu sự cố. Phân biệt gọi API thật với đồng bộ snapshot vào Speed. |
| HDFS, Parquet, Spark, SQLite | Cách dữ liệu được tổ chức và phân phối, vai trò từng công nghệ, dữ liệu nào có thể xử lý lại, bên ghi/đọc và phần logic dùng chung giữa local/Docker. |
| Phép chiếu HMM | GPS dễ nhầm ở đâu, vì sao cần chuỗi quan sát, vị trí ứng viên và tính liên tục được dùng thế nào, đầu ra lý trình/hướng/lệch ngang phục vụ bước sau ra sao. |
| Baseline matrix | Các chiều tuyến, chiều chạy, đoạn đường, loại ngày, khung giờ; nội dung một ô; thống kê và quality tier; ô thiếu/ít mẫu; lý do chọn độ chi tiết và cách tra cứu cho ETA. Đối chiếu code để xác định khóa thật và vai trò quality tier. |
| Feature engineering | Thông tin gốc, cách tính và ý nghĩa của từng nhóm đặc trưng quan trọng; nhãn qua trạm; quan hệ giữa feature tạo từ lịch sử và feature có được lúc chạy thực tế. |
| Mô hình | Loại mô hình, học residual từ baseline, cấu hình chính, cách chia thời gian train/test, tập dùng chọn vòng dừng và cách dự báo. |
| Speed | Lịch thu, hai nguồn GPS, lưu/replay/prune, cửa sổ vận tốc, giá trị thiếu và lịch sử một phần, quyền writer và lý do chọn SQLite WAL. |
| Serving | Khởi động, đồng bộ nền, request, query trực tiếp, ingest và ghép lịch sử, chọn xe tới trạm, phép chiếu, baseline, đặc trưng, hiệu chỉnh và fallback theo đúng code. |

Mỗi nội dung được phát triển thành giải thích liền mạch với sơ đồ hoặc ví dụ phù hợp. Một danh sách tên công nghệ, tên hàm hoặc các câu mô tả vai trò chung chỉ là phần dẫn nhập cho nội dung này.

## 3. Trình tự viết và duyệt

1. Hoàn thiện bản 01 và 02 để chốt bài toán, nguồn dữ liệu, yêu cầu và bản đồ kiến trúc Lambda.
2. Hoàn thiện bản 03 với tổ chức lưu trữ, phân phối xử lý, phép chiếu HMM, baseline matrix, feature engineering và mô hình.
3. Hoàn thiện bản 04 và 05, làm rõ lịch sử quan sát, vòng đời tiến trình, cách dùng dữ liệu và cách tạo ETA.
4. Đọc các phần cùng nhau để thống nhất thuật ngữ, schema, công thức và sơ đồ. Hoàn thiện bản 07 về các đóng góp thiết kế.
5. Sau khi duyệt phần thiết kế, nhóm lựa chọn và bổ sung số liệu, xây dựng bản 06, rồi ghép và đọc toàn văn.

Bản 06 hiện chỉ giữ chỗ cho giai đoạn đánh giá. Các đề xuất trước đây về bộ chỉ số và biểu đồ sẽ được xem lại sau khi nội dung thiết kế đủ rõ.

## 4. Tiêu chí duyệt phần thiết kế

Người đọc phải hiểu mỗi thành phần nhận dữ liệu gì, xử lý thế nào, lưu hoặc tạo ra gì và ai sử dụng kết quả. Các lựa chọn công nghệ và cấu trúc dữ liệu cần gắn với yêu cầu thực tế của bài toán. Giải thích đủ nguyên nhân và cơ chế bằng văn xuôi, sơ đồ hoặc ví dụ phù hợp.

Ưu tiên làm rõ các nội dung HMM, baseline matrix, feature engineering, ngữ cảnh giao thông bị giới hạn bởi request, và luồng Serving. Đối chiếu code để mô tả đúng hành vi. Sơ đồ tổng thể và các sơ đồ chi tiết phải khớp về thành phần, luồng dữ liệu và quyền đọc/ghi.

Rà bản thảo để loại các kết quả đo, hình/bảng thực nghiệm và các kết luận chất lượng hoặc hiệu năng dựa trên chúng. Phần cần bổ sung dữ kiện thiết kế được ghi lại cụ thể ở báo cáo bàn giao của người viết.

## 5. Prompt dùng để viết từng phần

Gửi đoạn sau cùng tên bản thảo và phạm vi phần được giao.

```text
Hãy hoàn thiện bản thảo [đường dẫn file được giao] trong docs/bao-cao/ban-thao/ theo kế hoạch 05-ke-hoach-sua-bao-cao-va-prompt-deepseek.md.

Giai đoạn hiện tại tập trung vào cấu trúc và thiết kế. Mục tiêu là để giảng viên hoặc sinh viên khác hiểu dự án ETA, cách áp dụng kiến trúc Lambda và các quyết định lưu trữ/xử lý dữ liệu. Sau khi các phần thiết kế được duyệt, nhóm mới lựa chọn số liệu và vị trí đặt trong báo cáo.

Viết theo mạch yêu cầu → quyết định thiết kế → cơ chế → dữ liệu đầu vào/đầu ra → quan hệ với các thành phần khác. Phát triển đủ lập luận bằng văn xuôi. Dùng sơ đồ, schema, công thức và ví dụ để giải thích. Đọc code trước khi khẳng định về hành vi thực tế.

Bản thảo hiện tại cần thuần nội dung thiết kế. Để các kết quả đo, thống kê quy mô, điểm đánh giá, thời gian thực thi, kết quả kiểm thử và biểu đồ thực nghiệm ở kho số liệu/sổ tay. Các tham số cấu hình cần thiết cho cơ chế vẫn có thể trình bày và phải được gọi đúng là cấu hình.

Phát triển đủ các nội dung trọng tâm của phần được giao tại mục 2 của kế hoạch, đặc biệt HMM, baseline matrix, feature engineering, giới hạn request TomTom và luồng Serving ở những phần liên quan. Mỗi ý cần giải thích vì sao có thiết kế đó và nó hoạt động ra sao.

Chỉ sửa bản thảo được giao. Ghi lại các chỗ liên quan cần đồng bộ và thông tin thiết kế còn thiếu. Báo lại nội dung đã phát triển và code đã đối chiếu để nhóm duyệt trước khi chuyển phần tiếp theo. Commit và push thực hiện khi có yêu cầu riêng.
```

## 6. Ghép và bổ sung đánh giá ở giai đoạn sau

Sau khi các phần thiết kế được duyệt, ghép theo thứ tự và đọc như một tài liệu hoàn chỉnh. Từ nội dung đã viết, nhóm xác định cần kết quả nào để trình bày mức hoàn thiện, chất lượng đầu ra và quy mô lưu trữ/xử lý. Khi đó mới chọn bảng, biểu đồ, chỉ số và vị trí của chúng.

Bản `04-bao-cao.md` hiện là bản tổng hợp trước khi chuyển sang viết theo phần. Các bản trong `ban-thao/` là nơi biên tập của giai đoạn hiện tại. Khi ghép lại, thống nhất đường dẫn, số hiệu hình/bảng, thuật ngữ và dẫn chiếu. Sổ tay diễn giải số liệu tiếp tục là tài liệu riêng của nhóm.
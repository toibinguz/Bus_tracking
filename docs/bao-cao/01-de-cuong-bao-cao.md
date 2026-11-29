# Đề cương báo cáo học phần Lưu trữ và xử lý dữ liệu lớn

**Tên đề xuất:** Lưu trữ và xử lý dữ liệu hành trình xe buýt Hà Nội để ước lượng thời gian đến trạm.

**Câu hỏi xuyên suốt:** Từ các bản tin GPS rời rạc và dữ liệu giao thông, nhóm tổ chức dữ liệu lịch sử và dữ liệu mới đến như thế nào để trả lời “xe này còn bao lâu tới trạm”? Dùng một chuyến xe làm ví dụ xuyên các chương; chọn tuyến, chiều và trạm sau khi kiểm tra dữ liệu thật.

## 1. Bài toán và phạm vi

Giới thiệu tình huống hành khách chờ xe. Định nghĩa ETA là thời gian còn lại từ thời điểm dự báo đến khi xe tới trạm đích. Phân biệt bản tin GPS, một lượt xe qua trạm và một dòng mẫu dự báo. Trình bày ba yêu cầu của bài toán: lưu được lịch sử, xử lý được nhiều tuyến/ngày và sử dụng được quan sát mới khi trả ETA.

## 2. Luồng dữ liệu toàn hệ thống

**Hình 1.** Dùng sơ đồ này làm bản đồ cho các hình chi tiết. Mũi tên biểu diễn dữ liệu được chuyển, không biểu diễn thứ tự khởi động chương trình.

~~~mermaid
flowchart LR
    G["GPS BusMap"] --> C["Crawler"]
    T["TomTom"] --> C
    C -->|"Lô JSONL"| HF["Kho dữ liệu trên Hugging Face"]
    HF --> B["Bronze trên HDFS"]
    B --> S["Silver: GPS theo tuyến, sự cố"]
    REF["Danh mục tuyến, hình tuyến, trạm"] --> S
    S --> GOLD["Gold: thời gian từng đoạn và đặc trưng"]
    GOLD -->|"Bảng thời gian từng đoạn"| D["SQLite phục vụ ETA"]
    REF --> D
    GOLD -->|"Mẫu huấn luyện"| M["Mô hình ETA"]
    G --> W["Speed: thu quan sát nền"]
    TB["TimBus"] --> W
    HF -->|"Snapshot sự cố TomTom"| W
    W --> V["SQLite speed view"]
    V -->|"Nạp lại lịch sử"| A["Serving: tính ETA"]
    G -->|"GPS live"| A
    TB -->|"GPS live"| A
    D --> A
    M --> A
    A --> UI["ETA theo xe và trạm"]
~~~

Chú thích dưới hình: đây là luồng logic; bản local đọc lô trên hệ thống tệp, bản Docker dùng HDFS và Spark cho phần xử lý lịch sử. Ở phần huấn luyện, ghi rõ đầu vào Parquet và cách tạo đặc trưng của đúng lần chạy được dùng để báo cáo.

## 3. Một lô GPS đi từ nguồn đến bảng phục vụ

### 3.1. Thu thập và ghi lô lịch sử

Theo một bản tin từ tuyến đã chọn. Nêu giờ quan sát, giờ thu, cách nhóm thành lô JSONL và chuyển vào kho lịch sử. Đặt cây thư mục và biểu đồ số dòng theo ngày ngay tại bước này. Chỉ ra cùng lô đó được truy cập bằng hệ thống tệp ở bản local và bằng HDFS ở bản Docker như thế nào.

### 3.2. Tạo hành trình từ các điểm GPS

**Hình 2:** Bronze → kiểm tra và khử trùng → nhóm xe và hành trình → chiếu GPS lên tuyến → ghi Silver phân vùng tuyến/ngày. Thêm nhánh ghép sự cố TomTom. Bên cạnh mũi tên đặt số dòng đầu vào, dòng trùng, dòng bị loại và số dòng còn lại của cùng snapshot. Giải thích định dạng cột Parquet và cách Spark chia công việc tại bước đang sử dụng chúng.

### 3.3. Từ hành trình đến baseline và mẫu huấn luyện

**Hình 3:** Silver → tổng hợp thời gian từng đoạn và tạo nhãn ETA → Gold Parquet → hai đầu ra là baseline trong SQLite và mẫu đặc trưng cho mô hình. Theo một lượt xe qua trạm để phân biệt bản tin, lượt qua trạm và nhiều dự báo cùng một lượt. Đặt bảng quy mô Gold, khóa ghép và số mẫu tại đây.

## 4. Một yêu cầu ETA được phục vụ như thế nào?

**Hình 4:** Speed thu nền → ghi lịch sử quan sát trong SQLite WAL → web khởi động và đọc cửa sổ → Serving tự lấy GPS live → tính vận tốc 180 và 300 giây → tra baseline và gọi mô hình. Giải thích lý do hai tiến trình có vòng đời khác nhau ngay ở ví dụ người dùng mở web sau khi worker đã chạy. Đặt số đo chu kỳ nền, thời gian replay và thời gian trả ETA bên cạnh bước tương ứng.

## 5. Kết quả thực nghiệm

1. **Quy mô xử lý và lưu trữ:** bảng số tuyến, số dòng, số tệp và dung lượng theo sản phẩm. Biểu đồ số ping Silver theo ngày để thấy độ phủ dữ liệu. Ghi rõ mỗi cột đếm đối tượng gì.
2. **Giá trị của Speed:** biểu đồ đường cho cùng một xe, gồm vận tốc 180s và 300s theo thời gian. Đánh dấu lúc web khởi động và request đầu tiên. Nếu dùng dữ liệu kiểm thử thì ghi “thí nghiệm có kiểm soát”.
3. **Kết quả ETA:** biểu đồ cột baseline và mô hình trên cùng tập mẫu. Dùng MAE, trung vị sai số tuyệt đối và P90, đơn vị giây. Bên dưới viết một câu diễn giải theo thời gian chờ của hành khách; ghi số mẫu, khoảng ngày và cách đánh giá.
4. **Minh họa ứng dụng:** một ảnh hoặc một phản hồi ETA theo trạm, cùng thời điểm truy vấn. Dùng ví dụ này nối kết quả xử lý với đầu ra người dùng nhận.

## 6. Kết luận

Trả lời lại câu hỏi đầu bài bằng ba kết quả có bằng chứng: tổ chức được lịch sử tuyến/ngày; nối xử lý batch với dữ liệu mới đến; đo được sai số ETA so với baseline. Kết thúc bằng đóng góp cụ thể của từng thành viên và nguồn tham khảo thực sự đã sử dụng.

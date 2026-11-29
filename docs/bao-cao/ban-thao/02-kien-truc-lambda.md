## 2. Kiến trúc Lambda và luồng dữ liệu tổng thể

### 2.1. Vai trò của Batch, Speed và Serving

Kiến trúc Lambda tách ba nhánh: **Batch** xử lý lịch sử theo lô, **Speed** cập nhật dữ liệu mới,
và **Serving** phục vụ truy vấn bằng cách ghép sản phẩm của hai nhánh. Cách tách này xuất phát từ
hai yêu cầu trái chiều ở mục 1.3: lịch sử cần được xử lý lại nhiều lần trên quy mô lớn, còn trạng
thái hiện tại cần được cập nhật liên tục và đọc nhanh khi có người hỏi.

| Lớp | Nhiệm vụ | Đầu vào | Sản phẩm |
|---|---|---|---|
| Batch | Làm sạch, khử trùng, dựng hành trình, tổng hợp thời gian đoạn, tạo mẫu huấn luyện | Lô JSONL thô trên HDFS (Bronze), danh mục tuyến/trạm | Silver/Gold Parquet; bảng baseline trong SQLite; mẫu đặc trưng; mô hình ETA |
| Speed | Thu quan sát nền, chuẩn hóa và lưu cửa sổ gần đây | GPS BusMap/TimBus live, snapshot sự cố | SQLite speed view (chuỗi quan sát theo xe) |
| Serving | Ghép baseline, mô hình và lịch sử gần để trả ETA | Bảng baseline, mô hình, speed view, GPS live theo tuyến | Danh sách xe kèm ETA cho ứng dụng |

Batch có thể **chạy lại** vì Bronze là bất biến và mọi bước sau dẫn xuất từ đó. Speed thì không
giữ toàn bộ lịch sử: nó chỉ giữ một cửa sổ gần đủ để tính đặc trưng, nên không thể thay Batch.
Serving không tự tính lại lịch sử; nó đọc sản phẩm đã chuẩn bị và chỉ xử lý phần trạng thái mới.
Ba lớp vì thế bổ sung nhau thay vì lặp việc.

### 2.2. Sơ đồ tổng thể và các kho dữ liệu

**Hình 1.** Luồng dữ liệu toàn hệ thống. Mũi tên biểu diễn *dữ liệu được chuyển*, không biểu diễn
thứ tự khởi động chương trình. Ba khung là ba lớp Lambda; nhánh lịch sử đi qua kho trung chuyển,
HDFS rồi Parquet, nhánh realtime đi qua speed view.

~~~mermaid
flowchart LR
    subgraph SRC["Nguồn dữ liệu"]
        G["GPS BusMap"]
        TB["GPS TimBus"]
        T["Sự cố TomTom"]
        REF["Danh mục tuyến / trạm / hình tuyến"]
    end
    subgraph BATCH["Batch Layer"]
        C["Crawler đóng lô JSONL"]
        HF["Kho trung chuyển Hugging Face"]
        B["Bronze trên HDFS"]
        S["Silver: GPS, sự cố"]
        GOLD["Gold: thời gian đoạn, đặc trưng"]
        D["SQLite phục vụ"]
        M["Mô hình ETA"]
    end
    subgraph SPEED["Speed Layer"]
        W["Poller nền"]
        V["SQLite speed view"]
    end
    subgraph SERV["Serving Layer"]
        A["Serving: tính ETA"]
        UI["ETA theo xe và trạm"]
    end
    G --> C
    T -->|"API 300/600 s"| C
    C -->|"lô JSONL"| HF
    HF --> B
    B --> S
    REF --> S
    REF -->|"danh mục"| D
    S --> GOLD
    GOLD -->|"bảng thời gian đoạn"| D
    GOLD -->|"mẫu huấn luyện"| M
    G --> W
    TB --> W
    HF -->|"sync snapshot 120 s"| W
    W --> V
    D --> A
    M --> A
    V -->|"nạp lại lịch sử"| A
    G -->|"GPS live"| A
    TB -->|"GPS live"| A
    A --> UI
~~~

**Bảng vai trò lưu trữ.**

| Kho | Chứa gì | Bên ghi | Bên đọc |
|---|---|---|---|
| Kho trung chuyển Hugging Face | Lô JSONL thô theo ngày và loại; snapshot sự cố cho Speed | Crawler | Bước nhập Bronze, Speed |
| HDFS (Bronze) | Lô thô bất biến, định danh theo nội dung | Bước nhập lô | Batch (Silver) |
| Parquet (Silver/Gold) | Dữ liệu đã làm sạch, phân vùng theo tuyến/ngày; bảng đoạn và mẫu đặc trưng | Batch (Spark) | Batch, bước huấn luyện |
| SQLite phục vụ (`serving_bus_system.db`) | Hai nhóm bảng: **danh mục** (tuyến/chiều/trạm/hình tuyến, `canonical_*`) và **baseline** (`agg_segment_travel_times`) | Batch / khởi tạo dữ liệu | Batch, Serving |
| SQLite speed view (`speed_view.db`) | Chuỗi quan sát gần đây theo xe | Speed worker | Serving |

Công nghệ được chọn theo đúng chỗ dùng:

- **HDFS** là nơi **lưu** lịch sử phân tán và chịu lỗi; dữ liệu thô không bị sửa tại chỗ.
- **Parquet** là **định dạng** cột: chỉ đọc cột và phân vùng cần, phù hợp với truy vấn theo
  tuyến/ngày.
- **Spark** là bên **xử lý** phân tán: chia lô và phân vùng cho nhiều executor, nhưng vẫn giữ các
  quan sát của một hành trình đi cùng nhau.
- **SQLite** là nơi **đọc nhanh** dữ liệu đã chuẩn bị ở máy chạy ứng dụng. Một file
  `serving_bus_system.db` chứa cả danh mục và baseline; `speed_view.db` là file riêng cho chuỗi
  quan sát gần. SQLite chạy WAL để worker ghi trong lúc Serving đọc.

**Parquet** là **định dạng tệp** của Silver/Gold, lưu trên HDFS ở chế độ cụm hoặc trên đĩa local ở
chế độ phát triển; nó không phải một kho riêng. Hình 1 vì thế vẽ Parquet nằm trong nhánh HDFS của
Batch, không tách thành một kho độc lập.

Cần phân biệt **kho trung chuyển** (nơi crawler công bố lô), **HDFS** (nơi lưu bất biến), **Parquet**
(định dạng trên HDFS), **SQLite phục vụ** (bảng đã tổng hợp cho ETA) và **SQLite speed view** (chuỗi
quan sát gần). Mỗi kho có bên ghi/đọc riêng; không kho nào thay thế kho khác.

### 2.3. Cách nhóm áp dụng Lambda cho bài toán ETA

Điểm điều chỉnh so với Lambda kinh điển nằm ở sản phẩm của Speed. Speed không trả ETA; nó giữ
**lịch sử quan sát gần đây** để Serving khôi phục trạng thái tính đặc trưng (vận tốc trung bình
trong cửa sổ **180 s** và **300 s** — cấu hình). Serving ghép lịch sử đó với bảng baseline của
Batch và với vị trí xe tự truy vấn tại thời điểm hỏi.

Hai tiến trình có lịch độc lập:

- Worker Speed chạy nền liên tục kể cả khi không có ai xem; nó giữ chuỗi quan sát và snapshot sự
  cố trong một cửa sổ có hạn.
- Serving chạy trong tiến trình ứng dụng web, **khởi tạo khi tiến trình đó khởi động** (không phải
  khi hành khách mở trang trong trình duyệt), phát lại lịch sử đã tích lũy rồi mới xử lý request.

Vì mỗi yêu cầu ETA cần vị trí mới nhất, Serving vẫn tự lấy GPS live cho tuyến đang xem thay vì chỉ
dựa vào speed view. Hai nhánh cùng phục vụ một kết quả: Batch cho biết “đoạn này thường mất bao
lâu”, Speed duy trì lịch sử để tính trạng thái di chuyển gần đây, Serving kết hợp các nguồn dữ
liệu này với vị trí live. Khi speed view chưa có lịch sử khả dụng, Serving vẫn tự lấy GPS và trả
ETA theo dữ liệu đang có, đồng thời tích lũy quan sát cho các yêu cầu tiếp theo. Lịch sử do Speed
chuẩn bị giúp Serving sử dụng các đặc trưng gần đây ngay sau khi khởi động.

Một điểm dễ nhầm: **snapshot sự cố** trong Speed đến từ kho trung chuyển, không phải từ lời gọi
TomTom trực tiếp. Crawler chịu trách nhiệm gọi API theo hạn mức; Speed chỉ đọc bản mới nhất và áp
thời hạn hiệu lực. Vì vậy ngữ cảnh sự cố có thể cũ hơn GPS, và thiết kế đặc trưng phải chấp nhận
trạng thái đó. Cơ chế thu và lưu của Speed ở Chương 4; luồng request và fallback ở Chương 5.

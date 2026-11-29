# Lưu trữ và xử lý dữ liệu hành trình xe buýt Hà Nội để ước lượng thời gian đến trạm

Báo cáo này thuyết minh thiết kế và triển khai hệ thống: bài toán cần giải, dữ liệu cần dùng,
kiến trúc Lambda mà nhóm chọn, cách hiện thực từng lớp Batch, Speed, Serving, và kết quả đo được.
Báo cáo đi theo hai ví dụ cụ thể: **một ngày dữ liệu** (2026-11-19) đi qua Batch trên HDFS/Spark,
và **một yêu cầu ETA tại trạm** đi qua Speed rồi Serving. Các sơ đồ chi tiết đều nối về sơ đồ
tổng thể ở Hình 1.

Số liệu trong Chương 6 là phép đo thực hiện ngày **29/11/2026**; điều kiện đọc của từng bảng/hình
được ghi ngay cạnh bảng/hình. Sổ tay đầy đủ về phép đo, lệnh chạy, đơn vị, mẫu số và hạn chế nằm
trong `so-lieu/README.md` cùng sổ nhận định `so-lieu/nhan-dinh.json`.

---

## 1. Bài toán dự báo thời gian xe buýt đến trạm

### 1.1. Mục tiêu và phạm vi ứng dụng

Một hành khách đứng ở trạm chờ xe. Điều họ cần biết là **ETA** — khoảng thời gian còn lại từ lúc
hỏi đến khi xe tới trạm đích. Đầu vào của câu hỏi là **tuyến, chiều và trạm đang đứng**; hệ thống
tự tìm các xe đang tiến về trạm đó, rồi trả về danh sách xe kèm ETA và khoảng cách còn lại để
hiển thị trên màn hình người dùng.

Ba đơn vị đếm phải tách bạch ngay từ đầu:

- **Bản tin GPS** — một mẫu telemetry của một xe tại một thời điểm (vị trí, hướng, tốc độ, trạm
  kế tiếp);
- **một lượt xe qua trạm** — sự kiện một xe thực sự đi qua một trạm, suy ra từ chuỗi bản tin GPS;
- **một dòng dự báo ETA** — một lần hệ thống trả lời “xe X còn bao lâu tới trạm Y”.

Một lượt qua trạm sinh ra **nhiều** dòng dự báo (mỗi chu kỳ hỏi lại một lần), còn một bản tin GPS
chỉ là dữ liệu thô. Trộn ba đơn vị này là nguồn gốc của phần lớn lỗi diễn giải trong các hệ ETA,
nên mọi bảng trong báo cáo đều ghi rõ đang đếm cái gì.

Phạm vi nhóm thực hiện: dữ liệu GPS của xe buýt Hà Nội trên **49 tuyến**, toàn bộ chức năng từ thu
thập, lưu trữ, xử lý lịch sử, tính đặc trưng, huấn luyện mô hình đến trả ETA theo trạm. Sản phẩm
cuối là một yêu cầu ETA hiển thị trên ứng dụng web: người dùng chọn tuyến, chiều và trạm, ứng
dụng trả về danh sách xe đang tới cùng thời gian còn lại.

### 1.2. Dữ liệu cần thiết cho bài toán

Hệ thống dùng bốn nguồn:

- **GPS BusMap** — nguồn chính, mỗi bản tin mang `vehicle_id`, `plate`, `route_id`, `lat`, `lon`,
  `speed`, `direction`, `heading_deg`, `current_station_id`, `next_station_id`,
  `device_update_time`, `crawled_at`, `quality_status`. Trường `device_update_time` là thời điểm
  thiết bị ghi nhận, `crawled_at` là thời điểm crawler nhận; chênh lệch hai trường cho biết độ trễ
  thu.
- **GPS TimBus** — nguồn bổ sung, dùng khi BusMap thiếu quan sát hoặc để đối chiếu vận tốc.
- **Danh mục tuyến / chiều / trạm / hình tuyến** — dữ liệu tham chiếu để biết thứ tự trạm, khoảng
  cách tích lũy và hình học tuyến; mọi phép chiếu GPS lên tuyến đều dựa vào đây.
- **Sự cố giao thông TomTom** — bản ghi sự cố theo thời điểm và vị trí, dùng làm ngữ cảnh cho
  baseline và mô hình.

Một bản ghi GPS rút gọn (giá trị minh họa):

```json
{"vehicle_id": …, "plate": …, "route_id": …, "lat": …, "lon": …, "speed": …,
 "direction": …, "current_station_id": …, "next_station_id": …,
 "device_update_time": …, "crawled_at": …, "quality_status": …}
```

`device_update_time` là thời điểm thiết bị ghi nhận, `crawled_at` là thời điểm crawler nhận; chênh
lệch hai trường là độ trễ thu. Trong ngày mẫu **2026-11-19**, nhánh GPS ghi **640.945** bản tin của
**730** biển số trên **49** tuyến; nhánh sự cố ghi **18.719** bản ghi.

### 1.3. Các yêu cầu lưu trữ và xử lý

Từ bài toán ETA, nhóm xác định năm yêu cầu:

1. **Giữ lịch sử nhiều ngày, nhiều tuyến** để tra cứu và tái tạo quá khứ.
2. **Xử lý quan sát trùng hoặc đến trễ** — cùng một xe có thể được ghi nhiều lần, hoặc dữ liệu về
   sau mới tới.
3. **Khai thác hành trình theo tuyến** — nhóm bản tin thành chuyến, chiếu lên hình tuyến để tính
   thời gian từng đoạn.
4. **Tích lũy quan sát mới** — trạng thái gần hiện tại của xe phải được cập nhật liên tục.
5. **Trả ETA khi có yêu cầu** — kết hợp lịch sử đã xử lý với trạng thái mới nhất.

Vì sao cần cả hai: thời gian di chuyển trong quá khứ cho biết một đoạn đường thường mất bao lâu
theo giờ/ngày, còn trạng thái gần hiện tại cho biết xe đang ở đâu và chạy nhanh hay chậm. Thiếu
một trong hai, ETA hoặc sai theo mùa vụ, hoặc không phản ứng kịp với ùn tắc. Yêu cầu xử lý nhiều
tuyến/ngày và khả năng phân phối công việc trên cụm dẫn trực tiếp đến kiến trúc ở Chương 2.

---

## 2. Kiến trúc Lambda và luồng dữ liệu tổng thể

### 2.1. Vai trò của Batch, Speed và Serving

Kiến trúc Lambda tách ba nhánh: **Batch** xử lý lịch sử theo lô, **Speed** cập nhật dữ liệu mới,
và **Serving** phục vụ truy vấn bằng cách ghép sản phẩm của hai nhánh. Bảng dưới ánh xạ ba lớp vào
dự án.

| Lớp | Nhiệm vụ | Đầu vào | Sản phẩm |
|---|---|---|---|
| Batch | Làm sạch, khử trùng, dựng hành trình, tổng hợp thời gian đoạn và mẫu huấn luyện | Lô JSONL thô trên HDFS (Bronze), danh mục tuyến/trạm | Silver/Gold Parquet; bảng baseline trong SQLite; mẫu đặc trưng; mô hình ETA |
| Speed | Thu quan sát nền, chuẩn hóa và lưu cửa sổ gần đây | GPS BusMap/TimBus live, snapshot sự cố | SQLite speed view (chuỗi quan sát theo xe) |
| Serving | Ghép baseline, mô hình và lịch sử gần để trả ETA | Bảng baseline, mô hình, speed view, GPS live theo tuyến | Danh sách xe kèm ETA cho ứng dụng |

Cách chọn này bám đúng các yêu cầu ở mục 1.3: Batch đáp ứng yêu cầu giữ lịch sử và xử lý quy mô;
Speed đáp ứng yêu cầu dùng quan sát mới; Serving đáp ứng yêu cầu trả ETA khi có yêu cầu.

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
    T --> C
    C -->|"lô JSONL"| HF
    HF --> B
    B --> S
    REF --> S
    S --> GOLD
    GOLD -->|"bảng thời gian đoạn"| D
    GOLD -->|"mẫu huấn luyện"| M
    G --> W
    TB --> W
    HF -->|"snapshot sự cố"| W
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
| Kho trung chuyển Hugging Face | Lô JSONL thô theo ngày và loại | Crawler | Bước nhập Bronze |
| HDFS (Bronze) | Lô thô bất biến, định danh theo nội dung | Bước nhập lô | Batch (Silver) |
| Parquet (Silver/Gold) | Dữ liệu đã làm sạch, phân vùng theo tuyến/ngày; bảng đoạn và mẫu đặc trưng | Batch (Spark) | Batch, bước huấn luyện, phép đo |
| SQLite phục vụ | Bảng thời gian từng đoạn đã tổng hợp | Batch | Serving |
| SQLite speed view | Chuỗi quan sát gần đây theo xe | Speed worker | Serving |

Công nghệ được chọn theo đúng chỗ dùng: **HDFS** giữ lịch sử phân tán và chịu lỗi; **Parquet** là
định dạng cột để chỉ đọc cột/phân vùng cần; **Spark** chia công việc xử lý lịch sử trên cụm;
**SQLite** ở máy chạy ứng dụng để Serving đọc nhanh bảng đã chuẩn bị, và ở chế độ WAL để worker
ghi trong lúc Serving đọc.

### 2.3. Cách nhóm áp dụng Lambda cho bài toán ETA

Điểm điều chỉnh so với Lambda kinh điển nằm ở sản phẩm của Speed. Speed không trả ETA; nó giữ
**lịch sử quan sát gần đây** để Serving khôi phục trạng thái tính đặc trưng (vận tốc trung bình
trong cửa sổ 180 s và 300 s). Serving ghép lịch sử đó với bảng baseline của Batch và với vị trí
xe tự truy vấn tại thời điểm hỏi.

Hai tiến trình có lịch độc lập: worker Speed chạy nền liên tục kể cả khi không có ai xem, còn
Serving chỉ khởi động khi có yêu cầu. Vì mỗi yêu cầu ETA cần vị trí mới nhất, Serving vẫn tự lấy
GPS live cho tuyến đang xem thay vì chỉ dựa vào speed view. Hai nhánh cùng phục vụ một kết quả:
Batch cho biết “đoạn này thường mất bao lâu”, Speed cho biết “xe này đang chạy thế nào”, Serving
kết hợp cả hai. Hình 1 đánh dấu ba khung tương ứng ba lớp và hai đường nạp lịch sử/GPS live vào
Serving.

---

## 3. Batch Layer — lưu trữ và xử lý dữ liệu lịch sử

### 3.1. Thu thập, chuyển lô và lưu dữ liệu gốc

Crawler gom bản tin thành tệp JSONL theo ngày và theo loại, đặt dưới `data/raw/<ngày>/` trên đĩa
local. Mỗi lô có định danh theo nội dung (băm SHA-256 của tệp), nhờ đó có thể tìm lại đúng đầu vào
của một lần xử lý và chạy lại mà không sinh bản ghi trùng. Dữ liệu thô trải **40 ngày**, từ
**2026-10-08** đến **2026-11-19**.

Lô được đẩy lên kho trung chuyển Hugging Face, rồi nhập vào **Bronze trên HDFS**. Cây thư mục rút
gọn:

```
data/raw/2026-11-19/
  bus/batch_050048.jsonl
  incidents/batch_050048.jsonl
```

Giữ dữ liệu gốc là để có thể xử lý lại khi logic làm sạch thay đổi: Bronze là bất biến, mọi bước
sau đều dẫn xuất được từ đây.

### 3.2. Làm sạch và xây dựng dữ liệu hành trình Silver

**Hình 2.** Luồng xử lý trong Batch. Nhánh GPS đi từ đọc lô, kiểm tra, khử trùng, nhóm theo xe,
sắp xếp và chiếu lên hình tuyến đến Silver; nhánh sự cố đi thẳng vào Silver. Silver tiếp tục được
tổng hợp thành hai đầu ra Gold: bảng thời gian từng đoạn và mẫu đặc trưng.

~~~mermaid
flowchart LR
    B["Bronze: JSONL theo ngày"] --> V["Kiểm tra trường & chất lượng"]
    V --> D["Khử trùng (biển, thời điểm)"]
    D --> J["Nhóm theo xe / hành trình"]
    J --> P["Chiếu GPS lên hình tuyến"]
    P --> S["Silver Parquet (tuyến × ngày)"]
    I["Sự cố TomTom"] --> S
    S --> AGG["Tổng hợp thời gian từng đoạn"]
    S --> LBL["Tạo nhãn ETA (thời gian tới trạm)"]
    AGG --> G["Gold: đoạn × điều kiện"]
    LBL --> F["Gold: mẫu đặc trưng"]
    G --> DB["SQLite phục vụ"]
    F --> M["Huấn luyện mô hình"]
~~~

Spark chia công việc theo lô và theo phân vùng, nhưng vẫn giữ các quan sát của một hành trình đi
cùng nhau: sau khi khử trùng và sắp xếp theo xe/thời gian, bước chiếu mới chạy trên từng nhóm
hành trình. Nhờ vậy một hành trình không bị cắt sang hai máy khác nhau.

Bản ghi Silver mang khóa xử lý (xe, thời điểm quan sát), tọa độ, mã tuyến và kết quả chiếu lên
hình tuyến. Parquet được tổ chức theo **tuyến × ngày**, phù hợp với nhu cầu chọn cột (vĩ độ, kinh
độ, thời điểm) và chọn phạm vi (một tuyến, một ngày) ở bước sau, thay vì đọc cả bản ghi.

### 3.3. Tổng hợp Gold và chuẩn bị dữ liệu dự báo

Từ Silver, Batch suy ra thời điểm xe qua trạm, tính thời gian đi từng đoạn, rồi tổng hợp **baseline**
theo tuyến, chiều, loại ngày và khung giờ. Baseline là thống kê lịch sử: mỗi ô cho biết một đoạn
đường thường mất bao lâu.

Song song, Batch tạo **mẫu đặc trưng** cùng nhãn ETA. Nguyên tắc là chỉ dùng thông tin đã có tại
thời điểm dự báo; nhãn là thời gian thực còn lại tới trạm. Dữ liệu được chia theo thời gian thành
phần huấn luyện và phần đánh giá, không trộn ngẫu nhiên. Các nhóm đặc trưng gồm vị trí tương đối
trên tuyến, khoảng cách còn lại, vận tốc trượt 180 s/300 s, giờ/ngày và ngữ cảnh sự cố.

Mô hình ETA không thay baseline mà **hiệu chỉnh** nó: baseline cho mức nền theo đoạn đường, mô
hình điều chỉnh theo trạng thái xe và điều kiện thời điểm. Đầu ra Batch vì thế có hai dạng: bảng
baseline chuyển sang SQLite phục vụ, và mô hình đã huấn luyện được Serving nạp khi khởi động.

**Cấu trúc rút gọn của hai đầu ra Gold.**

| Bảng baseline | Ý nghĩa |
|---|---|
| `route_code`, `direction` | Tuyến và chiều |
| `from_station_order`, `to_station_order` | Hai đầu đoạn |
| `day_type`, `hour_slot` | Điều kiện thời gian |
| `segment_length_m` | Độ dài đoạn |
| `sample_count`, `quality_tier` | Số mẫu và mức tin cậy của ô |
| `tt_p10_sec`, `tt_p50_sec`, `tt_p90_sec` | Phân bố thời gian đi đoạn |

| Mẫu đặc trưng | Ý nghĩa |
|---|---|
| `route`, `direction`, `vehicle` | Định danh lượt dự báo |
| `distance_m`, `remaining_hops` | Khoảng cách và số trạm còn lại |
| `ego_speed_avg_3min_kmh`, `ego_speed_avg_5min_kmh` | Hai vận tốc trượt lấy từ Speed |
| `hour`, `day_type` | Điều kiện thời điểm |
| `eta_seconds` | Nhãn: thời gian thực còn lại tới trạm |

### 3.4. Triển khai local và Docker/HDFS

Mã nguồn tách ba phần: điểm vào (`scripts/`), logic nghiệp vụ dùng chung (`modules/`) và cấu hình
môi trường. Cùng một logic chạy được ở hai chế độ:

- **Local** — đọc/ghi trực tiếp trên hệ thống tệp, dùng cho phát triển và kiểm thử nhanh.
- **Docker/HDFS** — HDFS gồm một namenode và hai datanode; Spark gồm một master và hai worker.
  Batch đọc lô từ HDFS, ghi Silver/Gold dạng Parquet, và phân phối công việc cho các worker.

Sơ đồ triển khai rút gọn:

~~~mermaid
flowchart LR
    C["Crawler"] --> HF["Kho trung chuyển"]
    HF --> IMP["Tiến trình nhập lô"]
    IMP --> NN["HDFS namenode<br/>điều phối metadata"]
    NN --> DN["Datanode<br/>giữ block"]
    DN --> DRV["Spark driver<br/>nhận job"]
    DRV --> WK["Spark worker<br/>xử lý partition"]
    WK --> PQ["Parquet trên HDFS"]
~~~

Vai trò: crawler tạo lô; tiến trình nhập lô đẩy lô bất biến vào Bronze; namenode giữ metadata và
điều phối, datanode giữ block dữ liệu; Spark driver nhận job và chia partition, worker xử lý từng
partition; kết quả ghi lại Parquet trên HDFS. Khác biệt cốt lõi giữa local và cụm là chỗ đọc/ghi và
cách chia việc, không phải logic làm sạch. Mục tiêu local là vòng phát triển ngắn; mục tiêu cụm là
xử lý lịch sử nhiều ngày trên dữ liệu lớn.

---

## 4. Speed Layer — duy trì lịch sử quan sát gần thời điểm thực

### 4.1. Vai trò đối với đặc trưng vận tốc

Mô hình ETA cần hai đặc trưng vận tốc trượt: trung bình trong **180 s** và **300 s** gần nhất của
từng xe. Hai cửa sổ này được tính từ chuỗi vị trí, nên phải có lịch sử quan sát trước thời điểm
hỏi.

Vấn đề: khi người dùng vừa mở web, Serving chưa có lịch sử trong bộ nhớ. Nếu chỉ dựa vào quan sát
từ lúc web mở, request đầu tiên sẽ thiếu đặc trưng. Vì thế một **worker chạy nền** liên tục thu
GPS và ghi vào speed view, để khi Serving khởi động có sẵn cửa sổ 180 s/300 s để đọc lại.

### 4.2. Thu dữ liệu và duy trì speed view

**Hình 3.** Luồng dữ liệu Speed. Worker thu GPS BusMap, bổ sung TimBus theo điều kiện, cập nhật
snapshot sự cố, chuẩn hóa rồi ghi vào SQLite speed view; Serving đọc lại theo cửa sổ thời gian.

~~~mermaid
flowchart LR
    G["GPS BusMap"] --> P["Worker Speed (poller nền)"]
    TB["GPS TimBus"] --> P
    T["Sự cố TomTom"] --> P
    P -->|"chuẩn hóa, lọc theo tuyến"| W["SQLite WAL: speed view"]
    W -->|"cửa sổ 180 s / 300 s"| S["Serving: đặc trưng vận tốc"]
~~~

Worker giữ thời gian và thứ tự quan sát, loại bỏ bản ghi hết hạn khỏi cửa sổ lưu. Dữ liệu chính
gồm các lô quan sát theo tuyến/chiều, mỗi lô mang thời điểm và danh sách xe. SQLite chạy ở chế độ
**WAL**, cho phép worker ghi trong khi Serving đọc mà không chặn nhau.

### 4.3. Quan hệ với Serving

Speed sở hữu việc ghi và bảo trì speed view; Serving chỉ đọc để phục hồi và cập nhật lịch sử tính
đặc trưng. Hai tiến trình có vòng đời độc lập: web mở sau vẫn đọc được cửa sổ đã tích lũy; web
đóng không dừng worker; worker dừng thì speed view giữ nguyên phần đã ghi và Serving dùng phần còn
hạn. Cơ chế dùng dữ liệu này trong một yêu cầu được trình bày ở Chương 5.

---

## 5. Serving Layer — kết hợp dữ liệu và trả dự báo ETA

### 5.1. Dữ liệu và trạng thái dùng khi phục vụ

Khi phục vụ, Serving dùng bốn nguồn: **bảng baseline** trong SQLite (thời gian đi từng đoạn theo
điều kiện), **mô hình v3** đã huấn luyện, **lịch sử đọc từ speed view**, và **cache quan sát trong
bộ nhớ** của tiến trình.

Lúc khởi động, Serving đọc lại cửa sổ quan sát **180 s / 300 s** đã tích lũy để phục hồi trạng
thái tính đặc trưng; trong quá trình phục vụ, nó nhận thêm quan sát mới. Cần phân biệt **thời hạn
lưu speed view** (do worker bảo trì, tính bằng phút) với **cửa sổ vận tốc dùng trong mô hình**
(180 s và 300 s) — cái sau là phép tính trên chuỗi quan sát, không phải thời hạn lưu.

### 5.2. Luồng xử lý một yêu cầu ETA

**Hình 4.** Sơ đồ trình tự xử lý một yêu cầu ETA. Worker Speed chạy nền độc lập; web và Serving
khởi động sau, đọc lại cửa sổ quan sát đã tích lũy rồi mới tính.

~~~mermaid
flowchart LR
    Q["Chọn tuyến / chiều / trạm"] --> POS["Lấy GPS live theo tuyến"]
    W["Speed: cửa sổ 180 s / 300 s"] --> FEAT["Tính đặc trưng vận tốc"]
    POS --> NEAR["Xác định xe đang tiến về trạm"]
    NEAR --> PROJ["Chiếu lên hình tuyến, tính khoảng cách"]
    PROJ --> FEAT
    FEAT --> BASE["Tra baseline trong SQLite"]
    FEAT --> ML["Hiệu chỉnh bằng mô hình v3"]
    BASE --> OUT["Danh sách xe + ETA"]
    ML --> OUT
~~~

Các bước: (1) nhận tuyến/chiều/trạm; (2) lấy vị trí live của các xe trên tuyến; (3) xác định xe
đang tiến về trạm; (4) chiếu lên hình tuyến và tính khoảng cách còn lại; (5) tính đặc trưng, trong
đó hai vận tốc trượt lấy từ lịch sử Speed; (6) tra baseline; (7) hiệu chỉnh bằng mô hình; (8) trả
danh sách xe kèm ETA.

Ví dụ hai trạng thái. Khi **mới có ít lịch sử** (xe vừa xuất hiện), đặc trưng vận tốc chưa đủ
chuỗi nên hệ thống dựa nhiều vào baseline và gắn nhãn `cold_start_causal`. Khi **đã tích lũy đủ**
quan sát, mô hình hiệu chỉnh baseline theo vận tốc thực của xe. Điều kiện dùng mô hình hay baseline
theo cài đặt thực tế, và kết quả cuối là danh sách xe kèm ETA hiển thị trên màn hình người dùng.

---

## 6. Kết quả triển khai và đánh giá

Mọi kết quả dưới đây là phép đo thực hiện ngày **29/11/2026**. Điều kiện đọc được ghi ngay cạnh
từng bảng/hình; sổ tay đầy đủ ở `so-lieu/README.md`.

### 6.1. Kết quả lưu trữ và xử lý dữ liệu

**Bảng 1.** Sản phẩm Parquet theo tầng (đọc 29/11, `parquet-products.csv` /
`parquet-size-dist.csv`). “Dòng” là số bản ghi; “byte” là dung lượng nén trên đĩa local, không
phải bản HDFS nhân bản.

| Sản phẩm | Tệp | Dòng | Byte | p50 (MiB) | Tệp < 1 MiB |
|---|---:|---:|---:|---:|---:|
| Gold baseline | 1 | 169.830 | 2.402.119 | 2,2908 | 0 |
| Gold đặc trưng | 48 | 23.366.292 | 1.568.969.030 | 30,0849 | 0 |
| Silver sự cố | 46 | 1.414.215 | 25.071.398 | 0,5474 | 45 |
| Silver GPS | 1.882 | 10.107.944 | 1.133.418.025 | 0,5446 | 1.701 |
| **Tổng** | **1.977** | — | **2.729.860.572** | — | **1.746** |

Lớp Gold đặc trưng tuy chỉ **48 tệp** nhưng chiếm **1.568.969.030 byte** — gần **57 %** tổng dung
lượng — vì mỗi dòng mang 40 đặc trưng. Ngược lại, Silver GPS có tới **1.882 tệp** nhưng trung vị
chỉ **0,5446 MiB** (P95 **1,0932 MiB**, lớn nhất **1,5006 MiB**) và **1.701 / 1.882** tệp nhỏ hơn
1 MiB: phân vùng tuyến×ngày quá mịn, là lý do cần gộp tệp nhỏ về sau.

Dữ liệu thô trải **40 ngày** (2026-10-08 → 2026-11-19). Số dòng vật lý mỗi ngày ở **Hình 5**;
**Hình 6** cho phân bố theo giờ của ngày mẫu — cao nhất **41.879** bản tin lúc 8 giờ, thấp nhất
**383** bản tin lúc 1 giờ. Ở tầng thô, chất lượng bản tin phân hoạch đủ **640.945** bản tin thành
`ACTIVE_VALID` **480.123**, `STALE_PING` **85.261**, `IDLE_DEPOT` **75.172**, `GPS_DRIFT_JUMP`
**311**, `OUT_OF_BOUNDS` **78**; trùng lặp theo `(biển, thời điểm)` là **146.280** bản ghi; không
trường bắt buộc nào bị thiếu. Độ trễ thu có đuôi nặng: trung vị **60,02 s**, P95 **59.605,337 s**,
P99 **160.093,246 s**, lớn nhất **229.113,431 s** — dấu hiệu một phần bản tin được đẩy lại từ bộ
đệm.

![Hình 5](so-lieu/hinh/raw-volume.png)

![Hình 6](so-lieu/hinh/raw-hours.png)

**Hình 7** tách wall-time pipeline lịch sử theo stage trên subset 2 ngày / 2 tuyến: `silver`
**109,52 s (92,46 %)**, `features` **4,819 s (4,07 %)**, `serving` **1,275 s (1,08 %)**, `baseline`
**0,359 s (0,30 %)**; tổng **118,452 s** gồm **2,479 s** setup. Chi phí nằm ở đọc và phân tích
JSONL thô, không ở mô hình hay ghi bảng.

![Hình 7](so-lieu/hinh/batch-stages.png)

**Một lần chạy thật trên HDFS/Spark.** Ngày **2026-11-19**, snapshot dựng lúc **17:12:55** giờ VN,
xử lý **197 lô** bus + sự cố (**267.653.040 byte**, 118 lô bus / 79 lô sự cố):

| Hạng mục | Giá trị |
|---|---:|
| Dòng GPS thô | 640.945 |
| Loại ở đầu vào | 17.323 |
| Loại quan sát trùng | 126.731 |
| Sự kiện phân biệt | 496.891 |
| Loại tiếp trong xử lý | 105.803 |
| Dòng Silver | 391.088 |
| Quan sát sự cố | 18.719 |
| Phiên xe | 2.154 |
| Executor host | 2 |
| Phân vùng Spark | 8 |
| Môi trường chạy | Docker HDFS + Spark |
| Thời gian | 164,023 s |

Đây là hình ảnh thu nhỏ đúng yêu cầu môn học — lưu lịch sử trên HDFS rồi biến nó thành dữ liệu
sạch bằng tính toán phân tán. Đọc theo phân vùng trên lớp Silver (`parquet-partition-timing.csv`,
đo 29/11): quét toàn bộ tốn **0,3141 s** cho **10.107.944 dòng**; lọc theo tuyến còn **0,0091 s**
cho **169.114 dòng** (nhanh **34,516 lần**); lọc theo tuyến×ngày còn **0,0009 s** cho **9.477
dòng** (nhanh **349 lần**). Phép đo chạy cùng máy, cache nóng, lấy lần nhanh nhất trong ba lần, nên
chỉ nói lên lợi ích cắt phân vùng.

### 6.2. Kết quả phối hợp giữa các lớp Lambda

Worker Speed chạy nền độc lập với web: trong phiên đo 29/11, **102** chu kỳ, chỉ **1** lỗi BusMap
(`busmap_ok` **9.791**, `busmap_error` **1**), **10.760** lần phục hồi từ nguồn live, **475** lượt
bỏ qua xe đã về bến, **2.571** khoảng hụt trên hành lang, **188** lỗi thượng nguồn; tổng cộng
**15.530 lô** (**7.490** BusMap, **8.040** TimBus), phủ **47 tuyến** (`speed-health.json`).

Độ phủ theo tuyến (`speed-coverage-summary.json`): trung vị tuổi tin trải **34,4–75,4 s** (nửa
giữa **43,5–49,4 s**; tuyến 42 tới **75,4 s**); vận tốc trung vị **10,0–34,0 km/h** (nửa giữa
**13,8–20,0**; tuyến 101111 tới **34,0 km/h**), trung bình **11,97–32,67 km/h**. Có **20 tuyến**
không trúng TimBus nên quan sát chỉ đến từ BusMap trong phiên warm; bảng đếm xe đã quan sát,
không phải tỷ lệ bao phủ trên đội xe đang hoạt động.

**Phép thử phối hợp.** Cơ chế dùng lịch sử ngay ở request đầu được kiểm chứng bằng kiểm thử chấp
nhận `tests/eta/test_speed_view_acceptance.py`: request ETA đầu tiên sau khi worker tích lũy dùng
đúng `ego_speed_avg_3min_kmh`/`ego_speed_avg_5min_kmh`; giá trị hai đặc trưng này được đối chiếu
với luồng nhận quan sát liên tục, và một Serving khởi động lại đọc từ speed view cho cùng kết quả.
Đây là kiểm thử có mẫu tiêm, không phải phép đo hiện trường.

Phép đo phục vụ có điều kiện rõ ràng: một **vòng poller** thật (gồm gọi mạng) nhận **13** ứng
viên và tốn **2,24 s**; riêng **Serving** nạp lại **15** lô (2 lô theo tuyến, 13 lượt TimBus) cùng
**126** sự cố tốn **0,02758 s**. Trên **96** lần gọi `get_station_eta` thật, trung vị **0,1247 s**,
P90 **0,245 s**, P95 **0,3273 s**, P99 **3,2386 s**, trung bình **0,1971 s**, lớn nhất **3,3563 s**;
phép đo chỉ bấm giờ toàn hàm nên chưa tách được P99 cao là do cache, mô hình hay SQLite.
(`runtime-online.json`, `online-latency-summary.json`.)

### 6.3. Kết quả giải quyết bài toán ETA

**Cách đọc sai số.** Baseline là bảng thời gian từng đoạn đã tổng hợp từ lịch sử. Mẫu đánh giá là
các dòng dự báo trên Gold hiện có; nhãn là thời gian thực còn lại tới trạm, suy ra từ chuỗi GPS.
Sai số tuyệt đối trung bình (**MAE**, giây) là mức lệch trung bình giữa ETA trả và thời gian thực;
càng nhỏ càng tốt. Mô hình và baseline luôn được chấm trên **cùng dòng**.

**(a) Nhóm mốc trạm 1/2/5/10.** Tập gồm **1.763.305 mẫu** trên **48 tuyến**, giai đoạn 13–19/11;
đây là tập test **in-sample** theo cách chọn vòng dừng, không phải dữ liệu tương lai.

**Bảng 2.** Sai số trên nhóm mốc trạm 1/2/5/10, baseline vs mô hình v3 (n = 1.763.305 mẫu).

| Chỉ số | Baseline | Mô hình v3 |
|---|---:|---:|
| MAE | 100,326 s | 77,889 s |
| Trung vị sai số tuyệt đối | 61,224 s | 42,218 s |
| P90 \|sai số\| | 217,298 s | 177,999 s |
| Bias (pred − actual) | −7,319 s | −28,378 s |
| WAPE | 19,254 % | 14,948 % |
| Tỷ lệ \|sai số\| ≤ 60 s | 49,186 % | 61,738 % |
| MAE cân bằng theo lượt qua trạm (655.717 lượt) | 81,063 s | 60,695 s |

Mô hình hạ MAE khoảng **22 %** và nâng tỷ lệ đúng trong 60 s từ **49,186 %** lên **61,738 %**;
đổi lại bias âm nhiều hơn (**−28,378 s** so với **−7,319 s**), tức mô hình có xu hướng trả ETA sớm
hơn thực tế — cần cân nhắc khi hiển thị cho hành khách.

**Hình 8** tách MAE, trung vị và P90 theo số trạm còn lại; **Hình 11** và **Hình 12** là phân bố
sai số (giây và % trên tập ETA thực ≥ 30 s); **Hình 9** xếp theo khoảng cách còn lại và **Hình 10**
theo từng tuyến×chiều (dưới đường chéo là tốt hơn baseline).

![Hình 8](so-lieu/hinh/test-error-by-hop.png)

![Hình 9](so-lieu/hinh/test-error-by-distance.png)

![Hình 10](so-lieu/hinh/test-error-by-route.png)

![Hình 11](so-lieu/hinh/test-seconds.png)

![Hình 12](so-lieu/hinh/test-pct_ge30.png)

**Bảng 3.** MAE theo số trạm còn lại (mốc chính xác 1/2/5/10 trạm).

| Còn lại | n | MAE baseline | MAE mô hình |
|---|---:|---:|---:|
| 1 trạm | 386.017 | 61,549 s | 44,287 s |
| 2 trạm | 545.534 | 76,503 s | 55,556 s |
| 5 trạm | 470.844 | 110,057 s | 88,843 s |
| 10 trạm | 360.910 | 165,114 s | 133,294 s |

Sai số tăng đơn điệu theo số trạm còn lại với cả hai phương pháp, nhưng mô hình luôn thấp hơn
baseline khoảng **17–29 s**. Trên lát cắt này, mô hình có MAE thấp hơn baseline ở **cả 96/96 cặp
tuyến–chiều** (`test-error-by-route.csv`), tức cải thiện không dồn vào vài tuyến; đây vẫn là tập
in-sample.

**(a2) Toàn bộ mốc trạm 1–66.** Vì lát cắt (a) chỉ có bốn mốc, nhóm chấm lại toàn bộ dòng
`split = test` với mọi mốc: n = **8.380.786 mẫu**, **48 tuyến**, 13–19/11. MAE đi từ **178,972 s**
xuống **138,539 s** (giảm **22,6 %**); tỷ lệ sai số ≤ 60 s tăng từ **33,206 %** lên **40,72 %**.
Khi cân bằng theo lượt qua trạm (**690.358** lượt), MAE đi từ **129,456 s** xuống **100,117 s**.

**Bảng 4.** Sai số theo nhóm mốc trạm trên toàn tập test (n = 8.380.786 mẫu).

| Nhóm mốc trạm | n | MAE baseline | MAE mô hình | ≤ 60 s baseline | ≤ 60 s mô hình |
|---|---:|---:|---:|---:|---:|
| 1 trạm | 386.017 | 61,549 s | 44,287 s | 66,942 % | 81,115 % |
| 2–5 trạm | 2.027.108 | 92,789 s | 72,134 s | 48,678 % | 62,651 % |
| 6–15 trạm | 3.528.524 | 165,141 s | 132,546 s | 31,248 % | 36,792 % |
| 16 trạm trở lên | 2.439.137 | 289,189 s | 217,312 s | 17,84 % | 21,784 % |

**(b) Phiên live 29/11.** **226 vòng hỏi ETA**, mỗi vòng cách **25 s**. Phễu mẫu số
(`live-funnel.json`): **9.040** phản hồi ETA chứa **36.563** dự báo xe, trong đó **15.450** dự báo
ghép được nhãn thời gian còn lại dương và **15.113** dự báo đạt ngưỡng **≥ 30 s**; phiên ghi
**308 lượt qua trạm** của **75 xe** trên bốn tuyến. Trên tập **actual ≥ 30 s** (n = **15.113**),
MAE **117,25 s**, MdAE **68,81 s**, P90 **229,03 s**, bias **−90,03 s**, WAPE **10,87 %**, tỷ lệ
≤ 60 s **45,02 %**. Nếu cân bằng theo lượt qua trạm (**307** lượt có dự báo), MAE là **88,30 s** —
thấp hơn vì vài lượt dài đóng góp nhiều dòng; hai số trả lời hai câu hỏi khác nhau.

![Hình 13](so-lieu/hinh/live-session-errors.png)

Hai cột biên của biểu đồ giây gộp mọi sai số **|·| > 600 s** (**406** dự báo); biểu đồ cắt tại
±600 s để phần đuôi không làm bẹt phần còn lại.

Cách dựng nhãn phải đọc kèm con số trên. Đường đối chiếu là **thời gian còn lại ước tính từ GPS**,
không phải mốc xe qua trạm đo trực tiếp: trong **308** lượt chỉ **3** lượt đọc trực tiếp khoảng
cách về 0, **305** lượt còn lại **ngoại suy** từ xu hướng giảm khoảng cách, trong đó **152** lượt
được xếp mức tin cậy `extrapolated`.

**Hình 14** (theo số trạm còn lại) và **Hình 15** (theo nguồn dự báo và mức tin cậy) cho thấy chỗ
yếu, nhưng hai hình lọc khác nhau nên phải đọc kèm điều kiện. Hình 14 dùng **mọi** ETA thực > 0:
MAE **32,11 / 48,04 / 69,64 / 64,06 / 102,5 s** ứng với **1 / 2 / 3 / 5 / 10** trạm; nếu áp cùng
điều kiện ≥ 30 s, mốc **1 trạm** đổi thành **40,4 s** (n = **1.037** thay vì **1.372**).

![Hình 14](so-lieu/hinh/live-session-by-hop.png)

![Hình 15](so-lieu/hinh/live-session-by-source.png)

Theo nguồn dự báo, `ml_calibrated` có MAE **82,75 s** (n = **13.063**) còn `baseline_fallback` là
**337,1 s** (n = **2.050**). Chênh lệch này **không** phải bằng chứng “mô hình kém khi phải rơi về
baseline”: cả **2.050 / 2.050** dòng fallback đều có lý do `cold_start_causal`, và hai nhóm khác
độ khó — nhóm fallback có trung vị **12 trạm** còn lại và **1.395,53 s** thời gian còn lại, so với
**8 trạm** và **800,36 s** ở nhóm mô hình. Mức cải thiện công bằng giữa hai phương pháp nằm ở phần
chấm offline (mục 6.3(a)/(a2)), nơi cả hai được chấm trên cùng dòng.

Số lượt bị loại vì tiếp cận chưa tin cậy là **747 / 1.055** (~70,8 %) — chỉ khoảng 3/10 lượt tiếp
cận đủ sạch để chấm.

**Hình 16.** Một trạm của một tuyến, một xe, phiên live 29/11 (`live-session-convergence.png`):
trục hoành là khoảng cách còn lại tới trạm (giảm dần), trục tung là thời gian. Đường xám là thời
gian thực còn lại ước tính từ GPS, đường xanh là ETA hệ thống đã trả. Hình vẽ trên **tuyến 19, trạm
42** (xe `29E-560.03`, **187** dòng dự báo) vì tuyến 32 không đủ quan sát dày cho một trạm đơn lẻ;
điểm cuối của đường xám là **điểm ngoại suy** — quan sát GPS cuối còn cách trạm **157 m**.

![Hình 16](so-lieu/hinh/live-session-convergence.png)

**Hình 17.** Số lượt qua trạm ghi được theo tuyến trong phiên live 29/11
(`live-session-arrivals.png`): cột cao thấp phản ánh độ phủ quan sát không đều giữa bốn tuyến đã
theo dõi, không phải chất lượng dự báo khác nhau.

![Hình 17](so-lieu/hinh/live-session-arrivals.png)

---

## 7. Kết luận và đóng góp của nhóm

Hệ thống đã hiện thực đủ ba lớp Lambda cho bài toán ETA: Batch lưu và xử lý lịch sử trên
HDFS/Spark, Speed duy trì lịch sử quan sát gần, Serving ghép baseline, mô hình và trạng thái mới
để trả ETA. Kết quả lưu trữ/xử lý, phối hợp giữa các lớp và chất lượng dự báo được trình bày ở
Chương 6.

**Đóng góp theo phần việc** (bảng điểm danh từng sinh viên theo sổ phân công của nhóm; ở đây ghi
theo vai trò):

| Vai trò | Sản phẩm để lại |
|---|---|
| Lưu trữ | Bảng quy mô Parquet theo tầng, độ phủ theo ngày, kiểm tra phân vùng (`parquet-products.csv`, `parquet-size-dist.csv`, `parquet-partition-timing.csv`, **Hình 5–7**) |
| Batch | Luồng Bronze → Silver → Gold, số dòng vào/ra, tách wall-time từng stage (`batch-stage-timing.json`, **Hình 2, 7**) |
| Realtime | Cơ chế cửa sổ 180 s / 300 s, độ phủ và độ trễ phục vụ (`speed-*.csv`, `online-latency-summary.json`, **Hình 3–4, 13–17**) |
| Đánh giá ETA | Bảng baseline/mô hình theo MAE, trung vị, P90, theo tuyến và mốc trạm (`test-*.csv`, `live-summary.json`, **Hình 8–12**) |
| Biên tập | Dựng hình tổng quan, đánh số và chú thích, hợp nhất số liệu và sổ nhận định (`nhan-dinh.json`, báo cáo này) |

**Hạn chế cần nêu khi đọc.** Phần chấm offline là **in-sample** theo cách chọn vòng huấn luyện;
nhãn “xe qua trạm” trong phiên live phần lớn là **ngoại suy** từ xu hướng giảm khoảng cách, không
phải đo trực tiếp; và ~71 % lượt tiếp cận live bị loại vì chưa đủ tin cậy. Các hạn chế chi tiết
cùng điều kiện đọc từng số được ghi trong `so-lieu/README.md` (mục 6) và `so-lieu/LUAT-DOC.md`.

**Nguồn tham khảo đã dùng.** Apache Spark/PySpark cho xử lý phân tán, Apache Hadoop HDFS cho lưu
trữ lịch sử, Apache Parquet (qua pyarrow) cho định dạng cột, SQLite ở chế độ WAL cho phục vụ và
cửa sổ quan sát, thư viện **XGBoost** cho mô hình v3, Matplotlib/pandas để dựng hình và tổng hợp,
và Hugging Face Hub làm kho trung chuyển lô JSONL. Nguồn nội bộ: sổ nhận định
`so-lieu/nhan-dinh.json`, luật đọc `so-lieu/LUAT-DOC.md`, và bộ artifact trong
`so-lieu/README.md`.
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
chỉ là dữ liệu thô. Trộn ba đơn vị này là lỗi hay gặp khi đọc kết quả, nên mọi bảng trong báo
cáo đều ghi rõ đang đếm cái gì.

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

Một bản ghi GPS thật, rút gọn trường (lấy từ `data/raw/2026-11-19/bus/batch_050048.jsonl`):

```json
{"vehicle_id": 231968, "plate": "29B20547", "route_id": 2,
 "lat": 20.950966, "lon": 105.74707, "speed": 0.0,
 "direction": 1, "heading_deg": 233.89,
 "current_station_id": 1470, "next_station_id": 1750,
 "device_update_time": "2026-11-19T05:01:17+07:00",
 "crawled_at": "2026-11-19T05:02:11+07:00",
 "quality_status": "ACTIVE_VALID"}
```

Bản ghi cho biết xe nào (`vehicle_id`, `plate`), ở đâu (`lat`, `lon`), hướng nào (`direction`), gần
trạm nào (`current_station_id`, `next_station_id`), thiết bị ghi lúc nào (`device_update_time`) và
crawler nhận lúc nào (`crawled_at`); chênh lệch hai mốc là **độ trễ thu** (bản ghi này gần một
phút).
`quality_status` cho biết bản tin có dùng được không. Trường `speed` chỉ là tốc độ tức thời, không
đủ để biết xe đang tiến hay đứng — Batch phải dựng lại quỹ đạo. Trong ngày mẫu **2026-11-19**, nhánh
GPS ghi **640.945** bản tin của **730** biển số trên **49** tuyến; nhánh sự cố ghi **18.719** bản ghi.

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
| SQLite phục vụ (`serving_bus_system.db`) | Hai nhóm bảng: **danh mục** (tuyến/chiều/trạm/hình tuyến, `canonical_*`) và **baseline** (`agg_segment_travel_times`) | Batch / khởi tạo dữ liệu | Batch, Serving |
| SQLite speed view (`speed_view.db`) | Chuỗi quan sát gần đây theo xe | Speed worker | Serving |

Công nghệ được chọn theo đúng chỗ dùng: **HDFS** giữ lịch sử phân tán và chịu lỗi; **Parquet** là
định dạng cột để chỉ đọc cột/phân vùng cần; **Spark** chia công việc xử lý lịch sử trên cụm;
**SQLite** ở máy chạy ứng dụng để Serving đọc nhanh bảng đã chuẩn bị, và ở chế độ WAL để worker
ghi trong lúc Serving đọc. Serving đọc **cùng một file `serving_bus_system.db`**: nhóm bảng danh mục
để biết thứ tự trạm/hình tuyến, nhóm baseline để tra thời gian đoạn — không có DB danh mục riêng.

### 2.3. Cách nhóm áp dụng Lambda cho bài toán ETA

Điểm điều chỉnh so với Lambda kinh điển nằm ở sản phẩm của Speed. Speed không trả ETA; nó giữ
**lịch sử quan sát gần đây** để Serving khôi phục trạng thái tính đặc trưng (vận tốc trung bình
trong cửa sổ 180 s và 300 s). Serving ghép lịch sử đó với bảng baseline của Batch và với vị trí
xe tự truy vấn tại thời điểm hỏi.

Hai tiến trình có lịch độc lập: worker Speed chạy nền liên tục kể cả khi không có ai xem; Serving
chạy trong tiến trình web, khởi động khi web mở và chỉ xử lý request khi có người hỏi. Vì mỗi yêu
cầu ETA cần vị trí mới nhất, Serving vẫn tự lấy GPS live cho tuyến đang xem thay vì chỉ dựa vào
speed view. Hai nhánh cùng phục vụ một kết quả:
Batch cho biết “đoạn này thường mất bao lâu”, Speed cho biết “xe này đang chạy thế nào”, Serving
kết hợp cả hai. Hình 1 đánh dấu ba khung tương ứng ba lớp và hai đường nạp lịch sử/GPS live vào
Serving.

---

## 3. Batch Layer — lưu trữ và xử lý dữ liệu lịch sử

### 3.1. Thu thập, chuyển lô và lưu dữ liệu gốc

Crawler gom bản tin thành tệp JSONL theo ngày và theo loại, đặt dưới `data/raw/<ngày>/` trên đĩa
local. Mỗi lô có `batch_id` băm từ **`(dataset, đường dẫn nguồn, hash nội dung)`**; đường dẫn object
Bronze dùng riêng **`sha256=<hash nội dung>`**. Vì vậy cùng nội dung nhưng khác đường dẫn nguồn vẫn
là hai lô khác nhau; nhập lại đúng một lô trỏ về cùng object, không tạo bản ghi trùng. Ở Silver,
`event_id` mới là khóa khử trùng. Dữ liệu thô trải **40 ngày**, từ **2026-10-08** đến **2026-11-19**.

Lô được đẩy lên kho trung chuyển Hugging Face, rồi nhập vào **Bronze trên HDFS**. Cây thư mục rút
gọn:

```
data/raw/2026-11-19/
  bus/batch_050048.jsonl
  incidents/batch_050048.jsonl
```

Trên HDFS, lô nằm ở `.../bronze/hf_raw/category=bus/sha256=<digest>/batch.jsonl`; giữ cả đường dẫn
gốc và băm để truy vết. Dữ liệu gốc là để có thể xử lý lại khi logic làm sạch thay đổi: Bronze là
bất biến, mọi bước sau đều dẫn xuất được từ đây.

### 3.2. Làm sạch và xây dựng dữ liệu hành trình Silver

**Hình 2.** Luồng xử lý trong Batch. Nhánh GPS đi từ đọc lô, kiểm tra, khử trùng, nhóm theo xe,
sắp xếp và chiếu lên hình tuyến đến Silver; nhánh sự cố đi thẳng vào Silver. Silver tiếp tục được
tổng hợp thành hai đầu ra Gold: bảng thời gian từng đoạn và mẫu đặc trưng.

~~~mermaid
flowchart LR
    B["Bronze: JSONL theo ngày"] --> V["Kiểm tra trường & chất lượng"]
    V --> D["Khử trùng theo event_id"]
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

Batch biến một bản tin GPS thành một dòng Silver theo bốn ý; giải thích bằng dữ liệu trước, tên hàm
để ở cuối mục.

**1. Kiểm tra và chuẩn hóa.** Bản tin phải có toạ độ hợp lệ, thời gian thiết bị có múi giờ và đủ
trường định danh. Bản ghi thiếu/sai bị loại ngay, không đi tiếp.

**2. Bỏ bản ghi trùng.** Cùng một xe, cùng thời điểm, cùng toạ độ là cùng một quan sát; nếu nó xuất
hiện ở hai lô, chỉ giữ một và ghi lại cả hai lô nguồn.

**3. Gom thành hành trình.** Các quan sát của một xe được sắp theo thời gian. Chỉ khi hai bản tin
cách nhau quá **300 s** mới coi là hành trình mới (xe mất tín hiệu); không cắt theo nửa đêm, nên
một chuyến qua nhiều giờ vẫn liền mạch.

**4. Chiếu lên hình tuyến.** Mỗi tuyến có một đường polyline. Chiếu một điểm GPS lên đường đó cho
biết điểm nằm **cách đầu tuyến bao nhiêu mét** (`s_bus_m`) và **lệch ngang bao nhiêu**
(`cross_track_m`). Hai vị trí liên tiếp cho biết xe đã đi được bao xa (`Δs`); `Δs/Δt` là vận tốc.

Ví dụ minh họa với bản ghi ở mục 1.2 (giá trị chiếu là giả định): giả sử bản ghi được chiếu
`s_bus_m = 4.300 m`; bản tin kế tiếp cách 30 s có `s_bus_m = 4.500 m`. Khi đó `Δs = 200 m`,
`Δt = 30 s`, vận tốc dẫn xuất = 200/30·3,6 = 24 km/h. Nếu `Δs` âm quá 20 m (nhiễu GPS) hoặc vận
tốc vượt 80 km/h, Batch để trống vận tốc thay vì ghi giá trị sai.

Kết quả là một dòng Silver gồm định danh sự kiện, tuyến, xe, thời điểm thiết bị, hướng, toạ độ,
`s_bus_m`, `cross_track_m`, vận tốc dẫn xuất. Parquet ghi theo **tuyến × ngày** để bước sau chỉ đọc
cột/phân vùng cần.

*Cách hiện thực (tra code, không cần để hiểu luồng):* `canonical_event_id` dựng khóa sự kiện;
`merge_bus` gộp lô nguồn; `iter_vehicle_sessions` cắt phiên theo `STALE_DELTA_T_MAX_SEC`;
`project_vehicle_session` chiếu HMM và tính `derived_speed_kmh`. Khóa sắp xếp là
`(route_id, vehicle_id, observed_ms, event_id)` nhưng **partitioner chỉ dùng `route_id + vehicle_id`**,
nên mọi quan sát của một xe vào cùng một phân vùng; nhờ vậy một hành trình không bị cắt sang hai máy.

### 3.3. Tổng hợp Gold và chuẩn bị dữ liệu dự báo

Từ Silver, Batch suy ra thời điểm xe qua trạm, tính thời gian đi từng đoạn, rồi tổng hợp **baseline**
theo tuyến, chiều, loại ngày và khung giờ. Baseline là thống kê lịch sử: mỗi ô cho biết một đoạn
đường thường mất bao lâu.

Song song, Batch tạo **mẫu đặc trưng** cùng nhãn ETA. Nhãn là thời gian thực còn lại tới trạm:
`eta_seconds = crossing_epoch − as_of`, trong đó `crossing_epoch` là lúc `s_bus_m` vượt qua vị trí
trạm đích trên hình tuyến. Thời gian từng đoạn là hiệu hai lần qua trạm liên tiếp; gom theo
tuyến/chiều/loại ngày/khung giờ/quality tier cho `tt_p50_sec` của baseline.

Mẫu đặc trưng dùng **tên cột thật** (`modules/eta/features/causal_eta.py`): `remaining_distance_m`,
`n_stations_ahead`, `direction_id`, `baseline_eta_p50_sec`, `ego_speed_avg_3min_kmh`,
`ego_speed_avg_5min_kmh`, …; nhãn `eta_seconds`. Chỉ dùng thông tin có tại `as_of`; dữ liệu chia
theo thời gian, không trộn ngẫu nhiên. **Hai vận tốc trượt trong mẫu Batch được tái tạo từ chuỗi
quan sát lịch sử**, không lấy từ Speed; ở Serving, cùng hai đặc trưng đó được tính từ speed view và
quan sát live.

Mô hình ETA không thay baseline mà **hiệu chỉnh** nó: `BASE = baseline_eta_p50_sec`, mô hình học
phần dư `eta_seconds − BASE` rồi cộng lại baseline khi dự báo. Đầu ra Batch vì thế có hai dạng: bảng
baseline chuyển sang SQLite phục vụ, và mô hình đã huấn luyện được Serving nạp khi khởi động.

Ví dụ minh họa (không phải số đo): xe còn **nửa đoạn hiện tại** có P50 180 s, rồi còn **một đoạn**
P50 120 s; baseline ≈ 0,5·180 + 120 = 210 s. Mô hình dự báo phần dư −20 s, ETA ≈ 190 s. Nếu mô
hình không dùng được, ETA = baseline.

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
| `route`, `direction_id`, `vehicle` | Định danh lượt dự báo |
| `remaining_distance_m`, `n_stations_ahead` | Khoảng cách và số trạm còn lại |
| `ego_speed_avg_3min_kmh`, `ego_speed_avg_5min_kmh` | Hai vận tốc trượt **tái tạo từ lịch sử ở Batch** |
| `hour_slot`, `day_type` | Điều kiện thời điểm |
| `eta_seconds` | Nhãn: thời gian thực còn lại tới trạm |

### 3.4. Triển khai local và Docker/HDFS

Mã nguồn tách ba phần: điểm vào (`scripts/`), logic nghiệp vụ dùng chung (`modules/`) và cấu hình
môi trường. Cùng một logic chạy được ở hai chế độ:

- **Local** — đọc/ghi trực tiếp trên hệ thống tệp, dùng cho phát triển và kiểm thử nhanh.
- **Docker/HDFS** — HDFS gồm một namenode và hai datanode; Spark gồm một master và hai worker.
  Batch đọc lô từ HDFS, ghi Silver/Gold dạng Parquet, và phân phối công việc cho các worker.

Sơ đồ triển khai rút gọn (tách metadata, block và task):

~~~mermaid
flowchart LR
    C["Crawler"] --> HF["Kho trung chuyển"]
    HF --> IMP["Tiến trình nhập lô"]
    IMP -->|"ghi block"| DN["Datanode"]
    IMP -->|"đăng ký metadata"| NN["Namenode"]
    NN -->|"vị trí block"| DRV["Spark driver"]
    DRV -->|"giao task"| EX["Executor (worker)"]
    EX -->|"đọc block"| DN
    EX -->|"ghi kết quả"| DN
    EX -->|"báo trạng thái"| DRV
~~~

Vai trò: crawler tạo lô; tiến trình nhập lô ghi block vào datanode và đăng ký metadata với namenode;
namenode giữ tên tệp/block/vị trí, **không** chuyển dữ liệu; driver xin vị trí block rồi giao task;
executor đọc/ghi block và báo trạng thái về driver. Khác biệt cốt lõi giữa local và cụm là chỗ
đọc/ghi và cách chia việc, không phải logic làm sạch. Mục tiêu local là vòng phát triển ngắn; mục
tiêu cụm là xử lý lịch sử nhiều ngày trên dữ liệu lớn.

---

## 4. Speed Layer — duy trì lịch sử quan sát gần thời điểm thực

### 4.1. Vì sao ETA cần lịch sử vận tốc

Mô hình ETA cần biết xe đang chạy nhanh hay chậm, không chỉ vị trí. Hai đặc trưng vận tốc là trung
bình trong **180 s** và **300 s** gần nhất. Ví dụ minh họa: nếu một xe đi được 600 m trong 180 s và
1.100 m trong 300 s, hai vận tốc là 600/180·3,6 = 12 km/h và 1.100/300·3,6 = 13,2 km/h. (Số minh
họa, không phải đo.)

Vì vậy phải có chuỗi vị trí trước thời điểm hỏi. Khi web vừa mở, bộ nhớ Serving chưa có chuỗi;
nếu chỉ dùng quan sát từ lúc mở, request đầu thiếu **một phần** đặc trưng (các cửa sổ chưa đủ).
Worker nền thu GPS liên tục và ghi vào speed view để Serving đọc lại.

### 4.2. Speed thu gì và lưu thế nào

**Hình 3.** Luồng dữ liệu Speed. Worker chạy nền, ghi lô quan sát vào speed view; Serving đọc lại
theo thứ tự để dựng đặc trưng.

~~~mermaid
flowchart LR
    G["GPS BusMap"] --> P["Worker nền (45 s/lượt)"]
    TB["TimBus (bù khi thiếu)"] --> P
    T["Sự cố TomTom (120 s/lần)"] --> P
    P -->|"lô quan sát theo tuyến/chiều"| W["SQLite WAL: speed view"]
    W -->|"phát lại theo seq"| S["Serving: dựng đặc trưng"]
~~~

Worker lặp theo từng tuyến/chiều với **chu kỳ mặc định 45 s** (cấu hình được): gọi BusMap, ghi một
lô gồm thời điểm chạy lượt và danh sách xe. Khi một xe không được cập nhật **≥ 60 s** hoặc biến mất
giữa tuyến, nhánh TimBus (2 worker) cố bù; nhánh này bỏ qua xe mà **chính nó** vừa cập nhật TimBus
**< 45 s** (`max_age_sec = poll_interval_sec`) để tránh ghi đè. Sự cố đồng bộ mỗi **120 s**.

Ba mốc thời gian phải tách:

- Với lô BusMap, `observed_epoch` là **thời điểm worker chạy lượt đó** (`now_ts`), không phải thời
  điểm GPS của từng xe; thời gian GPS nằm trong payload của từng xe.
- `created_at` là lúc worker ghi bản ghi; **dọn TTL dùng `created_at`** (`DELETE ... WHERE
  created_at < cutoff`).
- `seq` là **thứ tự công bố lô**, không bảo đảm thứ tự thời gian GPS.

Khi phát lại, Serving lọc theo `observed_epoch` ≥ mốc cần và sắp theo `seq`, tức thứ tự công bố;
muốn đúng thứ tự GPS phải dùng thời gian trong payload.

Mỗi bản ghi có `kind`: `busmap_route` (lô quan sát theo tuyến) hoặc `timbus_hit` (xe bù từ TimBus).
Speed view lưu tối đa **3.600 s** rồi xóa theo **`created_at`**; **thời hạn lưu** này khác **cửa sổ
180/300 s** — cửa sổ là phép tính trên chuỗi, không phải tuổi dữ liệu. SQLite chạy **WAL** vì một
worker ghi liên tục, còn Serving đọc song song; WAL cho phép đọc không chặn ghi.

### 4.3. Quan hệ với Serving

Speed sở hữu việc ghi và dọn speed view; Serving chỉ đọc. Hai tiến trình có vòng đời độc lập:

- Web mở sau: Serving đọc phần đã tích lũy, nên request đầu vẫn có lịch sử.
- Web đóng: worker vẫn chạy, speed view tiếp tục được cập nhật.
- Worker dừng: speed view giữ phần còn hạn; Serving dùng phần đó đến khi hết TTL.

---

## 5. Serving Layer — kết hợp dữ liệu và trả dự báo ETA

### 5.1. Dữ liệu và trạng thái khi phục vụ

Serving dùng bốn nguồn: **bảng baseline** trong `serving_bus_system.db` (thời gian từng đoạn),
**mô hình v3**, **lịch sử trong speed view**, và **trạng thái đặc trưng trong RAM** (chuỗi quan sát
đã nạp, vận tốc trượt, xe dẫn/đi sau, sự cố).

Ba việc phải tách:

1. **Khởi động:** đọc danh mục tuyến/trạm/hình tuyến và baseline từ SQLite; phát lại speed view vào
   trạng thái RAM.
2. **Đồng bộ nền:** tiếp tục nhận lô mới từ speed view.
3. **Xử lý request:** lấy GPS live, ghép với trạng thái đã có, tính đặc trưng và ETA.

### 5.2. Một yêu cầu ETA đi qua những bước nào

**Hình 4.** Sơ đồ trình tự ba giai đoạn: khởi động, đồng bộ nền, xử lý request. Worker Speed chạy
nền độc lập; web mở sau, Serving phát lại lịch sử rồi mới tính.

~~~mermaid
sequenceDiagram
    participant U as Web
    participant S as Serving
    participant DB as SQLite
    participant V as Speed view
    participant UP as Nguồn GPS live
    rect rgb(235,245,255)
    Note over S,V: Giai đoạn 1 — khởi động
    S->>DB: đọc danh mục + baseline
    S->>V: phát lại lô (lọc observed_epoch, sắp seq)
    end
    rect rgb(240,250,240)
    Note over V,S: Giai đoạn 2 — đồng bộ nền
    V-->>S: lô mới
    end
    rect rgb(255,248,235)
    Note over U,UP: Giai đoạn 3 — xử lý request
    U->>S: tuyến / chiều / trạm
    S->>UP: GPS live theo tuyến
    UP-->>S: vị trí xe
    S->>S: ghép live + lịch sử, tính đặc trưng
    S->>DB: tra baseline cho các đoạn còn lại
    S->>S: hiệu chỉnh bằng mô hình (nếu đủ đặc trưng)
    S-->>U: danh sách xe + ETA
    end
~~~

Sơ đồ vẽ đúng ba giai đoạn: request chỉ dùng trạng thái đã nạp, không đọc lại toàn bộ speed view.

Giải thích bằng dữ liệu: mỗi xe live được chiếu lên hình tuyến để biết còn cách trạm bao nhiêu mét;
từ vị trí hiện tại tới trạm đích, Serving cộng thời gian P50 của các đoạn còn lại — đó là **ETA
baseline**. Mô hình không thay baseline mà dự báo **phần dư** so với baseline, dựa trên vận tốc
trượt, xe dẫn/đi sau, sự cố và thời điểm. ETA cuối = baseline + phần dư.

Ví dụ minh họa (không phải số đo): xe còn **nửa đoạn hiện tại** có P50 180 s, rồi còn **một đoạn**
P50 120 s; baseline ≈ 0,5·180 + 120 = 210 s. Mô hình dự báo phần dư −20 s, ETA ≈ 190 s. Nếu mô
hình không dùng được, ETA = baseline.

Ba tình huống phải tách:

- **Thiếu một vài giá trị đặc trưng** (ví dụ một trong hai vận tốc 180/300 s chưa đủ chuỗi): bộ đặc
  trưng **vẫn được dựng**, giá trị thiếu là `None`, mô hình vẫn có thể chạy và trả phần dư. Đây
  **không** phải fallback.
- **Không dựng được bộ đặc trưng** (ví dụ thiếu baseline/không có profile tuyến): `features is None`
  → Serving dùng baseline và gắn `cold_start_causal`; `prediction_source = baseline_fallback`.
- **Mô hình không dùng được:** `model_unavailable` (chưa nạp) hoặc `unknown_route` (chưa có chỉ
  mục) → cũng dùng baseline.

Điều kiện lấy từ `serving_service.get_station_eta`: `features is None` → `cold_start_causal`;
`ml_p50 is None` → `baseline_fallback`. Kết quả cuối là danh sách xe kèm ETA hiển
thị trên màn hình.

---

## 6. Kết quả triển khai và đánh giá

Mọi kết quả dưới đây là phép đo thực hiện ngày **29/11/2026**. Mỗi bảng/hình ghi câu hỏi, phạm vi
và điều kiện đọc; sổ tay `06-so-tay-dien-giai-so-lieu.md` giữ lát cắt chi tiết.

### 6.1. Kết quả lưu trữ và xử lý dữ liệu

**Câu hỏi:** hệ thống đã tổ chức được bao nhiêu dữ liệu, và một lần chạy thật trên cụm xử lý được
gì? **Phạm vi:** toàn kho Parquet (đọc 29/11) và một ngày dữ liệu chạy HDFS/Spark (2026-11-19).

**Bảng 1.** Sản phẩm Parquet theo tầng. “Dòng” là bản ghi; “byte” là nén trên đĩa local, không phải
bản HDFS nhân bản.

| Sản phẩm | Tệp | Dòng | Dung lượng |
|---|---:|---:|---:|
| Gold baseline | 1 | 169.830 | ≈ 2,3 MiB |
| Gold đặc trưng | 48 | 23.366.292 | ≈ 1,46 GiB |
| Silver sự cố | 46 | 1.414.215 | ≈ 24 MiB |
| Silver GPS | 1.882 | 10.107.944 | ≈ 1,06 GiB |
| **Tổng** | **1.977** | — | ≈ **2,54 GiB** |

Gold đặc trưng chiếm phần lớn dung lượng vì mỗi dòng mang 40 đặc trưng; Silver GPS gồm nhiều tệp
nhỏ (chi tiết ở sổ tay). Cắt phân vùng tuyến×ngày chỉ đọc **9.477 / 10.107.944** dòng, nên chọn
Parquet + phân vùng là hợp lý; việc gộp small-files là bước tiếp theo.

**Hình 5.** Wall-time pipeline lịch sử theo stage trên subset 2 ngày/2 tuyến: `silver` **109,52 s**,
`features` **4,819 s**, `serving` **1,275 s**, `baseline` **0,359 s**; tổng **118,452 s** (gồm
**2,479 s** setup). `silver` chiếm phần lớn thời gian vì phải đọc/parse JSONL; tỷ lệ và mẫu số chi
tiết ở sổ tay.

![Hình 5](so-lieu/hinh/batch-stages.png)

**Bảng 2.** Một ngày dữ liệu đi qua HDFS/Spark. Snapshot dựng **17:12:55 29/11 (VN)**; dữ liệu của
**2026-11-19**; **197 lô**, **267.653.040 byte**.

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

Dòng giảm qua từng bước: **640.945** thô → **496.891** sự kiện → **391.088** dòng Silver; tổng đã
loại **123.126** (17.323 + 105.803). Đây là bằng chứng Batch chạy thật trên cụm.

### 6.2. Kết quả phối hợp giữa các lớp Lambda

**Câu hỏi:** khi web vừa mở, request ETA đầu tiên có dùng được lịch sử Speed đã tích lũy không?
**Cách kiểm:** kiểm thử chấp nhận `tests/eta/test_speed_view_acceptance.py` — tiêm chuỗi mẫu, chạy
request đầu, ghi lại hai đặc trưng `ego_speed_avg_3min_kmh`/`ego_speed_avg_5min_kmh`, so với luồng
nhận quan sát liên tục; một Serving khởi động lại đọc từ speed view cho cùng kết quả. **Kết quả:**
đạt. Đây là kiểm thử có kiểm soát, không phải đo hiện trường.

**Phục vụ:** một **vòng poller** thật (gồm gọi mạng) tốn **2,24 s**; riêng **Serving** nạp lại
**15** lô tốn **0,02758 s**. Trên **96** lần gọi `get_station_eta` (**24** lần/tuyến), trung vị
**0,1247 s**, P95 **0,3273 s**, P99 **3,2386 s**; phép đo bấm giờ toàn hàm nên chưa tách được P99
cao là do cache, mô hình hay SQLite. Các bộ đếm worker/độ phủ chi tiết ở sổ tay.

### 6.3. Kết quả giải quyết bài toán ETA

**Cách đọc.** Baseline là bảng P50 thời gian từng đoạn. Nhãn `eta_seconds` là thời gian thực còn
lại tới trạm, suy từ GPS. MAE là trung bình `|pred − actual|` trên **dòng dự báo**; MAE cân bằng
theo lượt cho mỗi **lượt qua trạm** trọng số bằng nhau. Hai cách trả lời hai câu hỏi khác nhau.

**Toàn bộ mốc trạm 1–66 (offline).** n = **8.380.786** dòng, **48 tuyến**, 13–19/11. MAE
**178,972 s → 138,539 s** (giảm **22,6 %**); ≤60 s **33,206 % → 40,72 %**; cân bằng theo lượt
(**690.358**) **129,456 → 100,117 s**. Trên lát cắt bốn mốc 1/2/5/10 (n = **1.763.305**), MAE
**100,326 → 77,889 s**; mô hình thấp hơn baseline ở **96/96 cặp tuyến–chiều**. Offline là
**in-sample** theo cách chọn vòng.

**Bảng 3.** Sai số theo nhóm mốc trạm trên toàn tập test (n = 8.380.786).

| Nhóm mốc trạm | n | MAE baseline | MAE mô hình | ≤ 60 s baseline | ≤ 60 s mô hình |
|---|---:|---:|---:|---:|---:|
| 1 trạm | 386.017 | 61,549 s | 44,287 s | 66,942 % | 81,115 % |
| 2–5 trạm | 2.027.108 | 92,789 s | 72,134 s | 48,678 % | 62,651 % |
| 6–15 trạm | 3.528.524 | 165,141 s | 132,546 s | 31,248 % | 36,792 % |
| 16 trạm trở lên | 2.439.137 | 289,189 s | 217,312 s | 17,84 % | 21,784 % |

Nhóm **16 trạm trở lên** một mình có MAE **217,312 s**, nên không lấy bốn mốc gần để nói “sai số
tổng thể”. Chi tiết lát cắt giờ/khoảng cách/bracket ở sổ tay.

**Phiên live 29/11.** **226** vòng, **25 s**/vòng; **9.040** phản hồi → **36.563** dự báo xe →
**15.450** nhãn dương → **15.113** dự báo ≥30 s; **308** lượt qua trạm của **75** xe. Trên **15.113**
dự báo ≥30 s, **MAE 117,25 s** (trung bình lệch gần hai phút) và **45,02 %** dự báo lệch không quá
60 s — tức khoảng một nửa số dự báo đúng trong một phút, nửa còn lại lệch nhiều hơn. Cân bằng theo
lượt (**307** lượt) cho **88,30 s**; đây là **tác động của cách gán trọng số** (dòng vs lượt), chưa
có phân tích đóng góp sai số từng lượt nên không kết luận nguyên nhân.

**Hình 6.** Hai ô của phân bố sai số. Ô trái: sai số **giây** trên **15.450** dự báo có nhãn dương.
Ô phải: sai số **%** trên **15.113** dự báo ≥30 s. Sai số vẽ theo `pred − actual`: **âm** là ETA
**sớm** hơn thực tế, **dương** là **muộn**. Hai cột biên gộp **406** dự báo |sai số| > 600 s (ô giây
bị cắt tại ±600 s).

![Hình 6](so-lieu/hinh/live-session-errors.png)

Theo nguồn dự báo, nhóm `ml_calibrated` có sai số thấp hơn hẳn nhóm `baseline_fallback`; toàn bộ
fallback là `cold_start_causal`, hai nhóm khác độ khó. Nhãn “xe qua trạm” chủ yếu **ngoại suy**
(3/308 đọc trực tiếp); ~71 % lượt tiếp cận bị loại, nên live chỉ đại diện thiểu số lượt sạch.

**Hình 7.** Một trạm của một tuyến, một xe, phiên live 29/11 (`live-session-convergence.png`):
đường xám là thời gian thực còn lại ước tính từ GPS, đường xanh là ETA đã trả. Hình trên **tuyến
19, trạm 42** (xe `29E-560.03`, **187** dòng) — chuỗi một xe dày nhất; quan sát GPS cuối còn cách
trạm **157 m**, từ đó **thời điểm qua trạm** được ngoại suy.

![Hình 7](so-lieu/hinh/live-session-convergence.png)

---

## 7. Kết luận và đóng góp của nhóm

Hệ thống đã hiện thực đủ ba lớp Lambda: Batch lưu/xử lý lịch sử trên HDFS/Spark, Speed duy trì
lịch sử quan sát gần, Serving ghép baseline + mô hình + trạng thái mới để trả ETA. Kết quả chính:
một ngày **640.945** dòng thô đi qua HDFS/Spark còn **391.088** dòng Silver; request đầu dùng được
lịch sử Speed (kiểm thử đạt); và trên toàn mốc trạm, MAE giảm **22,6 %** so baseline.

**Đóng góp theo phần việc** (bảng điểm danh từng sinh viên theo sổ phân công; ở đây ghi theo vai
trò):

| Vai trò | Sản phẩm / trách nhiệm |
|---|---|
| Lưu trữ | Thiết kế tầng Bronze/Silver/Gold, phân vùng Parquet, kiểm kê quy mô và small-files |
| Batch | Luồng nhập lô, làm sạch/khử trùng, nhóm hành trình, chiếu tuyến; chạy HDFS/Spark |
| Speed | Worker nền, speed view WAL, cửa sổ 180/300 s, TTL và phục hồi lịch sử |
| Serving | Ghép baseline + mô hình residual, đường GPS live, fallback và độ trễ |
| Đánh giá | Baseline, nhãn GPS, MAE theo dòng/lượt, phiên live và kiểm thử request đầu |
| Biên tập | Kiến trúc hình, số liệu, sổ nhận định và bản thảo |

Điều kiện đọc và hạn chế của từng phép đo được ghi cạnh kết quả ở Chương 6 và trong
`06-so-tay-dien-giai-so-lieu.md`; báo cáo không lặp lại danh sách tổng hợp ở phần kết.

**Nguồn tham khảo.** Apache Spark/PySpark (xử lý phân tán; spark.apache.org), Apache Hadoop HDFS
(lưu trữ lịch sử; hadoop.apache.org), Apache Parquet/pyarrow (định dạng cột; parquet.apache.org),
SQLite WAL (phục vụ và cửa sổ quan sát; sqlite.org/wal.html), XGBoost (mô hình v3;
xgboost.readthedocs.io), Matplotlib/pandas (hình và tổng hợp), Hugging Face Hub (kho trung chuyển
lô; huggingface.co/docs/hub). Nguồn nội bộ: `so-lieu/nhan-dinh.json`, `so-lieu/LUAT-DOC.md`,
`so-lieu/README.md`, `06-so-tay-dien-giai-so-lieu.md`.

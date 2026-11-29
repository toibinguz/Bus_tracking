# Lưu trữ và xử lý dữ liệu hành trình xe buýt Hà Nội để ước lượng thời gian đến trạm

*Bản thảo báo cáo học phần **Lưu trữ và xử lý dữ liệu lớn**. Số liệu lấy từ sổ nhận định
`so-lieu/nhan-dinh.json` (sinh 29/11/2026); mọi con số dưới đây kèm cỡ mẫu `n`, đơn vị và
trạng thái **hiện hành** (đo/đọc 29/11) hay **tham chiếu** (sinh trước 29/11).*

> **Nguyên tắc số liệu.** Dữ liệu và mô hình đã **thay đổi nhẹ trong khoảng 27–29/11/2026**, nên
> **mọi phép đo cũ KHÔNG được dùng lại** làm số hiện hành. Con số nào sinh trước 29/11 (kể cả
> manifest mô hình 27/11) chỉ là **tham chiếu** để đối chiếu xu hướng, không thay thế kết quả
> của báo cáo. Kết quả công bố phải là số **đo tươi 29/11**.

**Câu hỏi xuyên suốt.** Từ các bản tin GPS rời rạc và dữ liệu giao thông, nhóm tổ chức dữ
liệu lịch sử và dữ liệu mới đến như thế nào để trả lời “xe này còn bao lâu tới trạm”? Một
chuyến xe tuyến **32** được dùng làm ví dụ xuyên suốt các chương. Ở vài hình, quan sát của
tuyến 32 không đủ dày để dựng biểu đồ, nên hình dùng tuyến khác và **ghi rõ ngay trong chú
thích hình**; mạch kể chuyện vẫn bám tuyến 32, còn các hình ấy được ghi chú là minh họa.

---

## 1. Bài toán và phạm vi

Một hành khách đứng ở trạm chờ xe. Điều họ cần biết là **ETA** — khoảng thời gian còn lại
từ lúc hỏi đến khi xe tới trạm đích. Ba khái niệm phải tách bạch ngay từ đầu:

- **Bản tin GPS** — một mẫu telemetry của một xe tại một thời điểm (vị trí, hướng, tốc độ,
  trạm kế tiếp);
- **một lượt xe qua trạm** — sự kiện một xe thực sự đi qua một trạm, được suy ra từ chuỗi
  bản tin GPS;
- **một dòng dự báo ETA** — một lần hệ thống trả lời “xe X còn bao lâu tới trạm Y”.

Một lượt qua trạm có thể sinh ra **nhiều** dòng dự báo (mỗi chu kỳ hỏi lại một lần), còn
một bản tin GPS chỉ là dữ liệu thô. Phần lớn lỗi diễn giải trong các hệ ETA đến từ việc
trộn ba đơn vị đếm này; vì thế cột “số dòng” và “số lượt” được ghi rõ ở mọi bảng.

Bài toán có ba yêu cầu:

1. **Lưu được lịch sử** — giữ lại toàn bộ bản tin qua nhiều ngày, nhiều tuyến, để tra cứu
   và tái tạo quá khứ.
2. **Xử lý được quy mô nhiều tuyến/ngày** — biến dữ liệu thô thành thời gian từng đoạn
   đường và mẫu huấn luyện trên một cụm máy, không chỉ một máy.
3. **Dùng được quan sát mới** — ngay khi có bản tin mới, phải cập nhật được ước lượng chứ
   không chỉ dựa vào thống kê lịch sử.

**Phạm vi số liệu.** Dữ liệu thô trải **40 ngày**, từ 2026-10-08 đến 2026-11-19
(`raw-day.csv`). Phiên đo trực tiếp (live) được chạy ngày **29/11/2026** trên bốn tuyến
32, 17, 27, 19. Các kết quả mô hình lấy từ manifest v3 (sinh 27/11) được xếp vào nhóm
**tham chiếu**; bản **tái đo ngày 29/11** trên Parquet test được xếp vào nhóm **hiện hành**.

---

## 2. Luồng dữ liệu toàn hệ thống

**Hình 1.** Sơ đồ luồng dữ liệu toàn hệ thống. Mũi tên biểu diễn *dữ liệu được chuyển*,
không biểu diễn thứ tự khởi động chương trình. Bản local đọc lô trên hệ thống tệp; bản
Docker dùng HDFS và Spark cho phần xử lý lịch sử.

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

Luồng có ba nhánh xuất phát từ nguồn GPS/Sự cố: một nhánh **lịch sử** đi qua kho dữ liệu →
Bronze → Silver → Gold → SQLite; một nhánh **huấn luyện** lấy mẫu từ Gold; và một nhánh
**realtime** (Speed → speed view → Serving) thu quan sát nền để phục vụ câu hỏi ETA. Ở
chương 3 ta đi theo một lô GPS; ở chương 4 ta đi theo một yêu cầu ETA.

## 3. Một lô GPS đi từ nguồn đến bảng phục vụ

### 3.1. Thu thập và ghi lô lịch sử

Mỗi bản tin GPS mang các trường `vehicle_id`, `plate`, `route_id`, `lat`, `lon`, `speed`,
`direction`, `heading_deg`, `current_station_id`, `next_station_id`, `device_update_time`,
`crawled_at`, `quality_status`. Trong ngày mẫu **2026-11-19**, nhánh GPS ghi **640.945**
bản tin của **730** biển số trên **49** tuyến và **777** phương tiện; nhánh sự cố (TomTom)
ghi **18.719** bản ghi (`raw-profile-summary.json`, hiện hành, đọc 29/11).

Crawler gom bản tin thành tệp JSONL theo ngày và theo loại, đặt dưới `data/raw/<ngày>/`
trên đĩa local. Dữ liệu thô trải **40 ngày**, từ **2026-10-08** đến **2026-11-19**
(`raw-day.csv`, hiện hành). Số dòng vật lý mỗi ngày được vẽ ở **Hình 5**, tách hai chuỗi
`bus` và `incidents`; **Hình 6** cho phân bố theo giờ của ngày mẫu — cao nhất **41.879
bản tin lúc 8 giờ**, thấp nhất **383 bản tin lúc 1 giờ** (`raw-hour-profile.csv` /
`raw-profile-summary.json`, hiện hành).

![Hình 5](so-lieu/hinh/raw-volume.png)

![Hình 6](so-lieu/hinh/raw-hours.png)

Cùng một lô vật lý được truy cập theo hai cách: bản local đọc thẳng hệ thống tệp, còn bản
Docker đọc lại qua HDFS theo phân vùng ngày. Nhóm có lưu một **lần chạy toàn cụm trên HDFS**
(bản chụp lần chạy **17/11/2026**, phạm vi snapshot **2026-10-07 → 2026-11-12**, trạng thái
**tham chiếu**): **6.076 lô**, **54 tuyến**, **2 executor host**, hoàn tất trong **1.636,261 s**
(`hdfs-snapshot-summary.json`). Đây là chứng cứ lưu trữ và xử lý phân tán thật, không phải số
ETA hiện hành; số đầy đủ ở mục 5.1.

Ngay ở tầng thô đã thấy hai vấn đề phải xử lý. Thứ nhất, **chất lượng bản tin** phân hoạch
đủ 640.945 bản tin thành: `ACTIVE_VALID` **480.123**, `STALE_PING` **85.261**,
`IDLE_DEPOT` **75.172**, `GPS_DRIFT_JUMP` **311**, `OUT_OF_BOUNDS` **78**
(`raw-profile-summary.json`, hiện hành). Thứ hai, **trùng lặp** theo cặp
(biển số, `device_update_time`) là **146.280** bản ghi trong cùng ngày. Không trường bắt
buộc nào bị thiếu: cả 13 trường đều có **0** giá trị khuyết, tương ứng **0,0 %**
(`raw-field-missing.csv`, hiện hành). Độ trễ thu có đuôi rất nặng: trung vị **60,02 s**
nhưng P95 **59.605,337 s**, P99 **160.093,246 s**, lớn nhất **229.113,431 s** — dấu hiệu
một phần bản tin được đẩy lại từ bộ đệm chứ không phải ping tươi.

### 3.2. Tạo hành trình từ các điểm GPS

**Hình 2.** Đường đi của một lô từ Bronze đến Silver. Mũi tên là dữ liệu được chuyển;
số bên cạnh là số dòng của cùng snapshot ngày mẫu.

~~~mermaid
flowchart LR
    B["Bronze: JSONL theo ngày"] --> V["Kiểm tra trường & chất lượng"]
    V --> D["Khử trùng theo (biển, thời điểm)"]
    D --> J["Nhóm thành hành trình theo xe"]
    J --> P["Chiếu GPS lên hình tuyến"]
    P --> S["Silver Parquet · phân vùng tuyến/ngày"]
    T["Sự cố TomTom"] --> S
~~~

Đầu vào của một đợt chạy mẫu là **863.684** dòng bus thô, sau khi lọc và khử trùng còn
**28.403** dòng Silver trên **2** tuyến / **2** ngày; số sự kiện xe phân biệt là **646.949**
(`batch-stage-timing.json`, hiện hành). Bước này là chỗ đắt nhất: nó phải quét và phân tích
cú pháp toàn bộ JSONL thô trước khi chiếu lên hình tuyến.

Parquet được chọn vì định dạng cột chỉ đọc đúng cột cần (vĩ độ, kinh độ, thời điểm, mã
tuyến) thay vì cả bản ghi, và vì Spark chia công việc theo phân vùng. Trên snapshot đầy đủ,
lớp Silver GPS gồm **1.882 tệp**, **10.107.944 dòng**, **1.133.418.025 byte**; lớp Silver
sự cố gồm **46 tệp**, **1.414.215 dòng**, **25.071.398 byte** (`parquet-products.csv`,
hiện hành). Tệp Silver GPS trung vị chỉ **0,5446 MiB** (P95 **1,0932 MiB**, lớn nhất
**1,5006 MiB**), và **1.701 / 1.882** tệp nhỏ hơn **1 MiB** — hệ quả của việc phân vùng
quá mịn theo tuyến×ngày, là lý do cần gộp tệp nhỏ về sau (`parquet-size-dist.csv`, hiện
hành).

### 3.3. Từ hành trình đến baseline và mẫu huấn luyện

**Hình 3.** Silver được tổng hợp thành Gold, rồi tách hai đầu ra: bảng baseline trong SQLite
và mẫu đặc trưng cho mô hình.

~~~mermaid
flowchart LR
    S["Silver Parquet"] --> AGG["Tổng hợp thời gian từng đoạn"]
    S --> LBL["Tạo nhãn ETA (thời gian tới trạm)"]
    AGG --> G["Gold Parquet: đoạn × điều kiện"]
    LBL --> F["Gold Parquet: mẫu đặc trưng"]
    G --> DB["Baseline trong SQLite"]
    F --> M["Huấn luyện mô hình"]
~~~

Ba đơn vị đếm phải tách rõ ở đây. Một **bản tin GPS** là một dòng Silver. Một **lượt xe qua
trạm** là một sự kiện suy ra từ chuỗi bản tin. Một **dòng mẫu dự báo** là một lần hệ thống
trả lời; cùng một lượt qua trạm sinh ra nhiều dòng dự báo, mỗi chu kỳ hỏi lại một lần. Bảng
Gold lưu **một dòng cho mỗi đoạn × điều kiện thời gian**, còn bảng mẫu lưu **một dòng cho
mỗi lần dự báo** — vì thế số dòng hai bảng không so trực tiếp được.

Bảng baseline (số **tham chiếu**, build 27/11, `baseline-summary.json`) có **169.830 ô**,
phủ **48 tuyến**, với ba loại ngày và khung giờ 5–21. Chất lượng ô phân bậc: tier 0
**106.561 ô**, tier 1 **39.077**, tier 2 **21.234**, tier 3 **2.958**; vận tốc trung vị toàn
bảng **21,91 km/h**, thời gian trung vị mỗi ô **119,84 s**. Bảng mẫu đặc trưng (hiện hành)
là Parquet **48 tệp**, **23.366.292 dòng**, **1.568.969.030 byte**, trung vị **30,0849 MiB**
mỗi tệp, không tệp nào dưới 1 MiB (`parquet-products.csv`, `parquet-size-dist.csv`).

Cách mô tả tập huấn luyện/kiểm thử phải nói đúng cấu hình thật của v3. Manifest v3 (tham
chiếu, 27/11) ghi **14.260.253** dòng huấn luyện và **8.306.167** dòng đánh giá
(`v3-evaluation.json`), nhưng `model-profile.json` cho thấy `no_valid = true` và
`early_stopped_on_test = true`: **không có tập kiểm định riêng**, và số vòng dừng sớm
(**2.995**) được chọn trên chính tập test. Nói cách khác, con số **8.306.167** là **tập test**,
không phải hai tập val/test độc lập như cách viết "kiểm định và test" dễ gợi ra; vì thế các
chỉ số ở mục 5.3(b) là **in-sample** theo nghĩa chọn vòng, không phải ước lượng trên dữ liệu
hoàn toàn mới. Thêm nữa, cả **48/48** tệp Gold hiện tại có `sha256` **khác** tệp ghi trong
manifest huấn luyện (`test-input-hashes.csv`), tức dữ liệu đã đổi nhẹ sau lúc fit — nên bản
báo cáo chấm **lại** mô hình v3 trên các dòng mang nhãn `test` của bộ Gold hiện có (mục
5.3(a)/(a2)) thay vì lặp lại số cũ của manifest. Cụm xử lý
phục vụ **904 xe** trên **49 tuyến** (`cluster-summary.json`, hiện hành).

Thời gian từng stage trên subset có kiểm soát (2 ngày / 2 tuyến, `workers=2`,
`batch-stage-timing.json`, hiện hành): `baseline` **0,359 s**, `features` **4,819 s**,
`serving` **1,275 s**; riêng `silver` **109,52 s** chiếm **92,46 %** tổng thời gian. Subset
sinh **6.987** dòng baseline và **60.037** dòng đặc trưng — đủ để so cấu trúc, không đủ để
kết luận về toàn cỗ.

## 4. Một yêu cầu ETA được phục vụ như thế nào?

**Hình 4.** Đường đi của một yêu cầu ETA. Worker Speed chạy nền độc lập; web và Serving
khởi động sau, đọc lại cửa sổ quan sát đã tích lũy.

~~~mermaid
flowchart LR
    G["GPS BusMap / TimBus"] --> W["Speed: poller nền"]
    W --> WAL["SQLite WAL: chuỗi quan sát"]
    WEB["Web mở sau"] --> WIN["Đọc cửa sổ 180 s / 300 s"]
    WAL --> WIN
    G --> LIVE["Serving: GPS live theo tuyến đang xem"]
    WIN --> CALC["Tính vận tốc 180 s & 300 s"]
    LIVE --> CALC
    CALC --> BASE["Tra baseline trong SQLite"]
    CALC --> ML["Gọi mô hình v3"]
    BASE --> OUT["ETA theo xe và trạm"]
    ML --> OUT
~~~

Hai tiến trình có vòng đời khác nhau. Worker Speed chạy liên tục — trong phiên đo 29/11 nó
chạy **102 chu kỳ**, chu kỳ gần nhất hết **37 s** (`cycle_count`, `last_cycle_duration_sec`
trong `speed-health.json`, hiện hành) — và ghi quan sát vào SQLite ở chế độ WAL kể cả khi không
có ai xem; tổng cộng **15.530 lô**, trong đó **7.490** lô BusMap và **8.040** lượt trúng
TimBus, phủ **47 tuyến** (`live-summary.json`, `speed-health.json`, hiện hành). Chế độ WAL
cho phép một tiến trình đọc trong khi tiến trình khác ghi, nên web mở sau vẫn đọc được cửa
sổ quan sát mà không chặn poller.

Con số **226 chu kỳ** ở mục 5.3(c) là **vòng hỏi ETA của chương trình đo live** (mỗi vòng cách
**25 s**), không phải chu kỳ của worker; hai đại lượng này khác đơn vị và khác tiến trình.

Khi người dùng mở web, Serving mới khởi động và **đọc lại** chuỗi quan sát đã tích lũy,
đồng thời tự lấy GPS live cho tuyến đang xem. Vì thế ETA vẫn đúng dù web mở sau worker
nhiều phút. Trong một chu kỳ phục vụ đo được, Serving nhận **13** ứng viên, tất cả ở trạng
thái `RECOVERED_LIVE`, hoàn tất trong **2,24 s**; phần nạp lại gồm **15** lô (trong đó **2** lô
theo tuyến và **13** lượt TimBus) cùng **126** sự cố, riêng bước nạp lại này tốn
**0,02758 s**, và thời gian gọi từng ETA khoảng **0,14–0,17 s** (`runtime-online.json`, hiện
hành).

Một phạm vi cần nói rõ: phiên live ở mục 5.3(c) khởi tạo Serving **trực tiếp**
(`BusMapServingService(load_model=True)`, không truyền `speed_view_store`), nên nó đo đường
**Serving tự truy vấn**; đường **bootstrap từ speed view** mà ứng dụng web thật dùng
(`modules/eta/web_demo/app.py` truyền store vào Serving) được đo riêng bằng phép đo chu kỳ ở
trên. Hai đường bổ sung cho nhau, không thay thế nhau.

Độ trễ của **96** lần gọi `get_station_eta` thật (`online-latency-summary.json`, hiện hành):
trung vị **0,1247 s**, P90 **0,245 s**, P95 **0,3273 s**, P99 **3,2386 s**, trung bình
**0,1971 s**, lớn nhất **3,3563 s**. Đuôi P99 là gai do làm mới cache thượng nguồn, không
phải chi phí mô hình. Theo tuyến, trung vị lần lượt: tuyến 19 **0,0425 s**, tuyến 17
**0,08 s**, tuyến 32 **0,1688 s**, tuyến 27 **0,1789 s**.

Việc tra baseline trong lúc phục vụ đọc từ **SQLite**, không phải Parquet, nên độ trễ ở trên
là của đường SQLite; lợi ích cắt phân vùng của lớp Silver được đo riêng ở mục 5.1.

## 5. Kết quả thực nghiệm

### 5.1. Quy mô xử lý và lưu trữ

**Bảng 1.** Sản phẩm Parquet theo tầng (đọc 29/11, `parquet-products.csv` /
`parquet-size-dist.csv`, hiện hành). “Dòng” là số bản ghi; “byte” là dung lượng nén trên
đĩa local, không phải bản HDFS nhân bản.

| Sản phẩm | Tệp | Dòng | Byte | p50 (MiB) | Tệp < 1 MiB |
|---|---:|---:|---:|---:|---:|
| Gold baseline | 1 | 169.830 | 2.402.119 | 2,2908 | 0 |
| Gold đặc trưng | 48 | 23.366.292 | 1.568.969.030 | 30,0849 | 0 |
| Silver sự cố | 46 | 1.414.215 | 25.071.398 | 0,5474 | 45 |
| Silver GPS | 1.882 | 10.107.944 | 1.133.418.025 | 0,5446 | 1.701 |
| **Tổng** | **1.977** | — | **2.729.860.572** | — | **1.746** |

Hai điều đáng chú ý. Lớp Gold đặc trưng tuy chỉ **48 tệp** nhưng chiếm **1.568.969.030
byte** — gần **57 %** tổng dung lượng — vì mỗi dòng mang 40 đặc trưng; tệp trung vị
**30,0849 MiB**, đúng tầm một tệp Parquet đọc hiệu quả. Ngược lại, lớp Silver GPS có tới
**1.746 / 1.977** tệp toàn kho nhỏ hơn **1 MiB**, phản ánh phân vùng tuyến×ngày quá mịn;
đây là chi phí “small files” cần gộp định kỳ. **Hình 5** và **Hình 6** (mục 3.1) cho thấy
độ phủ dữ liệu thô theo ngày và theo giờ: độ phủ không đều, có ngày dày ngày mỏng, nên mọi
kết luận theo mùa vụ phải kiểm tra lại độ phủ.

**Hình 7** tách wall-time pipeline lịch sử theo stage trên snapshot 2 ngày / 2 tuyến
(`batch-stage-timing.json`, hiện hành): `silver` **109,52 s (92,46 %)**, `features`
**4,819 s (4,07 %)**, `serving` **1,275 s (1,08 %)**, `baseline` **0,359 s (0,30 %)**;
tổng **118,452 s** gồm **2,479 s** setup. Bức tranh rõ: chi phí nằm ở đọc và phân tích
JSONL thô, không ở mô hình hay ghi bảng.

![Hình 7](so-lieu/hinh/batch-stages.png)

**Một lần chạy toàn cụm trên HDFS.** Ngoài phép đo cục bộ ở trên, nhóm còn bản chụp một lần
chạy ghi lịch sử lên HDFS và dựng Silver bằng Spark (chạy **17/11/2026**, phạm vi snapshot
**2026-10-07 → 2026-11-12**, `hdfs-snapshot-summary.json`, trạng thái **tham chiếu**):
**6.076 lô** đã xác minh với **5.433.831.020 byte** thô; đầu vào **12.988.883** dòng GPS thô
của **54 tuyến**, cho ra **7.568.398** dòng được nhận, loại **3.004.451** quan sát trùng và
**2.416.034** dòng không đạt, cộng thêm **381.180** quan sát sự cố; phần đã hợp nhất là
**9.718.018** sự kiện xe phân biệt trong **51.804** phiên xe, phiên lớn nhất **875** sự kiện.
Cụm chạy **2 executor host** với **32** phân vùng Spark, hết **1.636,261 s**. Đây là hình ảnh
thu nhỏ đúng yêu cầu môn học — lưu lịch sử trên HDFS rồi biến nó thành dữ liệu sạch bằng tính
toán phân tán. Số của lần chạy này **sinh 17/11**, chỉ nêu kèm ngày và phạm vi như chứng cứ
lịch sử.

**Đọc theo phân vùng trên lớp Silver** (`parquet-partition-timing.csv`, đo 29/11, hiện hành):
quét toàn bộ tốn **0,3141 s** cho **10.107.944 dòng**; lọc theo tuyến còn **0,0091 s** cho
**169.114 dòng** — nhanh **34,516 lần**; lọc theo tuyến×ngày còn **0,0009 s** cho **9.477
dòng** — nhanh **349 lần**. Điều đáng đọc ở đây là **số dòng thật sự phải chạm**: truy vấn một
tuyến×ngày chỉ đọc **9.477 / 10.107.944** dòng. Phép đo chạy cùng máy, cache nóng, lấy lần
nhanh nhất trong ba lần mỗi truy vấn, nên chỉ nói lên lợi ích của cắt phân vùng — chưa tách
riêng phần tăng tốc do phân vùng và **không** phải tốc độ Spark tổng quát.

### 5.2. Giá trị của lớp Speed

Lớp Speed không trả ETA trực tiếp mà tích lũy quan sát nền để tính hai vận tốc trượt trên
cửa sổ **180 s** và **300 s**. Trong phiên warm 29/11, poller hoạt động ổn định: trên
**102** chu kỳ, chỉ **1** lỗi BusMap (`busmap_ok` **9.791**, `busmap_error` **1**),
**10.760** lần phục hồi từ nguồn live, **475** lượt bỏ qua xe đã về bến,
**2.571** khoảng hụt trên hành lang, **188** lỗi thượng nguồn (`speed-health.json`, hiện
hành).

Độ phủ theo tuyến được chốt bằng hai chỉ số (`speed-coverage.csv`, hiện hành): tuổi tin GPS
và vận tốc. Trung vị tuổi tin nằm trong khoảng hẹp **46,6–52,2 s** (tuyến 1 **46,9 s**,
tuyến 17 **48,5 s**, tuyến 19 **49,4 s**, tuyến 7 **52,2 s**); vận tốc trung vị từ **10,0**
đến **20,0 km/h** và vận tốc trung bình **11,97–22,01 km/h** tùy tuyến — hợp lý với giao
thông nội đô giờ thấp điểm. Vài tuyến không có TimBus trúng (`timbus_hits` = **0**) vẫn
được phủ hoàn toàn bằng BusMap.

Ở đây nói rõ một khoảng trống số liệu: **biểu đồ vận tốc 180 s / 300 s theo thời gian cho
một xe cụ thể không có trong sổ nhận định** — phiên warm chỉ lưu phân bố tuổi tin và vận
tốc theo tuyến, không lưu chuỗi thời gian theo xe. Muốn có biểu đồ đó phải chạy thêm một
phiên warm có ghi chuỗi theo xe rồi đăng ký vào sổ; phần này trình bày các phân bố đã đo
thay thế và không nội suy.

### 5.3. Kết quả ETA

Ba tập kết quả phải đọc riêng vì khác điều kiện và khác độ tươi.

**(a) Tái đo tươi 29/11 trên Parquet test** (`test-error-slices-summary.json`,
`test-exact-hops.csv`, nhóm `test-20261113-1119`, hiện hành). Tập gồm **1.763.305 mẫu**
trên **48 tuyến**, giai đoạn 13–19/11; đây là tập test **in-sample** theo cách chọn vòng
dừng, không phải dữ liệu tương lai. Lát cắt này **chỉ gồm bốn mốc trạm 1/2/5/10** — đúng
bốn mốc dùng khi so v1 ↔ v3 — nên không đại diện cho các mốc xa hơn; phạm vi mọi mốc trạm
được đo riêng ở **(a2)**.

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

Dòng cuối là **MAE cân bằng theo lượt qua trạm**: mỗi lượt xe qua một trạm được tính MAE
riêng rồi lấy trung bình trên các lượt, thay vì để các lượt dài (nhiều mốc trạm) chi phối.
Cách này tránh việc một vài lượt nhiều dòng làm méo sai số trung bình; khoảng cách baseline
→ mô hình thu hẹp lại chính là mức mà mô hình vẫn giữ được lợi thế khi mỗi lượt qua trạm được
tính ngang nhau.

Mô hình hạ MAE khoảng **22 %** (tính trực tiếp từ hai giá trị **100,326 s** → **77,889 s**) và
nâng tỷ lệ đúng trong 60 s từ **49,186 %** lên **61,738 %**;
đổi lại bias âm nhiều hơn (**−28,378 s** so với **−7,319 s**), tức mô hình có xu hướng trả
ETA sớm hơn thực tế — cần cân nhắc khi hiển thị cho hành khách.

**Hình 8** tách MAE, trung vị và P90 theo số trạm còn lại; **Hình 11** và **Hình 12** là
phân bố sai số (giây và % trên tập ETA thực ≥ 30 s); **Hình 9** xếp theo khoảng cách còn
lại và **Hình 10** theo từng tuyến×chiều (dưới đường chéo là tốt hơn baseline).

![Hình 8](so-lieu/hinh/test-error-by-hop.png)

![Hình 9](so-lieu/hinh/test-error-by-distance.png)

![Hình 10](so-lieu/hinh/test-error-by-route.png)

![Hình 11](so-lieu/hinh/test-seconds.png)

![Hình 12](so-lieu/hinh/test-pct_ge30.png)

**Bảng 3.** MAE theo số trạm còn lại (mốc chính xác 1/2/5/10 trạm, hiện hành).

| Còn lại | n | MAE baseline | MAE mô hình |
|---|---:|---:|---:|
| 1 trạm | 386.017 | 61,549 s | 44,287 s |
| 2 trạm | 545.534 | 76,503 s | 55,556 s |
| 5 trạm | 470.844 | 110,057 s | 88,843 s |
| 10 trạm | 360.910 | 165,114 s | 133,294 s |

Sai số tăng đơn điệu theo số trạm còn lại với cả hai phương pháp — đúng trực giác: càng xa
trạm đích thì càng khó đoán — nhưng mô hình luôn thấp hơn baseline khoảng **17–29 s**.

**(a2) Tái đo tươi 29/11 trên toàn bộ mốc trạm** (`test-full-cohort-summary.json`, nhóm
`test-full-20261129`, hiện hành). Vì lát cắt (a) chỉ có bốn mốc trạm, nhóm chấm lại **toàn bộ**
dòng `split = test` với **mọi mốc trạm còn lại (1–66)**: n = **8.380.786 mẫu**, **48 tuyến**,
13–19/11. MAE toàn tập đi từ **178,972 s** (baseline) xuống **138,539 s** (mô hình v3), tương
đương mức giảm **22,6 %**; tỷ lệ sai số ≤ 60 s tăng từ **33,206 %** lên **40,72 %**. Khi cân
bằng theo lượt qua trạm (**690.358** lượt), MAE đi từ **129,456 s** xuống **100,117 s**.

**Bảng 4.** Sai số theo nhóm mốc trạm trên toàn tập test (n = 8.380.786 mẫu).

| Nhóm mốc trạm | n | MAE baseline | MAE mô hình | ≤ 60 s baseline | ≤ 60 s mô hình |
|---|---:|---:|---:|---:|---:|
| 1 trạm | 386.017 | 61,549 s | 44,287 s | 66,942 % | 81,115 % |
| 2–5 trạm | 2.027.108 | 92,789 s | 72,134 s | 48,678 % | 62,651 % |
| 6–15 trạm | 3.528.524 | 165,141 s | 132,546 s | 31,248 % | 36,792 % |
| 16 trạm trở lên | 2.439.137 | 289,189 s | 217,312 s | 17,84 % | 21,784 % |

Đây là **phép đo tươi 29/11**, không mượn lại manifest 27/11; nó xác nhận số ở (b) gần như trùng
khớp, đồng thời cho thấy vì sao không được lấy MAE của bốn mốc trạm 1/2/5/10 để nói "sai số tổng
thể": nhóm mốc **16 trạm trở lên** một mình có MAE **217,312 s**, cao hơn hẳn nhóm ngắn.

**(b) Manifest v3 (số tham chiếu, sinh 27/11)** — `v3-evaluation.json`, `model-versions.csv`
(nhóm `model-v3-manifest`): trên **8.306.167** dòng đánh giá, baseline MAE **179,723 s**,
mô hình MAE **138,912 s**; trung vị **99,511 s** → **80,761 s**; P90 **425,574 s** →
**322,413 s** (**Hình 13**). Các số này **sinh trước 29/11**, chỉ nêu như tham chiếu; không
thay cho bảng tái đo ở (a) và (a2).

Khi so hai phiên bản mô hình phải đọc kèm số dòng, vì chúng **không** chấm trên cùng một tập:
v1 có **8.305.587** dòng còn v3 có **8.306.167** dòng (`model-versions.csv`), và v1/v3 dùng
cửa sổ fit khác nhau nên cả baseline cũng đổi. Vì thế chỉ nên nói v3 **thấp hơn** v1 ở các chỉ
số đã ghi, **không** khẳng định v3 tốt hơn v1 “trên cùng manifest” — hai bản ghi đánh giá khác
nhau. Con số đối chiếu mô hình với baseline đáng tin là bản chấm offline ở (a)/(a2), nơi hai
phương pháp được chấm trên **cùng dòng**.

![Hình 13](so-lieu/hinh/model-versions.png)

**(c) Phiên live 29/11** (`live-summary.json`, `live-eval-crosstabs.json`, nhóm
`live-20261129`, hiện hành): **226 vòng hỏi ETA**, mỗi vòng cách **25 s**, ghi **9.042** dòng
raw và **9.040** phản hồi ETA, thu được **308 lượt qua trạm** của **75 xe** trên 4 tuyến.
Trên tập **actual ≥ 30 s** (n = **15.113** mẫu), MAE **117,25 s**, MdAE **68,81 s**, P90
**229,03 s**, bias **−90,03 s**, WAPE **10,87 %**, tỷ lệ ≤ 60 s **45,02 %** (**Hình 14**).

![Hình 14](so-lieu/hinh/live-session-errors.png)

Cách dựng nhãn phải đọc kèm con số trên. Đường đối chiếu ở đây là **thời gian còn lại ước
tính từ GPS**, không phải mốc xe qua trạm đo trực tiếp: trong **308** lượt qua trạm chỉ
**3** lượt đọc trực tiếp khoảng cách về 0 (`observed_zero`), **305** lượt còn lại **ngoại
suy** từ xu hướng giảm khoảng cách, trong đó **152** lượt được xếp mức tin cậy
`extrapolated`; khoảng cách lấy từ chính phản hồi của Serving và mốc thời gian lấy theo lúc
chương trình gửi truy vấn (`live-eval-crosstabs.json`, hiện hành).

**Hình 15** (theo số trạm còn lại) và **Hình 16** (theo nguồn dự báo và mức tin cậy) cho
thấy chỗ yếu, nhưng hai hình lọc khác nhau nên phải đọc kèm điều kiện. Hình 15 dùng **mọi
ETA thực > 0**: MAE **32,11 / 48,04 / 69,64 / 64,06 / 102,5 s** ứng với **1 / 2 / 3 / 5 / 10**
trạm. Nếu áp cùng điều kiện ≥ 30 s như con số tổng **117,25 s**, mốc **1 trạm** đổi thành
**40,4 s** (n = **1.037** thay vì **1.372**), các mốc còn lại gần như không đổi — nên không
được trộn hai bảng vào một câu so sánh.

![Hình 15](so-lieu/hinh/live-session-by-hop.png)

![Hình 16](so-lieu/hinh/live-session-by-source.png)

Theo nguồn dự báo, `ml_calibrated` có MAE **82,75 s** (n = **13.063**) còn `baseline_fallback`
là **337,1 s** (n = **2.050**). Chênh lệch này **không** phải bằng chứng "mô hình kém khi phải
rơi về baseline": cả **2.050 / 2.050** dòng fallback đều có lý do `cold_start_causal`, và hai
nhóm **khác độ khó** — nhóm fallback có trung vị **12 trạm** còn lại và **1.395,53 s** thời
gian còn lại, so với **8 trạm** và **800,36 s** ở nhóm mô hình. Cách đọc đúng là: **nhóm gặp
cold-start trong phiên này có sai số cao hơn**, còn mức cải thiện công bằng giữa hai phương
pháp nằm ở phần chấm offline (mục 5.3(a)/(a2)), nơi cả hai được chấm trên **cùng dòng**.

Số lượt bị loại vì tiếp cận chưa tin cậy là
**747 / 1.055** (~70,8 %) — nghĩa là chỉ khoảng 3/10 lượt tiếp cận đủ sạch để chấm, một hạn
chế phải nói rõ khi đọc live.

### 5.4. Minh họa ứng dụng: một câu trả lời ETA

Phần này nối kết quả xử lý với thứ hành khách thực sự nhìn thấy. Trong phiên live 29/11
(`live-summary.json`, nhóm `live-20261129`, hiện hành), chương trình đo ghi **308 lượt qua
trạm** của **75 xe** qua **226 vòng hỏi ETA**, mỗi vòng cách **25 s**.

**Hình 17.** Một trạm của một tuyến, một xe, phiên live 29/11 (`live-session-convergence.png`):
trục hoành là khoảng cách còn lại tới trạm (giảm dần từ trái sang phải), trục tung là thời
gian (giây). Đường xám là **thời gian thực còn lại ước tính từ GPS**, đường xanh là **ETA hệ
thống đã trả**. Hai đường càng dính vào nhau thì dự báo càng đúng; khoảng hở giữa chúng chính
là sai số tại từng thời điểm. Khi xe còn xa, hai đường còn tách; khi xe tiến sát trạm, đường
ETA bám sát thời gian thực — đúng trực giác rằng dự báo ngắn hạn chính xác hơn. Hình vẽ trên
**tuyến 19, trạm 42** (xe `29E-560.03`, **187** dòng dự báo) — chọn tuyến 19 vì tuyến 32 không
đủ quan sát dày cho một trạm đơn lẻ. Lưu ý dấu chấm cuối của đường xám là **điểm ngoại suy**:
quan sát GPS cuối cùng của xe còn cách trạm **157 m**, thời điểm qua trạm được suy tiếp từ xu
hướng giảm khoảng cách (`live-eval-crosstabs.json`, hiện hành).

![Hình 17](so-lieu/hinh/live-session-convergence.png)

**Hình 18.** Số lượt qua trạm ghi được theo tuyến trong phiên live 29/11
(`live-session-arrivals.png`): cột cao thấp khác nhau phản ánh độ phủ quan sát không đều giữa
bốn tuyến đã theo dõi, không phải chất lượng dự báo khác nhau.

![Hình 18](so-lieu/hinh/live-session-arrivals.png)

Đọc ba số ở mục 5.3(c) dưới góc nhìn hành khách: với ETA thực từ 30 s trở lên, sai số trung
vị **68,81 s** và **45,02 %** trường hợp sai dưới một phút — nghĩa là với một người chờ xe,
khoảng một nửa số lần hệ thống báo giờ tới trạm lệch không quá một phút, nhưng vẫn còn gần
một nửa số lần lệch nhiều hơn, chủ yếu nghiêng về phía **báo sớm** (bias **−90,03 s**).

Bổ sung một minh họa lịch sử từ phiên **17/11/2026** (tuyến 02, Bệnh viện Việt Đức, xe
**231982**) — **Hình 19** (`hinh/live-distance.png`, nguồn
`archive/docs/evidence/spec41_20261117/viet_duc_summary.json`, trạng thái **lưu trữ**). Phiên
này có **180 yêu cầu** trạm, **214 dự báo** và **97 dòng** cho xe chính; lượt xe qua trạm
được đánh dấu `valid = True` với độ bất định **5,28 s**. Tại truy vấn đầu, baseline trả
**514,81 s** còn mô hình trả **546,7 s**. Hình vẽ đối chiếu hai đường ETA và thời gian thực
theo khoảng cách còn lại, cùng dạng với **Hình 17**. Đây là **bằng chứng quá khứ**: dùng để
minh họa dáng điệu ETA theo khoảng cách, **không** dùng để thay số hiện hành 29/11 và không
gộp chung một câu so sánh với phiên 29/11. Hình vẽ trên **tuyến 02** vì đó là tuyến có quan sát
dày trong phiên lịch sử; tuyến xuyên suốt của báo cáo vẫn là tuyến 32.

![Hình 19](so-lieu/hinh/live-distance.png)

---

## 6. Kết luận

Câu hỏi xuyên suốt — *từ bản tin GPS rời rạc, nhóm tổ chức dữ liệu lịch sử và dữ liệu mới
đến như thế nào để trả lời “xe này còn bao lâu tới trạm”?* — được trả lời bằng ba kết quả
đều có bằng chứng đăng ký trong `so-lieu/nhan-dinh.json`.

**Kết quả 1 — Tổ chức được lịch sử theo tuyến và ngày.** Dữ liệu thô trải **40 ngày**
(2026-10-08 → 2026-11-19); trong ngày mẫu **2026-11-19** có **640.945** bản tin GPS của
**730** biển số trên **49** tuyến. Toàn kho sản phẩm Parquet gồm **1.977 tệp**,
**2.729.860.572 byte**, chia theo tầng: Silver GPS **1.882 tệp / 10.107.944 dòng**, Gold đặc
trưng **48 tệp / 23.366.292 dòng**. Cắt phân vùng tuyến×ngày lộ rõ lợi ích ở **số dòng phải
chạm**: một truy vấn tuyến×ngày chỉ đọc **9.477 / 10.107.944** dòng, thời gian đọc giảm từ
**0,3141 s** (quét toàn bộ) xuống **0,0009 s** — khoảng **349 lần** trong phép đo
(`parquet-products.csv`, `parquet-partition-timing.csv`, hiện hành; đo cùng máy, cache nóng,
lấy lần nhanh nhất trong ba lần nên chỉ nói lên lợi ích cắt phân vùng). Nhóm còn lưu một **lần
chạy toàn cụm trên HDFS** (bản chụp **17/11/2026**, phạm vi **2026-10-07 → 2026-11-12**, tham
chiếu): **6.076 lô**, **12.988.883** dòng GPS thô → **7.568.398** dòng nhận, **1.636,261 s**
(`hdfs-snapshot-summary.json`). Cái giá phải trả là **1.746 / 1.977** tệp nhỏ dưới 1 MiB — một
khoản nợ kỹ thuật cần gộp định kỳ.

**Kết quả 2 — Nối được xử lý batch với dữ liệu mới đến.** Worker Speed chạy nền độc lập với
web: **102 chu kỳ**, **15.530 lô**, phủ **47 tuyến**, chỉ **1** lỗi BusMap; web mở sau đọc
lại cửa sổ quan sát **180 s / 300 s** đã tích lũy trong SQLite WAL. Độ trễ phục vụ đo trên
**96** lần gọi thật có trung vị **0,1247 s** và P95 **0,3273 s**; riêng bước nạp lại **15** lô
trong một chu kỳ phục vụ tốn **0,02758 s** (`speed-health.json`, `online-latency-summary.json`,
`runtime-online.json`, hiện hành). Đây là cơ chế then chốt để ETA dùng được quan sát mới thay
vì chỉ thống kê lịch sử.

**Kết quả 3 — Đo được sai số ETA so với baseline.** Trên **toàn tập test tái đo tươi 29/11**
(n = **8.380.786** mẫu, **48 tuyến**, 13–19/11, mọi mốc trạm 1–66), MAE giảm từ **178,972 s**
xuống **138,539 s** (khoảng **22,6 %**), tỷ lệ sai số ≤ 60 s tăng từ **33,206 %** lên
**40,72 %**; khi cân bằng theo lượt qua trạm (**690.358** lượt), MAE đi từ **129,456 s** xuống
**100,117 s** — xu hướng tốt hơn baseline không phải do vài lượt dài chi phối. Lát cắt **bốn
mốc trạm 1/2/5/10** (n = **1.763.305** mẫu) cho mức giảm tương tự: **100,326 s** → **77,889 s**.
Trên phiên live 29/11 (n = **15.113** mẫu ETA thực ≥ 30 s), MAE **117,25 s**, MdAE **68,81 s**
(`test-full-cohort-summary.json`, `test-error-slices-summary.json`, `live-summary.json`,
hiện hành).

**Nhìn thẳng vào hạn chế.** (i) Phép đo wall-time từng stage chỉ chạy trên **subset 2 ngày /
2 tuyến** — đủ để thấy `silver` chiếm **92,46 %** thời gian, chưa đủ kết luận cho toàn cỗ.
(ii) Các số manifest v3 sinh **trước 29/11** nên xếp loại **tham chiếu**, phải thay bằng bản
tái đo khi công bố chính thức; hơn nữa v1 và v3 chấm trên hai bộ dòng khác nhau
(**8.305.587** vs **8.306.167**) nên không so trực tiếp được. (iii) Ở phiên live,
**747 / 1.055** lượt tiếp cận (~**70,8 %**) bị loại vì chưa đủ tin cậy, nên tập live chỉ phản
ánh thiểu số lượt sạch. (iv) Nhãn “xe qua trạm” trong phiên live phần lớn là **ngoại suy**:
chỉ **3 / 308** lượt đọc trực tiếp khoảng cách về 0, **305** lượt còn lại suy từ xu hướng
giảm khoảng cách — nên đường đối chiếu là **thời gian còn lại ước tính từ GPS**. (v) Phiên
live khởi tạo Serving trực tiếp, nên nó đo đường Serving tự truy vấn, **không** đi qua đường
bootstrap từ speed view mà ứng dụng web thật dùng; đường đó được đo riêng bằng phép đo chu kỳ
phục vụ. (vi) Chuỗi vận tốc 180 s / 300 s theo thời gian cho một xe **không có** trong sổ hiện
tại; báo cáo không nội suy mà trình bày các phân bố đã đo thay thế.

**Đóng góp theo phần việc** (bảng điểm danh từng sinh viên theo sổ phân công của nhóm; ở đây
ghi theo vai trò):

| Vai trò | Sản phẩm để lại |
|---|---|
| Lưu trữ | Bảng quy mô Parquet theo tầng, biểu đồ độ phủ theo ngày, kiểm tra phân vùng (`parquet-products.csv`, `parquet-size-dist.csv`, `parquet-partition-timing.csv`, **Hình 5–7**) |
| Batch | Lần theo một lô Bronze → Silver → Gold, số dòng vào/ra, tách wall-time từng stage (`batch-stage-timing.json`, **Hình 2–3, 7**) |
| Realtime | Cơ chế cửa sổ 180 s / 300 s, đo độ phủ và độ trễ phục vụ (`speed-*.csv`, `online-latency-summary.json`, **Hình 4, 14–18**) |
| Đánh giá ETA | Bảng baseline/mô hình theo MAE, trung vị, P90, theo tuyến và mốc trạm (`test-*.csv`, `live-summary.json`, **Hình 8–13**) |
| Biên tập | Dựng hình tổng quan, đánh số và chú thích, hợp nhất số liệu và sổ nhận định (`nhan-dinh.json`, báo cáo này) |

**Nguồn tham khảo đã thực sự dùng.** Các khung công nghệ xuất hiện trực tiếp trong phép đo:
Apache Spark/PySpark cho xử lý phân tán, Apache Hadoop HDFS cho lưu trữ lịch sử, Apache Parquet
(qua pyarrow) cho định dạng cột, SQLite ở chế độ WAL cho phục vụ và cửa sổ quan sát, thư viện
**XGBoost** cho mô hình v3, Matplotlib/pandas để dựng hình và tổng hợp, và Hugging Face Hub làm
kho trung chuyển lô JSONL. Nguồn nội bộ: sổ nhận định `so-lieu/nhan-dinh.json` cùng luật đọc
`so-lieu/LUAT-DOC.md`, và bộ artifact liệt kê trong `so-lieu/README.md`.


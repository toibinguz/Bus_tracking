## 3. Batch Layer — lưu trữ và xử lý dữ liệu lịch sử

Batch là nhánh xử lý lịch sử: nó nhận lô JSONL thô, làm sạch, dựng hành trình, chiếu GPS lên hình
tuyến, rồi tổng hợp thành hai sản phẩm — **bảng baseline** và **mẫu đặc trưng** dùng cho mô hình.
Batch chạy lại được vì Bronze bất biến; mọi bước sau đều dẫn xuất từ đó.

### 3.1. Thu thập, chuyển lô và lưu dữ liệu gốc

Crawler gom bản tin thành tệp JSONL theo ngày và theo loại, đặt dưới `data/raw/<ngày>/` trên đĩa
local. Mỗi lô có `batch_id` băm từ **`(dataset, đường dẫn nguồn, hash nội dung)`**; đường dẫn object
Bronze dùng riêng **`sha256=<hash nội dung>`**. Vì vậy cùng nội dung nhưng khác đường dẫn nguồn vẫn
là hai lô khác nhau; nhập lại đúng một lô trỏ về cùng object, không tạo bản ghi trùng. Ở Silver,
`event_id` mới là khóa khử trùng.

Lô được đẩy lên kho trung chuyển Hugging Face, rồi nhập vào **Bronze trên HDFS**. Cây thư mục rút
gọn:

```
data/raw/<ngay>/
  bus/<lo>.jsonl
  incidents/<lo>.jsonl
```

Trên HDFS, lô nằm ở `.../bronze/hf_raw/category=bus/sha256=<digest>/batch.jsonl`; giữ cả đường dẫn
gốc và băm để truy vết. Dữ liệu gốc là để có thể xử lý lại khi logic làm sạch thay đổi: Bronze là
bất biến, mọi bước sau đều dẫn xuất được từ đây.

### 3.2. Làm sạch, chiếu HMM và xây dựng dữ liệu hành trình Silver

**Hình 2.** Luồng xử lý trong Batch. Nhánh GPS đi từ đọc lô, kiểm tra, khử trùng, nhóm theo xe,
sắp xếp, chiếu lên hình tuyến đến Silver; nhánh sự cố đi thẳng vào Silver. Silver tiếp tục được
tổng hợp thành hai đầu ra Gold: bảng thời gian từng đoạn và mẫu đặc trưng.

~~~mermaid
flowchart LR
    B["Bronze: JSONL theo ngày"] --> V["Kiểm tra trường & chất lượng"]
    V --> D["Khử trùng theo event_id"]
    D --> J["Nhóm theo xe / hành trình"]
    J --> P["Chiếu HMM lên hình tuyến"]
    P --> S["Silver (Parquet, tuyến × ngày)"]
    I["Sự cố TomTom"] --> S
    S --> AGG["Tổng hợp thời gian từng đoạn"]
    S --> LBL["Tạo nhãn ETA (thời gian tới trạm)"]
    AGG --> G["Gold: baseline matrix"]
    LBL --> F["Gold: mẫu đặc trưng"]
    G --> DB["SQLite phục vụ"]
    F --> M["Huấn luyện mô hình"]
~~~

**Bước 1 — kiểm tra và chuẩn hóa.** Bản tin phải có toạ độ hợp lệ, thời gian thiết bị có múi giờ
và đủ trường định danh. Bản ghi thiếu/sai bị loại ngay, không đi tiếp. Mỗi sự kiện nhận một
`event_id` từ tuyến, xe, thời điểm quan sát và toạ độ, nên hai lần đọc cùng một bản tin cho cùng
danh tính.

**Bước 2 — bỏ bản ghi trùng.** Cùng một `event_id` xuất hiện ở hai lô chỉ được giữ một; hệ thống
ghi lại cả hai lô nguồn để truy vết. Đây là khử trùng theo **sự kiện**, không theo thứ tự tệp.

**Bước 3 — gom thành hành trình.** Các quan sát của một xe được sắp theo thời gian. Chỉ khi hai bản
tin cách nhau quá **300 s** (cấu hình `STALE_DELTA_T_MAX_SEC`) mới coi là hành trình mới vì xe mất
tín hiệu; không cắt theo nửa đêm. Nhờ vậy một chuyến qua nhiều giờ vẫn liền mạch, còn hai chuyến
cách nhau đủ lâu không bị ghép sai.

#### Phép chiếu HMM: vì sao cần và hoạt động thế nào

Một điểm GPS không nói ngay xe nằm ở đâu trên tuyến. Trong đô thị, tuyến có thể chạy song song với
đường khác, có đoạn quay đầu, cầu vượt hoặc toà nhà che tín hiệu; cùng một toạ độ có thể ứng với
nhiều vị trí **cách đầu tuyến** khác nhau. Nếu chỉ chiếu từng điểm độc lập, xe có thể “nhảy” sang
nhánh đường bên cạnh rồi quay lại, làm thời gian đoạn và nhãn ETA sai.

Vì vậy Batch dùng **mô hình Markov ẩn (HMM)** trên cả chuỗi quan sát của một hành trình:

- **Ứng viên:** mỗi điểm GPS được chiếu lên các đoạn gần nhất của hình tuyến; giữ các ứng viên có
  lệch ngang trong ngưỡng cấu hình (`MAX_CORRIDOR_CROSS_TRACK_M`), loại ứng viên trùng nhau trong
  khoảng ngắn và giới hạn số ứng viên mỗi điểm.
- **Điểm phát xạ:** ứng viên càng gần tim đường thì điểm càng cao; hướng di chuyển khớp hướng tuyến
  được cộng thêm.
- **Chuyển trạng thái:** giữa hai điểm liên tiếp, độ dài dọc tuyến phải gần với quãng xe đi được
  trong khoảng thời gian đó; chênh lệch càng lớn thì điểm càng thấp. Một chuyển tiếp bị loại nếu
  vượt quá vận tốc tối đa cấu hình (`GPS_DRIFT_MAX_SPEED_KMPH`) hoặc nhảy lùi quá dung sai
  (`MAX_GPS_BACKWARD_JITTER_M`).
- **Đường đi tốt nhất:** thuật toán chọn chuỗi ứng viên có tổng điểm cao nhất (Viterbi), rồi trả về
  cho mỗi điểm: **vị trí dọc tuyến** `s_bus_m` (mét tính từ đầu tuyến), **lệch ngang**
  `cross_track_m` và **hướng** đã chọn.

Ví dụ minh họa: tại một ngã ba, một điểm GPS có hai ứng viên A và B. Nếu chiếu riêng lẻ, cả hai đều
hợp lệ. Nhưng chuỗi trước đó cho thấy xe đang ở A và điểm kế tiếp cũng gần A; chuyển sang B đòi hỏi
quãng đi lớn hơn vận tốc tối đa, nên HMM loại B. Nhờ vậy `s_bus_m` liên tục, không nhảy nhánh.

Đầu ra quan trọng nhất là `s_bus_m`: nhờ nó, hai quan sát liên tiếp cho biết xe đã đi được bao xa
(`Δs = s_sau − s_trước`), và `Δs/Δt` là vận tốc dọc tuyến. Vị trí này cũng là đầu vào để suy ra
thời điểm qua trạm, thời gian từng đoạn và nhãn ETA. Cùng một mô hình HMM được dùng ở Batch và
Serving để hai bên hiểu “vị trí trên tuyến” theo cùng một cách; khác biệt chỉ là Batch chạy trên
chuỗi lịch sử đã đầy đủ, còn Serving chạy trên chuỗi ngắn quanh thời điểm hỏi.

**Bước 4 — ghi Silver.** Mỗi dòng Silver gồm định danh sự kiện, tuyến, xe, thời điểm thiết bị,
hướng, toạ độ, `s_bus_m`, `cross_track_m` và vận tốc dẫn xuất. Vận tốc dẫn xuất chỉ được ghi khi
hai điểm cùng chiều, khoảng thời gian hợp lệ, `Δs` không âm quá dung sai và vận tốc không vượt
ngưỡng; nếu không, trường để trống thay vì ghi giá trị sai. Silver là **Parquet**, lưu trên HDFS ở
chế độ cụm hoặc trên đĩa local ở chế độ phát triển, phân vùng theo **tuyến × ngày** để bước sau chỉ
đọc cột/phân vùng cần.

**Chia việc.** Khóa sắp xếp là `(route_id, vehicle_id, observed_ms, event_id)` nhưng partitioner chỉ
dùng **`route_id + vehicle_id`**, nên mọi quan sát của một xe vào cùng một phân vùng; trong phân
vùng mới sắp theo thời gian. Nhờ vậy một hành trình không bị cắt sang hai máy, và HMM luôn thấy
chuỗi liên tục của xe đó.

*Cách hiện thực (tra code):* `canonical_event_id`, `merge_bus`, `iter_vehicle_sessions`,
`project_vehicle_session`; HMM nằm ở `modules/ingestion/projection/route_matcher.py`.

### 3.3. Tổng hợp Gold: baseline matrix, feature engineering và mô hình

Batch tạo hai đầu ra Gold từ Silver: **bảng baseline** (thời gian đi từng đoạn theo điều kiện) và
**mẫu đặc trưng** (một dòng cho mỗi lần dự báo, kèm nhãn).

#### 3.3.1. Từ lần qua trạm đến thời gian đoạn

Từ chuỗi `s_bus_m`, hệ thống xác định mỗi lần xe **vượt qua vị trí một trạm**. Thời điểm qua trạm
là mốc để:

- tính **thời gian đi một đoạn**: hiệu hai lần qua trạm liên tiếp trên cùng hành trình;
- tạo **nhãn ETA**: `eta_seconds = crossing_epoch − as_of`, trong đó `as_of` là thời điểm dự báo và
  `crossing_epoch` là lúc xe tới trạm đích.

Một đoạn chỉ được dùng làm mẫu khi hai đầu trạm đều xác định được và thời gian dương. Các lần qua
trạm suy ra từ GPS (không phải dừng đỗ) được đánh dấu để phần đánh giá sau này biết nhãn là ước
tính hay đọc trực tiếp.

#### 3.3.2. Baseline matrix

Baseline là bảng tra **thời gian điển hình của một đoạn đường** theo điều kiện. Khóa của một ô:

`(route_code, direction, from_station_order, to_station_order, day_type, hour_slot)`

Trong đó `direction` là chiều chạy (`go`/`re`), `day_type` là ngày thường / thứ Bảy / Chủ nhật, và
`hour_slot` là khung giờ trong ngày (cấu hình từ 5 đến 21). Mỗi ô lưu:

| Trường | Ý nghĩa |
|---|---|
| `segment_length_m` | Độ dài đoạn theo danh mục |
| `sample_count` | Số mẫu hiệu lực để xét tier (`n_eff`; không phải kích thước tập dùng tính P50 ở tier 2) |
| `quality_tier` | Mức tin cậy của ô (0–3) |
| `tt_p10_sec`, `tt_p50_sec`, `tt_p90_sec` | Phân bố thời gian đi đoạn |
| `tt_mean_sec`, `tt_std_sec` | Trung bình và độ lệch |

**Bốn mức tin cậy.** Mỗi ô được gán tier theo lượng mẫu **hiệu lực** và mức phải mượn dữ liệu:

- **Tier 0** — đủ mẫu trực tiếp cho đúng khung giờ và loại ngày (ngưỡng cấu hình; ngày thường cao
  hơn cuối tuần). Với thứ Bảy/Chủ nhật, nếu mẫu trực tiếp ít, ô được phép **gộp thêm khung giờ
  liền trước và liền sau cùng loại ngày** trước khi xét tier; vì vậy tier 0/1 cuối tuần có thể dựa
  trên mẫu gộp chứ không chỉ mẫu đúng giờ.
- **Tier 1** — có mẫu trực tiếp/gộp nhưng ít hơn ngưỡng tier 0.
- **Tier 2** — không đủ mẫu trực tiếp; ô mượn các khung giờ lân cận, rồi mượn toàn bộ loại ngày,
  rồi mượn toàn bộ đoạn. Tier 2 vì thế vẫn có phân bố nhưng kém đặc thù hơn.
- **Tier 3** — không có mẫu; ô dùng vận tốc trung bình của tuyến để suy ra P50, với P10/P90/độ lệch
  nhân tạo. Đây là **fallback**, không phải quan sát thật.

**`sample_count` là số mẫu hiệu lực dùng để xét tier** (mẫu trực tiếp, hoặc mẫu gộp ±1 giờ cho cuối
tuần), **không** phải kích thước tập giá trị dùng để tính P50 ở tier 2. Ở tier 2, tập dùng để tính
phân bố có thể rộng hơn (nhiều giờ, cả loại ngày hoặc cả đoạn); vì vậy không được đọc
`sample_count` như “số mẫu đã tạo ra P50”. Muốn biết độ tin cậy, phải đọc cùng `quality_tier`.

**Hình 2b.** Lát cắt baseline matrix cho một tuyến/chiều/loại ngày. Hàng là các đoạn nối tiếp,
cột là khung giờ; mỗi ô là một khung giờ và ký hiệu là tier. Ô dữ liệu thật còn chứa
`tt_p10/p50/p90`, `mean`, `std`, nhưng hình chỉ hiển thị mức tin cậy.

| Đoạn \ Giờ | 5 | 7 | 9 | 11 | 13 | 15 | 17 | 19 | 21 |
|---|---|---|---|---|---|---|---|---|---|
| S1 → S2 | ● | ● | ● | ● | ● | ● | ● | ◐ | ○ |
| S2 → S3 | ● | ● | ● | ◐ | ● | ● | ◐ | ○ | × |
| S3 → S4 | ◐ | ● | ● | ○ | ◐ | ● | ○ | × | × |
| S4 → S5 | ○ | ◐ | ● | ○ | ○ | ◐ | ○ | × | × |

Ký hiệu: **●** tier 0 · **◐** tier 1 · **○** tier 2 · **×** tier 3. Ma trận được tra theo khóa
`(route_code, direction, from_station_order, to_station_order, day_type, hour_slot)`; Serving cộng
P50 của các đoạn còn lại, còn mô hình nhận thông tin chất lượng qua các đặc trưng tổng hợp.

Cách phân tier này là một quyết định thiết kế: nó cho phép Serving luôn tra được một ô, nhưng nói
rõ ô đó đáng tin đến đâu. Mô hình **không** nhận trực tiếp `quality_tier`/`sample_count`; thông tin
chất lượng đi vào qua các đặc trưng tổng hợp như `baseline_tier0_frac` và phân bố
P10/P50/P90/độ lệch của các đoạn còn lại. Nếu trên đường còn ít nhất một đoạn tier 3, hàm baseline
chỉ trả P50 và `baseline_tier0_frac`; các phân vị khác để trống để mô hình biết độ tin cậy thấp.

Vì sao chọn độ chi tiết này: tuyến × chiều × đoạn × ba loại ngày × khung giờ đủ để bắt khác biệt
theo giờ và cuối tuần, nhưng không quá mịn đến mức mỗi ô gần như rỗng. Các ô thiếu mẫu được xử lý
bằng tier thay vì bịa thêm dữ liệu. Baseline này được Serving tra và cộng dồn ở mục 5.2.

#### 3.3.3. Feature engineering

Mỗi dòng mẫu là **một lần dự báo** tại thời điểm `as_of`, cho một xe và một trạm đích. Nhãn là
`eta_seconds`; các đặc trưng chia thành nhóm:

| Nhóm | Ví dụ | Vai trò |
|---|---|---|
| Hình học trên tuyến | `s_bus_m`, `s_target_m`, `remaining_distance_m`, `n_stations_ahead`, `progress_ratio` | Xe còn cách trạm bao xa, còn mấy trạm |
| Vận tốc gần đây | `ego_speed_avg_3min_kmh`, `ego_speed_avg_5min_kmh` | Xe đang chạy nhanh hay chậm so với lịch sử |
| Baseline | `baseline_eta_p50_sec`, `baseline_eta_mean_sec`, `baseline_eta_p10_sec`, `baseline_eta_p90_sec`, `baseline_tier0_frac` | Mức nền lịch sử và độ tin cậy của ô |
| Đội xe xung quanh | `lead_bus_dist_ahead_m`, `follow_bus_dist_behind_m`, `n_active_buses_on_route`, `lead_bus_speed_kmh` | Ảnh hưởng của xe phía trước/sau |
| Sự cố | `inc_ahead_total_delay_sec`, `inc_dist_to_nearest_m`, `inc_ahead_jam_length_m`, `inc_info_age_sec` | Ngữ cảnh giao thông và tuổi thông tin |
| Thời gian | `day_type`, `day_of_week`, `hour_slot`, `sin_time`, `cos_time` | Mùa vụ trong ngày/tuần |

**Nguyên tắc chống rò rỉ:** chỉ dùng thông tin có tại `as_of`. Baseline được tra từ dữ liệu **trước**
thời điểm fit; vận tốc trượt chỉ nhìn về quá khứ; sự cố chỉ lấy bản ghi đã biết tại thời điểm dự
báo. Dữ liệu chia theo **thời gian**, không trộn ngẫu nhiên: một giai đoạn để fit baseline, một
giai đoạn để huấn luyện, một giai đoạn để đánh giá.

**Hai đường tạo đặc trưng vận tốc.** Trong mẫu Batch, `ego_speed_avg_3min_kmh`/`5min` được **tái tạo
từ chuỗi quan sát lịch sử** của chính hành trình. Ở Serving, cùng hai đặc trưng được tính từ **speed
view + quan sát live**. Cùng tên, cùng cửa sổ, nhưng nguồn dữ liệu khác nhau; thiết kế phải giữ
cùng định nghĩa để mô hình dùng được ở cả hai nơi.

**Giá trị thiếu.** Một số đặc trưng có thể vắng (ví dụ chưa đủ cửa sổ vận tốc, không có sự cố gần,
baseline tier thấp). Mẫu vẫn được tạo với giá trị thiếu; mô hình học cách xử lý thay vì buộc phải
có đủ mọi trường.

#### 3.3.4. Mô hình hiệu chỉnh baseline

Mô hình không dự báo ETA từ đầu mà học **phần dư** so với baseline:

`BASE = baseline_eta_p50_sec`  
`residual = eta_seconds − BASE`  
`ETA = BASE + model_residual`

Cách này giữ được mức nền lịch sử ổn định và để mô hình chỉ học phần điều chỉnh theo trạng thái xe,
đội xe và sự cố. Mô hình là cây tăng cường (XGBoost) với mục tiêu sai số tuyệt đối; một số đặc
trưng vận tốc/sự cố được ràng buộc đơn điệu để hướng ảnh hưởng không đảo dấu.

**Chia thời gian.** Cấu hình dự án đặt các mốc: fit baseline đến **2026-10-21**, huấn luyện
**2026-10-22 → 2026-11-12**, đánh giá **2026-11-13 → 2026-11-19**. Không có xáo trộn ngẫu nhiên.
Theo cấu hình hiện tại, nhóm **không tách validation**; vòng dừng sớm được chọn trên chính tập
đánh giá. Đây là quyết định vì dữ liệu thời gian còn mỏng, nhưng hệ quả là điểm đánh giá mang tính
**in-sample theo cách chọn vòng**; phần đánh giá sau này phải ghi rõ điều kiện đó.

Khi dự báo, Serving lấy baseline + phần dư; nếu không dựng được bộ đặc trưng, Serving dùng baseline
làm fallback. Cách chia việc này giữ cho Batch và Serving dùng chung một định nghĩa ETA.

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
executor đọc/ghi block và báo trạng thái về driver. Parquet là định dạng tệp của Silver/Gold, nằm
trên HDFS ở chế độ cụm hoặc trên đĩa local ở chế độ phát triển. Khác biệt cốt lõi giữa local và cụm
là chỗ đọc/ghi và cách chia việc, không phải logic làm sạch. Mục tiêu local là vòng phát triển
ngắn; mục tiêu cụm là xử lý lịch sử nhiều ngày trên dữ liệu lớn.
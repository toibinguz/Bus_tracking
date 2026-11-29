# Sổ tay diễn giải số liệu — báo cáo ETA xe buýt Hà Nội

Tài liệu riêng của nhóm. Mục đích: giải thích **từng nhóm phép đo** đủ để một thành viên đọc, kiểm
tra và bảo vệ trước hội đồng, đồng thời chọn bằng chứng cho bản báo cáo chính. Bản chính
(`04-bao-cao.md`) chỉ giữ số đủ hiểu một kết quả; toàn bộ lát cắt chi tiết và phân tích độ nhạy nằm
ở đây.

**Quy ước độ tươi.** `fresh` = chương trình chạy/đọc/truy vấn ngày **29/11/2026**; `reference` =
cấu hình/phương pháp của mô hình huấn luyện trước 29/11, không phải kết quả đo. Không dùng phép đo
sinh trước 29/11 làm số hiện hành. Sổ claims máy đọc: `so-lieu/nhan-dinh.json`; luật đọc:
`so-lieu/LUAT-DOC.md`.

**Năm phạm vi không được trộn.** (1) toàn kho Parquet; (2) một ngày dữ liệu chạy HDFS/Spark; (3)
subset local 2 ngày/2 tuyến; (4) kiểm thử có kiểm soát (mẫu tiêm); (5) phiên live 29/11. Mỗi bảng
dưới đây ghi rõ phạm vi của nó.

---

## 0. Bảng tra nhanh

| Nhóm | Câu hỏi trả lời | Phạm vi | Artifact chính |
|---|---|---|---|
| Dữ liệu thô | Dữ liệu đầu vào sạch/đủ phủ không? | 40 ngày; hồ sơ 1 ngày | `raw-day.csv`, `raw-profile-summary.json` |
| Lưu trữ | Đã tổ chức bao nhiêu, chi phí gì? | toàn kho | `parquet-products.csv`, `parquet-stats-summary.json` |
| Batch stage | Thời gian nằm ở đâu? | subset 2 ngày/2 tuyến | `batch-stage-timing.json` |
| HDFS/Spark | Có chạy thật trên cụm không? | 1 ngày (2026-11-19) | `hdfs-run-20261129.json` |
| Speed | Có duy trì lịch sử quan sát không? | phiên warm ~1 giờ | `speed-health.json`, `speed-coverage-summary.json` |
| Serving | Request đầu có lịch sử? Phục vụ nhanh? | kiểm thử + 1 chu kỳ + 96 lần gọi | `runtime-online.json`, `online-latency-summary.json` |
| Mô hình/baseline | Baseline là gì, đặc trưng nào? | bảng lịch sử + mô hình | `baseline-summary.json`, `model-profile.json` |
| ETA offline | Mô hình tốt hơn baseline bao nhiêu? | test 13–19/11 | `test-error-slices-summary.json`, `test-full-cohort-summary.json` |
| ETA live | Trong phiên thật thì sao? | phiên live 29/11 | `live-summary.json`, `live-funnel.json` |

---

## 1. Dữ liệu đầu vào (raw)

- **Câu hỏi:** dữ liệu thô có đủ phủ và đủ sạch để xử lý không?
- **Cách tạo:** `collect_inventory.py` đếm tệp/byte/dòng vật lý `data/raw/`; `collect_raw_profile.py`
  đọc JSONL một ngày.
- **Thời điểm/phạm vi:** 40 ngày (2026-10-08 → 2026-11-19); hồ sơ chi tiết một ngày mẫu
  **2026-11-19**.
- **Đối tượng đếm:** **dòng vật lý** JSONL, không phải bản tin đã khử trùng. Với ngày mẫu:
  **640.945** dòng bus của **730** biển số / **777** phương tiện trên **49** tuyến; **18.719** bản
  ghi sự cố.
- **Chất lượng:** `ACTIVE_VALID` **480.123**, `STALE_PING` **85.261**, `IDLE_DEPOT` **75.172**,
  `GPS_DRIFT_JUMP` **311**, `OUT_OF_BOUNDS` **78**; **0** trường bắt buộc bị thiếu.
- **Trùng lặp:** **146.280** bản ghi trùng theo `(biển, device_update_time)`.
- **Độ trễ thu:** `crawled_at` − `device_update_time`; trung vị **60,02 s**, P95 **59.605,337 s**,
  P99 **160.093,246 s**, lớn nhất **229.113,431 s**.
- **Cách đọc Hình 5–6:** Hình 5 là số dòng vật lý theo ngày (thang symlog), tách bus/incidents;
  Hình 6 là phân bố theo giờ của ngày mẫu — cao nhất **41.879** lúc 8 giờ, thấp nhất **383** lúc
  1 giờ.
- **Điều kiện:** đây là dữ liệu **một ngày** khi nói chất lượng/độ trễ; không suy ra toàn bộ 40
  ngày. Trùng lặp theo cặp `(biển, thời điểm)` không phải khử trùng đầy đủ.
- **Đường dẫn:** `so-lieu/raw-day.csv`, `raw-profile-summary.json`, `raw-field-missing.csv`,
  `raw-hour-profile.csv`, `hinh/raw-volume.png`, `hinh/raw-hours.png`; script `collect_inventory.py`,
  `collect_raw_profile.py`.

**Diễn giải.** Dữ liệu thật, phủ 40 ngày, nhưng **không dùng trực tiếp được cho ETA**: khoảng 25 %
bản tin trong ngày mẫu không phải `ACTIVE_VALID` (stale/idle/drift), khoảng 23 % trùng theo cặp
`(biển, thời điểm)`, và độ trễ thu có đuôi rất dài. Vì vậy Batch phải có bước kiểm tra chất lượng,
khử trùng và gán nhãn trước khi tổng hợp; đây là lý do tồn tại của Silver/Gold chứ không phải một
bước “cho đẹp”. **Cần thêm bằng chứng:** hồ sơ nhiều ngày để biết ngày mẫu có đại diện không; và
một phép đo tách nguyên nhân đuôi trễ (đẩy lại, thiết bị mất mạng, hay crawler chậm) — các trường
hiện có **không** đủ để kết luận nguyên nhân.

---

## 2. Lưu trữ (Parquet, phân vùng)

- **Câu hỏi:** đã tổ chức được bao nhiêu dữ liệu, chia tầng thế nào, và vì sao chọn Parquet/phân
  vùng?
- **Cách tạo:** `collect_inventory.py` đọc metadata Parquet; `collect_parquet_stats.py` tổng hợp
  phân bố kích thước và đo cắt phân vùng.
- **Thời điểm/phạm vi:** toàn kho `data/lakehouse`, đọc 29/11.
- **Đối tượng đếm:** tệp, byte nén trên đĩa local, số dòng, row group; **không** phải bản HDFS
  nhân bản.
- **Quy mô:** **1.977 tệp**, **2.729.860.572 byte**, **1.746** tệp nhỏ hơn 1 MiB.

| Sản phẩm | Tệp | Dòng | Byte | p50 (MiB) | Tệp < 1 MiB |
|---|---:|---:|---:|---:|---:|
| Gold baseline | 1 | 169.830 | 2.402.119 | 2,2908 | 0 |
| Gold đặc trưng | 48 | 23.366.292 | 1.568.969.030 | 30,0849 | 0 |
| Silver sự cố | 46 | 1.414.215 | 25.071.398 | 0,5474 | 45 |
| Silver GPS | 1.882 | 10.107.944 | 1.133.418.025 | 0,5446 | 1.701 |

- **Đo cắt phân vùng** (`parquet-partition-timing.csv`, cùng máy, cache nóng, 3 lần lấy nhanh
  nhất): quét toàn bộ **0,3141 s** cho **10.107.944 dòng**; lọc một tuyến **0,0091 s** cho
  **169.114 dòng** (nhanh **34,516 lần**); lọc tuyến×ngày **0,0009 s** cho **9.477 dòng** (nhanh
  **349 lần**).
- **Cách đọc:** cột p50/p95/max là kích thước tệp; “tệp < 1 MiB” là chỉ báo small-files. Tỷ số nén
  p50: Gold baseline 1,2677; Gold đặc trưng 1,1385; Silver sự cố 1,6278; Silver GPS 1,2755.
- **Điều kiện:** thời gian đo chỉ nói lên **lợi ích cắt phân vùng** trên một máy; **không** phải
  tốc độ Spark tổng quát. Phân vùng tuyến×ngày quá mịn là nguyên nhân small-files.
- **Đường dẫn:** `parquet-products.csv`, `parquet-files.csv`, `parquet-size-dist.csv`,
  `parquet-stats-summary.json`, `parquet-partition-timing.csv`; script `collect_inventory.py`,
  `collect_parquet_stats.py`.

**Diễn giải.** Cách tổ chức theo tầng đã đạt mục tiêu: Gold đặc trưng chiếm phần lớn dung lượng
(gần 57 %) vì mỗi dòng mang 40 đặc trưng, trong khi Silver GPS bị chia quá mịn (**1.701 / 1.882**
tệp dưới 1 MiB). Cắt phân vùng tuyến×ngày chỉ đọc **9.477 / 10.107.944** dòng — đây là lý do chọn
Parquet + phân vùng thay vì đọc cả bảng. **Cần thêm bằng chứng:** một lần gộp small-files và đo lại
thời gian đọc để chứng minh khoản nợ này xử lý được; và so sánh dung lượng local với dung lượng
HDFS có nhân bản (hiện chưa đo).

---

## 3. Batch — stage local và lần chạy HDFS/Spark

### 3.1. Wall-time từng stage (subset local)

- **Câu hỏi:** thời gian pipeline lịch sử nằm ở đâu?
- **Cách tạo:** `collect_batch_stages.py` gọi nguyên `run_local_batch_pipeline`, bấm giờ hàm stage
  của adapter (không sửa source).
- **Phạm vi:** subset có kiểm soát **2 ngày thật (2026-10-21/22) / 2 tuyến (01, 02)**, `workers=2`,
  snapshot **405 tệp / 345,15 MiB**.
- **Kết quả:** `silver` **109,52 s**, `features` **4,819 s**, `serving` **1,275 s**, `baseline`
  **0,359 s**; tổng **118,452 s**, gồm **2,479 s** setup.
- **Tỷ lệ stage:** `stage_share_pct` chia cho **tổng 118,452 s (có setup)**, nên `silver`
  **92,46 %**, `features` **4,07 %**, `serving` **1,08 %**, `baseline` **0,30 %**. Nếu lấy tổng
  các stage (**115,973 s**) làm mẫu số thì `silver` là **94,44 %** — phải nói rõ mẫu số.
- **Đối tượng đếm:** dòng bus thô **863.684** → Silver **28.403**; sự kiện phân biệt **646.949**;
  baseline **6.987** dòng; đặc trưng **60.037** dòng.
- **Điều kiện:** `baseline` mỏng (chỉ 1 ngày fit); đây là **subset**, không đại diện toàn cỗ; thời
  gian phụ thuộc máy.
- **Đường dẫn:** `batch-stage-timing.json`, `batch-stage-timing.csv`, `hinh/batch-stages.png`;
  script `collect_batch_stages.py`.

**Diễn giải.** Chi phí gần như nằm trọn ở `silver` (đọc/parse JSONL và chiếu tuyến), không ở mô
hình hay ghi bảng. Vì vậy tối ưu Batch nên nhắm vào parse/chiếu và gộp tệp, không phải tăng tốc
`features`/`serving`. **Cần thêm bằng chứng:** chạy stage trên nhiều ngày/tuyến để `baseline` và
`features` có mẫu đủ dày; hiện `baseline` chỉ fit một ngày nên tỷ lệ của nó chưa đáng tin.

### 3.2. Lần chạy thật trên HDFS/Spark

- **Câu hỏi:** hệ thống có chạy thật trên cụm, và một ngày dữ liệu đi qua đó thế nào?
- **Cách tạo:** `collect_hdfs_run.py` xuất tham chiếu lên HDFS rồi submit Spark; đọc
  `HISTORY_INPUT`/`U3_RESULT`.
- **Thời điểm/phạm vi:** snapshot dựng **2026-11-29T10:12:55Z** (17:12:55 giờ VN), xác minh lại
  **11:50:27Z**; dữ liệu của **một ngày 2026-11-19**.
- **Đối tượng đếm:** **197 lô** (118 bus / 79 sự cố), **267.653.040 byte** thô.
- **Hạch toán dòng:** **640.945** GPS thô → loại đầu vào **17.323** → loại trùng **126.731** →
  **496.891** sự kiện phân biệt → loại trong xử lý **105.803** → **391.088** dòng Silver; **18.719**
  quan sát sự cố (0 loại). Tổng đã loại **123.126** = 17.323 + 105.803.
- **Thực thi:** **2 executor host**, **8** phân vùng, **2.154** phiên xe, **825** sự kiện/phiên lớn
  nhất, **164,023 s**. Cấu hình **yêu cầu** của lần submit: 2 core / 512 MiB mỗi executor (không
  phải số đo của lần dựng snapshot).
- **Cách đọc:** đây là số của **một ngày**, không phải toàn kho; `reused_publication=true` nghĩa là
  lần đọc lại chỉ xác minh Parquet, số dòng là của lần dựng snapshot.
- **Đường dẫn:** `hdfs-run-20261129.json`; script `collect_hdfs_run.py`; code
  `modules/lakehouse/hdfs/silver_spark_job.py`.

**Diễn giải.** Đây là bằng chứng mạnh nhất rằng Batch chạy được trên cụm thật: một ngày dữ liệu
**640.945** dòng thô đi qua Bronze → Silver, còn **391.088** dòng sau khử trùng/loại, trên **2**
executor host. Nó chứng minh đường ống phân tán hoạt động, không chỉ mô tả kiến trúc. **Cần thêm
bằng chứng:** chạy nhiều ngày để thấy quy mô toàn kho; và lưu cấu hình thực của lần dựng snapshot
(hiện chỉ có cấu hình yêu cầu của lần submit).

### 3.3. Kiểm chứng cơ chế (đã đối chiếu code)

- **Nhập lặp:** `batch_id` là băm nội dung; Bronze ghi theo `sha256=<digest>/batch.jsonl`;
  `stage_batch` báo lỗi nếu cùng đường dẫn mà khác nội dung; importer bỏ qua chunk đã có receipt.
  Vì vậy **nhập lại cùng nội dung không tạo object mới**. Ở Silver, `event_id` là khóa khử trùng
  (`event_pair` + `merge_bus`), nên chạy lại không nhân đôi dòng Silver. Câu “không sinh bản ghi
  trùng” phải hiểu theo hai phạm vi này.
- **Chia việc theo phiên:** `ordered_event` trả khóa `(route_id, vehicle_id, observed_ms,
  event_id)`; partitioner dùng **`route_id` và `vehicle_id`** (`key[0]*1000003+key[1]`), không dùng
  thời gian. Vì vậy mọi quan sát của một `(tuyến, xe)` rơi vào **cùng một phân vùng**; sắp xếp
  trong phân vùng theo thời gian. Khẳng định “hành trình không bị cắt sang hai máy” là **đúng**
  theo cơ chế này.
- **Đường dẫn:** `modules/lakehouse/hdfs/hf_bronze.py`, `import_history.py`,
  `modules/lakehouse/pipeline/silver.py`, `silver_spark_job.py`.

**Diễn giải.** Hai cơ chế trên giải thích vì sao chạy lại an toàn và vì sao phiên xe không bị chia:
khóa nội dung giữ Bronze bất biến, còn khóa phân vùng giữ thời gian của một xe trong một máy.
**Cần thêm bằng chứng:** một lần chạy lại có chủ đích và so số dòng trước/sau để chứng minh tính
idempotent trên dữ liệu thật, không chỉ đọc code.

---

## 4. Speed Layer

- **Câu hỏi:** Speed có duy trì được lịch sử quan sát để Serving dùng ngay khi web mở không?
- **Cách tạo:** `collect_realtime.py` đọc `data/speed_view.db` (chỉ đọc); `collect_speed_summary.py`
  tổng hợp `speed-coverage.csv`.
- **Thời điểm/phạm vi:** phiên warm **2026-11-29 11:51–12:52** (~1 giờ), một writer session.
- **Đối tượng đếm:** số lô trong speed view, số tuyến, tuổi ping, vận tốc theo tuyến; **không**
  phải số người dùng hay số request.

**Sức khỏe worker** (`speed-health.json`): **15.530** lô (**7.490** BusMap, **8.040** TimBus),
**47** tuyến; **102** chu kỳ, chu kỳ gần nhất hết **37 s** (duration 36,99 s); circuit `CLOSED`;
`busmap_ok` **9.791** / `busmap_error` **1**; `recovered_live` **10.760**; `parked_skip` **475**;
`on_corridor_gap` **2.571**; `upstream_error` **188**; snapshot sự cố **95**. Gap nhiều nhất ở
tuyến 42 (**506**), 146 (**501**), 51 (**460**).

**Độ phủ theo tuyến** (`speed-coverage-summary.json`): **47** tuyến; tuổi tin p50 **34,4–75,4 s**
(nửa giữa **43,5–49,4 s**; tuyến 42 = **75,4 s**); vận tốc p50 **10,0–34,0 km/h** (nửa giữa
**13,8–20,0**; tuyến 101111 = **34,0**); vận tốc trung bình **11,97–32,67 km/h**; **20** tuyến
không trúng TimBus.

**Cơ chế đặc trưng (đối chiếu `modules/eta/features/causal_eta.py`).**
`ego_speed_avg_3min_kmh` và `ego_speed_avg_5min_kmh` là vận tốc trên cửa sổ **180 s** và **300 s**.
`speed(state, seconds)` có **hai nhánh khác nhau**:

- **Cửa sổ một phần:** nếu chưa đủ lịch sử (`end.epoch − state.started < seconds`), hàm lấy điểm
  đầu và tính trên **khoảng thời gian đang có**. Nếu khoảng đó ≥ `MIN_SPEED_WINDOW = 30 s`, hàm
  **vẫn trả một giá trị** — không phải `None`. Đây là trường hợp xe mới xuất hiện.
- **Kiểm tra độ lệch 30 giây:** nếu đã đủ lịch sử nhưng điểm gần nhất lệch `seconds` quá
  `WINDOW_TOLERANCE = 30 s`, hàm trả **`None`**. Đây là nhánh khác, không phải “cửa sổ một phần”.

Ngoài ra trả `None` khi thời lượng `< 30 s`, có khoảng trống `> MAX_GAP = 120 s`, hoặc vận tốc
`> 80 km/h`. Hệ quả: **`None` (thiếu đặc trưng) khác với vận tốc 0**, và một cửa sổ một phần vẫn có
thể là số dùng được.

**Lưu trữ:** `speed_view_store` ghi hai loại bản ghi (`busmap_route`, `timbus_hit`), TTL mặc định
**3.600 s**; `prune_expired` xóa theo **`created_at`** (`DELETE ... WHERE created_at < cutoff`).
**TTL 1 giờ** khác với **cửa sổ đặc trưng 180/300 s**: TTL là thời hạn lưu, cửa sổ là phép tính
trên chuỗi. SQLite chạy **WAL** để worker ghi trong khi Serving đọc.

**Ba mốc thời gian:** với lô BusMap, `observed_epoch` là **thời điểm worker chạy lượt** (`now_ts`),
không phải thời điểm GPS của từng xe (thời gian GPS nằm trong payload); `created_at` là lúc ghi;
`seq` là **thứ tự công bố lô**. Khi phát lại, Serving lọc theo `observed_epoch` và sắp theo `seq`
(thứ tự công bố), không phải thứ tự GPS. Chu kỳ mặc định **45 s**; nhánh TimBus bỏ qua xe mà chính
nó vừa cập nhật **< 45 s** (`max_age_sec = poll_interval_sec`).

- **Cách đọc:** tuổi ping thấp = quan sát tươi; vận tốc p50 thấp ở giờ thấp điểm là hợp lý. Biên
  cao (tuyến 42, 101111) là ngoại lệ, không phải khoảng hẹp.
- **Điều kiện:** chỉ **~1 giờ warm**; `vehicles_observed` là xe **đã quan sát**, không phải mẫu số
  đội xe đang hoạt động; không phải ETA trả người dùng.
- **Đường dẫn:** `speed-health.json`, `speed-coverage.csv`, `speed-coverage-summary.json`,
  `speed-cycles.csv`, `speed-ping-age-histogram.csv`, `speed-timbus.csv`; script
  `collect_realtime.py`, `collect_speed_summary.py`.

**Diễn giải.** Worker chạy nền ổn định (102 chu kỳ, 1 lỗi BusMap) và phủ 47 tuyến, nên khi web mở
đã có chuỗi để phục hồi. Nhưng độ phủ không đều: 20 tuyến chỉ có BusMap, vài tuyến có gap lớn
(42/146/51) cho thấy khả năng thiếu quan sát; **chưa đo trực tiếp** tỷ lệ cửa sổ một phần/`None`
theo tuyến. Đây là lý do phải phân biệt ba trạng thái: **có giá trị đầy đủ**, **cửa sổ một phần**, **thiếu**. **Cần thêm
bằng chứng:** đo tỷ lệ từng trạng thái theo tuyến/giờ; và mở rộng phiên warm để biết gap có lặp lại
theo lịch hay không.

---

## 5. Serving Layer

- **Câu hỏi:** Serving dùng dữ liệu nào, khôi phục lịch sử ra sao, và một request ETA được tính thế
  nào?
- **Cách tạo:** `collect_runtime.py online` đo một chu kỳ poller + 3 lần gọi; `collect_latency.py`
  đo 96 lần gọi; `tests/eta/test_speed_view_acceptance.py` kiểm thử request đầu.
- **Thời điểm/phạm vi:** 29/11; một chu kỳ poller thật (tuyến 02, cả hai chiều); 96 lần gọi trên 4
  tuyến.

Serving chạy trong tiến trình web; worker Speed là tiến trình riêng. **Ba thời điểm phải tách:**
1. **Khởi động tiến trình:** Serving đọc lại cửa sổ quan sát từ speed view vào trạng thái RAM.
2. **Đồng bộ nền:** trong lúc phục vụ, Serving nhận thêm quan sát mới.
3. **Xử lý một request:** lấy GPS live theo tuyến đang xem, xác định xe đang tiến về trạm, chiếu lên
   tuyến, tính khoảng cách và đặc trưng, tra baseline, hiệu chỉnh bằng mô hình.

**Thiếu đặc trưng khác fallback.** Thiếu một vài giá trị (ví dụ một vận tốc 180/300 s) vẫn dựng
được bộ đặc trưng với `None`; mô hình vẫn có thể chạy. `cold_start_causal` chỉ khi `features is
None` (không dựng được bộ đặc trưng, ví dụ thiếu baseline/profile); `model_unavailable` và
`unknown_route` là lý do khác.

**Đo một chu kỳ** (`runtime-online.json`): một **vòng poller** (gồm gọi mạng) nhận **13** ứng viên,
tất cả `RECOVERED_LIVE`, tốn **2,24 s**; riêng **Serving** nạp lại **15** lô (2 lô theo tuyến, 13
lượt TimBus) + **126** sự cố tốn **0,0275804 s**; 3 lần gọi ETA **0,1607 / 0,1434 / 0,1660 s**.

**Độ trễ** (`online-latency-summary.json`): **96** lần gọi, **24 lần mỗi tuyến** (2 chiều × 4 mốc
× 3 vòng = 24). Trung vị **0,1247 s**, P90 **0,245 s**, P95 **0,3273 s**, P99 **3,2386 s**, trung
bình **0,1971 s**, lớn nhất **3,3563 s**. (Trường `by_route.calls` từng ghi 192 do dùng `g.size`
đếm số ô; đã sửa thành `len(g)` = 24.) Phép đo bấm giờ **toàn hàm** `get_station_eta`, nên chưa
tách được P99 cao là do cache, mô hình hay SQLite.

**Kiểm thử request đầu** (`test_first_station_eta_uses_replayed_three_and_five_minute_speeds`):
tiêm chuỗi mẫu, chạy request ETA đầu tiên, ghi lại `ego_speed_avg_3min_kmh`/`ego_speed_avg_5min_kmh`
và so với giá trị kỳ vọng; một Serving khởi động lại đọc từ speed view cho cùng kết quả. Đây là
**kiểm thử có kiểm soát**, không phải đo hiện trường. Chạy lại 29/11: **1 passed in 8.00 s**.

**Baseline là đầu vào của mô hình:** `BASE = 'baseline_eta_p50_sec'`; mô hình học **residual**
`eta_seconds − baseline_eta_p50_sec`, rồi cộng lại baseline khi dự báo. Vì vậy baseline không nối
song song với mô hình mà là **đầu vào** của phép hiệu chỉnh.

- **Cách đọc:** 2,24 s là **vòng poller có mạng**, không phải thời gian Serving; 0,02758 s mới là
  bước nạp lại của Serving. P50/P95 là độ trễ gọi service, không phải HTTP.
- **Điều kiện:** phiên live khởi tạo Serving **trực tiếp** (không truyền speed view), nên đo đường
  “Serving tự truy vấn”; đường bootstrap từ speed view đo riêng bằng phép đo chu kỳ.
- **Đường dẫn:** `runtime-online.json`, `online-latency.csv`, `online-latency-summary.json`;
  `tests/eta/test_speed_view_acceptance.py`; code `modules/eta/serving/serving_service.py`,
  `speed_view_store.py`.

**Diễn giải.** Serving đọc lại lịch sử chứ không tính lại từ đầu, nên request đầu tiên vẫn có đặc
trưng 180/300 s (kiểm thử chứng minh). Độ trễ gọi service ở mức chấp nhận được (P50 0,1247 s, P95
0,3273 s), nhưng P99 3,2386 s chưa được quy nguyên nhân. **Cần thêm bằng chứng:** đo tách cache/mô
hình/SQLite trong `get_station_eta`, và đo độ trễ qua HTTP thay vì gọi hàm.

---

## 6. Baseline và mô hình

**Baseline** (`baseline-summary.json`, `collect_baseline.py` truy vấn `serving_bus_system.db` dựng
27/11, chạy 29/11):

- **169.830 ô**, **48 tuyến**, ba loại ngày, khung giờ **5–21**.
- Tier: 0 **106.561**, 1 **39.077**, 2 **21.234**, 3 **2.958**.
- Vận tốc từng ô: **trung vị 21,91 km/h**, **trung bình 23,01 km/h**.
- Thời gian P50 từng ô: **trung bình 119,84 s**, **trung vị 97,04 s**.
- Vận tốc là **suy luận** `length*3.6/tt_p50`, không phải GPS.

**Mô hình** (`model-profile.json`, đọc từ `model.json`/manifest):

- 40 đặc trưng; objective `reg:absoluteerror`; cây tối đa quan sát **6**; **3.000** cây;
  **372.184** nút; `best_iteration` **2.995**; `no_valid = true`; `early_stopped_on_test = true`.
- **Đặc trưng thật** (`modules/eta/features/causal_eta.py`), nhóm chính: hình học (`s_bus_m`,
  `s_target_m`, `remaining_distance_m`, `n_stations_ahead`, `progress_ratio`), vận tốc
  (`ego_speed_avg_3min_kmh`, `ego_speed_avg_5min_kmh`), baseline (`baseline_eta_p50_sec`,
  `baseline_eta_mean_sec`, `baseline_eta_p10_sec`, `baseline_eta_p90_sec`, …), đội xe
  (`lead_bus_dist_ahead_m`, `follow_bus_dist_behind_m`, `n_active_buses_on_route`, …), sự cố
  (`inc_ahead_total_delay_sec`, `inc_dist_to_nearest_m`, …), thời gian (`day_type`, `day_of_week`,
  `hour_slot`, `sin_time`, `cos_time`).
- **Nhãn:** `eta_seconds` = `crossing_epoch − as_of`; `history_seconds` cho biết đã tích lũy bao
  lâu. Nhãn dương mới dùng để chấm.
- **Cảnh báo tên cột:** bảng mô tả trong báo cáo dùng tên diễn giải (`distance_m`,
  `remaining_hops`, `direction`); schema thật là `remaining_distance_m`, `n_stations_ahead`,
  `direction_id`.

- **Đường dẫn:** `baseline-summary.json`, `baseline-quality.csv`, `baseline-profile.csv`,
  `baseline-route-stats.csv`, `baseline-slowest.csv`, `baseline-route-tier.csv`,
  `model-profile.json`, `model-importance.csv`; code `modules/lakehouse/pipeline/schema.py`,
  `modules/eta/features/causal_eta.py`, `modules/eta/training/causal_eta_training.py`.

**Diễn giải.** Baseline là **bảng tra thời gian đoạn đường** theo tuyến/chiều/loại ngày/khung giờ;
mô hình không thay baseline mà học phần **dư** so với baseline, nên chất lượng ETA phụ thuộc cả
hai. Vì baseline là trung bình lịch sử, nó không phản ứng với xe cụ thể; phần hiệu chỉnh mới dùng
vận tốc và bối cảnh. **Cần thêm bằng chứng:** đo riêng đóng góp của từng nhóm đặc trưng (ablation)
và kiểm tra ngoài mẫu theo thời gian.

---

## 7. Chất lượng ETA

**Định nghĩa chỉ số (dùng thống nhất trong báo cáo và sổ tay):**

- `AE_i = |pred_i − actual_i|` (giây) — sai số tuyệt đối của dự báo thứ `i`.
- `MAE = (1/n) · Σ AE_i` — trung bình sai số tuyệt đối; `n` = số **dòng dự báo**.
- `MdAE = median(AE_i)` — trung vị; ít bị vài dòng lỗi lớn kéo lệch.
- `P90 = phân vị 90 của AE_i` — 10 % dự báo sai nhiều hơn mức này.
- `bias = (1/n) · Σ (pred_i − actual_i)` — dấu âm nghĩa là ETA **sớm** hơn thực tế.
- `WAPE = (Σ AE_i) / (Σ actual_i) · 100 %` — sai số tương đối theo tổng thời gian thực.
- `within60 = (# AE_i ≤ 60) / n · 100 %`.
- `MAE cân bằng theo lượt = (1/C) · Σ_c [ (1/n_c) · Σ_{i∈c} AE_i ]` — `C` = số **lượt qua trạm**,
  `n_c` = số dự báo của lượt `c`. Mỗi lượt trọng số bằng nhau.

**Ví dụ minh họa (không phải số đo).** Ba dự báo có `actual = 100, 200, 50` giây và
`pred = 90, 180, 70`: `AE = 10, 20, 20`; `MAE = 50/3 = 16,67 s`; `MdAE = 20 s`;
`bias = (90+180+70 − 350)/3 = −3,33 s`; `WAPE = 50/350 = 14,29 %`; `within60 = 3/3 = 100 %`.
Nếu hai dự báo đầu thuộc lượt A và dự báo cuối thuộc lượt B: MAE lượt A = 15 s, lượt B = 20 s,
MAE cân bằng theo lượt = 17,5 s (khác MAE theo dòng 16,67 s).

### 7.1. Offline — bốn mốc trạm 1/2/5/10

- **Phạm vi:** **1.763.305** dòng, **48 tuyến**, 13–19/11; **in-sample** theo cách chọn vòng dừng.
- **Kết quả:** baseline MAE **100,326 s** → mô hình **77,889 s**; MdAE **61,224 → 42,218**; P90
  **217,298 → 177,999**; bias **−7,319 → −28,378**; WAPE **19,254 → 14,948 %**; ≤60 s **49,186 →
  61,738 %**; MAE cân bằng theo lượt (**655.717** lượt) **81,063 → 60,695 s**.
- **Theo mốc:** 1 trạm **61,549 → 44,287**; 2 trạm **76,503 → 55,556**; 5 trạm **110,057 →
  88,843**; 10 trạm **165,114 → 133,294**.
- **Độ rộng:** **96/96** cặp tuyến–chiều có `model_mae < baseline_mae`
  (`test-error-by-route.csv`).
- **Lát cắt khác:** 18 giờ, 6 khoảng cách, 3 bracket — kiểm tra độ nhạy, không cần đưa hết vào báo
  cáo.
- **Đường dẫn:** `test-error-slices-summary.json`, `test-exact-hops.csv`,
  `test-error-by-route.csv`, `test-error-by-hop.csv`, `test-error-by-hour.csv`,
  `test-error-by-distance.csv`, `test-error-by-bracket.csv`; script `collect_test.py`,
  `collect_error_slices.py`.

**Diễn giải.** Trên mốc gần, mô hình giảm MAE khoảng 22 % và tăng tỷ lệ đúng trong 60 s; mức giảm
xuất hiện ở cả 96/96 cặp tuyến–chiều, nên không phải may mắn ở vài tuyến. Đổi lại bias âm hơn
(dự báo sớm), cần cân nhắc khi hiển thị. **Cần thêm bằng chứng:** đánh giá ngoài mẫu theo thời gian
(huấn luyện trước, test sau) để loại lo ngại in-sample.

### 7.2. Offline — toàn bộ mốc trạm 1–66

- **Phạm vi:** **8.380.786** dòng, **48 tuyến**, 13–19/11.
- **Kết quả:** MAE **178,972 → 138,539 s** (giảm **22,6 %**); MdAE **99,187 → 80,593**; P90
  **423,48 → 321,552**; bias **−57,803 → −49,483**; WAPE **12,216 → 9,456 %**; ≤60 s **33,206 →
  40,72 %**; cân bằng theo lượt (**690.358**) **129,456 → 100,117 s**.
- **Theo nhóm:** 1 trạm (386.017) **61,549 → 44,287**; 2–5 (2.027.108) **92,789 → 72,134**; 6–15
  (3.528.524) **165,141 → 132,546**; 16+ (2.439.137) **289,189 → 217,312**.
- **Điều kiện:** cùng tập **in-sample**; chỉ lưu tổng hợp, không lưu từng dòng.
- **Đường dẫn:** `test-full-cohort-summary.json`; script `collect_test_full_cohort.py`.

**Diễn giải.** Đây là con số **đầu bảng** cho offline: mọi mốc trạm, không chỉ bốn mốc gần. Nhóm
16+ trạm một mình có MAE **217,312 s**, nên không được lấy bốn mốc gần để nói “sai số tổng thể”.
**Cần thêm bằng chứng:** tách theo tuyến/giờ trên toàn mốc để biết mô hình yếu ở đâu.

### 7.3. Phiên live 29/11

- **Phạm vi:** **226** vòng, cách **25 s**; **9.040** phản hồi; **36.563** dự báo xe; **15.450**
  dự báo có nhãn dương; **15.113** dự báo `actual≥30 s`; **308** lượt qua trạm của **75** xe;
  **1.055** lượt tiếp cận, **747** bị loại.
- **Kết quả `actual≥30 s`:** MAE **117,25 s**, MdAE **68,81 s**, P90 **229,03 s**, bias **−90,03 s**,
  WAPE **10,87 %**, ≤60 s **45,02 %**.
- **Cân bằng theo lượt:** **88,30 s** trên **307** lượt có dự báo (cùng tập ≥30 s).
- **Theo mốc:** 1/2/3/5/10 trạm MAE **32,11 / 48,04 / 69,64 / 64,06 / 102,5 s** (mọi ETA > 0);
  nếu lọc ≥30 s, mốc 1 trạm còn **40,4 s** (n **1.037** thay vì **1.372**).
- **Theo nguồn:** `ml_calibrated` **82,75 s** (n **13.063**), `baseline_fallback` **337,1 s** (n
  **2.050**), toàn bộ fallback là `cold_start_causal`; hai nhóm khác độ khó.
- **Theo tuyến:** 32 **86,51 s**, 19 **109,93**, 27 **110,82**, 17 **165,75**. Chiều 1 **96,52** so
  chiều 0 **136,62**.
- **Vì sao Hình 16 chọn tuyến 19 / trạm 42:** đây là chuỗi một xe dày nhất (**187** dòng cho xe
  `29E-560.03`); tuyến 32 có chuỗi dày nhất **157** dòng (trạm 29) nên vẫn dùng được nhưng ngắn
  hơn. Lý do đúng là “chọn chuỗi dày nhất”, **không** phải “tuyến 32 không đủ quan sát”.
- **Cách dựng nhãn:** `actual` = thời điểm qua trạm suy từ GPS trừ `query_epoch`; chỉ **3/308** lượt
  đọc trực tiếp khoảng cách về 0, **305** lượt ngoại suy; **152** lượt mức `extrapolated`.
- **Điều kiện:** dự báo trên cùng xe/trạm **tương quan**; ~**70,8 %** lượt bị loại; phiên live đo
  đường Serving tự truy vấn, không phải bootstrap; **406** dự báo |sai số| > 600 s bị gộp ở hai cột
  biên Hình 13.
- **Đường dẫn:** `live/session_20261129/live-summary.json`, `so-lieu/live-funnel.json`,
  `live/session_20261129/live-eval.csv`, `live/session_20261129/live-arrivals.csv`,
  `live/session_20261129/live-eval-crosstabs.json`; script `collect_live_session.py`,
  `collect_live_funnel.py`.

**Diễn giải.** Trong phiên thật, MAE **117,25 s** theo dòng nhưng chỉ **88,30 s** khi mỗi lượt qua
trạm trọng số bằng nhau. Số dòng mỗi lượt không đều (trung vị 36, tối đa 186); cân bằng theo lượt
cho mỗi lượt trọng số bằng nhau, nên lượt ít dòng cũng được tính ngang. Đây chỉ là **tác động của
cách gán trọng số**; **chưa có phân tích đóng góp sai số từng lượt**, nên không kết luận nguyên
nhân. Nhóm fallback (`cold_start_causal`) sai nhiều hơn vì khác độ khó, không phải vì mô hình kém.
**Cần thêm bằng chứng:** tăng số lượt đọc trực tiếp (hiện 3/308) và mở rộng phiên sang nhiều
tuyến/giờ để giảm phụ thuộc ngoại suy.

---

## 8. Kiểm chứng bằng máy

- `build_claims.py --check`: đọc lại nguồn, băm sha256, sinh lại claims và so với `nhan-dinh.json`.
- `verify_report.py`: đối chiếu token số trong `04-bao-cao.md` với `nhan-dinh.json`; chỉ là kiểm tra
  **một phần** — một số có thể khớp CSV nhưng câu văn vẫn gán sai đối tượng, nên phải đọc cả câu.
- `render.py`: dựng hình từ CSV đã lưu, không gọi mạng, không suy luận.
- `pytest tests/eta/test_speed_view_acceptance.py`: kiểm thử request đầu (đã chạy 29/11).
- Đã sửa `collect_latency.py`: `by_route.calls` dùng `len(g)` thay `g.size`; tổng 96 lần, **24 lần
  mỗi tuyến**. Số latency không đổi vì chỉ tính lại từ CSV cũ.
- Đường dẫn: `so-lieu/nhan-dinh.json`, `so-lieu/LUAT-DOC.md`, `so-lieu/README.md`.

---

## 9. Chọn bằng chứng cho báo cáo chính

Nguyên tắc: **mỗi câu hỏi đánh giá có một bằng chứng chính**; chỉ thêm bằng chứng thứ hai khi nó
cung cấp thông tin khác (ví dụ: số tổng hợp + hình dạng phân bố). Bản chính ưu tiên hiểu hệ thống
và đánh giá thành quả; sổ tay nhận toàn bộ lát cắt chi tiết.

| Câu hỏi đánh giá | Bằng chứng chính (giữ) | Bằng chứng thứ hai (nếu khác thông tin) | Mất gì nếu bỏ bằng chứng chính | Chuyển sổ tay |
|---|---|---|---|---|
| Dữ liệu thô có dùng được? | Hồ sơ raw một ngày (chất lượng, trùng, trễ) | `raw-day.csv` cho độ phủ 40 ngày | Không thấy tỷ lệ stale/trùng/trễ — lý do phải làm sạch | Phân bố theo giờ, thiếu trường |
| Đã tổ chức lưu trữ thế nào? | **Bảng 1** quy mô Parquet theo tầng | Đo cắt phân vùng (vì sao Parquet) | Không thấy quy mô, small-files, chi phí | Phân bố kích thước đầy đủ |
| Batch có chạy thật trên cụm? | **Bảng 2** lần chạy HDFS/Spark | **Hình 5** stage local (chi phí ở `silver`) | Không có bằng chứng chạy phân tán thật | CSV stage, cấu hình chi tiết |
| Speed có duy trì lịch sử? | Sức khỏe worker + độ phủ (một đoạn) | — | Không chứng minh worker chạy nền | Chu kỳ, TimBus, histogram ping |
| Request đầu có dùng lịch sử? | Kiểm thử request đầu | Đo một chu kỳ thật (2,24 s / 0,02758 s) | Không chứng minh cơ chế phục hồi | Không |
| Phục vụ có nhanh? | Phân bố 96 lần gọi (P50/P95) | — | Không có số độ trễ | CSV từng lần gọi |
| Baseline/mô hình là gì? | Tổng hợp baseline + cấu hình mô hình | — | Không hiểu baseline là gì, mô hình hiệu chỉnh gì | Độ quan trọng feature |
| Offline tốt hơn baseline? | **Bảng 3** toàn mốc 1–66 | Câu **96/96** cặp (độ rộng) | Không có con số đầu bảng cho mọi mốc | **Bảng 4-hop cũ**, **Hình 8–12 cũ**, giờ/khoảng cách/bracket |
| Live thực tế thế nào? | Phễu + MAE/MAE cân bằng | **Hình 6** (phân bố, đuôi >600 s) | Không biết 117,25 s đại diện bao nhiêu dự báo | **Hình 14/15/17 cũ**, bảng theo tuyến/chiều/nguồn |
| Minh họa một trạm? | **Hình 7** (hội tụ) | — | Mất trực giác “ETA bám thời gian thực” | Các trạm khác |

**Xử lý trùng lặp cụ thể.**
- **Bảng 4-hop cũ và Bảng 3 toàn tập:** giữ **Bảng 3**; chuyển bảng 4-hop sang sổ tay. Bỏ bảng
  4-hop chỉ mất lát cắt bốn mốc gần với bias/WAPE riêng — Bảng 3 đã có nhóm 1 trạm và 2–5 trạm.
- **Hình 8–12 cũ:** **không giữ hình offline nào** trong bản chính; bảng toàn tập + câu 96/96 đã đủ.
  Các hình này vẫn nằm trong `so-lieu/hinh/` và được tham chiếu trong sổ tay.
- **Live:** giữ **Hình 6** (phân bố) và **Hình 7** (hội tụ); chuyển Hình 14/15/17 cũ sang sổ tay.
  Bỏ Hình 15 mất hình dung fallback, nhưng một câu với 82,75 s / 337,1 s và `cold_start_causal` đã đủ.

> Số hiệu Hình/Bảng theo bản chính sau rút gọn: **Hình 5** stage, **Hình 6** live errors, **Hình 7**
> hội tụ; **Bảng 1** quy mô, **Bảng 2** HDFS, **Bảng 3** toàn tập. Các hình raw cũ (5–6) và
> offline/live chi tiết (8–17) đã chuyển sổ tay nhưng vẫn nằm trong `so-lieu/hinh/`.

---

## 10. Chuẩn bị bảo vệ

**Q1. Vì sao chọn kiến trúc Lambda?**
**A.** Bài toán cần cả lịch sử dài (thời gian đoạn đường) lẫn trạng thái gần (vị trí, vận tốc). Batch
xử lý lịch sử, Speed giữ quan sát gần, Serving ghép hai nhánh khi có request.
**Bằng chứng:** Hình 1; `speed-health.json`; kiểm thử request đầu.
**Giới hạn:** hai nhánh có lịch độc lập; chưa đo đồng thời dưới tải.

**Q2. Vì sao HDFS, Parquet, Spark, SQLite?**
**A.** HDFS giữ lịch sử phân tán; Parquet đọc theo cột/phân vùng; Spark chia việc xử lý lịch sử;
SQLite đọc nhanh bảng đã chuẩn bị ở máy chạy ứng dụng (WAL cho worker ghi song song).
**Bằng chứng:** bảng quy mô Parquet; đo cắt phân vùng; lần chạy HDFS.
**Giới hạn:** byte là nén local, không phải HDFS nhân bản; đo cắt phân vùng không phải tốc độ Spark.

**Q3. Chia việc theo xe thế nào để không cắt hành trình?**
**A.** Khóa sắp xếp là `(route_id, vehicle_id, observed_ms, event_id)`; partitioner chỉ dùng
`route_id + vehicle_id`, nên mọi quan sát của một xe vào cùng phân vùng, rồi sắp theo thời gian.
**Bằng chứng:** `ordered_event` + `repartitionAndSortWithinPartitions`; 2.154 phiên trong lần chạy.
**Giới hạn:** mới kiểm chứng bằng code + một ngày; chưa có kiểm thử tách partition cố ý.

**Q4. Speed và Serving quan hệ thế nào?**
**A.** Speed sở hữu ghi/bảo trì speed view; Serving chỉ đọc, khôi phục lịch sử vào RAM, rồi vẫn tự
lấy GPS live cho tuyến đang xem. Worker chạy khi web đóng; web mở sau vẫn có lịch sử.
**Bằng chứng:** ba thời điểm (khởi động/đồng bộ/request); kiểm thử request đầu; `runtime-online`.
**Giới hạn:** kiểm thử có mẫu tiêm; phiên live đo đường tự truy vấn, không phải bootstrap.

**Q5. Các phép đánh giá nghĩa là gì?**
**A.** MAE là trung bình `|pred−actual|` trên **dòng dự báo**; MAE cân bằng theo lượt cho mỗi lượt
trọng số bằng nhau; bias cho biết sớm/muộn; WAPE là sai số tương đối; within60 là tỷ lệ sai ≤60 s.
**Bằng chứng:** công thức §7; bảng offline/live.
**Giới hạn:** offline là in-sample; live có nhãn ngoại suy.

**Q6. Vì sao 117,25 s và 88,30 s khác nhau?**
**A.** 117,25 s là MAE theo **dòng**; 88,30 s là MAE **cân bằng theo lượt** trên cùng tập ≥30 s. Số
dòng mỗi lượt không đều (trung vị 36, tối đa 186). Chênh lệch là **tác động của cách gán trọng số**;
chưa phân tích đóng góp sai số từng lượt nên không kết luận nguyên nhân.
**Bằng chứng:** `live-funnel.json` (307 lượt).
**Giới hạn:** cùng tập ≥30 s; dự báo trong một lượt tương quan.

**Q7. Vì sao vừa nói giảm 22,6 % vừa nói 96/96?**
**A.** 22,6 % là **độ lớn** trên toàn mốc; 96/96 là **độ rộng** trên bốn mốc gần. Hai câu khác nhau,
cùng chiều.
**Bằng chứng:** `test-full-cohort-summary.json`; `test-error-by-route.csv`.
**Giới hạn:** cả hai in-sample.

**Q8. Vì sao 2,24 s không phải thời gian Serving?**
**A.** 2,24 s là một **vòng poller** (gồm gọi mạng); Serving chỉ nạp lại 15 lô trong **0,02758 s**.
**Bằng chứng:** `runtime-online.json` (`cycle.duration_sec` vs `bootstrap_s`).
**Giới hạn:** một chu kỳ, một tuyến.

**Q9. Vì sao không so mô hình v1?**
**A.** v1 dùng cửa sổ fit và bộ đặc trưng/manifest khác; nhóm **chưa chấm lại** v1 trên cùng dòng,
nên không lấy số cũ của v1 để so. Đối chiếu công bố là v3 với baseline trên cùng dòng.
**Bằng chứng:** manifest/`model-profile.json`.
**Giới hạn:** không có kết luận v1 kém hơn v3.

**Q10. Nhãn “xe qua trạm” đáng tin đến đâu?**
**A.** Chỉ **3/308** lượt đọc trực tiếp khoảng cách về 0; **305** lượt ngoại suy từ xu hướng giảm
khoảng cách; **152** lượt mức `extrapolated`. Vì vậy gọi là “thời gian còn lại ước tính từ GPS”.
**Bằng chứng:** `live-eval-crosstabs.json`.
**Giới hạn:** sai số nhãn chưa được định lượng.

---

## 11. Điểm dữ liệu chưa đủ để kết luận

- **Không có** chuỗi vận tốc 180/300 s theo thời gian cho một xe; chỉ có phân bố theo tuyến.
- **Không có** mẫu số đội xe đang hoạt động để tính tỷ lệ bao phủ thật.
- **Live**: nhãn qua trạm chủ yếu ngoại suy; ~71 % lượt bị loại; dự báo cùng xe/trạm tương quan.
- **Latency**: đã sửa `by_route.calls` = 24; vẫn chỉ bấm giờ toàn hàm, chưa tách cache/model/SQLite.
- **Mô hình v1** không được so với v3 trên cùng dòng.
- **Chưa có** ảnh giao diện ứng dụng trong báo cáo (đề cương ghi “có thể”).
- **HDFS**: mới một ngày mẫu; cấu hình executor của lần dựng snapshot không được lưu, chỉ có cấu
  hình yêu cầu của lần submit.
- **Chưa có** phép đo tách nguyên nhân đuôi trễ thu; chỉ biết phân bố, không kết luận cơ chế.
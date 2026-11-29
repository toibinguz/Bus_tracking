# Sổ số liệu báo cáo — nguồn, cách đọc và danh mục có thể lấy

Tài liệu này mô tả mọi số liệu đã lấy và mọi số liệu còn có thể lấy cho báo cáo, cách tái lập, và đánh giá độ tin cậy. Mọi hình và bảng trong báo cáo phải trích về đây.

## 1. Nguồn và phạm vi

- **Ngày lấy bộ hiện tại:** 2026-11-29, múi giờ Hà Nội (UTC+7).
- **Mã nguồn:** cây làm việc tại rev `71360b58`; mọi phép đo dùng trong báo cáo đều được chạy/đọc lại ngày 29/11.
- **Ba loại nguồn, ghi rõ ở từng hình:**
  1. *Dữ liệu dự án đã lưu* — `data/` (raw, lakehouse, các SQLite, model).
  2. *Cấu hình mô hình đã huấn luyện* — `data/models/causal_eta_v3/model.json` + manifest (mô tả phương pháp; không phải kết quả đo).
  3. *Kết quả đo trong ngày* — mọi artifact `fresh` trong `so-lieu/`, do các script `thu-thap/` sinh/đọc ngày 29/11, kể cả lần chạy Silver trên cụm Docker HDFS+Spark.
- **Quy ước:** sai số tính bằng giây; sai số phần trăm chỉ tính trên mẫu có ETA thực `>= 30s`; giữ số gốc trước khi làm tròn khi lưu CSV.
- **Quy tắc ngày (quan trọng):** `data/raw/` (đến 19/11/2026), bảng `serving_bus_system.db` (dựng 27/11) và mô hình đã huấn luyện là **đầu vào hợp lệ**. Mọi **số liệu** dùng trong báo cáo phải do chương trình **chạy/đọc/truy vấn ngày 29/11/2026** sinh ra — kể cả các bảng baseline (truy vấn SQLite ngày 29/11). Không đọc lại manifest cũ, vẽ lại hình cũ hay xuất lại nhật ký cũ để lấy số hiện hành. Cấu hình mô hình (`model-profile.json`) là **mô tả phương pháp**, không phải kết quả đo; mọi phép đo sinh trước 29/11 **không** được dùng, kể cả để đối chiếu xu hướng.

## 2. Đánh giá số liệu thu thập hiện tại

| Artifact | Là gì | Nguồn | Hạn chế cần nêu khi trích |
|---|---|---|---|
| `raw-day.csv` | Số tệp, byte, dòng vật lý theo ngày và loại (bus / incidents), 40 ngày | `data/raw/` | Đếm **dòng vật lý** JSONL, không phải bản tin đã khử trùng |
| `raw-profile-summary.json`, `raw-field-missing.csv`, `raw-hour-profile.csv` | Hồ sơ một ngày raw (2026-11-19): bản ghi, biển/tuyến/xe duy nhất, tỷ lệ thiếu trường, trễ thiết bị→crawler, trùng `(biển, thời điểm)`, số bản ghi theo giờ | `data/raw/2026-11-19/` | **Một ngày** mẫu; trùng lặp là theo `(biển, device_update_time)`, không phải khử trùng đầy đủ |
| `parquet-products.csv`, `parquet-files.csv` | Sản phẩm Parquet theo tầng: số tệp, byte, dòng, row group, codec | `data/lakehouse/` | Byte là dung lượng nén trên đĩa local, không phải HDFS nhân bản |
| `parquet-size-dist.csv`, `parquet-partition-timing.csv`, `parquet-stats-summary.json` | Phân bố kích thước tệp (p50/p95, tệp nhỏ <1 MiB, tỷ số nén) và thời gian lọc theo phân vùng tuyến/ngày | `parquet-files.csv` + dataset silver | Thời gian đo **cùng máy, cache nóng**; `speedup` là lợi ích cắt phân vùng, không phải tốc độ Spark |
| `data-tree.txt` | Cây thư mục `data/` | — | Chỉ 1 cấp, cắt bớt khi nhiều mục |
| `baseline-route-tier.csv` | Ô baseline theo tuyến/chiều/quality tier và số mẫu | `serving_bus_system.db` | `cells` là số ô, không phải số lượt xe; DB dựng 27/11 nhưng số là kết quả truy vấn 29/11 |
| `runtime-local.json` | Thời gian chạy pipeline local, 2 mức worker (1 và 2) | fixture parity 2 tuyến/2 ngày | **Quá nhỏ** (252 features, 6.987 baseline); chỉ minh họa, không đại diện |
| `runtime-online.json` | 1 chu kỳ poller thật tuyến 02 + 3 lần gọi ETA (~0,15s/call) | `serving_service` | Chỉ **1 chu kỳ** và **3 lần gọi**; chưa phải phân bố p50/p95 |
| `batch-stage-timing.json`, `batch-stage-timing.csv` | Wall-time **từng stage** pipeline lịch sử (silver/baseline/features/serving), tổng và phần setup | Gọi nguyên `run_local_batch_pipeline`, bấm giờ hàm stage (không sửa source) | **Subset có kiểm soát** 2 ngày thật / 2 tuyến, `workers=2`; `baseline` **mỏng** vì chỉ 1 ngày fit; thời gian phụ thuộc máy |
| `hdfs-run-20261129.json` | Lần chạy Silver **toàn cụm HDFS (Docker)** cho ngày 2026-11-19, snapshot dựng **17:12:55 29/11 (VN)**; 197 lô bus+sự cố (267.653.040 byte) → 391.088 dòng Silver / 49 tuyến, 2.154 phiên xe; 2 executor host, 8 phân vùng, 164,023 s | `collect_hdfs_run.py` (Spark trên Docker HDFS+Spark) | **Một ngày mẫu** (2026-11-19); số dòng là của ngày đó, không phải toàn kho; 2 core/512 MiB là **cấu hình yêu cầu** của lần submit; lần đọc lại chỉ xác minh Parquet (`reused_publication`) |
| `online-latency.csv`, `online-latency-summary.json` | Phân bố độ trễ 96 lần gọi `get_station_eta` (4 tuyến × 2 chiều × 4 trạm × 3 vòng) | `serving_service` | Một khoảng thời gian ngắn; p99 có gai do làm mới cache upstream |
| `speed-*.csv`, `speed-health.json`, `speed-coverage-summary.json` | Chu kỳ Speed Layer, độ phủ theo tuyến, tuổi ping, TimBus gap-fill; tổng hợp khoảng/quartile tuổi tin và vận tốc | `data/speed_view.db` (phiên warm 2026-11-29) | Chỉ **~1 giờ warm**; là chu kỳ nền, không phải ETA trả người dùng; `vehicles_observed` không phải mẫu số đội xe |
| `test-exact-hops.csv`, `test-error-histogram.csv` | Sai số test theo mốc 1/2/5/10 trạm, theo giây và theo % | Parquet test hiện có | Là **tập test** (in-sample theo lựa chọn vòng huấn luyện), không phải dữ liệu tương lai |
| `test-full-cohort-summary.json` | Sai số test **toàn bộ mốc trạm 1–66**, tái đo 29/11 (n = 8.380.786 mẫu / 48 tuyến) | Chấm lại toàn bộ Parquet test | Cùng **tập test in-sample**; chỉ lưu tổng hợp, không lưu chi tiết từng dòng |
| `test-distance-curves.csv` | Đường cong khoảng cách–thời gian khi xe tiến tới trạm | replay tuyến 02 | Chỉ **3 lượt**, chỉ tuyến 02 |
| `test-error-by-route.csv`, `test-error-by-hop.csv`, `test-error-by-hour.csv`, `test-error-by-distance.csv`, `test-error-by-bracket.csv`, `test-error-slices-summary.json` | Sai số model/baseline cắt theo tuyến×chiều, mốc trạm, giờ, khoảng cách còn lại, độ rộng bracket | Parquet chi tiết `report_v3_exact_hops` | Cùng **tập test in-sample**; CHỈ gồm bốn mốc trạm 1/2/5/10 nên **không** phải MAE toàn tập — dùng `test-full-cohort-summary.json` khi cần phạm vi mọi mốc |
| `model-importance.csv`, `model-profile.json` | Cấu hình/phương pháp mô hình: cây, độ sâu, số lá, feature, gain/weight | `causal_eta_v3/model.json` | **Mô tả phương pháp**, không phải kết quả đo; gain là thống kê huấn luyện, không phải nhân quả |
| `baseline-profile.csv`, `baseline-route-stats.csv`, `baseline-quality.csv`, `baseline-slowest.csv`, `baseline-summary.json` | Hồ sơ baseline theo giờ/ngày/tuyến, census quality tier, ô chậm nhất, tổng hợp (**169.830 ô · 48 tuyến**; vận tốc ô: trung vị 21,91 / TB 23,01 km/h; P50 thời gian ô: TB 119,84 / trung vị 97,04 s) | `serving_bus_system.db` | Số là **truy vấn 29/11** (DB dựng 27/11, `queried_at` trong summary); vận tốc là **suy luận** (`length*3.6/tt_p50`), không phải GPS |
| `timbus-anchors.csv`, `timbus-anchors-summary.csv`, `timbus-routes.csv` | Neo TimBus theo tuyến/chiều (bật/tắt, trạng thái kiểm toán) + đội xe theo tuyến | `timbus_hanoi.sqlite` | Ảnh chụp cấu hình, không phải lưu lượng quét live |
| `catalog-health.csv`, `cluster-summary.json`, `tomtom-quota.csv` | Sức khỏe danh mục, cấu hình cụm, hạn ngạch TomTom | `data/metadata/` | **Một ảnh chụp** mỗi loại, không phải chuỗi thời gian |
| `live/session_20261129/live-eval.csv`, `live-arrivals.csv`, `live-summary.json` | Phiên live 29/11 (~95 phút, 40 mục tiêu): **308 lượt qua trạm / 75 xe / 15.450 dòng dự báo / 226 chu kỳ**; mỗi dự báo ghép nhãn thời điểm qua trạm suy từ GPS | `collect_live_session.py` | Thời điểm qua trạm **nội suy từ GPS** (không phải dừng đỗ); dự báo trên cùng xe/trạm **tương quan**; **~71% lượt tiếp cận bị loại** (308/1.055 — không nội suy được điểm qua trạm trong ~1,5 khoảng quan sát); `mean_signed_pct` toàn cục bị lệch bởi vài dòng `actual` rất nhỏ → khi trích dùng **tập `actual>=30s`** |
| `live-funnel.json` | Phễu mẫu số phiên live (9.040 phản hồi → 36.563 dự báo xe → 15.450 ghép được nhãn → 15.113 ≥ 30 s) và **MAE cân bằng theo lượt** (88,30 s / 307 lượt, cùng tập ≥ 30 s) | `collect_live_funnel.py` (từ `progress.json` + `live-eval.csv`) | Cùng tập `actual≥30s`; MAE theo dự báo ≠ MAE cân bằng theo lượt; 406 dự báo |sai số|>600 s bị gộp ở biên Hình 13 |
| `live/session_20261129/live-summary.json` → `by_prediction_source`, `by_confidence`, `by_route`, `by_direction`, `by_telemetry_source` | Phân rã chất lượng ETA theo **nguồn dự báo**, **mức tin cậy lúc qua trạm**, tuyến, chiều, nguồn telemetry | `collect_live_session.py reconcile` (tập `actual>=30s`) | `ml_calibrated` **MAE 82,75s** (86,4% dự báo) tốt hơn nhiều so `baseline_fallback` **337,1s** (13,6%); fallback **đều do `cold_start_causal`** (xe vừa xuất hiện, chưa đủ cửa sổ 180/300s). Đây là sai số *có điều kiện*, không phải trung bình toàn phiên |

**Kết luận đánh giá — điểm yếu chính:** phần **realtime/live** là phần mỏng nhất và cũng khó đo nhất. Lần thu này bổ sung: Speed Layer (cửa sổ warm 29/11 11:51–12:52, **47 tuyến** → `speed-*.csv`), hồ sơ baseline (**169.830 ô / 48 tuyến** → `baseline-*.csv`), hạ tầng (hạn ngạch/TimBus/cụm), **lần chạy Silver toàn cụm HDFS** trên ngày mẫu 2026-11-19 (`hdfs-run-20261129.json`), **tách wall-time từng stage batch** (subset 2 ngày/2 tuyến → `batch-stage-timing.json`), và **một phiên live mới 29/11 ~95 phút**: **308 lượt qua trạm trên 75 xe, 15.450 dòng dự báo** (`live/session_20261129/`). Trên tập `actual>=30s`: MAE **117,25s**, MdAE 68,81s, P90 229,03s, bias −90,03s (ETA **hơi sớm**, thiên lệch dưới), WAPE **10,87%**, trong-60s 45,0%. Theo tuyến MAE từ **86,5s** (tuyến 32) tới **165,8s** (tuyến 17); chiều 1 tốt hơn chiều 0 (**96,5s** so 136,6s). Phần còn yếu: phép đo stage là **subset** (baseline mỏng, 1 ngày fit), chưa phải toàn cỗ.

## 3. Danh mục số liệu có thể lấy

Trạng thái: **Đã có** (file trong `so-lieu/`), **Một phần** (có nhưng phạm vi hẹp), **Chưa** (có thể sinh thêm).

### 3.1. Lưu trữ

| Số liệu | Nguồn / cách lấy | Artifact | Trạng thái |
|---|---|---|---|
| Cây thư mục dữ liệu | Duyệt `data/` (1 cấp) | `data-tree.txt` | Đã có |
| Quy mô theo sản phẩm (tệp, byte, dòng, row group, codec) | Metadata Parquet | `parquet-products.csv`, `parquet-files.csv` | Đã có |
| Phân bố kích thước tệp, tệp nhỏ (<1 MiB), tỷ số nén | Từ `parquet-files.csv` | `parquet-size-dist.csv` | **Đã có (mới)** |
| Thời gian lọc toàn kỳ vs một tuyến vs một tuyến×ngày (cắt phân vùng) | Quét dataset silver | `parquet-partition-timing.csv` | **Đã có (mới)** |
| Độ phủ raw theo ngày × loại | Đếm tệp/byte/dòng `data/raw/` | `raw-day.csv` (+ `hinh/raw-volume.png`) | Đã có |
| Hồ sơ bản tin raw (bản ghi, biển/tuyến/xe duy nhất, thiếu trường, trễ thiết bị→crawler, trùng lặp, theo giờ) | Đọc JSONL một ngày | `raw-profile-summary.json`, `raw-field-missing.csv`, `raw-hour-profile.csv` (+ `hinh/raw-hours.png`) | **Đã có (mới)** |
| Danh mục tuyến/trạm/hình tuyến + ô baseline theo tier | SQLite `serving_bus_system.db` | `baseline-route-tier.csv` | Đã có |
| Tham số chạy local vs Docker/HDFS (số executor, RAM, số phân vùng) | `docker-compose.hdfs.yml`, `hdfs-run-20261129.json` | `hdfs-run-20261129.json` | **Đã có (mới)** |
| Cấu hình cụm (số tuyến, số xe, giờ hoạt động) | `data/metadata/hust_cluster_config.json` | `cluster-summary.json` | Đã có |

### 3.2. Xử lý — batch / speed / serving

| Số liệu | Nguồn / cách lấy | Artifact | Trạng thái |
|---|---|---|---|
| Số dòng vào → trùng → nhận → Silver → baseline → features | `run_local_batch_pipeline` trả về | trong `runtime-local.json` | Một phần (fixture nhỏ) |
| Thời gian chạy local theo số worker | Đo wall-time pipeline | `runtime-local.json` | Một phần |
| Số dòng vào→trùng→nhận trên HDFS, số executor host, số phân vùng, thời gian | Spark trên cụm Docker HDFS | `hdfs-run-20261129.json` | **Đã có (mới)** |
| Chu kỳ Speed Layer (số tuyến, số xe, xe TimBus trám, khoảng cách chu kỳ) | Suy từ `speed_batches` theo `observed_epoch` | `speed-cycles.csv` | **Đã có (mới)** |
| Độ phủ nền theo tuyến (batch, xe, biển, tuổi ping p50/p90, vận tốc) | Bung `payload_json` | `speed-coverage.csv` | **Đã có (mới)** |
| Phân bố tuổi tin GPS (mới → cũ) | `updated_at` so `observed_epoch` | `speed-ping-age-histogram.csv` | **Đã có (mới)** |
| TimBus gap-fill: chênh vận tốc BusMap↔TimBus, tỷ lệ xe "đứng" | Cặp `bm_v`/`tb_rec` | `speed-timbus.csv` | **Đã có (mới)** |
| Sức khỏe poller (cycle_count, counts, circuit, incidents) | `poller_health` | `speed-health.json` | **Đã có (mới)** |
| Độ trễ gọi ETA (phân bố p50/p90/p95/p99) | Bọc `get_station_eta` | `online-latency.csv`, `online-latency-summary.json` | **Đã có (mới)** |
| Bóc tách wall-time từng stage (silver/baseline/features/serving) | Bấm giờ hàm stage của adapter (không sửa source) | `batch-stage-timing.json`, `batch-stage-timing.csv` (+ `hinh/batch-stages.png`) | **Đã có (mới)** |
| Hồ sơ baseline theo giờ/ngày (ô, p50 giây, vận tốc suy luận) | `agg_segment_travel_times` | `baseline-profile.csv` | **Đã có (mới)** |
| Census chất lượng baseline theo tier | `agg_segment_travel_times` | `baseline-quality.csv`, `baseline-route-stats.csv` | **Đã có (mới)** |
| Ô baseline chậm nhất (top 30) | `agg_segment_travel_times` | `baseline-slowest.csv` | **Đã có (mới)** |
| Độ phủ neo TimBus 5s theo tuyến/chiều | `timbus_hanoi.sqlite` | `timbus-anchors.csv`, `timbus-anchors-summary.csv` | **Đã có (mới)** |

### 3.3. Giải quyết bài toán — mô hình và sai số

| Số liệu | Nguồn / cách lấy | Artifact | Trạng thái |
|---|---|---|---|
| Hồ sơ mô hình (loại cây, độ sâu, số lá, feature, best_iteration, objective) | `model.json` | `model-profile.json` | Đã có |
| Mức quan trọng feature (weight, gain) | booster | `model-importance.csv` | Đã có |
| Sai số test theo mốc 1/2/5/10 trạm (MAE, MdAE, P90, bias, WAPE, MAPE≥30, within60) | Chấm lại Parquet test | `test-exact-hops.csv` | Đã có |
| Sai số test **toàn bộ mốc trạm 1–66** (tổng hợp) | Chấm lại toàn bộ Parquet test | `test-full-cohort-summary.json` | **Đã có (mới)** |
| Biểu đồ sai số **theo giây** và **theo %** cho từng mốc trạm | Histogram | `test-error-histogram.csv`, `hinh/test-seconds.png`, `hinh/test-pct_ge30.png` | Đã có |
| Đường cong hội tụ (khoảng cách còn lại → thời gian) tới trạm | Replay parquet tuyến 02 | `test-distance-curves.csv`, `hinh/test-distance.png` | Một phần (3 lượt, 1 tuyến) |
| Sai số live **phiên mới** theo mốc trạm (MAE/MdAE/P90/bias/WAPE/within60) | Phiên live 29/11 (**308 lượt / 75 xe / 15.450 dòng**) | `live/session_20261129/live-summary.json`, `hinh/live-session-errors.png`, `hinh/live-session-by-hop.png`, `hinh/live-session-arrivals.png` | **Đã có (mới)** |
| Chất lượng ETA phân rã theo **nguồn dự báo** (ML vs fallback) và **mức tin cậy lúc qua trạm** | Phiên live 29/11 | `live-summary.json` (`by_prediction_source`, `by_confidence`), `hinh/live-session-by-source.png` | **Đã có (mới)** — cùng tập `actual≥30s`; fallback chỉ 13,6% dự báo nhưng MAE gấp ~4× |
| Phễu mẫu số + MAE cân bằng theo lượt qua trạm (live) | Phiên live 29/11, tập `actual≥30s` | `live-funnel.json` | **Đã có (mới)** — 88,30 s / 307 lượt, so với 117,25 s theo dự báo |
| Vân tay đầu vào test (sha256, khớp lúc huấn luyện) | So hash | `test-input-hashes.csv` | Đã có |
| Sai số tách theo tuyến×chiều, giờ, khoảng cách còn lại, độ rộng bracket | Từ Parquet chi tiết | `test-error-by-*.csv`, `test-error-slices-summary.json` (+ `hinh/test-error-by-hop.png`, `hinh/test-error-by-distance.png`, `hinh/test-error-by-route.png`) | **Đã có (mới)** |
| Đường cong hội tụ nhiều tuyến/nhiều trạm bất kì | Phiên live mới | `hinh/live-session-convergence.png` + `live-eval.csv` | Đã có (một số lượt) |

### 3.4. Khác hữu ích cho hội đồng

| Số liệu | Nguồn | Artifact | Trạng thái |
|---|---|---|---|
| Sức khỏe danh mục | `data/metadata/daily_catalog_health.json` | `catalog-health.csv` | Đã có |
| Hạn ngạch TomTom đã dùng | `data/metadata/tomtom_quota_tracker.json` | `tomtom-quota.csv` | Đã có |
| Danh mục TimBus (đội xe, tần suất, giá) | `timbus_hanoi.sqlite` | `timbus-routes.csv` | Đã có |

## 4. Tái lập

Chạy từ thư mục gốc dự án, dùng `.venv`.

```powershell
# 1. Kiểm kê lưu trữ (đếm data/raw/, metadata Parquet)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_inventory.py

# 2. Sai số test theo mốc trạm (đọc Parquet test hiện có, ghi data/evaluation/report_v3_exact_hops/)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_test.py

# 3. Hồ sơ mô hình
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_model_profile.py

# 4. Đo runtime (local fixture / online 1 chu kỳ)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_runtime.py local
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_runtime.py online

# 5. Trích Speed Layer từ speed_view.db (đọc-only) rồi tổng hợp độ phủ theo tuyến
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_realtime.py
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_speed_summary.py

# 6. Hạ tầng: hạn ngạch, TimBus, cụm (đọc-only)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_infra.py

# 7. Hồ sơ baseline từ serving_bus_system.db (đọc-only)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_baseline.py

# 7b. Phân bố độ trễ gọi ETA (96 lần gọi thật)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_latency.py

# 7c. Cắt sai số test theo tuyến/chiều/giờ/khoảng cách/bracket (đọc Parquet chi tiết)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_error_slices.py

# 7d. Hồ sơ bản tin raw một ngày (đọc JSONL, không gọi mạng)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_raw_profile.py --day 2026-11-19

# 7e. Phân bố kích thước Parquet + đo cắt phân vùng (cần parquet-files.csv từ bước 1)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_parquet_stats.py

# 7f. Tách wall-time từng stage pipeline lịch sử (subset 2 ngày/2 tuyến, không sửa source)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_batch_stages.py

# 7g. Lần chạy Silver toàn cụm trên HDFS (cần cụm Docker HDFS+Spark đang chạy và các lô đã nạp vào
#     Bronze; đọc danh sách data/staging/hf_full_history/batch_ids_20261119.json = mọi lô bus+sự cố
#     ngày 2026-11-19 tại revision 9f6e4d52; xuất tham chiếu rồi submit Spark)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_hdfs_run.py

# 8. Ghi phiên live ETA (~95 phút) rồi đối chiếu khi xe qua trạm
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_live_session.py run --routes 32,17,27,19 --minutes 95 --interval 25
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_live_session.py reconcile --session docs\bao-cao\so-lieu\live\<session>

# 8b. Phễu mẫu số + MAE cân bằng theo lượt qua trạm của phiên live (đọc-only, không gọi mạng)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\collect_live_funnel.py

# 9. Vẽ hình từ CSV đã lưu (không gọi mạng, không suy luận)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\render.py

# 10. Sinh sổ nhận định chống ảo giác từ MỌI artifact ở trên (đọc-only)
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\build_claims.py
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\build_claims.py --check
```

Bảng SQLite tái lập bằng chế độ chỉ đọc — xem `data/serving_bus_system.db`:

```sql
SELECT COUNT(*), COUNT(DISTINCT route_code) FROM canonical_route_master;  -- 176 / 176
SELECT COUNT(*), COUNT(DISTINCT route_code) FROM agg_segment_travel_times; -- 169830 / 48
```

Nhật ký mỗi lần chạy nằm cạnh kết quả dưới dạng `*.log` (ví dụ `batch-stage-timing.log`, `hdfs-run-20261129.log`, `render.log`) — chỉ để soi quá trình, không phải số liệu để trích.

## 5. Sổ nhận định chống ảo giác (claims)

Mọi con số trong `so-lieu/` được đăng ký thành một *claim* mang sẵn ngữ cảnh: đơn vị, cỡ mẫu `n`, phạm vi, ngày đo, độ tươi, nhóm so sánh được, nguồn và hạn chế. Người (hoặc AI) viết báo cáo **chỉ đọc sổ này** thay vì mở từng artifact. Sinh tự động bởi `docs/bao-cao/thu-thap/build_claims.py`.

| Tệp | Vai trò |
|---|---|
| `nhan-dinh.json` | Toàn bộ claim + meta + sha256 từng nguồn (máy đọc). |
| `nhan-dinh-citable.json` | Chỉ claim trích được (`fresh` + `reference`). |
| `nhan-dinh.md` | Mặt đọc người, nhóm theo artifact. |
| `LUAT-DOC.md` | Luật đọc bắt buộc cho AI tổng hợp. |
| `claim_context.json` | Ngữ cảnh từng artifact (nguồn, hạn chế, số claim). |

Hai mức độ tươi: **fresh** (đo/đọc/truy vấn 29/11/2026 — số hiện hành) và **reference** (cấu hình mô hình/phương pháp, đọc từ `model.json`; **không** phải kết quả đo). Bảng thô đã có bản tóm tắt (`parquet-files.csv`, `live-eval.csv`, `live-arrivals.csv`, `timbus-anchors.csv`, `test-error-histogram.csv`, `test-input-hashes.csv`, `data-tree.txt`, `raw.jsonl`) **không** đăng ký từng dòng.

Kiểm tra khớp nguồn (chống ảo giác bằng máy):

```powershell
.\.venv\Scripts\python.exe docs\bao-cao\thu-thap\build_claims.py --check
```

Lệnh này đọc lại nguồn, băm lại sha256 và sinh lại claims rồi so với `nhan-dinh.json`; lệch thì thoát khác 0 để buộc sinh lại.

## 6. Việc nên bổ sung và hạn chế cần nêu

**Hạn chế của phép đo hiện tại** (điều kiện đọc từng số nằm cạnh bảng/hình ở báo cáo chính):

- **Offline là in-sample:** phần chấm ETA dùng `split = test` nhưng vòng dừng sớm được chọn trên chính tập test (`no_valid = true`, `early_stopped_on_test = true`), nên không phải ước lượng trên dữ liệu hoàn toàn mới.
- **Nhãn live phần lớn là ngoại suy:** chỉ **3/308** lượt qua trạm đọc trực tiếp khoảng cách về 0; **305** lượt còn lại suy từ xu hướng giảm khoảng cách; **152** lượt xếp mức `extrapolated`.
- **Live loại nhiều lượt:** **747/1.055** lượt tiếp cận (~**70,8 %**) bị loại vì chưa đủ tin cậy, nên tập live chỉ phản ánh thiểu số lượt sạch.
- **Hai đường Serving khác nhau:** phiên live khởi tạo Serving trực tiếp (tự truy vấn), không đi qua đường bootstrap từ speed view mà web thật dùng; đường bootstrap đo riêng bằng phép đo chu kỳ.
- **Stage timing chỉ subset:** wall-time từng stage chạy trên subset 2 ngày/2 tuyến, đủ thấy `silver` chiếm **92,46 %** nhưng chưa đủ kết luận toàn cỗ.
- **Không so v1 ↔ v3:** v1 huấn luyện trên cửa sổ fit khác nên không chấm được trên cùng dòng với v3; đối chiếu công bố là v3 với baseline trên cùng dòng.
- **Không có chuỗi vận tốc 180/300 s theo thời gian cho một xe:** phiên warm chỉ lưu phân bố tuổi tin và vận tốc theo tuyến; báo cáo trình bày phân bố đã đo, không nội suy.

**Việc nên bổ sung (chưa làm):**

1. **Mở rộng phép đo stage:** hiện là subset 2 ngày/2 tuyến (baseline rất mỏng); nên chạy nhiều ngày/tuyến hơn để tách thời gian baseline/features đáng tin hơn.
2. **Mở rộng lần chạy HDFS:** hiện chỉ một ngày mẫu (2026-11-19); nên chạy nhiều ngày hơn để thấy quy mô toàn kho.
3. **Mở rộng phiên live** sang nhiều tuyến/giờ hơn nếu cần thêm lượt qua trạm.
4. **Hồ sơ nhiều ngày** cho `raw-profile` (hiện chỉ một ngày 2026-11-19).

*Danh mục này cố ý rộng: thu trước, chọn sau, tránh phải chạy lại pha số liệu.*

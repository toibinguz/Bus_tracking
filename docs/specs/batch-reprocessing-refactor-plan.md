# Batch Reprocessing Refactor — Phân rã công việc, AC & DoD (Bản chốt đã kiểm định)

Ngày cập nhật: 2026-12-18, Asia/Ho_Chi_Minh.
Branch làm việc: `refactor/batch-reprocessing-loop` (tách từ `main` tại `334cadfc`).

Mục tiêu cốt lõi của đợt refactor là chuẩn hóa **một pipeline dữ liệu liên tục, sạch, gọn, không hardcode đường dẫn hay mốc ngày**: toàn bộ chuỗi `raw → silver → baseline → features → train → release → serving` tự suy và tự thích ứng đầu vào–đầu ra qua `DataLayout(data_root)` + `WindowPolicy` + relative manifests, hỗ trợ hai chế độ chạy `baseline_only` (`raw → silver → baseline → release`) và `full_ml` (`raw → silver → baseline → features → train → release`), kèm cơ chế kiểm định và dọn dẹp sạch thư mục phụ/tạm thời.

---

## 1. Kiến trúc hợp đồng chuẩn hóa (`DataLayout` + `WindowPolicy` + Cleanup)

### 1.1. `DataLayout(data_root)` — Loại bỏ hardcode đường dẫn & bảo toàn caller cũ
Toàn bộ đường dẫn đọc/ghi của Batch và Serving được dẫn xuất duy nhất từ `data_root` (mặc định `<repo>/data`, có thể override qua tham số hoặc biến môi trường `BUS_DATA_ROOT`):

```text
<data_root>/
├── raw/<YYYY-MM-DD>/{bus,incidents}/*.jsonl   # Đầu vào thô bất biến
├── metadata/                                  # Catalog & timbus anchors tĩnh
├── lakehouse/
│   ├── silver/builds/<build_id>/...           # Trên đĩa lưu *_relpath; RAM auto-resolve
│   ├── gold/agg_segment_travel_times/builds/<build_id>/...
│   ├── gold/causal_features/builds/<build_id>/...
│   └── models/builds/<build_id>/...           # Bundle model + provenance bất biến
├── releases/<release_id>/                     # Gói phát hành tự chứa cho Serving
│   ├── serving_bus_system.db
│   ├── model/                                 # Khi mode == "full_ml"
│   └── release_manifest.json
├── serving_current.json                       # Con trỏ nguyên tử trỏ tới <release_id>
└── (legacy fallback: serving_bus_system.db + models/causal_eta_v3/)
```

- **Quy tắc relative manifest + auto-resolve:**
  - Trên đĩa (`manifest.json` sinh mới ở `silver`, `baseline`, `features`, `model`, `release_manifest.json`, `serving_current.json`), mọi đường dẫn nội bộ **chỉ được lưu dạng POSIX tương đối** (`*_relpath`, tính từ `lakehouse_root` hoặc `data_root`), tuyệt đối không chứa prefix máy chạy (HDFS vẫn giữ đường dẫn `/bus-eta/v1/...` độc lập máy).
  - Khi adapter trả kết quả trong RAM hoặc `pin()` đọc lại manifest từ đĩa, hàm resolve tự động chuyển `*_relpath` thành đường dẫn thực tương ứng với `lakehouse_root` hiện hành, bảo đảm các caller/test hiện tại (như `test_pipeline_cli_parity.py`) đọc trực tiếp `silver_path` / `gold_data_path` / `data_path` không bị vỡ.

### 1.2. `WindowPolicy` — Tự thích ứng cửa sổ ngày (có kiểm soát)
Thay vì chặn cứng bằng `BASELINE_FIT_END_DATE`, `TRAIN_SPLIT_END_DATE`, `TEST_SPLIT_START_DATE`, `TEST_SPLIT_END_DATE`:
- Hỗ trợ song song hai cách xác định cửa sổ `(silver_start, fit_end_date, from_day, validation_start, test_start, to_day)`:
  1. **Tự thích ứng từ dữ liệu thực tế (`WindowPolicy.resolve`):** quét các ngày có dữ liệu hợp lệ trong `raw` (hoặc `silver`) và phân bổ cửa sổ theo số ngày/tỷ lệ cấu hình; nếu thiếu ngày tối thiểu để tạo đủ phân đoạn yêu cầu thì fail-fast ngay.
  2. **Tường minh cho tái lập/kiểm chứng:** caller truyền trực tiếp các mốc ngày.
- `config/system_config.py` chỉ giữ hằng số vật lý/ngưỡng thuật toán và mặc định cho bản legacy; mọi kiểm tra hợp lệ trong `PipelineSpec` đối chiếu nội bộ giữa các mốc của chính lần chạy đó, đồng thời truyền `train_end_date` động xuống `baseline.py` → `core_cpp/native_bridge.py`.

### 1.3. Vòng đời thư mục phụ, thư mục tạm & Chính sách dọn dẹp (Cleanup & Retention)
Mọi thư mục phụ/tạm thời phát sinh trong quá trình chạy được phân thành 3 nhóm có vòng đời rõ ràng:

1. **Nhóm A — Thư mục/tệp tạm trong khi thực thi** (`*.tmp`, `.staging-<uuid>`, `catalog.sqlite` tạm, `events.db` external sort, `tmp*`):
   - Phải nằm trong context manager hoặc khối `try ... finally`; **xóa sạch ngay khi kết thúc stage hoặc khi có lỗi**, không để sót bất kỳ tệp tạm nào dù pipeline fail giữa chừng.
2. **Nhóm B — Build dở dang (Incomplete/Orphaned builds)** (thư mục trong `lakehouse/*/builds/<id>/` hoặc `releases/` không có `manifest.json`/`release_manifest.json` hoàn chỉnh):
   - Được nhận diện là build lỗi/bị ngắt và tự động dọn sạch trong bước `cleanup_workspace()`.
3. **Nhóm C — Build & Release cũ vượt ngưỡng giữ lại (Retention GC):**
   - `releases/`: mặc định giữ `keep_releases = 2` (bắt buộc giữ `active_release_id` và `previous_release_id` đang ghi trong `serving_current.json` để rollback); các release cũ hơn bị xóa.
   - `lakehouse/*/builds/`: mặc định giữ `keep_builds = 1` (bắt buộc giữ các build đang được `manifest.json` hiện hành hoặc `active`/`previous` release trỏ tới).
- **Bất biến an toàn khi dọn dẹp:** Hàm dọn dẹp **tuyệt đối không bao giờ xóa** `raw/`, `metadata/`, cặp legacy `serving_bus_system.db` + `models/causal_eta_v3/`, `active_release_id`, `previous_release_id`, hoặc build đang được manifest mới nhất trỏ tới.

---

## 2. Bất biến cứng (Hard Invariants)

1. **`logic_version()` bất biến theo `data_root` và cửa sổ ngày:** Do `logic_version()` băm `modules/lakehouse/pipeline/*.py` và `core_cpp/native_bridge.py`, giá trị này thay đổi đúng 1 lần theo lần refactor code này; sau refactor, đổi `data_root` hoặc đổi cửa sổ ngày `(fit_end_date, from_day, validation_start, test_start, to_day)` không làm đổi `logic_version()`, và Local ↔ Spark luôn cho cùng một `logic_version()`.
2. **Zero temporal leakage:** Với mọi mẫu trong Gold Features và model train:
   - `baseline` chỉ đọc ngày `d <= fit_end_date`.
   - `from_day >= fit_end_date + 1 day`.
   - `split == "train"` chỉ gồm mẫu `as_of < validation_epoch` và `known_at < validation_epoch`.
   - `split == "validation"` chỉ gồm mẫu trong `[validation_epoch, test_epoch)` và `known_at < test_epoch`.
   - `split == "test"` chỉ gồm mẫu `as_of >= test_epoch`.
3. **Không phụ thuộc vòng tròn ở `serving_sync`:** Bỏ phụ thuộc mặc định `--source-db data/serving_bus_system.db`; dựng 3 bảng `canonical_*` trực tiếp từ danh mục chuẩn (`ingest_busmap_canonical`) hoặc từ `static_db` trong staging build. Pipeline phải chạy sạch trên một `<data_root>` mới chưa từng tồn tại `serving_bus_system.db`.
4. **Không ghi đè mù bản đang phục vụ & không ghép lệch nền:** Mọi build ghi vào thư mục riêng; `serving_current.json` chỉ đổi bằng `os.replace()` sau khi vượt Preflight Gate; Residual Model chỉ kích hoạt khi khớp 1:1 `route_id_idx` và khớp `baseline_build_id` + `fit_end_date` với SQLite (trừ model legacy chưa gắn `baseline_build_id`).
5. **Áp dụng bản mới bằng Atomic Switch + Restart sạch (~1,57s):** Không thêm cơ chế hot-reload phức tạp trong RAM của Serving (khóa phạm vi refactor ở B01 → B06 để tránh race condition; trong đó B06 là dọn sạch `scripts/`).

---

## 3. Phân rã nhiệm vụ, AC ép chặt & DoD (B01 → B06)

### Pha 1 — Nền tảng tự thích ứng, Provenance & Dọn tạm (B01 → B02)

#### B01 — `DataLayout`, Relative Manifests, `WindowPolicy` & Gỡ hardcode path/date toàn bộ Batch Pipeline
- **Phạm vi file:**
  - `modules/lakehouse/pipeline/spec.py`
  - `modules/lakehouse/pipeline/baseline.py`
  - `core_cpp/native_bridge.py` (chỉ tham số mặc định/chữ ký nhận `train_end_date` động nếu cần, không đổi logic thuật toán C++)
  - `modules/lakehouse/local_adapter.py`
  - `modules/lakehouse/local_batch.py`
  - `modules/lakehouse/serving_sync.py`
  - `modules/lakehouse/hdfs/spark_adapter.py`
  - `modules/lakehouse/hdfs/gold_baseline_spark.py`
  - `modules/lakehouse/hdfs/gold_features_spark.py`
  - `modules/lakehouse/hdfs/silver_spark_job.py`
  - *(tách `modules/lakehouse/layout.py` cho `DataLayout` + `WindowPolicy` + helper dọn tạm)*
- **AC:**
  - **AC1.1 (Zero hardcoded date wall, cả Python lẫn C++ bridge):** Chạy được trọn `PipelineSpec` + `LocalAdapter` (`baseline.py` gồm cả nhánh `cpp_native` nếu khả dụng và nhánh Python) + `gold_baseline_spark` với cửa sổ ngày bất kỳ sau `2026-11-19` (ví dụ `fit_end=2026-12-05`, `from=2026-12-06`, `val=2026-12-10`, `test=2026-12-12`, `to=2026-12-15`) mà không sửa 1 ký tự nào trong `config/system_config.py`. So sánh `logic_version()` giữa hai lần chạy khác `data_root` và khác cửa sổ ngày: phải bằng nhau tuyệt đối.
  - **AC1.2 (Auto-adapting `WindowPolicy` + fail-fast):** Đưa vào `raw_dir` có 7 ngày dữ liệu liên tiếp bất kỳ mà không truyền mốc ngày thủ công → `WindowPolicy` tự suy đủ 6 mốc không chồng lấn. Đưa vào dữ liệu thiếu ngày (ví dụ chỉ có 2 ngày cho chế độ `full_ml`) hoặc mốc truyền tay bị overlap (`from_day <= fit_end_date`, `validation_start > test_start`, `test_start > to_day`) → ném `ValueError` tường minh trước khi xử lý dữ liệu.
  - **AC1.3 (Relocatable relative POSIX manifests):** Toàn bộ `manifest.json` sinh mới trên đĩa không chứa chuỗi đường dẫn tuyệt đối (không `Z:\`, `C:\`, `/Users/`, hoặc prefix thư mục gốc máy chạy). Test chứng minh: chạy `silver` + `baseline` tại `tmp_a/data`, dùng `shutil.move(tmp_a/data, tmp_b/data_moved)`, rồi chạy tiếp `features` và `serving` trên `tmp_b/data_moved` mà không truyền lại đường dẫn build trước → thành công, output khớp 100%, và caller đọc `result["silver"]["silver_path"]` vẫn nhận đường dẫn tồn tại hợp lệ.
  - **AC1.4 (Zero temporal leakage):** Kiểm tra 100% hàng trong Parquet `causal_features` sinh ra: 0 hàng có `split="train"` mà `known_at >= validation_epoch`; 0 hàng `split="validation"` mà `known_at >= test_epoch`; 0 hàng rơi vào `d <= fit_end_date`.
  - **AC1.5 (Gỡ vòng tròn `--source-db`):** Chạy `silver → baseline → serving` trên một `data_root` hoàn toàn mới chưa từng tồn tại `serving_bus_system.db` → dựng được SQLite 5 bảng hợp lệ với `eta_baseline_manifest` ghi đúng `fit_end_date`, `train_end_date`, `test_start_date`, `snapshot_id`, `build_id` của chính lần chạy đó (không dính giá trị `2026-11-12` / `2026-11-13` từ `config`).
  - **AC1.6 (Zero temp leak on build — thành công lẫn thất bại):** Sau khi chạy xong `LocalAdapter` (cả ca thành công lẫn ca bơm exception giữa bước `silver` hoặc `serving_sync`), đếm toàn bộ tệp/thư mục khớp `*.tmp`, `catalog.sqlite*`, `events.db*`, `tmp*` bên trong `<data_root>` → **số lượng còn sót bằng 0**.
- **DoD:**
  - Unit + integration test kiểm chứng đủ AC1.1–AC1.6.
  - `tests/test_hdfs_contract.py`, `tests/eta/test_eta_temporal_contract.py`, `tests/lakehouse/test_gold_baseline_spark.py` và phần local của `tests/lakehouse/test_pipeline_cli_parity.py` pass toàn bộ.

#### B02 — Stage `train` bất biến trong Pipeline & Khóa Provenance Baseline ↔ Model
- **Phạm vi file:**
  - `modules/eta/training/partition_checkpoint_fitter.py`
  - `modules/eta/training/causal_eta_training.py`
  - `modules/lakehouse/pipeline/spec.py`
  - `modules/lakehouse/local_adapter.py`
- **AC:**
  - **AC2.1 (Immutable model build):** Chạy stage `train` (hoặc fitter với `--output-dir` tách biệt) sinh bundle tại `<lakehouse>/models/builds/<model_build_id>/` gồm `model.json`, `manifest.json`, `eval/*.parquet`. Danh sách tệp và SHA-256 của thư mục `gold/causal_features/builds/<id>/features/` trước và sau khi train giống hệt nhau 100% (không ghi thêm/sửa tệp trong thư mục Gold Features đầu vào).
  - **AC2.2 (Full provenance chain):** `manifest.json` của model mới bắt buộc có trong `provenance`: `snapshot_id`, `baseline_build_id`, `features_build_id`, `baseline_fit_end_date`, `from_day`, `to_day`, `routes`, `feature_files` (dùng relative path). Thiếu hoặc lệch `baseline_build_id` so với `inputs["baseline"]` → fail-fast ngay lúc bắt đầu `train`.
  - **AC2.3 (Validation purity & route domain guard):** Khi `validation` có mẫu và chạy mặc định (`use_validation=True`), `early_stopped_on_test` trong `manifest.json` phải là `False` và chọn `best_iteration` theo validation. Nếu tập `test` chứa tuyến không có trong `train`, `train` phải từ chối bằng `ValueError` thay vì âm thầm train thiếu domain.
  - **AC2.4 (Tương thích ngược legacy `data/models/causal_eta_v3`):** SHA-256 của `data/models/causal_eta_v3/model.json` không thay đổi; `ModelRuntime.load("data/models/causal_eta_v3")` nạp thành công và dự báo trên 5 vector đặc trưng mẫu cố định cho `max_abs_delta == 0.0` so với mốc trước refactor.
- **DoD:**
  - Unit + integration test kiểm chứng đủ AC2.1–AC2.4 (train mẫu nhanh trên 1–2 tuyến với `--rounds 10 --device cpu`).

---

### Pha 2 — Release Bundle, Preflight Gate & Serving tự thích ứng (B03 → B04)

#### B03 — `ServingReleaseBundle`, Preflight Gate 6 điều kiện, Atomic Switch & Staging Cleanup
- **Phạm vi file:**
  - Thêm `modules/lakehouse/release_bundle.py`
- **AC:**
  - **AC3.1 (Self-contained immutable release):** Đóng gói bản phát hành tại `<data_root>/releases/<release_id>/` chứa bản sao tự chứa `serving_bus_system.db`, thư mục `model/` (nếu `mode == "full_ml"`), và `release_manifest.json` (`release_id`, `mode`, `snapshot_id`, `baseline_build_id`, `fit_end_date`, `db_sha256`, `model_sha256`, `routes`, đường dẫn tương đối). Xóa toàn bộ `<data_root>/lakehouse/builds/` sau khi publish không làm hỏng bản release.
  - **AC3.2 (Preflight Gate 6 điều kiện cứng):** `verify_release(release_dir)` phải kiểm chứng đủ cả 6 điều kiện mới trả `ok=True`:
    1. SQLite chứa đúng tập 5 bảng cho phép (`canonical_route_master`, `canonical_shape_master`, `canonical_station_master`, `agg_segment_travel_times`, `eta_baseline_manifest`), không thừa/thiếu bảng.
    2. `db_sha256` khớp 100% file `serving_bus_system.db` thực tế.
    3. Nếu `mode == "full_ml"`: `model_sha256` khớp `model/model.json` và `metadata_sha256` khớp `model/manifest.json`.
    4. Nếu `mode == "full_ml"`: danh sách `routes` / ánh xạ `route_id_idx` giữa `model/manifest.json` và bảng `agg_segment_travel_times` khớp 1:1.
    5. Nếu `mode == "full_ml"`: `model/manifest.json.provenance.baseline_build_id == release_manifest.baseline_build_id` và `baseline_fit_end_date == fit_end_date`.
    6. Smoke check khởi tạo `DataAccess` (+ `ModelRuntime` nếu `full_ml`) và thực thi ít nhất 1 phép tra cứu/dự báo trả về giá trị hữu hạn `>= 5.0` giây (không `NaN`/`Inf`/exception).
  - **AC3.3 (Fail-closed & Crash safety):** Bơm lần lượt 5 lỗi (1) thiếu 1 bảng SQLite, (2) lệch `db_sha256`, (3) lệch `baseline_build_id` giữa DB và Model, (4) thiếu 1 tuyến trong `route_id_idx`, (5) tệp `model.json` bị cắt cụt byte → `publish_release()` đều raise lỗi; nội dung byte-for-byte của `<data_root>/serving_current.json` trước và sau khi lỗi phải **giống nhau 100%**.
  - **AC3.4 (Atomic switch & Rollback có kiểm định):** Sau khi publish `R1` rồi publish `R2`, `serving_current.json` chứa `release_id == R2` và `previous_release_id == R1`. Gọi `rollback()` phải chạy `verify_release(R1)` trước khi đổi pointer về `R1`; nếu `R1` đã bị xóa hoặc sửa hỏng, `rollback()` phải từ chối và giữ nguyên `R2`.
  - **AC3.5 (Staging & Release cleanup):** Quá trình đóng gói phải dựng trong `<data_root>/releases/.staging-<uuid>/` rồi `os.replace()` thành `<release_id>/`; nếu Preflight Gate fail hoặc có lỗi giữa chừng, khối `finally` phải xóa sạch `.staging-<uuid>/` và `*.tmp` (**0 thư mục `.staging-*` hoặc tệp `*.tmp` còn sót**). Hàm `cleanup_releases(data_root, keep=2)` xóa mọi release cũ ngoài `(active_release_id, previous_release_id)` và không bao giờ xóa `active` hoặc `previous`.
- **DoD:**
  - Bộ test tự động phủ đủ AC3.1–AC3.5 (cả `full_ml` và `baseline_only`).

#### B04 — Serving Layer tự thích ứng theo `DataLayout` & Guard chống lệch nền
- **Phạm vi file:**
  - `modules/eta/serving/model_runtime.py`
  - `modules/eta/serving/data_access.py`
  - `modules/eta/serving/serving_service.py`
  - `modules/eta/web_demo/app.py`
- **AC:**
  - **AC4.1 (Zero-pointer legacy parity đo được):** Khi `<data_root>/serving_current.json` **không tồn tại**:
    - `service._da._db_path` trỏ đúng `DEFAULT_DB_PATH`; `service._runtime.identity["model_sha256"]` khớp `data/models/causal_eta_v3/model.json`; `len(service.source_info["baseline_routes"]) == 48`.
    - Trên bộ fixture tuyến/trạm/xe cố định, `get_station_eta()` trả các trường `(eta_p50_sec, eta_p10_sec, eta_p90_sec, fallback_reason, telemetry_source)` trùng khớp tuyệt đối (`abs_delta == 0.0`) với kết quả ghi nhận trước refactor (mốc `334cadfc`).
  - **AC4.2 (Corrupt/broken pointer fail-closed — KHÔNG fallback âm thầm):** Khi `<data_root>/serving_current.json` **tồn tại** nhưng JSON lỗi, trỏ tới `release_id` không tồn tại, hoặc artifact bên trong sai SHA-256 → khởi tạo `BusMapServingService` **bắt buộc ném `ServingReleaseError`** (không âm thầm rơi về legacy `data/serving_bus_system.db` để che lỗi vận hành).
  - **AC4.3 (Valid pointer auto-adaptation):** Chỉ truyền `data_root` (hoặc `BUS_DATA_ROOT`) — không truyền `--db-path` hay `CAUSAL_MODEL_DIR` — `BusMapServingService` tự phân giải từ `serving_current.json` nạp đúng `db` + `model` (với `full_ml`) hoặc `db` + tắt ML sạch sẽ (`model_status == "baseline_only"`, không báo lỗi) với `baseline_only`. `/api/health` trả đầy đủ `release_id`, `batch_snapshot_id`, `batch_build_id`, `batch_fit_end_date`, `model_status`, `baseline_parity`.
  - **AC4.4 (Baseline ↔ Model mismatch guard):** Khi khởi tạo hoặc ghép cặp DB có `build_id = A` với Model mới có `provenance.baseline_build_id = B` (`A != B`) hoặc `fit_end_date` khác nhau → `service._runtime.available` tự chuyển `False`, `source_info["model_status"] == "disabled_baseline_mismatch"`, `get_station_eta()` vẫn trả HTTP 200 theo baseline fallback với `fallback_reason == "model_unavailable"` (không bao giờ cộng residual của nền B lên nền A).
  - **AC4.5 (Legacy model compatibility):** Khi ghép DB với model cũ chưa có trường `provenance.baseline_build_id` (như `causal_eta_v3`), guard vẫn kiểm khớp 1:1 `route_id_idx` và đánh dấu `baseline_parity == "legacy_unchecked"`.
- **DoD:**
  - Unit + integration test kiểm chứng đủ AC4.1–AC4.5.
  - Nhóm test hồi quy `tests/eta/` (loại trừ nhóm browser/launcher live nếu tách riêng) pass 100%.

---

### Pha 3 — Pipeline liên tục đầu-cuối, Dọn dẹp toàn cục & Tối giản `scripts/` (B05 → B06)

#### B05 — Pipeline liên tục đầu-cuối (Local & HDFS/Spark) tự thích ứng & Garbage Collection
- **Phạm vi file:**
  - Hàm điều phối cốt lõi trong `modules/lakehouse/continuous_pipeline.py` + entrypoint mỏng `scripts/batch.py`
  - `modules/lakehouse/hdfs/spark_adapter.py` và các job Spark đã mở khóa ở B01
- **AC:**
  - **AC5.1 (Single-root zero-path end-to-end):** Chuẩn bị một thư mục `tmp_data_root/` mới chỉ chứa `raw/<YYYY-MM-DD>/{bus,incidents}/*.jsonl` (và `metadata/`). Gọi pipeline **chỉ truyền `data_root=tmp_data_root` + `WindowPolicy`** (không truyền `db_path`, `lakehouse_dir`, `model_dir`, `snapshot_id`, `baseline_build_id`): pipeline tự chạy liên tục `silver → baseline → features → train → release → preflight → publish`; ngay sau đó `BusMapServingService(data_root=tmp_data_root)` tự nạp release mới và trả `get_station_eta` hợp lệ (dùng `ml_calibrated` khi `full_ml`, không fallback).
  - **AC5.2 (Incremental re-run & rollback):** Bổ sung thêm 1 ngày dữ liệu mới vào `tmp_data_root/raw/` rồi chạy lại cùng pipeline → tự động nhận thêm ngày mới (sinh `snapshot_id` mới, `baseline_build_id` mới, `release_id = R2` mới), `serving_current.json` chuyển từ `R1` sang `R2`; chạy `rollback` thì `BusMapServingService(data_root=tmp_data_root)` quay lại phục vụ đúng `R1`.
  - **AC5.3 (Dry-run isolation):** Chạy với `publish=False` (`--dry-run`) tạo đầy đủ staging build và `release_manifest.json` + báo cáo Preflight, nhưng `serving_current.json` và bản release đang phục vụ không đổi.
  - **AC5.4 (Local ↔ HDFS/Spark contract parity):** `SparkAdapter` và 3 job Spark (`silver_spark_job.py`, `gold_baseline_spark.py`, `gold_features_spark.py`) đọc/ghi theo cùng `PipelineSpec` cửa sổ ngày động và quy ước manifest không hardcode mốc ngày `2026-11-12` / `2026-11-19`, cùng cho ra một `logic_version()`.
  - **AC5.5 (Post-run garbage collection & zero workspace residue):** Pipeline tích hợp `cleanup_workspace(data_root, keep_releases=2, keep_builds=1)` (chạy mặc định sau publish hoặc qua `--prune`):
    - Chạy 3 chu kỳ liên tiếp `R1 → R2 → R3`: sau khi kết thúc, `releases/` chỉ còn đúng 2 thư mục `{R3 (active), R2 (previous)}`, `R1` đã được dọn sạch; mọi thư mục build dở dang (không có `manifest.json`), `.staging-*`, và `*.tmp` đều bằng **0**; cả `R3` lẫn `rollback → R2` vẫn pass `verify_release()`.
    - Kiểm chứng `raw/`, `metadata/` không bị xóa/sửa 1 byte nào.
    - Toàn bộ test tự động chạy hoàn toàn trong `tmp_path` (`--basetemp=.pytest_cache/tmp`); sau khi chạy xong toàn bộ suite, `git status --short` không phát sinh tệp/thư mục rác trong repo hay `data/`.
- **DoD:**
  - Chạy kiểm chứng thật end-to-end trên dữ liệu mẫu (1 tuyến / cụm ngày nhỏ trong `tmp_data_root`) cho cả AC5.1 (`baseline_only` và `full_ml` với `--rounds 10`), AC5.2 (thêm ngày mới chạy lại + rollback), AC5.3 (`--dry-run`) và AC5.5 (3 lần chạy liên tiếp + kiểm đếm dọn dẹp).
  - Kiểm chứng AC5.4 bằng contract tests cho `SparkAdapter` và Spark job argument/spec wiring (ghi rõ trạng thái nếu không khởi chạy cụm Docker Spark/HDFS thật trong lượt test).

#### B06 — Dọn sạch & hợp nhất thư mục `scripts/` (22 tệp → 3 điểm truy cập chuẩn)
Hiện `scripts/` có 22 tệp gồm nhiều vỏ mỏng 10 dòng và script đo đạc một lần. Sau refactor, toàn bộ thư mục `scripts/` chỉ giữ **đúng 3 điểm truy cập vận hành** (1 tệp cho mỗi nhánh: Crawler, Batch/ML, Speed):

| Phân loại | Tệp hiện tại trong `scripts/` | Hành động đích |
|---|---|---|
| **Batch & ML entrypoint duy nhất (1 tệp)** | `run_local_batch_pipeline.py`, `hdfs_build_history_snapshot.py`, `hdfs_build_gold_baseline.py`, `hdfs_build_causal_features.py`, `hdfs_import_history.py`, `verify_hdfs_history_import.py`, `export_hdfs_history_reference.py`, `sync_gold_to_serving_db.py`, `train_causal_eta.py`, `ingest_canonical_busmap_master.py` | Hợp nhất thành **`scripts/batch.py`** (subcommands: `run`, `local`, `hdfs`, `sync`, `train`, `gtfs`) và cập nhật caller (`docker-compose.hdfs.yml`, `tests/lakehouse/test_pipeline_cli_parity.py`, `modules/lakehouse/hdfs/import_history.py`). |
| **Speed worker (1 tệp)** | `run_speed_layer.py` | Giữ nguyên **`scripts/run_speed_layer.py`** (được `run_speed_layer.ps1` và 3 bộ test gọi trực tiếp). |
| **Crawler CI + Local & Sync (1 tệp)** | `cloud_crawler_step.py`, `run_production_crawler.py`, `sync_from_hf.py`, `daily_catalog_refresh.py` | Hợp nhất thành **`scripts/crawl.py`** (subcommands: `cloud`, `local`, `sync`, `refresh-catalog`). Sửa tối thiểu đúng 1 dòng trong `.github/workflows/crawl_bus.yml` (`python scripts/crawl.py cloud`) và cập nhật `modules/ingestion/crawler/dataset_sync.py`. Bắt buộc **lazy-import** theo từng subcommand để `crawl.py cloud` trên CI giữ nguyên footprint nhẹ (không kéo `pyarrow`/`xgboost`/`fastapi`). |
| **Đo đạc báo cáo (4 tệp)** | `r04_measure.py`, `r05_compare.py`, `r05_docker_prep.py`, `render_report_charts.py` | Di chuyển sang **`docs/bao-cao/kiem-chung/scripts/`**. |
| **Hạ tầng Docker/LAN (3 tệp)** | `hdfs_demo.ps1`, `hdfs_provision_namespace.sh`, `provision_speed_nats.py` | Di chuyển `hdfs_demo.ps1`, `hdfs_provision_namespace.sh` sang **`infra/hdfs/`**; `provision_speed_nats.py` sang **`infra/speed/`** (cập nhật `docker-compose.speed.yml` và `experiments/speed_lan_arm64/pc_run.ps1`). |

- **AC:**
  - **AC6.1 (Minimal entrypoint count):** Liệt kê tệp trong `scripts/` trả về **đúng 3 tệp**: `batch.py`, `run_speed_layer.py`, `crawl.py` (không còn vỏ mỏng rời rạc hay script đo đạc/hạ tầng nằm lẫn).
  - **AC6.2 (Zero dangling references):** Quét toàn bộ `modules/`, `tests/`, `.github/`, `docker-compose*.yml`, `run_*.ps1`, `infra/`, `experiments/` tìm tên 19 tệp đã gộp/chuyển → **0 tham chiếu chết** tới đường dẫn `scripts/<tệp_cũ>`.
  - **AC6.3 (CI, Launcher & Test preservation):** `.github/workflows/crawl_bus.yml` gọi đúng `python scripts/crawl.py cloud`; kiểm chứng bằng test mock dispatch `scripts/crawl.py cloud` gọi đúng `cloud_crawler_runner.main` mà không import `pyarrow`/`xgboost`/`fastapi`. `run_speed_layer.ps1`, `docker-compose.hdfs.yml`, `docker-compose.speed.yml` trỏ đúng tệp tồn tại; `scripts/batch.py --help`, `scripts/crawl.py --help`, `scripts/run_speed_layer.py --help` trả mã thoát 0.
- **DoD:**
  - Lệnh quét tham chiếu toàn repo cho 0 dead references; liệt kê `scripts/` đúng 3 tệp.
  - Test dispatch CI `crawl.py cloud` + các test gọi entrypoint (`tests/lakehouse/test_pipeline_cli_parity.py`, `tests/eta/test_speed_layer_decoupling.py`, `tests/eta/test_speed_nats_worker_entry.py`) pass toàn bộ.

---

## 4. Điều kiện dừng (Stop Conditions)

Dừng ngay và báo cáo lại nếu quá trình thực hiện gặp một trong các dấu hiệu sau:
1. Sau khi chỉnh sửa mã ở B01, `logic_version()` thay đổi khi đổi `data_root` hoặc đổi cửa sổ ngày chạy lô, hoặc lệch giữa Local và Spark.
2. Phát hiện đường dẫn tuyệt đối (theo host/OS) lọt vào bất kỳ tệp `manifest.json` hoặc `release_manifest.json` mới nào trên đĩa.
3. Để sót thư mục `.staging-*`, `*.tmp`, `catalog.sqlite*`, hoặc `events.db*` trong `<data_root>` sau khi chạy xong (dù thành công hay thất bại).
4. Làm thay đổi đầu ra số học (khác `0.0`) của `causal_eta_v3` hoặc `serving_bus_system.db` ở chế độ legacy không có `serving_current.json`.
5. Phải sửa đổi ngưỡng vật lý/thuật toán trong `config/system_config.py` hoặc làm đỏ bộ test `tests/eta/`, `tests/lakehouse/` và `tests/test_hdfs_contract.py`.

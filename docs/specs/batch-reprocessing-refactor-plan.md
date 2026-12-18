# Batch Reprocessing Refactor — Phân rã công việc, AC & DoD

Ngày lập: 2026-12-18, Asia/Ho_Chi_Minh.
Mục tiêu: Chuẩn hóa vòng lặp tái xử lý Batch Layer theo tinh thần kiến trúc Lambda (1 lệnh chạy khép kín từ dữ liệu gốc tới gói phát hành Serving, có kiểm định trước khi thay thế và rollback an toàn), giữ nguyên 100% logic nghiệp vụ lõi và khả năng tương thích ngược với bản demo hiện tại.

## 1. Bất biến bắt buộc (Invariants)

1. **Giữ nguyên lõi nghiệp vụ:** Không sửa thuật toán Frenet/RouteHMM, baseline tiering, 40 đặc trưng, `eta_policy.py`, bundle `data/models/causal_eta_v3` hiện tại, hoặc đường Speed SQLite WAL (`run_demo.ps1` / `run_speed_layer.ps1`).
2. **Tương thích ngược tuyệt đối:** Khi chưa có tệp con trỏ `data/serving_current.json`, `BusMapServingService` tiếp tục nạp mặc định `data/serving_bus_system.db` và `data/models/causal_eta_v3` như hiện trạng.
3. **Không ghi đè mù dữ liệu đang phục vụ:** Mọi build mới chạy trong thư mục staging/phiên bản riêng; chỉ tráo con trỏ phục vụ sau khi vượt qua Preflight Gate.
4. **Không ghép lệch Baseline ↔ Residual Model:** Model dự báo phần dư (`eta - baseline_p50`) chỉ được kích hoạt khi khớp `route_id_idx` và khớp `baseline_build_id` / `fit_end_date` với `serving_bus_system.db` (trừ model legacy chưa gắn `baseline_build_id`).
5. **Bất biến `logic_version()`:** Thay đổi tham số cửa sổ ngày cho một lần chạy Batch mới không được buộc sửa `config/system_config.py` và không làm thay đổi `logic_version()`.

## 2. Phân rã nhiệm vụ theo 3 pha (B01 → B06)

| Pha | Nhiệm vụ | Mục tiêu chính |
|---|---|---|
| P1 — Hợp đồng tham số & Provenance | B01, B02 | Tách mốc ngày chạy khỏi hằng số lịch sử trong `PipelineSpec`/`serving_sync`; khóa liên kết Baseline ↔ Model trong `model/manifest.json`. |
| P2 — Release Bundle, Preflight & Serving | B03, B04 | Đóng gói `ServingReleaseBundle`, kiểm định Preflight Gate, tráo con trỏ nguyên tử và cho Serving đọc bundle + kiểm khớp nền. |
| P3 — Orchestrator & Hot-reload | B05, B06 | 1 lệnh điều phối `run_batch_recompute.py` cho Local/Spark; hot-reload tùy chọn sau khi B01–B05 ổn định. |

---

### Pha 1 — Hợp đồng tham số & Provenance

#### B01 — Gỡ mốc ngày cứng trong `PipelineSpec` & `serving_sync`
- **Phạm vi file:**
  - `modules/lakehouse/pipeline/spec.py`
  - `modules/lakehouse/serving_sync.py`
  - `modules/lakehouse/local_batch.py`
  - `modules/lakehouse/hdfs/spark_adapter.py`
- **Thay đổi cốt lõi:**
  - Bỏ ràng buộc cứng `self.fit_end_date > TRAIN_SPLIT_END_DATE` tại `spec.py`, thay bằng kiểm tra thứ tự nội bộ giữa các mốc trong chính `PipelineSpec` (`silver_start <= fit_end_date < from_day <= validation_start/test_start <= to_day`).
  - Tính `from_day` mặc định động từ `fit_end_date + 1 ngày` nếu caller không truyền `from_day`.
  - `serving_sync.py` ưu tiên ghi `train_end_date` / `test_start_date` từ manifest/spec đầu vào vào bảng `eta_baseline_manifest` thay vì fallback cứng theo hằng số trong `config/system_config.py`.
  - Không sửa các ngưỡng vật lý hoặc làm thay đổi `logic_version()`.
- **AC:**
  - Khởi tạo và chạy được `PipelineSpec` với cửa sổ ngày mới sau `2026-11-19` mà không sửa `config/system_config.py` và giữ nguyên `logic_version()`.
  - Các trường hợp overlap hoặc ngược thứ tự ngày vẫn bị từ chối với `ValueError`.
- **DoD:**
  - Có unit test kiểm chứng 4 ca: cửa sổ ngày mới pass, `logic_version()` bất biến, overlap/ngược ngày bị chặn, `eta_baseline_manifest` ghi đúng mốc ngày đầu vào.
  - Các test hợp đồng hiện có (`tests/test_hdfs_contract.py`, `tests/eta/test_eta_temporal_contract.py`) pass toàn bộ.

#### B02 — Khóa liên kết Baseline ↔ Model trong `model/manifest.json`
- **Phạm vi file:**
  - `modules/eta/training/partition_checkpoint_fitter.py`
  - `modules/eta/training/causal_eta_training.py`
- **Thay đổi cốt lõi:**
  - Khi huấn luyện từ Gold Features, ghi bổ sung `baseline_build_id`, `snapshot_id`, `baseline_fit_end_date`, `from_day`, `to_day` vào mục `provenance` của `model/manifest.json`.
  - Giữ nguyên toàn bộ trường schema cũ để bundle `data/models/causal_eta_v3` hiện tại vẫn hợp lệ.
- **AC:**
  - Mọi model mới train từ Gold Features đều có `provenance.baseline_build_id` và `provenance.baseline_fit_end_date` khớp với Gold Baseline đã dùng.
  - Bundle legacy `data/models/causal_eta_v3` không cần train lại vẫn nạp bình thường.
- **DoD:**
  - Unit test kiểm tra `manifest.json` sinh ra có đủ trường provenance mới và `ModelRuntime.load()` đọc thành công cả bundle mới lẫn bundle `causal_eta_v3` hiện tại.

---

### Pha 2 — Release Bundle, Preflight Gate & Biên nhận Serving

#### B03 — `ServingReleaseBundle`, Preflight Gate & Atomic Pointer Switch
- **Phạm vi file:**
  - Thêm `modules/lakehouse/release_bundle.py`
- **Thay đổi cốt lõi:**
  - Định nghĩa cấu trúc phát hành bất biến `data/releases/<release_id>/` gồm:
    - `serving_bus_system.db` (5 bảng chuẩn),
    - `model/` (bắt buộc khi `mode="full_ml"`, không có khi `mode="baseline_only"`),
    - `release_manifest.json` (`release_id`, `mode`, `snapshot_id`, `baseline_build_id`, `fit_end_date`, `db_sha256`, `model_sha256`, `routes`, `created_at`).
  - Cài đặt Preflight Gate kiểm tra trước khi phát hành: đủ đúng 5 bảng SQLite, khớp `db_sha256`/`model_sha256`, khớp `route_id_idx` 1:1, khớp `baseline_build_id` và `fit_end_date` (nếu `full_ml`), và smoke init `DataAccess` + `ModelRuntime`.
  - Cơ chế tráo con trỏ nguyên tử `data/serving_current.json` bằng ghi tệp tạm + `os.replace()`, lưu `previous_release_id` để hỗ trợ rollback.
- **AC:**
  - Bất kỳ lỗi nào ở Preflight Gate đều chặn tráo con trỏ và giữ nguyên `data/serving_current.json` cũ.
  - Release đạt gate được tráo nguyên tử và hỗ trợ rollback về `previous_release_id` trong `< 1` giây.
- **DoD:**
  - Test tự động kiểm chứng 4 kịch bản: publish `full_ml`, publish `baseline_only`, 3 ca Preflight fail (lệch `baseline_build_id`, sai SHA-256, lệch danh mục tuyến) giữ nguyên con trỏ cũ, và rollback về bản trước.

#### B04 — Serving Layer đọc Release Bundle & kiểm khớp Baseline ↔ Model
- **Phạm vi file:**
  - `modules/eta/serving/model_runtime.py`
  - `modules/eta/serving/data_access.py`
  - `modules/eta/serving/serving_service.py`
  - `modules/eta/web_demo/app.py`
- **Thay đổi cốt lõi:**
  - `ModelRuntime.load(model_dir=...)` hỗ trợ tham số/env `CAUSAL_MODEL_DIR` và trích xuất `baseline_build_id` / `baseline_fit_end_date` từ `manifest.json` (nếu có).
  - `DataAccess` đọc metadata từ `eta_baseline_manifest` (`snapshot_id`, `build_id`, `fit_end_date`).
  - `BusMapServingService` phân giải đường dẫn DB và Model từ `data/serving_current.json` khi tệp này tồn tại; nếu chưa tồn tại thì fallback về `DEFAULT_DB_PATH` và `CAUSAL_MODEL_DIR`.
  - Kiểm tra chéo `baseline_build_id` và `fit_end_date` giữa SQLite và Model: nếu Model có khai báo các trường này mà lệch với SQLite, tự động tắt ML runtime, fallback về baseline và ghi rõ lý do `baseline_model_mismatch`.
  - Bổ sung `release_id`, `batch_snapshot_id`, `batch_build_id`, `batch_fit_end_date` vào phản hồi `/api/health`.
- **AC:**
  - Không có `data/serving_current.json` → hành vi tương đương 100% trước refactor.
  - Có `data/serving_current.json` → nạp đúng release bundle và phản ánh metadata trên `/api/health`.
  - Khi ghép lệch DB/Model mới → không crash, fallback baseline an toàn kèm lý do rõ ràng.
- **DoD:**
  - Unit/integration test pass cho cả 3 AC trên; các test hồi quy `tests/eta/` liên quan xanh.

---

### Pha 3 — Entrypoint vòng lặp Batch Recompute & Hot-reload tùy chọn

#### B05 — Orchestrator 1 lệnh `scripts/run_batch_recompute.py`
- **Phạm vi file:**
  - Thêm `scripts/run_batch_recompute.py`
- **Thay đổi cốt lõi:**
  - Entrypoint điều phối mỏng cho cả `--mode local` và `--mode hdfs-spark`.
  - Hỗ trợ tham số cửa sổ ngày, `--routes`, `--model-mode baseline_only|retrain`, `--publish` / `--dry-run`, `--rollback`.
  - Chạy trọn chuỗi: `Silver → Gold Baseline → [Gold Features → Train] → Release Bundle → Preflight Gate → [Publish]`, xuất `batch_run_receipt.json` ghi nhận đầy đủ `snapshot_id`, `baseline_build_id`, `release_id`, trạng thái gate và thời gian chạy.
- **AC:**
  - 1 lệnh duy nhất chạy trọn vòng lặp vào thư mục staging, không chạm bản đang phục vụ nếu chạy `--dry-run` hoặc khi Preflight Gate thất bại.
  - Lệnh `--rollback` khôi phục nguyên trạng con trỏ về `previous_release_id`.
- **DoD:**
  - Chạy kiểm chứng end-to-end thật trên tập mẫu nhỏ (1 tuyến / 2 ngày) trong workspace tạm cho `--mode local` ở cả `baseline_only` và `retrain` (`--rounds 10`), kiểm tra `batch_run_receipt.json`, `BusMapServingService` nạp release mới trả ETA hợp lệ, và `--rollback`.
  - Kiểm chứng `--mode hdfs-spark --dry-run` (ghi nhận rõ trạng thái Docker thực tế nếu cụm không bật khi chạy test).

#### B06 (Tùy chọn sau khi B01–B05 ổn định) — Hot-reload nguyên tử cặp `(DataAccess, ModelRuntime)`
- **Điều kiện kích hoạt:** Chỉ triển khai sau khi B01–B05 đạt toàn bộ DoD và được rà soát riêng.
- **Mục tiêu:** Khi `data/serving_current.json` đổi `release_id`, `BusMapServingService` tráo nguyên tử đồng thời cả `DataAccess` và `ModelRuntime` (cùng cache hình học/đặc trưng phụ thuộc) dưới lock mà không cần restart và không làm lỗi request đang xử lý.

## 3. Điều kiện dừng (Stop Conditions)

Dừng ngay và báo cáo lại nếu quá trình thực hiện gặp một trong các dấu hiệu sau:
1. Thay đổi làm biến đổi `logic_version()` của tập quy tắc hiện hành.
2. Làm hỏng khả năng nạp mặc định `data/serving_bus_system.db` hoặc `data/models/causal_eta_v3`.
3. Cần chỉnh sửa ngưỡng vật lý/thuật toán trong `config/system_config.py` hoặc làm gãy bộ test `tests/eta/` và `tests/test_hdfs_contract.py`.

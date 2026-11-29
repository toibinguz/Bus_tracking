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
nền độc lập; tiến trình ứng dụng web khởi động sau, Serving phát lại lịch sử rồi mới tính.

~~~mermaid
sequenceDiagram
    participant U as Web
    participant S as Serving
    participant DB as SQLite
    participant V as Speed view
    participant UP as Nguồn GPS live (BusMap/TimBus)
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
    S->>S: hiệu chỉnh bằng mô hình (nếu dựng được bộ đặc trưng)
    S-->>U: danh sách xe + ETA
    end
~~~

Ba giai đoạn diễn ra ở ba thời điểm khác nhau: lúc khởi động, Serving nạp danh mục/baseline và phát
lại lịch sử vào RAM; ở nền, nó tiếp tục nhận lô mới; khi có request, nó chỉ dùng trạng thái đã nạp
và bổ sung vị trí live, không đọc lại toàn bộ speed view.

Giải thích bằng dữ liệu: mỗi xe live được chiếu lên hình tuyến để biết còn cách trạm bao nhiêu mét;
từ vị trí hiện tại tới trạm đích, Serving cộng thời gian P50 của các đoạn còn lại — đó là **ETA
baseline**. Mô hình không thay baseline mà dự báo **phần dư** so với baseline, dựa trên vận tốc
trượt, xe dẫn/đi sau, sự cố và thời điểm. ETA cuối = baseline + phần dư. Bảng baseline được xây ở
mục 3.3.2; định nghĩa đặc trưng ở mục 3.3.3. Thông tin chất lượng baseline đi vào mô hình qua
`baseline_tier0_frac` và phân bố P10/P50/P90/độ lệch, không qua `quality_tier`/`sample_count`.

Nếu xe đang ở giữa một đoạn, hệ thống lấy phần thời gian tương ứng với quãng đường còn lại của đoạn đó, rồi cộng các đoạn tiếp theo đến trạm đích. Phần hiệu chỉnh của mô hình được cộng vào ETA nền để tạo dự báo cuối.

**Chọn xe tới trạm.** Serving lọc theo **độ mới vị trí**, **hành lang** (lệch ngang trong ngưỡng),
**hướng chạy khi có đủ tốc độ/hướng**, và **vị trí xe so với trạm** (xe đã qua trạm bị loại). Code
**không** yêu cầu quan sát được khoảng cách giảm qua nhiều lần, nên một xe đang dừng chờ đèn vẫn có
thể nằm trong danh sách sắp đến trạm. Quan sát live đi qua cùng logic ingest với lịch sử, nên trạng
thái RAM tiếp tục được cập nhật thay vì tạo một đường đặc trưng riêng.

**Trạng thái sự cố.** Serving đọc snapshot sự cố từ speed view khi đồng bộ nền (mục 4.2), chiếu lên
hành lang tuyến/chiều, rồi đưa các khoảng sự cố vào trạng thái đặc trưng. Snapshot có TTL cấu hình
(**45 phút**). Khi **không có sự cố hiệu lực** (hết TTL hoặc không có sự cố trên đoạn còn lại), bộ
đặc trưng **vẫn được tạo** với biểu diễn riêng: độ trễ và chiều dài ùn tắc = **0**, khoảng cách sự
cố = **giá trị quy ước** đánh dấu không có sự cố liên quan, tuổi thông tin = **None**. Mô
hình phân biệt trạng thái “không có sự cố hiệu lực” với “thiếu toàn bộ thông tin”; vì vậy không
được mô tả là mọi `inc_*` đều vắng. Sự cố **lịch sử** đi qua Batch (Silver/Gold) để tạo đặc trưng
huấn luyện; sự cố **live** đi qua snapshot Speed để tạo đặc trưng lúc chạy. Hai đường dùng cùng định
nghĩa khoảng sự cố, chỉ khác nguồn và độ tươi.

**Hai nguồn live.** BusMap mang thời điểm thiết bị; TimBus không có mốc đó, nên Serving gán
`updated_at` từ `fetch_timestamp` hoặc thời điểm hiện tại, giữ `busmap_updated_at` của xe và đặt
`telemetry_source = 'timbus'`. Độ mới của TimBus là tuổi của lần lấy, không phải tuổi GPS. Điều
kiện “chỉ bù khi BusMap cũ hoặc mất xe” thuộc worker Speed; đường query của Serving có thể chủ
động lấy cả hai nguồn cho tuyến đang xem.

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

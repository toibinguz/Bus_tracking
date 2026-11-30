# Chương 5. Serving Layer — kết hợp dữ liệu và trả dự báo ETA

Serving Layer là nhánh duy nhất chịu ràng buộc độ trễ tương tác người dùng: mỗi yêu cầu ETA phải được trả trong thời gian cảm nhận là tức thời, trong khi vẫn phải phản ánh vị trí mới nhất của đội xe và lịch sử vận tốc gần đây. Để làm được điều đó, lớp này không tự tính lại từ dữ liệu thô; nó đọc các sản phẩm đã chuẩn bị sẵn từ Batch, nạp mô hình hiệu chỉnh, phục hồi lịch sử quan sát từ Speed, và chỉ tự truy vấn trực tiếp phần vị trí cần cho câu trả lời.

## 5.1. Dữ liệu và trạng thái dùng khi phục vụ

**Nạp tĩnh từ SQLite phục vụ.** Nguồn tĩnh chính là `serving_bus_system.db` (42,20 MiB), gồm đúng 5 bảng: ba bảng danh mục `canonical_route_master`, `canonical_shape_master`, `canonical_station_master`, bảng baseline đoạn `agg_segment_travel_times`, và bảng mốc thời gian `eta_baseline_manifest`. Lớp truy cập dữ liệu nạp danh mục tuyến/trạm và hình tuyến một lần để dựng các đối tượng hình học chiếu điểm; baseline được tra theo khóa `(tuyến, chiều, trạm nguồn, trạm đích, loại ngày, khung giờ)` để lấy các phân vị thời gian đi `p10/p50/p90` cùng độ lệch chuẩn. Baseline đã được Batch tổng hợp và công bố sang tệp này, nên Serving chỉ tra cứu chỉ số thay vì tính lại thống kê.

**Nạp mô hình.** Bundle `causal_eta_v3` được nạp một lần khi khởi tạo dịch vụ từ `data/models/causal_eta_v3` (gồm `model.json` và `manifest.json`). Quá trình nạp kiểm tra tính khớp giữa ánh xạ `route_id` trong SQLite và `manifest.json`; nếu lệch, mô hình bị tắt thay vì trả kết quả sai ánh xạ tuyến. Trạng thái nguồn mô hình (`unavailable` hay `candidate_unverified`) được ghi lại để phục vụ chẩn đoán, và thứ tự 40 đặc trưng lấy từ manifest bảo đảm khớp thứ tự lúc huấn luyện.

**Trạng thái trong bộ nhớ.** Serving giữ nhiều cấu trúc trạng thái để tránh tính lại và để bám sát diễn biến của xe:

- **`RouteProjectionTracker`** theo dõi từng xe: chiếu vị trí mới lên hình tuyến, gán "thế hệ chiếu" cho mỗi lần quỹ đạo bị đặt lại (xe quay đầu, nhảy vị trí), và dọn cache liên quan khi thế hệ đổi. Cơ chế thế hệ này khiến trạng thái cũ của một chuyến đã kết thúc không rò rỉ sang chuyến mới.
- **`MacroSpeedTracker`** ước lượng vận tốc vĩ mô của xe từ chênh lệch quãng đường theo thời gian, phục vụ các đặc trưng vận tốc tổng hợp.
- **`CausalFeatures`** là bộ trích đặc trưng có trạng thái: với mỗi xe nó giữ bộ khớp quỹ đạo, số hiệu hành trình, các quan sát gần đây với cutoff khoảng 390 giây và trần 32 quan sát, cùng các cache theo tuyến cho hành lang trạm, hình tuyến, hồ sơ tuyến, ô baseline và tổng tiền tố. Nó cũng giữ snapshot đội xe (để tính tương quan xe dẫn trước/theo sau) và danh sách đoạn sự cố đang hiệu lực (để trích đặc trưng ùn tắc). Các bộ đệm theo tuyến và khóa theo tuyến giúp nhiều yêu cầu song song không tính trùng và không chặn lẫn nhau toàn cục. Một cổng thời gian `MAX_POSITION_AGE = 90 giây` loại các quan sát quá cũ, tránh dùng vị trí đã lỗi thời để trích đặc trưng.
- **`SpeedViewSyncer`** là cầu nối trạng thái từ Speed sang Serving: khi lớp phục vụ khởi động, nó **bootstrap** bằng cách replay lịch sử còn hạn trong `speed_view.db`, rồi chạy thread **replay tăng dần mỗi 2 giây** để nạp các lô quan sát mới theo số thứ tự tăng dần. Cơ chế này độc lập với truy vấn của người dùng; trạng thái vận tốc 180/300 giây có sẵn khi speed view còn đủ quan sát hợp lệ trong TTL.
- **Định danh vòng đời DB.** Syncer ghi nhớ `db_lifecycle_id` trong bảng `store_meta` của speed view; nếu định danh thay đổi (tệp DB bị thay thế) hoặc tệp bị đổi inode, nó đặt lại vị trí replay và trạng thái sự cố, rồi nạp lại các lô còn hạn thay vì tiếp tục đọc nhầm dữ liệu cũ.

Cần phân biệt ba mốc thời gian liên quan tới trạng thái: thời gian sống của speed view (3600 giây) quyết định lịch sử còn giữ được để replay; cửa sổ vận tốc (180/300 giây) là khoảng thời gian dùng để tính đặc trưng vận tốc; và ngưỡng độ cũ quan sát (90 giây) là cổng loại quan sát lỗi thời khi trích đặc trưng. Ba mốc này phục vụ ba mục đích khác nhau và không thay thế cho nhau.

## 5.2. Luồng xử lý một yêu cầu ETA (Hình 4)

**Hình 4. Sơ đồ xử lý một yêu cầu ETA trong `get_station_eta`.**

```mermaid
flowchart TB
  Q["Yêu cầu (tuyến, chiều, thứ tự trạm, thời điểm)"] --> R1["resolve_route_id"]
  R1 --> R2["get_route_stations"]
  R2 --> R3["get_timbus_anchors → chọn poll_sec (5s/15s)"]
  R3 --> B0{"Trạm 0 hoặc ngoài phạm vi baseline?"}
  B0 -->|"có"| DEG["Phản hồi suy giảm có kiểm soát (không có xe / chưa hỗ trợ)"]
  B0 -->|"không"| L["fetch_live_vehicles_for_route"]
  L --> B1{"Lỗi upstream hoặc không có xe?"}
  B1 -->|"có"| DEG
  B1 -->|"không"| SM["_get_shape_model"]
  SM --> B2{"Có hỗ trợ TimBus?"}
  B2 -->|"có"| SYNC["_sync_route_both_directions"]
  B2 -->|"không"| PREP["_prepare_vehicle + update_observation + _observe_causal_snapshot + _filter_station_vehicles"]
  SYNC --> INC["get_live_incidents_for_route + _causal.observe_incidents"]
  PREP --> INC
  INC --> FEA["Mỗi xe: project_filter_extrapolate → _causal.features (40 đặc trưng)"]
  FEA --> ML["predict_p50_with_reason → max(5.0, baseline_p50 + delta)"]
  ML --> POL["compute_station_eta + compute_proximity_capped_etas"]
  POL --> SORT["Sắp xếp theo ETA, đóng gói phản hồi"]
```

**Các bước chính.** Luồng bắt đầu bằng việc phân giải tuyến và lấy danh sách trạm theo chiều; từ thông tin neo TimBus, hệ thống chọn nhịp truy vấn live (5 giây khi có TimBus, 15 giây khi chỉ có BusMap). Hai nhánh suy giảm được kiểm tra sớm: trạm đầu bến (`station_order = 0`) chưa có chặng trước để nội suy, và tuyến nằm ngoài phạm vi baseline khả dụng. Khi điều kiện hợp lệ, hệ thống lấy vị trí live của tuyến rồi lấy mô hình hình học để chiếu điểm. Nếu có TimBus, một nhánh đồng bộ hợp nhất hai nguồn và cập nhật trạng thái; nếu không, chỉ dùng BusMap nhưng vẫn cập nhật bộ trích đặc trưng và quan sát các xe.

Tiếp theo, sự cố được nạp cho tuyến/chiều và nạp vào bộ trích đặc trưng dưới dạng các khoảng dọc tuyến còn hiệu lực. Với mỗi xe ứng viên, hệ thống lọc theo độ tươi, hành lang và hướng, rồi trích 40 đặc trưng. Từ đặc trưng đó, mô hình dự báo phần dư và ETA được dựng theo `max(5.0, baseline_p50 + delta)`; nếu mô hình không khả dụng, tuyến lạ, hoặc mẫu rơi vào cold-start, hệ thống tự rơi về baseline và ghi lý do. Cuối cùng, `compute_station_eta` tính khoảng an toàn P10/P50/P90, độ đệm và trạng thái giao thông, còn bước giới hạn theo khoảng cách bảo đảm ETA tăng đơn điệu theo khoảng cách; danh sách được sắp xếp theo ETA tăng dần để trả về.

**Chính sách suy giảm có kiểm soát.** `eta_policy.py` định nghĩa chuỗi quyết định thay cho việc "đoán" khi dữ liệu không đủ tin cậy:

- **Lọc theo độ tươi:** xe có độ trễ quan sát vượt `MAX_TELEMETRY_STALE_SEC = 300 giây` bị loại thay vì dùng vị trí cũ.
- **Lọc theo hành lang:** xe lệch khỏi tim tuyến quá `MAX_CORRIDOR_CROSS_TRACK_M = 35 m` bị loại.
- **Lọc theo hướng:** khi vận tốc đủ lớn (≥ `HEADING_MIN_SPEED_KMPH = 5 km/h`) và hướng vector ngược chiều tuyến quá ngưỡng cosine `−0.20`, xe bị loại để tránh gán nhầm xe chạy chiều ngược.
- **Lọc theo vị trí đã qua:** xe đã vượt trạm đích bị loại khỏi danh sách ứng viên.
- **Chọn nguồn P50:** `eta_core_p50` lấy từ mô hình nếu khả dụng, ngược lại lấy `baseline_p50`; mọi lý do fallback được ghi lại (`model_unavailable`, `unknown_route`, `cold_start_causal`).
- **Độ đệm bất đối xứng LINEX:** độ đệm được suy giảm cận bến theo hàm smoothstep trên khoảng 30–150 mét, tính từ độ lệch chuẩn tích lũy, nhịp tim viễn trắc và chân trời dự báo, rồi bị chặn trần để không phình vô hạn. Nhờ đó, khi xe còn xa trạm thì khoảng an toàn rộng hơn, khi đã sát trạm thì khoảng này co lại hợp lý.
- **Kẹp biên P10/P90:** P10 không vượt P50 và không âm; P90 không nhỏ hơn P50, giữ khoảng dự báo luôn hợp lệ.
- **Lượng tử hóa hiển thị:** ETA hiển thị được làm tròn lên theo phút nguyên để tránh gây cảm giác chính xác giả, kèm ước tính "lạc quan" (P50 trừ độ đệm) và thời điểm đến gợi ý.
- **Trạng thái giao thông:** dựa trên ngưỡng vận tốc và mức trễ so với baseline lịch sử; một mẫu được coi là trễ khi `delta_delay ≥ 120 giây`.

Trong các trường hợp thiếu lịch sử, mô hình không khả dụng hoặc tuyến ngoài phạm vi đã được xử lý, hệ thống dùng nhánh suy giảm/fallback và ghi rõ lý do, thay vì trả một con số ETA thiếu cơ sở.

# Chương 6. Kết quả triển khai và đánh giá

## 6.1. Kết quả triển khai

### 6.1.1. Quy mô dữ liệu

Sau khi Batch Layer xử lý trọn giai đoạn lịch sử, kho dữ liệu cục bộ đạt quy mô sau (đo trên đĩa ngày 2026-11-30, giờ Asia/Saigon; nguồn metadata: [kiểm kê độc lập](kiem-chung/evidence/RESULTS-01.independent-inventory.json); nguồn bổ sung: [manifest mô hình](../../data/models/causal_eta_v3/manifest.json), [đối chiếu baseline](kiem-chung/evidence/RESULTS-01.baseline-parity.json), [log chạy gốc](kiem-chung/evidence/ETA-03.original-run-log.json)).

| Lớp sản phẩm | Số tệp Parquet | Dung lượng | Số bản ghi | Ghi chú |
|---|---|---|---|---|
| Silver telemetry (`route_projected_telemetry`) | 1.882 | 1.080,91 MiB | 10.107.944 | 48 tuyến, phân vùng `route_code/dt`, từ `2026-10-08` đến `2026-11-19` |
| Silver incidents (`fact_route_tomtom_incidents`) | 46 | 23,91 MiB | 1.414.215 | Phân vùng theo `route_code` |
| Gold baseline (`agg_segment_travel_times`) | 1 | 2,29 MiB | 169.830 | Ô thời gian đi đoạn theo loại ngày/khung giờ |
| Gold causal features (`causal_features/features`) | 48 | 1.496,29 MiB | 23.366.292 | 48 tuyến, mỗi tuyến một tệp |
| **Tổng `data/lakehouse/`** | **1.977** | **2.603,40 MiB** | **35.058.281** | Tổng các sản phẩm Parquet được liệt kê, không phải số quan sát GPS duy nhất |

Hai kho phục vụ cũng đã được tạo đầy đủ: `serving_bus_system.db` có kích thước 42,20 MiB với đúng 5 bảng, trong đó bảng `agg_segment_travel_times` chứa 169.830 dòng; `speed_view.db` có kích thước 24,56 MiB và `speed_batches` có 9.412 dòng tại thời điểm đọc. Đây là ảnh chụp của kho vận hành, có thể thay đổi theo thời gian.

### 6.1.2. Batch local và Spark/HDFS

Bảng dưới so sánh cùng một tập vào: tuyến `02`, hai ngày `2026-10-21` và `2026-10-22`, gồm 405 tệp JSONL (361.912.319 byte) với 863.684 dòng bus thô. Đây là toàn bộ bản chụp bus/incidents của hai ngày; pipeline lọc tuyến `02` trước khi chạy trọn chuỗi Silver → Gold baseline → features, không phải toàn bộ 43 ngày/48 tuyến.

| Hạng mục | Local | Docker Spark/HDFS |
|---|---|---|
| Thời gian tường | 61,5 s (gồm đồng bộ serving) | Spark 208,4 s (silver 170,8 + baseline 10,6 + features 16,1); upload HDFS 95,6 s và khởi động cụm 18,5 s tách riêng |
| Đầu ra | Silver 20.744; baseline 3.468; features 45.028 | Silver 20.744; baseline 3.468; features 45.028 |
| So khớp dữ liệu | — | 0 dòng lệch, 0 khóa trùng, max numeric delta 0,0 trên toàn bộ cột và khóa ổn định |
| Engine | `cpp_native` | `cpp_native` |

Hai mode cho cùng dữ liệu nghiệp vụ trên tập đo; thời gian local bao gồm serving còn thời gian Spark chỉ gồm ba stage, nên đây là hai biên đo khác nhau, không dùng để suy ra tốc độ nhanh hơn. Chi tiết lệnh và cấu hình: [run_summary.json](kiem-chung/revisions/R05/evidence/run_summary.json), [parity.json](kiem-chung/revisions/R05/evidence/parity.json).

### 6.1.3. Độ trễ API cục bộ

Đo tại biên `/api/station-eta` bằng TestClient/ASGI, upstream được thay bằng fixture cục bộ; 20 request làm nóng rồi 200 request tuần tự, cùng một ngữ cảnh tuyến/trạm và mô hình đã lưu:

| Phạm vi | Số request | Model / nonempty | P50 | P95 | First request | Khởi tạo service |
|---|---|---|---|---|---|---|
| Serial, CPU cục bộ | 200 | 200 / 200 | 10,91 ms | 13,44 ms | 18,64 ms | 1,57 s |

Cả 200 phản hồi đều có xe và dùng `ml_calibrated`, không có lỗi HTTP. Đây là đo in-process trên Windows 11, Python 3.14.2; không đại diện cho độ trễ mạng, tải đồng thời hay P95 production. Nguồn: [api_latency.json](kiem-chung/revisions/R04/evidence/api_latency.json).

### 6.1.4. Toàn vẹn lưu trữ và phục hồi

Bốn đối chiếu dưới đây tóm tắt hành vi quan sát được của các thành phần lưu trữ và phục vụ:

| Câu hỏi kiểm chứng | Phép đối chiếu hoặc kịch bản | Kết quả quan sát và ý nghĩa |
|---|---|---|
| Baseline lưu trữ có được giữ nguyên khi công bố sang Serving? | So khớp đa tập 169.830 hàng và 18 cột giữa Gold Parquet và SQLite, giữ cả bản ghi trùng | 0 hàng thiếu, 0 hàng thừa, nội dung trùng khớp. Bản baseline được bảo toàn qua bước công bố sang kho phục vụ. |
| Hai môi trường thực thi có tạo cùng dữ liệu nghiệp vụ? | Cùng tuyến 02, hai ngày; so toàn bộ cột và khóa ổn định của Silver 20.744, baseline 3.468, features 45.028 | 0 dòng lệch, 0 khóa trùng, max numeric delta 0,0. Local và Spark/HDFS tạo cùng dữ liệu nghiệp vụ trên tập đo, cho thấy lõi xử lý dùng chung giữ được nhất quán giữa hai môi trường. |
| Trạng thái vận tốc có được khôi phục qua replay và restart? | Nạp 5 lô, restart, thêm lô 6; thay DB có 7 lô kèm snapshot sự cố | Bootstrap đọc đủ 5 lô; restart chỉ nạp lô 6; DB mới đặt cursor về 7 và cập nhật snapshot sự cố; request đầu tiên sau replay có đặc trưng vận tốc 3 và 5 phút. Dịch vụ tiếp tục mạch quan sát qua restart và thay DB. |
| Dịch vụ phản ứng thế nào khi thiếu hoặc không đọc được speed view? | Khởi động khi speed view thiếu hoặc không đọc được; gọi health và station-eta | Health trả HTTP 200 với trạng thái `waiting_external`; station-eta trả HTTP 200. API vẫn phục vụ theo nhánh suy giảm thay vì lỗi dây chuyền. |

Hai môi trường dùng cùng lõi nên kết quả trên xác nhận tính nhất quán của việc triển khai, không phải kiểm định độc lập thuật toán; độ hữu ích dự báo được đo ở mục 6.2. Chi tiết sáu kịch bản fixture: [pytest XML](kiem-chung/revisions/R03/evidence/pytest-run-2.xml), [stdout](kiem-chung/revisions/R03/evidence/pytest-run-2.stdout.txt).

## 6.2. Đánh giá chất lượng dự báo ETA

### 6.2.1. Thiết lập đánh giá

Dữ liệu được chia theo mốc ngày cố định: cấu hình đặt giai đoạn fit baseline từ `2026-10-08` đến `2026-10-21`; manifest của mô hình ghi nhận `baseline_fit_end_date = 2026-10-21`, `from_day = 2026-10-22`, `to_day = 2026-11-19`. Train dùng `2026-10-22` đến `2026-11-12` với **14.260.253 mẫu**; Test dùng `2026-11-13` đến `2026-11-19` với **8.306.167 mẫu** trên 48 tuyến. Cửa sổ đặc trưng bắt đầu từ `fit_end + 1` nên không mẫu nào của giai đoạn fit rò vào tập huấn luyện, và mã hiện tại loại nhãn vắt qua ranh giới split. Tập test cũng được dùng theo dõi và chọn `best_iteration`, nên các chỉ số dưới đây là kết quả đánh giá đã ghi, chưa phải ước lượng trên một tập kiểm tra độc lập.

### 6.2.2. Kết quả tổng thể

| Chỉ số | Gold Baseline | causal_eta_v3 | Thay đổi |
|---|---|---|---|
| MAE | 179,72 s | 138,91 s | −40,81 s (−22,7%) |
| Median AE | 99,51 s | 80,76 s | −18,75 s |
| P90 AE | 425,57 s | 322,41 s | −103,16 s |
| Crossing-balanced MAE | 129,89 s | 100,32 s | −29,57 s |
| Bias | −58,29 s | −49,48 s | Thu hẹp 8,81 s |

Mô hình hiệu chỉnh giảm MAE khoảng 22,7% trên toàn bộ hơn 8,3 triệu mẫu test, đồng thời cải thiện cả phân vị đuôi (P90) lẫn chỉ số cân bằng theo lượt qua trạm. Chỉ số crossing-balanced gán trọng số như nhau cho từng nhóm `(tuyến, hành trình, trạm đích)`, không phải cho từng tuyến; việc chỉ số này cũng giảm cho thấy mức cải thiện vẫn xuất hiện khi mỗi lượt qua trạm được gán trọng số như nhau, không chứng minh loại bỏ ảnh hưởng của mật độ tuyến.

### 6.2.3. Phân rã theo chân trời, sự cố và tuyến

Theo số trạm phía trước:

| Chân trời | Baseline MAE | causal_eta_v3 MAE | Giảm |
|---|---|---|---|
| 1 trạm | 61,77 s | 44,44 s | −28,1% |
| 2–5 trạm | 93,11 s | 72,36 s | −22,3% |
| 6–15 trạm | 165,90 s | 132,96 s | −19,9% |
| 16+ trạm | 290,48 s | 217,86 s | −25,0% |

Theo nhóm tổng độ trễ sự cố phía trước:

| Nhóm | Baseline MAE | causal_eta_v3 MAE | Giảm |
|---|---|---|---|
| Nhóm còn lại (`inc_ahead_total_delay_sec` điền 0, không dương) | 116,11 s | 92,90 s | −20,0% |
| Nhóm dương (`inc_ahead_total_delay_sec > 0`) | 229,91 s | 175,22 s | −23,8% (−54,69 s) |

Trên tập đánh giá đã lưu, mức giảm MAE lớn hơn ở nhóm có tổng độ trễ sự cố phía trước dương. So sánh theo nhóm này chưa tách riêng được đóng góp của các đặc trưng sự cố; cần thí nghiệm loại bỏ nhóm đặc trưng để đánh giá đóng góp đó.

![Hình 5. MAE theo chân trời số trạm và theo nhóm tổng độ trễ sự cố phía trước dương/phần còn lại, Gold Baseline so với causal_eta_v3](hinh/fig_eta_horizon_incident.png)

Trong cửa sổ đánh giá hiện có, `causal_eta_v3` có MAE thấp hơn Gold Baseline ở cả **48/48 tuyến**. Ba tuyến có MAE mô hình thấp nhất là `BRT01` (87,87 s → 70,50 s), `56B` (101,54 s → 77,20 s) và `123` (111,00 s → 78,22 s). Bốn tuyến giảm MAE nhiều nhất theo số giây tuyệt đối là `61` (231,98 s → 156,24 s, −75,74 s), `39` (266,51 s → 197,52 s, −68,99 s), `E03` (223,29 s → 154,77 s, −68,52 s) và `48` (279,91 s → 211,93 s, −67,98 s); cả bốn đều có MAE baseline cao hơn mức trung bình toàn tập. Mô hình cộng phần dư dự đoán vào baseline, nên đây là mức cải thiện tuyệt đối quan sát trong tập đánh giá, chưa phải quy luật tổng quát cho mọi thời kỳ. Bảng đầy đủ 48 tuyến: [per_route.csv](kiem-chung/revisions/R03/evidence/per_route.csv).

![Hình 6. Mức giảm MAE theo từng tuyến, sắp xếp giảm dần và chia hai panel 24 tuyến](hinh/fig_eta_per_route_48.png)

### 6.2.4. Độ chính xác theo thời gian thực còn lại

Chi tiết lịch sử từ log chạy gốc ([ETA-03](kiem-chung/evidence/ETA-03.original-run-log.json)): MedAE trên tập con test 0–1200 giây, với các mốc xấp xỉ theo bin 30 giây.

![Hình 7. Sai số tuyệt đối trung vị tại ba bin thời gian còn lại: xấp xỉ 1, 5 và 10 phút (bin 30–60, 270–300 và 570–600 giây)](hinh/fig_eta_convergence_test.png)

| Mốc xấp xỉ | Khoảng bin | n | Baseline MedAE | causal_eta_v3 MedAE |
|---|---|---|---|---|
| 1 phút | 30–60 s | 123.053 | 47,3 s | 15,6 s |
| 5 phút | 270–300 s | 117.358 | 53,1 s | 39,1 s |
| 10 phút | 570–600 s | 108.252 | 67,3 s | 57,4 s |

Mô hình có MedAE thấp hơn baseline ở cả ba bin; khi gần trạm, MedAE là 15,6 giây so với 47,3 giây của baseline.

Đo bổ sung trên Gold hiện tại dùng toàn bộ test hiện có, nhóm theo `eta_seconds`; nhóm ngoài [0, 1200) giây được đếm riêng và không gộp vào bốn nhóm này.

| Nhóm thời gian thực còn lại | n | Baseline MAE | Model MAE |
|---|---|---|---|
| 0–120 s | 495.127 | 52,03 s | 25,39 s |
| 120–300 s | 722.250 | 59,96 s | 42,89 s |
| 300–600 s | 1.112.417 | 77,71 s | 63,36 s |
| 600–1200 s | 1.871.688 | 113,43 s | 96,37 s |

| Nhóm thời gian thực còn lại | Baseline ≤60 s | Model ≤60 s | Baseline ≤120 s | Model ≤120 s |
|---|---|---|---|---|
| 0–120 s | 60,40% | 91,97% | 95,11% | 99,29% |
| 120–300 s | 58,82% | 75,28% | 89,49% | 95,82% |
| 300–600 s | 49,95% | 59,10% | 80,02% | 86,93% |
| 600–1200 s | 37,29% | 42,10% | 64,97% | 71,28% |

Tổng test hiện tại là 8.380.786 hàng; 4.179.304 hàng nằm ngoài bốn nhóm và được loại khỏi bảng. Manifest lịch sử ghi 8.306.167 hàng test và các tệp đặc trưng gốc không còn hiện diện, nên đây là lần chạy bổ sung trên Gold hiện tại, không phải tái lập chính xác bảng cũ. Nguồn: [accuracy_by_time.json](kiem-chung/revisions/R04/evidence/accuracy_by_time.json), [CSV](kiem-chung/revisions/R04/evidence/accuracy_by_time.csv).

### 6.2.5. Ví dụ chuỗi thời gian cố định

![Hình 8. ETA cho một đích cố định theo thời gian quan sát: hai chuyến được chọn theo độ phủ thời gian, không theo sai số](hinh/fig_eta_examples.png)

Hai chuyến minh họa giữ cố định tuyến, xe và trạm đích; trục hoành là thời gian quan sát, ba đường là thời gian thực còn lại, ETA baseline và ETA mô hình. Chuyến thứ nhất trên tuyến `101A` (47 mốc, không có sự cố) và chuyến thứ hai trên tuyến `22A` (49 mốc, có sự cố) được chọn tự động theo độ phủ thời gian và số mốc, không dựa trên mức cải thiện. Hình minh họa hành vi trên hai chuỗi hợp lệ, không phải bằng chứng thống kê toàn cục; dữ liệu điểm được giữ cục bộ, định danh xe không hiển thị.

## 6.3. Thảo luận hạn chế và hướng cải thiện

### 6.3.1. Phương pháp đánh giá

Provenance ghi `no_valid = true`; cấu hình chạy có `early_stopped_on_test = true`, `best_iteration = 2995` (chỉ số bắt đầu từ 0) và lịch sử 3000 vòng. Tập test được dùng theo dõi/chọn iteration rồi cũng dùng tính chỉ số cuối, nên chưa phải ước lượng trên một tập kiểm tra độc lập; mức độ lạc quan chưa được định lượng. Cách khắc phục phù hợp là tách validation để chọn điểm dừng và chỉ dùng test một lần cho báo cáo cuối. Việc hash nguồn huấn luyện khác fitter hiện tại và thiếu liên kết đầu vào gốc với log là hạn chế về tái lập/tài liệu hóa, không phải bằng chứng các điểm đã ghi là sai.

### 6.3.2. Ý nghĩa của bias dưới mục tiêu L1

Mục tiêu đã lưu là `reg:absoluteerror`, tức hồi quy L1 [8]. Fitter dùng L1 trên phần dư với trọng số nghịch số quan sát theo hành trình/trạm đích, hướng tới trung vị có điều kiện theo trọng số huấn luyện; trong khi `bias` là trung bình cộng có dấu không trọng số của `prediction − eta_seconds`, nên không nhất thiết bằng 0; giá trị quan sát là −49,48 giây. Vì trung vị tối thiểu hóa sai số tuyệt đối kỳ vọng [9], một dự báo trung vị tốt vẫn có thể có bias âm nếu các hành trình chậm bất thường tạo đuôi phải dài, làm trung bình có điều kiện lớn hơn trung vị; lập luận này không cần giả định phân bố chuẩn, nhưng cũng không tự chứng minh dữ liệu hiện tại có dạng đó. Bias âm đơn thuần không chứng minh P50 bị hiệu chỉnh sai và không nên tự động cộng offset, vì việc đó có thể đẩy dự báo khỏi trung vị và làm tăng tổn thất tuyệt đối. Muốn kiểm tra riêng P50, nên xem tần suất dự báo thấp/cao so với thực tế.

### 6.3.3. Sai số ở chân trời xa

Ở chân trời 16+ trạm, MAE 217,86 giây thấp hơn khoảng 25% so với baseline 290,48 giây. Sai số khác 0 là bình thường khi giao thông, thời gian dừng và điều kiện tương lai khó dự đoán hơn; mức đủ dùng cần đánh giá theo yêu cầu sản phẩm, không đặt yêu cầu sai số bằng 0.

### 6.3.4. Phạm vi bằng chứng và việc tiếp theo

Các kiểm thử fixture tổng hợp đã xác nhận parity Batch/runtime, replay sau restart và graceful fallback; đo cục bộ in-process cho API đạt P50 10,91 ms và P95 13,44 ms với mô hình đã lưu. Báo cáo vẫn chưa đo độ trễ mạng, tải đồng thời và phục hồi trên môi trường sản xuất, cũng chưa liên kết đầy đủ provenance của lần chạy gốc. Ablation đặc trưng chỉ cần để tách đóng góp của một nhóm đặc trưng, không cần để thiết lập mức cải thiện tổng thể đã quan sát. Việc thiếu GPS hoặc sự cố TomTom là ràng buộc vận hành; mức suy giảm chất lượng cụ thể chưa được đo trong đánh giá này.

# Chương 7. Kết luận và đóng góp của nhóm

## 7.1. Tổng kết kiến trúc và kết quả

Báo cáo đã trình bày một hệ thống dự báo ETA xe buýt Hà Nội được tổ chức theo kiến trúc Lambda với ba lớp rõ ràng. **Batch Layer** thu dữ liệu thô thành lô JSONL, đẩy qua kho trung chuyển vào HDFS Bronze, rồi làm sạch, khử trùng, chiếu vị trí lên tim tuyến và tổng hợp thành Silver, Gold Baseline và Gold Features dưới dạng Parquet phân vùng. **Speed Layer** chạy nền theo chu kỳ 45 giây, duy trì lịch sử quan sát gần đây trong `speed_view.db` (SQLite WAL) để giảm cold-start khi web khởi động lại, với điều kiện speed view còn đủ quan sát hợp lệ trong TTL; trường hợp thiếu lịch sử vẫn dùng fallback. **Serving Layer** kết hợp baseline đã đồng bộ, mô hình hiệu chỉnh `causal_eta_v3`, lịch sử từ speed view và vị trí truy vấn trực tiếp để trả ETA trong thời gian tương tác.

Các đóng góp kỹ thuật cốt lõi gồm: một **Core SSOT** dùng chung cho môi trường cục bộ và cụm Spark nhằm hạn chế trôi lệch logic, với tương đương đầu ra cần được dẫn bằng kiểm tra parity trên cùng bộ đầu vào; **tăng tốc bằng kernel C++17 native** cho chiếu 1D Frenet/RouteHMM, tổng hợp baseline và trích đặc trưng, kèm bản Python dự phòng; **tách vòng đời Speed và Serving** qua hai kho SQLite riêng với cơ chế WAL một-ghi/nhiều-đọc; và một **hợp đồng chống rò rỉ thời gian** dựa trên phân chia mốc ngày, kiểm tra provenance và băm SHA-256 của từng tệp đặc trưng. Trên tập đánh giá được ghi trong manifest, vốn cũng được dùng theo dõi/chọn iteration, MAE giảm 22,7%; kết quả 48/48 tuyến và các nhóm chân trời/sự cố được dẫn tại mục 6.2 và chỉ trong cửa sổ đánh giá hiện có.

## 7.2. Phân công thực hiện

| Thành viên | Phân công trách nhiệm chính |
|---|---|
| Thành viên 1 | Thu thập dữ liệu và Batch Layer; thiết kế kho trung chuyển và HDFS Bronze |
| Thành viên 2 | Làm sạch và xây dựng Silver; chiếu 1D Frenet/RouteHMM và phân vùng Parquet |
| Thành viên 3 | Tổng hợp Gold Baseline, trích đặc trưng và hợp đồng chống rò rỉ thời gian |
| Thành viên 4 | Speed Layer và speed view; cơ chế SQLite WAL và replay cho Serving |
| Thành viên 5 | Serving Layer, chính sách ETA và đánh giá mô hình; hoàn thiện báo cáo |

## 7.3. Tài liệu tham khảo

1. Nathan Marz và James Warren. *Big Data: Principles and Best Practices of Scalable Realtime Data Systems*. Manning, 2015. https://www.manning.com/books/big-data (truy cập 2026-11-30).
2. Apache Software Foundation. *HDFS Architecture*, Apache Hadoop 3.3.6. https://hadoop.apache.org/docs/r3.3.6/hadoop-project-dist/hadoop-hdfs/HdfsDesign.html (truy cập 2026-11-30).
3. Apache Software Foundation. *Apache Spark Documentation*, phiên bản 3.5.4. https://github.com/apache/spark/blob/v3.5.4/docs/index.md (truy cập 2026-11-30).
4. Apache Software Foundation. *Apache Parquet Documentation*. https://parquet.apache.org/docs/ (truy cập 2026-11-30).
5. SQLite. *Write-Ahead Logging*. https://www.sqlite.org/wal.html (truy cập 2026-11-30).
6. Tianqi Chen và Carlos Guestrin. *XGBoost: A Scalable Tree Boosting System*. KDD 2016. https://arxiv.org/abs/1603.02754 (truy cập 2026-11-30).
7. TomTom. *Pricing*. https://docs.tomtom.com/pricing (truy cập 2026-11-30; mức miễn phí tháng cho Traffic Incidents API Details, 80 request/ngày là ngân sách nội bộ).
8. XGBoost. *Parameter Tuning — objective*. https://xgboost.readthedocs.io/en/stable/parameter.html (truy cập 2026-11-30).
9. StatProofBook. *The median minimizes expected absolute error*. https://statproofbook.github.io/P/med-mae.html (truy cập 2026-11-30).

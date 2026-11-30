# Chương 5. Serving Layer — kết hợp dữ liệu và trả dự báo ETA

Serving Layer là nhánh duy nhất chịu ràng buộc độ trễ tương tác người dùng: mỗi yêu cầu ETA phải được trả trong thời gian cảm nhận là tức thời, trong khi vẫn phải phản ánh vị trí mới nhất của đội xe và lịch sử vận tốc gần đây. Để làm được điều đó, lớp này không tự tính lại từ dữ liệu thô; nó đọc các sản phẩm đã chuẩn bị sẵn từ Batch, nạp mô hình hiệu chỉnh, phục hồi lịch sử quan sát từ Speed, và chỉ tự truy vấn trực tiếp phần vị trí cần cho câu trả lời.

## 5.1. Dữ liệu và trạng thái dùng khi phục vụ

**Nạp tĩnh từ SQLite phục vụ.** Nguồn tĩnh chính là `serving_bus_system.db` (42,20 MB), gồm đúng 5 bảng: ba bảng danh mục `canonical_route_master`, `canonical_shape_master`, `canonical_station_master`, bảng baseline đoạn `agg_segment_travel_times`, và bảng mốc thời gian `eta_baseline_manifest`. Lớp truy cập dữ liệu nạp danh mục tuyến/trạm và hình tuyến một lần để dựng các đối tượng hình học chiếu điểm; baseline được tra theo khóa `(tuyến, chiều, trạm nguồn, trạm đích, loại ngày, khung giờ)` để lấy các phân vị thời gian đi `p10/p50/p90` cùng độ lệch chuẩn. Vì baseline đã được Batch tổng hợp và đồng bộ nguyên tử sang đây, Serving chỉ việc tra cứu chỉ số chứ không tính toán thống kê.

**Nạp mô hình.** Bundle `causal_eta_v3` được nạp một lần khi khởi tạo dịch vụ từ `data/models/causal_eta_v3` (gồm `model.json` và `manifest.json`). Quá trình nạp kiểm tra tính khớp giữa ánh xạ `route_id` trong SQLite và `manifest.json`; nếu lệch, mô hình bị tắt thay vì trả kết quả sai ánh xạ tuyến. Trạng thái nguồn mô hình (`unavailable` hay `candidate_unverified`) được ghi lại để phục vụ chẩn đoán, và thứ tự 40 đặc trưng lấy từ manifest bảo đảm khớp thứ tự lúc huấn luyện.

**Trạng thái trong bộ nhớ.** Serving giữ nhiều cấu trúc trạng thái để tránh tính lại và để bám sát diễn biến của xe:

- **`RouteProjectionTracker`** theo dõi từng xe: chiếu vị trí mới lên hình tuyến, gán "thế hệ chiếu" cho mỗi lần quỹ đạo bị đặt lại (xe quay đầu, nhảy vị trí), và dọn cache liên quan khi thế hệ đổi. Cơ chế thế hệ này khiến trạng thái cũ của một chuyến đã kết thúc không rò rỉ sang chuyến mới.
- **`MacroSpeedTracker`** ước lượng vận tốc vĩ mô của xe từ chênh lệch quãng đường theo thời gian, phục vụ các đặc trưng vận tốc tổng hợp.
- **`CausalFeatures`** là bộ trích đặc trưng có trạng thái: với mỗi xe nó giữ bộ khớp quỹ đạo, số hiệu hành trình, các quan sát gần đây với cutoff khoảng 390 giây và trần 32 quan sát, cùng các cache theo tuyến cho hành lang trạm, hình tuyến, hồ sơ tuyến, ô baseline và tổng tiền tố. Nó cũng giữ snapshot đội xe (để tính tương quan xe dẫn trước/theo sau) và danh sách đoạn sự cố đang hiệu lực (để trích đặc trưng ùn tắc). Các bộ đệm theo tuyến và khóa theo tuyến giúp nhiều yêu cầu song song không tính trùng và không chặn lẫn nhau toàn cục. Một cổng thời gian `MAX_POSITION_AGE = 90 giây` loại các quan sát quá cũ, tránh dùng vị trí đã lỗi thời để trích đặc trưng.
- **`SpeedViewSyncer`** là cầu nối trạng thái từ Speed sang Serving: khi lớp phục vụ khởi động, nó **bootstrap** bằng cách replay lịch sử còn hạn trong `speed_view.db`, rồi chạy thread **replay tăng dần mỗi 2 giây** để nạp các lô quan sát mới theo số thứ tự tăng dần. Cơ chế này độc lập với truy vấn của người dùng, nên dù web vừa bật, trạng thái vận tốc 180/300 giây đã sẵn sàng.
- **Định danh vòng đời DB.** Syncer ghi nhớ `db_lifecycle_id` trong bảng `store_meta` của speed view; nếu định danh thay đổi (tệp DB bị thay thế) hoặc tệp bị đổi inode, nó đặt lại vị trí replay và dựng lại trạng thái thay vì tiếp tục đọc nhầm dữ liệu cũ.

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

Toàn bộ chuỗi này bảo đảm rằng khi dữ liệu không đủ tốt, hệ thống trả về một kết quả suy giảm có kiểm soát và minh bạch lý do, thay vì một con số ETA thiếu cơ sở.
# Chương 6. Kết quả triển khai và đánh giá

## 6.1. Quy mô lưu trữ và mức độ hoàn thiện hệ thống

Sau khi Batch Layer xử lý trọn giai đoạn lịch sử, kho dữ liệu cục bộ đạt quy mô sau (đo trực tiếp trên đĩa):

| Lớp sản phẩm | Số tệp Parquet | Dung lượng | Số bản ghi | Ghi chú |
|---|---|---|---|---|
| Silver telemetry (`route_projected_telemetry`) | 1.882 | 1.080,91 MB | 10.107.944 | 48 tuyến, phân vùng `route_code/dt`, từ `2026-10-08` đến `2026-11-19` |
| Silver incidents (`fact_route_tomtom_incidents`) | 46 | 23,91 MB | 1.414.215 | Phân vùng theo `route_code` |
| Gold baseline (`agg_segment_travel_times`) | 1 | 2,29 MB | 169.830 | Ô thời gian đi đoạn theo loại ngày/khung giờ |
| Gold causal features (`causal_features/features`) | 48 | 1.496,29 MB | 23.366.292 | 48 tuyến, mỗi tuyến một tệp |
| **Tổng `data/lakehouse/`** | **1.977** | **2.603,40 MB** | **35.058.281** | Toàn bộ lịch sử đã xử lý |

Hai kho phục vụ cũng đã được tạo đầy đủ: `serving_bus_system.db` nặng 42,20 MB với đúng 5 bảng, trong đó bảng `agg_segment_travel_times` chứa 169.830 dòng khớp tuyệt đối với Gold baseline; `speed_view.db` nặng 24,56 MB với 9.412 dòng trong `speed_batches`. Sự khớp số dòng giữa Gold baseline trên đĩa và bảng baseline trong SQLite phục vụ là bằng chứng cho thấy bước đồng bộ một chiều nguyên tử đã hoàn tất đúng. Cần nói rõ một cách trung thực rằng các phép đo hiệu năng thời gian chạy trên máy cục bộ và trên cụm Docker, cùng độ trễ API trực tuyến (p50/p95), được tách riêng để bổ sung khi cần; trọng tâm phần này là đánh giá trực tiếp trên kho dữ liệu thực và chất lượng mô hình sau làm sạch, không suy diễn các số đo hiệu năng chưa thực hiện.

## 6.2. Đánh giá chất lượng dự báo ETA (causal_eta_v3 so với Gold Baseline)

**Chia tập chống rò rỉ thời gian.** Dữ liệu được chia theo mốc ngày cố định: Fit Baseline dùng `2026-10-08` đến `2026-10-21`; Train dùng `2026-10-22` đến `2026-11-12` với **14.260.253 mẫu**; Test dùng `2026-11-13` đến `2026-11-19` với **8.306.167 mẫu** trên 48 tuyến. Cửa sổ đặc trưng bắt đầu từ `fit_end + 1` nên không mẫu nào của giai đoạn fit rò vào tập huấn luyện, và nhãn vắt qua ranh giới split đã bị loại bỏ.

**Chỉ số tổng thể (Baseline vs `causal_eta_v3`):**

| Chỉ số | Gold Baseline | causal_eta_v3 | Thay đổi |
|---|---|---|---|
| MAE | 179,72 s | 138,91 s | −40,81 s (−22,7%) |
| Median AE | 99,51 s | 80,76 s | −18,75 s |
| P90 AE | 425,57 s | 322,41 s | −103,16 s |
| Crossing-balanced MAE | 129,89 s | 100,32 s | −29,57 s |
| Bias | −58,29 s | −49,48 s | Thu hẹp 8,81 s |

Mô hình hiệu chỉnh giảm MAE khoảng 22,7% trên toàn bộ hơn 8,3 triệu mẫu test, đồng thời cải thiện cả phân vị đuôi (P90) lẫn chỉ số cân bằng theo lượt qua trạm. Việc chỉ số cân bằng theo crossing cũng giảm cho thấy mức cải thiện không đến từ chênh lệch mật độ mẫu giữa các tuyến.

**Theo chân trời số trạm phía trước:**

| Chân trời | Baseline MAE | causal_eta_v3 MAE | Giảm |
|---|---|---|---|
| 1 trạm | 61,77 s | 44,44 s | −28,1% |
| 2–5 trạm | 93,11 s | 72,36 s | −22,3% |
| 6–15 trạm | 165,90 s | 132,96 s | −19,9% |
| 16+ trạm | 290,48 s | 217,86 s | −25,0% |

**Theo trạng thái sự cố TomTom Incidents:**

| Trạng thái | Baseline MAE | causal_eta_v3 MAE | Giảm |
|---|---|---|---|
| Không có sự cố | 116,11 s | 92,90 s | −20,0% |
| Có sự cố | 229,91 s | 175,22 s | −23,8% (−54,69 s) |

Mức cải thiện lớn hơn khi có sự cố cho thấy mô hình khai thác tốt nhóm đặc trưng sự cố đã chiếu lên tim tuyến để hiệu chỉnh baseline, đúng với kỳ vọng thiết kế.

![Hình 5. MAE theo chân trời số trạm và theo trạng thái sự cố, Gold Baseline so với causal_eta_v3](hinh/fig_eta_horizon_incident.png)

**Tính ổn định trên toàn bộ 48 tuyến.** Trên cả **48/48 tuyến**, `causal_eta_v3` đều giảm sai số so với Gold Baseline — không có tuyến nào bị tệ đi. Nhóm tuyến có sai số tuyệt đối thấp nhất gồm các tuyến ngắn hoặc mật độ trạm dày như `BRT01` (87,87 s → 70,50 s), `56B` (101,54 s → 77,20 s), `123` (111,00 s → 78,22 s). Nhóm cải thiện mạnh nhất là các tuyến dài, biến động lớn như `61` (231,98 s → 156,24 s, −75,74 s), `39` (266,51 s → 197,52 s, −68,99 s), `E03` (223,29 s → 154,77 s, −68,52 s) và `48` (279,91 s → 211,93 s, −67,98 s). Mẫu hình này nhất quán với vai trò của mô hình: đó là bộ hiệu chỉnh phần dư, nên giá trị của nó thể hiện rõ nhất ở những tuyến mà baseline lịch sử còn thô.

![Hình 6. MAE theo từng tuyến, Gold Baseline so với causal_eta_v3 (48/48 tuyến đều giảm sai số)](hinh/fig_eta_per_route_48.png)

![Hình 7. Phổ hội tụ ETA trên toàn tập test và quỹ đạo 2 chuyến thực tế, Gold Baseline so với causal_eta_v3](hinh/fig_eta_convergence_test.png)

Để kiểm chứng trực tiếp năng lực hội tụ của mô hình thay vì chỉ dựa vào các chỉ số tổng hợp, nhóm chạy lại inference của `causal_eta_v3` trên **4.201.498 mẫu** thuộc tập test có thời gian thực còn lại trong khoảng 0–1200 giây, gom theo bin rộng 30 giây (đủ 40 bin). Kết quả cho thấy phổ dự báo thu hẹp mượt và bám sát đường thực tế khi xe tiến gần trạm: tại mốc ~600 giây, dải P10–P90 của `causal_eta_v3` rộng 230,5 giây với sai số trung vị 57,4 giây (Gold Baseline 67,3 giây); tại ~300 giây, dải còn 158,5 giây với sai số trung vị 39,1 giây (baseline 53,1 giây); tại ~60 giây, dải chỉ còn 67,6 giây với sai số trung vị 15,6 giây (baseline 47,3 giây). Đáng chú ý, sai số trung vị của mô hình giảm nhanh hơn baseline khi về gần trạm — dấu hiệu mô hình khai thác tốt thông tin vị trí và vận tốc ngay trước trạm. Về tính đơn điệu, trung vị ETA dự báo giảm ở **39/39 bước chuyển bin liên tiếp** khi thời gian thực còn lại giảm từ 1200 giây về 0 giây, tức phổ hội tụ không có bước nhảy ngược bất thường. Panel B minh họa hai quỹ đạo thật được chọn tự động từ tập test: chuyến trên tuyến 99 (xe `29B18873`, hành trình 4132, 149 điểm, không có sự cố) và chuyến trên tuyến 27 (xe `29B40073`, hành trình 7368, 208 điểm, có sự cố); cả hai đều trải gần 1300 giây và cho thấy đường dự báo giảm liên tục, mượt, bám sát đường thực tế trong suốt hành trình.

## 6.3. Thảo luận hạn chế và hướng cải thiện

Ở mức trung thực khoa học, kết quả trên còn ba điểm cần cải thiện rõ rệt:

1. **Cấu hình huấn luyện thiếu tập validation độc lập.** Lần huấn luyện hiện tại dùng `no_valid = true` và `early_stopped_on_test = true` với `best_iteration = 2995/3000`. Việc dừng sớm dựa trên chính tập test khiến điểm đánh giá có thể lạc quan hơn thực tế và không còn là một ước lượng hoàn toàn khách quan. Bản nâng cấp cần tách một tập validation riêng (ngoài train và test) để chọn điểm dừng, chỉ dùng test một lần cho báo cáo cuối.
2. **Thiên lệch âm và sai số ở chân trời xa.** Bias còn −49,48 giây, tức mô hình có xu hướng dự báo sớm hơn thực tế. Sai số cũng tăng nhanh ở chân trời `16+` trạm (MAE vẫn 217,86 giây), đặc biệt khi gặp ùn tắc kéo dài vượt khỏi khả năng biểu diễn của baseline và đặc trưng sự cố. Hướng cải thiện là hiệu chỉnh thiên lệch theo tuyến/chân trời và bổ sung đặc trưng phản ánh diễn biến ùn tắc theo thời gian dài hơn.
3. **Phụ thuộc hạn mức và độ ổn định nguồn.** Việc dùng sự cố TomTom Incidents trong hạn mức freemium (80 request/ngày, 2.500 request/tháng) giới hạn tần suất và độ phủ của tín hiệu sự cố; chất lượng ETA cũng phụ thuộc trực tiếp vào độ ổn định của nguồn GPS thượng nguồn. Khi nguồn GPS suy giảm hoặc hết hạn ngạch, chất lượng dự báo giảm theo, và hệ thống chỉ có thể suy giảm một cách có kiểm soát chứ không thể bù hoàn toàn.

# Chương 7. Kết luận và đóng góp của nhóm

## 7.1. Tổng kết kiến trúc và kết quả

Báo cáo đã trình bày một hệ thống dự báo ETA xe buýt Hà Nội được tổ chức theo kiến trúc Lambda với ba lớp rõ ràng. **Batch Layer** thu dữ liệu thô thành lô JSONL, đẩy qua kho trung chuyển vào HDFS Bronze, rồi làm sạch, khử trùng, chiếu vị trí lên tim tuyến và tổng hợp thành Silver, Gold Baseline và Gold Features dưới dạng Parquet phân vùng. **Speed Layer** chạy nền theo chu kỳ 45 giây, liên tục thu quan sát và ghi vào `speed_view.db` bằng SQLite chế độ WAL để không bao giờ để lớp phục vụ rơi vào trạng thái thiếu lịch sử vận tốc. **Serving Layer** kết hợp baseline đã đồng bộ, mô hình hiệu chỉnh `causal_eta_v3`, lịch sử từ speed view và vị trí truy vấn trực tiếp để trả ETA trong thời gian tương tác.

Các đóng góp kỹ thuật cốt lõi gồm: một **Core SSOT** dùng chung cho cả môi trường cục bộ lẫn cụm Spark, bảo đảm hai môi trường cho ra cùng kết quả thay vì trôi lệch theo thời gian; **tăng tốc bằng kernel C++17 native** cho các bước chiếu 1D Frenet/RouteHMM, tổng hợp baseline và trích đặc trưng, kèm bản Python dự phòng tương đương; **tách vòng đời Speed và Serving** qua hai kho SQLite riêng với cơ chế WAL một-ghi/nhiều-đọc, cho phép ghi nền và đọc phục vụ chạy song song không khóa lẫn nhau; và một **hợp đồng chống rò rỉ thời gian** dựa trên phân chia mốc ngày, kiểm tra provenance và băm SHA-256 của từng tệp đặc trưng. Về kết quả, mô hình hiệu chỉnh giảm **22,7% MAE** trên hơn 8,3 triệu mẫu test, với cả 48 tuyến đều cải thiện và sai số tại các chân trời xa và khi có sự cố đều giảm.

## 7.2. Đóng góp của các thành viên

| Thành viên | Đóng góp chính |
|---|---|
| [Thành viên 1] | Thu thập dữ liệu và Batch Layer; thiết kế kho trung chuyển và HDFS Bronze |
| [Thành viên 2] | Làm sạch và xây dựng Silver; chiếu 1D Frenet/RouteHMM và phân vùng Parquet |
| [Thành viên 3] | Tổng hợp Gold Baseline, trích đặc trưng và hợp đồng chống rò rỉ thời gian |
| [Thành viên 4] | Speed Layer và speed view; cơ chế SQLite WAL và replay cho Serving |
| [Thành viên 5] | Serving Layer, chính sách ETA và đánh giá mô hình; hoàn thiện báo cáo |

## 7.3. Tài liệu tham khảo

1. Nathan Marz và James Warren. *Big Data: Principles and Best Practices of Scalable Realtime Data Systems*. Manning, 2015.
2. Apache Software Foundation. *Apache Hadoop — HDFS Architecture*. Tài liệu chính thức, Apache Hadoop 3.3.6.
3. Apache Software Foundation. *Apache Spark 3.5 Documentation*. Tài liệu chính thức.
4. Apache Software Foundation. *Apache Parquet — Columnar Storage Format*. Tài liệu chính thức.
5. SQLite Consortium. *SQLite Write-Ahead Logging (WAL)*. Tài liệu chính thức.
6. Tianqi Chen và Carlos Guestrin. *XGBoost: A Scalable Tree Boosting System*. KDD 2016.
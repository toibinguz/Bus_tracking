# Chương 3. Batch Layer — lưu trữ và xử lý dữ liệu lịch sử

Batch Layer biến dữ liệu thô của nhiều ngày thành các sản phẩm tổng hợp phục vụ dự báo. Đặc trưng của lớp này là chấp nhận độ trễ phút đến giờ để đổi lấy ba tính chất: xử lý được khối lượng lớn, tính tái lập (chạy lại từ dữ liệu gốc cho ra cùng kết quả), và tính bất biến của sản phẩm (mỗi lần chạy tạo một phiên bản có định danh riêng, không ghi đè phiên bản cũ). Ba tính chất này là điều kiện để một mô hình đã huấn luyện luôn truy vết được đúng đầu vào đã sinh ra nó.

## 3.1. Thu thập, chuyển lô và lưu dữ liệu gốc

**Đóng lô tại nguồn.** Crawler thu dữ liệu theo nhịp cấu hình và đóng mỗi lượt thành một tệp JSONL theo ngày và theo loại. Với BusMap, chu kỳ quét chuẩn là 75 giây cho toàn mạng, nhưng để tránh dồn tải và giảm rủi ro bị giới hạn tần suất, mỗi lượt được chia thành các micro-batch 18 xe với khoảng nghỉ 0,40 giây giữa các micro-batch; mỗi phiên thu kéo dài 540 giây và dữ liệu được đẩy lên kho trung chuyển mỗi 600 giây. Với sự cố giao thông, chu kỳ thu là 750 giây trong hạn ngạch 80 request/ngày và 2.500 request/tháng của TomTom Incidents. Cách đóng lô theo micro-batch có hai lợi ích: tải gọi API được dàn đều thay vì bùng phát theo chu kỳ, và mỗi lô là một đơn vị vận chuyển đủ nhỏ để thử lại khi lỗi mà không phải chạy lại cả ngày.

**Đẩy lên kho trung chuyển.** Các lô được đẩy lên Hugging Face qua Commit API bằng thư viện chuẩn. Mỗi lần đẩy mã hóa nội dung tệp dạng base64 và gửi kèm bản ghi header mô tả lô. Kho trung chuyển đóng vai "hộp thư" giữa môi trường thu thập (chạy trên runner hoặc thiết bị biên) và môi trường xử lý (HDFS/Spark): nó không phải nơi phân tích mà là nơi bảo toàn nguyên vẹn lô thô để bước nhập có thể đọc lại nhiều lần. Cùng cơ chế này cũng đẩy một snapshot sự cố mới nhất sang phía Speed Layer mà không tốn thêm lời gọi TomTom.

**Nhập vào HDFS Bronze.** Bước nhập không tin tưởng tên tệp mà kiểm tra cấu trúc đường dẫn: phải có dạng `raw_data/<YYYY-MM-DD>/<category>/<*.jsonl>` với `category` thuộc {bus, incidents}, và `revision` phải là một commit 40 ký tự hex đã ghim. Từ nội dung lô, hệ thống tính `content_sha256`, rồi dựng định danh lô:

```
identity = {dataset, path, content_sha256}
batch_id = sha256(identity)
hdfs_raw_path = /bus-eta/v1/bronze/hf_raw/category=<category>/sha256=<content_sha256>/batch.jsonl
```

Đường dẫn Bronze được đặt theo **băm nội dung**, không theo thời gian hay theo tên tệp nguồn. Đây là bất biến chống trùng mạnh nhất: hai lần tải lên cùng nội dung, dù ở hai revision khác nhau, đều trỏ về cùng một đối tượng `batch.jsonl`. Mỗi revision vẫn được lưu riêng dưới `sources/<revision>.json` như một "lần quan sát" của cùng lô logic, nên không mất dấu vết nguồn trong khi vẫn khử trùng ở mức nội dung.

**Ghi bất biến và sổ nhận lô.** Lô thô được ghi bằng cơ chế "ghi tạm rồi đổi tên" (atomic write), sau đó được kiểm tra lại bằng cách đọc đối chiếu nội dung; nếu đối tượng đã tồn tại nhưng khác nội dung, hệ thống báo lỗi thay vì ghi đè. Trên HDFS, thao tác tải lên dùng tên tạm duy nhất rồi `mv`, tránh để lại tệp dở dang khi tiến trình bị ngắt. Mỗi lô đã nhận có một bản ghi sổ tại `/bus-eta/v1/_received/hf_batch/<batch_id>/manifest.json` cùng `revisions/<revision>.json`; nếu nhập lại cùng lô, hệ thống phát hiện "đã nhận" và bỏ qua (idempotent) thay vì tạo bản sao. Nhờ vậy, thao tác nhập có thể chạy lại nhiều lần sau sự cố mạng mà không làm hỏng trạng thái.

**Truy vết đầu vào.** Mỗi lần chạy Silver về sau đều mang theo danh sách `(batch_id, content_sha256)` của toàn bộ lô đầu vào, cùng `reference_sha256` của bộ danh mục và một `logic_version` băm từ mã nguồn và các ngưỡng cấu hình. Tổ hợp này tạo thành "dấu vân tay" của một lần xử lý: từ một sản phẩm Silver/Gold bất kỳ có thể truy ngược chính xác nó được sinh từ những lô nào, phiên bản logic nào, bộ tham số nào. Đây là nền tảng để tái lập và so sánh kết quả giữa các lần chạy.

## 3.2. Làm sạch và xây dựng dữ liệu hành trình Silver (Hình 2)

**Hình 2. Luồng xử lý trong Batch.**

```mermaid
flowchart TB
  B["HDFS Bronze (/bus-eta/v1/bronze/hf_raw)"] -->|"đọc lô theo batch_id"| V["Kiểm tra descriptor, sha256, revision"]
  V -->|"bus"| N["Chuẩn hóa bản tin (event_id, hai mốc thời gian)"]
  V -->|"incidents"| NI["Chuẩn hóa sự cố (canonical content hash)"]
  N --> D["Khử trùng theo event_id (merge_bus, giữ batch_ids)"]
  D --> S["Sắp xếp theo (route, vehicle, observed_ms, event_id)"]
  S --> G["Nhóm phiên xe (gap > 300s, không cắt nửa đêm)"]
  G --> P["Chiếu 1D Frenet / RouteHMM (cpp_project_route_full)"]
  P --> F["Lọc ngưỡng: 35m cross-track, 20m jitter, 80 km/h, 800m terminal"]
  F --> Q["Parquet route_code={code}/dt={YYYY-MM-DD}/"]
  NI --> C["Chiếu sự cố lên tim tuyến"]
  C --> R["fact_route_tomtom_incidents (route_code=...)"]
  Q --> OUT["Silver snapshot bất biến (snapshot_id)"]
  R --> OUT
```

**Chuẩn hóa và hai mốc thời gian.** Mỗi dòng bus thô được kiểm tra: trường `provenance` phải là `observed`; `route_id` và `vehicle_id` phải là số nguyên dương; `route_id` phải ánh xạ được sang mã tuyến qua bộ danh mục; `device_update_time` và `crawled_at` phải là chuỗi thời gian có múi giờ; tọa độ phải hữu hạn và nằm trong miền hợp lệ. Bản ghi đạt yêu cầu được gán một `event_id` sinh từ nguồn, tuyến, xe, mốc quan sát và tọa độ. Hệ thống giữ song song hai mốc: `observed_ms` (thời gian thiết bị) dùng cho mọi phép tính động học, và `captured_ms` (thời gian thu nhận) dùng cho khử trùng và xử lý trễ. Việc tách bạch này là bất biến: nếu trộn hai mốc, một lô lên trễ sẽ làm sai lệch vận tốc và thời điểm qua trạm.

**Khử trùng có tính tất định.** Hai bản ghi trùng `event_id` được hợp nhất bằng cách chọn bản ghi nhỏ nhất theo khóa `(captured_ms, raw_json, batch_id)` và hợp nhất danh sách `batch_ids`. Cách chọn này bảo đảm kết quả không phụ thuộc thứ tự các lô được xử lý: dù Spark phân phối lô theo cách nào, bản ghi sống sót vẫn xác định, còn nguồn gốc của mọi bản sao vẫn được lưu trong `batch_ids`. Đây là điều kiện để kết quả local và kết quả Spark trùng khớp tuyệt đối.

**Sắp xếp và nhóm phiên.** Sau khử trùng, dữ liệu được sắp xếp theo `(route_id, vehicle_id, observed_ms, event_id)`. Trên Spark, bước này dùng `reduceByKey` rồi `repartitionAndSortWithinPartitions` với khóa dẫn xuất từ cặp tuyến–xe, để mọi quan sát của một xe nằm gọn trong một partition và đến theo thứ tự thời gian. Trên máy cục bộ, một bảng SQLite trung gian (chế độ `temp_store=FILE`) thực hiện sắp xếp ngoài bộ nhớ. Việc nhóm thành "phiên xe" (hành trình) chỉ cắt khi khoảng cách giữa hai quan sát vượt ngưỡng liên tục 300 giây; đặc biệt, phiên **không** bị cắt tại nửa đêm, vì một chuyến xe có thể băng qua mốc ngày. Mỗi phiên có trần 20.000 sự kiện để chặn trường hợp dữ liệu lỗi tạo chuỗi vô hạn.

**Chiếu 1D Frenet và RouteHMM.** Mỗi quan sát hai chiều được chiếu lên hình tuyến để thu tọa độ một chiều `s_bus_m` (khoảng cách tích lũy dọc tim tuyến) và độ lệch ngang `cross_track_m`. Bộ chiếu dùng mô hình HMM trên hành lang tuyến: xác suất phát (emission) phạt theo bình phương độ lệch ngang và thưởng theo độ khớp hướng di chuyển; chuyển trạng thái bị chặn nếu vận tốc suy ra vượt trần vật lý. Các ngưỡng lấy trực tiếp từ cấu hình:

| Ngưỡng | Giá trị | Vai trò |
|---|---|---|
| `MAX_CORRIDOR_CROSS_TRACK_M` | 35 m | Độ lệch ngang tối đa còn được coi là thuộc hành lang |
| `MAX_GPS_BACKWARD_JITTER_M` | 20 m | Dung sai giật lùi tại chỗ khi xe dừng |
| `GPS_DRIFT_MAX_SPEED_KMPH` / `FRENET_MAX_SPEED_MPS` | 80 km/h ≈ 22,22 m/s | Trần vận tốc vật lý, chặn bước nhảy phi lý |
| `BATCH_HMM_HORIZON_SEC` / `MAX_CONTINUOUS_GAP_SEC` | 300 s | Cửa sổ HMM và ngưỡng cắt phiên |
| `TERMINAL_RESET_ZONE_M` | 800 m | Vùng đầu/cuối bến cho phép quay đầu mở phiên mới |

Khi một quan sát lùi vượt dung sai 20 mét trong vùng 800 mét cuối tuyến, HMM hiểu là xe quay đầu tại bến và mở chuyến mới thay vì coi là nhiễu. Trên đường đi, bước tiến bị giới hạn bởi `dt × FRENET_MAX_SPEED_MPS` cộng biên sai số, nên một điểm GPS nhảy xa trong thời gian ngắn bị loại thay vì kéo lệch quỹ đạo. Phần chiếu được tăng tốc bằng kernel C++17 `cpp_project_route_full`; khi thư viện native không nạp được, pipeline tự rơi về bản Python tương đương để bảo đảm luôn chạy được.

**Phân vùng và phân phối.** Silver được ghi thành Parquet theo phân vùng `route_code=<code>/dt=<YYYY-MM-DD>/*.parquet`. Cách phân vùng này biến nhu cầu "chọn cột, chọn phạm vi" thành thao tác cắt partition: bước Baseline chỉ đọc các ngày trong cửa sổ fit, bước Features chỉ đọc các ngày trong cửa sổ đặc trưng, và cả hai chỉ đọc những cột cần thiết. Trên Spark, dữ liệu được `repartition` theo `(route_code, dt)` trước khi ghi, nên mỗi file phục vụ một cặp tuyến–ngày và có thể được xử lý độc lập. Trên máy cục bộ, ghi Parquet dùng phân vùng hive tương ứng, với các lô ghi theo cây thư mục giống hệt để hai adapter cho ra cùng bố cục.

**Nhánh sự cố.** Sự cố không đi qua bộ chiếu GPS mà được chuẩn hóa theo băm nội dung chuẩn tắc, khử trùng theo `(raw_json, batch_id)`, rồi chiếu lên tim tuyến thành các khoảng dọc tuyến có thời lượng trễ và thời điểm hết hạn. Kết quả là bảng `fact_route_tomtom_incidents` phân vùng theo `route_code`, được bước Features dùng lại. Nhờ vậy, cùng một sự cố hiển thị trong nhiều lần thu liên tiếp chỉ tạo một quan sát logic, còn lịch sử các lần thu vẫn được bảo toàn để tính thời điểm hết hạn chính xác.

**Bất biến kiểm đếm.** Trước khi công bố, hệ thống kiểm tra cân bằng số dòng: `raw = accepted + rejected + duplicates`, và số dòng Parquet phải khớp số sự kiện được chấp nhận. Nếu lệch, snapshot không được công bố. Bản thân snapshot có `snapshot_id` là băm của tổ hợp (danh sách lô, băm reference, băm mã nguồn, bộ chính sách, phiên bản logic); nếu cùng tổ hợp đã công bố, lần chạy sau trả về kết quả cũ (no-op) thay vì tạo bản trùng. Đây là cơ chế để "chạy lại" là an toàn và có thể so sánh.

## 3.3. Tổng hợp Gold và chuẩn bị dữ liệu dự báo

**Nội suy lượt qua trạm.** Từ các quan sát đã chiếu, hệ thống suy ra thời điểm xe vượt từng trạm bằng nội suy giữa hai bản tin kẹp quanh vị trí trạm. Một cặp chỉ được chấp nhận khi thỏa đồng thời: khoảng thời gian `0 < Δt ≤ 150 s` và khoảng cách `0 < Δs ≤ 1000 m` (với hệ số nới 1,35 cho đoạn trạm dài). Hai điều kiện này loại các phép nội suy quá xa hoặc quá lâu, vốn dễ sinh thời điểm qua trạm ảo. Chỉ các mẫu nằm trong cửa sổ fit Baseline mới được dùng để tổng hợp; dữ liệu sau mốc fit bị loại khỏi bước này.

**Tổng hợp `agg_segment_travel_times`.** Mỗi mẫu là thời gian đi của một đoạn giữa hai trạm kề, gắn với loại ngày (thường/Thứ Bảy/Chủ Nhật) và khung giờ (17 khung từ 05 đến 21). Bảng Gold Baseline có khóa `(route_code, direction, from_station_order, to_station_order, day_type, hour_slot)` và các cột thống kê: số mẫu, phân hạng chất lượng, phân vị 10/50/90, trung bình và độ lệch chuẩn, cùng độ dài đoạn. Việc tổng hợp theo loại ngày và khung giờ cho phép baseline phản ánh nhịp giao thông khác nhau giữa ngày thường và cuối tuần, thay vì một con số trung bình phẳng cho cả tuần.

**Phân tầng và fallback.** Độ tin cậy của mỗi ô baseline được mã hóa bằng `quality_tier` theo một chuỗi fallback có thứ tự:

- **Tier 0:** đủ mẫu trực tiếp — ngưỡng 10 mẫu cho ngày thường, 5 mẫu cho cuối tuần.
- **Cửa sổ trượt 3 giờ:** với Thứ Bảy/Chủ Nhật, nếu số mẫu trực tiếp dưới 8, hệ thống gộp thêm hai khung giờ kề `[h-1, h, h+1]` cùng loại ngày để tăng độ phủ.
- **Tier 1:** mẫu thưa trực tiếp (từ 3 mẫu đến dưới ngưỡng Tier 0).
- **Tier 2:** fallback sang khung giờ kề, sang toàn bộ loại ngày, hoặc sang toàn bộ đoạn.
- **Tier 3:** không đủ dữ liệu; Serving phải dùng tốc độ đô thị mặc định.

Chuỗi fallback này là đánh đổi có ý thức giữa độ phủ và độ chính xác: thà trả một baseline kém chính xác nhưng có thật, kèm nhãn chất lượng để mô hình biết mức tin cậy, còn hơn bỏ trống ô và buộc Serving phải đoán. Phần tổng hợp được tăng tốc bằng kernel C++17 `cpp_build_route_baseline`; bản Python dùng cùng hàm SSOT để bảo đảm hai engine cho ra cùng kết quả.

**Trích 40 đặc trưng và nhãn.** Bước Features dựng cho mỗi thời điểm dự báo một vector 40 đặc trưng, gồm các nhóm: vị trí và tiến trình dọc tuyến; ngữ cảnh thời gian (loại ngày, giờ, sin/cos thời gian); thống kê baseline của đoạn và của tuyến; vận tốc ego trong cửa sổ 3 phút và 5 phút; tương quan với xe dẫn trước/theo sau và mật độ xe trên tuyến; và các đặc trưng sự cố đã chiếu lên tuyến (tổng trễ phía trước, khoảng cách tới sự cố gần nhất, chiều dài ùn tắc, độ cũ thông tin). Mỗi mẫu gắn nhãn là ETA thực tế tới trạm đích; mô hình học phần dư `residual = eta_seconds − baseline_p50`, nên baseline vẫn là mốc nền và mô hình chỉ hiệu chỉnh phần lệch. Việc trích mẫu được tăng tốc bằng `cpp_extract_route_causal_features`.

**Hợp đồng chống rò rỉ thời gian.** Đây là phần kiểm soát chặt nhất của Batch Layer, vì rò rỉ thời gian sẽ khiến mô hình đạt điểm cao giả tạo trên giấy nhưng vô dụng khi chạy thật. Hợp đồng gồm bốn lớp:

1. **Phân chia theo mốc ngày cố định.** Fit Baseline chỉ dùng `2026-10-08` đến `2026-10-21`; Train dùng `2026-10-22` đến `2026-11-12`; Test dùng `2026-11-13` đến `2026-11-19`. Cửa sổ đặc trưng bắt đầu từ ngày `fit_end + 1`, tức `2026-10-22`, nên không có mẫu đặc trưng nào rơi vào giai đoạn fit baseline.
2. **Chặn theo thời điểm dự báo.** Mỗi mẫu chỉ dùng thông tin có trước `as_of`; baseline tra cứu bị cắt bởi `baseline_cutoff_epoch = fit_end + 1 ngày`. Kernel từ chối chạy nếu gặp quan sát trước mốc cắt hoặc đi ngược thứ tự thời gian, báo lỗi "Silver partition timestamps overlap baseline fitting or arrive out of order".
3. **Nhãn không vắt qua ranh giới split.** Một mẫu bị loại nếu lượt qua trạm dùng làm nhãn rơi sang split khác với thời điểm dự báo; nhờ vậy nhãn của tập Train không bao giờ "nhìn thấy" dữ liệu của tập Test.
4. **Kiểm chứng provenance và băm tệp.** Trước khi huấn luyện một mô hình mới, hệ thống yêu cầu `feature_store_manifest.json` ghi rõ `baseline_fit_end_date` nhỏ hơn mốc validation, liệt kê đầy đủ mọi tệp Parquet và kèm SHA-256 của từng tệp. Nếu thiếu tệp, thiếu băm, băm sai, hoặc đường dẫn thoát khỏi thư mục gốc, quá trình huấn luyện bị chặn. Đây là lớp phòng thủ chống việc trộn nhầm đầu vào giữa các lần build.

**Đồng bộ một chiều sang SQLite phục vụ.** Gold Baseline được chuyển sang `serving_bus_system.db` theo nguyên tắc một chiều và nguyên tử. Bước đồng bộ tạo một cơ sở dữ liệu tạm, sao chép ba bảng danh mục tĩnh, nạp bảng baseline đoạn và bảng manifest mốc thời gian, chạy `VACUUM`, rồi thay thế tệp đích bằng một thao tác đổi tên. Trước khi thay thế, nó kiểm tra tập bảng tạo ra khớp **chính xác** danh sách 5 bảng cho phép; nếu thừa hay thiếu bảng, quá trình hỏng và tệp cũ được giữ nguyên. Cách làm này bảo đảm Serving không bao giờ đọc phải một cơ sở dữ liệu nửa vời:

| Bảng | Vai trò |
|---|---|
| `canonical_route_master` | Danh mục tuyến |
| `canonical_shape_master` | Hình tuyến và khoảng cách tích lũy |
| `canonical_station_master` | Danh mục trạm theo tuyến/chiều |
| `agg_segment_travel_times` | Baseline thời gian đi từng đoạn theo loại ngày/khung giờ |
| `eta_baseline_manifest` | Mốc fit/train/test, nguồn, snapshot/build id |

**Nạp mô hình.** Serving nạp bundle `causal_eta_v3` từ `data/models/causal_eta_v3` (gồm `model.json` và `manifest.json`). Manifest khóa thứ tự 40 đặc trưng và miền giá trị các biến phân loại, nên thứ tự đặc trưng lúc phục vụ luôn khớp lúc huấn luyện. Mô hình dự báo phần dư rồi cộng lại vào baseline; nếu mô hình không khả dụng, tuyến lạ hoặc mẫu rơi vào trạng thái cold-start, Serving tự rơi về baseline và ghi rõ lý do fallback.

## 3.4. Triển khai local và Docker/HDFS

**Kiến trúc Core SSOT + adapter mỏng.** Toàn bộ logic nghiệp vụ của Batch nằm trong một lõi dùng chung: đặc tả pipeline và thứ tự stage, lược đồ cột, chuẩn hóa và chiếu Silver, tổng hợp baseline, trích đặc trưng. Lõi này chỉ gồm hàm thuần trên dữ liệu, không biết mình đang chạy trên đĩa cục bộ hay trên cụm. Hai adapter I/O mỏng bọc lấy lõi: một adapter cục bộ đọc/ghi tệp bằng Arrow/SQLite và chạy song song bằng thread pool; một adapter Spark điều phối các job Spark và ghim snapshot/build id giữa các stage. Các script dòng lệnh chỉ là vỏ mỏng gọi `main()` của job tương ứng.

Lý do tách tuyệt đối logic khỏi lớp phân phối là **chống lệch kết quả**. Nếu viết riêng một bản Python cho máy và một bản Spark cho cụm, hai bản sẽ trôi khỏi nhau theo thời gian ở những chỗ nhỏ như thứ tự sắp xếp, cách chọn bản ghi trùng, hay cách làm tròn. Ở đây cả hai adapter gọi cùng hàm chuẩn hóa, cùng hàm khử trùng, cùng hàm tính baseline; khác biệt chỉ còn ở nơi dữ liệu được đọc/ghi và cách công việc được chia. Mỗi snapshot còn mang `logic_version` băm từ mã nguồn và bộ ngưỡng, nên nếu logic đổi, snapshot đổi định danh và không thể trộn nhầm với kết quả cũ.

**Hai môi trường, một hợp đồng.** Môi trường cục bộ tạo các build bất biến dưới `data/lakehouse/<product>/builds/<uuid>`, giới hạn số worker theo RAM/CPU khả dụng và kiểm tra áp lực bộ nhớ trong lúc chạy. Môi trường cụm dùng HDFS làm kho và Spark làm engine; adapter Spark đọc manifest của stage trước qua WebHDFS và kiểm tra `snapshot_id` khớp trước khi chạy stage sau, nên chuỗi stage không thể lặng lẽ trộn hai phiên bản. Cả hai môi trường cùng tuân theo một hợp đồng: cùng phân vùng `route_code/dt`, cùng bộ cột, cùng quy tắc kiểm đếm dòng, cùng điều kiện công bố snapshot.

**Hình 2b. Sơ đồ triển khai cụm Docker.**

```mermaid
flowchart TB
  CLI["Thin CLI wrapper (hdfs_build_*)"] -->|"spark-submit"| SM
  subgraph NET["Mạng nội bộ hdfs-private (internal) - mọi cổng :9870 và :8080/:7077 chỉ tồn tại trong mạng này"]
    SM["Spark Master 3.5.4 :8080/:7077 · 1024MB"]
    NN["NameNode Hadoop 3.3.6 :9870 · 768MB"]
    DN1["DataNode-1 3.3.6 · 512MB"]
    DN2["DataNode-2 3.3.6 · 512MB"]
    SW1["Spark Worker-1 3.5.4 · 1152MB"]
    SW2["Spark Worker-2 3.5.4 · 1152MB"]
    NN --- DN1
    NN --- DN2
    SM --- SW1
    SM --- SW2
  end
  NAT["libbus_native_core.so (build g++)"] --> SW1
  NAT --> SW2
  SW1 -->|"WebHDFS"| NN
  SW2 -->|"WebHDFS"| NN
```

Cụm gồm một NameNode và hai DataNode chạy Hadoop 3.3.6, cùng một Spark Master và hai Spark Worker chạy Spark 3.5.4. Giới hạn bộ nhớ được đặt theo vai trò: NameNode 768 MB, mỗi DataNode 512 MB, Spark Master 1024 MB, mỗi Worker 1152 MB. Mạng `hdfs-private` là mạng nội bộ, không mở cổng HDFS ra ngoài; thao tác đọc/ghi HDFS từ máy chủ đi qua lệnh `hdfs dfs` trong container NameNode, nhờ đó giữ được ranh giới bảo mật mà không phải mở thêm cổng. Image Spark được build nhiều tầng: tầng builder cài `g++`, biên dịch các tệp C++ thành `libbus_native_core.so`, rồi tầng chạy sao chép thư viện native và cài các phụ thuộc Python cần thiết. Nhờ vậy, job Spark trên cụm dùng đúng kernel native như khi chạy cục bộ.

**Đánh đổi triển khai.** Chạy cục bộ cho vòng lặp phát triển nhanh và dễ gỡ lỗi, nhưng bị chặn bởi RAM/đĩa và không mô phỏng được phân phối thật. Chạy trên cụm mở rộng được quy mô nhưng trả giá bằng độ trễ khởi động JVM, chi phí tuần tự hóa và việc phải quản lý vòng đời container. Quyết định ở đây là giữ **cùng một lõi logic** cho cả hai, để kết quả đo trên cụm và trên máy có thể so sánh trực tiếp; sự khác biệt về thời gian chạy phản ánh hạ tầng, không phản ánh sai khác nghiệp vụ.
# Chương 4. Speed Layer — duy trì lịch sử quan sát gần thời điểm thực

## 4.1. Vai trò đối với đặc trưng vận tốc

Mô hình ETA cần biết xe đang chạy nhanh hay chậm, và vận tốc tức thời của một điểm GPS đơn lẻ là một đại lượng quá nhiễu để dùng trực tiếp: sai số GPS, xe dừng đèn đỏ, hay một cú nhảy tọa độ đều có thể làm vận tốc dao động mạnh. Vì vậy mô hình dùng vận tốc trung bình trong hai cửa sổ trượt: **180 giây** (`ego_speed_avg_3min_kmh`) và **300 giây** (`ego_speed_avg_5min_kmh`). Hai cửa sổ này làm mượt nhiễu ngắn hạn nhưng vẫn phản ánh được thay đổi trạng thái giao thông trong vài phút gần nhất.

Vấn đề nảy sinh khi lớp phục vụ khởi động giữa chừng. Nếu web vừa bật mà trong bộ nhớ chưa có quan sát nào, hệ thống không thể tính vận tốc 180 giây hay 300 giây, dẫn tới **cold-start**: các đặc trưng vận tốc bị thiếu hoặc bằng rỗng, mô hình phải fallback về baseline và chất lượng dự báo giảm trong vài phút đầu. Nếu chỉ dựa vào các yêu cầu của người dùng để tích lũy quan sát, thì mỗi lần web mở lại là một lần cold-start, và những tuyến ít người xem sẽ gần như không bao giờ đủ lịch sử.

Speed Layer ra đời để phá vòng lặp đó. Nó chạy nền độc lập với người dùng, liên tục thu vị trí và ghi lịch sử quan sát xuống một kho riêng. Khi lớp phục vụ khởi động, nó chỉ cần đọc lại kho này để dựng tức thời trạng thái vận tốc, không phải chờ tích lũy lại từ đầu. Nói cách khác, Speed Layer biến "lịch sử quan sát" từ thứ phụ thuộc vào phiên người dùng thành một tài nguyên nền có sẵn.

Việc chọn chu kỳ nền **45 giây** là một đánh đổi định lượng. Trong 180 giây, nhịp 45 giây cho khoảng 4 mẫu; trong 300 giây, cho khoảng 6–7 mẫu — đủ để ước lượng vận tốc trung bình ổn định mà không cần tần suất quá dày. Nếu quét dày hơn, tải gọi API và nguy cơ bị giới hạn tần suất tăng mà độ chính xác vận tốc hầu như không cải thiện. Nếu quét thưa hơn, cửa sổ 180 giây có thể chỉ còn 2–3 mẫu và trở nên nhạy nhiễu. Speed Layer chỉ hoạt động trong khung `04:45–22:30` (sớm hơn và muộn hơn khung vận hành xe buýt một chút để có dữ liệu đệm ở hai đầu); ngoài khung giờ này worker ngủ theo từng chu kỳ ngắn để không tiêu tốn tài nguyên vô ích.

Cần phân biệt ba thang thời gian khác nhau, vì chúng dễ bị nhầm:

- **Cửa sổ đặc trưng 180 giây / 300 giây**: khoảng thời gian dùng để tính vận tốc trung bình cho mô hình.
- **Thời gian sống của speed view 3600 giây**: khoảng thời gian dữ liệu quan sát được giữ lại trong kho để phục vụ replay; dài hơn nhiều so với cửa sổ đặc trưng để bảo đảm luôn có đủ lịch sử kể cả khi lớp phục vụ khởi động trễ.
- **Ngưỡng "stale" của heartbeat 120 giây**: khoảng thời gian không có nhịp tim thì coi như worker nền đã chết hoặc treo, dùng cho giám sát chứ không dùng cho tính toán đặc trưng.

## 4.2. Thu dữ liệu và duy trì speed view (Hình 3)

**Hình 3. Luồng dữ liệu Speed.**

```mermaid
flowchart TB
  B["BusMap route_query (48 tuyến × 2 chiều)"] -->|"mỗi 45s"| W["SpeedLayerPoller.run_once"]
  T["TimBus gap-fill (2 worker, anchors[:1])"] -->|"xe trễ ≥ 60s hoặc mất giữa tuyến"| W
  I["TomTom Incidents snapshot (từ HF, mỗi 120s)"] -->|"ingest_live_incidents"| W
  W -->|"append_busmap_batch"| SB["speed_batches (kind=busmap_route)"]
  W -->|"append_timbus_hit"| SB
  W -->|"save_incidents"| LI["live_incidents_snapshot"]
  W -->|"save_health"| PH["poller_health"]
  W -->|"prune_expired TTL 3600s"| SB
  M["store_meta (db_lifecycle_id)"] --- SV["speed_view.db (SQLite WAL)"]
  SB --- SV
  LI --- SV
  PH --- SV
  SV -->|"replay tăng dần theo seq"| SRV["Serving Layer (read-only)"]
```

**Một chu kỳ quét.** Mỗi vòng, worker lấy danh sách tuyến cần theo dõi, quét cả hai chiều của từng tuyến qua BusMap, chuẩn hóa và chiếu vị trí, rồi ghi các lô quan sát vào speed view. Với mỗi tuyến, worker còn xác định các trường hợp cần bổ sung bằng TimBus: xe có dữ liệu BusMap cũ hơn 60 giây, hoặc xe biến mất khỏi tuyến so với vòng trước nhưng chưa gần bến. Các trường hợp này được xếp theo độ trễ giảm dần và trám bằng một nhóm hai worker TimBus, có độ trễ dàn đều giữa các lời gọi để không bùng phát tải. Worker bỏ qua những xe vừa được chính nó cập nhật TimBus gần đây (trong vòng một chu kỳ), tránh gọi lại vô ích.

**Phân loại và cooldown.** Kết quả trám được phân vào bốn trạng thái: phục hồi được vị trí sống, xe đỗ tại bến/kho, xe nằm trong khoảng trống giữa tuyến, và lỗi upstream. Mỗi trạng thái có chính sách chờ riêng để không lặp lại lời gọi một cách vô nghĩa: xe đỗ bến chờ 180 giây, khoảng trống giữa tuyến chờ 45 giây. Một cầu dao (circuit breaker) mở 90 giây sau ba lỗi liên tiếp để bảo vệ nguồn dữ liệu khi upstream gặp sự cố. Sự cố giao thông không gọi trực tiếp TomTom trong chu kỳ speed; thay vào đó worker đọc snapshot sự cố mới nhất từ kho trung chuyển mỗi 120 giây, nên không tiêu tốn thêm hạn ngạch API.

**Bốn bảng của speed view.** `speed_view.db` là một SQLite nhỏ gọn, tách biệt hoàn toàn khỏi `serving_bus_system.db`:

| Bảng | Khóa / cột chính | Vai trò |
|---|---|---|
| `speed_batches` | `seq` tự tăng, `writer_session_id`, `kind`, `route_id`, `dir_int`, `observed_epoch`, `payload_json`, `created_at` | Nhật ký quan sát tuần tự; mỗi dòng là một lô BusMap hoặc một lần trám TimBus. `seq` cho phép đọc tăng dần. |
| `live_incidents_snapshot` | khóa đơn `singleton_id = 1`, `payload_json`, `fetched_at`, `updated_epoch` | Snapshot sự cố mới nhất, ghi đè tại chỗ. |
| `poller_health` | khóa đơn `singleton_id = 1`, `writer_session_id`, `pid`, `heartbeat_epoch`, `snapshot_json` | Nhịp tim và trạng thái sức khỏe của worker nền. |
| `store_meta` | khóa đơn `singleton_id = 1`, `db_lifecycle_id`, `created_at` | Định danh vòng đời của tệp DB, dùng phát hiện DB bị thay thế. |

**SQLite WAL và phân quyền đọc/ghi.** Speed worker mở kết nối ở chế độ ghi và cấu hình: `journal_mode = WAL`, `synchronous = NORMAL`, `busy_timeout = 3000`, `temp_store = MEMORY`. Chế độ WAL cho phép một tiến trình ghi trong khi nhiều tiến trình khác đọc song song mà không chặn nhau — đây chính là cơ chế hiện thực yêu cầu "cô lập I/O đọc–ghi" ở mục 1.3. Lớp phục vụ mở kết nối chỉ đọc với `query_only = ON`, `busy_timeout = 3000`, `temp_store = MEMORY`. Ghi được bọc trong giao dịch `BEGIN IMMEDIATE` để giành quyền ghi sớm và tránh tranh chấp kéo dài; mỗi lần ghi là một giao dịch trọn vẹn, nên người đọc không bao giờ thấy một lô ghi dở.

**Đánh số tuần tự và dọn hết hạn.** `seq` là khóa tự tăng, nên thứ tự quan sát được bảo toàn và người đọc có thể hỏi "cho tôi các bản ghi sau số thứ tự N". Worker định kỳ gọi `prune_expired` để xóa các dòng `speed_batches` có `created_at` cũ hơn TTL 3600 giây, rồi chạy `wal_checkpoint(PASSIVE)` để thu hồi không gian file WAL. TTL dài hơn nhiều so với cửa sổ đặc trưng 180/300 giây là có chủ đích: nó bảo đảm khi lớp phục vụ khởi động lại, vẫn còn đủ lịch sử để dựng lại trạng thái, kể cả khi lần khởi động gần nhất đã cách đây vài chục phút. Việc dọn theo `created_at` (thời điểm ghi) chứ không theo `observed_epoch` (thời điểm quan sát) giúp tránh xóa nhầm dữ liệu vừa được replay nhưng có mốc quan sát cũ.

## 4.3. Quan hệ với Serving Layer

**Phân định quyền sở hữu.** Speed Layer là **chủ sở hữu duy nhất** của `speed_view.db`: chỉ nó mở kết nối ghi, tạo schema, đánh số `seq`, cập nhật heartbeat và dọn dữ liệu hết hạn. Serving Layer chỉ mở kết nối **chỉ đọc** (`mode=ro`, `query_only=ON`) và không bao giờ ghi vào tệp này. Ranh giới một-ghi/nhiều-đọc này là bất biến kiến trúc: nó loại bỏ khả năng hai tiến trình tranh khóa ghi, đồng thời khiến việc suy luận về tính nhất quán trở nên đơn giản — mọi thay đổi trạng thái đều đến từ một nguồn duy nhất.

**Vòng đời độc lập.** Hai tiến trình chạy và dừng độc lập. Worker nền được khởi chạy bởi tiến trình speed độc lập, tạo một đối tượng dịch vụ ở chế độ không nạp mô hình (chỉ cần năng lực thu thập và chiếu vị trí), gắn với một poller và một kho ghi. Lớp phục vụ là một tiến trình web riêng, có thể khởi động trước, sau, hoặc trong khi worker đang chạy. Khi lớp phục vụ khởi động, nó **bootstrap** bằng cách đọc toàn bộ lịch sử còn hạn trong speed view, rồi chuyển sang **replay tăng dần** mỗi 2 giây, chỉ lấy các bản ghi mới hơn số thứ tự đã thấy. Nhờ đó, thời điểm web mở không còn quyết định việc có hay không có lịch sử vận tốc.

**Giám sát qua heartbeat.** Mỗi chu kỳ, worker ghi một bản ghi `poller_health` chứa mã phiên ghi, PID, mốc nhịp tim và snapshot trạng thái (số chu kỳ, thời lượng chu kỳ, trạng thái cầu dao, số lỗi, số tuyến có khoảng trống, thông tin sự cố). Lớp phục vụ có thể đọc bản ghi này để biết worker nền còn sống hay không. Ngưỡng stale là 120 giây: trong giờ vận hành, nếu nhịp tim cũ hơn ngưỡng này, trạng thái được coi là "stale" và có thể hiển thị cảnh báo. Cần nhấn mạnh rằng heartbeat phục vụ **giám sát vận hành**, không phải nguồn dữ liệu đặc trưng; việc worker chết không làm mất lịch sử đã ghi, chỉ làm lịch sử ngừng tăng.

**Phát hiện DB bị thay thế.** Khi worker khởi động lại với một tệp speed view mới (hoặc tệp bị thay thế), lớp phục vụ phải không đọc nhầm dữ liệu cũ. Hai cơ chế bảo vệ điều này. Thứ nhất, `store_meta.db_lifecycle_id` là một định danh sinh một lần khi tạo DB; người đọc ghi nhớ định danh đã biết và so sánh mỗi lần đọc — nếu khác, đó là DB mới và trạng thái replay phải đặt lại. Thứ hai, lớp lưu trữ theo dõi "khóa inode" của tệp (số inode, thời điểm thay đổi và device) để phát hiện tệp bị thay bằng tệp khác dù cùng đường dẫn; khi phát hiện, nó đóng kết nối cũ và mở lại. Khi có reset, bộ đọc đặt `last_seq` về 0 và dựng lại trạng thái từ đầu thay vì tiếp tục từ vị trí cũ.

**Vì sao replay 2 giây là đủ.** Đọc tăng dần theo `seq` rất nhẹ: nó chỉ lấy các dòng mới và không quét lại toàn bộ. Vì vậy chu kỳ 2 giây không tạo áp lực đáng kể lên SQLite, nhưng giữ cho trạng thái trong bộ nhớ của lớp phục vụ bám sát đĩa trong sai số vài giây. Độ trễ này nhỏ hơn nhiều so với cửa sổ đặc trưng 180/300 giây, nên không ảnh hưởng tới chất lượng vận tốc; trong khi đó, vị trí tại thời điểm hỏi vẫn được lấy mới qua truy vấn live theo tuyến đang xem. Sự kết hợp "lịch sử gần đúng theo 2 giây + vị trí hiện tại theo 5–15 giây" là đánh đổi hợp lý: không cần đồng bộ tuyệt đối giữa hai nguồn, chỉ cần cả hai đủ mới so với thang thời gian của bài toán.

**Tổng kết quan hệ.** Speed và Serving chia sẻ đúng một tài nguyên là tệp speed view, nhưng theo hai vai trò tách biệt: một bên ghi và bảo trì, một bên đọc để phục hồi. Sự tách biệt này giải quyết đồng thời ba yêu cầu: không mất lịch sử vận tốc khi web khởi động lại, không khóa lẫn nhau giữa ghi nền và đọc phục vụ, và không phụ thuộc vòng đời của hai tiến trình. Đây là điểm nhóm điều chỉnh rõ nhất khi áp Lambda vào bài toán ETA, và là cầu nối sang Chương 5, nơi lớp phục vụ kết hợp speed view với baseline và mô hình để trả ETA.
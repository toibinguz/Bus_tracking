# Chương 1. Bài toán dự báo thời gian xe buýt đến trạm

## 1.1. Mục tiêu và phạm vi ứng dụng

Bài toán cốt lõi là dự báo thời gian xe buýt đến trạm (ETA — estimated time of arrival) theo thời gian thực. Một truy vấn được mô tả bằng bộ ba `(route, direction, station_order)` cùng thời điểm hỏi `t_q`; hệ thống phải trả về danh sách các xe đang trên hành trình tiến về trạm đích, mỗi xe kèm ETA tính bằng giây, khoảng cách lý trình còn lại và nguồn vị trí (BusMap hay TimBus); chiều di chuyển được xác định bởi truy vấn. Kết quả được sắp xếp theo ETA tăng dần để người dùng thấy ngay xe gần nhất. Đầu vào không phải một ảnh chụp tĩnh mà là trạng thái vận hành tại thời điểm hỏi; phản hồi dùng vị trí mới nhất hệ thống đã thu được và cần thể hiện tuổi gói quan sát.

Bài toán có các điều kiện biên rõ ràng. Tại trạm đầu bến (`station_order = 0`), chưa tồn tại chặng phía trước để nội suy; hệ thống trả trạng thái "đầu bến, xe xuất bến theo điều độ" thay vì một ETA động học sai lệch. Với các trạm mà xe đã vượt qua, xe đó bị loại khỏi danh sách ứng viên vì không còn "tiến về" trạm nữa; xe lệch khỏi hành lang tim tuyến quá ngưỡng cũng bị loại; việc lọc theo hướng chỉ áp dụng khi có thông tin hướng và vận tốc đạt ngưỡng. Khi chưa có dữ liệu quan sát đủ để mô hình hóa, hệ thống phải trả về câu trả lời suy giảm có kiểm soát (không có xe, lỗi upstream, tuyến ngoài phạm vi, hoặc baseline có gắn lý do fallback) kèm lý do, thay vì bịa ra một con số. Các điều kiện biên này không phải chi tiết phụ mà quyết định tính đúng đắn của toàn bộ đường ống dữ liệu phía sau.

Phạm vi của nhóm là mạng lưới xe buýt Hà Nội với 48 tuyến đã xử lý, trong đó có các mã điện E01–E06, E10, E11 và tuyến BRT01. Mỗi tuyến có hai chiều, mỗi chiều có danh sách trạm và một hình tuyến riêng; hình tuyến là chuỗi điểm polyline kèm khoảng cách tích lũy dọc tim đường. Khoảng lịch phân tích kéo dài 43 ngày, từ `2026-10-08` đến `2026-11-19`; kho Silver hiện có dữ liệu của 41 ngày trong khoảng này, thiếu 28–29/10. Collector chính mặc định hoạt động `05:00–22:00`; worker Speed Layer dùng khung `04:45–22:30`. Ngoài các khung giờ riêng này, tiến trình tương ứng tạm nghỉ để tránh tiêu tốn hạn ngạch gọi API và tài nguyên tính toán cho dữ liệu không hữu ích. Ở đây "thời gian thực" mang nghĩa gần thời gian thực (near-real-time): vị trí được làm mới theo chu kỳ chục giây, còn tri thức lịch sử về tuyến được tổng hợp theo lô — hai nhịp độ khác nhau này là nguồn gốc của kiến trúc trình bày ở Chương 2.

## 1.2. Dữ liệu cần thiết cho bài toán

Hệ thống kết hợp bốn nhóm nguồn dữ liệu có vai trò bổ trợ lẫn nhau:

**GPS BusMap** là nguồn vị trí chính. Mỗi bản ghi cung cấp định danh xe, tuyến, chiều, tọa độ, vận tốc, hướng và thời điểm thiết bị cập nhật. Đây là nguồn vị trí chính cho thu thập nền và truy vấn trực tiếp khi người dùng mở một tuyến; độ phủ thực tế phụ thuộc tuyến và thời điểm.

**GPS bổ sung TimBus** cung cấp vị trí và ETA tham chiếu từ một hệ thống độc lập. Trong đường phục vụ hiện tại, TimBus làm mới vị trí cho các xe đã có trong danh sách BusMap và bổ sung quan sát khi có khoảng trống; nó chưa bổ sung xe chỉ xuất hiện ở TimBus khi BusMap không trả xe đó. Khi TimBus có mặt, hệ thống có thể dùng nhịp truy vấn nhanh hơn, còn khi chỉ có BusMap thì dùng nhịp chậm hơn để giữ hạn ngạch.

**Bộ danh mục chuẩn hóa `canonical_*`** gồm danh mục tuyến/chiều, danh mục trạm và hình tuyến. Đây là "từ điển" để mọi nguồn dữ liệu nói cùng một ngôn ngữ: mã tuyến và route_id được chuẩn hóa, mỗi trạm có thứ tự và khoảng cách tích lũy dọc tuyến, mỗi chiều có polyline riêng. Không có lớp danh mục này, tọa độ GPS chỉ là điểm rời rạc trong không gian hai chiều và không thể quy về "còn bao xa tới trạm kế tiếp".

**Sự cố giao thông TomTom Incidents** cung cấp vị trí, mức độ và thời lượng ùn tắc theo khung bao hành lang. Nhóm đặt ngân sách nội bộ tối đa 80 request/ngày và 2.500 request/tháng cho TomTom Incidents, thay vì dùng thêm luồng Traffic Flow, để dồn ngân sách gọi API cho tín hiệu sự cố — loại thông tin bổ sung mà dữ liệu GPS xe buýt không tự suy ra được; mức tháng được đối chiếu với bảng giá chính thức tại thời điểm báo cáo [7]. Dữ liệu sự cố không được dùng như một chuỗi thời gian riêng rẽ mà được chiếu lên tim tuyến thành các khoảng dọc tuyến có gắn thời lượng trễ và thời điểm hết hạn, để lớp phục vụ biết đoạn đường nào đang bị ảnh hưởng tại thời điểm hỏi.

Bốn thực thể dữ liệu dưới đây tạo thành chuỗi biến đổi từ thô đến mẫu học, và cần được phân biệt chính xác:

- **Bản tin GPS (raw ping)** là một quan sát đơn lẻ của một thiết bị tại một thời điểm. Một bản tin mang hai mốc thời gian khác nhau: thời gian thiết bị ghi nhận (`device_update_time`/`device_epoch`) và thời gian hệ thống thu nhận. Hai mốc này có thể lệch nhau do mạng, do lô được đẩy lên trễ hoặc do thiết bị mất kết nối tạm thời. Việc tách bạch hai mốc là bất biến quan trọng: mọi phép tính động học phải dùng thời gian thiết bị, còn việc sắp xếp lô và xử lý trễ dùng thời gian thu nhận.
- **Hành trình (trip)** là chuỗi bản tin liên tục của một xe trên một tuyến và một chiều, sau khi đã khử trùng lặp, sắp xếp theo thời gian và nối các đoạn bị đứt trong giới hạn cho phép. Hành trình là đơn vị để tính vận tốc, phát hiện quay đầu và xác định xe còn đang phục vụ hay đã rời tuyến.
- **Lượt qua trạm (crossing)** là thời điểm xe vượt qua một trạm dọc tim tuyến, được suy ra bằng nội suy giữa hai bản tin kẹp quanh vị trí trạm chứ không phải một bản tin thô. Chỉ những crossing nằm trong khoảng kẹp thời gian và khoảng cách hợp lệ mới được chấp nhận; đây là cơ sở để tính thời gian đi từng đoạn và nhãn ETA thực tế.
- **Mẫu dự báo (feature sample)** là một vector đặc trưng được trích tại thời điểm dự báo, gắn với một trạm đích và một nhãn là ETA thực tế mà xe đã đi tới trạm đó. Mẫu dự báo là đầu vào cho mô hình hiệu chỉnh, và là cầu nối giữa dữ liệu hành trình lịch sử với bài toán dự báo trực tuyến.

Quan hệ giữa bốn thực thể là quan hệ một chiều theo mức độ tổng hợp tăng dần: nhiều bản tin GPS tạo thành một hành trình; một hành trình sinh ra nhiều crossing; các cặp crossing liên tiếp tạo ra thời gian đi đoạn; và mỗi thời điểm dự báo trên hành trình sinh ra một mẫu đặc trưng với nhãn là ETA tới trạm đích. Một bản ghi GPS rút gọn sau chuẩn hóa, với các trường định danh xe/tuyến, chiều, thời điểm thiết bị, tọa độ, vận tốc và trạng thái chất lượng suy ra ở bước chuẩn hóa:

```json
{"vehicle_id": 501, "route_id": 2, "route_code": "02", "direction": "go",
 "device_update_time": "2026-10-18T08:00:30+07:00", "device_epoch": 1792285230.0,
 "lat": 21.0020, "lon": 105.8000, "speed_kmh": 18, "quality_status": "ACTIVE_VALID"}
```

## 1.3. Các yêu cầu lưu trữ và xử lý

Từ bài toán trên, hệ thống phải giải quyết năm yêu cầu kỹ thuật mang tính Big Data, mỗi yêu cầu kéo theo một quyết định thiết kế cụ thể:

**Thứ nhất, lưu trữ lịch sử nhiều ngày với khả năng tái xử lý.** Toàn bộ dữ liệu thô và đã xử lý trong khoảng lịch 43 ngày, với 35.058.281 hàng ở các sản phẩm Silver/Gold (tổng số hàng, không phải số quan sát GPS duy nhất), phải được giữ bền vững và đọc lại được. Yêu cầu "tái xử lý" quan trọng ngang yêu cầu "lưu trữ": khi logic làm sạch hay logic trích đặc trưng thay đổi, hệ thống phải có khả năng chạy lại từ dữ liệu gốc thay vì phải thu thập lại từ API (điều gần như không thể vì dữ liệu quá khứ không phát lại được). Điều này dẫn tới nguyên tắc dữ liệu gốc là bất biến và mỗi lần xử lý tạo ra một phiên bản mới có định danh riêng, không ghi đè lên kết quả cũ.

**Thứ hai, khử trùng, xử lý bản tin trễ/nhiễu và chiếu tọa độ lên tim tuyến.** Bản tin GPS thực tế có thể trùng lặp, đến sai thứ tự hoặc trễ; tọa độ có nhiễu và đôi khi nhảy do mất tín hiệu. Hệ thống phải khử trùng theo định danh sự kiện (event_id mã hóa tuyến, xe và mốc quan sát), sắp xếp lại theo thời gian, rồi chiếu vị trí hai chiều lên hình tuyến để thu được tọa độ một chiều dọc tim đường (Frenet) cùng độ lệch ngang. Chỉ sau phép chiếu này mới có thể so sánh vị trí xe với vị trí trạm và tính quãng đường còn lại; đây là bước biến dữ liệu không gian thành dữ liệu tuyến tính phục vụ tính toán.

**Thứ ba, khai thác song song theo phân vùng tuyến–ngày trên Spark/HDFS.** Khối lượng lịch sử đủ lớn để việc quét toàn bộ cho mỗi phép tính là không khả thi. Dữ liệu phải được tổ chức theo cột và phân vùng theo tuyến và ngày để bước sau chỉ đọc đúng cột cần thiết và đúng phạm vi cần thiết, đồng thời phân phối được công việc trên nhiều worker của cụm. Yêu cầu này chi phối trực tiếp lựa chọn định dạng lưu trữ và cách đặt tên thư mục phân vùng.

**Thứ tư, duy trì trạng thái cửa sổ trượt khi phục vụ trực tuyến.** Vận tốc hiện tại của xe không thể suy ra từ một điểm duy nhất; nó cần lịch sử ngắn hạn trong các cửa sổ 180 giây và 300 giây (tương ứng các đặc trưng vận tốc 3 phút và 5 phút). Điều này tạo ra một yêu cầu trạng thái: hệ thống phải giữ lại các quan sát gần đây, không chỉ quan sát mới nhất, và phải có cơ chế khôi phục trạng thái đó khi tiến trình phục vụ khởi động lại giữa chừng.

**Thứ năm, cô lập I/O đọc–ghi giữa tiến trình thu nền và tiến trình phục vụ.** Tiến trình thu thập nền ghi liên tục trong khi lớp phục vụ đọc để trả lời truy vấn. Nếu dùng chung một tệp cơ sở dữ liệu với cơ chế khóa thông thường, hai bên sẽ chặn lẫn nhau và tạo ra độ trễ khó đoán. Yêu cầu này buộc phải tách kho ghi và kho đọc, hoặc dùng cơ chế nhiều-người-đọc/một-người-ghi có kiểm soát, để luồng phục vụ không bị nghẽn bởi luồng thu thập.

Năm yêu cầu trên không độc lập: chúng vừa đòi hỏi xử lý lô trên dữ liệu lớn, vừa đòi hỏi một đường cập nhật gần thời gian thực và một lớp phục vụ đọc nhanh. Đây chính là lý do bài toán ETA là một ca áp dụng tự nhiên của kiến trúc Lambda [1], được trình bày ở Chương 2.

# Chương 2. Kiến trúc Lambda và luồng dữ liệu tổng thể

## 2.1. Vai trò của Batch, Speed và Serving

Kiến trúc Lambda tách hệ thống thành ba nhánh theo đặc tính truy cập dữ liệu. Nhánh **Batch** xử lý toàn bộ lịch sử để tạo ra các sản phẩm đã tổng hợp, chấp nhận độ trễ phút đến giờ để đổi lấy khả năng xử lý khối lượng lớn và tính tái lập. Nhánh **Speed** xử lý dữ liệu mới nhất để bù khoảng chênh giữa lần chạy lô gần nhất và hiện tại, chấp nhận cửa sổ dữ liệu ngắn nhưng phải cập nhật liên tục. Nhánh **Serving** phục vụ truy vấn bằng cách kết hợp sản phẩm của hai nhánh trên với vị trí truy vấn trực tiếp, và là nơi duy nhất chịu ràng buộc độ trễ tương tác người dùng.

| Lớp | Nhiệm vụ | Công nghệ lưu trữ | Chu kỳ / độ trễ | Sản phẩm đầu ra |
|---|---|---|---|---|
| Batch | Làm sạch, khử trùng, chiếu GPS lên tim tuyến, dựng hành trình, tổng hợp thời gian từng đoạn, trích đặc trưng–nhãn | HDFS + Parquet, xử lý phân tán bằng Spark | Phút đến giờ (theo lần chạy lô) | Silver `route_projected_telemetry`; Gold Baseline `agg_segment_travel_times`; Gold Features `causal_features` (Parquet, snapshot bất biến); bản baseline đồng bộ sang `serving_bus_system.db`; tập đặc trưng dùng huấn luyện `causal_eta_v3` |
| Speed | Thu quan sát nền từ BusMap/TimBus, cập nhật snapshot sự cố, duy trì lịch sử quan sát gần đây | `speed_view.db` — SQLite chế độ WAL | Chu kỳ nền 45 giây | Bảng `speed_batches`, `live_incidents_snapshot`, `poller_health`, `store_meta` |
| Serving | Kết hợp baseline, mô hình hiệu chỉnh, lịch sử speed và vị trí truy vấn trực tiếp để trả ETA | `serving_bus_system.db` (đọc), mô hình `causal_eta_v3`, `speed_view.db` (đọc) | Mili-giây đến vài giây mỗi truy vấn; replay nền 2 giây | Phản hồi ETA cho ứng dụng người dùng |

Việc chọn Lambda xuất phát trực tiếp từ mục 1.3. Yêu cầu lưu trữ lịch sử nhiều ngày và khai thác theo phân vùng được giao trọn cho Batch trên HDFS/Spark. Yêu cầu cửa sổ quan sát gần thời gian thực được giao cho Speed. Yêu cầu trả ETA nhanh và cô lập I/O được giao cho Serving, nơi chỉ đọc các kho đã chuẩn bị sẵn và một kho trạng thái động riêng. Sự phân chia này cũng tạo ra một bất biến vận hành: Batch có thể chạy lại nhiều lần mà không ảnh hưởng đến khả năng phục vụ, vì Serving không phụ thuộc vào việc Batch đang chạy hay đã dừng.

## 2.2. Sơ đồ tổng thể và các kho dữ liệu (Hình 1)

**Hình 1. Luồng dữ liệu toàn hệ thống.**

```mermaid
flowchart LR
  BM["GPS BusMap"] -->|"JSONL lô"| HF["Hugging Face (kho trung chuyển)"]
  TB["GPS TimBus"] -->|"JSONL lô"| HF
  TT["TomTom Incidents"] -->|"JSONL lô"| HF
  HF -->|"nhập lô thô"| BR["HDFS Bronze (/bus-eta/v1/bronze/hf_raw)"]
  BR -->|"khử trùng, chiếu tim tuyến"| SV["Batch Silver (route_projected_telemetry)"]
  SV -->|"tổng hợp thời gian đi đoạn"| GB["Batch Gold Baseline (agg_segment_travel_times)"]
  SV -->|"trích đặc trưng"| GF["Batch Gold Features (causal_features)"]
  GB -->|"đồng bộ baseline"| SDB["serving_bus_system.db (5 bảng)"]
  GF -->|"huấn luyện"| MD["Mô hình causal_eta_v3"]
  BM -->|"poll nền 45s"| SW["Speed Layer worker"]
  TB -->|"poll nền 45s"| SW
  HF -->|"snapshot sự cố (đã đẩy lên HF)"| SW
  SW -->|"ghi WAL"| SVD["speed_view.db (SQLite WAL)"]
  SDB --> SRV["Serving Layer (ETA API)"]
  MD --> SRV
  SVD -->|"replay 2s"| SRV
  BM -->|"live 5s–15s theo tuyến đang xem"| SRV
  TB -->|"live 5s (khi có)"| SRV
  SRV -->|"ETA (giây)"| APP["Ứng dụng người dùng"]
```

Bảng vai trò và hợp đồng giao tiếp của các kho dữ liệu (đặt cạnh Hình 1):

| Kho | Loại / vai trò | Dữ liệu chứa | Bên ghi | Bên đọc | Hợp đồng / bất biến |
|---|---|---|---|---|---|
| Hugging Face | Kho trung chuyển tệp JSONL | Lô thô BusMap, TimBus, sự cố | Crawler đóng lô | Batch khi nhập Bronze | Mỗi lô có định danh và băm nội dung; quy ước lô bất biến, kích thước lô bị chặn trần; đối chiếu nội dung được cưỡng chế ở bước nhập HDFS |
| HDFS | Hệ thống tệp phân tán | Bronze, Silver, Gold dạng Parquet | Job nhập lô, job Spark | Job Spark, bước đồng bộ serving | Lưu trữ bền vững, đọc lại được để tái xử lý |
| Parquet | Định dạng cột, phân vùng tuyến–ngày | Dữ liệu đã làm sạch, baseline, đặc trưng | Batch | Batch, bước đồng bộ baseline | Chỉ đọc đúng cột và đúng phân vùng; mỗi lần build là một snapshot bất biến |
| `serving_bus_system.db` | SQLite phục vụ (đọc) | 5 bảng: ba bảng `canonical_*`, `agg_segment_travel_times`, `eta_baseline_manifest` | Bước đồng bộ từ Gold Baseline | Serving Layer | Batch xây bản mới riêng rồi thay tệp; Serving đọc bản đã công bố cho đến khi công bố thành công; tập bảng phải khớp danh sách cho phép |
| `speed_view.db` | SQLite WAL (một-ghi, nhiều-đọc) | Lịch sử quan sát gần đây, snapshot sự cố, heartbeat | Speed Layer worker | Serving Layer | Ghi tuần tự theo `seq`; đọc incremental; dữ liệu cũ bị prune theo TTL |

Cách phân vai giữa các kho là có chủ đích và phản ánh từng yêu cầu ở mục 1.3. **Hugging Face** đóng vai kho trung chuyển: dữ liệu thô được đóng thành lô JSONL có định danh và băm nội dung, đảm bảo một lô đã nhập có thể được truy vết và không bị nhập trùng. **HDFS** đảm nhiệm lưu trữ phân tán cho khối lịch sử lớn, cho phép nhiều worker cùng đọc và cho phép giữ nguyên dữ liệu gốc phục vụ tái xử lý. **Parquet** là định dạng theo cột nên các bước sau chỉ đọc đúng cột và đúng phân vùng; đây là cơ sở để Spark xử lý phân tán hiệu quả thay vì quét toàn bộ. Ở đầu ra, **SQLite** phục vụ việc đọc dữ liệu đã chuẩn bị sẵn ngay trên máy chạy ứng dụng: `serving_bus_system.db` chứa danh mục và baseline đã tổng hợp, còn `speed_view.db` chứa trạng thái động gần thời gian thực. Việc tách hai tệp SQLite cho hai mục đích khác nhau là quyết định then chốt: lớp phục vụ vừa đọc dữ liệu tĩnh đã chuẩn bị, vừa đọc trạng thái động mới nhất, mà hai nhịp cập nhật không trộn lẫn và không khóa lẫn nhau.

Các sản phẩm Batch cũng có hợp đồng riêng. Silver là dữ liệu mức sự kiện đã chiếu lên tim tuyến, phân vùng theo tuyến và ngày, kèm định danh sự kiện và độ lệch ngang. Gold Baseline là bảng tổng hợp thời gian đi từng đoạn, khóa theo tuyến, chiều, cặp trạm kề, loại ngày và khung giờ, kèm số mẫu, phân hạng chất lượng và các phân vị thời gian đi. Gold Features là tập mẫu đặc trưng–nhãn đã gắn nhãn huấn luyện/kiểm định/kiểm thử theo mốc thời gian. Silver phân vùng theo `route_code/dt`; Gold Features phân vùng theo tuyến; Gold Baseline được ghi thành các tệp Parquet tổng hợp riêng, không dùng cùng quy tắc phân vùng. Ba sản phẩm này đều là snapshot bất biến: chạy lại không ghi đè kết quả cũ mà tạo phiên bản mới, để một mô hình đã huấn luyện vẫn truy vết được đúng đầu vào đã sinh ra nó.

## 2.3. Cách nhóm áp dụng Lambda cho bài toán ETA

Điểm điều chỉnh quan trọng của nhóm so với một sơ đồ Lambda đơn giản là **tách hai luồng truy vấn độc lập nhưng dùng chung một kho quan sát**. Trong chế độ external của launcher, Speed Layer chạy nền theo chu kỳ cấu hình 45 giây trong khung `04:45–22:30`, không phụ thuộc việc có người đang xem hay không; ứng dụng cũng có chế độ embedded với cách ghép tiến trình khác. Việc chọn chu kỳ 45 giây là một đánh đổi có căn cứ: với nhịp lý tưởng, cửa sổ 180 giây thường có khoảng bốn đến năm mốc và cửa sổ 300 giây có khoảng sáu đến bảy mốc; đây là ước lượng, không phải ngưỡng cứng. Nhịp này nhằm hạn chế tần suất gọi nguồn; việc tuân thủ hạn mức tài khoản và tải thực tế được kiểm riêng. Speed worker mở kết nối ghi vào `speed_view.db` còn Serving chỉ đọc; đây là quy ước triển khai, không phải khóa độc quyền tiến trình. Worker ghi tuần tự theo số thứ tự tăng dần và định kỳ prune dữ liệu cũ theo thời gian sống.

Luồng thứ hai là Serving Layer. Khi khởi động, lớp này **bootstrap** bằng cách replay lịch sử còn hạn trong `speed_view.db` để dựng trạng thái tính đặc trưng; sau đó nó **replay incremental** mỗi 2 giây, chỉ đọc các bản ghi mới hơn số thứ tự đã thấy. Cơ chế này giúp giảm cold-start khi web khởi động lại: nếu còn đủ quan sát hợp lệ trong TTL, tiến trình phục vụ có thể dùng lịch sử 180 giây và 300 giây đã được worker nền ghi sẵn. Trong quá trình phục vụ, mỗi yêu cầu ETA vẫn tự truy vấn vị trí mới theo đúng tuyến đang xem — nhịp gợi ý 5 giây khi có hỗ trợ TimBus và 15 giây khi chỉ dùng BusMap. Như vậy lịch sử đến từ speed view còn vị trí tức thời đến từ truy vấn live; hai nguồn kết hợp trong cùng một kết quả ETA.

Việc để hai luồng có nhịp lấy dữ liệu độc lập là cách phân chia trách nhiệm và nhịp độ nhằm kiểm soát tải: Speed worker quét phạm vi nền rộng theo nhịp thưa, còn Serving chỉ truy vấn đúng tuyến người dùng đang mở với nhịp nhanh hơn. Hai phạm vi và hai nhịp khác nhau giúp giảm chồng lấn, nhưng không tự chứng minh tuân thủ hạn ngạch hay loại bỏ hoàn toàn tranh chấp tài nguyên. Về vòng đời, web mở sau có thể dùng lịch sử còn hạn, web đóng không làm dừng worker nền, và worker khởi động lại không buộc lớp phục vụ phải khởi động lại theo. Cơ chế replay dựa trên số thứ tự và định danh vòng đời cơ sở dữ liệu còn xử lý được cả trường hợp tệp speed view bị thay thế: khi phát hiện vòng đời mới, lớp phục vụ đặt lại vị trí đọc và nạp lại các lô còn hạn thay vì đọc nhầm dữ liệu cũ.

Kết quả dự báo cuối cùng là sự kết hợp của bốn thành phần: baseline lịch sử từ Batch, mô hình hiệu chỉnh `causal_eta_v3` học trên đặc trưng–nhãn lịch sử, lịch sử quan sát gần thời gian thực từ Speed, và vị trí truy vấn trực tiếp do Serving tự lấy. Cách bố trí này chính là phần nhóm điều chỉnh khi áp Lambda vào bài toán ETA: giữ nguyên tinh thần "lô cho lịch sử, luồng cho hiện tại, phục vụ cho truy vấn", nhưng cụ thể hóa bằng hai kho SQLite tách biệt và hai nhịp polling độc lập để thỏa mãn đồng thời tính đúng đắn của cửa sổ trượt và tính cô lập I/O. Các chương sau khai triển chi tiết từng nhánh bắt đầu từ Batch Layer.
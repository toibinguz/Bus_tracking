# Báo cáo học phần Lưu trữ và xử lý dữ liệu lớn

**Đề tài:** Ứng dụng kiến trúc Lambda trong lưu trữ và xử lý dữ liệu hành trình xe buýt Hà Nội phục vụ dự báo thời gian đến trạm.

**Học phần:** Lưu trữ và xử lý dữ liệu lớn

---

# Chương 1. Bài toán dự báo thời gian xe buýt đến trạm

## 1.1. Mục tiêu và phạm vi ứng dụng

Bài toán cốt lõi là dự báo thời gian xe buýt đến trạm (ETA — estimated time of arrival) theo thời gian thực. Một truy vấn được mô tả bằng bộ ba `(route, direction, station_order)` cùng thời điểm hỏi `t_q`; hệ thống phải trả về danh sách các xe đang trên hành trình tiến về trạm đích, mỗi xe kèm ETA tính bằng giây, khoảng cách còn lại tới trạm, hướng di chuyển và nguồn vị trí (BusMap hay TimBus). Kết quả được sắp xếp theo ETA tăng dần để người dùng thấy ngay xe gần nhất. Đầu vào không phải một ảnh chụp tĩnh mà là trạng thái vận hành tại thời điểm hỏi, nên mỗi lần gọi phải phản ánh vị trí mới nhất của đội xe trên tuyến đang xem.

Bài toán có các điều kiện biên rõ ràng. Tại trạm đầu bến (`station_order = 0`), chưa tồn tại chặng phía trước để nội suy; hệ thống trả trạng thái "đầu bến, xe xuất bến theo điều độ" thay vì một ETA động học sai lệch. Với các trạm mà xe đã vượt qua, xe đó bị loại khỏi danh sách ứng viên vì không còn "tiến về" trạm nữa; tương tự, xe không khớp chiều hoặc lệch khỏi hành lang tim tuyến quá ngưỡng cũng bị loại. Khi chưa có dữ liệu quan sát đủ để mô hình hóa, hệ thống phải trả về câu trả lời suy giảm có kiểm soát (không có xe, lỗi upstream, hoặc tuyến ngoài phạm vi dự báo) kèm lý do, thay vì bịa ra một con số. Các điều kiện biên này không phải chi tiết phụ mà quyết định tính đúng đắn của toàn bộ đường ống dữ liệu phía sau.

Phạm vi của nhóm là mạng lưới xe buýt Hà Nội với 48 tuyến, bao gồm buýt thường, buýt điện E01–E11 và tuyến BRT01. Mỗi tuyến có hai chiều, mỗi chiều có danh sách trạm và một hình tuyến riêng; hình tuyến là chuỗi điểm polyline kèm khoảng cách tích lũy dọc tim đường. Dữ liệu lịch sử dùng để xây dựng và đánh giá trải trên 43 ngày, từ `2026-10-08` đến `2026-11-19`. Hệ thống thu thập trong khung vận hành `05:00–22:00`; ngoài khung giờ này các tiến trình nền tạm nghỉ để tránh tiêu tốn hạn ngạch gọi API và tài nguyên tính toán cho dữ liệu không hữu ích. Ở đây "thời gian thực" mang nghĩa gần thời gian thực (near-real-time): vị trí được làm mới theo chu kỳ chục giây, còn tri thức lịch sử về tuyến được tổng hợp theo lô — hai nhịp độ khác nhau này là nguồn gốc của kiến trúc trình bày ở Chương 2.

## 1.2. Dữ liệu cần thiết cho bài toán

Hệ thống kết hợp bốn nhóm nguồn dữ liệu có vai trò bổ trợ lẫn nhau:

**GPS BusMap** là nguồn vị trí chính. Mỗi bản ghi cung cấp định danh xe, tuyến, chiều, tọa độ, vận tốc, hướng, trạng thái vận hành và thời điểm thiết bị cập nhật. Vì đây là nguồn duy nhất phủ đều toàn mạng trong suốt khung giờ hoạt động, nó vừa là đầu vào cho thu thập nền, vừa là nguồn cho truy vấn trực tiếp khi người dùng mở một tuyến.

**GPS bổ sung TimBus** cung cấp vị trí và ETA tham chiếu từ một hệ thống độc lập. Vai trò của nó là tăng độ phủ và đối chiếu khi BusMap thiếu xe trên tuyến đang xem. Trong lớp phục vụ, hai nguồn được hợp nhất theo xe và theo tuyến; khi TimBus có mặt, hệ thống có thể dùng nhịp truy vấn nhanh hơn, còn khi chỉ có BusMap thì dùng nhịp chậm hơn để giữ hạn ngạch.

**Bộ danh mục chuẩn hóa `canonical_*`** gồm danh mục tuyến/chiều, danh mục trạm và hình tuyến. Đây là "từ điển" để mọi nguồn dữ liệu nói cùng một ngôn ngữ: mã tuyến và route_id được chuẩn hóa, mỗi trạm có thứ tự và khoảng cách tích lũy dọc tuyến, mỗi chiều có polyline riêng. Không có lớp danh mục này, tọa độ GPS chỉ là điểm rời rạc trong không gian hai chiều và không thể quy về "còn bao xa tới trạm kế tiếp".

**Sự cố giao thông TomTom Incidents** cung cấp vị trí, mức độ và thời lượng ùn tắc theo khung bao hành lang. Nhóm chỉ sử dụng TomTom Incidents trong hạn mức miễn phí 80 request/ngày và 2.500 request/tháng, thay vì dùng thêm luồng Traffic Flow, để dồn ngân sách gọi API cho tín hiệu sự cố — loại thông tin bổ sung mà dữ liệu GPS xe buýt không tự suy ra được. Dữ liệu sự cố không được dùng như một chuỗi thời gian riêng rẽ mà được chiếu lên tim tuyến thành các khoảng dọc tuyến có gắn thời lượng trễ và thời điểm hết hạn, để lớp phục vụ biết đoạn đường nào đang bị ảnh hưởng tại thời điểm hỏi.

Bốn thực thể dữ liệu dưới đây tạo thành chuỗi biến đổi từ thô đến mẫu học, và cần được phân biệt chính xác:

- **Bản tin GPS (raw ping)** là một quan sát đơn lẻ của một thiết bị tại một thời điểm. Một bản tin mang hai mốc thời gian khác nhau: thời gian thiết bị ghi nhận (`device_update_time`/`device_epoch`) và thời gian hệ thống thu nhận. Hai mốc này có thể lệch nhau do mạng, do lô được đẩy lên trễ hoặc do thiết bị mất kết nối tạm thời. Việc tách bạch hai mốc là bất biến quan trọng: mọi phép tính động học phải dùng thời gian thiết bị, còn việc sắp xếp lô và xử lý trễ dùng thời gian thu nhận.
- **Hành trình (trip)** là chuỗi bản tin liên tục của một xe trên một tuyến và một chiều, sau khi đã khử trùng lặp, sắp xếp theo thời gian và nối các đoạn bị đứt trong giới hạn cho phép. Hành trình là đơn vị để tính vận tốc, phát hiện quay đầu và xác định xe còn đang phục vụ hay đã rời tuyến.
- **Lượt qua trạm (crossing)** là thời điểm xe vượt qua một trạm dọc tim tuyến, được suy ra bằng nội suy giữa hai bản tin kẹp quanh vị trí trạm chứ không phải một bản tin thô. Chỉ những crossing nằm trong khoảng kẹp thời gian và khoảng cách hợp lệ mới được chấp nhận; đây là cơ sở để tính thời gian đi từng đoạn và nhãn ETA thực tế.
- **Mẫu dự báo (feature sample)** là một vector đặc trưng được trích tại thời điểm dự báo, gắn với một trạm đích và một nhãn là ETA thực tế mà xe đã đi tới trạm đó. Mẫu dự báo là đầu vào cho mô hình hiệu chỉnh, và là cầu nối giữa dữ liệu hành trình lịch sử với bài toán dự báo trực tuyến.

Quan hệ giữa bốn thực thể là quan hệ một chiều theo mức độ tổng hợp tăng dần: nhiều bản tin GPS tạo thành một hành trình; một hành trình sinh ra nhiều crossing; các cặp crossing liên tiếp tạo ra thời gian đi đoạn; và mỗi thời điểm dự báo trên hành trình sinh ra một mẫu đặc trưng với nhãn là ETA tới trạm đích. Một bản ghi GPS rút gọn với các trường định danh xe/tuyến, chiều, thời điểm thiết bị, tọa độ, vận tốc và trạng thái chất lượng:

```json
{"vehicle_id": 501, "route_id": 2, "route_code": "02", "direction": "go",
 "device_update_time": "2026-10-18T08:00:30+07:00", "device_epoch": 1760749230.0,
 "lat": 21.0020, "lon": 105.8000, "speed_kmh": 18, "quality_status": "ACTIVE_VALID"}
```

## 1.3. Các yêu cầu lưu trữ và xử lý

Từ bài toán trên, hệ thống phải giải quyết năm yêu cầu kỹ thuật mang tính Big Data, mỗi yêu cầu kéo theo một quyết định thiết kế cụ thể:

**Thứ nhất, lưu trữ lịch sử nhiều ngày với khả năng tái xử lý.** Toàn bộ dữ liệu thô và đã xử lý của 43 ngày, hơn 35 triệu bản ghi, phải được giữ bền vững và đọc lại được. Yêu cầu "tái xử lý" quan trọng ngang yêu cầu "lưu trữ": khi logic làm sạch hay logic trích đặc trưng thay đổi, hệ thống phải có khả năng chạy lại từ dữ liệu gốc thay vì phải thu thập lại từ API (điều gần như không thể vì dữ liệu quá khứ không phát lại được). Điều này dẫn tới nguyên tắc dữ liệu gốc là bất biến và mỗi lần xử lý tạo ra một phiên bản mới có định danh riêng, không ghi đè lên kết quả cũ.

**Thứ hai, khử trùng, xử lý bản tin trễ/nhiễu và chiếu tọa độ lên tim tuyến.** Bản tin GPS thực tế có thể trùng lặp, đến sai thứ tự hoặc trễ; tọa độ có nhiễu và đôi khi nhảy do mất tín hiệu. Hệ thống phải khử trùng theo định danh sự kiện (event_id mã hóa tuyến, xe và mốc quan sát), sắp xếp lại theo thời gian, rồi chiếu vị trí hai chiều lên hình tuyến để thu được tọa độ một chiều dọc tim đường (Frenet) cùng độ lệch ngang. Chỉ sau phép chiếu này mới có thể so sánh vị trí xe với vị trí trạm và tính quãng đường còn lại; đây là bước biến dữ liệu không gian thành dữ liệu tuyến tính phục vụ tính toán.

**Thứ ba, khai thác song song theo phân vùng tuyến–ngày trên Spark/HDFS.** Khối lượng lịch sử đủ lớn để việc quét toàn bộ cho mỗi phép tính là không khả thi. Dữ liệu phải được tổ chức theo cột và phân vùng theo tuyến và ngày để bước sau chỉ đọc đúng cột cần thiết và đúng phạm vi cần thiết, đồng thời phân phối được công việc trên nhiều worker của cụm. Yêu cầu này chi phối trực tiếp lựa chọn định dạng lưu trữ và cách đặt tên thư mục phân vùng.

**Thứ tư, duy trì trạng thái cửa sổ trượt khi phục vụ trực tuyến.** Vận tốc hiện tại của xe không thể suy ra từ một điểm duy nhất; nó cần lịch sử ngắn hạn trong các cửa sổ 180 giây và 300 giây (tương ứng các đặc trưng vận tốc 3 phút và 5 phút). Điều này tạo ra một yêu cầu trạng thái: hệ thống phải giữ lại các quan sát gần đây, không chỉ quan sát mới nhất, và phải có cơ chế khôi phục trạng thái đó khi tiến trình phục vụ khởi động lại giữa chừng.

**Thứ năm, cô lập I/O đọc–ghi giữa tiến trình thu nền và tiến trình phục vụ.** Tiến trình thu thập nền ghi liên tục trong khi lớp phục vụ đọc để trả lời truy vấn. Nếu dùng chung một tệp cơ sở dữ liệu với cơ chế khóa thông thường, hai bên sẽ chặn lẫn nhau và tạo ra độ trễ khó đoán. Yêu cầu này buộc phải tách kho ghi và kho đọc, hoặc dùng cơ chế nhiều-người-đọc/một-người-ghi có kiểm soát, để luồng phục vụ không bị nghẽn bởi luồng thu thập.

Năm yêu cầu trên không độc lập: chúng vừa đòi hỏi xử lý lô trên dữ liệu lớn, vừa đòi hỏi một đường cập nhật gần thời gian thực và một lớp phục vụ đọc nhanh. Đây chính là lý do bài toán ETA là một ca áp dụng tự nhiên của kiến trúc Lambda, được trình bày ở Chương 2.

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
  TT -->|"snapshot sự cố"| SW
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
| Hugging Face | Kho trung chuyển tệp JSONL | Lô thô BusMap, TimBus, sự cố | Crawler đóng lô | Batch khi nhập Bronze | Mỗi lô có định danh và băm nội dung; đơn vị vận chuyển bất biến, kích thước lô bị chặn trần |
| HDFS | Hệ thống tệp phân tán | Bronze, Silver, Gold dạng Parquet | Job nhập lô, job Spark | Job Spark, bước đồng bộ serving | Lưu trữ bền vững, đọc lại được để tái xử lý |
| Parquet | Định dạng cột, phân vùng tuyến–ngày | Dữ liệu đã làm sạch, baseline, đặc trưng | Batch | Batch, bước đồng bộ baseline | Chỉ đọc đúng cột và đúng phân vùng; mỗi lần build là một snapshot bất biến |
| `serving_bus_system.db` | SQLite phục vụ (đọc) | 5 bảng: ba bảng `canonical_*`, `agg_segment_travel_times`, `eta_baseline_manifest` | Bước đồng bộ từ Gold Baseline | Serving Layer | Thay thế nguyên tử; tập bảng phải khớp chính xác danh sách cho phép |
| `speed_view.db` | SQLite WAL (một-ghi, nhiều-đọc) | Lịch sử quan sát gần đây, snapshot sự cố, heartbeat | Speed Layer worker | Serving Layer | Ghi tuần tự theo `seq`; đọc incremental; dữ liệu cũ bị prune theo TTL |

Cách phân vai giữa các kho là có chủ đích và phản ánh từng yêu cầu ở mục 1.3. **Hugging Face** đóng vai kho trung chuyển: dữ liệu thô được đóng thành lô JSONL có định danh và băm nội dung, đảm bảo một lô đã nhập có thể được truy vết và không bị nhập trùng. **HDFS** đảm nhiệm lưu trữ phân tán cho khối lịch sử lớn, cho phép nhiều worker cùng đọc và cho phép giữ nguyên dữ liệu gốc phục vụ tái xử lý. **Parquet** là định dạng theo cột nên các bước sau chỉ đọc đúng cột và đúng phân vùng; đây là cơ sở để Spark xử lý phân tán hiệu quả thay vì quét toàn bộ. Ở đầu ra, **SQLite** phục vụ việc đọc dữ liệu đã chuẩn bị sẵn ngay trên máy chạy ứng dụng: `serving_bus_system.db` chứa danh mục và baseline đã tổng hợp, còn `speed_view.db` chứa trạng thái động gần thời gian thực. Việc tách hai tệp SQLite cho hai mục đích khác nhau là quyết định then chốt: lớp phục vụ vừa đọc dữ liệu tĩnh đã chuẩn bị, vừa đọc trạng thái động mới nhất, mà hai nhịp cập nhật không trộn lẫn và không khóa lẫn nhau.

Các sản phẩm Batch cũng có hợp đồng riêng. Silver là dữ liệu mức sự kiện đã chiếu lên tim tuyến, phân vùng theo tuyến và ngày, kèm định danh sự kiện và độ lệch ngang. Gold Baseline là bảng tổng hợp thời gian đi từng đoạn, khóa theo tuyến, chiều, cặp trạm kề, loại ngày và khung giờ, kèm số mẫu, phân hạng chất lượng và các phân vị thời gian đi. Gold Features là tập mẫu đặc trưng–nhãn đã gắn nhãn huấn luyện/kiểm định/kiểm thử theo mốc thời gian. Ba sản phẩm này đều là snapshot bất biến: chạy lại không ghi đè kết quả cũ mà tạo phiên bản mới, để một mô hình đã huấn luyện vẫn truy vết được đúng đầu vào đã sinh ra nó.

## 2.3. Cách nhóm áp dụng Lambda cho bài toán ETA

Điểm điều chỉnh quan trọng của nhóm so với một sơ đồ Lambda đơn giản là **tách hai luồng truy vấn độc lập nhưng dùng chung một kho quan sát**. Luồng thứ nhất do Speed Layer chạy nền theo chu kỳ 45 giây trong khung `04:45–22:30`, không phụ thuộc việc có người đang xem hay không. Việc chọn chu kỳ 45 giây là một đánh đổi có căn cứ: cửa sổ vận tốc 180 giây cần tối thiểu khoảng bốn mẫu và cửa sổ 300 giây cần khoảng sáu đến bảy mẫu để ước lượng vận tốc ổn định; đồng thời nhịp này đủ thưa để không vượt hạn ngạch gọi API của nguồn dữ liệu. Speed worker là bên duy nhất sở hữu quyền ghi vào `speed_view.db`, ghi tuần tự theo số thứ tự tăng dần và định kỳ prune dữ liệu cũ theo thời gian sống, nhờ đó lịch sử quan sát luôn tồn tại trước khi có bất kỳ truy vấn nào.

Luồng thứ hai là Serving Layer. Khi khởi động, lớp này **bootstrap** bằng cách replay toàn bộ lịch sử còn hạn trong `speed_view.db` để dựng lại trạng thái tính đặc trưng; sau đó nó **replay incremental** mỗi 2 giây, chỉ đọc các bản ghi mới hơn số thứ tự đã thấy. Cơ chế này giải quyết trực tiếp bài toán mất lịch sử vận tốc khi web khởi động lại: dù tiến trình phục vụ vừa bật, nó vẫn có ngay 180 giây và 300 giây quan sát trước đó nhờ dữ liệu đã được worker nền ghi sẵn. Trong quá trình phục vụ, mỗi yêu cầu ETA vẫn tự truy vấn vị trí mới theo đúng tuyến đang xem — nhịp 5 giây khi có hỗ trợ TimBus và 15 giây khi chỉ dùng BusMap. Như vậy lịch sử đến từ speed view còn vị trí tức thời đến từ truy vấn live; hai nguồn kết hợp trong cùng một kết quả ETA.

Việc để hai luồng có nhịp lấy dữ liệu độc lập còn tránh xung đột tài nguyên và xung đột lịch polling upstream. Speed worker quét phạm vi nền rộng theo nhịp thưa (45 giây), còn Serving chỉ truy vấn đúng tuyến người dùng đang mở với nhịp nhanh hơn (5–15 giây). Hai phạm vi và hai nhịp khác nhau nên không giẫm lên nhau, đồng thời tổng tải gọi API vẫn nằm trong giới hạn cho phép. Về vòng đời, web mở sau vẫn có lịch sử để dùng, web đóng không làm dừng worker nền, và worker khởi động lại không buộc lớp phục vụ phải khởi động lại theo. Cơ chế replay dựa trên số thứ tự và định danh vòng đời cơ sở dữ liệu còn xử lý được cả trường hợp tệp speed view bị thay thế: khi phát hiện vòng đời mới, lớp phục vụ đặt lại vị trí đọc và dựng lại trạng thái thay vì đọc nhầm dữ liệu cũ.

Kết quả dự báo cuối cùng là sự kết hợp của bốn thành phần: baseline lịch sử từ Batch, mô hình hiệu chỉnh `causal_eta_v3` học trên đặc trưng–nhãn lịch sử, lịch sử quan sát gần thời gian thực từ Speed, và vị trí truy vấn trực tiếp do Serving tự lấy. Cách bố trí này chính là phần nhóm điều chỉnh khi áp Lambda vào bài toán ETA: giữ nguyên tinh thần "lô cho lịch sử, luồng cho hiện tại, phục vụ cho truy vấn", nhưng cụ thể hóa bằng hai kho SQLite tách biệt và hai nhịp polling độc lập để thỏa mãn đồng thời tính đúng đắn của cửa sổ trượt và tính cô lập I/O. Các chương sau khai triển chi tiết từng nhánh bắt đầu từ Batch Layer.

---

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

---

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

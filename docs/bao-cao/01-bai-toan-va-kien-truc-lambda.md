# Chương 1. Bài toán dự báo thời gian xe buýt đến trạm

## 1.1. Mục tiêu và phạm vi ứng dụng

Bài toán trả lời câu hỏi: xe nào đang đến trạm và còn bao lâu nữa thì tới. Với một yêu cầu gồm tuyến, chiều chạy, trạm đích và thời điểm hỏi, hệ thống xác định các xe đang tiến về trạm và ước lượng thời gian đến trạm (ETA). Đầu vào là định danh tuyến (mã tuyến hoặc route_id), chiều đi (`go`/`re`) và thứ tự trạm đích; đầu ra là danh sách xe đang tiếp cận kèm ETA tính bằng giây, khoảng cách còn lại, hướng và nguồn vị trí, sắp xếp theo ETA tăng dần.

Phạm vi là mạng lưới xe buýt Hà Nội với 48 tuyến, gồm buýt thường, buýt điện E01–E11 và tuyến BRT01; mỗi tuyến có hai chiều, mỗi chiều có danh sách trạm và một hình tuyến riêng. Dữ liệu lịch sử trải trên 43 ngày, từ `2026-10-08` đến `2026-11-19`. Hệ thống thu thập trong khung `05:00–22:00`; ngoài giờ này các tiến trình nền tạm nghỉ.

Điểm khó là phải đồng thời giữ lịch sử dài ngày để học quy luật di chuyển và cập nhật trạng thái gần thời điểm thực để câu trả lời không cũ; hai nhu cầu trái ngược này dẫn tới kiến trúc ở Chương 2.

## 1.2. Dữ liệu cần thiết cho bài toán

Năm nhóm nguồn dữ liệu:

| Nguồn dữ liệu | Thông tin cung cấp | Mục đích |
|---|---|---|
| GPS BusMap | Vị trí, vận tốc, hướng, trạng thái, thời điểm cập nhật | Nguồn vị trí chính |
| GPS bổ sung TimBus | Vị trí và ETA tham chiếu | Tăng độ phủ, đối chiếu khi BusMap thiếu xe |
| Danh mục `canonical_*` | Mã tuyến, chiều, danh sách và thứ tự trạm | Chuẩn hóa định danh, xác định trạm đích |
| Hình tuyến (shape) | Polyline kèm khoảng cách tích lũy dọc tim tuyến | Chiếu GPS lên tim tuyến |
| Sự cố TomTom Incidents | Vị trí, mức độ, thời lượng ùn tắc | Đặc trưng giao thông bất thường |

Trong hạn mức miễn phí, nhóm chọn TomTom Incidents (80 request/ngày, 2.500 request/tháng) thay vì Traffic Flow.

Bốn khái niệm cần phân biệt:

- **Bản tin GPS**: một quan sát đơn lẻ của một thiết bị tại một thời điểm, gồm thời gian thiết bị ghi nhận và thời gian hệ thống thu nhận.
- **Hành trình (trip)**: chuỗi bản tin liên tục của một xe trên một tuyến/chiều sau khi khử trùng, sắp xếp thời gian và nối đoạn đứt.
- **Lượt qua trạm (crossing)**: thời điểm xe vượt một trạm, suy ra bằng nội suy giữa hai bản tin kẹp quanh trạm.
- **Mẫu dự báo (feature sample)**: vector đặc trưng tại thời điểm dự báo, gắn trạm đích và nhãn ETA thực tế.

## 1.3. Các yêu cầu lưu trữ và xử lý

Năm yêu cầu cốt lõi:

1. **Lưu trữ lịch sử nhiều ngày.** Dữ liệu thô và đã xử lý của 43 ngày, hơn 35 triệu bản ghi, phải giữ bền vững và đọc lại được để tái xử lý; không thể chỉ giữ trạng thái mới nhất.
2. **Khử trùng, xử lý trễ và chiếu lên tim tuyến.** Bản tin có thể trùng, sai thứ tự hoặc trễ; vị trí phải chiếu lên hình tuyến để có tọa độ dọc tuyến, làm cơ sở tính quãng đường và thời gian qua trạm.
3. **Khai thác theo phân vùng tuyến–ngày trên Spark/HDFS.** Xử lý phải chọn được cột và phạm vi (tuyến, ngày) thay vì quét toàn bộ, và phân phối được việc trên nhiều worker.
4. **Duy trì cửa sổ quan sát gần thời gian thực.** Vận tốc cần lịch sử ngắn hạn trong cửa sổ 180 giây và 300 giây; chỉ có vị trí mới nhất thì không tính được vận tốc ổn định.
5. **Tách biệt ghi nền và đọc phục vụ ETA.** Thu thập nền ghi liên tục trong khi lớp phục vụ đọc để trả lời; hai bên phải độc lập, không khóa lẫn nhau và không phụ thuộc vòng đời nhau.

Năm yêu cầu này tương ứng ba nhánh của Lambda.

# Chương 2. Kiến trúc Lambda và luồng dữ liệu tổng thể

## 2.1. Vai trò của Batch, Speed và Serving

Lambda tách hệ thống thành ba nhánh: **Batch** xử lý toàn bộ lịch sử để tạo sản phẩm tổng hợp; **Speed** xử lý dữ liệu mới nhất để bù khoảng chênh giữa lần chạy lô gần nhất và hiện tại; **Serving** phục vụ truy vấn bằng cách kết hợp sản phẩm hai nhánh trên. Mỗi nhánh tối ưu cho đặc tính truy cập của nó: Batch chấp nhận chạy lâu trên dữ liệu lớn, Speed phải cập nhật liên tục, Serving phải trả lời nhanh trên dữ liệu đã chuẩn bị sẵn.

| Lớp | Nhiệm vụ | Đầu vào | Sản phẩm / kho |
|---|---|---|---|
| Batch | Làm sạch, khử trùng, chiếu GPS lên tim tuyến, tổng hợp thời gian từng đoạn, trích đặc trưng–nhãn | Dữ liệu thô trên HDFS Bronze | Silver `route_projected_telemetry`, Gold Baseline `agg_segment_travel_times`, Gold Features `causal_features` (Parquet trên HDFS); baseline đồng bộ sang `serving_bus_system.db`, đặc trưng dùng huấn luyện `causal_eta_v3` |
| Speed | Thu quan sát nền từ BusMap/TimBus và cập nhật snapshot sự cố theo chu kỳ ngắn | BusMap, TimBus, TomTom Incidents | `speed_view.db` (SQLite WAL) chứa lịch sử quan sát gần đây |
| Serving | Kết hợp baseline, mô hình, lịch sử speed và vị trí truy vấn trực tiếp để trả ETA | `serving_bus_system.db`, mô hình `causal_eta_v3`, `speed_view.db`, truy vấn live theo tuyến | Kết quả ETA cho ứng dụng |

Lựa chọn Lambda xuất phát trực tiếp từ mục 1.3: lịch sử nhiều ngày và khai thác phân vùng giao cho Batch trên HDFS/Spark; cửa sổ quan sát gần thời gian thực giao cho Speed; trả ETA nhanh, tách khỏi ghi nền, giao cho Serving đọc các kho đã chuẩn bị.

## 2.2. Sơ đồ tổng thể và các kho dữ liệu (Hình 1)

**Hình 1. Luồng dữ liệu toàn hệ thống.**

```mermaid
flowchart LR
  BM["GPS BusMap"] -->|"JSONL lô"| HF["Hugging Face (kho trung chuyển)"]
  TB["GPS TimBus"] -->|"JSONL lô"| HF
  TT["TomTom Incidents"] -->|"JSONL lô"| HF
  HF -->|"nhập lô thô"| BR["HDFS Bronze"]
  BR -->|"đọc lô"| SV["Batch Silver (route_projected_telemetry)"]
  SV -->|"chiếu, khử trùng"| GB["Batch Gold Baseline (agg_segment_travel_times)"]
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
  SRV -->|"ETA (giây)"| APP["Ứng dụng người dùng"]
```

| Kho | Loại | Dữ liệu chứa | Bên ghi | Bên đọc |
|---|---|---|---|---|
| Hugging Face | Kho trung chuyển JSONL | Lô thô BusMap, TimBus, sự cố | Crawler | Batch khi nhập Bronze |
| HDFS | Tệp phân tán | Bronze, Silver, Gold dạng Parquet | Job nhập lô, job Spark | Job Spark, bước đồng bộ serving |
| Parquet | Định dạng cột, phân vùng tuyến–ngày | Dữ liệu đã làm sạch, baseline, đặc trưng | Batch | Batch, bước đồng bộ baseline |
| `serving_bus_system.db` | SQLite | 5 bảng: ba bảng `canonical_*`, baseline đoạn, manifest baseline | Bước đồng bộ từ Gold Baseline | Serving Layer |
| `speed_view.db` | SQLite WAL | Lịch sử quan sát gần đây, snapshot sự cố | Speed Layer worker | Serving Layer |

Sự phân vai là có chủ đích. HDFS lưu trữ phân tán khối lịch sử lớn và cho nhiều worker cùng đọc; Parquet theo cột nên bước sau chỉ đọc đúng cột và đúng phân vùng; Spark xử lý phân tán trên các phân vùng đó. Ở đầu ra, SQLite đọc dữ liệu đã chuẩn bị sẵn trên máy chạy ứng dụng: `serving_bus_system.db` chứa danh mục và baseline tổng hợp, còn `speed_view.db` chứa trạng thái gần thời gian thực. Tách hai tệp SQLite giúp lớp phục vụ vừa đọc dữ liệu tĩnh đã chuẩn bị, vừa đọc trạng thái động mới nhất mà không trộn hai nhịp cập nhật.

## 2.3. Cách áp dụng Lambda cho bài toán ETA

Điểm điều chỉnh của nhóm so với sơ đồ Lambda đơn giản là **tách hai luồng truy vấn độc lập**. Luồng thứ nhất do Speed Layer chạy nền theo chu kỳ 45 giây trong khung `04:45–22:30`, không phụ thuộc việc có người xem hay không, liên tục thu quan sát và ghi `speed_view.db`. Nhờ vậy lịch sử luôn tồn tại trước khi có truy vấn, và các cửa sổ vận tốc 180 giây/300 giây luôn đủ dữ liệu để tính ngay cả khi ứng dụng vừa khởi động.

Luồng thứ hai là Serving Layer. Khi khởi động, lớp này **bootstrap/replay** lịch sử đã có từ `speed_view.db` với chu kỳ đọc 2 giây để dựng lại trạng thái tính đặc trưng; trong quá trình phục vụ, mỗi yêu cầu ETA vẫn tự truy vấn vị trí mới theo đúng tuyến đang xem với nhịp 5 giây khi có hỗ trợ TimBus và 15 giây khi chỉ dùng BusMap. Cách làm này giải quyết hai yêu cầu tưởng mâu thuẫn: câu trả lời cần lịch sử đủ dài, nhưng vị trí dùng để dự báo phải là vị trí mới nhất tại thời điểm hỏi. Lịch sử đến từ speed view, vị trí tức thời đến từ truy vấn live; hai nguồn kết hợp trong cùng kết quả ETA.

Để Speed và Serving có nhịp lấy dữ liệu độc lập cũng đảm bảo vòng đời hai tiến trình không ràng buộc nhau: web mở sau vẫn có lịch sử, web đóng không dừng worker nền, worker khởi động lại không buộc lớp phục vụ khởi động lại. Kết quả cuối là sự kết hợp của baseline lịch sử (Batch), mô hình hiệu chỉnh `causal_eta_v3`, lịch sử quan sát gần thời gian thực (Speed) và vị trí truy vấn trực tiếp (Serving). Đây là phần nhóm điều chỉnh khi áp Lambda vào bài toán ETA, khai triển chi tiết ở các chương sau.
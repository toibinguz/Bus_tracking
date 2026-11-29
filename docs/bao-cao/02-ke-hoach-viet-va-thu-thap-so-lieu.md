# Kế hoạch viết báo cáo và thu thập số liệu

Đầu ra gồm bản thảo theo đề cương, bốn sơ đồ luồng dữ liệu và bộ bảng/biểu đồ có thể dựng lại. Ưu tiên số liệu lưu trữ và xử lý trước phần mô hình. Người phụ trách bên dưới là vai trò đề xuất để nhóm tự phân công.

## 1. Chốt nguồn và phạm vi

Người tổng hợp ghi commit, ngày lấy số liệu, múi giờ Hà Nội, thư mục hoặc manifest của bộ dữ liệu. Với mỗi hình lưu bảng đầu vào dạng CSV cùng truy vấn hoặc script tạo hình. Ghi rõ ba nguồn: dữ liệu dự án đã lưu, kết quả đánh giá đã lưu, hoặc fixture kiểm thử. Chỉ so sánh hai kết quả khi phạm vi tuyến, thời gian và đơn vị khớp nhau.

## 2. Các kết quả đã đọc được

| Phép đo | Giá trị thực đã trích | Nguồn và diễn giải |
|---|---:|---|
| Tuyến trong danh mục / tuyến có baseline | 176 / 48 | SQLite: số dòng bảng tuyến / số route_code phân biệt trong bảng baseline |
| Điểm hình tuyến / dòng trạm theo danh mục tuyến | 118.563 / 13.301 | SQLite: số dòng hai bảng tương ứng; một trạm có thể xuất hiện ở nhiều tuyến |
| Ô baseline theo đoạn và điều kiện thời gian | 169.830 | SQLite: số dòng agg_segment_travel_times |
| Số mẫu trong bảng đánh giá ETA (mọi mốc 1–66) | 8.380.786 | Chấm lại toàn bộ Parquet test ngày 29/11 (`test-full-cohort-summary.json`); đây là dòng dự báo, không phải số xe |
| MAE của baseline / mô hình | 178,972 / 138,539 giây | Cùng tập đánh giá; chênh khoảng 40,43 giây/mẫu |
| Trung vị sai số tuyệt đối của baseline / mô hình | 99,187 / 80,593 giây | Cùng tập mẫu |
| P90 sai số tuyệt đối của baseline / mô hình | 423,48 / 321,552 giây | Cùng tập mẫu |
| Wall-time từng stage pipeline lịch sử (subset 2 ngày/2 tuyến) | silver 109,52s · baseline 0,36s · features 4,82s · serving 1,28s · **tổng 118,45s** | `so-lieu/batch-stage-timing.json`: gọi nguyên `run_local_batch_pipeline` rồi bấm giờ hàm stage adapter (không sửa source); `silver` chiếm 92,5% vì phải quét/parse toàn bộ JSONL thô |
| Phiên live ETA 29/11 (~95 phút, 4 tuyến×2 chiều×5 mốc) | **308 lượt qua trạm · 75 xe · 15.450 dòng dự báo**; trên tập `actual>=30s`: MAE 117,25s, MdAE 68,81s, P90 229,03s, bias −90,03s, WAPE 10,87% | `so-lieu/live/session_20261129/`: ghi mỗi ETA phục vụ rồi ghép nhãn thời điểm qua trạm suy từ GPS (không phải dừng đỗ) |

Tái lập bảng SQLite bằng cách mở `data/serving_bus_system.db` ở chế độ chỉ đọc và chạy:

~~~sql
SELECT COUNT(*) FROM canonical_route_master;
SELECT COUNT(*) FROM canonical_shape_master;
SELECT COUNT(*) FROM canonical_station_master;
SELECT COUNT(*), COUNT(DISTINCT route_code) FROM agg_segment_travel_times;
~~~

Đối với ETA, đọc kết quả **tái đo 29/11** từ `so-lieu/test-full-cohort-summary.json` (toàn bộ mốc trạm 1–66) và `so-lieu/test-error-slices-summary.json` (bốn mốc chính xác 1/2/5/10). Manifest `data/models/causal_eta_v3/manifest.json` chỉ dùng để biết **cấu hình/early stopping** (mô tả phương pháp), **không** lấy MAE từ đó. Manifest ghi phạm vi 22/10–19/11/2026, bắt đầu phần đánh giá từ 13/11 và dùng phần này cho early stopping — nên khi chú thích hình phải gọi đúng là **tập đánh giá in-sample theo lựa chọn vòng**. File `reference_eval.json` có trường reference_model trỏ tới v1, cần giữ riêng khi lập bảng v3.

> **Quy tắc ngày:** bốn chỉ số ETA ở bảng trên lấy từ **bản tái đo 29/11** (`test-full-cohort-summary.json` / `test-error-slices-summary.json`), **không** đọc MAE từ manifest 27/11. Số manifest là phép đo trước ngày thu, **không dùng**, kể cả để đối chiếu xu hướng. Bản **tái đo ngày 29/11** trên bốn mốc trạm chính xác (1.763.305 dòng): MAE model **77,89s** so baseline **100,33s**, MdAE 42,22/61,22s, P90 178,00/217,30s; trên toàn bộ mốc trạm: MAE **138,539s** so **178,972s**.

## 3. Phân công và thứ tự thực hiện

| Bước, vai trò | Cách làm | Đầu ra và cách kiểm tra |
|---|---|---|
| 1. Thành viên lưu trữ | Chọn một snapshot cố định. Đếm tệp Parquet và cộng số dòng từ `pyarrow.parquet.ParquetFile(path).metadata.num_rows`; cộng byte của từng tệp. Nhóm telemetry theo phân vùng tuyến/ngày. Với HDFS, lưu đường dẫn công bố, danh sách tệp và kết quả `hdfs dfs -du -s`; ghi riêng byte logic và dung lượng có nhân bản. | CSV sản phẩm, ngày, tuyến, số tệp, số dòng, byte. Đối chiếu tổng với manifest nếu có. Biểu đồ độ phủ theo ngày và bảng dung lượng. Các số HDFS chỉ điền sau khi đo. |
| 2. Thành viên batch | Lần theo cùng một lô từ Bronze đến Silver và Gold qua `modules/lakehouse/local_adapter.py`, `modules/lakehouse/hdfs/` và `modules/lakehouse/serving_sync.py`. Lấy số dòng đầu vào, bị loại, trùng và được nhận từ manifest có đủ trường; đối chiếu đơn vị trước khi cộng. | Hình 2–3, một ví dụ GPS trước/sau chiếu, một bản ghi baseline. Ghi rõ hình nào minh họa cấu trúc, hình nào là phép đo. |
| 3. Thành viên realtime | Dùng `tests/eta/test_speed_view_acceptance.py` làm thí nghiệm đối chứng. Với cùng chuỗi 8 mẫu cách nhau 45 giây, ghi thời gian, lý trình và hai giá trị thật truyền đến mô hình ở từng mốc; ghi thêm hai giá trị tại request đầu tiên sau replay. Khi công bố số thực địa, chạy riêng phép trích trên một xe có đủ lịch sử và chú thích ngày/tuyến. | CSV có nguồn cho từng chuỗi; biểu đồ vận tốc theo thời gian. So kết quả sau replay với ingest liên tục. Giá trị thiếu để trống, không gán bằng 0. |
| 4. Thành viên đánh giá ETA | Trích bảng ở mục 2 từ manifest, giữ số gốc trước khi làm tròn. Dựng cột ghép baseline/mô hình với ba chỉ số sai số. Nếu thêm bảng theo tuyến thì lấy cả số mẫu từng tuyến từ evaluation.per_route. | CSV và hình có đơn vị giây, ngày đánh giá, phiên bản mô hình và số mẫu. Kiểm tra số liệu hình khớp manifest. |
| 5. Người biên tập | Dựng hình tổng quan sau khi ba thành viên thống nhất tên sản phẩm và chiều mũi tên. Viết chương 3–5 trước, mở đầu và kết luận sau. Đưa các câu hỏi mở sang phiếu bảo vệ riêng. | Bản tổng hợp có mục lục, hình đánh số, chú thích, nguồn, bảng phân công và tài liệu tham khảo. Một thành viên khác dựng lại ít nhất một biểu đồ từ CSV để kiểm tra. |

**Nguyên tắc chọn hình:** bảng quy mô trả lời “đã lưu bao nhiêu”, biểu đồ thời gian trả lời “dữ liệu thay đổi thế nào”, biểu đồ sai số trả lời “ETA cải thiện bao nhiêu”. Sơ đồ dataflow giải thích cách hệ thống hoạt động; số đếm test pass chỉ là bằng chứng kiểm thử, không phải thước đo độ chính xác dự báo. Nếu chưa có phép đo cho tốc độ Spark hoặc tỷ lệ tiết kiệm dung lượng, chỉ mô tả kỹ thuật đã dùng.

## 4. Sổ thu thập số liệu theo chặng

Bộ CSV, JSON và hình đã xuất có [chỉ dẫn nguồn và cách đọc](so-lieu/README.md). Mỗi thành viên có thể chọn biểu đồ sau khi xem kết quả. Bảng dưới đây bổ sung những phép đo có ích cho cả phần thân, phụ lục và trả lời hội đồng.

| Chặng dataflow | Đã thu | Có thể đo thêm nếu cần mở rộng phạm vi |
|---|---|---|
| API → lô JSONL | Độ phủ ngày, loại bản tin, số tệp, số dòng vật lý và byte. | Độ trễ thiết bị → crawler, tỷ lệ thiếu trường, biển số/tuyến duy nhất, phân bố tuổi GPS theo giờ. Ghi cả mẫu không có timestamp. |
| Bronze → Silver | Cây thư mục; kiểm kê file, byte, dòng và row group theo sản phẩm; phân vùng tuyến/ngày; số liệu HDFS của snapshot lịch sử. | Quy mô file p50/p95, file nhỏ, codec, tỷ số byte cột trước/sau nén; thời gian lọc một ngày/tuyến so với đọc toàn kỳ. Lặp cùng máy, cùng cache và tập cột. |
| Silver → Gold → SQLite | Số ô baseline theo tuyến, chiều và quality tier; số mẫu Gold; hai lần local run trên cùng fixture; **wall-time riêng từng stage (silver/baseline/features/serving) trên subset 2 ngày/2 tuyến** (`batch-stage-timing.json`, `hinh/batch-stages.png`); số executor, thời gian và dung lượng RDD lưu từ lịch sử Docker. | Chạy hai backend trên đúng snapshot, đo riêng wall time từng stage, CPU, đỉnh RAM, shuffle read/write và dung lượng lưu vật lý. Khi đo tốc độ, lặp 3–5 lần mỗi cấu hình, báo trung vị. |
| Speed → view → Serving | Một chu kỳ thật tuyến 02: số chiều BusMap, ứng viên TimBus, hit/miss, số sự cố, batch replay, thời gian replay và ba lần gọi ETA; **cửa sổ warm ~1 giờ (47 tuyến)** trong `speed_view.db` → `speed-*.csv`; phân bố độ trễ 96 lần gọi `get_station_eta`. | Chuỗi dài cả giờ để lấy p50/p95 chu kỳ, độ phủ xe đủ lịch sử 180/300s, tuổi ping, tỉ lệ cache hit, độ trễ HTTP đầu tiên so với khi nóng. Đo riêng thời gian feed, xử lý và HTTP. |
| Gold → dự báo | Tham số và lịch sử huấn luyện đã lưu; độ chính xác toàn bộ, theo tuyến, theo nhóm sự cố; tính mới bốn khoảng trạm *chính xác*. Giữ cả dự báo từng dòng. | Từ bảng từng dòng có thể chia tiếp theo giờ, chiều, khoảng cách, độ rộng bracket nhãn; so MAE theo dự báo và theo lượt qua trạm. |
| Dự báo → lượt qua trạm thực địa | Dự báo live ghép nhãn GPS, phân bố sai số, ví dụ không gian–thời gian Bệnh viện Việt Đức, ba lượt replay tuyến 02; **phiên live 29/11: 308 lượt qua trạm / 75 xe / 15.450 dự báo**. | Phiên quan sát mới trên đúng bản v3 nếu muốn kết luận riêng về live v3. Lưu đồng thời ID model, mã request, lúc dự báo, lý trình, trạm, nhãn GPS hai bên và mẫu bị kiểm duyệt. |

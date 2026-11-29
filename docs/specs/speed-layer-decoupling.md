# Speed Layer và Serving Layer: hai luồng query độc lập, một kho quan sát

**Trạng thái:** thiết kế đã chốt, chờ triển khai và nghiệm thu. Mốc đối chiếu code là `d5aed3b9`. Phạm vi là hai tiến trình ở chế độ `external` và file giao tiếp `speed_view.db`. Quyền đọc/ghi mô tả ở đây chỉ áp dụng cho file này.

## 1. Mục tiêu và quyết định

**Serving trả ETA cho yêu cầu hiện tại.** Giữ đường query live hiện hành để lấy vị trí hợp lệ mới nhất có thể. BusMap trả danh sách xe theo tuyến/chiều, nhưng giờ trả HTTP có thể muộn hơn giờ GPS của xe. TimBus được truy vấn theo biển số và trạm tham chiếu; bản ghi hiện tại không có giờ GPS thiết bị tương đương `lastUpdateTime` của BusMap. Giữ cách chọn nguồn, cache, ghép vị trí và fallback của Serving. Chu kỳ focus 5 giây là nhịp phục vụ, không phải yêu cầu phải có một điểm GPS mới mỗi 5 giây.

**Speed duy trì lịch sử để trích xuất đặc trưng.** Trong giờ hoạt động, worker thu BusMap trên các tuyến baseline theo chu kỳ mặc định 45 giây, dùng TimBus để trám có chọn lọc và đồng bộ incidents theo chu kỳ hiện có. Khi web mở lại, RouteProjectionTracker, MacroSpeedTracker và CausalFeatures có thể dùng ngay các quan sát còn hạn do worker đã thu. Một điểm GPS mới nhất đơn lẻ không thay được chuỗi quan sát cần để tính vận tốc theo cửa sổ.

Mỗi tiến trình tự quyết định khi nào hỏi upstream. Cả hai có thể hỏi cùng một xe. Chấp nhận phần trùng này để thao tác xem tuyến, đóng web hoặc restart một tiến trình không làm thay đổi lịch lấy dữ liệu của tiến trình kia. Bỏ mục tiêu tối thiểu hóa tổng số request xuyên hai layer. Các giới hạn, cache và cơ chế bảo vệ upstream đang có trong từng luồng vẫn có giá trị.

## 2. Luồng dữ liệu và ranh giới quyền

```mermaid
flowchart LR
    GPS["BusMap / TimBus"] -->|"GPS theo chu kỳ nền"| W["Speed worker"]
    INC["TomTom incidents"] --> W
    W -->|"Công bố batch, incidents và heartbeat"| DB[("speed_view.db · SQLite WAL")]
    DB -->|"Bootstrap và replay incremental"| F["Trạng thái feature trong RAM của web"]
    GPS -->|"GPS theo query live hiện hành"| S["Serving"]
    F --> S
    S --> ETA["ETA / bản đồ"]
```

| Thành phần | Sở hữu | Hành vi |
|---|---|---|
| Speed worker | Kết nối ghi vào view, lịch poll và cache riêng của worker | Khởi tạo schema, append batch, cập nhật snapshot và heartbeat, prune và checkpoint. Có thể đọc metadata kỹ thuật để quản lý SQLite. |
| Serving | Kết nối chỉ đọc view, con trỏ replay và cache live trong RAM của web | Đọc batch, incidents và health. Query live chạy cả khi view chưa tồn tại, worker đã dừng hoặc view tạm thời không đọc được. |
| Dữ liệu dùng chung | `speed_batches`, `live_incidents_snapshot`, `poller_health`, `store_meta` | Truyền quan sát và trạng thái từ Speed sang Serving. Con trỏ đọc thuộc từng tiến trình web. |

“Speed chỉ ghi” nghĩa là Speed là bên **duy nhất được công bố hoặc sửa dữ liệu của view**. Bảo trì schema, đọc metadata và checkpoint thuộc quyền của writer. “Serving chỉ đọc” phải được SQLite cưỡng chế trên kết nối thực tế. Bỏ các lệnh ghi trong request handler nhưng vẫn mở DB với quyền ghi là chưa đủ.

## 3. Hợp đồng phải giữ khi thay đổi

### Query live của Serving

Lấy hành vi hiện tại của `get_live_vehicles()` và `get_station_eta()` khi chạy với cache live của chính Serving làm mốc. Giữ API, phạm vi tuyến/chiều, danh sách xe, thứ tự chọn anchor, nhịp refresh, timeout, điều kiện dùng cache và fallback. Cụ thể, nếu `_sync_route_both_directions()` hiện đồng bộ chiều đối diện khi chiều đó có hỗ trợ, coder phải giữ hành vi ấy. Việc giới hạn về một chiều là thay đổi sản phẩm riêng.

Web tiếp tục ghi cache live của chính nó vào RAM. Bỏ tác dụng phụ ghi hit focus xuống SQLite. Một batch được replay có thể cải thiện lịch sử tính feature, nhưng không được tính như một lần Serving vừa query TimBus, trì hoãn request live kế tiếp hoặc ghi đè vị trí live mới hơn. Khi so sánh hai lần chạy, request upstream phải giống nhau nếu đầu vào live, đồng hồ và cache live ban đầu giống nhau. ETA có thể khác vì một lần chạy đã có lịch sử feature.

### Thu và công bố dữ liệu nền

Giữ điều kiện nền hiện có: dùng BusMap làm nguồn chính, xét trám cho xe trễ từ 60 giây hoặc biến mất giữa tuyến, giữ cách chọn trạm đầu tiên, giới hạn hai worker TimBus, cooldown và circuit breaker. Worker được dùng thông tin về **những lần chính worker đã hỏi**. Loại bỏ lần đọc danh sách xe mà web vừa focus. Tham số chu kỳ của worker thuộc luồng nền; bỏ quy tắc 45 giây liên tiến trình của thiết kế cũ.

Giữ timestamp quan sát, timestamp nhận nếu có và thứ tự batch. Hạn lưu 3.600 giây là cửa sổ replay. Upstream có thể trả ping trễ, lặp, rỗng hoặc lỗi. Worker công bố dữ liệu thực thu được và phản ánh lỗi qua health. Yêu cầu “đủ mới” được nghiệm thu với đầu vào có đủ quan sát trong cửa sổ; một heartbeat mới không chứng minh mọi xe đều có GPS mới.

### Bootstrap, restart và lỗi

- Web khởi động khi đã có view: replay các batch còn hạn theo `seq` tăng dần qua logic ingest chung, nạp incidents và khởi động sync incremental (mặc định 2 giây). Giữ nguyên công thức projection, vận tốc và causal features.
- Worker restart trên **cùng DB**: giữ con trỏ đọc dù `writer_session_id` đổi. **Thay DB** hoặc dãy `seq` bị reset: đọc lại cửa sổ theo logic vòng đời DB, đồng bộ snapshot incidents kể cả snapshot rỗng. Giữ khả năng đọc DB cũ chưa có `store_meta`.
- Web chạy trước: thiếu file là trạng thái hợp lệ. Web trả `waiting_external`, tiếp tục query live và tự kết nối khi writer tạo view. Nếu lần đọc bị lỗi tạm thời, giữ trạng thái dùng được, cho phép live phục vụ và thử lại ở lần sync sau. Kiểm tra cả bootstrap trước request đầu tiên.
- Khi worker dừng, web tiếp tục live. Heartbeat quá 120 giây trong giờ hoạt động báo `stale`. Khi web dừng, worker tiếp tục thu và công bố. Mỗi tiến trình dọn trạng thái RAM và đóng kết nối của chính nó.

## 4. Kế hoạch triển khai cho AI coder

| Bước | File và chỗ cần sửa | Kết quả phải kiểm tra |
|---|---|---|
| 1. Khóa hành vi live hiện có | Trong `tests/eta/`, dùng các entry point live và station ETA, đồng hồ cố định và client upstream kiểm soát được. Ghi nhận route, direction, plate, anchor và số lần query cho cache trống, cache live còn hạn và tuyến hỗ trợ cả hai chiều. | Có mốc so sánh trước khi sửa. Test cho phép giá trị feature cải thiện khi có lịch sử. |
| 2. Bỏ kênh phản hồi của web | Trong `serving_service.py::_sync_and_merge_timbus`, bỏ việc gom `focus_hits` và gọi `record_focus_timbus_hits()`. Trong `speed_poller.py::run_once`, bỏ việc hợp nhất kết quả từ `get_recent_focus_plates()`. Giữ `get_recent_timbus_plates()` trên service riêng của worker. | Tắt hoặc mở web focus cùng xe không làm thay đổi tập ứng viên TimBus của worker với cùng đầu vào nền. |
| 3. Cưỡng chế quyền SQLite | Trong `speed_view_store.py`, tách rõ đường mở reader/writer. `create_if_missing=False` hiện vẫn có thể mở kết nối thường và đường ghi có thể yêu cầu tạo file. Reader dùng SQLite URI `mode=ro` với path được encode đúng trên Windows; chỉ dùng các pragma phù hợp cho reader. Writer sở hữu `journal_mode=WAL`, init/migrate schema, transaction ghi, prune và checkpoint. Wire writer trong `speed_worker.py`, reader trong `web_demo/app.py`. | Thiếu DB không tạo file. Thử ghi trên chính kết nối SQLite của Serving bị từ chối. Reader thấy commit mới trong WAL mà không cần web khởi động lại. Không dùng `immutable=1` cho DB đang được worker cập nhật. |
| 4. Thu gọn schema và API | Bỏ tạo bảng/index `recent_timbus_focus` trong DB mới, bỏ hai method ghi/đọc focus và lệnh DELETE focus trong `prune_expired()`. DB cũ có bảng thừa vẫn được mở bình thường; không cần DROP hay tạo lại file để nâng cấp. | DB mới có đủ bốn bảng ở mục 2. Reader đọc được cả dữ liệu cũ; writer tiếp tục append và prune được trên DB mới. |
| 5. Tách replay khỏi cache quyết định query | Theo call chain `sync_from_speed_view() → ingest_speed_layer_timbus_hit() → _tb_last_valid`. Hiện `_sync_and_merge_timbus()` dùng cùng cache đó để bỏ qua query. Tái sử dụng phần chiếu/ingest feature, giới hạn việc cập nhật cache quyết định query theo nguồn gọi. Kiểm tra cả đường reset cache trong `_prepare_vehicle()` khi replay BusMap hoặc TimBus. Giữ cập nhật cache cho hit thực do Serving hoặc worker lấy trong luồng của chính nó. | Replay không thêm, làm mới hoặc xóa nhầm trạng thái quyết định query focus. Guard chống replay lùi thời gian vẫn bảo vệ trạng thái dùng để phục vụ. |
| 6. Hoàn tất tích hợp | Giữ launcher, đường dẫn view hiện có, các mode `external`, `embedded`, `disabled`. Giữ kiểm thử hồi quy hiện có còn đúng hợp đồng; thay các assertion yêu cầu Serving ghi lease hoặc worker đọc lease. Rà lại docstring và log mô tả luồng hai chiều. | Không đổi giao diện HTTP/CLI, thuật toán ETA hay batch pipeline. Hai launcher vẫn dừng được bằng một Ctrl+C. |

Trình tự triển khai là khóa baseline live, bỏ hai đầu giao tiếp focus, khóa quyền SQLite, rồi xác minh replay. Không thêm dịch vụ, giao thức xin quyền query, bảng điều phối hoặc ngưỡng freshness mới. Không sửa test bằng cách tắt replay: cả hai luồng cần hoạt động trong phép kiểm tra độc lập.

## 5. Definition of Done

| ID | Phép nghiệm thu | Kết quả đạt |
|---|---|---|
| DoD-1 | Khởi động worker riêng và web riêng bằng launcher tương ứng. | Worker không kéo theo FastAPI/Uvicorn. Web ở external không tạo poller nền. |
| DoD-2 | Chạy writer và reader trên SQLite WAL thật. Khởi động web trước khi có file; sau đó writer tạo view, append, prune và checkpoint. Thử DML trên kết nối của web. | Web không tạo/migrate view; SQLite từ chối DML. Web đọc được các commit liên tiếp đúng thứ tự. Batch quá TTL được dọn; batch còn hạn vẫn đọc được. |
| DoD-3 | So sánh request của Speed khi web tắt và khi web focus cùng xe. So sánh request live của Serving với mốc ở bước 1 khi không có view, khi view rỗng và khi vừa replay hit TimBus cho chính xe đó. Lặp lại với cache live còn hạn. | Trong từng cặp cùng đầu vào, quyết định query, biển số, anchor, chiều và số lần gọi tương ứng trùng nhau. Nếu cả hai luồng cùng cần hỏi thì cả hai được phép hỏi. |
| DoD-4 | Qua entry point phục vụ, nhận vị trí live tại T rồi replay batch cũ hơn. Kiểm tra cả vị trí trả về và snapshot tuyến dùng cho feature. | Vị trí live và snapshot mới hơn được bảo toàn. Query tiếp theo tuân cache live như mốc đối chiếu. |
| DoD-5 | Khi web tắt, worker thu chuỗi mẫu trong TTL đủ dài cho một cửa sổ vận tốc (ví dụ 5 mẫu cách nhau 45 giây). Khởi động web, so với cùng chuỗi được ingest liên tục. Thử restart writer cùng DB và thay DB có số seq đã vượt con trỏ cũ. | Ngay request đầu tiên đã dùng được lịch sử projection, cửa sổ vận tốc và causal features tương ứng. Không phát lại batch cũ khi chỉ restart writer, không bỏ qua phần đầu khi thay DB. |
| DoD-6 | Tắt worker, thiếu view hoặc làm một lần đọc bootstrap/incremental thất bại; gọi health, live-vehicles và station-eta với đầu vào hợp lệ. Dừng web và quan sát thêm một chu kỳ worker. | API live vẫn phục vụ theo trạng thái upstream, sync có thể hồi phục. Health phân biệt chờ worker với heartbeat cũ. Worker vẫn ghi được khi web tắt. |
| DoD-7 | Chạy bộ `tests/eta`, kiểm tra các mode và hai launcher trên Windows, gửi một sự kiện Ctrl+C cho từng tiến trình. | Bộ test đạt. Web giải phóng cổng, worker đóng phiên làm việc và hai launcher thoát sạch. |
| DoD-8 | Rà diff sau kiểm thử, truy vết từ HTTP handler và poller tới upstream và từ mỗi tiến trình tới SQLite. | Báo cáo ghi rõ kết quả đối chiếu query, quyền reader, feature sau restart và tình huống chưa kiểm chứng. Không còn đường phản hồi từ Serving sang worker qua view. |

Dùng SQLite, service, syncer và logic feature thật trong test tích hợp. Có thể thay transport upstream bằng fixture để hai lần chạy có cùng dữ liệu và đếm được request. Tối thiểu một smoke test chạy worker và web ở hai tiến trình riêng trên view tạm. Kết quả nghiệm thu trước khi đổi thiết kế chỉ là baseline hồi quy.

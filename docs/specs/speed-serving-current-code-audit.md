# Rà soát lỗi hiện tại của Speed và Serving

Ngày: 2026-12-09, Asia/Saigon. Phạm vi: baseline trước khi triển khai SATA. Trạng thái hiện tại: **sáu lỗi F01–F06 và ba lỗi phát hiện khi review bản sửa đã được khắc phục, kiểm tra và commit tại `f10baa13`**. Các mô tả/probe/hash bên dưới giữ nguyên làm bằng chứng lịch sử của baseline lỗi, không phải kết luận rằng code sau commit vẫn có các lỗi đó.

## Cập nhật sau sửa lỗi

- Commit `f10baa13` có bốn tệp runtime và `tests/eta/test_speed_serving_audit_fixes.py` với 13 test hồi quy. Không thay core model/features/policy.
- Ba lỗi bổ sung đã khép: incident đổi nội dung cùng timestamp bị bỏ khi replay; callback HF ghi/ingest sau stop; `PERSIST_ERROR` không có trong thống kê chu kỳ/trạng thái degraded. Ba probe độc lập xác nhận sửa đúng, gồm thread thật bị chặn HF khi stop.
- Nhóm hồi quy được chọn đạt **131 passed, 4 deselected, 3 warnings**; `git diff --check` đạt. Không chạy nhóm browser và bốn test CLI/process đã loại trừ; kết quả này không chứng minh shutdown mọi môi trường hoặc SATA phân tán.
- Kế hoạch tiếp theo: [thiết kế SATA](speed-layer-sata.md) và [phân rã AC/DoD](speed-layer-sata-implementation-plan.md). Chưa triển khai NATS, chưa thử multi-host.

## 1. Kết luận và bằng chứng tại baseline trước sửa

Tại baseline trước sửa, nhóm kiểm thử sẵn có được chọn chạy đạt **118 passed, 4 deselected, 3 warnings**, nhưng các probe bổ sung tái hiện sáu lỗi về incident, đồng bộ và vòng đời worker. Test xanh không chứng minh các interleaving và đường lỗi chưa được test là đúng. Kết quả sau sửa nằm ở phần cập nhật phía trên.

| ID | Ưu tiên | Lỗi đã xác nhận | Bằng chứng |
|---|---|---|---|
| F01 | P1 | Kết quả chiếu incident của snapshot cũ có thể đi kèm epoch của snapshot mới | Cập nhật sang snapshot rỗng giữa projection; hàm vẫn trả `old-line`, trong khi epoch được đọc sau đó đã tiến 10 giây. |
| F02 | P1 | Stop/start có thể tạo hai poller; công việc TimBus trong hàng đợi vẫn gửi sau stop | Thread cũ còn sống nhưng bị đặt thành `None`; start tạo thread thứ hai. Một probe khác gửi thêm 4/5 request sau khi stop event đã được đặt. |
| F03 | P1 | GPS batch sai schema chặn cả đọc incident | `ValidationError`, số lần gọi `load_incidents=0`, cursor giữ nguyên. |
| F04 | P2 | Incident có source timestamp cũ hơn vẫn thay snapshot mới | Snapshot nguồn `12:00:00` bị thay bằng snapshot `11:58:00`. |
| F05 | P1 | Lỗi ghi incident làm dừng toàn bộ lượt thu GPS | `save_incidents` ném `OSError`; không có một lời gọi GPS fetch nào. |
| F06 | P2 | TimBus bị loại khi chuẩn bị/chiếu điểm vẫn được tính là phục hồi thành công | Ingest trả `None` nhưng kết quả là `RECOVERED_LIVE`, bộ đếm tăng 1. |

P1 ở đây là cần xử lý trước khi tích hợp phân tán: ảnh hưởng tính nhất quán hoặc cô lập lỗi/vòng đời. P2 là lỗi đúng đắn/quan sát được nhưng không làm mọi request lập tức thất bại. Không có lỗi nào trong bảng được suy ra chỉ từ tài liệu thiết kế mới.

## 2. Phạm vi đọc và giới hạn đánh giá

Các đường chính đã được rà: `speed_worker`, `speed_poller`, `speed_view_store`, `serving_service`; đối chiếu với `app`, DTO, live feed, TimBus client, projection tracker, causal features, model runtime, ETA policy, DataAccess, HF incident relay và các test liên quan. Không thực hiện chứng minh hình thức toàn bộ thuật toán RouteHMM/model, không đánh giá chất lượng mô hình trên dữ liệu mới.

Mốc Git: `38efbb4f9416c35cdb6a6d5abaf419854087bbbb`. Workspace đã có thay đổi `data/metadata/daily_catalog_health.json` và thư mục spec chưa tracked trước lượt này; không dùng chúng làm bằng chứng rằng runtime đã được sửa. SHA-256 của các tệp trọng tâm lúc đọc:

| Tệp | SHA-256 |
|---|---|
| `modules/eta/serving/serving_service.py` | `0e01b781783f5404533b2aed5428799372f631e9cadc017a6caf4cbc40d504eb` |
| `modules/eta/serving/speed_poller.py` | `8554f7f3e2ad7f65ce7631cbd8ef0c6a443960955950b280a29ef853d4dd53e4` |
| `modules/eta/serving/speed_view_store.py` | `309303228156534db91a43c7e93e465e16fc3c691ec9d06d49a408e83123ad38` |
| `modules/eta/serving/speed_worker.py` | `30f6ae975cec57f405f4465e4c2649dd59ccdd43f85f583d95059946cf436aec` |
| `modules/eta/features/causal_eta.py` | `855bbecd784f501d19dcfa69178c2d9b4fd37603b3d5670e9b3c147774a4969f` |
| `modules/eta/web_demo/app.py` | `e65281898864871afbe0fdf45fc65ae886e9237f25d2b8a31808b4ca93dc0059` |

Các probe dùng phương thức thật với input/stub được kiểm soát, không gọi BusMap, TimBus, HF, không sửa DB vận hành. Probe race chủ động chèn một cập nhật tại điểm projection đang chạy: chứng minh một interleaving hợp lệ, không đo tần suất xảy ra trong sản xuất. Source timestamps và thời gian cố định giúp tái hiện độc lập giờ chạy.

## 3. Hợp đồng hiện tại cần giữ khi sửa lỗi

| Thành phần | Vai trò được xác nhận từ code |
|---|---|
| Speed worker | Tạo `BusMapServingService(load_model=False)` để tái sử dụng chuẩn bị quan sát/chiếu GPS; không dự báo ETA. |
| Speed poller | Quét nền mục tiêu 45 giây, chọn xe gap-fill theo trạng thái worker; tích lũy lịch sử chống cold-start. 45 giây không phải deadline được cưỡng chế nếu một vòng bị chậm. |
| Incident relay | HF → `_maybe_sync_incidents` (nhịp 120 giây) → kho → Serving. Không gọi TomTom API trực tiếp trong đường này. |
| Serving live | Tự lấy BusMap/TimBus và tính ETA. Speed không thay thế hoặc điều phối các request đó. |
| Replay | Gọi ingest với `update_live_cache=False`, tránh ghi đè live cache mới hơn. Tùy dữ liệu mà giảm cold-start, không bảo đảm luôn có đủ lịch sử. |
| Incident sử dụng | Serving chiếu/lọc theo tuyến, dùng source time để xét TTL 2700 giây. Snapshot rỗng hợp lệ khác lỗi nguồn và khác snapshot stale. |
| Vòng đời | Mode `external` tách tiến trình; `embedded` chạy poller cùng web; `disabled` không chạy poller. Launcher chọn external nhưng mặc định trực tiếp của app là embedded. |
| Lịch hoạt động | 04:45–22:30; ngoài giờ vòng poller không gọi cả thu GPS lẫn `_maybe_sync_incidents`. |

Serving độc lập với Speed về vòng đời và đường truy vấn khi các dữ liệu tĩnh/nguồn live vốn cần vẫn có. Thiếu Speed có thể thiếu đặc trưng ban đầu hoặc thiếu incident mới. Không đổi core ETA, bộ trích đặc trưng, model, policy hoặc vai trò của Speed để sửa các lỗi tích hợp.

## 4. Chi tiết lỗi và cách sửa tối thiểu

### F01 — Snapshot incident và epoch không cùng một phiên bản

**Vị trí:** [serving_service.py](../../modules/eta/serving/serving_service.py), `get_live_incidents_for_route` L1185–1274 và `get_station_eta` L972–996.

Hàm lấy raw snapshot, epoch và generation dưới `_incident_lock`, nhưng nhả khóa để projection. Khi generation đổi, đoạn cuối chỉ ngăn ghi cache; vẫn trả kết quả cũ. Sau đó `get_station_eta` đọc epoch bằng một lời gọi riêng. Cập nhật có thể chen vào giữa hai bước, kể cả khi kết quả lấy từ cache.

**Tái hiện:** snapshot A chứa LineString `old-line` ở 12:00:00. Trong lúc project A, nạp snapshot B rỗng ở 12:00:10. Hàm trả `old-line` với `fetched_at` của A; `_get_live_incidents_epoch()` ngay sau đó trả epoch B. Đây chính là cách caller đang ghép dữ liệu. Generation guard hiện tại chỉ bảo vệ cache, chưa bảo vệ giá trị trả về.

**Ảnh hưởng:** một request có thể tính đặc trưng bằng hình học/độ trễ của A nhưng tuổi/expiry của B; thậm chí dùng incident vừa được snapshot rỗng mới xóa. Request tiếp theo có thể tự sửa lại, nhưng request đang chạy đã nhận bộ dữ liệu không nhất quán.

**Sửa tối thiểu:** kết quả projection và source epoch phải lấy từ cùng snapshot/generation; caller không đọc epoch rời để ghép lại. Khi generation đổi trong lúc project, retry có giới hạn hoặc dùng trọn snapshot đã chụp với cùng metadata theo hợp đồng được chọn. Không giữ global lock xuyên suốt phép chiếu nặng. Giữ public DTO và công thức ETA. Đây là sửa biên incident bên trong `serving_service.py`; chỉ đổi storage adapter không loại bỏ được lỗi.

**Test phải thêm:** cập nhật A → B giữa projection và giữa đọc kết quả/epoch; B rỗng, B có dữ liệu và đường cache hit. Không cho phép geometry của A với epoch của B.

### F02 — Stop chưa xong nhưng mất tham chiếu thread; request đã xếp hàng vẫn tiếp tục

**Vị trí:** [speed_poller.py](../../modules/eta/serving/speed_poller.py), `stop` L153–165, `start` L126–151, `_run_timbus_gap_fill` L441–486. [speed_view_store.py](../../modules/eta/serving/speed_view_store.py), `SpeedViewSyncer.stop` L493–500, có cùng mẫu xóa tham chiếu sau join có timeout.

`join(timeout)` không bảo đảm thread đã chết. Poller vẫn đặt `_thread=None`; `start` lần sau xóa stop event dùng chung và tạo thread mới. Thread cũ bị đánh thức có thể tiếp tục vòng lặp. Probe xác nhận đồng thời hai thread sống; các thread của probe đã được join dọn sạch.

Một lỗi liên quan: gap-fill submit toàn bộ futures; `_query_one` không xét stop event trước khi gọi upstream. Với một worker thread và năm ứng viên, đặt stop event ngay trong request đầu vẫn có tổng năm request, bốn request được gửi sau stop.

**Ảnh hưởng:** có thể gọi nguồn/ghi dữ liệu sau khi health đã ghi `stopped`, chạy trùng poller, đóng store khi thread còn dùng hoặc không thoát đúng deadline. Lỗi shutdown Windows đã thấy trước đây cần được kiểm tra riêng; các probe này không chứng minh chúng là nguyên nhân duy nhất của timeout CLI.

**Sửa tối thiểu:** giữ tham chiếu thread còn sống; không clear/reuse stop event và start vòng mới khi vòng cũ chưa kết thúc; xét cancel trước request/ghi kết quả và hủy phần việc chưa chạy. Bảo đảm in-flight request có timeout, chỉ đóng resource sau khi không còn bên sử dụng. Kiểm tra tương tự với Syncer. Không cần framework lifecycle mới.

**Test phải thêm:** thread đang chặn → stop timeout → start; stop khi còn queued futures; callback về sau stop; kiểm tra không có request/publish mới ngoài hợp đồng dừng và không bỏ lại thread.

### F03 — GPS lỗi schema chặn lượt đồng bộ incident

**Vị trí:** [serving_service.py](../../modules/eta/serving/serving_service.py), `sync_from_speed_view` L1409–1468; `load_incidents` chỉ được gọi tại L1452, sau vòng ingest GPS. [speed_view_store.py](../../modules/eta/serving/speed_view_store.py), `fetch_batches_since` parse JSON chưa có cách cô lập payload lỗi.

**Tái hiện:** store trả một `busmap_route` có `payload=[{}]`; `BusVehicleDTO.model_validate` ném `ValidationError`; `load_incidents` không được gọi. Syncer background bắt lỗi toàn lượt và thử lại, nên batch lỗi chưa được giải quyết sẽ chặn lại ở mỗi vòng. Nếu lỗi xảy ra sau một prefix hợp lệ, prefix có thể đã được apply trong khi cursor chưa tiến.

**Ảnh hưởng:** incident bị ngừng cập nhật vì dữ liệu GPS lỗi, dù snapshot incident/kênh đọc incident vẫn khỏe. Không phải khẳng định input nguồn hiện tại thường phát sinh payload này; đây là lỗi cô lập khi gặp một payload sai/hỏng/version không tương thích.

**Sửa tối thiểu:** tách xử lý lỗi/tiến độ GPS và incident tại biên đồng bộ; xác thực trước ingest, báo batch/cursor lỗi rõ ràng. Chọn chính sách quarantine/retry có ghi nhận trước khi cho phép bỏ message; không âm thầm skip rồi báo đồng bộ đầy đủ. Không ACK/tiến cursor cho phần chưa apply. Không thay algorithm ETA để nuốt lỗi.

**Test phải thêm:** lỗi JSON, DTO sai schema và lỗi sau một prefix; incident vẫn cập nhật; cursor/ACK đúng; retry không tạo tác dụng lặp sai; batch rỗng hợp lệ không bị coi là lỗi.

### F04 — Snapshot incident cũ có thể làm lùi trạng thái nguồn

**Vị trí:** [serving_service.py](../../modules/eta/serving/serving_service.py), `ingest_live_incidents` L1110–1129; [speed_view_store.py](../../modules/eta/serving/speed_view_store.py), `save_incidents` L257–275, cũng overwrite không xét source time.

**Tái hiện:** ingest snapshot nguồn 12:00:00, sau đó nhận payload hợp lệ có `fetched_at=11:58:00` lúc nhận mới hơn. Source epoch giảm từ `1795842000` xuống `1795841880`, nội dung mới bị thay bằng nội dung cũ. Thời gian relay mới hơn không chứng minh nguồn mới hơn.

**Ảnh hưởng:** response/cache nguồn đến trễ hoặc phiên bản cũ có thể thay incident còn tươi, kể cả làm kết quả trở thành stale sớm. Replay hiện dùng `updated_epoch` của kho để quyết định nạp, nên chưa chặn được tình huống source time lùi.

**Sửa tối thiểu:** so sánh version/source time của snapshot đã nhận, không so riêng thời gian relay; snapshot rỗng mới hơn vẫn phải được nhận. Chốt rõ xử lý timestamp thiếu/hỏng và bản cùng timestamp; giữ timestamp đã có qua replay. Không cần catalog phân tán.

**Test phải thêm:** A mới → B cũ; B rỗng mới; nhận lại cùng bản; timestamp thiếu/hỏng. Kiểm tra cả raw snapshot, cache tuyến và TTL.

### F05 — Lỗi lưu incident chặn thu thập GPS

**Vị trí:** [speed_poller.py](../../modules/eta/serving/speed_poller.py), `run_once` gọi `_maybe_sync_incidents` tại L240; `save_incidents` ở L368 nằm ngoài phần bắt lỗi fetch.

**Tái hiện:** nguồn HF trả payload đúng, nhưng `save_incidents` ném `OSError`; `run_once` thoát trước khi gọi GPS fetch. `_last_incident_sync_epoch` chưa được cập nhật, nên lỗi kéo dài có thể lặp lại ở mỗi chu kỳ. Outer loop có bắt exception, nhưng bắt ở ngoài cả chu kỳ chưa bảo vệ được phần thu GPS.

**Ảnh hưởng:** một lỗi trên đường lưu snapshot incident có thể làm ngừng toàn bộ thu lịch sử chống cold-start, kể cả khi đường ghi GPS vẫn hoạt động. Không phải lỗi fetch HF thông thường: fetch đã được bắt riêng.

**Sửa tối thiểu:** cô lập lỗi relay/persist incident khỏi phần GPS, ghi trạng thái lỗi thành phần và retry hữu hạn theo lịch; không coi lỗi relay là snapshot rỗng hoặc xóa bản cũ. Không cần tạo tiến trình/service mới chỉ để tách hai try/except.

**Test phải thêm:** save incident lỗi nhưng GPS vẫn chạy; HF lỗi; snapshot hợp lệ rỗng; retry phục hồi; health phản ánh đúng lỗi thành phần.

### F06 — Bộ đếm RECOVERED_LIVE tăng cả khi ingest từ chối TimBus

**Vị trí:** [speed_poller.py](../../modules/eta/serving/speed_poller.py), `_classify_and_record` L405–415.

**Tái hiện:** có `tb_rec`, nhưng `ingest_speed_layer_timbus_hit` trả `None` vì thiếu shape/không đạt điều kiện projection. Code vẫn xóa cooldown, reset error streak, tăng `recovered_live` và trả `RECOVERED_LIVE`.

**Ảnh hưởng:** báo phục hồi dù không có quan sát hợp lệ được nhận. Có thể đánh giá sai tỷ lệ phục hồi/health. Không có bằng chứng rằng chính nhánh này đưa GPS không hợp lệ vào ETA; ingest đã từ chối nó.

**Sửa tối thiểu:** chỉ ghi nhận recovered sau khi có DTO hợp lệ; tách trường hợp packet có nhưng bị từ chối và xử lý miss/cooldown tương ứng. Không sửa ngưỡng projection để làm packet được chấp nhận.

**Test phải thêm:** packet hợp lệ; packet bị projection từ chối; không có packet; upstream error; persist lỗi. Bộ đếm phải phản ánh đúng kết quả thực.

## 5. Những điều đã kiểm tra nhưng không kết luận là lỗi mới

- `get_station_eta` có nhánh `else: inc_intervals=[]` và gọi `observe_incidents` để xóa đặc trưng incident khi danh sách rỗng; không báo lỗi thiếu nhánh này.
- `CausalFeatures`/projection tracker có luật loại cũ/trùng; điều đó không chứng minh mọi replay sau lỗi đều điền được khoảng trống lịch sử. Không sửa thuật toán tại đây chỉ để có một cờ ready đẹp hơn.
- Serving không có Speed vẫn có đường lấy live và ML/baseline hiện có; điều này đã được test. Không suy ra chất lượng/đặc trưng luôn bằng trường hợp có lịch sử nền.
- Cache live bảo vệ lookup/write, chưa coalesce các miss đồng thời. Probe hai request cùng key khi cache lạnh có hai upstream call. Đây là giới hạn concurrency hiện có, không là lý do giao request Serving cho Speed hoặc thêm coordinator nguồn vào đợt này.
- Health HTTP 200/`healthy` không chứng minh Speed còn đủ dữ liệu tươi. `waiting_external`, stale heartbeat và tuổi GPS là các trạng thái riêng.
- `prune_expired` chỉ xóa `speed_batches`; snapshot incident mới nhất vẫn ở bảng riêng, kể cả khi đã stale. Đây là hợp đồng hiện tại cần ghi nhận, không được tự áp TTL lịch sử GPS cho mọi loại dữ liệu khi thay backend.
- Phạm vi benchmark đã chạy không phải kiểm thử nguồn live ngoài Internet, website HA hoặc chất lượng dự báo mới. Không thay bằng chứng runtime bằng mô tả lý thuyết broker.

## 6. Kiểm thử đã chạy và phần chưa chạy

Lệnh tại root, dùng môi trường `.venv` hiện có:

```powershell
.venv/Scripts/python.exe -m pytest tests/eta tests/ingestion -q --disable-warnings --ignore=tests/eta/test_spec21_r3_browser_cors_blackbox.py -k "not launcher_exits_cleanly_after_one_ctrl_c and not f05_launcher_accepts_existing_server_health and not dod7_real_two_process_worker_smoke_and_clean_stop"
```

Kết quả: **118 passed, 4 deselected, 3 warnings, 88.58 giây**. Không phải toàn bộ suite repository. Đã bao gồm các test contract/parity ETA, temporal/projection, DoD-3/4, bootstrap, thiếu/unreadable view, incident relay và các test ingestion trong hai thư mục này.

Không chạy trong lượt này: tệp browser/CORS R3; hai trường hợp launcher Ctrl+C; trường hợp launcher với existing server; DoD-7 smoke hai process thật. Chúng khởi chạy process/browser/console ngoài nhóm probe cô lập. Timeout worker Ctrl+Break 8 giây từng được quan sát ở lượt trước vẫn là lỗi/hạn chế chưa được đóng; không cộng nó thành một test pass, không gán nguyên nhân khi chưa có log xác minh.

Các probe phụ lục chạy thành công và in ra chính hành vi lỗi. Chúng không sửa source/DB vận hành; không thay thế regression tests cần thêm khi sửa. Các thread giả lập đã được dừng/join. Không cài package hoặc dựng cluster mới.

## 7. Thứ tự sửa đề xuất, sau khi xem xét tài liệu này

1. F02: stop/cancel/lifecycle để không có vòng worker cũ còn hoạt động khi bắt đầu kiểm tra các lỗi khác.
2. F01 và F04: snapshot incident nhất quán, không lùi source version/time; giữ DTO và policy.
3. F03 và F05: cô lập lỗi hai đường GPS/incident; chốt cursor/retry/quarantine tại biên đồng bộ.
4. F06: sửa kết quả classification/health để số liệu kiểm chứng phản ánh dữ liệu thật.

Mỗi lỗi cần test tái hiện với kỳ vọng đúng trước khi sửa, patch nhỏ theo vị trí trên và chạy lại nhóm test bị ảnh hưởng. Giữ DoD-3/DoD-4 làm ràng buộc hồi quy xuyên suốt. Đây là thứ tự đề xuất, chưa phải các thay đổi đã thực hiện. Không tiến sang mở rộng SATA chỉ dựa vào 118 test cũ đang xanh.

## Phụ lục A — Probe tái hiện độc lập

Chạy đoạn Python sau bằng `.venv/Scripts/python.exe` từ root. Có thể lưu tạm ở workspace rồi chạy hoặc truyền qua stdin. Script dùng stub tại biên để gọi đúng phương thức hiện có; không fetch Internet và không viết DB. Kết quả dưới script là baseline lỗi, không phải kỳ vọng sau khi sửa.

```python
import json, threading, types
from datetime import datetime
from modules.eta.serving.serving_service import BusMapServingService
from modules.eta.serving.speed_poller import SpeedLayerPoller
from modules.eta.serving.dto import BusVehicleDTO
from config.system_config import TZ_HANOI

now = datetime(2026, 11, 28, 12, tzinfo=TZ_HANOI).timestamp()
iso = lambda t: datetime.fromtimestamp(t, tz=TZ_HANOI).isoformat()
bare = lambda: BusMapServingService.__new__(BusMapServingService)

def out(name, **values):
    print(json.dumps(dict(probe=name, **values)))

# F04: source time moves backwards.
s = bare()
s.ingest_live_incidents({'fetched_at': iso(now),
                        'incidents': [{'incident_id': 'new'}]}, now)
s.ingest_live_incidents({'fetched_at': iso(now - 120),
                        'incidents': [{'incident_id': 'old'}]}, now + 1)
out('F04', epoch=s._get_live_incidents_epoch(),
    ids=[x['incident_id'] for x in s._live_incidents_raw])

# F01: a legal interleaving replaces snapshot during projection.
s = bare()
old = {'incident_id': 'old-line', 'geometry_type': 'LineString',
       'coordinates': [[105.8, 21.001], [105.8, 21.003]],
       'length_meters': 200, 'delay_seconds': 120}
s.ingest_live_incidents({'fetched_at': iso(now), 'incidents': [old]}, now)

class HookShape:
    def project_directed_points_batch(self, *args, **kwargs):
        s.ingest_live_incidents({'fetched_at': iso(now + 10),
                                'incidents': []}, now + 10)
        return [(0, 100., 0.), (1, 300., 0.)]

s._get_shape_model = lambda *args: HookShape()
matched, fetched = s.get_live_incidents_for_route(1, 0, now + 10)
out('F01', returned_ids=[x.incident_id for x in matched],
    returned_fetched_at=fetched, epoch_after=s._get_live_incidents_epoch(),
    current_count=len(s._live_incidents_raw))

# F03: GPS DTO validation prevents the independent incident read.
s = bare()

class BadStore:
    incident_loads = 0

    def fetch_batches_since(self, *args, **kwargs):
        return [dict(kind='busmap_route', route_id=1, dir_int=0,
                     observed_epoch=now, payload=[{}])], 1, 's', 'db', False

    def load_incidents(self):
        self.incident_loads += 1
        return {'fetched_at': iso(now), 'incidents': []}, now

store = BadStore()
s._speed_view_store = store
s._speed_view_sync_lock = threading.Lock()
s._speed_view_last_seq = 0
s._speed_view_session_id = s._speed_view_db_id = None
s._speed_view_incidents_epoch = 0
try:
    s.sync_from_speed_view(now)
except Exception as error:
    out('F03', error=type(error).__name__,
        incident_loads=store.incident_loads, last_seq=s._speed_view_last_seq)

# F02a: timed-out stop forgets a live thread; restart creates another.
p = SpeedLayerPoller(types.SimpleNamespace(), now_fn=lambda: now,
                     stagger_delay_sec=0)
entered, release = threading.Event(), threading.Event()

def cycle(now_epoch=None):
    entered.set()
    release.wait(3)

p.run_once = cycle
p.start()
assert entered.wait(1)
t1 = p._thread
p.stop(timeout=.01)
forgot = t1.is_alive() and p._thread is None
p.start()
t2 = p._thread
overlap = t1.is_alive() and t2.is_alive()
p.stop(timeout=.01)
release.set()
t1.join(1)
t2.join(1)
out('F02a', forgot_alive_thread=forgot, two_threads_alive=overlap,
    cleanup_ok=not t1.is_alive() and not t2.is_alive())

v = BusVehicleDTO(id=1, plate='AUDIT', route_id=1, direction=0,
                 lat=21.02, lng=105.8, speed_kmh=10, updated_at=iso(now))

# F02b: stop event set by first call does not stop queued calls.
p = SpeedLayerPoller(types.SimpleNamespace(), now_fn=lambda: now,
                     timbus_workers=1, stagger_delay_sec=0)
calls = []

def fetch(**kwargs):
    calls.append(1)
    if len(calls) == 1:
        p._stop_event.set()
    return {}, 1, 0, None

p._timbus_fetcher = fetch
p._classify_and_record = lambda *args: 'ON_CORRIDOR_GAP'
p._run_timbus_gap_fill([(1, 0, 1, v, 90., 0.) for _ in range(5)], now)
out('F02b', requests_sent=len(calls), requests_after_stop=len(calls) - 1)

# F05: incident persistence failure prevents any GPS fetch.
gps_calls = []

class FailingIncidentStore:
    def save_incidents(self, *args):
        raise OSError('incident write failed')

    def append_busmap_batch(self, *args):
        gps_calls.append('gps_write')

svc = types.SimpleNamespace(ingest_live_incidents=lambda *args: 1,
                            get_poller_route_ids=lambda: [1])
p = SpeedLayerPoller(
    svc, now_fn=lambda: now, view_store=FailingIncidentStore(),
    incident_fetcher=lambda: ({'incidents': []}, None),
    route_fetcher=lambda *args: gps_calls.append('gps_fetch'))
try:
    p.run_once(now)
except Exception as error:
    out('F05', error=type(error).__name__, gps_calls=gps_calls)

# F06: rejected observation is still counted as recovered.
svc = types.SimpleNamespace(ingest_speed_layer_timbus_hit=lambda *args: None)
p = SpeedLayerPoller(svc, now_fn=lambda: now)
status = p._classify_and_record(1, 0, v, 0, object(), 0, None, now)
out('F06', status=status,
    recovered_count=p.get_health_snapshot()['counts']['recovered_live'])
```

Baseline quan sát, bỏ các dòng log Started/Stopped:

```json
{"probe":"F04","epoch":1795841880.0,"ids":["old"]}
{"probe":"F01","returned_ids":["old-line"],"returned_fetched_at":"2026-11-28T12:00:00+07:00","epoch_after":1795842010.0,"current_count":0}
{"probe":"F03","error":"ValidationError","incident_loads":0,"last_seq":0}
{"probe":"F02a","forgot_alive_thread":true,"two_threads_alive":true,"cleanup_ok":true}
{"probe":"F02b","requests_sent":5,"requests_after_stop":4}
{"probe":"F05","error":"OSError","gps_calls":[]}
{"probe":"F06","status":"RECOVERED_LIVE","recovered_count":1}
```

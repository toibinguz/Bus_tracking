# Kế hoạch triển khai SATA cho Speed và interface Serving

Ngày: 2026-12-09, Asia/Saigon. Trạng thái: **kế hoạch, chưa triển khai NATS**.

Thiết kế đi kèm: [speed-layer-sata.md](speed-layer-sata.md). Mốc code đã sửa và push: `f10baa13`. Mọi dấu `[ ]` dưới đây là công việc tương lai, không phải kết quả đã nghiệm thu.

## 1. Kết quả cần đạt và giới hạn

Speed vẫn chỉ làm hai việc nghiệp vụ: thu lịch sử quan sát để giảm cold-start và trung chuyển incident từ HF. Serving tiếp tục tự lấy BusMap/TimBus, tính đặc trưng và ETA. NATS không nhận yêu cầu refresh từ Serving, không quyết định khi nào Serving gọi nguồn và không làm điều kiện bắt buộc để Serving khởi động.

Mốc triển khai đầu gồm ba node NATS JetStream, một hoặc hai Speed worker, một Serving và hai reader kiểm thử interface. Demo chạy Docker trên một máy; có cấu hình triển khai cùng image trên nhiều máy có Docker. HDFS, core Serving, model, feature engine, policy, website HA và autoscaling nằm ngoài phạm vi.

Tập tuyến lấy từ code/dữ liệu tĩnh hiện có, dự kiến 48 tuyến × hai chiều. Không dùng con số 48 làm giả định bắt buộc trong code. Lịch nền mục tiêu 45 giây, HF 120 giây trong 04:45–22:30; lịch sử 3600 giây; incident hiệu lực 2700 giây theo tuổi nguồn. Đây là các ý nghĩa hiện có cần giữ, không phải cam kết nguồn ngoài luôn trả đúng hạn.

### 1.1. Những điều chỉnh sau khi đọc code đã sửa

| Chi tiết code | Quyết định cho kế hoạch |
|---|---|
| `_speed_view_last_seq`, `_speed_view_db_id` và writer session đang là các khái niệm riêng | Cursor NATS theo stream sequence/generation chung; worker restart hoặc đổi chủ tuyến không reset lịch sử toàn Serving. |
| `load_incidents()` trả payload cùng **thời gian nhận/ghi** | Giữ thời gian nguồn riêng; nội dung đổi dù hai timestamp bằng nhau vẫn phải tới reader. Không dùng timestamp làm revision duy nhất. |
| Projection incident trả kèm epoch nhất quán; GPS lỗi đã được cô lập | Giữ cả hai bảo đảm; mở rộng test sang lỗi đọc mạng và backlog GPS của adapter mới. |
| `_prev_active` phân biệt xe mất giữa hai lượt thành công; poller không ghi batch khi không có prepared vehicle | Cần `poll_result` nhỏ để phân biệt lượt thành công rỗng với lượt lỗi; đọc batch GPS cuối không đủ để khôi phục trạng thái này. |
| Replay TimBus với `update_live_cache=False` không điền `_tb_last_valid` | Phục hồi worker dùng service/cache riêng và context time gốc; không lấy nguyên đường replay của Serving rồi mặc định recent TimBus đã hồi phục. |
| Cooldown theo tuyến/chiều/biển số, circuit breaker theo toàn worker | Phục hồi cooldown còn hạn; chấp nhận reset circuit local khi đổi worker, không xây circuit/quota phân tán. |
| Stop giữ thread còn sống; callback muộn đã bị chặn; lỗi ghi TimBus có `PERSIST_ERROR` | Lớp lease, adapter và event loop phải giữ các bảo đảm này, không tạo thread/kết nối thay thế khi instance cũ chưa dừng. |
| Startup hiện bootstrap đồng bộ từ SQLite | Với mạng, initial connect/bootstrap phải có giới hạn và chạy nền; không chờ replay toàn bộ mới cho Serving phục vụ. |

### 1.2. Cách dùng AC và DoD

- **AC — Acceptance Criteria:** hành vi có thể kiểm chứng bằng input, thao tác và kết quả. Chỉ mô tả điều cần bảo đảm cho nhiệm vụ đó.
- **DoD — Definition of Done:** thay đổi và bằng chứng tối thiểu để đóng nhiệm vụ: diff đúng phạm vi, test/phép đo phù hợp, lệnh chạy và kết quả lưu lại.
- Một test có thể chứng minh nhiều AC; không viết một test cho mỗi câu nếu cùng một tình huống đã kiểm tra đủ. Không lặp toàn bộ suite ở từng bước.
- Đúng đắn dữ liệu, cô lập lỗi và độc lập Serving là điều kiện bắt buộc. Các số latency/throughput là mục tiêu profile ở mục 5; chưa đo thì ghi chưa đo. Không nới tiêu chí sau chạy để biến thất bại thành đạt.

## 2. Thiết kế tối thiểu được dùng để triển khai

### 2.1. Công cụ và phần việc không xây

Chỉ thêm NATS JetStream và client Python `nats-py`. SQLite hiện tại tiếp tục dùng được cho local dev. Dùng pytest đang có, Docker Compose, log JSON/CSV và script tổng hợp nhỏ. Không cần Kafka, Redis, SQL cluster, Kubernetes, service discovery, distributed permit, checkpoint toàn core, live journal, Prometheus/Grafana hay framework benchmark mới.

Giữ tên `SpeedViewStore` cho SQLite. Thêm một adapter NATS và một helper sở hữu công việc; chỉ tạo module khác khi thực sự có trách nhiệm tách biệt. Không tạo một hệ plugin hoặc nhiều tầng Port/Repository/Service cho vài thao tác I/O.

### 2.2. Kho và các loại dữ liệu

| Thành phần | Quy tắc |
|---|---|
| Stream `SPEED` | File storage, R=3, Limits retention, `MaxAge=3600s`, giới hạn dung lượng, `DiscardNew`. Không dùng ACK của reader để xóa lịch sử. |
| Subject `speed.route.<route_id>` | Cả hai chiều của một tuyến; tuần tự các message data và control trên cùng subject để dùng một CAS. |
| Subject `speed.incidents` | Một job relay riêng; cũng có control và snapshot data, reader phải phân biệt. |
| KV `SPEED_HEALTH` | Heartbeat từng worker session, TTL 60 giây; không lưu lease/quyền ghi trong KV này. |
| Data | `busmap_route`, `timbus_hit`, `incidents`; giữ payload và source/context time hiện có. |
| Control | `claim`, `renew`, `release`; không được đưa vào feature engine. |
| Metadata phục hồi | `poll_result`, `gap_result`; chỉ worker dùng, Serving bỏ qua có chủ đích tại adapter. |

Envelope chỉ cần schema version, kind, worker session, mã lần nhận việc, route/direction khi phù hợp, context time và payload. Dùng ID ổn định của cùng một lần publish để retry trong thời hạn ngắn; không tạo ID mới cho mỗi lần gửi lại. Không xây bảng receipt hoặc kiểm tra xung đột payload tổng quát.

Giới hạn message/page/pending, `MaxBytes`, dedup window, connect/publish/fetch timeout và phiên bản server/client được chốt sau P1 bằng fixture thật. Điểm khởi đầu: một trang chưa xác nhận trên mỗi reader, deadline publish không vượt thời gian giữ quyền cục bộ; dung lượng đủ một giờ của profile tải lớn nhất cộng headroom đã công bố. Không lấy ước lượng MB/RAM từ tài liệu cũ làm số liệu.

Limits retention và CAS là khả năng của broker; code ứng dụng chỉ sử dụng chúng. [Retention](https://docs.nats.io/learn/jetstream/retention-policies), [advanced publishing](https://docs.nats.io/learn/jetstream/advanced-publishing).

### 2.3. Sở hữu tuyến và incident

Hai worker ID ổn định trong cấu hình, mỗi worker có session mới khi chạy lại. Hash route ID xác định slot ưu tiên; slot kia nhận khi chủ vắng và lease cho phép. Job incident phân công tương tự. Heartbeat 5 giây, nghi ngờ worker vắng sau 15 giây; lease 30 giây, renew mục tiêu 10 giây. Đây là giá trị khởi đầu cần thử, không viết thành nhiều hệ cấu hình động.

`claim`, data và renew đều publish có expected-last-subject-sequence. Đọc owner từ message cuối qua API của stream leader. Renew chạy độc lập với việc HTTP đang chặn nhưng tuần tự publish cùng tuyến bằng khóa cục bộ. Sau claim của chủ mới, chủ cũ không thể tạo record mới bằng sequence cũ. Callback giữ mã lần nhận việc lúc tạo; không được lấy quyền mới để ghi callback của lượt cũ. Mất quyền/không chắc quyền thì dừng việc mới của job đó.

Hết lease mà chưa ai claim không được hiểu là quyền có thể tự kéo dài vô điều kiện; worker phải kiểm tra lại trước khi tiếp tục. Clock của host/broker cần được đồng bộ cho tính sống của lease; CAS quyết định thứ tự ghi khi hai bên tranh chấp. Thử pause vượt lease rồi resume trong P5/P8.

Không hứa exactly-once cho HTTP bên ngoài. Request đã gửi có thể trùng khi chuyển chủ; kết quả không ACK có thể bị mất; quyết định cooldown/circuit có thể thiếu sau crash. Tại profile hai worker, mỗi worker có một luồng gap-fill TimBus. Không đổi chính sách live của Serving để giảm số request này.

### 2.4. Interface và vòng đời reader

Giữ các phương thức hiện có: append BusMap/TimBus, save/load incidents, save/load health, fetch sau cursor, prune và close. NATS prune không tự xóa message; retention thuộc broker. Lease và metadata worker là helper nội bộ, không thêm vào core ETA. Có thể dùng một `Protocol` nhỏ để type-check, không cần lớp abstract với logic rỗng.

Tuple đọc hiện có vẫn được giữ; adapter chịu trách nhiệm ánh xạ:

| Giá trị | Nghĩa với NATS |
|---|---|
| `seq`, `new_seq` | Stream sequence; không dùng consumer sequence, không yêu cầu số liền nhau. |
| `session_id` | Định danh lịch sử ổn định của backend, không phải worker đang viết gần nhất. |
| `db_id` | Generation stream do bước provision quản lý; chỉ đổi khi lịch sử thật sự được tạo lại. |
| `session_reset` | Lịch sử thật sự đổi generation/reset sequence; không đặt chỉ vì đổi worker, mất consumer hoặc retention trong cùng generation. |
| Incident `(payload, updated_epoch)` | Snapshot cùng thời gian nhận/ghi gốc; source time nằm trong payload và quyết định tuổi hiệu lực. |

Mỗi Serving process mới tạo consumer riêng và bootstrap cửa sổ đang còn. Không tiếp tục offset durable của process đã chết khi RAM feature state của process mới đang rỗng. Reconnect/mất consumer trong cùng process tiếp tục từ cursor đã apply nếu còn trong retention; nếu không còn thì báo gap và đọc phần còn lại, không reset incident chỉ vì consumer được tạo lại. Hai reader không dùng chung queue group hoặc chia message lịch sử cho nhau.

GPS giữ một trang chưa xác nhận; lần gọi kế tiếp mang `last_seq` đã apply để ACK phần thành công. Khi chỉ apply prefix, phần lỗi/chưa apply phải được trả lại trước dữ liệu mới; không ACK toàn trang, không để redelivery làm phình buffer. Control hợp lệ được loại ở adapter; unknown schema/data không được âm thầm skip. Crash sau apply trước ACK được kiểm tra bằng replay có thể lặp, không đòi transaction giữa broker và RAM feature engine.

Payload lỗi giữ tiến độ GPS tại record đó và báo rõ sequence/lý do; incident và live vẫn chạy. Hướng dẫn vận hành chỉ cần cách tìm record, sửa producer/schema và khởi động lại reader khi cần. Nếu record đã hết retention thì xử lý như history gap; không xây DLQ/quarantine hoặc tự skip để che lỗi trong mốc đầu.

Incident có consumer/buffer riêng, không đứng sau cursor GPS lỗi. Trong cùng source timestamp, snapshot tới sau với nội dung khác có hiệu lực, kể cả rỗng; source cũ hơn hoặc timestamp sai bị loại theo quy tắc đã sửa. Chủ job incident mới cũng đọc snapshot hợp lệ còn trong log trước khi nhận payload nguồn tiếp theo, để không mất mốc source time khi đổi chủ. `load_incidents` không lấy mù message cuối subject vì đó có thể là renew. Phân biệt không có snapshot, snapshot rỗng hợp lệ, snapshot stale và lỗi kênh đọc trong chẩn đoán; không cần bốn exception mới.

### 2.5. Giới hạn sửa Serving

Được sửa wiring adapter, cấu hình/lifecycle trong `app.py`/worker/syncer, mapping cursor và cô lập lỗi I/O trong `sync_from_speed_view`. Chỉ thêm health cần để biết backend unavailable, lag, history gap, batch lỗi và worker sống. Không thêm tiêu chí ép dùng/chờ model.

Không viết lại `get_station_eta`, hợp nhất BusMap/TimBus, các tracker, feature engine, model hoặc policy. Replay của Serving tiếp tục `update_live_cache=False`; không xóa live cache, không thay source/context time bằng lúc replay. Mạng lỗi không được khóa luồng API live hoặc buộc Serving đợi Speed sẵn sàng.

## 3. Thứ tự công việc

```text
P0 baseline → P1 thử lõi → P2 ghi/contract → P3 đọc/replay → P4 Serving
                                      └→ P5 chia worker → P6 phục hồi
P4 + P6 → P7 demo Docker → P8 thử lỗi → P9 đo tải → P10 chốt bằng chứng/đa máy
```

Đây là thứ tự phụ thuộc, không yêu cầu thêm người/agent hoặc thực hiện song song. Mỗi bước nên tạo thay đổi đủ nhỏ để review và quay lại SQLite được.

### P0 — Chốt baseline và fixture

**Việc làm:** dùng `f10baa13` làm baseline sửa lỗi; chọn tuyến/xe có dữ liệu projection hợp lệ, chuẩn bị fixture có thứ tự thời gian và upstream giả lập. Cùng fixture cho SQLite/NATS; giữ case nguồn rỗng/lỗi, BusMap stale, xe biến mất, TimBus hit bị loại và incident đổi cùng timestamp. Ghi digest fixture, cấu hình thời gian, tập tuyến và artifact tĩnh cần cho worker/Serving.

**AC**

- [ ] Không gọi nguồn công cộng khi chạy contract, lỗi dữ liệu, failover hoặc benchmark tải.
- [ ] Fixture có đủ 180/300 giây cho case chứng minh giảm cold-start, và có case thiếu lịch sử để không suy ra luôn đầy đủ.
- [ ] Kết quả tham chiếu có quyết định gọi BusMap/TimBus, GPS/context time, incident source time và đặc trưng đang được test; không chỉ so số message.
- [ ] Liệt kê đúng giới hạn test hiện tại: nhóm đã chạy 131 passed; browser và bốn test CLI/process bị loại trừ chưa thành bằng chứng shutdown/HA.

**DoD**

- [ ] Fixture/lệnh chạy và kết quả baseline tái lập được từ repo; tái sử dụng fixture/test helper đang có nếu đủ.
- [ ] `test_speed_serving_audit_fixes.py`, DoD-3/4/5/6 và test first-station ETA hiện có giữ xanh; không nhân bản chúng thành một bộ mới cùng nội dung.
- [ ] Profile nghiệm thu ở mục 5 ghi rõ số tuyến, số xe, kích thước message, tài nguyên và mục tiêu đo trước khi chạy P9.

### P1 — Thử lõi NATS trước khi nối vào ứng dụng

**Việc làm:** Compose ba node/volume riêng; script nhỏ provision stream, health KV và generation. Pin version server/client cùng config. Thử CAS, dedup, reader độc lập và mất một node bằng client thật. Chưa sửa core ứng dụng ở bước này.

**AC**

- [ ] Xác nhận stream thực tế có file storage, R=3, retention một giờ và giới hạn tài nguyên đã đặt; restart container không mất volume.
- [ ] Hai client cùng claim một sequence: chỉ một record được tạo. Claim mới đã ACK: publish cũ bị từ chối; retry message ID cũ không sinh record mới dù trả lại ACK cũ.
- [ ] Mô phỏng không nhận PubAck sau khi broker đã lưu: retry cùng ID trong deadline không nhân record; timeout trước khi xác định kết quả được báo là chưa chắc, không báo thành công.
- [ ] Hai consumer độc lập cùng nhận lịch sử; ACK của reader A không xóa dữ liệu mà reader B/reader mới còn cần trong retention.
- [ ] Mất một node, kể cả node giữ stream leader: reconnect và ghi/đọc lại được; record đã ACK còn trong retention vẫn đọc được.
- [ ] Quyết định file sync được kiểm tra ở phiên bản đã pin. Phân biệt mất một container/node với mất điện/toàn bộ host; không suy ra durability ngoài phép thử.

**DoD**

- [ ] Một bộ lệnh thử lõi với log sequence/ID/ACK, cấu hình thực tế và kết quả; không chỉ mock API NATS.
- [ ] Có giới hạn message/page/pending, timeout, dedup và disk phù hợp fixture; lưu các giá trị đã chọn.
- [ ] Nếu CAS/ACK không đạt, sửa thử lõi hoặc chọn lại cơ chế đơn giản trước P2/P5; không chữa bằng check KV rồi publish không có bảo vệ.

### P2 — Contract và đường ghi NATS, một worker

**Việc làm:** thêm `NatsSpeedView`, factory backend nhỏ, dependency tùy chọn và vòng kết nối/event loop dài hạn. Giữ SQLite class/schema/chữ ký đang dùng. Ánh xạ BusMap/TimBus sang payload tương đương; incident/health theo contract hiện tại. Ban đầu chỉ một worker để tách lỗi transport khỏi chia việc.

**AC**

- [ ] Backend mặc định vẫn SQLite; disabled/SQLite chạy không cần server hoặc import client NATS bắt buộc.
- [ ] Timestamp GPS, context time, `bm_v` và `tb_rec` giữ đủ thông tin mà ingest thật dùng; không thay raw GPS bằng DTO dự báo ETA.
- [ ] Append chỉ thành công khi có PubAck xác định; retry hữu hạn, giữ ID/payload; queue đầy/oversize/kho đầy báo lỗi rõ, không tăng bộ đếm recovered.
- [ ] Incident có source time cũ/không hợp lệ không thay snapshot mới; snapshot hợp lệ rỗng và cùng timestamp đổi nội dung vẫn được chấp nhận. HF/ghi incident lỗi không dừng toàn lượt GPS.
- [ ] `save_health` của hai worker không ghi đè khiến một worker được hiểu là toàn cụm. Health lưu theo session, tổng hợp bởi reader; health không cấp quyền ghi dữ liệu.
- [ ] `close` đóng tài nguyên do adapter sở hữu; không tạo event loop/kết nối mới cho từng method call.

**DoD**

- [ ] Contract tests cùng input cho SQLite/NATS xác nhận payload và ý nghĩa kết quả, không ép hai backend có cùng internals/sequence số học.
- [ ] Có test lỗi publish/thất lạc ACK và lỗi ghi incident/TimBus ở biên adapter; tái sử dụng F05/F06 và các test sửa bổ sung khi được.
- [ ] Diff giới hạn adapter, wiring và dependency; không rename/refactor SQLite, không thêm service ngoài NATS.

### P3 — Reader GPS và incident độc lập

**Việc làm:** consumer theo reader process, bootstrap rồi tail; một trang pending; ACK theo cursor đã apply. Incident đọc riêng và duy trì snapshot mới nhất hợp lệ, có thể tiếp tục khi GPS lỗi/backlog. Adapter loại control/metadata, giữ chẩn đoán lỗi dữ liệu.

**AC**

- [ ] Hai reader đều nhận đủ dữ liệu ứng với cửa sổ fixture dù tốc độ đọc khác nhau; reader mới có RAM rỗng vẫn bootstrap dù process trước đã ACK.
- [ ] Input `[A hợp lệ, B lỗi, C hợp lệ]`: A apply một lần trong lượt, cursor dừng trước B; lần tiếp trả lại B/C, không làm mất C hoặc ACK vượt B. Incident mới vẫn tới Serving.
- [ ] Nhận lại message đã apply trong cùng process không nhân tác dụng; restart/process mới replay lại lịch sử theo contract mà không dùng offset cũ để bỏ lịch sử cần làm ấm.
- [ ] Renew/claim/poll_result/gap_result không trở thành GPS/incident; sequence bị ngắt bởi control hoặc filter không tự bị báo là mất quan sát.
- [ ] Cùng `fetched_at` và cùng `updated_epoch`, nội dung incident đổi từ có dữ liệu → rỗng → có dữ liệu đều được áp dụng đúng. Source time không được làm mới khi bootstrap/reconnect.
- [ ] Rỗng thành công, backend lỗi và không đủ lịch sử phân biệt qua chẩn đoán; reader chậm vượt retention/mất consumer báo `history_gap` rồi bootstrap phần còn lại, không báo đã hồi phục đủ đặc trưng.
- [ ] Buffer có giới hạn đã chốt ở P1, không tăng theo toàn bộ backlog; schema lỗi không tự tạo vòng retry nóng hoặc ACK bỏ qua.

**DoD**

- [ ] Test trên NATS thật cho fan-out, partial apply, redelivery, consumer mất và retention; retention ngắn chỉ trong fixture thử, không đổi config demo một giờ.
- [ ] Có so sánh snapshot/đặc trưng SQLite–NATS với thời gian kiểm soát cho dữ liệu giống nhau, bao gồm BusMap và TimBus.
- [ ] Có test GPS fetch lỗi và GPS payload lỗi, cả hai không chặn kênh incident còn khỏe; không chỉ test bộ decode JSON.

### P4 — Nối vào Serving tại biên I/O

**Việc làm:** cấu hình `SPEED_VIEW_BACKEND=sqlite|nats` bên cạnh mode embedded/external/disabled; NATS dùng external. Factory nhận seed URLs/auth; syncer khởi động kết nối/bootstrap nền, giới hạn thời gian chờ; health đọc chẩn đoán adapter có sẵn. Chỉ thay wiring và biên `sync_from_speed_view` khi cần cô lập I/O.

**AC**

- [ ] Serving khởi động khi NATS/Speed chưa chạy, endpoint ETA vẫn theo policy cũ với nguồn live fixture. Khôi phục backend không cần restart Serving.
- [ ] NATS không truy cập được/đang reconnect không thêm một lần chờ mạng dài vào mỗi request ETA, health hoặc debug incident; dùng trạng thái/snapshot cục bộ đã nhận khi phù hợp.
- [ ] DoD-3/4: quyết định gọi nguồn live độc lập; web focus không điều khiển Speed; replay giữ `update_live_cache=False`, không xóa cache hoặc ghi đè ping mới bằng ping cũ.
- [ ] Đổi worker/session không reset cursor/incident. Chỉ đổi generation có reset tương ứng, vẫn bảo toàn cache live và báo khoảng thiếu.
- [ ] Thiếu lịch sử/incident không bị biến thành yêu cầu bật/tắt model mới. TTL incident theo nguồn; snapshot–epoch nhất quán như bản sửa.
- [ ] Stop timeout không tạo syncer thứ hai; không đóng resource đang còn dùng rồi giả báo dừng sạch. Invalid config báo lỗi cấu hình phân biệt với backend tạm vắng.

**DoD**

- [ ] DoD-3/4/5/6 và test cold-start chạy với backend tương ứng; kiểm tra source-call trace thực, không chỉ HTTP 200.
- [ ] Test startup khi backend vắng rồi bật lại, và stop/start lúc sync đang chặn, có thread cleanup.
- [ ] Review diff xác nhận core projection/features/model/policy và live merge không bị thay đổi; ghi rõ mọi thay đổi nằm trong integration section của Serving.

### P5 — Chia tuyến và chuyển chủ giữa tối đa hai worker

**Việc làm:** thêm cấu hình worker ID/slot, heartbeat và helper claim/renew; poller chỉ duyệt tuyến đang sở hữu. HF relay chỉ chạy trên chủ job incident. Giữ điều kiện stale/mất xe/gần bến/cooldown trong poller, không viết scheduler nguồn live mới.

**AC**

- [ ] Một worker phục vụ toàn tập tuyến; thêm worker thứ hai chia mỗi tuyến vào một chủ ổn định. Hai chiều cùng chủ; không nhân lịch mục tiêu mỗi tuyến khi worker tăng.
- [ ] Hai slot cùng tranh tuyến/incident vẫn có thứ tự claim rõ; worker không được tự nhận quyền chỉ từ heartbeat, PID hoặc cache phân công.
- [ ] Ngoài 04:45–22:30 không gọi BusMap/TimBus/HF nền; heartbeat/renew control có thể tiếp tục mà không thay lịch nghiệp vụ.
- [ ] HTTP chậm không làm ngừng renew cho các tuyến còn giữ được quyền; không giữ global lock xuyên HTTP. Renew không chắc/lease hết thì ngừng phát request mới của job đó.
- [ ] Kill/pause worker A, B claim xong, resume A: callback A giữ token cũ không tạo record mới. A không refresh sequence rồi publish bằng quyền cũ.
- [ ] Mất ACK của claim/data không biến thành hai chủ hợp lệ hoặc publish callback sau lượt nhận việc mới. Owner phải được xác minh lại trước khi tiếp tục phần không chắc.
- [ ] Hai worker bình thường có tối đa hai gap-fill TimBus song song với cấu hình mỗi worker một thread; số request đang bay lúc bàn giao được ghi riêng, không cam kết quota tuyệt đối của nguồn ngoài.
- [ ] Stop khi còn queued request: không phát request mới từ hàng đợi, callback về muộn bị bỏ; không thể start poller mới khi thread cũ còn sống.

**DoD**

- [ ] Test hai process thực, có tranh quyền, long HTTP, pause/resume, kill và incident owner; lưu chủ/token/sequence để đối chiếu.
- [ ] Xác minh tổng tập tuyến được phủ, giao của tập chủ ổn định là rỗng, không có tuyến bị bỏ vĩnh viễn sau thay worker.
- [ ] Không thêm distributed semaphore, service registry hoặc bộ lập lịch fair; nếu fixture lộ vấn đề thì sửa cơ chế nhỏ nhất và thêm đúng test tái hiện.

### P6 — Phục hồi trạng thái worker vừa đủ

**Việc làm:** lưu `poll_result` sau lượt thành công/rỗng/lỗi, tham chiếu batch đã ACK nếu có; lưu `gap_result` với quyết định và thời gian cooldown. Chủ mới replay đúng tuyến, dựng lại service riêng, `_prev_active`, recent TimBus và cooldown còn hạn. Không dùng chung cursor với Serving.

**AC**

- [ ] Xe X có ở lượt thành công cuối, sau đổi chủ vắng ở lượt mới giữa tuyến: X vẫn vào nhánh gap-fill theo điều kiện cũ, nếu metadata/quan sát cần thiết còn trong log.
- [ ] Lượt thành công rỗng xóa prev_active tương ứng; lượt nguồn lỗi không giả làm snapshot rỗng. Batch có thể không tồn tại khi prepared rỗng, metadata vẫn phân biệt được kết quả lượt.
- [ ] TimBus mới nhận gần đây vẫn được nhận diện sau phục hồi worker theo thời gian nhận gốc; replay không gia hạn recent hit bằng thời gian restart.
- [ ] Cooldown còn hạn được giữ, hết hạn thì bỏ; circuit/error streak toàn worker khởi tạo local như đã công bố, không giả phục hồi circuit theo tuyến.
- [ ] Chết sau batch nhưng trước poll_result/gap_result chỉ phục hồi phần đã ACK; trường hợp không suy ra chắc chắn được báo thiếu trạng thái, không tạo GPS hoặc kết quả gap-fill giả.
- [ ] Replay worker không publish lại lịch sử, không đọc/sửa RAM của Serving và không nhận cả tuyến chưa sở hữu. Chuyển chủ nhiều lần không tích lũy task replay/consumer cũ vô hạn.

**DoD**

- [ ] Test xe biến mất, poll rỗng/lỗi, recent TimBus, cooldown và crash giữa hai publish bằng fixture cố định.
- [ ] Có phép đo thời gian làm ấm và độ phủ còn thiếu; không dùng câu “sau một nhịp 45 giây chắc chắn đủ 300 giây lịch sử”.
- [ ] Metadata giới hạn trong hai loại nêu trên; không serialize HMM/tracker/model hoặc biến log GPS thành kho checkpoint toàn trạng thái.

### P7 — Đóng gói Docker và cấu hình đa máy

**Việc làm:** Compose riêng cho Speed/NATS, không bắt HDFS/Spark chạy kèm. Pin image/client; mount volume từng NATS và artifact tĩnh cần thiết; external worker và Serving dùng cùng revision/artifact. Thêm bảng địa chỉ/cổng và ví dụ per-host Docker cho LAN.

**AC**

- [ ] Một lệnh khởi động demo từ hướng dẫn tạo ba node lưu trữ, hai worker, Serving và reader kiểm thử; kiểm tra được replica/owner/backend thực đang dùng.
- [ ] Restart một NATS giữ volume; worker/Serving không tự recreate stream khi broker vắng. Provision có thể chạy lại để kiểm tra config; không âm thầm purge/recreate lịch sử.
- [ ] Client dùng seed list; multi-host dùng địa chỉ advertise truy cập được từ mọi host/client, không dựa vào Docker bridge DNS khác máy.
- [ ] Cùng image chạy đa máy; chỉ thay inventory/network/volume/secret và artifact path, không sửa thuật toán/route để triển khai.
- [ ] Credential truyền qua cấu hình/secret, không commit vào repo; Serving không có quyền publish dữ liệu/claim. Quyền tạo/ACK/xóa consumer riêng là quản lý kênh đọc, không phải ghi dữ liệu nghiệp vụ.
- [ ] Có CPU/RAM/disk limits hoặc tài nguyên cấp rõ ràng; đo tổng peak gồm Python/WSL/container. Không khẳng định đủ RAM chỉ từ footprint của NATS.
- [ ] SIGTERM/Ctrl+C dừng theo deadline đã cấu hình, không traceback/resource đóng sớm; nếu không dừng kịp thì báo đúng trạng thái và Docker xử lý theo timeout, không ghi là clean stop.

**DoD**

- [ ] Hướng dẫn compose up, kiểm tra, tiêm lỗi, stop và giữ volume đã được chạy thử; lệnh reset dữ liệu tách riêng, có mô tả mất lịch sử.
- [ ] Smoke test worker + web thật và shutdown ở môi trường Docker mục tiêu; test Windows console nếu báo hỗ trợ launcher Windows. Những test trước đây bỏ qua phải được chạy ở môi trường phù hợp hoặc ghi chưa xác minh.
- [ ] Lưu cấu hình multi-host và checklist kết nối hai chiều; chưa có máy thật thì đánh dấu bước kiểm chứng host ở P10 còn mở.

### P8 — Thử lỗi tích hợp

**Việc làm:** chạy các ca T01–T09 ở mục 4 với fixture, đo mốc tiêm lỗi/ACK/recovery; dùng kill/pause/ngắt kết nối có kiểm soát, không cần framework chaos mới.

**AC**

- [ ] Mất một NATS bất kỳ: không mất record đã ACK còn retention; reader và writer tự tiếp tục với quorum còn lại.
- [ ] Mất hai NATS: kho báo unavailable/timeout hữu hạn; không ACK giả, không tạo cluster khác. Serving vẫn phục vụ đường live; phục hồi quorum thì đồng bộ lại theo cursor/cửa sổ còn lại.
- [ ] Mất worker: tuyến/incident có chủ mới; callback cũ không ghi được sau claim mới. Lỗi mất worker và lỗi node storage được thử riêng trước, không bắt buộc chịu đồng thời nhiều lỗi độc lập.
- [ ] Incident tiếp tục cập nhật khi GPS lỗi/chậm; HF lỗi giữ snapshot đã nhận đến đúng TTL, không xóa thành rỗng hoặc tự gia hạn tuổi nguồn.
- [ ] Reader chậm/restart/mất consumer/generation đổi không làm hỏng live cache hoặc báo lịch sử đầy đủ khi thiếu.
- [ ] Lỗi lưu TimBus vẫn có `PERSIST_ERROR`, recovered không tăng và health degraded; dừng giữa HF/TimBus không tái xuất hiện lỗi callback sau stop.

**DoD**

- [ ] Có evidence PASS/FAIL theo từng ca, không chỉ ảnh container đang chạy; có đối chiếu ID/sequence và kết quả Serving.
- [ ] Mọi lỗi tính đúng đắn tái hiện được được sửa và chạy lại ca bị ảnh hưởng trước P9; không cần lặp toàn bộ chaos suite khi chỉ sửa tài liệu.
- [ ] Thời gian phục hồi chỉ tính là đã đạt khi dữ liệu/đường đọc đã hoạt động, không tính từ lúc TCP reconnect hoặc health chuyển xanh.

### P9 — Đo S và Accessibility dưới tải tăng

**Việc làm:** so một/hai worker với upstream fixture và cùng cấu hình nghiệp vụ; một/hai reader độc lập; volume N và 5N bằng số xe/message tăng, giữ khoảng một giờ. Đo cả ghi và đọc đồng thời, bootstrap và tail riêng.

**AC**

- [ ] Công bố route-count, vehicle-count, message/byte rate, control overhead, thời gian fixture, tài nguyên từng worker và cụm lưu trữ. Tăng worker thực sự chia việc; không lấy việc tăng request nguồn mỗi tuyến làm tăng throughput hữu ích.
- [ ] Ở fixture có nghẽn xử lý: throughput hoặc thời gian hoàn tất cùng công việc cải thiện khi tăng worker cùng tài nguyên; mục tiêu ban đầu ≥1,5×. Nếu bị upstream hoặc broker giới hạn thì báo đúng nút thắt, chưa kết luận S từ phép đo đó.
- [ ] Tại profile volume 5N đã công bố, ghi và hai reader theo kịp steady-state, backlog không tăng không giới hạn; dữ liệu cần trong retention không bị xóa sớm vì dung lượng cấu hình thiếu.
- [ ] Ghi P50/P95 publish, fetch, commit-to-apply, bootstrap, backlog, CPU/RAM/disk/network. Kết quả nguồn thật tách khỏi tải giả và không dùng để tạo áp lực API công cộng.
- [ ] Đọc đồng thời không chia mất lịch sử; thiếu tài nguyên/thất bại latency được báo, không tự thêm sharding/cache/tool để che số liệu.

**DoD**

- [ ] Warm-up và ít nhất ba lượt cho các so sánh chính, lưu mẫu thô và script tính percentile; tổng mẫu/biên đo được ghi rõ.
- [ ] Bảng một/hai worker, một/hai reader, N/5N kèm cấu hình tài nguyên; không cần mọi tổ hợp của một ma trận khổng lồ nếu không trả lời thêm câu hỏi nghiệm thu.
- [ ] Kết luận riêng: scale worker/interface, xử lý volume tăng trong profile, availability kho. Không dùng R=3 làm bằng chứng tăng năng lực ghi/dung lượng bằng thêm storage node.

### P10 — Chốt nghiệm thu và thử host thật khi có môi trường

**Việc làm:** gom cấu hình/lệnh/log/số liệu trong `docs/bao-cao/kiem-chung/` theo revision; cập nhật bảng kết quả SATA. Dùng inventory P7 chạy ba node storage trên ba host có Docker khi có máy; thử mất trọn một host lưu trữ và tiếp tục ghi/đọc từ host còn sống.

**AC**

- [ ] Mỗi kết luận S/A/T/A có test/phép đo và phạm vi lỗi tương ứng; test chưa chạy/fail đều ghi rõ, không suy từ kế hoạch.
- [ ] Docker một máy chỉ kết luận lỗi container/process. Chỉ sau thử host thật mới kết luận chịu mất một host lưu trữ; không tuyên bố HA toàn Serving.
- [ ] Rollback backend về SQLite/disabled có hướng dẫn, không yêu cầu sửa core hoặc đổi model; không hứa tự di trú/copy dữ liệu NATS về SQLite.
- [ ] Tài liệu nêu mất dữ liệu ngoài retention, mất quorum, thiếu artifact tĩnh/nguồn live và giới hạn tối đa hai worker là các điều kiện vận hành của mốc đầu.

**DoD**

- [ ] Có bảng AC hoàn tất/chưa đạt/chưa chạy, link evidence và commit code/config/fixture, tránh copy log dài vào nhiều tài liệu.
- [ ] Lệnh dựng lại demo và tính lại số liệu dùng được; reviewer có thể xác minh mà không cần nhớ hội thoại.
- [ ] Nếu chưa có ba host, đóng được phần demo Docker đã kiểm chứng và để riêng nghiệm thu host là **chưa chạy**; không đánh dấu toàn bộ mục tiêu đa máy đã hoàn tất.

## 4. Bộ tình huống tích hợp tối thiểu

Không tạo một hệ đánh số test thứ hai trong code; các ID này chỉ để map evidence và gộp AC.

| ID | Chuẩn bị và thao tác | Kết quả quan sát cần có | Chứng minh |
|---|---|---|---|
| T01 | Cùng fixture qua SQLite/NATS; một/hai reader; restart reader với RAM rỗng | Payload/time/đặc trưng theo cùng contract, mỗi reader đủ lịch sử, cold-start giảm khi fixture đủ | T, A-I/O, P2–P4 |
| T02 | Serving live có ping mới; replay cũ/trùng; đổi worker; đổi generation riêng | Không ghi đè/xóa live cache, source-call trace giữ DoD-3/4; chỉ generation thực làm reset | T, P3–P5 |
| T03 | GPS valid-prefix rồi poison hoặc fetch lỗi/backlog; incident mới/rỗng/cùng timestamp | Cursor không vượt phần chưa apply; incident vẫn cập nhật; schema lỗi thấy được | A-I/O, T, P3–P4 |
| T04 | GPS đang chạy, HF lỗi/incident persist lỗi; TimBus reject/persist lỗi | GPS tiếp tục; snapshot cũ không bị xóa; không đếm recovered giả, degraded đúng | A-availability, P2/P8 |
| T05 | Dừng lúc HF/TimBus bị chặn và còn queued request; start lại trước thread thoát | Không thread trùng, không request queued/callback muộn sau stop; đóng tài nguyên đúng vòng đời | A-availability, P4/P5/P7 |
| T06 | Kill/pause owner; xe biến mất; B tiếp quản; A resume; ACK bị thất lạc | Chủ cũ không tạo record mới; phục hồi trạng thái đủ theo log, phần thiếu được báo | S, A-availability, P5/P6 |
| T07 | Publish có ID/ACK; kill từng NATS gồm leader; sau đó thử mất quorum riêng | ACKed record còn; phục hồi đọc/ghi; không quorum thì lỗi hữu hạn, live Serving còn chạy | A-availability, P1/P8 |
| T08 | Reader dừng vượt retention, mất consumer; đầy stream/buffer; create generation mới có chủ đích | history gap/oversize/full/unavailable phân biệt; không bỏ dữ liệu rồi báo đầy đủ hoặc tạo cluster thay thế | A-I/O, A-availability, P3/P8 |
| T09 | Upstream fixture N/5N, một/hai worker, một/hai reader | Chia việc, coverage, latency/backlog/tài nguyên đo được; volume tăng không làm I/O mất kiểm soát trong profile | S, A-I/O, P9 |

Hai chữ A trong SATA được ghi rõ là I/O và availability để tránh nhầm. T05 trong Docker không thay thế test Windows console; T07 container không thay thế mất host thật.

## 5. Profile và ngưỡng đo

Đây là **mục tiêu khởi đầu**, cần chốt cấu hình sau P1 và trước P9. Chạy sai profile, timeout do harness hoặc máy thiếu tài nguyên thì ghi kết quả chưa hợp lệ/chưa đạt; không tuyên bố đạt bằng cảm giác UI mượt.

| Đại lượng | Mục tiêu khởi đầu | Biên đo/giới hạn |
|---|---|---|
| N → 5N | Volume tăng ở cùng cửa sổ một giờ, hai reader theo kịp | Ghi số xe/message/byte thực, không chỉ nhân route ID nhưng không tạo thêm payload. |
| Một → hai worker | ≥1,5× throughput hữu ích khi fixture gây nghẽn xử lý | Tài nguyên worker tăng tương ứng; lịch mục tiêu mỗi tuyến giữ nguyên; cần đủ tuyến để chia. |
| Publish P95 | ≤500 ms | Từ gọi append đến PubAck, gồm serialize/network; tách retry/failure khỏi success latency. |
| Fetch P95 | ≤250 ms khi đã có backlog | Từ gọi fetch đến nhận batch, không gồm thời gian cố ý chờ lúc không có dữ liệu; không dùng cache hit rỗng làm mẫu. |
| Commit-to-apply P95 | ≤5 giây trong steady-state | Từ PubAck/sequence được ghi nhận tới Serving đã apply; không đo từ lúc GPS được tạo ở upstream. |
| Kho phục vụ lại khi mất một node | ≤30 giây | Từ tiêm lỗi đến read/write thành công và tiếp tục được; có thể vẫn phục vụ ngay. |
| Tuyến có dữ liệu mới sau mất worker | ≤90 giây | Trong giờ hoạt động, nguồn fixture khỏe, còn worker đủ tải; gồm phát hiện/claim/phục hồi/poll. |
| Bootstrap/đặc trưng hồi phục | Đo và báo riêng | Không hứa bằng TCP reconnect hoặc một poll; test thiếu lịch sử phải tiếp tục báo thiếu. |
| Bộ nhớ/disk | Trong giới hạn công bố, backlog không tăng vô hạn | Ghi tổng và peak theo process/container/host; không hardcode giả định NATS chỉ tốn vài trăm MB. |

Nếu không đạt ngưỡng hiệu năng: xác định nút thắt, điều chỉnh cấu hình/implementation nhỏ rồi đo lại. Không đổi ý nghĩa timestamp, bỏ kiểm tra dữ liệu, tăng lịch gọi nguồn hoặc sửa policy ETA để đạt số. Nếu phải đổi mục tiêu theo phần cứng, lưu rõ profile mới và kết quả cũ; không gọi lượt cũ là đạt.

## 6. Điều kiện chốt và những việc cố ý để sau

Mốc SATA-Speed demo được chốt khi P0–P9 có bằng chứng đúng đắn, tải đo được, và P10 công bố đúng phạm vi container. Tuyên bố đa máy/chịu mất host cần evidence host thật; cấu hình sẵn chỉ chứng minh khả năng chuẩn bị triển khai. Một stream R=3 có thể xử lý volume profile tăng và chịu mất một node, nhưng chưa chứng minh horizontal storage sharding.

Chưa làm: nhiều hơn hai worker, quota toàn tài khoản upstream, HA API/Serving, scale-out dung lượng bằng chia stream, exactly-once HTTP, transaction nhiều event, phục hồi toàn core state, hồi phục lịch sử đã hết TTL, sửa batch/HDFS hay huấn luyện lại model. Chỉ đưa việc nào trở lại khi phép thử hoặc yêu cầu mới chỉ ra nó cần thiết.

Các sửa lỗi đã có không bị mở lại thành một dự án refactor: giữ test hồi quy, sửa đúng biên khi thêm transport/đa worker. Không yêu cầu thêm bảng dữ liệu, dịch vụ hoặc telemetry framework chỉ để đánh dấu đủ AC/DoD.

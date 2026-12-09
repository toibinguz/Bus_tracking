# Speed Layer SATA — thiết kế tối thiểu

Ngày: 2026-12-09, Asia/Saigon. Trạng thái: thiết kế, chưa triển khai/nghiệm thu. Bản này thay phương án YugabyteDB trước đó; đã đối chiếu lại sau commit sửa lỗi `f10baa13`.

Phân rã công việc, AC và DoD: [kế hoạch triển khai](speed-layer-sata-implementation-plan.md). AC là hành vi cần đạt; DoD là bằng chứng hoàn tất công việc. Các mốc hiệu năng dưới đây là mục tiêu đo trên profile công bố, chưa phải số liệu thực tế.

## 1. Phạm vi và bất biến

| SATA | Điều cần chứng minh |
|---|---|
| Scalable | Thêm Speed worker chia được việc; nhiều bên đọc lịch sử độc lập; có số liệu tải và tài nguyên. |
| Accessible | Đọc lịch sử/tail trong lúc ghi vẫn hiệu quả; buffer và thời gian chờ có giới hạn. |
| Transparent | Cùng hợp đồng cho SQLite local và NATS qua mạng; ETA không biết vị trí node. |
| Available | Kho Speed chịu mất một node lưu trữ/một worker; Serving vẫn hoạt động theo đường riêng khi Speed lỗi. |

Mức đầu: tập tuyến hiện có do `get_poller_route_ids()` trả về, dự kiến 48 tuyến, 1–2 Speed worker, ba node NATS và một Serving hiện có. Không hardcode 48 vào thuật toán chia tuyến. Dùng hai reader độc lập để đo interface; có thể chạy thêm một Serving nguyên trạng khi đủ tài nguyên, không thiết kế HA cho toàn Serving. Demo Docker một máy; giữ cấu hình địa chỉ/volume cho nhiều máy có Docker. Chưa làm autoscaling tùy ý, chia nhỏ tuyến hoặc storage sharding. Replication R=3 không tự chứng minh tăng throughput/dung lượng bằng cách thêm server. Bằng chứng S là xử lý được volume tăng trong profile thử và chia việc/đọc độc lập; không tuyên bố kho đã scale-out ghi/dung lượng vô hạn.

Giữ hành vi trong [Serving](../../modules/eta/serving/serving_service.py), [poller](../../modules/eta/serving/speed_poller.py) và [kiểm thử DoD-3/DoD-4](../../tests/eta/test_speed_layer_decoupling.py):

- Speed quét nền 45 giây để có lịch sử vận tốc 180/300 giây; TimBus chỉ gap-fill theo điều kiện worker, kể cả khi không có người xem.
- Serving tự lấy BusMap và hợp nhất TimBus cho truy vấn hiện tại; nhịp gợi ý 5/15 giây không chuyển thành việc refresh của Speed.
- Replay dùng `update_live_cache=False`, không xóa cache live, không thay snapshot mới bằng snapshot cũ và không đổi quyết định gọi nguồn. Web focus không thay quyết định thu thập Speed.
- Mỗi Serving có lịch sử/cursor riêng và chỉ đọc kho Speed. Giữ core projection, đặc trưng, baseline, model, ETA policy và ý nghĩa timestamp trong payload.

Speed có hai vai trò nghiệp vụ: **giảm cold-start bằng lịch sử quan sát** và **trung chuyển snapshot incident**. Worker tái sử dụng `BusMapServingService(load_model=False)` để chuẩn bị quan sát/chiếu điểm và gap-fill; việc dùng chung class không biến nó thành bên dự báo ETA hoặc điều phối request của Serving.

Đường incident hiện tại là HF → `_maybe_sync_incidents` (nhịp 120 giây) → `save_incidents` → `load_incidents`/`ingest_live_incidents` tại Serving. Speed không gọi TomTom API trực tiếp; Serving tiếp tục chiếu/lọc incident theo tuyến khi sử dụng. Giữ nguyên snapshot nguồn, kể cả snapshot rỗng hợp lệ; lỗi tải không được xóa snapshot đã có. Không thay timestamp `fetched_at` bằng thời gian replay để làm mới tuổi dữ liệu; TTL hiệu lực hiện tại là 2700 giây.

Vòng poller hiện chỉ chạy nghiệp vụ trong 04:45–22:30; ngoài giờ, cả quét GPS và `_maybe_sync_incidents` đều không được gọi. Giữ lịch này; tách quyền sở hữu job incident không tự biến nó thành dịch vụ lấy nguồn 24/7. TTL lịch sử 3600 giây khác TTL incident 2700 giây và heartbeat worker.

Serving độc lập về vòng đời và đường truy vấn, với điều kiện dữ liệu tĩnh/nguồn live mà nó vốn cần vẫn có: tự lấy live, tích lũy đặc trưng và dùng ML/baseline theo policy hiện có. Thiếu Speed có thể thiếu lịch sử lúc đầu hoặc thiếu incident mới; không bảo đảm chất lượng/đặc trưng giống lúc có Speed. Snapshot incident đã nhận chỉ được dùng trong thời hạn, không tự lấy incident mới từ HF/TomTom trong Serving.

Phạm vi sửa tại Serving chỉ là adapter, wiring/lifecycle và mapping giao thức đọc sang hợp đồng có sẵn. Không viết lại `get_station_eta`, hợp nhất BusMap/TimBus, tracker/feature engine, policy, model hoặc thêm điều kiện bật/tắt ML. Không thêm router, load balancer, failover API endpoint hoặc coordinator nguồn live cho Serving.

HDFS đã chạy theo xác nhận của người dùng; thu lại số liệu/thử lỗi HDFS là việc riêng. Hiện chỉ thiết kế, không cài phần mềm hoặc sửa runtime.

## 2. Một hệ thống mới: NATS JetStream

Chỉ thêm NATS và client Python `nats-py`; giữ SQLite cho local dev. Không thêm SQL cluster, Redis, Kafka, etcd, Kubernetes hoặc HTTP gateway cho Speed.

```mermaid
flowchart LR
  U[BusMap / TimBus] -->|thu nền| W[Speed worker chia tuyến]
  W --> N[(NATS JetStream: 3 node)]
  N -->|lịch sử + snapshot incident| S[Serving hiện có]
  U -->|request live riêng| S
  B[Baseline + model cùng định danh] --> S
```

| Thành phần | Cấu hình/mục đích |
|---|---|
| Một stream `SPEED` | File storage, R=3, `LimitsPolicy`, `MaxAge=3600s`. ACK của Serving không xóa lịch sử [1]. |
| `speed.route.<route_id>` | Một subject mỗi tuyến gồm cả hai chiều; chứa dữ liệu và control: `claim`, `renew`, `release`, `busmap_route`, `timbus_hit`, `poll_result`, `gap_result`. |
| `speed.incidents` | Job snapshot riêng, sở hữu theo cùng quy tắc; chỉ message incidents là dữ liệu, các message lease là control. |
| Một KV bucket `SPEED_HEALTH` | R=3, TTL 60 giây, heartbeat 5 giây theo worker session; xét worker sống qua heartbeat trong 15 giây. Health không cấp quyền ghi. |

Envelope có schema version, owner session, mã lần nhận việc và payload/context/source timestamps. Producer chờ PubAck; retry cùng kết quả dùng cùng `Nats-Msg-Id`, deadline và dedup window đã cấu hình [2]. Control không được ingest vào đặc trưng. `claim`/`renew`/`release` luôn mang owner và mã lần nhận việc; data/control tiếp theo cũng mang chúng để đọc message cuối xác định được quyền hiện hành.

Đo byte/giây để chọn `MaxBytes` dư tải, gồm cả control. Khi đầy dùng `DiscardNew` và báo lỗi; không tự xóa lịch sử trước một giờ. File sync phải pin cùng phiên bản; ưu tiên `sync_interval: always` cho demo tải nhỏ nếu phiên bản đã kiểm chứng hỗ trợ. Quorum và đồng bộ đĩa là hai bảo đảm khác nhau [3]. RAM và latency phải đo, không dùng ước tính vài trăm MB/vài trăm ms làm kết quả.

## 3. Chia việc và chốt đúng đắn tối thiểu

### 3.1. CAS có sẵn trên cùng subject

Không đặt lease ở KV rồi mặc định publish sang stream khác được bảo vệ. Dùng `Nats-Expected-Last-Subject-Sequence` trên chính subject của tuyến [2]: đổi chủ, renew và dữ liệu cùng đi qua một CAS. Message cuối cho biết owner/lần nhận việc; timestamp broker cộng 30 giây là hạn lease, renew mỗi 10 giây. Đồng hồ host phải đồng bộ.

```text
Claim: đọc message cuối; chỉ nhận khi chưa có chủ, đã release hoặc hết lease.
       Publish claim với expected sequence vừa đọc; phải có PubAck.
Ghi/renew: khóa cục bộ theo tuyến, kiểm tra vẫn cùng lần nhận việc.
          Publish với sequence mới nhất đã xác nhận; cập nhật từ PubAck.
Conflict: đọc lại; nếu owner/lần nhận việc đổi thì dừng và bỏ callback cũ.
          Không lấy sequence mới để gửi tiếp bằng quyền cũ.
```

Sau claim mới, publish giữ sequence cũ bị broker từ chối. Renew và publish cùng worker phải tuần tự theo tuyến. Callback upstream giữ mã lần nhận việc lúc được tạo; mất quyền rồi nhận lại không biến callback cũ thành kết quả của quyền mới. Mất kết nối/renew kịp thời thì ngừng request nền mới, không dựa vào heartbeat để tiếp tục ghi.

Nếu mất PubAck, retry đúng ID trong deadline/dedup window; không xác định được kết quả thì đọc lại trạng thái và dừng phần việc đang nghi ngờ. Không retry dữ liệu cũ sau đổi chủ. HTTP bên ngoài không có exactly-once; request đang bay có thể chồng lấn lúc bàn giao, nhưng callback mất quyền không được tạo publish mới.

Phải chứng minh cơ chế này trên NATS thật trước khi chia tuyến. Nếu client/version chưa thực hiện đúng CAS và ACK thất lạc, dừng tích hợp; không thay bằng check-then-publish riêng rẽ. Không xóa/recreate stream khi worker chạy; worker không tự tạo stream khi mất kết nối. Restore/toàn cụm tạo lại stream là thao tác dừng worker và khởi tạo generation mới.

### 3.2. Phân tải và nguồn dữ liệu

Dùng danh sách worker ID cấu hình sẵn, tối đa hai slot; hash ổn định của route ID quyết định slot ưu tiên. Nếu slot đó không sống, slot còn sống nhận việc sau khi lease cho phép. Không xây dịch vụ đăng ký worker hoặc autoscaler. Chủ cũ ngừng việc mới/release khi bàn giao; worker khác nhận tuyến hết lease. CAS mới quyết định quyền ghi, heartbeat chỉ gợi ý phân công. Job incidents cũng có một chủ để tránh mọi worker tải cùng snapshot. Renew/heartbeat chạy độc lập với các HTTP call có thể chậm; cùng một tuyến vẫn tuần tự publish.

Profile đầu tối đa hai worker, mỗi worker `timbus_workers=1`; còn một worker thì gap-fill tuần tự. Không có distributed permit hoặc fair scheduler. Hai worker khỏe có tối đa hai gap-fill song song; không coi đây là giới hạn tuyệt đối cho HTTP đang bay lúc chuyển chủ. Có timeout và đo số request chồng lấn. Thêm worker không tăng lịch quét mỗi tuyến. Tăng quá hai worker/ngân sách nguồn cần cấu hình và phép đo mới.

Giữ điều kiện stale, xe mất giữa tuyến, gần bến, cooldown và circuit breaker của poller. Không dùng cache/focus Serving để bỏ qua xe Speed. Không tuyên bố quota của tài khoản upstream được bảo đảm chỉ từ cấu hình số thread.

### 3.3. Phục hồi từ log, không checkpoint toàn bộ

Worker nhận tuyến replay log của đúng tuyến đó để làm ấm service riêng; không serialize RouteHMM, MacroSpeedTracker, CausalFeatures hay model. Không dùng cursor của Serving hoặc phát lại thành publish mới. Replay tại Serving luôn `update_live_cache=False`; phục hồi service riêng của worker phải khôi phục được dữ liệu TimBus gần nhất mà `get_recent_timbus_plates()` dùng. Chỉ dùng `update_live_cache=True` trong service của worker khi cần tái dựng cache riêng này, theo đúng context time đã lưu; không chia RAM/cache với Serving. Chỉ bổ sung metadata mà log quan sát chưa đủ để tái dựng:

- `poll_result` phân biệt poll có xe/rỗng/lỗi; tham chiếu batch đã ACK khi có, giúp lấy lại `prev_active`. Không tạo GPS giả hoặc đổi cách Serving ingest snapshot rỗng.
- `gap_result` giữ phân loại và mốc hết cooldown; chỉ khôi phục phần còn hạn. `timbus_hit` đã chứa dữ liệu lần TimBus gần nhất của worker.

`_error_streak` và circuit breaker hiện là trạng thái toàn worker, không phải theo tuyến. Giữ cơ chế trong lúc worker chạy; khi worker mới nhận tuyến, chấp nhận khởi tạo lại hai trạng thái này. Không dựng circuit breaker phân tán hoặc giả vờ chuyển nguyên trạng một circuit toàn worker sang từng tuyến. Khoảng thiếu metadata do chết giữa hai publish được báo thiếu trạng thái; không cần transaction nhiều message để bảo toàn một quyết định gap-fill.

Chết giữa lượt chỉ phục hồi phần đã ACK; có thể lặp một truy vấn hoặc thiếu một poll. Các khoảng thiếu phải thấy được, không báo đủ lịch sử. Phải thử xe biến mất trước lúc worker chết: không có `prev_active` thì một lượt poll mới không tự tìm lại xe đó. Không hứa đủ cửa sổ 180/300 giây sau một nhịp 45 giây.

## 4. Interface nhỏ và Serving

Giữ một hợp đồng `SpeedView` gần [SpeedViewStore](../../modules/eta/serving/speed_view_store.py): append BusMap/TimBus, save/load incidents, save/load health và đọc batch sau cursor, cùng lifecycle đóng tài nguyên. Giữ tên class SQLite hiện tại `SpeedViewStore`; thêm `NatsSpeedView`, không rename/refactor SQLite chỉ để đồng bộ tên. Payload nghiệp vụ của hai adapter tương đương; SQLite không cần lưu thêm NATS envelope hay lease. `prune_expired` của NATS không xóa thủ công vì broker đã có retention. Claim/renew/release và metadata phục hồi là helper nội bộ worker/adapter, không lộ vào ETA.

Giữ chữ ký/kết quả đọc mà `sync_from_speed_view` đang dùng: `fetch_batches_since(last_seq, known_session_id, min_epoch, known_db_id)` trả `(batches, new_seq, session_id, db_id, session_reset)`; `load_incidents` trả `(payload, updated_epoch)` hoặc `None`. `updated_epoch` là lúc nhận/ghi snapshot, không phải source age; TTL incident dùng `fetched_at` hợp lệ, hoặc thời gian nhận gốc nếu nguồn thiếu timestamp theo quy tắc hiện có. Adapter ánh xạ sequence/generation và metadata NATS vào hợp đồng này; Serving không giải mã NATS consumer hoặc control message. ACK của trang trước có thể được adapter xác nhận khi lần gọi kế tiếp nhận `last_seq` đã tiến; không ACK dữ liệu trước khi Serving đã apply thành công hoặc thêm protocol ACK vào core ETA.

Đối với NATS, `seq` là **stream sequence**, `db_id` là generation của stream do bước khởi tạo quản lý. `session_id` trong tuple là định danh lịch sử ổn định của backend; session riêng của worker chỉ nằm trong từng record/health. Thêm, dừng hoặc thay worker không đổi generation, không đặt lại cursor và không cho phép incident cũ vượt snapshot mới. Lỗ số sequence do control, incident hoặc filter không tự chứng minh mất GPS. Tạo lại consumer/cửa sổ đọc khác với reset generation của lịch sử; không suy reset từ PID/session của writer.

Thuật toán ETA giữ nguyên; chỉ đổi wiring, cursor và lifecycle tại biên I/O. NATS client quản lý kết nối/event loop trong adapter, có timeout/buffer hữu hạn và đóng sạch; không gọi `asyncio.run` cho từng thao tác hoặc viết lại FastAPI.

- Mỗi Serving process mới dùng pull consumer riêng từ thời gian broker `now - 3600s`, replay nhanh rồi tail bằng chính consumer đó. Không resume offset của process cũ khi feature state trong RAM mới còn rỗng. Reconnect trong cùng process tiếp tục cursor đã apply. Không dùng queue group/WorkQueue chia lịch sử giữa Serving [1]. Timestamp broker không thay event/context time trong payload.
- Cursor chỉ cần stream sequence và định danh lần tạo stream. Không vector watermark H hoặc token hết hạn 30 giây. Fetch theo lô nhỏ; chọn giới hạn số message, kích thước message và pending sau thử lõi để tổng bộ nhớ chờ bị chặn trên. Chỉ giữ một trang chưa xác nhận mỗi reader; ack sau apply. Control được xử lý/bỏ qua ở adapter. Nếu chỉ apply prefix của trang, lần fetch sau phải trả lại phần chưa apply trước dữ liệu mới; không ACK cả trang theo sequence cao nhất đã tải xuống.
- Consumer bootstrap phải bắt kịp và kiểm tra độ phủ trước khi báo lịch sử sẵn sàng. Redelivery phải qua test trùng/trễ; không chỉ kiểm tra broker đã ACK.
- Mất consumer trong cùng process: tạo lại từ cursor đã apply nếu còn trong retention. Cursor vượt retention: báo `history_gap`, đọc phần cửa sổ còn lại; không dùng lỗ sequence do filter để kết luận mất dữ liệu. Các trường hợp cùng generation không đặt `session_reset=True` hoặc cho incident cũ vượt snapshot mới. Đổi generation mới reset cursor theo hợp đồng; mọi trường hợp vẫn giữ live mới hơn và replay với `update_live_cache=False`, không reset cả service.
- Không thêm live journal/rebuild engine. Replay cũ có thể bị core bỏ qua, nên re-bootstrap khi đang nhận live không hứa lấp mọi khoảng trống. Theo dõi gap và đo thời gian hồi phục đặc trưng, không chỉ thời gian reconnect. Các cờ độ phủ phục vụ giám sát; quyết định dùng ML/fallback vẫn theo điều kiện core/policy hiện có, không tự ép chờ 300 giây nếu core đã tạo được đặc trưng hợp lệ.
- Phân biệt đọc rỗng thành công, kho unavailable và lịch sử không đủ trong health/log; không cần thêm nhiều loại exception. Lỗi kho không trở thành batch rỗng thành công, không khóa đường request live. Cursor chỉ tiến sau apply thành công; lỗi schema/payload không được âm thầm bỏ rồi báo đã đồng bộ. Nếu thao tác đọc GPS ném lỗi, biên sync vẫn thử cập nhật incident khi kênh đó còn dùng được; không chỉ bảo vệ lỗi DTO sau fetch.
- Đọc incident tách khỏi tiến độ replay GPS bằng consumer/filter riêng cho `speed.incidents` hoặc thao tác đọc snapshot tương đương trong adapter. GPS thiếu/chậm không làm mất kênh incident. `load_incidents` vẫn trả snapshot mới nhất đã nhận, đúng timestamp nguồn; control claim/renew không được nhận nhầm thành snapshot rỗng.
- Adapter không được làm lỗi startup hoặc readiness Serving chỉ vì Speed/NATS chưa có. Khởi tạo kết nối/retry có deadline và chạy nền; Serving tiếp tục nhánh độc lập sẵn có. Giữ mode disabled/SQLite hoạt động mà không bắt buộc có NATS server hoặc import client NATS từ đầu.

Adapter kiểm tra schema quan sát; lỗi dữ liệu Speed bị cô lập ở biên này. Giữ các kiểm tra baseline/model hiện có của Serving, không thêm manifest/gate bắt buộc cho Serving. Catalog tĩnh mà worker tái sử dụng phải khớp dữ liệu đang triển khai; đối chiếu digest trong cấu hình/test, không xây catalog phân tán hoặc nhiều lớp exception.

Giữ các sửa lỗi đã kiểm chứng tại `f10baa13`: projection incident và epoch cùng snapshot; source time không lùi; snapshot khác nội dung dù cùng `fetched_at`/`updated_epoch` vẫn đến Serving; GPS lỗi không chặn incident; stop timeout không tạo worker/syncer thứ hai; callback trả muộn bị bỏ; TimBus projection bị loại hoặc lưu thất bại không tính recovered, lỗi lưu có bộ đếm và trạng thái degraded. Consumer incident phải chọn snapshot hợp lệ theo source time rồi thứ tự lưu khi bằng source time, không lấy mù message cuối subject vì đó có thể là renew. Không biến snapshot nguồn cũ thành mới bằng timestamp broker.

## 5. Docker một máy và đường sang đa máy

Demo: ba node NATS/volume riêng, hai worker, một Serving cùng hai reader kiểm thử interface; không cần Spark/HDFS cùng chạy. Pin server/client/image và cấu hình sau thử nhỏ. Giới hạn CPU/RAM được ghi cùng số liệu; thiếu RAM thì giảm tải hoặc dùng thêm máy, không giảm R=3 để gọi là demo chịu lỗi.

Đa máy: ba node lưu trữ trên ba host có Docker; giữ image/nghiệp vụ, thay inventory địa chỉ, advertise và volume. Client có seed list và tự reconnect. Docker bridge DNS chỉ dùng trong cùng engine; địa chỉ được quảng bá phải truy cập được từ các máy/client. Chỉ cần bảng địa chỉ/cổng và thử kết nối hai chiều, không thêm orchestration/VPN nếu LAN đã đủ. Windows có thể dùng Linux containers qua Docker Desktop, cần xác minh NAT/firewall thực.

Ba container cùng máy chỉ chứng minh lỗi container. Thử mất host thực là bước sau; không được ghi là đã đạt trước khi đo. Mất quorum phải báo unavailable, không tạo cluster thay thế.

Nhiều reader bootstrap/tail riêng để kiểm tra không chia mất lịch sử và không có offset dùng chung. Nếu dùng hai Serving làm reader test thì chạy nguyên trạng với artifact cùng định danh. Mở rộng/HA cho toàn Serving, website và nguồn live là công việc khác; không thêm client failover hoặc proxy trong lần này.

## 6. Bốn nhóm nghiệm thu

Các số sau là mục tiêu đề xuất, chưa đo. Dùng fixture có digest, warm-up, ít nhất ba lượt cùng biên đo/tài nguyên; đo nguồn thật riêng với budget, không tăng tải API công cộng để benchmark.

| SATA | Phép thử | Điều kiện đạt |
|---|---|---|
| Scalable | 1 → 2 Speed worker; 1 → 2 reader độc lập; fixture ít nhất 5× | Chia tuyến/tiếp quản, không nhân lịch quét; báo chu kỳ, throughput và CPU/RAM/network. Khi fixture gây nghẽn xử lý, hai worker với tài nguyên tăng tương ứng nhắm ≥1,5× throughput; tải nhỏ/bị chặn upstream không dùng để kết luận scale. |
| Accessible | Ghi liên tục cùng bootstrap/tail; buffer đầy, kho đầy, hết retention | Không buffer vô hạn/nuốt lỗi. Mốc đầu tại tải công bố: P95 publish ≤500 ms, fetch batch ≤250 ms, commit-to-apply steady-state ≤5 giây. Bootstrap và hồi phục đặc trưng đo riêng. |
| Transparent | Cùng fixture qua SQLite/NATS; restart/đổi node kết nối | Cùng hợp đồng và đặc trưng với cùng dữ liệu/thời gian kiểm soát; DoD-3/DoD-4 giữ nguyên; không sửa ETA hoặc hardcode vị trí node. |
| Available | Kill một NATS/một worker; pause worker rồi chạy lại sau tiếp quản; mất PubAck; khởi động Serving khi Speed vắng/lỗi | Message đã ACK còn trong retention không mất dưới lỗi một node với durability cấu hình. Worker cũ không tạo publish sau claim mới; retry không nhân tác dụng. Mốc đầu: kho phục vụ lại ≤30 giây, tuyến có dữ liệu mới ≤90 giây. Serving vẫn khởi động/trả API theo policy cũ; không yêu cầu tự chuyển API endpoint. |

Gắn test đúng đắn vào bốn nhóm: xe mất giữa tuyến lúc đổi chủ; dữ liệu cũ/trùng; replay sau live mới; rỗng khác lỗi; thiếu cửa sổ 180/300 giây; consumer chậm; callback cũ; dừng sạch trên Windows/container. Incident phải giữ `fetched_at`, phân biệt unavailable/empty/stale, vẫn đến khi GPS replay chậm và không bị lỗi HF xóa snapshot cũ. Serving cold-start khi không có Speed, Speed chạy khi web đóng và Serving tiếp tục khi worker dừng đều phải giữ hành vi cũ. Nếu test thất bại thì sửa cơ chế tối thiểu, không sửa kỳ vọng để che lỗi hoặc mặc định thêm công cụ.

Lưu version/config/digest, kích thước dữ liệu, PubAck, thời điểm tiêm lỗi/phục hồi và số liệu theo revision mới trong `docs/bao-cao/kiem-chung/`. Evidence một máy ghi đúng là lỗi container; đa máy sau đó phải thử mất trọn host.

## 7. Ba bước triển khai sau thiết kế

Thứ tự dưới đây được phân rã thành P0–P10 trong [kế hoạch AC/DoD](speed-layer-sata-implementation-plan.md); đó là checklist thực hiện, không phải mười dịch vụ hay mười framework cần thêm.

1. **Thử lõi NATS:** R=3, file sync, CAS cùng subject chặn writer cũ, mất ACK, fan-out, retention và failover một node. Chưa đạt thì sửa đúng lõi này trước khi tích hợp.
2. **Adapter và chia tuyến:** thay wiring I/O, giữ core; thêm metadata phục hồi tối thiểu, giới hạn hai worker; contract tests và DoD-3/DoD-4. Không huấn luyện lại model/chạy batch HDFS.
3. **Đo SATA:** chạy bốn nhóm, lưu evidence; để sẵn inventory/per-host Docker rồi thử trên các máy thực khi có máy. Kết luận theo đúng tải/phạm vi lỗi đã đo.

Chỉ bổ sung checkpoint toàn bộ, journal, distributed quota hoặc stream sharding khi phép đo/test chỉ ra cần chúng.

## Nguồn tham chiếu

1. [NATS retention policies](https://docs.nats.io/learn/jetstream/retention-policies): LimitsPolicy giữ lịch sử độc lập ACK.
2. [NATS advanced publishing](https://docs.nats.io/learn/jetstream/advanced-publishing): PubAck, stable message ID và expected last subject sequence.
3. [NATS replication and R=3](https://docs.nats.io/learn/clustering/replication-and-r3): quorum, phạm vi lỗi và file sync.
4. [NATS pull consumers](https://docs.nats.io/learn/jetstream/pull-consumers): giới hạn fetch và explicit acknowledgment.

# SATA-Speed R4 — kiến trúc đã chốt

Ngày: 2026-12-09, Asia/Saigon. Baseline runtime đã đọc: `f10baa13`. **Đã chốt thiết kế sau review độc lập theo yêu cầu người dùng; chưa triển khai, chưa nghiệm thu NATS/LAN thật.** R4 thay R1–R3. Tài liệu triển khai duy nhất: [các bước, AC/DoD và prompt DeepSeek](speed-layer-sata-implementation-plan.md).

## 1. Mục tiêu và ranh giới

Speed chỉ thu history để giảm cold-start và chuyển tiếp incident HF. Serving vẫn tự lấy BusMap/TimBus live và tính ETA. Lần này mở rộng môi trường Speed và interface Speed–Serving, bảo toàn logic cốt lõi.

| SATA theo yêu cầu người dùng | Trạng thái cần đạt sau triển khai |
|---|---|
| Scalable | Nhiều Speed process trên nhiều máy thực sự chia việc; Serving nhận history/incident đúng hợp đồng từ mọi producer. |
| Accessible | Ghi, bootstrap và đọc tiếp đồng thời dùng được, buffer/thời gian chờ hữu hạn, hiệu năng đo được ở tải công bố. |
| Transparent | Serving dùng interface và cụm kho chung; không biết worker/node/host nào đang thu/lưu, không đổi config khi chuyển việc. |
| Available | Mất một Speed process hoặc một host Speed/storage: bên còn lại tiếp tục thu, tự nhận việc và Serving nhận dữ liệu Speed mới, không can thiệp. |

Chấp nhận khoảng chuyển giao ngắn, một số quan sát thiếu/trùng/trễ và RAM mới khi process restart. Không yêu cầu thứ tự xử lý hoặc ETA giống từng bit/từng giây với lần chạy không có lỗi. Không chấp nhận bỏ tuyến kéo dài, timestamp giả mới, source incident cũ thay bản mới hoặc replay làm hỏng live mới.

Giữ luật chọn xe, gap-fill, cooldown, timestamp, projection/features/model/ETA và các sửa F01–F06 cùng ba sửa bổ sung tại baseline. Các mốc nghiệp vụ giữ nguyên: GPS mục tiêu 45 giây; HF 120 giây; giờ hoạt động 04:45–22:30; history 3600 giây; incident hiệu lực 2700 giây. Serving hoạt động độc lập khi Speed/kho lỗi hoặc chưa có đủ history.

## 2. Thành phần và trạng thái đích

Hai worker `speed-0`, `speed-1` cùng chạy poller hiện có và `BusMapServingService(load_model=False)`. Mỗi worker thực hiện toàn pipeline trên tập tuyến của mình, gồm chuẩn bị/projection và TimBus gap-fill. Ba NATS node giữ kho chung R=3. Mỗi Serving có reader/cursor riêng.

```mermaid
flowchart LR
  subgraph HA["Host A - 192.168.10.11"]
    W0["speed-0"]
    NA["nats-a:4222 / route 6222"]
  end
  subgraph HB["Host B - 192.168.10.12"]
    W1["speed-1"]
    NB["nats-b:4222 / route 6222"]
  end
  subgraph HC["Host C - 192.168.10.13"]
    NC["nats-c:4222 / route 6222"]
  end
  subgraph HD["Host D - 192.168.10.20"]
    SV["Serving / independent readers"]
  end
  U["BusMap / TimBus"] --> W0
  U --> W1
  HF["HF incidents"] --> W0
  W0 -->|TCP 4222| NA
  W1 -->|TCP 4222| NB
  SV -->|TCP 4222| NA
  U -->|Serving own live requests| SV
  NA <-->|TCP 6222| NB
  NB <-->|TCP 6222| NC
  NC <-->|TCP 6222| NA
```

Mũi tên client chỉ một kết nối tại một thời điểm, không gắn cứng client với broker đó. HF trỏ vào speed-0 ở trạng thái đủ hai worker; vai trò này tự chuyển theo membership. D là máy Serving/demo còn sống khi thử tắt A/B/C, không phải coordinator mới.

**Phạm vi circuit/sort:** mỗi worker giữ sort ứng viên, error streak và circuit riêng trên tập tuyến của nó. Giữ thuật toán/ngưỡng cũ; không giữ circuit/sort chung toàn cụm. TimBus mặc định 2 thread/worker, stagger 0,15 giây; hai worker có thể tạo tổng 4 request song song. Cho phép `SPEED_TIMBUS_STAGGER_SEC`, mặc định 0,15; tăng stagger chỉ giãn nhịp, không phải quota/concurrency cứng. Công bố cấu hình khi chạy nguồn thật.

Không thêm poller trung tâm, raw-I/O RPC, standby, scheduler, shared circuit/global sort, per-route lease/fencing, checkpoint toàn state, `poll_result`/`gap_result`, distributed quota, journal/rebuild hoặc storage sharding. Lựa chọn kiến trúc trước và phản biện của agy không tự trở thành yêu cầu mới.

## 3. Mạng và triển khai nhiều máy

### 3.1. Inventory và cổng

Đây là địa chỉ **ví dụ**, phải thay bằng IP cố định/DHCP reservation/DNS LAN thực tế khi triển khai.

| Host | IP ví dụ | Thành phần | Cổng vào cần thiết |
|---|---|---|---|
| A | `192.168.10.11` | nats-a, speed-0 | TCP 4222 từ client; TCP 6222 từ broker peer |
| B | `192.168.10.12` | nats-b, speed-1 | TCP 4222 từ client; TCP 6222 từ broker peer |
| C | `192.168.10.13` | nats-c | TCP 4222 từ client; TCP 6222 từ broker peer |
| D | `192.168.10.20` | Serving, reader kiểm thử | HTTP 8000 từ người dùng; NATS kết nối outbound |

Tất cả Speed/Serving dùng cùng seed list, tự reconnect sang node còn sống:

```text
SPEED_LAYER_MODE=external
SPEED_VIEW_BACKEND=nats
SPEED_NATS_URLS=nats://192.168.10.11:4222,nats://192.168.10.12:4222,nats://192.168.10.13:4222
```

Chỉ worker có `SPEED_WORKER_ID` và cùng `SPEED_WORKER_IDS=speed-0,speed-1`. Serving không cấu hình ID/địa chỉ worker; adapter đọc bucket worker và GPS stream chung. Auth client dùng `SPEED_NATS_USER`/`SPEED_NATS_PASSWORD` từ env/secret, không chứa secret trong URL/log/repo.

| Broker | `listen` | `client_advertise` | `cluster.listen` | `cluster.advertise` | Explicit routes |
|---|---|---|---|---|---|
| nats-a | `0.0.0.0:4222` | `192.168.10.11:4222` | `0.0.0.0:6222` | `192.168.10.11:6222` | B:6222, C:6222 |
| nats-b | `0.0.0.0:4222` | `192.168.10.12:4222` | `0.0.0.0:6222` | `192.168.10.12:6222` | A:6222, C:6222 |
| nats-c | `0.0.0.0:4222` | `192.168.10.13:4222` | `0.0.0.0:6222` | `192.168.10.13:6222` | A:6222, B:6222 |

Mỗi broker có `server_name` riêng, cùng `cluster.name=speed-sata`, JetStream bật, volume riêng tại `/data/jetstream`. Route A→B ví dụ `nats-route://<cluster-user>:<secret>@192.168.10.12:6222`; cluster credential tách khỏi client. B/C phải tự kết nối được khi A tắt từ trước, không phụ thuộc một bootstrap host.

Docker mỗi host publish 4222/6222 trên LAN; firewall cho phép đúng các đường trong bảng. Không advertise loopback, `0.0.0.0` hoặc IP bridge container sang máy khác. Monitoring 8222 nếu dùng chỉ cho quản trị local. Profile là lab LAN có auth/ACL, không Internet-facing.

Speed có quyền ghi GPS, đọc membership, ghi heartbeat của mình và CAS incident. Serving chỉ đọc business data/KV, quản consumer riêng cùng JetStream API/inbox reply cần thiết. Quyền tạo/kiểm tra stream/bucket thuộc lệnh provision riêng chạy rồi thoát; app không tự purge/recreate khi lỗi kết nối.

### 3.2. Docker một máy và artifact

Toàn bộ app/broker cùng bridge `speed-net`. Seeds nội bộ: `nats://nats-a:4222,nats://nats-b:4222,nats://nats-c:4222`; client/cluster advertise dùng tên container, routes tới hai peer. Không cần publish NATS ra LAN; test client cũng trong network. Publish Serving `8000:8000` và Uvicorn bind `0.0.0.0:8000`. Không dùng Serving NATS native trên host với Docker-only DNS.

Nhiều máy dùng cùng image nhưng đổi inventory/advertise/publish/volume theo LAN. Không cần Swarm/overlay/VPN. Dừng cặp container A hoặc B chỉ mô phỏng host; phải tách kết quả này khỏi thử tắt máy thật.

Catalog/shape/baseline/model cần thiết có bản local cùng revision/digest; worker dùng full catalog trước phân công. Không chia file `speed_view.db` qua LAN, không thêm catalog service, không yêu cầu HDFS/Spark chạy cùng demo. SQLite local và mode disabled/embedded hiện có được giữ.

## 4. Luồng dữ liệu và hợp đồng kho

| Đường | Giao thức | Nội dung/ý nghĩa |
|---|---|---|
| Speed → BusMap/TimBus/HF | Client HTTP(S) hiện có | BusMap/HF HTTPS 443, TimBus HTTP 9149; giữ request nghiệp vụ cũ. |
| Speed → NATS | JetStream TCP 4222 | GPS append có PubAck; incident CAS; heartbeat/health. |
| NATS ↔ NATS | Cluster TCP 6222 | Replication ba node độc lập. |
| Serving ↔ NATS | JetStream TCP 4222 | GPS toàn tập tuyến; incident/health snapshot; không gọi Speed trực tiếp. |
| Serving → nguồn live | HTTP(S) hiện có | Request live của Serving độc lập, không thay bằng request Speed. |
| Người dùng → Serving | HTTP 8000 | API/UI và ETA hiện có. |

| Kho | Cấu hình | Dữ liệu |
|---|---|---|
| `SPEED_GPS` | File, R=3, Limits, MaxAge=3600s, giới hạn byte/message, DiscardNew khi đầy | Subject `speed.gps.<route_id>`; chỉ `busmap_route`/`timbus_hit` theo payload hiện có. |
| KV `SPEED_INCIDENTS` | File, R=3, history=1, **không TTL** | Key `latest`, payload và thời gian nhận gốc để tính stale như SQLite. |
| KV `SPEED_WORKERS` | File, R=3, bucket TTL=20s | Key là worker ID; process session, pulse và health nghiệp vụ mới nhất. |

Producer chờ PubAck; persist lỗi không tính recovered. Không yêu cầu exact-once hoặc phục hồi mọi lost-ACK. Record đã ACK còn trong retention phải đọc được bởi mọi reader theo kịp. Không đưa lease/control/metadata phục hồi vào GPS.

Giữ `SpeedViewStore` SQLite; thêm `NatsSpeedView` với chữ ký/payload method hiện có. `db_id = stream name + stream_info.created` của GPS; `seq` là stream sequence, không consumer sequence. Restart worker/node, đổi leader không đổi generation; xóa/tạo lại stream mới đổi. Worker session chỉ chẩn đoán, không reset reader.

Mỗi Serving có pull consumer riêng AckPolicy.NONE, không queue group chia history. Giữ tối đa một page chưa apply. Cursor chỉ vượt record đã apply thành công hoặc record hợp lệ bị lọc theo `min_epoch`/khoảng trống đã xác minh; không vượt record decode/ingest lỗi. Với AckNone, broker delivery đã tiến không chứng minh Serving đã apply: giữ phần page còn lại hoặc tạo lại consumer từ last-applied khi cần. Không đọc mù tiếp theo delivery cursor sau partial apply/reconnect.

Incident dùng CAS revision cho **một key**: đọc snapshot hiện tại, kiểm tra source time như SQLite, update theo revision; conflict thì đọc và kiểm tra lại trong deadline. Từ chối source cũ/sai timestamp; thiếu timestamp không thay bản có timestamp; cùng timestamp đổi nội dung, kể cả rỗng, vẫn hợp lệ. Không chỉ dựa guard RAM của Serving: reader mới cũng phải nhận snapshot đúng. Incident độc lập với tiến độ/poison GPS.

## 5. Worker hoạt động từng bước

### 5.1. Membership và phân công

Mốc đầu hỗ trợ hai ID cấu hình sẵn, mỗi ID chỉ chạy một instance. Với `R=sorted(route_ids)`, `L=sorted(live_worker_ids)`, tuyến `R[i]` thuộc `L[i mod len(L)]`. Hai chiều cùng worker. Cùng artifact và danh sách ID trên các worker; không hardcode 48, không registry/autoscaler.

Heartbeat nền mỗi 5 giây; **TTL 20 giây do broker quản lý**. Key đọc được còn hiệu lực = sống; hết hạn/not-found sau operation thành công = vắng. Không so wall clock giữa host; không dùng cache health cũ để giữ worker sống. TTL không phải lease độc quyền; có thể chồng lấn ngắn khi startup/chuyển giao.

1. Đọc config/artifact, kiểm tra ID, tạo service `load_model=False` và adapter. Chưa gọi nguồn nghiệp vụ.
2. Kết nối seed truy cập được, kiểm tra kho đã provision. Bắt đầu heartbeat độc lập với vòng thu, kể cả ngoài giờ.
3. Ngoài giờ: dừng nguồn GPS/TimBus/HF, giữ vòng nghỉ hiện có 30 giây; heartbeat vẫn chạy.
4. Trước **mọi lượt nghiệp vụ**, heartbeat của chính mình phải được ACK, rồi đọc thành công membership có chính mình. Bước này đứng trước `_maybe_sync_incidents`, không chỉ trước route provider.
5. Ghi/đọc lỗi hoặc thiếu self: skip toàn lượt, không dùng assignment cũ, không gọi nguồn hoặc tạo batch rỗng, không tăng cycle-count/last-cycle. Giữ RAM; báo backend/membership lỗi; `_stop_event.wait(5.0)` rồi `continue`. Không rơi vào nhánh ngủ phần còn lại của 45 giây.
6. Chụp frame gồm tuyến được giao và quyền HF, giữ suốt lượt; không cắt giữa ingest.
7. Worker sống có ID nhỏ nhất chạy HF nếu đến nhịp hiện có, trước vòng GPS. Worker khác bỏ HF. Lỗi HF/persist incident không dừng GPS.
8. Chạy BusMap, prepare/ingest, chọn ứng viên/gap-fill TimBus và ghi dữ liệu bằng luật hiện có trên tuyến được giao. Giữ source/context time; không ghi GPS giả khi empty/error.
9. Chờ PubAck, cập nhật health nghiệp vụ rồi ngủ phần còn lại của nhịp 45 giây. Lượt sau đọc frame mới.
10. Khi dừng: bật stop guard, ngừng tạo lần gia hạn membership mới và dừng heartbeat kể cả poller còn in-flight/quá join timeout. Final health không được đăng ký worker sống lại. Put đã gửi trước stop được kết thúc/chờ hữu hạn; không thêm fencing để cấm nó commit muộn. Chỉ đóng transport khi không còn thread sử dụng; giữ các guard callback/queued task hiện có.

Heartbeat và `save_health()` cùng ghi key worker phải dùng **cùng một lock cục bộ**, bao cả cập nhật/đọc `last_business_health`, dựng payload và thứ tự put/ACK. Chỉ khóa lúc copy rồi thả trước put vẫn có thể ghi bản cũ sau bản mới. Heartbeat dùng health mới nhất, không thay mốc progress bằng pulse time. Không giữ poller state lock khi chờ mạng hoặc để event-loop callback cần lock mà thread đang giữ để chờ chính callback đó.

```mermaid
flowchart TD
  A["Load config and artifacts"] --> B["Connect NATS, independent heartbeat every 5s"]
  B --> C{"Stop requested?"}
  C -->|Yes| Z["Stop work and heartbeat, close safely"]
  C -->|No| D{"Operating hours?"}
  D -->|No| E["No business sources, wait 30s"]
  E --> C
  D -->|Yes| F["ACK own heartbeat, read membership"]
  F --> G{"Read succeeds and self present?"}
  G -->|No| H["Skip all business work, wait 5s"]
  H --> C
  G -->|Yes| I["Freeze routes and HF role"]
  I --> J["HF if selected and due"]
  J --> K["BusMap and TimBus for assigned routes"]
  K --> L["PubAck, business health, wait remainder of 45s"]
  L --> C
```

### 5.2. Chuyển việc và RAM

Key peer hết TTL thì survivor nhận toàn tuyến/HF ở frame thành công kế tiếp. Worker trở lại thì tự chia lại, không yêu cầu Serving đổi config. Lượt/request đang bay có thể chồng lấn; frame không phải transaction nhiều key hoặc fencing.

Worker còn sống giữ RAM; process mới có RAM mới. Không checkpoint/replay HMM, `_prev_active`, recent TimBus, circuit hoặc cooldown. Có thể bỏ lỡ xe biến mất ngay lúc chuyển việc; không thêm poll/gap journal để bù. Phải tiếp tục tạo quan sát mới ở tuyến bị ảnh hưởng trong budget nghiệm thu, và kiểm chứng duplicate/trễ không phá logic timestamp/Serving.

## 6. Serving hoạt động từng bước

1. Chọn adapter theo backend, dùng cụm NATS chung; không chọn producer endpoint.
2. `SpeedViewSyncer.start()` kết nối/refresh snapshot incident và health, lấy generation, chốt `target_seq` và một thời điểm bootstrap cố định. Budget ban đầu tổng 30 giây, gồm kết nối/refresh/drain.
3. Pull một page, gọi sync/apply hiện có bằng `update_live_cache=False`; tiếp tục drain tới target hoặc hết dữ liệu được xác minh. Giữ bộ nhớ tối đa một page chờ apply; không gom một giờ log vào list.
4. Hoàn tất GPS bootstrap khi cursor đã tới target hoặc broker chứng minh không còn record tới target. `target_seq==0` của stream đọc metadata thành công là kho rỗng hợp lệ. `replayed==0` có thể do mọi record đã đọc bị lọc `min_epoch`; cursor/scanned progress vẫn tiến thì tiếp tục/hoàn tất đúng, không kết luận poison.
5. Metadata lỗi không được giả thành `target_seq=0`. Timeout fetch riêng lẻ không chứng minh hết log. Record poison giữ cursor trước lỗi; lỗi/no-progress chưa chứng minh exhaustion/deadline thì bootstrap incomplete, không lặp vô hạn. Gaps/retention có thể làm thiếu lịch sử dù bootstrap complete.
6. Kho khỏe/history đủ thì request đầu dùng history để giảm cold-start. Không đủ/lỗi/quá hạn thì báo rõ và phục vụ live/fallback cũ; retry nền. Complete chỉ nói đã đọc hết log dự kiến, không cam kết vốn có đủ đặc trưng 180/300 giây.
7. Dù GPS rỗng, vẫn sync snapshot incident/health; poison GPS cũng không được chặn incident. Producer append trong lúc drain không làm dịch target vô hạn; xong target thì tail.
8. Background sync khoảng 2 giây, refresh incident/health độc lập với GPS. HTTP `load_incidents()`/`load_health()` chỉ đọc RAM, không I/O mạng.
9. Reconnect đọc từ cursor an toàn đã apply/scan; process Serving mới bootstrap lại. Chỉ generation thực sự đổi mới reset theo contract; vẫn giữ live cache.

SQLite giữ bootstrap hiện có. Thay đổi Serving chỉ là adapter/wiring, vòng drain và metadata đồng bộ/chẩn đoán cần thiết; không đổi live policy/parser/model/features/ETA để hợp thức hóa replay.

```mermaid
sequenceDiagram
  participant W0 as Speed 0
  participant W1 as Speed 1
  participant K as NATS cluster
  participant U as Existing sources
  participant S as Serving syncer
  participant C as API client
  par Membership before business
    W0->>K: Heartbeat ACK and read IDs
    K-->>W0: Routes A and HF role
  and Membership before business
    W1->>K: Heartbeat ACK and read IDs
    K-->>W1: Routes B and no HF
  end
  par Worker 0 pipeline
    opt HF selected and due
      W0->>U: HF fetch before GPS loop
      U-->>W0: Incident snapshot
      W0->>K: Source guard and CAS latest
      K-->>W0: Stored, rejected, or error
    end
    W0->>U: BusMap and conditional TimBus for A
    U-->>W0: Original source data
    W0->>K: GPS append
    K-->>W0: PubAck and stream sequence
  and Worker 1 pipeline
    W1->>U: BusMap and conditional TimBus for B
    U-->>W1: Original source data
    W1->>K: GPS append
    K-->>W1: PubAck and stream sequence
  end
  S->>K: Snapshots, generation, fixed target
  K-->>S: Metadata and current snapshots
  loop Until target, verified exhaustion, or stop condition
    S->>K: Pull one page for own reader
    K-->>S: Records from all producers
    S->>S: Apply without live cache update
  end
  Note over S: Continue sync and snapshot refresh in background
  C->>S: Existing ETA request
  S->>U: Serving own live requests
  U-->>S: Live response
  S-->>C: Existing ETA semantics
```

Các worker không đợi HF của worker khác. Mũi tên syncer→NATS thuộc startup/background, không phải HTTP thread.

## 7. Trạng thái hệ thống, node và lỗi

### 7.1. Trạng thái đích và health

Các trạng thái dưới đây mô tả hành vi, không yêu cầu tạo framework state machine hay thêm mọi tên này vào API.

| Hệ thống | Điều kiện | Thu/Serving/health |
|---|---|---|
| Khởi động | Kho đang được nối, membership chưa có frame hợp lệ, Serving đang bootstrap | Chưa gọi nguồn từ Speed; chờ hữu hạn, Serving fallback nếu cần. |
| Bình thường | Quorum, hai worker thu đủ tập tuyến | Chia việc; mỗi reader nhận toàn log; health running nếu nghiệp vụ khỏe. |
| Chuyển giao | Một worker vắng, coverage chưa hội tụ | Survivor nhận việc ở frame sau TTL; health degraded cho tới tiến độ/coverage được xác nhận. |
| Đã tiếp quản | Quorum, một worker gánh đủ và thu khỏe | Speed tiếp tục toàn tuyến/HF; có thể running, vẫn giữ chẩn đoán worker vắng. |
| Ngoài giờ | Backend khỏe, có worker sống, ngoài giờ nghiệp vụ | Heartbeat tiếp tục; nguồn dừng; status off_hours dù last cycle cũ. |
| Kho/membership không dùng được | Operation lỗi, không có frame hợp lệ hoặc mất quorum | Skip cycle; degraded; Serving live/fallback và retry, không giả thành công. |
| Mọi worker vắng | Kho có thể còn history nhưng không còn producer sống | Health degraded; không coi history cũ là Speed đang hoạt động. |

Giữ top-level schema/kiểu health cũ; có thể bổ sung `workers`, `backend_status`, trạng thái bootstrap. Counters tổng từ session đang sống. Circuit OPEN nếu một worker sống đang OPEN chỉ là chẩn đoán, không điều khiển worker khác. Progress lấy phía chậm nhất của các worker đang phủ tuyến; worker mới chưa có cycle không được coi là đã thu khỏe. Pulse không thay `last_cycle_epoch`/heartbeat nghiệp vụ/source time.

TCP connected không chứng minh JetStream còn quorum. Operation broker lỗi được phản ánh ngay sau timeout, không chờ stale 120 giây. Health cuối của key đã hết hạn có thể giữ trong RAM chẩn đoán, nhưng không dùng làm membership/progress sống. Off-hours không che backend lỗi hoặc mọi worker vắng.

| Node/process | Chuyển trạng thái | Quy tắc |
|---|---|---|
| Speed | starting → chờ membership → thu hoặc off_hours | Heartbeat độc lập; chưa có frame thì chưa thu. |
| Speed | đang thu → backend lỗi | Giữ state; lượt sau skip/retry 5s nếu membership lỗi, không tự nhận toàn tuyến do lỗi đọc. |
| Speed | chết/dừng → key hết TTL → worker khác nhận việc | Không phát heartbeat mới sau stop guard; RAM không chuyển; restart có session mới. |
| NATS | node vắng → quorum còn → node quay lại/catch-up | Client tự reconnect; không recreate stream/generation. |
| NATS | mất quorum | Operation không thành công; không mở kho thay thế; chờ phục hồi. |
| Serving reader | bootstrap → tail → reconnect/retry | Dùng cursor an toàn; incomplete không ngăn live/fallback. |

### 7.2. Ngoại lệ cần xử lý trong implementation

| Sự cố | Hành vi bắt buộc |
|---|---|
| KV not-found/expired sau đọc thành công | Peer vắng; khác với timeout/permission/quorum error. |
| Own heartbeat không ACK hoặc thiếu self | Skip **toàn** nghiệp vụ, giữ progress, chờ 5s; không chạy HF trước gate. |
| BusMap/TimBus upstream lỗi | Theo đường lỗi/circuit hiện có ở từng worker; không tạo GPS giả. |
| GPS put không ACK/kho đầy | Persist error/degraded; không tính recovered; không buffer vô hạn. |
| HF fetch hoặc incident persist lỗi | Giữ snapshot/tuổi nguồn đúng; GPS tiếp tục; lần sau retry theo nhịp cũ. |
| Incident CAS conflict | Đọc lại rồi kiểm tra source; retry trong deadline; không ghi đè mù. |
| GPS poison/partial page | Giữ prefix đã apply và phần chưa apply, báo lỗi; incident vẫn sync. Không tự xóa/skip record. |
| Bootstrap rỗng/toàn bộ bị lọc | Dựa target/cursor/exhaustion để complete; incident/health vẫn được đọc. |
| Mất node hoặc connection | Cùng seeds, timeout hữu hạn, reconnect; generation giữ nguyên. |
| Lỗi config/artifact/ACL | Báo cụ thể; không fallback âm thầm sang SQLite, bỏ auth hay sửa core. |

Timeout khởi điểm: dial mỗi seed ≤2s; reconnect nền cách 1s; mỗi operation broker ≤2s; membership lỗi retry 5s; bootstrap tổng 30s. Cần đo ở profile 1N; đây không phải kết quả runtime. Không thêm hàng đợi RAM vô hạn để che outage.

### 7.3. Sequence mất host

```mermaid
sequenceDiagram
  participant A as Host A, Speed 0 and NATS A
  participant K as NATS B and C
  participant W as Speed 1 on B
  participant U as Existing sources
  participant S as Serving on D
  Note over A: Host A switched off
  par Reader reconnect
    S->>K: Same seeds, reconnect to B or C
    K-->>S: Same generation, retained history
  and Worker reconnect and membership
    W->>K: Heartbeat and membership operations
    alt Election or operation error
      K-->>W: Timeout or unavailable
      W->>W: Skip cycle, wait 5s, retry
    else Operations succeed
      K-->>W: Current live keys
    end
  end
  Note over W,K: After Speed 0 TTL expires, next frame has only Speed 1
  W->>W: Assign all routes and HF to self
  W->>U: New data for affected routes, HF when due
  U-->>W: New observations
  W->>K: Append data and update snapshot
  K-->>W: PubAck or KV result
  S->>K: Read from safe cursor
  K-->>S: New data from surviving worker
  S->>S: Apply with unchanged live policy
  Note over S: Verify new Speed observations after failure
  Note over A,K: A returns and catches up, Speed 0 uses new session
  W->>K: Later frame sees both workers
  K-->>W: Normal split resumes
```

Mất B đối xứng; mất C thì còn hai worker và hai broker. Kill riêng Speed-0 không làm broker A chết nhưng vẫn phải tiếp quản tuyến/HF. Thử một lỗi mỗi lần, nguồn ngoài và reader quan sát còn sống. HA chính API Serving/nguồn ngoài không thuộc lần này.

## 8. AC nghiệm thu SATA

Các budget dưới đây được giữ từ R4 làm **mục tiêu nghiệm thu ban đầu**, không phải số liệu đã đo. Công bố profile 1N, phần cứng, artifact, fixture khỏe và trong giờ hoạt động trước đo.

| Kiểm tra | Đạt khi |
|---|---|
| Capacity tiếp quản | Một worker gánh đủ 1N có cycle ≤45s; hai worker cùng chạy chia và phủ đủ tuyến/hai chiều. |
| Sync ổn định | P95 commit-to-apply ≤10s; không bỏ record đã ACK còn retention mà reader theo kịp. |
| Mất một storage node | Đọc/ghi phục hồi ≤30s khi còn quorum, dữ liệu đã ACK còn retention đọc lại được. |
| Mất Speed process hoặc host A/B | Không can thiệp; tuyến bị ảnh hưởng có quan sát mới sau lỗi tới Serving ≤150s; tuyến còn worker tiếp tục. |
| HF sau mất worker được chọn | Survivor tự nhận HF; snapshot mới đến Serving ở lượt đủ điều kiện kế tiếp, đo riêng theo nhịp HF mục tiêu 120s. |
| Nhiều reader | Mỗi reader nhận toàn log từ mọi producer; replay cùng log giữ logic payload/time/features/ETA, không chia mất dữ liệu. |
| Transparency | Đổi worker/session/broker không sửa config/core Serving hoặc reset cursor vì writer session. |
| Host thật | Tắt A/B/C riêng từng lần; kiểm tra cả Speed lẫn storage khi cùng host. Docker stop chỉ chứng minh mô phỏng. |

Không dùng HTTP 200/live fallback làm bằng chứng Available của Speed. Cần dữ liệu Speed **mới của chính tuyến bị ảnh hưởng** tới reader. Ít nhất ba lượt cho đo thời gian chính; ghi PASS/FAIL/chưa chạy. N→5N có thể đo thêm giới hạn; không bắt speedup 1,5× hoặc benchmark framework.

## 9. Khi nào DeepSeek phải dừng để hỏi lại

Chỉ dừng phần phụ thuộc và báo file, hiện tượng, bằng chứng, lựa chọn nhỏ nhất; tiếp tục phần độc lập an toàn. Không coi lỗi test/syntax có thể sửa trong thiết kế là lý do tự redesign.

- Cần đổi luật chọn xe/gap-fill, source/context time, incident monotonic, projection/features/model/ETA hoặc live policy để làm test đạt.
- Cần thêm coordinator/RPC/standby/shared circuit/lease/journal/quota phân tán hoặc đổi mô hình chia tuyến đã chốt.
- Hợp đồng reader hiện có không đủ giữ prefix/poison/cursor/generation dù đã dùng metadata adapter tối thiểu; không tự skip/xóa poison hay báo complete giả.
- Có hai instance cùng worker ID, artifact/danh sách ID khác nhau, ACL thiếu hoặc endpoint LAN không truy cập được mà không có cấu hình đúng để sửa. Không tự đổi ID/quyền/nguồn hay hạ replica.
- Cần purge/delete/recreate dữ liệu đang dùng, overwrite file user, đưa secret vào repo hoặc mở port ra ngoài phạm vi LAN đã định.
- Kiểm thử thật cho thấy một worker không gánh được 1N, failover/sync vượt budget hoặc TimBus phản ứng xấu với tải hiện tại. Ghi FAIL và dữ liệu đo; không tự nới budget, đổi logic hoặc thêm điều phối.
- Không có đủ host/quyền mạng/fixture/artifact để chứng minh AC: ghi chưa chạy, giữ mục nghiệm thu mở; không thay bằng suy luận từ diagram/container.
- Phát hiện code nền đã thay đổi làm giả định không còn đúng. Đối chiếu thay đổi cụ thể trước, không reset code mới của người dùng về baseline.

## 10. Review và giới hạn bằng chứng

Review độc lập đã đọc ba bản thiết kế cũ cùng poller, worker, store/syncer, Serving, API và test liên quan; **không thấy blocker buộc đổi kiến trúc R4**. Khi gộp, đã giữ nội dung mạng/luồng ở đây; chỉ còn hai tài liệu thiết kế/triển khai.

| Ý kiến được kiểm tra | Kết luận và chỗ đã khép |
|---|---|
| AGY: heartbeat/health ghi đè cũ | Đúng; cùng lock xuyên cập nhật cache và thứ tự put/ACK, mục 5.1. |
| AGY: skip rơi vào sleep 45s | Đúng; nhánh wait(5) rồi continue trước nhánh ngủ bình thường, mục 5.1. |
| AGY: replayed=0 bị nhầm lỗi | Đúng; target/cursor/exhaustion quyết định, gồm kho rỗng và filter, mục 6. |
| Reviewer: AckNone/partial page | Không tiến theo delivery; giữ page hoặc dựng lại từ cursor an toàn, mục 4. |
| Reviewer: heartbeat còn sống sau poller stop | Ngừng membership dù join timeout, final health không gia hạn lại, mục 5.1. |
| Reviewer: gaps/retention/bootstrap | Timeout không chứng minh exhaustion; metadata tối thiểu và incomplete rõ, mục 6. |

Đã kiểm tra 12 nhóm trên mô hình điều khiển ở vòng trước: thứ tự startup, đường mạng sau mất A/B/C, TTL không phụ thuộc clock client, kill/rejoin, membership lỗi, overlap, nhiều reader, partial page, bootstrap target, incident CAS, off_hours và timestamp/generation. Tất cả đạt **trong mô hình**; không phải test implementation hoặc toàn bộ ETA.

Bốn diagram của tài liệu gộp đã parse và render SVG thành công bằng Mermaid 11.12.0 trên Edge headless. Chưa có runtime NATS/client trong repo cho thiết kế này; chưa thử Docker NAT/firewall/LAN, tắt host thật hoặc đo budget 45/10/30/150s. Không đánh dấu SATA đã đạt trước bằng chứng B1–B4.

## Nguồn đối chiếu

- Code: [poller](../../modules/eta/serving/speed_poller.py), [worker](../../modules/eta/serving/speed_worker.py), [store/syncer](../../modules/eta/serving/speed_view_store.py), [Serving](../../modules/eta/serving/serving_service.py), [API](../../modules/eta/web_demo/app.py).
- Test hợp đồng: [DoD-3/4/5/6](../../tests/eta/test_speed_layer_decoupling.py), [cold-start ETA](../../tests/eta/test_speed_view_acceptance.py), [các lỗi đã sửa](../../tests/eta/test_speed_serving_audit_fixes.py).
- NATS: [Limits retention](https://docs.nats.io/learn/jetstream/retention-policies), [pull consumers](https://docs.nats.io/learn/jetstream/pull-consumers), [KV revision/CAS](https://docs.nats.io/learn/key-value/history-and-revisions), [bucket TTL](https://docs.nats.io/learn/key-value/ttl-and-limits), [R=3](https://docs.nats.io/learn/topologies/jetstream-in-a-cluster), [StreamInfo.created](https://github.com/nats-io/nats-server/blob/v2.11.0/server/stream.go#L178).
- Mạng: [NATS route cluster](https://docs.nats.io/learn/clustering/forming-a-cluster), [client_advertise](https://docs.nats.io/reference/config/client_advertise), [cluster route auth](https://docs.nats.io/reference/config/cluster/), [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/).

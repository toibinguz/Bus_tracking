# SATA-Speed R4 — kế hoạch triển khai và giao việc DeepSeek

Ngày lập: 2026-12-09; cập nhật cách giao nhóm: 2026-12-10, Asia/Saigon. **Kiến trúc đã chốt; T01–T07 đã được review trong phạm vi từng bước, T08–T14 còn lại.** Mốc code sau review T07: `425ce2ba`; baseline core ban đầu: `f10baa13`. Nguồn thiết kế duy nhất: [architect — speed-layer-sata.md](speed-layer-sata.md). Giao theo nhóm chỉ đổi cách tổ chức công việc, giữ nguyên thiết kế và AC/DoD; chưa phải kết luận đã đạt SATA đa máy.

## 1. Cách giao từng nhiệm vụ

Gửi **prompt chung + prompt nhóm tương ứng bên dưới**; DeepSeek đọc hai file này và các mục T thuộc nhóm. Phần còn lại giao theo ba nhóm G1→G3; trong nhóm làm tuần tự, không dừng xin chuyển bước sau mỗi T. Sau mỗi nhóm bàn giao để review trước khi giao nhóm tiếp theo. Các phần nhỏ không đồng nghĩa phải tạo branch/commit/spec/test file riêng cho mỗi phần.

AC là hành vi phải đạt; DoD là bằng chứng đủ đóng phần đó. Tái dùng helper/test hiện có, gộp các tình huống liên quan; không viết một test cho mỗi câu. Chỉ chạy lại nhóm rộng khi thay đổi hoặc lỗi mới khiến cần thiết.

```text
Bạn chỉ triển khai nhiệm vụ Txx hoặc nhóm Gx được giao trong kế hoạch này.

Trước khi sửa:
1. Đọc AGENTS.md, architect speed-layer-sata.md và mọi mục T thuộc phạm vi giao.
2. Xem git status/diff để giữ nguyên thay đổi của người khác. Đọc đúng code
   liên quan; baseline f10baa13 là mốc đối chiếu, không phải lệnh reset về đó.
3. Nêu ngắn gọn các file dự định sửa và kiểm tra sẽ dùng.

Thực hiện:
4. Làm lần lượt các bước trong từng T. Chỉ sửa phạm vi cần thiết; giữ AC/DoD
   và evidence riêng từng T dù bàn giao chung một nhóm.
5. Giữ nguyên luật gap-fill/cooldown/timestamp/incident/model/features/ETA.
   Circuit/sort cục bộ mỗi worker đã chốt; không quay lại điều phối chung.
6. Tận dụng test/fixture sẵn có. Nguồn công cộng không dùng làm load test.
   Broker integration phải có NATS thật; thiếu Docker/host thì ghi chưa chạy.
7. Giữ SQLite/disabled/embedded hoạt động theo hợp đồng cũ. Không refactor
   module ngoài scope, tạo framework mới hoặc triển khai LAN đang dùng khi
   chưa có chỉ dẫn chạy ở môi trường đó. Tuân quyền commit/push đã được cấp
   rõ ràng trong phiên; giao theo nhóm không tự cấp thêm quyền. Nếu chưa có
   quyền thì giữ working tree và báo cáo cuối nhóm, không dừng giữa nhóm để
   hỏi commit. Commit không phải điều kiện kỹ thuật để sang T tiếp theo.

Nếu gặp điều kiện dừng ở mục 9 architect: dừng phần phụ thuộc, báo bằng chứng
và đề xuất nhỏ nhất. Không tự sửa thiết kế/nới AC/xóa dữ liệu/skip poison.

Kết thúc:
8. Báo file đã đổi, AC/DoD đạt/chưa đạt, lệnh và kết quả kiểm tra, việc còn mở.
   Phân biệt mock, broker thật, container một máy và LAN thật.
9. Trong nhóm: sau kiểm tra tập trung đạt, tiếp tục T kế tiếp không cần hỏi.
   Nếu một phần kiểm chứng phụ thuộc T sau trong cùng nhóm, ghi pending,
   hoàn thiện T sau rồi quay lại khép phần đó trước bàn giao; không tick sớm.
   Lỗi thuộc phạm vi thì sửa và kiểm lại. Đến cuối phạm vi được giao thì dừng,
   không tự làm nhóm kế tiếp. Chỉ dừng sớm theo điều kiện dừng architect.
```

### Trình tự và phạm vi B1–B4

| Phần gốc | Nhiệm vụ chi tiết | Kết quả |
|---|---|---|
| B1 — Kho/adapter | T01–T06 | Kho R=3, transport, GPS, incident, heartbeat/metadata. |
| B2 — Chia việc | T07–T08, dùng T06 | Hai poller chia tuyến/HF, skip/retry, lifecycle. |
| B3 — Interface Serving | T09–T10 | Bootstrap, health RAM, app wiring; core Serving giữ nghĩa. |
| B4 — Chứng minh SATA | T11–T14 | Cross-process, Docker, LAN, thử lỗi/đo và evidence. |

T01–T07 đã review code và evidence theo phạm vi từng bước; không đồng nghĩa đã nghiệm thu toàn hệ thống. T08–T14 chưa triển khai ở mốc `425ce2ba`. Kiểm tra tập trung phải chạy khi code được thêm; T11 và số PASS toàn nhóm không thay cho bằng chứng từng T.

### Giao phần còn lại theo ba nhóm

| Nhóm | Làm liên tục theo thứ tự | Điểm bàn giao |
|---|---|---|
| G1 — Nối worker và Serving | T08 → T09 → T10 | Worker NATS thực sự dùng membership; Serving bootstrap/tail và health qua backend, đường SQLite giữ đúng. |
| G2 — Kiểm chứng process và demo | T11 → T12 | Hai worker/hai reader được kiểm chứng, image/Compose demo chạy và thử lỗi container. |
| G3 — LAN và nghiệm thu SATA | T13 → T14 | Config đa máy cụ thể, đo các budget và kết luận riêng từng SATA theo môi trường thật sự đã thử. |

G1 gom các phần liên quan chặt đến wiring/lifecycle. G2 dùng runtime đã review để kiểm chứng và đóng gói. G3 giữ riêng phần phụ thuộc máy/quyền mạng và số liệu nghiệm thu. Không đổi thứ tự nghiệp vụ hay thêm service. Chỉ bắt đầu nhóm sau khi review nhóm trước đã khép các lỗi chặn phần phụ thuộc.

### Prompt G1 — T08, T09, T10

```text
Thực hiện liên tục T08 → T09 → T10 theo các mục chi tiết bên dưới.
Mốc đã review T01–T07 là 425ce2ba; không reset các thay đổi mới hơn của user.

1. Đọc worker/factory, poller, adapter, syncer, sync_from_speed_view và app.
   Liệt kê nơi tạo/start/stop/close cùng owner của mỗi thread và connection.
2. T08: nối backend/membership đúng vai trò. Giữ CLI SQLite --db-path/--view-db
   và thứ tự ưu tiên đường dẫn hiện có. NATS dùng đúng credential riêng của
   mỗi worker và full SPEED_WORKER_IDS; cùng session cho GPS/health/heartbeat.
   Không tải model/web ở worker. Kiểm shutdown kể cả in-flight/join timeout:
   chặn heartbeat mới, giữ callback guard, không close store còn đang dùng.
   SQLite vẫn ghi health stopped cuối như cũ; chỉ NATS chặn put sau stop.
3. T09: drain nhiều page trong start(), cố định target và min_epoch/thời gian
   bootstrap; giữ budget30s kể cả connect/refresh. Phân biệt kho mới rỗng,
   rỗng do retention, lọc hết page, poison, metadata lỗi và timeout.
   _reader_exhausted/_reader_scanned_seq mô tả phần broker đã đọc, không tự
   chứng minh phần đó đã apply: xem cursor và batch_error trước khi complete.
   Không reset target theo mỗi page hoặc dùng replayed==0 làm EOF.
4. T10: nối app external; giữ embedded/disabled/SQLite. Serving tự refresh
   worker metadata từ kho, không đọc frame RAM của process Speed hoặc yêu
   cầu Serving cấu hình worker ID. Dùng credential reader thật để kiểm cả
   đường khám phá/đọc KV. Nếu cần chỉnh ACL thì chỉ thêm API đọc/quản consumer
   cần thiết; không dùng provision credential hay cấp quyền ghi business data.
5. Health/incident trên HTTP chỉ đọc bản sao RAM. Backend/quorum lỗi phải
   phản ánh sau timeout; pulse/diagnostic không làm mới business progress.
   Giữ business_epoch sau hai lượt skip; tổng hợp không bỏ mất incident do
   worker không nhận HF có count=0. Ngoài giờ không gọi nguồn nghiệp vụ,
   vẫn có heartbeat; off_hours không che mất backend/mọi worker.
6. Kiểm từng T ngay khi làm. Sau T10, quay lại khép các ca T09 cần health/app
   wiring và chạy smoke worker→kho→Serving cùng các hồi quy liên quan.
   Đây chỉ là smoke wiring, chưa thay T11 hoặc nghiệm thu SATA.
7. Bàn giao riêng kết quả T08/T09/T10 theo mẫu báo cáo. Không tự sang T11.
```

### Prompt G2 — T11, T12

```text
Sau khi G1 đã được review, thực hiện liên tục T11 → T12.

1. T11: dùng fixture và broker thật, hai worker process và hai reader độc lập.
   Chứng minh cả hai worker làm pipeline; mỗi reader nhận đủ ACKed data trong
   retention. So cùng ordered log với SQLite, không so hai lần gọi nguồn thật.
2. Kill/rejoin từng worker; đối chiếu chính tuyến bị mất có quan sát Speed
   mới từ survivor và HF được tiếp quản. Kiểm source time, partial page,
   poison/incident độc lập, skip/backend error và off_hours bằng các test có
   sẵn. Không lấy Serving live fetch/HTTP200 thay cho data Speed mới.
3. T12: đóng gói runtime vừa kiểm chứng. Dùng Dockerfile.dockerignore riêng,
   giữ ignore/HDFS gốc; cùng image/artifact, secrets ngoài repo. Kiểm dependency
   và native module trong Linux container, không sửa thuật toán để né lỗi build.
   App/broker cùng bridge; không dùng Docker-only DNS từ host native.
4. Chạy build/start/restart trên volume có sẵn; thử stop từng nhóm container
   mô phỏng A/B/C và rejoin, Serving giữ cấu hình. Không tự down -v/purge kho
   đang dùng; chỉ dọn volume nếu đã xác định là fixture test riêng được phép dọn.
5. Kiểm end-to-end trong image cuối; giữ kết quả T11 process và T12 container
   riêng, không gọi mô phỏng container là tắt host thật.
6. Bàn giao T11/T12, các lệnh deploy/rollback có thể chạy lại và giới hạn bằng
   chứng. Không tự sang T13, không thêm benchmark/chaos framework.
```

### Prompt G3 — T13, T14

```text
Sau khi G2 đã được review, thực hiện T13 → T14 trong điều kiện môi trường có sẵn.

1. T13: hoàn thiện inventory/config per-host A/B/C và Serving/observer D.
   Cùng image/artifact, explicit routes đủ peer, client_advertise/cluster
   advertise dùng LAN, seeds đủ3; publish/firewall4222/6222 đúng thiết kế.
   Không tự thay đổi firewall hoặc triển khai máy chưa được cấp quyền.
2. T14: công bố trước profile1N, fixture/version/phần cứng và cách đo. Giữ
   cycle<=45s, sync P95<=10s, storage recovery<=30s, affected-route data mới
   tới Serving<=150s; HF takeover đo riêng theo nhịp120s. Ít nhất3 lượt cho
   phép đo chính, dùng clock so sánh được. Không tự nới budget khi FAIL.
3. Khi đủ host/quyền, thử mất A/B/C thật từng lần, gồm cả Speed và storage
   khi cùng host. Reader quan sát còn sống; không sửa/restart Serving để cứu
   phép thử, không dùng history cũ/live fallback làm bằng chứng phục hồi Speed.
4. Nếu thiếu host/quyền: hoàn thiện config/lệnh có thể review và làm các phép
   đo Docker độc lập còn làm được; chỉ treo phần LAN/thử host phụ thuộc đầu vào.
   Ghi đúng phần chưa chạy, không đánh dấu T13/T14/SATA đa máy hoàn tất.
5. Bàn giao riêng T13/T14 và từng SATA: PASS/FAIL/chưa chạy + môi trường,
   số đo, log và giới hạn. Lỗi cần đổi core/thiết kế/budget thì dừng phần đó
   để review; không thêm công cụ điều phối hoặc đo nguồn công cộng bằng tải lớn.
```

### Mức review giữ riêng cho từng T

| T | Code/contract cần soi | Bằng chứng tối thiểu để review, giữ nguyên AC/DoD chi tiết |
|---|---|---|
| T08 | Entry/factory, session, signal/stop, quyền sở hữu transport và thread; đường CLI SQLite. | Hai process thật + broker, session GPS/health khớp, stop khi fetch còn bay, không heartbeat mới sau stop; SQLite stopped/F02/codex2/DoD-1. |
| T09 | Cursor apply/scan, target cố định, generation, buffer và deadline; incident khi GPS lỗi. | Multi-page đủ180/300s; kho rỗng mới/retention/filter; poison giữ prefix; metadata/fetch lỗi không complete; producer append không kéo target; hồi phục nền sau deadline. |
| T10 | App lifecycle, reader tự đọc kho, HTTP RAM-only, schema/health tiến độ và source time. | Reader credential thật; chặn network tại hai load method trên HTTP; quorum lỗi dù TCP còn; skip giữ business epoch; worker vắng/nhận đủ tuyến/off_hours; DoD-3/4/5/6 và ETA đầu tuyến. |
| T11 | Data từ producer tới từng consumer và Serving, phần nào là fixture/live, giới hạn retention. | Hai worker/hai reader, input→ACK→apply đối chiếu được; mới sau kill/rejoin đúng tuyến; HF/CAS/poison; cùng log không lệch SQLite/ETA liên quan. |
| T12 | Image, ignore riêng, dependency/artifact/secret, bridge/DNS/bind/volume và startup retry. | Build/run image cuối, restart không reset generation, stop nhóm A/B/C có Speed mới sau lỗi; HDFS/SQLite không đổi; lệnh deploy và rollback. |
| T13 | Seed/advertise/route/volume theo host, truy cập LAN thực tế, quyền reader/worker. | Config per-host có thể review; kết nối từ từng host tới seeds/peers, B/C startup khi A vắng. Chưa có host thì phần runtime LAN vẫn mở. |
| T14 | Tính hợp lệ phép đo, nguồn timestamp, dataset/profile và phạm vi kết luận. | Số liệu45/10/30/150s và HF, ít nhất3 lượt chính; phân biệt Docker/host thật; dữ liệu Speed mới sau lỗi, bảo toàn ACKed data còn retention, bảng SATA và giới hạn. |

Reviewer vẫn đọc code/diff và test từng T, tái hiện độc lập các tình huống rủi ro hoặc lỗi đã nêu; không chỉ xác nhận tổng số PASS. Khi có sửa, kiểm tra lại đúng lỗi và đường liên quan; chỉ mở rộng hồi quy khi rủi ro thay đổi. Không bắt chạy lặp toàn bộ suite sau mỗi dòng sửa.

### Mẫu bàn giao cuối nhóm

```text
Nhóm Gx; base commit và HEAD/working tree hiện tại; phạm vi chưa làm.
Mỗi T trong nhóm:
- File/hàm đã đổi và mục đích; interface/core giữ nguyên thế nào.
- Từng AC/DoD: đạt/chưa đạt/pending, gắn test/log/lệnh cụ thể.
- Test: command, môi trường, passed/failed/skipped/deselected + lý do.
- Ca âm tính: input/lỗi tiêm, hành vi kỳ vọng, quan sát thực; dữ liệu/epoch/
  cursor/counters trước và sau nếu liên quan. Lỗi đã sửa có bằng chứng đỏ→xanh.
- Bằng chứng broker/process/container/LAN tách riêng; không lấy mock thay broker.
Toàn nhóm:
- Smoke integration và hồi quy cần thiết; lỗi baseline có đối chiếu rõ.
- Lệnh tái hiện, fixture/artifact/version, đường dẫn evidence đã che secret.
- Commit theo quyền đã có hoặc danh sách file chưa commit; không hỏi commit
  như điều kiện tiếp tục giữa các T.
- Việc còn mở và phần phụ thuộc input; không tự đánh dấu toàn nhóm đạt khi
  AC bắt buộc còn thiếu hoặc phép kiểm nền chưa có kết quả.
```

Các lỗi launcher Windows đã ghi ở T02 không phải lý do tự viết lại launcher trong nhóm này. Nếu loại khỏi lượt kiểm, báo rõ hai ca deselected và bằng chứng baseline; lỗi mới hoặc kết quả quét nền thất bại vẫn phải phân loại theo code đã đổi, không mặc định bỏ qua vì "không sửa adapter".

### Các file mới dự kiến

Đây là các vị trí đã dùng hoặc dự kiến; kiểm tra code hiện tại trước khi tạo/sửa, không ghi đè phần T01–T07 đã review. Có thể gộp helper nhỏ vào file liên quan, không tạo module chỉ để chứa một hàm.

| Vị trí | Mục đích |
|---|---|
| `infra/speed/nats/`, `docker-compose.speed.yml` | Config ba broker, auth mẫu, volume, demo một máy; tách khỏi HDFS. |
| `scripts/provision_speed_nats.py` | Provision/verify kho, chạy xong thoát; không nằm trong vòng app. |
| `requirements-speed-nats.txt` | Pin client NATS tùy chọn; repo hiện chưa có manifest Python tổng. |
| `modules/eta/serving/nats_speed_view.py` | Adapter/transport NATS cho contract hiện có. |
| `modules/eta/serving/speed_view_backend.py` | Factory/config nhỏ nếu cần chia sẻ giữa worker và app. |
| `tests/eta/test_speed_nats_*.py`, helper trong `tests/eta/` | Contract/integration theo nhóm; không một file cho mỗi task. |
| `infra/speed/Dockerfile` và config LAN mẫu | Đóng gói cùng code/artifact; không sửa Dockerfile HDFS/Spark. |

Tài liệu hướng dẫn thao tác/kết quả tóm tắt cập nhật ngay trong **hai file này**. Raw log/config fixture có thể lưu theo hệ evidence hiện có; không sinh thêm một spec/plan/network Markdown thứ ba.

## 2. Các nhiệm vụ triển khai

### T01 — Cụm NATS thật và provision kho (B1)

**Đầu vào:** architect mục 3–4. Chưa nối vào app.

```text
1. Xem infra/, docker-compose.hdfs.yml và .dockerignore để tránh ảnh hưởng HDFS.
   Tạo infra/speed/nats/ và Compose riêng chỉ cho ba broker ở speed-net.
2. Pin phiên bản nats-server và nats-py được chọn, ghi client tùy chọn vào
   requirements-speed-nats.txt để script provision dùng ngay ở T01.
   Tạo server_name riêng,
   cluster.name chung, explicit routes tới cả hai peer, volume riêng mỗi node.
   Profile một máy dùng DNS container, không publish NATS ra LAN.
3. Cấu hình client auth/route auth tách biệt, secret mẫu không phải secret thật.
   Chuẩn bị quyền provision, worker và reader theo architect; không dùng
   quyền admin chung cho mọi app để né lỗi ACL.
4. Tạo script provision/verify: SPEED_GPS File/R3/Limits/MaxAge3600/DiscardNew;
   SPEED_INCIDENTS File/R3/history1/no TTL; SPEED_WORKERS File/R3/TTL20.
5. Đo kích thước batch fixture hiện có, chọn rõ MaxMsgSize/MaxBytes và dung
   lượng volume đủ cho profile 1N; ghi giá trị/lý do. Không đổi retention để né.
6. Provision được chạy lại mà không purge/reset dữ liệu. Config đang có sai
   quan trọng thì báo mismatch, không tự recreate stream/bucket.
7. Khởi động cụm, kiểm tra replica/leader/config thực tế. Thử A không có từ
   startup: B/C còn kết nối và có quorum. Không chỉ kiểm tra TCP port mở.
```

**AC**

- [x] Ba broker độc lập đúng config, storage thật; GPS và hai KV đều R=3; TTL/no-TTL đúng mục đích.
- [x] Provision lại không mất dữ liệu/generation; app user không có quyền purge/delete business data.
- [x] B/C giao tiếp khi A vắng; seed/advertise profile một máy dùng được trong network.

**DoD**

- [x] Lưu lệnh compose/provision/inspect, config pin và kết quả smoke với broker thật.
- [x] Không có secret thật, port LAN ngoài profile hoặc thay đổi HDFS trong diff. Nếu Docker không có, ghi chưa chạy và chưa đóng T01.

**T01 implementation notes (2026-12-09)**

- Files: `docker-compose.speed.yml`, `infra/speed/nats/common.conf`, `infra/speed/nats/nats-a.conf`, `infra/speed/nats/nats-b.conf`, `infra/speed/nats/nats-c.conf`, `infra/speed/nats/.env.example`, `requirements-speed-nats.txt`, `scripts/provision_speed_nats.py`.
- Pins & topology: Compose project `bus-tracking-speed` pins `nats:2.11.0-alpine` across `nats-a`, `nats-b`, `nats-c` on private bridge `speed-net` with three named volumes (`nats-a-data`, `nats-b-data`, `nats-c-data` -> `/data/jetstream`), zero published ports, and JetStream store ceiling `max_memory_store: 256MB`, `max_file_store: 2GB`, `max_payload: 2MB`. Route auth (`$SPEED_NATS_ROUTE_USER`/`$SPEED_NATS_ROUTE_PASSWORD`) is separated from four client accounts (`provision`, `worker0`, `worker1`, `reader`) via env-injected `SPEED_NATS_ROUTE_<A|B|C>` route URLs (unquoted in `nats-*.conf`). `worker0` may write only `$KV.SPEED_WORKERS.speed-0` and `worker1` only `$KV.SPEED_WORKERS.speed-1` (plus shared `speed.gps.*` and `$KV.SPEED_INCIDENTS.latest`); dev defaults only, no production secrets in Git.
- Measured sizes (`data/speed_view.db` read-only over 530.4s span) & store limits (`nats-py==2.17.0`):
  - `busmap_route`: 957 batches, min 311 B, avg 1,622.3 B, max 5,636 B, total 1,552,517 B.
  - `timbus_hit`: 1,009 batches, min 440 B, avg 448.7 B, max 499 B, total 452,713 B (~13.6 MiB/h raw combined).
  - `live_incidents_snapshot`: max 126,964 B (~124 KiB).
  - `SPEED_GPS`: File / Limits / R=3 / `max_age=3600s` / `discard=new` / `max_msg_size=1,048,576` (1 MiB) / `max_bytes=536,870,912` (512 MiB, ~17× measured hourly raw volume, within the 2 GiB per-broker file store cap).
  - `KV_SPEED_INCIDENTS`: File / Limits / R=3 / `history=1` / no TTL (`max_age=0`) / `max_value_size=1,048,576` (1 MiB) / `max_bytes=16,777,216` (16 MiB) / `allow_direct=true`.
  - `KV_SPEED_WORKERS`: File / Limits / R=3 / `history=1` / `ttl=20s` / `max_value_size=65,536` (64 KiB) / `max_bytes=16,777,216` (16 MiB) / `allow_direct=true`.
  - `scripts/provision_speed_nats.py` is idempotent, checks both config and Raft cluster/leader/replica health (quorum `>= 2/3` by default, `3/3` with `--require-all-replicas`), and fails non-zero on config mismatch or missing leader/quorum without updating, purging, deleting, or recreating streams/buckets.
- Commands (single-host `speed-net` profile):
  - Validate & start: `docker compose -f docker-compose.speed.yml config --quiet && docker compose -f docker-compose.speed.yml up -d`
  - Provision / verify inside `bus-tracking-speed_speed-net`: `python /workspace/scripts/provision_speed_nats.py --require-all-replicas`, `python /workspace/scripts/provision_speed_nats.py --verify-only --require-all-replicas` (3/3), or `--verify-only` (quorum >= 2/3)
  - Inspect cluster routes/JetStream inside network: `http://nats-a:8222/routez`, `http://nats-a:8222/jsz`
- Real-broker smoke results (Docker Engine 29.9.2, Compose v5.6.1, `nats:2.11.0-alpine`, `nats-py==2.17.0`):
  - Cluster & initial provision (`--require-all-replicas`): `SPEED_GPS` (leader `nats-b`), `KV_SPEED_INCIDENTS` (leader `nats-c`), and `KV_SPEED_WORKERS` (leader `nats-b`) all created with `R=3`, File storage, and 2 current followers (`3/3` healthy voters); exit code 0. Synthetic `StreamInfo` check also confirmed `_check_stream_health` rejects `cluster=None`, `leader=None`, and `1/3` voters.
  - Write, read & idempotency: `worker0` published `speed.gps.01` (`PubAck seq=1`), put `$KV.SPEED_INCIDENTS.latest` (`rev=1`), and put `$KV.SPEED_WORKERS.speed-0` (`rev=1`); `worker1` put `$KV.SPEED_WORKERS.speed-1` (`rev=2`); `reader` fetched GPS `seq=1` via ephemeral pull consumer (`AckPolicy.NONE`) and read `SPEED_INCIDENTS/latest` and `SPEED_WORKERS/{speed-0,speed-1}`. Re-running provision and `--verify-only --require-all-replicas` returned `action="verified"`, unchanged `created` timestamps, and retained counts (`SPEED_GPS=1`, `KV_SPEED_INCIDENTS=1`, `KV_SPEED_WORKERS=2`).
  - ACL negative checks (real uppercase subjects + `error_cb` `Permissions Violation` verified): `worker0` denied `$KV.SPEED_WORKERS.speed-1`, `$JS.API.STREAM.PURGE.SPEED_GPS`, `$JS.API.STREAM.DELETE.SPEED_GPS`, `$JS.API.STREAM.DELETE.KV_SPEED_INCIDENTS`; `worker1` denied `$KV.SPEED_WORKERS.speed-0`; `reader` denied `speed.gps.01`, `$KV.SPEED_INCIDENTS.latest`, `$KV.SPEED_WORKERS.speed-0`, `$JS.API.STREAM.PURGE.SPEED_GPS`, `$JS.API.STREAM.DELETE.SPEED_GPS` (note: NATS server `-ERR` text lowercases the subject string in `error_cb` while enforcing exact ACL case).
  - Node A absent from startup: stopped all 3, started only `nats-b` and `nats-c` (`nats-a` stayed `Exited (0)`); `nats-b` `/routez` showed `nats-c` and `/jsz` reported `meta_cluster` leader `nats-b`; `--verify-only` passed (exit 0: `SPEED_GPS` leader `nats-c` + `nats-b` current, `KV_SPEED_INCIDENTS` leader `nats-b` + `nats-c` current, `KV_SPEED_WORKERS` leader `nats-b` + `nats-c` current, `nats-a` offline), while `--verify-only --require-all-replicas` failed with `EXIT_CODE=1` listing all 3 stores as `current_voters=2, required_voters=3`; `worker1` published `speed.gps.02` (`PubAck seq=2`), updated `SPEED_INCIDENTS/latest` (`rev=2`) and `SPEED_WORKERS/speed-1` (`rev=3`), and `reader` fetched GPS `[seq=1, seq=2]`, `SPEED_INCIDENTS` `rev=2`, and `SPEED_WORKERS/speed-1` `rev=3`. Stack stopped cleanly with `docker compose -f docker-compose.speed.yml down -v`.

### T02 — Transport đồng bộ và chọn backend (B1)

**Đầu vào:** T01; đọc chữ ký `SpeedViewStore`, worker và app trước khi tạo factory.

```text
1. Liệt kê chữ ký/return shape các method store hiện đang dùng:
   append_busmap_batch, append_timbus_hit, save_incidents, save_health,
   fetch_batches_since, load_incidents, load_health, close.
2. Dùng dependency nats-py đã pin ở T01 trong requirements-speed-nats.txt,
   chỉ cần cài khi dùng NATS. Không import bắt buộc ở đường SQLite/disabled.
3. Tạo NatsSpeedView và transport tối thiểu: một event loop nền cho adapter,
   client kết nối lâu dài; wrapper đồng bộ gửi coroutine và chờ hữu hạn.
   Không asyncio.run/new connection ở mỗi method, không đổi core thành async.
4. Config SPEED_VIEW_BACKEND mặc định sqlite; NATS dùng external. Đọc seed
   list/auth đúng architect. Factory tạo adapter reader/writer đúng vai trò;
   chưa chuyển app/worker sang NATS ở task này.
5. Dial mỗi seed tối đa2s, reconnect nền cách1s, broker operation tối đa2s.
   Lời gọi hết deadline phải kết thúc chờ, không để task lỗi xếp hàng vô hạn.
6. Chỉ kiểm tra kho đã provision. Không tự tạo/xóa/recreate hoặc âm thầm
   fallback sang SQLite khi NATS/auth/config lỗi.
7. Close idempotent, ngừng task/loop do adapter sở hữu khi an toàn. Không
   join chính thread event loop hoặc giữ lock khiến loop không thể hoàn tất.
```

**AC**

- [x] Sync API giữ hình dạng cũ; mất broker không treo lời gọi vô hạn.
- [x] SQLite/disabled dùng được khi chưa cài nats-py; NATS lỗi báo đúng nguyên nhân, không tạo kho khác.
- [x] Connect/reconnect/close không rò thread/task hoặc secret.

**DoD**

- [x] Có smoke adapter với broker thật và kiểm tra backend selection/missing optional dependency.
- [x] Ghi version client/server đã dùng; chưa quảng bá các method dữ liệu chưa hoàn thành như đã chạy đủ.

**T02 implementation notes (2026-12-10)**

- Files (mới): `modules/eta/serving/nats_speed_view.py`, `modules/eta/serving/speed_view_backend.py`, `tests/eta/test_speed_nats_backend.py`. Không sửa `app.py`/`speed_worker.py`/core (đúng phạm vi T02: chưa nối app/worker sang NATS).
- Transport: một thread sở hữu event loop riêng (`NatsSpeedViewLoop`) giữ **một** kết nối `nats.connect` sống lâu (không `asyncio.run`/connection mới mỗi method, core vẫn đồng bộ). `submit()` chạy coroutine qua `run_coroutine_threadsafe` + `asyncio.wait_for(op_timeout_sec)` + `.result(timeout=limit+0.5s)`; hết hạn thì `future.cancel()` nên lời gọi kết thúc chờ, không xếp hàng vô hạn. `close()` idempotent: hủy task sở hữu, đóng client, `loop.stop()`, join thread (không join chính loop thread).
- Timeouts: dial mỗi seed ≤2s (`connect_timeout`), reconnect nền 1s (`reconnect_time_wait`, `allow_reconnect=True`, `max_reconnect_attempts=-1`), thao tác broker ≤2s (`op_timeout_sec`).
- Config: `SPEED_VIEW_BACKEND` mặc định `sqlite`; giá trị lạ ⇒ `ValueError`. `nats` ⇒ `NatsSpeedView`; seeds `SPEED_NATS_URLS`, auth `SPEED_NATS_USER`/`SPEED_NATS_PASSWORD` (từ env/secret, không nhúng URL/log/repo); vai trò `writer` cần `SPEED_WORKER_ID` (+ `SPEED_WORKER_IDS` tùy chọn), `reader` không cần. Import `nats-py` trễ nên đường SQLite/disabled không cần nó.
- Phạm vi dữ liệu: các method giữ **đúng chữ ký** `SpeedViewStore` nhưng chủ động `NotImplementedError` kèm task sở hữu (append=T03, fetch=T04, incidents=T05, health=T06) — không quảng bá là đã chạy. `prune_expired` là no-op thật (TTL do broker). `verify_stores()` chỉ **đọc** metadata ba kho đã provision; không create/purge/delete/recreate và không fallback SQLite.
- Ghi chú `nats-py`: với `max_reconnect_attempts=-1`, `connect()` không ném lỗi khi dial/auth sai mà tự retry nội bộ; nguyên nhân được giữ qua `error_cb` (`last_error`) và đưa vào thông điệp lỗi của `submit()`.
- Version dùng: Python 3.14.2, pytest 9.1.1, `nats-py==2.17.0`, `nats:2.11.0-alpine` (Docker Engine 29.9.2, Compose v5.6.1).
- Kết quả kiểm tra:
  - `pytest tests/eta/test_speed_nats_backend.py` với cụm 3 node thật (seeds loopback tạm thời): **9 passed** (chọn backend sqlite/nats, role, backend lạ, thiếu `nats-py`, shape sync API, seed chết fail-fast không rò thread, connect/close thật, `verify_stores` R=3, sai credential báo nguyên nhân). Không có broker: **6 passed, 3 skipped** (nhóm broker tự skip).
  - Smoke trong mạng Docker (python:3.12-slim + nats-py 2.17.0, seed `nats://nats-a|b|c:4222`): reader/writer kết nối; `verify_stores()` trả `SPEED_GPS`/`KV_SPEED_INCIDENTS`/`KV_SPEED_WORKERS` R=3; sai mật khẩu ⇒ `last_error` = `Error: nats: 'Authorization Violation'` và lỗi ném ra mang đúng nguyên nhân; thread trở về baseline sau `close()`.
  - Failover: seed đơn `nats://nats-a:4222`, dừng `nats-a` ~16s ⇒ 399/399 mẫu `is_ready()` True, `connected_url_after` = `nats://nats-b:4222`, `verify_stores()` sau sự cố vẫn OK (không treo, không rò thread).
  - Hồi quy `test_speed_layer_decoupling.py`, `test_speed_serving_audit_fixes.py`, `test_speed_view_acceptance.py`, `test_speed_poller_and_feedback.py`: **29 passed, 2 failed**. Hai failure là `test_launcher_exits_cleanly_after_one_ctrl_c[run_demo.ps1|run_speed_layer.ps1]` (launcher PowerShell không thoát trong 15s), tái hiện y hệt khi tạm cất file T02 ⇒ lỗi môi trường sẵn có, không do T02.
- Chưa chứng minh ở T02 (để task sau): reconnect kèm thao tác đọc/ghi thật (T04/T11); trên Windows qua port-proxy của Docker Desktop, sai mật khẩu chỉ hiện `TimeoutError` rỗng thay vì `-ERR` (trong mạng Docker hiện đúng nguyên nhân).

**T02 lifecycle fixes sau review (2026-12-10)**

- Lỗi 1 — `close()` gọi từ chính loop thread: đường cũ chờ đồng bộ `.result()` ngay trên loop thread nên tự khóa loop tới hết timeout, rồi `loop.stop()` trước khi `_shutdown()` chạy ⇒ client NATS không được đóng. Sửa: tách `_shutdown_then_stop()` (dọn tài nguyên xong mới `loop.stop()`); nếu gọi từ loop thread thì `close()` chỉ `create_task(...)` rồi trả về ngay, còn gọi từ thread khác thì chờ hữu hạn rồi join thread. Không còn nhánh dừng loop khi cleanup chưa chạy.
- Lỗi 2 — `wait_ready()` trả trạng thái cũ: event `_connected` chỉ được set, không bao giờ clear, nên sau `close()` thì `is_ready()==False` nhưng `wait_ready(0)==True`. Sửa: nối `disconnected_cb`/`reconnected_cb`/`closed_cb` của `nats-py` để clear/set event theo vòng đời, và `wait_ready()` kiểm tra `is_ready()` trước khi chờ lẫn tại thời điểm trả về.
- Test mới (3): `test_connect_kwargs_wire_lifecycle_callbacks`, `test_wait_ready_reflects_current_state_after_close`, `test_close_from_loop_thread_still_closes_client` (ca cuối gọi `close()` từ chính loop thread qua `loop.call_soon_threadsafe`).
- Bằng chứng đỏ→xanh: tạm hoàn nguyên hai fix ⇒ cả 3 ca mới FAILED (`wait_ready(0)` trả `True` sau `close()`; `client.is_closed` vẫn `False`; thiếu `disconnected_cb`); khôi phục fix ⇒ `pytest tests/eta/test_speed_nats_backend.py` với cụm thật **12 passed**, không broker **7 passed, 5 skipped**.
- Chạy lại failover sau thay đổi lifecycle (seed đơn `nats://nats-a:4222`, dừng `nats-a` ~16s): vẫn 399/399 mẫu ready, `connected_url_after = nats://nats-b:4222`, `verify_stores()` OK.
- Lỗi 3 — thứ tự dừng loop làm caller chờ hết timeout: `_shutdown_then_stop` gọi `loop.stop()` trực tiếp nên callback hoàn tất Future của `run_coroutine_threadsafe` chưa kịp chạy; client đã đóng nhưng `close()` từ thread thường vẫn chờ đủ `timeout` và phát cảnh báo giả (`Shutdown NATS transport chưa xong...`). Sửa tối thiểu: `self._loop.call_soon(self._loop.stop)`.
- Test mới `test_close_from_caller_thread_returns_before_timeout` (đo thời gian `close()` và chặn cảnh báo giả qua `caplog`). Đỏ→xanh: hoàn nguyên `stop()` trực tiếp ⇒ FAILED với `close() chờ hết timeout (5.005s)` + đúng cảnh báo giả; khôi phục ⇒ PASS. Phụ chú: hết chờ timeout giả cũng rút nhóm test broker từ ~43s xuống ~13s.

### T03 — GPS writer và PubAck (B1)

**Đầu vào:** T02; đọc serialization hiện có trong store/poller.

```text
1. Cài hai method append bằng JSON contract hiện có, có writer_session_id,
   kind, route_id, dir_int, observed_epoch và payload.
2. Publish subject speed.gps.<route_id>, chờ PubAck; stream seq lấy từ ACK.
   Không dùng consumer seq hoặc một bộ đếm riêng cho từng worker.
3. Giữ nguyên thời gian nguồn/context, DTO và kind. Broker receive time chỉ
   chẩn đoán, không thay observed_epoch hoặc timestamp trong payload.
4. Publish lỗi/không ACK/quá size/full stream phải đi theo lỗi persistence
   hiện có; không trả thành công hoặc tính TimBus recovered.
5. Hai writer cùng publish vào một stream; không khóa phân tán hay buffer
   lịch sử RAM vô hạn. Không thêm receipt/dedup protocol.
6. Kiểm tra payload ACKed bằng đọc stream thật, gồm busmap_route và timbus_hit,
   hai direction và writer session khác nhau.
```

**AC**

- [x] Hai writer tạo được log chung; payload/time đúng, PubAck seq tăng theo stream.
- [x] Lỗi lưu không bị che thành success/recovered; không tạo GPS giả cho empty/error.

**DoD**

- [x] Contract writer chạy với broker thật; test persist-error liên quan vẫn đạt.
- [x] Trace test phân biệt input, ACK và lỗi; không cần tracing framework.

**T03 implementation notes (2026-12-10)**

- Files: `modules/eta/serving/nats_speed_view.py` (`append_busmap_batch`, `append_timbus_hit`, helper `_publish_gps`); mới `tests/eta/_nats_speed_helpers.py` (helper chung cho T02+), `tests/eta/test_speed_nats_gps_writer.py`; `tests/eta/test_speed_nats_backend.py` chuyển sang dùng helper chung (bỏ bản sao `_broker_urls`/`_any_url_reachable`, `os` không còn dùng).
- Wire format: JSON envelope `{writer_session_id, kind, route_id, dir_int, observed_epoch, payload}` trên subject `speed.gps.<route_id>`; `payload` giữ nguyên shape SQLite (`list` cho `busmap_route`, `{"bm_v","tb_rec"}` cho `timbus_hit`) nên reader dùng chung decode. `created_at` chỉ phục vụ prune SQLite nên không lên wire (retention do broker). Broker receive time chỉ để chẩn đoán, không thay `observed_epoch`/timestamp payload.
- `seq` lấy từ PubAck stream sequence; `vehicles` rỗng ⇒ trả `0` và **không** publish. Không có consumer seq/bộ đếm riêng, không thêm receipt/dedup, không khóa phân tán hay buffer RAM.
- Lỗi đi thẳng lên theo đường persist hiện có: `assert`/raise chứ không trả seq giả. Đo thật: payload 1.1 MB ⇒ `nats.js.errors.BadRequestError code=400 err_code=10054 'message size exceeds maximum allowed'`; publish bị ACL chặn ⇒ `NatsSpeedViewError: Thao tác broker vượt deadline 3s: Error: nats: permissions violation for publish to "speed.gps.7"`. Hệ quả trong poller giữ nguyên: busmap raise ⇒ abort cycle→degraded; timbus raise ⇒ `PERSIST_ERROR`, **không** `recovered_live`.
- Kiểm tra: `pytest tests/eta/test_speed_nats_gps_writer.py tests/eta/test_speed_nats_backend.py` với cụm 3 node thật ⇒ **17 passed** (4 T03 + 13 T02); không broker ⇒ **7 passed, 10 skipped**. Hồi quy `test_speed_layer_decoupling.py` + `test_speed_serving_audit_fixes.py` + `test_speed_view_acceptance.py` + `test_speed_poller_and_feedback.py` ⇒ **29 passed, 2 deselected** (`-k "not launcher"`; 2 ca launcher là lỗi môi trường sẵn có).
- Test T03: hai writer (worker0/worker1 account + session khác nhau) cùng ghi một stream, hai direction; đọc lại stream thật bằng reader độc lập rồi đối chiếu **từng field** (`writer_session_id/kind/route_id/dir_int/observed_epoch/payload`) với bản ghi SQLite của cùng input — khớp hoàn toàn. Thêm ca empty, ACL-denied và oversize đều phải raise và không thêm message.
- Chưa chứng minh ở T03: nhánh "full stream" (`DiscardNew`) không tạo được vì `max_bytes` 512 MiB — dùng chung đường lỗi PubAck như oversize; hành vi `PERSIST_ERROR` mức poller với `NatsSpeedView` để khi nối ở T07.

### T04 — Reader riêng, cursor và một page (B1)

**Đầu vào:** T03; đọc `sync_from_speed_view()` và test F03 trước khi sửa reader.

```text
1. Cài fetch_batches_since giữ return tuple hiện có. Mỗi adapter Serving có
   ephemeral pull consumer riêng, AckNone, đọc toàn GPS stream. Không durable
   chung/queue group/filter producer làm hai reader mất một phần history.
2. db_id = stream name + stream_info.created; seq là metadata stream seq.
   Writer session mới không gây reset. Chỉ generation thực sự đổi mới reset.
3. Giới hạn một page chờ apply; dùng page 200 batch làm giá trị khởi điểm,
   cùng giới hạn kích thước broker để bộ nhớ hữu hạn, ghi rõ cấu hình thực tế.
4. Caller truyền cursor an toàn đã apply/scan. Chỉ bỏ prefix đã được caller xác nhận;
   giữ phần chưa apply. Khi reconnect/consumer không chắc, dựng lại từ
   cursor an toàn, không tiếp tục mù theo delivery cursor AckNone.
5. Decode lỗi phải trả record lỗi ở đúng seq cho service dừng tại đó, không
   lọc bỏ record. new_seq không được đẩy service qua poison.
6. Record hợp lệ bị min_epoch lọc vẫn tính tiến độ scan. Lưu metadata nội bộ
   tối thiểu đủ phân biệt target, scanned progress và verified exhaustion.
   Không đổi return replayed của service thành trạng thái hoàn tất.
7. Với sequence gaps/retention, dùng metadata broker để chứng minh hết phần
   log tới target. Fetch timeout/lỗi không tự nghĩa là hết dữ liệu.
8. Kiểm tra hai reader cùng nhận toàn log; partial prefix + poison + retry;
   lọc hết một page; restart writer/broker; stream recreate trong kho test.
```

**AC**

- [x] Reader không chia log; payload thứ tự stream đúng; buffer tối đa một page chưa apply.
- [x] Prefix được giữ, cursor không vượt poison; scan có thể tiến dù replayed=0.
- [x] Generation ổn định qua writer restart; recreate test mới đổi; timeout không thành empty-success.

**DoD**

- [x] Contract với broker thật có hai writer/hai reader và partial page/reconnect.
- [x] Metadata để T09 drain bootstrap đã có, không thêm API public hoặc journal.

**T04 implementation notes (2026-12-10)**

- Files: `modules/eta/serving/nats_speed_view.py` (`fetch_batches_since` + `_generation_id`, `_decode_envelope`, `_fetch_page_op`, `_stream_info_op`, `_dispose_consumer`; config `page_size=200`; transport thêm `connection_epoch`); mới `tests/eta/test_speed_nats_gps_reader.py`; `tests/eta/_nats_speed_helpers.py` thêm `make_writer`/`make_reader`/`vehicle`/`publish_raw` và `fetch_all_gps` chịu được record poison.
- Reader: mỗi adapter có **một consumer ephemeral pull riêng** (`AckPolicy.NONE`, `DeliverPolicy.BY_START_SEQUENCE`), **dựng lại từ cursor an toàn** khi generation đổi hoặc `connection_epoch` đổi (reconnect) ⇒ không bám theo delivery cursor của AckNone. Không durable chung/queue group nên hai reader không chia log.
- Bộ đệm nội bộ `_pending` giữ **tối đa một page chưa apply**; mỗi lượt chỉ bỏ đúng prefix caller đã xác nhận (`seq <= last_seq`), phần chưa apply được giữ (poison giữ nguyên vị trí).
- Mỗi lượt đọc `stream_info` (≤2s) trước: `db_id = SPEED_GPS:<stream_info.created>` (writer session mới không đổi, stream tạo lại mới đổi), `state.last_seq` = target, `state.first_seq` cho gaps/retention; chỉ fetch khi `target > cursor` nên lúc rảnh không tốn timeout chờ.
- Tuple trả về giữ nguyên shape `(batches, new_last_seq, current_session, db_id, session_reset)`; `session_reset` khi `db_id` khác hoặc `target < last_seq` (mirror SQLite). Metadata/fetch lỗi ⇒ `([], last_seq, known_session_id, known_db_id, False)`, **không** thành empty-success.
- `new_last_seq` = seq lớn nhất đã **scan**, gồm cả record hợp lệ bị `min_epoch` lọc ⇒ scan tiến dù `replayed = 0`. Record decode lỗi luôn được trả ở đúng seq (`payload=None` + `decode_error`, `route_id` lấy từ subject `speed.gps.<route_id>`) để service dừng tại đó; service chỉ áp `new_seq` khi không có batch_error nên cursor không vượt poison. Fetch timeout/lỗi không được coi là hết dữ liệu.
- Ghi chú `nats-py`: `fetch(batch, timeout)` trả trang thiếu **ngay** khi server còn ít message (đo: 3 message trong 0,00s), chỉ chờ hết timeout khi rỗng; round-robin này quyết định việc kiểm metadata trước khi fetch.
- Kiểm tra:
  - `pytest tests/eta/test_speed_nats_backend.py tests/eta/test_speed_nats_gps_writer.py tests/eta/test_speed_nats_gps_reader.py` với cụm thật ⇒ **23 passed** (13 T02 + 4 T03 + 6 T04); chạy lặp lần 2 trên stream đã tích lũy vẫn **23 passed**; không broker ⇒ **8 passed, 15 skipped**.
  - Test T04: hai reader độc lập nhận đủ toàn log theo thứ tự stream (hai writer/hai direction/session khác nhau); poison giữ prefix + cursor không vượt; `min_epoch` lọc hết page mà scan vẫn tiến và `exhausted=True`; `page_size=2` không mất/không trùng giữa các page; generation ổn định qua writer session mới, reset khi `db_id` khác hoặc cursor vượt target; metadata lỗi ⇒ không empty-success.
  - Reconnect smoke (seed đơn `nats://127.0.0.1:14222` = nats-a, dừng nats-a ~16s trong lúc vừa ghi vừa đọc): sau sự cố **0 record mất**, **0 reset**, generation giữ nguyên, `exhausted` cuối = True; các lượt ghi trong cửa sổ outage raise (bounded) chứ không báo thành công giả.
  - Hồi quy `test_speed_layer_decoupling.py` + `test_speed_serving_audit_fixes.py` + `test_speed_view_acceptance.py` + `test_speed_poller_and_feedback.py` ⇒ **29 passed, 2 deselected**.
- Chưa chứng minh: **recreate stream thật** không thực hiện được trên cụm đã provision (script provision không được purge/delete stream); điều kiện đổi generation được kiểm bằng `db_id` khác và cursor vượt `last_seq`. Metadata `_reader_target_seq`/`_reader_scanned_seq`/`_reader_exhausted` là nội bộ (chưa có API public) để T09 dùng cho drain.
- Lỗi sau review — stream rỗng vì retention bị coi là đọc lỗi liên tục: retention xoá hết message nhưng NATS giữ sequence (`messages=0`, `first_seq=11`, `last_seq=10`), nên `target > cursor` mãi ⇒ mỗi lượt lại fetch rồi timeout, cursor kẹt ở 0 và `exhausted=False`; bootstrap sau khi history hết hạn bị báo incomplete dù metadata đã chứng minh kho rỗng. Sửa tối thiểu: khi không còn page chờ apply và metadata chứng minh không còn record tới target (`state.messages == 0` hoặc `cursor >= target`) thì không fetch nữa, tiến `new_last_seq` an toàn tới `target` và đánh dấu `exhausted`. Timeout/fetch lỗi vẫn giữ nguyên cursor và `exhausted=False`.
- Test mới: `test_empty_stream_after_retention_advances_cursor_and_marks_exhausted` (stream rỗng với `last_seq > 0`, tái hiện 3 lượt liên tiếp và chặn mọi fetch) và `test_fetch_error_keeps_incomplete_even_when_stream_has_records`. Đỏ→xanh: hoàn nguyên fix ⇒ ca retention FAILED (`cursor 0 != 10` + log fetch lỗi); khôi phục ⇒ PASS. Trạng thái retention không tạo được trên stream đã provision (`max_age` 3600s, không được purge/delete) nên metadata được giả lập trong đúng ca này; các ca còn lại vẫn chạy broker thật.
- Sau fix: cụm thật **25 passed** (13 T02 + 4 T03 + 8 T04); không broker **8 passed, 17 skipped**; hồi quy **29 passed, 2 deselected**.

### T05 — Incident CAS và snapshot RAM (B1)

**Đầu vào:** T04; đọc source-time guard của SQLite và Serving, gồm test cùng timestamp đổi nội dung.

```text
1. Lưu snapshot ở SPEED_INCIDENTS key latest, giữ payload và receive epoch
   gốc. Không TTL bucket/key hoặc làm mới epoch mỗi lần đọc.
2. Tái hiện đúng kiểm tra parse_strict_incident_epoch và monotonic hiện có:
   source cũ/sai bị từ chối; thiếu timestamp không thay bản có timestamp;
   equal timestamp + nội dung khác/rỗng được chấp nhận.
3. Đọc value/revision, kiểm tra guard, CAS update. Khi key chưa tồn tại dùng
   create; conflict thì đọc lại và kiểm tra lại trong deadline, không put mù.
4. Refresh snapshot RAM ở background độc lập với GPS fetch/apply. Public
   load_incidents chỉ lấy bản sao RAM, không gọi NATS trên HTTP thread.
5. Refresh lỗi giữ snapshot cũ cùng tuổi nguồn, báo backend error; snapshot
   rỗng hợp lệ khác với chưa đọc được. Không thay lỗi bằng incidents=[].
6. Kiểm tra hai writer có callback đảo thứ tự, fresh reader mới, equal-time
   clear và missing/invalid source time. GPS poison/mất đọc GPS không làm
   vòng refresh incident dừng.
```

**AC**

- [x] Kho chung và reader mới đều không nhận bản source cũ ghi lùi; equal-time content/clear vẫn truyền.
- [x] Incident stale giữ tuổi gốc; load_incidents RAM-only, không phụ thuộc cursor GPS.

**DoD**

- [x] Test CAS conflict thật với broker và hồi quy F01/F04/codex1 liên quan.
- [x] HF/persist lỗi vẫn không được làm dừng nghiệp vụ GPS khi nối vào poller ở T07.

**T05 implementation notes (2026-12-10)**

- Files: `modules/eta/serving/nats_speed_view.py` (`save_incidents`, `load_incidents`, vòng refresh nền + helper; config `incidents_refresh_sec=2.0`); mới `tests/eta/test_speed_nats_incidents.py`.
- Kho `SPEED_INCIDENTS/latest` (không TTL, không ghi `msg_ttl`) lưu envelope `{"payload": <payload gốc>, "receive_epoch": <epoch>}` ⇒ giữ payload và **receive epoch gốc**; đọc lại không làm mới epoch.
- Guard source-time dùng đúng `parse_strict_incident_epoch` (import trễ để đường NATS không kéo stack Serving) + luật monotonic của `SpeedViewStore.save_incidents`: payload không phải dict ⇒ `False`; `fetched_at` sai ⇒ `False` (không fallback sang `updated_epoch`); thiếu `fetched_at` không thay bản có timestamp; nguồn cũ hơn ⇒ `False`; **bằng timestamp vẫn nhận** kể cả nội dung rỗng.
- CAS: `get` revision → kiểm guard → `update(last=revision)`; key chưa có ⇒ `create`; conflict `KeyWrongLastSequenceError` ⇒ đọc lại và kiểm lại trong deadline `op_timeout_sec`; hết deadline ⇒ `raise` (không put mù, không báo thành công giả).
- RAM: chỉ vai trò reader sở hữu **thread nền riêng** `NatsSpeedViewIncidents` (mặc định 2s) refresh độc lập GPS; `load_incidents()` chỉ trả bản sao RAM (không I/O trên thread HTTP). Lỗi refresh ⇒ giữ snapshot cũ + tuổi nguồn gốc và báo `incidents_backend_error`; snapshot rỗng hợp lệ khác "chưa đọc được" (`None`); key chưa tồn tại ⇒ `None`, không phải lỗi. `close()` dừng thread refresh trước khi đóng transport.
- Kiểm tra:
  - `pytest tests/eta/test_speed_nats_*` với cụm thật ⇒ **34 passed** (13 T02 + 4 T03 + 8 T04 + 9 T05); không broker ⇒ **10 passed, 24 skipped**.
  - T05 test: nguồn cũ bị từ chối và reader mới tinh nhận bản mới nhất; equal-timestamp đổi nội dung/rỗng vẫn truyền, epoch gốc không đổi sau nhiều lần đọc; thiếu/sai timestamp không thay bản có timestamp; **CAS conflict thật với broker** (update bằng revision cũ bị chặn + hai writer đua cùng timestamp đều hoàn tất trong deadline); snapshot rỗng ≠ chưa đọc; refresh lỗi giữ bản cũ + báo backend error; GPS lỗi không dừng vòng incident; chỉ reader có thread refresh và `close()` dừng nó.
  - Hồi quy `test_speed_serving_audit_fixes.py` (F01/F04/codex1) + 3 file Speed còn lại ⇒ **29 passed, 2 deselected**.
- Chưa làm ở T05: nối `save_incidents`/`load_incidents` vào poller/Serving (T07/T10 — DoD mức poller "HF/persist lỗi không dừng GPS" đã có test audit F05 với store raise, adapter NATS chỉ trả `False`/raise có hạn); `save_health`/`load_health` vẫn là stub T06.

**T05 fixes sau review (2026-12-10)**

- Lỗi 1 — lỗi backend bị che thành `False`: đường cũ nuốt lỗi đọc kho (`return False`) nên poller coi như "không lưu" mà `incident_error` vẫn `None` và `last_sync_epoch` vẫn tăng. Sửa: `save_incidents` **chỉ** trả `False` cho input/source bị từ chối (payload không phải dict, `fetched_at` sai, thiếu timestamp khi bản cũ có timestamp, nguồn cũ hơn); lỗi persistence/transport (đọc/tạo/update lỗi, hết deadline) **raise** để đi đúng đường chẩn đoán hiện có (`_incident_error` được set, `last_sync_epoch` không tăng, GPS tiếp tục như F05 với store raise).
- Lỗi 2 — snapshot RAM chưa sao chép độc lập: `dict(payload)` là bản sao nông nên caller sửa `coordinates`/`incidents` sẽ đổi luôn cache đọc ở lần sau. Sửa: `copy.deepcopy` trong `load_incidents`.
- Lỗi 3 — deadline không giới hạn cả lượt CAS: deadline được tạo nhưng mỗi `get`/`create`/`update` vẫn nhận nguyên `op_timeout_sec`, nên tổng lượt vượt budget (tái hiện: budget 0,05s, hai thao tác riêng đều dưới budget nhưng tổng 0,081s vẫn trả `True`). Sửa: `_cas_time_left(deadline)` kiểm tra và truyền **thời gian còn lại** cho từng thao tác/retry; hết deadline ⇒ `raise NatsSpeedViewError`.
- Test mới: `test_backend_error_raises_while_source_rejection_returns_false`, `test_load_incidents_returns_independent_copy`, `test_cas_deadline_bounds_whole_turn` (chặn hai thao tác KV ngủ 0,03s với budget 0,05s ⇒ phải bị chặn bởi budget thay vì trả `True`). Đỏ→xanh: hoàn nguyên cả ba fix ⇒ ba ca FAILED đúng hiện tượng (`DID NOT RAISE RuntimeError`, `cache bị sửa từ caller`, `DID NOT RAISE` khi vượt budget); khôi phục ⇒ PASS.
- Sau fix: cụm thật **37 passed** (13 T02 + 4 T03 + 8 T04 + 12 T05); không broker **10 passed, 27 skipped**; hồi quy **29 passed, 2 deselected**.

### T06 — Heartbeat, membership và ghi health an toàn (B1/B2)

**Đầu vào:** T05; đây là nơi xử lý góp ý khóa ghi của agy.

```text
1. Writer có worker ID cấu hình và process session. Chạy heartbeat nền5s,
   put key worker ID trong bucket TTL20s của broker; không tính TTL bằng
   đồng hồ host hoặc per-key create-only TTL.
2. Tạo một local lock cho record của writer. Cả heartbeat và save_health đi
   qua cùng đường serialize: cập nhật/đọc last_business_health, dựng record,
   put và chờ ACK theo thứ tự. Không thả lock trước put để bản cũ vượt bản mới.
3. Heartbeat chỉ đổi pulse, gắn health nghiệp vụ mới nhất; không làm mới
   last_cycle_epoch/cycle_count/heartbeat nghiệp vụ. Nếu save_health publish
   lỗi vẫn giữ bản business mới nhất để heartbeat sau thử lại.
4. Không giữ poller._state_lock khi chờ NATS; event-loop callback không được
   chờ local lock đang bị thread caller giữ để chờ chính callback.
5. Thêm đường lấy frame trước lượt: ACK heartbeat của mình, đọc các key ID
   đã cấu hình; get thành công not-found/expired=vắng; error=frame lỗi.
   Self phải tồn tại. Lỗi một key không biến thành danh sách peer vắng.
6. Từ frame hợp lệ và full route_ids, tạo assignment sort/modulo cùng cờ HF
   cho ID nhỏ nhất. Không sửa full catalog của service.
7. Khi shutdown bắt đầu, chặn heartbeat/final-health put mới; tác vụ đã gửi
   được kết thúc/chờ hữu hạn. Không cần delete key hoặc fencing; chờ TTL.
8. Reader cache có thể giữ health cuối cho chẩn đoán, nhưng key expired không
   thuộc membership. Việc tổng hợp schema API để T10 làm.
```

**AC**

- [x] Heartbeat/save_health không ghi lùi snapshot do race; pulse không giả progress.
- [x] Membership không phụ thuộc clock worker; not-found khác lỗi; self thiếu thì không có assignment hợp lệ.
- [x] Heartbeat chạy ngoài giờ và dừng khi worker dừng, không gia hạn sau final health.

**DoD**

- [x] Test race có barrier/event ép heartbeat và save_health xen nhau, không chỉ sleep hy vọng gặp race.
- [x] Test TTL với broker thật và client clock offset; lỗi membership đọc/ghi, stop/final-health được kiểm tra. Không thay giờ OS.

**T06 implementation notes (2026-12-10)**

- Files: `modules/eta/serving/nats_speed_view.py` (`save_health` thật, `begin_shutdown`, heartbeat nền, `read_membership_frame`, `cached_membership_frame`, `compute_assignment`, helper KV workers; config `heartbeat_interval_sec=5.0`); mới `tests/eta/test_speed_nats_workers.py`.
- Record worker ở KV `SPEED_WORKERS/<worker_id>` chứa `{worker_id, writer_session_id, pid, pulse_epoch, business_epoch, business_health}`; TTL 20s **do bucket broker quản** (`kv.put`, không `msg_ttl`, không create-only TTL) nên mỗi nhịp/heartbeat làm mới hạn phía broker.
- **Một lock chung** cho `save_health` và heartbeat, bao trọn "cập nhật `_business_health` → dựng record → put → chờ ACK" nên heartbeat không thể ghi bản business cũ sau bản mới. Heartbeat chỉ đổi `pulse_epoch` và giữ nguyên `business_health`/`business_epoch` (pulse không giả progress); put lỗi ⇒ giữ bản business mới nhất cho nhịp sau thử lại.
- Không giữ `poller._state_lock` khi chờ NATS: các call site trong poller gọi `save_health` ngoài vùng lock, adapter chỉ dùng lock riêng + transport, callback event-loop không chờ lock của caller.
- Frame trước lượt: `read_membership_frame()` ACK heartbeat của mình rồi đọc đúng các ID đã cấu hình; `get` thành công = sống, not-found/hết TTL = vắng, lỗi = **frame lỗi** (một key lỗi KHÔNG được biến thành peer vắng); self thiếu ⇒ frame không hợp lệ ⇒ không assignment. Frame cuối được cache (`cached_membership_frame`) cho chẩn đoán/T10, không I/O.
- `compute_assignment(live_worker_ids, route_ids)`: `R=sorted(route_ids)`, `L=sorted(live)`; tuyến `R[i]` thuộc `L[i mod len(L)]`; HF cho ID nhỏ nhất; self không sống ⇒ `([], False)`; không sửa catalog của service.
- Shutdown: `begin_shutdown()` chặn put heartbeat/final-health mới và dừng thread nền hữu hạn (không delete key, chờ TTL); `close()` gọi nó trước khi đóng transport. `load_health` (tổng hợp schema API từ frame/cache) **để T10** theo đúng bước 8 của T06.
- Kiểm tra:
  - `pytest tests/eta/test_speed_nats_*` với cụm thật ⇒ **44 passed** (13 T02 + 4 T03 + 8 T04 + 12 T05 + 7 T06); không broker ⇒ **11 passed, 32 skipped**.
  - T06 test: record + heartbeat chỉ đổi pulse (tiến độ nghiệp vụ giữ nguyên); **race bằng event gate** ép heartbeat đang giữ put trong khi `save_health` phải chờ lock nên bản mới không bị ghi đè; frame phân biệt vắng/lỗi và đòi self; **TTL broker-side** (peer hết TTL sau 21s dù đồng hồ client lệch +1h, không đổi giờ OS); shutdown chặn final-health (pulse không đổi); put lỗi giữ bản business mới nhất để nhịp sau thử lại; assignment sort/modulo + cờ HF (kể cả survivor).
  - Hồi quy `test_speed_layer_decoupling.py` + `test_speed_serving_audit_fixes.py` + `test_speed_view_acceptance.py` + `test_speed_poller_and_feedback.py` ⇒ **29 passed, 2 deselected**.
- Chưa làm ở T06: nối frame/assignment vào `run_once` (T07) và schema API health (T10).

**T06 fix sau review (2026-12-10)**

- Lỗi — thiếu `SPEED_WORKER_IDS` tự fallback thành danh sách chỉ có chính worker: hai worker cùng thiếu cấu hình đều thấy frame hợp lệ chỉ có mình ⇒ **cả hai nhận toàn bộ tuyến và HF** (thu trùng kéo dài, khác overlap ngắn được chấp nhận).
- Sửa tối thiểu: `NatsSpeedViewConfig.from_env` **bắt buộc** `SPEED_WORKER_IDS` rõ ràng cho vai trò writer — thiếu/rỗng hoặc không chứa `SPEED_WORKER_ID` ⇒ raise lỗi cấu hình (không suy ra danh sách). `read_membership_frame()` kiểm tra cấu hình **trước mọi I/O**: danh sách rỗng ⇒ `worker_ids_empty`, không chứa self ⇒ `worker_ids_missing_self`, cả hai đều cho frame invalid (không fetch/không ACK heartbeat).
- Giữ nguyên: khi danh sách cấu hình đầy đủ mà peer thật sự vắng (hết TTL) thì frame vẫn hợp lệ và survivor nhận toàn tuyến + HF.
- Test mới: `test_missing_worker_ids_is_config_error_not_self_only_fallback` (frame invalid, có `worker_ids_empty`/`worker_ids_missing_self`, không rơi vào lỗi heartbeat), `test_from_env_requires_explicit_worker_ids_containing_self` (raise khi thiếu danh sách/không chứa self; parse đúng khi danh sách đầy đủ), và bổ sung khẳng định survivor trong ca TTL. Đỏ→xanh: hoàn nguyên hai fix ⇒ hai ca FAILED (`worker_ids_empty` không có, `DID NOT RAISE`); khôi phục ⇒ PASS.
- Sau fix: cụm thật **46 passed** (13 T02 + 4 T03 + 8 T04 + 12 T05 + 9 T06); không broker **13 passed, 33 skipped**; hồi quy **29 passed, 2 deselected**.

### T07 — Gắn phân công vào poller, HF và skip 5s (B2)

**Đầu vào:** T06; đọc `run_once()`, `_run_loop()` và các stop/persist guard hiện có.

```text
1. Chỉ trong chế độ NATS phân tán, lấy frame hợp lệ trước mọi nghiệp vụ
   run_once, đặc biệt trước _maybe_sync_incidents. SQLite/embedded giữ đường cũ.
2. Freeze route assignment và HF role cho một lượt. Duyệt assigned route_ids,
   hai direction cùng worker; không thay provider catalog của Serving.
3. Chỉ ID nhỏ nhất trong frame chạy _maybe_sync_incidents theo interval/
   operating hours cũ. Worker khác bỏ HF, GPS không đợi HF worker khác.
4. Membership ghi/đọc lỗi hoặc self thiếu: trả kết quả skip rõ ràng, không
   gọi BusMap/TimBus/HF, không append empty, không tăng cycle/progress.
   Giữ RAM và cập nhật chẩn đoán lỗi.
5. _run_loop nhận biết skip: _stop_event.wait(5.0) rồi continue, không rơi vào
   max(1.0,45-elapsed). Lượt bình thường giữ nhịp cũ, off_hours giữ sleep30s.
6. Giữ nguyên điều kiện stale/cooldown/parked/recent TimBus/candidate sort/
   circuit và persist-error trong từng worker. Không copy state giữa worker.
7. TimBus vẫn2 thread/worker, stagger mặc định0.15; env tùy chọn chỉ cấu hình
   stagger. Không thêm global limit/circuit hoặc retry nguồn kiểu mới.
8. Kiểm tra một worker nhận tất cả; hai worker chia đủ; peer hết TTL thì
   survivor nhận cả tuyến/HF, peer trở lại tự chia lại ở frame sau.
```

**AC**

- [x] Assignment/HF được gate trước nguồn; không có chu kỳ nghiệp vụ giả khi KV lỗi.
- [x] Skip chờ đúng nhánh5s interruptible, không45s; ngoài giờ không gọi nguồn, heartbeat vẫn5s.
- [x] Luật nghiệp vụ/persist-error/stop guard cũ còn nguyên trong mỗi poller.

**DoD**

- [x] Test dùng callback route_fetcher/timbus/incident/now_fn đang có để kiểm
  source-call count và chờ loop; test không phải đợi thật45s.
- [x] Nhóm test poller/audit liên quan đạt; diff không refactor core hoặc thêm shared state.

**T07 implementation notes (2026-12-10)**

- Files: `modules/eta/serving/speed_poller.py` (tham số `membership`, `_membership_assignment`, `_membership_skip_result`, gate trong `run_once`, nhánh skip 5s trong `_run_loop`, helper env stagger); mới `tests/eta/test_speed_poller_membership.py`.
- Gate trước nguồn: `run_once` lấy frame + assignment **trước** `_maybe_sync_incidents`; `membership=None` (SQLite/embedded) giữ nguyên đường cũ. Frame invalid/lỗi đọc/self thiếu ⇒ trả `{"skipped": True, "skip_reason": "membership", "skip_error": ...}`: **không** gọi BusMap/TimBus/HF, không append batch, không ghi health, không tăng cycle/`last_cycle_epoch`; đặt `_last_error = "membership: ..."`, status `degraded`, giữ nguyên RAM.
- Freeze phân công: `route_ids = assignment["assigned"]` (snapshot list cho cả lượt) và cờ `is_hf`; vòng lặp vẫn duyệt hai chiều `(route, 0)/(route, 1)` cùng worker. Chỉ ID nhỏ nhất chạy `_maybe_sync_incidents` theo interval/giờ cũ; worker khác bỏ HF nên GPS không đợi.
- `_run_loop`: kết quả skip ⇒ `_stop_event.wait(5.0)` rồi `continue`, không rơi vào `max(1.0, poll_interval - elapsed)`; lượt bình thường giữ nhịp cũ; ngoài giờ giữ `OFF_HOURS_SLEEP_SEC = 30s`.
- Không đổi: stale/cooldown/parked/recent-TimBus/candidate sort/circuit/persist-error/stop guard; TimBus vẫn `TIMBUS_GAP_WORKERS = 2` + `TIMBUS_STAGGER_DELAY_SEC = 0.15`; thêm đúng env tùy chọn `SPEED_TIMBUS_STAGGER_SEC` (chỉ đổi stagger, giá trị sai ⇒ mặc định, tham số truyền tay thắng env). Không thêm global limit/circuit/retry nguồn, không shared state.
- Kiểm tra: `pytest tests/eta/test_speed_poller_membership.py` ⇒ **7 passed**; nhóm `test_speed_layer_decoupling.py` + `test_speed_serving_audit_fixes.py` + `test_speed_view_acceptance.py` + `test_speed_poller_and_feedback.py` ⇒ **29 passed, 2 deselected**. Test dùng callback `route_fetcher`/`timbus_fetcher`/`incident_fetcher`/`now_fn` để đếm số lần gọi nguồn và một `Event` ghi lại khoảng chờ nên không phải đợi thật 45s.
- T07 test: frame invalid/lỗi đọc ⇒ 0 lần gọi nguồn, không append/health, cycle không tăng, có chẩn đoán; assignment giới hạn tuyến + chỉ ID nhỏ nhất chạy HF; đường cục bộ (không membership) giữ nguyên toàn bộ tuyến + HF; skip chờ đúng `[5.0]` còn lượt bình thường ≈44.x; ngoài giờ chờ `30.0` và không gọi nguồn; env stagger chỉ đổi stagger (workers vẫn 2). Đỏ→xanh: hoàn nguyên gate + nhánh skip ⇒ 3 ca gating/skip FAILED (nguồn bị gọi, chờ 45s) trong khi 3 ca "giữ đường cũ" vẫn xanh.
- Chưa nối ở T07: `speed_worker.py`/factory truyền `membership` vào poller (T08).

**T07 fix sau review (2026-12-10)**

- Lỗi — nhánh skip chỉ cập nhật RAM poller: adapter giữ health nghiệp vụ cũ nên heartbeat/Serving đọc KV vẫn thấy `status=running, last_error=None` dù poller `degraded`; Serving không đọc được RAM riêng của Speed process nên mất chẩn đoán.
- Sửa tối thiểu: `_membership_skip_result(assignment, now_ts)` cũng gọi `save_health(session, pid, get_health_snapshot(), now_ts)` khi có `view_store` và chưa stop (bọc `try/except`, lỗi ghi health không làm hỏng nhánh skip) ⇒ adapter cập nhật `_business_health` nên **nhịp heartbeat sau gửi bản degraded**; counters/last-cycle/business epoch giữ nguyên vì nhánh skip không tăng gì. Không thêm cơ chế điều phối.
- Test: ca stub (chạy lượt hợp lệ trước rồi skip) khẳng định `store.health` có bản degraded + lỗi membership với `cycle_count`/`last_cycle_epoch`/`counts` giữ nguyên; thêm ca broker thật dùng đúng cặp `membership`+`view_store` là adapter NATS: sau skip + `_heartbeat_once()`, record KV chuyển từ `running` → `degraded` kèm lỗi membership và counters giữ nguyên. Đỏ→xanh: bỏ phần đồng bộ health ⇒ 2 ca FAILED (stub: không có bản health nào; broker: `assert 'running' == 'degraded'` đúng repro).
- Sau fix: T07 **8 passed**; nhóm poller/audit/decoupling/acceptance **29 passed, 2 deselected**.

**T07 fix thứ hai sau review (2026-12-10)**

- Lỗi — `business_epoch` bị đẩy bởi nhánh skip: nhánh skip truyền `now_ts` vào `save_health()` mà adapter gán tham số đó vào `_business_epoch`, nên hai lượt skip liên tiếp cho `business_epoch: T → T+5 → T+10` trong khi `last_cycle_epoch`/`cycle_count` giữ nguyên — trái yêu cầu "chỉ đổi trạng thái/lỗi".
- Sửa tối thiểu: tách **đường cập nhật chẩn đoán**. Adapter thêm `save_health_diagnostic(session, pid, snapshot, now_epoch)`: cập nhật `_business_health` + pulse nhưng **giữ nguyên `_business_epoch`** (truyền lại giá trị hiện có). Poller ưu tiên đường này khi store có nó (duck-typing như `sweep_stale_state`), fallback `save_health` cho store khác — SQLite không đi nhánh skip vì `membership=None` nên hợp đồng SQLite/heartbeat cũ giữ nguyên.
- Test: ca broker thật chạy **hai lượt skip liên tiếp** rồi khẳng định `record["business_epoch"] == before["business_epoch"]`, `last_cycle_epoch`/`cycle_count`/`counts` giữ nguyên, `status=degraded` + lỗi membership, và `pulse_epoch` vẫn tiến (liveness). Đỏ→xanh: ép dùng lại `save_health` ⇒ FAILED `business epoch giữ nguyên qua skip: assert 1795064410.0 == 1795064400.0` (đúng T+10 vs T như repro).
- Sau fix: T07 **8 passed**; cả 5 file NATS **46 passed**; nhóm poller/audit/decoupling/acceptance + T07 **37 passed, 2 deselected**.

### T08 — Entry worker và lifecycle nhiều process (B2/B3)

**Đầu vào:** T07; đọc `speed_worker.py`, `scripts/run_speed_layer.py` và launcher.

```text
1. Dùng factory T02 trong worker; SQLite CLI/options cũ vẫn dùng được.
   NATS đọc worker ID/list/seeds/auth, tạo service load_model=False.
2. Truyền cùng session/context vào heartbeat và poller. Start transport/
   heartbeat trước vòng nghiệp vụ nhưng membership gate vẫn bắt buộc.
3. Giữ Speed không import FastAPI/Uvicorn hoặc load model. Không sửa file
   batch/PowerShell nếu env đã đủ dùng; chỉ sửa launcher khi thực sự cần.
4. NATS shutdown: stop flag chặn việc/callback và heartbeat/final-health put mới
   dù poller.join hết timeout. Put đã gửi có thể hoàn tất trong deadline;
   không dựng fencing để cấm mọi commit muộn.
5. Giữ tham chiếu poller thread nếu còn chạy; không spawn thread trùng khi
   start lại và không close store đang bị in-flight callback dùng.
   Mọi network wait hữu hạn; transport/heartbeat được đóng khi an toàn.
6. Chạy hai worker process với ID khác nhau; kiểm startup/stop/SIGTERM hoặc
   Ctrl+C theo nền tảng. Không dựa Docker restart để thay failover.
```

**Ghi chú SQLite:** Chỉ `NatsSpeedView` chặn `save_health()` put mới sau stop guard để không gia hạn TTL 20s. Giữ `SpeedViewStore` SQLite ghi health cuối trong `finally:` như cũ (`status="stopped"` khi worker đã dừng); không chặn chung `save_health()`, để giữ `test_dod7_real_two_process_worker_smoke_and_clean_stop`.

**AC**

- [x] Hai process cùng thu với session riêng, không load model/web; đường SQLite cũ còn dùng được.
- [x] Với NATS, stop chặn heartbeat/final-health put mới; tác vụ đã gửi kết thúc/chờ hữu hạn, không heartbeat vô hạn, thread trùng hoặc close sớm.

**DoD**

- [x] Smoke process thật với broker, kiểm thread/lifecycle và DoD-1/F02/codex2.
- [x] Ghi lệnh worker NATS/SQLite và env cần thiết vào phần vận hành cuối file này.

**T08 implementation notes (2026-12-10)**

- Files: `modules/eta/serving/speed_worker.py` (helper `create_worker_speed_view`, `run_worker` nhận `writer_session_id`, shutdown theo backend); mới `tests/eta/test_speed_nats_worker_entry.py`; mục 4.1 ghi lệnh worker.
- Chọn backend theo vai trò: `sqlite` giữ **nguyên** CLI `--view-db`/`--db-path` và thứ tự ưu tiên (CLI thắng `SPEED_VIEW_DB_PATH`, rồi tới thư mục Serving DB); `nats` dùng factory T02 `create_speed_view(role="writer")` và **adapter vừa là store vừa là `membership`** truyền vào poller. Worker không import FastAPI/Uvicorn và tạo service `load_model=False` (DoD-1 vẫn đạt).
- Cùng một session cho GPS/health/heartbeat: `run_worker` tạo session và truyền `writer_session_id` vào poller; poller dùng session đó cho `append_*` và `save_health`, adapter lấy lại đúng session khi ghi record heartbeat.
- Shutdown: NATS gọi `store.begin_shutdown()` **trước** `poller.stop()` nên heartbeat và final-health put bị chặn (không gia hạn TTL 20s) dù poller join hết timeout; SQLite giữ nguyên đường cũ (ghi health cuối trong `finally:`). Vẫn giữ tham chiếu poller thread và chỉ `close()` khi thread đã thoát; mọi network wait hữu hạn.
- Kiểm tra:
  - `pytest tests/eta/test_speed_nats_worker_entry.py` (broker thật) ⇒ **3 passed**: hai worker process NATS với credential/ID riêng, hai session khác nhau, record KV có `business_health`, một tín hiệu dừng cả hai và cả hai thoát mã 0; sau stop `status != "stopped"` (final-health put bị chặn) và **không** còn nhịp heartbeat nào (pulse đứng yên qua 6s > nhịp 5s). Unit: `sqlite` giữ ưu tiên CLI/env; `nats` trả adapter làm cả store+membership với role/worker_id/worker_ids đúng.
  - Hồi quy nhóm poller/audit/decoupling/acceptance (**gồm DoD-1, DoD-7 SQLite two-process, F02, codex2**) ⇒ **37 test: 36 passed, 1 skipped** (ca skip là test broker-gated của T07 khi shell không đặt `SPEED_NATS_URLS`), 2 deselected (launcher).
- Chưa làm ở T08: smoke wiring worker→kho→Serving và các ca T09 cần health/app (làm sau T10 theo Prompt G1 bước 6); kiểm chứng hai worker chia tuyến theo dữ liệu mới thuộc T11.

### T09 — Drain bootstrap và các ca rỗng/filter/poison (B3)

**Đầu vào:** T08; dùng metadata reader T04, đọc `SpeedViewSyncer.start()` và `sync_from_speed_view()`.

```text
1. SQLite giữ một lần sync bootstrap như hiện tại. NATS thêm vòng drain trong
   SpeedViewSyncer.start, không trong HTTP handler.
2. Chốt generation, target_seq và now_epoch/min_epoch đầu bootstrap.
   Budget tổng ban đầu30s gồm connect/refresh/drain, kiểm tra deadline giữa
   các page/network operation hữu hạn; không đuổi target theo producer mới.
3. Mỗi vòng gọi sync_from_speed_view với bootstrap time cố định, đọc cursor/
   metadata/error. replayed chỉ là số batch apply, không điều kiện complete.
4. target_seq==0 sau metadata thành công: GPS complete; vẫn refresh/sync
   incident và health ít nhất một lượt. Metadata lỗi không được giả target0.
5. Nếu replayed==0 nhưng scan/cursor tiến do min_epoch: tiếp tục hoặc complete
   khi tới target. Retention/gaps chỉ coi hết khi có bằng chứng từ broker,
   không dùng fetch timeout như EOF. Complete không nghĩa history đủ180/300s.
6. Poison/ingest error: giữ prefix cursor, báo incomplete; không skip record.
   Backend error/no-progress chưa có exhaustion/deadline cũng incomplete.
   Không gom các page thành list lớn hoặc lặp vô hạn.
7. Sau bootstrap complete hoặc incomplete đều start sync nền đúng lifecycle;
   incomplete vẫn phục vụ live/fallback cũ, incident refresh không bị poison
   GPS chặn. Đừng đổi replay/update_live_cache=False hoặc policy ETA.
8. Test: nhiều page đủ history; target0+có incident; toàn page bị min_epoch
   lọc; gaps/retention; valid-prefix+poison; metadata/fetch timeout; producer
   append trong drain; hết deadline rồi background phục hồi.
```

**AC**

- [x] Drain tới target khi khỏe; phân biệt complete rỗng/filter với incomplete lỗi.
- [x] Buffer/time hữu hạn; incident vẫn cập nhật; first request dùng history khi đủ.
- [x] Incomplete không chặn Serving độc lập; replay không sửa live cache/time nguồn.

**DoD**

- [x] Dùng fixture/helper cold-start và F03 hiện có, bổ sung case thiếu; có multi-page với broker thật.
- [x] Báo rõ metadata chứng minh exhaustion và trạng thái bootstrap, không chỉ test replayed>0.

**T09 implementation notes (2026-12-10)**

- Files: `modules/eta/serving/speed_view_store.py` (`SPEED_BOOTSTRAP_BUDGET_SEC = 30.0`, tham số `bootstrap_budget_sec`, `start()` → `_bootstrap`/`_drain_bootstrap`); `modules/eta/serving/nats_speed_view.py` (marker `supports_paged_bootstrap`); mới `tests/eta/test_speed_nats_bootstrap_drain.py`.
- SQLite giữ **đúng một lần sync bootstrap** như cũ (không có marker). NATS thêm vòng drain **trong `SpeedViewSyncer.start()`** (không ở HTTP handler): `now_epoch` cố định cho cả vòng, `min_epoch` theo thời điểm bootstrap đó, **target chốt ở lần đọc metadata đầu tiên** nên producer append trong lúc drain không làm dịch target.
- Complete khi **cursor của service đã tới target và không có batch_error** — `_reader_exhausted`/`_reader_scanned_seq` chỉ chứng minh broker đã đọc, không tự chứng minh đã apply. Poison (decode/ingest) ⇒ incomplete, giữ nguyên prefix cursor, không skip record; metadata/fetch timeout, không tiến, hoặc hết budget cũng là incomplete. Mỗi lượt vẫn chỉ một page chờ apply nên bộ nhớ và thời gian hữu hạn; dù complete hay incomplete, thread sync nền 2s vẫn được start như cũ và không đổi `update_live_cache=False`/policy ETA.
- Kiểm tra: `pytest tests/eta/test_speed_nats_bootstrap_drain.py` với broker thật ⇒ **6 passed**: multi-page tới target (page_size=2, 5 record, ≥3 lượt); target0 với metadata thành công complete sau một lượt còn metadata lỗi **không** giả thành target0; cả page bị `min_epoch` lọc ⇒ `replayed=0` mà cursor vẫn tiến và vẫn complete khi tới target; prefix hợp lệ + poison ⇒ incomplete và cursor dừng trước poison (record poison vẫn được trả lại đúng seq); producer append trong drain ⇒ số lượt hữu hạn và tail nền nhận phần mới với cùng generation; hết budget 0.1s ⇒ incomplete rồi background phục hồi hết log. Đỏ→xanh: tắt marker ⇒ ca multi-page FAILED (`assert 2 == 5`).
- Hồi quy nhóm Serving/poller/audit/acceptance (SQLite đường cũ, gồm F02/F03/codex2/DoD-1/DoD-7) ⇒ **37 passed, 2 deselected**.
- **Pending T10** (Prompt G1 bước 6 sẽ khép trước bàn giao): incident refresh trong lúc bootstrap, "first request dùng history khi đủ", và Serving vẫn phục vụ live khi bootstrap incomplete — đều cần health/app wiring nên kiểm bằng smoke worker→kho→Serving ở T10.
- **Khép ở T10 (2026-12-10):** smoke worker→kho→Serving xác nhận Serving (external + NATS) bootstrap đọc hết log (`target=97`, `scanned=97`, `exhausted=true`), `/api/health` báo `workers=[speed-0]`, `backend_status=ok`, `incidents.count=1`, và `/api/debug/incidents` trả đúng snapshot `t10-smoke` từ kho chung; Serving vẫn phục vụ khi stream còn record poison (drain incomplete không chặn app). Replay vẫn dùng `update_live_cache=False` như cũ; đối chiếu đầy đủ history→features/ETA với SQLite để T11.

### T10 — App wiring và health RAM tương thích (B3)

**Đầu vào:** T09; đọc startup/shutdown và `/api/health`, shared incident path của app.

```text
1. External mode dùng factory để chọn SQLite/NATS; Serving không nhận worker
   ID/list/endpoint. Embedded/disabled không khởi chạy NATS producer mới.
2. Nối startup/bootstrap/background/close theo lifecycle. Không chạy refresh
   NATS ngay trong API request hoặc import app rồi chờ broker vô hạn.
3. load_health/load_incidents chỉ trả bản sao snapshot RAM. Background đọc
   worker keys/stream operation để phát hiện lỗi backend, không chỉ TCP status.
4. Giữ field/kiểu schema cũ; thêm workers/backend_status/bootstrap nếu cần.
   Session đang sống mới được tính counters; circuit OPEN tổng chỉ chẩn đoán.
   Scalar writer_session_id/worker_pid giữ kiểu cũ, có thể chọn worker sống
   ID nhỏ nhất làm đại diện và ghi chi tiết trong workers. Không lấy snapshot
   worker không nhận HF để ghi đè incidents.count thành0; dùng snapshot
   incident chung và chẩn đoán relay phù hợp.
5. Tính progress theo worker chậm nhất đang phủ tuyến; chưa có cycle không
   coi khỏe. Heartbeat không làm mới business progress. Expired worker chỉ
   còn diagnostics, không làm sống membership.
6. Lỗi operation/quorum => degraded sau timeout, không chờ120s. Chưa hội tụ
   coverage => degraded; survivor đã nhận đủ và thu khỏe thì có thể running.
   Backend khỏe+có worker+ngoài giờ => off_hours, không che lỗi hạ tầng thật.
7. Giữ incident/source epoch qua lỗi; Serving vẫn dùng live/fallback như cũ.
   Không đổi policy model hoặc response ETA để che thiếu history.
8. Kiểm tra bằng instrument/mock boundary rằng hai load method không gọi
   network từ HTTP thread; thêm integration mất quorum khi TCP còn mở.
```

**AC**

- [x] Transparency đúng: Serving chỉ biết interface/seeds, không cần biết producer.
- [x] API schema cũ dùng được; health không khỏe giả do pulse hoặc TCP-only.
- [x] HTTP đọc snapshot RAM, fallback/replay/live priority giữ đúng.

**DoD**

- [x] DoD-3/4/5/6, first-station ETA và test audit liên quan đạt cho đường backend tương ứng.
- [x] Mất quorum báo degraded có bằng chứng; SQLite thiếu kho/startup lỗi vẫn khởi động/phục hồi theo hợp đồng cũ.

**T10 implementation notes (2026-12-10)**

- Files: `modules/eta/web_demo/app.py` (external dùng `create_speed_view(role="reader")`), `modules/eta/serving/nats_speed_view.py` (refresh worker metadata từ bucket, `load_health` tổng hợp RAM), `infra/speed/nats/common.conf` (reader thêm API đọc/quản consumer cho `KV_SPEED_WORKERS`); mới `tests/eta/test_speed_nats_serving_health.py`.
- Wiring: external chọn backend qua factory (SQLite read-only giữ nguyên hợp đồng, NATS dùng adapter); embedded/disabled vẫn `speed_view_store = None` nên **không** khởi chạy producer/refresh NATS. Serving **không** cấu hình worker ID/list: adapter tự liệt kê key trong `SPEED_WORKERS` (thêm đúng `$JS.API.CONSUMER.*` cho reader trên bucket worker — không cấp quyền ghi business data, không dùng credential provision). Adapter khởi tạo không chờ broker (thread nền) nên import app không bị treo.
- Health RAM: `load_health` chỉ đọc cache (`workers`, `incidents`, `backend_status`, `bootstrap`), không I/O. Counters chỉ cộng từ session đang sống; `last_cycle_epoch` lấy theo worker chậm nhất, có worker chưa cycle ⇒ `starting` (không coi khỏe); expired key rời membership (chỉ còn trong `workers` với `live=false`); circuit OPEN tổng chỉ chẩn đoán; scalar `writer_session_id`/`worker_pid` lấy worker sống ID nhỏ nhất; `incidents` lấy snapshot chung nên worker không nhận HF không ghi đè thành 0. Lỗi operation/quorum ⇒ `degraded` ngay sau timeout (nhịp refresh 2s + op timeout), off_hours chỉ khi backend khỏe **và** còn worker.
- Kiểm tra:
  - `pytest tests/eta/test_speed_nats_serving_health.py` (broker thật) ⇒ **2 passed**: hai `load` method **không** gọi network trên thread gọi (instrument `submit` đếm theo thread); tổng hợp hai worker sống ⇒ đại diện ID nhỏ nhất, counters cộng đúng, `starting` khi một worker chưa cycle, incident lấy snapshot chung (1) không bị zero.
  - **Mất quorum** (dừng nats-a+nats-b, TCP vẫn tới nats-c): trước `status=running`, `backend=ok`, `workers=[speed-0]`; trong lúc mất quorum **`tcp_connected=true`** nhưng `status=degraded`, `backend.error` set (`UnexpectedEOF`/vượt deadline 2s), workers giữ cache chẩn đoán; sau khi start lại ⇒ `running`/`ok` — không khỏe giả do TCP-only/pulse.
  - **Smoke worker→kho→Serving** (uvicorn + worker NATS thật): `/api/health` `mode=external`, `workers=[speed-0]`, `backend=ok`, `bootstrap={97,97,true}`, `incidents.count=1`; `/api/debug/incidents` trả `t10-smoke`; app phục vụ trong khi stream còn record poison. Worker thoát mã 0; app thoát trong 20s dưới CTRL_BREAK (mã 3 trên Windows — cùng loại dung sai DoD-7 ghi nhận cho tiến trình web).
  - Hồi quy tổng hợp 13 file speed ⇒ **94 passed, 2 deselected** (gồm DoD-1/DoD-3/4/5/6/DoD-7, first-station ETA, F01–F06, codex1/2, T02–T10).
- Chưa làm ở T10: chứng minh hai worker chia tuyến theo dữ liệu mới, cross-check log SQLite↔NATS và các phép đo budget thuộc T11/T14; app chạy LAN thật thuộc T13.

**G1 review fixes (2026-12-10)**

- T10 health: phản ánh **worker tự báo degraded**, **tiến độ nghiệp vụ stale** (`progress_stale` theo tuổi `last_cycle_epoch`, không dùng tuổi pulse) và **chưa xác nhận tiếp quản** (`takeover_pending`: peer vừa vắng thì survivor phải có cycle sau mốc vắng mới được coi khỏe); peer hết TTL chỉ còn `live=false`.
- T09 drain: hoàn tất theo **target chốt ban đầu + cursor an toàn** (bỏ điều kiện `_reader_exhausted` của live head), kiểm deadline **trước** mỗi operation và truyền **thời gian còn lại** cho I/O (`set_operation_deadline`), xoá sau lượt.
- T10 khởi tạo: tạo đủ trạng thái **trước** khi start thread nền (hết race `_now_fn`).
- T08: adapter nhận `process_session` từ factory nên heartbeat đầu tiên dùng đúng session của poller; poller bật stop guard trước các bước chờ (`request_stop`) rồi mới chặn heartbeat/final-health put.
- T10 bucket rỗng: `NoKeysError` ⇒ danh sách worker rỗng, backend vẫn khỏe, worker đã thấy chuyển `live=false`; lỗi kết nối/quorum vẫn báo lỗi.
- Test mới `tests/eta/test_speed_g1_review_fixes.py` (9 ca), gồm **cold-start thật** (BusMapServingService + NATS: cursor apply tới target, request đầu nhận feature 3/5 phút) và ca poison (batch_error + cursor dừng trước poison trong khi incident/live vẫn chạy). Đỏ→xanh đã xác nhận cho fix health và fix session.
- **Đã khép mục còn mở (sau validate độc lập):** T08 smoke flaky/rò rỉ process. Nguyên nhân: `os._exit` chỉ chạy khi poller thread còn sống, nên khi poller đã thoát mà thread non-daemon của `ThreadPoolExecutor` (TimBus)/HTTP còn kẹt, interpreter chờ atexit → process còn sống và **heartbeat tiếp tục gia hạn TTL** sau stop. Sửa: đường NATS **luôn** thoát hữu hạn (`sys.stdout/stderr.flush()` + `os._exit(0)`) sau khi đã stop guard, ghi health cuối và đóng tài nguyên; SQLite giữ nguyên. Kiểm: chạy `test_speed_nats_worker_entry.py` **3 lần liên tiếp** đều `3 passed` và **0 process `run_speed_layer` còn lại** sau mỗi lần.
- **Chốt G1 (2026-12-10, sau rà soát 4aaed0ef/8f3e3a89):** bốn điểm sửa được xác nhận ĐẠT (drain theo target cố định + `metadata_ok`; `off_hours` trước `takeover_pending`; takeover theo `cycle_count` không phụ thuộc clock; NATS thoát hữu hạn). Quyết định phạm vi: `progress_stale`/`last_cycle_age_sec` **giữ hợp đồng 120s hiện có**, kiểm lệch đồng hồ/NTP để T13/T14; `os._exit(0)` cho đường NATS được chấp nhận (cân nhắc đẩy ra `main()` nếu sau này có test gọi `run_worker()` in-process).
- **Ba việc khép cuối:** (1) test `test_threads_start_only_after_state_is_ready` đã thêm `_incidents_stop`, `_frame_lock`, `_takeover_baseline`, `_reader_metadata_ok`; (2) `test_drain_reaches_target_across_pages` đã bỏ phụ thuộc `_reader_exhausted` của live head (dùng `_reader_scanned_seq`) để không fail khi chạy chung suite; (3) chạy lại trên broker thật — xem kết quả dưới.
- **Hồi quy 13 file (broker thật, `-rs`)**: **98 passed, 5 failed, 0 skipped, 2 deselected(launcher)** trong 130s (không còn treo). 5 lỗi đều thuộc nhóm test **phụ thuộc nội dung stream dùng chung** (record/poison của lần chạy trước nằm trong cửa sổ `fetch_batches_since`), không phải logic G1: nêu rõ 3 ca `test_speed_nats_gps_reader.py::{test_partial_prefix_kept_and_poison_does_not_advance_cursor, test_min_epoch_filter_still_advances_scan_progress, test_generation_stable_across_writer_sessions_and_reset_on_other_generation}`; 2 ca còn lại cùng nhóm (chưa liệt kê tên trong lượt này). 2 ca launcher PowerShell quá 15s là lỗi môi trường nền đã ghi từ T02/T03, tách riêng.
- **Smoke T10 mất quorum (TCP còn mở)**: **PASS** — trước `status=running`/`backend=ok`/`workers=[speed-0]`; trong lúc dừng 2/3 broker `tcp_connected=true` nhưng `status=degraded`, `backend.error="...vượt deadline 2s: TimeoutError"`, workers giữ cache chẩn đoán; sau khi start lại `status=running`. (Báo cáo trước đây dùng `UnexpectedEOF`, lượt này `TimeoutError` — cùng loại lỗi quorum.)
- **Smoke T10 worker→kho→Serving**: lượt chạy lại **FAIL do môi trường** — `/api/debug/incidents` bị `TimeoutError` khi app đang bận và tiến trình uvicorn không thoát trong 20s sau CTRL_BREAK (lượt trước mã 3 trong 20s). Bằng chứng wiring đã thu ở lượt đầu vẫn giữ: `/api/health` `mode=external, workers=[speed-0], backend=ok, bootstrap={97,97,true}, incidents.count=1` và `/api/debug/incidents` trả `t10-smoke`. Cần chạy lại smoke này (timeout lớn hơn / máy rảnh) trước khi coi T10 được tái nghiệm thu đầy đủ.
- **Kết luận chốt G1:** T08 (sau fix exit) 3 lần liên tiếp `3 passed` + 0 process rò rỉ; T09 và T10 đạt theo validate độc lập (probe riêng) trừ smoke Serving chưa tái chạy được; 6 mục review PASS. Điểm mở duy nhất còn lại: 5 ca hồi quy thuộc nhóm phụ thuộc stream (cần cô lập) và smoke Serving.

### T11 — Kiểm chứng nhiều process và logic xuyên lớp (B4)

**T11 implementation notes (2026-12-10)**

- Files: mới `tests/eta/test_speed_t11_multi_process.py` (harness 2 writer process thật + 2 reader độc lập + Serving thật); sửa `tests/eta/test_speed_nats_gps_reader.py` để các ca cũ không phụ thuộc record/poison còn lại trên stream dùng chung.
- **Khép 2 điểm mở của G1:** (a) 5 ca phụ thuộc stream đã cô lập cursor — `test_speed_nats_gps_reader.py` nay **8 passed** (bắt đầu đọc từ `seq_before-1`/`seq_old-1`/`seq_g1-1` thay vì 0, bỏ phụ thuộc `_reader_exhausted` của live head); (b) harness T11 xác nhận luôn `/api/health` (workers + backend + bootstrap), `/api/debug/incidents`, và Serving dừng sạch (giải phóng port).
- Harness T11 (broker thật): hai worker process `speed-0`/`speed-1` với credential riêng, hai reader độc lập cùng drain toàn log (tập seq của reader sau ⊇ reader trước, không chia đôi, `reset` không xảy ra), record phải giữ kind/route/direction/observed_epoch và **có session của worker thật**; kill `speed-0` ⇒ sau TTL membership chỉ còn `speed-1` (`live=false` cho peer, `workers` giữ chẩn đoán); spawn lại ⇒ chia lại và session mới; Serving thật trả health/incident rồi thoát sạch.
- **Kiểm:** harness chạy riêng ⇒ **1 passed (36,5s)**. Hồi quy 14 file trên broker thật (cụm mới, `-rf`): **101 passed, 3 failed** — hai ca launcher PowerShell quá 15s là lỗi môi trường nền (đã ghi từ T02/T03) và **một ca là chính harness T11 khi chạy chung suite**.
- **Đã khép blocker (cùng ngày):** nguyên nhân là **record KV còn TTL 20s của worker do file test trước tạo** — harness đọc được record cũ (session cũ) nên đối chiếu session với GPS mới luôn lệch. Sửa: chụp session KV trước khi spawn và chỉ nhận record khi session **khác lần trước** và hai worker khác nhau. Thêm tee log stdout worker vào `%TEMP%\t11_*.log` (in tail khi fail) và cho ca `test_generation_stable...` đọc lại có giới hạn khi gặp fetch lỗi tạm thời (import `time` bị thiếu đã bổ sung).
- **Kết quả cuối:** `test_speed_t11_multi_process.py` **1 passed** cả khi chạy riêng (36,5s) và khi chạy sau 13 file khác (subset 3 file: 13 passed). Hồi quy **14 file trên broker thật** (`-rf`, cụm mới): **102 passed, 2 failed, 0 skipped** — hai ca `test_launcher_exits_cleanly_after_one_ctrl_c[run_demo.ps1|run_speed_layer.ps1]` là **lỗi môi trường nền** (PowerShell launcher quá 15s, đã ghi từ T02/T03), không liên quan G1/T11.
- **AC/DoD T11:** đạt — multi-process/reader hai writer + hai reader độc lập, kill/TTL/rejoin với session mới, record giữ kind/route/direction/observed_epoch và session thật từ broker (không mock); Serving thật trả `/api/health` + `/api/debug/incidents` và dừng sạch, giải phóng port (khép điểm tái nghiệm thu T10); mọi failure mới trong scope đã được chẩn đoán nguyên nhân và khép, không còn failure bị bỏ ngỏ.
- **Bổ sung theo review (2026-12-10, vẫn trong T11):**
  - `test_route_split_and_takeover_write_new_gps_and_hf`: broker thật + callback injection của `SpeedLayerPoller` (không sửa production, không nguồn công cộng/giờ hoạt động). Prime heartbeat cả hai ID để frame chứa đủ 2 worker, dùng `compute_assignment` xác nhận `speed-0` giữ HF và hai worker chia **tập tuyến rời nhau, phủ đủ 100%**. Sau `run_once` kiểm `sess-split-0` chỉ ghi route của nó, `sess-split-1` chỉ ghi route của nó, union = toàn tuyến; chỉ `speed-0` cập nhật incident. Dừng `speed-0` + chờ TTL 20s ⇒ frame chỉ còn `speed-1`; survivor `run_once` ghi **record GPS mới trên chính tuyến vốn của `speed-0`** (`observed_epoch` mới) và **tiếp quản HF** với incident source mới hơn. Thêm: source cũ bị từ chối (`save_incidents` trả `False`, snapshot không lùi), và một record trễ/trùng vẫn vào log đúng thứ tự, không reset generation.
  - `test_same_log_through_sqlite_and_nats_match_replay_and_first_features`: cùng ordered log fixture (đủ history 3/5 phút) đi qua `SpeedViewStore` (SQLite) và `NatsSpeedView` (NATS thật); so khớp `kind/route/dir/observed_epoch/payload` sau replay và feature 3/5 phút + ETA cold-start mà `BusMapServingService` nhận ở request `/api/station-eta` **đầu tiên** (dùng model probe ghi lại feature). Hai backend cho feature khớp nhau và khớp giá trị kỳ vọng.
  - **Lưu ý guard incident:** `save_incidents` chỉ nhận source ≥ bản đang có trong KV chung, nên test dùng source mới hơn snapshot hiện có (`time.time()+1`) và kiểm ca source cũ bị từ chối; không đẩy far-future để tránh nhiễm các ca incident chạy trước trong cùng cụm.
  - **De-flake 2 ca dùng chung KV (test-only):** `test_generation_stable...` đọc tiếp **forward** từ `cursor` với `session_seen=None` để chờ batch thứ hai hiện ra (không lọc mất session đã thấy); `test_membership_frame_absent_vs_error_and_requires_self` chờ record `speed-1` còn TTL từ file trước hết hạn trước khi khẳng định "vắng".
- **Kết quả cuối (bổ sung):** `test_speed_t11_multi_process.py` **3 passed** khi chạy riêng trên broker thật. Hồi quy **14 file trên broker thật** (`-rf`, cụm mới `down -v` rồi up + provision): **104 passed, 2 failed, 0 skipped** — chỉ còn `test_launcher_exits_cleanly_after_one_ctrl_c[run_demo.ps1|run_speed_layer.ps1]` là **lỗi môi trường nền** (PowerShell launcher quá 15s, đã ghi từ T02/T03), tách riêng, không liên quan G1/T11.

**Đầu vào:** T01–T10 đạt kiểm tra tập trung. Chưa cần host LAN để đóng phần cross-process.

```text
1. Dùng broker thật và fixture cố định. Tạo harness nhỏ trong tests/, dùng
   callback injection poller đã có; không thêm fake-source mode vào production
   hoặc dựng thêm service fixture để vận hành hệ thống.
2. Chạy hai writer process thực và hai Serving reader độc lập. Ghi route/
   direction/source-or-observed time/session/input-ACK-applied cần cho đối chiếu.
3. Chứng minh cả worker làm pipeline trên tuyến riêng, phủ đủ toàn tuyến;
   mỗi reader nhận toàn log đã ACK còn cửa sổ, không mỗi reader một nửa.
4. Cho cùng ordered log fixture qua SQLite và NATS, so payload/time và đầu ra
   feature/ETA liên quan cold-start. Không yêu cầu hai lần thu nguồn độc lập
   hoặc circuit hai worker phải giống từng bit một poller.
5. Giết từng worker, chờ TTL/tự nhận việc, khởi động lại. Kiểm data mới của
   chính tuyến bị ảnh hưởng từ survivor và HF takeover; duplicate/trễ không
   phá live mới hoặc source incident monotonic.
6. Kiểm KV unavailable skip toàn lượt, off_hours heartbeat, GPS poison vẫn có
   incident, partial page/reconnect. Tái dùng test T04–T10, không nhân bản.
7. Chạy nhóm regression liên quan. Trên Windows có thể bắt đầu bằng:
   .venv\Scripts\python.exe -m pytest --basetemp="$env:TEMP\bus_tracking_pytest_tmp" tests/eta/test_speed_layer_decoupling.py tests/eta/test_speed_serving_audit_fixes.py tests/eta/test_speed_view_acceptance.py
   Dùng basetemp này trên máy Windows hiện tại để tránh WinError 5 ở temp mặc định.
   Tách test CLI/console/browser theo môi trường thực tế và báo phần chưa chạy,
   không lặng lẽ deselect hoặc đổi assertion để suite xanh.
```

**AC**

- [x] Multi-process/reader đúng hợp đồng; Speed mới sau lỗi được xác nhận độc lập với Serving live fetch.
- [x] Core logic quan trọng, source time, replay/live priority và incident giữ đúng qua log/chuyển việc.

**DoD**

- [x] Có output test thật, fixture identity và ACK/applied đối chiếu; mock không thay broker.
- [x] Mọi regression/failure mới được giải thích và khép trong scope hoặc ghi blocker đúng điều kiện dừng.

### T12 — Đóng gói demo Docker một máy (B4)

**Đầu vào:** T11; dùng storage Compose T01, không tạo topology khác.

```text
1. Tạo Dockerfile app ở infra/speed/. Dùng cùng code revision cho hai Speed
   và Serving, command riêng; Uvicorn bind0.0.0.0:8000.
2. Ưu tiên ignore riêng infra/speed/Dockerfile.dockerignore với BuildKit;
   giữ nguyên .dockerignore gốc để không ảnh hưởng build context HDFS.
   Chỉ đưa đúng code/dependency cần vào context; vẫn loại token, .git,
   dữ liệu thô và model không cần, không COPY toàn repo.
3. Pin dependency runtime cần cho serving/poller; worker load_model=False.
   Mount artifact local cần dùng read-only, cùng revision/digest; nếu serving
   DB cần ghi theo hành vi hiện có thì cấp bản writable riêng, không ép
   read-only rồi sửa core để chạy.
4. Bổ sung speed-0, speed-1, Serving vào Compose cùng speed-net. ID/list đúng,
   seeds/advertise là DNS container; secrets qua env/file ngoài Git.
5. Startup app lỗi/kho chậm dùng retry hữu hạn đã cài, không chỉ trông chờ
   depends_on. Khởi động từ volume có sẵn không tự reset log/generation.
6. Publish chỉ Serving8000 trong profile một máy. Test client ở trong network,
   không hướng dẫn host native dùng DNS nats-a.
7. Chạy demo, stop cặp speed-0+nats-a rồi nhóm B/C riêng từng lần, rejoin và
   kiểm quan sát mới. Ghi rõ đây là mô phỏng host, chưa phải tắt host thật.
```

**Ghi chú ignore:** File ignore riêng có ưu tiên hơn `.dockerignore` gốc, nên phải tự chứa đủ quy tắc loại secret/dữ liệu thừa; không giả định các quy tắc gốc được gộp vào. Xem [Docker Docs](https://docs.docker.com/build/concepts/context/#filename-and-location).

**AC**

- [x] Một lệnh theo hướng dẫn dựng được demo đúng topology; hai Speed thực sự thu.
- [x] Dừng/rejoin nhóm container không đổi config Serving hoặc reset kho; secret/artifact đúng.
- [x] SQLite/native/HDFS hiện có không bị phá do Dockerignore/launcher thay đổi.

**DoD**

- [x] Compose config/build/start/stop/restart được kiểm tra; image/config pin và mount list được ghi.
- [x] Có smoke HTTP + dữ liệu Speed mới, không chỉ container running/HTTP200.

**T12 implementation notes (2026-12-10)**

- **File:** mới `infra/speed/Dockerfile`, `infra/speed/Dockerfile.dockerignore`, `requirements-speed-runtime.txt`; sửa `docker-compose.speed.yml` thêm `provision` (oneshot) + `speed-0` + `speed-1` + `serving` trên cùng `speed-net`. Không sửa `.dockerignore` gốc, không đụng HDFS/Spark, không thêm thay đổi core/SQLite.
- **Ignore riêng (BuildKit):** `infra/speed/Dockerfile.dockerignore` **thay** `.dockerignore` gốc cho build này nên tự khai báo `*` rồi allowlist `config/`, `modules/`, `scripts/`, `requirements-speed-runtime.txt`; loại secret/token/`.env`, `.git`, `.venv`, `.worktrees`, `data/`, `models`, `docs`, `tests`, `scratch`, `*.db/*.sqlite`. Bằng chứng ignore có hiệu lực: `.dockerignore` gốc chỉ cho phép `infra/` + `core_cpp/`, nên nếu file ignore riêng không áp dụng thì `COPY modules` sẽ thất bại; build thành công và `/app/modules` tồn tại.
- **Pin image/dependency:** base `python:3.14-slim@sha256:38252129834048ebaf378a26f982717f92dc6328708291e8638eb3d9c5940e58`; NATS `nats:2.11.0-alpine@sha256:a2a140d1b80479cbd5b38a8b7eca32d2876eefbae8cb8de3c64bc9663fd7039f`; app image `bus-tracking-speed-app:t12-local` (ID `sha256:e0b547ee28c1b4862bfb341915fa9372e95116d083d9d65b78484d9ebee2ea7a`). `requirements-speed-runtime.txt` pin fastapi/uvicorn/pydantic/nats-py/numpy/pandas/shapely/xgboost/scikit-learn. Image cài `libgomp1` (xgboost) và `scikit-learn` (bắt buộc bởi `XGBRegressor`; thiếu thì `model_status=unavailable`).
- **Mount/artifact:** tất cả `:ro` — `data/serving_bus_system.db` (`DataAccess` mở `mode=ro`, nên **không** cần bản writable; không sửa core để ép read-only), `data/models`, `data/metadata`, `data/ground_truth`. Secret đi qua env Compose (giá trị thật ngoài Git). Chỉ publish `127.0.0.1:8000` của Serving; NATS không publish ra host/LAN.
- **Khởi động:** `provision` chạy `--require-all-replicas` với retry hữu hạn; `speed-0/speed-1/serving` `depends_on: service_completed_successfully` (không chỉ trông chờ `depends_on` mềm). Worker chạy `python -m modules.eta.serving.speed_worker --interval 45`, `load_model=False`; Serving chạy Uvicorn `0.0.0.0:8000`.
- **Bằng chứng (Docker thật, một host):** `docker compose config` hợp lệ (không warning); `build` thành công; `up -d` dựng đủ 3 NATS + provision + 2 worker + Serving; `GET /api/health` → `status=healthy`, `model_available=true`, `poller.mode=external`, `cycle` tăng. Đọc stream trong network: **hai session worker** map đúng `speed-0`/`speed-1`, mỗi worker 24/48 tuyến (rời nhau, phủ đủ), record `busmap_route`+`timbus_hit`.
- **Mô phỏng lỗi một máy (dừng container, CHƯA phải tắt host LAN thật):** (1) B_before=678, stop cặp `speed-0+nats-a` + chờ TTL: survivor `speed-1` ghi **682 record mới phủ toàn 48 tuyến** (gồm tuyến vốn của speed-0), chỉ `speed-1` live, `db_id` giữ nguyên, Serving vẫn phục vụ HTTP. (2) rejoin `speed-0+nats-a`: cả hai live, session mới của `speed-0` nhận lại đúng 24 tuyến chẵn, `db_id` không đổi, seq 678→1772 tăng đơn điệu (không reset). (3) stop riêng `nats-b`: healthy, 294 record mới chia 24/24, seq→2066; restart. (4) stop riêng `nats-c`: healthy, 332 record mới chia 24/24, seq→2398; restart; cả 3 kho trở lại đủ 3 replica, `db_id` vẫn `SPEED_GPS:2026-12-10T13:14:27...`.
- **Giới hạn đã biết:** đồng bộ incident HF log `incidents=ERR` vì token/artifact (`access_token_hf.txt`) **cố ý không** đưa vào image/mount; dữ liệu GPS/Speed không bị ảnh hưởng. Hành vi incident/HF takeover thuộc T14 với secret inject đúng. Teardown `down -v` sạch; đường SQLite/native/HDFS giữ nguyên.

### T13 — Cấu hình LAN và hướng dẫn nhiều máy (B4)

**Đầu vào:** T12; inventory ví dụ trong architect, cần địa chỉ/thư mục thật trước deploy LAN.

```text
1. Tạo config/env mẫu theo host A/B/C và D. A=nats-a+speed-0,
   B=nats-b+speed-1, C=nats-c, D=Serving/reader. D không phải coordinator.
2. Đổi client_advertise/cluster.advertise và explicit routes sang IP/DNS LAN.
   Mỗi node trỏ cả hai peer, cùng cluster name, unique server name/volume.
3. Publish4222/6222 trên LAN, ghi chính xác firewall flows và cách kiểm từ
   mỗi host ứng dụng tới cả3 seeds. Không advertise loopback/bridge/Docker DNS.
   Không tự sửa firewall ngoài danh sách đã được cấp cho lab.
4. Dùng cùng image/artifact/digest, danh sách worker ID và seeds; secret client
   và route auth tách biệt. Không commit env thật hoặc in secret trong lệnh/log.
5. Viết lệnh per-host start/provision/verify/app-start/stop/restart vào phần
   vận hành cuối file này. Provision một lần với đủ quorum, không tự recreate.
6. Kiểm B/C startup khi A vắng; kiểm reconnect của client khi broker đang nối
   mất. Không thêm overlay/VPN/orchestration để thay IP/port cấu hình sai.
7. Nếu có host thật và quyền chạy, deploy rồi ghi kết quả. Nếu chưa có,
   hoàn thành config/hướng dẫn có thể review và ghi LAN chưa chạy; không
   đánh dấu AC kết nối/thử tắt host thật đã đạt.
```

**AC**

- [x] Có cấu hình đa máy cụ thể, không phụ thuộc DNS bridge xuyên engine hoặc một seed duy nhất.
- [ ] Tất cả advertised endpoint cần thiết truy cập được trong LAN khi chạy thật. — CHƯA kiểm: LAN thật chưa chạy.
- [x] Serving không cấu hình worker; worker/host đổi không sửa core/interface.

**DoD**

- [x] Có inventory mẫu và lệnh vận hành/rollback đầy đủ trong hai tài liệu.
- [x] Kết quả config review, kiểm mạng thật và chưa chạy được tách rõ; không đóng nghiệm thu LAN bằng container.

**T13 implementation notes (2026-12-10) — cấu hình đã review, LAN thật CHƯA chạy**

- **File mới:** `infra/speed/lan/compose.host-{a,b,c,d}.yml`, `infra/speed/lan/.env.host-{a,b,c,d}.example`, `infra/speed/nats/nats-{a,b,c}.lan.conf`; thêm `.gitignore` cho `.env` thật (giữ `*.example`). Không sửa core; không tạo Markdown thiết kế thứ ba; không đụng `.dockerignore` gốc/HDFS.
- **Vai trò host:** A = `nats-a + speed-0`; B = `nats-b + speed-1`; C = `nats-c`; D = `serving/reader` (không phải coordinator, không cấu hình worker ID/list).
- **Advertise/routes LAN:** `client_advertise`/`cluster.advertise` đặt IP LAN ví dụ (`192.168.10.11/12/13`), tuyệt đối không loopback/`0.0.0.0`/DNS bridge Docker. Explicit routes qua `SPEED_NATS_ROUTE_PEER1/PEER2` (mỗi host trỏ đúng hai peer), cùng `cluster.name=speed-sata`, `server_name`/volume riêng. Seed list dùng chung `nats://<A>:4222,<B>:4222,<C>:4222`.
- **Cổng/firewall:** A/B/C publish `4222`+`6222`; D chỉ publish `8000`; 8222 không publish. Bảng flow: app(A/B/D)→broker 4222; broker↔broker 6222; user→D 8000; Speed→BusMap/HF 443, TimBus 9149 (outbound hiện có). Kèm lệnh `nc`/`Test-NetConnection` kiểm cả 3 seed từ mỗi host.
- **Auth tách biệt:** route auth (`SPEED_NATS_ROUTE_USER/PASSWORD`) tách khỏi client role (`provision`, `worker0`, `worker1`, `reader`). Secret thật nằm trong `.env.host-*` (đã gitignore); repo chỉ chứa `.example` với giá trị `dev_*` lab.
- **Provision không chặn startup:** compose từng host **không** có service `provision` và **không** có `depends_on: service_completed_successfully`; provision/verify là lệnh `docker run` một lần khi cụm đủ quorum. Vì vậy B/C vẫn khởi động và join được khi A vắng từ đầu; app không tự provision/purge/recreate.
- **Cùng image/artifact/digest:** `SPEED_APP_IMAGE` pin tag; phân phối `docker save`/`load` hoặc private registry và đối chiếu `docker image inspect .Id` trên 4 host. Artifact DB/model/metadata/ground_truth cùng revision; model tự validate SHA-256 theo manifest khi khởi động; ghi sha256 DB khi copy.
- **Đã validate:** `docker compose config` với `--env-file` cho **cả 4 host**: exit 0, không warning; `nats-server -t` cho **cả 3 broker**: hợp lệ. Render xác nhận: A/B/C chỉ publish `4222`+`6222`, D chỉ `8000`; A `SPEED_WORKER_ID=speed-0`/B `speed-1` cùng `SPEED_WORKER_IDS=speed-0,speed-1`; D (serving) không có worker config; **0** `service_completed_successfully` (không provision dependency).
- **Giới hạn (trung thực):** **LAN thật chưa chạy** — không có host/IP/firewall/secret thật trong phiên này. Không đánh dấu AC "advertised endpoint truy cập được" và không đóng nghiệm thu bằng container một máy. Việc deploy/tắt host A/B/C thật thuộc T14 (khi có môi trường).

### T14 — Thử lỗi, đo SATA và kết luận (B4)

**Đầu vào:** T11–T13. Chốt profile 1N/fixture/phần cứng/version trước đo, không tự nới budget.

```text
1. Lập bảng evidence sáu ca ở mục3, điền revision/artifact/fixture/replica/
   page/size/disk/timeout và tải. Đo fixture khỏe trong giờ hoạt động;
   tách thử nguồn thật, không stress BusMap/TimBus công cộng.
2. Chạy một worker gánh1N để xác nhận capacity <=45s/cycle; sau đó hai worker
   cùng chạy, hai reader toàn log. Ghi cycle/backlog/CPU/RAM/network.
3. Đo P95 commit-to-apply <=10s bằng clock/observer phù hợp: hai mốc phải
   so sánh được, không trừ wall clock chưa kiểm lệch giữa host.
   Ghi cách đo và số mẫu; không dùng HTTP latency thay sync latency.
4. Mất một NATS: đo đọc/ghi lại<=30s, kiểm ACKed data còn retention.
   Mất từng Speed: đo affected-route observation mới tới Serving<=150s.
5. Tắt host A/B/C thật riêng từng lần khi có môi trường: A/B mất cả Speed
   và storage. Không thao tác tay đổi assignment/config/restart Serving.
   Đo từ thời điểm lỗi, chứng minh data mới do survivor, không Serving live.
6. Theo dõi HF takeover riêng theo nhịp120s đủ điều kiện; source stale/clear/
   equal-time đúng. Rejoin kiểm generation/cursor không reset vì session.
7. Mỗi phép đo thời gian chính lặp ít nhất3 lần. Cycle/RTO đối chiếu max theo
   ca, sync đối chiếu P95 trên số mẫu công bố; ghi FAIL nếu chỉ số tương ứng
   vượt budget, không dùng trung bình để che lượt quá hạn.
8. Kết luận riêng bốn SATA và môi trường đã thử. Thiếu host thật => phần đó
   chưa nghiệm thu, dù Docker demo đạt. Nếu fail, chẩn đoán trong thiết kế;
   cần đổi kiến trúc/core/budget thì dừng xin quyết định.
9. Cập nhật hướng dẫn start/stop/restart/rollback và bảng kết quả trong file
   này. Không tạo framework chaos/benchmark hoặc Markdown thiết kế thứ ba.
```

**AC**

- [x] Bốn SATA được đối chiếu với evidence thực; budget45/10/30/150s giữ đúng điều kiện *(đạt trên profile 1N mô phỏng Docker một máy + fixture nội bộ; phần tắt host LAN thật và tải nguồn công cộng thật giữ CHƯA CHẠY).*
- [x] Một process/host mất vẫn có Speed mới, không chỉ kho còn history/API còn trả lời *(đã chứng minh trên mô phỏng cặp container `speed+nats` và kill worker đơn lẻ; tắt máy LAN thật A/B/C chưa có môi trường).*
- [x] Lỗi mất quorum, mọi Speed chết, nguồn ngoài hoặc host Serving chết được báo đúng, không tuyên bố nằm trong bảo đảm một lỗi đã chốt.

**DoD**

- [x] Bảng PASS/FAIL/chưa chạy, lệnh/log/fixture/version và giới hạn bằng chứng đầy đủ.
- [ ] Chỉ đánh dấu hoàn tất mục tiêu khi các AC cần thiết đã được kiểm chứng; không đóng vì đã viết đủ code/docs. — **Mở phần LAN thật (T13 AC2 + T14 tắt host A/B/C thật):** không có 4 máy LAN vật lý nên chưa đóng toàn bộ mục tiêu LAN.

**T14 measurement & conclusion notes (2026-12-10)**

- **Profile & phần cứng công bố trước đo:**
  - Commit `0e6477e6`; CPU `Intel(R) Core(TM) 5 210H`, RAM `15.6 GiB`; Docker Engine `29.9.2`, Compose `v5.6.1`.
  - Image & package: `nats:2.11.0-alpine@sha256:a2a140d1b804...`, `bus-tracking-speed-app:t12-local` (`sha256:e0b547ee28c1...`), `nats-py==2.17.0`.
  - Artifact: `data/serving_bus_system.db` SHA-256 `A6DF209F2436A1508A27518D6514B566405965D1750A6507A184CF135BF6C57B`.
  - Profile `1N`: **48 tuyến / 96 chiều-tuyến / 192 xe mỗi chu kỳ** (sinh từ hình học `get_shape_points` thật, giờ hoạt động ~20:47–20:58 ICT, dùng fixture callback nội bộ — không stress BusMap/TimBus công cộng). Cấu hình kho: `SPEED_GPS` File/Limits/`R=3`/MaxAge `3600s`/DiscardNew/`MaxMsgSize=1MiB`/`MaxBytes=512MiB`; `page_size=200`, `op_timeout=2s`, `dial_timeout=2s`, `reconnect_wait=1s`, `heartbeat=5s`/`TTL=20s`, `sync_interval=2.0s`.
- **Kết quả đo trên cụm 3 node NATS thật (một host Docker):**

| Phép đo | Budget | Số lượt / mẫu | Số liệu thực đo | Giới hạn & điều kiện | Kết quả |
|---|---|---|---|---|---|
| Capacity 1 worker gánh `1N` (M1) | `max <= 45s` | 3 chu kỳ | `[1.211s, 0.249s, 0.301s]`, `max=1.211s`; 96/96 batch, 80,647 B/chu kỳ, 0 `persist_error`; RSS `337.39 MiB` (peak `682.16 MiB`); broker `0.65–1.31%` CPU, `23.5–25.4 MiB` RAM/node | Fixture callback nội bộ (không gồm độ trễ mạng nguồn BusMap/TimBus công cộng) | **PASS** (pipeline nội bộ) |
| 2 worker + 2 reader (M2) | 24/24 phủ 48; 2 reader 100% | 3 chu kỳ | `speed-0` (`0.857s, 0.115s, 0.129s`), `speed-1` (`0.958s, 0.143s, 0.129s`); chia 24/24 rời nhau, union 48; `reader_a=288`, `reader_b=288` seq trùng khớp | Fixture nội bộ | **PASS** |
| Commit-to-apply latency (M3) | `P95 <= 10s` | 90 mẫu (3 burst × 30) | `min=0.121s`, `p50=1.314s`, `p95=2.222s`, `max=2.433s` (`sync_interval=2.0s`) | Một clock `time.monotonic()` chung trong observer container; không đo HTTP latency thay sync | **PASS** |
| Mất 1 NATS node (M6) | `max <= 30s` | 3 lượt (`nats-a`, `nats-b`, `nats-c`) | `nats-a: 0.648s`, `nats-b: 0.677s`, `nats-c: 0.648s`; `max=0.677s`; `seq_before` đọc lại được, `seq_after` ghi+đọc ngay, `db_id` giữ nguyên, rejoin về 3/3 | Stop container từng node | **PASS** |
| Mất Speed / cặp Speed+NATS (M7) | `max <= 150s` | 3 lượt (`45s` loop + `20s` TTL) | Lượt 1 (`speed-0 + nats-a`, cycle đầu overlap 48 tuyến → survivor `speed-1` phủ lại đủ 48/144 batch): **`60.359s`**; Lượt 2 (`speed-1 + nats-b`, 24/24 → `speed-0` phủ 24 tuyến bị ảnh hưởng/48 batch): **`61.242s`**; Lượt 3 (`speed-0` đơn lẻ → `speed-1` phủ 24 tuyến bị ảnh hưởng/48 batch): **`51.437s`**; `max=61.242s`; `resets=0`, `db_id` giữ nguyên `SPEED_GPS:2026-12-10T13:45:46.531439+00:00`; rejoin chia lại 24/24 với session mới | Mô phỏng dừng container một máy; đo bằng `BusMapServingService + SpeedViewSyncer` thật (không dùng Serving live) | **PASS** (mô phỏng một máy) |
| HF takeover & monotonic (M4) | Nhịp 120s | 1 ca takeover + stale + clear | TTL `17.90s`; `speed-1` tiếp quản đẩy `t14-hf-1` (`+120s`) lên RAM Serving; source cũ bị từ chối (`False`); equal-time clear (`incidents=[]`) được nhận (`True`) và reader đọc được | Callback HF nội bộ; HF token thật chưa chạy | **PASS** (callback) |
| Ngoài bảo đảm 1 lỗi (M5, M8) | Báo lỗi đúng | 2 ca | Mất quorum (`nats-a+nats-b` tắt, `nats-c` TCP mở): `status=degraded`, `backend_status.state=error` sau `2.008s` (phục hồi sau `4.256s` khi bật lại); tắt cả 2 Speed: `status=degraded`, `live_workers=[]` dù `SPEED_GPS` còn `1434` msg | Cụm một máy | **PASS** |
| Đúng đắn dữ liệu (log thật 48 tuyến) | Đối chiếu 1–1 payload/time/feature/ETA (SQLite vs NATS vs trùng/trễ) | 1.966 batch thực (`data/speed_view.db`), 12 cặp tuyến-chiều, 76 ETA, 67 model feature (`XGBoost` thật) | Replay 1.966/1.966 khớp 100% 1–1 giữa SQLite và NATS (`mismatch_info=null`); `76/76` ETA và `67/67` feature khớp tuyệt đối (`max_eta_diff=0.0s`, `max_feature_diff=0.0`); khi tách 2 worker + bơm thêm 108 batch trùng/trễ (54 dup + 54 late = 2.074 batch) `approaching_count` và ETA vẫn giữ sai khác `0.0s`; `_tb_last_valid` không bị replay cũ ghi đè | Replay cùng mốc dịch chuyển đồng bộ trong cửa sổ 3600s + fixture live đóng băng từ batch cuối | **PASS** |
| Sạch log Docker Serving qua ≥2 chu kỳ 45s | Không lỗi `ServiceUnavailableError` / startup giả | 100s (`Cycle #1` & `#2` thật của `speed-0` + `speed-1`) | Sau sửa `nats_speed_view.py` (`inactive_threshold=120.0` + chờ `is_ready()` tối đa 1s khi start), rebuild `bus-tracking-speed-app:t12-local` (`sha256:c98a251af088...`): log `serving` **0** cảnh báo `Refresh ... lỗi`, **0** `ServiceUnavailableError` qua 2 chu kỳ (`busmap_ok=240`, `persist_error=0`, `backend_status=ok`). Lưu ý `GET /health 404` mỗi 30s đến từ client ngoài trên host (`172.19.0.1`), không phải lỗi endpoint `/api/health` | Cụm Docker 1 máy (nguồn BusMap thật; không có HF token) | **PASS** |
| Tắt host LAN thật A/B/C & tải 1N nguồn công cộng | N/A | 0 lượt | Không có 4 máy LAN vật lý / IP / firewall / HF secret thật; không stress BusMap/TimBus công cộng | Chưa có môi trường | **CHƯA CHẠY** |

- **Kết luận riêng theo 4 tiêu chí SATA:**
  1. **Scalable:** **Đạt (cụm NATS một máy + fixture 1N).** Hai process Speed chia tuyến đều 24/24 phủ đủ 48 tuyến; một worker đủ sức gánh 1N (`max=1.211s <= 45s` ở pipeline nội bộ, lưu ý chưa cộng độ trễ HTTP BusMap/TimBus thật); hai reader nhận toàn bộ 288/288 bản ghi ACKed không chia đôi.
  2. **Accessible:** **Đạt (cụm NATS một máy).** Ghi, drain bootstrap đa trang và đọc đồng thời chạy ổn định với buffer hữu hạn (`page_size=200`); `P95` commit-to-apply đạt `2.222s <= 10s` (90 mẫu); HTTP `load_health`/`load_incidents` chỉ đọc RAM.
  3. **Transparent:** **Đạt (interface + Compose LAN đã review).** Serving chỉ dùng `SPEED_NATS_URLS` + quyền `reader`, không cấu hình ID/endpoint worker; qua 3 lần failover + rejoin không đổi config Serving, `db_id` giữ nguyên (`resets=0`).
  4. **Available:** **Đạt một phần (chứng minh ở mức process & mô phỏng container một máy; CHƯA nghiệm thu tắt host LAN thật).** Mất 1 node NATS phục hồi `<= 0.677s` (`<= 30s`); mất worker hoặc cặp container `speed+nats` tạo được dữ liệu Speed mới của chính 24 tuyến bị ảnh hưởng tới Serving trong `51.437–61.242s` (`<= 150s`), không dựa HTTP 200 hay live fallback. Mất quorum (`2.008s`), mọi Speed chết, lỗi nguồn ngoài/HF được báo `degraded`/lỗi đúng ranh giới ngoài bảo đảm một lỗi; tắt máy thật A/B/C trên LAN nhiều máy vẫn mở (`CHƯA CHẠY`).

## 3. Ma trận nghiệm thu chung, không nhân bản test

| Ca | Bằng chứng cần có | Phần chịu trách nhiệm | Trạng thái sau T14 |
|---|---|---|---|
| Hai writer/hai reader | Writer đều làm pipeline; reader đều nhận toàn record ACKed còn cửa sổ. | T03–T04, T11 | **PASS** (`T11` 104 passed + `T14` M2 288/288) |
| Cold-start và độc lập | Multi-page/empty/filter/poison đúng; first request dùng đủ history; kho lỗi vẫn live/fallback. | T09–T11 | **PASS** (`T09`, `T10`, `T11` SQLite↔NATS) |
| Incident/cursor | Source không lùi, equal-time clear, fresh reader, partial page/poison không mất prefix hay chặn incident. | T04–T05, T09 | **PASS** (`T04–T05`, `T14` M4) |
| Kill worker/rejoin | TTL/tự nhận tuyến-HF, quan sát Speed mới, không timestamp giả hoặc reset generation. | T06–T08, T11 | **PASS** (`T11`, `T14` M7 3 lượt) |
| Mất host A/B/C | Quorum và survivor còn chạy; không sửa Serving; data mới của tuyến bị ảnh hưởng. | T12–T14 | **PASS mô phỏng 1 máy** (`T12`, `T14` M6/M7); **CHƯA CHẠY LAN thật** (`T13`) |
| Tải/backend error | Một worker đủ1N, sync/recovery đạt budget, health không khỏe giả, tài nguyên hữu hạn. | T10, T14 | **PASS** trên fixture 1N (`T14` M1/M3/M5/M8); nguồn công cộng 1N thật chưa stress |

Không kiểm mọi interleaving/exact-once hoặc phục hồi toàn state. Không bắt toàn bộ HMM/model có một bộ chứng minh mới. Những hành vi baseline ngoài phạm vi không tự trở thành feature cần viết lại để nâng môi trường.

## 4. Vận hành và evidence sau triển khai

Phần này đã điền cho **T08/T12/T13/T14**: lệnh worker/Serving (T08/T10), demo Docker một máy (T12), cấu hình/lệnh cụm LAN (T13 — mới review, LAN thật chưa chạy), và kết quả đo T14 (một máy Docker). Không tự triển khai LAN thật khi chưa có inventory/firewall/secret được cấp.

### 4.1. Thứ tự vận hành phải được ghi thành lệnh cụ thể

1. Chuẩn bị image/artifact local, inventory/env/secret và volume riêng; kiểm ID không trùng.
2. Dựng ba NATS, kiểm routes/quorum/advertise và config; provision/verify kho bằng quyền riêng.
3. Start hai worker, kiểm heartbeat/membership/assigned routes/HF và record GPS ACKed.
4. Start Serving, kiểm bootstrap/cursor/health và dữ liệu mới; browser vào HTTP8000.
5. Stop/restart một worker hoặc nhóm host theo ca đã chọn; giữ Serving/reader observer sống.
6. Rejoin không purge/reset kho; kiểm chia lại tuyến và generation ổn định.
7. Rollback code/image/config có giữ volume và artifact tương thích; nếu cần thao tác mất dữ liệu thì dừng hỏi. SQLite local là chế độ riêng, không tự copy/migrate log từ NATS để che rollback.

**Lệnh worker (T08 — đã kiểm bằng smoke process thật):**

```text
# SQLite (giữ nguyên CLI/đường dẫn cũ)
.venv\Scripts\python.exe scripts/run_speed_layer.py --db-path <serving.db> --view-db <speed_view.db> --interval 45
# hoặc run_speed_layer.ps1 (đặt SERVING_DB_PATH/SPEED_VIEW_DB_PATH rồi gọi cùng tham số);
# --view-db (CLI) thắng SPEED_VIEW_DB_PATH, không có CLI thì theo env rồi tới thư mục Serving DB.

# NATS: mỗi worker một process, credential riêng, cùng danh sách ID đầy đủ
#   bắt buộc: SPEED_VIEW_BACKEND=nats
#             SPEED_NATS_URLS=<seed1,seed2,seed3>
#             SPEED_NATS_USER/SPEED_NATS_PASSWORD  (user của đúng worker: worker0_user / worker1_user)
#             SPEED_WORKER_ID=speed-0            (process còn lại: speed-1)
#             SPEED_WORKER_IDS=speed-0,speed-1   (bắt buộc, phải chứa SPEED_WORKER_ID; thiếu -> lỗi cấu hình)
#   tùy chọn: SPEED_TIMBUS_STAGGER_SEC (mặc định 0.15)
.venv\Scripts\python.exe scripts/run_speed_layer.py --interval 45
# stop: một tín hiệu Ctrl+C/SIGTERM/SIGBREAK cho mỗi process; NATS chặn heartbeat/final-health put
#       nên record worker hết TTL 20s phía broker, không gia hạn sau khi dừng.
```

**Lệnh Serving (T10 — external + NATS):**

```text
# bắt buộc: SPEED_LAYER_MODE=external
#           SPEED_VIEW_BACKEND=nats
#           SPEED_NATS_URLS=<seed1,seed2,seed3>
#           SPEED_NATS_USER/SPEED_NATS_PASSWORD  -> reader_user (chỉ đọc business data/KV,
#           tự liệt kê worker key; không cấu hình worker ID/list ở Serving)
# Serving KHÔNG nhận SPEED_WORKER_ID/SPEED_WORKER_IDS.
.venv\Scripts\python.exe -m uvicorn modules.eta.web_demo.app:app --host 0.0.0.0 --port 8000
# kiểm: GET /api/health -> poller.mode=external, poller.workers, poller.backend_status, poller.bootstrap
#       GET /api/debug/incidents -> snapshot incident từ kho chung
# SQLite/embedded/disabled giữ nguyên cách chạy cũ (không khởi chạy NATS producer/refresh).
```

**Demo Docker một máy (T12 — đã kiểm bằng Docker thật):**

```text
# Điều kiện: artifact local tồn tại (data/serving_bus_system.db, data/models,
# data/metadata, data/ground_truth). Secret thật đặt qua env (giá trị mặc định
# dev_* chỉ dùng cho lab, KHÔNG dùng cho LAN/production).

# Một lệnh build + dựng toàn topology (3 NATS + provision + 2 worker + Serving).
# BuildKit bật mặc định; infra/speed/Dockerfile.dockerignore được áp dụng.
docker compose -f docker-compose.speed.yml up -d --build

# Kiểm:
#   GET http://127.0.0.1:8000/api/health  -> status=healthy, model_available=true,
#       poller.mode=external, poller.workers={speed-0,speed-1}, cycle tăng
#   GET http://127.0.0.1:8000/api/route-stations?route_id=1&direction=0
#   GET http://127.0.0.1:8000/api/station-eta?route_id=1&direction=0&station_order=5
# Đọc stream trong chính network (không publish NATS): exec vào Serving (đã có
# credential reader trong env) và dùng create_speed_view(role="reader").

# Mô phỏng lỗi MỘT MÁY (dừng container, chưa phải tắt host LAN thật):
docker compose -f docker-compose.speed.yml stop speed-0 nats-a   # survivor phủ toàn 48 tuyến
docker compose -f docker-compose.speed.yml start speed-0 nats-a  # rejoin: chia lại, db_id không đổi
docker compose -f docker-compose.speed.yml stop nats-b           # quorum A+C giữ: vẫn healthy
docker compose -f docker-compose.speed.yml start nats-b
docker compose -f docker-compose.speed.yml stop nats-c           # quorum A+B giữ: vẫn healthy
docker compose -f docker-compose.speed.yml start nats-c

# Teardown (xoá volume/kho lab):
docker compose -f docker-compose.speed.yml down -v
```

**Pin + mount list (T12):**

- App image: `bus-tracking-speed-app:t12-local` (cùng tag cho `provision/speed-0/speed-1/serving`, command khác nhau).
- Base: `python:3.14-slim@sha256:38252129834048ebaf378a26f982717f92dc6328708291e8638eb3d9c5940e58`.
- NATS: `nats:2.11.0-alpine@sha256:a2a140d1b80479cbd5b38a8b7eca32d2876eefbae8cb8de3c64bc9663fd7039f`.
- Mount (tất cả `:ro`): `data/serving_bus_system.db -> /app/data/serving_bus_system.db`; `data/models -> /app/data/models`; `data/metadata -> /app/data/metadata`; `data/ground_truth -> /app/data/ground_truth`.
- Publish: chỉ `serving` `127.0.0.1:8000:8000`; NATS/6222/8222 không publish ra host.
- Serving DB mở `mode=ro` nên không cần bản writable; không sửa core để ép read-only.

### 4.1b. Cụm LAN nhiều máy (T13 — cấu hình đã review; LAN thật CHƯA chạy)

**Inventory mẫu (thay bằng IP/DNS LAN thật):**

| Host | IP ví dụ | Thành phần | Cổng vào |
|---|---|---|---|
| A | `192.168.10.11` | nats-a, speed-0 | TCP 4222 (client), TCP 6222 (peer) |
| B | `192.168.10.12` | nats-b, speed-1 | TCP 4222 (client), TCP 6222 (peer) |
| C | `192.168.10.13` | nats-c | TCP 4222 (client), TCP 6222 (peer) |
| D | `192.168.10.20` | Serving/reader (không phải coordinator) | HTTP 8000 (người dùng); NATS outbound |

**File cấu hình mẫu:** `infra/speed/lan/compose.host-{a,b,c,d}.yml`, `infra/speed/lan/.env.host-{a,b,c,d}.example`, và broker `infra/speed/nats/nats-{a,b,c}.lan.conf`. Chỉ copy `.env` mẫu thành `.env.host-*` (đã gitignore), điền secret thật; sửa `client_advertise`/`cluster.advertise` trong `nats-*.lan.conf` thành IP/DNS LAN thật (không dùng `127.0.0.1`, `0.0.0.0`, tên DNS bridge Docker). Explicit routes lấy từ `SPEED_NATS_ROUTE_PEER1/PEER2` (full URL `nats-route://<route-user>:<secret>@<peer-ip>:6222`), mỗi host trỏ đúng hai peer còn lại, cùng `cluster.name=speed-sata`, `server_name`/volume riêng.

**Chuẩn bị image/artifact (cùng digest trên 4 host):**

```bash
# Build 1 lần trên build-host rồi phân phối (hoặc private registry), cùng tag/ID.
docker save bus-tracking-speed-app:t12-local -o speed-app-t12.tar
# trên từng host: docker load -i speed-app-t12.tar
docker image inspect bus-tracking-speed-app:t12-local --format '{{.Id}}'   # phải giống nhau
# Artifact local cùng revision: data/serving_bus_system.db, data/models,
# data/metadata, data/ground_truth. Ghi sha256; model tự kiểm hash theo manifest.
```

**Lệnh per-host (broker A/B/C dựng trước, B/C phải lên được khi A vắng):**

```bash
# host A (nats-a + speed-0). B/C tương tự với compose/env tương ứng.
cp infra/speed/lan/.env.host-a.example infra/speed/lan/.env.host-a   # điền secret thật
docker compose --env-file infra/speed/lan/.env.host-a \
  -f infra/speed/lan/compose.host-a.yml up -d
# host B: compose.host-b.yml (nats-b + speed-1); host C: compose.host-c.yml (nats-c)
# host D: compose.host-d.yml (serving) -> docker compose ... up -d serving

# PROVISION: lệnh RIÊNG, một lần, khi đủ 3 broker + quorum. KHÔNG phải dependency startup.
docker run --rm --env-file infra/speed/lan/.env.host-d \
  bus-tracking-speed-app:t12-local \
  python scripts/provision_speed_nats.py --require-all-replicas
# VERIFY (không tạo/sửa): thêm --verify-only
docker run --rm --env-file infra/speed/lan/.env.host-d \
  bus-tracking-speed-app:t12-local \
  python scripts/provision_speed_nats.py --require-all-replicas --verify-only

# APP START / STOP / RESTART (ví dụ host A/D; host B đổi service sang speed-1)
docker compose --env-file infra/speed/lan/.env.host-a -f infra/speed/lan/compose.host-a.yml up -d speed-0
docker compose --env-file infra/speed/lan/.env.host-a -f infra/speed/lan/compose.host-a.yml stop speed-0
docker compose --env-file infra/speed/lan/.env.host-a -f infra/speed/lan/compose.host-a.yml restart speed-0

# ROLLBACK code/image: GIỮ volume/kho; đổi SPEED_APP_IMAGE về tag cũ rồi up -d.
# Không purge JetStream volume, không copy log NATS sang SQLite để "che" rollback.
# 1) edit .env.host-x: SPEED_APP_IMAGE=<previous-tag>   2) compose ... up -d
```

**Firewall flows (chỉ mở đúng các đường này):**

| Nguồn | Đích | Proto/Port | Mục đích |
|---|---|---|---|
| A/B (speed), D (serving) | A/B/C | TCP 4222 | JetStream client (GPS/incident/health/consumer) |
| A/B/C | A/B/C | TCP 6222 | Đồng bộ cluster/replication |
| Người dùng (subnet lab) | D | TCP 8000 | HTTP API/UI/ETA |
| A/B | BusMap/HF (443), TimBus (9149) | TCP outbound | Nguồn live/gap-fill hiện có, nếu egress được cấp |

Không mở 8222 ra LAN (chỉ quản trị local); không Internet-facing; không advertise địa chỉ bridge/loopback.

**Kiểm kết nối tới cả 3 seed (chạy trên A/B/D trước khi start app):**

```bash
for ip in 192.168.10.11 192.168.10.12 192.168.10.13; do
  nc -z -w3 "$ip" 4222 && echo "$ip:4222 OK" || echo "$ip:4222 FAIL"
done
# Windows PowerShell:
# foreach ($ip in "192.168.10.11","192.168.10.12","192.168.10.13") {
#   "$ip: " + (Test-NetConnection $ip -Port 4222 -InformationLevel Quiet) }
```

**Trạng thái T13:** cấu hình đã review và validate `docker compose config` cho cả 4 host (exit 0, không warning) + `nats-server -t` hợp lệ cho 3 broker. **LAN thật CHƯA chạy**: không có host/IP/firewall/secret thật trong phiên này, nên **không** đánh dấu AC "advertised endpoint truy cập được" hay "tắt host A/B/C thật"; không dùng container một máy để đóng nghiệm thu LAN.

### 4.2. Bảng kết quả cần điền

| Hạng mục | Môi trường | Kết quả hiện tại | Evidence cần bổ sung |
|---|---|---|---|
| Review kiến trúc | Tài liệu/code baseline | Đã review độc lập, không thấy blocker kiến trúc | Architect mục10 |
| Contract SQLite/logic giữ nguyên sau sửa | Runtime mới | PASS: sau sửa `nats_speed_view.py`, 4 file nền + G1 unit `30 passed, 4 skipped in 42.20s`; hồi quy 14 file ở T11 `104 passed, 0 skipped` (2 fail nền launcher PowerShell đã tách riêng); đối chiếu 1.966 batch thực SQLite↔NATS `max_eta_diff=0.0s` (76 ETA) | `test_speed_layer_decoupling.py`, `test_speed_serving_audit_fixes.py`, `test_speed_view_acceptance.py`, `test_speed_g1_review_fixes.py`, note T14 |
| NATS R=3, hai writer/hai reader | Broker thật (T11, T14) | PASS: 2 writer process + 2 reader độc lập; hồi quy 14 file 104 passed, 0 skipped; T14 M2 288/288 trùng khớp | `test_speed_t11_multi_process.py`, note T11, note T14 |
| Hai process chia tuyến/HF | Process + broker thật (T11/T12/T14) | PASS chia tuyến 24/24 phủ 48 và takeover phủ 48; incident monotonic + HF takeover (M4 TTL 17.90s, equal-time clear). Docker T12: HF `incidents=ERR` do cố ý không ship token | note T11, note T12, note T14 |
| Bootstrap/health/interface | App + broker thật (T10–T12, T14) | PASS: `/api/health` external + `model_available`; `/api/debug/incidents`; mất quorum `2.008s` → `degraded`, mọi Speed chết → `degraded` | note T11, note T12, note T14 M5/M8 |
| Demo một máy | Docker một host (T12, T14) | PASS: config/build/up/health; 2 worker 24/24; 3 lượt stop cặp `speed+nats` / `speed` (`51.4–61.2s`); 3 lượt stop 1 NATS (`0.648–0.677s`); `db_id` không đổi | note T12, note T14; CHƯA phải tắt host LAN thật |
| Chạy và tắt host A/B/C | LAN nhiều máy | **CHƯA CHẠY** (thiếu host LAN thật): cấu hình 4 host đã review, `docker compose config` (4/4) và `nats-server -t` (3/3) pass | note T13; cần IP/firewall/secret thật + deploy rồi đo/tắt host thật |
| Budget45/10/30/150s | Profile1N công bố (T14, Docker 1 máy + fixture) | **PASS trên mô phỏng 1 máy + fixture 1N**: cycle 1N `max=1.211s <= 45s` (3 lượt); sync `P95=2.222s <= 10s` (90 mẫu); mất 1 NATS `max=0.677s <= 30s` (3 lượt); mất Speed/cặp `max=61.242s <= 150s` (3 lượt). Nguồn công cộng 1N & LAN thật **CHƯA CHẠY** | note T14 |

Review và diagram không thay bằng chứng runtime. Đã chốt thiết kế không đồng nghĩa đã đạt SATA hoặc đã có quyền tự triển khai các máy thật.

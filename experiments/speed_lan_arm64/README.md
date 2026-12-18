# Thử nghiệm Speed Layer đa thiết bị LAN (PC x86_64 + Android ARM64v8)

> **Hướng dẫn chi tiết từ Bước 0 → Bước 5:** xem [ANDROID_GUIDE.md](ANDROID_GUIDE.md).

Thư mục thử nghiệm **độc lập hoàn toàn** với `docker-compose.speed.yml`, `docker-compose.hdfs.yml` và `infra/speed/`, tái sử dụng 100% code ứng dụng (`modules/eta/serving/*`), ACL NATS (`infra/speed/nats/common.conf`), và script provision (`infra/speed/provision_speed_nats.py`).

---

## 1. Giao diện chuẩn 4 file lệnh

| Vai trò | Khởi tạo môi trường (1 lần) | Chạy / theo dõi / dừng |
|---|---|---|
| **PC (Windows PowerShell)** | [pc_init.ps1](pc_init.ps1) — kiểm/build image, nén bundle (LF/no-BOM), mở HTTP `:9090` + nhận `/report` | [pc_run.ps1](pc_run.ps1) — `start \| stop \| status \| watch \| provision` (`-Mode solo\|pc-a\|pc-b`), mở `:9091/event` nhận phản hồi thụ động từ Android |
| **Android (Termux + proot Ubuntu)** | [android_init.sh](android_init.sh) — cài Ubuntu ARM64, tải bundle, cài `nats-server v2.11.0` + `.venv-android`, tạo lệnh tắt `speed`, gửi log `/report` về PC | [android_run.sh](android_run.sh) (gọi qua `speed`) — `start \| stop \| restart \| status \| logs \| debug \| info`, gửi phản hồi `/event` về PC |

---

## 2. Hai mô hình PC & nguyên tắc mở rộng phi tập trung

| Thành phần | Mode 1: `1 PC + 1 Android` (`-Mode solo`) | Mode 2: `2 PC + 1 Android` (`-Mode pc-a` + `-Mode pc-b`) |
|---|---|---|
| **PC-A** | `compose.pc-solo.yml` (`nats-a:4222/6222`, `nats-c:4223/6223`, `speed-0`, `serving:8000`) | `compose.pc-a.yml` (`nats-a:4222/6222`, `speed-0`) |
| **PC-B** | *(trùng PC-A)* | `compose.pc-b.yml` (`nats-c:4222/6222`, `serving:8000`) |
| **Android (`arm64-v8a`)** | `speed start` (`nats-b:4222/6222` + `speed-1`) | **Giữ nguyên** `speed start` |

**Không dùng PC orchestrator trung tâm:**
- NATS cluster tự bầu leader JetStream theo Raft quorum (`2/3`), không phụ thuộc 1 host điều phối.
- Các worker chia tuyến hoàn toàn tự trị qua heartbeat KV `KV_SPEED_WORKERS` và `SPEED_WORKER_IDS`.
- Kênh phản hồi HTTP (`:9091/event`) từ Android về PC chỉ mang tính **quan sát thụ động (fire-and-forget, timeout 2s)** — mất kết nối tới màn hình watch trên PC không ảnh hưởng tính sẵn sàng của cụm.
- Để mở rộng thêm node Android/worker: ghi đè các biến `ANDROID_NODE_ID`, `ANDROID_NATS_NAME`, `ANDROID_WORKER_ID`, `ANDROID_WORKER_IDS`, `ANDROID_NATS_USER`, `ANDROID_NATS_PASSWORD` mà vẫn giữ nguyên `android_run.sh`.

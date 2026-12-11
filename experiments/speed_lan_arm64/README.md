# Thử nghiệm Speed Layer đa thiết bị LAN (PC x86_64 + Android ARM64v8)

> **Hướng dẫn từng bước chi tiết cho máy Android + các lưu ý (F-Droid, Firewall, Hotspot, Phantom Process, debug kết nối):** xem [ANDROID_GUIDE.md](ANDROID_GUIDE.md).

Thư mục thử nghiệm **độc lập hoàn toàn** với `docker-compose.speed.yml`, `docker-compose.hdfs.yml` và `infra/speed/`.
Toàn bộ logic ứng dụng, ACL NATS và image Docker được **tái sử dụng 100% không sửa code**:
- Code & worker/Serving: `modules/eta/serving/*`, `scripts/provision_speed_nats.py`
- Image PC: `bus-tracking-speed-app:t12-local` (cần đã build từ T12) và `nats:2.11.0-alpine`
- ACL/JetStream chung: `infra/speed/nats/common.conf`
- Runtime Python trên Android: `requirements-speed-runtime.txt`

---

## 1. Thống nhất 2 mô hình (không đổi code/script)

| Thành phần | Mode 1: `1 PC + 1 Android` | Mode 2: `2 PC + 1 Android` (quorum 3 máy độc lập) |
|---|---|---|
| **PC-A** | `compose.pc-solo.yml` (`nats-a:4222/6222`, `nats-c:4223/6223`, `speed-0`, `serving:8000`) | `compose.pc-a.yml` (`nats-a:4222/6222`, `speed-0`) |
| **PC-B** | *(trùng PC-A)* | `compose.pc-b.yml` (`nats-c:4222/6222`, `serving:8000`) |
| **Android (`arm64-v8a`)** | `run_android_nats_b.sh` (`nats-b:4222/6222`) + `run_android_speed1.sh` (`speed-1`) | **Giữ nguyên y hệt** `run_android_nats_b.sh` + `run_android_speed1.sh` |

Khi mở rộng từ **Mode 1 → Mode 2**, chỉ đổi `PC_B_IP`, `NATS_C_CLIENT_PORT=4222`, `NATS_C_ROUTE_PORT=6222` và `SPEED_NATS_URLS` trong `.env`.

---

## 2. Chuẩn bị trên Android (`arm64-v8a`, không cần root)

1. Cài **Termux** (khuyến nghị bản F-Droid/GitHub) và tắt Battery Optimization cho Termux trong cài đặt Android.
2. Trong Termux, bật wake-lock và cài Ubuntu ARM64:
   ```bash
   termux-wake-lock
   pkg update -y && pkg install -y proot-distro git
   proot-distro install ubuntu
   proot-distro login ubuntu
   ```
3. Trong Ubuntu (`proot`), copy vào Android tối thiểu: `config/`, `modules/`, `scripts/`, `requirements-speed-runtime.txt`, `infra/speed/nats/common.conf`, `experiments/speed_lan_arm64/`, và 3 artifact dữ liệu nhỏ (`data/serving_bus_system.db`, `data/metadata/`, `data/ground_truth/` — **không** cần `data/models/` hay `data/raw/`).
4. Chạy cài đặt một lần:
   ```bash
   bash experiments/speed_lan_arm64/android/setup_android_ubuntu.sh
   ```

---

## 3. Cấu hình `.env` & Firewall

1. Copy `experiments/speed_lan_arm64/env.example` thành `experiments/speed_lan_arm64/.env` (đã gitignore) trên cả PC và Android với **cùng nội dung**:
   - **Mode 1 (`1 PC + 1 Android`):** `PC_A_IP=<IP_PC>`, `PC_B_IP=<IP_PC>`, `ANDROID_IP=<IP_Android>`, `NATS_C_CLIENT_PORT=4223`, `NATS_C_ROUTE_PORT=6223`, `SPEED_NATS_URLS=nats://<IP_PC>:4222,nats://<IP_Android>:4222,nats://<IP_PC>:4223`.
   - **Mode 2 (`2 PC + 1 Android`):** `PC_A_IP=<IP_PC_A>`, `PC_B_IP=<IP_PC_B>`, `ANDROID_IP=<IP_Android>`, `NATS_C_CLIENT_PORT=4222`, `NATS_C_ROUTE_PORT=6222`, `SPEED_NATS_URLS=nats://<IP_PC_A>:4222,nats://<IP_Android>:4222,nats://<IP_PC_B>:4222`.
   - Đổi toàn bộ mật khẩu `dev_*_change_me` thành secret riêng của lab.
2. Mở Windows Firewall (mạng Private LAN) trên PC:
   ```powershell
   # Mode 1 (PC chạy nats-a + nats-c + serving)
   New-NetFirewallRule -DisplayName "SATA-Speed Exp LAN" -Direction Inbound -Protocol TCP -LocalPort 4222,6222,4223,6223,8000 -Action Allow -Profile Private
   # Mode 2: PC-A mở 4222,6222; PC-B mở 4222,6222,8000
   ```

---

## 4. Thứ tự chạy thử nghiệm

1. **Khởi động node trên PC:**
   ```powershell
   # Mode 1 (1 PC + 1 Android)
   docker compose --env-file experiments/speed_lan_arm64/.env -f experiments/speed_lan_arm64/compose.pc-solo.yml up -d
   # Hoặc Mode 2 (2 PC + 1 Android):
   # PC-A: docker compose --env-file experiments/speed_lan_arm64/.env -f experiments/speed_lan_arm64/compose.pc-a.yml up -d
   # PC-B: docker compose --env-file experiments/speed_lan_arm64/.env -f experiments/speed_lan_arm64/compose.pc-b.yml up -d
   ```
2. **Khởi động `nats-b` và `speed-1` trên Android bằng 1 lệnh:**
   ```bash
   bash experiments/speed_lan_arm64/android/android_ctl.sh start
   bash experiments/speed_lan_arm64/android/android_ctl.sh status
   bash experiments/speed_lan_arm64/android/android_ctl.sh logs all
   # Nếu lỗi kết nối:
   bash experiments/speed_lan_arm64/android/android_ctl.sh debug
   ```
   *(Hoặc chạy thủ công từng tab bằng `run_android_nats_b.sh` và `run_android_speed1.sh`.)*
3. **Provision kho một lần sau khi cả 3 broker đã kết nối route (chạy từ PC):**
   ```powershell
   docker run --rm --env-file experiments/speed_lan_arm64/.env bus-tracking-speed-app:t12-local python scripts/provision_speed_nats.py --require-all-replicas
   ```
4. **Kiểm tra chia tải & sức khỏe qua mạng LAN:**
   - Truy cập `http://<PC_B_IP>:8000/api/health` → `poller.workers` có cả `speed-0` (PC) và `speed-1` (Android), `busmap_ok` chia 24/24 tuyến.
5. **Thử lỗi thật:**
   - **Tắt mạng Android (bật Chế độ máy bay):** sau ~20s TTL, `speed-1` chuyển `live=false`, `speed-0` trên PC tự nhận đủ 48 tuyến; bật lại Wi-Fi → `speed-1` rejoin với `writer_session_id` mới, `db_id` giữ nguyên, chia lại 24/24.
   - **Ở Mode 2 (`2 PC + 1 Android`):** tắt hẳn `PC-A` hoặc `PC-B` sẽ thử được **mất 1 host vật lý bất kỳ** trong 3 máy mà vẫn giữ quorum `2/3` và dữ liệu mới (điều mà Mode 1 không thử được khi mất PC vì PC giữ 2/3 broker).
6. **Dọn dẹp sau thử nghiệm:**
   ```powershell
   docker compose --env-file experiments/speed_lan_arm64/.env -f experiments/speed_lan_arm64/compose.pc-solo.yml down -v
   ```

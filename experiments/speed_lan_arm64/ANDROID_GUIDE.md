# Hướng dẫn chuẩn chạy Speed Layer trên PC + Android (`arm64-v8a`)

Giao diện được chuẩn hóa chỉ còn **4 file lệnh**:
- **Khởi tạo môi trường (1 lần):** `pc_init.ps1` (PC) + `android_init.sh` (Android)
- **Chạy / theo dõi / dừng:** `pc_run.ps1` (PC) + `android_run.sh` (Android, qua lệnh tắt `speed`)

---

## Bước 0 — Chuẩn bị mạng & lấy IP LAN

1. Nối cả PC và Android vào **cùng 1 Wi-Fi/LAN** và **tắt VPN** trên cả hai máy.
   - **Chú ý:** Không dùng Wi-Fi có bật *AP/Client Isolation* (chặn hai máy nhìn thấy nhau). Dùng Wi-Fi nhà hoặc bật Hotspot từ chính Android cho PC bắt vào.
2. Lấy IP LAN thật của 2 máy:
   - **PC Windows (PowerShell):** chạy `ipconfig` → lấy `IPv4 Address` của card Wi-Fi (ví dụ `192.168.2.1`).
   - **Android:** *Cài đặt → Wi-Fi → mạng đang kết nối → Địa chỉ IP* (ví dụ `192.168.2.3`).
   - **Chú ý:** Tuyệt đối không dùng `127.0.0.1`, `localhost`, hay `0.0.0.0`.

---

## Bước 1 — Cấu hình `.env`, mở Firewall & khởi tạo PC (`pc_init.ps1`)

Trên **PC Windows**, mở PowerShell tại thư mục repo:

1. **Tạo `experiments/speed_lan_arm64/.env`** (copy từ `env.example`, điền IP thật ở Bước 0 và đổi các mật khẩu `dev_*`):
   ```powershell
   Copy-Item experiments\speed_lan_arm64\env.example experiments\speed_lan_arm64\.env
   notepad experiments\speed_lan_arm64\.env
   ```
   Kiểm tra kỹ **cả 4 dòng IP/URLs** phải khớp nhau:
   ```env
   PC_A_IP=192.168.2.1
   PC_B_IP=192.168.2.1
   ANDROID_IP=192.168.2.3
   NATS_C_CLIENT_PORT=4223
   NATS_C_ROUTE_PORT=6223
   SPEED_NATS_URLS=nats://192.168.2.1:4222,nats://192.168.2.3:4222,nats://192.168.2.1:4223
   ```

2. **Mở Windows Firewall** (PowerShell quyền **Administrator**, gồm cả cổng `9090` cho init và `9091` nhận phản hồi realtime từ Android):
   ```powershell
   New-NetFirewallRule -DisplayName "SATA-Speed Exp LAN" -Direction Inbound -Protocol TCP -LocalPort 4222,6222,4223,6223,8000,9090,9091 -Action Allow -Profile Private,Public
   ```

3. **Chạy khởi tạo PC** (bật Docker Desktop trước — tự kiểm tra/build Docker image, đóng gói code + `.env` + 3 artifact, mở HTTP port `9090` kèm kênh `/report`):
   ```powershell
   .\experiments\speed_lan_arm64\pc_init.ps1
   ```
   *(Giữ nguyên cửa sổ PowerShell này mở để xem tiến trình cài đặt từ Android gửi về.)*

---

## Bước 2 — Khởi tạo toàn bộ Android bằng 1 lệnh (`android_init.sh`)

1. Cài **Termux** từ **F-Droid** hoặc **GitHub Releases** (`termux/termux-app`). **Không dùng bản Google Play**.
2. Vào *Cài đặt Android → Ứng dụng → Termux → Pin* → chọn **Không hạn chế (Unrestricted)**.
3. Mở **Termux**, gõ **đúng 1 lệnh** mà `pc_init.ps1` vừa in ra trên PC:
   ```bash
   curl -fsSL http://<PC_A_IP>:9090/android_init.sh | bash
   ```
   Lệnh tự động bật `termux-wake-lock`, cài Ubuntu ARM64, tải bundle + `.env`, cài `nats-server v2.11.0 (linux-arm64)` + `.venv-android`, tạo lệnh tắt `speed`, và gửi log từng bước về màn hình `pc_init.ps1` trên PC.
4. Khi cả Termux và PC báo `[DONE] Android init complete!`, quay lại PowerShell trên PC bấm **`Ctrl+C`** để tắt `pc_init.ps1`.

---

## Bước 3 — Khởi chạy cụm PC + Android & Provision (`pc_run.ps1` + `speed`)

1. **Trên PC**, khởi động cụm PC (tự động `up -d` và mở màn hình theo dõi phản hồi Android + `/api/health`):
   ```powershell
   .\experiments\speed_lan_arm64\pc_run.ps1 start -Mode solo
   ```
   *(Lưu ý: nhấn `Ctrl+C` chỉ thoát màn hình theo dõi, **không** dừng container PC.)*

2. **Trên Termux (Android)**, bật `nats-b` + `speed-1`:
   ```bash
   speed start
   ```
   Các bước preflight IP, bật broker, bật worker (hoặc log lỗi nếu chết sớm) sẽ tự động gửi về màn hình `pc_run.ps1` trên PC.

3. **Trên PC** (mở 1 PowerShell khác), chạy Provision **1 lần duy nhất** sau khi Android đã start xong:
   ```powershell
   .\experiments\speed_lan_arm64\pc_run.ps1 provision
   ```
   - **Đạt khi:** JSON trả về `"errors": []`, cả 3 kho (`SPEED_GPS`, `KV_SPEED_INCIDENTS`, `KV_SPEED_WORKERS`) đều có 3 replica `nats-a`, `nats-b`, `nats-c`.

---

## Bước 4 — Theo dõi & thử lỗi thật

1. **Trên PC:** màn hình `pc_run.ps1` (hoặc mở lại bằng `.\experiments\speed_lan_arm64\pc_run.ps1 watch`) hiển thị realtime sự kiện Android + `[CLUSTER] status=... backend=... workers=[...]`. Kiểm tra trình duyệt `http://<PC_A_IP>:8000/api/health`.
2. **Trên Termux (Android):**
   ```bash
   speed status       # xem PID nats-b / speed-1 và 5 dòng log cuối (có gửi status về PC)
   speed logs all     # xem log realtime (Ctrl+C chỉ thoát xem)
   speed debug        # kiểm tra cổng TCP, routez/jsz, /api/health, lọc lỗi và gửi báo cáo về PC
   ```
   - **Chú ý giờ hoạt động:** ngoài khung **04:45–22:30 (giờ Hà Nội)** worker vào `Off-hours (sleep mode)` là đúng thiết kế (heartbeat vẫn chạy mỗi 5s).
3. **Thử lỗi thật trên Android:**
   - Bật **Chế độ máy bay** trên Android → chờ ~20–45s → `speed-1` chuyển `live=false`, `speed-0` trên PC tự nhận toàn bộ 48 tuyến (`96` chiều-tuyến).
   - Tắt Chế độ máy bay → chờ ~45s → `speed-1` tự rejoin với session mới, `db_id` giữ nguyên, chia lại `24/24`.

---

## Bước 5 — Dừng & dọn dẹp

- **Trên Termux (Android):**
  ```bash
  speed stop
  termux-wake-unlock
  ```
- **Trên PC (PowerShell):**
  ```powershell
  .\experiments\speed_lan_arm64\pc_run.ps1 stop -Mode solo
  ```

---

## Mở rộng lên nhiều PC / nhiều Android (phi tập trung, không phụ thuộc host điều phối)

Hệ thống **không dùng PC orchestrator trung tâm**:
- Mọi broker NATS tự ghép mesh ngang hàng qua `routes` + bầu leader JetStream bằng **Raft quorum** (`2/3`).
- Các worker tự phát hiện nhau qua KV `KV_SPEED_WORKERS` và chia tuyến **deterministically** theo `SPEED_WORKER_IDS` mà **không cần coordinator**.
- Kênh HTTP `/event` (`pc_run.ps1 watch`) chỉ là **màn hình quan sát thụ động (fire-and-forget)**: nếu PC tắt hoặc mất mạng, Android vẫn tự chạy bình thường, không bị block.

Khi thêm máy mới:
1. Thêm `PC-B`: đổi `PC_B_IP`, `NATS_C_CLIENT_PORT=4222`, `NATS_C_ROUTE_PORT=6222`, cập nhật `SPEED_NATS_URLS`, chạy `pc_run.ps1 start -Mode pc-a` trên PC-1 và `pc_run.ps1 start -Mode pc-b` trên PC-2.
2. Thêm Android khác (`android-2`, `speed-2`): đặt env `ANDROID_NODE_ID=android-2 ANDROID_NATS_NAME=nats-d ANDROID_WORKER_ID=speed-2 ANDROID_WORKER_IDS=speed-0,speed-1,speed-2 ANDROID_NATS_USER=... ANDROID_NATS_PASSWORD=...` (kèm user tương ứng trong `common.conf` và thêm broker vào `routes`/`SPEED_NATS_URLS`) rồi vẫn chạy đúng `android_run.sh`.

# Hướng dẫn chuẩn chạy Speed Layer trên PC + Android (`arm64-v8a`)

Tài liệu này chỉ có **1 luồng duy nhất** từ Bước 0 đến Bước 6. Toàn bộ thao tác phía Android được rút gọn thành **1 lệnh cài** và **1 từ khóa `speed`**.

---

## Bước 0 — Chuẩn bị mạng & lấy IP LAN

1. Nối cả PC và Android vào **cùng 1 Wi-Fi/LAN** và **tắt VPN** trên cả hai máy.
   - **Chú ý:** Không dùng Wi-Fi công cộng/trường học có bật *AP/Client Isolation* (chặn hai máy nhìn thấy nhau). Dùng Wi-Fi nhà hoặc bật Hotspot từ chính máy Android cho PC bắt vào.
2. Lấy IP LAN thật của 2 máy:
   - **PC Windows (PowerShell):** chạy `ipconfig` → lấy `IPv4 Address` của card Wi-Fi (ví dụ `192.168.1.10`).
   - **Android:** *Cài đặt → Wi-Fi → mạng đang kết nối → Địa chỉ IP* (ví dụ `192.168.1.25`).
   - **Chú ý:** Tuyệt đối không dùng `127.0.0.1`, `localhost`, hay `0.0.0.0`.

---

## Bước 1 — Cấu hình PC, mở Firewall & phát gói cài đặt

Trên **PC Windows**, mở PowerShell tại thư mục repo:

1. **Tạo `experiments/speed_lan_arm64/.env`** (copy từ `env.example`, điền IP thật ở Bước 0 và đổi các mật khẩu `dev_*`):
   ```powershell
   Copy-Item experiments\speed_lan_arm64\env.example experiments\speed_lan_arm64\.env
   notepad experiments\speed_lan_arm64\.env
   ```
   Các dòng bắt buộc khớp IP thật:
   ```env
   PC_A_IP=192.168.1.10
   PC_B_IP=192.168.1.10
   ANDROID_IP=192.168.1.25
   NATS_C_CLIENT_PORT=4223
   NATS_C_ROUTE_PORT=6223
   SPEED_NATS_URLS=nats://192.168.1.10:4222,nats://192.168.1.25:4222,nats://192.168.1.10:4223
   ```

2. **Mở Windows Firewall** (PowerShell quyền **Administrator**):
   ```powershell
   New-NetFirewallRule -DisplayName "SATA-Speed Exp LAN" -Direction Inbound -Protocol TCP -LocalPort 4222,6222,4223,6223,8000,9090 -Action Allow -Profile Private,Public
   ```

3. **Đảm bảo image Docker đã có sẵn** (chỉ build 1 lần nếu chưa từng build T12):
   ```powershell
   docker compose -f docker-compose.speed.yml build serving
   ```

4. **Phát gói cài sang Android** (gửi kèm code + `.env` + 3 artifact nhỏ ~30 MB):
   ```powershell
   .\experiments\speed_lan_arm64\pc_serve_bundle.ps1
   ```
   *(Giữ nguyên cửa sổ PowerShell này mở cho tới khi Bước 2 trên Android chạy xong.)*

---

## Bước 2 — Cài toàn bộ môi trường Android bằng 1 lệnh

1. Cài **Termux** từ **F-Droid** hoặc **GitHub Releases** (`termux/termux-app`).
   - **Chú ý:** **CẤM dùng Termux trên Google Play** (bản cũ hỏng `pkg`, không cài được `proot-distro`).
2. Vào *Cài đặt Android → Ứng dụng → Termux → Pin* → chọn **Không hạn chế (Unrestricted)**.
3. Mở **Termux**, gõ **đúng 1 lệnh** mà `pc_serve_bundle.ps1` vừa in ra trên màn hình PC:
   ```bash
   curl -fsSL http://<PC_A_IP>:9090/bootstrap.sh | bash
   ```
   Lệnh này tự động làm hết: bật `termux-wake-lock` → cài Ubuntu ARM64 → tải code, `.env`, `data/` → cài `nats-server v2.11.0 linux-arm64` + `.venv-android` → tạo lệnh tắt `speed`.
4. Khi Termux in `[HOAN TAT CAI DAT ANDROID]`, quay lại PowerShell Bước 1.4 trên PC bấm **`Ctrl+C`** để tắt `pc_serve_bundle.ps1`.

---

## Bước 3 — Khởi động cụm PC + Android & Provision kho

1. **Trên PC** (bật Docker Desktop trước), chạy cụm PC:
   ```powershell
   docker compose --env-file experiments/speed_lan_arm64/.env -f experiments/speed_lan_arm64/compose.pc-solo.yml up -d
   ```

2. **Trên Termux (Android)**, chạy broker `nats-b` và worker `speed-1`:
   ```bash
   speed start
   ```
   - Lệnh tự kiểm tra IP thực tế của máy, thử TCP tới PC, bật `nats-b` + `speed-1` và in thông số kết nối.

3. **Trên PC**, chạy Provision **1 lần duy nhất** sau khi Android đã start xong:
   ```powershell
   docker run --rm --env-file experiments/speed_lan_arm64/.env bus-tracking-speed-app:t12-local python scripts/provision_speed_nats.py --require-all-replicas
   ```
   - **Đạt khi:** JSON trả về `"errors": []`, cả 3 kho (`SPEED_GPS`, `KV_SPEED_INCIDENTS`, `KV_SPEED_WORKERS`) đều có 3 replica `nats-a`, `nats-b`, `nats-c`.

---

## Bước 4 — Theo dõi log & kiểm chứng kết quả

1. **Trên Termux (Android):**
   ```bash
   speed status       # xem PID nats-b / speed-1 và 5 dòng log cuối
   speed logs all     # xem log realtime (Ctrl+C để thoát xem, tiến trình vẫn chạy ngầm)
   ```
   - **Dấu hiệu đang chạy đúng:**
     - `nats-b.log`: `Server is ready`, `Cluster name is speed-sata`, `Route connection created`.
     - `speed-1.log`: `[SpeedWorker] Backend=nats worker=speed-1 routes=48` và cứ 45s có `Cycle #N | status=running | busmap=48/48`.
   - **Chú ý giờ hoạt động:** Speed Layer chỉ gọi nguồn BusMap/TimBus trong **04:45–22:30 (giờ Hà Nội)**. Sau 22:30 log hiện `Off-hours (sleep mode)` là đúng thiết kế (heartbeat vẫn chạy mỗi 5s).

2. **Trên trình duyệt PC:** mở `http://<PC_A_IP>:8000/api/health`:
   - `status: "healthy"`, `model_available: true`, `poller.backend_status.state: "ok"`.
   - `poller.workers` có đủ `speed-0` (PC) và `speed-1` (Android), mỗi bên `48/48` chiều-tuyến (tức 24/24 tuyến).

3. **Thử lỗi thật trên Android:**
   - Bật **Chế độ máy bay** trên Android → chờ ~20–45s → xem `/api/health`: `speed-1` chuyển `live: false`, `speed-0` trên PC tự chuyển lên gánh toàn bộ 48 tuyến (`96` chiều-tuyến).
   - Tắt Chế độ máy bay → chờ ~45s → `speed-1` tự nối lại và chia lại `24/24`, `db_id` không đổi.

---

## Bước 5 — Chẩn đoán khi có vấn đề kết nối

Chạy ngay trên Termux:
```bash
speed debug
```
Lệnh sẽ tự báo rõ: IP thật có lệch `.env` không, cổng nào sang PC đang `[FAIL]`, `nats-b` thấy bao nhiêu peer, `/api/health` thấy worker nào, và lọc sẵn các dòng lỗi từ log.

Nếu cần log giao thức chi tiết:
```bash
NATS_DEBUG=1 SPEED_DEBUG=1 speed restart
speed logs all
```

| Lỗi hay gặp | Nguyên nhân | Cách xử lý |
|---|---|---|
| `[FAIL]` TCP tới PC trong `speed debug` | Windows Firewall chưa mở / Wi-Fi có AP Isolation | Kiểm tra lại Bước 1.2 hoặc đổi sang Hotspot từ Android |
| `IP máy KHÁC ANDROID_IP` | Android đổi IP sau khi nối lại Wi-Fi | Sửa `ANDROID_IP` và `SPEED_NATS_URLS` trong `.env` cả 2 máy, rồi `speed restart` |
| `Permissions Violation` | Mật khẩu trong `.env` không khớp | Chép lại `.env` giống hệt nhau giữa PC và Android |
| Termux chết đột ngột `signal 9` | Android 12+ Phantom Process Killer | Giữ Termux mở trên màn hình hoặc bật *Disable child process restrictions* trong Developer Options |

---

## Bước 6 — Dừng & dọn dẹp

- **Trên Termux (Android):**
  ```bash
  speed stop
  termux-wake-unlock
  ```
- **Trên PC (PowerShell):**
  ```powershell
  docker compose --env-file experiments/speed_lan_arm64/.env -f experiments/speed_lan_arm64/compose.pc-solo.yml down -v
  Remove-NetFirewallRule -DisplayName "SATA-Speed Exp LAN" -ErrorAction SilentlyContinue
  ```

---

## Khi mở rộng lên `2 PC + 1 Android`

Không sửa script trên Android. Chỉ cần:
1. Cập nhật 4 dòng trong `.env` trên cả 3 máy: `PC_B_IP=<IP_PC_2>`, `NATS_C_CLIENT_PORT=4222`, `NATS_C_ROUTE_PORT=6222`, sửa port cuối của `SPEED_NATS_URLS` thành `4222`.
2. PC-1 chạy `compose.pc-a.yml`; PC-2 chạy `compose.pc-b.yml`; Android vẫn chạy `speed start`.

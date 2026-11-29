## 4. Speed Layer — duy trì lịch sử quan sát gần thời điểm thực

### 4.1. Vì sao ETA cần lịch sử vận tốc

Mô hình ETA cần biết xe đang chạy nhanh hay chậm, không chỉ vị trí. Hai đặc trưng vận tốc là trung
bình trong **180 s** và **300 s** gần nhất. Vận tốc được tính từ quãng đường dọc tuyến đã đi trong khoảng thời gian tương ứng. Cửa sổ dài hơn cung cấp ngữ cảnh di chuyển dài hơn; cửa sổ ngắn hơn phản ánh biến đổi gần thời điểm hỏi.

Vì vậy phải có chuỗi vị trí trước thời điểm hỏi. Khi web vừa mở, bộ nhớ Serving chưa có chuỗi;
nếu chỉ dùng quan sát từ lúc mở, request đầu thiếu **một phần** đặc trưng (các cửa sổ chưa đủ).
Worker nền thu GPS liên tục và ghi vào speed view để Serving đọc lại.

**Cửa sổ chưa đủ.** Nếu chuỗi mới bắt đầu, hàm lấy điểm đầu và tính trên khoảng có được; chỉ trả
`None` khi khoảng `< 30 s`, lệch quá `30 s`, có khoảng trống `> 120 s` hoặc vận tốc `> 80 km/h`.
Vì vậy “thiếu đặc trưng” khác “vận tốc 0”; mẫu vẫn có thể được tạo với giá trị thiếu và mô hình xử
lý.

### 4.2. Speed thu gì và lưu thế nào

**Hình 3.** Luồng dữ liệu Speed. Worker chạy nền, ghi lô GPS và snapshot sự cố vào speed view; Serving
đọc lại theo thứ tự để dựng đặc trưng.

~~~mermaid
flowchart LR
    G["GPS BusMap"] --> P["Worker nền (45 s/lượt)"]
    TB["TimBus (bù khi thiếu)"] --> P
    T["TomTom API (300/600 s)"] --> CR["Crawler"]
    CR --> HFS["Snapshot sự cố trên Hugging Face"]
    HFS -->|"đọc 120 s/lần"| P
    P -->|"lô GPS + snapshot"| W["SQLite WAL: speed view<br/>speed_batches + live_incidents_snapshot"]
    W -->|"GPS: phát lại lô theo seq"| S["Serving: dựng đặc trưng"]
    W -->|"sự cố: đọc snapshot hiện hành"| S
~~~

Worker lặp theo từng tuyến/chiều với **chu kỳ mặc định 45 s** (cấu hình được): gọi BusMap, ghi một
lô gồm thời điểm chạy lượt và danh sách xe. Khi một xe không được cập nhật **≥ 60 s** hoặc biến mất
giữa tuyến, nhánh TimBus (2 worker) cố bù; nhánh này bỏ qua xe mà **chính nó** vừa cập nhật TimBus
**< 45 s** (`max_age_sec = poll_interval_sec`) để tránh ghi đè.

**Đường sự cố.** Crawler gọi TomTom Incident theo chu kỳ **300/600 s** (cao điểm/ngoài cao điểm) và
công bố snapshot lên Hugging Face. Worker Speed **không gọi API**; mỗi **120 s** nó đọc snapshot mới
nhất từ HF và ghi vào bảng `live_incidents_snapshot` trong speed view, kèm `fetched_at` và
`updated_epoch`. Vì vậy chu kỳ gọi API và chu kỳ đồng bộ snapshot là hai đại lượng khác nhau;
Serving đọc snapshot này ở mục 5.2.

Ba mốc thời gian phải tách:

- Với lô BusMap, `observed_epoch` là **thời điểm worker chạy lượt đó** (`now_ts`), không phải thời
  điểm GPS của từng xe; thời gian GPS nằm trong payload của từng xe.
- Với `timbus_hit`, `observed_epoch` là **thời điểm lấy kết quả TimBus** (cùng chu kỳ worker); bản
  ghi TimBus không có thời điểm thiết bị, nên đây là tuổi của lần lấy, không phải tuổi GPS.
- `created_at` là lúc worker ghi bản ghi; **dọn TTL dùng `created_at`** (`DELETE ... WHERE
  created_at < cutoff`).
- `seq` là **thứ tự công bố lô**, không bảo đảm thứ tự thời gian GPS.

Khi phát lại, Serving lọc theo `observed_epoch` ≥ mốc cần và sắp theo `seq`, tức thứ tự công bố;
muốn đúng thứ tự GPS phải dùng thời gian trong payload.

Mỗi bản ghi có `kind`: `busmap_route` (lô quan sát theo tuyến) hoặc `timbus_hit` (xe bù từ TimBus).
Bảng `speed_batches` lưu tối đa **3.600 s** rồi xóa theo **`created_at`**; bảng
`live_incidents_snapshot` là **một bản ghi singleton** được ghi đè, không dọn theo TTL này — độ tươi
**45 phút** của snapshot được Serving kiểm khi dùng. **Thời hạn lưu** của speed view khác **cửa sổ
180/300 s**: cửa sổ là phép tính trên chuỗi, không phải tuổi dữ liệu. SQLite chạy **WAL** vì một
worker ghi liên tục, còn Serving đọc song song; WAL cho phép đọc không chặn ghi.

### 4.3. Quan hệ với Serving

Speed sở hữu việc ghi và dọn speed view; Serving chỉ đọc. Hai tiến trình có vòng đời độc lập:

- Tiến trình ứng dụng web khởi động sau: Serving đọc phần đã tích lũy, nên request đầu vẫn có lịch sử.
- Web đóng: worker vẫn chạy, speed view tiếp tục được cập nhật.
- Worker dừng: speed view giữ phần còn hạn; Serving dùng phần đó đến khi hết TTL.

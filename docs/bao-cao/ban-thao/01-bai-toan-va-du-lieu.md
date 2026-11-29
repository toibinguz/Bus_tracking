## 1. Bài toán dự báo thời gian xe buýt đến trạm

### 1.1. Mục tiêu và phạm vi ứng dụng

Một hành khách đứng ở trạm chờ xe. Điều họ cần biết là **ETA** — khoảng thời gian còn lại từ lúc
hỏi đến khi xe tới trạm đích. Đầu vào của câu hỏi là **tuyến, chiều và trạm đang đứng**; hệ thống
tự tìm các xe đang tiến về trạm đó, rồi trả về danh sách xe kèm ETA và khoảng cách còn lại để
hiển thị trên màn hình người dùng.

Ba đơn vị đếm phải tách bạch ngay từ đầu:

- **Bản tin GPS** — một mẫu telemetry của một xe tại một thời điểm (vị trí, hướng, tốc độ, trạm
  kế tiếp);
- **một lượt xe qua trạm** — sự kiện một xe thực sự đi qua một trạm, suy ra từ chuỗi bản tin GPS;
- **một dòng dự báo ETA** — một lần hệ thống trả lời “xe X còn bao lâu tới trạm Y”.

Một lượt qua trạm sinh ra **nhiều** dòng dự báo (mỗi chu kỳ hỏi lại một lần), còn một bản tin GPS
chỉ là dữ liệu thô. Ba đơn vị này khác nhau về cách đếm và cách đánh giá, nên phần thiết kế phải
giữ chúng tách bạch; việc đánh giá sau này sẽ dựa trên đúng đơn vị của từng phép đo.

Phạm vi nhóm thực hiện gồm dữ liệu GPS của xe buýt Hà Nội và các chức năng từ thu thập, lưu trữ,
xử lý lịch sử, tính đặc trưng, huấn luyện mô hình đến trả ETA theo trạm. Sản phẩm cuối là một yêu
cầu ETA hiển thị trên ứng dụng web: người dùng chọn tuyến, chiều và trạm, ứng dụng trả về danh sách
xe đang tới cùng thời gian còn lại.

### 1.2. Dữ liệu cần thiết cho bài toán

Hệ thống dùng bốn nguồn, mỗi nguồn có độ tin cậy và độ trễ khác nhau.

**GPS BusMap — nguồn chính.** Mỗi bản tin mang `vehicle_id`, `plate`, `route_id`, `lat`, `lon`,
`speed`, `direction`, `heading_deg`, `current_station_id`, `next_station_id`, `device_update_time`,
`crawled_at`, `quality_status`. Hai mốc thời gian mang ý nghĩa khác nhau: `device_update_time` là
lúc thiết bị ghi nhận vị trí, còn `crawled_at` là lúc hệ thống thu được bản tin. Khoảng cách giữa
hai mốc là **độ trễ thu**, có thể lớn khi thiết bị mất mạng rồi gửi bù. Vì vậy cùng một vị trí có
thể xuất hiện nhiều lần, hoặc đến muộn hơn thời điểm quan sát; thiết kế phải khử trùng theo **danh
tính sự kiện** (xe, thời điểm, vị trí) và xử lý được dữ liệu đến trễ, không chỉ tin vào thứ tự tệp.

**GPS TimBus — nguồn bổ sung.** TimBus cung cấp thêm vị trí cho một số tuyến/đội xe. Nó không thay
BusMap trên toàn hệ thống mà dùng để lấp khoảng trống khi BusMap thiếu quan sát hoặc để đối chiếu
vận tốc. Hai nguồn khác nhau về **mốc thời gian**: BusMap có thời điểm thiết bị ghi (`updated_at` /
`device_update_time`), còn bản ghi TimBus **không mang thời điểm thiết bị**; khi ghép vào dữ liệu
xe, Serving gán `updated_at` bằng `fetch_timestamp` của lần lấy kết quả hoặc thời điểm hiện tại. Vì
vậy độ mới của BusMap là tuổi của quan sát GPS, còn độ mới của TimBus là tuổi của lần lấy dữ liệu.
Trong **luồng worker Speed**, TimBus chỉ được dùng để bù khi quan sát BusMap của xe đã cũ hơn ngưỡng
hoặc xe biến mất giữa tuyến; nhánh bù bỏ qua xe vừa được TimBus cập nhật trong một khoảng ngắn.
Điều kiện này thuộc worker, **không** áp cho toàn bộ đường query của Serving. Cơ chế đầy đủ ở
Chương 4–5.

**Danh mục tuyến / chiều / trạm / hình tuyến.** Đây là dữ liệu tham chiếu: thứ tự trạm, khoảng cách
tích lũy dọc tuyến, hình học tuyến và mã tuyến/chiều. Mọi phép chiếu GPS lên tuyến và mọi phép
tính khoảng cách còn lại đều dựa vào danh mục này. Danh mục được lưu cùng SQLite phục vụ để Batch
và Serving dùng chung một nguồn khóa.

**Sự cố giao thông TomTom.** TomTom cung cấp sự cố theo thời điểm và vị trí, dùng làm ngữ cảnh cho
baseline và mô hình. Nguồn này bị giới hạn bởi **hạn mức request**: cấu hình dự án đặt tối đa
**80 request/ngày** và **2.500 request/tháng**; TomTom Flow bị tắt để dồn hạn mức cho Incident.
Chu kỳ gọi do crawler chọn theo giờ cao điểm và trạng thái ùn tắc: **300 giây** khi cao điểm hoặc
ùn tắc, **600 giây** ngoài cao điểm (cấu hình). Mỗi lần gọi Incident tiêu một request và bị chặn
khi chạm hạn mức ngày/tháng; hằng `TOMTOM_INCIDENT_INTERVAL_SEC = 750` chỉ là mốc tham chiếu cũ,
không phải chu kỳ của đường chạy hiện tại. Vì vậy dữ liệu sự cố không thể dày như GPS và có thể
thiếu hẳn trong một số khoảng.

Cần phân biệt hai đường sự cố:

- **Gọi API thật** — crawler gọi TomTom Incident theo hạn mức và lịch trên, ghi bản ghi thô vào
  `data/raw/incidents/`.
- **Đồng bộ snapshot** — Speed không gọi API TomTom; nó đọc **snapshot sự cố mới nhất** từ kho
  trung chuyển (Hugging Face) và áp thời hạn hiệu lực (cấu hình `TOMTOM_LIVE_TTL_SEC`, mặc định
  **2.700 giây**). Nhờ vậy worker nền không tiêu hạn mức API, nhưng dữ liệu sự cố trong Speed có
  thể cũ hơn GPS.

Một bản tin GPS gồm các nhóm thông tin sau.

| Nhóm trường | Ý nghĩa và chỗ sử dụng |
|---|---|
| `vehicle_id`, `plate`, `route_id` | Nhận diện xe và tuyến để gom quan sát qua thời gian. |
| `lat`, `lon`, `direction`, `heading_deg` | Vị trí và hướng, dùng để xác định tiến trình của xe trên hình tuyến. |
| `current_station_id`, `next_station_id` | Ngữ cảnh trạm của bản tin, được đối chiếu với danh mục và hình tuyến. |
| `device_update_time`, `crawled_at` | Thời điểm thiết bị ghi nhận và thời điểm thu dữ liệu, giúp phân biệt vị trí mới với phản hồi vừa nhận. |
| `speed`, `quality_status` | Vận tốc do nguồn cung cấp và trạng thái chất lượng, dùng cùng các kiểm tra của hệ thống. |

Chuỗi vị trí theo thời gian giúp xác định xe tiến dọc tuyến ra sao. Batch dựng lại hành trình từ
chuỗi này; Serving dùng quan sát gần đây cùng vị trí live để tạo dự báo. Một bản tin đơn lẻ không
đủ để biết xe đang tiến hay đứng, nên thiết kế luôn cần **chuỗi**, không chỉ điểm rời rạc.

### 1.3. Các yêu cầu lưu trữ và xử lý

Từ bài toán ETA, nhóm xác định năm yêu cầu:

1. **Giữ lịch sử nhiều ngày, nhiều tuyến** để tra cứu và tái tạo quá khứ.
2. **Xử lý quan sát trùng hoặc đến trễ** — cùng một xe có thể được ghi nhiều lần, hoặc dữ liệu về
   sau mới tới; thứ tự tệp không bảo đảm thứ tự quan sát.
3. **Khai thác hành trình theo tuyến** — nhóm bản tin thành chuyến, chiếu lên hình tuyến để tính
   thời gian từng đoạn.
4. **Tích lũy quan sát mới** — trạng thái gần hiện tại của xe phải được cập nhật liên tục.
5. **Trả ETA khi có yêu cầu** — kết hợp lịch sử đã xử lý với trạng thái mới nhất.

Vì sao cần cả hai: thời gian di chuyển trong quá khứ cho biết một đoạn đường thường mất bao lâu
theo giờ/ngày, còn trạng thái gần hiện tại cho biết xe đang ở đâu và chạy nhanh hay chậm. Thiếu một
trong hai, ETA hoặc sai theo mùa vụ, hoặc không phản ứng kịp với ùn tắc.

Hai ràng buộc thiết kế đi kèm:

- **Quy mô nhiều tuyến/ngày** khiến xử lý lịch sử phải chạy theo lô và phân phối được trên cụm,
  không thể quét lại toàn bộ dữ liệu trong một tiến trình đơn.
- **Hạn mức TomTom** khiến ngữ cảnh sự cố không thể có mặt ở mọi thời điểm với độ tươi như GPS.
  Thiết kế phải cho phép đặc trưng sự cố **thiếu hoặc cũ**, và mô hình phải xử lý được trạng thái
  đó thay vì coi đó là lỗi.

Các yêu cầu này dẫn trực tiếp đến kiến trúc ở Chương 2: một nhánh xử lý lịch sử theo lô, một nhánh
duy trì quan sát gần, và một lớp phục vụ ghép hai nhánh khi có yêu cầu.
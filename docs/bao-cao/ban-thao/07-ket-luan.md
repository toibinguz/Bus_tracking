## 7. Kết luận và đóng góp của nhóm

Báo cáo đã trình bày thiết kế ba lớp Lambda và cách chúng nối thành một đường dữ liệu: Batch giữ
lịch sử bất biến và tạo baseline/mẫu; Speed giữ quan sát gần và snapshot sự cố; Serving ghép hai
nhánh để trả ETA. Ba quyết định xuyên suốt là: (1) tách **dữ liệu thô bất biến** khỏi sản phẩm dẫn
xuất để có thể xử lý lại; (2) tách **lịch sử dài** (Batch) khỏi **cửa sổ gần** (Speed) để mỗi bên
có vòng đời và chi phí riêng; (3) để Serving **tự truy vấn vị trí mới** thay vì chỉ dựa vào thống
kê lịch sử. Các quyết định này trả lời trực tiếp các yêu cầu ở mục 1.3.

**Đóng góp thiết kế theo phần việc** (bảng điểm danh từng sinh viên theo sổ phân công; ở đây ghi
theo vai trò):

| Vai trò | Đóng góp thiết kế |
|---|---|
| Lưu trữ | Quy ước Bronze/Silver/Gold, phân vùng tuyến×ngày, tách `serving_bus_system.db` và `speed_view.db` |
| Batch | Luồng nhập lô, danh tính sự kiện, nhóm hành trình, HMM, baseline matrix, feature engineering và mô hình residual |
| Speed | Chu kỳ worker, hai nguồn GPS, snapshot sự cố, cửa sổ vận tốc 180/300 s, TTL và WAL |
| Serving | Ba giai đoạn khởi động/đồng bộ/request, chọn xe tới trạm, ingest, baseline + residual, fallback |
| Đánh giá | Thiết kế nhãn ETA, cách chia thời gian, bộ chỉ số và phạm vi đọc; số liệu để ở sổ tay |
| Biên tập | Kiến trúc hình, thuật ngữ, liên kết giữa các phần và kiểm tra tính nhất quán |

**Hướng hoàn thiện.** Bản 06 (kết quả và đánh giá) được xây dựng sau khi phần thiết kế được duyệt;
khi đó nhóm chọn số liệu, hình và vị trí trình bày. Sổ tay `06-so-tay-dien-giai-so-lieu.md` tiếp tục
là tài liệu riêng của nhóm cho phép đo, mẫu số và hạn chế.

**Nguồn tham khảo.** Apache Spark/PySpark (xử lý phân tán; spark.apache.org), Apache Hadoop HDFS
(lưu trữ lịch sử; hadoop.apache.org), Apache Parquet/pyarrow (định dạng cột; parquet.apache.org),
SQLite WAL (phục vụ và cửa sổ quan sát; sqlite.org/wal.html), XGBoost (mô hình v3;
xgboost.readthedocs.io), Hugging Face Hub (kho trung chuyển lô; huggingface.co/docs/hub). Nguồn nội
bộ: `so-lieu/nhan-dinh.json`, `so-lieu/LUAT-DOC.md`, `so-lieu/README.md`,
`06-so-tay-dien-giai-so-lieu.md`.
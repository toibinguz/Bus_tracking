# Các bản thảo thiết kế của báo cáo

Báo cáo giúp giảng viên hoặc sinh viên khác hiểu dự án ETA xe buýt, kiến trúc Lambda và cách lưu trữ/xử lý dữ liệu. Giai đoạn hiện tại tập trung hoàn thiện cấu trúc, thiết kế và luồng dữ liệu của từng phần.

Các kết quả đo và biểu đồ thực nghiệm được lưu trong kho số liệu cùng sổ tay. Sau khi các phần thiết kế được duyệt, nhóm mới quyết định kết quả nào được đưa vào báo cáo và đặt tại đâu. Các tham số cấu hình cần để giải thích cơ chế vẫn được trình bày với nhãn rõ ràng.

## Danh mục

| Bản thảo | Nội dung cần hoàn thiện |
|---|---|
| [01. Bài toán và dữ liệu](01-bai-toan-va-du-lieu.md) | Đầu vào/đầu ra ứng dụng, nguồn GPS/danh mục/sự cố, đặc điểm độ trễ và giới hạn thu dữ liệu TomTom. |
| [02. Kiến trúc Lambda](02-kien-truc-lambda.md) | Vai trò Batch/Speed/Serving, luồng tổng thể, kho và sản phẩm từng lớp, lý do điều chỉnh Lambda cho ETA. |
| [03. Batch và lưu trữ](03-batch-luu-tru-va-xu-ly-lich-su.md) | Bronze/Silver/Gold, HDFS/Parquet/Spark, chia việc, chiếu HMM, baseline matrix, feature engineering, mô hình và local/Docker. |
| [04. Speed Layer](04-speed-layer.md) | Thu nền, bổ sung GPS, snapshot sự cố, cửa sổ lưu và vận tốc, quyền writer và vòng đời worker. |
| [05. Serving Layer](05-serving-layer.md) | Khởi động, đồng bộ nền, query live, ingest, trạng thái đặc trưng, baseline/residual/fallback và đầu ra ứng dụng. |
| [06. Đánh giá — chờ giai đoạn sau](06-ket-qua-va-danh-gia.md) | Giữ chỗ. Nội dung được xác định sau khi duyệt thiết kế. |
| [07. Kết luận](07-ket-luan.md) | Tổng hợp các đóng góp thiết kế và trách nhiệm thực tế của nhóm. |

## Cách làm việc

Viết và duyệt từng file theo [kế hoạch chung và prompt](../05-ke-hoach-sua-bao-cao-va-prompt-deepseek.md). Một cơ chế được giải thích đầy đủ tại phần sở hữu, phần dùng lại dẫn sang đúng mục. Batch giải thích cách dựng baseline và mẫu huấn luyện; Serving giải thích cách dùng chúng để tính ETA.

Các bản này được tách từ `../04-bao-cao.md` và đang được biên tập theo phạm vi mới. Bản tổng hợp cũ giữ vai trò đối chiếu. Khi thiết kế đã hoàn thiện, nhóm ghép lại, chọn nội dung đánh giá và thống nhất số hiệu hình/bảng, đường dẫn cùng thuật ngữ.

# Đề cương báo cáo học phần Lưu trữ và xử lý dữ liệu lớn

**Tên đề tài đề xuất**

Ứng dụng kiến trúc Lambda trong lưu trữ và xử lý dữ liệu hành trình xe buýt Hà Nội phục vụ dự báo thời gian đến trạm.

## Mục đích và cách tổ chức báo cáo

Báo cáo giúp một giảng viên hoặc sinh viên lần đầu tiếp xúc với dự án hiểu bài toán, dữ liệu, kiến trúc, cách triển khai và kết quả của nhóm. Nội dung cần làm rõ mối liên hệ giữa ba yếu tố là bài toán ETA, các yêu cầu lưu trữ và xử lý dữ liệu của học phần, và cách hệ thống hiện thực kiến trúc Lambda.

Đi từ bài toán đến kiến trúc tổng thể, sau đó trình bày Batch, Speed và Serving theo các nhánh của luồng dữ liệu. Mỗi lớp cần xác định đầu vào, cách xử lý, dữ liệu được lưu, đầu ra và thành phần sử dụng đầu ra đó. Giải thích lựa chọn công nghệ tại bước sử dụng. Ví dụ cụ thể giúp làm rõ các bước khó hiểu. Các sơ đồ chi tiết phải nối được với sơ đồ tổng thể.

## 1. Bài toán dự báo thời gian xe buýt đến trạm

### 1.1. Mục tiêu và phạm vi ứng dụng

Giới thiệu nhu cầu biết xe nào đang đến và còn bao lâu tới trạm đã chọn. Định nghĩa ETA, đầu vào của một yêu cầu và đầu ra hiển thị cho người dùng. Nêu phạm vi tuyến, loại phương tiện và chức năng mà nhóm thực hiện. Có thể dùng một ảnh ứng dụng để người đọc hình dung sản phẩm.

### 1.2. Dữ liệu cần thiết cho bài toán

Giới thiệu GPS BusMap, GPS bổ sung từ TimBus, danh mục tuyến/chiều/trạm, hình tuyến và sự cố giao thông TomTom. Với mỗi nguồn, nêu thông tin cung cấp và mục đích sử dụng. Dùng một bản ghi rút gọn để giải thích vị trí, thời gian thiết bị và thời gian thu thập. Phân biệt bản tin GPS, hành trình, lượt qua trạm và mẫu dự báo.

### 1.3. Các yêu cầu lưu trữ và xử lý

Từ bài toán xác định nhu cầu giữ lịch sử qua nhiều ngày, xử lý các quan sát trùng hoặc trễ, khai thác hành trình theo tuyến, tích lũy quan sát mới và trả ETA khi có yêu cầu. Giải thích vì sao cần cả thời gian di chuyển trong quá khứ lẫn trạng thái gần hiện tại của xe. Nêu yêu cầu xử lý nhiều tuyến/ngày và khả năng phân phối công việc trên cụm.

## 2. Kiến trúc Lambda và luồng dữ liệu tổng thể

### 2.1. Vai trò của Batch, Speed và Serving

Giới thiệu ngắn nguyên lý Lambda, gồm nhánh xử lý lịch sử, nhánh cập nhật dữ liệu mới và lớp phục vụ truy vấn. Lập bảng ánh xạ ba lớp vào dự án, ghi nhiệm vụ, đầu vào và sản phẩm của từng lớp. Giải thích lý do lựa chọn kiến trúc bằng các yêu cầu ở mục 1.3.

### 2.2. Sơ đồ tổng thể và các kho dữ liệu

**Hình 1. Luồng dữ liệu toàn hệ thống.** Vẽ rõ ranh giới Batch, Speed và Serving, nguồn dữ liệu, các kho trung gian và ứng dụng. Ghi loại dữ liệu trên mũi tên. Thể hiện đủ các đường sau.

- GPS và sự cố thu thập thành lô JSONL, đi qua kho trung chuyển Hugging Face vào Bronze trên HDFS, rồi được Batch xử lý thành Silver và Gold.
- Sản phẩm Batch gồm bảng thời gian đi từng đoạn đưa vào SQLite phục vụ và tập đặc trưng dùng huấn luyện mô hình ETA.
- Speed thu quan sát nền từ BusMap/TimBus và cập nhật snapshot sự cố, công bố vào SQLite speed view.
- Serving đọc sản phẩm Batch, mô hình và speed view, đồng thời tự lấy vị trí theo tuyến đang xem để trả ETA.

Đặt bảng vai trò lưu trữ cạnh hình. Phân biệt kho trung chuyển, HDFS, tệp Parquet, SQLite phục vụ và SQLite speed view bằng dữ liệu chúng chứa và bên đọc/ghi. Nêu HDFS đảm nhiệm lưu trữ phân tán, Parquet định dạng dữ liệu theo cột, Spark đảm nhiệm xử lý phân tán và SQLite phục vụ việc đọc dữ liệu đã chuẩn bị ở máy chạy ứng dụng.

### 2.3. Cách nhóm áp dụng Lambda cho bài toán ETA

Làm rõ sản phẩm của Speed là lịch sử quan sát gần đây để khôi phục trạng thái tính đặc trưng. Serving kết hợp lịch sử đó với dữ liệu Batch và vị trí tự truy vấn. Giải thích vì sao nhóm để Speed và Serving có lịch lấy dữ liệu độc lập, vì sao mỗi yêu cầu ETA vẫn cần xét vị trí mới, và cách hai nhánh cùng phục vụ một kết quả dự báo. Dùng sơ đồ để chỉ vị trí nhóm điều chỉnh cách áp dụng Lambda và lý do của các quyết định đó.

## 3. Batch Layer — lưu trữ và xử lý dữ liệu lịch sử

### 3.1. Thu thập, chuyển lô và lưu dữ liệu gốc

Mô tả quá trình crawler đóng lô JSONL, chuyển qua Hugging Face và nhập vào Bronze. Nêu định danh lô và cách tìm lại đầu vào của một lần xử lý. Minh họa cây thư mục rút gọn bằng đường dẫn thật. Giải thích mục đích giữ dữ liệu gốc để có thể xử lý lại.

### 3.2. Làm sạch và xây dựng dữ liệu hành trình Silver

**Hình 2. Luồng xử lý trong Batch.** Theo nhánh GPS từ đọc lô, kiểm tra, khử trùng, nhóm theo xe/hành trình, sắp xếp và chiếu lên hình tuyến đến Silver. Vẽ nhánh sự cố và chỗ sử dụng dữ liệu này. Giải thích cách Spark chia công việc mà vẫn giữ các quan sát cần thiết của một hành trình.

Mô tả cấu trúc bản ghi Silver, các khóa chính dùng trong xử lý và cách tổ chức Parquet theo tuyến/ngày. Liên hệ định dạng cột và phân vùng với nhu cầu chọn cột, chọn phạm vi ở bước sau.

### 3.3. Tổng hợp Gold và chuẩn bị dữ liệu dự báo

Trình bày cách suy ra thời gian xe qua trạm, tính thời gian đi từng đoạn và tổng hợp baseline theo điều kiện thời gian. Giải thích cách tạo mẫu đặc trưng cùng nhãn ETA, phân chia thời gian huấn luyện/đánh giá và nguyên tắc chỉ dùng thông tin đã có ở thời điểm dự báo. Giới thiệu các nhóm đặc trưng và vai trò của mô hình hiệu chỉnh baseline ở mức đủ để người đọc hiểu đầu ra Batch được sử dụng ra sao.

Hoàn thiện Hình 2 bằng hai đầu ra Gold. Minh họa cấu trúc bảng baseline và một mẫu huấn luyện rút gọn. Giải thích bước chuyển baseline sang SQLite và cách Serving nạp mô hình.

### 3.4. Triển khai local và Docker/HDFS

Mô tả các điểm vào chương trình, logic nghiệp vụ dùng chung và phần phụ thuộc môi trường khi đọc/ghi hoặc phân phối công việc. Vẽ sơ đồ triển khai rút gọn của HDFS/Spark và nêu vai trò các tiến trình. Phân biệt mục tiêu chạy phát triển trên máy cá nhân với mục tiêu chạy xử lý lịch sử trên cụm.

## 4. Speed Layer — duy trì lịch sử quan sát gần thời điểm thực

### 4.1. Vai trò đối với đặc trưng vận tốc

Giải thích vận tốc trung bình trong cửa sổ 180 và 300 giây bằng chuỗi vị trí của một xe. Nêu vấn đề thiếu lịch sử khi web vừa khởi động và cách worker chạy nền giúp duy trì quan sát trước khi có người xem.

### 4.2. Thu dữ liệu và duy trì speed view

**Hình 3. Luồng dữ liệu Speed.** Thể hiện thu BusMap, bổ sung TimBus theo điều kiện của worker, cập nhật sự cố và ghi speed view. Giải thích cách giữ thời gian, thứ tự quan sát và loại bỏ dữ liệu hết hạn. Nêu cấu trúc dữ liệu chính, cửa sổ lưu và vai trò SQLite WAL khi worker ghi trong lúc Serving đọc.

### 4.3. Quan hệ với Serving

Làm rõ Speed sở hữu việc ghi và bảo trì speed view, Serving đọc để phục hồi và cập nhật lịch sử tính đặc trưng. Giải thích vòng đời độc lập của hai tiến trình khi web mở sau, web đóng hoặc worker dừng. Dẫn sang luồng dùng dữ liệu trong chương 5.

## 5. Serving Layer — kết hợp dữ liệu và trả dự báo ETA

### 5.1. Dữ liệu và trạng thái dùng khi phục vụ

Nêu vai trò bảng baseline trong SQLite, mô hình, lịch sử đọc từ speed view và cache quan sát trong bộ nhớ. Giải thích khôi phục lịch sử lúc khởi động và nhận quan sát mới trong quá trình phục vụ. Phân biệt thời hạn lưu speed view với cửa sổ vận tốc dùng trong mô hình.

### 5.2. Luồng xử lý một yêu cầu ETA

**Hình 4. Sơ đồ trình tự xử lý yêu cầu.** Từ chọn tuyến/chiều/trạm, lấy vị trí, xác định xe đang tiến đến trạm, chiếu lên tuyến, tính khoảng cách và đặc trưng, tra baseline, hiệu chỉnh bằng mô hình đến trả kết quả. Chỉ rõ dữ liệu đến từ lớp nào ở từng bước.

Dùng một ví dụ để giải thích ETA khi mới có ít lịch sử và khi đã tích lũy đủ quan sát. Nêu điều kiện sử dụng mô hình và baseline theo cài đặt thực tế. Liên hệ kết quả cuối với màn hình người dùng.

## 6. Kết quả triển khai và đánh giá

### 6.1. Kết quả lưu trữ và xử lý dữ liệu

Trình bày quy mô dữ liệu đã tổ chức và một lần chạy thật trên HDFS/Spark. Chọn bảng rút gọn về đầu vào, sản phẩm, thời gian và môi trường chạy để người đọc hiểu hệ thống đã xử lý được gì. Giải thích đơn vị và phạm vi ngay cạnh kết quả.

### 6.2. Kết quả phối hợp giữa các lớp Lambda

Dùng phép thử yêu cầu ETA đầu tiên để kiểm tra việc sử dụng lịch sử do Speed tích lũy. Mô tả điều kiện thử và kết quả đối chiếu hai đặc trưng vận tốc với luồng nhận quan sát liên tục. Bổ sung kết quả đo phục vụ có điều kiện rõ ràng khi giúp đánh giá hệ thống đã triển khai.

### 6.3. Kết quả giải quyết bài toán ETA

Giới thiệu baseline đối chiếu, mẫu đánh giá, cách dựng nhãn qua trạm và ý nghĩa của sai số tuyệt đối trung bình tính bằng giây trước khi trình bày biểu đồ. So mô hình và baseline trên cùng tập mẫu. Chọn thêm kết quả theo số trạm còn lại hoặc một lượt xe trong phiên trực tiếp khi chúng giúp hiểu chất lượng dự báo. Ghi rõ thời điểm qua trạm được ước tính từ GPS.

Mỗi kết quả phải truy về phép đo thực hiện từ ngày 29/11/2026 trở đi. Chọn số liệu giúp người đọc đánh giá một kết quả cụ thể và giải thích bằng ngôn ngữ đơn giản.

## 7. Kết luận và đóng góp của nhóm

Tổng hợp hệ thống đã xây dựng theo ba lớp Lambda, kết quả về lưu trữ/xử lý dữ liệu và mức đáp ứng bài toán ETA. Nêu đóng góp thực tế của các thành viên. Đưa tài liệu tham khảo đã sử dụng vào cuối báo cáo.

## Tài liệu chuẩn bị riêng cho nhóm

Sổ tay diễn giải số liệu và chuẩn bị bảo vệ tập hợp toàn bộ phép đo, nguồn và lệnh chạy, phạm vi, đơn vị, mẫu số, cách đọc kết quả và giới hạn. Lưu tại đây cây thư mục đầy đủ, cấu hình chạy, thời gian từng bước, phân bố theo tuyến, sai số theo giây/phần trăm ở các mốc 1/2/5/10 trạm và các điểm cần cải thiện. Điều kiện cần thiết để hiểu từng kết quả được ghi ngay cạnh hình hoặc bảng trong bản báo cáo chính.

# LUẬT ĐỌC SỐ — bắt buộc cho AI viết báo cáo

Sinh tự động 2026-11-29T18:50:48+07:00 từ `build_claims.py`. **Không sửa tay.**

## 0. Một nguồn sự thật duy nhất

Mọi con số đưa vào báo cáo phải lấy từ `nhan-dinh.json` (bản máy) hoặc `nhan-dinh.md` (bản đọc). Không trích số từ bất kỳ tệp nào khác trong `so-lieu/`. Không suy diễn, không bịa, không làm tròn thêm ngoài giá trị đã lưu.

Quy mô: **6,192** claim / **46** artifact — fresh **6,101**, reference **91**.

## 1. Hai mức độ tươi và hệ quả khi viết

| Độ tươi | Nghĩa | Cách dùng khi viết |
|---|---|---|
| `fresh` | Đo/đọc ngày 2026-11-29 | Được nêu như **số hiện hành**. |
| `reference` | Cấu hình mô hình/phương pháp (huấn luyện trước 29/11) | Chỉ nêu để **mô tả phương pháp** (số feature, objective, cấu hình cây); **không** trích như kết quả đo. |

Mã `citable` được khai báo **tường minh cho từng artifact**, không tự cấp theo `freshness`. `citable=true` cho `fresh` (số hiện hành đo/đọc 29/11) và cho `reference` chỉ khi artifact là **cấu hình/phương pháp** (ví dụ `model-profile.json`). Vài artifact `fresh` bị một bản tóm tắt chuẩn thay thế cũng để `citable=false` (ví dụ `live/session_20261129/progress.json`) và không được trích.

## 2. Quy tắc trích một claim

1. Chỉ dùng claim có `citable=true` cho số hiện hành.
2. Giữ nguyên `unit` và `n` (cỡ mẫu) khi nêu; nếu `n` có giá trị phải nói rõ cỡ mẫu.
3. Nếu claim có `caveat`, không được nêu số mà bỏ qua hạn chế đó.
4. Giữ `value` đúng như lưu; nếu làm tròn cho câu văn thì để độ chính xác không cao hơn giá trị gốc và ghi dấu `≈`.
5. Không trộn số giữa các `group` khác nhau trong cùng một câu so sánh; `group` cho biết các số đo cùng điều kiện, có thể so trực tiếp.
6. Dẫn lại `id` khi cần truy vết. Mỗi `id` là duy nhất.

## 3. Khi không tìm thấy số

Nếu cần một con số mà **không** có trong sổ: nói rõ *“không có trong sổ nhận định”* và đề nghị đo bổ sung. **Không** nội suy, không lấy số tương tự, không tự tính lại từ dữ liệu thô (trừ khi lệnh đo được chạy lại và ghi vào sổ).

## 4. Bảng thô đã được tóm tắt (không đăng ký từng dòng)

- `parquet-files.csv` — 1.977 tệp — tóm tắt ở parquet-products.csv / parquet-size-dist.csv
- `test-error-histogram.csv` — 992 dòng histogram — tóm tắt ở test-exact-hops.csv
- `timbus-anchors.csv` — 352 dòng cấu hình neo — tóm tắt ở timbus-anchors-summary.csv
- `live/session_20261129/live-eval.csv` — 15.450 dòng dự báo — tóm tắt ở live-summary.json
- `live/session_20261129/live-arrivals.csv` — 308 lượt qua trạm — tóm tắt ở live-summary.json
- `test-input-hashes.csv` — chỉ chứa sha256 (chuỗi) — chứng minh đầu vào khớp lúc huấn luyện, không có số để báo cáo
- `data-tree.txt` — cây thư mục data/ — không chứa số để báo cáo
- `live/session_20261129/raw.jsonl` — phản hồi ETA thô của phiên live — tóm tắt ở live-summary.json

Các hình trong `hinh/` **không** phải nguồn số — không trích từ đó. Số trong phiên live chỉ lấy từ `live-summary.json`, không đọc `raw.jsonl`/`live-eval.csv`.

## 5. Chống ảo giác bằng máy

Chạy `python docs/bao-cao/thu-thap/build_claims.py --check`: script đọc lại nguồn, băm sha256 và sinh lại claims rồi so với `nhan-dinh.json`. Lệch ⇒ thoát khác 0, buộc sinh lại. `source_sha256` trong meta là dấu vân tay của các nguồn.

## 6. Quy ước dấu (đọc kỹ trước khi diễn giải sai số)

- `bias = mean(pred − actual)`: âm nghĩa là ETA **thấp hơn** thực tế (dự báo sớm).
- `signed_percent = 100·(actual − pred)/actual`: dương nghĩa là dự báo **sớm**.
- `mape_ge30_pct` và các chỉ số sai số % tính trên tập `actual ≥ 30s`; phải nói rõ tập này khi trích.

---

Meta máy nằm trong `nhan-dinh.json` (khóa `meta`): sha256 từng nguồn, số claim mỗi artifact, bảng đếm theo độ tươi và chủ đề. JSON trích được: `nhan-dinh-citable.json` · Ngữ cảnh: `claim_context.json`.

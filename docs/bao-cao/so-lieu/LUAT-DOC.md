# LUẬT ĐỌC SỐ — bắt buộc cho AI viết báo cáo

Sinh tự động 2026-11-29T16:13:08+07:00 từ `build_claims.py`. **Không sửa tay.**

## 0. Một nguồn sự thật duy nhất

Mọi con số đưa vào báo cáo phải lấy từ `nhan-dinh.json` (bản máy) hoặc `nhan-dinh.md` (bản đọc). Không trích số từ bất kỳ tệp nào khác trong `so-lieu/`. Không suy diễn, không bịa, không làm tròn thêm ngoài giá trị đã lưu.

Quy mô: **17,195** claim / **118** artifact — fresh **4,942**, reference **2,166**, archive **10,087**.

## 1. Ba mức độ tươi và hệ quả khi viết

| Độ tươi | Nghĩa | Cách dùng khi viết |
|---|---|---|
| `fresh` | Đo/đọc ngày 2026-11-29 | Được nêu như **số hiện hành**. |
| `reference` | Sinh trước 2026-11-29 | Chỉ nêu kèm nhãn *“số tham chiếu, sinh trước 29/11”*; **không** thay số hiện hành. |
| `archive` | Chứng cứ lịch sử | **Không trích** làm số hiện hành; chỉ nhắc như bằng chứng quá khứ. |

Mã `citable`: đúng khi claim được phép xuất hiện trong báo cáo — tức `fresh` (nêu như số hiện hành) hoặc `reference` (chỉ nêu kèm nhãn tham chiếu). `archive` luôn `citable=false`. Ngoại lệ: vài artifact `fresh` bị một bản tóm tắt chuẩn thay thế cũng để `citable=false` (ví dụ `live/session_20261129/progress.json`), và không được trích.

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
- `training-history.csv` — 3.000 vòng — tóm tắt ở model-profile.json (best_iteration, early_stopped_on_test)
- `test-error-histogram.csv` — 992 dòng histogram — tóm tắt ở test-exact-hops.csv
- `timbus-anchors.csv` — 352 dòng cấu hình neo — tóm tắt ở timbus-anchors-summary.csv
- `live/session_20261129/live-eval.csv` — 15.450 dòng dự báo — tóm tắt ở live-summary.json
- `live/session_20261129/live-arrivals.csv` — 308 lượt qua trạm — tóm tắt ở live-summary.json
- `archive-sources.csv` — 179 dòng provenance (commit/bytes/sha256) — không phải số báo cáo
- `test-input-hashes.csv` — chỉ chứa sha256 (chuỗi) — chứng minh đầu vào khớp lúc huấn luyện, không có số để báo cáo
- `data-tree.txt` — cây thư mục data/ — không chứa số để báo cáo
- `live/session_20261129/raw.jsonl` — phản hồi ETA thô của phiên live — tóm tắt ở live-summary.json

Ngoài ra, các CSV chứng cứ lịch sử dài sau bị loại khỏi sổ (đã có JSON tóm tắt tương ứng trong `archive/`):

- `archive/docs/evidence/spec41_20261117/feature_observability_distributions.csv`
- `archive/docs/evidence/spec41_20261117/viet_duc_timeline.csv`
- `archive/docs/figures/ml_evaluation/live_raw_20261117/signed_percent_errors.csv`

Ngoài ra, mọi tệp chứng cứ lịch sử **không phải JSON** trong `archive/` (`.md`, `.txt`, `.sql`, `.py`, `.png`) và các hình trong `hinh/` đều **không** phải nguồn số — không trích từ đó. Số trong phiên live chỉ lấy từ `live-summary.json`, không đọc `raw.jsonl`/`live-eval.csv`.

## 5. Chống ảo giác bằng máy

Chạy `python docs/bao-cao/thu-thap/build_claims.py --check`: script đọc lại nguồn, băm sha256 và sinh lại claims rồi so với `nhan-dinh.json`. Lệch ⇒ thoát khác 0, buộc sinh lại. `source_sha256` trong meta là dấu vân tay của các nguồn.

## 6. Quy ước dấu (đọc kỹ trước khi diễn giải sai số)

- `bias = mean(pred − actual)`: âm nghĩa là ETA **thấp hơn** thực tế (dự báo sớm).
- `signed_percent = 100·(actual − pred)/actual`: dương nghĩa là dự báo **sớm**.
- `mape_ge30_pct` và các chỉ số sai số % tính trên tập `actual ≥ 30s`; phải nói rõ tập này khi trích.

---

Meta máy nằm trong `nhan-dinh.json` (khóa `meta`): sha256 từng nguồn, số claim mỗi artifact, bảng đếm theo độ tươi và chủ đề. JSON trích được: `nhan-dinh-citable.json` · Ngữ cảnh: `claim_context.json`.

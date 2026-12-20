# Bằng chứng thực nghiệm Batch Loop: Phát hiện Distribution Shift trên tuyến `E06`

Tài liệu này lưu lại số liệu thực đo từ lần chạy System Test full 40 ngày mới nhất (`2026-11-04..2026-12-18`, release `31c3ca152459457380212f559c43c784`) đối chiếu với release cũ (`2026-10-08..2026-11-19`, release `9f94b7ab383440349ad3e05cf70c764c`).

**Nguồn dữ liệu & log:**
- Log chạy: `data/logs/batch_20261219_165011_local_full_ml.log`
- Release cũ (`previous_release_id`): `9f94b7ab383440349ad3e05cf70c764c` (`fit=2026-10-08..10-21`, `train=10-22..11-11`, `val=11-12`, `test=11-13..11-19`)
- Release mới (`active`): `31c3ca152459457380212f559c43c784` (`fit=2026-11-04..11-17`, `train=11-18..12-05`, `val=12-11`, `test=12-12..12-18`)
- Silver snapshot mới: `e0b0ba21a5b8468abe4db0231b24400d` (`40` ngày, `OLD_LEAKS=[]`, `GAP_LEAKS=[]`)
- Gold Features mới: `e478f53ffec541dabb739f599bcecf28` (`30,130,880` dòng × `51` cột)

---

## 1. Kết quả toàn mạng (48 tuyến)

| Chỉ số | Cũ (`11-13..11-19`, `8.38M` test) | Mới (`12-12..12-18`, `8.70M` test) | Chênh lệch |
| --- | ---: | ---: | ---: |
| Baseline `tier 0` (cùng 14d fit) | `106,562` (`62.7%`) | **`153,877` (`90.6%`)** | `+47,315` ô |
| Baseline `MAE` / `P90` / `Bias` (s) | `178.97 / 423.48 / -57.80` | **`166.81 / 379.87 / -33.20`** | `-12.16 / -43.61 / +24.60` |
| Model `MAE` / `MedAE` / `P90` (s) | `138.90 / 80.59 / 322.19` | **`135.36 / 77.30 / 311.11`** | `-3.54 / -3.29 / -11.08` |
| Model `Bias` / `cbMAE` (s) | `-51.50 / 100.26` | **`-47.02 / 96.84`** | `+4.48 / -3.42` |
| Tỉ lệ `has_incident` | `55.8%` | `53.6%` | `-2.2%` |

Nhìn ở mức **toàn mạng**, mô hình mới cải thiện tốt hơn trên mọi chỉ số nhờ dữ liệu dày hơn (~2× lưu lượng GPS). Tuy nhiên khi tách theo `per_route`, tuyến **`E06`** lộ ra sự **dịch chuyển phân phối rất mạnh**.

---

## 2. Đối chiếu tuyến `E06` giữa 2 release

| Chỉ số (`E06`) | Cũ (`11-13..11-19`, `194,542` dòng) | Mới (`12-12..12-18`, `231,769` dòng) | Chênh lệch |
| --- | ---: | ---: | ---: |
| Baseline `MAE` (s) | `168.71` | **`244.80`** | **`+76.09s`** |
| Baseline `MedAE` / `P90` (s) | `95.47 / 389.17` | `116.49 / 677.13` | `+21.02s / +287.96s` |
| Baseline `Bias` (s) | `-77.51` | **`-111.10`** | `-33.59s` |
| Model `MAE` (s) | `134.43` | **`190.93`** | **`+56.49s`** |
| Model `MedAE` / `P90` (s) | `79.49 / 304.17` | `92.42 / 510.81` | `+12.92s / +206.64s` |
| Model `Bias` (s) | `-50.56` | **`-104.37`** | `-53.81s` |
| Model giảm so với Baseline | `-34.27s` (`-20.3%`) | **`-53.87s` (`-22.0%`)** | Model vẫn hiệu quả |

**Kết luận quan trọng:** Lỗi **không** xuất phát từ mô hình ML hay bug code — ngược lại, trên `E06` mới, model giảm sai số tương đối còn tốt hơn (`-22.0%` vs `-20.3%`). Sai số tăng là do **baseline lịch sử (fit từ `11-04..11-17`) không còn phản ánh trạng thái vận hành tháng 12**.

---

## 3. Khoanh vùng nguyên nhân gốc: cô lập tại **chiều đi (`dir=0`)** từ **`2026-12-11`**

### 3.1. Theo tập dữ liệu (`E06` bản mới)

| Split | Số dòng | Tỉ lệ sự cố (`has_inc`) | `eta_mean` (s) | `base_p50` (s) | `base_mae` (s) | `base_bias` (s) | `spd5` (km/h) | `inc_delay` (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `train` (`11-18..12-05`) | `504,867` | `61.8%` | `1,345.0` | `1,364.0` | `164.76` | **`+18.98`** | `18.47` | `341.8` |
| `validation` (`12-11`) | `33,732` | **`74.0%`** | `1,544.3` | `1,377.2` | **`279.62`** | **`-167.07`** | `16.44` | **`585.6`** |
| `test` (`12-12..12-18`) | `231,769` | **`66.7%`** | `1,430.7` | `1,319.6` | **`244.80`** | **`-111.10`** | `16.69` | **`498.5`** |

### 3.2. Theo chiều di chuyển (`E06` bản mới)

| Chiều | Split | Số dòng | `eta_mean` (s) | `base_p50` (s) | `base_mae` (s) | `bias` (s) | `spd5` (km/h) | `has_inc` |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`dir=0` (`go`)** | `train` | `291,903` | `1,454.8` | `1,496.4` | `185.99` | **`+41.54`** | **`19.36`** | `59.8%` |
| **`dir=0` (`go`)** | **`test`** | `138,489` | **`1,601.9`** | `1,430.7` | **`315.40`** | **`-171.28`** | **`16.62`** | **`67.4%`** |
| `dir=1` (`re`) | `train` | `212,964` | `1,194.5` | `1,182.5` | `135.66` | `-11.93` | `17.01` | `64.5%` |
| `dir=1` (`re`) | `test` | `93,280` | `1,176.5` | `1,154.8` | `139.98` | `-21.76` | `16.81` | `65.5%` |

- **Chiều về (`dir=1`) gần như đứng yên:** `base_mae` chỉ lệch `+4.32s`, tốc độ giảm nhẹ `17.01 → 16.81 km/h`.
- **Chiều đi (`dir=0`) đảo chiều phân phối:** tốc độ giảm **`-2.74 km/h` (`-14.2%`)**, thời gian hành trình thực tế tăng **`+147.1s`**, bias đảo từ **`+41.54s`** (baseline dự báo dư) sang **`-171.28s`** (baseline dự báo hụt gần 3 phút).

### 3.3. Diễn biến theo từng ngày (cuối `train` → `test`)

| Ngày | Split | Số dòng | `base_mae` (s) | `bias` (s) | `eta_mean` (s) | `base_p50` (s) | `spd5` (km/h) | `has_inc` |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `2026-12-04` | `train` | `13,645` | `152.94` | `-14.09` | `1,422.9` | `1,408.8` | `17.00` | `71.9%` |
| `2026-12-05` | `train` | `26,050` | `182.09` | `+53.00` | `1,433.7` | `1,486.7` | `17.59` | `74.2%` |
| **`2026-12-11`** | `validation` | `33,732` | **`279.62`** | **`-167.07`** | `1,544.3` | `1,377.2` | `16.44` | `74.0%` |
| `2026-12-12` | `test` | `29,343` | `288.74` | `-56.49` | `1,512.8` | `1,456.3` | `16.97` | `65.8%` |
| `2026-12-13` *(CN)* | `test` | `25,478` | `155.47` | `-53.26` | `1,298.6` | `1,245.3` | `18.79` | `52.6%` |
| `2026-12-14` | `test` | `31,516` | `197.08` | `-16.56` | `1,409.6` | `1,393.0` | `17.96` | `63.7%` |
| `2026-12-15` | `test` | `29,452` | `201.19` | `-44.53` | `1,394.1` | `1,349.5` | `17.66` | `61.3%` |
| **`2026-12-16`** | `test` | `37,165` | **`283.15`** | **`-194.85`** | `1,491.7` | `1,296.9` | `16.20` | `71.7%` |
| **`2026-12-17`** | `test` | `38,890` | **`274.63`** | **`-170.15`** | `1,459.7` | `1,289.5` | `16.02` | `71.4%` |
| **`2026-12-18`** | `test` | `39,925` | **`274.58`** | **`-176.43`** | `1,413.5` | `1,237.1` | `16.02` | `73.2%` |

*(Ghi chú: riêng Chủ Nhật `2026-12-13` giảm hẳn ùn tắc nên `base_mae` quay về `155.47s`, củng cố thêm kết luận nguyên nhân là điều kiện giao thông thực tế trên tuyến chứ không phải sai hình học hay lỗi pipeline.)*

---

## 4. Điểm nhấn thuyết trình cho kiến trúc Lambda / Batch Loop
1. **Không có exception nào xảy ra**, metric toàn mạng thậm chí còn đẹp hơn (`138.90s → 135.36s`), nhưng **giám sát theo tuyến và theo chiều** đã bắt được cú lệch phân phối rất lớn trên `E06 dir=0` bắt đầu từ `2026-12-11`.
2. **Tại sao phải chạy Batch Loop định kỳ hàng tuần:** nếu giữ mãi baseline cố định từ tháng 10 (`10-08..10-21`), dự báo trên `E06 dir=0` trong tháng 12 sẽ tiếp tục **dự báo sớm gần 3 phút**.
3. **Tính linh hoạt của giao diện mới:** khoảng ngày rời rạc (`--fit-start/--fit-end`, `--train-start/--train-end`, `--valid-start/--valid-end`, `--test-start/--test-end`) cho phép cô lập, tái huấn luyện trên khung thời gian mới nhất, giữ nguyên `previous_release_id` để rollback nguyên tử nếu phát hiện bất thường.

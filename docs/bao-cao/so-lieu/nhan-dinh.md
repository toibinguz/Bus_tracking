# Sổ nhận định — claims chống ảo giác

Sinh tự động ngày 2026-11-29T16:13:08+07:00 từ `build_claims.py`. Tổng **17,195** claim / **118** artifact.

- **Dùng được (fresh):** đo/đọc 29/11/2026 — trích được.
- **Tham chiếu (reference):** sinh trước 29/11 — chỉ nêu như số lịch sử.
- **Lưu trữ (archive):** chứng cứ — không trích làm số hiện hành.

> Luật đọc đầy đủ: `LUAT-DOC.md`. Bản máy đọc: `nhan-dinh.json` (đầy đủ) và `nhan-dinh-citable.json` (fresh + reference).

## 1. Số hiện hành (fresh — đo/đọc 29/11)

### 1.1. Live ETA

#### `live/session_20261129/live-summary.json`

*Tổng hợp phiên live 29/11* — 4 tuyến × 2 chiều, ~95 phút, 29/11

- Nhóm: `live-20261129` · Nguồn: collect_live_session.py reconcile
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Thời điểm qua trạm nội suy từ GPS (không phải dừng đỗ); dự báo cùng xe/trạm tương quan; ~71% lượt tiếp cận bị loại; mean_signed_pct toàn cục lệch bởi actual rất nhỏ → dùng tập actual>=30s

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mục tiêu | 40 |  |  | `targets` |
| Chu kỳ gửi | 25 | s |  | `interval_sec` |
| Số dòng raw | 9,042 | dòng |  | `raw_lines` |
| Số phản hồi ETA | 9,040 | phản hồi |  | `eta_responses` |
| Số chu kỳ | 226 | chu kỳ |  | `cycles` |
| Số lượt qua trạm | 308 | lượt |  | `arrival_events` |
| Số xe | 75 | xe |  | `vehicles` |
| Số lượt tiếp cận | 1,055 | lượt |  | `approach_runs` |
| Số lượt bị loại | 747 | lượt |  | `rejected_runs` |
| Số dòng đánh giá | 15,450 | dòng |  | `eval_rows` |
| Số mẫu | 15,450 | mẫu |  | `all_positive.n` |
| MAE | 114.84 | s | 15,450 | `all_positive.mae_sec` |
| MdAE | 66.74 | s | 15,450 | `all_positive.mdae_sec` |
| P90 sai số tuyệt đối | 226.44 | s | 15,450 | `all_positive.p90_abs_sec` |
| Bias (pred − actual) | -88.08 | s | 15,450 | `all_positive.bias_sec` |
| WAPE | 10.88 | % | 15,450 | `all_positive.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 46.22 | % | 15,450 | `all_positive.within60_pct` |
| MAPE (actual ≥ 30s) | 15.34 | % | 15,450 | `all_positive.mape_ge30_pct` |
| TB sai số % (có dấu) | 5.81 | % | 15,450 | `all_positive.mean_signed_pct` |
| Trung vị sai số % | 7.04 | % | 15,450 | `all_positive.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 24.67 | % | 15,450 | `all_positive.negative_pct` |
| Số mẫu | 15,113 | mẫu |  | `actual_ge30.n` |
| MAE | 117.25 | s | 15,113 | `actual_ge30.mae_sec` |
| MdAE | 68.81 | s | 15,113 | `actual_ge30.mdae_sec` |
| P90 sai số tuyệt đối | 229.03 | s | 15,113 | `actual_ge30.p90_abs_sec` |
| Bias (pred − actual) | -90.03 | s | 15,113 | `actual_ge30.bias_sec` |
| WAPE | 10.87 | % | 15,113 | `actual_ge30.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 45.02 | % | 15,113 | `actual_ge30.within60_pct` |
| MAPE (actual ≥ 30s) | 15.34 | % | 15,113 | `actual_ge30.mape_ge30_pct` |
| TB sai số % (có dấu) | 10.98 | % | 15,113 | `actual_ge30.mean_signed_pct` |
| Trung vị sai số % | 7.08 | % | 15,113 | `actual_ge30.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 24.05 | % | 15,113 | `actual_ge30.negative_pct` |
| Số mẫu | 1,372 | mẫu |  | `by_exact_hop.exact_hop_1.n` |
| MAE | 32.11 | s | 1,372 | `by_exact_hop.exact_hop_1.mae_sec` |
| MdAE | 20.09 | s | 1,372 | `by_exact_hop.exact_hop_1.mdae_sec` |
| P90 sai số tuyệt đối | 79.87 | s | 1,372 | `by_exact_hop.exact_hop_1.p90_abs_sec` |
| Bias (pred − actual) | -29.07 | s | 1,372 | `by_exact_hop.exact_hop_1.bias_sec` |
| WAPE | 44.49 | % | 1,372 | `by_exact_hop.exact_hop_1.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 82.22 | % | 1,372 | `by_exact_hop.exact_hop_1.within60_pct` |
| MAPE (actual ≥ 30s) | 43.11 | % | 1,372 | `by_exact_hop.exact_hop_1.mape_ge30_pct` |
| TB sai số % (có dấu) | -25.65 | % | 1,372 | `by_exact_hop.exact_hop_1.mean_signed_pct` |
| Trung vị sai số % | 35.71 | % | 1,372 | `by_exact_hop.exact_hop_1.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 18.88 | % | 1,372 | `by_exact_hop.exact_hop_1.negative_pct` |
| Số mẫu | 1,170 | mẫu |  | `by_exact_hop.exact_hop_2.n` |
| MAE | 48.04 | s | 1,170 | `by_exact_hop.exact_hop_2.mae_sec` |
| MdAE | 40.98 | s | 1,170 | `by_exact_hop.exact_hop_2.mdae_sec` |
| P90 sai số tuyệt đối | 100.44 | s | 1,170 | `by_exact_hop.exact_hop_2.p90_abs_sec` |
| Bias (pred − actual) | -38.3 | s | 1,170 | `by_exact_hop.exact_hop_2.bias_sec` |
| WAPE | 25.51 | % | 1,170 | `by_exact_hop.exact_hop_2.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 68.63 | % | 1,170 | `by_exact_hop.exact_hop_2.within60_pct` |
| MAPE (actual ≥ 30s) | 26.47 | % | 1,170 | `by_exact_hop.exact_hop_2.mape_ge30_pct` |
| TB sai số % (có dấu) | 19.52 | % | 1,170 | `by_exact_hop.exact_hop_2.mean_signed_pct` |
| Trung vị sai số % | 20.75 | % | 1,170 | `by_exact_hop.exact_hop_2.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 18.21 | % | 1,170 | `by_exact_hop.exact_hop_2.negative_pct` |
| Số mẫu | 1,107 | mẫu |  | `by_exact_hop.exact_hop_3.n` |
| MAE | 69.64 | s | 1,107 | `by_exact_hop.exact_hop_3.mae_sec` |
| MdAE | 48.37 | s | 1,107 | `by_exact_hop.exact_hop_3.mdae_sec` |
| P90 sai số tuyệt đối | 144.1 | s | 1,107 | `by_exact_hop.exact_hop_3.p90_abs_sec` |
| Bias (pred − actual) | -59.52 | s | 1,107 | `by_exact_hop.exact_hop_3.bias_sec` |
| WAPE | 22.51 | % | 1,107 | `by_exact_hop.exact_hop_3.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 58.81 | % | 1,107 | `by_exact_hop.exact_hop_3.within60_pct` |
| MAPE (actual ≥ 30s) | 20.84 | % | 1,107 | `by_exact_hop.exact_hop_3.mape_ge30_pct` |
| TB sai số % (có dấu) | 15.78 | % | 1,107 | `by_exact_hop.exact_hop_3.mean_signed_pct` |
| Trung vị sai số % | 15.24 | % | 1,107 | `by_exact_hop.exact_hop_3.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 18.43 | % | 1,107 | `by_exact_hop.exact_hop_3.negative_pct` |
| Số mẫu | 819 | mẫu |  | `by_exact_hop.exact_hop_5.n` |
| MAE | 64.06 | s | 819 | `by_exact_hop.exact_hop_5.mae_sec` |
| MdAE | 54.35 | s | 819 | `by_exact_hop.exact_hop_5.mdae_sec` |
| P90 sai số tuyệt đối | 130.7 | s | 819 | `by_exact_hop.exact_hop_5.p90_abs_sec` |
| Bias (pred − actual) | -37.78 | s | 819 | `by_exact_hop.exact_hop_5.bias_sec` |
| WAPE | 12.98 | % | 819 | `by_exact_hop.exact_hop_5.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 54.58 | % | 819 | `by_exact_hop.exact_hop_5.within60_pct` |
| MAPE (actual ≥ 30s) | 13.68 | % | 819 | `by_exact_hop.exact_hop_5.mape_ge30_pct` |
| TB sai số % (có dấu) | 5.44 | % | 819 | `by_exact_hop.exact_hop_5.mean_signed_pct` |
| Trung vị sai số % | 7.77 | % | 819 | `by_exact_hop.exact_hop_5.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 29.3 | % | 819 | `by_exact_hop.exact_hop_5.negative_pct` |
| Số mẫu | 633 | mẫu |  | `by_exact_hop.exact_hop_10.n` |
| MAE | 102.5 | s | 633 | `by_exact_hop.exact_hop_10.mae_sec` |
| MdAE | 83.65 | s | 633 | `by_exact_hop.exact_hop_10.mdae_sec` |
| P90 sai số tuyệt đối | 215.36 | s | 633 | `by_exact_hop.exact_hop_10.p90_abs_sec` |
| Bias (pred − actual) | -71.92 | s | 633 | `by_exact_hop.exact_hop_10.bias_sec` |
| WAPE | 9.49 | % | 633 | `by_exact_hop.exact_hop_10.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 37.44 | % | 633 | `by_exact_hop.exact_hop_10.within60_pct` |
| MAPE (actual ≥ 30s) | 9.51 | % | 633 | `by_exact_hop.exact_hop_10.mape_ge30_pct` |
| TB sai số % (có dấu) | 6.17 | % | 633 | `by_exact_hop.exact_hop_10.mean_signed_pct` |
| Trung vị sai số % | 5.79 | % | 633 | `by_exact_hop.exact_hop_10.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 25.75 | % | 633 | `by_exact_hop.exact_hop_10.negative_pct` |
| Số mẫu | 2,050 | mẫu |  | `by_prediction_source.baseline_fallback.n` |
| MAE | 337.1 | s | 2,050 | `by_prediction_source.baseline_fallback.mae_sec` |
| MdAE | 178.63 | s | 2,050 | `by_prediction_source.baseline_fallback.mdae_sec` |
| P90 sai số tuyệt đối | 976.85 | s | 2,050 | `by_prediction_source.baseline_fallback.p90_abs_sec` |
| Bias (pred − actual) | -297.62 | s | 2,050 | `by_prediction_source.baseline_fallback.bias_sec` |
| WAPE | 22.49 | % | 2,050 | `by_prediction_source.baseline_fallback.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 23.71 | % | 2,050 | `by_prediction_source.baseline_fallback.within60_pct` |
| MAPE (actual ≥ 30s) | 25.16 | % | 2,050 | `by_prediction_source.baseline_fallback.mape_ge30_pct` |
| TB sai số % (có dấu) | 17.09 | % | 2,050 | `by_prediction_source.baseline_fallback.mean_signed_pct` |
| Trung vị sai số % | 12.47 | % | 2,050 | `by_prediction_source.baseline_fallback.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 25.02 | % | 2,050 | `by_prediction_source.baseline_fallback.negative_pct` |
| Số mẫu | 13,063 | mẫu |  | `by_prediction_source.ml_calibrated.n` |
| MAE | 82.75 | s | 13,063 | `by_prediction_source.ml_calibrated.mae_sec` |
| MdAE | 62.6 | s | 13,063 | `by_prediction_source.ml_calibrated.mdae_sec` |
| P90 sai số tuyệt đối | 178.25 | s | 13,063 | `by_prediction_source.ml_calibrated.p90_abs_sec` |
| Bias (pred − actual) | -57.45 | s | 13,063 | `by_prediction_source.ml_calibrated.bias_sec` |
| WAPE | 8.17 | % | 13,063 | `by_prediction_source.ml_calibrated.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 48.37 | % | 13,063 | `by_prediction_source.ml_calibrated.within60_pct` |
| MAPE (actual ≥ 30s) | 13.79 | % | 13,063 | `by_prediction_source.ml_calibrated.mape_ge30_pct` |
| TB sai số % (có dấu) | 10.03 | % | 13,063 | `by_prediction_source.ml_calibrated.mean_signed_pct` |
| Trung vị sai số % | 6.69 | % | 13,063 | `by_prediction_source.ml_calibrated.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 23.9 | % | 13,063 | `by_prediction_source.ml_calibrated.negative_pct` |
| Số mẫu | 6,982 | mẫu |  | `by_confidence.extrapolated.n` |
| MAE | 121.42 | s | 6,982 | `by_confidence.extrapolated.mae_sec` |
| MdAE | 71.57 | s | 6,982 | `by_confidence.extrapolated.mdae_sec` |
| P90 sai số tuyệt đối | 228.29 | s | 6,982 | `by_confidence.extrapolated.p90_abs_sec` |
| Bias (pred − actual) | -88.71 | s | 6,982 | `by_confidence.extrapolated.bias_sec` |
| WAPE | 11.3 | % | 6,982 | `by_confidence.extrapolated.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 43.77 | % | 6,982 | `by_confidence.extrapolated.within60_pct` |
| MAPE (actual ≥ 30s) | 15.99 | % | 6,982 | `by_confidence.extrapolated.mape_ge30_pct` |
| TB sai số % (có dấu) | 10.82 | % | 6,982 | `by_confidence.extrapolated.mean_signed_pct` |
| Trung vị sai số % | 7.51 | % | 6,982 | `by_confidence.extrapolated.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 25.47 | % | 6,982 | `by_confidence.extrapolated.negative_pct` |
| Số mẫu | 7,905 | mẫu |  | `by_confidence.near.n` |
| MAE | 108.39 | s | 7,905 | `by_confidence.near.mae_sec` |
| MdAE | 65.17 | s | 7,905 | `by_confidence.near.mdae_sec` |
| P90 sai số tuyệt đối | 223.31 | s | 7,905 | `by_confidence.near.p90_abs_sec` |
| Bias (pred − actual) | -85.26 | s | 7,905 | `by_confidence.near.bias_sec` |
| WAPE | 10.14 | % | 7,905 | `by_confidence.near.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 46.98 | % | 7,905 | `by_confidence.near.within60_pct` |
| MAPE (actual ≥ 30s) | 14.65 | % | 7,905 | `by_confidence.near.mape_ge30_pct` |
| TB sai số % (có dấu) | 10.9 | % | 7,905 | `by_confidence.near.mean_signed_pct` |
| Trung vị sai số % | 6.6 | % | 7,905 | `by_confidence.near.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 23.43 | % | 7,905 | `by_confidence.near.negative_pct` |
| Số mẫu | 226 | mẫu |  | `by_confidence.observed_zero.n` |
| MAE | 298.29 | s | 226 | `by_confidence.observed_zero.mae_sec` |
| MdAE | 125.55 | s | 226 | `by_confidence.observed_zero.mdae_sec` |
| P90 sai số tuyệt đối | 995.71 | s | 226 | `by_confidence.observed_zero.p90_abs_sec` |
| Bias (pred − actual) | -297.57 | s | 226 | `by_confidence.observed_zero.bias_sec` |
| WAPE | 19.61 | % | 226 | `by_confidence.observed_zero.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 15.04 | % | 226 | `by_confidence.observed_zero.within60_pct` |
| MAPE (actual ≥ 30s) | 19.02 | % | 226 | `by_confidence.observed_zero.mape_ge30_pct` |
| TB sai số % (có dấu) | 18.91 | % | 226 | `by_confidence.observed_zero.mean_signed_pct` |
| Trung vị sai số % | 13.93 | % | 226 | `by_confidence.observed_zero.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 2.21 | % | 226 | `by_confidence.observed_zero.negative_pct` |
| Số mẫu | 4,298 | mẫu |  | `by_route.17.n` |
| MAE | 165.75 | s | 4,298 | `by_route.17.mae_sec` |
| MdAE | 72.8 | s | 4,298 | `by_route.17.mdae_sec` |
| P90 sai số tuyệt đối | 438.95 | s | 4,298 | `by_route.17.p90_abs_sec` |
| Bias (pred − actual) | -145.76 | s | 4,298 | `by_route.17.bias_sec` |
| WAPE | 14.49 | % | 4,298 | `by_route.17.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 43 | % | 4,298 | `by_route.17.within60_pct` |
| MAPE (actual ≥ 30s) | 16.29 | % | 4,298 | `by_route.17.mape_ge30_pct` |
| TB sai số % (có dấu) | 12.92 | % | 4,298 | `by_route.17.mean_signed_pct` |
| Trung vị sai số % | 7.07 | % | 4,298 | `by_route.17.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 20.52 | % | 4,298 | `by_route.17.negative_pct` |
| Số mẫu | 3,235 | mẫu |  | `by_route.19.n` |
| MAE | 109.93 | s | 3,235 | `by_route.19.mae_sec` |
| MdAE | 73.63 | s | 3,235 | `by_route.19.mdae_sec` |
| P90 sai số tuyệt đối | 214.29 | s | 3,235 | `by_route.19.p90_abs_sec` |
| Bias (pred − actual) | -61.57 | s | 3,235 | `by_route.19.bias_sec` |
| WAPE | 8.3 | % | 3,235 | `by_route.19.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 42.41 | % | 3,235 | `by_route.19.within60_pct` |
| MAPE (actual ≥ 30s) | 13.85 | % | 3,235 | `by_route.19.mape_ge30_pct` |
| TB sai số % (có dấu) | 8.06 | % | 3,235 | `by_route.19.mean_signed_pct` |
| Trung vị sai số % | 4.14 | % | 3,235 | `by_route.19.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 34.93 | % | 3,235 | `by_route.19.negative_pct` |
| Số mẫu | 1,984 | mẫu |  | `by_route.27.n` |
| MAE | 110.82 | s | 1,984 | `by_route.27.mae_sec` |
| MdAE | 74.56 | s | 1,984 | `by_route.27.mdae_sec` |
| P90 sai số tuyệt đối | 249.56 | s | 1,984 | `by_route.27.p90_abs_sec` |
| Bias (pred − actual) | -72.93 | s | 1,984 | `by_route.27.bias_sec` |
| WAPE | 14.95 | % | 1,984 | `by_route.27.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 42.44 | % | 1,984 | `by_route.27.within60_pct` |
| MAPE (actual ≥ 30s) | 20.32 | % | 1,984 | `by_route.27.mape_ge30_pct` |
| TB sai số % (có dấu) | 11.19 | % | 1,984 | `by_route.27.mean_signed_pct` |
| Trung vị sai số % | 10.12 | % | 1,984 | `by_route.27.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 27.52 | % | 1,984 | `by_route.27.negative_pct` |
| Số mẫu | 5,596 | mẫu |  | `by_route.32.n` |
| MAE | 86.51 | s | 5,596 | `by_route.32.mae_sec` |
| MdAE | 61.89 | s | 5,596 | `by_route.32.mdae_sec` |
| P90 sai số tuyệt đối | 197.85 | s | 5,596 | `by_route.32.p90_abs_sec` |
| Bias (pred − actual) | -69.74 | s | 5,596 | `by_route.32.bias_sec` |
| WAPE | 8.61 | % | 5,596 | `by_route.32.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 49 | % | 5,596 | `by_route.32.within60_pct` |
| MAPE (actual ≥ 30s) | 13.7 | % | 5,596 | `by_route.32.mape_ge30_pct` |
| TB sai số % (có dấu) | 11.12 | % | 5,596 | `by_route.32.mean_signed_pct` |
| Trung vị sai số % | 7.87 | % | 5,596 | `by_route.32.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 19.25 | % | 5,596 | `by_route.32.negative_pct` |
| Số mẫu | 7,813 | mẫu |  | `by_direction.0.n` |
| MAE | 136.62 | s | 7,813 | `by_direction.0.mae_sec` |
| MdAE | 70.84 | s | 7,813 | `by_direction.0.mdae_sec` |
| P90 sai số tuyệt đối | 278.85 | s | 7,813 | `by_direction.0.p90_abs_sec` |
| Bias (pred − actual) | -108.45 | s | 7,813 | `by_direction.0.bias_sec` |
| WAPE | 11.97 | % | 7,813 | `by_direction.0.wape_pct` |
| Tỷ lệ \|sai số\| ≤ 60s | 43.95 | % | 7,813 | `by_direction.0.within60_pct` |
| MAPE (actual ≥ 30s) | 15.82 | % | 7,813 | `by_direction.0.mape_ge30_pct` |
| TB sai số % (có dấu) | 11.97 | % | 7,813 | `by_direction.0.mean_signed_pct` |
| Trung vị sai số % | 7.4 | % | 7,813 | `by_direction.0.median_signed_pct` |
| Tỷ lệ dự báo vượt actual | 22.48 | % | 7,813 | `by_direction.0.negative_pct` |
| Số mẫu | 7,300 | mẫu |  | `by_direction.1.n` |
| MAE | 96.52 | s | 7,300 | `by_direction.1.mae_sec` |
| MdAE | 66.67 | s | 7,300 | `by_direction.1.mdae_sec` |

*… còn 30 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `live/session_20261129/session.json`

*Cấu hình phiên live 29/11* — 4 tuyến × 2 chiều × 5 mốc, interval 25s, 95 phút

- Nhóm: `live-20261129` · Nguồn: collect_live_session.py run
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Chỉ là cấu hình phiên; danh sách 40 mục tiêu không phải số liệu kết quả

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| started epoch | 1795928420.230885 |  |  | `started_epoch` |
| Chu kỳ gửi | 25 | s |  | `interval_sec` |
| minutes | 95 | phút |  | `minutes` |
| baseline routes | 48 | tuyến |  | `baseline_routes` |
| target count | 40 | mục |  | `target_count` |

#### `live/session_20261129/progress.json`

*Tiến độ cuối phiên live* — ảnh chụp tiến độ

- Nhóm: `live-20261129` · Nguồn: collect_live_session.py (progress)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: không
- Lưu ý: Ảnh chụp tiến độ; số chuẩn dùng live-summary.json

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số chu kỳ | 226 | chu kỳ |  | `cycles` |
| responses | 9,040 |  |  | `responses` |
| predictions | 36,563 |  |  | `predictions` |
| empty | 931 |  |  | `empty` |
| errors | 0 |  |  | `errors` |
| remaining sec | 0 | s |  | `remaining_sec` |

#### `live/session_20261129/live-eval-crosstabs.json`

*Cắt lát phiên live: nguồn dự báo, mốc trạm theo hai điều kiện lọc, cách dựng nhãn* — phiên live 29/11; khối nguồn dự báo lọc ETA thực >= 30 s, khối theo mốc trạm có cả hai điều kiện

- Nhóm: `live-20261129` · Nguồn: collect_live_crosstabs.py (từ live-eval.csv / live-arrivals.csv)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Hai nhóm nguồn dự báo khác độ khó (cold-start); bảng theo mốc trạm phải ghi rõ điều kiện lọc

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 2,050 | mẫu |  | `by_prediction_source.baseline_fallback.n` |
| mae s | 337.1 | s | 2,050 | `by_prediction_source.baseline_fallback.mae_s` |
| median hops | 12 |  | 2,050 | `by_prediction_source.baseline_fallback.median_hops` |
| median actual s | 1395.53 | s | 2,050 | `by_prediction_source.baseline_fallback.median_actual_s` |
| Số mẫu | 13,063 | mẫu |  | `by_prediction_source.ml_calibrated.n` |
| mae s | 82.75 | s | 13,063 | `by_prediction_source.ml_calibrated.mae_s` |
| median hops | 8 |  | 13,063 | `by_prediction_source.ml_calibrated.median_hops` |
| median actual s | 800.36 | s | 13,063 | `by_prediction_source.ml_calibrated.median_actual_s` |
| cold start causal | 2,050 |  |  | `fallback_reason_counts.cold_start_causal` |
| Số mẫu | 1,372 | mẫu |  | `by_hop_all_positive.hop_1.n` |
| mae s | 32.11 | s | 1,372 | `by_hop_all_positive.hop_1.mae_s` |
| median abs error s | 20.09 | s | 1,372 | `by_hop_all_positive.hop_1.median_abs_error_s` |
| Số mẫu | 1,170 | mẫu |  | `by_hop_all_positive.hop_2.n` |
| mae s | 48.04 | s | 1,170 | `by_hop_all_positive.hop_2.mae_s` |
| median abs error s | 40.98 | s | 1,170 | `by_hop_all_positive.hop_2.median_abs_error_s` |
| Số mẫu | 1,107 | mẫu |  | `by_hop_all_positive.hop_3.n` |
| mae s | 69.64 | s | 1,107 | `by_hop_all_positive.hop_3.mae_s` |
| median abs error s | 48.37 | s | 1,107 | `by_hop_all_positive.hop_3.median_abs_error_s` |
| Số mẫu | 819 | mẫu |  | `by_hop_all_positive.hop_5.n` |
| mae s | 64.06 | s | 819 | `by_hop_all_positive.hop_5.mae_s` |
| median abs error s | 54.35 | s | 819 | `by_hop_all_positive.hop_5.median_abs_error_s` |
| Số mẫu | 633 | mẫu |  | `by_hop_all_positive.hop_10.n` |
| mae s | 102.5 | s | 633 | `by_hop_all_positive.hop_10.mae_s` |
| median abs error s | 83.65 | s | 633 | `by_hop_all_positive.hop_10.median_abs_error_s` |
| Số mẫu | 1,037 | mẫu |  | `by_hop_ge30.hop_1.n` |
| mae s | 40.4 | s | 1,037 | `by_hop_ge30.hop_1.mae_s` |
| median abs error s | 31.4 | s | 1,037 | `by_hop_ge30.hop_1.median_abs_error_s` |
| Số mẫu | 1,168 | mẫu |  | `by_hop_ge30.hop_2.n` |
| mae s | 48.07 | s | 1,168 | `by_hop_ge30.hop_2.mae_s` |
| median abs error s | 41.08 | s | 1,168 | `by_hop_ge30.hop_2.median_abs_error_s` |
| Số mẫu | 1,107 | mẫu |  | `by_hop_ge30.hop_3.n` |
| mae s | 69.64 | s | 1,107 | `by_hop_ge30.hop_3.mae_s` |
| median abs error s | 48.37 | s | 1,107 | `by_hop_ge30.hop_3.median_abs_error_s` |
| Số mẫu | 819 | mẫu |  | `by_hop_ge30.hop_5.n` |
| mae s | 64.06 | s | 819 | `by_hop_ge30.hop_5.mae_s` |
| median abs error s | 54.35 | s | 819 | `by_hop_ge30.hop_5.median_abs_error_s` |
| Số mẫu | 633 | mẫu |  | `by_hop_ge30.hop_10.n` |
| mae s | 102.5 | s | 633 | `by_hop_ge30.hop_10.mae_s` |
| median abs error s | 83.65 | s | 633 | `by_hop_ge30.hop_10.median_abs_error_s` |
| total | 308 |  |  | `arrivals.total` |
| observed zero | 3 |  |  | `arrivals.observed_zero` |
| fit | 305 |  |  | `arrivals.fit` |
| last dist p50 m | 59.7 | m |  | `arrivals.last_dist_p50_m` |
| last dist p90 m | 204.7 | m |  | `arrivals.last_dist_p90_m` |
| last dist max m | 675.6 | m |  | `arrivals.last_dist_max_m` |
| near | 153 |  |  | `arrivals.by_confidence.near` |
| extrapolated | 152 |  |  | `arrivals.by_confidence.extrapolated` |
| observed zero | 3 |  |  | `arrivals.by_confidence.observed_zero` |
| route | 19 |  |  | `convergence.route` |
| station order | 42 |  |  | `convergence.station_order` |
| n predictions | 187 | dự báo |  | `convergence.n_predictions` |
| last observation dist m | 157 | m |  | `convergence.last_observation_dist_m` |

### 1.2. Xử lý

#### `batch-stage-timing.json`

*Wall-time từng stage pipeline lịch sử* — subset 2 ngày thật / 2 tuyến, workers=2

- Nhóm: `batch-20261129` · Nguồn: collect_batch_stages.py (bấm giờ hàm stage, không sửa source)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Subset có kiểm soát; baseline mỏng vì 1 ngày fit; thời gian phụ thuộc máy

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| workers | 2 |  |  | `workers` |
| snapshot files | 405 | tệp |  | `snapshot_files` |
| snapshot mib | 345.15 | MiB |  | `snapshot_mib` |
| silver | 109.52 |  |  | `stage_seconds.silver` |
| baseline | 0.359 |  |  | `stage_seconds.baseline` |
| Số feature | 4.819 |  |  | `stage_seconds.features` |
| serving | 1.275 |  |  | `stage_seconds.serving` |
| Tổng thời gian các stage | 115.973 | s |  | `stage_sum_seconds` |
| Tổng thời gian | 118.452 | s |  | `total_seconds` |
| Thời gian setup | 2.479 | s |  | `setup_seconds` |
| silver | 92.46 |  |  | `stage_share_pct.silver` |
| baseline | 0.3 |  |  | `stage_share_pct.baseline` |
| Số feature | 4.07 |  |  | `stage_share_pct.features` |
| serving | 1.08 |  |  | `stage_share_pct.serving` |
| raw bus lines | 863,684 | dòng |  | `counts.raw_bus_lines` |
| silver bus rows | 28,403 | dòng |  | `counts.silver_bus_rows` |
| unique bus events | 646,949 | sự kiện |  | `counts.unique_bus_events` |
| days processed | 2 |  |  | `counts.days_processed` |
| baseline rows | 6,987 | dòng |  | `counts.baseline_rows` |
| feature rows | 60,037 | dòng |  | `counts.feature_rows` |

#### `batch-stage-timing.csv`

*Wall-time từng stage (bảng)* — subset 2 ngày / 2 tuyến, workers=2

- Nhóm: `batch-20261129` · Nguồn: collect_batch_stages.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Subset; thời gian phụ thuộc máy

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| seconds | 109.52 | s |  | `stage=silver` |
| share pct | 92.46 | % |  | `stage=silver` |
| seconds | 0.359 | s |  | `stage=baseline` |
| share pct | 0.3 | % |  | `stage=baseline` |
| seconds | 4.819 | s |  | `stage=features` |
| share pct | 4.07 | % |  | `stage=features` |
| seconds | 1.275 | s |  | `stage=serving` |
| share pct | 1.08 | % |  | `stage=serving` |

#### `runtime-local.json`

*Runtime pipeline local (fixture)* — fixture parity 2 tuyến / 2 ngày

- Nhóm: `runtime-local` · Nguồn: collect_runtime.py local
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Quá nhỏ (252 features, 6.987 baseline) — chỉ minh hoạ, không đại diện

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| requested workers | 1 |  |  | `result[0].requested_workers` |
| elapsed s | 4.075376 | s |  | `result[0].elapsed_s` |
| raw files | 4 | tệp |  | `result[0].raw_files` |
| raw bytes | 50,275 | bytes |  | `result[0].raw_bytes` |
| silver | 242 |  |  | `result[0].silver` |
| input bus | 244 |  |  | `result[0].input_bus` |
| unique bus | 242 |  |  | `result[0].unique_bus` |
| baseline | 6,987 |  |  | `result[0].baseline` |
| Số feature | 252 |  |  | `result[0].features` |
| db bytes | 14,229,504 | bytes |  | `result[0].db_bytes` |
| requested workers | 2 |  |  | `result[1].requested_workers` |
| elapsed s | 4.018426 | s |  | `result[1].elapsed_s` |
| raw files | 4 | tệp |  | `result[1].raw_files` |
| raw bytes | 50,275 | bytes |  | `result[1].raw_bytes` |
| silver | 242 |  |  | `result[1].silver` |
| input bus | 244 |  |  | `result[1].input_bus` |
| unique bus | 242 |  |  | `result[1].unique_bus` |
| baseline | 6,987 |  |  | `result[1].baseline` |
| Số feature | 252 |  |  | `result[1].features` |
| db bytes | 14,229,504 | bytes |  | `result[1].db_bytes` |

#### `runtime-online.json`

*Runtime online một chu kỳ* — 1 chu kỳ poller + 3 lần gọi ETA

- Nhóm: `runtime-online` · Nguồn: collect_runtime.py online
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Chỉ 1 chu kỳ và 3 lần gọi; chưa phải phân bố p50/p95

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| busmap ok | 2 |  |  | `result.cycle.busmap_ok` |
| busmap error | 0 |  |  | `result.cycle.busmap_error` |
| candidates | 13 |  |  | `result.cycle.candidates` |
| RECOVERED LIVE | 13 |  |  | `result.cycle.RECOVERED_LIVE` |
| TERMINAL OR DEPOT PARKED | 0 |  |  | `result.cycle.TERMINAL_OR_DEPOT_PARKED` |
| ON CORRIDOR GAP | 0 |  |  | `result.cycle.ON_CORRIDOR_GAP` |
| UPSTREAM ERROR | 0 |  |  | `result.cycle.UPSTREAM_ERROR` |
| skipped circuit | 0 |  |  | `result.cycle.skipped_circuit` |
| duration sec | 2.24 | s |  | `result.cycle.duration_sec` |
| bootstrap s | 0.02758 | s |  | `result.bootstrap_s` |
| batches replayed | 15 |  |  | `result.batches_replayed` |
| busmap route | 2 |  |  | `result.db_batches.busmap_route` |
| timbus hit | 13 |  |  | `result.db_batches.timbus_hit` |
| incidents | 126 |  |  | `result.incidents` |
| station order | 8 |  |  | `result.station_order` |
| direction | 0 |  |  | `result.direction` |
| call | 1 |  | 2 | `result.calls[0].call` |
| duration s | 0.16067 | s | 2 | `result.calls[0].duration_s` |
| count | 2 |  |  | `result.calls[0].count` |
| call | 2 |  | 2 | `result.calls[1].call` |
| duration s | 0.143351 | s | 2 | `result.calls[1].duration_s` |
| count | 2 |  |  | `result.calls[1].count` |
| call | 3 |  | 2 | `result.calls[2].call` |
| duration s | 0.166001 | s | 2 | `result.calls[2].duration_s` |
| count | 2 |  |  | `result.calls[2].count` |

#### `online-latency.csv`

*Độ trễ 96 lần gọi get_station_eta* — 4 tuyến × 2 chiều × 4 trạm × 3 vòng

- Nhóm: `online-latency-20261129` · Nguồn: collect_latency.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Một khoảng ngắn; p99 có gai do làm mới cache upstream

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| latency sec | 3.3563 | s |  | `round=0\|route=32\|direction=0\|station_order=6` |
| approaching count | 2 | mục |  | `round=0\|route=32\|direction=0\|station_order=6` |
| latency sec | 3.2324 | s |  | `round=0\|route=32\|direction=0\|station_order=12` |
| approaching count | 3 | mục |  | `round=0\|route=32\|direction=0\|station_order=12` |
| latency sec | 0.2182 | s |  | `round=0\|route=32\|direction=0\|station_order=18` |
| approaching count | 5 | mục |  | `round=0\|route=32\|direction=0\|station_order=18` |
| latency sec | 0.2144 | s |  | `round=0\|route=32\|direction=0\|station_order=24` |
| approaching count | 7 | mục |  | `round=0\|route=32\|direction=0\|station_order=24` |
| latency sec | 0.1259 | s |  | `round=0\|route=32\|direction=1\|station_order=6` |
| approaching count | 3 | mục |  | `round=0\|route=32\|direction=1\|station_order=6` |
| latency sec | 0.1577 | s |  | `round=0\|route=32\|direction=1\|station_order=13` |
| approaching count | 6 | mục |  | `round=0\|route=32\|direction=1\|station_order=13` |
| latency sec | 0.1581 | s |  | `round=0\|route=32\|direction=1\|station_order=19` |
| approaching count | 7 | mục |  | `round=0\|route=32\|direction=1\|station_order=19` |
| latency sec | 0.1072 | s |  | `round=0\|route=32\|direction=1\|station_order=26` |
| approaching count | 10 | mục |  | `round=0\|route=32\|direction=1\|station_order=26` |
| latency sec | 0.3941 | s |  | `round=0\|route=17\|direction=0\|station_order=8` |
| approaching count | 3 | mục |  | `round=0\|route=17\|direction=0\|station_order=8` |
| latency sec | 0.108 | s |  | `round=0\|route=17\|direction=0\|station_order=16` |
| approaching count | 5 | mục |  | `round=0\|route=17\|direction=0\|station_order=16` |
| latency sec | 0.0716 | s |  | `round=0\|route=17\|direction=0\|station_order=25` |
| approaching count | 6 | mục |  | `round=0\|route=17\|direction=0\|station_order=25` |
| latency sec | 0.1031 | s |  | `round=0\|route=17\|direction=0\|station_order=33` |
| approaching count | 7 | mục |  | `round=0\|route=17\|direction=0\|station_order=33` |
| latency sec | 0.0566 | s |  | `round=0\|route=17\|direction=1\|station_order=8` |
| approaching count | 2 | mục |  | `round=0\|route=17\|direction=1\|station_order=8` |
| latency sec | 0.0769 | s |  | `round=0\|route=17\|direction=1\|station_order=17` |
| approaching count | 3 | mục |  | `round=0\|route=17\|direction=1\|station_order=17` |
| latency sec | 0.0853 | s |  | `round=0\|route=17\|direction=1\|station_order=25` |
| approaching count | 5 | mục |  | `round=0\|route=17\|direction=1\|station_order=25` |
| latency sec | 0.086 | s |  | `round=0\|route=17\|direction=1\|station_order=34` |
| approaching count | 6 | mục |  | `round=0\|route=17\|direction=1\|station_order=34` |
| latency sec | 0.3258 | s |  | `round=0\|route=27\|direction=0\|station_order=8` |
| approaching count | 2 | mục |  | `round=0\|route=27\|direction=0\|station_order=8` |
| latency sec | 0.1429 | s |  | `round=0\|route=27\|direction=0\|station_order=16` |
| approaching count | 3 | mục |  | `round=0\|route=27\|direction=0\|station_order=16` |
| latency sec | 0.1948 | s |  | `round=0\|route=27\|direction=0\|station_order=24` |
| approaching count | 5 | mục |  | `round=0\|route=27\|direction=0\|station_order=24` |
| latency sec | 0.1841 | s |  | `round=0\|route=27\|direction=0\|station_order=32` |
| approaching count | 5 | mục |  | `round=0\|route=27\|direction=0\|station_order=32` |
| latency sec | 0.1404 | s |  | `round=0\|route=27\|direction=1\|station_order=9` |
| approaching count | 1 | mục |  | `round=0\|route=27\|direction=1\|station_order=9` |
| latency sec | 0.1709 | s |  | `round=0\|route=27\|direction=1\|station_order=18` |
| approaching count | 2 | mục |  | `round=0\|route=27\|direction=1\|station_order=18` |
| latency sec | 0.2587 | s |  | `round=0\|route=27\|direction=1\|station_order=27` |
| approaching count | 4 | mục |  | `round=0\|route=27\|direction=1\|station_order=27` |
| latency sec | 0.2094 | s |  | `round=0\|route=27\|direction=1\|station_order=36` |
| approaching count | 6 | mục |  | `round=0\|route=27\|direction=1\|station_order=36` |
| latency sec | 0.1298 | s |  | `round=0\|route=19\|direction=0\|station_order=9` |
| approaching count | 2 | mục |  | `round=0\|route=19\|direction=0\|station_order=9` |
| latency sec | 0.0476 | s |  | `round=0\|route=19\|direction=0\|station_order=19` |
| approaching count | 4 | mục |  | `round=0\|route=19\|direction=0\|station_order=19` |
| latency sec | 0.0484 | s |  | `round=0\|route=19\|direction=0\|station_order=28` |
| approaching count | 4 | mục |  | `round=0\|route=19\|direction=0\|station_order=28` |
| latency sec | 0.0565 | s |  | `round=0\|route=19\|direction=0\|station_order=38` |
| approaching count | 6 | mục |  | `round=0\|route=19\|direction=0\|station_order=38` |
| latency sec | 0.1207 | s |  | `round=0\|route=19\|direction=1\|station_order=8` |
| approaching count | 1 | mục |  | `round=0\|route=19\|direction=1\|station_order=8` |
| latency sec | 0.0372 | s |  | `round=0\|route=19\|direction=1\|station_order=17` |
| approaching count | 3 | mục |  | `round=0\|route=19\|direction=1\|station_order=17` |
| latency sec | 0.0358 | s |  | `round=0\|route=19\|direction=1\|station_order=25` |
| approaching count | 4 | mục |  | `round=0\|route=19\|direction=1\|station_order=25` |
| latency sec | 0.0406 | s |  | `round=0\|route=19\|direction=1\|station_order=34` |
| approaching count | 5 | mục |  | `round=0\|route=19\|direction=1\|station_order=34` |
| latency sec | 0.3826 | s |  | `round=1\|route=32\|direction=0\|station_order=6` |
| approaching count | 1 | mục |  | `round=1\|route=32\|direction=0\|station_order=6` |
| latency sec | 0.1509 | s |  | `round=1\|route=32\|direction=0\|station_order=12` |
| approaching count | 3 | mục |  | `round=1\|route=32\|direction=0\|station_order=12` |
| latency sec | 0.1704 | s |  | `round=1\|route=32\|direction=0\|station_order=18` |
| approaching count | 5 | mục |  | `round=1\|route=32\|direction=0\|station_order=18` |
| latency sec | 0.1923 | s |  | `round=1\|route=32\|direction=0\|station_order=24` |
| approaching count | 7 | mục |  | `round=1\|route=32\|direction=0\|station_order=24` |
| latency sec | 0.0486 | s |  | `round=1\|route=32\|direction=1\|station_order=6` |
| approaching count | 3 | mục |  | `round=1\|route=32\|direction=1\|station_order=6` |
| latency sec | 0.1607 | s |  | `round=1\|route=32\|direction=1\|station_order=13` |
| approaching count | 6 | mục |  | `round=1\|route=32\|direction=1\|station_order=13` |
| latency sec | 0.1671 | s |  | `round=1\|route=32\|direction=1\|station_order=19` |
| approaching count | 7 | mục |  | `round=1\|route=32\|direction=1\|station_order=19` |
| latency sec | 0.2313 | s |  | `round=1\|route=32\|direction=1\|station_order=26` |
| approaching count | 10 | mục |  | `round=1\|route=32\|direction=1\|station_order=26` |
| latency sec | 0.1183 | s |  | `round=1\|route=17\|direction=0\|station_order=8` |
| approaching count | 3 | mục |  | `round=1\|route=17\|direction=0\|station_order=8` |
| latency sec | 0.0661 | s |  | `round=1\|route=17\|direction=0\|station_order=16` |
| approaching count | 5 | mục |  | `round=1\|route=17\|direction=0\|station_order=16` |
| latency sec | 0.0734 | s |  | `round=1\|route=17\|direction=0\|station_order=25` |
| approaching count | 6 | mục |  | `round=1\|route=17\|direction=0\|station_order=25` |
| latency sec | 0.076 | s |  | `round=1\|route=17\|direction=0\|station_order=33` |
| approaching count | 7 | mục |  | `round=1\|route=17\|direction=0\|station_order=33` |
| latency sec | 0.0592 | s |  | `round=1\|route=17\|direction=1\|station_order=8` |
| approaching count | 2 | mục |  | `round=1\|route=17\|direction=1\|station_order=8` |
| latency sec | 0.068 | s |  | `round=1\|route=17\|direction=1\|station_order=17` |
| approaching count | 3 | mục |  | `round=1\|route=17\|direction=1\|station_order=17` |
| latency sec | 0.0843 | s |  | `round=1\|route=17\|direction=1\|station_order=25` |
| approaching count | 5 | mục |  | `round=1\|route=17\|direction=1\|station_order=25` |
| latency sec | 0.094 | s |  | `round=1\|route=17\|direction=1\|station_order=34` |
| approaching count | 6 | mục |  | `round=1\|route=17\|direction=1\|station_order=34` |
| latency sec | 0.106 | s |  | `round=1\|route=27\|direction=0\|station_order=8` |
| approaching count | 2 | mục |  | `round=1\|route=27\|direction=0\|station_order=8` |
| latency sec | 0.1484 | s |  | `round=1\|route=27\|direction=0\|station_order=16` |
| approaching count | 3 | mục |  | `round=1\|route=27\|direction=0\|station_order=16` |
| latency sec | 0.3096 | s |  | `round=1\|route=27\|direction=0\|station_order=24` |
| approaching count | 5 | mục |  | `round=1\|route=27\|direction=0\|station_order=24` |
| latency sec | 0.1673 | s |  | `round=1\|route=27\|direction=0\|station_order=32` |
| approaching count | 5 | mục |  | `round=1\|route=27\|direction=0\|station_order=32` |
| latency sec | 0.1498 | s |  | `round=1\|route=27\|direction=1\|station_order=9` |
| approaching count | 1 | mục |  | `round=1\|route=27\|direction=1\|station_order=9` |
| latency sec | 0.1548 | s |  | `round=1\|route=27\|direction=1\|station_order=18` |
| approaching count | 2 | mục |  | `round=1\|route=27\|direction=1\|station_order=18` |
| latency sec | 0.1956 | s |  | `round=1\|route=27\|direction=1\|station_order=27` |
| approaching count | 4 | mục |  | `round=1\|route=27\|direction=1\|station_order=27` |
| latency sec | 0.1876 | s |  | `round=1\|route=27\|direction=1\|station_order=36` |
| approaching count | 6 | mục |  | `round=1\|route=27\|direction=1\|station_order=36` |
| latency sec | 0.0176 | s |  | `round=1\|route=19\|direction=0\|station_order=9` |
| approaching count | 2 | mục |  | `round=1\|route=19\|direction=0\|station_order=9` |
| latency sec | 0.0417 | s |  | `round=1\|route=19\|direction=0\|station_order=19` |
| approaching count | 4 | mục |  | `round=1\|route=19\|direction=0\|station_order=19` |
| latency sec | 0.0489 | s |  | `round=1\|route=19\|direction=0\|station_order=28` |
| approaching count | 4 | mục |  | `round=1\|route=19\|direction=0\|station_order=28` |
| latency sec | 0.0612 | s |  | `round=1\|route=19\|direction=0\|station_order=38` |
| approaching count | 6 | mục |  | `round=1\|route=19\|direction=0\|station_order=38` |
| latency sec | 0.0084 | s |  | `round=1\|route=19\|direction=1\|station_order=8` |
| approaching count | 1 | mục |  | `round=1\|route=19\|direction=1\|station_order=8` |
| latency sec | 0.0236 | s |  | `round=1\|route=19\|direction=1\|station_order=17` |
| approaching count | 3 | mục |  | `round=1\|route=19\|direction=1\|station_order=17` |
| latency sec | 0.0269 | s |  | `round=1\|route=19\|direction=1\|station_order=25` |
| approaching count | 4 | mục |  | `round=1\|route=19\|direction=1\|station_order=25` |
| latency sec | 0.0348 | s |  | `round=1\|route=19\|direction=1\|station_order=34` |
| approaching count | 5 | mục |  | `round=1\|route=19\|direction=1\|station_order=34` |
| latency sec | 0.1162 | s |  | `round=2\|route=32\|direction=0\|station_order=6` |
| approaching count | 1 | mục |  | `round=2\|route=32\|direction=0\|station_order=6` |
| latency sec | 0.1572 | s |  | `round=2\|route=32\|direction=0\|station_order=12` |
| approaching count | 3 | mục |  | `round=2\|route=32\|direction=0\|station_order=12` |
| latency sec | 0.1882 | s |  | `round=2\|route=32\|direction=0\|station_order=18` |
| approaching count | 5 | mục |  | `round=2\|route=32\|direction=0\|station_order=18` |
| latency sec | 0.2121 | s |  | `round=2\|route=32\|direction=0\|station_order=24` |
| approaching count | 7 | mục |  | `round=2\|route=32\|direction=0\|station_order=24` |
| latency sec | 0.1417 | s |  | `round=2\|route=32\|direction=1\|station_order=6` |
| approaching count | 3 | mục |  | `round=2\|route=32\|direction=1\|station_order=6` |
| latency sec | 0.3044 | s |  | `round=2\|route=32\|direction=1\|station_order=13` |
| approaching count | 6 | mục |  | `round=2\|route=32\|direction=1\|station_order=13` |
| latency sec | 0.0783 | s |  | `round=2\|route=32\|direction=1\|station_order=19` |
| approaching count | 7 | mục |  | `round=2\|route=32\|direction=1\|station_order=19` |
| latency sec | 0.2133 | s |  | `round=2\|route=32\|direction=1\|station_order=26` |
| approaching count | 10 | mục |  | `round=2\|route=32\|direction=1\|station_order=26` |
| latency sec | 0.2726 | s |  | `round=2\|route=17\|direction=0\|station_order=8` |
| approaching count | 3 | mục |  | `round=2\|route=17\|direction=0\|station_order=8` |
| latency sec | 0.177 | s |  | `round=2\|route=17\|direction=0\|station_order=16` |
| approaching count | 5 | mục |  | `round=2\|route=17\|direction=0\|station_order=16` |
| latency sec | 0.0693 | s |  | `round=2\|route=17\|direction=0\|station_order=25` |
| approaching count | 6 | mục |  | `round=2\|route=17\|direction=0\|station_order=25` |
| latency sec | 0.0832 | s |  | `round=2\|route=17\|direction=0\|station_order=33` |
| approaching count | 7 | mục |  | `round=2\|route=17\|direction=0\|station_order=33` |
| latency sec | 0.0697 | s |  | `round=2\|route=17\|direction=1\|station_order=8` |
| approaching count | 2 | mục |  | `round=2\|route=17\|direction=1\|station_order=8` |
| latency sec | 0.0729 | s |  | `round=2\|route=17\|direction=1\|station_order=17` |
| approaching count | 3 | mục |  | `round=2\|route=17\|direction=1\|station_order=17` |
| latency sec | 0.0728 | s |  | `round=2\|route=17\|direction=1\|station_order=25` |
| approaching count | 5 | mục |  | `round=2\|route=17\|direction=1\|station_order=25` |
| latency sec | 0.1079 | s |  | `round=2\|route=17\|direction=1\|station_order=34` |
| approaching count | 6 | mục |  | `round=2\|route=17\|direction=1\|station_order=34` |
| latency sec | 0.3319 | s |  | `round=2\|route=27\|direction=0\|station_order=8` |
| approaching count | 2 | mục |  | `round=2\|route=27\|direction=0\|station_order=8` |
| latency sec | 0.1646 | s |  | `round=2\|route=27\|direction=0\|station_order=16` |
| approaching count | 3 | mục |  | `round=2\|route=27\|direction=0\|station_order=16` |
| latency sec | 0.1585 | s |  | `round=2\|route=27\|direction=0\|station_order=24` |
| approaching count | 5 | mục |  | `round=2\|route=27\|direction=0\|station_order=24` |
| latency sec | 0.1928 | s |  | `round=2\|route=27\|direction=0\|station_order=32` |
| approaching count | 5 | mục |  | `round=2\|route=27\|direction=0\|station_order=32` |
| latency sec | 0.1507 | s |  | `round=2\|route=27\|direction=1\|station_order=9` |
| approaching count | 1 | mục |  | `round=2\|route=27\|direction=1\|station_order=9` |
| latency sec | 0.175 | s |  | `round=2\|route=27\|direction=1\|station_order=18` |
| approaching count | 2 | mục |  | `round=2\|route=27\|direction=1\|station_order=18` |
| latency sec | 0.1907 | s |  | `round=2\|route=27\|direction=1\|station_order=27` |
| approaching count | 4 | mục |  | `round=2\|route=27\|direction=1\|station_order=27` |
| latency sec | 0.1829 | s |  | `round=2\|route=27\|direction=1\|station_order=36` |
| approaching count | 6 | mục |  | `round=2\|route=27\|direction=1\|station_order=36` |
| latency sec | 0.1236 | s |  | `round=2\|route=19\|direction=0\|station_order=9` |
| approaching count | 2 | mục |  | `round=2\|route=19\|direction=0\|station_order=9` |
| latency sec | 0.0433 | s |  | `round=2\|route=19\|direction=0\|station_order=19` |
| approaching count | 4 | mục |  | `round=2\|route=19\|direction=0\|station_order=19` |
| latency sec | 0.0441 | s |  | `round=2\|route=19\|direction=0\|station_order=28` |
| approaching count | 4 | mục |  | `round=2\|route=19\|direction=0\|station_order=28` |
| latency sec | 0.0621 | s |  | `round=2\|route=19\|direction=0\|station_order=38` |
| approaching count | 6 | mục |  | `round=2\|route=19\|direction=0\|station_order=38` |
| latency sec | 0.1558 | s |  | `round=2\|route=19\|direction=1\|station_order=8` |
| approaching count | 1 | mục |  | `round=2\|route=19\|direction=1\|station_order=8` |
| latency sec | 0.0301 | s |  | `round=2\|route=19\|direction=1\|station_order=17` |
| approaching count | 3 | mục |  | `round=2\|route=19\|direction=1\|station_order=17` |
| latency sec | 0.0267 | s |  | `round=2\|route=19\|direction=1\|station_order=25` |
| approaching count | 4 | mục |  | `round=2\|route=19\|direction=1\|station_order=25` |
| latency sec | 0.0348 | s |  | `round=2\|route=19\|direction=1\|station_order=34` |
| approaching count | 5 | mục |  | `round=2\|route=19\|direction=1\|station_order=34` |

#### `online-latency-summary.json`

*Phân bố độ trễ gọi ETA* — 96 lần gọi thật

- Nhóm: `online-latency-20261129` · Nguồn: collect_latency.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Một khoảng ngắn; p99 có gai do làm mới cache upstream

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| calls | 96 |  |  | `calls` |
| ok calls | 96 | lần | 96 | `ok_calls` |
| p50 sec | 0.1247 | s | 96 | `p50_sec` |
| p90 sec | 0.245 | s | 96 | `p90_sec` |
| p95 sec | 0.3273 | s | 96 | `p95_sec` |
| p99 sec | 3.2386 | s | 96 | `p99_sec` |
| mean sec | 0.1971 | s | 96 | `mean_sec` |
| max sec | 3.3563 | s | 96 | `max_sec` |
| calls | 192 |  |  | `by_route.17.calls` |
| p50 sec | 0.08 | s | 192 | `by_route.17.p50_sec` |
| calls | 192 |  |  | `by_route.19.calls` |
| p50 sec | 0.0425 | s | 192 | `by_route.19.p50_sec` |
| calls | 192 |  |  | `by_route.27.calls` |
| p50 sec | 0.1789 | s | 192 | `by_route.27.p50_sec` |
| calls | 192 |  |  | `by_route.32.calls` |
| p50 sec | 0.1688 | s | 192 | `by_route.32.p50_sec` |

#### `speed-coverage.csv`

*Độ phủ nền Speed Layer theo tuyến* — phiên warm 29/11 11:51–12:52

- Nhóm: `speed-20261129` · Nguồn: collect_realtime.py (speed_view.db)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Chỉ ~1 giờ warm; là chu kỳ nền, không phải ETA trả người dùng

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số lô | 160 | lô |  | `route_id=1` |
| directions | 2 |  |  | `route_id=1` |
| vehicles observed | 1,022 |  |  | `route_id=1` |
| distinct plates | 14 | biển |  | `route_id=1` |
| vehicles per batch | 6.39 |  |  | `route_id=1` |
| Lượt trúng TimBus | 400 | lần |  | `route_id=1` |
| ping age n | 1,022 |  |  | `route_id=1` |
| ping age p50 s | 46.9 | s |  | `route_id=1` |
| ping age p90 s | 84 | s |  | `route_id=1` |
| speed p50 kmh | 10 | km/h |  | `route_id=1` |
| speed p90 kmh | 27 | km/h |  | `route_id=1` |
| speed mean kmh | 11.97 | km/h |  | `route_id=1` |
| Số lô | 160 | lô |  | `route_id=2` |
| directions | 2 |  |  | `route_id=2` |
| vehicles observed | 1,037 |  |  | `route_id=2` |
| distinct plates | 14 | biển |  | `route_id=2` |
| vehicles per batch | 6.48 |  |  | `route_id=2` |
| Lượt trúng TimBus | 402 | lần |  | `route_id=2` |
| ping age n | 1,037 |  |  | `route_id=2` |
| ping age p50 s | 47.4 | s |  | `route_id=2` |
| ping age p90 s | 83.4 | s |  | `route_id=2` |
| speed p50 kmh | 10 | km/h |  | `route_id=2` |
| speed p90 kmh | 29 | km/h |  | `route_id=2` |
| speed mean kmh | 13.01 | km/h |  | `route_id=2` |
| Số lô | 157 | lô |  | `route_id=5` |
| directions | 2 |  |  | `route_id=5` |
| vehicles observed | 497 |  |  | `route_id=5` |
| distinct plates | 10 | biển |  | `route_id=5` |
| vehicles per batch | 3.17 |  |  | `route_id=5` |
| Lượt trúng TimBus | 179 | lần |  | `route_id=5` |
| ping age n | 497 |  |  | `route_id=5` |
| ping age p50 s | 48.6 | s |  | `route_id=5` |
| ping age p90 s | 84.7 | s |  | `route_id=5` |
| speed p50 kmh | 20 | km/h |  | `route_id=5` |
| speed p90 kmh | 33.4 | km/h |  | `route_id=5` |
| speed mean kmh | 19.07 | km/h |  | `route_id=5` |
| Số lô | 160 | lô |  | `route_id=7` |
| directions | 2 |  |  | `route_id=7` |
| vehicles observed | 868 |  |  | `route_id=7` |
| distinct plates | 12 | biển |  | `route_id=7` |
| vehicles per batch | 5.42 |  |  | `route_id=7` |
| Lượt trúng TimBus | 323 | lần |  | `route_id=7` |
| ping age n | 868 |  |  | `route_id=7` |
| ping age p50 s | 52.2 | s |  | `route_id=7` |
| ping age p90 s | 96.6 | s |  | `route_id=7` |
| speed p50 kmh | 20 | km/h |  | `route_id=7` |
| speed p90 kmh | 48 | km/h |  | `route_id=7` |
| speed mean kmh | 22.01 | km/h |  | `route_id=7` |
| Số lô | 160 | lô |  | `route_id=8` |
| directions | 2 |  |  | `route_id=8` |
| vehicles observed | 848 |  |  | `route_id=8` |
| distinct plates | 11 | biển |  | `route_id=8` |
| vehicles per batch | 5.3 |  |  | `route_id=8` |
| Lượt trúng TimBus | 0 | lần |  | `route_id=8` |
| ping age n | 848 |  |  | `route_id=8` |
| ping age p50 s | 48.4 | s |  | `route_id=8` |
| ping age p90 s | 77.4 | s |  | `route_id=8` |
| speed p50 kmh | 16 | km/h |  | `route_id=8` |
| speed p90 kmh | 38 | km/h |  | `route_id=8` |
| speed mean kmh | 17.01 | km/h |  | `route_id=8` |
| Số lô | 159 | lô |  | `route_id=11` |
| directions | 2 |  |  | `route_id=11` |
| vehicles observed | 714 |  |  | `route_id=11` |
| distinct plates | 11 | biển |  | `route_id=11` |
| vehicles per batch | 4.49 |  |  | `route_id=11` |
| Lượt trúng TimBus | 243 | lần |  | `route_id=11` |
| ping age n | 714 |  |  | `route_id=11` |
| ping age p50 s | 48.2 | s |  | `route_id=11` |
| ping age p90 s | 92.7 | s |  | `route_id=11` |
| speed p50 kmh | 16 | km/h |  | `route_id=11` |
| speed p90 kmh | 39 | km/h |  | `route_id=11` |
| speed mean kmh | 18.83 | km/h |  | `route_id=11` |
| Số lô | 160 | lô |  | `route_id=13` |
| directions | 2 |  |  | `route_id=13` |
| vehicles observed | 511 |  |  | `route_id=13` |
| distinct plates | 7 | biển |  | `route_id=13` |
| vehicles per batch | 3.19 |  |  | `route_id=13` |
| Lượt trúng TimBus | 194 | lần |  | `route_id=13` |
| ping age n | 511 |  |  | `route_id=13` |
| ping age p50 s | 46.6 | s |  | `route_id=13` |
| ping age p90 s | 79.5 | s |  | `route_id=13` |
| speed p50 kmh | 14 | km/h |  | `route_id=13` |
| speed p90 kmh | 27 | km/h |  | `route_id=13` |
| speed mean kmh | 14.18 | km/h |  | `route_id=13` |
| Số lô | 160 | lô |  | `route_id=17` |
| directions | 2 |  |  | `route_id=17` |
| vehicles observed | 1,497 |  |  | `route_id=17` |
| distinct plates | 23 | biển |  | `route_id=17` |
| vehicles per batch | 9.36 |  |  | `route_id=17` |
| Lượt trúng TimBus | 556 | lần |  | `route_id=17` |
| ping age n | 1,497 |  |  | `route_id=17` |
| ping age p50 s | 48.5 | s |  | `route_id=17` |
| ping age p90 s | 86.2 | s |  | `route_id=17` |
| speed p50 kmh | 18 | km/h |  | `route_id=17` |
| speed p90 kmh | 44 | km/h |  | `route_id=17` |
| speed mean kmh | 20.11 | km/h |  | `route_id=17` |
| Số lô | 160 | lô |  | `route_id=19` |
| directions | 2 |  |  | `route_id=19` |
| vehicles observed | 1,254 |  |  | `route_id=19` |
| distinct plates | 16 | biển |  | `route_id=19` |
| vehicles per batch | 7.84 |  |  | `route_id=19` |
| Lượt trúng TimBus | 0 | lần |  | `route_id=19` |
| ping age n | 1,254 |  |  | `route_id=19` |
| ping age p50 s | 49.4 | s |  | `route_id=19` |
| ping age p90 s | 81.4 | s |  | `route_id=19` |
| speed p50 kmh | 16 | km/h |  | `route_id=19` |
| speed p90 kmh | 39 | km/h |  | `route_id=19` |
| speed mean kmh | 16.63 | km/h |  | `route_id=19` |
| Số lô | 160 | lô |  | `route_id=21` |
| directions | 2 |  |  | `route_id=21` |
| vehicles observed | 842 |  |  | `route_id=21` |
| distinct plates | 11 | biển |  | `route_id=21` |
| vehicles per batch | 5.26 |  |  | `route_id=21` |
| Lượt trúng TimBus | 0 | lần |  | `route_id=21` |
| ping age n | 842 |  |  | `route_id=21` |
| ping age p50 s | 49.4 | s |  | `route_id=21` |
| ping age p90 s | 83.4 | s |  | `route_id=21` |
| speed p50 kmh | 16 | km/h |  | `route_id=21` |
| speed p90 kmh | 33 | km/h |  | `route_id=21` |
| speed mean kmh | 15.47 | km/h |  | `route_id=21` |
| Số lô | 159 | lô |  | `route_id=22` |
| directions | 2 |  |  | `route_id=22` |
| vehicles observed | 1,283 |  |  | `route_id=22` |
| distinct plates | 18 | biển |  | `route_id=22` |
| vehicles per batch | 8.07 |  |  | `route_id=22` |
| Lượt trúng TimBus | 438 | lần |  | `route_id=22` |
| ping age n | 1,283 |  |  | `route_id=22` |
| ping age p50 s | 48.4 | s |  | `route_id=22` |
| ping age p90 s | 87.1 | s |  | `route_id=22` |
| speed p50 kmh | 11 | km/h |  | `route_id=22` |
| speed p90 kmh | 32 | km/h |  | `route_id=22` |
| speed mean kmh | 14.24 | km/h |  | `route_id=22` |
| Số lô | 160 | lô |  | `route_id=27` |
| directions | 2 |  |  | `route_id=27` |
| vehicles observed | 1,172 |  |  | `route_id=27` |
| distinct plates | 16 | biển |  | `route_id=27` |
| vehicles per batch | 7.33 |  |  | `route_id=27` |
| Lượt trúng TimBus | 477 | lần |  | `route_id=27` |
| ping age n | 1,172 |  |  | `route_id=27` |
| ping age p50 s | 49.2 | s |  | `route_id=27` |
| ping age p90 s | 85.5 | s |  | `route_id=27` |
| speed p50 kmh | 12.5 | km/h |  | `route_id=27` |
| speed p90 kmh | 34 | km/h |  | `route_id=27` |
| speed mean kmh | 16.16 | km/h |  | `route_id=27` |
| Số lô | 160 | lô |  | `route_id=28` |
| directions | 2 |  |  | `route_id=28` |
| vehicles observed | 795 |  |  | `route_id=28` |
| distinct plates | 12 | biển |  | `route_id=28` |
| vehicles per batch | 4.97 |  |  | `route_id=28` |
| Lượt trúng TimBus | 305 | lần |  | `route_id=28` |
| ping age n | 795 |  |  | `route_id=28` |
| ping age p50 s | 48.6 | s |  | `route_id=28` |
| ping age p90 s | 85 | s |  | `route_id=28` |
| speed p50 kmh | 16 | km/h |  | `route_id=28` |
| speed p90 kmh | 36 | km/h |  | `route_id=28` |
| speed mean kmh | 17.52 | km/h |  | `route_id=28` |
| Số lô | 160 | lô |  | `route_id=32` |
| directions | 2 |  |  | `route_id=32` |
| vehicles observed | 1,486 |  |  | `route_id=32` |
| distinct plates | 20 | biển |  | `route_id=32` |
| vehicles per batch | 9.29 |  |  | `route_id=32` |
| Lượt trúng TimBus | 579 | lần |  | `route_id=32` |
| ping age n | 1,486 |  |  | `route_id=32` |
| ping age p50 s | 46.6 | s |  | `route_id=32` |
| ping age p90 s | 84 | s |  | `route_id=32` |
| speed p50 kmh | 11 | km/h |  | `route_id=32` |
| speed p90 kmh | 33 | km/h |  | `route_id=32` |
| speed mean kmh | 14.86 | km/h |  | `route_id=32` |
| Số lô | 160 | lô |  | `route_id=34` |
| directions | 2 |  |  | `route_id=34` |
| vehicles observed | 1,102 |  |  | `route_id=34` |
| distinct plates | 15 | biển |  | `route_id=34` |
| vehicles per batch | 6.89 |  |  | `route_id=34` |
| Lượt trúng TimBus | 385 | lần |  | `route_id=34` |
| ping age n | 1,102 |  |  | `route_id=34` |
| ping age p50 s | 47.4 | s |  | `route_id=34` |
| ping age p90 s | 88.9 | s |  | `route_id=34` |
| speed p50 kmh | 16 | km/h |  | `route_id=34` |
| speed p90 kmh | 31.9 | km/h |  | `route_id=34` |
| speed mean kmh | 16.16 | km/h |  | `route_id=34` |
| Số lô | 160 | lô |  | `route_id=35` |
| directions | 2 |  |  | `route_id=35` |
| vehicles observed | 587 |  |  | `route_id=35` |
| distinct plates | 8 | biển |  | `route_id=35` |
| vehicles per batch | 3.67 |  |  | `route_id=35` |
| Lượt trúng TimBus | 224 | lần |  | `route_id=35` |
| ping age n | 587 |  |  | `route_id=35` |
| ping age p50 s | 50.1 | s |  | `route_id=35` |
| ping age p90 s | 85.6 | s |  | `route_id=35` |
| speed p50 kmh | 11 | km/h |  | `route_id=35` |
| speed p90 kmh | 31 | km/h |  | `route_id=35` |
| speed mean kmh | 14.29 | km/h |  | `route_id=35` |
| Số lô | 160 | lô |  | `route_id=37` |
| directions | 2 |  |  | `route_id=37` |
| vehicles observed | 988 |  |  | `route_id=37` |
| distinct plates | 15 | biển |  | `route_id=37` |
| vehicles per batch | 6.17 |  |  | `route_id=37` |
| Lượt trúng TimBus | 0 | lần |  | `route_id=37` |
| ping age n | 988 |  |  | `route_id=37` |
| ping age p50 s | 47.1 | s |  | `route_id=37` |

*… còn 364 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `speed-cycles.csv`

*Chu kỳ Speed Layer* — phiên warm 29/11

- Nhóm: `speed-20261129` · Nguồn: collect_realtime.py (speed_view.db)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Chỉ ~1 giờ warm

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| routes polled | 47 |  |  | `cycle_index=1` |
| Số lô | 94 | lô |  | `cycle_index=1` |
| Số xe | 525 | xe |  | `cycle_index=1` |
| Lượt trúng TimBus | 63 | lần |  | `cycle_index=1` |
| routes polled | 47 |  |  | `cycle_index=2` |
| Số lô | 94 | lô |  | `cycle_index=2` |
| Số xe | 535 | xe |  | `cycle_index=2` |
| Lượt trúng TimBus | 49 | lần |  | `cycle_index=2` |
| seconds since prev | 45.004613 |  |  | `cycle_index=2` |
| routes polled | 47 |  |  | `cycle_index=3` |
| Số lô | 93 | lô |  | `cycle_index=3` |
| Số xe | 536 | xe |  | `cycle_index=3` |
| Lượt trúng TimBus | 5 | lần |  | `cycle_index=3` |
| seconds since prev | 44.998441 |  |  | `cycle_index=3` |
| routes polled | 47 |  |  | `cycle_index=4` |
| Số lô | 93 | lô |  | `cycle_index=4` |
| Số xe | 538 | xe |  | `cycle_index=4` |
| Lượt trúng TimBus | 16 | lần |  | `cycle_index=4` |
| seconds since prev | 45.015211 |  |  | `cycle_index=4` |
| routes polled | 47 |  |  | `cycle_index=5` |
| Số lô | 93 | lô |  | `cycle_index=5` |
| Số xe | 531 | xe |  | `cycle_index=5` |
| Lượt trúng TimBus | 23 | lần |  | `cycle_index=5` |
| seconds since prev | 45.010639 |  |  | `cycle_index=5` |
| routes polled | 47 |  |  | `cycle_index=6` |
| Số lô | 93 | lô |  | `cycle_index=6` |
| Số xe | 530 | xe |  | `cycle_index=6` |
| Lượt trúng TimBus | 47 | lần |  | `cycle_index=6` |
| seconds since prev | 45.002128 |  |  | `cycle_index=6` |
| routes polled | 47 |  |  | `cycle_index=7` |
| Số lô | 93 | lô |  | `cycle_index=7` |
| Số xe | 527 | xe |  | `cycle_index=7` |
| Lượt trúng TimBus | 8 | lần |  | `cycle_index=7` |
| seconds since prev | 45.000513 |  |  | `cycle_index=7` |
| routes polled | 47 |  |  | `cycle_index=8` |
| Số lô | 93 | lô |  | `cycle_index=8` |
| Số xe | 529 | xe |  | `cycle_index=8` |
| Lượt trúng TimBus | 192 | lần |  | `cycle_index=8` |
| seconds since prev | 45.001045 |  |  | `cycle_index=8` |
| routes polled | 47 |  |  | `cycle_index=9` |
| Số lô | 93 | lô |  | `cycle_index=9` |
| Số xe | 459 | xe |  | `cycle_index=9` |
| Lượt trúng TimBus | 83 | lần |  | `cycle_index=9` |
| seconds since prev | 45.006471 |  |  | `cycle_index=9` |
| routes polled | 47 |  |  | `cycle_index=10` |
| Số lô | 94 | lô |  | `cycle_index=10` |
| Số xe | 536 | xe |  | `cycle_index=10` |
| Lượt trúng TimBus | 197 | lần |  | `cycle_index=10` |
| seconds since prev | 45.0076 |  |  | `cycle_index=10` |
| routes polled | 47 |  |  | `cycle_index=11` |
| Số lô | 94 | lô |  | `cycle_index=11` |
| Số xe | 532 | xe |  | `cycle_index=11` |
| Lượt trúng TimBus | 65 | lần |  | `cycle_index=11` |
| seconds since prev | 44.999002 |  |  | `cycle_index=11` |
| routes polled | 47 |  |  | `cycle_index=12` |
| Số lô | 94 | lô |  | `cycle_index=12` |
| Số xe | 535 | xe |  | `cycle_index=12` |
| Lượt trúng TimBus | 127 | lần |  | `cycle_index=12` |
| seconds since prev | 45.003241 |  |  | `cycle_index=12` |
| routes polled | 47 |  |  | `cycle_index=13` |
| Số lô | 94 | lô |  | `cycle_index=13` |
| Số xe | 529 | xe |  | `cycle_index=13` |
| Lượt trúng TimBus | 115 | lần |  | `cycle_index=13` |
| seconds since prev | 45.008331 |  |  | `cycle_index=13` |
| routes polled | 47 |  |  | `cycle_index=14` |
| Số lô | 94 | lô |  | `cycle_index=14` |
| Số xe | 533 | xe |  | `cycle_index=14` |
| Lượt trúng TimBus | 152 | lần |  | `cycle_index=14` |
| seconds since prev | 45.005205 |  |  | `cycle_index=14` |
| routes polled | 47 |  |  | `cycle_index=15` |
| Số lô | 94 | lô |  | `cycle_index=15` |
| Số xe | 473 | xe |  | `cycle_index=15` |
| Lượt trúng TimBus | 67 | lần |  | `cycle_index=15` |
| seconds since prev | 45.007488 |  |  | `cycle_index=15` |
| routes polled | 47 |  |  | `cycle_index=16` |
| Số lô | 94 | lô |  | `cycle_index=16` |
| Số xe | 544 | xe |  | `cycle_index=16` |
| Lượt trúng TimBus | 132 | lần |  | `cycle_index=16` |
| seconds since prev | 45.013933 |  |  | `cycle_index=16` |
| routes polled | 47 |  |  | `cycle_index=17` |
| Số lô | 94 | lô |  | `cycle_index=17` |
| Số xe | 523 | xe |  | `cycle_index=17` |
| Lượt trúng TimBus | 12 | lần |  | `cycle_index=17` |
| seconds since prev | 44.999311 |  |  | `cycle_index=17` |
| routes polled | 47 |  |  | `cycle_index=18` |
| Số lô | 94 | lô |  | `cycle_index=18` |
| Số xe | 535 | xe |  | `cycle_index=18` |
| Lượt trúng TimBus | 21 | lần |  | `cycle_index=18` |
| seconds since prev | 45.009984 |  |  | `cycle_index=18` |
| routes polled | 47 |  |  | `cycle_index=19` |
| Số lô | 94 | lô |  | `cycle_index=19` |
| Số xe | 548 | xe |  | `cycle_index=19` |
| Lượt trúng TimBus | 72 | lần |  | `cycle_index=19` |
| seconds since prev | 45.007823 |  |  | `cycle_index=19` |
| routes polled | 47 |  |  | `cycle_index=20` |
| Số lô | 94 | lô |  | `cycle_index=20` |
| Số xe | 534 | xe |  | `cycle_index=20` |
| Lượt trúng TimBus | 128 | lần |  | `cycle_index=20` |
| seconds since prev | 45.01027 |  |  | `cycle_index=20` |
| routes polled | 47 |  |  | `cycle_index=21` |
| Số lô | 94 | lô |  | `cycle_index=21` |
| Số xe | 546 | xe |  | `cycle_index=21` |
| Lượt trúng TimBus | 153 | lần |  | `cycle_index=21` |
| seconds since prev | 45.000372 |  |  | `cycle_index=21` |
| routes polled | 47 |  |  | `cycle_index=22` |
| Số lô | 94 | lô |  | `cycle_index=22` |
| Số xe | 545 | xe |  | `cycle_index=22` |
| Lượt trúng TimBus | 101 | lần |  | `cycle_index=22` |
| seconds since prev | 45.009531 |  |  | `cycle_index=22` |
| routes polled | 47 |  |  | `cycle_index=23` |
| Số lô | 94 | lô |  | `cycle_index=23` |
| Số xe | 538 | xe |  | `cycle_index=23` |
| Lượt trúng TimBus | 77 | lần |  | `cycle_index=23` |
| seconds since prev | 45.002556 |  |  | `cycle_index=23` |
| routes polled | 47 |  |  | `cycle_index=24` |
| Số lô | 94 | lô |  | `cycle_index=24` |
| Số xe | 540 | xe |  | `cycle_index=24` |
| Lượt trúng TimBus | 144 | lần |  | `cycle_index=24` |
| seconds since prev | 45.000692 |  |  | `cycle_index=24` |
| routes polled | 47 |  |  | `cycle_index=25` |
| Số lô | 94 | lô |  | `cycle_index=25` |
| Số xe | 537 | xe |  | `cycle_index=25` |
| Lượt trúng TimBus | 122 | lần |  | `cycle_index=25` |
| seconds since prev | 45.003611 |  |  | `cycle_index=25` |
| routes polled | 43 |  |  | `cycle_index=26` |
| Số lô | 86 | lô |  | `cycle_index=26` |
| Số xe | 491 | xe |  | `cycle_index=26` |
| Lượt trúng TimBus | 121 | lần |  | `cycle_index=26` |
| seconds since prev | 45.00955 |  |  | `cycle_index=26` |
| routes polled | 47 |  |  | `cycle_index=27` |
| Số lô | 94 | lô |  | `cycle_index=27` |
| Số xe | 531 | xe |  | `cycle_index=27` |
| Lượt trúng TimBus | 119 | lần |  | `cycle_index=27` |
| seconds since prev | 45.00672 |  |  | `cycle_index=27` |
| routes polled | 47 |  |  | `cycle_index=28` |
| Số lô | 94 | lô |  | `cycle_index=28` |
| Số xe | 529 | xe |  | `cycle_index=28` |
| Lượt trúng TimBus | 88 | lần |  | `cycle_index=28` |
| seconds since prev | 44.997845 |  |  | `cycle_index=28` |
| routes polled | 47 |  |  | `cycle_index=29` |
| Số lô | 94 | lô |  | `cycle_index=29` |
| Số xe | 525 | xe |  | `cycle_index=29` |
| Lượt trúng TimBus | 123 | lần |  | `cycle_index=29` |
| seconds since prev | 45.005144 |  |  | `cycle_index=29` |
| routes polled | 47 |  |  | `cycle_index=30` |
| Số lô | 93 | lô |  | `cycle_index=30` |
| Số xe | 524 | xe |  | `cycle_index=30` |
| Lượt trúng TimBus | 103 | lần |  | `cycle_index=30` |
| seconds since prev | 45.011581 |  |  | `cycle_index=30` |
| routes polled | 47 |  |  | `cycle_index=31` |
| Số lô | 93 | lô |  | `cycle_index=31` |
| Số xe | 519 | xe |  | `cycle_index=31` |
| Lượt trúng TimBus | 134 | lần |  | `cycle_index=31` |
| seconds since prev | 45.005583 |  |  | `cycle_index=31` |
| routes polled | 47 |  |  | `cycle_index=32` |
| Số lô | 94 | lô |  | `cycle_index=32` |
| Số xe | 467 | xe |  | `cycle_index=32` |
| Lượt trúng TimBus | 68 | lần |  | `cycle_index=32` |
| seconds since prev | 45.014231 |  |  | `cycle_index=32` |
| routes polled | 47 |  |  | `cycle_index=33` |
| Số lô | 94 | lô |  | `cycle_index=33` |
| Số xe | 528 | xe |  | `cycle_index=33` |
| Lượt trúng TimBus | 83 | lần |  | `cycle_index=33` |
| seconds since prev | 45.002774 |  |  | `cycle_index=33` |
| routes polled | 47 |  |  | `cycle_index=34` |
| Số lô | 93 | lô |  | `cycle_index=34` |
| Số xe | 525 | xe |  | `cycle_index=34` |
| Lượt trúng TimBus | 35 | lần |  | `cycle_index=34` |
| seconds since prev | 45.003259 |  |  | `cycle_index=34` |
| routes polled | 47 |  |  | `cycle_index=35` |
| Số lô | 93 | lô |  | `cycle_index=35` |
| Số xe | 528 | xe |  | `cycle_index=35` |
| Lượt trúng TimBus | 11 | lần |  | `cycle_index=35` |
| seconds since prev | 45.002342 |  |  | `cycle_index=35` |
| routes polled | 47 |  |  | `cycle_index=36` |
| Số lô | 94 | lô |  | `cycle_index=36` |
| Số xe | 530 | xe |  | `cycle_index=36` |
| Lượt trúng TimBus | 96 | lần |  | `cycle_index=36` |
| seconds since prev | 45.008159 |  |  | `cycle_index=36` |
| routes polled | 47 |  |  | `cycle_index=37` |
| Số lô | 94 | lô |  | `cycle_index=37` |
| Số xe | 526 | xe |  | `cycle_index=37` |
| Lượt trúng TimBus | 12 | lần |  | `cycle_index=37` |
| seconds since prev | 45.004207 |  |  | `cycle_index=37` |
| routes polled | 47 |  |  | `cycle_index=38` |
| Số lô | 94 | lô |  | `cycle_index=38` |
| Số xe | 536 | xe |  | `cycle_index=38` |
| Lượt trúng TimBus | 252 | lần |  | `cycle_index=38` |
| seconds since prev | 45.010477 |  |  | `cycle_index=38` |
| routes polled | 47 |  |  | `cycle_index=39` |
| Số lô | 93 | lô |  | `cycle_index=39` |
| Số xe | 403 | xe |  | `cycle_index=39` |
| Lượt trúng TimBus | 138 | lần |  | `cycle_index=39` |
| seconds since prev | 56.477769 |  |  | `cycle_index=39` |
| routes polled | 47 |  |  | `cycle_index=40` |
| Số lô | 94 | lô |  | `cycle_index=40` |
| Số xe | 519 | xe |  | `cycle_index=40` |
| Lượt trúng TimBus | 78 | lần |  | `cycle_index=40` |
| seconds since prev | 45.011667 |  |  | `cycle_index=40` |
| routes polled | 47 |  |  | `cycle_index=41` |

*… còn 199 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `speed-timbus.csv`

*TimBus gap-fill theo tuyến* — phiên warm 29/11

- Nhóm: `speed-20261129` · Nguồn: collect_realtime.py (speed_view.db)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Chênh vận tốc BusMap↔TimBus; không phải sai số ETA

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| hits | 400 |  |  | `route_id=1` |
| busmap speed mean kmh | 11.64 | km/h |  | `route_id=1` |
| timbus speed mean kmh | 14.73 | km/h |  | `route_id=1` |
| delta speed mean kmh | 3.08 | km/h |  | `route_id=1` |
| busmap stalled frac | 0.223 |  |  | `route_id=1` |
| hits | 402 |  |  | `route_id=2` |
| busmap speed mean kmh | 12.68 | km/h |  | `route_id=2` |
| timbus speed mean kmh | 15.85 | km/h |  | `route_id=2` |
| delta speed mean kmh | 3.16 | km/h |  | `route_id=2` |
| busmap stalled frac | 0.199 |  |  | `route_id=2` |
| hits | 179 |  |  | `route_id=5` |
| busmap speed mean kmh | 20.08 | km/h |  | `route_id=5` |
| timbus speed mean kmh | 19.93 | km/h |  | `route_id=5` |
| delta speed mean kmh | -0.15 | km/h |  | `route_id=5` |
| busmap stalled frac | 0.101 |  |  | `route_id=5` |
| hits | 323 |  |  | `route_id=7` |
| busmap speed mean kmh | 24.45 | km/h |  | `route_id=7` |
| timbus speed mean kmh | 26.93 | km/h |  | `route_id=7` |
| delta speed mean kmh | 2.47 | km/h |  | `route_id=7` |
| busmap stalled frac | 0.118 |  |  | `route_id=7` |
| hits | 243 |  |  | `route_id=11` |
| busmap speed mean kmh | 18.86 | km/h |  | `route_id=11` |
| timbus speed mean kmh | 21.68 | km/h |  | `route_id=11` |
| delta speed mean kmh | 2.82 | km/h |  | `route_id=11` |
| busmap stalled frac | 0.128 |  |  | `route_id=11` |
| hits | 194 |  |  | `route_id=13` |
| busmap speed mean kmh | 14.08 | km/h |  | `route_id=13` |
| timbus speed mean kmh | 15.67 | km/h |  | `route_id=13` |
| delta speed mean kmh | 1.59 | km/h |  | `route_id=13` |
| busmap stalled frac | 0.165 |  |  | `route_id=13` |
| hits | 556 |  |  | `route_id=17` |
| busmap speed mean kmh | 21.93 | km/h |  | `route_id=17` |
| timbus speed mean kmh | 24.32 | km/h |  | `route_id=17` |
| delta speed mean kmh | 2.39 | km/h |  | `route_id=17` |
| busmap stalled frac | 0.236 |  |  | `route_id=17` |
| hits | 438 |  |  | `route_id=22` |
| busmap speed mean kmh | 15.4 | km/h |  | `route_id=22` |
| timbus speed mean kmh | 17.83 | km/h |  | `route_id=22` |
| delta speed mean kmh | 2.43 | km/h |  | `route_id=22` |
| busmap stalled frac | 0.215 |  |  | `route_id=22` |
| hits | 477 |  |  | `route_id=27` |
| busmap speed mean kmh | 16.39 | km/h |  | `route_id=27` |
| timbus speed mean kmh | 18.58 | km/h |  | `route_id=27` |
| delta speed mean kmh | 2.2 | km/h |  | `route_id=27` |
| busmap stalled frac | 0.178 |  |  | `route_id=27` |
| hits | 305 |  |  | `route_id=28` |
| busmap speed mean kmh | 17.82 | km/h |  | `route_id=28` |
| timbus speed mean kmh | 18.97 | km/h |  | `route_id=28` |
| delta speed mean kmh | 1.14 | km/h |  | `route_id=28` |
| busmap stalled frac | 0.141 |  |  | `route_id=28` |
| hits | 579 |  |  | `route_id=32` |
| busmap speed mean kmh | 14.99 | km/h |  | `route_id=32` |
| timbus speed mean kmh | 16.95 | km/h |  | `route_id=32` |
| delta speed mean kmh | 1.96 | km/h |  | `route_id=32` |
| busmap stalled frac | 0.168 |  |  | `route_id=32` |
| hits | 385 |  |  | `route_id=34` |
| busmap speed mean kmh | 16.44 | km/h |  | `route_id=34` |
| timbus speed mean kmh | 18.88 | km/h |  | `route_id=34` |
| delta speed mean kmh | 2.44 | km/h |  | `route_id=34` |
| busmap stalled frac | 0.151 |  |  | `route_id=34` |
| hits | 224 |  |  | `route_id=35` |
| busmap speed mean kmh | 14.54 | km/h |  | `route_id=35` |
| timbus speed mean kmh | 16.94 | km/h |  | `route_id=35` |
| delta speed mean kmh | 2.4 | km/h |  | `route_id=35` |
| busmap stalled frac | 0.214 |  |  | `route_id=35` |
| hits | 256 |  |  | `route_id=40` |
| busmap speed mean kmh | 24.22 | km/h |  | `route_id=40` |
| timbus speed mean kmh | 27.47 | km/h |  | `route_id=40` |
| delta speed mean kmh | 3.25 | km/h |  | `route_id=40` |
| busmap stalled frac | 0.176 |  |  | `route_id=40` |
| hits | 212 |  |  | `route_id=48` |
| busmap speed mean kmh | 20.14 | km/h |  | `route_id=48` |
| timbus speed mean kmh | 22.12 | km/h |  | `route_id=48` |
| delta speed mean kmh | 1.98 | km/h |  | `route_id=48` |
| busmap stalled frac | 0.132 |  |  | `route_id=48` |
| hits | 134 |  |  | `route_id=67` |
| busmap speed mean kmh | 21.43 | km/h |  | `route_id=67` |
| timbus speed mean kmh | 23.85 | km/h |  | `route_id=67` |
| delta speed mean kmh | 2.42 | km/h |  | `route_id=67` |
| busmap stalled frac | 0.231 |  |  | `route_id=67` |
| hits | 142 |  |  | `route_id=90` |
| busmap speed mean kmh | 28.04 | km/h |  | `route_id=90` |
| timbus speed mean kmh | 29.42 | km/h |  | `route_id=90` |
| delta speed mean kmh | 1.37 | km/h |  | `route_id=90` |
| busmap stalled frac | 0.218 |  |  | `route_id=90` |
| hits | 313 |  |  | `route_id=92` |
| busmap speed mean kmh | 25.35 | km/h |  | `route_id=92` |
| timbus speed mean kmh | 29.5 | km/h |  | `route_id=92` |
| delta speed mean kmh | 4.16 | km/h |  | `route_id=92` |
| busmap stalled frac | 0.169 |  |  | `route_id=92` |
| hits | 153 |  |  | `route_id=99` |
| busmap speed mean kmh | 11.69 | km/h |  | `route_id=99` |
| timbus speed mean kmh | 16.35 | km/h |  | `route_id=99` |
| delta speed mean kmh | 4.65 | km/h |  | `route_id=99` |
| busmap stalled frac | 0.229 |  |  | `route_id=99` |
| hits | 215 |  |  | `route_id=101` |
| busmap speed mean kmh | 21.87 | km/h |  | `route_id=101` |
| timbus speed mean kmh | 28.43 | km/h |  | `route_id=101` |
| delta speed mean kmh | 6.56 | km/h |  | `route_id=101` |
| busmap stalled frac | 0.247 |  |  | `route_id=101` |
| hits | 241 |  |  | `route_id=105` |
| busmap speed mean kmh | 15.08 | km/h |  | `route_id=105` |
| timbus speed mean kmh | 18.08 | km/h |  | `route_id=105` |
| delta speed mean kmh | 3 | km/h |  | `route_id=105` |
| busmap stalled frac | 0.195 |  |  | `route_id=105` |
| hits | 134 |  |  | `route_id=109` |
| busmap speed mean kmh | 25.72 | km/h |  | `route_id=109` |
| timbus speed mean kmh | 28.95 | km/h |  | `route_id=109` |
| delta speed mean kmh | 3.22 | km/h |  | `route_id=109` |
| busmap stalled frac | 0.172 |  |  | `route_id=109` |
| hits | 355 |  |  | `route_id=426` |
| busmap speed mean kmh | 15.79 | km/h |  | `route_id=426` |
| timbus speed mean kmh | 17.07 | km/h |  | `route_id=426` |
| delta speed mean kmh | 1.29 | km/h |  | `route_id=426` |
| busmap stalled frac | 0.158 |  |  | `route_id=426` |
| hits | 178 |  |  | `route_id=438` |
| busmap speed mean kmh | 18.31 | km/h |  | `route_id=438` |
| timbus speed mean kmh | 19.96 | km/h |  | `route_id=438` |
| delta speed mean kmh | 1.65 | km/h |  | `route_id=438` |
| busmap stalled frac | 0.096 |  |  | `route_id=438` |
| hits | 260 |  |  | `route_id=439` |
| busmap speed mean kmh | 16.62 | km/h |  | `route_id=439` |
| timbus speed mean kmh | 18.63 | km/h |  | `route_id=439` |
| delta speed mean kmh | 2.01 | km/h |  | `route_id=439` |
| busmap stalled frac | 0.165 |  |  | `route_id=439` |
| hits | 386 |  |  | `route_id=918` |
| busmap speed mean kmh | 15.94 | km/h |  | `route_id=918` |
| timbus speed mean kmh | 19.58 | km/h |  | `route_id=918` |
| delta speed mean kmh | 3.63 | km/h |  | `route_id=918` |
| busmap stalled frac | 0.231 |  |  | `route_id=918` |
| hits | 356 |  |  | `route_id=4107` |
| busmap speed mean kmh | 21.62 | km/h |  | `route_id=4107` |
| timbus speed mean kmh | 26.37 | km/h |  | `route_id=4107` |
| delta speed mean kmh | 4.75 | km/h |  | `route_id=4107` |
| busmap stalled frac | 0.23 |  |  | `route_id=4107` |

#### `speed-ping-age-histogram.csv`

*Phân bố tuổi tin GPS* — phiên warm 29/11

- Nhóm: `speed-20261129` · Nguồn: collect_realtime.py (speed_view.db)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Chỉ ~1 giờ warm

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 3,291 | mẫu |  | `left=0.0\|right=15.0` |
| pct | 7.925 | % | 3,291 | `left=0.0\|right=15.0` |
| Số mẫu | 9,990 | mẫu |  | `left=15.0\|right=30.0` |
| pct | 24.057 | % | 9,990 | `left=15.0\|right=30.0` |
| Số mẫu | 6,988 | mẫu |  | `left=30.0\|right=45.0` |
| pct | 16.828 | % | 6,988 | `left=30.0\|right=45.0` |
| Số mẫu | 6,416 | mẫu |  | `left=45.0\|right=60.0` |
| pct | 15.45 | % | 6,416 | `left=45.0\|right=60.0` |
| Số mẫu | 10,948 | mẫu |  | `left=60.0\|right=90.0` |
| pct | 26.364 | % | 10,948 | `left=60.0\|right=90.0` |
| Số mẫu | 2,094 | mẫu |  | `left=90.0\|right=120.0` |
| pct | 5.043 | % | 2,094 | `left=90.0\|right=120.0` |
| Số mẫu | 1,056 | mẫu |  | `left=120.0\|right=180.0` |
| pct | 2.543 | % | 1,056 | `left=120.0\|right=180.0` |
| Số mẫu | 744 | mẫu |  | `left=180.0\|right=300.0` |
| pct | 1.792 | % | 744 | `left=180.0\|right=300.0` |
| Số mẫu | 0 | mẫu |  | `left=300.0\|right=600.0` |
| pct | 0 | % | 0 | `left=300.0\|right=600.0` |
| Số mẫu | 0 | mẫu |  | `left=600.0\|right=inf` |
| pct | 0 | % | 0 | `left=600.0\|right=inf` |

#### `speed-health.json`

*Sức khỏe poller Speed Layer* — phiên warm 29/11

- Nhóm: `speed-20261129` · Nguồn: collect_realtime.py (speed_view.db)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Ảnh chụp sức khỏe tại thời điểm đọc; heartbeat là thời điểm cuối

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số lô | 15,530 | lô |  | `batches` |
| busmap batches | 7,490 | lô |  | `busmap_batches` |
| Lượt trúng TimBus | 8,040 | lần |  | `timbus_hits` |
| Số tuyến phân biệt | 47 | tuyến |  | `distinct_routes` |
| first epoch | 1795927908.375834 |  |  | `first_epoch` |
| last epoch | 1795931516.074458 |  |  | `last_epoch` |
| pid | 16,544 |  |  | `health.pid` |
| operating hours | đúng | bool |  | `health.snapshot.operating_hours` |
| Số chu kỳ | 102 | mục |  | `health.snapshot.cycle_count` |
| last cycle epoch | 1795931471.074533 |  |  | `health.snapshot.last_cycle_epoch` |
| last cycle age sec | 37 | s |  | `health.snapshot.last_cycle_age_sec` |
| last cycle duration sec | 36.99 | s |  | `health.snapshot.last_cycle_duration_sec` |
| circuit remaining sec | 0 | s |  | `health.snapshot.circuit_remaining_sec` |
| error streak | 0 |  |  | `health.snapshot.error_streak` |
| busmap ok | 9,791 |  |  | `health.snapshot.counts.busmap_ok` |
| busmap error | 1 |  |  | `health.snapshot.counts.busmap_error` |
| recovered live | 10,760 |  |  | `health.snapshot.counts.recovered_live` |
| parked skip | 475 |  |  | `health.snapshot.counts.parked_skip` |
| on corridor gap | 2,571 |  |  | `health.snapshot.counts.on_corridor_gap` |
| upstream error | 188 |  |  | `health.snapshot.counts.upstream_error` |
| 42 | 506 |  |  | `health.snapshot.gap_routes_top.42` |
| 146 | 501 |  |  | `health.snapshot.gap_routes_top.146` |
| 51 | 460 |  |  | `health.snapshot.gap_routes_top.51` |
| 122 | 228 |  |  | `health.snapshot.gap_routes_top.122` |
| 92 | 119 |  |  | `health.snapshot.gap_routes_top.92` |
| count | 95 |  |  | `health.snapshot.incidents.count` |
| last sync epoch | 1795931381.066373 |  | 95 | `health.snapshot.incidents.last_sync_epoch` |

### 1.3. Mô hình & sai số

#### `test-exact-hops.csv`

*Sai số test theo mốc 1/2/5/10 trạm* — tập test 13–19/11 (in-sample theo lựa chọn vòng)

- Nhóm: `test-20261113-1119` · Nguồn: collect_test.py (chấm lại Parquet test)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Tập test in-sample, không phải dữ liệu tương lai

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 386,017 | mẫu |  | `hops=1\|method=baseline` |
| events | 301,352 |  | 386,017 | `hops=1\|method=baseline` |
| n pct | 294,041 | % | 386,017 | `hops=1\|method=baseline` |
| mae s | 61.548787 | s | 386,017 | `hops=1\|method=baseline` |
| median ae s | 38.099139 | s | 386,017 | `hops=1\|method=baseline` |
| p90 ae s | 121.809686 | s | 386,017 | `hops=1\|method=baseline` |
| bias s | 7.334603 | s | 386,017 | `hops=1\|method=baseline` |
| WAPE | 49.633399 | % | 386,017 | `hops=1\|method=baseline` |
| MAPE (actual ≥ 30s) | 53.072093 | % | 386,017 | `hops=1\|method=baseline` |
| Tỷ lệ \|sai số\| ≤ 60s | 66.941611 | % | 386,017 | `hops=1\|method=baseline` |
| Số mẫu | 386,017 | mẫu |  | `hops=1\|method=model` |
| events | 301,352 |  | 386,017 | `hops=1\|method=model` |
| n pct | 294,041 | % | 386,017 | `hops=1\|method=model` |
| mae s | 44.287135 | s | 386,017 | `hops=1\|method=model` |
| median ae s | 22.518748 | s | 386,017 | `hops=1\|method=model` |
| p90 ae s | 93.980804 | s | 386,017 | `hops=1\|method=model` |
| bias s | -17.699327 | s | 386,017 | `hops=1\|method=model` |
| WAPE | 35.713474 | % | 386,017 | `hops=1\|method=model` |
| MAPE (actual ≥ 30s) | 35.285199 | % | 386,017 | `hops=1\|method=model` |
| Tỷ lệ \|sai số\| ≤ 60s | 81.11508 | % | 386,017 | `hops=1\|method=model` |
| Số mẫu | 545,534 | mẫu |  | `hops=2\|method=baseline` |
| events | 419,092 |  | 545,534 | `hops=2\|method=baseline` |
| n pct | 521,402 | % | 545,534 | `hops=2\|method=baseline` |
| mae s | 76.502781 | s | 545,534 | `hops=2\|method=baseline` |
| median ae s | 54.754399 | s | 545,534 | `hops=2\|method=baseline` |
| p90 ae s | 141.036754 | s | 545,534 | `hops=2\|method=baseline` |
| bias s | 14.657703 | s | 545,534 | `hops=2\|method=baseline` |
| WAPE | 34.825598 | % | 545,534 | `hops=2\|method=baseline` |
| MAPE (actual ≥ 30s) | 47.133996 | % | 545,534 | `hops=2\|method=baseline` |
| Tỷ lệ \|sai số\| ≤ 60s | 54.346017 | % | 545,534 | `hops=2\|method=baseline` |
| Số mẫu | 545,534 | mẫu |  | `hops=2\|method=model` |
| events | 419,092 |  | 545,534 | `hops=2\|method=model` |
| n pct | 521,402 | % | 545,534 | `hops=2\|method=model` |
| mae s | 55.555802 | s | 545,534 | `hops=2\|method=model` |
| median ae s | 32.060487 | s | 545,534 | `hops=2\|method=model` |
| p90 ae s | 116.129347 | s | 545,534 | `hops=2\|method=model` |
| bias s | -21.196387 | s | 545,534 | `hops=2\|method=model` |
| WAPE | 25.290114 | % | 545,534 | `hops=2\|method=model` |
| MAPE (actual ≥ 30s) | 27.435466 | % | 545,534 | `hops=2\|method=model` |
| Tỷ lệ \|sai số\| ≤ 60s | 73.376728 | % | 545,534 | `hops=2\|method=model` |
| Số mẫu | 470,844 | mẫu |  | `hops=5\|method=baseline` |
| events | 364,737 |  | 470,844 | `hops=5\|method=baseline` |
| n pct | 470,842 | % | 470,844 | `hops=5\|method=baseline` |
| mae s | 110.056649 | s | 470,844 | `hops=5\|method=baseline` |
| median ae s | 71.537683 | s | 470,844 | `hops=5\|method=baseline` |
| p90 ae s | 229.940905 | s | 470,844 | `hops=5\|method=baseline` |
| bias s | -12.381432 | s | 470,844 | `hops=5\|method=baseline` |
| WAPE | 17.70417 | % | 470,844 | `hops=5\|method=baseline` |
| MAPE (actual ≥ 30s) | 17.616387 | % | 470,844 | `hops=5\|method=baseline` |
| Tỷ lệ \|sai số\| ≤ 60s | 42.996619 | % | 470,844 | `hops=5\|method=baseline` |
| Số mẫu | 470,844 | mẫu |  | `hops=5\|method=model` |
| events | 364,737 |  | 470,844 | `hops=5\|method=model` |
| n pct | 470,842 | % | 470,844 | `hops=5\|method=model` |
| mae s | 88.842667 | s | 470,844 | `hops=5\|method=model` |
| median ae s | 56.455874 | s | 470,844 | `hops=5\|method=model` |
| p90 ae s | 189.995179 | s | 470,844 | `hops=5\|method=model` |
| bias s | -31.974827 | s | 470,844 | `hops=5\|method=model` |
| WAPE | 14.291601 | % | 470,844 | `hops=5\|method=model` |
| MAPE (actual ≥ 30s) | 13.642875 | % | 470,844 | `hops=5\|method=model` |
| Tỷ lệ \|sai số\| ≤ 60s | 52.396335 | % | 470,844 | `hops=5\|method=model` |
| Số mẫu | 360,910 | mẫu |  | `hops=10\|method=baseline` |
| events | 279,510 |  | 360,910 | `hops=10\|method=baseline` |
| n pct | 360,910 | % | 360,910 | `hops=10\|method=baseline` |
| mae s | 165.113767 | s | 360,910 | `hops=10\|method=baseline` |
| median ae s | 106.623757 | s | 360,910 | `hops=10\|method=baseline` |
| p90 ae s | 363.829201 | s | 360,910 | `hops=10\|method=baseline` |
| bias s | -49.605491 | s | 360,910 | `hops=10\|method=baseline` |
| WAPE | 13.000819 | % | 360,910 | `hops=10\|method=baseline` |
| MAPE (actual ≥ 30s) | 12.145646 | % | 360,910 | `hops=10\|method=baseline` |
| Tỷ lệ \|sai số\| ≤ 60s | 30.471863 | % | 360,910 | `hops=10\|method=baseline` |
| Số mẫu | 360,910 | mẫu |  | `hops=10\|method=model` |
| events | 279,510 |  | 360,910 | `hops=10\|method=model` |
| n pct | 360,910 | % | 360,910 | `hops=10\|method=model` |
| mae s | 133.294041 | s | 360,910 | `hops=10\|method=model` |
| median ae s | 89.544973 | s | 360,910 | `hops=10\|method=model` |
| p90 ae s | 284.740847 | s | 360,910 | `hops=10\|method=model` |
| bias s | -45.962287 | s | 360,910 | `hops=10\|method=model` |
| WAPE | 10.49538 | % | 360,910 | `hops=10\|method=model` |
| MAPE (actual ≥ 30s) | 9.888646 | % | 360,910 | `hops=10\|method=model` |
| Tỷ lệ \|sai số\| ≤ 60s | 35.608878 | % | 360,910 | `hops=10\|method=model` |

#### `test-error-slices-summary.json`

*Tổng hợp sai số cắt lát (bốn mốc 1/2/5/10)* — tập test 13–19/11, chỉ mốc 1/2/5/10

- Nhóm: `test-20261113-1119` · Nguồn: collect_error_slices.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Cùng tập test in-sample; CHỈ gồm bốn mốc trạm 1/2/5/10 nên KHÔNG phải MAE toàn tập — dùng test-full-cohort-summary.json khi cần phạm vi mọi mốc

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số dòng | 1,763,305 | dòng |  | `rows` |
| Số tuyến | 48 | tuyến | 1,763,305 | `routes` |
| Số mẫu | 1,763,305 | mẫu |  | `overall.n` |
| baseline mae s | 100.326 | s | 1,763,305 | `overall.baseline_mae_s` |
| baseline median ae s | 61.224 | s | 1,763,305 | `overall.baseline_median_ae_s` |
| baseline p90 ae s | 217.298 | s | 1,763,305 | `overall.baseline_p90_ae_s` |
| baseline bias s | -7.319 | s | 1,763,305 | `overall.baseline_bias_s` |
| baseline wape pct | 19.254 | % | 1,763,305 | `overall.baseline_wape_pct` |
| baseline within60 pct | 49.186 | % | 1,763,305 | `overall.baseline_within60_pct` |
| model mae s | 77.889 | s | 1,763,305 | `overall.model_mae_s` |
| model median ae s | 42.218 | s | 1,763,305 | `overall.model_median_ae_s` |
| model p90 ae s | 177.999 | s | 1,763,305 | `overall.model_p90_ae_s` |
| model bias s | -28.378 | s | 1,763,305 | `overall.model_bias_s` |
| model wape pct | 14.948 | % | 1,763,305 | `overall.model_wape_pct` |
| model within60 pct | 61.738 | % | 1,763,305 | `overall.model_within60_pct` |
| crossings | 655,717 |  | 1,763,305 | `overall.crossings` |
| baseline crossing balanced mae s | 81.063 | s | 1,763,305 | `overall.baseline_crossing_balanced_mae_s` |
| model crossing balanced mae s | 60.695 | s | 1,763,305 | `overall.model_crossing_balanced_mae_s` |
| route direction slices | 96 |  | 1,763,305 | `route_direction_slices` |
| hop slices | 4 |  | 1,763,305 | `hop_slices` |
| hour slices | 18 |  | 1,763,305 | `hour_slices` |
| distance slices | 6 |  | 1,763,305 | `distance_slices` |
| bracket slices | 3 |  | 1,763,305 | `bracket_slices` |

#### `test-full-cohort-summary.json`

*Sai số test toàn bộ mốc trạm (tái đo 29/11)* — tập test 13–19/11, mọi mốc trạm

- Nhóm: `test-full-20261129` · Nguồn: collect_test_full_cohort.py (chấm lại toàn bộ Parquet test, mọi mốc)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Tập test in-sample theo lựa chọn vòng; chỉ lưu tổng hợp, không lưu chi tiết từng dòng

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số tệp | 48 | tệp |  | `files` |
| Số dòng | 8,380,786 | dòng |  | `rows` |
| Số tuyến | 48 | tuyến | 8,380,786 | `routes` |
| hop range | 1 |  | 8,380,786 | `hop_range[0]` |
| hop range | 66 |  | 8,380,786 | `hop_range[1]` |
| Số mẫu | 8,380,786 | mẫu |  | `overall.n` |
| baseline mae s | 178.972 | s | 8,380,786 | `overall.baseline_mae_s` |
| baseline median ae s | 99.187 | s | 8,380,786 | `overall.baseline_median_ae_s` |
| baseline p90 ae s | 423.48 | s | 8,380,786 | `overall.baseline_p90_ae_s` |
| baseline bias s | -57.803 | s | 8,380,786 | `overall.baseline_bias_s` |
| baseline wape pct | 12.216 | % | 8,380,786 | `overall.baseline_wape_pct` |
| baseline within60 pct | 33.206 | % | 8,380,786 | `overall.baseline_within60_pct` |
| model mae s | 138.539 | s | 8,380,786 | `overall.model_mae_s` |
| model median ae s | 80.593 | s | 8,380,786 | `overall.model_median_ae_s` |
| model p90 ae s | 321.552 | s | 8,380,786 | `overall.model_p90_ae_s` |
| model bias s | -49.483 | s | 8,380,786 | `overall.model_bias_s` |
| model wape pct | 9.456 | % | 8,380,786 | `overall.model_wape_pct` |
| model within60 pct | 40.72 | % | 8,380,786 | `overall.model_within60_pct` |
| crossings | 690,358 |  | 8,380,786 | `overall.crossings` |
| baseline crossing balanced mae s | 129.456 | s | 8,380,786 | `overall.baseline_crossing_balanced_mae_s` |
| model crossing balanced mae s | 100.117 | s | 8,380,786 | `overall.model_crossing_balanced_mae_s` |
| Số mẫu | 386,017 | mẫu |  | `by_horizon[0].n` |
| baseline mae s | 61.549 | s | 386,017 | `by_horizon[0].baseline_mae_s` |
| baseline median ae s | 38.099 | s | 386,017 | `by_horizon[0].baseline_median_ae_s` |
| baseline p90 ae s | 121.81 | s | 386,017 | `by_horizon[0].baseline_p90_ae_s` |
| baseline bias s | 7.335 | s | 386,017 | `by_horizon[0].baseline_bias_s` |
| baseline wape pct | 49.633 | % | 386,017 | `by_horizon[0].baseline_wape_pct` |
| baseline within60 pct | 66.942 | % | 386,017 | `by_horizon[0].baseline_within60_pct` |
| model mae s | 44.287 | s | 386,017 | `by_horizon[0].model_mae_s` |
| model median ae s | 22.519 | s | 386,017 | `by_horizon[0].model_median_ae_s` |
| model p90 ae s | 93.981 | s | 386,017 | `by_horizon[0].model_p90_ae_s` |
| model bias s | -17.699 | s | 386,017 | `by_horizon[0].model_bias_s` |
| model wape pct | 35.713 | % | 386,017 | `by_horizon[0].model_wape_pct` |
| model within60 pct | 81.115 | % | 386,017 | `by_horizon[0].model_within60_pct` |
| hop min | 1 |  | 386,017 | `by_horizon[0].hop_min` |
| hop max | 1 |  | 386,017 | `by_horizon[0].hop_max` |
| Số mẫu | 2,027,108 | mẫu |  | `by_horizon[1].n` |
| baseline mae s | 92.789 | s | 2,027,108 | `by_horizon[1].baseline_mae_s` |
| baseline median ae s | 61.864 | s | 2,027,108 | `by_horizon[1].baseline_median_ae_s` |
| baseline p90 ae s | 185.573 | s | 2,027,108 | `by_horizon[1].baseline_p90_ae_s` |
| baseline bias s | 1.586 | s | 2,027,108 | `by_horizon[1].baseline_bias_s` |
| baseline wape pct | 22.457 | % | 2,027,108 | `by_horizon[1].baseline_wape_pct` |
| baseline within60 pct | 48.678 | % | 2,027,108 | `by_horizon[1].baseline_within60_pct` |
| model mae s | 72.134 | s | 2,027,108 | `by_horizon[1].model_mae_s` |
| model median ae s | 43.024 | s | 2,027,108 | `by_horizon[1].model_median_ae_s` |
| model p90 ae s | 155.01 | s | 2,027,108 | `by_horizon[1].model_p90_ae_s` |
| model bias s | -26.6 | s | 2,027,108 | `by_horizon[1].model_bias_s` |
| model wape pct | 17.458 | % | 2,027,108 | `by_horizon[1].model_wape_pct` |
| model within60 pct | 62.651 | % | 2,027,108 | `by_horizon[1].model_within60_pct` |
| hop min | 2 |  | 2,027,108 | `by_horizon[1].hop_min` |
| hop max | 5 |  | 2,027,108 | `by_horizon[1].hop_max` |
| Số mẫu | 3,528,524 | mẫu |  | `by_horizon[2].n` |
| baseline mae s | 165.141 | s | 3,528,524 | `by_horizon[2].baseline_mae_s` |
| baseline median ae s | 104.076 | s | 3,528,524 | `by_horizon[2].baseline_median_ae_s` |
| baseline p90 ae s | 369.453 | s | 3,528,524 | `by_horizon[2].baseline_p90_ae_s` |
| baseline bias s | -50.098 | s | 3,528,524 | `by_horizon[2].baseline_bias_s` |
| baseline wape pct | 12.981 | % | 3,528,524 | `by_horizon[2].baseline_wape_pct` |
| baseline within60 pct | 31.248 | % | 3,528,524 | `by_horizon[2].baseline_within60_pct` |
| model mae s | 132.546 | s | 3,528,524 | `by_horizon[2].model_mae_s` |
| model median ae s | 86.953 | s | 3,528,524 | `by_horizon[2].model_median_ae_s` |
| model p90 ae s | 287.808 | s | 3,528,524 | `by_horizon[2].model_p90_ae_s` |
| model bias s | -46.522 | s | 3,528,524 | `by_horizon[2].model_bias_s` |
| model wape pct | 10.419 | % | 3,528,524 | `by_horizon[2].model_wape_pct` |
| model within60 pct | 36.792 | % | 3,528,524 | `by_horizon[2].model_within60_pct` |
| hop min | 6 |  | 3,528,524 | `by_horizon[2].hop_min` |
| hop max | 15 |  | 3,528,524 | `by_horizon[2].hop_max` |
| Số mẫu | 2,439,137 | mẫu |  | `by_horizon[3].n` |
| baseline mae s | 289.189 | s | 2,439,137 | `by_horizon[3].baseline_mae_s` |
| baseline median ae s | 189.199 | s | 2,439,137 | `by_horizon[3].baseline_median_ae_s` |
| baseline p90 ae s | 655.268 | s | 2,439,137 | `by_horizon[3].baseline_p90_ae_s` |
| baseline bias s | -128.614 | s | 2,439,137 | `by_horizon[3].baseline_bias_s` |
| baseline wape pct | 10.216 | % | 2,439,137 | `by_horizon[3].baseline_wape_pct` |
| baseline within60 pct | 17.84 | % | 2,439,137 | `by_horizon[3].baseline_within60_pct` |
| model mae s | 217.312 | s | 2,439,137 | `by_horizon[3].model_mae_s` |
| model median ae s | 151.115 | s | 2,439,137 | `by_horizon[3].model_median_ae_s` |
| model p90 ae s | 471.078 | s | 2,439,137 | `by_horizon[3].model_p90_ae_s` |
| model bias s | -77.815 | s | 2,439,137 | `by_horizon[3].model_bias_s` |
| model wape pct | 7.677 | % | 2,439,137 | `by_horizon[3].model_wape_pct` |
| model within60 pct | 21.784 | % | 2,439,137 | `by_horizon[3].model_within60_pct` |
| hop min | 16 |  | 2,439,137 | `by_horizon[3].hop_min` |

#### `test-error-by-route.csv`

*Sai số test theo tuyến × chiều* — tập test 13–19/11

- Nhóm: `test-20261113-1119` · Nguồn: collect_error_slices.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Cùng tập test in-sample

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 27,722 | mẫu |  | `route=01\|direction_id=0.0` |
| baseline mae s | 105.381 | s | 27,722 | `route=01\|direction_id=0.0` |
| baseline median ae s | 64.493 | s | 27,722 | `route=01\|direction_id=0.0` |
| baseline p90 ae s | 236.593 | s | 27,722 | `route=01\|direction_id=0.0` |
| baseline bias s | -22.015 | s | 27,722 | `route=01\|direction_id=0.0` |
| baseline wape pct | 19.294 | % | 27,722 | `route=01\|direction_id=0.0` |
| baseline within60 pct | 47.226 | % | 27,722 | `route=01\|direction_id=0.0` |
| model mae s | 83.629 | s | 27,722 | `route=01\|direction_id=0.0` |
| model median ae s | 46.503 | s | 27,722 | `route=01\|direction_id=0.0` |
| model p90 ae s | 190.485 | s | 27,722 | `route=01\|direction_id=0.0` |
| model bias s | -33.147 | s | 27,722 | `route=01\|direction_id=0.0` |
| model wape pct | 15.312 | % | 27,722 | `route=01\|direction_id=0.0` |
| model within60 pct | 58.445 | % | 27,722 | `route=01\|direction_id=0.0` |
| Số mẫu | 29,219 | mẫu |  | `route=01\|direction_id=1.0` |
| baseline mae s | 105.857 | s | 29,219 | `route=01\|direction_id=1.0` |
| baseline median ae s | 65.731 | s | 29,219 | `route=01\|direction_id=1.0` |
| baseline p90 ae s | 239.056 | s | 29,219 | `route=01\|direction_id=1.0` |
| baseline bias s | -13.019 | s | 29,219 | `route=01\|direction_id=1.0` |
| baseline wape pct | 17.078 | % | 29,219 | `route=01\|direction_id=1.0` |
| baseline within60 pct | 46.682 | % | 29,219 | `route=01\|direction_id=1.0` |
| model mae s | 85.037 | s | 29,219 | `route=01\|direction_id=1.0` |
| model median ae s | 50.325 | s | 29,219 | `route=01\|direction_id=1.0` |
| model p90 ae s | 194.944 | s | 29,219 | `route=01\|direction_id=1.0` |
| model bias s | -19.816 | s | 29,219 | `route=01\|direction_id=1.0` |
| model wape pct | 13.719 | % | 29,219 | `route=01\|direction_id=1.0` |
| model within60 pct | 55.888 | % | 29,219 | `route=01\|direction_id=1.0` |
| Số mẫu | 29,726 | mẫu |  | `route=02\|direction_id=0.0` |
| baseline mae s | 81.396 | s | 29,726 | `route=02\|direction_id=0.0` |
| baseline median ae s | 57.272 | s | 29,726 | `route=02\|direction_id=0.0` |
| baseline p90 ae s | 172.084 | s | 29,726 | `route=02\|direction_id=0.0` |
| baseline bias s | 2.895 | s | 29,726 | `route=02\|direction_id=0.0` |
| baseline wape pct | 18.567 | % | 29,726 | `route=02\|direction_id=0.0` |
| baseline within60 pct | 51.803 | % | 29,726 | `route=02\|direction_id=0.0` |
| model mae s | 64.5 | s | 29,726 | `route=02\|direction_id=0.0` |
| model median ae s | 39.788 | s | 29,726 | `route=02\|direction_id=0.0` |
| model p90 ae s | 147.048 | s | 29,726 | `route=02\|direction_id=0.0` |
| model bias s | -20.777 | s | 29,726 | `route=02\|direction_id=0.0` |
| model wape pct | 14.713 | % | 29,726 | `route=02\|direction_id=0.0` |
| model within60 pct | 64.61 | % | 29,726 | `route=02\|direction_id=0.0` |
| Số mẫu | 32,657 | mẫu |  | `route=02\|direction_id=1.0` |
| baseline mae s | 80.372 | s | 32,657 | `route=02\|direction_id=1.0` |
| baseline median ae s | 58.23 | s | 32,657 | `route=02\|direction_id=1.0` |
| baseline p90 ae s | 169.212 | s | 32,657 | `route=02\|direction_id=1.0` |
| baseline bias s | 5.969 | s | 32,657 | `route=02\|direction_id=1.0` |
| baseline wape pct | 17.307 | % | 32,657 | `route=02\|direction_id=1.0` |
| baseline within60 pct | 51.242 | % | 32,657 | `route=02\|direction_id=1.0` |
| model mae s | 67.046 | s | 32,657 | `route=02\|direction_id=1.0` |
| model median ae s | 40.257 | s | 32,657 | `route=02\|direction_id=1.0` |
| model p90 ae s | 157.403 | s | 32,657 | `route=02\|direction_id=1.0` |
| model bias s | -17.334 | s | 32,657 | `route=02\|direction_id=1.0` |
| model wape pct | 14.437 | % | 32,657 | `route=02\|direction_id=1.0` |
| model within60 pct | 63.729 | % | 32,657 | `route=02\|direction_id=1.0` |
| Số mẫu | 19,335 | mẫu |  | `route=05\|direction_id=0.0` |
| baseline mae s | 107.861 | s | 19,335 | `route=05\|direction_id=0.0` |
| baseline median ae s | 64.92 | s | 19,335 | `route=05\|direction_id=0.0` |
| baseline p90 ae s | 241.599 | s | 19,335 | `route=05\|direction_id=0.0` |
| baseline bias s | -20.929 | s | 19,335 | `route=05\|direction_id=0.0` |
| baseline wape pct | 18.124 | % | 19,335 | `route=05\|direction_id=0.0` |
| baseline within60 pct | 47.07 | % | 19,335 | `route=05\|direction_id=0.0` |
| model mae s | 89.136 | s | 19,335 | `route=05\|direction_id=0.0` |
| model median ae s | 49.569 | s | 19,335 | `route=05\|direction_id=0.0` |
| model p90 ae s | 212.93 | s | 19,335 | `route=05\|direction_id=0.0` |
| model bias s | -29.142 | s | 19,335 | `route=05\|direction_id=0.0` |
| model wape pct | 14.977 | % | 19,335 | `route=05\|direction_id=0.0` |
| model within60 pct | 56.499 | % | 19,335 | `route=05\|direction_id=0.0` |
| Số mẫu | 16,641 | mẫu |  | `route=05\|direction_id=1.0` |
| baseline mae s | 90.329 | s | 16,641 | `route=05\|direction_id=1.0` |
| baseline median ae s | 57.554 | s | 16,641 | `route=05\|direction_id=1.0` |
| baseline p90 ae s | 191.816 | s | 16,641 | `route=05\|direction_id=1.0` |
| baseline bias s | -6.813 | s | 16,641 | `route=05\|direction_id=1.0` |
| baseline wape pct | 19.498 | % | 16,641 | `route=05\|direction_id=1.0` |
| baseline within60 pct | 51.613 | % | 16,641 | `route=05\|direction_id=1.0` |
| model mae s | 73.402 | s | 16,641 | `route=05\|direction_id=1.0` |
| model median ae s | 40.516 | s | 16,641 | `route=05\|direction_id=1.0` |
| model p90 ae s | 169.377 | s | 16,641 | `route=05\|direction_id=1.0` |
| model bias s | -23.64 | s | 16,641 | `route=05\|direction_id=1.0` |
| model wape pct | 15.844 | % | 16,641 | `route=05\|direction_id=1.0` |
| model within60 pct | 62.953 | % | 16,641 | `route=05\|direction_id=1.0` |
| Số mẫu | 13,071 | mẫu |  | `route=07\|direction_id=0.0` |
| baseline mae s | 125.682 | s | 13,071 | `route=07\|direction_id=0.0` |
| baseline median ae s | 70.755 | s | 13,071 | `route=07\|direction_id=0.0` |
| baseline p90 ae s | 322.601 | s | 13,071 | `route=07\|direction_id=0.0` |
| baseline bias s | 41.423 | s | 13,071 | `route=07\|direction_id=0.0` |
| baseline wape pct | 20.139 | % | 13,071 | `route=07\|direction_id=0.0` |
| baseline within60 pct | 44.09 | % | 13,071 | `route=07\|direction_id=0.0` |
| model mae s | 99.2 | s | 13,071 | `route=07\|direction_id=0.0` |
| model median ae s | 53.654 | s | 13,071 | `route=07\|direction_id=0.0` |
| model p90 ae s | 245.478 | s | 13,071 | `route=07\|direction_id=0.0` |
| model bias s | -47.593 | s | 13,071 | `route=07\|direction_id=0.0` |
| model wape pct | 15.896 | % | 13,071 | `route=07\|direction_id=0.0` |
| model within60 pct | 53.531 | % | 13,071 | `route=07\|direction_id=0.0` |
| Số mẫu | 9,609 | mẫu |  | `route=07\|direction_id=1.0` |
| baseline mae s | 116.447 | s | 9,609 | `route=07\|direction_id=1.0` |
| baseline median ae s | 55.901 | s | 9,609 | `route=07\|direction_id=1.0` |
| baseline p90 ae s | 278.866 | s | 9,609 | `route=07\|direction_id=1.0` |
| baseline bias s | 35.015 | s | 9,609 | `route=07\|direction_id=1.0` |
| baseline wape pct | 26.397 | % | 9,609 | `route=07\|direction_id=1.0` |
| baseline within60 pct | 53.19 | % | 9,609 | `route=07\|direction_id=1.0` |
| model mae s | 77.81 | s | 9,609 | `route=07\|direction_id=1.0` |
| model median ae s | 34.939 | s | 9,609 | `route=07\|direction_id=1.0` |
| model p90 ae s | 149.377 | s | 9,609 | `route=07\|direction_id=1.0` |
| model bias s | -28.964 | s | 9,609 | `route=07\|direction_id=1.0` |
| model wape pct | 17.638 | % | 9,609 | `route=07\|direction_id=1.0` |
| model within60 pct | 67.968 | % | 9,609 | `route=07\|direction_id=1.0` |
| Số mẫu | 21,346 | mẫu |  | `route=08A\|direction_id=0.0` |
| baseline mae s | 77.67 | s | 21,346 | `route=08A\|direction_id=0.0` |
| baseline median ae s | 56.851 | s | 21,346 | `route=08A\|direction_id=0.0` |
| baseline p90 ae s | 162.398 | s | 21,346 | `route=08A\|direction_id=0.0` |
| baseline bias s | 2.439 | s | 21,346 | `route=08A\|direction_id=0.0` |
| baseline wape pct | 17.575 | % | 21,346 | `route=08A\|direction_id=0.0` |
| baseline within60 pct | 52.207 | % | 21,346 | `route=08A\|direction_id=0.0` |
| model mae s | 63.013 | s | 21,346 | `route=08A\|direction_id=0.0` |
| model median ae s | 37.381 | s | 21,346 | `route=08A\|direction_id=0.0` |
| model p90 ae s | 145.224 | s | 21,346 | `route=08A\|direction_id=0.0` |
| model bias s | -23.315 | s | 21,346 | `route=08A\|direction_id=0.0` |
| model wape pct | 14.258 | % | 21,346 | `route=08A\|direction_id=0.0` |
| model within60 pct | 66.134 | % | 21,346 | `route=08A\|direction_id=0.0` |
| Số mẫu | 21,913 | mẫu |  | `route=08A\|direction_id=1.0` |
| baseline mae s | 78.907 | s | 21,913 | `route=08A\|direction_id=1.0` |
| baseline median ae s | 58.568 | s | 21,913 | `route=08A\|direction_id=1.0` |
| baseline p90 ae s | 160.828 | s | 21,913 | `route=08A\|direction_id=1.0` |
| baseline bias s | 18.884 | s | 21,913 | `route=08A\|direction_id=1.0` |
| baseline wape pct | 20.074 | % | 21,913 | `route=08A\|direction_id=1.0` |
| baseline within60 pct | 51.006 | % | 21,913 | `route=08A\|direction_id=1.0` |
| model mae s | 59.056 | s | 21,913 | `route=08A\|direction_id=1.0` |
| model median ae s | 34.611 | s | 21,913 | `route=08A\|direction_id=1.0` |
| model p90 ae s | 139.233 | s | 21,913 | `route=08A\|direction_id=1.0` |
| model bias s | -19.715 | s | 21,913 | `route=08A\|direction_id=1.0` |
| model wape pct | 15.024 | % | 21,913 | `route=08A\|direction_id=1.0` |
| model within60 pct | 68.516 | % | 21,913 | `route=08A\|direction_id=1.0` |
| Số mẫu | 8,864 | mẫu |  | `route=101A\|direction_id=0.0` |
| baseline mae s | 85.554 | s | 8,864 | `route=101A\|direction_id=0.0` |
| baseline median ae s | 48.568 | s | 8,864 | `route=101A\|direction_id=0.0` |
| baseline p90 ae s | 163.649 | s | 8,864 | `route=101A\|direction_id=0.0` |
| baseline bias s | -18.573 | s | 8,864 | `route=101A\|direction_id=0.0` |
| baseline wape pct | 19.915 | % | 8,864 | `route=101A\|direction_id=0.0` |
| baseline within60 pct | 58.495 | % | 8,864 | `route=101A\|direction_id=0.0` |
| model mae s | 75.346 | s | 8,864 | `route=101A\|direction_id=0.0` |
| model median ae s | 33.378 | s | 8,864 | `route=101A\|direction_id=0.0` |
| model p90 ae s | 152.676 | s | 8,864 | `route=101A\|direction_id=0.0` |
| model bias s | -41.256 | s | 8,864 | `route=101A\|direction_id=0.0` |
| model wape pct | 17.539 | % | 8,864 | `route=101A\|direction_id=0.0` |
| model within60 pct | 68.231 | % | 8,864 | `route=101A\|direction_id=0.0` |
| Số mẫu | 8,091 | mẫu |  | `route=101A\|direction_id=1.0` |
| baseline mae s | 73.671 | s | 8,091 | `route=101A\|direction_id=1.0` |
| baseline median ae s | 46.427 | s | 8,091 | `route=101A\|direction_id=1.0` |
| baseline p90 ae s | 152.096 | s | 8,091 | `route=101A\|direction_id=1.0` |
| baseline bias s | -4.718 | s | 8,091 | `route=101A\|direction_id=1.0` |
| baseline wape pct | 18.555 | % | 8,091 | `route=101A\|direction_id=1.0` |
| baseline within60 pct | 59.931 | % | 8,091 | `route=101A\|direction_id=1.0` |
| model mae s | 61.979 | s | 8,091 | `route=101A\|direction_id=1.0` |
| model median ae s | 32.712 | s | 8,091 | `route=101A\|direction_id=1.0` |
| model p90 ae s | 139.726 | s | 8,091 | `route=101A\|direction_id=1.0` |
| model bias s | -28.302 | s | 8,091 | `route=101A\|direction_id=1.0` |
| model wape pct | 15.61 | % | 8,091 | `route=101A\|direction_id=1.0` |
| model within60 pct | 69.571 | % | 8,091 | `route=101A\|direction_id=1.0` |
| Số mẫu | 17,990 | mẫu |  | `route=105\|direction_id=0.0` |
| baseline mae s | 106.183 | s | 17,990 | `route=105\|direction_id=0.0` |
| baseline median ae s | 60.828 | s | 17,990 | `route=105\|direction_id=0.0` |
| baseline p90 ae s | 236.48 | s | 17,990 | `route=105\|direction_id=0.0` |
| baseline bias s | -27.527 | s | 17,990 | `route=105\|direction_id=0.0` |
| baseline wape pct | 21.758 | % | 17,990 | `route=105\|direction_id=0.0` |
| baseline within60 pct | 49.477 | % | 17,990 | `route=105\|direction_id=0.0` |
| model mae s | 86.879 | s | 17,990 | `route=105\|direction_id=0.0` |
| model median ae s | 44.573 | s | 17,990 | `route=105\|direction_id=0.0` |
| model p90 ae s | 205.912 | s | 17,990 | `route=105\|direction_id=0.0` |
| model bias s | -37.518 | s | 17,990 | `route=105\|direction_id=0.0` |
| model wape pct | 17.802 | % | 17,990 | `route=105\|direction_id=0.0` |
| model within60 pct | 59.4 | % | 17,990 | `route=105\|direction_id=0.0` |
| Số mẫu | 18,678 | mẫu |  | `route=105\|direction_id=1.0` |
| baseline mae s | 100.465 | s | 18,678 | `route=105\|direction_id=1.0` |
| baseline median ae s | 59.751 | s | 18,678 | `route=105\|direction_id=1.0` |
| baseline p90 ae s | 224.397 | s | 18,678 | `route=105\|direction_id=1.0` |
| baseline bias s | -15.62 | s | 18,678 | `route=105\|direction_id=1.0` |
| baseline wape pct | 21.285 | % | 18,678 | `route=105\|direction_id=1.0` |
| baseline within60 pct | 50.203 | % | 18,678 | `route=105\|direction_id=1.0` |
| model mae s | 85.435 | s | 18,678 | `route=105\|direction_id=1.0` |
| model median ae s | 45.38 | s | 18,678 | `route=105\|direction_id=1.0` |
| model p90 ae s | 203.055 | s | 18,678 | `route=105\|direction_id=1.0` |
| model bias s | -37.934 | s | 18,678 | `route=105\|direction_id=1.0` |
| model wape pct | 18.101 | % | 18,678 | `route=105\|direction_id=1.0` |
| model within60 pct | 58.92 | % | 18,678 | `route=105\|direction_id=1.0` |
| Số mẫu | 13,144 | mẫu |  | `route=107\|direction_id=0.0` |
| baseline mae s | 122.683 | s | 13,144 | `route=107\|direction_id=0.0` |
| baseline median ae s | 55.858 | s | 13,144 | `route=107\|direction_id=0.0` |
| baseline p90 ae s | 234.124 | s | 13,144 | `route=107\|direction_id=0.0` |
| baseline bias s | -47.068 | s | 13,144 | `route=107\|direction_id=0.0` |
| baseline wape pct | 24.296 | % | 13,144 | `route=107\|direction_id=0.0` |
| baseline within60 pct | 52.541 | % | 13,144 | `route=107\|direction_id=0.0` |
| model mae s | 105.874 | s | 13,144 | `route=107\|direction_id=0.0` |
| model median ae s | 42.659 | s | 13,144 | `route=107\|direction_id=0.0` |
| model p90 ae s | 207.618 | s | 13,144 | `route=107\|direction_id=0.0` |
| model bias s | -58.118 | s | 13,144 | `route=107\|direction_id=0.0` |
| model wape pct | 20.967 | % | 13,144 | `route=107\|direction_id=0.0` |
| model within60 pct | 61.549 | % | 13,144 | `route=107\|direction_id=0.0` |
| Số mẫu | 10,234 | mẫu |  | `route=107\|direction_id=1.0` |
| baseline mae s | 90.841 | s | 10,234 | `route=107\|direction_id=1.0` |
| baseline median ae s | 57.166 | s | 10,234 | `route=107\|direction_id=1.0` |
| baseline p90 ae s | 191.951 | s | 10,234 | `route=107\|direction_id=1.0` |
| baseline bias s | 9.814 | s | 10,234 | `route=107\|direction_id=1.0` |

*… còn 1,048 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `test-error-by-hop.csv`

*Sai số test theo mốc trạm* — tập test 13–19/11

- Nhóm: `test-20261113-1119` · Nguồn: collect_error_slices.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Cùng tập test in-sample

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 386,017 | mẫu |  | `n_stations_ahead=1.0` |
| baseline mae s | 61.549 | s | 386,017 | `n_stations_ahead=1.0` |
| baseline median ae s | 38.099 | s | 386,017 | `n_stations_ahead=1.0` |
| baseline p90 ae s | 121.81 | s | 386,017 | `n_stations_ahead=1.0` |
| baseline bias s | 7.335 | s | 386,017 | `n_stations_ahead=1.0` |
| baseline wape pct | 49.633 | % | 386,017 | `n_stations_ahead=1.0` |
| baseline within60 pct | 66.942 | % | 386,017 | `n_stations_ahead=1.0` |
| model mae s | 44.287 | s | 386,017 | `n_stations_ahead=1.0` |
| model median ae s | 22.519 | s | 386,017 | `n_stations_ahead=1.0` |
| model p90 ae s | 93.981 | s | 386,017 | `n_stations_ahead=1.0` |
| model bias s | -17.699 | s | 386,017 | `n_stations_ahead=1.0` |
| model wape pct | 35.713 | % | 386,017 | `n_stations_ahead=1.0` |
| model within60 pct | 81.115 | % | 386,017 | `n_stations_ahead=1.0` |
| Số mẫu | 545,534 | mẫu |  | `n_stations_ahead=2.0` |
| baseline mae s | 76.503 | s | 545,534 | `n_stations_ahead=2.0` |
| baseline median ae s | 54.754 | s | 545,534 | `n_stations_ahead=2.0` |
| baseline p90 ae s | 141.037 | s | 545,534 | `n_stations_ahead=2.0` |
| baseline bias s | 14.658 | s | 545,534 | `n_stations_ahead=2.0` |
| baseline wape pct | 34.826 | % | 545,534 | `n_stations_ahead=2.0` |
| baseline within60 pct | 54.346 | % | 545,534 | `n_stations_ahead=2.0` |
| model mae s | 55.556 | s | 545,534 | `n_stations_ahead=2.0` |
| model median ae s | 32.06 | s | 545,534 | `n_stations_ahead=2.0` |
| model p90 ae s | 116.129 | s | 545,534 | `n_stations_ahead=2.0` |
| model bias s | -21.196 | s | 545,534 | `n_stations_ahead=2.0` |
| model wape pct | 25.29 | % | 545,534 | `n_stations_ahead=2.0` |
| model within60 pct | 73.377 | % | 545,534 | `n_stations_ahead=2.0` |
| Số mẫu | 470,844 | mẫu |  | `n_stations_ahead=5.0` |
| baseline mae s | 110.057 | s | 470,844 | `n_stations_ahead=5.0` |
| baseline median ae s | 71.538 | s | 470,844 | `n_stations_ahead=5.0` |
| baseline p90 ae s | 229.941 | s | 470,844 | `n_stations_ahead=5.0` |
| baseline bias s | -12.381 | s | 470,844 | `n_stations_ahead=5.0` |
| baseline wape pct | 17.704 | % | 470,844 | `n_stations_ahead=5.0` |
| baseline within60 pct | 42.997 | % | 470,844 | `n_stations_ahead=5.0` |
| model mae s | 88.843 | s | 470,844 | `n_stations_ahead=5.0` |
| model median ae s | 56.456 | s | 470,844 | `n_stations_ahead=5.0` |
| model p90 ae s | 189.995 | s | 470,844 | `n_stations_ahead=5.0` |
| model bias s | -31.975 | s | 470,844 | `n_stations_ahead=5.0` |
| model wape pct | 14.292 | % | 470,844 | `n_stations_ahead=5.0` |
| model within60 pct | 52.396 | % | 470,844 | `n_stations_ahead=5.0` |
| Số mẫu | 360,910 | mẫu |  | `n_stations_ahead=10.0` |
| baseline mae s | 165.114 | s | 360,910 | `n_stations_ahead=10.0` |
| baseline median ae s | 106.624 | s | 360,910 | `n_stations_ahead=10.0` |
| baseline p90 ae s | 363.829 | s | 360,910 | `n_stations_ahead=10.0` |
| baseline bias s | -49.605 | s | 360,910 | `n_stations_ahead=10.0` |
| baseline wape pct | 13.001 | % | 360,910 | `n_stations_ahead=10.0` |
| baseline within60 pct | 30.472 | % | 360,910 | `n_stations_ahead=10.0` |
| model mae s | 133.294 | s | 360,910 | `n_stations_ahead=10.0` |
| model median ae s | 89.545 | s | 360,910 | `n_stations_ahead=10.0` |
| model p90 ae s | 284.741 | s | 360,910 | `n_stations_ahead=10.0` |
| model bias s | -45.962 | s | 360,910 | `n_stations_ahead=10.0` |
| model wape pct | 10.495 | % | 360,910 | `n_stations_ahead=10.0` |
| model within60 pct | 35.609 | % | 360,910 | `n_stations_ahead=10.0` |

#### `test-error-by-hour.csv`

*Sai số test theo giờ* — tập test 13–19/11

- Nhóm: `test-20261113-1119` · Nguồn: collect_error_slices.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Cùng tập test in-sample

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 41,327 | mẫu |  | `hour=5` |
| baseline mae s | 74.401 | s | 41,327 | `hour=5` |
| baseline median ae s | 49.857 | s | 41,327 | `hour=5` |
| baseline p90 ae s | 156.667 | s | 41,327 | `hour=5` |
| baseline bias s | 16.867 | s | 41,327 | `hour=5` |
| baseline wape pct | 18.313 | % | 41,327 | `hour=5` |
| baseline within60 pct | 57.338 | % | 41,327 | `hour=5` |
| model mae s | 55.586 | s | 41,327 | `hour=5` |
| model median ae s | 32.936 | s | 41,327 | `hour=5` |
| model p90 ae s | 121.717 | s | 41,327 | `hour=5` |
| model bias s | -13.238 | s | 41,327 | `hour=5` |
| model wape pct | 13.682 | % | 41,327 | `hour=5` |
| model within60 pct | 70.777 | % | 41,327 | `hour=5` |
| Số mẫu | 86,872 | mẫu |  | `hour=6` |
| baseline mae s | 105.151 | s | 86,872 | `hour=6` |
| baseline median ae s | 61.152 | s | 86,872 | `hour=6` |
| baseline p90 ae s | 229.221 | s | 86,872 | `hour=6` |
| baseline bias s | -8.412 | s | 86,872 | `hour=6` |
| baseline wape pct | 21.265 | % | 86,872 | `hour=6` |
| baseline within60 pct | 49.228 | % | 86,872 | `hour=6` |
| model mae s | 72.98 | s | 86,872 | `hour=6` |
| model median ae s | 39.547 | s | 86,872 | `hour=6` |
| model p90 ae s | 162.837 | s | 86,872 | `hour=6` |
| model bias s | -20.88 | s | 86,872 | `hour=6` |
| model wape pct | 14.759 | % | 86,872 | `hour=6` |
| model within60 pct | 64.152 | % | 86,872 | `hour=6` |
| Số mẫu | 118,621 | mẫu |  | `hour=7` |
| baseline mae s | 128.022 | s | 118,621 | `hour=7` |
| baseline median ae s | 70.756 | s | 118,621 | `hour=7` |
| baseline p90 ae s | 309.124 | s | 118,621 | `hour=7` |
| baseline bias s | -30.73 | s | 118,621 | `hour=7` |
| baseline wape pct | 20.667 | % | 118,621 | `hour=7` |
| baseline within60 pct | 43.822 | % | 118,621 | `hour=7` |
| model mae s | 105.368 | s | 118,621 | `hour=7` |
| model median ae s | 53.447 | s | 118,621 | `hour=7` |
| model p90 ae s | 252.411 | s | 118,621 | `hour=7` |
| model bias s | -47.031 | s | 118,621 | `hour=7` |
| model wape pct | 17.009 | % | 118,621 | `hour=7` |
| model within60 pct | 53.596 | % | 118,621 | `hour=7` |
| Số mẫu | 121,550 | mẫu |  | `hour=8` |
| baseline mae s | 107.624 | s | 121,550 | `hour=8` |
| baseline median ae s | 65.396 | s | 121,550 | `hour=8` |
| baseline p90 ae s | 242.266 | s | 121,550 | `hour=8` |
| baseline bias s | -14.244 | s | 121,550 | `hour=8` |
| baseline wape pct | 19.722 | % | 121,550 | `hour=8` |
| baseline within60 pct | 46.694 | % | 121,550 | `hour=8` |
| model mae s | 84.845 | s | 121,550 | `hour=8` |
| model median ae s | 46.495 | s | 121,550 | `hour=8` |
| model p90 ae s | 197.669 | s | 121,550 | `hour=8` |
| model bias s | -31.651 | s | 121,550 | `hour=8` |
| model wape pct | 15.548 | % | 121,550 | `hour=8` |
| model within60 pct | 58.391 | % | 121,550 | `hour=8` |
| Số mẫu | 118,147 | mẫu |  | `hour=9` |
| baseline mae s | 94.401 | s | 118,147 | `hour=9` |
| baseline median ae s | 61.071 | s | 118,147 | `hour=9` |
| baseline p90 ae s | 205.462 | s | 118,147 | `hour=9` |
| baseline bias s | -8.543 | s | 118,147 | `hour=9` |
| baseline wape pct | 18.37 | % | 118,147 | `hour=9` |
| baseline within60 pct | 49.279 | % | 118,147 | `hour=9` |
| model mae s | 74.05 | s | 118,147 | `hour=9` |
| model median ae s | 42.126 | s | 118,147 | `hour=9` |
| model p90 ae s | 171.024 | s | 118,147 | `hour=9` |
| model bias s | -27.537 | s | 118,147 | `hour=9` |
| model wape pct | 14.409 | % | 118,147 | `hour=9` |
| model within60 pct | 61.904 | % | 118,147 | `hour=9` |
| Số mẫu | 111,485 | mẫu |  | `hour=10` |
| baseline mae s | 84.185 | s | 111,485 | `hour=10` |
| baseline median ae s | 58.38 | s | 111,485 | `hour=10` |
| baseline p90 ae s | 179.355 | s | 111,485 | `hour=10` |
| baseline bias s | 2.565 | s | 111,485 | `hour=10` |
| baseline wape pct | 17.154 | % | 111,485 | `hour=10` |
| baseline within60 pct | 51.123 | % | 111,485 | `hour=10` |
| model mae s | 66.772 | s | 111,485 | `hour=10` |
| model median ae s | 39.666 | s | 111,485 | `hour=10` |
| model p90 ae s | 155.157 | s | 111,485 | `hour=10` |
| model bias s | -22.724 | s | 111,485 | `hour=10` |
| model wape pct | 13.606 | % | 111,485 | `hour=10` |
| model within60 pct | 64.128 | % | 111,485 | `hour=10` |
| Số mẫu | 110,613 | mẫu |  | `hour=11` |
| baseline mae s | 86.61 | s | 110,613 | `hour=11` |
| baseline median ae s | 58.798 | s | 110,613 | `hour=11` |
| baseline p90 ae s | 181.237 | s | 110,613 | `hour=11` |
| baseline bias s | 0.548 | s | 110,613 | `hour=11` |
| baseline wape pct | 17.269 | % | 110,613 | `hour=11` |
| baseline within60 pct | 50.848 | % | 110,613 | `hour=11` |
| model mae s | 68.98 | s | 110,613 | `hour=11` |
| model median ae s | 40.195 | s | 110,613 | `hour=11` |
| model p90 ae s | 157.971 | s | 110,613 | `hour=11` |
| model bias s | -22.818 | s | 110,613 | `hour=11` |
| model wape pct | 13.754 | % | 110,613 | `hour=11` |
| model within60 pct | 63.612 | % | 110,613 | `hour=11` |
| Số mẫu | 104,133 | mẫu |  | `hour=12` |
| baseline mae s | 79.014 | s | 104,133 | `hour=12` |
| baseline median ae s | 55.838 | s | 104,133 | `hour=12` |
| baseline p90 ae s | 163.54 | s | 104,133 | `hour=12` |
| baseline bias s | 10.632 | s | 104,133 | `hour=12` |
| baseline wape pct | 16.998 | % | 104,133 | `hour=12` |
| baseline within60 pct | 53.053 | % | 104,133 | `hour=12` |
| model mae s | 61.331 | s | 104,133 | `hour=12` |
| model median ae s | 36.73 | s | 104,133 | `hour=12` |
| model p90 ae s | 137.924 | s | 104,133 | `hour=12` |
| model bias s | -19.552 | s | 104,133 | `hour=12` |
| model wape pct | 13.194 | % | 104,133 | `hour=12` |
| model within60 pct | 67.058 | % | 104,133 | `hour=12` |
| Số mẫu | 100,402 | mẫu |  | `hour=13` |
| baseline mae s | 79.358 | s | 100,402 | `hour=13` |
| baseline median ae s | 54.34 | s | 100,402 | `hour=13` |
| baseline p90 ae s | 161.306 | s | 100,402 | `hour=13` |
| baseline bias s | 4.295 | s | 100,402 | `hour=13` |
| baseline wape pct | 16.982 | % | 100,402 | `hour=13` |
| baseline within60 pct | 54.174 | % | 100,402 | `hour=13` |
| model mae s | 63.18 | s | 100,402 | `hour=13` |
| model median ae s | 36.931 | s | 100,402 | `hour=13` |
| model p90 ae s | 142.308 | s | 100,402 | `hour=13` |
| model bias s | -23.026 | s | 100,402 | `hour=13` |
| model wape pct | 13.52 | % | 100,402 | `hour=13` |
| model within60 pct | 67.027 | % | 100,402 | `hour=13` |
| Số mẫu | 104,559 | mẫu |  | `hour=14` |
| baseline mae s | 82.818 | s | 104,559 | `hour=14` |
| baseline median ae s | 55.551 | s | 104,559 | `hour=14` |
| baseline p90 ae s | 173.744 | s | 104,559 | `hour=14` |
| baseline bias s | -3.253 | s | 104,559 | `hour=14` |
| baseline wape pct | 16.711 | % | 104,559 | `hour=14` |
| baseline within60 pct | 53.302 | % | 104,559 | `hour=14` |
| model mae s | 65.744 | s | 104,559 | `hour=14` |
| model median ae s | 38.361 | s | 104,559 | `hour=14` |
| model p90 ae s | 151.775 | s | 104,559 | `hour=14` |
| model bias s | -25.284 | s | 104,559 | `hour=14` |
| model wape pct | 13.266 | % | 104,559 | `hour=14` |
| model within60 pct | 65.263 | % | 104,559 | `hour=14` |
| Số mẫu | 115,628 | mẫu |  | `hour=15` |
| baseline mae s | 91.507 | s | 115,628 | `hour=15` |
| baseline median ae s | 59.051 | s | 115,628 | `hour=15` |
| baseline p90 ae s | 196.658 | s | 115,628 | `hour=15` |
| baseline bias s | -5.512 | s | 115,628 | `hour=15` |
| baseline wape pct | 17.644 | % | 115,628 | `hour=15` |
| baseline within60 pct | 50.69 | % | 115,628 | `hour=15` |
| model mae s | 70.855 | s | 115,628 | `hour=15` |
| model median ae s | 40.832 | s | 115,628 | `hour=15` |
| model p90 ae s | 162.895 | s | 115,628 | `hour=15` |
| model bias s | -24.284 | s | 115,628 | `hour=15` |
| model wape pct | 13.662 | % | 115,628 | `hour=15` |
| model within60 pct | 63.159 | % | 115,628 | `hour=15` |
| Số mẫu | 122,698 | mẫu |  | `hour=16` |
| baseline mae s | 105.861 | s | 122,698 | `hour=16` |
| baseline median ae s | 64.03 | s | 122,698 | `hour=16` |
| baseline p90 ae s | 230.057 | s | 122,698 | `hour=16` |
| baseline bias s | -11.179 | s | 122,698 | `hour=16` |
| baseline wape pct | 18.77 | % | 122,698 | `hour=16` |
| baseline within60 pct | 47.443 | % | 122,698 | `hour=16` |
| model mae s | 82.922 | s | 122,698 | `hour=16` |
| model median ae s | 45.621 | s | 122,698 | `hour=16` |
| model p90 ae s | 190.359 | s | 122,698 | `hour=16` |
| model bias s | -25.343 | s | 122,698 | `hour=16` |
| model wape pct | 14.703 | % | 122,698 | `hour=16` |
| model within60 pct | 59.038 | % | 122,698 | `hour=16` |
| Số mẫu | 129,436 | mẫu |  | `hour=17` |
| baseline mae s | 145.084 | s | 129,436 | `hour=17` |
| baseline median ae s | 75.586 | s | 129,436 | `hour=17` |
| baseline p90 ae s | 344.597 | s | 129,436 | `hour=17` |
| baseline bias s | -49.971 | s | 129,436 | `hour=17` |
| baseline wape pct | 21.933 | % | 129,436 | `hour=17` |
| baseline within60 pct | 41.664 | % | 129,436 | `hour=17` |
| model mae s | 114.542 | s | 129,436 | `hour=17` |
| model median ae s | 57.983 | s | 129,436 | `hour=17` |
| model p90 ae s | 268.736 | s | 129,436 | `hour=17` |
| model bias s | -48.02 | s | 129,436 | `hour=17` |
| model wape pct | 17.315 | % | 129,436 | `hour=17` |
| model within60 pct | 51.09 | % | 129,436 | `hour=17` |
| Số mẫu | 122,292 | mẫu |  | `hour=18` |
| baseline mae s | 142.609 | s | 122,292 | `hour=18` |
| baseline median ae s | 76.844 | s | 122,292 | `hour=18` |
| baseline p90 ae s | 336.638 | s | 122,292 | `hour=18` |
| baseline bias s | -23.003 | s | 122,292 | `hour=18` |
| baseline wape pct | 23.944 | % | 122,292 | `hour=18` |
| baseline within60 pct | 40.998 | % | 122,292 | `hour=18` |
| model mae s | 108.761 | s | 122,292 | `hour=18` |
| model median ae s | 54.487 | s | 122,292 | `hour=18` |
| model p90 ae s | 255.072 | s | 122,292 | `hour=18` |
| model bias s | -46.102 | s | 122,292 | `hour=18` |
| model wape pct | 18.261 | % | 122,292 | `hour=18` |
| model within60 pct | 53.092 | % | 122,292 | `hour=18` |
| Số mẫu | 98,751 | mẫu |  | `hour=19` |
| baseline mae s | 104.947 | s | 98,751 | `hour=19` |
| baseline median ae s | 62.74 | s | 98,751 | `hour=19` |
| baseline p90 ae s | 224.831 | s | 98,751 | `hour=19` |
| baseline bias s | -4.712 | s | 98,751 | `hour=19` |
| baseline wape pct | 21.287 | % | 98,751 | `hour=19` |
| baseline within60 pct | 48.216 | % | 98,751 | `hour=19` |
| model mae s | 76.492 | s | 98,751 | `hour=19` |
| model median ae s | 42.123 | s | 98,751 | `hour=19` |
| model p90 ae s | 177.736 | s | 98,751 | `hour=19` |
| model bias s | -29.517 | s | 98,751 | `hour=19` |
| model wape pct | 15.516 | % | 98,751 | `hour=19` |
| model within60 pct | 61.919 | % | 98,751 | `hour=19` |
| Số mẫu | 91,872 | mẫu |  | `hour=20` |
| baseline mae s | 76.703 | s | 91,872 | `hour=20` |
| baseline median ae s | 55.107 | s | 91,872 | `hour=20` |
| baseline p90 ae s | 158.227 | s | 91,872 | `hour=20` |
| baseline bias s | 22.261 | s | 91,872 | `hour=20` |

*… còn 34 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `test-error-by-distance.csv`

*Sai số test theo khoảng cách còn lại* — tập test 13–19/11

- Nhóm: `test-20261113-1119` · Nguồn: collect_error_slices.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Cùng tập test in-sample

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 64,251 | mẫu |  | `dist_bin=<200` |
| baseline mae s | 28.351 | s | 64,251 | `dist_bin=<200` |
| baseline median ae s | 10.636 | s | 64,251 | `dist_bin=<200` |
| baseline p90 ae s | 59.911 | s | 64,251 | `dist_bin=<200` |
| baseline bias s | -15.2 | s | 64,251 | `dist_bin=<200` |
| baseline wape pct | 62.7 | % | 64,251 | `dist_bin=<200` |
| baseline within60 pct | 90.014 | % | 64,251 | `dist_bin=<200` |
| model mae s | 25.382 | s | 64,251 | `dist_bin=<200` |
| model median ae s | 10.395 | s | 64,251 | `dist_bin=<200` |
| model p90 ae s | 53.381 | s | 64,251 | `dist_bin=<200` |
| model bias s | -11.599 | s | 64,251 | `dist_bin=<200` |
| model wape pct | 56.133 | % | 64,251 | `dist_bin=<200` |
| model within60 pct | 91.373 | % | 64,251 | `dist_bin=<200` |
| Số mẫu | 213,667 | mẫu |  | `dist_bin=200-500` |
| baseline mae s | 51.093 | s | 213,667 | `dist_bin=200-500` |
| baseline median ae s | 37.065 | s | 213,667 | `dist_bin=200-500` |
| baseline p90 ae s | 95.439 | s | 213,667 | `dist_bin=200-500` |
| baseline bias s | 9.282 | s | 213,667 | `dist_bin=200-500` |
| baseline wape pct | 62.134 | % | 213,667 | `dist_bin=200-500` |
| baseline within60 pct | 71.798 | % | 213,667 | `dist_bin=200-500` |
| model mae s | 38.836 | s | 213,667 | `dist_bin=200-500` |
| model median ae s | 21.767 | s | 213,667 | `dist_bin=200-500` |
| model p90 ae s | 79.469 | s | 213,667 | `dist_bin=200-500` |
| model bias s | -15.196 | s | 213,667 | `dist_bin=200-500` |
| model wape pct | 47.229 | % | 213,667 | `dist_bin=200-500` |
| model within60 pct | 84.442 | % | 213,667 | `dist_bin=200-500` |
| Số mẫu | 376,004 | mẫu |  | `dist_bin=500-1k` |
| baseline mae s | 68.233 | s | 376,004 | `dist_bin=500-1k` |
| baseline median ae s | 52.862 | s | 376,004 | `dist_bin=500-1k` |
| baseline p90 ae s | 120.157 | s | 376,004 | `dist_bin=500-1k` |
| baseline bias s | 17.049 | s | 376,004 | `dist_bin=500-1k` |
| baseline wape pct | 45.942 | % | 376,004 | `dist_bin=500-1k` |
| baseline within60 pct | 56.286 | % | 376,004 | `dist_bin=500-1k` |
| model mae s | 49.636 | s | 376,004 | `dist_bin=500-1k` |
| model median ae s | 29.082 | s | 376,004 | `dist_bin=500-1k` |
| model p90 ae s | 99.347 | s | 376,004 | `dist_bin=500-1k` |
| model bias s | -19.343 | s | 376,004 | `dist_bin=500-1k` |
| model wape pct | 33.421 | % | 376,004 | `dist_bin=500-1k` |
| model within60 pct | 77.202 | % | 376,004 | `dist_bin=500-1k` |
| Số mẫu | 274,664 | mẫu |  | `dist_bin=1k-2k` |
| baseline mae s | 78.869 | s | 274,664 | `dist_bin=1k-2k` |
| baseline median ae s | 58.166 | s | 274,664 | `dist_bin=1k-2k` |
| baseline p90 ae s | 151.409 | s | 274,664 | `dist_bin=1k-2k` |
| baseline bias s | 13.469 | s | 274,664 | `dist_bin=1k-2k` |
| baseline wape pct | 27.407 | % | 274,664 | `dist_bin=1k-2k` |
| baseline within60 pct | 51.414 | % | 274,664 | `dist_bin=1k-2k` |
| model mae s | 60.178 | s | 274,664 | `dist_bin=1k-2k` |
| model median ae s | 37.373 | s | 274,664 | `dist_bin=1k-2k` |
| model p90 ae s | 126.635 | s | 274,664 | `dist_bin=1k-2k` |
| model bias s | -21.174 | s | 274,664 | `dist_bin=1k-2k` |
| model wape pct | 20.912 | % | 274,664 | `dist_bin=1k-2k` |
| model within60 pct | 68.418 | % | 274,664 | `dist_bin=1k-2k` |
| Số mẫu | 530,379 | mẫu |  | `dist_bin=2k-5k` |
| baseline mae s | 118.094 | s | 530,379 | `dist_bin=2k-5k` |
| baseline median ae s | 76.987 | s | 530,379 | `dist_bin=2k-5k` |
| baseline p90 ae s | 254.413 | s | 530,379 | `dist_bin=2k-5k` |
| baseline bias s | -16.195 | s | 530,379 | `dist_bin=2k-5k` |
| baseline wape pct | 17.216 | % | 530,379 | `dist_bin=2k-5k` |
| baseline within60 pct | 40.401 | % | 530,379 | `dist_bin=2k-5k` |
| model mae s | 94.019 | s | 530,379 | `dist_bin=2k-5k` |
| model median ae s | 60.286 | s | 530,379 | `dist_bin=2k-5k` |
| model p90 ae s | 203.7 | s | 530,379 | `dist_bin=2k-5k` |
| model bias s | -32.66 | s | 530,379 | `dist_bin=2k-5k` |
| model wape pct | 13.706 | % | 530,379 | `dist_bin=2k-5k` |
| model within60 pct | 49.822 | % | 530,379 | `dist_bin=2k-5k` |
| Số mẫu | 304,340 | mẫu |  | `dist_bin=>5k` |
| baseline mae s | 178.132 | s | 304,340 | `dist_bin=>5k` |
| baseline median ae s | 112.461 | s | 304,340 | `dist_bin=>5k` |
| baseline p90 ae s | 403.922 | s | 304,340 | `dist_bin=>5k` |
| baseline bias s | -50.708 | s | 304,340 | `dist_bin=>5k` |
| baseline wape pct | 13.567 | % | 304,340 | `dist_bin=>5k` |
| baseline within60 pct | 29.219 | % | 304,340 | `dist_bin=>5k` |
| model mae s | 139.168 | s | 304,340 | `dist_bin=>5k` |
| model median ae s | 91.394 | s | 304,340 | `dist_bin=>5k` |
| model p90 ae s | 301.942 | s | 304,340 | `dist_bin=>5k` |
| model bias s | -51.377 | s | 304,340 | `dist_bin=>5k` |
| model wape pct | 10.599 | % | 304,340 | `dist_bin=>5k` |
| model within60 pct | 35.175 | % | 304,340 | `dist_bin=>5k` |

#### `test-error-by-bracket.csv`

*Sai số test theo độ rộng bracket* — tập test 13–19/11

- Nhóm: `test-20261113-1119` · Nguồn: collect_error_slices.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Cùng tập test in-sample

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 81,098 | mẫu |  | `bracket_bin=<=30` |
| baseline mae s | 95.524 | s | 81,098 | `bracket_bin=<=30` |
| baseline median ae s | 58.526 | s | 81,098 | `bracket_bin=<=30` |
| baseline p90 ae s | 208.674 | s | 81,098 | `bracket_bin=<=30` |
| baseline bias s | 1.581 | s | 81,098 | `bracket_bin=<=30` |
| baseline wape pct | 19.236 | % | 81,098 | `bracket_bin=<=30` |
| baseline within60 pct | 50.936 | % | 81,098 | `bracket_bin=<=30` |
| model mae s | 72.254 | s | 81,098 | `bracket_bin=<=30` |
| model median ae s | 38.954 | s | 81,098 | `bracket_bin=<=30` |
| model p90 ae s | 166.631 | s | 81,098 | `bracket_bin=<=30` |
| model bias s | -20.858 | s | 81,098 | `bracket_bin=<=30` |
| model wape pct | 14.55 | % | 81,098 | `bracket_bin=<=30` |
| model within60 pct | 64.281 | % | 81,098 | `bracket_bin=<=30` |
| Số mẫu | 368,170 | mẫu |  | `bracket_bin=30-60` |
| baseline mae s | 98.814 | s | 368,170 | `bracket_bin=30-60` |
| baseline median ae s | 61.436 | s | 368,170 | `bracket_bin=30-60` |
| baseline p90 ae s | 210.307 | s | 368,170 | `bracket_bin=30-60` |
| baseline bias s | -2.015 | s | 368,170 | `bracket_bin=30-60` |
| baseline wape pct | 19.023 | % | 368,170 | `bracket_bin=30-60` |
| baseline within60 pct | 49.04 | % | 368,170 | `bracket_bin=30-60` |
| model mae s | 76.547 | s | 368,170 | `bracket_bin=30-60` |
| model median ae s | 41.774 | s | 368,170 | `bracket_bin=30-60` |
| model p90 ae s | 173.049 | s | 368,170 | `bracket_bin=30-60` |
| model bias s | -24.122 | s | 368,170 | `bracket_bin=30-60` |
| model wape pct | 14.736 | % | 368,170 | `bracket_bin=30-60` |
| model within60 pct | 62.159 | % | 368,170 | `bracket_bin=30-60` |
| Số mẫu | 1,314,037 | mẫu |  | `bracket_bin=60-90` |
| baseline mae s | 101.045 | s | 1,314,037 | `bracket_bin=60-90` |
| baseline median ae s | 61.321 | s | 1,314,037 | `bracket_bin=60-90` |
| baseline p90 ae s | 219.908 | s | 1,314,037 | `bracket_bin=60-90` |
| baseline bias s | -9.354 | s | 1,314,037 | `bracket_bin=60-90` |
| baseline wape pct | 19.32 | % | 1,314,037 | `bracket_bin=60-90` |
| baseline within60 pct | 49.119 | % | 1,314,037 | `bracket_bin=60-90` |
| model mae s | 78.612 | s | 1,314,037 | `bracket_bin=60-90` |
| model median ae s | 42.563 | s | 1,314,037 | `bracket_bin=60-90` |
| model p90 ae s | 180.087 | s | 1,314,037 | `bracket_bin=60-90` |
| model bias s | -30.034 | s | 1,314,037 | `bracket_bin=60-90` |
| model wape pct | 15.031 | % | 1,314,037 | `bracket_bin=60-90` |
| model within60 pct | 61.463 | % | 1,314,037 | `bracket_bin=60-90` |

#### `test-distance-curves.csv`

*Đường cong khoảng cách–thời gian* — 3 lượt, tuyến 02

- Nhóm: `test-distance-route02` · Nguồn: collect_test.py (replay tuyến 02)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Chỉ 3 lượt, chỉ tuyến 02

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| eta seconds | 2604.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 4837.4 | m |  | `journey=7868\|target=33` |
| baseline | 1231.371338 |  |  | `journey=7868\|target=33` |
| model | 1368.668579 |  |  | `journey=7868\|target=33` |
| eta seconds | 2469.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 4789.8 | m |  | `journey=7868\|target=33` |
| baseline | 1218.215698 |  |  | `journey=7868\|target=33` |
| model | 1355.487778 |  |  | `journey=7868\|target=33` |
| eta seconds | 1946.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 2235.9 | m |  | `journey=7868\|target=33` |
| baseline | 648.799194 |  |  | `journey=7868\|target=33` |
| model | 799.796448 |  |  | `journey=7868\|target=33` |
| eta seconds | 1104.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 413.2 | m |  | `journey=7868\|target=33` |
| baseline | 136.57753 |  |  | `journey=7868\|target=33` |
| model | 76.418304 |  |  | `journey=7868\|target=33` |
| eta seconds | 944.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 242.9 | m |  | `journey=7868\|target=33` |
| baseline | 80.287224 |  |  | `journey=7868\|target=33` |
| model | 88.545064 |  |  | `journey=7868\|target=33` |
| eta seconds | 779.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 233 | m |  | `journey=7868\|target=33` |
| baseline | 77.014915 |  |  | `journey=7868\|target=33` |
| model | 97.689459 |  |  | `journey=7868\|target=33` |
| eta seconds | 608.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 222.5 | m |  | `journey=7868\|target=33` |
| baseline | 73.544289 |  |  | `journey=7868\|target=33` |
| model | 62.690104 |  |  | `journey=7868\|target=33` |
| eta seconds | 472.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 215 | m |  | `journey=7868\|target=33` |
| baseline | 71.065269 |  |  | `journey=7868\|target=33` |
| model | 55.999007 |  |  | `journey=7868\|target=33` |
| eta seconds | 344.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 197.7 | m |  | `journey=7868\|target=33` |
| baseline | 65.346992 |  |  | `journey=7868\|target=33` |
| model | 51.986928 |  |  | `journey=7868\|target=33` |
| eta seconds | 197.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 173.1 | m |  | `journey=7868\|target=33` |
| baseline | 57.215805 |  |  | `journey=7868\|target=33` |
| model | 82.127226 |  |  | `journey=7868\|target=33` |
| eta seconds | 77.915158 | s |  | `journey=7868\|target=33` |
| bracket before | 1,794,980,740 |  |  | `journey=7868\|target=33` |
| bracket after | 1,794,980,815 |  |  | `journey=7868\|target=33` |
| remaining distance m | 139.3 | m |  | `journey=7868\|target=33` |
| baseline | 46.043682 |  |  | `journey=7868\|target=33` |
| model | 46.415603 |  |  | `journey=7868\|target=33` |
| eta seconds | 2180.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 5580.4 | m |  | `journey=7326\|target=21` |
| baseline | 1437.605957 |  |  | `journey=7326\|target=21` |
| model | 1482.40509 |  |  | `journey=7326\|target=21` |
| eta seconds | 2044.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 5201.8 | m |  | `journey=7326\|target=21` |
| baseline | 1318.565674 |  |  | `journey=7326\|target=21` |
| model | 1320.235658 |  |  | `journey=7326\|target=21` |
| eta seconds | 1364.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 2892.7 | m |  | `journey=7326\|target=21` |
| baseline | 698.227173 |  |  | `journey=7326\|target=21` |
| model | 936.570374 |  |  | `journey=7326\|target=21` |
| eta seconds | 1226.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 2841.7 | m |  | `journey=7326\|target=21` |
| baseline | 688.295776 |  |  | `journey=7326\|target=21` |
| model | 871.164429 |  |  | `journey=7326\|target=21` |
| eta seconds | 1103.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 2056.6 | m |  | `journey=7326\|target=21` |
| baseline | 535.411377 |  |  | `journey=7326\|target=21` |
| model | 714.634659 |  |  | `journey=7326\|target=21` |
| eta seconds | 619.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 699.1 | m |  | `journey=7326\|target=21` |
| baseline | 266.331207 |  |  | `journey=7326\|target=21` |
| model | 555.890594 |  |  | `journey=7326\|target=21` |
| eta seconds | 438.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 594.4 | m |  | `journey=7326\|target=21` |
| baseline | 245.804352 |  |  | `journey=7326\|target=21` |
| model | 618.214386 |  |  | `journey=7326\|target=21` |
| eta seconds | 278.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 392.9 | m |  | `journey=7326\|target=21` |
| baseline | 250.188538 |  |  | `journey=7326\|target=21` |
| model | 372.011429 |  |  | `journey=7326\|target=21` |
| eta seconds | 156.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 292.8 | m |  | `journey=7326\|target=21` |
| baseline | 186.447449 |  |  | `journey=7326\|target=21` |
| model | 194.927704 |  |  | `journey=7326\|target=21` |
| eta seconds | 32.637455 | s |  | `journey=7326\|target=21` |
| bracket before | 1,794,823,526 |  |  | `journey=7326\|target=21` |
| bracket after | 1,794,823,616 |  |  | `journey=7326\|target=21` |
| remaining distance m | 217.5 | m |  | `journey=7326\|target=21` |
| baseline | 138.498367 |  |  | `journey=7326\|target=21` |
| model | 64.100945 |  |  | `journey=7326\|target=21` |
| eta seconds | 2346.040568 | s |  | `journey=6113\|target=32` |
| bracket before | 1,794,531,898 |  |  | `journey=6113\|target=32` |
| bracket after | 1,794,531,973 |  |  | `journey=6113\|target=32` |
| remaining distance m | 5731.8 | m |  | `journey=6113\|target=32` |
| baseline | 1905.000488 |  |  | `journey=6113\|target=32` |
| model | 1778.444267 |  |  | `journey=6113\|target=32` |
| eta seconds | 2192.040568 | s |  | `journey=6113\|target=32` |
| bracket before | 1,794,531,898 |  |  | `journey=6113\|target=32` |
| bracket after | 1,794,531,973 |  |  | `journey=6113\|target=32` |
| remaining distance m | 5260.6 | m |  | `journey=6113\|target=32` |
| baseline | 1762.317627 |  |  | `journey=6113\|target=32` |
| model | 1717.003498 |  |  | `journey=6113\|target=32` |
| eta seconds | 2068.040568 | s |  | `journey=6113\|target=32` |
| bracket before | 1,794,531,898 |  |  | `journey=6113\|target=32` |
| bracket after | 1,794,531,973 |  |  | `journey=6113\|target=32` |
| remaining distance m | 5000.2 | m |  | `journey=6113\|target=32` |
| baseline | 1683.466675 |  |  | `journey=6113\|target=32` |
| model | 1610.205437 |  |  | `journey=6113\|target=32` |
| eta seconds | 1927.040568 | s |  | `journey=6113\|target=32` |
| bracket before | 1,794,531,898 |  |  | `journey=6113\|target=32` |
| bracket after | 1,794,531,973 |  |  | `journey=6113\|target=32` |
| remaining distance m | 4,621 | m |  | `journey=6113\|target=32` |
| baseline | 1568.642212 |  |  | `journey=6113\|target=32` |
| model | 1451.366867 |  |  | `journey=6113\|target=32` |
| eta seconds | 1087.040568 | s |  | `journey=6113\|target=32` |
| bracket before | 1,794,531,898 |  |  | `journey=6113\|target=32` |
| bracket after | 1,794,531,973 |  |  | `journey=6113\|target=32` |
| remaining distance m | 2171.7 | m |  | `journey=6113\|target=32` |
| baseline | 647.108032 |  |  | `journey=6113\|target=32` |
| model | 616.020842 |  |  | `journey=6113\|target=32` |
| eta seconds | 481.040568 | s |  | `journey=6113\|target=32` |
| bracket before | 1,794,531,898 |  |  | `journey=6113\|target=32` |
| bracket after | 1,794,531,973 |  |  | `journey=6113\|target=32` |
| remaining distance m | 847.5 | m |  | `journey=6113\|target=32` |
| baseline | 283.81601 |  |  | `journey=6113\|target=32` |
| model | 215.483055 |  |  | `journey=6113\|target=32` |
| eta seconds | 325.040568 | s |  | `journey=6113\|target=32` |
| bracket before | 1,794,531,898 |  |  | `journey=6113\|target=32` |
| bracket after | 1,794,531,973 |  |  | `journey=6113\|target=32` |
| remaining distance m | 782.4 | m |  | `journey=6113\|target=32` |
| baseline | 294.876862 |  |  | `journey=6113\|target=32` |
| model | 262.181011 |  |  | `journey=6113\|target=32` |
| eta seconds | 161.040568 | s |  | `journey=6113\|target=32` |
| bracket before | 1,794,531,898 |  |  | `journey=6113\|target=32` |
| bracket after | 1,794,531,973 |  |  | `journey=6113\|target=32` |
| remaining distance m | 737.3 | m |  | `journey=6113\|target=32` |
| baseline | 274.997742 |  |  | `journey=6113\|target=32` |
| model | 186.598656 |  |  | `journey=6113\|target=32` |
| eta seconds | 15.040568 | s |  | `journey=6113\|target=32` |
| bracket before | 1,794,531,898 |  |  | `journey=6113\|target=32` |
| bracket after | 1,794,531,973 |  |  | `journey=6113\|target=32` |
| remaining distance m | 230.2 | m |  | `journey=6113\|target=32` |
| baseline | 70.632912 |  |  | `journey=6113\|target=32` |
| model | 21.04686 |  |  | `journey=6113\|target=32` |

### 1.4. Lưu trữ

#### `raw-day.csv`

*Độ phủ raw theo ngày × loại* — data/raw 2026-10-08 → 2026-11-19 (40 ngày)

- Nhóm: `raw-days` · Nguồn: collect_inventory.py (đếm data/raw/)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Đếm dòng vật lý JSONL, không phải bản tin đã khử trùng

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số tệp | 81 | tệp |  | `day=2026-10-08` |
| Dung lượng | 52,490,145 | bytes |  | `day=2026-10-08` |
| physical lines | 138,460 | dòng |  | `day=2026-10-08` |
| Số tệp | 15 | tệp |  | `day=2026-10-08` |
| Dung lượng | 4,097,331 | bytes |  | `day=2026-10-08` |
| physical lines | 3,663 | dòng |  | `day=2026-10-08` |
| Số tệp | 101 | tệp |  | `day=2026-10-09` |
| Dung lượng | 77,932,493 | bytes |  | `day=2026-10-09` |
| physical lines | 199,979 | dòng |  | `day=2026-10-09` |
| Số tệp | 32 | tệp |  | `day=2026-10-09` |
| Dung lượng | 4,060,249 | bytes |  | `day=2026-10-09` |
| physical lines | 4,244 | dòng |  | `day=2026-10-09` |
| Số tệp | 46 | tệp |  | `day=2026-10-10` |
| Dung lượng | 35,390,910 | bytes |  | `day=2026-10-10` |
| physical lines | 91,080 | dòng |  | `day=2026-10-10` |
| Số tệp | 23 | tệp |  | `day=2026-10-10` |
| Dung lượng | 5,098,940 | bytes |  | `day=2026-10-10` |
| physical lines | 4,684 | dòng |  | `day=2026-10-10` |
| Số tệp | 109 | tệp |  | `day=2026-10-11` |
| Dung lượng | 83,864,110 | bytes |  | `day=2026-10-11` |
| physical lines | 215,600 | dòng |  | `day=2026-10-11` |
| Số tệp | 55 | tệp |  | `day=2026-10-11` |
| Dung lượng | 4,274,951 | bytes |  | `day=2026-10-11` |
| physical lines | 4,781 | dòng |  | `day=2026-10-11` |
| Số tệp | 107 | tệp |  | `day=2026-10-12` |
| Dung lượng | 85,100,343 | bytes |  | `day=2026-10-12` |
| physical lines | 218,592 | dòng |  | `day=2026-10-12` |
| Số tệp | 54 | tệp |  | `day=2026-10-12` |
| Dung lượng | 6,433,560 | bytes |  | `day=2026-10-12` |
| physical lines | 6,652 | dòng |  | `day=2026-10-12` |
| Số tệp | 123 | tệp |  | `day=2026-10-13` |
| Dung lượng | 168,850,623 | bytes |  | `day=2026-10-13` |
| physical lines | 432,944 | dòng |  | `day=2026-10-13` |
| Số tệp | 80 | tệp |  | `day=2026-10-13` |
| Dung lượng | 11,047,943 | bytes |  | `day=2026-10-13` |
| physical lines | 11,503 | dòng |  | `day=2026-10-13` |
| Số tệp | 123 | tệp |  | `day=2026-10-14` |
| Dung lượng | 169,017,111 | bytes |  | `day=2026-10-14` |
| physical lines | 433,488 | dòng |  | `day=2026-10-14` |
| Số tệp | 79 | tệp |  | `day=2026-10-14` |
| Dung lượng | 10,822,815 | bytes |  | `day=2026-10-14` |
| physical lines | 11,064 | dòng |  | `day=2026-10-14` |
| Số tệp | 123 | tệp |  | `day=2026-10-15` |
| Dung lượng | 168,663,927 | bytes |  | `day=2026-10-15` |
| physical lines | 432,631 | dòng |  | `day=2026-10-15` |
| Số tệp | 80 | tệp |  | `day=2026-10-15` |
| Dung lượng | 12,521,436 | bytes |  | `day=2026-10-15` |
| physical lines | 12,715 | dòng |  | `day=2026-10-15` |
| Số tệp | 123 | tệp |  | `day=2026-10-16` |
| Dung lượng | 168,873,330 | bytes |  | `day=2026-10-16` |
| physical lines | 433,427 | dòng |  | `day=2026-10-16` |
| Số tệp | 80 | tệp |  | `day=2026-10-16` |
| Dung lượng | 15,918,777 | bytes |  | `day=2026-10-16` |
| physical lines | 15,651 | dòng |  | `day=2026-10-16` |
| Số tệp | 122 | tệp |  | `day=2026-10-17` |
| Dung lượng | 167,421,992 | bytes |  | `day=2026-10-17` |
| physical lines | 430,294 | dòng |  | `day=2026-10-17` |
| Số tệp | 80 | tệp |  | `day=2026-10-17` |
| Dung lượng | 12,218,527 | bytes |  | `day=2026-10-17` |
| physical lines | 12,196 | dòng |  | `day=2026-10-17` |
| Số tệp | 123 | tệp |  | `day=2026-10-18` |
| Dung lượng | 168,592,990 | bytes |  | `day=2026-10-18` |
| physical lines | 433,134 | dòng |  | `day=2026-10-18` |
| Số tệp | 80 | tệp |  | `day=2026-10-18` |
| Dung lượng | 8,038,629 | bytes |  | `day=2026-10-18` |
| physical lines | 9,125 | dòng |  | `day=2026-10-18` |
| Số tệp | 123 | tệp |  | `day=2026-10-19` |
| Dung lượng | 168,861,753 | bytes |  | `day=2026-10-19` |
| physical lines | 433,361 | dòng |  | `day=2026-10-19` |
| Số tệp | 81 | tệp |  | `day=2026-10-19` |
| Dung lượng | 13,114,149 | bytes |  | `day=2026-10-19` |
| physical lines | 13,518 | dòng |  | `day=2026-10-19` |
| Số tệp | 121 | tệp |  | `day=2026-10-20` |
| Dung lượng | 166,127,457 | bytes |  | `day=2026-10-20` |
| physical lines | 426,158 | dòng |  | `day=2026-10-20` |
| Số tệp | 80 | tệp |  | `day=2026-10-20` |
| Dung lượng | 16,238,162 | bytes |  | `day=2026-10-20` |
| physical lines | 16,671 | dòng |  | `day=2026-10-20` |
| Số tệp | 122 | tệp |  | `day=2026-10-21` |
| Dung lượng | 167,690,499 | bytes |  | `day=2026-10-21` |
| physical lines | 429,945 | dòng |  | `day=2026-10-21` |
| Số tệp | 80 | tệp |  | `day=2026-10-21` |
| Dung lượng | 12,957,263 | bytes |  | `day=2026-10-21` |
| physical lines | 13,410 | dòng |  | `day=2026-10-21` |
| Số tệp | 123 | tệp |  | `day=2026-10-22` |
| Dung lượng | 169,070,377 | bytes |  | `day=2026-10-22` |
| physical lines | 433,739 | dòng |  | `day=2026-10-22` |
| Số tệp | 80 | tệp |  | `day=2026-10-22` |
| Dung lượng | 12,194,180 | bytes |  | `day=2026-10-22` |
| physical lines | 12,881 | dòng |  | `day=2026-10-22` |
| Số tệp | 123 | tệp |  | `day=2026-10-23` |
| Dung lượng | 168,974,019 | bytes |  | `day=2026-10-23` |
| physical lines | 433,234 | dòng |  | `day=2026-10-23` |
| Số tệp | 80 | tệp |  | `day=2026-10-23` |
| Dung lượng | 15,362,491 | bytes |  | `day=2026-10-23` |
| physical lines | 15,637 | dòng |  | `day=2026-10-23` |
| Số tệp | 123 | tệp |  | `day=2026-10-24` |
| Dung lượng | 168,775,643 | bytes |  | `day=2026-10-24` |
| physical lines | 433,151 | dòng |  | `day=2026-10-24` |
| Số tệp | 80 | tệp |  | `day=2026-10-24` |
| Dung lượng | 14,213,924 | bytes |  | `day=2026-10-24` |
| physical lines | 14,887 | dòng |  | `day=2026-10-24` |
| Số tệp | 122 | tệp |  | `day=2026-10-25` |
| Dung lượng | 167,353,763 | bytes |  | `day=2026-10-25` |
| physical lines | 430,233 | dòng |  | `day=2026-10-25` |
| Số tệp | 79 | tệp |  | `day=2026-10-25` |
| Dung lượng | 8,480,926 | bytes |  | `day=2026-10-25` |
| physical lines | 10,025 | dòng |  | `day=2026-10-25` |
| Số tệp | 120 | tệp |  | `day=2026-10-26` |
| Dung lượng | 164,476,923 | bytes |  | `day=2026-10-26` |
| physical lines | 422,074 | dòng |  | `day=2026-10-26` |
| Số tệp | 78 | tệp |  | `day=2026-10-26` |
| Dung lượng | 12,310,231 | bytes |  | `day=2026-10-26` |
| physical lines | 13,395 | dòng |  | `day=2026-10-26` |
| Số tệp | 120 | tệp |  | `day=2026-10-27` |
| Dung lượng | 164,818,789 | bytes |  | `day=2026-10-27` |
| physical lines | 422,614 | dòng |  | `day=2026-10-27` |
| Số tệp | 78 | tệp |  | `day=2026-10-27` |
| Dung lượng | 11,395,236 | bytes |  | `day=2026-10-27` |
| physical lines | 12,407 | dòng |  | `day=2026-10-27` |
| Số tệp | 5 | tệp |  | `day=2026-10-31` |
| Dung lượng | 6,809,975 | bytes |  | `day=2026-10-31` |
| physical lines | 17,632 | dòng |  | `day=2026-10-31` |
| Số tệp | 4 | tệp |  | `day=2026-10-31` |
| Dung lượng | 143,924 | bytes |  | `day=2026-10-31` |
| physical lines | 192 | dòng |  | `day=2026-10-31` |
| Số tệp | 122 | tệp |  | `day=2026-11-01` |
| Dung lượng | 166,148,370 | bytes |  | `day=2026-11-01` |
| physical lines | 427,272 | dòng |  | `day=2026-11-01` |
| Số tệp | 80 | tệp |  | `day=2026-11-01` |
| Dung lượng | 7,030,566 | bytes |  | `day=2026-11-01` |
| physical lines | 8,266 | dòng |  | `day=2026-11-01` |
| Số tệp | 120 | tệp |  | `day=2026-11-02` |
| Dung lượng | 163,187,770 | bytes |  | `day=2026-11-02` |
| physical lines | 419,700 | dòng |  | `day=2026-11-02` |
| Số tệp | 80 | tệp |  | `day=2026-11-02` |
| Dung lượng | 11,249,555 | bytes |  | `day=2026-11-02` |
| physical lines | 12,040 | dòng |  | `day=2026-11-02` |
| Số tệp | 118 | tệp |  | `day=2026-11-03` |
| Dung lượng | 160,931,097 | bytes |  | `day=2026-11-03` |
| physical lines | 413,734 | dòng |  | `day=2026-11-03` |
| Số tệp | 80 | tệp |  | `day=2026-11-03` |
| Dung lượng | 11,975,328 | bytes |  | `day=2026-11-03` |
| physical lines | 12,571 | dòng |  | `day=2026-11-03` |
| Số tệp | 121 | tệp |  | `day=2026-11-04` |
| Dung lượng | 165,975,736 | bytes |  | `day=2026-11-04` |
| physical lines | 426,509 | dòng |  | `day=2026-11-04` |
| Số tệp | 80 | tệp |  | `day=2026-11-04` |
| Dung lượng | 12,201,379 | bytes |  | `day=2026-11-04` |
| physical lines | 13,008 | dòng |  | `day=2026-11-04` |
| Số tệp | 122 | tệp |  | `day=2026-11-05` |
| Dung lượng | 167,317,636 | bytes |  | `day=2026-11-05` |
| physical lines | 430,221 | dòng |  | `day=2026-11-05` |
| Số tệp | 80 | tệp |  | `day=2026-11-05` |
| Dung lượng | 12,778,770 | bytes |  | `day=2026-11-05` |
| physical lines | 13,325 | dòng |  | `day=2026-11-05` |
| Số tệp | 83 | tệp |  | `day=2026-11-06` |
| Dung lượng | 113,847,389 | bytes |  | `day=2026-11-06` |
| physical lines | 292,741 | dòng |  | `day=2026-11-06` |
| Số tệp | 56 | tệp |  | `day=2026-11-06` |
| Dung lượng | 12,346,866 | bytes |  | `day=2026-11-06` |
| physical lines | 12,296 | dòng |  | `day=2026-11-06` |
| Số tệp | 110 | tệp |  | `day=2026-11-07` |
| Dung lượng | 152,718,616 | bytes |  | `day=2026-11-07` |
| physical lines | 392,881 | dòng |  | `day=2026-11-07` |
| Số tệp | 70 | tệp |  | `day=2026-11-07` |
| Dung lượng | 14,781,754 | bytes |  | `day=2026-11-07` |
| physical lines | 15,147 | dòng |  | `day=2026-11-07` |
| Số tệp | 119 | tệp |  | `day=2026-11-08` |
| Dung lượng | 216,571,021 | bytes |  | `day=2026-11-08` |
| physical lines | 557,304 | dòng |  | `day=2026-11-08` |
| Số tệp | 80 | tệp |  | `day=2026-11-08` |
| Dung lượng | 8,909,243 | bytes |  | `day=2026-11-08` |
| physical lines | 10,147 | dòng |  | `day=2026-11-08` |
| Số tệp | 117 | tệp |  | `day=2026-11-09` |
| Dung lượng | 223,225,101 | bytes |  | `day=2026-11-09` |
| physical lines | 573,712 | dòng |  | `day=2026-11-09` |
| Số tệp | 79 | tệp |  | `day=2026-11-09` |
| Dung lượng | 20,591,428 | bytes |  | `day=2026-11-09` |
| physical lines | 21,031 | dòng |  | `day=2026-11-09` |
| Số tệp | 118 | tệp |  | `day=2026-11-10` |
| Dung lượng | 229,351,243 | bytes |  | `day=2026-11-10` |
| physical lines | 589,943 | dòng |  | `day=2026-11-10` |
| Số tệp | 77 | tệp |  | `day=2026-11-10` |
| Dung lượng | 15,113,554 | bytes |  | `day=2026-11-10` |
| physical lines | 15,346 | dòng |  | `day=2026-11-10` |
| Số tệp | 118 | tệp |  | `day=2026-11-11` |
| Dung lượng | 242,478,363 | bytes |  | `day=2026-11-11` |
| physical lines | 623,999 | dòng |  | `day=2026-11-11` |
| Số tệp | 79 | tệp |  | `day=2026-11-11` |
| Dung lượng | 14,216,449 | bytes |  | `day=2026-11-11` |
| physical lines | 14,377 | dòng |  | `day=2026-11-11` |
| Số tệp | 103 | tệp |  | `day=2026-11-12` |
| Dung lượng | 203,899,140 | bytes |  | `day=2026-11-12` |
| physical lines | 523,961 | dòng |  | `day=2026-11-12` |
| Số tệp | 70 | tệp |  | `day=2026-11-12` |
| Dung lượng | 14,612,716 | bytes |  | `day=2026-11-12` |
| physical lines | 14,612 | dòng |  | `day=2026-11-12` |
| Số tệp | 118 | tệp |  | `day=2026-11-13` |
| Dung lượng | 237,245,903 | bytes |  | `day=2026-11-13` |

*… còn 40 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `raw-profile-summary.json`

*Hồ sơ bản tin raw một ngày* — data/raw/2026-11-19 (một ngày mẫu)

- Nhóm: `raw-profile-20261119` · Nguồn: collect_raw_profile.py --day 2026-11-19
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Một ngày; trùng lặp xét theo (biển, device_update_time), không khử trùng đầy đủ

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| total | 640,945 |  |  | `bus.total` |
| plates | 730 |  |  | `bus.plates` |
| Số tuyến | 49 | tuyến |  | `bus.routes` |
| Số xe | 777 | xe |  | `bus.vehicles` |
| 0 | 4,351 |  |  | `bus.hours.0` |
| 1 | 383 |  |  | `bus.hours.1` |
| 2 | 2,671 |  |  | `bus.hours.2` |
| 3 | 17,284 |  |  | `bus.hours.3` |
| 4 | 4,646 |  |  | `bus.hours.4` |
| 5 | 30,078 |  |  | `bus.hours.5` |
| 6 | 35,317 |  |  | `bus.hours.6` |
| 7 | 36,100 |  |  | `bus.hours.7` |
| 8 | 41,879 |  |  | `bus.hours.8` |
| 9 | 36,221 |  |  | `bus.hours.9` |
| 10 | 34,303 |  |  | `bus.hours.10` |
| 11 | 34,803 |  |  | `bus.hours.11` |
| 12 | 35,966 |  |  | `bus.hours.12` |
| 13 | 34,717 |  |  | `bus.hours.13` |
| 14 | 34,666 |  |  | `bus.hours.14` |
| 15 | 34,868 |  |  | `bus.hours.15` |
| 16 | 34,850 |  |  | `bus.hours.16` |
| 17 | 35,263 |  |  | `bus.hours.17` |
| 18 | 31,732 |  |  | `bus.hours.18` |
| 19 | 33,927 |  |  | `bus.hours.19` |
| 20 | 37,908 |  |  | `bus.hours.20` |
| 21 | 31,260 |  |  | `bus.hours.21` |
| 22 | 5,607 |  |  | `bus.hours.22` |
| 23 | 12,145 |  |  | `bus.hours.23` |
| ACTIVE VALID | 480,123 |  |  | `bus.quality.ACTIVE_VALID` |
| STALE PING | 85,261 |  |  | `bus.quality.STALE_PING` |
| IDLE DEPOT | 75,172 |  |  | `bus.quality.IDLE_DEPOT` |
| GPS DRIFT JUMP | 311 |  |  | `bus.quality.GPS_DRIFT_JUMP` |
| OUT OF BOUNDS | 78 |  |  | `bus.quality.OUT_OF_BOUNDS` |
| vehicle id | 0 |  |  | `bus.missing.vehicle_id` |
| plate | 0 |  |  | `bus.missing.plate` |
| route id | 0 |  |  | `bus.missing.route_id` |
| lat | 0 |  |  | `bus.missing.lat` |
| lon | 0 |  |  | `bus.missing.lon` |
| speed | 0 |  |  | `bus.missing.speed` |
| direction | 0 |  |  | `bus.missing.direction` |
| heading deg | 0 |  |  | `bus.missing.heading_deg` |
| current station id | 0 |  |  | `bus.missing.current_station_id` |
| next station id | 0 |  |  | `bus.missing.next_station_id` |
| device update time | 0 |  |  | `bus.missing.device_update_time` |
| crawled at | 0 |  |  | `bus.missing.crawled_at` |
| quality status | 0 |  |  | `bus.missing.quality_status` |
| latency p50 s | 60.02 | s |  | `bus.latency_p50_s` |
| latency p95 s | 59605.337 | s |  | `bus.latency_p95_s` |
| latency p99 s | 160093.246 | s |  | `bus.latency_p99_s` |
| latency max s | 229113.431 | s |  | `bus.latency_max_s` |
| duplicate plate time | 146,280 |  |  | `bus.duplicate_plate_time` |
| total | 18,719 |  |  | `incidents.total` |
| Số tuyến | 0 | tuyến |  | `incidents.routes` |

#### `raw-field-missing.csv`

*Tỷ lệ thiếu trường raw* — data/raw/2026-11-19

- Nhóm: `raw-profile-20261119` · Nguồn: collect_raw_profile.py --day 2026-11-19
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Một ngày mẫu

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |
| missing | 0 |  |  | `day=2026-11-19` |
| missing pct | 0 | % |  | `day=2026-11-19` |

#### `raw-hour-profile.csv`

*Số bản ghi raw theo giờ* — data/raw/2026-11-19

- Nhóm: `raw-profile-20261119` · Nguồn: collect_raw_profile.py --day 2026-11-19
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Một ngày mẫu

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| records | 4,351 |  |  | `day=2026-11-19` |
| records | 383 |  |  | `day=2026-11-19` |
| records | 2,671 |  |  | `day=2026-11-19` |
| records | 17,284 |  |  | `day=2026-11-19` |
| records | 4,646 |  |  | `day=2026-11-19` |
| records | 30,078 |  |  | `day=2026-11-19` |
| records | 35,317 |  |  | `day=2026-11-19` |
| records | 36,100 |  |  | `day=2026-11-19` |
| records | 41,879 |  |  | `day=2026-11-19` |
| records | 36,221 |  |  | `day=2026-11-19` |
| records | 34,303 |  |  | `day=2026-11-19` |
| records | 34,803 |  |  | `day=2026-11-19` |
| records | 35,966 |  |  | `day=2026-11-19` |
| records | 34,717 |  |  | `day=2026-11-19` |
| records | 34,666 |  |  | `day=2026-11-19` |
| records | 34,868 |  |  | `day=2026-11-19` |
| records | 34,850 |  |  | `day=2026-11-19` |
| records | 35,263 |  |  | `day=2026-11-19` |
| records | 31,732 |  |  | `day=2026-11-19` |
| records | 33,927 |  |  | `day=2026-11-19` |
| records | 37,908 |  |  | `day=2026-11-19` |
| records | 31,260 |  |  | `day=2026-11-19` |
| records | 5,607 |  |  | `day=2026-11-19` |
| records | 12,145 |  |  | `day=2026-11-19` |

#### `parquet-products.csv`

*Sản phẩm Parquet theo tầng* — data/lakehouse, đọc 29/11

- Nhóm: `lakehouse-20261129` · Nguồn: collect_inventory.py (metadata Parquet)
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Byte là dung lượng nén trên đĩa local, không phải HDFS nhân bản

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số tệp | 1 | tệp |  | `layer=gold` |
| Dung lượng | 2,402,119 | bytes |  | `layer=gold` |
| Số dòng | 169,830 | dòng |  | `layer=gold` |
| row groups | 1 | nhóm |  | `layer=gold` |
| raw column chunk bytes | 3,045,279 | bytes |  | `layer=gold` |
| Số tệp | 48 | tệp |  | `layer=gold` |
| Dung lượng | 1,568,969,030 | bytes |  | `layer=gold` |
| Số dòng | 23,366,292 | dòng |  | `layer=gold` |
| row groups | 52 | nhóm |  | `layer=gold` |
| raw column chunk bytes | 1,804,060,128 | bytes |  | `layer=gold` |
| Số tệp | 46 | tệp |  | `layer=silver` |
| Dung lượng | 25,071,398 | bytes |  | `layer=silver` |
| Số dòng | 1,414,215 | dòng |  | `layer=silver` |
| row groups | 46 | nhóm |  | `layer=silver` |
| raw column chunk bytes | 40,468,617 | bytes |  | `layer=silver` |
| Số tệp | 1,882 | tệp |  | `layer=silver` |
| Dung lượng | 1,133,418,025 | bytes |  | `layer=silver` |
| Số dòng | 10,107,944 | dòng |  | `layer=silver` |
| row groups | 1,882 | nhóm |  | `layer=silver` |
| raw column chunk bytes | 1,442,799,154 | bytes |  | `layer=silver` |

#### `parquet-size-dist.csv`

*Phân bố kích thước tệp Parquet* — data/lakehouse, đọc 29/11

- Nhóm: `lakehouse-20261129` · Nguồn: collect_parquet_stats.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Suy từ parquet-files.csv; byte nén local

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số tệp | 1 | tệp |  | `layer=gold` |
| Dung lượng | 2,402,119 | bytes |  | `layer=gold` |
| Số dòng | 169,830 | dòng |  | `layer=gold` |
| size mib p50 | 2.2908 |  |  | `layer=gold` |
| size mib p95 | 2.2908 |  |  | `layer=gold` |
| size mib max | 2.2908 |  |  | `layer=gold` |
| small files lt1mib | 0 |  |  | `layer=gold` |
| compression ratio p50 | 1.2677 |  |  | `layer=gold` |
| bytes per row mean | 14.14 |  |  | `layer=gold` |
| Số tệp | 48 | tệp |  | `layer=gold` |
| Dung lượng | 1,568,969,030 | bytes |  | `layer=gold` |
| Số dòng | 23,366,292 | dòng |  | `layer=gold` |
| size mib p50 | 30.0849 |  |  | `layer=gold` |
| size mib p95 | 61.1737 |  |  | `layer=gold` |
| size mib max | 73.5893 |  |  | `layer=gold` |
| small files lt1mib | 0 |  |  | `layer=gold` |
| compression ratio p50 | 1.1385 |  |  | `layer=gold` |
| bytes per row mean | 71.97 |  |  | `layer=gold` |
| Số tệp | 46 | tệp |  | `layer=silver` |
| Dung lượng | 25,071,398 | bytes |  | `layer=silver` |
| Số dòng | 1,414,215 | dòng |  | `layer=silver` |
| size mib p50 | 0.5474 |  |  | `layer=silver` |
| size mib p95 | 0.8839 |  |  | `layer=silver` |
| size mib max | 1.1489 |  |  | `layer=silver` |
| small files lt1mib | 45 |  |  | `layer=silver` |
| compression ratio p50 | 1.6278 |  |  | `layer=silver` |
| bytes per row mean | 19.59 |  |  | `layer=silver` |
| Số tệp | 1,882 | tệp |  | `layer=silver` |
| Dung lượng | 1,133,418,025 | bytes |  | `layer=silver` |
| Số dòng | 10,107,944 | dòng |  | `layer=silver` |
| size mib p50 | 0.5446 |  |  | `layer=silver` |
| size mib p95 | 1.0932 |  |  | `layer=silver` |
| size mib max | 1.5006 |  |  | `layer=silver` |
| small files lt1mib | 1,701 |  |  | `layer=silver` |
| compression ratio p50 | 1.2755 |  |  | `layer=silver` |
| bytes per row mean | 586.18 |  |  | `layer=silver` |

#### `parquet-stats-summary.json`

*Tổng hợp Parquet + thời gian cắt phân vùng* — data/lakehouse, đọc 29/11

- Nhóm: `lakehouse-20261129` · Nguồn: collect_parquet_stats.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Thời gian đo cùng máy, cache nóng; 'speedup' là lợi ích cắt phân vùng, không phải tốc độ Spark

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số tệp | 1 | tệp |  | `products[0].files` |
| Dung lượng | 2,402,119 | bytes | 169,830 | `products[0].bytes` |
| Số dòng | 169,830 | dòng |  | `products[0].rows` |
| size mib p50 | 2.2908 |  | 169,830 | `products[0].size_mib_p50` |
| size mib p95 | 2.2908 |  | 169,830 | `products[0].size_mib_p95` |
| size mib max | 2.2908 |  | 169,830 | `products[0].size_mib_max` |
| small files lt1mib | 0 |  | 169,830 | `products[0].small_files_lt1mib` |
| compression ratio p50 | 1.2677 |  | 169,830 | `products[0].compression_ratio_p50` |
| bytes per row mean | 14.14 |  | 169,830 | `products[0].bytes_per_row_mean` |
| Số tệp | 48 | tệp |  | `products[1].files` |
| Dung lượng | 1,568,969,030 | bytes | 23,366,292 | `products[1].bytes` |
| Số dòng | 23,366,292 | dòng |  | `products[1].rows` |
| size mib p50 | 30.0849 |  | 23,366,292 | `products[1].size_mib_p50` |
| size mib p95 | 61.1737 |  | 23,366,292 | `products[1].size_mib_p95` |
| size mib max | 73.5893 |  | 23,366,292 | `products[1].size_mib_max` |
| small files lt1mib | 0 |  | 23,366,292 | `products[1].small_files_lt1mib` |
| compression ratio p50 | 1.1385 |  | 23,366,292 | `products[1].compression_ratio_p50` |
| bytes per row mean | 71.97 |  | 23,366,292 | `products[1].bytes_per_row_mean` |
| Số tệp | 46 | tệp |  | `products[2].files` |
| Dung lượng | 25,071,398 | bytes | 1,414,215 | `products[2].bytes` |
| Số dòng | 1,414,215 | dòng |  | `products[2].rows` |
| size mib p50 | 0.5474 |  | 1,414,215 | `products[2].size_mib_p50` |
| size mib p95 | 0.8839 |  | 1,414,215 | `products[2].size_mib_p95` |
| size mib max | 1.1489 |  | 1,414,215 | `products[2].size_mib_max` |
| small files lt1mib | 45 |  | 1,414,215 | `products[2].small_files_lt1mib` |
| compression ratio p50 | 1.6278 |  | 1,414,215 | `products[2].compression_ratio_p50` |
| bytes per row mean | 19.59 |  | 1,414,215 | `products[2].bytes_per_row_mean` |
| Số tệp | 1,882 | tệp |  | `products[3].files` |
| Dung lượng | 1,133,418,025 | bytes | 10,107,944 | `products[3].bytes` |
| Số dòng | 10,107,944 | dòng |  | `products[3].rows` |
| size mib p50 | 0.5446 |  | 10,107,944 | `products[3].size_mib_p50` |
| size mib p95 | 1.0932 |  | 10,107,944 | `products[3].size_mib_p95` |
| size mib max | 1.5006 |  | 10,107,944 | `products[3].size_mib_max` |
| small files lt1mib | 1,701 |  | 10,107,944 | `products[3].small_files_lt1mib` |
| compression ratio p50 | 1.2755 |  | 10,107,944 | `products[3].compression_ratio_p50` |
| bytes per row mean | 586.18 |  | 10,107,944 | `products[3].bytes_per_row_mean` |
| Tổng số tệp | 1,977 | tệp |  | `total_files` |
| Tổng dung lượng | 2,729,860,572 | bytes |  | `total_bytes` |
| total small files lt1mib | 1,746 | tệp |  | `total_small_files_lt1mib` |
| seconds | 0.3141 | s | 10,107,944 | `partition_timing[0].seconds` |
| Số dòng | 10,107,944 | dòng |  | `partition_timing[0].rows` |
| bytes hint | 1,133,418,025 |  | 10,107,944 | `partition_timing[0].bytes_hint` |
| speedup vs full | 1 | × | 10,107,944 | `partition_timing[0].speedup_vs_full` |
| seconds | 0.0091 | s | 169,114 | `partition_timing[1].seconds` |
| Số dòng | 169,114 | dòng |  | `partition_timing[1].rows` |
| speedup vs full | 34.516 | × | 169,114 | `partition_timing[1].speedup_vs_full` |
| seconds | 0.0009 | s | 9,477 | `partition_timing[2].seconds` |
| Số dòng | 9,477 | dòng |  | `partition_timing[2].rows` |
| speedup vs full | 349 | × | 9,477 | `partition_timing[2].speedup_vs_full` |
| reps | 3 |  |  | `reps` |

#### `parquet-partition-timing.csv`

*Thời gian lọc theo phân vùng* — dataset silver, cùng máy cache nóng

- Nhóm: `lakehouse-20261129` · Nguồn: collect_parquet_stats.py
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Không phải tốc độ Spark tổng quát

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| seconds | 0.3141 | s |  | `plan=full_scan` |
| Số dòng | 10,107,944 | dòng |  | `plan=full_scan` |
| bytes hint | 1,133,418,025 |  |  | `plan=full_scan` |
| speedup vs full | 1 | × |  | `plan=full_scan` |
| seconds | 0.0091 | s |  | `plan=route_partition` |
| Số dòng | 169,114 | dòng |  | `plan=route_partition` |
| speedup vs full | 34.516 | × |  | `plan=route_partition` |
| seconds | 0.0009 | s |  | `plan=route_day_partition` |
| Số dòng | 9,477 | dòng |  | `plan=route_day_partition` |
| speedup vs full | 349 | × |  | `plan=route_day_partition` |

### 1.5. Hạ tầng

#### `cluster-summary.json`

*Cấu hình cụm* — một ảnh chụp cấu hình

- Nhóm: `infra-20261129` · Nguồn: data/metadata/hust_cluster_config.json
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Một ảnh chụp, không phải chuỗi thời gian

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| total vehicles | 904 | xe |  | `total_vehicles` |
| Số tuyến | 49 | tuyến |  | `routes` |
| Số xe | 904 | xe |  | `vehicles` |

#### `catalog-health.csv`

*Sức khỏe danh mục* — một ảnh chụp

- Nhóm: `infra-20261129` · Nguồn: data/metadata/daily_catalog_health.json
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Một ảnh chụp, không phải chuỗi thời gian

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| total configured | 904 |  |  | `timestamp=2026-11-29 05:00:27` |
| active rolling | 446 |  |  | `timestamp=2026-11-29 05:00:27` |
| depot idle | 372 |  |  | `timestamp=2026-11-29 05:00:27` |
| stale frozen | 77 |  |  | `timestamp=2026-11-29 05:00:27` |
| offline | 0 |  |  | `timestamp=2026-11-29 05:00:27` |
| reassigned count | 0 | mục |  | `timestamp=2026-11-29 05:00:27` |
| newly added count | 25 | mục |  | `timestamp=2026-11-29 05:00:27` |
| pruned zombies count | 16 | mục |  | `timestamp=2026-11-29 05:00:27` |

#### `tomtom-quota.csv`

*Hạn ngạch TomTom đã dùng* — một ảnh chụp

- Nhóm: `infra-20261129` · Nguồn: data/metadata/tomtom_quota_tracker.json
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Một ảnh chụp, không phải chuỗi thời gian

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| flow daily budget | 0 |  |  | `date=2026-11-29` |
| flow monthly limit | 0 |  |  | `date=2026-11-29` |
| flow used today | 0 |  |  | `date=2026-11-29` |
| flow used month | 0 |  |  | `date=2026-11-29` |
| flow remaining today | 0 |  |  | `date=2026-11-29` |
| flow remaining month | 0 |  |  | `date=2026-11-29` |
| incident daily budget | 80 |  |  | `date=2026-11-29` |
| incident monthly limit | 2,500 |  |  | `date=2026-11-29` |
| incident used today | 26 |  |  | `date=2026-11-29` |
| incident used month | 2,164 |  |  | `date=2026-11-29` |
| incident remaining today | 54 |  |  | `date=2026-11-29` |
| incident remaining month | 336 |  |  | `date=2026-11-29` |

#### `timbus-anchors-summary.csv`

*Tổng hợp neo TimBus* — cấu hình neo theo tuyến/chiều

- Nhóm: `timbus-20261129` · Nguồn: timbus_hanoi.sqlite
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Ảnh chụp cấu hình, không phải lưu lượng quét live

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| route directions | 160 |  |  | `timbus_enabled=0` |
| route directions | 192 |  |  | `timbus_enabled=1` |

#### `timbus-routes.csv`

*Danh mục đội xe TimBus* — danh mục 129 đội xe

- Nhóm: `timbus-20261129` · Nguồn: timbus_hanoi.sqlite
- Đo lúc: 2026-11-29 · Độ tươi: **fresh** · Trích được: có
- Lưu ý: Ảnh chụp danh mục; cost/frequency là metadata nhà cung cấp

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| enterprise id | 2,096 |  |  | `fleet_id=1` |
| fleet code | 1 |  |  | `fleet_id=1` |
| bus count | 17 | mục |  | `fleet_id=1` |
| cost | 7,000 |  |  | `fleet_id=1` |
| anomaly go | 22,400 |  |  | `fleet_id=1` |
| anomaly return | 21,000 |  |  | `fleet_id=1` |
| enterprise id | 2,107 |  |  | `fleet_id=2` |
| fleet code | 2 |  |  | `fleet_id=2` |
| bus count | 28 | mục |  | `fleet_id=2` |
| cost | 7,000 |  |  | `fleet_id=2` |
| anomaly go | 17,500 |  |  | `fleet_id=2` |
| anomaly return | 16,600 |  |  | `fleet_id=2` |
| enterprise id | 2,096 |  |  | `fleet_id=3` |
| bus count | 13 | mục |  | `fleet_id=3` |
| cost | 7,000 |  |  | `fleet_id=3` |
| anomaly go | 13,900 |  |  | `fleet_id=3` |
| anomaly return | 15,900 |  |  | `fleet_id=3` |
| enterprise id | 2,104 |  |  | `fleet_id=4` |
| fleet code | 4 |  |  | `fleet_id=4` |
| bus count | 13 | mục |  | `fleet_id=4` |
| cost | 7,000 |  |  | `fleet_id=4` |
| anomaly go | 17,300 |  |  | `fleet_id=4` |
| anomaly return | 15,200 |  |  | `fleet_id=4` |
| enterprise id | 2,097 |  |  | `fleet_id=5` |
| fleet code | 5 |  |  | `fleet_id=5` |
| bus count | 9 | mục |  | `fleet_id=5` |
| cost | 7,000 |  |  | `fleet_id=5` |
| anomaly go | 17,900 |  |  | `fleet_id=5` |
| anomaly return | 19,000 |  |  | `fleet_id=5` |
| enterprise id | 2,096 |  |  | `fleet_id=6` |
| bus count | 17 | mục |  | `fleet_id=6` |
| cost | 9,000 |  |  | `fleet_id=6` |
| anomaly go | 34,300 |  |  | `fleet_id=6` |
| anomaly return | 34,100 |  |  | `fleet_id=6` |
| enterprise id | 2,098 |  |  | `fleet_id=7` |
| fleet code | 7 |  |  | `fleet_id=7` |
| bus count | 15 | mục |  | `fleet_id=7` |
| cost | 8,000 |  |  | `fleet_id=7` |
| anomaly go | 27,500 |  |  | `fleet_id=7` |
| anomaly return | 26,800 |  |  | `fleet_id=7` |
| enterprise id | 2,103 |  |  | `fleet_id=8` |
| bus count | 13 | mục |  | `fleet_id=8` |
| cost | 7,000 |  |  | `fleet_id=8` |
| anomaly go | 19,000 |  |  | `fleet_id=8` |
| anomaly return | 18,500 |  |  | `fleet_id=8` |
| enterprise id | 2,106 |  |  | `fleet_id=10` |
| bus count | 13 | mục |  | `fleet_id=10` |
| cost | 7,000 |  |  | `fleet_id=10` |
| anomaly go | 17,900 |  |  | `fleet_id=10` |
| anomaly return | 17,600 |  |  | `fleet_id=10` |
| enterprise id | 2,096 |  |  | `fleet_id=11` |
| fleet code | 11 |  |  | `fleet_id=11` |
| bus count | 12 | mục |  | `fleet_id=11` |
| cost | 7,000 |  |  | `fleet_id=11` |
| anomaly go | 18,100 |  |  | `fleet_id=11` |
| anomaly return | 19,500 |  |  | `fleet_id=11` |
| enterprise id | 2,101 |  |  | `fleet_id=12` |
| fleet code | 12 |  |  | `fleet_id=12` |
| bus count | 14 | mục |  | `fleet_id=12` |
| cost | 7,000 |  |  | `fleet_id=12` |
| anomaly go | 21,200 |  |  | `fleet_id=12` |
| anomaly return | 22,600 |  |  | `fleet_id=12` |
| enterprise id | 2,097 |  |  | `fleet_id=13` |
| fleet code | 13 |  |  | `fleet_id=13` |
| bus count | 7 | mục |  | `fleet_id=13` |
| cost | 7,000 |  |  | `fleet_id=13` |
| anomaly go | 14,600 |  |  | `fleet_id=13` |
| anomaly return | 14,200 |  |  | `fleet_id=13` |
| enterprise id | 2,099 |  |  | `fleet_id=14` |
| fleet code | 14 |  |  | `fleet_id=14` |
| bus count | 12 | mục |  | `fleet_id=14` |
| cost | 7,000 |  |  | `fleet_id=14` |
| anomaly go | 14,600 |  |  | `fleet_id=14` |
| anomaly return | 14,200 |  |  | `fleet_id=14` |
| enterprise id | 2,096 |  |  | `fleet_id=15` |
| fleet code | 15 |  |  | `fleet_id=15` |
| bus count | 20 | mục |  | `fleet_id=15` |
| cost | 9,000 |  |  | `fleet_id=15` |
| anomaly go | 38,100 |  |  | `fleet_id=15` |
| anomaly return | 37,400 |  |  | `fleet_id=15` |
| enterprise id | 2,096 |  |  | `fleet_id=17` |
| fleet code | 17 |  |  | `fleet_id=17` |
| bus count | 20 | mục |  | `fleet_id=17` |
| cost | 9,000 |  |  | `fleet_id=17` |
| anomaly go | 34,700 |  |  | `fleet_id=17` |
| anomaly return | 34,200 |  |  | `fleet_id=17` |
| enterprise id | 2,099 |  |  | `fleet_id=18` |
| fleet code | 18 |  |  | `fleet_id=18` |
| bus count | 11 | mục |  | `fleet_id=18` |
| cost | 7,000 |  |  | `fleet_id=18` |
| anomaly go | 18,200 |  |  | `fleet_id=18` |
| anomaly return | 20,100 |  |  | `fleet_id=18` |
| enterprise id | 2,103 |  |  | `fleet_id=19` |
| fleet code | 19 |  |  | `fleet_id=19` |
| bus count | 18 | mục |  | `fleet_id=19` |
| cost | 8,000 |  |  | `fleet_id=19` |
| anomaly go | 25,800 |  |  | `fleet_id=19` |
| anomaly return | 26,900 |  |  | `fleet_id=19` |
| enterprise id | 2,097 |  |  | `fleet_id=20` |
| bus count | 7 | mục |  | `fleet_id=20` |
| cost | 7,000 |  |  | `fleet_id=20` |
| anomaly go | 15,700 |  |  | `fleet_id=20` |
| anomaly return | 17,200 |  |  | `fleet_id=20` |
| enterprise id | 2,103 |  |  | `fleet_id=21` |
| bus count | 7 | mục |  | `fleet_id=21` |
| cost | 7,000 |  |  | `fleet_id=21` |
| anomaly go | 15,800 |  |  | `fleet_id=21` |
| anomaly return | 16,800 |  |  | `fleet_id=21` |
| enterprise id | 2,105 |  |  | `fleet_id=22` |
| bus count | 17 | mục |  | `fleet_id=22` |
| cost | 7,000 |  |  | `fleet_id=22` |
| anomaly go | 17,500 |  |  | `fleet_id=22` |
| anomaly return | 16,900 |  |  | `fleet_id=22` |
| enterprise id | 2,096 |  |  | `fleet_id=23` |
| fleet code | 23 |  |  | `fleet_id=23` |
| bus count | 11 | mục |  | `fleet_id=23` |
| cost | 7,000 |  |  | `fleet_id=23` |
| anomaly go | 15,500 |  |  | `fleet_id=23` |
| anomaly return | 18,200 |  |  | `fleet_id=23` |
| enterprise id | 2,104 |  |  | `fleet_id=24` |
| fleet code | 24 |  |  | `fleet_id=24` |
| bus count | 8 | mục |  | `fleet_id=24` |
| cost | 7,000 |  |  | `fleet_id=24` |
| anomaly go | 15,400 |  |  | `fleet_id=24` |
| anomaly return | 14,700 |  |  | `fleet_id=24` |
| enterprise id | 2,098 |  |  | `fleet_id=25` |
| fleet code | 25 |  |  | `fleet_id=25` |
| bus count | 13 | mục |  | `fleet_id=25` |
| cost | 8,000 |  |  | `fleet_id=25` |
| anomaly go | 28,900 |  |  | `fleet_id=25` |
| anomaly return | 27,400 |  |  | `fleet_id=25` |
| enterprise id | 2,099 |  |  | `fleet_id=26` |
| fleet code | 26 |  |  | `fleet_id=26` |
| bus count | 25 | mục |  | `fleet_id=26` |
| cost | 7,000 |  |  | `fleet_id=26` |
| anomaly go | 17,000 |  |  | `fleet_id=26` |
| anomaly return | 17,100 |  |  | `fleet_id=26` |
| enterprise id | 2,098 |  |  | `fleet_id=27` |
| fleet code | 27 |  |  | `fleet_id=27` |
| bus count | 27 | mục |  | `fleet_id=27` |
| cost | 7,000 |  |  | `fleet_id=27` |
| anomaly go | 21,400 |  |  | `fleet_id=27` |
| anomaly return | 20,800 |  |  | `fleet_id=27` |
| enterprise id | 2,097 |  |  | `fleet_id=28` |
| fleet code | 28 |  |  | `fleet_id=28` |
| bus count | 15 | mục |  | `fleet_id=28` |
| cost | 7,000 |  |  | `fleet_id=28` |
| anomaly go | 21,300 |  |  | `fleet_id=28` |
| anomaly return | 21,000 |  |  | `fleet_id=28` |
| enterprise id | 2,097 |  |  | `fleet_id=29` |
| fleet code | 29 |  |  | `fleet_id=29` |
| bus count | 14 | mục |  | `fleet_id=29` |
| cost | 7,000 |  |  | `fleet_id=29` |
| anomaly go | 24,400 |  |  | `fleet_id=29` |
| anomaly return | 25,200 |  |  | `fleet_id=29` |
| enterprise id | 2,099 |  |  | `fleet_id=30` |
| fleet code | 30 |  |  | `fleet_id=30` |
| bus count | 15 | mục |  | `fleet_id=30` |
| cost | 7,000 |  |  | `fleet_id=30` |
| anomaly go | 15,700 |  |  | `fleet_id=30` |
| anomaly return | 16,900 |  |  | `fleet_id=30` |
| enterprise id | 2,096 |  |  | `fleet_id=31` |
| fleet code | 31 |  |  | `fleet_id=31` |
| bus count | 14 | mục |  | `fleet_id=31` |
| cost | 7,000 |  |  | `fleet_id=31` |
| anomaly go | 19,500 |  |  | `fleet_id=31` |
| anomaly return | 19,300 |  |  | `fleet_id=31` |
| enterprise id | 2,105 |  |  | `fleet_id=32` |
| fleet code | 32 |  |  | `fleet_id=32` |
| bus count | 28 | mục |  | `fleet_id=32` |
| cost | 7,000 |  |  | `fleet_id=32` |
| anomaly go | 18,000 |  |  | `fleet_id=32` |
| anomaly return | 18,000 |  |  | `fleet_id=32` |
| enterprise id | 2,101 |  |  | `fleet_id=33` |
| fleet code | 33 |  |  | `fleet_id=33` |
| bus count | 10 | mục |  | `fleet_id=33` |
| cost | 7,000 |  |  | `fleet_id=33` |
| anomaly go | 21,000 |  |  | `fleet_id=33` |
| anomaly return | 20,800 |  |  | `fleet_id=33` |
| enterprise id | 2,098 |  |  | `fleet_id=34` |
| fleet code | 34 |  |  | `fleet_id=34` |
| bus count | 18 | mục |  | `fleet_id=34` |
| cost | 7,000 |  |  | `fleet_id=34` |
| anomaly go | 18,400 |  |  | `fleet_id=34` |
| anomaly return | 17,400 |  |  | `fleet_id=34` |
| enterprise id | 2,098 |  |  | `fleet_id=35` |
| bus count | 10 | mục |  | `fleet_id=35` |
| cost | 7,000 |  |  | `fleet_id=35` |
| anomaly go | 18,800 |  |  | `fleet_id=35` |
| anomaly return | 18,500 |  |  | `fleet_id=35` |
| enterprise id | 2,096 |  |  | `fleet_id=36` |
| fleet code | 36 |  |  | `fleet_id=36` |
| bus count | 9 | mục |  | `fleet_id=36` |
| cost | 7,000 |  |  | `fleet_id=36` |
| anomaly go | 11,500 |  |  | `fleet_id=36` |
| anomaly return | 12,900 |  |  | `fleet_id=36` |
| enterprise id | 2,103 |  |  | `fleet_id=37` |
| fleet code | 37 |  |  | `fleet_id=37` |
| bus count | 12 | mục |  | `fleet_id=37` |
| cost | 7,000 |  |  | `fleet_id=37` |

*… còn 525 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

## 2. Số tham chiếu (reference — không thay số hiện hành)

### 2.1. Live ETA

#### `live-errors.csv`

*Sai số phiên live 17/11 (cũ)* — 14 lượt qua trạm, 11 xe, 1.145 dòng dự báo

- Nhóm: `live-20261117` · Nguồn: archive/.../live_raw_20261117
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Mẫu realtime quá mỏng; mốc 10 trạm có 0 dòng; KHÔNG dùng thay phiên 29/11

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 1,145 | mẫu |  | `hops=all` |
| events | 14 |  | 1,145 | `hops=all` |
| mae s | 33.653991 | s | 1,145 | `hops=all` |
| p90 ae s | 75.489015 | s | 1,145 | `hops=all` |
| bias s | 5.565741 | s | 1,145 | `hops=all` |
| WAPE | 12.19816 | % | 1,145 | `hops=all` |
| n pct | 1,060 | % | 1,145 | `hops=all` |
| MAPE (actual ≥ 30s) | 14.433745 | % | 1,145 | `hops=all` |
| Số mẫu | 245 | mẫu |  | `hops=1` |
| events | 14 |  | 245 | `hops=1` |
| mae s | 13.018651 | s | 245 | `hops=1` |
| p90 ae s | 27.450383 | s | 245 | `hops=1` |
| bias s | 2.374421 | s | 245 | `hops=1` |
| WAPE | 24.628421 | % | 245 | `hops=1` |
| n pct | 160 | % | 245 | `hops=1` |
| MAPE (actual ≥ 30s) | 20.721204 | % | 245 | `hops=1` |
| Số mẫu | 222 | mẫu |  | `hops=2` |
| events | 12 |  | 222 | `hops=2` |
| mae s | 16.368219 | s | 222 | `hops=2` |
| p90 ae s | 30.845893 | s | 222 | `hops=2` |
| bias s | 1.804853 | s | 222 | `hops=2` |
| WAPE | 12.552219 | % | 222 | `hops=2` |
| n pct | 222 | % | 222 | `hops=2` |
| MAPE (actual ≥ 30s) | 13.857831 | % | 222 | `hops=2` |
| Số mẫu | 117 | mẫu |  | `hops=5` |
| events | 7 |  | 117 | `hops=5` |
| mae s | 44.179582 | s | 117 | `hops=5` |
| p90 ae s | 162.578872 | s | 117 | `hops=5` |
| bias s | 23.885993 | s | 117 | `hops=5` |
| WAPE | 10.676943 | % | 117 | `hops=5` |
| n pct | 117 | % | 117 | `hops=5` |
| MAPE (actual ≥ 30s) | 12.138412 | % | 117 | `hops=5` |
| Số mẫu | 0 | mẫu |  | `hops=10` |
| events | 0 |  | 0 | `hops=10` |

### 2.2. Mô hình & sai số

#### `model-profile.json`

*Hồ sơ mô hình v3* — mô hình đã huấn luyện

- Nhóm: `model-v3-manifest` · Nguồn: causal_eta_v3/model.json + manifest
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Manifest sinh 26–27/11 → tham chiếu

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| file bytes | 26,766,013 | bytes |  | `file_bytes` |
| serialized xgboost version | 3 |  |  | `serialized_xgboost_version[0]` |
| serialized xgboost version | 3 |  |  | `serialized_xgboost_version[1]` |
| serialized xgboost version | 0 |  |  | `serialized_xgboost_version[2]` |
| observed max depth | 6 |  |  | `observed_max_depth` |
| Số cây | 3,000 |  |  | `trees` |
| Tổng số nút | 372,184 | nút |  | `total_nodes` |
| Số feature | 40 |  |  | `features` |
| Vòng dừng sớm | 2,995 |  |  | `best_iteration` |
| no valid | đúng | bool |  | `no_valid` |
| early stopped on test | đúng | bool |  | `early_stopped_on_test` |

#### `model-importance.csv`

*Độ quan trọng feature* — 40 feature

- Nhóm: `model-v3-manifest` · Nguồn: causal_eta_v3/model.json
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Gain là thống kê huấn luyện, không phải nhân quả

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| splits | 858 |  |  | `feature=n_buses_in_corridor_ahead` |
| mean gain | 3659.615967 |  |  | `feature=n_buses_in_corridor_ahead` |
| splits | 3,465 |  |  | `feature=baseline_eta_p50_sec` |
| mean gain | 2385.724121 |  |  | `feature=baseline_eta_p50_sec` |
| splits | 2,828 |  |  | `feature=inc_ahead_total_delay_sec` |
| mean gain | 1414.449463 |  |  | `feature=inc_ahead_total_delay_sec` |
| splits | 1,606 |  |  | `feature=n_stations_ahead` |
| mean gain | 977.386963 |  |  | `feature=n_stations_ahead` |
| splits | 3,816 |  |  | `feature=baseline_eta_mean_minus_p50_sec` |
| mean gain | 832.688721 |  |  | `feature=baseline_eta_mean_minus_p50_sec` |
| splits | 5,380 |  |  | `feature=lead_bus_dist_ahead_m` |
| mean gain | 665.811829 |  |  | `feature=lead_bus_dist_ahead_m` |
| splits | 2,796 |  |  | `feature=follow_bus_dist_behind_m` |
| mean gain | 589.525452 |  |  | `feature=follow_bus_dist_behind_m` |
| splits | 4,182 |  |  | `feature=baseline_eta_rss_std_sec` |
| mean gain | 489.047058 |  |  | `feature=baseline_eta_rss_std_sec` |
| splits | 2,616 |  |  | `feature=n_active_buses_on_route` |
| mean gain | 474.435822 |  |  | `feature=n_active_buses_on_route` |
| splits | 2,381 |  |  | `feature=baseline_eta_p90_minus_p10_sec` |
| mean gain | 410.416473 |  |  | `feature=baseline_eta_p90_minus_p10_sec` |
| splits | 3,356 |  |  | `feature=lead_bus_speed_ratio` |
| mean gain | 403.955719 |  |  | `feature=lead_bus_speed_ratio` |
| splits | 6,351 |  |  | `feature=cos_time` |
| mean gain | 352.527069 |  |  | `feature=cos_time` |
| splits | 1,031 |  |  | `feature=baseline_eta_p90_sec` |
| mean gain | 320.087769 |  |  | `feature=baseline_eta_p90_sec` |
| splits | 8,571 |  |  | `feature=baseline_max_seg_p90_sec` |
| mean gain | 318.344391 |  |  | `feature=baseline_max_seg_p90_sec` |
| splits | 7,260 |  |  | `feature=sin_time` |
| mean gain | 263.282623 |  |  | `feature=sin_time` |
| splits | 4,430 |  |  | `feature=day_of_week` |
| mean gain | 262.55249 |  |  | `feature=day_of_week` |
| splits | 4,008 |  |  | `feature=day_type` |
| mean gain | 257.221069 |  |  | `feature=day_type` |
| splits | 43,296 |  |  | `feature=route_id_idx` |
| mean gain | 245.851944 |  |  | `feature=route_id_idx` |
| splits | 25,772 |  |  | `feature=hour_slot` |
| mean gain | 235.848907 |  |  | `feature=hour_slot` |
| splits | 4,419 |  |  | `feature=remaining_distance_m` |
| mean gain | 229.983841 |  |  | `feature=remaining_distance_m` |
| splits | 1,455 |  |  | `feature=inc_dist_to_nearest_m` |
| mean gain | 205.873276 |  |  | `feature=inc_dist_to_nearest_m` |
| splits | 1,190 |  |  | `feature=direction_id` |
| mean gain | 198.613602 |  |  | `feature=direction_id` |
| splits | 1,545 |  |  | `feature=route_station_spacing_m` |
| mean gain | 197.495605 |  |  | `feature=route_station_spacing_m` |
| splits | 2,711 |  |  | `feature=ego_speed_avg_3min_kmh` |
| mean gain | 196.96579 |  |  | `feature=ego_speed_avg_3min_kmh` |
| splits | 1,387 |  |  | `feature=route_base_speed_kmh` |
| mean gain | 182.764786 |  |  | `feature=route_base_speed_kmh` |
| splits | 5,628 |  |  | `feature=s_bus_m` |
| mean gain | 174.49118 |  |  | `feature=s_bus_m` |
| splits | 4,539 |  |  | `feature=dist_to_next_station_m` |
| mean gain | 165.711533 |  |  | `feature=dist_to_next_station_m` |
| splits | 3,066 |  |  | `feature=baseline_eta_p10_sec` |
| mean gain | 151.085114 |  |  | `feature=baseline_eta_p10_sec` |
| splits | 2,624 |  |  | `feature=inc_ahead_jam_length_m` |
| mean gain | 148.80368 |  |  | `feature=inc_ahead_jam_length_m` |
| splits | 2,626 |  |  | `feature=current_station_order` |
| mean gain | 141.628738 |  |  | `feature=current_station_order` |
| splits | 1,915 |  |  | `feature=ego_speed_avg_5min_kmh` |
| mean gain | 140.608246 |  |  | `feature=ego_speed_avg_5min_kmh` |
| splits | 2,053 |  |  | `feature=s_target_m` |
| mean gain | 140.1064 |  |  | `feature=s_target_m` |
| splits | 5,115 |  |  | `feature=progress_ratio` |
| mean gain | 133.382263 |  |  | `feature=progress_ratio` |
| splits | 2,687 |  |  | `feature=target_progress_ratio` |
| mean gain | 127.232788 |  |  | `feature=target_progress_ratio` |
| splits | 1,009 |  |  | `feature=baseline_eta_mean_sec` |
| mean gain | 126.944405 |  |  | `feature=baseline_eta_mean_sec` |
| splits | 1,209 |  |  | `feature=baseline_tier0_frac` |
| mean gain | 123.805794 |  |  | `feature=baseline_tier0_frac` |
| splits | 1,505 |  |  | `feature=target_station_order` |
| mean gain | 104.481987 |  |  | `feature=target_station_order` |
| splits | 997 |  |  | `feature=lead_bus_speed_kmh` |
| mean gain | 83.113899 |  |  | `feature=lead_bus_speed_kmh` |
| splits | 1,319 |  |  | `feature=follow_bus_speed_kmh` |
| mean gain | 82.528778 |  |  | `feature=follow_bus_speed_kmh` |
| splits | 1,590 |  |  | `feature=inc_info_age_sec` |
| mean gain | 77.711555 |  |  | `feature=inc_info_age_sec` |

#### `v3-evaluation.json`

*Đánh giá mô hình v3 (manifest)* — tập đánh giá trùng phần early stopping

- Nhóm: `model-v3-manifest` · Nguồn: causal_eta_v3/manifest.json
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Manifest sinh 27/11 → tham chiếu; tập đánh giá in-sample theo lựa chọn vòng

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số dòng | 8,306,167 | count |  | `evaluation.overall.baseline.rows` |
| MAE | 179.722687 | s | 8,306,167 | `evaluation.overall.baseline.mae` |
| Trung vị sai số tuyệt đối | 99.510902 | s | 8,306,167 | `evaluation.overall.baseline.median_ae` |
| P90 sai số | 425.573975 | s | 8,306,167 | `evaluation.overall.baseline.p90_ae` |
| Bias | -58.287506 | s | 8,306,167 | `evaluation.overall.baseline.bias` |
| crossings | 683,178 | count | 8,306,167 | `evaluation.overall.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 129.892349 | s | 8,306,167 | `evaluation.overall.baseline.crossing_balanced_mae` |
| Số dòng | 8,306,167 | count |  | `evaluation.overall.model.rows` |
| MAE | 138.912369 | s | 8,306,167 | `evaluation.overall.model.mae` |
| Trung vị sai số tuyệt đối | 80.760986 | s | 8,306,167 | `evaluation.overall.model.median_ae` |
| P90 sai số | 322.413428 | s | 8,306,167 | `evaluation.overall.model.p90_ae` |
| Bias | -49.480434 | s | 8,306,167 | `evaluation.overall.model.bias` |
| crossings | 683,178 | count | 8,306,167 | `evaluation.overall.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 100.319504 | s | 8,306,167 | `evaluation.overall.model.crossing_balanced_mae` |
| train | 14,260,253 |  |  | `evaluation.rows_by_split.train` |
| validation | 8,306,167 |  |  | `evaluation.rows_by_split.validation` |
| test | 8,306,167 |  |  | `evaluation.rows_by_split.test` |
| Số dòng | 275,951 | count |  | `evaluation.per_route.01.baseline.rows` |
| MAE | 199.065201 | s | 275,951 | `evaluation.per_route.01.baseline.mae` |
| Trung vị sai số tuyệt đối | 114.318848 | s | 275,951 | `evaluation.per_route.01.baseline.median_ae` |
| P90 sai số | 478.204895 | s | 275,951 | `evaluation.per_route.01.baseline.p90_ae` |
| Bias | -100.298126 | s | 275,951 | `evaluation.per_route.01.baseline.bias` |
| crossings | 18,231 | count | 275,951 | `evaluation.per_route.01.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 148.827988 | s | 275,951 | `evaluation.per_route.01.baseline.crossing_balanced_mae` |
| Số dòng | 275,951 | count |  | `evaluation.per_route.01.model.rows` |
| MAE | 149.848862 | s | 275,951 | `evaluation.per_route.01.model.mae` |
| Trung vị sai số tuyệt đối | 93.103638 | s | 275,951 | `evaluation.per_route.01.model.median_ae` |
| P90 sai số | 343.56665 | s | 275,951 | `evaluation.per_route.01.model.p90_ae` |
| Bias | -45.911522 | s | 275,951 | `evaluation.per_route.01.model.bias` |
| crossings | 18,231 | count | 275,951 | `evaluation.per_route.01.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 113.997948 | s | 275,951 | `evaluation.per_route.01.model.crossing_balanced_mae` |
| Số dòng | 299,582 | count |  | `evaluation.per_route.02.baseline.rows` |
| MAE | 144.847321 | s | 299,582 | `evaluation.per_route.02.baseline.mae` |
| Trung vị sai số tuyệt đối | 89.213715 | s | 299,582 | `evaluation.per_route.02.baseline.median_ae` |
| P90 sai số | 330.44032 | s | 299,582 | `evaluation.per_route.02.baseline.p90_ae` |
| Bias | -48.879284 | s | 299,582 | `evaluation.per_route.02.baseline.bias` |
| crossings | 26,761 | count | 299,582 | `evaluation.per_route.02.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 112.470535 | s | 299,582 | `evaluation.per_route.02.baseline.crossing_balanced_mae` |
| Số dòng | 299,582 | count |  | `evaluation.per_route.02.model.rows` |
| MAE | 117.89579 | s | 299,582 | `evaluation.per_route.02.model.mae` |
| Trung vị sai số tuyệt đối | 74.803375 | s | 299,582 | `evaluation.per_route.02.model.median_ae` |
| P90 sai số | 271.984521 | s | 299,582 | `evaluation.per_route.02.model.p90_ae` |
| Bias | -34.031757 | s | 299,582 | `evaluation.per_route.02.model.bias` |
| crossings | 26,761 | count | 299,582 | `evaluation.per_route.02.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 92.173874 | s | 299,582 | `evaluation.per_route.02.model.crossing_balanced_mae` |
| Số dòng | 138,163 | count |  | `evaluation.per_route.05.baseline.rows` |
| MAE | 182.024475 | s | 138,163 | `evaluation.per_route.05.baseline.mae` |
| Trung vị sai số tuyệt đối | 97.30835 | s | 138,163 | `evaluation.per_route.05.baseline.median_ae` |
| P90 sai số | 434.729517 | s | 138,163 | `evaluation.per_route.05.baseline.p90_ae` |
| Bias | -76.010857 | s | 138,163 | `evaluation.per_route.05.baseline.bias` |
| crossings | 13,203 | count | 138,163 | `evaluation.per_route.05.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 120.605995 | s | 138,163 | `evaluation.per_route.05.baseline.crossing_balanced_mae` |
| Số dòng | 138,163 | count |  | `evaluation.per_route.05.model.rows` |
| MAE | 146.82373 | s | 138,163 | `evaluation.per_route.05.model.mae` |
| Trung vị sai số tuyệt đối | 83.299805 | s | 138,163 | `evaluation.per_route.05.model.median_ae` |
| P90 sai số | 358.463574 | s | 138,163 | `evaluation.per_route.05.model.p90_ae` |
| Bias | -47.305553 | s | 138,163 | `evaluation.per_route.05.model.bias` |
| crossings | 13,203 | count | 138,163 | `evaluation.per_route.05.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 97.856819 | s | 138,163 | `evaluation.per_route.05.model.crossing_balanced_mae` |
| Số dòng | 63,724 | count |  | `evaluation.per_route.07.baseline.rows` |
| MAE | 179.516861 | s | 63,724 | `evaluation.per_route.07.baseline.mae` |
| Trung vị sai số tuyệt đối | 94.480087 | s | 63,724 | `evaluation.per_route.07.baseline.median_ae` |
| P90 sai số | 450.344531 | s | 63,724 | `evaluation.per_route.07.baseline.p90_ae` |
| Bias | 75.675774 | s | 63,724 | `evaluation.per_route.07.baseline.bias` |
| crossings | 7,305 | count | 63,724 | `evaluation.per_route.07.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 127.416702 | s | 63,724 | `evaluation.per_route.07.baseline.crossing_balanced_mae` |
| Số dòng | 63,724 | count |  | `evaluation.per_route.07.model.rows` |
| MAE | 129.263504 | s | 63,724 | `evaluation.per_route.07.model.mae` |
| Trung vị sai số tuyệt đối | 71.00412 | s | 63,724 | `evaluation.per_route.07.model.median_ae` |
| P90 sai số | 296.895398 | s | 63,724 | `evaluation.per_route.07.model.p90_ae` |
| Bias | -46.858067 | s | 63,724 | `evaluation.per_route.07.model.bias` |
| crossings | 7,305 | count | 63,724 | `evaluation.per_route.07.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 86.087303 | s | 63,724 | `evaluation.per_route.07.model.crossing_balanced_mae` |
| Số dòng | 208,264 | count |  | `evaluation.per_route.08A.baseline.rows` |
| MAE | 130.999756 | s | 208,264 | `evaluation.per_route.08A.baseline.mae` |
| Trung vị sai số tuyệt đối | 85.796997 | s | 208,264 | `evaluation.per_route.08A.baseline.median_ae` |
| P90 sai số | 295.527637 | s | 208,264 | `evaluation.per_route.08A.baseline.p90_ae` |
| Bias | -27.436907 | s | 208,264 | `evaluation.per_route.08A.baseline.bias` |
| crossings | 21,271 | count | 208,264 | `evaluation.per_route.08A.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 104.948402 | s | 208,264 | `evaluation.per_route.08A.baseline.crossing_balanced_mae` |
| Số dòng | 208,264 | count |  | `evaluation.per_route.08A.model.rows` |
| MAE | 109.07795 | s | 208,264 | `evaluation.per_route.08A.model.mae` |
| Trung vị sai số tuyệt đối | 67.567123 | s | 208,264 | `evaluation.per_route.08A.model.median_ae` |
| P90 sai số | 257.279749 | s | 208,264 | `evaluation.per_route.08A.model.p90_ae` |
| Bias | -37.573589 | s | 208,264 | `evaluation.per_route.08A.model.bias` |
| crossings | 21,271 | count | 208,264 | `evaluation.per_route.08A.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 84.518723 | s | 208,264 | `evaluation.per_route.08A.model.crossing_balanced_mae` |
| Số dòng | 134,036 | count |  | `evaluation.per_route.101A.baseline.rows` |
| MAE | 192.43959 | s | 134,036 | `evaluation.per_route.101A.baseline.mae` |
| Trung vị sai số tuyệt đối | 108.193115 | s | 134,036 | `evaluation.per_route.101A.baseline.median_ae` |
| P90 sai số | 451.814209 | s | 134,036 | `evaluation.per_route.101A.baseline.p90_ae` |
| Bias | -100.595947 | s | 134,036 | `evaluation.per_route.101A.baseline.bias` |
| crossings | 7,971 | count | 134,036 | `evaluation.per_route.101A.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 139.533524 | s | 134,036 | `evaluation.per_route.101A.baseline.crossing_balanced_mae` |
| Số dòng | 134,036 | count |  | `evaluation.per_route.101A.model.rows` |
| MAE | 163.856094 | s | 134,036 | `evaluation.per_route.101A.model.mae` |
| Trung vị sai số tuyệt đối | 93.61554 | s | 134,036 | `evaluation.per_route.101A.model.median_ae` |
| P90 sai số | 379.504395 | s | 134,036 | `evaluation.per_route.101A.model.p90_ae` |
| Bias | -79.156731 | s | 134,036 | `evaluation.per_route.101A.model.bias` |
| crossings | 7,971 | count | 134,036 | `evaluation.per_route.101A.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 117.428391 | s | 134,036 | `evaluation.per_route.101A.model.crossing_balanced_mae` |
| Số dòng | 163,654 | count |  | `evaluation.per_route.105.baseline.rows` |
| MAE | 183.107513 | s | 163,654 | `evaluation.per_route.105.baseline.mae` |
| Trung vị sai số tuyệt đối | 97.830673 | s | 163,654 | `evaluation.per_route.105.baseline.median_ae` |
| P90 sai số | 437.35083 | s | 163,654 | `evaluation.per_route.105.baseline.p90_ae` |
| Bias | -78.165741 | s | 163,654 | `evaluation.per_route.105.baseline.bias` |
| crossings | 15,301 | count | 163,654 | `evaluation.per_route.105.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 130.365677 | s | 163,654 | `evaluation.per_route.105.baseline.crossing_balanced_mae` |
| Số dòng | 163,654 | count |  | `evaluation.per_route.105.model.rows` |
| MAE | 149.169937 | s | 163,654 | `evaluation.per_route.105.model.mae` |
| Trung vị sai số tuyệt đối | 83.462402 | s | 163,654 | `evaluation.per_route.105.model.median_ae` |
| P90 sai số | 352.690167 | s | 163,654 | `evaluation.per_route.105.model.p90_ae` |
| Bias | -64.183105 | s | 163,654 | `evaluation.per_route.105.model.bias` |
| crossings | 15,301 | count | 163,654 | `evaluation.per_route.105.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 107.759277 | s | 163,654 | `evaluation.per_route.105.model.crossing_balanced_mae` |
| Số dòng | 142,089 | count |  | `evaluation.per_route.107.baseline.rows` |
| MAE | 191.030792 | s | 142,089 | `evaluation.per_route.107.baseline.mae` |
| Trung vị sai số tuyệt đối | 105.861816 | s | 142,089 | `evaluation.per_route.107.baseline.median_ae` |
| P90 sai số | 431.251953 | s | 142,089 | `evaluation.per_route.107.baseline.p90_ae` |
| Bias | -59.307278 | s | 142,089 | `evaluation.per_route.107.baseline.bias` |
| crossings | 8,939 | count | 142,089 | `evaluation.per_route.107.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 138.373489 | s | 142,089 | `evaluation.per_route.107.baseline.crossing_balanced_mae` |
| Số dòng | 142,089 | count |  | `evaluation.per_route.107.model.rows` |
| MAE | 163.486938 | s | 142,089 | `evaluation.per_route.107.model.mae` |
| Trung vị sai số tuyệt đối | 94.154282 | s | 142,089 | `evaluation.per_route.107.model.median_ae` |
| P90 sai số | 367.124683 | s | 142,089 | `evaluation.per_route.107.model.p90_ae` |
| Bias | -55.295818 | s | 142,089 | `evaluation.per_route.107.model.bias` |
| crossings | 8,939 | count | 142,089 | `evaluation.per_route.107.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 116.144379 | s | 142,089 | `evaluation.per_route.107.model.crossing_balanced_mae` |
| Số dòng | 32,379 | count |  | `evaluation.per_route.109.baseline.rows` |
| MAE | 176.043884 | s | 32,379 | `evaluation.per_route.109.baseline.mae` |
| Trung vị sai số tuyệt đối | 94.303482 | s | 32,379 | `evaluation.per_route.109.baseline.median_ae` |
| P90 sai số | 459.547278 | s | 32,379 | `evaluation.per_route.109.baseline.p90_ae` |
| Bias | 79.246063 | s | 32,379 | `evaluation.per_route.109.baseline.bias` |
| crossings | 4,080 | count | 32,379 | `evaluation.per_route.109.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 133.436035 | s | 32,379 | `evaluation.per_route.109.baseline.crossing_balanced_mae` |
| Số dòng | 32,379 | count |  | `evaluation.per_route.109.model.rows` |
| MAE | 126.265129 | s | 32,379 | `evaluation.per_route.109.model.mae` |
| Trung vị sai số tuyệt đối | 71.379082 | s | 32,379 | `evaluation.per_route.109.model.median_ae` |
| P90 sai số | 304.346948 | s | 32,379 | `evaluation.per_route.109.model.p90_ae` |
| Bias | -40.612408 | s | 32,379 | `evaluation.per_route.109.model.bias` |
| crossings | 4,080 | count | 32,379 | `evaluation.per_route.109.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 93.035187 | s | 32,379 | `evaluation.per_route.109.model.crossing_balanced_mae` |
| Số dòng | 144,641 | count |  | `evaluation.per_route.11.baseline.rows` |
| MAE | 160.144638 | s | 144,641 | `evaluation.per_route.11.baseline.mae` |
| Trung vị sai số tuyệt đối | 92.280029 | s | 144,641 | `evaluation.per_route.11.baseline.median_ae` |
| P90 sai số | 363.031738 | s | 144,641 | `evaluation.per_route.11.baseline.p90_ae` |
| Bias | -26.754372 | s | 144,641 | `evaluation.per_route.11.baseline.bias` |
| crossings | 13,031 | count | 144,641 | `evaluation.per_route.11.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 124.800415 | s | 144,641 | `evaluation.per_route.11.baseline.crossing_balanced_mae` |
| Số dòng | 144,641 | count |  | `evaluation.per_route.11.model.rows` |
| MAE | 132.158936 | s | 144,641 | `evaluation.per_route.11.model.mae` |
| Trung vị sai số tuyệt đối | 76.564941 | s | 144,641 | `evaluation.per_route.11.model.median_ae` |
| P90 sai số | 299.175537 | s | 144,641 | `evaluation.per_route.11.model.p90_ae` |
| Bias | -49.743107 | s | 144,641 | `evaluation.per_route.11.model.bias` |
| crossings | 13,031 | count | 144,641 | `evaluation.per_route.11.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 101.505371 | s | 144,641 | `evaluation.per_route.11.model.crossing_balanced_mae` |
| Số dòng | 55,693 | count |  | `evaluation.per_route.122.baseline.rows` |
| MAE | 123.860596 | s | 55,693 | `evaluation.per_route.122.baseline.mae` |
| Trung vị sai số tuyệt đối | 76.855255 | s | 55,693 | `evaluation.per_route.122.baseline.median_ae` |
| P90 sai số | 266.492847 | s | 55,693 | `evaluation.per_route.122.baseline.p90_ae` |
| Bias | -36.851353 | s | 55,693 | `evaluation.per_route.122.baseline.bias` |
| crossings | 4,867 | count | 55,693 | `evaluation.per_route.122.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 94.647903 | s | 55,693 | `evaluation.per_route.122.baseline.crossing_balanced_mae` |
| Số dòng | 55,693 | count |  | `evaluation.per_route.122.model.rows` |
| MAE | 107.989975 | s | 55,693 | `evaluation.per_route.122.model.mae` |
| Trung vị sai số tuyệt đối | 64.737061 | s | 55,693 | `evaluation.per_route.122.model.median_ae` |
| P90 sai số | 239.166089 | s | 55,693 | `evaluation.per_route.122.model.p90_ae` |
| Bias | -31.258335 | s | 55,693 | `evaluation.per_route.122.model.bias` |
| crossings | 4,867 | count | 55,693 | `evaluation.per_route.122.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 79.72084 | s | 55,693 | `evaluation.per_route.122.model.crossing_balanced_mae` |
| Số dòng | 21,802 | count |  | `evaluation.per_route.123.baseline.rows` |
| MAE | 110.995903 | s | 21,802 | `evaluation.per_route.123.baseline.mae` |
| Trung vị sai số tuyệt đối | 73.506119 | s | 21,802 | `evaluation.per_route.123.baseline.median_ae` |
| P90 sai số | 274.16994 | s | 21,802 | `evaluation.per_route.123.baseline.p90_ae` |
| Bias | 48.811611 | s | 21,802 | `evaluation.per_route.123.baseline.bias` |
| crossings | 2,586 | count | 21,802 | `evaluation.per_route.123.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 83.192017 | s | 21,802 | `evaluation.per_route.123.baseline.crossing_balanced_mae` |
| Số dòng | 21,802 | count |  | `evaluation.per_route.123.model.rows` |
| MAE | 78.217606 | s | 21,802 | `evaluation.per_route.123.model.mae` |
| Trung vị sai số tuyệt đối | 53.084869 | s | 21,802 | `evaluation.per_route.123.model.median_ae` |
| P90 sai số | 176.451489 | s | 21,802 | `evaluation.per_route.123.model.p90_ae` |
| Bias | -13.93884 | s | 21,802 | `evaluation.per_route.123.model.bias` |
| crossings | 2,586 | count | 21,802 | `evaluation.per_route.123.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 60.190498 | s | 21,802 | `evaluation.per_route.123.model.crossing_balanced_mae` |
| Số dòng | 73,019 | count |  | `evaluation.per_route.13.baseline.rows` |
| MAE | 135.43573 | s | 73,019 | `evaluation.per_route.13.baseline.mae` |
| Trung vị sai số tuyệt đối | 79.500549 | s | 73,019 | `evaluation.per_route.13.baseline.median_ae` |
| P90 sai số | 295.04126 | s | 73,019 | `evaluation.per_route.13.baseline.p90_ae` |
| Bias | -28.337692 | s | 73,019 | `evaluation.per_route.13.baseline.bias` |
| crossings | 8,367 | count | 73,019 | `evaluation.per_route.13.baseline.crossings` |
| MAE cân bằng theo lượt qua trạm | 98.892494 | s | 73,019 | `evaluation.per_route.13.baseline.crossing_balanced_mae` |
| Số dòng | 73,019 | count |  | `evaluation.per_route.13.model.rows` |
| MAE | 107.828629 | s | 73,019 | `evaluation.per_route.13.model.mae` |
| Trung vị sai số tuyệt đối | 60.008781 | s | 73,019 | `evaluation.per_route.13.model.median_ae` |
| P90 sai số | 235.904224 | s | 73,019 | `evaluation.per_route.13.model.p90_ae` |
| Bias | -33.177319 | s | 73,019 | `evaluation.per_route.13.model.bias` |
| crossings | 8,367 | count | 73,019 | `evaluation.per_route.13.model.crossings` |
| MAE cân bằng theo lượt qua trạm | 77.833977 | s | 73,019 | `evaluation.per_route.13.model.crossing_balanced_mae` |
| Số dòng | 131,269 | count |  | `evaluation.per_route.146.baseline.rows` |

*… còn 578 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `model-versions.csv`

*So v1 ↔ v3* — hai phiên bản mô hình

- Nhóm: `model-versions-manifest` · Nguồn: manifest v1/v3 (26–27/11)
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Manifest 26–27/11 → tham chiếu; v1/v3 khác cửa sổ fit nên baseline cũng đổi

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số dòng | 8,305,587 | dòng |  | `version=v1\|method=baseline` |
| mae s | 186.341 | s |  | `version=v1\|method=baseline` |
| median ae s | 102.563 | s |  | `version=v1\|method=baseline` |
| p90 ae s | 443.701 | s |  | `version=v1\|method=baseline` |
| bias s | -61.502 | s |  | `version=v1\|method=baseline` |
| crossings | 683,146 |  |  | `version=v1\|method=baseline` |
| crossing balanced mae s | 134.173 | s |  | `version=v1\|method=baseline` |
| Số dòng | 8,305,587 | dòng |  | `version=v1\|method=model` |
| mae s | 141.559 | s |  | `version=v1\|method=model` |
| median ae s | 82.212 | s |  | `version=v1\|method=model` |
| p90 ae s | 328.44 | s |  | `version=v1\|method=model` |
| bias s | -51.863 | s |  | `version=v1\|method=model` |
| crossings | 683,146 |  |  | `version=v1\|method=model` |
| crossing balanced mae s | 102.149 | s |  | `version=v1\|method=model` |
| Số dòng | 8,306,167 | dòng |  | `version=v3\|method=baseline` |
| mae s | 179.723 | s |  | `version=v3\|method=baseline` |
| median ae s | 99.511 | s |  | `version=v3\|method=baseline` |
| p90 ae s | 425.574 | s |  | `version=v3\|method=baseline` |
| bias s | -58.288 | s |  | `version=v3\|method=baseline` |
| crossings | 683,178 |  |  | `version=v3\|method=baseline` |
| crossing balanced mae s | 129.892 | s |  | `version=v3\|method=baseline` |
| Số dòng | 8,306,167 | dòng |  | `version=v3\|method=model` |
| mae s | 138.912 | s |  | `version=v3\|method=model` |
| median ae s | 80.761 | s |  | `version=v3\|method=model` |
| p90 ae s | 322.413 | s |  | `version=v3\|method=model` |
| bias s | -49.48 | s |  | `version=v3\|method=model` |
| crossings | 683,178 |  |  | `version=v3\|method=model` |
| crossing balanced mae s | 100.32 | s |  | `version=v3\|method=model` |

#### `model-versions-provenance.csv`

*Provenance v1 ↔ v3* — cửa sổ huấn luyện và split

- Nhóm: `model-versions-manifest` · Nguồn: manifest v1/v3
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Manifest 26–27/11 → tham chiếu

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Vòng dừng sớm | 1,199 |  |  | `version=v1` |
| trained rounds | 1,200 |  |  | `version=v1` |
| forecast every s | 120 | s |  | `version=v1` |
| Số tuyến | 48 | tuyến |  | `version=v1` |
| model bytes | 10,726,952 | bytes |  | `version=v1` |
| Vòng dừng sớm | 2,995 |  |  | `version=v3` |
| trained rounds | 3,000 |  |  | `version=v3` |
| forecast every s | 120 | s |  | `version=v3` |
| Số tuyến | 48 | tuyến |  | `version=v3` |
| model bytes | 26,766,013 | bytes |  | `version=v3` |

#### `model-versions-by-horizon.csv`

*Sai số v1 ↔ v3 theo mốc trạm* — theo nhóm mốc trạm

- Nhóm: `model-versions-manifest` · Nguồn: manifest v1/v3
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Manifest 26–27/11 → tham chiếu; v1/v3 khác cửa sổ fit

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số mẫu | 383,163 | mẫu |  | `version=v1\|horizon=1\|method=baseline` |
| mae s | 62.626 | s | 383,163 | `version=v1\|horizon=1\|method=baseline` |
| median ae s | 38.171 | s | 383,163 | `version=v1\|horizon=1\|method=baseline` |
| p90 ae s | 122.679 | s | 383,163 | `version=v1\|horizon=1\|method=baseline` |
| Số mẫu | 383,163 | mẫu |  | `version=v1\|horizon=1\|method=model` |
| mae s | 45.744 | s | 383,163 | `version=v1\|horizon=1\|method=model` |
| median ae s | 23.003 | s | 383,163 | `version=v1\|horizon=1\|method=model` |
| p90 ae s | 97.745 | s | 383,163 | `version=v1\|horizon=1\|method=model` |
| Số mẫu | 2,009,703 | mẫu |  | `version=v1\|horizon=2-5\|method=baseline` |
| mae s | 95.614 | s | 2,009,703 | `version=v1\|horizon=2-5\|method=baseline` |
| median ae s | 62.973 | s | 2,009,703 | `version=v1\|horizon=2-5\|method=baseline` |
| p90 ae s | 191.3 | s | 2,009,703 | `version=v1\|horizon=2-5\|method=baseline` |
| Số mẫu | 2,009,703 | mẫu |  | `version=v1\|horizon=2-5\|method=model` |
| mae s | 73.884 | s | 2,009,703 | `version=v1\|horizon=2-5\|method=model` |
| median ae s | 43.901 | s | 2,009,703 | `version=v1\|horizon=2-5\|method=model` |
| p90 ae s | 159.235 | s | 2,009,703 | `version=v1\|horizon=2-5\|method=model` |
| Số mẫu | 3,496,501 | mẫu |  | `version=v1\|horizon=6-15\|method=baseline` |
| mae s | 172.118 | s | 3,496,501 | `version=v1\|horizon=6-15\|method=baseline` |
| median ae s | 108.045 | s | 3,496,501 | `version=v1\|horizon=6-15\|method=baseline` |
| p90 ae s | 387.35 | s | 3,496,501 | `version=v1\|horizon=6-15\|method=baseline` |
| Số mẫu | 3,496,501 | mẫu |  | `version=v1\|horizon=6-15\|method=model` |
| mae s | 135.472 | s | 3,496,501 | `version=v1\|horizon=6-15\|method=model` |
| median ae s | 88.808 | s | 3,496,501 | `version=v1\|horizon=6-15\|method=model` |
| p90 ae s | 294.113 | s | 3,496,501 | `version=v1\|horizon=6-15\|method=model` |
| Số mẫu | 2,416,220 | mẫu |  | `version=v1\|horizon=16+\|method=baseline` |
| mae s | 302.002 | s | 2,416,220 | `version=v1\|horizon=16+\|method=baseline` |
| median ae s | 198.253 | s | 2,416,220 | `version=v1\|horizon=16+\|method=baseline` |
| p90 ae s | 684.813 | s | 2,416,220 | `version=v1\|horizon=16+\|method=baseline` |
| Số mẫu | 2,416,220 | mẫu |  | `version=v1\|horizon=16+\|method=model` |
| mae s | 221.852 | s | 2,416,220 | `version=v1\|horizon=16+\|method=model` |
| median ae s | 153.65 | s | 2,416,220 | `version=v1\|horizon=16+\|method=model` |
| p90 ae s | 480.407 | s | 2,416,220 | `version=v1\|horizon=16+\|method=model` |
| Số mẫu | 383,190 | mẫu |  | `version=v3\|horizon=1\|method=baseline` |
| mae s | 61.775 | s | 383,190 | `version=v3\|horizon=1\|method=baseline` |
| median ae s | 38.171 | s | 383,190 | `version=v3\|horizon=1\|method=baseline` |
| p90 ae s | 122.329 | s | 383,190 | `version=v3\|horizon=1\|method=baseline` |
| Số mẫu | 383,190 | mẫu |  | `version=v3\|horizon=1\|method=model` |
| mae s | 44.444 | s | 383,190 | `version=v3\|horizon=1\|method=model` |
| median ae s | 22.573 | s | 383,190 | `version=v3\|horizon=1\|method=model` |
| p90 ae s | 94.25 | s | 383,190 | `version=v3\|horizon=1\|method=model` |
| Số mẫu | 2,009,820 | mẫu |  | `version=v3\|horizon=2-5\|method=baseline` |
| mae s | 93.105 | s | 2,009,820 | `version=v3\|horizon=2-5\|method=baseline` |
| median ae s | 61.962 | s | 2,009,820 | `version=v3\|horizon=2-5\|method=baseline` |
| p90 ae s | 186.342 | s | 2,009,820 | `version=v3\|horizon=2-5\|method=baseline` |
| Số mẫu | 2,009,820 | mẫu |  | `version=v3\|horizon=2-5\|method=model` |
| mae s | 72.361 | s | 2,009,820 | `version=v3\|horizon=2-5\|method=model` |
| median ae s | 43.121 | s | 2,009,820 | `version=v3\|horizon=2-5\|method=model` |
| p90 ae s | 155.511 | s | 2,009,820 | `version=v3\|horizon=2-5\|method=model` |
| Số mẫu | 3,496,757 | mẫu |  | `version=v3\|horizon=6-15\|method=baseline` |
| mae s | 165.897 | s | 3,496,757 | `version=v3\|horizon=6-15\|method=baseline` |
| median ae s | 104.496 | s | 3,496,757 | `version=v3\|horizon=6-15\|method=baseline` |
| p90 ae s | 371.563 | s | 3,496,757 | `version=v3\|horizon=6-15\|method=baseline` |
| Số mẫu | 3,496,757 | mẫu |  | `version=v3\|horizon=6-15\|method=model` |
| mae s | 132.963 | s | 3,496,757 | `version=v3\|horizon=6-15\|method=model` |
| median ae s | 87.171 | s | 3,496,757 | `version=v3\|horizon=6-15\|method=model` |
| p90 ae s | 288.74 | s | 3,496,757 | `version=v3\|horizon=6-15\|method=model` |
| Số mẫu | 2,416,400 | mẫu |  | `version=v3\|horizon=16+\|method=baseline` |
| mae s | 290.477 | s | 2,416,400 | `version=v3\|horizon=16+\|method=baseline` |
| median ae s | 190 | s | 2,416,400 | `version=v3\|horizon=16+\|method=baseline` |
| p90 ae s | 658.351 | s | 2,416,400 | `version=v3\|horizon=16+\|method=baseline` |
| Số mẫu | 2,416,400 | mẫu |  | `version=v3\|horizon=16+\|method=model` |
| mae s | 217.856 | s | 2,416,400 | `version=v3\|horizon=16+\|method=model` |
| median ae s | 151.412 | s | 2,416,400 | `version=v3\|horizon=16+\|method=model` |
| p90 ae s | 472.163 | s | 2,416,400 | `version=v3\|horizon=16+\|method=model` |

### 2.3. Lưu trữ

#### `baseline-route-tier.csv`

*Ô baseline theo tuyến/chiều/quality tier* — bảng agg_segment_travel_times

- Nhóm: `baseline-20261127` · Nguồn: serving_bus_system.db (build 27/11)
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: 'cells' là số ô, không phải số lượt xe; build 27/11 → tham chiếu

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số ô | 509 | ô |  | `route_code=01` |
| cell samples | 4,469 | mẫu |  | `route_code=01` |
| Số ô | 1,047 | ô |  | `route_code=01` |
| cell samples | 4,645 | mẫu |  | `route_code=01` |
| Số ô | 229 | ô |  | `route_code=01` |
| cell samples | 418 | mẫu |  | `route_code=01` |
| Số ô | 564 | ô |  | `route_code=01` |
| cell samples | 4,610 | mẫu |  | `route_code=01` |
| Số ô | 918 | ô |  | `route_code=01` |
| cell samples | 4,242 | mẫu |  | `route_code=01` |
| Số ô | 252 | ô |  | `route_code=01` |
| cell samples | 429 | mẫu |  | `route_code=01` |
| Số ô | 1,682 | ô |  | `route_code=02` |
| cell samples | 40,376 | mẫu |  | `route_code=02` |
| Số ô | 1 | ô |  | `route_code=02` |
| cell samples | 4 | mẫu |  | `route_code=02` |
| Số ô | 1,779 | ô |  | `route_code=02` |
| cell samples | 43,550 | mẫu |  | `route_code=02` |
| Số ô | 4 | ô |  | `route_code=02` |
| cell samples | 27 | mẫu |  | `route_code=02` |
| Số ô | 2 | ô |  | `route_code=02` |
| cell samples | 2 | mẫu |  | `route_code=02` |
| Số ô | 1,382 | ô |  | `route_code=05` |
| cell samples | 12,790 | mẫu |  | `route_code=05` |
| Số ô | 192 | ô |  | `route_code=05` |
| cell samples | 946 | mẫu |  | `route_code=05` |
| Số ô | 58 | ô |  | `route_code=05` |
| cell samples | 104 | mẫu |  | `route_code=05` |
| Số ô | 1,444 | ô |  | `route_code=05` |
| cell samples | 13,244 | mẫu |  | `route_code=05` |
| Số ô | 259 | ô |  | `route_code=05` |
| cell samples | 1,255 | mẫu |  | `route_code=05` |
| Số ô | 82 | ô |  | `route_code=05` |
| cell samples | 125 | mẫu |  | `route_code=05` |
| Số ô | 830 | ô |  | `route_code=07` |
| cell samples | 15,604 | mẫu |  | `route_code=07` |
| Số ô | 26 | ô |  | `route_code=07` |
| cell samples | 95 | mẫu |  | `route_code=07` |
| Số ô | 11 | ô |  | `route_code=07` |
| cell samples | 14 | mẫu |  | `route_code=07` |
| Số ô | 1,082 | ô |  | `route_code=07` |
| cell samples | 20,248 | mẫu |  | `route_code=07` |
| Số ô | 34 | ô |  | `route_code=07` |
| cell samples | 147 | mẫu |  | `route_code=07` |
| Số ô | 6 | ô |  | `route_code=07` |
| cell samples | 11 | mẫu |  | `route_code=07` |
| Số ô | 1,444 | ô |  | `route_code=08A` |
| cell samples | 28,892 | mẫu |  | `route_code=08A` |
| Số ô | 1 | ô |  | `route_code=08A` |
| cell samples | 4 | mẫu |  | `route_code=08A` |
| Số ô | 136 | ô |  | `route_code=08A` |
| cell samples | 3 | mẫu |  | `route_code=08A` |
| Số ô | 1,770 | ô |  | `route_code=08A` |
| cell samples | 33,818 | mẫu |  | `route_code=08A` |
| Số ô | 6 | ô |  | `route_code=08A` |
| cell samples | 23 | mẫu |  | `route_code=08A` |
| Số ô | 9 | ô |  | `route_code=08A` |
| cell samples | 12 | mẫu |  | `route_code=08A` |
| Số ô | 158 | ô |  | `route_code=101A` |
| cell samples | 1,238 | mẫu |  | `route_code=101A` |
| Số ô | 2,105 | ô |  | `route_code=101A` |
| cell samples | 10,095 | mẫu |  | `route_code=101A` |
| Số ô | 950 | ô |  | `route_code=101A` |
| cell samples | 1,447 | mẫu |  | `route_code=101A` |
| Số ô | 114 | ô |  | `route_code=101A` |
| cell samples | 875 | mẫu |  | `route_code=101A` |
| Số ô | 2,088 | ô |  | `route_code=101A` |
| cell samples | 9,782 | mẫu |  | `route_code=101A` |
| Số ô | 1,164 | ô |  | `route_code=101A` |
| cell samples | 1,595 | mẫu |  | `route_code=101A` |
| Số ô | 1,472 | ô |  | `route_code=105` |
| cell samples | 15,034 | mẫu |  | `route_code=105` |
| Số ô | 238 | ô |  | `route_code=105` |
| cell samples | 1,187 | mẫu |  | `route_code=105` |
| Số ô | 75 | ô |  | `route_code=105` |
| cell samples | 46 | mẫu |  | `route_code=105` |
| Số ô | 1,620 | ô |  | `route_code=105` |
| cell samples | 16,950 | mẫu |  | `route_code=105` |
| Số ô | 241 | ô |  | `route_code=105` |
| cell samples | 1,061 | mẫu |  | `route_code=105` |
| Số ô | 77 | ô |  | `route_code=105` |
| cell samples | 118 | mẫu |  | `route_code=105` |
| Số ô | 1,804 | ô |  | `route_code=107` |
| cell samples | 16,982 | mẫu |  | `route_code=107` |
| Số ô | 714 | ô |  | `route_code=107` |
| cell samples | 3,236 | mẫu |  | `route_code=107` |
| Số ô | 236 | ô |  | `route_code=107` |
| cell samples | 374 | mẫu |  | `route_code=107` |
| Số ô | 1,648 | ô |  | `route_code=107` |
| cell samples | 16,141 | mẫu |  | `route_code=107` |
| Số ô | 685 | ô |  | `route_code=107` |
| cell samples | 3,232 | mẫu |  | `route_code=107` |
| Số ô | 268 | ô |  | `route_code=107` |
| cell samples | 412 | mẫu |  | `route_code=107` |
| Số ô | 776 | ô |  | `route_code=109` |
| cell samples | 7,104 | mẫu |  | `route_code=109` |
| Số ô | 268 | ô |  | `route_code=109` |
| cell samples | 1,296 | mẫu |  | `route_code=109` |
| Số ô | 78 | ô |  | `route_code=109` |
| cell samples | 106 | mẫu |  | `route_code=109` |
| Số ô | 938 | ô |  | `route_code=109` |
| cell samples | 8,419 | mẫu |  | `route_code=109` |
| Số ô | 404 | ô |  | `route_code=109` |
| cell samples | 1,839 | mẫu |  | `route_code=109` |
| Số ô | 188 | ô |  | `route_code=109` |
| cell samples | 270 | mẫu |  | `route_code=109` |
| Số ô | 1,172 | ô |  | `route_code=11` |
| cell samples | 12,576 | mẫu |  | `route_code=11` |
| Số ô | 92 | ô |  | `route_code=11` |
| cell samples | 344 | mẫu |  | `route_code=11` |
| Số ô | 11 | ô |  | `route_code=11` |
| cell samples | 9 | mẫu |  | `route_code=11` |
| Số ô | 1,039 | ô |  | `route_code=11` |
| cell samples | 11,194 | mẫu |  | `route_code=11` |
| Số ô | 95 | ô |  | `route_code=11` |
| cell samples | 424 | mẫu |  | `route_code=11` |
| Số ô | 90 | ô |  | `route_code=11` |
| cell samples | 36 | mẫu |  | `route_code=11` |
| Số ô | 1,385 | ô |  | `route_code=122` |
| cell samples | 12,866 | mẫu |  | `route_code=122` |
| Số ô | 378 | ô |  | `route_code=122` |
| cell samples | 1,680 | mẫu |  | `route_code=122` |
| Số ô | 124 | ô |  | `route_code=122` |
| cell samples | 196 | mẫu |  | `route_code=122` |
| Số ô | 1,396 | ô |  | `route_code=122` |
| cell samples | 12,968 | mẫu |  | `route_code=122` |
| Số ô | 328 | ô |  | `route_code=122` |
| cell samples | 1,481 | mẫu |  | `route_code=122` |
| Số ô | 61 | ô |  | `route_code=122` |
| cell samples | 99 | mẫu |  | `route_code=122` |
| Số ô | 681 | ô |  | `route_code=123` |
| cell samples | 5,499 | mẫu |  | `route_code=123` |
| Số ô | 344 | ô |  | `route_code=123` |
| cell samples | 1,629 | mẫu |  | `route_code=123` |
| Số ô | 46 | ô |  | `route_code=123` |
| cell samples | 85 | mẫu |  | `route_code=123` |
| Số ô | 196 | ô |  | `route_code=123` |
| cell samples | 1,607 | mẫu |  | `route_code=123` |
| Số ô | 467 | ô |  | `route_code=123` |
| cell samples | 2,236 | mẫu |  | `route_code=123` |
| Số ô | 408 | ô |  | `route_code=123` |
| cell samples | 520 | mẫu |  | `route_code=123` |
| Số ô | 797 | ô |  | `route_code=13` |
| cell samples | 7,932 | mẫu |  | `route_code=13` |
| Số ô | 150 | ô |  | `route_code=13` |
| cell samples | 679 | mẫu |  | `route_code=13` |
| Số ô | 22 | ô |  | `route_code=13` |
| cell samples | 34 | mẫu |  | `route_code=13` |
| Số ô | 770 | ô |  | `route_code=13` |
| cell samples | 7,522 | mẫu |  | `route_code=13` |
| Số ô | 138 | ô |  | `route_code=13` |
| cell samples | 574 | mẫu |  | `route_code=13` |
| Số ô | 10 | ô |  | `route_code=13` |
| cell samples | 16 | mẫu |  | `route_code=13` |
| Số ô | 1,177 | ô |  | `route_code=146` |
| cell samples | 15,853 | mẫu |  | `route_code=146` |
| Số ô | 63 | ô |  | `route_code=146` |
| cell samples | 279 | mẫu |  | `route_code=146` |
| Số ô | 86 | ô |  | `route_code=146` |
| cell samples | 32 | mẫu |  | `route_code=146` |
| Số ô | 1,504 | ô |  | `route_code=146` |
| cell samples | 19,715 | mẫu |  | `route_code=146` |
| Số ô | 26 | ô |  | `route_code=146` |
| cell samples | 143 | mẫu |  | `route_code=146` |
| Số ô | 1,003 | ô |  | `route_code=17` |
| cell samples | 8,716 | mẫu |  | `route_code=17` |
| Số ô | 763 | ô |  | `route_code=17` |
| cell samples | 3,695 | mẫu |  | `route_code=17` |
| Số ô | 223 | ô |  | `route_code=17` |
| cell samples | 301 | mẫu |  | `route_code=17` |
| Số ô | 1,065 | ô |  | `route_code=17` |
| cell samples | 9,302 | mẫu |  | `route_code=17` |
| Số ô | 810 | ô |  | `route_code=17` |
| cell samples | 3,764 | mẫu |  | `route_code=17` |
| Số ô | 165 | ô |  | `route_code=17` |
| cell samples | 262 | mẫu |  | `route_code=17` |
| Số ô | 2,185 | ô |  | `route_code=19` |
| cell samples | 41,237 | mẫu |  | `route_code=19` |
| Số ô | 48 | ô |  | `route_code=19` |
| cell samples | 219 | mẫu |  | `route_code=19` |
| Số ô | 11 | ô |  | `route_code=19` |
| cell samples | 9 | mẫu |  | `route_code=19` |
| Số ô | 51 | ô |  | `route_code=19` |
| cell samples | 0 | mẫu |  | `route_code=19` |
| Số ô | 1,842 | ô |  | `route_code=19` |
| cell samples | 34,659 | mẫu |  | `route_code=19` |
| Số ô | 21 | ô |  | `route_code=19` |
| cell samples | 102 | mẫu |  | `route_code=19` |
| Số ô | 126 | ô |  | `route_code=19` |
| cell samples | 46 | mẫu |  | `route_code=19` |
| Số ô | 51 | ô |  | `route_code=19` |
| cell samples | 0 | mẫu |  | `route_code=19` |
| Số ô | 1,631 | ô |  | `route_code=21A` |
| cell samples | 33,829 | mẫu |  | `route_code=21A` |
| Số ô | 1 | ô |  | `route_code=21A` |
| cell samples | 4 | mẫu |  | `route_code=21A` |
| Số ô | 1,343 | ô |  | `route_code=21A` |
| cell samples | 27,864 | mẫu |  | `route_code=21A` |
| Số ô | 24 | ô |  | `route_code=21A` |
| cell samples | 119 | mẫu |  | `route_code=21A` |

*… còn 366 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `baseline-summary.json`

*Tổng hợp baseline* — bảng agg_segment_travel_times

- Nhóm: `baseline-20261127` · Nguồn: serving_bus_system.db (build 27/11)
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Build 27/11 → tham chiếu; vận tốc suy luận từ length*3.6/tt_p50, không phải GPS

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số ô | 169,830 | ô |  | `cells` |
| Số tuyến | 48 | tuyến | 169,830 | `routes` |
| day types | 0 |  | 169,830 | `day_types[0]` |
| day types | 1 |  | 169,830 | `day_types[1]` |
| day types | 2 |  | 169,830 | `day_types[2]` |
| hour slots | 5 |  | 169,830 | `hour_slots[0]` |
| hour slots | 21 |  | 169,830 | `hour_slots[1]` |
| 0 | 106,561 |  | 169,830 | `quality_tiers.0` |
| 1 | 39,077 |  | 169,830 | `quality_tiers.1` |
| 2 | 21,234 |  | 169,830 | `quality_tiers.2` |
| 3 | 2,958 |  | 169,830 | `quality_tiers.3` |
| overall p50 speed kmh | 21.91 | km/h | 169,830 | `overall_p50_speed_kmh` |
| overall mean p50 sec | 119.84 | s | 169,830 | `overall_mean_p50_sec` |

#### `baseline-profile.csv`

*Hồ sơ baseline theo giờ/ngày* — bảng agg_segment_travel_times

- Nhóm: `baseline-20261127` · Nguồn: serving_bus_system.db (build 27/11)
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Build 27/11 → tham chiếu; vận tốc suy luận

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 99.152459 | s |  | `day_type=0` |
| p50 speed kmh | 25.404542 | km/h |  | `day_type=0` |
| mean samples | 11.177477 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 116.240967 | s |  | `day_type=0` |
| p50 speed kmh | 21.910642 | km/h |  | `day_type=0` |
| mean samples | 15.085886 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 141.37 | s |  | `day_type=0` |
| p50 speed kmh | 19.279835 | km/h |  | `day_type=0` |
| mean samples | 14.986787 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 128.368072 | s |  | `day_type=0` |
| p50 speed kmh | 20.438036 | km/h |  | `day_type=0` |
| mean samples | 17.232432 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 120.710096 | s |  | `day_type=0` |
| p50 speed kmh | 21.189238 | km/h |  | `day_type=0` |
| mean samples | 18.184685 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 117.162075 | s |  | `day_type=0` |
| p50 speed kmh | 21.871158 | km/h |  | `day_type=0` |
| mean samples | 18.242943 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 118.133958 | s |  | `day_type=0` |
| p50 speed kmh | 21.472468 | km/h |  | `day_type=0` |
| mean samples | 17.458859 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 112.430309 | s |  | `day_type=0` |
| p50 speed kmh | 22.3039 | km/h |  | `day_type=0` |
| mean samples | 18.107808 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 111.00055 | s |  | `day_type=0` |
| p50 speed kmh | 22.705927 | km/h |  | `day_type=0` |
| mean samples | 18.597598 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 115.45442 | s |  | `day_type=0` |
| p50 speed kmh | 21.908529 | km/h |  | `day_type=0` |
| mean samples | 17.87988 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 119.935492 | s |  | `day_type=0` |
| p50 speed kmh | 21.065167 | km/h |  | `day_type=0` |
| mean samples | 17.890691 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 131.322165 | s |  | `day_type=0` |
| p50 speed kmh | 19.692527 | km/h |  | `day_type=0` |
| mean samples | 16.664865 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 154.230523 | s |  | `day_type=0` |
| p50 speed kmh | 17.669842 | km/h |  | `day_type=0` |
| mean samples | 14.837237 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 142.921826 | s |  | `day_type=0` |
| p50 speed kmh | 19.043939 | km/h |  | `day_type=0` |
| mean samples | 15.328529 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 118.329381 | s |  | `day_type=0` |
| p50 speed kmh | 21.311499 | km/h |  | `day_type=0` |
| mean samples | 17.875375 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 108.061072 | s |  | `day_type=0` |
| p50 speed kmh | 22.9927 | km/h |  | `day_type=0` |
| mean samples | 18.26997 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=0` |
| mean p50 sec | 103.873399 | s |  | `day_type=0` |
| p50 speed kmh | 23.887598 | km/h |  | `day_type=0` |
| mean samples | 14.621021 | mẫu |  | `day_type=0` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 108.018087 | s |  | `day_type=1` |
| p50 speed kmh | 23.712376 | km/h |  | `day_type=1` |
| mean samples | 3.43994 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 108.897508 | s |  | `day_type=1` |
| p50 speed kmh | 23.285718 | km/h |  | `day_type=1` |
| mean samples | 5.518919 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 115.859216 | s |  | `day_type=1` |
| p50 speed kmh | 21.864504 | km/h |  | `day_type=1` |
| mean samples | 6.29039 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 121.87473 | s |  | `day_type=1` |
| p50 speed kmh | 20.966582 | km/h |  | `day_type=1` |
| mean samples | 6.384084 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 126.093523 | s |  | `day_type=1` |
| p50 speed kmh | 20.650877 | km/h |  | `day_type=1` |
| mean samples | 6.448649 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 128.194108 | s |  | `day_type=1` |
| p50 speed kmh | 20.914953 | km/h |  | `day_type=1` |
| mean samples | 6.426126 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 127.268114 | s |  | `day_type=1` |
| p50 speed kmh | 21.365481 | km/h |  | `day_type=1` |
| mean samples | 6.440841 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 124.353498 | s |  | `day_type=1` |
| p50 speed kmh | 21.678147 | km/h |  | `day_type=1` |
| mean samples | 6.41021 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 123.833024 | s |  | `day_type=1` |
| p50 speed kmh | 21.660597 | km/h |  | `day_type=1` |
| mean samples | 6.372072 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 126.085634 | s |  | `day_type=1` |
| p50 speed kmh | 21.369374 | km/h |  | `day_type=1` |
| mean samples | 7.039339 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 130.000147 | s |  | `day_type=1` |
| p50 speed kmh | 20.791192 | km/h |  | `day_type=1` |
| mean samples | 6.269069 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 135.160138 | s |  | `day_type=1` |
| p50 speed kmh | 20.188222 | km/h |  | `day_type=1` |
| mean samples | 6.753754 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 137.754709 | s |  | `day_type=1` |
| p50 speed kmh | 20.012516 | km/h |  | `day_type=1` |
| mean samples | 6.725225 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 132.622075 | s |  | `day_type=1` |
| p50 speed kmh | 20.525612 | km/h |  | `day_type=1` |
| mean samples | 6.914414 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 121.809973 | s |  | `day_type=1` |
| p50 speed kmh | 21.827454 | km/h |  | `day_type=1` |
| mean samples | 6.709309 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 114.917913 | s |  | `day_type=1` |
| p50 speed kmh | 22.502609 | km/h |  | `day_type=1` |
| mean samples | 6.577177 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=1` |
| mean p50 sec | 113.979502 | s |  | `day_type=1` |
| p50 speed kmh | 22.814827 | km/h |  | `day_type=1` |
| mean samples | 4.490991 | mẫu |  | `day_type=1` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 102.578237 | s |  | `day_type=2` |
| p50 speed kmh | 24.97635 | km/h |  | `day_type=2` |
| mean samples | 4.419219 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 103.207192 | s |  | `day_type=2` |
| p50 speed kmh | 24.525189 | km/h |  | `day_type=2` |
| mean samples | 6.271171 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 108.002393 | s |  | `day_type=2` |
| p50 speed kmh | 23.446829 | km/h |  | `day_type=2` |
| mean samples | 7.198799 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 112.194378 | s |  | `day_type=2` |
| p50 speed kmh | 22.509098 | km/h |  | `day_type=2` |
| mean samples | 7.07958 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 114.145156 | s |  | `day_type=2` |
| p50 speed kmh | 22.142494 | km/h |  | `day_type=2` |
| mean samples | 7.246246 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 113.536703 | s |  | `day_type=2` |
| p50 speed kmh | 22.240453 | km/h |  | `day_type=2` |
| mean samples | 7.238739 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 111.222865 | s |  | `day_type=2` |
| p50 speed kmh | 22.793236 | km/h |  | `day_type=2` |
| mean samples | 7.128829 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 109.45079 | s |  | `day_type=2` |
| p50 speed kmh | 23.059018 | km/h |  | `day_type=2` |
| mean samples | 7.009009 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 111.316027 | s |  | `day_type=2` |
| p50 speed kmh | 22.931359 | km/h |  | `day_type=2` |
| mean samples | 7.194895 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 115.785429 | s |  | `day_type=2` |
| p50 speed kmh | 22.242425 | km/h |  | `day_type=2` |
| mean samples | 7.140541 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 122.155162 | s |  | `day_type=2` |
| p50 speed kmh | 21.55932 | km/h |  | `day_type=2` |
| mean samples | 6.918619 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 128.739634 | s |  | `day_type=2` |
| p50 speed kmh | 20.89657 | km/h |  | `day_type=2` |
| mean samples | 7.008108 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 131.340219 | s |  | `day_type=2` |
| p50 speed kmh | 20.612375 | km/h |  | `day_type=2` |
| mean samples | 7.114414 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 125.963276 | s |  | `day_type=2` |
| p50 speed kmh | 21.060672 | km/h |  | `day_type=2` |
| mean samples | 7.04024 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 118.95852 | s |  | `day_type=2` |
| p50 speed kmh | 21.772946 | km/h |  | `day_type=2` |
| mean samples | 6.890991 | mẫu |  | `day_type=2` |
| Số ô | 3,330 | ô |  | `day_type=2` |
| mean p50 sec | 114.821429 | s |  | `day_type=2` |
| p50 speed kmh | 22.226187 | km/h |  | `day_type=2` |
| mean samples | 6.558859 | mẫu |  | `day_type=2` |

*… còn 4 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `baseline-quality.csv`

*Census chất lượng baseline theo tier* — bảng agg_segment_travel_times

- Nhóm: `baseline-20261127` · Nguồn: serving_bus_system.db (build 27/11)
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Build 27/11 → tham chiếu

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số ô | 106,561 | ô |  | `quality_tier=0` |
| mean samples | 13.741829 | mẫu |  | `quality_tier=0` |
| mean p50 sec | 123.182739 | s |  | `quality_tier=0` |
| mean speed kmh | 21.730616 | km/h |  | `quality_tier=0` |
| Số ô | 39,077 | ô |  | `quality_tier=1` |
| mean samples | 4.643883 | mẫu |  | `quality_tier=1` |
| mean p50 sec | 115.530138 | s |  | `quality_tier=1` |
| mean speed kmh | 25.395831 | km/h |  | `quality_tier=1` |
| Số ô | 21,234 | ô |  | `quality_tier=2` |
| mean samples | 1.162334 | mẫu |  | `quality_tier=2` |
| mean p50 sec | 114.243688 | s |  | `quality_tier=2` |
| mean speed kmh | 24.952724 | km/h |  | `quality_tier=2` |
| Số ô | 2,958 | ô |  | `quality_tier=3` |
| mean samples | 0 | mẫu |  | `quality_tier=3` |
| mean p50 sec | 96.69931 | s |  | `quality_tier=3` |
| mean speed kmh | 23.395283 | km/h |  | `quality_tier=3` |

#### `baseline-route-stats.csv`

*Thống kê baseline theo tuyến* — bảng agg_segment_travel_times

- Nhóm: `baseline-20261127` · Nguồn: serving_bus_system.db (build 27/11)
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Build 27/11 → tham chiếu; vận tốc suy luận

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số ô | 3,519 | ô |  | `route_code=01` |
| directions | 2 |  |  | `route_code=01` |
| segments | 35 |  |  | `route_code=01` |
| mean p50 sec | 136.923132 | s |  | `route_code=01` |
| p50 speed kmh | 17.257981 | km/h |  | `route_code=01` |
| Số ô | 3,468 | ô |  | `route_code=02` |
| directions | 2 |  |  | `route_code=02` |
| segments | 35 |  |  | `route_code=02` |
| mean p50 sec | 109.533486 | s |  | `route_code=02` |
| p50 speed kmh | 17.154077 | km/h |  | `route_code=02` |
| Số ô | 3,417 | ô |  | `route_code=05` |
| directions | 2 |  |  | `route_code=05` |
| segments | 35 |  |  | `route_code=05` |
| mean p50 sec | 133.625241 | s |  | `route_code=05` |
| p50 speed kmh | 17.433782 | km/h |  | `route_code=05` |
| Số ô | 1,989 | ô |  | `route_code=07` |
| directions | 2 |  |  | `route_code=07` |
| segments | 22 |  |  | `route_code=07` |
| mean p50 sec | 171.559884 | s |  | `route_code=07` |
| p50 speed kmh | 30.439571 | km/h |  | `route_code=07` |
| Số ô | 3,366 | ô |  | `route_code=08A` |
| directions | 2 |  |  | `route_code=08A` |
| segments | 35 |  |  | `route_code=08A` |
| mean p50 sec | 103.910713 | s |  | `route_code=08A` |
| p50 speed kmh | 20.188707 | km/h |  | `route_code=08A` |
| Số ô | 6,579 | ô |  | `route_code=101A` |
| directions | 2 |  |  | `route_code=101A` |
| segments | 66 |  |  | `route_code=101A` |
| mean p50 sec | 98.40725 | s |  | `route_code=101A` |
| p50 speed kmh | 30.232296 | km/h |  | `route_code=101A` |
| Số ô | 3,723 | ô |  | `route_code=105` |
| directions | 2 |  |  | `route_code=105` |
| segments | 38 |  |  | `route_code=105` |
| mean p50 sec | 110.84437 | s |  | `route_code=105` |
| p50 speed kmh | 18.612678 | km/h |  | `route_code=105` |
| Số ô | 5,355 | ô |  | `route_code=107` |
| directions | 2 |  |  | `route_code=107` |
| segments | 54 |  |  | `route_code=107` |
| mean p50 sec | 114.411653 | s |  | `route_code=107` |
| p50 speed kmh | 30.482265 | km/h |  | `route_code=107` |
| Số ô | 2,652 | ô |  | `route_code=109` |
| directions | 2 |  |  | `route_code=109` |
| segments | 30 |  |  | `route_code=109` |
| mean p50 sec | 113.488081 | s |  | `route_code=109` |
| p50 speed kmh | 32.774634 | km/h |  | `route_code=109` |
| Số ô | 2,499 | ô |  | `route_code=11` |
| directions | 2 |  |  | `route_code=11` |
| segments | 25 |  |  | `route_code=11` |
| mean p50 sec | 150.693445 | s |  | `route_code=11` |
| p50 speed kmh | 19.81165 | km/h |  | `route_code=11` |
| Số ô | 3,672 | ô |  | `route_code=122` |
| directions | 2 |  |  | `route_code=122` |
| segments | 37 |  |  | `route_code=122` |
| mean p50 sec | 99.588644 | s |  | `route_code=122` |
| p50 speed kmh | 33.777732 | km/h |  | `route_code=122` |
| Số ô | 2,142 | ô |  | `route_code=123` |
| directions | 2 |  |  | `route_code=123` |
| segments | 21 |  |  | `route_code=123` |
| mean p50 sec | 132.595075 | s |  | `route_code=123` |
| p50 speed kmh | 32.00051 | km/h |  | `route_code=123` |
| Số ô | 1,887 | ô |  | `route_code=13` |
| directions | 2 |  |  | `route_code=13` |
| segments | 19 |  |  | `route_code=13` |
| mean p50 sec | 139.892146 | s |  | `route_code=13` |
| p50 speed kmh | 19.653362 | km/h |  | `route_code=13` |
| Số ô | 2,856 | ô |  | `route_code=146` |
| directions | 2 |  |  | `route_code=146` |
| segments | 30 |  |  | `route_code=146` |
| mean p50 sec | 141.943452 | s |  | `route_code=146` |
| p50 speed kmh | 25.120342 | km/h |  | `route_code=146` |
| Số ô | 4,029 | ô |  | `route_code=17` |
| directions | 2 |  |  | `route_code=17` |
| segments | 40 |  |  | `route_code=17` |
| mean p50 sec | 117.970581 | s |  | `route_code=17` |
| p50 speed kmh | 27.053545 | km/h |  | `route_code=17` |
| Số ô | 4,335 | ô |  | `route_code=19` |
| directions | 2 |  |  | `route_code=19` |
| segments | 45 |  |  | `route_code=19` |
| mean p50 sec | 113.901633 | s |  | `route_code=19` |
| p50 speed kmh | 20.359503 | km/h |  | `route_code=19` |
| Số ô | 3,009 | ô |  | `route_code=21A` |
| directions | 2 |  |  | `route_code=21A` |
| segments | 32 |  |  | `route_code=21A` |
| mean p50 sec | 104.101349 | s |  | `route_code=21A` |
| p50 speed kmh | 18.904166 | km/h |  | `route_code=21A` |
| Số ô | 3,570 | ô |  | `route_code=22A` |
| directions | 2 |  |  | `route_code=22A` |
| segments | 35 |  |  | `route_code=22A` |
| mean p50 sec | 132.759406 | s |  | `route_code=22A` |
| p50 speed kmh | 18.318837 | km/h |  | `route_code=22A` |
| Số ô | 2,907 | ô |  | `route_code=26` |
| directions | 2 |  |  | `route_code=26` |
| segments | 29 |  |  | `route_code=26` |
| mean p50 sec | 134.920038 | s |  | `route_code=26` |
| p50 speed kmh | 15.727849 | km/h |  | `route_code=26` |
| Số ô | 4,131 | ô |  | `route_code=27` |
| directions | 2 |  |  | `route_code=27` |
| segments | 43 |  |  | `route_code=27` |
| mean p50 sec | 101.640458 | s |  | `route_code=27` |
| p50 speed kmh | 19.570681 | km/h |  | `route_code=27` |
| Số ô | 3,519 | ô |  | `route_code=28` |
| directions | 2 |  |  | `route_code=28` |
| segments | 39 |  |  | `route_code=28` |
| mean p50 sec | 124.789821 | s |  | `route_code=28` |
| p50 speed kmh | 19.272285 | km/h |  | `route_code=28` |
| Số ô | 2,958 | ô |  | `route_code=32` |
| directions | 2 |  |  | `route_code=32` |
| segments | 30 |  |  | `route_code=32` |
| mean p50 sec | 122.632032 | s |  | `route_code=32` |
| p50 speed kmh | 18.823765 | km/h |  | `route_code=32` |
| Số ô | 2,448 | ô |  | `route_code=34` |
| directions | 2 |  |  | `route_code=34` |
| segments | 25 |  |  | `route_code=34` |
| mean p50 sec | 147.503558 | s |  | `route_code=34` |
| p50 speed kmh | 16.63185 | km/h |  | `route_code=34` |
| Số ô | 3,162 | ô |  | `route_code=35A` |
| directions | 2 |  |  | `route_code=35A` |
| segments | 31 |  |  | `route_code=35A` |
| mean p50 sec | 110.846553 | s |  | `route_code=35A` |
| p50 speed kmh | 18.645252 | km/h |  | `route_code=35A` |
| Số ô | 3,570 | ô |  | `route_code=37` |
| directions | 2 |  |  | `route_code=37` |
| segments | 37 |  |  | `route_code=37` |
| mean p50 sec | 122.928832 | s |  | `route_code=37` |
| p50 speed kmh | 20.044597 | km/h |  | `route_code=37` |
| Số ô | 3,723 | ô |  | `route_code=38` |
| directions | 2 |  |  | `route_code=38` |
| segments | 38 |  |  | `route_code=38` |
| mean p50 sec | 122.408388 | s |  | `route_code=38` |
| p50 speed kmh | 17.915914 | km/h |  | `route_code=38` |
| Số ô | 4,335 | ô |  | `route_code=39` |
| directions | 2 |  |  | `route_code=39` |
| segments | 44 |  |  | `route_code=39` |
| mean p50 sec | 109.544404 | s |  | `route_code=39` |
| p50 speed kmh | 19.614677 | km/h |  | `route_code=39` |
| Số ô | 3,009 | ô |  | `route_code=40` |
| directions | 2 |  |  | `route_code=40` |
| segments | 30 |  |  | `route_code=40` |
| mean p50 sec | 131.574716 | s |  | `route_code=40` |
| p50 speed kmh | 24.808433 | km/h |  | `route_code=40` |
| Số ô | 3,978 | ô |  | `route_code=42` |
| directions | 2 |  |  | `route_code=42` |
| segments | 40 |  |  | `route_code=42` |
| mean p50 sec | 126.601011 | s |  | `route_code=42` |
| p50 speed kmh | 20.710982 | km/h |  | `route_code=42` |
| Số ô | 3,111 | ô |  | `route_code=43` |
| directions | 2 |  |  | `route_code=43` |
| segments | 31 |  |  | `route_code=43` |
| mean p50 sec | 143.181723 | s |  | `route_code=43` |
| p50 speed kmh | 20.646084 | km/h |  | `route_code=43` |
| Số ô | 3,876 | ô |  | `route_code=48` |
| directions | 2 |  |  | `route_code=48` |
| segments | 39 |  |  | `route_code=48` |
| mean p50 sec | 113.796556 | s |  | `route_code=48` |
| p50 speed kmh | 23.903855 | km/h |  | `route_code=48` |
| Số ô | 3,570 | ô |  | `route_code=51` |
| directions | 2 |  |  | `route_code=51` |
| segments | 37 |  |  | `route_code=51` |
| mean p50 sec | 130.374678 | s |  | `route_code=51` |
| p50 speed kmh | 19.744116 | km/h |  | `route_code=51` |
| Số ô | 3,825 | ô |  | `route_code=56B` |
| directions | 2 |  |  | `route_code=56B` |
| segments | 38 |  |  | `route_code=56B` |
| mean p50 sec | 99.904437 | s |  | `route_code=56B` |
| p50 speed kmh | 29.857601 | km/h |  | `route_code=56B` |
| Số ô | 4,845 | ô |  | `route_code=61` |
| directions | 2 |  |  | `route_code=61` |
| segments | 48 |  |  | `route_code=61` |
| mean p50 sec | 102.454305 | s |  | `route_code=61` |
| p50 speed kmh | 29.923345 | km/h |  | `route_code=61` |
| Số ô | 4,284 | ô |  | `route_code=64` |
| directions | 2 |  |  | `route_code=64` |
| segments | 42 |  |  | `route_code=64` |
| mean p50 sec | 118.188992 | s |  | `route_code=64` |
| p50 speed kmh | 30.367023 | km/h |  | `route_code=64` |
| Số ô | 5,661 | ô |  | `route_code=67` |
| directions | 2 |  |  | `route_code=67` |
| segments | 57 |  |  | `route_code=67` |
| mean p50 sec | 90.955087 | s |  | `route_code=67` |
| p50 speed kmh | 27.402212 | km/h |  | `route_code=67` |
| Số ô | 1,989 | ô |  | `route_code=90` |
| directions | 2 |  |  | `route_code=90` |
| segments | 22 |  |  | `route_code=90` |
| mean p50 sec | 171.23004 | s |  | `route_code=90` |
| p50 speed kmh | 20.957967 | km/h |  | `route_code=90` |
| Số ô | 6,018 | ô |  | `route_code=92` |
| directions | 2 |  |  | `route_code=92` |
| segments | 59 |  |  | `route_code=92` |
| mean p50 sec | 94.050861 | s |  | `route_code=92` |
| p50 speed kmh | 29.000506 | km/h |  | `route_code=92` |
| Số ô | 2,805 | ô |  | `route_code=99` |
| directions | 2 |  |  | `route_code=99` |
| segments | 28 |  |  | `route_code=99` |
| mean p50 sec | 120.359137 | s |  | `route_code=99` |
| p50 speed kmh | 17.677384 | km/h |  | `route_code=99` |
| Số ô | 2,040 | ô |  | `route_code=BRT01` |
| directions | 2 |  |  | `route_code=BRT01` |
| segments | 20 |  |  | `route_code=BRT01` |
| mean p50 sec | 103.573892 | s |  | `route_code=BRT01` |
| p50 speed kmh | 22.628358 | km/h |  | `route_code=BRT01` |

*… còn 40 claim nữa (đã lược để đọc); xem đủ trong `nhan-dinh.json`.*

#### `baseline-slowest.csv`

*30 ô baseline chậm nhất* — bảng agg_segment_travel_times

- Nhóm: `baseline-20261127` · Nguồn: serving_bus_system.db (build 27/11)
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Top 30 theo tt_p50; build 27/11 → tham chiếu

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| segment length m | 19151.4 | m |  | `route_code=E10` |
| tt p50 sec | 2304.91 | s |  | `route_code=E10` |
| speed kmh | 29.912248 | km/h |  | `route_code=E10` |
| segment length m | 4953.2 | m |  | `route_code=E03` |
| tt p50 sec | 2257.31 | s |  | `route_code=E03` |
| speed kmh | 7.899456 | km/h |  | `route_code=E03` |
| segment length m | 19151.4 | m |  | `route_code=E10` |
| tt p50 sec | 2165.18 | s |  | `route_code=E10` |
| speed kmh | 31.842637 | km/h |  | `route_code=E10` |
| segment length m | 5020.3 | m |  | `route_code=E04` |
| tt p50 sec | 2084.16 | s |  | `route_code=E04` |
| speed kmh | 8.671637 | km/h |  | `route_code=E04` |
| segment length m | 5020.3 | m |  | `route_code=E04` |
| tt p50 sec | 2084.16 | s |  | `route_code=E04` |
| speed kmh | 8.671637 | km/h |  | `route_code=E04` |
| segment length m | 19151.4 | m |  | `route_code=E10` |
| tt p50 sec | 2042.97 | s |  | `route_code=E10` |
| speed kmh | 33.747456 | km/h |  | `route_code=E10` |
| segment length m | 5020.3 | m |  | `route_code=E04` |
| tt p50 sec | 2039.41 | s |  | `route_code=E04` |
| speed kmh | 8.861916 | km/h |  | `route_code=E04` |
| segment length m | 5020.3 | m |  | `route_code=E04` |
| tt p50 sec | 2011.83 | s |  | `route_code=E04` |
| speed kmh | 8.983403 | km/h |  | `route_code=E04` |
| segment length m | 11959.9 | m |  | `route_code=90` |
| tt p50 sec | 1993.68 | s |  | `route_code=90` |
| speed kmh | 21.596064 | km/h |  | `route_code=90` |
| segment length m | 4953.2 | m |  | `route_code=E03` |
| tt p50 sec | 1978.5 | s |  | `route_code=E03` |
| speed kmh | 9.012646 | km/h |  | `route_code=E03` |
| segment length m | 19151.4 | m |  | `route_code=E10` |
| tt p50 sec | 1971.89 | s |  | `route_code=E10` |
| speed kmh | 34.963938 | km/h |  | `route_code=E10` |
| segment length m | 5020.3 | m |  | `route_code=E04` |
| tt p50 sec | 1924.83 | s |  | `route_code=E04` |
| speed kmh | 9.389442 | km/h |  | `route_code=E04` |
| segment length m | 4,854 | m |  | `route_code=61` |
| tt p50 sec | 1905.04 | s |  | `route_code=61` |
| speed kmh | 9.172721 | km/h |  | `route_code=61` |
| segment length m | 5074.2 | m |  | `route_code=40` |
| tt p50 sec | 1900.31 | s |  | `route_code=40` |
| speed kmh | 9.612705 | km/h |  | `route_code=40` |
| segment length m | 5074.2 | m |  | `route_code=40` |
| tt p50 sec | 1886.95 | s |  | `route_code=40` |
| speed kmh | 9.680765 | km/h |  | `route_code=40` |
| segment length m | 11959.9 | m |  | `route_code=90` |
| tt p50 sec | 1880.65 | s |  | `route_code=90` |
| speed kmh | 22.894021 | km/h |  | `route_code=90` |
| segment length m | 5074.2 | m |  | `route_code=40` |
| tt p50 sec | 1848.88 | s |  | `route_code=40` |
| speed kmh | 9.8801 | km/h |  | `route_code=40` |
| segment length m | 5820.5 | m |  | `route_code=51` |
| tt p50 sec | 1848.12 | s |  | `route_code=51` |
| speed kmh | 11.3379 | km/h |  | `route_code=51` |
| segment length m | 5820.5 | m |  | `route_code=51` |
| tt p50 sec | 1844.18 | s |  | `route_code=51` |
| speed kmh | 11.362123 | km/h |  | `route_code=51` |
| segment length m | 5820.5 | m |  | `route_code=51` |
| tt p50 sec | 1823.53 | s |  | `route_code=51` |
| speed kmh | 11.49079 | km/h |  | `route_code=51` |
| segment length m | 4953.2 | m |  | `route_code=E03` |
| tt p50 sec | 1822.39 | s |  | `route_code=E03` |
| speed kmh | 9.784689 | km/h |  | `route_code=E03` |
| segment length m | 5074.2 | m |  | `route_code=40` |
| tt p50 sec | 1814.85 | s |  | `route_code=40` |
| speed kmh | 10.065361 | km/h |  | `route_code=40` |
| segment length m | 4953.2 | m |  | `route_code=E03` |
| tt p50 sec | 1809.13 | s |  | `route_code=E03` |
| speed kmh | 9.856406 | km/h |  | `route_code=E03` |
| segment length m | 5820.5 | m |  | `route_code=51` |
| tt p50 sec | 1794.82 | s |  | `route_code=51` |
| speed kmh | 11.674597 | km/h |  | `route_code=51` |
| segment length m | 5820.5 | m |  | `route_code=51` |
| tt p50 sec | 1794.82 | s |  | `route_code=51` |
| speed kmh | 11.674597 | km/h |  | `route_code=51` |
| segment length m | 4953.2 | m |  | `route_code=E03` |
| tt p50 sec | 1780.7 | s |  | `route_code=E03` |
| speed kmh | 10.01377 | km/h |  | `route_code=E03` |
| segment length m | 4953.2 | m |  | `route_code=E03` |
| tt p50 sec | 1752.26 | s |  | `route_code=E03` |
| speed kmh | 10.176298 | km/h |  | `route_code=E03` |
| segment length m | 4957.1 | m |  | `route_code=E01` |
| tt p50 sec | 1740.74 | s |  | `route_code=E01` |
| speed kmh | 10.251709 | km/h |  | `route_code=E01` |
| segment length m | 5074.2 | m |  | `route_code=40` |
| tt p50 sec | 1737.02 | s |  | `route_code=40` |
| speed kmh | 10.516356 | km/h |  | `route_code=40` |
| segment length m | 4953.2 | m |  | `route_code=E03` |
| tt p50 sec | 1733.2 | s |  | `route_code=E03` |
| speed kmh | 10.288207 | km/h |  | `route_code=E03` |

#### `hdfs-snapshot-summary.json`

*Lần chạy HDFS→Silver toàn cụm (bản chụp 17/11)* — HDFS snapshot 2026-10-07 → 2026-11-12, 54 tuyến, 6.076 lô

- Nhóm: `hdfs-20261117` · Nguồn: collect_hdfs_snapshot.py (trích summary.json trong archive)
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Lần chạy thật ngày 17/11/2026, trích lại 29/11: nêu như chứng cứ lịch sử có ngày và phạm vi, không phải số ETA hiện hành

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| Số tuyến | 54 | tuyến |  | `routes` |
| Số lô | 6,076 | lô |  | `batches` |
| verified raw bytes | 5,433,831,020 | bytes |  | `verified_raw_bytes` |
| elapsed seconds | 1636.261 | s |  | `elapsed_seconds` |
| executor hosts | 2 |  |  | `executor_hosts` |
| spark partitions | 32 | phân vùng |  | `spark_partitions` |
| vehicle sessions | 51,804 | phiên |  | `vehicle_sessions` |
| largest session events | 875 | sự kiện |  | `largest_session_events` |
| raw bus rows | 12,988,883 | dòng |  | `raw_bus_rows` |
| accepted bus rows | 7,568,398 | dòng |  | `accepted_bus_rows` |
| unique bus events | 9,718,018 | sự kiện |  | `unique_bus_events` |
| duplicate bus observations | 3,004,451 | quan sát |  | `duplicate_bus_observations` |
| rejected rows | 2,416,034 | dòng |  | `rejected_rows` |
| raw incident rows | 381,180 | dòng |  | `raw_incident_rows` |

### 2.4. Hạ tầng

#### `timbus-peer-review.csv`

*Peer review TimBus (trước/sau sửa)* — hai lần chạy thử

- Nhóm: `timbus-peer-review` · Nguồn: archive/docs/evidence/timbus_peer_review/*
- Đo lúc: 2026-11-29 · Độ tươi: **reference** · Trích được: có
- Lưu ý: Hai lần chạy thử, không phải vận hành liên tục

| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |
|---|---:|---|---:|---|
| value | 0 |  |  | `variant=before_fix` |
| value | 1 |  |  | `variant=before_fix` |
| value | 2 |  |  | `variant=before_fix` |
| value | 1 |  |  | `variant=before_fix` |
| value | 1 |  |  | `variant=before_fix` |
| value | 19.2 |  |  | `variant=before_fix` |
| value | 15.6 |  |  | `variant=before_fix` |
| value | 13.44 |  |  | `variant=before_fix` |
| value | 12 |  |  | `variant=before_fix` |
| value | 0 |  |  | `variant=after_fix` |
| value | 0 |  |  | `variant=after_fix` |
| value | 2 |  |  | `variant=after_fix` |
| value | 2 |  |  | `variant=after_fix` |
| value | 1 |  |  | `variant=after_fix` |
| value | 19.2 |  |  | `variant=after_fix` |
| value | 15.6 |  |  | `variant=after_fix` |
| value | 13.44 |  |  | `variant=after_fix` |
| value | 12 |  |  | `variant=after_fix` |

## 3. Kho chứng cứ lịch sử (archive — không trích)

60 tệp JSON chứng cứ lịch sử, tổng **10,087** claim, không in giá trị ở đây.

| Tệp | Số claim |
|---|---:|
| `archive/docs/evidence/codebase_audit_20261126/00_data_correctness.json` | 418 |
| `archive/docs/evidence/codebase_audit_20261126/01_static_hygiene.json` | 502 |
| `archive/docs/evidence/codebase_audit_20261126/03_filter_funnel.json` | 71 |
| `archive/docs/evidence/eta_model_inventory_20261117.json` | 12 |
| `archive/docs/evidence/eta_release_serving_20261117.json` | 10 |
| `archive/docs/evidence/hdfs_full_history/import_summary.json` | 8 |
| `archive/docs/evidence/hdfs_full_history/verification.json` | 9 |
| `archive/docs/evidence/hdfs_full_silver/artifact_manifest.json` | 45 |
| `archive/docs/evidence/hdfs_full_silver/bootstrap_restore.json` | 20 |
| `archive/docs/evidence/hdfs_full_silver/consumer_verification.json` | 7 |
| `archive/docs/evidence/hdfs_full_silver/domain_workflow.json` | 26 |
| `archive/docs/evidence/hdfs_full_silver/full_noop.json` | 3 |
| `archive/docs/evidence/hdfs_full_silver/full_verification.json` | 17 |
| `archive/docs/evidence/hdfs_full_silver/http_after_restart.json` | 8 |
| `archive/docs/evidence/hdfs_full_silver/http_initial_cold.json` | 8 |
| `archive/docs/evidence/hdfs_full_silver/offline_verification.json` | 17 |
| `archive/docs/evidence/hdfs_full_silver/publication_recovery.json` | 3 |
| `archive/docs/evidence/hdfs_full_silver/retry_parity.json` | 18 |
| `archive/docs/evidence/hdfs_full_silver/smoke_parity.json` | 10 |
| `archive/docs/evidence/hdfs_full_silver/source_hashes.json` | 2 |
| `archive/docs/evidence/hdfs_full_silver/storage_observation.json` | 12 |
| `archive/docs/evidence/hdfs_full_silver/summary.json` | 23 |
| `archive/docs/evidence/hdfs_full_silver/validation.json` | 4 |
| `archive/docs/evidence/hdfs_p2/2026-11-11T131403+0700/07_checkpoint.json` | 7 |
| `archive/docs/evidence/hdfs_p3a/observed_validation.json` | 21 |
| `archive/docs/evidence/hdfs_p3b/scale_report.json` | 26 |
| `archive/docs/evidence/hdfs_u1/hf_inspection.json` | 113 |
| `archive/docs/evidence/hdfs_u2/result.json` | 11 |
| `archive/docs/evidence/hdfs_u3/http_snapshot_query.json` | 3 |
| `archive/docs/evidence/hdfs_u3/published_snapshot.json` | 19 |
| `archive/docs/evidence/hdfs_u3/unpublished_attempt.json` | 17 |
| `archive/docs/evidence/hdfs_u456/artifact_manifest.json` | 45 |
| `archive/docs/evidence/hdfs_u456/consumer_verification.json` | 7 |
| `archive/docs/evidence/hdfs_u456/offline_verification.json` | 17 |
| `archive/docs/evidence/hdfs_u456/workflow_replay.json` | 26 |
| `archive/docs/evidence/spec41_20261117/behavior_summary.json` | 72 |
| `archive/docs/evidence/spec41_20261117/installed_http_replay.json` | 67 |
| `archive/docs/evidence/spec41_20261117/installed_projection_parity.json` | 7 |
| `archive/docs/evidence/spec41_20261117/lead_speed_sensitivity.json` | 1,156 |
| `archive/docs/evidence/spec41_20261117/ml_feature_importance.json` | 977 |
| `archive/docs/evidence/spec41_20261117/progress_20261117.json` | 678 |
| `archive/docs/evidence/spec41_20261117/projection_comparison_hashes.json` | 5 |
| `archive/docs/evidence/spec41_20261117/projection_methods_report.json` | 183 |
| `archive/docs/evidence/spec41_20261117/speed_reset_replay.json` | 3,915 |
| `archive/docs/evidence/spec41_20261117/streaming_evidence_hashes.json` | 6 |
| `archive/docs/evidence/spec41_20261117/streaming_field_effects.json` | 264 |
| `archive/docs/evidence/spec41_20261117/streaming_report.json` | 163 |
| `archive/docs/evidence/spec41_20261117/viet_duc_summary.json` | 423 |
| `archive/docs/evidence/timbus_peer_review/results.json` | 10 |
| `archive/docs/evidence/timbus_peer_review/results_after_fix.json` | 10 |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/all_hops_actual_ge30.json` | 16 |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/all_hops_all_positive.json` | 16 |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/index.json` | 132 |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k01_actual_ge30.json` | 16 |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k01_all_positive.json` | 16 |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k02_actual_ge30.json` | 16 |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k02_all_positive.json` | 16 |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k05_actual_ge30.json` | 16 |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k05_all_positive.json` | 16 |
| `hdfs-evidence.csv` | 326 |

## 4. Danh mục artifact

| Artifact | Là gì | Độ tươi | Citable | Claim | Nhóm | Nguồn |
|---|---|---|---|---:|---|---|
| `archive/docs/evidence/codebase_audit_20261126/00_data_correctness.json` | archive/docs/evidence/codebase_audit_20261126/00_data_correctness.json | archive | không | 418 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/codebase_audit_20261126/01_static_hygiene.json` | archive/docs/evidence/codebase_audit_20261126/01_static_hygiene.json | archive | không | 502 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/codebase_audit_20261126/03_filter_funnel.json` | archive/docs/evidence/codebase_audit_20261126/03_filter_funnel.json | archive | không | 71 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/eta_model_inventory_20261117.json` | archive/docs/evidence/eta_model_inventory_20261117.json | archive | không | 12 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/eta_release_serving_20261117.json` | archive/docs/evidence/eta_release_serving_20261117.json | archive | không | 10 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_history/import_summary.json` | archive/docs/evidence/hdfs_full_history/import_summary.json | archive | không | 8 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_history/verification.json` | archive/docs/evidence/hdfs_full_history/verification.json | archive | không | 9 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/artifact_manifest.json` | archive/docs/evidence/hdfs_full_silver/artifact_manifest.json | archive | không | 45 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/bootstrap_restore.json` | archive/docs/evidence/hdfs_full_silver/bootstrap_restore.json | archive | không | 20 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/consumer_verification.json` | archive/docs/evidence/hdfs_full_silver/consumer_verification.json | archive | không | 7 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/domain_workflow.json` | archive/docs/evidence/hdfs_full_silver/domain_workflow.json | archive | không | 26 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/full_noop.json` | archive/docs/evidence/hdfs_full_silver/full_noop.json | archive | không | 3 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/full_verification.json` | archive/docs/evidence/hdfs_full_silver/full_verification.json | archive | không | 17 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/http_after_restart.json` | archive/docs/evidence/hdfs_full_silver/http_after_restart.json | archive | không | 8 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/http_initial_cold.json` | archive/docs/evidence/hdfs_full_silver/http_initial_cold.json | archive | không | 8 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/offline_verification.json` | archive/docs/evidence/hdfs_full_silver/offline_verification.json | archive | không | 17 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/publication_recovery.json` | archive/docs/evidence/hdfs_full_silver/publication_recovery.json | archive | không | 3 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/retry_parity.json` | archive/docs/evidence/hdfs_full_silver/retry_parity.json | archive | không | 18 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/smoke_parity.json` | archive/docs/evidence/hdfs_full_silver/smoke_parity.json | archive | không | 10 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/source_hashes.json` | archive/docs/evidence/hdfs_full_silver/source_hashes.json | archive | không | 2 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/storage_observation.json` | archive/docs/evidence/hdfs_full_silver/storage_observation.json | archive | không | 12 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/summary.json` | archive/docs/evidence/hdfs_full_silver/summary.json | archive | không | 23 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_full_silver/validation.json` | archive/docs/evidence/hdfs_full_silver/validation.json | archive | không | 4 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_p2/2026-11-11T131403+0700/07_checkpoint.json` | archive/docs/evidence/hdfs_p2/2026-11-11T131403+0700/07_checkpoint.json | archive | không | 7 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_p3a/observed_validation.json` | archive/docs/evidence/hdfs_p3a/observed_validation.json | archive | không | 21 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_p3b/scale_report.json` | archive/docs/evidence/hdfs_p3b/scale_report.json | archive | không | 26 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_u1/hf_inspection.json` | archive/docs/evidence/hdfs_u1/hf_inspection.json | archive | không | 113 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_u2/result.json` | archive/docs/evidence/hdfs_u2/result.json | archive | không | 11 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_u3/http_snapshot_query.json` | archive/docs/evidence/hdfs_u3/http_snapshot_query.json | archive | không | 3 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_u3/published_snapshot.json` | archive/docs/evidence/hdfs_u3/published_snapshot.json | archive | không | 19 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_u3/unpublished_attempt.json` | archive/docs/evidence/hdfs_u3/unpublished_attempt.json | archive | không | 17 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_u456/artifact_manifest.json` | archive/docs/evidence/hdfs_u456/artifact_manifest.json | archive | không | 45 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_u456/consumer_verification.json` | archive/docs/evidence/hdfs_u456/consumer_verification.json | archive | không | 7 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_u456/offline_verification.json` | archive/docs/evidence/hdfs_u456/offline_verification.json | archive | không | 17 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/hdfs_u456/workflow_replay.json` | archive/docs/evidence/hdfs_u456/workflow_replay.json | archive | không | 26 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/behavior_summary.json` | archive/docs/evidence/spec41_20261117/behavior_summary.json | archive | không | 72 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/installed_http_replay.json` | archive/docs/evidence/spec41_20261117/installed_http_replay.json | archive | không | 67 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/installed_projection_parity.json` | archive/docs/evidence/spec41_20261117/installed_projection_parity.json | archive | không | 7 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/lead_speed_sensitivity.json` | archive/docs/evidence/spec41_20261117/lead_speed_sensitivity.json | archive | không | 1,156 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/ml_feature_importance.json` | archive/docs/evidence/spec41_20261117/ml_feature_importance.json | archive | không | 977 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/progress_20261117.json` | archive/docs/evidence/spec41_20261117/progress_20261117.json | archive | không | 678 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/projection_comparison_hashes.json` | archive/docs/evidence/spec41_20261117/projection_comparison_hashes.json | archive | không | 5 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/projection_methods_report.json` | archive/docs/evidence/spec41_20261117/projection_methods_report.json | archive | không | 183 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/speed_reset_replay.json` | archive/docs/evidence/spec41_20261117/speed_reset_replay.json | archive | không | 3,915 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/streaming_evidence_hashes.json` | archive/docs/evidence/spec41_20261117/streaming_evidence_hashes.json | archive | không | 6 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/streaming_field_effects.json` | archive/docs/evidence/spec41_20261117/streaming_field_effects.json | archive | không | 264 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/streaming_report.json` | archive/docs/evidence/spec41_20261117/streaming_report.json | archive | không | 163 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/spec41_20261117/viet_duc_summary.json` | archive/docs/evidence/spec41_20261117/viet_duc_summary.json | archive | không | 423 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/timbus_peer_review/results.json` | archive/docs/evidence/timbus_peer_review/results.json | archive | không | 10 | archive | docs/evidence (bản sao) |
| `archive/docs/evidence/timbus_peer_review/results_after_fix.json` | archive/docs/evidence/timbus_peer_review/results_after_fix.json | archive | không | 10 | archive | docs/evidence (bản sao) |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/all_hops_actual_ge30.json` | archive/docs/figures/ml_evaluation/live_raw_20261117/all_hops_actual_ge30.json | archive | không | 16 | archive | docs/evidence (bản sao) |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/all_hops_all_positive.json` | archive/docs/figures/ml_evaluation/live_raw_20261117/all_hops_all_positive.json | archive | không | 16 | archive | docs/evidence (bản sao) |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/index.json` | archive/docs/figures/ml_evaluation/live_raw_20261117/index.json | archive | không | 132 | archive | docs/evidence (bản sao) |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k01_actual_ge30.json` | archive/docs/figures/ml_evaluation/live_raw_20261117/k01_actual_ge30.json | archive | không | 16 | archive | docs/evidence (bản sao) |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k01_all_positive.json` | archive/docs/figures/ml_evaluation/live_raw_20261117/k01_all_positive.json | archive | không | 16 | archive | docs/evidence (bản sao) |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k02_actual_ge30.json` | archive/docs/figures/ml_evaluation/live_raw_20261117/k02_actual_ge30.json | archive | không | 16 | archive | docs/evidence (bản sao) |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k02_all_positive.json` | archive/docs/figures/ml_evaluation/live_raw_20261117/k02_all_positive.json | archive | không | 16 | archive | docs/evidence (bản sao) |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k05_actual_ge30.json` | archive/docs/figures/ml_evaluation/live_raw_20261117/k05_actual_ge30.json | archive | không | 16 | archive | docs/evidence (bản sao) |
| `archive/docs/figures/ml_evaluation/live_raw_20261117/k05_all_positive.json` | archive/docs/figures/ml_evaluation/live_raw_20261117/k05_all_positive.json | archive | không | 16 | archive | docs/evidence (bản sao) |
| `baseline-profile.csv` | Hồ sơ baseline theo giờ/ngày | reference | có | 204 | baseline-20261127 | serving_bus_system.db (build 27/11) |
| `baseline-quality.csv` | Census chất lượng baseline theo tier | reference | có | 16 | baseline-20261127 | serving_bus_system.db (build 27/11) |
| `baseline-route-stats.csv` | Thống kê baseline theo tuyến | reference | có | 240 | baseline-20261127 | serving_bus_system.db (build 27/11) |
| `baseline-route-tier.csv` | Ô baseline theo tuyến/chiều/quality tier | reference | có | 566 | baseline-20261127 | serving_bus_system.db (build 27/11) |
| `baseline-slowest.csv` | 30 ô baseline chậm nhất | reference | có | 90 | baseline-20261127 | serving_bus_system.db (build 27/11) |
| `baseline-summary.json` | Tổng hợp baseline | reference | có | 13 | baseline-20261127 | serving_bus_system.db (build 27/11) |
| `batch-stage-timing.csv` | Wall-time từng stage (bảng) | fresh | có | 8 | batch-20261129 | collect_batch_stages.py |
| `batch-stage-timing.json` | Wall-time từng stage pipeline lịch sử | fresh | có | 20 | batch-20261129 | collect_batch_stages.py (bấm giờ hàm stage, không sửa source) |
| `catalog-health.csv` | Sức khỏe danh mục | fresh | có | 8 | infra-20261129 | data/metadata/daily_catalog_health.json |
| `cluster-summary.json` | Cấu hình cụm | fresh | có | 3 | infra-20261129 | data/metadata/hust_cluster_config.json |
| `hdfs-evidence.csv` | Chứng cứ HDFS lịch sử (bảng hoá) | archive | không | 326 | archive | archive/docs/evidence/hdfs_* |
| `hdfs-snapshot-summary.json` | Lần chạy HDFS→Silver toàn cụm (bản chụp 17/11) | reference | có | 14 | hdfs-20261117 | collect_hdfs_snapshot.py (trích summary.json trong archive) |
| `live-errors.csv` | Sai số phiên live 17/11 (cũ) | reference | có | 34 | live-20261117 | archive/.../live_raw_20261117 |
| `live/session_20261129/live-eval-crosstabs.json` | Cắt lát phiên live: nguồn dự báo, mốc trạm theo hai điều kiện lọc, cách dựng nhãn | fresh | có | 52 | live-20261129 | collect_live_crosstabs.py (từ live-eval.csv / live-arrivals.csv) |
| `live/session_20261129/live-summary.json` | Tổng hợp phiên live 29/11 | fresh | có | 230 | live-20261129 | collect_live_session.py reconcile |
| `live/session_20261129/progress.json` | Tiến độ cuối phiên live | fresh | không | 6 | live-20261129 | collect_live_session.py (progress) |
| `live/session_20261129/session.json` | Cấu hình phiên live 29/11 | fresh | có | 5 | live-20261129 | collect_live_session.py run |
| `model-importance.csv` | Độ quan trọng feature | reference | có | 80 | model-v3-manifest | causal_eta_v3/model.json |
| `model-profile.json` | Hồ sơ mô hình v3 | reference | có | 11 | model-v3-manifest | causal_eta_v3/model.json + manifest |
| `model-versions-by-horizon.csv` | Sai số v1 ↔ v3 theo mốc trạm | reference | có | 64 | model-versions-manifest | manifest v1/v3 |
| `model-versions-provenance.csv` | Provenance v1 ↔ v3 | reference | có | 10 | model-versions-manifest | manifest v1/v3 |
| `model-versions.csv` | So v1 ↔ v3 | reference | có | 28 | model-versions-manifest | manifest v1/v3 (26–27/11) |
| `online-latency-summary.json` | Phân bố độ trễ gọi ETA | fresh | có | 16 | online-latency-20261129 | collect_latency.py |
| `online-latency.csv` | Độ trễ 96 lần gọi get_station_eta | fresh | có | 192 | online-latency-20261129 | collect_latency.py |
| `parquet-partition-timing.csv` | Thời gian lọc theo phân vùng | fresh | có | 10 | lakehouse-20261129 | collect_parquet_stats.py |
| `parquet-products.csv` | Sản phẩm Parquet theo tầng | fresh | có | 20 | lakehouse-20261129 | collect_inventory.py (metadata Parquet) |
| `parquet-size-dist.csv` | Phân bố kích thước tệp Parquet | fresh | có | 36 | lakehouse-20261129 | collect_parquet_stats.py |
| `parquet-stats-summary.json` | Tổng hợp Parquet + thời gian cắt phân vùng | fresh | có | 50 | lakehouse-20261129 | collect_parquet_stats.py |
| `raw-day.csv` | Độ phủ raw theo ngày × loại | fresh | có | 240 | raw-days | collect_inventory.py (đếm data/raw/) |
| `raw-field-missing.csv` | Tỷ lệ thiếu trường raw | fresh | có | 26 | raw-profile-20261119 | collect_raw_profile.py --day 2026-11-19 |
| `raw-hour-profile.csv` | Số bản ghi raw theo giờ | fresh | có | 24 | raw-profile-20261119 | collect_raw_profile.py --day 2026-11-19 |
| `raw-profile-summary.json` | Hồ sơ bản tin raw một ngày | fresh | có | 53 | raw-profile-20261119 | collect_raw_profile.py --day 2026-11-19 |
| `runtime-local.json` | Runtime pipeline local (fixture) | fresh | có | 20 | runtime-local | collect_runtime.py local |
| `runtime-online.json` | Runtime online một chu kỳ | fresh | có | 25 | runtime-online | collect_runtime.py online |
| `speed-coverage.csv` | Độ phủ nền Speed Layer theo tuyến | fresh | có | 564 | speed-20261129 | collect_realtime.py (speed_view.db) |
| `speed-cycles.csv` | Chu kỳ Speed Layer | fresh | có | 399 | speed-20261129 | collect_realtime.py (speed_view.db) |
| `speed-health.json` | Sức khỏe poller Speed Layer | fresh | có | 27 | speed-20261129 | collect_realtime.py (speed_view.db) |
| `speed-ping-age-histogram.csv` | Phân bố tuổi tin GPS | fresh | có | 20 | speed-20261129 | collect_realtime.py (speed_view.db) |
| `speed-timbus.csv` | TimBus gap-fill theo tuyến | fresh | có | 135 | speed-20261129 | collect_realtime.py (speed_view.db) |
| `test-distance-curves.csv` | Đường cong khoảng cách–thời gian | fresh | có | 180 | test-distance-route02 | collect_test.py (replay tuyến 02) |
| `test-error-by-bracket.csv` | Sai số test theo độ rộng bracket | fresh | có | 39 | test-20261113-1119 | collect_error_slices.py |
| `test-error-by-distance.csv` | Sai số test theo khoảng cách còn lại | fresh | có | 78 | test-20261113-1119 | collect_error_slices.py |
| `test-error-by-hop.csv` | Sai số test theo mốc trạm | fresh | có | 52 | test-20261113-1119 | collect_error_slices.py |
| `test-error-by-hour.csv` | Sai số test theo giờ | fresh | có | 234 | test-20261113-1119 | collect_error_slices.py |
| `test-error-by-route.csv` | Sai số test theo tuyến × chiều | fresh | có | 1,248 | test-20261113-1119 | collect_error_slices.py |
| `test-error-slices-summary.json` | Tổng hợp sai số cắt lát (bốn mốc 1/2/5/10) | fresh | có | 23 | test-20261113-1119 | collect_error_slices.py |
| `test-exact-hops.csv` | Sai số test theo mốc 1/2/5/10 trạm | fresh | có | 80 | test-20261113-1119 | collect_test.py (chấm lại Parquet test) |
| `test-full-cohort-summary.json` | Sai số test toàn bộ mốc trạm (tái đo 29/11) | fresh | có | 80 | test-full-20261129 | collect_test_full_cohort.py (chấm lại toàn bộ Parquet test, mọi mốc) |
| `timbus-anchors-summary.csv` | Tổng hợp neo TimBus | fresh | có | 2 | timbus-20261129 | timbus_hanoi.sqlite |
| `timbus-peer-review.csv` | Peer review TimBus (trước/sau sửa) | reference | có | 18 | timbus-peer-review | archive/docs/evidence/timbus_peer_review/* |
| `timbus-routes.csv` | Danh mục đội xe TimBus | fresh | có | 725 | timbus-20261129 | timbus_hanoi.sqlite |
| `tomtom-quota.csv` | Hạn ngạch TomTom đã dùng | fresh | có | 12 | infra-20261129 | data/metadata/tomtom_quota_tracker.json |
| `v3-evaluation.json` | Đánh giá mô hình v3 (manifest) | reference | có | 778 | model-v3-manifest | causal_eta_v3/manifest.json |

#!/usr/bin/env python
"""Sinh "sổ claims" chống ảo giác cho báo cáo.

Mỗi con số trong `docs/bao-cao/so-lieu/` được đăng ký thành một *claim* mang sẵn
ngữ cảnh bắt buộc: đơn vị, n, phạm vi, ngày đo, độ tươi (fresh/reference),
nhóm so sánh được, nguồn và hạn chế.

Đầu ra
------
- `so-lieu/nhan-dinh.json`     : toàn bộ claims (máy đọc) + meta + hash nguồn.
- `so-lieu/nhan-dinh.md`       : mặt đọc người (nhóm theo artifact).
- `so-lieu/LUAT-DOC.md`        : luật đọc cho AI tổng hợp.
- `so-lieu/claim_context.json` : ngữ cảnh từng artifact (sinh lại từ script này).

Dùng
----
    python docs/bao-cao/thu-thap/build_claims.py            # sinh lại
    python docs/bao-cao/thu-thap/build_claims.py --check    # kiểm tra khớp nguồn
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
SO = ROOT / "docs" / "bao-cao" / "so-lieu"
OUT_JSON = SO / "nhan-dinh.json"
OUT_MD = SO / "nhan-dinh.md"
OUT_CTX = SO / "claim_context.json"
OUT_RULES = SO / "LUAT-DOC.md"

MEASURED = "2026-11-29"
ROW_CAP = 200


# --------------------------------------------------------------------------- #
# Ngữ cảnh từng artifact
# --------------------------------------------------------------------------- #
def art(path, title, topic, freshness, citable, source, scope, caveat,
        group, unit_map=None, skip=None, id_cols=None, measured_at=None):
    # `citable` decides whether a claim may be quoted as a report number. A
    # `reference` artifact is method/config context and is NOT citable unless the
    # caller explicitly says so; never promote it automatically.
    return {
        "path": path, "title": title, "topic": topic, "freshness": freshness,
        "citable": citable, "measured_at": measured_at or MEASURED, "source": source,
        "scope": scope, "caveat": caveat, "group": group,
        "unit_map": unit_map or {}, "skip": skip or [], "id_cols": id_cols or [],
    }


CONTEXT = [
    # --- Lưu trữ -----------------------------------------------------------
    art("raw-day.csv", "Độ phủ raw theo ngày × loại", "storage", "fresh", True,
        "collect_inventory.py (đếm data/raw/)",
        "data/raw 2026-10-08 → 2026-11-19 (40 ngày)",
        "Đếm dòng vật lý JSONL, không phải bản tin đã khử trùng", "raw-days"),
    art("raw-profile-summary.json", "Hồ sơ bản tin raw một ngày", "storage", "fresh", True,
        "collect_raw_profile.py --day 2026-11-19",
        "data/raw/2026-11-19 (một ngày mẫu)",
        "Một ngày; trùng lặp xét theo (biển, device_update_time), không khử trùng đầy đủ",
        "raw-profile-20261119"),
    art("raw-field-missing.csv", "Tỷ lệ thiếu trường raw", "storage", "fresh", True,
        "collect_raw_profile.py --day 2026-11-19", "data/raw/2026-11-19",
        "Một ngày mẫu", "raw-profile-20261119"),
    art("raw-hour-profile.csv", "Số bản ghi raw theo giờ", "storage", "fresh", True,
        "collect_raw_profile.py --day 2026-11-19", "data/raw/2026-11-19",
        "Một ngày mẫu", "raw-profile-20261119"),
    art("parquet-products.csv", "Sản phẩm Parquet theo tầng", "storage", "fresh", True,
        "collect_inventory.py (metadata Parquet)", "data/lakehouse, đọc 29/11",
        "Byte là dung lượng nén trên đĩa local, không phải HDFS nhân bản",
        "lakehouse-20261129"),
    art("parquet-size-dist.csv", "Phân bố kích thước tệp Parquet", "storage", "fresh", True,
        "collect_parquet_stats.py", "data/lakehouse, đọc 29/11",
        "Suy từ parquet-files.csv; byte nén local", "lakehouse-20261129"),
    art("parquet-stats-summary.json", "Tổng hợp Parquet + thời gian cắt phân vùng",
        "storage", "fresh", True, "collect_parquet_stats.py", "data/lakehouse, đọc 29/11",
        "Thời gian đo cùng máy, cache nóng; 'speedup' là lợi ích cắt phân vùng, không phải tốc độ Spark",
        "lakehouse-20261129"),
    art("parquet-partition-timing.csv", "Thời gian lọc theo phân vùng", "storage", "fresh", True,
        "collect_parquet_stats.py", "dataset silver, cùng máy cache nóng",
        "Không phải tốc độ Spark tổng quát", "lakehouse-20261129"),
    art("baseline-route-tier.csv", "Ô baseline theo tuyến/chiều/quality tier",
        "storage", "fresh", True,
        "collect_inventory.py (truy vấn SQLite ngày 29/11)",
        "bảng agg_segment_travel_times, truy vấn 29/11",
        "'cells' là số ô, không phải số lượt xe; bảng dựng 27/11 nhưng số là kết quả truy vấn 29/11",
        "baseline-20261129"),
    art("baseline-summary.json", "Tổng hợp baseline (truy vấn 29/11)", "storage", "fresh", True,
        "collect_baseline.py (truy vấn SQLite ngày 29/11)", "bảng agg_segment_travel_times",
        "Bảng dựng 27/11 nhưng số là kết quả truy vấn 29/11; vận tốc suy luận từ length*3.6/tt_p50, không phải GPS",
        "baseline-20261129"),
    art("baseline-profile.csv", "Hồ sơ baseline theo giờ/ngày (truy vấn 29/11)", "storage", "fresh", True,
        "collect_baseline.py (truy vấn SQLite ngày 29/11)", "bảng agg_segment_travel_times",
        "Bảng dựng 27/11, số truy vấn 29/11; vận tốc suy luận", "baseline-20261129"),
    art("baseline-quality.csv", "Census chất lượng baseline theo tier (truy vấn 29/11)", "storage", "fresh",
        True, "collect_baseline.py (truy vấn SQLite ngày 29/11)", "bảng agg_segment_travel_times",
        "Bảng dựng 27/11, số truy vấn 29/11", "baseline-20261129"),
    art("baseline-route-stats.csv", "Thống kê baseline theo tuyến (truy vấn 29/11)", "storage", "fresh", True,
        "collect_baseline.py (truy vấn SQLite ngày 29/11)", "bảng agg_segment_travel_times",
        "Bảng dựng 27/11, số truy vấn 29/11; vận tốc suy luận", "baseline-20261129"),
    art("baseline-slowest.csv", "30 ô baseline chậm nhất (truy vấn 29/11)", "storage", "fresh", True,
        "collect_baseline.py (truy vấn SQLite ngày 29/11)", "bảng agg_segment_travel_times",
        "Top 30 theo tt_p50; bảng dựng 27/11, số truy vấn 29/11", "baseline-20261129"),
    art("cluster-summary.json", "Cấu hình cụm", "infra", "fresh", True,
        "data/metadata/hust_cluster_config.json", "một ảnh chụp cấu hình",
        "Một ảnh chụp, không phải chuỗi thời gian", "infra-20261129"),
    art("catalog-health.csv", "Sức khỏe danh mục", "infra", "fresh", True,
        "data/metadata/daily_catalog_health.json", "một ảnh chụp",
        "Một ảnh chụp, không phải chuỗi thời gian", "infra-20261129"),
    art("tomtom-quota.csv", "Hạn ngạch TomTom đã dùng", "infra", "fresh", True,
        "data/metadata/tomtom_quota_tracker.json", "một ảnh chụp",
        "Một ảnh chụp, không phải chuỗi thời gian", "infra-20261129"),
    art("timbus-anchors-summary.csv", "Tổng hợp neo TimBus", "infra", "fresh", True,
        "timbus_hanoi.sqlite", "cấu hình neo theo tuyến/chiều",
        "Ảnh chụp cấu hình, không phải lưu lượng quét live", "timbus-20261129"),
    art("timbus-routes.csv", "Danh mục đội xe TimBus", "infra", "fresh", True,
        "timbus_hanoi.sqlite", "danh mục 129 đội xe",
        "Ảnh chụp danh mục; cost/frequency là metadata nhà cung cấp", "timbus-20261129"),
    # --- Xử lý -------------------------------------------------------------
    art("hdfs-run-20261129.json", "Lần chạy Silver toàn cụm trên HDFS (đo 29/11)", "processing",
        "fresh", True, "collect_hdfs_run.py (Spark trên Docker HDFS+Spark)",
        "197 lô bus+incidents ngày 2026-11-19 (267.653.040 byte), HF revision 9f6e4d52",
        "Một ngày mẫu (2026-11-19); 2 executor host × 2 core / 512 MiB; số dòng là của ngày đó",
        "hdfs-20261129"),
    art("batch-stage-timing.json", "Wall-time từng stage pipeline lịch sử", "processing",
        "fresh", True, "collect_batch_stages.py (bấm giờ hàm stage, không sửa source)",
        "subset 2 ngày thật / 2 tuyến, workers=2",
        "Subset có kiểm soát; baseline mỏng vì 1 ngày fit; thời gian phụ thuộc máy",
        "batch-20261129"),
    art("batch-stage-timing.csv", "Wall-time từng stage (bảng)", "processing", "fresh", True,
        "collect_batch_stages.py", "subset 2 ngày / 2 tuyến, workers=2",
        "Subset; thời gian phụ thuộc máy", "batch-20261129"),
    art("runtime-local.json", "Runtime pipeline local (fixture)", "processing", "fresh", True,
        "collect_runtime.py local", "fixture parity 2 tuyến / 2 ngày",
        "Quá nhỏ (252 features, 6.987 baseline) — chỉ minh hoạ, không đại diện", "runtime-local"),
    art("runtime-online.json", "Runtime online một chu kỳ", "processing", "fresh", True,
        "collect_runtime.py online", "1 chu kỳ poller + 3 lần gọi ETA",
        "Chỉ 1 chu kỳ và 3 lần gọi; chưa phải phân bố p50/p95", "runtime-online"),
    art("online-latency.csv", "Độ trễ 96 lần gọi get_station_eta", "processing", "fresh", True,
        "collect_latency.py", "4 tuyến × 2 chiều × 4 trạm × 3 vòng",
        "Một khoảng ngắn; p99 có gai do làm mới cache upstream", "online-latency-20261129",
        id_cols=["round", "route", "direction", "station_order"]),
    art("online-latency-summary.json", "Phân bố độ trễ gọi ETA", "processing", "fresh", True,
        "collect_latency.py", "96 lần gọi thật",
        "Một khoảng ngắn; p99 có gai do làm mới cache upstream", "online-latency-20261129"),
    art("speed-coverage.csv", "Độ phủ nền Speed Layer theo tuyến", "processing", "fresh", True,
        "collect_realtime.py (speed_view.db)", "phiên warm 29/11 11:51–12:52",
        "Chỉ ~1 giờ warm; là chu kỳ nền, không phải ETA trả người dùng", "speed-20261129",
        id_cols=["route_id"]),
    art("speed-cycles.csv", "Chu kỳ Speed Layer", "processing", "fresh", True,
        "collect_realtime.py (speed_view.db)", "phiên warm 29/11",
        "Chỉ ~1 giờ warm", "speed-20261129", id_cols=["cycle_index"]),
    art("speed-timbus.csv", "TimBus gap-fill theo tuyến", "processing", "fresh", True,
        "collect_realtime.py (speed_view.db)", "phiên warm 29/11",
        "Chênh vận tốc BusMap↔TimBus; không phải sai số ETA", "speed-20261129",
        id_cols=["route_id"]),
    art("speed-ping-age-histogram.csv", "Phân bố tuổi tin GPS", "processing", "fresh", True,
        "collect_realtime.py (speed_view.db)", "phiên warm 29/11",
        "Chỉ ~1 giờ warm", "speed-20261129", id_cols=["left", "right"]),
    art("speed-health.json", "Sức khỏe poller Speed Layer", "processing", "fresh", True,
        "collect_realtime.py (speed_view.db)", "phiên warm 29/11",
        "Ảnh chụp sức khỏe tại thời điểm đọc; heartbeat là thời điểm cuối", "speed-20261129"),
    art("speed-coverage-summary.json", "Tổng hợp độ phủ Speed theo tuyến", "processing", "fresh", True,
        "collect_speed_summary.py (từ speed-coverage.csv)", "phiên warm 29/11, 47 tuyến",
        "vehicles_observed đếm xe đã quan sát, không phải tỷ lệ bao phủ trên đội xe đang hoạt động",
        "speed-20261129"),
    # --- Mô hình và sai số -------------------------------------------------
    art("model-profile.json", "Cấu hình mô hình v3 (mô tả phương pháp)", "model", "reference", True,
        "causal_eta_v3/model.json + manifest (đọc 29/11)", "mô hình đã huấn luyện (đầu vào hợp lệ)",
        "Mô tả cấu hình/phương pháp, KHÔNG phải kết quả đánh giá; model huấn luyện trước 29/11",
        "model-v3-config", measured_at="2026-11-27"),
    art("model-importance.csv", "Độ quan trọng feature (mô tả phương pháp)", "model", "reference", True,
        "causal_eta_v3/model.json (đọc 29/11)", "40 feature của mô hình đã huấn luyện",
        "Gain là thống kê huấn luyện của mô hình, không phải nhân quả; không trích như kết quả đo",
        "model-v3-config", id_cols=["feature"], measured_at="2026-11-27"),
    art("test-exact-hops.csv", "Sai số test theo mốc 1/2/5/10 trạm", "model", "fresh", True,
        "collect_test.py (chấm lại Parquet test)", "tập test 13–19/11 (in-sample theo lựa chọn vòng)",
        "Tập test in-sample, không phải dữ liệu tương lai", "test-20261113-1119",
        id_cols=["hops", "method"]),
    art("test-error-slices-summary.json", "Tổng hợp sai số cắt lát (bốn mốc 1/2/5/10)",
        "model", "fresh", True, "collect_error_slices.py", "tập test 13–19/11, chỉ mốc 1/2/5/10",
        "Cùng tập test in-sample; CHỈ gồm bốn mốc trạm 1/2/5/10 nên KHÔNG phải MAE toàn tập — "
        "dùng test-full-cohort-summary.json khi cần phạm vi mọi mốc",
        "test-20261113-1119"),
    art("test-full-cohort-summary.json", "Sai số test toàn bộ mốc trạm (tái đo 29/11)", "model",
        "fresh", True, "collect_test_full_cohort.py (chấm lại toàn bộ Parquet test, mọi mốc)",
        "tập test 13–19/11, mọi mốc trạm",
        "Tập test in-sample theo lựa chọn vòng; chỉ lưu tổng hợp, không lưu chi tiết từng dòng",
        "test-full-20261129"),
    art("test-error-by-route.csv", "Sai số test theo tuyến × chiều", "model", "fresh", True,
        "collect_error_slices.py", "tập test 13–19/11",
        "Cùng tập test in-sample", "test-20261113-1119", id_cols=["route", "direction_id"]),
    art("test-error-by-hop.csv", "Sai số test theo mốc trạm", "model", "fresh", True,
        "collect_error_slices.py", "tập test 13–19/11",
        "Cùng tập test in-sample", "test-20261113-1119", id_cols=["n_stations_ahead"]),
    art("test-error-by-hour.csv", "Sai số test theo giờ", "model", "fresh", True,
        "collect_error_slices.py", "tập test 13–19/11",
        "Cùng tập test in-sample", "test-20261113-1119", id_cols=["hour"]),
    art("test-error-by-distance.csv", "Sai số test theo khoảng cách còn lại", "model", "fresh",
        True, "collect_error_slices.py", "tập test 13–19/11",
        "Cùng tập test in-sample", "test-20261113-1119", id_cols=["dist_bin"]),
    art("test-error-by-bracket.csv", "Sai số test theo độ rộng bracket", "model", "fresh", True,
        "collect_error_slices.py", "tập test 13–19/11",
        "Cùng tập test in-sample", "test-20261113-1119", id_cols=["bracket_bin"]),
    art("test-distance-curves.csv", "Đường cong khoảng cách–thời gian", "model", "fresh", True,
        "collect_test.py (replay tuyến 02)", "3 lượt, tuyến 02",
        "Chỉ 3 lượt, chỉ tuyến 02", "test-distance-route02",
        id_cols=["journey", "target"]),
    # --- Live 29/11 --------------------------------------------------------
    art("live/session_20261129/live-summary.json", "Tổng hợp phiên live 29/11", "live", "fresh",
        True, "collect_live_session.py reconcile", "4 tuyến × 2 chiều, ~95 phút, 29/11",
        "Thời điểm qua trạm nội suy từ GPS (không phải dừng đỗ); dự báo cùng xe/trạm tương quan; "
        "~71% lượt tiếp cận bị loại; mean_signed_pct toàn cục lệch bởi actual rất nhỏ → dùng tập actual>=30s",
        "live-20261129"),
    art("live-funnel.json", "Phễu mẫu số phiên live và MAE cân bằng theo lượt", "live", "fresh", True,
        "collect_live_funnel.py (từ progress.json + live-eval.csv)",
        "phiên live 29/11, tập actual>=30s",
        "Cùng tập actual>=30s; MAE theo dự báo và MAE cân bằng theo lượt trả lời hai câu hỏi khác nhau; "
        "406 dự báo |sai số|>600s bị gộp ở hai cột biên của Hình 13",
        "live-20261129"),
    art("live/session_20261129/session.json", "Cấu hình phiên live 29/11", "live", "fresh", True,
        "collect_live_session.py run", "4 tuyến × 2 chiều × 5 mốc, interval 25s, 95 phút",
        "Chỉ là cấu hình phiên; danh sách 40 mục tiêu không phải số liệu kết quả",
        "live-20261129", skip=[r"^targets\[", r"^directions\["]),
    art("live/session_20261129/progress.json", "Tiến độ cuối phiên live", "live", "fresh", False,
        "collect_live_session.py (progress)", "ảnh chụp tiến độ",
        "Ảnh chụp tiến độ; số chuẩn dùng live-summary.json", "live-20261129"),
    art("live/session_20261129/live-eval-crosstabs.json",
        "Cắt lát phiên live: nguồn dự báo, mốc trạm theo hai điều kiện lọc, cách dựng nhãn",
        "live", "fresh", True, "collect_live_crosstabs.py (từ live-eval.csv / live-arrivals.csv)",
        "phiên live 29/11; khối nguồn dự báo lọc ETA thực >= 30 s, khối theo mốc trạm có cả hai điều kiện",
        "Hai nhóm nguồn dự báo khác độ khó (cold-start); bảng theo mốc trạm phải ghi rõ điều kiện lọc",
        "live-20261129", skip=[r"^session$"]),
]

# Artifact dạng bảng thô: chỉ giữ bản tóm tắt, không đăng ký từng dòng.
EXCLUDED = {
    "parquet-files.csv": "1.977 tệp — tóm tắt ở parquet-products.csv / parquet-size-dist.csv",
    "test-error-histogram.csv": "992 dòng histogram — tóm tắt ở test-exact-hops.csv",
    "timbus-anchors.csv": "352 dòng cấu hình neo — tóm tắt ở timbus-anchors-summary.csv",
    "live/session_20261129/live-eval.csv": "15.450 dòng dự báo — tóm tắt ở live-summary.json",
    "live/session_20261129/live-arrivals.csv": "308 lượt qua trạm — tóm tắt ở live-summary.json",
    "test-input-hashes.csv": "chỉ chứa sha256 (chuỗi) — chứng minh đầu vào khớp lúc huấn luyện, không có số để báo cáo",
    "data-tree.txt": "cây thư mục data/ — không chứa số để báo cáo",
    "live/session_20261129/raw.jsonl": "phản hồi ETA thô của phiên live — tóm tắt ở live-summary.json",
}
# --------------------------------------------------------------------------- #
# Đơn vị, nhãn, tiện ích
# --------------------------------------------------------------------------- #
UNIT_BY_KEY = {
    # thời gian
    "mae": "s", "median_ae": "s", "p90_ae": "s", "p90_abs_sec": "s", "bias": "s",
    "crossing_balanced_mae": "s", "mae_sec": "s", "mdae_sec": "s",
    "tt_p10_sec": "s", "tt_p50_sec": "s", "tt_p90_sec": "s", "tt_mean_sec": "s",
    "tt_std_sec": "s", "p50_sec": "s", "p90_sec": "s", "p95_sec": "s",
    "p99_sec": "s", "mean_sec": "s", "max_sec": "s", "latency_sec": "s",
    "elapsed_sec": "s", "elapsed_seconds": "s", "seconds": "s",
    "total_seconds": "s", "setup_seconds": "s", "stage_sum_seconds": "s",
    "interval_sec": "s", "remaining_sec": "s", "duration_sec": "s",
    "bootstrap_s": "s", "last_cycle_duration_sec": "s", "last_cycle_age_sec": "s",
    "minutes": "phút",
    # tỷ lệ
    "wape_pct": "%", "within60_pct": "%", "within30sec_pct": "%",
    "mape_ge30_pct": "%", "mean_signed_pct": "%", "median_signed_pct": "%",
    "negative_pct": "%", "positive_pct": "%", "share_pct": "%", "missing_pct": "%",
    "pct": "%", "pct_cohort": "%", "mode_pct": "%", "zero_pct": "%",
    "speedup_vs_full": "×",
    # tốc độ
    "p50_speed_kmh": "km/h", "overall_p50_speed_kmh": "km/h", "speed_kmh": "km/h",
    "speed_p50_kmh": "km/h", "speed_p90_kmh": "km/h", "speed_mean_kmh": "km/h",
    "busmap_speed_mean_kmh": "km/h", "timbus_speed_mean_kmh": "km/h",
    "delta_speed_mean_kmh": "km/h", "mean_speed_kmh": "km/h",
    # đếm
    "n": "mẫu", "rows": "dòng", "files": "tệp", "cells": "ô", "bytes": "bytes",
    "total_bytes": "bytes", "total_files": "tệp", "total_rows": "dòng",
    "total_cells": "ô", "total_vehicles": "xe", "total_small_files_lt1mib": "tệp",
    "batches": "lô", "cycles": "chu kỳ", "sessions": "phiên", "routes": "tuyến",
    "vehicles": "xe", "arrival_events": "lượt", "distinct_routes": "tuyến",
}
UNIT_SUFFIX = [
    ("_seconds", "s"), ("_sec", "s"), ("_pct", "%"), ("_percent", "%"),
    ("_kmh", "km/h"), ("_mib", "MiB"), ("_kib", "KiB"), ("_bytes", "bytes"),
    ("_count", "mục"), ("_rows", "dòng"), ("_files", "tệp"), ("_lines", "dòng"),
    ("_events", "sự kiện"), ("_calls", "lần"), ("_cells", "ô"),
    ("_vehicles", "xe"), ("_routes", "tuyến"), ("_trips", "chuyến"),
    ("_samples", "mẫu"), ("_crossings", "lượt"), ("_batches", "lô"),
    ("_hits", "lần"), ("_sessions", "phiên"), ("_plates", "biển"),
    ("_hours", "giờ"), ("_stations", "trạm"), ("_nodes", "nút"),
    ("_trees", "cây"), ("_features", "feature"), ("_partitions", "phân vùng"),
    ("_blocks", "block"), ("_points", "điểm"), ("_pings", "ping"),
    ("_observations", "quan sát"), ("_requests", "yêu cầu"),
    ("_forecasts", "dự báo"), ("_runs", "lượt"), ("_groups", "nhóm"),
    ("_targets", "mục tiêu"), ("_predictions", "dự báo"),
    ("_responses", "phản hồi"), ("_errors", "lỗi"), ("_cycles", "chu kỳ"),
    ("_s", "s"), ("_m", "m"), ("_km", "km"),
]
LABELS = {
    "mae_sec": "MAE", "mdae_sec": "MdAE", "p90_abs_sec": "P90 sai số tuyệt đối",
    "bias_sec": "Bias (pred − actual)", "wape_pct": "WAPE",
    "within60_pct": "Tỷ lệ |sai số| ≤ 60s", "mape_ge30_pct": "MAPE (actual ≥ 30s)",
    "mean_signed_pct": "TB sai số % (có dấu)", "median_signed_pct": "Trung vị sai số %",
    "negative_pct": "Tỷ lệ dự báo vượt actual", "positive_pct": "Tỷ lệ dự báo dưới actual",
    "mae": "MAE", "median_ae": "Trung vị sai số tuyệt đối", "p90_ae": "P90 sai số",
    "bias": "Bias", "crossing_balanced_mae": "MAE cân bằng theo lượt qua trạm",
    "n": "Số mẫu", "rows": "Số dòng", "files": "Số tệp", "cells": "Số ô",
    "bytes": "Dung lượng", "total_bytes": "Tổng dung lượng", "total_files": "Tổng số tệp",
    "total_rows": "Tổng số dòng", "vehicles": "Số xe", "routes": "Số tuyến",
    "sessions": "Số phiên", "batches": "Số lô", "timbus_hits": "Lượt trúng TimBus",
    "distinct_routes": "Số tuyến phân biệt", "cycle_count": "Số chu kỳ",
    "arrival_events": "Số lượt qua trạm", "eval_rows": "Số dòng đánh giá",
    "approach_runs": "Số lượt tiếp cận", "rejected_runs": "Số lượt bị loại",
    "total_seconds": "Tổng thời gian", "stage_sum_seconds": "Tổng thời gian các stage",
    "setup_seconds": "Thời gian setup", "best_iteration": "Vòng dừng sớm",
    "trees": "Số cây", "total_nodes": "Tổng số nút", "features": "Số feature",
    "targets": "Số mục tiêu", "raw_lines": "Số dòng raw",
    "eta_responses": "Số phản hồi ETA", "interval_sec": "Chu kỳ gửi",
    "cycles": "Số chu kỳ",
}
N_KEYS = ("n", "rows", "count", "calls", "samples", "events", "trips", "files", "cells")
CSV_SKIP_COLS = {
    "route", "route_code", "route_id", "direction", "direction_id", "station_order",
    "from_station_order", "to_station_order", "from_station_id", "to_station_id",
    "vehicle", "vehicle_id", "plate", "trip", "fleet_id", "feature", "file",
    "variant", "path", "stage", "method", "version", "horizon", "quality_tier",
    "day_type", "hour_slot", "hour", "round", "cycle_index", "left", "right",
    "dist_bin", "bracket_bin", "n_stations_ahead", "hops", "journey", "target",
    "day", "category", "field", "timbus_enabled", "audit_status", "layer",
    "product", "sha256", "training_sha256", "identical", "source", "date",
    "timestamp", "month", "writer_session_id", "observed_at", "case_id", "as_of",
}
def unit_for(key, ctx):
    if key in ctx["unit_map"]:
        return ctx["unit_map"][key]
    if key in UNIT_BY_KEY:
        return UNIT_BY_KEY[key]
    for suf, u in UNIT_SUFFIX:
        if key.endswith(suf):
            return u
    return ""


def label_for(key, ctx):
    return LABELS.get(key) or key.replace("_", " ")


_NUM_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")


def parse_num(s):
    if s is None:
        return None
    s = s.strip()
    if not s or s.lower() in ("nan", "inf", "-inf", "none", "null", "true", "false"):
        return None
    if re.fullmatch(r"[+-]?\d+", s):
        return int(s)
    if _NUM_RE.match(s):
        v = float(s)
        return v if math.isfinite(v) else None
    return None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path):
    for enc in ("utf-8", "utf-8-sig", "utf-16"):
        try:
            return json.loads(path.read_text(encoding=enc))
        except Exception:
            continue
    raise ValueError(f"Không đọc được JSON: {path}")


def key_of(ctx):
    return ctx["path"].rsplit(".", 1)[0].replace("/", ".")


def make_claim(ctx, key, path, value, unit=None, n=None, idp=None):
    return {
        "id": idp,
        "artifact": ctx["path"],
        "key": key,
        "label": label_for(key, ctx),
        "value": value,
        "unit": unit if unit is not None else unit_for(key, ctx),
        "n": n,
        "scope": ctx["scope"],
        "measured_at": ctx["measured_at"],
        "freshness": ctx["freshness"],
        "citable": bool(ctx["citable"]),
        "group": ctx["group"],
        "source": ctx["source"],
        "path": path,
        "caveat": ctx["caveat"],
    }
def walk_json(node, path, ctx, out, n_hint=None):
    for rx in ctx["skip"]:
        if re.search(rx, path):
            return
    if isinstance(node, dict):
        nh = n_hint
        for kk in N_KEYS:
            v = node.get(kk)
            if isinstance(v, int) and not isinstance(v, bool):
                nh = v
                break
        for k, v in node.items():
            walk_json(v, f"{path}.{k}" if path else k, ctx, out, nh)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            walk_json(v, f"{path}[{i}]", ctx, out, n_hint)
    elif isinstance(node, bool):
        key = re.sub(r"\[\d+\]$", "", path.rsplit(".", 1)[-1]) or "item"
        out.append(make_claim(ctx, key, path, node, unit="bool", idp=f"{key_of(ctx)}:{path}"))
    elif isinstance(node, (int, float)):
        if isinstance(node, float) and not math.isfinite(node):
            return
        key = re.sub(r"\[\d+\]$", "", path.rsplit(".", 1)[-1]) or "item"
        nval = None if key in N_KEYS else n_hint
        out.append(make_claim(ctx, key, path, node, n=nval, idp=f"{key_of(ctx)}:{path}"))


def walk_csv(path, ctx, out):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        header = rd.fieldnames or []
        id_cols = ctx["id_cols"] or ([header[0]] if header else [])
        key = key_of(ctx)
        for i, row in enumerate(rd):
            parts = [f"{c}={str(row.get(c, '')).strip()}" for c in id_cols]
            rk = "|".join(parts) if parts else f"#{i}"
            nval = None
            if "n" in header:
                try:
                    nval = int(float(row["n"]))
                except Exception:
                    nval = None
            for col in header:
                if col in CSV_SKIP_COLS or col.endswith("epoch"):
                    continue
                val = parse_num(row.get(col, ""))
                if val is None:
                    continue
                out.append(make_claim(
                    ctx, col, rk, val,
                    n=(None if col == "n" else nval),
                    idp=f"{key}:{rk}:{col}",
                ))
def build():
    claims = []
    hashes = {}
    per = {}
    problems = []

    for ctx in CONTEXT:
        p = SO / ctx["path"]
        if not p.is_file():
            problems.append(f"thiếu nguồn: {ctx['path']}")
            continue
        hashes[ctx["path"]] = sha256(p)
        before = len(claims)
        if p.suffix == ".json":
            walk_json(load_json(p), "", ctx, claims)
        elif p.suffix == ".csv":
            walk_csv(p, ctx, claims)
        else:
            problems.append(f"định dạng lạ: {ctx['path']}")
        per[ctx["path"]] = len(claims) - before

    for ep in EXCLUDED:
        if not (SO / ep).is_file():
            problems.append(f"thiếu nguồn (loại trừ): {ep}")

    dup = {}
    for c in claims:
        base = c["id"]
        k = dup.get(base, 0)
        dup[base] = k + 1
        if k:
            c["id"] = f"{base}~{k + 1}"

    by_faith = {}
    by_topic = {}
    for c in claims:
        by_faith[c["freshness"]] = by_faith.get(c["freshness"], 0) + 1
        t = next((a["topic"] for a in CONTEXT if a["path"] == c["artifact"]), "other")
        by_topic[t] = by_topic.get(t, 0) + 1

    meta = {
        "schema": "nhan-dinh/1",
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "measured_at": MEASURED,
        "scope": ("Mọi số trong docs/bao-cao/so-lieu/ (trừ bảng thô đã có bản tóm tắt "
                  "và CSV chứng cứ lịch sử dài)."),
        "status_legend": {
            "fresh": "Đo/đọc ngày 2026-11-29 — dùng được trong báo cáo.",
            "reference": "Cấu hình mô hình/phương pháp (model huấn luyện trước 29/11) — không phải kết quả đo.",
        },
        "excluded": EXCLUDED,
        "counts": {
            "claims": len(claims),
            "citable": sum(1 for c in claims if c["citable"]),
            "by_freshness": by_faith,
            "by_topic": by_topic,
            "artifacts": len(per),
        },
        "per_artifact": per,
        "source_sha256": hashes,
        "read_rules": "LUAT-DOC.md",
    }
    return claims, meta, problems
def fmt(v):
    if isinstance(v, bool):
        return "đúng" if v else "sai"
    if isinstance(v, float):
        if abs(v - int(v)) < 1e-12 and abs(v) < 1e15:
            return f"{int(v):,}"
        s = f"{v:.6f}".rstrip("0").rstrip(".")
        return s
    return f"{v:,}"


def esc(s):
    return str(s).replace("|", "\\|")


def render_md(claims, meta):
    grouped = {}
    for c in claims:
        grouped.setdefault(c["artifact"], []).append(c)

    L = ["# Sổ nhận định — claims chống ảo giác", ""]
    L.append(f"Sinh tự động ngày {meta['generated_at']} từ `build_claims.py`. "
             f"Tổng **{meta['counts']['claims']:,}** claim / **{meta['counts']['artifacts']}** artifact.")
    L.append("")
    L.append("- **Dùng được (fresh):** đo/đọc 29/11/2026 — trích được.")
    L.append("- **Cấu hình (reference):** mô tả mô hình/phương pháp (đọc 29/11 từ `model.json`) — "
             "cấu hình, không phải kết quả đo.")
    L.append("")
    L.append("> Luật đọc đầy đủ: `LUAT-DOC.md`. Bản máy đọc: `nhan-dinh.json` "
             "(đầy đủ) và `nhan-dinh-citable.json` (fresh + reference).")
    L.append("")
    L.append("## 1. Số hiện hành (fresh — đo/đọc 29/11)")
    L.append("")

    topics = [("live", "Live ETA"), ("processing", "Xử lý"),
              ("model", "Mô hình & sai số"), ("storage", "Lưu trữ"),
              ("infra", "Hạ tầng")]

    i = 0
    for topic, tname in topics:
        arts = [a for a in CONTEXT if a["topic"] == topic and a["freshness"] == "fresh"]
        if not arts:
            continue
        i += 1
        L.append(f"### 1.{i}. {tname}")
        L.append("")
        for ctx in arts:
            rows = grouped.get(ctx["path"], [])
            if not rows:
                continue
            L.extend(render_block(ctx, rows))
    L.append("## 2. Cấu hình mô hình (reference — mô tả phương pháp, không phải kết quả đo)")
    L.append("")
    j = 0
    for topic, tname in topics:
        arts = [a for a in CONTEXT if a["topic"] == topic and a["freshness"] == "reference"]
        if not arts:
            continue
        j += 1
        L.append(f"### 2.{j}. {tname}")
        L.append("")
        for ctx in arts:
            rows = grouped.get(ctx["path"], [])
            if not rows:
                continue
            L.extend(render_block(ctx, rows))
    L.append("## 3. Danh mục artifact")
    L.append("")
    L.append("| Artifact | Là gì | Độ tươi | Citable | Claim | Nhóm | Nguồn |")
    L.append("|---|---|---|---|---:|---|---|")
    for a in sorted(grouped):
        c0 = grouped[a][0]
        title = next((x["title"] for x in CONTEXT if x["path"] == a), a)
        L.append(f"| `{esc(a)}` | {esc(title)} | {c0['freshness']} | "
                 f"{'có' if c0['citable'] else 'không'} | {len(grouped[a]):,} | "
                 f"{esc(c0['group'])} | {esc(c0['source'])} |")
    L.append("")
    zeros = [a for a in sorted(grouped) if not grouped[a]]
    if zeros:
        L.append(f"*{len(zeros)} artifact không chứa số nào (chỉ chuỗi/hash), liệt kê để "
                 "đủ danh mục: " + ", ".join(f"`{esc(z)}`" for z in zeros) + ".*")
        L.append("")
    return "\n".join(L)
def render_block(ctx, rows):
    L = [f"#### `{ctx['path']}`", ""]
    L.append(f"*{ctx['title']}* — {ctx['scope']}")
    L.append("")
    L.append(f"- Nhóm: `{ctx['group']}` · Nguồn: {ctx['source']}")
    L.append(f"- Đo lúc: {ctx['measured_at']} · Độ tươi: **{ctx['freshness']}** · "
             f"Trích được: {'có' if ctx['citable'] else 'không'}")
    if ctx["caveat"]:
        L.append(f"- Lưu ý: {ctx['caveat']}")
    L.append("")
    show = rows[:ROW_CAP]
    L.append("| Nhãn | Giá trị | Đơn vị | n | Đường dẫn |")
    L.append("|---|---:|---|---:|---|")
    for c in show:
        n = "" if c["n"] is None else f"{c['n']:,}"
        L.append(f"| {esc(c['label'])} | {esc(fmt(c['value']))} | {esc(c['unit'])} | "
                 f"{n} | `{esc(c['path'])}` |")
    L.append("")
    if len(rows) > ROW_CAP:
        L.append(f"*… còn {len(rows) - ROW_CAP:,} claim nữa (đã lược để đọc); "
                 "xem đủ trong `nhan-dinh.json`.*")
        L.append("")
    return L


def render_rules(meta):
    f = meta["counts"]["by_freshness"]
    L = ["# LUẬT ĐỌC SỐ — bắt buộc cho AI viết báo cáo", ""]
    L.append(f"Sinh tự động {meta['generated_at']} từ `build_claims.py`. **Không sửa tay.**")
    L.append("")
    L.append("## 0. Một nguồn sự thật duy nhất")
    L.append("")
    L.append("Mọi con số đưa vào báo cáo phải lấy từ `nhan-dinh.json` (bản máy) hoặc "
             "`nhan-dinh.md` (bản đọc). Không trích số từ bất kỳ tệp nào khác trong "
             "`so-lieu/`. Không suy diễn, không bịa, không làm tròn thêm ngoài giá trị đã lưu.")
    L.append("")
    L.append(f"Quy mô: **{meta['counts']['claims']:,}** claim / **{meta['counts']['artifacts']}** "
             f"artifact — fresh **{f.get('fresh', 0):,}**, reference **{f.get('reference', 0):,}**.")
    L.append("")
    L.append("## 1. Hai mức độ tươi và hệ quả khi viết")
    L.append("")
    L.append("| Độ tươi | Nghĩa | Cách dùng khi viết |")
    L.append("|---|---|---|")
    L.append("| `fresh` | Đo/đọc ngày 2026-11-29 | Được nêu như **số hiện hành**. |")
    L.append("| `reference` | Cấu hình mô hình/phương pháp (huấn luyện trước 29/11) | Chỉ nêu để "
             "**mô tả phương pháp** (số feature, objective, cấu hình cây); **không** trích như kết quả đo. |")
    L.append("")
    L.append("Mã `citable` được khai báo **tường minh cho từng artifact**, không tự cấp theo "
             "`freshness`. `citable=true` cho `fresh` (số hiện hành đo/đọc 29/11) và cho "
             "`reference` chỉ khi artifact là **cấu hình/phương pháp** (ví dụ `model-profile.json`). "
             "Vài artifact `fresh` bị một bản tóm tắt chuẩn thay thế cũng để `citable=false` "
             "(ví dụ `live/session_20261129/progress.json`) và không được trích.")
    L.append("")
    L.append("## 2. Quy tắc trích một claim")
    L.append("")
    L.append("1. Chỉ dùng claim có `citable=true` cho số hiện hành.")
    L.append("2. Giữ nguyên `unit` và `n` (cỡ mẫu) khi nêu; nếu `n` có giá trị phải nói rõ cỡ mẫu.")
    L.append("3. Nếu claim có `caveat`, không được nêu số mà bỏ qua hạn chế đó.")
    L.append("4. Giữ `value` đúng như lưu; nếu làm tròn cho câu văn thì để độ chính xác "
             "không cao hơn giá trị gốc và ghi dấu `≈`.")
    L.append("5. Không trộn số giữa các `group` khác nhau trong cùng một câu so sánh; "
             "`group` cho biết các số đo cùng điều kiện, có thể so trực tiếp.")
    L.append("6. Dẫn lại `id` khi cần truy vết. Mỗi `id` là duy nhất.")
    L.append("")
    L.append("## 3. Khi không tìm thấy số")
    L.append("")
    L.append("Nếu cần một con số mà **không** có trong sổ: nói rõ *“không có trong sổ nhận "
             "định”* và đề nghị đo bổ sung. **Không** nội suy, không lấy số tương tự, "
             "không tự tính lại từ dữ liệu thô (trừ khi lệnh đo được chạy lại và ghi vào sổ).")
    L.append("")
    L.append("## 4. Bảng thô đã được tóm tắt (không đăng ký từng dòng)")
    L.append("")
    for k, v in meta["excluded"].items():
        L.append(f"- `{k}` — {v}")
    L.append("")
    L.append("Các hình trong `hinh/` **không** phải nguồn số — không trích từ đó. "
             "Số trong phiên live chỉ lấy từ `live-summary.json`, không đọc "
             "`raw.jsonl`/`live-eval.csv`.")
    L.append("")
    L.append("## 5. Chống ảo giác bằng máy")
    L.append("")
    L.append("Chạy `python docs/bao-cao/thu-thap/build_claims.py --check`: script đọc lại "
             "nguồn, băm sha256 và sinh lại claims rồi so với `nhan-dinh.json`. Lệch ⇒ thoát "
             "khác 0, buộc sinh lại. `source_sha256` trong meta là dấu vân tay của các nguồn.")
    L.append("")
    L.append("## 6. Quy ước dấu (đọc kỹ trước khi diễn giải sai số)")
    L.append("")
    L.append("- `bias = mean(pred − actual)`: âm nghĩa là ETA **thấp hơn** thực tế (dự báo sớm).")
    L.append("- `signed_percent = 100·(actual − pred)/actual`: dương nghĩa là dự báo **sớm**.")
    L.append("- `mape_ge30_pct` và các chỉ số sai số % tính trên tập `actual ≥ 30s`; "
             "phải nói rõ tập này khi trích.")
    L.append("")
    L.append("---")
    L.append("")
    L.append("Meta máy nằm trong `nhan-dinh.json` (khóa `meta`): sha256 từng nguồn, số "
             "claim mỗi artifact, bảng đếm theo độ tươi và chủ đề. JSON trích được: "
             "`nhan-dinh-citable.json` · Ngữ cảnh: `claim_context.json`.")
    L.append("")
    return "\n".join(L)
def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def context_view(meta):
    titles = {a["path"]: a for a in CONTEXT}
    view = {"generated_at": meta["generated_at"], "artifacts": []}
    for path in sorted(meta["per_artifact"]):
        a = titles.get(path)
        if a:
            entry = {k: a[k] for k in ("path", "title", "topic", "group",
                                       "freshness", "citable", "measured_at",
                                       "scope", "source", "caveat")}
        else:
            entry = {"path": path, "title": path, "topic": "other",
                     "group": "other", "freshness": "reference", "citable": False,
                     "measured_at": MEASURED,
                     "scope": "Artifact không có ngữ cảnh khai báo trong CONTEXT.",
                     "source": "?",
                     "caveat": "Thiếu khai báo ngữ cảnh; kiểm tra lại build_claims.py."}
        entry["n_claims"] = meta["per_artifact"][path]
        view["artifacts"].append(entry)
    return view


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sinh sổ claims chống ảo giác.")
    ap.add_argument("--check", action="store_true",
                    help="Chỉ kiểm tra đầu ra có khớp nguồn, không ghi.")
    args = ap.parse_args(argv)

    claims, meta, problems = build()
    for p in problems:
        print(f"[CẢNH BÁO] {p}", file=sys.stderr)

    citable = [c for c in claims if c["citable"]]
    cmeta = dict(meta)
    cmeta["counts"] = dict(meta["counts"])
    cmeta["counts"]["claims"] = len(citable)
    cmeta["counts"]["by_freshness"] = dict(meta["counts"]["by_freshness"])
    cmeta["scope"] = "Chỉ số trích được (fresh + reference)."
    cmeta["excluded_note"] = "Xem nhan-dinh.json cho bản đầy đủ."

    if args.check:
        if not OUT_JSON.is_file():
            print(f"[LỖI] Thiếu {OUT_JSON.name} — chạy không cờ --check để sinh.",
                  file=sys.stderr)
            return 2
        old = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        ok = True
        if old.get("meta", {}).get("source_sha256") != meta["source_sha256"]:
            print("[LỆCH] Hash nguồn đã đổi kể từ lần sinh trước.", file=sys.stderr)
            ok = False
        if old.get("claims") != claims:
            print("[LỆCH] Claims không khớp — cần sinh lại.", file=sys.stderr)
            ok = False
        if ok:
            print(f"[OK] {len(claims):,} claim khớp nguồn và khớp {OUT_JSON.name}.")
            return 0
        return 1

    write_json(OUT_JSON, {"meta": meta, "claims": claims})
    write_json(SO / "nhan-dinh-citable.json", {"meta": cmeta, "claims": citable})
    write_json(OUT_CTX, context_view(meta))
    OUT_MD.write_text(render_md(claims, meta), encoding="utf-8")
    OUT_RULES.write_text(render_rules(meta), encoding="utf-8")

    print(f"[OK] {len(claims):,} claim ({len(citable):,} trích được) / "
          f"{meta['counts']['artifacts']} artifact.")
    for k, v in sorted(meta["counts"]["by_freshness"].items()):
        print(f"     {k:<10} {v:>8,}")
    print(f"     → {OUT_JSON.name}, nhan-dinh-citable.json, nhan-dinh.md, "
          f"{OUT_RULES.name}, {OUT_CTX.name}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
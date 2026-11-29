"""Parquet storage stats and a partition-pruning timing experiment.

Part A reads the already-collected `parquet-files.csv` and derives file-size
distributions, small-file counts and compression ratios per layer/product.
Part B times the same projection query three ways on the Hive-partitioned
silver telemetry (whole dataset / one route / one route+day) to show what the
`route_code`/`dt` partitioning buys. Read-only; no network.
"""
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.compute as pc
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
SILVER = ROOT / "data/lakehouse/silver/route_projected_telemetry"
MIB = 1024 * 1024
REPS = 3
COLS = ["route_id", "vehicle_id", "device_epoch_s"]


def file_stats(files):
    files = files[files.bytes > 0].copy()
    files["size_mib"] = files.bytes / MIB
    files["compression_ratio"] = files.raw_column_chunk_bytes / files.bytes
    files["bytes_per_row"] = files.bytes / files.rows.replace(0, np.nan)
    rows = []
    for (layer, product), g in files.groupby(["layer", "product"]):
        rows.append(dict(
            layer=layer, product=product, files=len(g), bytes=int(g.bytes.sum()),
            rows=int(g.rows.sum()), size_mib_p50=round(g.size_mib.median(), 4),
            size_mib_p95=round(g.size_mib.quantile(0.95), 4), size_mib_max=round(g.size_mib.max(), 4),
            small_files_lt1mib=int((g.size_mib < 1).sum()),
            compression_ratio_p50=round(g.compression_ratio.median(), 4),
            bytes_per_row_mean=round(g.bytes_per_row.mean(), 2),
        ))
    return files, pd.DataFrame(rows)


def timed(dataset, flt):
    best = None
    n = None
    for _ in range(REPS):
        t0 = time.perf_counter()
        table = dataset.to_table(columns=COLS, filter=flt)
        dt = time.perf_counter() - t0
        n = table.num_rows
        best = dt if best is None else min(best, dt)
    return round(best, 4), n


def main():
    files = pd.read_csv(OUT / "parquet-files.csv")
    files, stats = file_stats(files)
    stats.to_csv(OUT / "parquet-size-dist.csv", index=False)

    dataset = ds.dataset(SILVER, format="parquet", partitioning="hive")
    route_field, dt_field = pc.field("route_code"), pc.field("dt")
    full_s, full_n = timed(dataset, None)
    route_s, route_n = timed(dataset, route_field == "01")
    day_s, day_n = timed(dataset, (route_field == "01") & (dt_field == "2026-11-19"))

    timing = pd.DataFrame([
        dict(plan="full_scan", filter="", seconds=full_s, rows=full_n,
             bytes_hint=int(files[(files.layer == "silver") & (files["product"] == "route_projected_telemetry")].bytes.sum())),
        dict(plan="route_partition", filter="route_code=01", seconds=route_s, rows=route_n, bytes_hint=None),
        dict(plan="route_day_partition", filter="route_code=01&dt=2026-11-19", seconds=day_s, rows=day_n, bytes_hint=None),
    ])
    timing["speedup_vs_full"] = round(full_s / timing.seconds, 3)
    timing.to_csv(OUT / "parquet-partition-timing.csv", index=False)

    summary = dict(
        products=stats.to_dict("records"),
        total_files=int(len(files)), total_bytes=int(files.bytes.sum()),
        total_small_files_lt1mib=int((files.size_mib < 1).sum()),
        partition_timing=timing.to_dict("records"),
        reps=REPS, queries=COLS,
    )
    (OUT / "parquet-stats-summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps(dict(full_scan_s=full_s, route_s=route_s, route_day_s=day_s,
                          speedup_route=round(full_s / route_s, 2), speedup_route_day=round(full_s / day_s, 2),
                          full_rows=full_n, route_rows=route_n, day_rows=day_n), ensure_ascii=False))


if __name__ == "__main__":
    main()

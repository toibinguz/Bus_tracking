"""Wall-time per historical-pipeline stage, measured without touching source.

The public :func:`run_local_batch_pipeline` is called **unchanged**. The four
stage methods of ``LocalAdapter`` (silver / baseline / features / serving) are
timed with a monkeypatch that lives only inside this process, so no pipeline
file is edited. A small, controlled raw snapshot (a couple of real day folders)
keeps the run short; every reported number carries that scope.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs/bao-cao/so-lieu"
TMP_ROOT = Path(os.environ.get("TEMP", tempfile.gettempdir())) / "opencode"
STAGES = ("silver", "baseline", "features", "serving")


def build_snapshot(dest, days):
    dest.mkdir(parents=True, exist_ok=True)
    files = 0
    for day in days:
        src = ROOT / "data/raw" / day
        if not (src / "bus").is_dir():
            raise SystemExit(f"missing raw day: {src}")
        for category in ("bus", "incidents"):
            target = dest / day / category
            target.mkdir(parents=True, exist_ok=True)
            source = src / category
            if not source.is_dir():
                continue
            for item in sorted(source.glob("*.jsonl")):
                shutil.copy2(item, target / item.name)
                files += 1
    size = sum(p.stat().st_size for p in dest.rglob("*.jsonl"))
    return files, size


def timed_stages(store):
    """Return stage methods wrapped to record wall-time; no file is modified."""
    from modules.lakehouse.local_adapter import LocalAdapter

    def wrap(name):
        original = getattr(LocalAdapter, name)

        def wrapper(self, spec, inputs):
            started = time.perf_counter()
            try:
                return original(self, spec, inputs)
            finally:
                store[name] = round(time.perf_counter() - started, 3)

        return wrapper

    for name in STAGES:
        setattr(LocalAdapter, name, wrap(name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", default="2026-10-21,2026-10-22",
                        help="raw day folders to copy into the controlled snapshot")
    parser.add_argument("--routes", default="01,02")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()

    days = [d.strip() for d in args.days.split(",") if d.strip()]
    routes = [r.strip() for r in args.routes.split(",") if r.strip()]

    work = Path(tempfile.mkdtemp(prefix="batchsnap_", dir=str(TMP_ROOT)))
    raw, workspace = work / "raw", work / "ws"
    files, size = build_snapshot(raw, days)
    print(f"snapshot {raw}: {len(days)} days, {files} files, {size/1048576:.1f} MiB", flush=True)

    from modules.lakehouse.local_batch import run_local_batch_pipeline

    stage = {}
    timed_stages(stage)
    started = time.perf_counter()
    result = run_local_batch_pipeline(
        raw_dir=raw, workspace=workspace, export_features=True,
        fit_end_date=days[0], train_from_day=days[-1], train_to_day=days[-1],
        test_start=days[-1], routes=routes, workers=args.workers, dataset="report-subset")
    total = round(time.perf_counter() - started, 3)

    order = [s for s in STAGES if s in stage]
    measured = round(sum(stage[s] for s in order), 3)
    record = dict(
        days=days, routes=routes, workers=args.workers,
        snapshot_files=files, snapshot_mib=round(size / 1048576, 2),
        stage_seconds={s: stage[s] for s in order}, stage_sum_seconds=measured,
        total_seconds=total, setup_seconds=round(total - measured, 3),
        stage_share_pct={s: round(100 * stage[s] / max(total, 1e-9), 2) for s in order},
        scope="controlled subset: 2 real days, 2 routes, workers=%d" % args.workers,
        counts=dict(raw_bus_lines=result["raw_bus_lines"], silver_bus_rows=result["silver_bus_rows"],
                    unique_bus_events=result["unique_bus_events"], days_processed=result["days_processed"],
                    baseline_rows=result["gold_baseline"]["row_count"],
                    feature_rows=result["causal_features"]["row_count"]),
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "batch-stage-timing.json").write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    import pandas as pd
    pd.DataFrame([dict(stage=s, seconds=stage[s], share_pct=record["stage_share_pct"][s]) for s in order]
                 ).to_csv(OUT / "batch-stage-timing.csv", index=False)

    print(json.dumps(record, ensure_ascii=False))
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()

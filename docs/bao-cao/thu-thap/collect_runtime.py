"""Short local measurements. Writes only temporary runtime databases and report summaries."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import platform
import runpy
import sys
import tempfile
import time
from contextlib import closing
import sqlite3

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs/bao-cao/so-lieu"


def measure_local(tmp):
    # Same deterministic inputs as the CLI parity test (two routes and two days).
    class Factory:
        def mktemp(self, name):
            path = tmp / name
            path.mkdir()
            return path

    fixture = runpy.run_path(str(ROOT / "tests/lakehouse/test_pipeline_cli_parity.py"))
    root, raw, _ = fixture["sample"].__wrapped__(Factory())
    from modules.lakehouse.local_batch import run_local_batch_pipeline
    records = []
    for workers in (1, 2):
        start = time.perf_counter()
        result = run_local_batch_pipeline(raw_dir=raw, workspace=root / str(workers), export_features=True,
                    workers=workers, train_to_day="2026-10-22", feature_routes=["02"], dataset="fixture")
        records.append(dict(requested_workers=workers, elapsed_s=time.perf_counter()-start,
            scope="two-route CLI parity fixture; includes catalog and SQLite build",
            raw_files=len(list(raw.rglob("*.jsonl"))), raw_bytes=sum(p.stat().st_size for p in raw.rglob("*.jsonl")),
            silver=result["silver_bus_rows"], input_bus=result["raw_bus_lines"], unique_bus=result["unique_bus_events"],
            baseline=result["gold_baseline"]["row_count"], features=result["causal_features"]["row_count"],
            db_bytes=Path(result["serving_db_path"]).stat().st_size))
    return records


def measure_online(tmp):
    from modules.eta.serving.serving_service import BusMapServingService
    from modules.eta.serving.speed_view_store import SpeedViewStore
    from modules.eta.serving.speed_poller import SpeedLayerPoller
    writer = SpeedViewStore(tmp / "speed.db")
    reader = SpeedViewStore(tmp / "speed.db", read_only=True)
    try:
        worker = BusMapServingService(load_model=False)
        route = worker.resolve_route_id("02")
        worker.get_poller_route_ids = lambda: [route]
        cycle = SpeedLayerPoller(worker, view_store=writer).run_once()
        serving = BusMapServingService(speed_view_store=reader)
        start = time.perf_counter()
        batches = serving.sync_from_speed_view()
        bootstrap = time.perf_counter()-start
        timings = []
        for i in range(3):
            start=time.perf_counter()
            resp=serving.get_station_eta(route,0,station_order=8)
            timings.append(dict(call=i+1,duration_s=time.perf_counter()-start,count=resp.approaching_count,
                                upstream=resp.upstream_status,timbus=resp.timbus_status))
        with closing(sqlite3.connect((tmp/"speed.db").as_uri()+"?mode=ro",uri=True)) as c:
            counts=dict(c.execute("SELECT kind,count(*) FROM speed_batches GROUP BY kind"))
        return dict(scope="one route 02 both directions; one real polling cycle; service calls exclude HTTP",
                    cycle=cycle,bootstrap_s=bootstrap,batches_replayed=batches,db_batches=counts,
                    incidents=worker._live_incidents_raw.__len__(),station_order=8,direction=0,calls=timings)
    finally:
        reader.close()
        writer.close()


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["local","online"])
    mode=parser.parse_args().mode
    with tempfile.TemporaryDirectory() as tmp:
        start=datetime.now().astimezone().isoformat()
        result=(measure_local if mode=="local" else measure_online)(Path(tmp))
        OUT.mkdir(exist_ok=True)
        (OUT / f"runtime-{mode}.json").write_text(json.dumps(dict(start=start,platform=platform.platform(),
                python=sys.version,result=result),indent=2,ensure_ascii=False),encoding="utf8")

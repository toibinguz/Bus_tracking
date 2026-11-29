"""Mine the warm Speed Layer view (`data/speed_view.db`) into report measurements.

Read-only. Reconstructs polling cycles, per-route coverage, ping-age and TimBus
gap-fill deltas from `speed_batches`, and copies the last `poller_health` snapshot.
"""
import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/bao-cao/so-lieu"
DEFAULT_DB = ROOT / "data/speed_view.db"
AGE_BINS = [0, 15, 30, 45, 60, 90, 120, 180, 300, 600, np.inf]


def connect(path):
    return sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)


def parse_epoch(value, fallback=None):
    if not value:
        return fallback
    try:
        return datetime.fromisoformat(value).timestamp()
    except (ValueError, TypeError):
        return fallback


def load_batches(db):
    rows = db.execute(
        "SELECT writer_session_id,kind,route_id,dir_int,observed_epoch,payload_json "
        "FROM speed_batches ORDER BY observed_epoch,seq"
    ).fetchall()
    return rows


def cycles(rows):
    # A cycle stamps one observed_epoch on every route/direction it polls.
    grouped = {}
    order = []
    for session, kind, route_id, dir_int, epoch, payload in rows:
        if kind != "busmap_route":
            continue
        key = (session, epoch)
        if key not in grouped:
            grouped[key] = dict(session=session, epoch=epoch, routes=set(), vehicles=0, batches=0, timbus=0)
            order.append(key)
        entry = grouped[key]
        entry["routes"].add(route_id)
        entry["batches"] += 1
        entry["vehicles"] += len(json.loads(payload))
    for session, kind, route_id, dir_int, epoch, payload in rows:
        if kind != "timbus_hit":
            continue
        key = (session, epoch)
        if key in grouped:
            grouped[key]["timbus"] += 1
    records = []
    for key in order:
        entry = grouped[key]
        records.append(dict(
            writer_session_id=entry["session"], observed_epoch=entry["epoch"],
            observed_at=datetime.fromtimestamp(entry["epoch"]).isoformat(),
            routes_polled=len(entry["routes"]), batches=entry["batches"],
            vehicles=entry["vehicles"], timbus_hits=entry["timbus"]))
    frame = pd.DataFrame(records)
    if len(frame):
        frame["seconds_since_prev"] = frame.groupby("writer_session_id")["observed_epoch"].diff()
        frame["cycle_index"] = frame.groupby("writer_session_id").cumcount() + 1
    return frame


def coverage(rows):
    per_route = {}
    ages, speeds = {}, {}
    timbus_route = {}
    for session, kind, route_id, dir_int, epoch, payload in rows:
        entry = per_route.setdefault(route_id, dict(batches=0, dirs=set(), vehicles=0, plates=set(), timbus=0))
        if kind == "busmap_route":
            vehicles = json.loads(payload)
            entry["batches"] += 1
            entry["dirs"].add(dir_int)
            entry["vehicles"] += len(vehicles)
            for v in vehicles:
                entry["plates"].add(v.get("plate"))
                if v.get("speed_kmh") is not None:
                    speeds.setdefault(route_id, []).append(float(v["speed_kmh"]))
                ping = parse_epoch(v.get("updated_at"))
                if ping is not None:
                    ages.setdefault(route_id, []).append(max(0.0, epoch - ping))
        else:
            entry["timbus"] += 1
            timbus_route.setdefault(route_id, []).append(json.loads(payload))
    records = []
    for route_id, entry in sorted(per_route.items()):
        a = np.array(ages.get(route_id, []))
        s = np.array(speeds.get(route_id, []))
        records.append(dict(
            route_id=route_id, batches=entry["batches"], directions=len(entry["dirs"]),
            vehicles_observed=entry["vehicles"], distinct_plates=len(entry["plates"]),
            vehicles_per_batch=round(entry["vehicles"] / entry["batches"], 2) if entry["batches"] else 0.0,
            timbus_hits=entry["timbus"],
            ping_age_n=len(a),
            ping_age_p50_s=round(float(np.quantile(a, .5)), 1) if len(a) else None,
            ping_age_p90_s=round(float(np.quantile(a, .9)), 1) if len(a) else None,
            speed_p50_kmh=round(float(np.quantile(s, .5)), 2) if len(s) else None,
            speed_p90_kmh=round(float(np.quantile(s, .9)), 2) if len(s) else None,
            speed_mean_kmh=round(float(s.mean()), 2) if len(s) else None))
    timbus_records = []
    for route_id, hits in sorted(timbus_route.items()):
        bm = np.array([float(h["bm_v"].get("speed_kmh") or 0.0) for h in hits])
        tb = np.array([float(h["tb_rec"].get("speed_kmh") or 0.0) for h in hits])
        timbus_records.append(dict(
            route_id=route_id, hits=len(hits),
            busmap_speed_mean_kmh=round(float(bm.mean()), 2), timbus_speed_mean_kmh=round(float(tb.mean()), 2),
            delta_speed_mean_kmh=round(float((tb - bm).mean()), 2),
            busmap_stalled_frac=round(float((bm <= 0.1).mean()), 3)))
    return pd.DataFrame(records), pd.DataFrame(timbus_records)


def age_histogram(rows):
    ages = []
    for session, kind, route_id, dir_int, epoch, payload in rows:
        if kind != "busmap_route":
            continue
        for v in json.loads(payload):
            ping = parse_epoch(v.get("updated_at"))
            if ping is not None:
                ages.append(max(0.0, epoch - ping))
    ages = np.array(ages)
    edges = np.array(AGE_BINS, dtype=float)
    counts, _ = np.histogram(ages, bins=edges)
    return pd.DataFrame([dict(left=left, right=right, n=int(n), pct=round(100 * n / len(ages), 3))
                         for left, right, n in zip(edges[:-1], edges[1:], counts)]) if len(ages) else pd.DataFrame()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(DEFAULT_DB))
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    db = connect(args.db)
    try:
        rows = load_batches(db)
        health = db.execute("SELECT snapshot_json,heartbeat_epoch,pid,writer_session_id FROM poller_health").fetchone()
    finally:
        db.close()
    cycles(rows).to_csv(OUT / "speed-cycles.csv", index=False)
    cov, timbus = coverage(rows)
    cov.to_csv(OUT / "speed-coverage.csv", index=False)
    timbus.to_csv(OUT / "speed-timbus.csv", index=False)
    age_histogram(rows).to_csv(OUT / "speed-ping-age-histogram.csv", index=False)
    summary = dict(
        db=str(Path(args.db)), batches=len(rows),
        busmap_batches=sum(1 for r in rows if r[1] == "busmap_route"),
        timbus_hits=sum(1 for r in rows if r[1] == "timbus_hit"),
        sessions=sorted({r[0] for r in rows}),
        distinct_routes=len({r[2] for r in rows}),
        first_epoch=min((r[4] for r in rows), default=None),
        last_epoch=max((r[4] for r in rows), default=None),
        first_at=datetime.fromtimestamp(min((r[4] for r in rows), default=0)).isoformat() if rows else None,
        last_at=datetime.fromtimestamp(max((r[4] for r in rows), default=0)).isoformat() if rows else None)
    if health:
        summary["health"] = dict(heartbeat_at=datetime.fromtimestamp(health[1]).isoformat(),
                                 pid=health[2], writer_session_id=health[3],
                                 snapshot=json.loads(health[0]))
    (OUT / "speed-health.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8")
    print(json.dumps({k: v for k, v in summary.items() if k != "health"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

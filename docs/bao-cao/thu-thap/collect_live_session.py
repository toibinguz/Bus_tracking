"""Live ETA session recorder and reconciler for the report.

`run` polls the public serving API (:meth:`BusMapServingService.get_station_eta`)
for a fixed set of (route, direction, station_order) targets every few seconds
and appends one JSONL line per response. `reconcile` reconstructs, for every
(route, direction, station_order, vehicle) approach run, the actual station
crossing epoch from the GPS-derived ``distance_to_station_m`` series and turns
it into a signed realtime error distribution.

Ground truth is the crossing instant where the extrapolated remaining distance
reaches 0 (``observed_zero`` when the polled distance already hit 0). Predictions
are the served ``eta_seconds`` at each query epoch. No network access happens in
``reconcile``.
"""
import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

OUT = ROOT / "docs/bao-cao/so-lieu"
DEFAULT_ROUTES = "32,17,27,19"
DEFAULT_FRACTIONS = "0.10,0.30,0.50,0.70,0.90"

# A decrease slower than this (m/s) is treated as "not converging".
MIN_SLOPE_MPS = 0.05
# A crossing is only accepted if the extrapolated instant lands within this many
# poll intervals after the last sighting: the bus must have vanished because it
# crossed, not because it dropped out of the approaching filter.
MAX_GAP_INTERVALS = 1.5


def build_targets(service, routes, directions, fractions):
    targets = []
    for route_code in routes:
        for direction in directions:
            stations = service.get_route_stations(route_code, direction)
            if stations is None or not stations.stations:
                print(f"  ! no stations for route {route_code} dir {direction}")
                continue
            orders = [s.station_order for s in stations.stations]
            by_order = {s.station_order: s for s in stations.stations}
            picks = sorted({orders[min(len(orders) - 1, max(0, int(round(f * (len(orders) - 1)))))]
                            for f in fractions})
            for order in picks:
                st = by_order[order]
                targets.append(dict(route_code=stations.route_code, direction=direction,
                                    station_order=order, station_name=st.station_name,
                                    cum_distance_m=st.cum_distance_m, station_count=stations.station_count))
    return targets


def cmd_run(args):
    from modules.eta.serving.serving_service import BusMapServingService

    out_dir = Path(args.output) if args.output else OUT / "live" / time.strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / "raw.jsonl"
    raw = raw_path.open("w", encoding="utf-8")

    def emit(obj):
        raw.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")

    print(f"loading serving service ... (session -> {out_dir})")
    service = BusMapServingService(load_model=True)
    routes = [r.strip() for r in args.routes.split(",") if r.strip()]
    directions = [int(x) for x in args.directions.split(",")]
    fractions = [float(x) for x in args.fractions.split(",")]
    targets = build_targets(service, routes, directions, fractions)

    session = dict(kind="session_start", started_epoch=time.time(),
                   started_at=datetime.now().astimezone().isoformat(),
                   routes=routes, directions=directions, interval_sec=args.interval,
                   minutes=args.minutes, targets=targets,
                   baseline_routes=len(service.source_info["baseline_routes"]),
                   target_count=len(targets))
    emit(session)
    (out_dir / "session.json").write_text(json.dumps(session, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"targets={len(targets)} interval={args.interval}s minutes={args.minutes} "
          f"calls/tick={len(targets)}")

    deadline = time.time() + args.minutes * 60
    counts = dict(cycles=0, responses=0, predictions=0, empty=0, errors=0)
    cycle = 0
    try:
        while time.time() < deadline:
            cycle += 1
            cycle_start = time.monotonic()
            for tgt in targets:
                tq = time.time()
                try:
                    resp = service.get_station_eta(tgt["route_code"], tgt["direction"], tgt["station_order"])
                except Exception as exc:  # keep the session alive across upstream hiccups
                    counts["errors"] += 1
                    emit(dict(kind="error", cycle=cycle, query_epoch=tq, target=tgt, error=repr(exc)[:300]))
                    continue
                if resp is None:
                    counts["errors"] += 1
                    emit(dict(kind="error", cycle=cycle, query_epoch=tq, target=tgt, error="response_none"))
                    continue
                buses = [b.model_dump() for b in resp.buses]
                counts["responses"] += 1
                counts["predictions"] += len(buses)
                if not buses:
                    counts["empty"] += 1
                emit(dict(kind="eta_response", cycle=cycle, query_epoch=tq,
                          route_code=resp.route_code, direction=resp.direction,
                          station_order=resp.target_station.station_order,
                          station_name=resp.target_station.station_name,
                          approaching_count=resp.approaching_count,
                          upstream_status=resp.upstream_status, timbus_status=resp.timbus_status,
                          fallback_reason=resp.fallback_reason, traffic_condition=resp.traffic_condition,
                          message=resp.message, buses=buses))
            counts["cycles"] = cycle
            raw.flush()
            (out_dir / "progress.json").write_text(json.dumps(
                {**counts, "updated_at": datetime.now().astimezone().isoformat(),
                 "remaining_sec": max(0, int(deadline - time.time()))}, ensure_ascii=False), encoding="utf-8")
            sleep = args.interval - (time.monotonic() - cycle_start)
            if cycle % 10 == 0 or sleep < 0:
                print(f"  cycle {cycle}: resp={counts['responses']} pred={counts['predictions']} "
                      f"empty={counts['empty']} err={counts['errors']} tick={args.interval - sleep:.1f}s")
            if sleep > 0:
                time.sleep(sleep)
    except KeyboardInterrupt:
        print("  interrupted")
    emit(dict(kind="session_end", ended_epoch=time.time(), counts=counts))
    raw.close()
    counts["raw_path"] = str(raw_path)
    print(json.dumps(counts, ensure_ascii=False))


def _slope(pts):
    n = len(pts)
    if n < 2:
        return None
    ts = [p["t"] for p in pts]
    ds = [p["dist"] for p in pts]
    tb = sum(ts) / n
    db = sum(ds) / n
    den = sum((t - tb) ** 2 for t in ts)
    if den <= 0:
        return None
    return sum((t - tb) * (d - db) for t, d in zip(ts, ds)) / den


def _crossing(run, interval):
    """Return (cross_epoch, slope, method) for one approach run.

    Ground truth = the instant the GPS-derived distance reaches 0. When the last
    sighting already reads ~0 that instant is observed directly; otherwise it is
    extrapolated from the recent decreasing trend and only accepted when it lands
    within one poll interval of the last sighting (the disappearance bracket).
    """
    last = run[-1]
    if last["dist"] <= 0.5:
        return last["t"], 0.0, "observed_zero"
    if len(run) < 3:
        return None, None, "too_few_points"
    slope = _slope(run[-min(6, len(run)):])
    if slope is None or slope >= -MIN_SLOPE_MPS:
        slope = _slope(run)
    if slope is None:
        return None, None, "degenerate"
    if slope >= -MIN_SLOPE_MPS:
        return None, slope, "no_convergence"
    cross = last["t"] + last["dist"] / (-slope)
    if not (0.0 <= cross - last["t"] <= MAX_GAP_INTERVALS * interval + 15.0):
        return None, slope, "implausible_gap"
    return cross, slope, "fit"


def _split_runs(points, gap_sec, jump_m):
    points = sorted(points, key=lambda p: p["t"])
    runs, cur = [], [points[0]]
    for p in points[1:]:
        if p["t"] - cur[-1]["t"] > gap_sec or (p["dist"] - cur[-1]["dist"] > jump_m):
            runs.append(cur)
            cur = [p]
        else:
            cur.append(p)
    runs.append(cur)
    return runs


def _percentile(values, q):
    if not values:
        return None
    values = sorted(values)
    idx = (len(values) - 1) * q
    lo, hi = int(idx), min(int(idx) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (idx - lo)


def _metrics(rows):
    """rows: list of dict(actual_sec, predicted_sec, signed_percent)."""
    if not rows:
        return dict(n=0)
    actual = [r["actual_sec"] for r in rows]
    pred = [r["predicted_sec"] for r in rows]
    signed = [r["signed_percent"] for r in rows if r["signed_percent"] is not None]
    abs_err = [abs(a - p) for a, p in zip(actual, pred)]
    bias = [p - a for a, p in zip(actual, pred)]
    mape_rows = [r for r in rows if r["actual_sec"] >= 30 and r["signed_percent"] is not None]
    return dict(
        n=len(rows),
        mae_sec=round(sum(abs_err) / len(abs_err), 2),
        mdae_sec=round(_percentile(abs_err, 0.5), 2),
        p90_abs_sec=round(_percentile(abs_err, 0.9), 2),
        bias_sec=round(sum(bias) / len(bias), 2),
        wape_pct=round(100 * sum(abs_err) / max(1e-9, sum(actual)), 2),
        within60_pct=round(100 * sum(1 for e in abs_err if e <= 60) / len(abs_err), 2),
        mape_ge30_pct=round(sum(abs(r["signed_percent"]) for r in mape_rows) / len(mape_rows), 2) if mape_rows else None,
        mean_signed_pct=round(sum(signed) / len(signed), 2) if signed else None,
        median_signed_pct=round(_percentile(signed, 0.5), 2) if signed else None,
        negative_pct=round(100 * sum(1 for s in signed if s < 0) / len(signed), 2) if signed else None,
    )


def cmd_reconcile(args):
    session_dir = Path(args.session)
    raw_path = session_dir / "raw.jsonl"
    session = json.loads((session_dir / "session.json").read_text(encoding="utf-8"))
    interval = float(session["interval_sec"])
    gap_sec = max(3.0 * interval, 90.0)
    jump_m = 400.0

    series = defaultdict(list)
    cycles = {}
    n_lines = n_resp = 0
    for line in raw_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        n_lines += 1
        row = json.loads(line)
        if row.get("kind") != "eta_response":
            continue
        n_resp += 1
        cycles[row["cycle"]] = row["query_epoch"]
        for bus in row.get("buses", []):
            series[(row["route_code"], row["direction"], row["station_order"], bus["vehicle_id"],
                    bus["plate"])].append(dict(
                t=float(row["query_epoch"]), dist=float(bus["distance_to_station_m"]),
                hops=int(bus["stops_remaining"]), eta=float(bus["eta_seconds"]),
                src=bus.get("prediction_source"), fb=bus.get("fallback_reason"),
                speed=bus.get("speed_kmh"), tel=bus.get("telemetry_source"),
                ping=bus.get("ping_time"), arr=bus.get("arrival_time_epoch")))

    arrivals, evals, rejected = [], [], 0
    for (route, direction, station_order, vehicle_id, plate), pts in series.items():
        for run in _split_runs(pts, gap_sec, jump_m):
            cross, slope, method = _crossing(run, interval)
            last = run[-1]
            if cross is None:
                rejected += 1
                continue
            arrivals.append(dict(route=route, direction=direction, station_order=station_order,
                                 vehicle=vehicle_id, plate=plate, n_obs=len(run),
                                 first_epoch=run[0]["t"], last_epoch=last["t"],
                                 first_dist_m=round(run[0]["dist"], 1), last_dist_m=round(last["dist"], 1),
                                 slope_mps=round(slope, 3) if slope is not None else None,
                                 cross_epoch=round(cross, 3),
                                 span_sec=round(last["t"] - run[0]["t"], 1),
                                 method=method, confidence=("observed_zero" if method == "observed_zero"
                                                            else "near" if last["dist"] <= 60 else "extrapolated")))
            for p in run:
                actual = cross - p["t"]
                if actual <= 0:
                    continue
                pred = p["eta"]
                evals.append(dict(session=session_dir.name, query_epoch=round(p["t"], 3),
                                  route=route, direction=direction, station_order=station_order,
                                  vehicle=vehicle_id, plate=plate, hops=p["hops"],
                                  distance_m=round(p["dist"], 1), predicted_sec=round(pred, 1),
                                  actual_sec=round(actual, 2),
                                  signed_percent=(round(100 * (actual - pred) / actual, 3) if actual > 0 else None),
                                  prediction_source=p["src"], fallback_reason=p["fb"],
                                  telemetry_source=p["tel"], speed_kmh=p["speed"],
                                  confidence=("observed_zero" if method == "observed_zero"
                                              else "near" if last["dist"] <= 60 else "extrapolated")))

    import pandas as pd
    pd.DataFrame(arrivals).to_csv(session_dir / "live-arrivals.csv", index=False)
    pd.DataFrame(evals).to_csv(session_dir / "live-eval.csv", index=False)

    dedup_evals = evals
    by_hop = {}
    for k in (1, 2, 3, 5, 10):
        by_hop[f"exact_hop_{k}"] = _metrics([r for r in dedup_evals if r["hops"] == k])
    ge30 = [r for r in dedup_evals if r["actual_sec"] >= 30]
    by_source = {src or "unknown": _metrics([r for r in ge30 if r["prediction_source"] == src])
                 for src in sorted({r["prediction_source"] for r in dedup_evals})}
    by_confidence = {c or "unknown": _metrics([r for r in ge30 if r["confidence"] == c])
                     for c in sorted({r["confidence"] for r in dedup_evals})}
    by_route = {str(r): _metrics([x for x in ge30 if x["route"] == r]) for r in sorted({x["route"] for x in ge30})}
    by_direction = {str(d): _metrics([x for x in ge30 if x["direction"] == d]) for d in sorted({x["direction"] for x in ge30})}
    by_telemetry = {t or "unknown": _metrics([x for x in ge30 if x["telemetry_source"] == t])
                    for t in sorted({x["telemetry_source"] for x in ge30})}
    summary = dict(
        session=session_dir.name,
        targets=session["target_count"], interval_sec=interval,
        raw_lines=n_lines, eta_responses=n_resp, cycles=len(cycles),
        arrival_events=len(arrivals), vehicles=len({(a["route"], a["vehicle"]) for a in arrivals}),
        approach_runs=len(arrivals) + rejected, rejected_runs=rejected,
        eval_rows=len(evals),
        all_positive=_metrics([r for r in dedup_evals if r["actual_sec"] > 0]),
        actual_ge30=_metrics(ge30),
        by_exact_hop=by_hop,
        by_prediction_source=by_source,
        by_confidence=by_confidence,
        by_route=by_route,
        by_direction=by_direction,
        by_telemetry_source=by_telemetry,
        formula="100 * (GPS-derived actual remaining - served eta_seconds) / actual remaining",
        caveat="forecasts on a vehicle/station are correlated; crossing is GPS-interpolated to distance 0, not dwell",
    )
    (session_dir / "live-summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("session", "arrival_events", "vehicles", "eval_rows",
                                              "rejected_runs")}, ensure_ascii=False))
    print(json.dumps(summary["actual_ge30"], ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="Live ETA session recorder / reconciler")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("run")
    pr.add_argument("--routes", default=DEFAULT_ROUTES)
    pr.add_argument("--directions", default="0,1")
    pr.add_argument("--fractions", default=DEFAULT_FRACTIONS)
    pr.add_argument("--interval", type=float, default=30.0)
    pr.add_argument("--minutes", type=float, default=90.0)
    pr.add_argument("--output", default=None)
    pr.set_defaults(func=cmd_run)

    pc = sub.add_parser("reconcile")
    pc.add_argument("--session", required=True)
    pc.set_defaults(func=cmd_reconcile)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

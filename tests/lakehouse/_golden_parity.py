"""Deterministic 5-day real-data Golden Reference harness for C00-C04 exact parity checks.

Usage:
  python tests/lakehouse/_golden_parity.py capture
  python tests/lakehouse/_golden_parity.py verify
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from typing import Any, Dict, List

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

GOLDEN_DIR = ROOT / "archive" / "golden_ref_5d"
GOLDEN_RAW_DIR = GOLDEN_DIR / "raw"
REFERENCE_JSON = GOLDEN_DIR / "reference.json"
GOLDEN_DAYS = ("2026-10-20", "2026-10-21", "2026-10-22", "2026-10-23", "2026-10-24")
GOLDEN_WINDOW = {
    "silver_start": "2026-10-20",
    "fit_end_date": "2026-10-21",
    "from_day": "2026-10-22",
    "validation_start": "2026-10-23",
    "test_start": "2026-10-24",
    "to_day": "2026-10-24",
}
GOLDEN_ROUTE = "02"
FLOAT_TOL = 1e-6


def _ensure_golden_raw() -> Path:
    if all((GOLDEN_RAW_DIR / d).is_dir() for d in GOLDEN_DAYS) and (GOLDEN_DIR / ".filtered_route02").is_file():
        return GOLDEN_RAW_DIR
    if GOLDEN_RAW_DIR.exists():
        shutil.rmtree(GOLDEN_RAW_DIR)
    from modules.ingestion.gtfs import ingest_busmap_canonical as gtfs
    from modules.lakehouse.hdfs.reference_export import load_reference

    with TemporaryDirectory(prefix="golden_ref_gtfs_", dir=str(ROOT / ".pytest_cache")) as tmp:
        ref_db = Path(tmp) / "ref.sqlite"
        gtfs.main(ref_db)
        ref = load_reference(ref_db)
    target_rids = {int(rid) for rid, code in ref["routes"].items() if str(code) == GOLDEN_ROUTE}
    if not target_rids:
        raise ValueError(f"Route {GOLDEN_ROUTE!r} not found in canonical reference")

    GOLDEN_RAW_DIR.mkdir(parents=True, exist_ok=True)
    for d in GOLDEN_DAYS:
        src = ROOT / "data" / "raw" / d
        dst = GOLDEN_RAW_DIR / d
        if not src.is_dir():
            raise FileNotFoundError(f"Missing real raw day for Golden Reference: {src}")
        inc_src = src / "incidents"
        if inc_src.is_dir():
            shutil.copytree(inc_src, dst / "incidents")
        bus_src = src / "bus"
        if bus_src.is_dir():
            bus_dst = dst / "bus"
            bus_dst.mkdir(parents=True, exist_ok=True)
            for jsonl in sorted(bus_src.glob("*.jsonl")):
                kept: List[bytes] = []
                with jsonl.open("rb") as f:
                    for raw_line in f:
                        line = raw_line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                        except Exception:
                            continue
                        rid = rec.get("route_id")
                        if rid is not None and int(rid) in target_rids:
                            kept.append(raw_line if raw_line.endswith(b"\n") else raw_line + b"\n")
                if kept:
                    (bus_dst / jsonl.name).write_bytes(b"".join(kept))
    (GOLDEN_DIR / ".filtered_route02").write_text(f"route={GOLDEN_ROUTE} rids={sorted(target_rids)}\n", encoding="utf-8")
    return GOLDEN_RAW_DIR


def _canonical_value(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        fv = float(v)
        if not math.isfinite(fv):
            return str(fv)
        return round(fv, 8)
    if isinstance(v, (list, tuple)):
        return [_canonical_value(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _canonical_value(val) for k, val in sorted(v.items())}
    return str(v)


def _hash_parquet_dir(parquet_dir: Path, sort_keys: List[str], *, exclude_cols: tuple[str, ...] = ()) -> tuple[int, str, List[str]]:
    frames: List[pd.DataFrame] = []
    for p in sorted(parquet_dir.rglob("*.parquet")):
        df = pq.ParquetFile(p).read().to_pandas()
        rel_parts = p.relative_to(parquet_dir).parts[:-1]
        for part in rel_parts:
            if "=" in part:
                k, v = part.split("=", 1)
                if k not in df.columns:
                    df[k] = v
        frames.append(df)
    if not frames:
        return 0, hashlib.sha256(b"").hexdigest(), []
    df_all = pd.concat(frames, ignore_index=True)
    cols = sorted(c for c in df_all.columns if c not in exclude_cols)
    df_all = df_all[cols]
    valid_keys = [k for k in sort_keys if k in cols]
    if valid_keys:
        df_all = df_all.sort_values(valid_keys, kind="mergesort").reset_index(drop=True)
    h = hashlib.sha256()
    for row in df_all.itertuples(index=False, name=None):
        norm = [_canonical_value(x) for x in row]
        h.update(json.dumps(norm, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        h.update(b"\n")
    return int(len(df_all)), h.hexdigest(), cols


def run_golden_snapshot() -> Dict[str, Any]:
    from config.system_config import TZ_HANOI
    from modules.eta.serving.dto import BusVehicleDTO, RouteLiveResponse
    from modules.eta.serving.model_runtime import ModelRuntime
    import modules.eta.serving.serving_service as serving_mod
    from modules.eta.serving.serving_service import BusMapServingService
    from modules.eta.training.causal_eta_training import FEATURES
    from modules.lakehouse.continuous_pipeline import run_continuous_batch
    from modules.lakehouse.layout import DataLayout

    raw_src = _ensure_golden_raw()
    with TemporaryDirectory(prefix="golden5d_", dir=str(ROOT / ".pytest_cache")) as tmp:
        data_root = Path(tmp) / "data"
        layout = DataLayout(data_root)
        # Copy raw slice into isolated data_root
        shutil.copytree(raw_src, layout.raw_dir)
        receipt = run_continuous_batch(
            data_root,
            mode="local",
            release_mode="full_ml",
            explicit_window=GOLDEN_WINDOW,
            routes=(GOLDEN_ROUTE,),
            workers=1,
            train_rounds=20,
            train_max_depth=4,
            train_device="cpu",
            train_use_validation=True,
            publish=True,
            prune=False,
            release_id="golden-r1",
        )

        # Silver snapshot stats & hash
        silver_manifest = json.loads(
            (layout.silver_dir / "builds" / receipt["snapshot_id"] / "manifest.json").read_text(encoding="utf-8")
        )
        silver_bus_dir = layout.silver_dir / "builds" / receipt["snapshot_id"] / "bus"
        if not silver_bus_dir.is_dir():
            silver_bus_dir = layout.silver_dir / "builds" / receipt["snapshot_id"] / "data"
        s_rows, s_sha, s_cols = _hash_parquet_dir(silver_bus_dir, ["event_id"])

        # Baseline stats & hash
        base_build = layout.baseline_dir / "builds" / receipt["baseline_build_id"]
        base_data = base_build / "data"
        b_rows, b_sha, b_cols = _hash_parquet_dir(
            base_data,
            ["route_code", "direction", "from_station_order", "to_station_order", "day_type", "hour_slot"],
        )

        # Features stats & hash
        feat_build = layout.features_dir / "builds" / receipt["features_build_id"]
        feat_manifest = json.loads((feat_build / "manifest.json").read_text(encoding="utf-8"))
        feat_data = feat_build / "features"
        if not feat_data.is_dir():
            feat_data = feat_build / "data"
        f_rows, f_sha, f_cols = _hash_parquet_dir(
            feat_data,
            ["route", "vehicle", "journey", "target", "as_of", "direction_id"],
        )

        # Model metrics & deterministic sample predictions on test rows
        model_dir = layout.releases_dir / "golden-r1" / "model"
        model_manifest = json.loads((model_dir / "manifest.json").read_text(encoding="utf-8"))
        eval_overall = model_manifest["evaluation"]["overall"]

        rt = ModelRuntime.load(str(model_dir))
        test_frames = []
        for p in sorted(feat_data.rglob("*.parquet")):
            df = pq.ParquetFile(p).read().to_pandas()
            if "split" in df.columns:
                df = df[df["split"] == "test"]
            if not df.empty:
                test_frames.append(df)
        df_test = pd.concat(test_frames, ignore_index=True).sort_values(
            ["route", "vehicle", "journey", "target", "as_of", "direction_id"], kind="mergesort"
        ).head(25)
        preds: List[float] = []
        for rec in df_test.to_dict(orient="records"):
            vec = {col: rec[col] for col in FEATURES if col in rec}
            eta, reason = rt.predict_p50_with_reason(vec)
            preds.append(round(float(eta), 6) if eta is not None else -1.0)

        # Fixed Serving ETA probe
        svc = BusMapServingService(data_root=data_root)
        rid = svc.resolve_route_id(GOLDEN_ROUTE)
        pts = svc._da.get_shape_points(rid, "go")
        st_resp = svc._da.get_route_stations(rid, "go")
        target_st = st_resp.stations[5]
        s_min = st_resp.stations[1].cum_distance_m + 50.0
        s_max = min(target_st.cum_distance_m - 300.0, st_resp.stations[3].cum_distance_m)
        bus_idx = next((i for i, p in enumerate(pts[:-1]) if s_min <= p[3] <= s_max), 2)
        bus_pt = pts[bus_idx]
        next_pt = pts[min(bus_idx + 1, len(pts) - 1)]
        d_lat = next_pt[1] - bus_pt[1]
        d_lon = (next_pt[2] - bus_pt[2]) * math.cos(math.radians(bus_pt[1]))
        deg = math.degrees(math.atan2(d_lon, d_lat)) % 360.0
        fixed_now = datetime.fromisoformat("2026-10-24T08:30:00+07:00").timestamp()
        iso_now = datetime.fromtimestamp(fixed_now, tz=TZ_HANOI).isoformat()
        v = BusVehicleDTO(
            id=9001, plate="29B99901", route_id=rid, direction=0,
            lat=bus_pt[1], lng=bus_pt[2], deg=deg, speed_kmh=22.0, updated_at=iso_now,
        )
        prev_pt = pts[max(0, bus_idx - 2)]
        v_prev = v.model_copy(update={
            "lat": prev_pt[1], "lng": prev_pt[2],
            "updated_at": datetime.fromtimestamp(fixed_now - 180.0, tz=TZ_HANOI).isoformat(),
        })
        svc.ingest_speed_layer_vehicles(rid, 0, [v_prev], fixed_now - 180.0, update_live_cache=False)

        orig_dt = serving_mod.datetime
        orig_fetch = serving_mod.fetch_live_vehicles_for_route

        class _FixedDt(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.fromtimestamp(fixed_now, tz=tz)

        serving_mod.datetime = _FixedDt
        serving_mod.fetch_live_vehicles_for_route = lambda route_id, direction: RouteLiveResponse(
            route_id=route_id, route_code=GOLDEN_ROUTE, direction=direction, direction_str="go",
            timestamp=v.updated_at, count=1, vehicles=[v], upstream_status="ok",
        )
        svc._da.get_timbus_anchors = lambda *args, **kwargs: (False, [])
        try:
            resp = svc.get_station_eta(GOLDEN_ROUTE, 0, target_st.station_order)
        finally:
            serving_mod.datetime = orig_dt
            serving_mod.fetch_live_vehicles_for_route = orig_fetch

        bus_out = resp.buses[0]
        serving_probe = {
            "eta_seconds": round(float(bus_out.eta_seconds), 6),
            "p10_seconds": round(float(bus_out.safe_window.p10_seconds), 6),
            "p50_seconds": round(float(bus_out.safe_window.p50_seconds), 6),
            "p90_seconds": round(float(bus_out.safe_window.p90_seconds), 6),
            "prediction_source": bus_out.prediction_source,
            "fallback_reason": bus_out.fallback_reason,
            "baseline_parity": svc.source_info["baseline_parity"],
            "release_mode": svc.source_info["release_mode"],
        }

        return {
            "window": GOLDEN_WINDOW,
            "route": GOLDEN_ROUTE,
            "logic_version": receipt["logic_version"],
            "silver": {
                "raw_bus_rows": int(silver_manifest["raw_bus_rows"]),
                "unique_bus_events": int(silver_manifest["unique_bus_events"]),
                "accepted_bus_rows": int(silver_manifest["accepted_bus_rows"]),
                "rejected_bus_normalize": int(silver_manifest["rejected_bus_normalize"]),
                "bus_parquet_rows": s_rows,
                "bus_parquet_sha256": s_sha,
                "columns": s_cols,
            },
            "baseline": {
                "row_count": b_rows,
                "fit_end_date": GOLDEN_WINDOW["fit_end_date"],
                "parquet_sha256": b_sha,
                "columns": b_cols,
            },
            "features": {
                "row_count": f_rows,
                "split_counts": {k: int(v) for k, v in sorted(feat_manifest["split_counts"].items())},
                "parquet_sha256": f_sha,
                "columns": f_cols,
            },
            "model": {
                "best_iteration": int(model_manifest["best_iteration"]),
                "early_stopped_on_test": bool(model_manifest["early_stopped_on_test"]),
                "evaluation_overall": {
                    k: _canonical_value(v) for k, v in sorted(eval_overall.items())
                },
                "sample_test_predictions": preds,
            },
            "serving": serving_probe,
        }


def compare_snapshots(expected: Dict[str, Any], actual: Dict[str, Any]) -> List[str]:
    diffs: List[str] = []
    # Exact checks on silver, baseline, features
    for section in ("silver", "baseline", "features"):
        if expected[section] != actual[section]:
            diffs.append(f"{section} mismatch:\n  expected={expected[section]}\n  actual={actual[section]}")

    # Model exact integer/bool + float tol <= 1e-6
    for k in ("best_iteration", "early_stopped_on_test"):
        if expected["model"][k] != actual["model"][k]:
            diffs.append(f"model.{k}: {expected['model'][k]} != {actual['model'][k]}")
    exp_eval = expected["model"]["evaluation_overall"]
    act_eval = actual["model"]["evaluation_overall"]
    if set(exp_eval) != set(act_eval):
        diffs.append(f"model.evaluation_overall keys differ: {sorted(exp_eval)} vs {sorted(act_eval)}")
    else:
        for k in sorted(exp_eval):
            ev, av = exp_eval[k], act_eval[k]
            if isinstance(ev, (int, float)) and isinstance(av, (int, float)):
                if abs(float(ev) - float(av)) > FLOAT_TOL:
                    diffs.append(f"model.evaluation_overall.{k}: {ev} != {av}")
            elif ev != av:
                diffs.append(f"model.evaluation_overall.{k}: {ev!r} != {av!r}")
    ep, ap = expected["model"]["sample_test_predictions"], actual["model"]["sample_test_predictions"]
    if len(ep) != len(ap) or any(abs(a - b) > FLOAT_TOL for a, b in zip(ep, ap)):
        diffs.append(f"model.sample_test_predictions differ:\n  exp={ep}\n  act={ap}")

    # Serving exact strings + float tol <= 1e-6
    es, as_ = expected["serving"], actual["serving"]
    for k in sorted(es):
        ev, av = es[k], as_.get(k)
        if isinstance(ev, (int, float)) and isinstance(av, (int, float)):
            if abs(float(ev) - float(av)) > FLOAT_TOL:
                diffs.append(f"serving.{k}: {ev} != {av}")
        elif ev != av:
            diffs.append(f"serving.{k}: {ev!r} != {av!r}")
    return diffs


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "verify"
    if mode == "capture":
        snap = run_golden_snapshot()
        GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
        REFERENCE_JSON.write_text(json.dumps(snap, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"CAPTURED {REFERENCE_JSON} logic_version={snap['logic_version'][:12]} "
              f"silver={snap['silver']['accepted_bus_rows']} base={snap['baseline']['row_count']} "
              f"feat={snap['features']['row_count']} serving_eta={snap['serving']['eta_seconds']}", flush=True)
        return 0
    if mode == "verify":
        expected = json.loads(REFERENCE_JSON.read_text(encoding="utf-8"))
        actual = run_golden_snapshot()
        diffs = compare_snapshots(expected, actual)
        if diffs:
            print("GOLDEN PARITY FAILED:\n" + "\n".join(diffs), file=sys.stderr, flush=True)
            return 1
        print(f"GOLDEN PARITY PASSED logic_version={actual['logic_version'][:12]} "
              f"silver={actual['silver']['accepted_bus_rows']} base={actual['baseline']['row_count']} "
              f"feat={actual['features']['row_count']} serving_eta={actual['serving']['eta_seconds']}", flush=True)
        return 0
    raise SystemExit(f"Unknown mode: {mode!r} (expected capture|verify)")


if __name__ == "__main__":
    raise SystemExit(main())

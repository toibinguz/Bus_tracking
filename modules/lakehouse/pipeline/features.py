"""Pure Python + NumPy + C++17 native PySpark helpers for HDFS Silver -> Gold Causal Features."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from config.system_config import DEFAULT_URBAN_BUS_SPEED_KMPH, TZ_HANOI
from core_cpp.native_bridge import (
    extract_route_causal_features_native,
    is_native_available,
)
from modules.ingestion.projection.tomtom_incident_projector import (
    project_incidents_to_route_facts,
)
from modules.eta.baseline.baseline_core import (
    get_active_corridor_stations,
)
from modules.eta.features.causal_eta import (
    FEATURES,
    MAX_POSITION_AGE,
    CausalFeatures,
    Observation,
    RouteIncidentInterval,
)

GOLD_CAUSAL_FEATURE_COLUMNS: Tuple[str, ...] = FEATURES + (
    "route",
    "vehicle",
    "journey",
    "target",
    "split",
    "as_of",
    "eta_seconds",
    "bracket_before",
    "bracket_after",
    "crossing_epoch",
    "history_seconds",
)

SPLIT_NAMES = ("train", "validation", "test")

__all__ = [
    "GOLD_CAUSAL_FEATURE_COLUMNS",
    "RouteReferenceLookup",
    "build_route_feature_metadata",
    "extract_route_causal_features_partition",
]


class RouteReferenceLookup:
    """In-memory adapter implementing CausalFeatures' DataAccess contract without SQLite."""

    def __init__(
        self,
        *,
        route_code: str,
        route_id: int,
        route_idx: int,
        shapes_by_dir: Mapping[str, Sequence[Tuple[int, float, float, float]]],
        stations_by_dir: Mapping[str, Sequence[Tuple[int, int, str, float]]],
        baseline_rows: Iterable[Mapping[str, Any]],
    ):
        self._route_code = str(route_code)
        self._route_id = int(route_id)
        self._route_idx = int(route_idx)
        self._shapes = {str(d): list(pts) for d, pts in shapes_by_dir.items()}
        self._corridors = {
            str(d): get_active_corridor_stations(list(sts))
            for d, sts in stations_by_dir.items()
        }
        self._baseline_matrix: Dict[Tuple[Any, int, int, int, int, int], Tuple[float, float, float, float, float, int, float]] = {}
        self._bm_agg: Dict[int, List[float]] = {0: [0.0, 0.0], 1: [0.0, 0.0]}
        for row in baseline_rows:
            dir_int = 0 if str(row["direction"]).strip().lower() == "go" else 1
            val = (
                float(row["tt_p10_sec"]),
                float(row["tt_p50_sec"]),
                float(row["tt_p90_sec"]),
                float(row["tt_mean_sec"]),
                float(row["tt_std_sec"]),
                int(row["quality_tier"]),
                float(row["segment_length_m"]),
            )
            self._baseline_matrix[
                (
                    self._route_id,
                    dir_int,
                    int(row["from_station_order"]),
                    int(row["to_station_order"]),
                    int(row["day_type"]),
                    int(row["hour_slot"]),
                )
            ] = val
            self._bm_agg[dir_int][0] += float(row["segment_length_m"])
            self._bm_agg[dir_int][1] += float(row["tt_p50_sec"])

    def get_route_idx(self, route_id: int) -> Optional[int]:
        return self._route_idx if int(route_id) == self._route_id else None

    def get_shape_points(self, route_id: int, dir_str: str):
        return self._shapes.get(dir_str, []) if int(route_id) == self._route_id else []

    def get_corridor_stations(self, route_id: int, dir_str: str):
        return self._corridors.get(dir_str, []) if int(route_id) == self._route_id else []

    def get_route_profile(self, route_id: int, dir_str: str) -> Tuple[float, float, float]:
        dir_int = 0 if dir_str == "go" else 1
        corridor = self.get_corridor_stations(route_id, dir_str)
        if len(corridor) >= 2:
            corridor_len = max(100.0, corridor[-1][3] - corridor[0][3])
            spacing = round(corridor_len / max(1, len(corridor) - 1), 1)
        else:
            spacing = 0.0
        agg = self._bm_agg.get(dir_int)
        base_spd = round((agg[0] / agg[1]) * 3.6, 2) if agg and agg[1] > 0 else DEFAULT_URBAN_BUS_SPEED_KMPH
        pts = self.get_shape_points(route_id, dir_str)
        route_len = float(pts[-1][3]) if pts else 0.0
        return base_spd, spacing, route_len

    def get_baseline_cell(
        self, route_id: Any, dir_int: int, from_ord: int, to_ord: int, day_type: int, hour_slot: int
    ) -> Optional[Tuple[float, float, float, float, float, int, float]]:
        return self._baseline_matrix.get((self._route_id, dir_int, from_ord, to_ord, day_type, hour_slot))


def build_route_feature_metadata(
    reference: Mapping[str, Any],
    route_codes: Sequence[str],
    baseline_rows: Iterable[Mapping[str, Any]],
    baseline_codes: Sequence[str] | None = None,
) -> Dict[str, Any]:
    """Assemble serializable broadcast payload for Spark feature extraction executors."""
    code_to_id = {str(v): int(k) for k, v in reference["routes"].items()}
    route_idx_by_code = {rc: i for i, rc in enumerate(sorted(route_codes if baseline_codes is None else baseline_codes))}

    shapes_by_code: Dict[str, Dict[str, list]] = defaultdict(lambda: {"go": [], "re": []})
    for rid_str, dirs in reference["shapes"].items():
        rc = reference["routes"].get(str(rid_str))
        if rc not in route_codes:
            continue
        for d_str, pts in dirs.items():
            shapes_by_code[rc][str(d_str)] = [(int(p[0]), float(p[1]), float(p[2]), float(p[3])) for p in pts]

    stations_by_code: Dict[str, Dict[str, list]] = defaultdict(lambda: {"go": [], "re": []})
    for st in reference["stations"]:
        rc = str(st.get("route_code") or reference["routes"].get(str(st["route_id"]), ""))
        if rc not in route_codes:
            continue
        stations_by_code[rc][str(st["direction"])].append(
            (int(st["station_order"]), int(st["station_id"]), str(st["station_name"]), float(st["cum_distance_m"]))
        )
    for rc_dirs in stations_by_code.values():
        for d_str in rc_dirs:
            rc_dirs[d_str].sort(key=lambda item: item[0])

    baseline_by_code: Dict[str, list] = defaultdict(list)
    for row in baseline_rows:
        rc = str(row["route_code"]).strip()
        if rc in route_codes:
            baseline_by_code[rc].append(dict(row))

    if set(route_codes).difference(route_idx_by_code):
        raise ValueError("requested routes missing from published baseline")
    return {
        "code_to_id": code_to_id,
        "route_idx_by_code": route_idx_by_code,
        "shapes_by_code": dict(shapes_by_code),
        "stations_by_code": dict(stations_by_code),
        "baseline_by_code": dict(baseline_by_code),
    }


def _baseline_cutoff_epoch(fit_end_date: str) -> float:
    d = datetime.fromisoformat(fit_end_date).replace(tzinfo=TZ_HANOI)
    return d.timestamp() + 86400.0


def extract_route_causal_features_partition(
    route_code: str,
    silver_rows: Iterable[Mapping[str, Any]],
    incident_intervals_by_dir: Mapping[int, Sequence[Tuple[float, float, float, float, float]]],
    meta: Mapping[str, Any],
    *,
    fit_end_date: str,
    validation_epoch: float,
    test_epoch: float,
    cadence_sec: float,
) -> List[Tuple[Any, ...]]:
    return list(compute_route_features(
        route_code, silver_rows, incident_intervals_by_dir, meta, fit_end_date=fit_end_date,
        validation_epoch=validation_epoch, test_epoch=test_epoch, cadence_sec=cadence_sec,
    ))


def compute_route_features_table(
    route_code: str,
    silver_table: Any,
    incident_intervals_by_dir: Mapping[int, Sequence[Tuple[float, float, float, float, float]]],
    meta: Mapping[str, Any],
    *,
    fit_end_date: str,
    validation_epoch: float,
    test_epoch: float,
    cadence_sec: float,
    record_engine=None,
) -> Optional[Tuple[Any, Dict[str, int]]]:
    """Columnar C++17 -> PyArrow path for Gold causal features (returns None if native unavailable)."""
    if not is_native_available():
        return None
    import pyarrow as pa
    import pyarrow.compute as pc

    route_id = meta["code_to_id"].get(route_code)
    route_idx = meta["route_idx_by_code"].get(route_code)
    if route_id is None or route_idx is None:
        return None

    lookup = RouteReferenceLookup(
        route_code=route_code,
        route_id=route_id,
        route_idx=route_idx,
        shapes_by_dir=meta["shapes_by_code"].get(route_code, {}),
        stations_by_dir=meta["stations_by_code"].get(route_code, {}),
        baseline_rows=meta["baseline_by_code"].get(route_code, ()),
    )
    from .schema import CAUSAL

    causal_schema = pa.schema([pa.field(name, kind, nullable) for name, kind, nullable in CAUSAL])
    if silver_table is None or silver_table.num_rows == 0:
        if record_engine:
            record_engine("cpp_native")
        return pa.Table.from_arrays([pa.array([], type=f.type) for f in causal_schema], schema=causal_schema), {}

    dir_col = silver_table["direction"]
    valid_mask = pc.and_(
        pc.is_in(dir_col, value_set=pa.array(["go", "re"], type=pa.string())),
        pc.is_valid(silver_table["device_epoch_s"]),
    )
    for col_name in ("s_bus_m", "vehicle_id", "lat", "lon"):
        valid_mask = pc.and_(valid_mask, pc.is_valid(silver_table[col_name]))
    filtered = silver_table.filter(valid_mask)
    if filtered.num_rows == 0:
        if record_engine:
            record_engine("cpp_native")
        return pa.Table.from_arrays([pa.array([], type=f.type) for f in causal_schema], schema=causal_schema), {}

    cutoff_ep = _baseline_cutoff_epoch(fit_end_date)
    stamp_arr = filtered["device_epoch_s"].to_numpy(zero_copy_only=False).astype(np.float64, copy=False)
    s_bus_arr = filtered["s_bus_m"].to_numpy(zero_copy_only=False).astype(np.float64, copy=False)
    lat_arr = filtered["lat"].to_numpy(zero_copy_only=False).astype(np.float64, copy=False)
    lon_arr = filtered["lon"].to_numpy(zero_copy_only=False).astype(np.float64, copy=False)
    d_int_arr = pc.if_else(
        pc.equal(filtered["direction"], pa.scalar("re")),
        pa.scalar(1, pa.int32()),
        pa.scalar(0, pa.int32()),
    ).to_numpy(zero_copy_only=False).astype(np.int32, copy=False)

    # Match exact plate normalization: alnum uppercase or f"id:{vid}".
    plate_raw = filtered["plate"].to_pylist()
    vid_raw = filtered["vehicle_id"].to_pylist()
    norm_plates = [
        ("".join(c for c in p.upper() if c.isalnum()) if p else "") or f"id:{v}"
        for p, v in zip(plate_raw, vid_raw)
    ]
    veh_names = sorted(set(norm_plates))
    vmap = {name: idx for idx, name in enumerate(veh_names)}
    veh_idx_arr = np.fromiter((vmap[p] for p in norm_plates), dtype=np.int32, count=len(norm_plates))

    # Exact tie-break parity with Python obs_all.sort(key=(stamp, dir, plate, lat, lon, s_bus)).
    # Because veh_names is sorted lexicographically, veh_idx_arr preserves plate string order.
    order = np.lexsort((s_bus_arr, lon_arr, lat_arr, veh_idx_arr, d_int_arr, stamp_arr))
    obs_epoch = np.ascontiguousarray(stamp_arr[order], dtype=np.float64)
    obs_dir = np.ascontiguousarray(d_int_arr[order], dtype=np.int32)
    obs_veh_idx = np.ascontiguousarray(veh_idx_arr[order], dtype=np.int32)
    obs_s_bus = np.ascontiguousarray(s_bus_arr[order], dtype=np.float64)

    corridors_by_dir = {d: lookup.get_corridor_stations(route_id, ("go", "re")[d]) for d in (0, 1)}
    route_len_by_dir, bspd_by_dir, spac_by_dir = {}, {}, {}
    for d in (0, 1):
        bspd, spac, rlen = lookup.get_route_profile(route_id, ("go", "re")[d])
        bspd_by_dir[d] = bspd
        spac_by_dir[d] = spac
        route_len_by_dir[d] = rlen
    inc_sorted_map = {
        d: sorted(incident_intervals_by_dir.get(d, ()), key=lambda iv: iv[3])
        for d in (0, 1)
    }
    res = extract_route_causal_features_native(
        route_id_idx=route_idx,
        route_len_by_dir=route_len_by_dir,
        route_base_speed_by_dir=bspd_by_dir,
        route_spacing_by_dir=spac_by_dir,
        corridors_by_dir=corridors_by_dir,
        baseline_lookup=lookup,
        route_id_for_lookup=route_id,
        incidents_by_dir=inc_sorted_map,
        n_vehicles=len(veh_names),
        obs_epoch=obs_epoch,
        obs_dir=obs_dir,
        obs_veh_idx=obs_veh_idx,
        obs_s_bus=obs_s_bus,
        baseline_cutoff_epoch=cutoff_ep,
        validation_epoch=validation_epoch,
        test_epoch=test_epoch,
        cadence_sec=cadence_sec,
    )
    if res is None:
        return None
    if record_engine:
        record_engine("cpp_native")
    arrs, _ = res
    n_out = len(arrs["eta_seconds"])
    if n_out == 0:
        return pa.Table.from_arrays([pa.array([], type=f.type) for f in causal_schema], schema=causal_schema), {}

    feats = np.asarray(arrs["features"], dtype=np.float32)
    columns = [
        pa.array(feats[:, i], type=pa.float32(), from_pandas=True)
        for i in range(feats.shape[1])
    ]
    vh_arr = pa.DictionaryArray.from_arrays(
        np.asarray(arrs["veh_idx"], dtype=np.int32),
        pa.array(veh_names, type=pa.string()),
    ).cast(pa.string())
    spl_indices = np.asarray(arrs["split"], dtype=np.int32)
    spl_arr = pa.DictionaryArray.from_arrays(
        spl_indices,
        pa.array(SPLIT_NAMES, type=pa.string()),
    ).cast(pa.string())
    columns.extend([
        pa.repeat(pa.scalar(route_code, type=pa.string()), n_out),
        vh_arr,
        pa.array(np.asarray(arrs["journey"], dtype=np.int64), type=pa.int64()),
        pa.array(np.asarray(arrs["target"], dtype=np.int64), type=pa.int64()),
        spl_arr,
        pa.array(np.asarray(arrs["as_of"], dtype=np.float64), type=pa.float64()),
        pa.array(np.asarray(arrs["eta_seconds"], dtype=np.float64), type=pa.float64()),
        pa.array(np.asarray(arrs["bracket_before"], dtype=np.float64), type=pa.float64()),
        pa.array(np.asarray(arrs["bracket_after"], dtype=np.float64), type=pa.float64()),
        pa.array(np.asarray(arrs["crossing_epoch"], dtype=np.float64), type=pa.float64()),
        pa.array(np.asarray(arrs["history_seconds"], dtype=np.float64), type=pa.float64()),
    ])
    table = pa.Table.from_arrays(columns, schema=causal_schema)
    counts_raw = np.bincount(spl_indices, minlength=len(SPLIT_NAMES))
    splits = {SPLIT_NAMES[i]: int(counts_raw[i]) for i in range(len(SPLIT_NAMES)) if counts_raw[i] > 0}
    return table, splits


def compute_route_features(
    route_code: str,
    silver_rows: Iterable[Mapping[str, Any]],
    incident_intervals_by_dir: Mapping[int, Sequence[Tuple[float, float, float, float, float]]],
    meta: Mapping[str, Any],
    *,
    fit_end_date: str,
    validation_epoch: float,
    test_epoch: float,
    cadence_sec: float,
    record_engine=None,
) -> Iterable[Tuple[Any, ...]]:
    """Extract labeled 40-feature causal rows for 1 route using C++17 native kernel (or Python fallback)."""
    route_id = meta["code_to_id"].get(route_code)
    route_idx = meta["route_idx_by_code"].get(route_code)
    if route_id is None or route_idx is None:
        return

    lookup = RouteReferenceLookup(
        route_code=route_code,
        route_id=route_id,
        route_idx=route_idx,
        shapes_by_dir=meta["shapes_by_code"].get(route_code, {}),
        stations_by_dir=meta["stations_by_code"].get(route_code, {}),
        baseline_rows=meta["baseline_by_code"].get(route_code, ()),
    )

    yield from features_with_lookup(route_code, route_id, route_idx, lookup, silver_rows, incident_intervals_by_dir,
                                    fit_end_date, validation_epoch, test_epoch, cadence_sec, record_engine)


def features_with_lookup(route_code, route_id, route_idx, lookup, silver_rows, incident_intervals_by_dir,
                         fit_end_date, validation_epoch, test_epoch, cadence_sec, record_engine=None):
    cutoff_ep = _baseline_cutoff_epoch(fit_end_date)
    by_dir_raw: Dict[int, List[Tuple[float, str, float, float, float]]] = {0: [], 1: []}
    for row in silver_rows:
        d_str = row.get("direction")
        if d_str not in ("go", "re"):
            continue
        stamp = row.get("device_epoch_s")
        if stamp is None:
            stamp = row.get("device_epoch")
        s_bus = row.get("s_bus_m")
        vid = row.get("vehicle_id")
        lat = row.get("lat")
        lon = row.get("lon")
        if stamp is None or s_bus is None or vid is None or lat is None or lon is None:
            continue
        plate = "".join(c for c in (row.get("plate") or "").upper() if c.isalnum()) or f"id:{vid}"
        by_dir_raw[int(d_str == "re")].append((float(stamp), plate, float(s_bus), float(lat), float(lon)))

    if is_native_available():
        obs_all = [
            (float(stamp), 0 if d_int == 0 else 1, plate, float(s_bus), float(lat), float(lon))
            for d_int in (0, 1)
            for stamp, plate, s_bus, lat, lon in by_dir_raw[d_int]
        ]
        obs_all.sort(key=lambda item: (item[0], item[1], item[2], item[4], item[5], item[3]))
        if not obs_all:
            return
        veh_names = sorted({item[2] for item in obs_all})
        vmap = {name: idx for idx, name in enumerate(veh_names)}
        corridors_by_dir = {d: lookup.get_corridor_stations(route_id, ("go", "re")[d]) for d in (0, 1)}
        route_len_by_dir, bspd_by_dir, spac_by_dir = {}, {}, {}
        for d in (0, 1):
            bspd, spac, rlen = lookup.get_route_profile(route_id, ("go", "re")[d])
            bspd_by_dir[d] = bspd
            spac_by_dir[d] = spac
            route_len_by_dir[d] = rlen
        inc_sorted_map = {
            d: sorted(incident_intervals_by_dir.get(d, ()), key=lambda iv: iv[3])
            for d in (0, 1)
        }
        res = extract_route_causal_features_native(
            route_id_idx=route_idx,
            route_len_by_dir=route_len_by_dir,
            route_base_speed_by_dir=bspd_by_dir,
            route_spacing_by_dir=spac_by_dir,
            corridors_by_dir=corridors_by_dir,
            baseline_lookup=lookup,
            route_id_for_lookup=route_id,
            incidents_by_dir=inc_sorted_map,
            n_vehicles=len(veh_names),
            obs_epoch=np.array([item[0] for item in obs_all], dtype=np.float64),
            obs_dir=np.array([item[1] for item in obs_all], dtype=np.int32),
            obs_veh_idx=np.array([vmap[item[2]] for item in obs_all], dtype=np.int32),
            obs_s_bus=np.array([item[3] for item in obs_all], dtype=np.float64),
            baseline_cutoff_epoch=cutoff_ep,
            validation_epoch=validation_epoch,
            test_epoch=test_epoch,
            cadence_sec=cadence_sec,
        )
        if res is not None:
            if record_engine:
                record_engine("cpp_native")
            arrs, _ = res
            n_out = len(arrs["eta_seconds"])
            feats = arrs["features"]
            vh_idx = arrs["veh_idx"]
            j_arr = arrs["journey"]
            tgt = arrs["target"]
            spl = arrs["split"]
            as_of = arrs["as_of"]
            eta = arrs["eta_seconds"]
            bb = arrs["bracket_before"]
            ba = arrs["bracket_after"]
            cr = arrs["crossing_epoch"]
            hs = arrs["history_seconds"]
            for i in range(n_out):
                f_vals = tuple(None if np.isnan(v) else float(v) for v in feats[i])
                yield (
                    f_vals
                    + (
                        route_code,
                        veh_names[int(vh_idx[i])],
                        int(j_arr[i]),
                        int(tgt[i]),
                        SPLIT_NAMES[int(spl[i])],
                        float(as_of[i]),
                        float(eta[i]),
                        float(bb[i]),
                        float(ba[i]),
                        float(cr[i]),
                        float(hs[i]),
                    )
                )
            return

    # Pure Python fallback when native shared library is unavailable
    from itertools import groupby
    from modules.eta.features.training_replay import (
        TrainingReplay,
    )

    if record_engine:
        record_engine("python")
    replay = TrainingReplay(CausalFeatures(lookup))
    obs_all: List[Observation] = []
    for dir_int in (0, 1):
        for stamp, plate, s_bus, lat, lon in by_dir_raw[dir_int]:
            obs_all.append(Observation(route_id, dir_int, plate, "busmap", stamp, stamp, lat, lon, "", s_bus_m=s_bus))
    obs_all.sort(key=lambda o: (o.epoch, o.route_id, o.direction, o.vehicle, o.lat, o.lng, o.s_bus_m))

    members: Dict[Tuple[int, int], Dict[str, float]] = defaultdict(dict)
    next_forecast: Dict[Tuple[int, int], float] = {}
    inc_ptrs: Dict[int, int] = {0: 0, 1: 0}
    active_inc: Dict[int, List[RouteIncidentInterval]] = {0: [], 1: []}
    inc_sorted = {
        d: [
            RouteIncidentInterval(iv[0], iv[1], iv[2], iv[3], iv[4])
            for iv in sorted(incident_intervals_by_dir.get(d, ()), key=lambda x: x[3])
            if iv[2] > 0.0
        ]
        for d in (0, 1)
    }

    last_time = -float("inf")
    for (now, r_id, dir_int), grp in groupby(obs_all, key=lambda o: (o.epoch, o.route_id, o.direction)):
        if now < cutoff_ep or now < last_time:
            raise ValueError("Silver partition timestamps overlap baseline fitting or arrive out of order")
        last_time = now
        key = (r_id, dir_int)
        batch = list(grp)
        active = {plate: t for plate, t in members[key].items() if now - t <= MAX_POSITION_AGE}
        active.update((row.vehicle, now) for row in batch)
        members[key] = active
        replay.snapshot(r_id, dir_int, now, batch, active, fleet_valid=True)
        if now < next_forecast.get(key, 0.0):
            continue
        next_forecast[key] = now + cadence_sec
        d_inc = inc_sorted[dir_int]
        ptr = inc_ptrs[dir_int]
        cur_active = active_inc[dir_int]
        while ptr < len(d_inc) and d_inc[ptr].crawled_epoch <= now:
            if d_inc[ptr].expires_epoch >= now:
                cur_active.append(d_inc[ptr])
            ptr += 1
        inc_ptrs[dir_int] = ptr
        if cur_active:
            cur_active = [iv for iv in cur_active if iv.expires_epoch >= now]
            active_inc[dir_int] = cur_active
        replay.engine.observe_incidents(r_id, dir_int, cur_active)
        for vehicle in sorted(active):
            replay.forecast_all(r_id, dir_int, vehicle, now)

    for row in replay.labeled(validation_epoch, test_epoch):
        f_vals = tuple(None if row["features"][f] is None else float(row["features"][f]) for f in FEATURES)
        lbl = row["label"]
        ego5 = row["speeds"].get("ego5")
        yield (
            f_vals
            + (
                route_code,
                str(row["vehicle"]),
                int(row["journey"]),
                int(row["target"]),
                str(row["split"]),
                float(row["as_of"]),
                float(row["eta_seconds"]),
                float(lbl["before_epoch"]),
                float(lbl["after_epoch"]),
                float(lbl["epoch"]),
                float(ego5["seconds"]) if ego5 else 0.0,
            )
        )


def project_window_intervals(rows, meta, start, end):
    import json

    facts, _ = project_incident_records((json.loads(row.raw_json) for row in rows), meta)
    for fact in facts:
        yield from window_interval(fact, start, end)


def project_incident_records(records, meta):
    stations = {
        route: {d: [(s[0], s[2], s[3]) for s in points] for d, points in dirs.items()}
        for route, dirs in meta["stations_by_code"].items()
    }
    return project_incidents_to_route_facts(records, meta["shapes_by_code"], stations)


def incident_fact_batches(records, meta, first_day=None, last_day=None):
    """Input is grouped by incident ID. Geometry and episodes require the entire ID."""
    from itertools import groupby
    pending = []
    for _, group in groupby(records, key=lambda r: str(r["incident_id"])):
        history = list(group)
        if first_day is not None and not any(
            first_day <= datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")).astimezone(TZ_HANOI).date().isoformat() <= last_day
            for r in history
        ):
            continue
        pending.extend(history)
        if len(pending) >= 8192:
            yield project_incident_records(pending, meta)[0]
            pending.clear()
    if pending:
        yield project_incident_records(pending, meta)[0]


def window_interval(fact, start, end):
    if fact[17] > 0 and fact[11] < end and fact[12] >= start:
        yield fact[2], (int(fact[3] == "re"), (fact[8], fact[9], fact[17], fact[11], fact[12]))


def incident_window(first_day, last_day):
    from datetime import date, timedelta
    from modules.ingestion.projection.tomtom_incident_projector import DEFAULT_TTL_SEC, MAX_BATCH_GAP_SEC
    start = _date_epoch(first_day)
    end = _date_epoch((date.fromisoformat(last_day) + timedelta(days=1)).isoformat())
    earliest = datetime.fromtimestamp(start - max(DEFAULT_TTL_SEC, MAX_BATCH_GAP_SEC), tz=TZ_HANOI)
    return earliest.date().isoformat(), start, end


def _date_epoch(day_str: str) -> float:
    from datetime import date

    d = date.fromisoformat(day_str)
    return datetime(d.year, d.month, d.day, tzinfo=TZ_HANOI).timestamp()

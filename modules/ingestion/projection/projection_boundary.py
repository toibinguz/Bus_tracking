"""Storage-independent Frenet projection boundary defined by SPEC-26 (CyclicCompressedHMM v3)."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Mapping, Sequence

from config.system_config import (
    BATCH_HMM_HORIZON_SEC,
    GPS_DRIFT_MAX_SPEED_KMPH,
    MAX_CORRIDOR_CROSS_TRACK_M,
    MAX_GPS_BACKWARD_JITTER_M,
    STALE_DELTA_T_MAX_SEC,
)

from .route_matcher import (
    CyclicCompressedHMM,
    RouteHMM,
    ShapeProjectionModel,
)


VALID_DIRECTIONS = frozenset({"go", "re"})


@dataclass(frozen=True)
class ProjectableEvent:
    event_id: str
    legacy_ping_id: int | None
    route_id: int
    route_code: str
    vehicle_id: int
    plate: str | None
    device_update_time: str
    device_epoch_s: float
    direction_hint: str
    current_station_id: int | None
    lat: float
    lon: float


@dataclass(frozen=True)
class ProjectedEvent:
    event_id: str
    legacy_ping_id: int | None
    route_code: str
    route_id: int
    vehicle_id: int
    plate: str | None
    device_update_time: str
    device_epoch_s: float
    direction: str
    lat: float
    lon: float
    s_bus_m: float
    cross_track_m: float
    derived_speed_kmh: float | None


def project_route_events(
    events: Sequence[ProjectableEvent],
    shape_by_direction: Mapping[str, list[tuple[float, float, float, float]]],
    station_direction_lookup: Mapping[tuple[int, int], str],
    precomputed_shape_models: Mapping[str, ShapeProjectionModel] | None = None,
    interior_bounds: Mapping[int, tuple[float, float]] | None = None,
) -> tuple[list[ProjectedEvent], dict[str, int]]:
    """Project one route causally using the shared CyclicCompressedHMM (v3).

    - No hard direction_runs splitting: vehicle trajectories stay continuous across cyclic trips.
    - api_dir / station_direction_lookup acts solely as a read-only readout tie-breaker.
    - Hub pings keep their raw_s/direction for station bracketing with derived_speed_kmh=None.
    """
    diagnostics: Counter[str] = Counter()
    if not events:
        return [], dict(diagnostics)

    route_ids = {event.route_id for event in events}
    route_codes = {event.route_code for event in events}
    if len(route_ids) != 1 or len(route_codes) != 1:
        raise ValueError("project_route_events accepts exactly one route_id and route_code")

    shape_models = (
        dict(precomputed_shape_models)
        if precomputed_shape_models is not None
        else {
            direction: ShapeProjectionModel.build(shape)
            for direction, shape in shape_by_direction.items()
            if shape and len(shape) >= 2
        }
    )
    sh_go = shape_models.get("go")
    sh_re = shape_models.get("re")
    if sh_go is None and sh_re is None:
        diagnostics["missing_shape"] += len(events)
        return [], dict(diagnostics)

    bounds_go = interior_bounds.get(0) if interior_bounds else None
    bounds_re = interior_bounds.get(1) if interior_bounds else None

    ordered = sorted(events, key=lambda event: (event.vehicle_id, event.device_epoch_s, event.event_id))
    by_vehicle: dict[int, list[tuple[ProjectableEvent, int | None]]] = defaultdict(list)
    timestamps: set[tuple[int, float]] = set()
    for event in ordered:
        timestamp_key = (event.vehicle_id, event.device_epoch_s)
        if timestamp_key in timestamps:
            diagnostics["duplicate_timestamp"] += 1
            continue
        timestamps.add(timestamp_key)
        station_key = (event.route_id, event.current_station_id) if event.current_station_id else None
        dir_str = station_direction_lookup.get(station_key) if station_key else None
        dir_str = dir_str or event.direction_hint
        d_hint = 0 if dir_str == "go" else (1 if dir_str == "re" else None)
        by_vehicle[event.vehicle_id].append((event, d_hint))

    output: list[ProjectedEvent] = []
    for vehicle_id in sorted(by_vehicle):
        matcher = CyclicCompressedHMM(
            sh_go,
            sh_re,
            bounds_go=bounds_go,
            bounds_re=bounds_re,
            horizon=BATCH_HMM_HORIZON_SEC,
        )
        accepted_rows: list[tuple[ProjectableEvent, str, float, float, bool]] = []
        for event, d_hint in by_vehicle[vehicle_id]:
            match = matcher.update(
                float(event.device_epoch_s),
                float(event.lat),
                float(event.lon),
                d_hint=d_hint,
            )
            if (
                not match.valid
                or match.cross_track > MAX_CORRIDOR_CROSS_TRACK_M
                or match.dir_int not in (0, 1)
            ):
                diagnostics["off_corridor_or_rejected_projection"] += 1
                continue
            dir_str = "go" if match.dir_int == 0 else "re"
            accepted_rows.append((event, dir_str, match.raw_s, match.cross_track, match.is_hub))

        for index, (event, direction, s_bus_m, cross_track_m, is_hub) in enumerate(accepted_rows):
            derived_speed_kmh = None
            if index and not is_hub:
                prev_event, prev_direction, prev_s, _, prev_is_hub = accepted_rows[index - 1]
                if not prev_is_hub:
                    delta_seconds = event.device_epoch_s - prev_event.device_epoch_s
                    delta_s = round(s_bus_m - prev_s, 1)
                    same_trip = (
                        0 < delta_seconds <= STALE_DELTA_T_MAX_SEC
                        and direction == prev_direction
                        and delta_s >= -MAX_GPS_BACKWARD_JITTER_M
                    )
                    if same_trip:
                        candidate_speed = round(max(0.0, delta_s) / delta_seconds * 3.6, 2)
                        if candidate_speed <= GPS_DRIFT_MAX_SPEED_KMPH:
                            derived_speed_kmh = candidate_speed
            output.append(
                ProjectedEvent(
                    event_id=event.event_id,
                    legacy_ping_id=event.legacy_ping_id,
                    route_code=event.route_code,
                    route_id=event.route_id,
                    vehicle_id=event.vehicle_id,
                    plate=event.plate,
                    device_update_time=event.device_update_time,
                    device_epoch_s=event.device_epoch_s,
                    direction=direction,
                    lat=event.lat,
                    lon=event.lon,
                    s_bus_m=s_bus_m,
                    cross_track_m=cross_track_m,
                    derived_speed_kmh=derived_speed_kmh,
                )
            )
    return output, dict(diagnostics)


def project_points_to_shape(vehicle_pings, shape_pts):
    """Apply causal single-shape projection to one ordered vehicle/route run."""
    if not vehicle_pings or len(shape_pts) < 2:
        return []
    matcher = RouteHMM(ShapeProjectionModel.build(shape_pts), horizon=BATCH_HMM_HORIZON_SEC)
    output = []
    previous_epoch = None
    for index, (ping_id, lat, lon, epoch) in enumerate(vehicle_pings):
        if previous_epoch is not None and epoch <= previous_epoch:
            continue
        previous_epoch = epoch
        match = matcher.update(float(epoch), float(lat), float(lon), index)
        if match is not None:
            output.append((ping_id, match.s, match.cross_track))
    return output

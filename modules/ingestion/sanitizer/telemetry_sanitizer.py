"""Module 1.1.3: Realtime Telemetry Sanitizer & Kinematic Filter.

Consumes canonical bus pings produced by modules.ingestion.crawler.bus_adapters
so upstream schema quirks (Lat/Lng swap, plate punctuation, direction omission,
invalid numbers/timestamps) are isolated at the input adapter boundary.
"""
from __future__ import annotations

from typing import Any, Mapping

from config.system_config import (
    EMA_ALPHA,
    GPS_DRIFT_MAX_SPEED_KMPH,
    GPS_DRIFT_MIN_DIST_M,
    HANOI_BBOX,
    STALE_DELTA_T_MAX_SEC,
    STALE_DELTA_T_MIN_SEC,
    TERMINAL_STATIONARY_TOL_M,
)

from ..crawler.bus_adapters import CanonicalRawBusPing, adapt_vehicle_get
from .kinematic_engine import haversine_distance


def sanitize_canonical_ping(
    ping: CanonicalRawBusPing,
    target_route_ids: set[int],
    kinematic_cache: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    """Apply kinematic smoothing, drift detection, and quality tagging to a canonical ping.

    Never drops records silently and never fabricates time.time() when device timestamp is invalid.
    """
    std_lat = ping.lat
    std_lon = ping.lon
    raw_speed = ping.speed
    direction = ping.direction
    route_id = ping.route_id
    vid = ping.vehicle_id
    last_update = ping.device_update_time
    curr_epoch = ping.device_epoch_s

    in_bounds = (
        HANOI_BBOX["min_lat"] <= std_lat <= HANOI_BBOX["max_lat"]
        and HANOI_BBOX["min_lon"] <= std_lon <= HANOI_BBOX["max_lon"]
    )
    has_valid_ts = curr_epoch is not None

    calc_speed = raw_speed
    smoothed_speed = raw_speed
    is_drift_jump = False
    is_stale = False

    if in_bounds and has_valid_ts and curr_epoch is not None:
        if vid in kinematic_cache:
            prev = kinematic_cache[vid]
            delta_t = curr_epoch - prev["epoch"]
            prev_update = prev.get("last_update", "")
            if prev_update and prev_update == last_update:
                is_stale = True

            if STALE_DELTA_T_MIN_SEC <= delta_t <= STALE_DELTA_T_MAX_SEC:
                dist = haversine_distance(prev["lat"], prev["lon"], std_lat, std_lon)
                if dist < TERMINAL_STATIONARY_TOL_M:
                    calc_speed = 0.0
                    smoothed_speed = 0.0
                else:
                    v_derived = (dist / delta_t) * 3.6
                    if dist >= GPS_DRIFT_MIN_DIST_M and v_derived > GPS_DRIFT_MAX_SPEED_KMPH:
                        is_drift_jump = True
                        calc_speed = prev["smoothed_speed"]
                        smoothed_speed = prev["smoothed_speed"]
                    else:
                        calc_speed = round(v_derived, 1)
                        smoothed_speed = round(
                            EMA_ALPHA * calc_speed + (1.0 - EMA_ALPHA) * prev["smoothed_speed"],
                            1,
                        )
            elif delta_t > STALE_DELTA_T_MAX_SEC:
                calc_speed = raw_speed
                smoothed_speed = raw_speed

        if not is_drift_jump and (vid not in kinematic_cache or curr_epoch >= kinematic_cache[vid]["epoch"]):
            kinematic_cache[vid] = {
                "lat": std_lat,
                "lon": std_lon,
                "epoch": curr_epoch,
                "smoothed_speed": smoothed_speed,
                "last_update": last_update,
            }

    quality_status = "ACTIVE_VALID"
    if not has_valid_ts:
        quality_status = "INVALID_TIMESTAMP"
    elif not in_bounds:
        quality_status = "OUT_OF_BOUNDS"
    elif (direction == -1 or route_id <= 0) and smoothed_speed == 0.0:
        quality_status = "IDLE_DEPOT"
    elif route_id not in target_route_ids:
        quality_status = "REASSIGNED_ROUTE"
    elif is_drift_jump:
        quality_status = "GPS_DRIFT_JUMP"
    elif is_stale:
        quality_status = "STALE_PING"

    record = {
        "vehicle_id": vid,
        "plate": ping.plate,
        "route_id": route_id,
        "lat": round(std_lat, 6),
        "lon": round(std_lon, 6),
        "speed": smoothed_speed,
        "raw_speed": raw_speed,
        "calculated_speed": calc_speed,
        "direction": direction,
        "heading_deg": ping.heading_deg,
        "current_station_id": ping.current_station_id,
        "next_station_id": ping.next_station_id,
        "device_update_time": last_update,
        "crawled_at": ping.crawled_at,
        "quality_status": quality_status,
        "source": ping.source,
    }
    if ping.anomalies:
        record["anomalies"] = list(ping.anomalies)
    return record


def sanitize_and_validate_telemetry(
    raw: Mapping[str, Any] | None,
    vid: int,
    target_route_ids: set[int],
    kinematic_cache: dict[int, dict[str, Any]],
    crawl_time_iso: str | None = None,
) -> dict[str, Any] | None:
    """Backward-compatible wrapper adapting legacy vehicle_hn/get payloads."""
    if not raw:
        return None
    ping = adapt_vehicle_get(raw, vehicle_id_hint=vid, crawled_at=crawl_time_iso)
    if ping is None:
        return None
    return sanitize_canonical_ping(ping, target_route_ids, kinematic_cache)

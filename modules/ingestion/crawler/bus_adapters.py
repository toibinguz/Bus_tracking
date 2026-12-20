"""Canonical input normalization & pluggable source adapters for bus telemetry.

Sits between raw upstream API payloads (route_bus_gps, vehicle_hn/get, or future sources)
and downstream telemetry sanitization / storage. Isolates schema quirks such as:
- Lat/Lng swap (vehicle_hn/get swaps Lat/Lng; route_bus_gps does not)
- Plate punctuation ("29B-209.54" vs "29B20954")
- Direction encoding (query param override when payload omits direction)
- Safe numeric & timestamp coercion (never fabricates time.time() on missing timestamps)

Never silently drops valid vehicles based on tight city bounding boxes; HANOI_BBOX is
used solely as a non-destructive swap detector.
"""
from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping, Optional

from config.system_config import HANOI_BBOX, TZ_HANOI, get_hanoi_time

logger = logging.getLogger(__name__)

_PLATE_CLEAN_RE = re.compile(r"[^A-Z0-9]")


@dataclass(frozen=True)
class CanonicalRawBusPing:
    """Source-independent raw bus telemetry record consumed by sanitizer & engine."""

    source: str
    vehicle_id: int
    route_id: int
    plate: str
    lat: float
    lon: float
    speed: float
    heading_deg: float
    direction: int  # 0 = go, 1 = re, -1 = unknown/unassigned
    current_station_id: int
    next_station_id: int
    device_update_time: str  # empty string when missing/invalid
    device_epoch_s: float | None  # None when missing/invalid (never faked with time.time())
    crawled_at: str
    anomalies: tuple[str, ...] = ()


def normalize_plate(raw_plate: Any) -> str:
    """Canonicalize Vietnamese bus license plate to uppercase alphanumeric (e.g. '29B20954')."""
    if raw_plate is None:
        return ""
    return _PLATE_CLEAN_RE.sub("", str(raw_plate).upper())


def safe_int(value: Any, default: int = 0) -> int:
    """Parse integer safely, rejecting bool/NaN/inf/invalid strings."""
    if value is None or isinstance(value, bool):
        return default
    try:
        if isinstance(value, float) and not math.isfinite(value):
            return default
        return int(value)
    except (ValueError, TypeError, OverflowError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    """Parse finite float safely, rejecting bool/NaN/inf/invalid strings."""
    if value is None or isinstance(value, bool):
        return default
    try:
        num = float(value)
        return num if math.isfinite(num) else default
    except (ValueError, TypeError, OverflowError):
        return default


def normalize_direction_code(value: Any, fallback: int = -1) -> int:
    """Normalize direction to canonical integer code: 0 (go), 1 (re), or -1 (unknown/depot)."""
    if value is None or isinstance(value, bool):
        return fallback
    if isinstance(value, (int, float)):
        code = safe_int(value, default=fallback)
        return code if code in (0, 1, -1) else fallback
    text = str(value).strip().lower()
    if text in ("0", "go", "chieu di", "chiều đi", "outbound"):
        return 0
    if text in ("1", "re", "chieu ve", "chiều về", "return", "back"):
        return 1
    if text in ("-1", "unknown", "unassigned", "depot"):
        return -1
    return fallback


def parse_optional_iso_ts(raw_ts: Any) -> tuple[str, float | None]:
    """Parse ISO-8601 device timestamp without fabricating time.time() on error."""
    if raw_ts is None or isinstance(raw_ts, bool):
        return "", None
    text = str(raw_ts).strip()
    if not text:
        return "", None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ_HANOI)
        return text, dt.timestamp()
    except (ValueError, TypeError, OverflowError):
        return text, None


def _in_ref_bbox(lat: float, lon: float) -> bool:
    return (
        HANOI_BBOX["min_lat"] <= lat <= HANOI_BBOX["max_lat"]
        and HANOI_BBOX["min_lon"] <= lon <= HANOI_BBOX["max_lon"]
    )


def normalize_lat_lon(
    raw_lat: Any,
    raw_lon: Any,
    *,
    expect_swapped: bool = False,
    source: str = "unknown",
    vehicle_id: int = 0,
) -> tuple[float | None, float | None, tuple[str, ...]]:
    """Convert upstream Lat/Lng fields into canonical WGS84 (lat, lon) non-destructively.

    HANOI_BBOX is NOT used to discard records; it only detects unexpected coordinate swaps
    in Northern Vietnam where latitude (~21) and longitude (~105) ranges are disjoint.
    """
    if raw_lat is None or raw_lon is None or isinstance(raw_lat, bool) or isinstance(raw_lon, bool):
        return None, None, ("INVALID_COORD",)
    try:
        val_a = float(raw_lat)
        val_b = float(raw_lon)
    except (ValueError, TypeError, OverflowError):
        return None, None, ("INVALID_COORD",)
    if not (math.isfinite(val_a) and math.isfinite(val_b)):
        return None, None, ("INVALID_COORD",)

    lat, lon = (val_b, val_a) if expect_swapped else (val_a, val_b)
    anomalies: list[str] = []

    if lat == 0.0 and lon == 0.0:
        anomalies.append("ZERO_COORD")
        return lat, lon, tuple(anomalies)

    if not _in_ref_bbox(lat, lon) and _in_ref_bbox(lon, lat):
        lat, lon = lon, lat
        anomalies.append("COORD_SWAPPED_ANOMALY")
        logger.warning(
            "Detected unexpected Lat/Lng swap from source=%s vid=%s; auto-corrected to (%.6f, %.6f)",
            source,
            vehicle_id,
            lat,
            lon,
        )
    elif not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        anomalies.append("INVALID_WGS84_RANGE")

    return lat, lon, tuple(anomalies)


def adapt_route_bus_gps(
    raw: Mapping[str, Any],
    *,
    route_id_hint: int | None = None,
    direction_hint: int | None = None,
    vehicle_id_hint: int | None = None,
    crawled_at: str | None = None,
) -> CanonicalRawBusPing | None:
    """Adapt one item from BusMap route_bus_gps (Lat/Lng NOT swapped, omits direction)."""
    if not isinstance(raw, Mapping):
        return None
    vid = safe_int(raw.get("Id") if raw.get("Id") is not None else raw.get("id"), default=vehicle_id_hint or 0)
    if vid <= 0:
        return None

    lat, lon, coord_anomalies = normalize_lat_lon(
        raw.get("Lat"),
        raw.get("Lng"),
        expect_swapped=False,
        source="route_bus_gps",
        vehicle_id=vid,
    )
    if lat is None or lon is None:
        return None

    anomalies = list(coord_anomalies)
    raw_dir = raw.get("direction")
    direction = normalize_direction_code(
        raw_dir if raw_dir is not None else direction_hint,
        fallback=-1,
    )
    raw_route = raw.get("RouteId") if raw.get("RouteId") is not None else raw.get("routeId")
    route_id = safe_int(raw_route, default=route_id_hint or 0)
    if route_id_hint is not None and route_id > 0 and route_id != route_id_hint:
        anomalies.append("ROUTE_ID_MISMATCH")

    ts_str, ts_epoch = parse_optional_iso_ts(raw.get("lastUpdateTime"))
    if ts_epoch is None:
        anomalies.append("INVALID_TIMESTAMP")

    crawl_iso = str(raw.get("_crawled_at") or crawled_at or get_hanoi_time().isoformat())
    return CanonicalRawBusPing(
        source="route_bus_gps",
        vehicle_id=vid,
        route_id=route_id,
        plate=normalize_plate(raw.get("VehicleNumber") or raw.get("title")),
        lat=lat,
        lon=lon,
        speed=safe_float(raw.get("Speed"), default=0.0),
        heading_deg=safe_float(raw.get("Deg"), default=0.0),
        direction=direction,
        current_station_id=safe_int(raw.get("currentStationId"), default=0),
        next_station_id=safe_int(raw.get("nextStationId"), default=0),
        device_update_time=ts_str,
        device_epoch_s=ts_epoch,
        crawled_at=crawl_iso,
        anomalies=tuple(anomalies),
    )


def adapt_vehicle_get(
    raw: Mapping[str, Any],
    *,
    route_id_hint: int | None = None,
    direction_hint: int | None = None,
    vehicle_id_hint: int | None = None,
    crawled_at: str | None = None,
) -> CanonicalRawBusPing | None:
    """Adapt one item from BusMap vehicle_hn/get (Lat/Lng SWAPPED, includes direction, omits Id)."""
    if not isinstance(raw, Mapping):
        return None
    vid = safe_int(
        vehicle_id_hint if (vehicle_id_hint is not None and vehicle_id_hint > 0) else (raw.get("Id") or raw.get("id")),
        default=0,
    )
    if vid <= 0:
        return None

    lat, lon, coord_anomalies = normalize_lat_lon(
        raw.get("Lat"),
        raw.get("Lng"),
        expect_swapped=True,
        source="vehicle_get",
        vehicle_id=vid,
    )
    if lat is None or lon is None:
        return None

    anomalies = list(coord_anomalies)
    raw_dir = raw.get("direction")
    direction = normalize_direction_code(
        raw_dir if raw_dir is not None else direction_hint,
        fallback=-1,
    )
    route_id = safe_int(raw.get("RouteId") if raw.get("RouteId") is not None else raw.get("routeId"), default=route_id_hint or 0)
    ts_str, ts_epoch = parse_optional_iso_ts(raw.get("lastUpdateTime"))
    if ts_epoch is None:
        anomalies.append("INVALID_TIMESTAMP")

    crawl_iso = str(raw.get("_crawled_at") or crawled_at or get_hanoi_time().isoformat())
    return CanonicalRawBusPing(
        source="vehicle_get",
        vehicle_id=vid,
        route_id=route_id,
        plate=normalize_plate(raw.get("VehicleNumber") or raw.get("title")),
        lat=lat,
        lon=lon,
        speed=safe_float(raw.get("Speed"), default=0.0),
        heading_deg=safe_float(raw.get("Deg"), default=0.0),
        direction=direction,
        current_station_id=safe_int(raw.get("currentStationId"), default=0),
        next_station_id=safe_int(raw.get("nextStationId"), default=0),
        device_update_time=ts_str,
        device_epoch_s=ts_epoch,
        crawled_at=crawl_iso,
        anomalies=tuple(anomalies),
    )


AdapterFn = Callable[..., Optional[CanonicalRawBusPing]]

ADAPTER_REGISTRY: dict[str, AdapterFn] = {
    "route_bus_gps": adapt_route_bus_gps,
    "vehicle_get": adapt_vehicle_get,
}


def adapt_bus_payload(source: str, raw: Mapping[str, Any], **hints: Any) -> CanonicalRawBusPing | None:
    """Dispatch raw upstream record through the registered canonical adapter."""
    adapter = ADAPTER_REGISTRY.get(source)
    if adapter is None:
        raise ValueError(f"Unknown bus telemetry source adapter: {source!r}")
    return adapter(raw, **hints)

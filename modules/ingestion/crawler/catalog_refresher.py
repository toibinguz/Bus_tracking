"""BusMap route_bus_gps client (strict SSL, typed status) and non-destructive fleet health check."""
from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from config.system_config import (  # noqa: E402
    BUS_MICRO_BATCH_SIZE,
    CATALOG_STALE_HOURS,
    CONFIG_FILE,
    DAILY_HEALTH_FILE,
    HTTP_MAX_RESPONSE_BYTES,
    ROUTE_REQUEST_TIMEOUT_SEC,
    get_busmap_device_id,
    get_hanoi_time,
)
from modules.ingestion.crawler.catalog_manager import (  # noqa: E402
    load_cluster_config,
    save_cluster_config,
)
from modules.ingestion.crawler.http_utils import atomic_write_json, build_ssl_context  # noqa: E402
from modules.ingestion.crawler.socket_client import fetch_single_bus_raw  # noqa: E402

BUSMAP_SALT = ":Bus2019M@p_"
_SSL_CONTEXT = build_ssl_context(prefer_certifi=False)


def _get_live_route_headers() -> dict[str, str]:
    """Build dynamic epoch & MD5 proof headers matching BusMap Android client."""
    epoch_ms = str(int(time.time() * 1000))
    proof_hash = hashlib.md5(f"{epoch_ms}{BUSMAP_SALT}".encode("utf-8")).hexdigest()
    return {
        "package-name": "com.t7.busmaphn",
        "client-version": "android|20600",
        "device-id": get_busmap_device_id(),
        "language": "vi",
        "User-Agent": "okhttp/4.9.2",
        "epoch": epoch_ms,
        "proof": proof_hash,
    }


def fetch_route_buses_live_detail(
    route_id: int,
    direction: int = 0,
    timeout: float = ROUTE_REQUEST_TIMEOUT_SEC,
    retry_on_timeout: bool = True,
) -> tuple[list[dict[str, Any]], int | None, str | None]:
    """Query BusMap route_bus_gps for one route & direction.

    direction: 0 (go / outbound) or 1 (re / inbound) — verified 100% against reference stations.
    Retries once on transient TimeoutError/URLError (never retries HTTP 4xx/5xx/429).
    Returns (items, http_status, error_message) to distinguish empty routes from HTTP/network errors.
    """
    url = (
        "https://api.busmap.city/v2/public/busmap/route_bus_gps"
        f"?regionCode=hn&routeId={route_id}&direction={direction}"
    )
    from .upstream_capture import capture

    max_attempts = 2 if retry_on_timeout else 1
    for attempt in range(1, max_attempts + 1):
        req = urllib.request.Request(url, headers=_get_live_route_headers(), method="GET")
        sent_at = datetime.now().astimezone().isoformat()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CONTEXT) as resp:
                status = int(getattr(resp, "status", resp.getcode()))
                data = resp.read(HTTP_MAX_RESPONSE_BYTES + 1)
                if len(data) > HTTP_MAX_RESPONSE_BYTES:
                    return [], status, "response_exceeded_max_bytes"
                capture(
                    "busmap",
                    dict(route_id=route_id, direction=direction, endpoint="route_bus_gps"),
                    data,
                    status,
                    dict(resp.headers),
                    sent_at=sent_at,
                )
                if not (200 <= status < 300):
                    return [], status, f"HTTP {status}"
                if not data:
                    return [], status, None
                parsed = json.loads(data.decode("utf-8"))
                if not isinstance(parsed, list):
                    return [], status, "unexpected_payload_type"
                return parsed, status, None
        except urllib.error.HTTPError as exc:
            err_msg = f"HTTPError: HTTP Error {exc.code}: {exc.reason}"
            try:
                body = exc.read()
            except Exception:
                body = b""
            capture(
                "busmap",
                dict(route_id=route_id, direction=direction, endpoint="route_bus_gps"),
                body,
                exc.code,
                dict(exc.headers),
                error="HTTPError",
                sent_at=sent_at,
            )
            print(f"      [!] route_bus_gps error route={route_id} dir={direction}: {err_msg}", flush=True)
            return [], exc.code, err_msg
        except (TimeoutError, urllib.error.URLError) as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            capture(
                "busmap",
                dict(route_id=route_id, direction=direction, endpoint="route_bus_gps"),
                error=err_msg,
                sent_at=sent_at,
            )
            if attempt < max_attempts:
                time.sleep(0.25)
                continue
            print(f"      [!] route_bus_gps error route={route_id} dir={direction}: {err_msg}", flush=True)
            return [], None, err_msg
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            capture(
                "busmap",
                dict(route_id=route_id, direction=direction, endpoint="route_bus_gps"),
                error=err_msg,
                sent_at=sent_at,
            )
            print(f"      [!] route_bus_gps error route={route_id} dir={direction}: {err_msg}", flush=True)
            return [], None, err_msg
    return [], None, "unreachable"


def fetch_route_buses_live_status(
    route_id: int,
    direction: int = 0,
) -> tuple[list[dict[str, Any]], str | None]:
    """Backward-compatible wrapper returning (items, error_message) for live_feed.py."""
    items, _, err_msg = fetch_route_buses_live_detail(route_id=route_id, direction=direction)
    return items, err_msg


def fetch_route_buses_live(route_id: int, direction: int = 0) -> list[dict[str, Any]]:
    """Query live buses for a route & direction (0=go, 1=re)."""
    items, _ = fetch_route_buses_live_status(route_id=route_id, direction=direction)
    return items


def _parse_hours_since_update(raw: dict[str, Any]) -> float | None:
    ts = raw.get("lastUpdateTime")
    if not ts:
        return None
    try:
        dt_upd = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt_upd.tzinfo is None:
            dt_upd = dt_upd.replace(tzinfo=get_hanoi_time().tzinfo)
        return (get_hanoi_time() - dt_upd).total_seconds() / 3600.0
    except Exception:
        return None


def audit_vehicle(vid: int) -> dict[str, Any]:
    """Inspect one vehicle via vehicle_hn/get (read-only diagnostic)."""
    raw = fetch_single_bus_raw(vid)
    if not raw:
        return {"id": vid, "status": "OFFLINE", "route_id": None, "plate": ""}
    try:
        route_id = int(raw.get("RouteId") or 0)
    except (ValueError, TypeError):
        route_id = 0
    try:
        direction = int(raw.get("direction") if raw.get("direction") is not None else -1)
    except (ValueError, TypeError):
        direction = -1
    plate = str(raw.get("VehicleNumber") or "")
    age_h = _parse_hours_since_update(raw)

    if age_h is not None and age_h > CATALOG_STALE_HOURS:
        status = "STALE"
    elif route_id <= 0 or direction < 0:
        status = "DEPOT"
    else:
        status = "ACTIVE"
    return {
        "id": vid,
        "status": status,
        "route_id": route_id,
        "plate": plate,
        "age_h": age_h,
        "raw": raw,
    }


def run_daily_catalog_refresh(write_config: bool = False) -> dict[str, Any]:
    """Non-destructive fleet health check across configured routes & optional snapshot vehicles.

    Never deletes routes or vehicles from hust_cluster_config.json.
    """
    hn_time = get_hanoi_time()
    ts_str = hn_time.strftime("%Y-%m-%d %H:%M:%S")
    config = load_cluster_config(CONFIG_FILE)
    configured_vehicles = list(config.get("vehicles") or [])
    configured_routes = {r["route_no"]: int(r["route_id"]) for r in config.get("routes", [])}

    audit_results: dict[int, dict[str, Any]] = {}
    if configured_vehicles:
        with ThreadPoolExecutor(max_workers=BUS_MICRO_BATCH_SIZE) as executor:
            futures = {executor.submit(audit_vehicle, int(v["id"])): int(v["id"]) for v in configured_vehicles}
            for future, vid in futures.items():
                try:
                    audit_results[vid] = future.result(timeout=ROUTE_REQUEST_TIMEOUT_SEC)
                except Exception as exc:
                    audit_results[vid] = {"id": vid, "status": "ERROR", "error": str(exc)}

    active_count = sum(1 for r in audit_results.values() if r.get("status") == "ACTIVE")
    depot_count = sum(1 for r in audit_results.values() if r.get("status") == "DEPOT")
    stale_count = sum(1 for r in audit_results.values() if r.get("status") == "STALE")
    offline_count = sum(1 for r in audit_results.values() if r.get("status") == "OFFLINE")

    # Non-destructive discovery via route_bus_gps (reports newly seen IDs without pruning)
    seen_ids = {int(v["id"]) for v in configured_vehicles}
    discovered: list[dict[str, Any]] = []
    empty_routes: list[str] = []
    error_routes: list[str] = []
    for route_no, route_id in configured_routes.items():
        route_seen = 0
        route_err = False
        for d in (0, 1):
            live_buses, _, err_msg = fetch_route_buses_live_detail(route_id, direction=d)
            if err_msg is not None:
                route_err = True
                continue
            route_seen += len(live_buses)
            for item in live_buses:
                try:
                    f_vid = int(item.get("Id") or item.get("id") or 0)
                    f_route = int(item.get("RouteId") or item.get("routeId") or 0)
                    f_plate = str(item.get("VehicleNumber") or item.get("title") or "")
                    if f_vid > 0 and f_route == route_id and f_vid not in seen_ids:
                        discovered.append({"id": f_vid, "title": f_plate, "routeId": f_route})
                        seen_ids.add(f_vid)
                except Exception:
                    continue
            time.sleep(0.05)
        if route_err and route_seen == 0:
            error_routes.append(route_no)
        elif route_seen == 0:
            empty_routes.append(route_no)

    if write_config:
        # Keep every existing vehicle intact; only update reassigned routeId and append new ones.
        merged: list[dict[str, Any]] = []
        for v in configured_vehicles:
            vid = int(v["id"])
            res = audit_results.get(vid, {})
            actual_route = res.get("route_id")
            if actual_route and actual_route > 0 and actual_route != v.get("routeId"):
                merged.append({**v, "routeId": actual_route})
            else:
                merged.append(v)
        merged.extend(discovered)
        updated = dict(config)
        updated["vehicles"] = merged
        updated["total_vehicles"] = len(merged)
        updated["last_catalog_refresh"] = ts_str
        save_cluster_config(updated, CONFIG_FILE)

    health_report = {
        "timestamp": ts_str,
        "routes_total": len(configured_routes),
        "empty_routes": empty_routes,
        "error_routes": error_routes,
        "snapshot_vehicles": len(configured_vehicles),
        "active_rolling": active_count,
        "depot_idle": depot_count,
        "stale_frozen": stale_count,
        "offline": offline_count,
        "newly_discovered_count": len(discovered),
        "pruned_zombies_count": 0,
    }
    atomic_write_json(DAILY_HEALTH_FILE, health_report, indent=2)
    print(
        f"[{ts_str}] Health check done: {len(configured_routes) - len(empty_routes)}/{len(configured_routes)} "
        f"routes active, {len(discovered)} newly seen vehicles, 0 pruned.",
        flush=True,
    )
    return health_report


def main() -> None:
    write_cfg = "--write-config" in sys.argv
    run_daily_catalog_refresh(write_config=write_cfg)


if __name__ == "__main__":
    main()

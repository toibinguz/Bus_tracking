"""TomTom Incident Details API client, strict SSL, honest quota ledger, and HF reconcile."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from config.system_config import (
    HTTP_MAX_RESPONSE_BYTES,
    HUST_CORRIDOR_BBOX,
    MAX_TOMTOM_INCIDENT_DAILY,
    MAX_TOMTOM_INCIDENT_MONTHLY,
    TOMTOM_QUOTA_FILE,
    get_hanoi_time,
)

from .http_utils import atomic_write_json, build_ssl_context

_SSL_CONTEXT = build_ssl_context(prefer_certifi=True)
TOMTOM_CIRCUIT_OPEN = False


def fetch_tomtom_incidents_status(
    api_key: str,
    bbox: str = HUST_CORRIDOR_BBOX,
) -> tuple[list[dict[str, Any]], int | None, str | None]:
    """Query TomTom Incident Details and return (raw_incidents, http_status, error_message)."""
    global TOMTOM_CIRCUIT_OPEN
    if TOMTOM_CIRCUIT_OPEN:
        return [], None, "circuit_open"
    if not api_key:
        return [], None, "missing_api_key"
    raw_url = (
        f"https://api.tomtom.com/traffic/services/5/incidentDetails?key={api_key}"
        f"&bbox={bbox}&language=en-GB"
        "&fields={incidents{type,geometry{type,coordinates},"
        "properties{id,iconCategory,magnitudeOfDelay,delay,length,events{description}}}}"
    )
    url = urllib.parse.quote(raw_url, safe=":/?=&")
    req = urllib.request.Request(url, headers={"User-Agent": "HUSTBusCrawler/2.0"})
    try:
        with urllib.request.urlopen(req, context=_SSL_CONTEXT, timeout=8) as resp:
            status = getattr(resp, "status", resp.getcode())
            raw_bytes = resp.read(HTTP_MAX_RESPONSE_BYTES + 1)
            if len(raw_bytes) > HTTP_MAX_RESPONSE_BYTES:
                return [], int(status), "response_exceeded_max_bytes"
            data = json.loads(raw_bytes.decode("utf-8"))
            items = data.get("incidents", [])
            return (items if isinstance(items, list) else []), int(status), None
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            TOMTOM_CIRCUIT_OPEN = True
            print(
                f"[CIRCUIT BREAKER] TomTom returned HTTP {exc.code}; opening circuit breaker.",
                flush=True,
            )
        return [], exc.code, f"HTTPError {exc.code}"
    except Exception as exc:
        return [], None, f"{type(exc).__name__}: {exc}"


def fetch_tomtom_incidents(api_key: str, bbox: str = HUST_CORRIDOR_BBOX) -> list[dict[str, Any]]:
    """Backward-compatible wrapper returning raw TomTom incidents list."""
    items, _, _ = fetch_tomtom_incidents_status(api_key, bbox=bbox)
    return items


def shape_tomtom_incidents(cur_hn_time: Any, raw_incidents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert raw TomTom API incident payloads into Bronze incident records."""
    records: list[dict[str, Any]] = []
    ts_iso = cur_hn_time.isoformat()
    for inc in raw_incidents:
        if not isinstance(inc, dict):
            continue
        props = inc.get("properties") or {}
        geom = inc.get("geometry") or {}
        events = props.get("events") or []
        desc = events[0].get("description", "") if events and isinstance(events[0], dict) else ""
        records.append(
            {
                "timestamp": ts_iso,
                "incident_id": props.get("id", ""),
                "icon_category": props.get("iconCategory", 0),
                "magnitude_of_delay": props.get("magnitudeOfDelay", 0),
                "delay_seconds": props.get("delay", 0),
                "length_meters": round(props.get("length", 0) or 0, 2),
                "description": desc,
                "geometry_type": geom.get("type", "LineString"),
                "coordinates": geom.get("coordinates", []),
            }
        )
    return records


def execute_tomtom_incident_poll_status(
    cur_hn_time: Any,
    api_key: str,
    bbox: str = HUST_CORRIDOR_BBOX,
) -> tuple[list[dict[str, Any]], int | None, str | None]:
    """Poll TomTom Incident Details and return (shaped_records, http_status, error_message)."""
    raw_incidents, status, err = fetch_tomtom_incidents_status(api_key, bbox=bbox)
    if err is not None:
        return [], status, err
    return shape_tomtom_incidents(cur_hn_time, raw_incidents), status, None


def execute_tomtom_incident_poll(
    cur_hn_time: Any,
    api_key: str,
    bbox: str = HUST_CORRIDOR_BBOX,
) -> list[dict[str, Any]]:
    """Backward-compatible wrapper returning shaped incident records."""
    records, _, _ = execute_tomtom_incident_poll_status(cur_hn_time, api_key, bbox=bbox)
    return records


def load_tomtom_quota_state(reconcile_remote: bool = True) -> dict[str, int]:
    """Load TomTom daily/monthly quota usage and reconcile with HF ledger using max."""
    hn_time = get_hanoi_time()
    today_str = hn_time.strftime("%Y-%m-%d")
    current_month_str = hn_time.strftime("%Y-%m")
    incident_today = 0
    incident_month = 0

    if os.path.exists(TOMTOM_QUOTA_FILE):
        try:
            with open(TOMTOM_QUOTA_FILE, "r", encoding="utf-8") as handle:
                state = json.load(handle)
            if state.get("month") == current_month_str:
                incident_month = max(incident_month, int(state.get("incident_used_month", 0) or 0))
            if state.get("date") == today_str:
                incident_today = max(incident_today, int(state.get("incident_used_today", 0) or 0))
        except Exception:
            pass

    local_today = incident_today
    local_month = incident_month
    if reconcile_remote:
        try:
            from .hf_lake_sync import fetch_hf_tomtom_quota_state

            remote_state = fetch_hf_tomtom_quota_state()
            if isinstance(remote_state, dict):
                if remote_state.get("month") == current_month_str:
                    incident_month = max(
                        incident_month,
                        int(remote_state.get("incident_used_month", 0) or 0),
                    )
                if remote_state.get("date") == today_str:
                    incident_today = max(
                        incident_today,
                        int(remote_state.get("incident_used_today", 0) or 0),
                    )
        except Exception:
            pass

    merged = {
        "incident_today": incident_today,
        "incident_month": incident_month,
    }
    if reconcile_remote and (incident_today > local_today or incident_month > local_month):
        try:
            save_tomtom_quota_state(merged)
        except Exception:
            pass
    return merged


def save_tomtom_quota_state(quota_state: dict[str, int]) -> None:
    """Atomically persist TomTom daily/monthly quota usage."""
    hn_time = get_hanoi_time()
    today_str = hn_time.strftime("%Y-%m-%d")
    current_month_str = hn_time.strftime("%Y-%m")
    state = {
        "date": today_str,
        "month": current_month_str,
        "incident_daily_budget": MAX_TOMTOM_INCIDENT_DAILY,
        "incident_monthly_limit": MAX_TOMTOM_INCIDENT_MONTHLY,
        "incident_used_today": int(quota_state.get("incident_today", 0)),
        "incident_used_month": int(quota_state.get("incident_month", 0)),
        "incident_remaining_today": max(0, MAX_TOMTOM_INCIDENT_DAILY - int(quota_state.get("incident_today", 0))),
        "incident_remaining_month": max(0, MAX_TOMTOM_INCIDENT_MONTHLY - int(quota_state.get("incident_month", 0))),
        "last_updated": hn_time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    atomic_write_json(TOMTOM_QUOTA_FILE, state, indent=2)


def render_tomtom_cli_bar(
    quota_state: dict[str, int],
    next_poll_seconds: float,
    is_congested: bool = False,
    circuit_open: bool = False,
) -> str:
    """Render concise CLI status line for TomTom incident polling."""
    countdown_str = (
        f"{int(next_poll_seconds // 60):02d}:{int(next_poll_seconds % 60):02d}s"
        if next_poll_seconds > 0
        else "Sẵn sàng"
    )
    status_tag = (
        "CIRCUIT OPEN"
        if circuit_open
        else ("ÙN TẮC" if is_congested else "BÌNH THƯỜNG")
    )
    return (
        f"TomTom [{status_tag}]: Incidents {quota_state['incident_today']}/{MAX_TOMTOM_INCIDENT_DAILY} "
        f"(Tháng: {quota_state['incident_month']}/{MAX_TOMTOM_INCIDENT_MONTHLY}) | "
        f"Đợt tới: {countdown_str}"
    )

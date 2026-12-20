"""Unified stdlib crawler engine shared by Cloud CI and Local/Termux runners.

Consumes canonical bus pings produced by bus_adapters so polling, deduplication,
signature-failure detection, TomTom scheduling, and JSONL output share one SSOT.
"""
from __future__ import annotations

import json
import os
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping

from config.system_config import (
    BUS_CRAWLER_SOURCE,
    BUS_MICRO_BATCH_DELAY_SEC,
    BUS_MICRO_BATCH_SIZE,
    MAX_TOMTOM_INCIDENT_DAILY,
    MAX_TOMTOM_INCIDENT_MONTHLY,
    ROUTE_POLL_DELAY_SEC,
    ROUTE_POLL_WORKERS,
    ROUTE_REQUEST_TIMEOUT_SEC,
    SIGNATURE_PROBE_MAX_STALE_SEC,
    SILENT_EMPTY_MIN_OK_RATE,
    SOCKET_RETRY_TIMEOUT_SEC,
    SOCKET_TIMEOUT_SEC,
    TOMTOM_INCIDENT_INTERVAL_SEC,
    get_hanoi_time,
)

from ..sanitizer.telemetry_sanitizer import sanitize_canonical_ping
from .bus_adapters import CanonicalRawBusPing, adapt_bus_payload, parse_optional_iso_ts
from .catalog_refresher import fetch_route_buses_live_detail
from .hf_lake_sync import push_latest_incidents_to_hf
from . import incident_client
from .socket_client import fetch_single_bus_raw_status

DEFAULT_DIRECTIONS = (0, 1)


@dataclass
class RoundResult:
    """Structured telemetry result for a single polling round."""

    source: str
    records: list[dict[str, Any]] = field(default_factory=list)
    total_requests: int = 0
    ok_http_200: int = 0
    error_count: int = 0
    http_429_count: int = 0
    active_routes: int = 0
    total_routes: int = 0
    empty_route_ids: list[int] = field(default_factory=list)
    dedup_dropped: int = 0
    anomaly_counts: dict[str, int] = field(default_factory=dict)
    quality_counts: dict[str, int] = field(default_factory=dict)
    elapsed_s: float = 0.0
    fatal_reason: str | None = None  # SUSPECTED_SIGNATURE_FAILURE | UPSTREAM_OUTAGE


def dedup_canonical_pings(pings: Iterable[CanonicalRawBusPing]) -> tuple[list[CanonicalRawBusPing], int]:
    """Keep one ping per vehicle_id within a round, preferring freshest device timestamp."""
    best: dict[int, CanonicalRawBusPing] = {}
    dropped = 0
    for ping in pings:
        prev = best.get(ping.vehicle_id)
        if prev is None:
            best[ping.vehicle_id] = ping
            continue
        dropped += 1
        ping_key = (
            ping.device_epoch_s if ping.device_epoch_s is not None else float("-inf"),
            ping.direction,
            ping.route_id,
            ping.current_station_id,
        )
        prev_key = (
            prev.device_epoch_s if prev.device_epoch_s is not None else float("-inf"),
            prev.direction,
            prev.route_id,
            prev.current_station_id,
        )
        if ping_key > prev_key:
            best[ping.vehicle_id] = ping
    return list(best.values()), dropped


def diagnose_silent_empty(
    probe_vehicle_id: int | None,
    *,
    probe_fn: Callable[[int], tuple[dict[str, Any] | None, int | None, str | None]] = fetch_single_bus_raw_status,
    now_epoch: float | None = None,
) -> str:
    """Distinguish silent route_bus_gps signature failure (HTTP 200 []) from real upstream outage."""
    if not probe_vehicle_id or probe_vehicle_id <= 0:
        return "UPSTREAM_OUTAGE"
    item, status, err = probe_fn(probe_vehicle_id)
    if err is not None or status is None or not (200 <= status < 300) or not item:
        return "UPSTREAM_OUTAGE"
    _, ts_epoch = parse_optional_iso_ts(item.get("lastUpdateTime"))
    if ts_epoch is None:
        return "UPSTREAM_OUTAGE"
    ref_now = time.time() if now_epoch is None else now_epoch
    if (ref_now - ts_epoch) <= SIGNATURE_PROBE_MAX_STALE_SEC:
        return "SUSPECTED_SIGNATURE_FAILURE"
    return "UPSTREAM_OUTAGE"


def get_probe_vehicle_id(config: Mapping[str, Any]) -> int | None:
    """Pick one deterministic vehicle ID from config snapshot solely for outage diagnostics."""
    for entry in config.get("vehicles") or ():
        if isinstance(entry, Mapping):
            try:
                vid = int(entry.get("id") or 0)
                if vid > 0:
                    return vid
            except (ValueError, TypeError):
                continue
    return None


def poll_bus_round(
    *,
    route_ids: list[int],
    target_route_ids: set[int],
    kinematic_cache: dict[int, dict[str, Any]],
    executor: ThreadPoolExecutor,
    source: str = BUS_CRAWLER_SOURCE,
    vehicle_ids: list[int] | None = None,
    probe_vehicle_id: int | None = None,
    check_silent_empty: bool = True,
    delay_sec: float | None = None,
    route_fetcher: Callable[..., tuple[list[dict[str, Any]], int | None, str | None]] = fetch_route_buses_live_detail,
    vehicle_fetcher: Callable[[int], tuple[dict[str, Any] | None, int | None, str | None]] = fetch_single_bus_raw_status,
    probe_fn: Callable[[int], tuple[dict[str, Any] | None, int | None, str | None]] = fetch_single_bus_raw_status,
) -> RoundResult:
    """Run one complete polling round using the configured canonical adapter source."""
    t0 = time.perf_counter()
    res = RoundResult(source=source, total_routes=len(route_ids))
    raw_pings: list[CanonicalRawBusPing] = []

    if source == "route_bus_gps":
        tasks = [(rid, d) for rid in route_ids for d in DEFAULT_DIRECTIONS]
        res.total_requests = len(tasks)
        pause = ROUTE_POLL_DELAY_SEC if delay_sec is None else delay_sec
        seen_per_route: dict[int, int] = {rid: 0 for rid in route_ids}
        # Allow headroom for 1-shot retry inside fetch_route_buses_live_detail.
        req_timeout = ROUTE_REQUEST_TIMEOUT_SEC * 2.0 + 2.0
        task_iter = iter(tasks)
        in_flight: dict[Any, tuple[int, int]] = {}

        def _submit_next() -> bool:
            try:
                rid, d = next(task_iter)
            except StopIteration:
                return False
            in_flight[executor.submit(route_fetcher, rid, d)] = (rid, d)
            return True

        for _ in range(min(ROUTE_POLL_WORKERS, len(tasks))):
            _submit_next()

        # Rolling concurrency: keep up to ROUTE_POLL_WORKERS in flight without chunk barriers.
        while in_flight:
            done, _ = wait(
                in_flight.keys(),
                timeout=req_timeout,
                return_when=FIRST_COMPLETED,
            )
            if not done:
                # All remaining futures exceeded wait timeout.
                for fut in list(in_flight.keys()):
                    in_flight.pop(fut, None)
                    res.error_count += 1
                    fut.cancel()
                break

            for fut in done:
                rid, d = in_flight.pop(fut)
                captured_iso = get_hanoi_time().isoformat()
                try:
                    items, status, err = fut.result(timeout=0.0)
                except TimeoutError:
                    items, status, err = [], None, "future_timeout"
                except Exception as exc:
                    items, status, err = [], None, f"{type(exc).__name__}: {exc}"
                if status == 429:
                    res.http_429_count += 1
                if err is not None:
                    res.error_count += 1
                else:
                    if status == 200:
                        res.ok_http_200 += 1
                    if items:
                        for item in items:
                            ping = adapt_bus_payload(
                                "route_bus_gps",
                                item,
                                route_id_hint=rid,
                                direction_hint=d,
                                crawled_at=captured_iso,
                            )
                            if ping is not None:
                                seen_per_route[rid] = seen_per_route.get(rid, 0) + 1
                                raw_pings.append(ping)
                            else:
                                res.anomaly_counts["ADAPTER_DROPPED"] = res.anomaly_counts.get("ADAPTER_DROPPED", 0) + 1

                if _submit_next() and pause > 0:
                    time.sleep(pause)

        res.empty_route_ids = [rid for rid, cnt in seen_per_route.items() if cnt == 0]
        res.active_routes = sum(1 for cnt in seen_per_route.values() if cnt > 0)

        if (
            check_silent_empty
            and res.total_requests > 0
            and res.active_routes == 0
            and (res.ok_http_200 / res.total_requests) >= SILENT_EMPTY_MIN_OK_RATE
        ):
            res.fatal_reason = diagnose_silent_empty(probe_vehicle_id, probe_fn=probe_fn)

    elif source == "vehicle_get":
        vids = list(vehicle_ids or ())
        res.total_requests = len(vids)
        pause = BUS_MICRO_BATCH_DELAY_SEC if delay_sec is None else delay_sec
        req_timeout = SOCKET_TIMEOUT_SEC + SOCKET_RETRY_TIMEOUT_SEC + 1.0
        active_rids: set[int] = set()

        for i in range(0, len(vids), BUS_MICRO_BATCH_SIZE):
            batch = vids[i : i + BUS_MICRO_BATCH_SIZE]
            futs = {executor.submit(vehicle_fetcher, vid): vid for vid in batch}
            for fut, vid in futs.items():
                try:
                    raw, status, err = fut.result(timeout=req_timeout)
                except TimeoutError:
                    raw, status, err = None, None, "future_timeout"
                except Exception as exc:
                    raw, status, err = None, None, f"{type(exc).__name__}: {exc}"
                if status == 429:
                    res.http_429_count += 1
                if err is not None:
                    res.error_count += 1
                    continue
                if status == 200:
                    res.ok_http_200 += 1
                if raw:
                    ping = adapt_bus_payload("vehicle_get", raw, vehicle_id_hint=vid)
                    if ping is not None:
                        raw_pings.append(ping)
                        if ping.route_id > 0:
                            active_rids.add(ping.route_id)
            if pause > 0 and i + BUS_MICRO_BATCH_SIZE < len(vids):
                time.sleep(pause)
        res.active_routes = len(active_rids)
    else:
        raise ValueError(f"Unsupported BUS_CRAWLER_SOURCE: {source!r}")

    deduped, dropped = dedup_canonical_pings(raw_pings)
    res.dedup_dropped = dropped

    for ping in deduped:
        for flag in ping.anomalies:
            res.anomaly_counts[flag] = res.anomaly_counts.get(flag, 0) + 1
        rec = sanitize_canonical_ping(ping, target_route_ids, kinematic_cache)
        res.records.append(rec)
        qs = rec["quality_status"]
        res.quality_counts[qs] = res.quality_counts.get(qs, 0) + 1

    res.elapsed_s = time.perf_counter() - t0
    return res


def poll_tomtom_if_due(
    *,
    now_hn: Any,
    now_epoch: float,
    last_poll_epoch: float,
    api_key: str,
    quota_state: dict[str, int],
    hf_token: str | None = None,
    interval_sec: float = TOMTOM_INCIDENT_INTERVAL_SEC,
    force: bool = False,
    no_tomtom: bool = False,
    push_live: bool = True,
) -> tuple[list[dict[str, Any]], float, bool]:
    """Poll TomTom using elapsed-timestamp scheduling and increment quota only on HTTP 200.

    Returns (incident_records, updated_last_poll_epoch, polled_ok).
    """
    if not api_key or no_tomtom or incident_client.TOMTOM_CIRCUIT_OPEN:
        return [], last_poll_epoch, False
    if not force and (now_epoch - last_poll_epoch) < interval_sec:
        return [], last_poll_epoch, False
    can_poll = (
        quota_state["incident_today"] + 1 <= MAX_TOMTOM_INCIDENT_DAILY
        and quota_state["incident_month"] + 1 <= MAX_TOMTOM_INCIDENT_MONTHLY
    )
    if not can_poll:
        return [], last_poll_epoch, False

    records, status, err = incident_client.execute_tomtom_incident_poll_status(now_hn, api_key)
    if status == 200 and err is None:
        quota_state["incident_today"] += 1
        quota_state["incident_month"] += 1
        incident_client.save_tomtom_quota_state(quota_state)
        if push_live and hf_token:
            pushed = push_latest_incidents_to_hf(records, get_hanoi_time().isoformat(), hf_token)
            print(f"   Live latest_incidents.json push -> {'OK' if pushed else 'FAIL'}", flush=True)
        return records, now_epoch, True

    print(f"   [WARN] TomTom poll failed (status={status}, err={err}); quota NOT incremented.", flush=True)
    return [], now_epoch, False


def write_jsonl(path: str, records: Iterable[Mapping[str, Any]], mode: str = "w") -> int:
    """Write JSONL records cleanly; returns number of lines written."""
    count = 0
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, mode, encoding="utf-8") as handle:
        for rec in records:
            handle.write(json.dumps(rec, ensure_ascii=False) + "\n")
            count += 1
    return count


def format_round_summary(round_no: int, round_ts: str, res: RoundResult) -> str:
    """Build concise single-line summary log for one polling round."""
    qc = res.quality_counts
    parts = [
        f"[{round_ts}] [Vong {round_no:02d}] [{res.source}]",
        f"{len(res.records)} pings ({res.active_routes}/{res.total_routes} tuyen)",
        f"active={qc.get('ACTIVE_VALID', 0)} stale={qc.get('STALE_PING', 0)} depot={qc.get('IDLE_DEPOT', 0)}",
        f"ok={res.ok_http_200}/{res.total_requests} err={res.error_count} 429={res.http_429_count} dedup={res.dedup_dropped}",
        f"{res.elapsed_s:.1f}s",
    ]
    if res.anomaly_counts:
        parts.append(f"anomalies={res.anomaly_counts}")
    if res.fatal_reason:
        parts.append(f"FATAL={res.fatal_reason}")
    return " | ".join(parts)

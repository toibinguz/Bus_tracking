"""Local / Termux continuous crawler runner sharing crawl_engine with Cloud CI."""
from __future__ import annotations

import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from config.system_config import (  # noqa: E402
    BUS_CRAWLER_SOURCE,
    BUS_MICRO_BATCH_SIZE,
    BUS_OUTPUT_DIR,
    BUS_POLL_INTERVAL_SEC,
    CONFIG_FILE,
    HF_SYNC_INTERVAL_SEC,
    INCIDENT_OUTPUT_DIR,
    MAX_TOMTOM_INCIDENT_DAILY,
    MAX_TOMTOM_INCIDENT_MONTHLY,
    ROUTE_POLL_WORKERS,
    TOMTOM_INCIDENT_INTERVAL_SEC,
    get_hanoi_time,
    get_hf_token,
    get_tomtom_api_key,
    is_operating_hours,
)
from modules.ingestion.crawler.catalog_manager import load_cluster_config  # noqa: E402
from modules.ingestion.crawler.crawl_engine import (  # noqa: E402
    format_round_summary,
    get_probe_vehicle_id,
    poll_bus_round,
    poll_tomtom_if_due,
    write_jsonl,
)
from modules.ingestion.crawler.hf_lake_sync import upload_batches_to_hf_status  # noqa: E402
from modules.ingestion.crawler.incident_client import (  # noqa: E402
    TOMTOM_CIRCUIT_OPEN,
    load_tomtom_quota_state,
    render_tomtom_cli_bar,
    save_tomtom_quota_state,
)


def flush_pending_chunks_to_hf(
    *,
    pending_bus: list[dict],
    pending_incidents: list[dict],
    date_tag: str,
    time_tag: str,
    hf_token: str,
    quota_state: dict[str, int],
    uploader=upload_batches_to_hf_status,
) -> tuple[bool, str]:
    """Upload only unsynced buffered records (never re-uploading full append-only files)."""
    if not pending_bus and not pending_incidents:
        return True, "skipped_empty_batch"
    with tempfile.TemporaryDirectory(prefix="bus_local_sync_") as tmp_dir:
        bus_chunk = os.path.join(tmp_dir, f"bus_chunk_{time_tag}.jsonl") if pending_bus else None
        inc_chunk = os.path.join(tmp_dir, f"incident_chunk_{time_tag}.jsonl") if pending_incidents else None
        if bus_chunk:
            write_jsonl(bus_chunk, pending_bus, mode="w")
        if inc_chunk:
            write_jsonl(inc_chunk, pending_incidents, mode="w")
        ok, detail = uploader(
            bus_chunk,
            inc_chunk,
            date_tag,
            time_tag,
            hf_token,
            quota_state=quota_state,
        )
    if ok:
        pending_bus.clear()
        pending_incidents.clear()
    return ok, detail


def main() -> int:
    run_24x7 = "--24x7" in sys.argv or "--always" in sys.argv
    single_test = "--test" in sys.argv
    no_tomtom = "--no-tomtom" in sys.argv

    os.makedirs(BUS_OUTPUT_DIR, exist_ok=True)
    os.makedirs(INCIDENT_OUTPUT_DIR, exist_ok=True)

    if not os.path.exists(CONFIG_FILE):
        print(f"[ERROR] Missing config file: {CONFIG_FILE}", flush=True)
        sys.exit(1)

    config = load_cluster_config(CONFIG_FILE)
    route_ids = [int(r["route_id"]) for r in config.get("routes", []) if "route_id" in r]
    target_route_ids = set(int(rid) for rid in config.get("target_route_ids", route_ids))
    vehicle_ids = [int(v["id"]) for v in config.get("vehicles", []) if "id" in v]
    probe_vid = get_probe_vehicle_id(config)
    tomtom_key = get_tomtom_api_key()
    hf_token = get_hf_token()

    quota_state = load_tomtom_quota_state(reconcile_remote=bool(hf_token))
    hn_init = get_hanoi_time()
    current_day = hn_init.day
    current_month = hn_init.month
    last_tomtom_poll = 0.0
    last_hf_sync = time.time()
    kinematic_cache: dict[int, dict] = {}
    pending_bus: list[dict] = []
    pending_incidents: list[dict] = []
    round_no = 1

    print("=" * 75, flush=True)
    print(f"LOCAL CRAWLER (source={BUS_CRAWLER_SOURCE}, routes={len(route_ids)})", flush=True)
    print(f"TomTom daily={MAX_TOMTOM_INCIDENT_DAILY}, monthly={MAX_TOMTOM_INCIDENT_MONTHLY}, key={'OK' if tomtom_key else 'MISSING'}", flush=True)
    print(f"HF chunk sync: {'ON' if hf_token else 'OFF'} | Hours: {'24/7' if run_24x7 else '05:00-22:00'}", flush=True)
    print("=" * 75, flush=True)

    workers = ROUTE_POLL_WORKERS if BUS_CRAWLER_SOURCE == "route_bus_gps" else BUS_MICRO_BATCH_SIZE
    with ThreadPoolExecutor(max_workers=workers) as executor:
        while True:
            try:
                now = get_hanoi_time()
                if now.month != current_month:
                    quota_state["incident_month"] = 0
                    quota_state["incident_today"] = 0
                    current_month = now.month
                    current_day = now.day
                    save_tomtom_quota_state(quota_state)
                elif now.day != current_day:
                    quota_state["incident_today"] = 0
                    current_day = now.day
                    save_tomtom_quota_state(quota_state)

                if not is_operating_hours(now, run_24x7):
                    print(f"[{now.strftime('%H:%M:%S')}] Outside operating hours. Sleeping 300s...", flush=True)
                    if single_test:
                        break
                    time.sleep(300)
                    continue

                date_str = now.strftime("%Y-%m-%d")
                hour_str = now.strftime("%H")
                bus_out_file = os.path.join(BUS_OUTPUT_DIR, f"bus_telemetry_{date_str}_{hour_str}.jsonl")
                incident_out_file = os.path.join(INCIDENT_OUTPUT_DIR, f"tomtom_incidents_{date_str}.jsonl")

                round_res = poll_bus_round(
                    route_ids=route_ids,
                    target_route_ids=target_route_ids,
                    kinematic_cache=kinematic_cache,
                    executor=executor,
                    source=BUS_CRAWLER_SOURCE,
                    vehicle_ids=vehicle_ids,
                    probe_vehicle_id=probe_vid,
                    check_silent_empty=is_operating_hours(now, run_24x7),
                )
                if round_res.records:
                    write_jsonl(bus_out_file, round_res.records, mode="a")
                    pending_bus.extend(round_res.records)

                now_epoch = time.time()
                inc_recs, last_tomtom_poll, polled_ok = poll_tomtom_if_due(
                    now_hn=now,
                    now_epoch=now_epoch,
                    last_poll_epoch=last_tomtom_poll,
                    api_key=tomtom_key,
                    quota_state=quota_state,
                    hf_token=hf_token,
                    interval_sec=TOMTOM_INCIDENT_INTERVAL_SEC,
                    force=single_test and round_no == 1,
                    no_tomtom=no_tomtom,
                    push_live=not single_test,
                )
                if polled_ok and inc_recs:
                    write_jsonl(incident_out_file, inc_recs, mode="a")
                    pending_incidents.extend(inc_recs)

                next_tomtom_in = max(0.0, TOMTOM_INCIDENT_INTERVAL_SEC - (now_epoch - last_tomtom_poll))
                print(format_round_summary(round_no, now.strftime("%H:%M:%S"), round_res), flush=True)
                print(f"   {render_tomtom_cli_bar(quota_state, next_tomtom_in, circuit_open=TOMTOM_CIRCUIT_OPEN)}", flush=True)

                if round_res.fatal_reason:
                    print(f"[ERROR] Fatal crawl anomaly: {round_res.fatal_reason}", flush=True)
                    if single_test:
                        sys.exit(2)

                round_no += 1

                if hf_token and not single_test and (time.time() - last_hf_sync >= HF_SYNC_INTERVAL_SEC):
                    ok, detail = flush_pending_chunks_to_hf(
                        pending_bus=pending_bus,
                        pending_incidents=pending_incidents,
                        date_tag=date_str,
                        time_tag=now.strftime("%H%M%S"),
                        hf_token=hf_token,
                        quota_state=quota_state,
                    )
                    if not ok:
                        print(f"[WARN] Chunk sync failed (will retry next interval): {detail}", flush=True)
                    last_hf_sync = time.time()

                if single_test:
                    print("[INFO] --test complete. Stopping local crawler.", flush=True)
                    break

                time.sleep(max(3.0, BUS_POLL_INTERVAL_SEC - round_res.elapsed_s))
            except KeyboardInterrupt:
                print("\n[INFO] Interrupted. Saving TomTom quota state...", flush=True)
                save_tomtom_quota_state(quota_state)
                break
            except Exception as exc:
                print(f"[WARN] Transient loop error ({exc}). Retrying in 5s...", flush=True)
                time.sleep(5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Cloud Crawler runner for GitHub Actions (9-minute session, pure stdlib, route_bus_gps)."""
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
    BUS_POLL_INTERVAL_SEC,
    CONFIG_FILE,
    MAX_POOL_SIZE,
    MAX_TOMTOM_INCIDENT_DAILY,
    MAX_TOMTOM_INCIDENT_MONTHLY,
    ROUTE_POLL_WORKERS,
    SESSION_DURATION_SEC,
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
from modules.ingestion.crawler.incident_client import load_tomtom_quota_state  # noqa: E402


def main() -> int:
    hn_time = get_hanoi_time()
    ts_str = hn_time.strftime("%Y-%m-%d %H:%M:%S")
    single_test = "--test" in sys.argv
    no_tomtom = "--no-tomtom" in sys.argv
    force_hours = "--force" in sys.argv

    print(
        f"[{ts_str}] Starting Cloud Crawler (source={BUS_CRAWLER_SOURCE}, pool={MAX_POOL_SIZE})...",
        flush=True,
    )

    if not is_operating_hours(hn_time) and not force_hours:
        print(f"[{ts_str}] Outside operating hours (05:00-22:00). Skipping API calls.", flush=True)
        if single_test:
            return 0
        time.sleep(SESSION_DURATION_SEC)
        return 0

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

    print(
        f"[INFO] Tracking {len(route_ids)} routes (source={BUS_CRAWLER_SOURCE}, "
        f"req/round={len(route_ids) * 2 if BUS_CRAWLER_SOURCE == 'route_bus_gps' else len(vehicle_ids)}).",
        flush=True,
    )

    session_start = time.time()
    date_tag = hn_time.strftime("%Y-%m-%d")
    time_tag = hn_time.strftime("%H%M%S")
    round_no = 1
    rounds_done = 0
    all_bus_records: list[dict] = []
    all_incident_records: list[dict] = []
    kinematic_cache: dict[int, dict] = {}
    fatal_reason: str | None = None

    quota_state = load_tomtom_quota_state(reconcile_remote=bool(hf_token))
    last_tomtom_poll = 0.0

    inc_recs, last_tomtom_poll, polled_ok = poll_tomtom_if_due(
        now_hn=hn_time,
        now_epoch=session_start,
        last_poll_epoch=last_tomtom_poll,
        api_key=tomtom_key,
        quota_state=quota_state,
        hf_token=hf_token,
        interval_sec=TOMTOM_INCIDENT_INTERVAL_SEC,
        force=True,
        no_tomtom=no_tomtom,
        push_live=not single_test,
    )
    if polled_ok:
        all_incident_records.extend(inc_recs)
        print(
            f"[INFO] TomTom incidents: {len(inc_recs)} items "
            f"(today={quota_state['incident_today']}/{MAX_TOMTOM_INCIDENT_DAILY}, "
            f"month={quota_state['incident_month']}/{MAX_TOMTOM_INCIDENT_MONTHLY}).",
            flush=True,
        )

    workers = ROUTE_POLL_WORKERS if BUS_CRAWLER_SOURCE == "route_bus_gps" else BUS_MICRO_BATCH_SIZE
    with ThreadPoolExecutor(max_workers=workers) as executor:
        while (time.time() - session_start) < SESSION_DURATION_SEC:
            cur_hn = get_hanoi_time()
            round_res = poll_bus_round(
                route_ids=route_ids,
                target_route_ids=target_route_ids,
                kinematic_cache=kinematic_cache,
                executor=executor,
                source=BUS_CRAWLER_SOURCE,
                vehicle_ids=vehicle_ids,
                probe_vehicle_id=probe_vid,
                check_silent_empty=is_operating_hours(cur_hn, force_hours),
            )
            print(format_round_summary(round_no, cur_hn.strftime("%H:%M:%S"), round_res), flush=True)
            all_bus_records.extend(round_res.records)
            rounds_done += 1

            if round_res.fatal_reason:
                fatal_reason = round_res.fatal_reason
                break

            round_no += 1
            remaining = SESSION_DURATION_SEC - (time.time() - session_start)
            if single_test or remaining < BUS_POLL_INTERVAL_SEC:
                break
            time.sleep(max(3.0, BUS_POLL_INTERVAL_SEC - round_res.elapsed_s))

    print(
        f"\n[SUMMARY] Collected {len(all_bus_records)} bus pings ({rounds_done} round(s)), "
        f"{len(all_incident_records)} TomTom incidents.",
        flush=True,
    )

    if fatal_reason:
        print(f"[ERROR] Aborting session without committing empty data: {fatal_reason}", flush=True)
        sys.exit(2)

    with tempfile.TemporaryDirectory(prefix="bus_cloud_crawler_") as tmp_dir:
        bus_chunk = os.path.join(tmp_dir, f"bus_batch_{time_tag}.jsonl")
        if all_bus_records:
            write_jsonl(bus_chunk, all_bus_records, mode="w")
        else:
            bus_chunk = ""

        incident_chunk = os.path.join(tmp_dir, f"incident_batch_{time_tag}.jsonl")
        if all_incident_records:
            write_jsonl(incident_chunk, all_incident_records, mode="w")
        else:
            incident_chunk = ""

        if single_test:
            print("[INFO] --test mode: skipping Hugging Face upload (temp dir cleaned up).", flush=True)
            return 0

        if not bus_chunk and not incident_chunk:
            print("[INFO] No bus or incident records collected; skipping empty HF commit.", flush=True)
            return 0

        ok, detail = upload_batches_to_hf_status(
            bus_chunk or None,
            incident_chunk or None,
            date_tag,
            time_tag,
            hf_token,
            quota_state=quota_state,
        )
        if not ok:
            print(f"[ERROR] HF upload failed: {detail}", flush=True)
            sys.exit(1)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

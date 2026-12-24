"""Cloud Lake synchronization via Hugging Face Dataset Commit API (stdlib-only, strict SSL)."""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from config.system_config import (
    CONFIG_FILE,
    DAILY_HEALTH_FILE,
    HF_DATASET_ID,
    MAX_TOMTOM_INCIDENT_DAILY,
    MAX_TOMTOM_INCIDENT_MONTHLY,
    TOMTOM_QUOTA_FILE,
    get_hanoi_time,
    get_hf_token,
)

from .http_utils import build_ssl_context

_SSL_CONTEXT = build_ssl_context(prefer_certifi=False)
LATEST_INCIDENTS_HF_PATH = "raw_data/latest_incidents.json"


_RETRYABLE_HTTP_CODES = {408, 412, 429, 500, 502, 503, 504}


def _post_hf_commit(
    operations: list[dict[str, Any]],
    summary_msg: str,
    token: str,
    dataset_id: str,
    timeout: int = 90,
    max_attempts: int = 3,
    backoff_base: float = 3.0,
) -> tuple[bool, str]:
    commit_url = f"https://huggingface.co/api/datasets/{dataset_id}/commit/main"
    ndjson_lines = [
        json.dumps({"key": "header", "value": {"summary": summary_msg, "description": ""}}).encode("utf-8")
    ]
    for op in operations:
        ndjson_lines.append(json.dumps(op).encode("utf-8"))
    payload = b"\n".join(ndjson_lines) + b"\n"

    attempts = max(1, int(max_attempts))
    last_detail = "unknown_error"
    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(
            commit_url,
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/x-ndjson",
            },
            method="POST",
        )
        retryable = False
        try:
            with urllib.request.urlopen(req, context=_SSL_CONTEXT, timeout=timeout) as resp:
                code = resp.getcode()
                if code == 200:
                    return True, f"HTTP {code}"
                last_detail = f"HTTP {code}"
                retryable = code in _RETRYABLE_HTTP_CODES
        except urllib.error.HTTPError as exc:
            last_detail = f"HTTPError {exc.code}: {exc.reason}"
            retryable = exc.code in _RETRYABLE_HTTP_CODES
        except (TimeoutError, urllib.error.URLError, OSError) as exc:
            last_detail = f"{type(exc).__name__}: {exc}"
            retryable = True
        except Exception as exc:
            last_detail = f"{type(exc).__name__}: {exc}"
            retryable = False

        if not retryable or attempt >= attempts:
            return False, last_detail

        delay = backoff_base * (2 ** (attempt - 1))
        print(
            f"[WARN] HF commit attempt {attempt}/{attempts} failed ({last_detail}); retrying in {delay:.1f}s...",
            flush=True,
        )
        time.sleep(delay)

    return False, last_detail


def _build_quota_ledger_bytes(quota_state: dict[str, int] | None) -> bytes | None:
    """Serialize TomTom quota ledger using max(disk, in-memory quota_state) for same date/month."""
    hn_time = get_hanoi_time()
    today_str = hn_time.strftime("%Y-%m-%d")
    current_month_str = hn_time.strftime("%Y-%m")
    disk_data: dict[str, Any] = {}
    if os.path.exists(TOMTOM_QUOTA_FILE):
        try:
            with open(TOMTOM_QUOTA_FILE, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
                if isinstance(loaded, dict):
                    disk_data = loaded
        except Exception:
            disk_data = {}

    if not quota_state and not disk_data:
        return None

    used_today = int(disk_data.get("incident_used_today", 0) or 0) if disk_data.get("date") == today_str else 0
    used_month = int(disk_data.get("incident_used_month", 0) or 0) if disk_data.get("month") == current_month_str else 0
    if quota_state:
        used_today = max(used_today, int(quota_state.get("incident_today", 0) or 0))
        used_month = max(used_month, int(quota_state.get("incident_month", 0) or 0))

    merged = {
        "date": today_str,
        "month": current_month_str,
        "incident_daily_budget": MAX_TOMTOM_INCIDENT_DAILY,
        "incident_monthly_limit": MAX_TOMTOM_INCIDENT_MONTHLY,
        "incident_used_today": used_today,
        "incident_used_month": used_month,
        "incident_remaining_today": max(0, MAX_TOMTOM_INCIDENT_DAILY - used_today),
        "incident_remaining_month": max(0, MAX_TOMTOM_INCIDENT_MONTHLY - used_month),
        "last_updated": hn_time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    return json.dumps(merged, ensure_ascii=False, indent=2).encode("utf-8")


def push_latest_incidents_to_hf(
    incident_records: list[dict[str, Any]] | None,
    fetched_at_iso: str,
    token: str | None,
    dataset_id: str = HF_DATASET_ID,
) -> bool:
    """Push latest incident snapshot immediately so Speed Layer does not wait for session end."""
    if not token or not dataset_id:
        return False
    items = list(incident_records or [])
    payload = {
        "fetched_at": fetched_at_iso,
        "count": len(items),
        "incidents": items,
    }
    raw_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    operations = [
        {
            "key": "file",
            "value": {
                "path": LATEST_INCIDENTS_HF_PATH,
                "encoding": "base64",
                "content": base64.b64encode(raw_bytes).decode("ascii"),
            },
        }
    ]
    q_bytes = _build_quota_ledger_bytes(None)
    if q_bytes:
        operations.append(
            {
                "key": "file",
                "value": {
                    "path": "metadata/tomtom_quota_tracker.json",
                    "encoding": "base64",
                    "content": base64.b64encode(q_bytes).decode("ascii"),
                },
            }
        )
    ok, detail = _post_hf_commit(
        operations,
        f"sync(incidents): live snapshot ({len(items)} items)",
        token,
        dataset_id,
        timeout=30,
        max_attempts=2,
    )
    if not ok:
        print(f"[WARN] Failed to push {LATEST_INCIDENTS_HF_PATH} to HF: {detail}", flush=True)
    return ok


def fetch_latest_incidents_from_hf(
    dataset_id: str = HF_DATASET_ID,
    token: str | None = None,
    timeout: float = 6.0,
) -> tuple[dict[str, Any] | None, str | None]:
    """Download latest incident snapshot from Hugging Face (1 HTTP GET, 0 TomTom quota)."""
    if not token:
        token = get_hf_token()
    if not dataset_id:
        return None, "missing_dataset_id"
    url = f"https://huggingface.co/datasets/{dataset_id}/raw/main/{LATEST_INCIDENTS_HF_PATH}"
    headers = {"User-Agent": "HUSTBusSpeedLayer/1.0", "Cache-Control": "no-cache"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, context=_SSL_CONTEXT, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("incidents"), list):
                return None, "invalid_incident_payload"
            return data, None
    except urllib.error.HTTPError as exc:
        return None, f"HTTPError {exc.code}: {exc.reason}"
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def get_hf_today_batch_count(
    date_tag: str,
    category: str,
    token: str | None,
    dataset_id: str = HF_DATASET_ID,
) -> int:
    """Count uploaded batch files for a given date/category on Hugging Face."""
    if not token or not dataset_id:
        return 0
    url = f"https://huggingface.co/api/datasets/{dataset_id}/tree/main/raw_data/{date_tag}/{category}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, context=_SSL_CONTEXT, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return len(data) if isinstance(data, list) else 0
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return 0
    except Exception:
        pass
    return 0


def fetch_hf_tomtom_quota_state(
    token: str | None = None,
    dataset_id: str = HF_DATASET_ID,
) -> dict[str, Any] | None:
    """Fetch remote metadata/tomtom_quota_tracker.json from Hugging Face."""
    if not token:
        token = get_hf_token()
    if not token or not dataset_id:
        return None
    url = f"https://huggingface.co/datasets/{dataset_id}/raw/main/metadata/tomtom_quota_tracker.json"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, context=_SSL_CONTEXT, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and "incident_used_today" in data:
                return data
    except Exception:
        pass
    return None


def _load_route_summary() -> tuple[int, list[str]]:
    if not os.path.exists(CONFIG_FILE):
        return 0, []
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as handle:
            cfg = json.load(handle)
        routes = cfg.get("routes") or []
        codes = [str(r.get("route_no")) for r in routes if isinstance(r, dict) and r.get("route_no")]
        return len(routes), codes
    except Exception:
        return 0, []


def generate_hf_readme(quota_state: dict[str, int] | None = None) -> str:
    """Generate dynamic Hugging Face Dataset Card from actual cluster config and TomTom ledger."""
    hn_time = get_hanoi_time()
    ts_str = hn_time.strftime("%Y-%m-%d %H:%M:%S")
    route_count, route_codes = _load_route_summary()

    inc_today = 0
    inc_daily_budget = MAX_TOMTOM_INCIDENT_DAILY
    inc_month = 0
    inc_monthly_limit = MAX_TOMTOM_INCIDENT_MONTHLY

    if os.path.exists(TOMTOM_QUOTA_FILE):
        try:
            with open(TOMTOM_QUOTA_FILE, "r", encoding="utf-8") as handle:
                q = json.load(handle)
            inc_today = int(q.get("incident_used_today", 0) or 0)
            inc_daily_budget = int(q.get("incident_daily_budget", MAX_TOMTOM_INCIDENT_DAILY) or MAX_TOMTOM_INCIDENT_DAILY)
            inc_month = int(q.get("incident_used_month", 0) or 0)
            inc_monthly_limit = int(q.get("incident_monthly_limit", MAX_TOMTOM_INCIDENT_MONTHLY) or MAX_TOMTOM_INCIDENT_MONTHLY)
            ts_str = str(q.get("last_updated", ts_str))
        except Exception:
            pass

    if quota_state:
        inc_today = int(quota_state.get("incident_today", inc_today))
        inc_month = int(quota_state.get("incident_month", inc_month))

    inc_remaining_today = max(0, inc_daily_budget - inc_today)
    inc_remaining_month = max(0, inc_monthly_limit - inc_month)
    route_label = ", ".join(route_codes) if route_codes else "configured in hust_cluster_config.json"

    return f"""---
annotations_creators:
- machine-generated
language:
- vi
- en
license: mit
multilinguality:
- monolingual
source_datasets:
- original
task_categories:
- tabular
task_ids:
- time-series-forecasting
tags:
- bus-tracking
- traffic-flow
- eta-prediction
- hanoi
- hust
pretty_name: Hanoi Bus Corridor & Traffic Telemetry (HUST Cluster)
---

# HUST Bus Corridor & Traffic Telemetry Dataset

Dataset phục vụ hệ thống dự đoán thời gian xe buýt đến trạm (Bus ETA Prediction) cho **{route_count} tuyến hành lang Hà Nội**, thu thập qua `route_bus_gps` kết hợp sự cố giao thông TomTom.

## Live API Quota & Request Ledger

> Cập nhật: `{ts_str}` (UTC+7)

| Dịch vụ API | Hôm nay | Ngân sách ngày | Còn lại ngày | Tháng | Hạn mức tháng | Còn lại tháng |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **TomTom Incident Details** | **{inc_today:,}** | {inc_daily_budget:,} | **{inc_remaining_today:,}** | **{inc_month:,}** | {inc_monthly_limit:,} | **{inc_remaining_month:,}** |

## Phạm vi thu thập

- **Số tuyến:** `{route_count}` tuyến (`{route_label}`)
- **Nguồn xe buýt:** `route_bus_gps` (`{route_count * 2}` req/vòng, chu kỳ ~75s, giờ hoạt động 05:00–22:00 UTC+7)

## Cấu trúc thư mục

```text
hust-bus-data/
├── metadata/
│   ├── tomtom_quota_tracker.json
│   └── hust_cluster_config.json
├── raw_data/
│   ├── latest_incidents.json
│   └── YYYY-MM-DD/
│       ├── bus/
│       └── incidents/
└── README.md
```
"""


def sync_hf_metadata(
    token: str | None = None,
    dataset_id: str = HF_DATASET_ID,
    quota_state: dict[str, int] | None = None,
) -> bool:
    """Sync TomTom quota ledger, route config, optional health report, and README to Hugging Face."""
    if not token:
        token = get_hf_token()
    if not token or not dataset_id:
        print("[INFO] Missing HF_TOKEN or HF_DATASET_ID; skipping metadata sync.", flush=True)
        return False

    operations: list[dict[str, Any]] = []
    for local_path, remote_path in (
        (TOMTOM_QUOTA_FILE, "metadata/tomtom_quota_tracker.json"),
        (CONFIG_FILE, "metadata/hust_cluster_config.json"),
        (DAILY_HEALTH_FILE, "metadata/daily_catalog_health.json"),
    ):
        if os.path.exists(local_path):
            with open(local_path, "rb") as handle:
                content = handle.read()
            if content:
                operations.append(
                    {
                        "key": "file",
                        "value": {
                            "path": remote_path,
                            "encoding": "base64",
                            "content": base64.b64encode(content).decode("ascii"),
                        },
                    }
                )

    readme_bytes = generate_hf_readme(quota_state=quota_state).encode("utf-8")
    operations.append(
        {
            "key": "file",
            "value": {
                "path": "README.md",
                "encoding": "base64",
                "content": base64.b64encode(readme_bytes).decode("ascii"),
            },
        }
    )

    i_today = 0
    i_month = 0
    if os.path.exists(TOMTOM_QUOTA_FILE):
        try:
            with open(TOMTOM_QUOTA_FILE, "r", encoding="utf-8") as handle:
                q_data = json.load(handle)
            i_today = int(q_data.get("incident_used_today", 0) or 0)
            i_month = int(q_data.get("incident_used_month", 0) or 0)
        except Exception:
            pass
    summary_msg = f"sync(metadata): TomTom incidents {i_today}/{MAX_TOMTOM_INCIDENT_DAILY} (month {i_month}/{MAX_TOMTOM_INCIDENT_MONTHLY})"
    ok, detail = _post_hf_commit(operations, summary_msg, token, dataset_id, timeout=90, max_attempts=3)
    if ok:
        print(f"[OK] Synced metadata to Hugging Face ({dataset_id}).", flush=True)
    else:
        print(f"[WARN] HF metadata sync failed: {detail}", flush=True)
    return ok


def upload_batches_to_hf_status(
    bus_chunk: str | None,
    incident_chunk: str | None,
    date_tag: str,
    time_tag: str,
    token: str | None,
    dataset_id: str = HF_DATASET_ID,
    quota_state: dict[str, int] | None = None,
    include_readme: bool = False,
) -> tuple[bool, str]:
    """Upload non-empty bus/incident batch chunks to Hugging Face and return (ok, detail).

    Skips committing metadata-only payloads when both data chunks are empty.
    """
    if not token or not dataset_id:
        return False, "missing_credentials"

    data_ops: list[dict[str, Any]] = []
    if bus_chunk and os.path.exists(bus_chunk):
        with open(bus_chunk, "rb") as handle:
            b_bytes = handle.read()
        if b_bytes.strip():
            data_ops.append(
                {
                    "key": "file",
                    "value": {
                        "path": f"raw_data/{date_tag}/bus/batch_{time_tag}.jsonl",
                        "encoding": "base64",
                        "content": base64.b64encode(b_bytes).decode("ascii"),
                    },
                }
            )

    if incident_chunk and os.path.exists(incident_chunk):
        with open(incident_chunk, "rb") as handle:
            i_bytes = handle.read()
        if i_bytes.strip():
            data_ops.append(
                {
                    "key": "file",
                    "value": {
                        "path": f"raw_data/{date_tag}/incidents/batch_{time_tag}.jsonl",
                        "encoding": "base64",
                        "content": base64.b64encode(i_bytes).decode("ascii"),
                    },
                }
            )

    if not data_ops:
        return True, "skipped_empty_batch"

    operations = list(data_ops)
    q_bytes = _build_quota_ledger_bytes(quota_state)
    if q_bytes:
        operations.append(
            {
                "key": "file",
                "value": {
                    "path": "metadata/tomtom_quota_tracker.json",
                    "encoding": "base64",
                    "content": base64.b64encode(q_bytes).decode("ascii"),
                },
            }
        )

    if include_readme:
        readme_bytes = generate_hf_readme(quota_state=quota_state).encode("utf-8")
        operations.append(
            {
                "key": "file",
                "value": {
                    "path": "README.md",
                    "encoding": "base64",
                    "content": base64.b64encode(readme_bytes).decode("ascii"),
                },
            }
        )

    i_today = quota_state.get("incident_today", 0) if quota_state else 0
    summary_str = (
        f"Relay Batch ({date_tag} {time_tag}): {len(data_ops)} data files "
        f"| Inc: {i_today}/{MAX_TOMTOM_INCIDENT_DAILY}"
    )
    ok, detail = _post_hf_commit(operations, summary_str, token, dataset_id, timeout=90, max_attempts=3)
    if ok:
        print(f"[OK] Uploaded {len(operations)} files to HF Dataset: {dataset_id}", flush=True)
    else:
        print(f"[WARN] HF upload failed: {detail}", flush=True)
    return ok, detail


def upload_batches_to_hf_native(
    bus_chunk: str | None,
    incident_chunk: str | None,
    date_tag: str,
    time_tag: str,
    token: str | None,
    dataset_id: str = HF_DATASET_ID,
    quota_state: dict[str, int] | None = None,
) -> bool:
    """Backward-compatible wrapper returning True/False."""
    ok, _ = upload_batches_to_hf_status(
        bus_chunk,
        incident_chunk,
        date_tag,
        time_tag,
        token,
        dataset_id=dataset_id,
        quota_state=quota_state,
    )
    return ok

"""Comprehensive tests for crawler overhaul (AC-01 through AC-18)."""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from modules.ingestion.crawler import (
    bus_adapters,
    cloud_crawler_runner,
    crawl_engine,
    hf_lake_sync,
    incident_client,
    local_production_crawler,
)
from modules.ingestion.sanitizer.telemetry_sanitizer import sanitize_canonical_ping

ROOT = Path(__file__).resolve().parents[2]


def test_ac02_ac03_adapter_normalizes_coords_plate_and_direction(caplog):
    # route_bus_gps: Lat/Lng NOT swapped, hyphenated plate, missing direction
    p_route = bus_adapters.adapt_route_bus_gps(
        {
            "Id": 231987,
            "RouteId": 2,
            "VehicleNumber": "29B-209.54",
            "Lat": 21.025442,
            "Lng": 105.84877,
            "Speed": 11,
            "Deg": 106.4,
            "lastUpdateTime": "2026-12-20T12:00:00+07:00",
            "currentStationId": 176,
            "nextStationId": 177,
        },
        route_id_hint=2,
        direction_hint=1,
    )
    assert p_route is not None
    assert p_route.lat == pytest.approx(21.025442)
    assert p_route.lon == pytest.approx(105.84877)
    assert p_route.plate == "29B20954"
    assert p_route.direction == 1
    assert p_route.anomalies == ()

    # vehicle_get: Lat/Lng SWAPPED, stripped plate, includes direction
    p_veh = bus_adapters.adapt_vehicle_get(
        {
            "RouteId": 2,
            "VehicleNumber": "29b-209.54 ",
            "Lat": 105.84877,
            "Lng": 21.025442,
            "Speed": 11,
            "Deg": 106.4,
            "direction": 0,
            "lastUpdateTime": "2026-12-20T12:00:00+07:00",
        },
        vehicle_id_hint=231987,
    )
    assert p_veh is not None
    assert p_veh.lat == pytest.approx(21.025442)
    assert p_veh.lon == pytest.approx(105.84877)
    assert p_veh.plate == "29B20954"
    assert p_veh.direction == 0
    assert p_veh.anomalies == ()

    # Unexpected swap from route_bus_gps is auto-corrected non-destructively AND flagged
    with caplog.at_level("WARNING"):
        p_swapped = bus_adapters.adapt_route_bus_gps(
            {
                "Id": 231988,
                "RouteId": 2,
                "VehicleNumber": "29B-209.55",
                "Lat": 105.84877,
                "Lng": 21.025442,
                "lastUpdateTime": "2026-12-20T12:00:00+07:00",
            },
            route_id_hint=2,
            direction_hint=0,
        )
    assert p_swapped is not None
    assert p_swapped.lat == pytest.approx(21.025442)
    assert p_swapped.lon == pytest.approx(105.84877)
    assert "COORD_SWAPPED_ANOMALY" in p_swapped.anomalies


def test_ac05_invalid_fields_and_missing_timestamp_never_fake_now():
    ping = bus_adapters.adapt_route_bus_gps(
        {
            "Id": 101,
            "RouteId": "not_an_int",
            "Speed": None,
            "Deg": "bad",
            "Lat": 21.025,
            "Lng": 105.848,
            "lastUpdateTime": "",
        },
        route_id_hint=2,
        direction_hint=0,
    )
    assert ping is not None
    assert ping.route_id == 2
    assert ping.speed == 0.0
    assert ping.device_epoch_s is None
    assert ping.device_update_time == ""
    assert "INVALID_TIMESTAMP" in ping.anomalies

    cache = {}
    rec = sanitize_canonical_ping(ping, {2}, cache)
    assert rec["quality_status"] == "INVALID_TIMESTAMP"
    assert rec["device_update_time"] == ""
    assert 101 not in cache  # must not poison kinematic cache


def test_ac01_ac04_route_polling_count_and_dedup():
    calls = []

    def fake_route(rid, direction):
        calls.append((rid, direction))
        if rid == 2 and direction == 0:
            return (
                [
                    {
                        "Id": 777,
                        "RouteId": 2,
                        "VehicleNumber": "29B-777.00",
                        "Lat": 21.025,
                        "Lng": 105.848,
                        "Speed": 10,
                        "lastUpdateTime": "2026-12-20T12:00:10+07:00",
                    }
                ],
                200,
                None,
            )
        if rid == 2 and direction == 1:
            return (
                [
                    {
                        "Id": 777,
                        "RouteId": 2,
                        "VehicleNumber": "29B-777.00",
                        "Lat": 21.026,
                        "Lng": 105.849,
                        "Speed": 12,
                        "lastUpdateTime": "2026-12-20T12:00:25+07:00",
                    }
                ],
                200,
                None,
            )
        return [], 200, None

    rids = list(range(1, 50))
    with ThreadPoolExecutor(max_workers=4) as ex:
        res = crawl_engine.poll_bus_round(
            route_ids=rids,
            target_route_ids=set(rids),
            kinematic_cache={},
            executor=ex,
            source="route_bus_gps",
            delay_sec=0.0,
            route_fetcher=fake_route,
            probe_fn=lambda vid: pytest.fail("vehicle_hn/get must not be called in normal operation"),
        )

    assert len(calls) == 98
    assert res.total_requests == 98
    assert res.dedup_dropped == 1
    assert len(res.records) == 1
    assert res.records[0]["direction"] == 1  # fresher 12:00:25 wins
    assert res.records[0]["plate"] == "29B77700"
    assert res.fatal_reason is None


def test_ac08_silent_empty_guard_distinguishes_signature_failure_vs_outage():
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%S+07:00", time.localtime(time.time()))
    with ThreadPoolExecutor(max_workers=2) as ex:
        res_sig = crawl_engine.poll_bus_round(
            route_ids=[1, 2],
            target_route_ids={1, 2},
            kinematic_cache={},
            executor=ex,
            source="route_bus_gps",
            probe_vehicle_id=123,
            delay_sec=0.0,
            route_fetcher=lambda rid, d: ([], 200, None),
            probe_fn=lambda vid: ({"lastUpdateTime": now_iso, "RouteId": 1}, 200, None),
        )
        res_out = crawl_engine.poll_bus_round(
            route_ids=[1, 2],
            target_route_ids={1, 2},
            kinematic_cache={},
            executor=ex,
            source="route_bus_gps",
            probe_vehicle_id=123,
            delay_sec=0.0,
            route_fetcher=lambda rid, d: ([], 200, None),
            probe_fn=lambda vid: (None, None, "timeout"),
        )
        # Early-morning ramp-up with even 1 active route must NOT trigger fatal guard
        res_ramp = crawl_engine.poll_bus_round(
            route_ids=[1, 2],
            target_route_ids={1, 2},
            kinematic_cache={},
            executor=ex,
            source="route_bus_gps",
            probe_vehicle_id=123,
            delay_sec=0.0,
            route_fetcher=lambda rid, d: (
                [{"Id": 1, "RouteId": 1, "Lat": 21.02, "Lng": 105.84, "lastUpdateTime": now_iso}]
                if (rid == 1 and d == 0)
                else [],
                200,
                None,
            ),
            probe_fn=lambda vid: pytest.fail("probe must not run when active_routes > 0"),
        )

    assert res_sig.fatal_reason == "SUSPECTED_SIGNATURE_FAILURE"
    assert res_out.fatal_reason == "UPSTREAM_OUTAGE"
    assert res_ramp.fatal_reason is None


def test_ac10_ac11_tomtom_quota_honesty_and_hf_reconcile(monkeypatch, tmp_path):
    qfile = tmp_path / "tomtom_quota_tracker.json"
    monkeypatch.setattr(incident_client, "TOMTOM_QUOTA_FILE", str(qfile))
    monkeypatch.setattr(incident_client, "TOMTOM_CIRCUIT_OPEN", False)
    incident_client.save_tomtom_quota_state({"incident_today": 10, "incident_month": 50})

    # Reconcile picks max between local (10/50) and HF remote (18/65) on same date/month
    hn = incident_client.get_hanoi_time()
    monkeypatch.setattr(
        hf_lake_sync,
        "fetch_hf_tomtom_quota_state",
        lambda: {
            "date": hn.strftime("%Y-%m-%d"),
            "month": hn.strftime("%Y-%m"),
            "incident_used_today": 18,
            "incident_used_month": 65,
        },
    )
    loaded = incident_client.load_tomtom_quota_state(reconcile_remote=True)
    assert loaded == {"incident_today": 18, "incident_month": 65}
    # Reconciled values must also be persisted to disk so HF never regresses to stale 10/50
    reconciled_disk = json.loads(qfile.read_text(encoding="utf-8"))
    assert reconciled_disk["incident_used_today"] == 18
    assert reconciled_disk["incident_used_month"] == 65

    # _build_quota_ledger_bytes also never regresses when in-memory state exceeds stale disk
    monkeypatch.setattr(hf_lake_sync, "TOMTOM_QUOTA_FILE", str(qfile))
    qfile.write_text(
        json.dumps({"date": hn.strftime("%Y-%m-%d"), "month": hn.strftime("%Y-%m"), "incident_used_today": 10, "incident_used_month": 50}),
        encoding="utf-8",
    )
    ledger = json.loads(hf_lake_sync._build_quota_ledger_bytes({"incident_today": 18, "incident_month": 65}).decode("utf-8"))
    assert ledger["incident_used_today"] == 18
    assert ledger["incident_used_month"] == 65

    # Failed TomTom HTTP 500 must NOT increment quota
    quota = dict(loaded)
    monkeypatch.setattr(
        incident_client,
        "execute_tomtom_incident_poll_status",
        lambda now_hn, key: ([], 500, "HTTPError 500"),
    )
    recs, last_ts, ok = crawl_engine.poll_tomtom_if_due(
        now_hn=hn,
        now_epoch=1000.0,
        last_poll_epoch=0.0,
        api_key="dummy",
        quota_state=quota,
        push_live=False,
    )
    assert recs == [] and ok is False and last_ts == 1000.0
    assert quota == {"incident_today": 18, "incident_month": 65}

    # HTTP 200 DOES increment quota and persists atomically
    monkeypatch.setattr(
        incident_client,
        "execute_tomtom_incident_poll_status",
        lambda now_hn, key: ([{"incident_id": "i1"}], 200, None),
    )
    recs, _, ok = crawl_engine.poll_tomtom_if_due(
        now_hn=hn,
        now_epoch=2000.0,
        last_poll_epoch=1000.0,
        api_key="dummy",
        quota_state=quota,
        interval_sec=750.0,
        push_live=False,
    )
    assert ok is True and len(recs) == 1
    assert quota == {"incident_today": 19, "incident_month": 66}
    persisted = json.loads(qfile.read_text(encoding="utf-8"))
    assert persisted["incident_used_today"] == 19


def test_ac15_local_chunk_sync_uploads_only_new_records():
    uploaded_payloads = []

    def fake_upload(bus_chunk, inc_chunk, date_tag, time_tag, token, quota_state=None):
        lines = Path(bus_chunk).read_text(encoding="utf-8").splitlines() if bus_chunk else []
        uploaded_payloads.append([json.loads(line)["seq"] for line in lines])
        return True, "HTTP 200"

    pending_bus = [{"seq": 1}, {"seq": 2}]
    pending_inc = []
    ok1, _ = local_production_crawler.flush_pending_chunks_to_hf(
        pending_bus=pending_bus,
        pending_incidents=pending_inc,
        date_tag="2026-12-20",
        time_tag="120000",
        hf_token="tok",
        quota_state={"incident_today": 0, "incident_month": 0},
        uploader=fake_upload,
    )
    assert ok1 is True and pending_bus == []

    pending_bus.append({"seq": 3})
    ok2, _ = local_production_chunks_call(pending_bus, pending_inc, fake_upload)
    assert ok2 is True
    assert uploaded_payloads == [[1, 2], [3]]


def local_production_chunks_call(pending_bus, pending_inc, uploader):
    return local_production_crawler.flush_pending_chunks_to_hf(
        pending_bus=pending_bus,
        pending_incidents=pending_inc,
        date_tag="2026-12-20",
        time_tag="121000",
        hf_token="tok",
        quota_state={"incident_today": 0, "incident_month": 0},
        uploader=uploader,
    )


def test_ac16_cloud_fails_nonzero_on_hf_upload_failure(monkeypatch, tmp_path):
    cfg_file = tmp_path / "cfg.json"
    cfg_file.write_text(
        json.dumps({"routes": [{"route_no": "02", "route_id": 2}], "target_route_ids": [2], "vehicles": []}),
        encoding="utf-8",
    )
    monkeypatch.setattr(cloud_crawler_runner, "CONFIG_FILE", str(cfg_file))
    monkeypatch.setattr(cloud_crawler_runner, "SESSION_DURATION_SEC", 1)
    monkeypatch.setattr(cloud_crawler_runner, "is_operating_hours", lambda *a: True)
    monkeypatch.setattr(cloud_crawler_runner, "get_tomtom_api_key", lambda: "")
    monkeypatch.setattr(cloud_crawler_runner, "get_hf_token", lambda: "fake-token")
    monkeypatch.setattr(cloud_crawler_runner, "load_tomtom_quota_state", lambda **kw: {"incident_today": 0, "incident_month": 0})
    monkeypatch.setattr(
        cloud_crawler_runner,
        "poll_bus_round",
        lambda **kw: crawl_engine.RoundResult(source="route_bus_gps", records=[{"vehicle_id": 1}], total_requests=2, ok_http_200=2, active_routes=1, total_routes=1),
    )
    monkeypatch.setattr(cloud_crawler_runner, "upload_batches_to_hf_status", lambda *a, **kw: (False, "HTTP 503"))
    monkeypatch.setattr("sys.argv", ["cloud_crawler_runner.py"])

    with pytest.raises(SystemExit) as exc:
        cloud_crawler_runner.main()
    assert exc.value.code == 1


def test_ac17_empty_batch_skips_commit_and_readme_is_dynamic(monkeypatch):
    ok, detail = hf_lake_sync.upload_batches_to_hf_status(None, None, "2026-12-20", "120000", "tok")
    assert ok is True and detail == "skipped_empty_batch"
    assert not hasattr(hf_lake_sync, "sync_bus_telemetry_from_hf")

    cfg = json.loads((ROOT / "data" / "metadata" / "hust_cluster_config.json").read_text(encoding="utf-8"))
    expected_routes = len(cfg["routes"])
    readme = hf_lake_sync.generate_hf_readme({"incident_today": 3, "incident_month": 10})
    assert "19 Tuyến - 220 Xe" not in readme
    assert "traffic/" not in readme
    assert f"{expected_routes} tuyến hành lang" in readme


def test_ac13_ac18_no_unverified_ssl_and_hardened_workflow():
    crawler_dir = ROOT / "modules" / "ingestion" / "crawler"
    forbidden = re.compile(r"CERT_NONE|check_hostname\s*=\s*False|_create_unverified_context")
    offenders = []
    for py in crawler_dir.glob("*.py"):
        for idx, line in enumerate(py.read_text(encoding="utf-8").splitlines(), start=1):
            if forbidden.search(line):
                offenders.append(f"{py.name}:{idx}: {line.strip()}")
    assert offenders == [], f"Unverified SSL found in crawler: {offenders}"

    wf = (ROOT / ".github" / "workflows" / "crawl_bus.yml").read_text(encoding="utf-8")
    assert "if: always()" not in wf
    or_true_lines = [line.strip() for line in wf.splitlines() if "|| true" in line]
    assert or_true_lines == ["git rebase --abort || true"], f"Unexpected '|| true': {or_true_lines}"
    assert "Git push skipped/failed gracefully" not in wf
    assert "if: success()" in wf
    assert "set -euo pipefail" in wf


def test_route_fetcher_retries_once_on_timeout_not_http_error(monkeypatch):
    import io
    import urllib.error
    from modules.ingestion.crawler import catalog_refresher

    class _FakeResp(io.BytesIO):
        status = 200
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def getcode(self):
            return 200

    attempts = {"n": 0}

    def fake_urlopen_timeout_then_ok(req, timeout=8.0, context=None):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise urllib.error.URLError(TimeoutError("timed out"))
        return _FakeResp(b"[]")

    monkeypatch.setattr(catalog_refresher.urllib.request, "urlopen", fake_urlopen_timeout_then_ok)
    monkeypatch.setattr(catalog_refresher.time, "sleep", lambda *a: None)
    items, status, err = catalog_refresher.fetch_route_buses_live_detail(2, 0)
    assert attempts["n"] == 2 and items == [] and status == 200 and err is None

    # Must NOT retry HTTP 429
    attempts["n"] = 0

    def fake_urlopen_429(req, timeout=8.0, context=None):
        attempts["n"] += 1
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b""))

    monkeypatch.setattr(catalog_refresher.urllib.request, "urlopen", fake_urlopen_429)
    items, status, err = catalog_refresher.fetch_route_buses_live_detail(2, 0)
    assert attempts["n"] == 1 and status == 429 and err is not None


def test_hf_commit_retries_timeout_and_skips_auth_error(monkeypatch):
    import io
    import urllib.error

    class _OkResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def getcode(self):
            return 200

    sleeps: list[float] = []
    monkeypatch.setattr(hf_lake_sync.time, "sleep", lambda s: sleeps.append(s))

    # 1. Transient TimeoutError -> retries and succeeds on attempt 2
    calls = {"n": 0}

    def fake_timeout_then_ok(req, context=None, timeout=90):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("The read operation timed out")
        return _OkResp(b"{}")

    monkeypatch.setattr(hf_lake_sync.urllib.request, "urlopen", fake_timeout_then_ok)
    ok, detail = hf_lake_sync._post_hf_commit([], "test", "tok", "user/ds", timeout=90, max_attempts=3, backoff_base=3.0)
    assert ok is True and detail == "HTTP 200"
    assert calls["n"] == 2 and sleeps == [3.0]

    # 2. Permanent HTTP 401 -> must NOT retry
    calls["n"] = 0
    sleeps.clear()

    def fake_401(req, context=None, timeout=90):
        calls["n"] += 1
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))

    monkeypatch.setattr(hf_lake_sync.urllib.request, "urlopen", fake_401)
    ok, detail = hf_lake_sync._post_hf_commit([], "test", "tok", "user/ds", timeout=90, max_attempts=3, backoff_base=3.0)
    assert ok is False and "401" in detail
    assert calls["n"] == 1 and sleeps == []

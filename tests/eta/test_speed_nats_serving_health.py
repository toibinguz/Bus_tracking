"""T10: Serving đọc health/incident từ RAM, tổng hợp nhiều worker, không I/O trên thread gọi."""

from datetime import datetime, timezone
import threading
import time

from modules.eta.serving.nats_speed_view import NatsSpeedView, NatsSpeedViewConfig
from tests.eta._nats_speed_helpers import (
    make_reader,
    make_writer,
    requires_broker,
    requires_nats_py,
)

NOW = time.time()
FETCHED_AT = datetime.fromtimestamp(NOW, tz=timezone.utc).isoformat()


@requires_nats_py
def test_load_health_and_incidents_do_no_network_from_caller(monkeypatch):
    view = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=("nats://127.0.0.1:1",),
            role="reader",
            dial_timeout_sec=0.3,
            reconnect_wait_sec=0.2,
            op_timeout_sec=0.5,
            incidents_refresh_sec=0.2,
        )
    )
    caller = threading.get_ident()
    caller_calls = []
    original_submit = view._transport.submit

    def _counting_submit(*args, **kwargs):
        if threading.get_ident() == caller:
            caller_calls.append(1)
        return original_submit(*args, **kwargs)

    monkeypatch.setattr(view._transport, "submit", _counting_submit, raising=False)
    try:
        health = None
        incidents = "unset"
        for _ in range(20):
            health = view.load_health(time.time())
            incidents = view.load_incidents()
        assert caller_calls == [], "load_health/load_incidents không được gọi network trên thread HTTP"
        assert incidents is None
        assert health["status"] == "degraded", "chưa kết nối được thì không được báo khỏe"
        assert health["backend_status"]["state"] in ("ok", "error")
        assert health["mode"] == "external"
    finally:
        view.close()


@requires_broker
def test_health_aggregates_live_workers_and_shared_incidents():
    writer0, writer1 = make_writer(0, "speed-0"), make_writer(1, "speed-1")
    reader = make_reader(incidents_refresh_sec=0.2)
    try:
        for view in (writer0, writer1, reader):
            assert view.wait_ready(timeout=8.0) is True

        writer0.save_health(
            "sess-h0",
            10,
            {
                "status": "running",
                "cycle_count": 2,
                "last_cycle_epoch": NOW - 5.0,
                "counts": {"busmap_ok": 4, "recovered_live": 1},
                "circuit_state": "CLOSED",
                "last_error": None,
            },
            NOW,
        )
        writer1.save_health(
            "sess-h1",
            11,
            {
                "status": "starting",
                "cycle_count": 0,
                "last_cycle_epoch": None,
                "counts": {"busmap_ok": 0},
                "circuit_state": "CLOSED",
                "last_error": None,
            },
            NOW,
        )
        writer0.save_incidents(
            {
                "fetched_at": FETCHED_AT,
                "incidents": [
                    {
                        "incident_id": "t10-irrelevant-to-worker",
                        "geometry_type": "Point",
                        "coordinates": [105.85, 21.02],
                    }
                ],
            },
            NOW,
        )

        deadline = time.time() + 10.0
        health = None
        while time.time() < deadline:
            health = reader.load_health(time.time())
            workers = health.get("workers") or {}
            if {"speed-0", "speed-1"} <= set(workers) and health["incidents"]["count"] == 1:
                break
            time.sleep(0.1)

        workers = health["workers"]
        assert workers["speed-0"]["live"] is True and workers["speed-1"]["live"] is True
        assert health["writer_session_id"] == "sess-h0", "đại diện là worker ID nhỏ nhất"
        assert health["worker_pid"] == 10
        assert health["counts"]["busmap_ok"] == 4, "chỉ cộng counters từ session đang sống"
        assert health["counts"]["recovered_live"] == 1
        assert health["status"] == "starting", "worker chưa có cycle thì không coi khỏe"
        assert health["workers"]["speed-1"]["last_cycle_epoch"] is None
        assert health["incidents"]["count"] == 1, "incident lấy snapshot chung, không bị worker khác ghi đè 0"
        assert health["backend_status"]["state"] == "ok"
        assert health["bootstrap"]["target_seq"] >= 0
    finally:
        writer0.close()
        writer1.close()
        reader.close()
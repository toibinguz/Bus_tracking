"""T11: kiểm chứng nhiều process + logic xuyên lớp trên broker NATS thật.

Hai writer process thật, hai reader độc lập, kill/rejoin + TTL takeover, và Serving thật
(`/api/health`, `/api/debug/incidents`, stop sạch). Không thay T12/T14; mock không thay broker.
"""

import asyncio
from datetime import datetime
import json
import math
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

import pytest
from fastapi.testclient import TestClient

from config.system_config import TZ_HANOI
from modules.eta.serving import serving_service
from modules.eta.serving.dto import BusVehicleDTO
from modules.eta.serving.nats_speed_view import NatsSpeedView, NatsSpeedViewConfig
from modules.eta.serving.speed_view_store import SpeedViewStore, SpeedViewSyncer
from modules.eta.serving.timbus_client import TimBusClient
from modules.eta.web_demo import app as web
from tests.eta._nats_speed_helpers import (
    broker_urls,
    make_reader,
    make_writer,
    reader_credentials,
    requires_broker,
    vehicle,
    worker_credentials,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
TOLERATED_EXIT = (0, 1, 3, 3221225786, -1073741510)  # Windows CTRL_BREAK có thể trả các mã này


def _stream_last_seq() -> int:
    import nats

    async def _run() -> int:
        user, password = reader_credentials()
        nc = await nats.connect(servers=list(broker_urls()), user=user, password=password, connect_timeout=2.0)
        try:
            info = await nc.jetstream(timeout=5).stream_info("SPEED_GPS")
            return int(info.state.last_seq)
        finally:
            await nc.close()

    return asyncio.run(_run())


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _spawn(args, env, log_name: str = ""):
    flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {}
    proc = subprocess.Popen(args, cwd=str(REPO_ROOT), env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, **flags)
    log_path = Path(tempfile.gettempdir()) / f"t11_{log_name or 'proc'}_{proc.pid}.log"
    buffer = []

    def _drain(stream):
        try:
            with open(log_path, "w", encoding="utf-8", errors="replace") as handle:
                for line in stream:
                    buffer.append(line.rstrip())
                    handle.write(line)
        except Exception:
            pass

    threading.Thread(target=_drain, args=(proc.stdout,), daemon=True).start()
    proc.t11_log_path = str(log_path)
    proc.t11_tail = lambda n=25: "\n".join(buffer[-n:])
    return proc


def _stop(proc, timeout: float = 40.0):
    if proc is None or proc.poll() is not None:
        return proc.poll() if proc else None
    if sys.platform == "win32":
        os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
    else:
        proc.send_signal(signal.SIGINT)
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        return None


def _worker_env(worker_id: str, index: int) -> dict:
    user, password = worker_credentials(index)
    return dict(
        os.environ,
        SPEED_VIEW_BACKEND="nats",
        SPEED_NATS_URLS=",".join(broker_urls()),
        SPEED_WORKER_ID=worker_id,
        SPEED_WORKER_IDS="speed-0,speed-1",
        SPEED_NATS_USER=user,
        SPEED_NATS_PASSWORD=password,
        PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8",
    )


def _http_json(port: int, path: str, timeout: float = 5.0):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _wait(predicate, timeout: float, interval: float = 0.5):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = predicate()
        except Exception as exc:  # noqa: BLE001
            last = None
        if last:
            return last
        time.sleep(interval)
    return last


def _drain_from(view, start_seq: int, min_epoch: float = 0.0, max_calls: int = 60):
    """Drain toàn log từ mốc cho trước; trả (records, reset_seen)."""
    cursor, session, db_id = int(start_seq), None, None
    records = []
    resets = []
    for _ in range(max_calls):
        batches, cursor, session, db_id, reset = view.fetch_batches_since(
            cursor, session, min_epoch, db_id)
        records.extend(batches)
        if reset:
            resets.append(True)
        if view._reader_scanned_seq >= int(view._reader_target_seq) and not batches:
            break
    return records, resets


@requires_broker
def test_two_workers_two_readers_takeover_and_serving_process():
    watcher = make_reader(incidents_refresh_sec=0.5)
    reader_a = make_reader(page_size=25, incidents_refresh_sec=0.5)
    reader_b = make_reader(page_size=25, incidents_refresh_sec=0.5)
    procs = []
    serving = None
    try:
        for view in (watcher, reader_a, reader_b):
            assert view.wait_ready(timeout=10.0) is True

        # Mốc log trước khi spawn: drain chỉ từ đây nên không bị cap page_size trên stream lớn.
        baseline_head = _stream_last_seq()

        # --- 1) Hai writer process thật, cùng danh sách ID, credential riêng ---
        procs.append(_spawn([PY, "scripts/run_speed_layer.py", "--interval", "60"], _worker_env("speed-0", 0)))
        procs.append(_spawn([PY, "scripts/run_speed_layer.py", "--interval", "60"], _worker_env("speed-1", 1)))

        pre_sessions = {}
        for wid in ("speed-0", "speed-1"):
            try:
                rec = watcher._read_worker_record(wid)
            except Exception:  # noqa: BLE001
                rec = None
            if rec:
                pre_sessions[wid] = rec.get("writer_session_id")

        def _both_workers():
            recs = {wid: watcher._read_worker_record(wid) for wid in ("speed-0", "speed-1")}
            if not all(recs.values()):
                return None
            sessions_now = {wid: rec["writer_session_id"] for wid, rec in recs.items()}
            if not all(sessions_now.values()) or sessions_now["speed-0"] == sessions_now["speed-1"]:
                return None
            # Bỏ record còn TTL của process cũ (file test trước): session phải khác lần trước.
            if any(sessions_now[wid] == pre_sessions.get(wid) for wid in sessions_now):
                return None
            return recs

        records = _wait(_both_workers, timeout=90.0)
        assert records, "cả hai worker process mới phải công bố record membership"
        sessions = {wid: rec["writer_session_id"] for wid, rec in records.items()}
        assert sessions["speed-0"] != sessions["speed-1"] and all(sessions.values())

        # --- 2) Hai reader độc lập nhận cùng toàn log, phần mới do worker tạo ---
        grew = _wait(lambda: _stream_last_seq() > baseline_head, timeout=90.0)
        assert grew, (
            "worker phải append batch GPS trong cửa sổ kiểm.\n--- speed-0 ---\n"
            + procs[0].t11_tail()
            + "\n--- speed-1 ---\n"
            + procs[1].t11_tail()
        )

        def _delta_with_worker_session():
            recs, _resets = _drain_from(reader_a, baseline_head)
            delta = recs
            if delta and ({rec["writer_session_id"] for rec in delta} & set(sessions.values())):
                return recs
            return None

        recs_a = _wait(_delta_with_worker_session, timeout=90.0, interval=3.0)
        assert recs_a, "log mới sau khi worker chạy phải chứa session của worker NATS thật"
        delta_a = recs_a

        recs_b, resets_b = _drain_from(reader_b, baseline_head)
        seqs_a = [rec["seq"] for rec in recs_a]
        seqs_b = [rec["seq"] for rec in recs_b]
        assert seqs_a == sorted(seqs_a) and seqs_b == sorted(seqs_b), "thứ tự stream"
        assert set(seqs_a) <= set(seqs_b), "reader đọc sau phải thấy tối thiểu toàn bộ log của reader trước"
        assert resets_b == [], "generation không đổi nên không reset"
        for rec in delta_a:
            assert rec["kind"] in ("busmap_route", "timbus_hit")
            assert rec["route_id"] and rec["dir_int"] in (0, 1)
            assert isinstance(rec["observed_epoch"], float)
        produced = {rec["writer_session_id"] for rec in delta_a} & set(sessions.values())
        assert produced, "log mới phải chứa ít nhất một session của worker NATS thật"

        # --- 3) Kill speed-0 -> TTL -> survivor một mình; rejoin chia lại ---
        assert _stop(procs[0]) in TOLERATED_EXIT
        only_speed1 = _wait(
            lambda: (lambda live: live == ["speed-1"])(sorted(watcher._workers_ram)), timeout=45.0
        )
        assert only_speed1, f"speed-0 phải rời membership sau TTL, nhận {sorted(watcher._workers_ram)}"
        health = watcher.load_health(time.time())
        assert health["workers"]["speed-1"]["live"] is True
        assert health["workers"]["speed-0"]["live"] is False

        procs[0] = _spawn([PY, "scripts/run_speed_layer.py", "--interval", "60"], _worker_env("speed-0", 0))
        rejoined = _wait(
            lambda: (lambda live: live == ["speed-0", "speed-1"])(sorted(watcher._workers_ram)), timeout=45.0
        )
        assert rejoined, "worker trở lại phải được chia lại tuyến ở frame sau"
        new_session = watcher._read_worker_record("speed-0")["writer_session_id"]
        assert new_session != sessions["speed-0"], "process restart dùng session mới"

        # --- 4) Serving thật: health, incident, stop sạch (khép điểm tái nghiệm thu T10) ---
        port = _free_port()
        serving_env = dict(
            os.environ,
            SPEED_LAYER_MODE="external",
            SPEED_VIEW_BACKEND="nats",
            SPEED_NATS_URLS=",".join(broker_urls()),
            SPEED_NATS_USER=reader_credentials()[0],
            SPEED_NATS_PASSWORD=reader_credentials()[1],
            PYTHONUTF8="1",
            PYTHONIOENCODING="utf-8",
        )
        serving = _spawn(
            [PY, "-m", "uvicorn", "modules.eta.web_demo.app:app", "--host", "127.0.0.1",
             "--port", str(port), "--timeout-graceful-shutdown", "1"],
            serving_env,
        )
        health_payload = _wait(
            lambda: (lambda h: h if (h.get("poller", {}).get("workers")
                                     and h["poller"].get("backend_status", {}).get("state") == "ok") else None)(
                _http_json(port, "/api/health")
            ),
            timeout=60.0,
            interval=1.0,
        )
        assert health_payload, "Serving phải báo health với worker sống qua backend"
        poller = health_payload["poller"]
        assert poller["mode"] == "external"
        assert "speed-0" in poller["workers"] or "speed-1" in poller["workers"]
        assert poller["bootstrap"]["target_seq"] >= poller["bootstrap"]["scanned_seq"] - 1

        incidents = _wait(lambda: _http_json(port, "/api/debug/incidents"), timeout=30.0, interval=1.0)
        assert incidents is not None, "endpoint incident phải trả được"
        assert isinstance(incidents.get("incidents"), list)

        assert _stop(serving, timeout=60.0) in TOLERATED_EXIT, "Serving phải dừng sạch"
        serving = None
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check:
            assert check.connect_ex(("127.0.0.1", port)) != 0, "port Serving phải được giải phóng"
    finally:
        _stop(serving)
        for proc in procs:
            _stop(proc)
        for view in (watcher, reader_a, reader_b):
            view.close()


# ======================================================================================
# T11 (bổ sung theo review): chia tuyến/tiếp quản có dữ liệu mới + đối chiếu SQLite↔NATS
# ======================================================================================

class _RouteStubService:
    """Service tối thiểu cho poller: catalog tuyến cố định, trả lại vehicles để poller append."""

    def __init__(self, route_ids):
        self._routes = list(route_ids)
        self.ingested = []

    def get_poller_route_ids(self):
        return list(self._routes)

    def ingest_speed_layer_vehicles(self, route_id, dir_int, vehicles, now_epoch):
        self.ingested.append((route_id, dir_int))
        return list(vehicles)

    def ingest_speed_layer_timbus_hit(self, route_id, dir_int, bm_v, tb_rec, now_epoch):
        return bm_v

    def get_timbus_anchors(self, route_id, dir_int):
        return False, []

    def get_route_endpoint_s(self, route_id, dir_str):
        return (0.0, 5000.0)

    def get_recent_timbus_plates(self, *args, **kwargs):
        return set()


def _t11_writer(index, worker_id, **overrides):
    user, password = worker_credentials(index)
    return NatsSpeedView(
        NatsSpeedViewConfig(
            urls=broker_urls(), role="writer", user=user, password=password,
            worker_id=worker_id, worker_ids=("speed-0", "speed-1"),
            heartbeat_interval_sec=60.0, **overrides,
        )
    )


def _t11_poller(view, service, session, incident_payload, now_epoch):
    """Poller thật với nguồn inject: không gọi BusMap/TimBus/HF công cộng, giờ cố định."""
    from modules.eta.serving.dto import RouteLiveResponse
    from modules.eta.serving.speed_poller import SpeedLayerPoller

    def _route_fetcher(route_id, direction):
        return RouteLiveResponse(
            route_id=route_id, direction=direction, count=1, timestamp="",
            vehicles=[vehicle(route_id, direction, f"T11-{route_id}-{direction}", now_epoch)],
        )

    return SpeedLayerPoller(
        service,
        poll_interval_sec=45.0,
        route_fetcher=_route_fetcher,
        timbus_fetcher=lambda **kwargs: ({}, 1, 0, None),
        incident_fetcher=lambda: (incident_payload, None),
        incident_sync_interval_sec=0.0,
        now_fn=lambda: now_epoch,
        view_store=view,
        writer_session_id=session,
        membership=view,
    )


def _incident_payload(source_epoch, incident_id):
    return {
        "fetched_at": datetime.fromtimestamp(source_epoch, tz=TZ_HANOI).isoformat(),
        "incidents": [
            {"incident_id": incident_id, "geometry_type": "Point", "coordinates": [105.85, 21.02]}
        ],
    }


@requires_broker
def test_route_split_and_takeover_write_new_gps_and_hf():
    routes = [1, 2, 3, 4, 5, 6]
    now_ts = datetime(2026, 11, 19, 12, 0, tzinfo=TZ_HANOI).timestamp()
    w0 = _t11_writer(0, "speed-0")
    w1 = _t11_writer(1, "speed-1")
    reader = make_reader(page_size=50)
    try:
        for view in (w0, w1, reader):
            assert view.wait_ready(timeout=10.0) is True

        assigned0, hf0 = w0.compute_assignment(["speed-0", "speed-1"], routes)
        assigned1, hf1 = w1.compute_assignment(["speed-0", "speed-1"], routes)
        assert hf0 is True and hf1 is False, "chỉ ID nhỏ nhất chạy HF"
        assert set(assigned0).isdisjoint(assigned1) and assigned0 and assigned1
        assert sorted(assigned0 + assigned1) == sorted(routes), "phủ đủ 100% tuyến"

        # Đăng ký heartbeat cả hai ID để frame có đủ 2 worker, không phụ thuộc record TTL của test trước.
        w0.read_membership_frame()
        w1.read_membership_frame()
        frame_now = w0.read_membership_frame()
        assert frame_now["valid"] and frame_now["worker_ids"] == ["speed-0", "speed-1"]

        # Incident source chỉ cần mới hơn snapshot trong kho chung (không đẩy far-future gây nhiễm test khác).
        inc_src = time.time() + 1.0
        cursor = _stream_last_seq()
        p0 = _t11_poller(w0, _RouteStubService(routes), "sess-split-0", _incident_payload(inc_src, "inc-0"), now_ts)
        p1 = _t11_poller(w1, _RouteStubService(routes), "sess-split-1", _incident_payload(inc_src, "inc-1"), now_ts)
        p0.run_once(now_epoch=now_ts)
        p1.run_once(now_epoch=now_ts)

        recs, resets = _drain_from(reader, cursor)
        assert resets == []
        by_session = {}
        for rec in recs:
            by_session.setdefault(rec["writer_session_id"], set()).add(rec["route_id"])
        assert by_session.get("sess-split-0") == set(assigned0), "speed-0 chỉ ghi tuyến của nó"
        assert by_session.get("sess-split-1") == set(assigned1), "speed-1 chỉ ghi tuyến của nó"
        assert by_session["sess-split-0"] | by_session["sess-split-1"] == set(routes), "phủ đủ toàn tuyến"
        assert all(rec["dir_int"] in (0, 1) for rec in recs)

        # HF: chỉ speed-0 (ID nhỏ nhất) ghi incident; speed-1 không ghi.
        _entry, payload, _epoch = w0._read_incidents_entry()
        assert [i["incident_id"] for i in payload["incidents"]] == ["inc-0"], "chỉ HF worker ghi incident"
        first_source = payload["fetched_at"]

        # --- Dừng speed-0, chờ TTL 20s -> speed-1 tiếp quản ---
        w0.begin_shutdown()
        expired = _wait(
            lambda: (lambda f: f["worker_ids"] == ["speed-1"])(w1.read_membership_frame()),
            timeout=60.0,
            interval=1.0,
        )
        assert expired, f"speed-0 phải hết TTL, frame nhận {w1.read_membership_frame()['worker_ids']}"

        cursor2 = _stream_last_seq()
        now2 = now_ts + 45.0
        p1b = _t11_poller(w1, _RouteStubService(routes), "sess-split-1", _incident_payload(inc_src + 1.0, "inc-1"), now2)
        p1b.run_once(now_epoch=now2)

        recs2, resets2 = _drain_from(reader, cursor2)
        assert resets2 == []
        survivor_routes = {r["route_id"] for r in recs2 if r["writer_session_id"] == "sess-split-1"}
        assert set(assigned0) <= survivor_routes, "survivor phải ghi record GPS MỚI trên tuyến vốn của speed-0"
        assert survivor_routes == set(routes), "survivor nhận toàn tuyến"
        assert all(r["observed_epoch"] == now2 for r in recs2 if r["writer_session_id"] == "sess-split-1")

        _entry2, payload2, _epoch2 = w1._read_incidents_entry()
        assert [i["incident_id"] for i in payload2["incidents"]] == ["inc-1"], "HF tiếp quản ghi incident mới"
        assert payload2["fetched_at"] > first_source, "source time incident tăng khi tiếp quản HF"

        # Incident source cũ không được lùi bản mới (monotonic qua kho chung).
        assert w1.save_incidents(_incident_payload(inc_src - 7200.0, "inc-old"), time.time()) is False
        _e3, payload3, _ep3 = w1._read_incidents_entry()
        assert [i["incident_id"] for i in payload3["incidents"]] == ["inc-1"], "incident không bị ghi lùi"

        # Record trễ/trùng (observed_epoch cũ) vẫn vào log đúng thứ tự, không reset generation.
        late_seq = w1.append_busmap_batch(
            "sess-split-1", assigned0[0], 0, now_ts - 30.0,
            [vehicle(assigned0[0], 0, f"T11-late-{assigned0[0]}", now_ts - 30.0)],
        )
        recs3, resets3 = _drain_from(reader, cursor2)
        assert resets3 == [] and late_seq in [r["seq"] for r in recs3]
        assert [r["seq"] for r in recs3] == sorted(r["seq"] for r in recs3), "thứ tự stream giữ nguyên"
    finally:
        w0.close()
        w1.close()
        reader.close()


def _t11_fixture_log():
    continuous = serving_service.BusMapServingService(load_model=False)
    route = continuous.resolve_route_id("02")
    shape = continuous._da.get_shape_points(route, "go")
    now_epoch = int(time.time())
    distances = [500, 725, 950, 1175, 1265, 1355, 1445, 1535]
    samples = []
    for index, distance in enumerate(distances):
        a, b = next((a, b) for a, b in zip(shape, shape[1:]) if a[3] <= distance < b[3])
        fraction = (distance - a[3]) / (b[3] - a[3])
        epoch = now_epoch - 315 + 45 * index
        samples.append((epoch, BusVehicleDTO(
            id=701, plate="29B-777.77", route_id=route, direction=0,
            lat=a[1] + fraction * (b[1] - a[1]), lng=a[2] + fraction * (b[2] - a[2]),
            deg=math.degrees(math.atan2((b[2] - a[2]) * math.cos(math.radians(a[1])), b[1] - a[1])) % 360,
            speed_kmh=15, updated_at=datetime.fromtimestamp(epoch, tz=TZ_HANOI).isoformat())))
    target = next(s.station_order for s in continuous.get_route_stations(route, 0).stations
                  if s.cum_distance_m > distances[-1] + 500)
    return continuous, route, distances, samples, target


def _t11_first_request(monkeypatch, service, store_reader, route, target):
    """Chạy /api/station-eta lần đầu và trả feature 3/5 phút mà model thực sự nhận."""

    class ModelProbe:
        available = True

        def predict_p50_with_reason(self, fields):
            features.append((fields["ego_speed_avg_3min_kmh"], fields["ego_speed_avg_5min_kmh"]))
            return 120.0, None

    features = []
    monkeypatch.setattr(service, "_runtime", ModelProbe())
    monkeypatch.setattr(web, "service", service)
    monkeypatch.setattr(web, "_SPEED_LAYER_MODE", "external")
    monkeypatch.setattr(web, "speed_view_store", store_reader)
    monkeypatch.setattr(web, "speed_view_syncer", SpeedViewSyncer(service, store_reader))
    with TestClient(web.app) as client:
        response = client.get(
            "/api/station-eta", params=dict(route_id=route, direction=0, station_order=target)
        )
        assert response.status_code == 200, response.text
        body = response.json()
    assert features, "model phải nhận feature 3/5 phút ở request đầu"
    return features[0], body


@requires_broker
def test_same_log_through_sqlite_and_nats_match_replay_and_first_features(tmp_path, monkeypatch):
    continuous, route, distances, samples, target = _t11_fixture_log()
    expected = pytest.approx((3.6 * 360 / 180, 3.6 * 1035 / 315), abs=0.25)

    def _live(route_id, direction):
        from modules.eta.serving.dto import RouteLiveResponse

        vehicles = [samples[-1][1]] if direction == 0 else []
        return RouteLiveResponse(
            route_id=route_id, direction=direction, count=len(vehicles),
            timestamp=vehicles[0].updated_at if vehicles else "", vehicles=vehicles,
        )

    monkeypatch.setattr(serving_service, "fetch_live_vehicles_for_route", _live)
    monkeypatch.setattr(
        TimBusClient, "query_central_vehicles_with_status", staticmethod(lambda **kwargs: ({}, 1, 0, None))
    )

    # --- SQLite ---
    db_path = tmp_path / "t11_eq.db"
    sqlite_writer = SpeedViewStore(db_path, read_only=False)
    sqlite_reader = SpeedViewStore(db_path, read_only=True)
    for epoch, sample_vehicle in samples:
        sqlite_writer.append_busmap_batch("sess-eq", route, 0, epoch, [sample_vehicle])
    svc_sqlite = serving_service.BusMapServingService(load_model=False, speed_view_store=sqlite_reader)
    syncer_sqlite = SpeedViewSyncer(svc_sqlite, sqlite_reader)
    syncer_sqlite.start()
    syncer_sqlite.stop()
    sqlite_batches, *_ = sqlite_reader.fetch_batches_since(0, None, 0.0)

    # --- NATS ---
    nats_writer = make_writer(0, "speed-0")
    nats_reader = make_reader(page_size=50)
    try:
        assert nats_writer.wait_ready(timeout=10.0) is True
        assert nats_reader.wait_ready(timeout=10.0) is True
        cursor = _stream_last_seq()
        for epoch, sample_vehicle in samples:
            nats_writer.append_busmap_batch("sess-eq", route, 0, epoch, [sample_vehicle])

        svc_nats = serving_service.BusMapServingService(load_model=False, speed_view_store=nats_reader)
        svc_nats._speed_view_last_seq = cursor
        syncer_nats = SpeedViewSyncer(svc_nats, nats_reader)
        syncer_nats.start()
        syncer_nats.stop()
        nats_batches, *_ = nats_reader.fetch_batches_since(cursor, None, 0.0)

        def _shape(rows):
            return [
                (r["kind"], r["route_id"], r["dir_int"], r["observed_epoch"], r["payload"])
                for r in rows
                if r.get("writer_session_id") == "sess-eq"
            ]

        assert len(_shape(sqlite_batches)) == len(samples)
        assert _shape(nats_batches) == _shape(sqlite_batches), "cùng log phải cho payload/time giống nhau"

        f_sqlite, body_sqlite = _t11_first_request(monkeypatch, svc_sqlite, sqlite_reader, route, target)
        f_nats, body_nats = _t11_first_request(monkeypatch, svc_nats, nats_reader, route, target)
        assert f_sqlite == expected and f_nats == expected
        assert f_nats == pytest.approx(f_sqlite), "feature 3/5 phút phải trùng giữa hai backend"
        assert body_nats.get("approaching_count") == body_sqlite.get("approaching_count") == 1
    finally:
        nats_writer.close()
        nats_reader.close()
        sqlite_reader.close()
        sqlite_writer.close()

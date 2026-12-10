"""G1 review fixes: health không khỏe giả, drain theo target ban đầu + deadline, init race,
session dùng chung, bucket rỗng, và cold-start thật (cursor apply + feature 3/5 phút qua NATS)."""

import asyncio
from datetime import datetime
import math
import threading
import time

import pytest
from fastapi.testclient import TestClient

from config.system_config import TZ_HANOI
from modules.eta.serving import serving_service
from modules.eta.serving.dto import BusVehicleDTO
from modules.eta.serving.nats_speed_view import NatsSpeedView, NatsSpeedViewConfig
from modules.eta.serving.speed_poller import SpeedLayerPoller
from modules.eta.serving.speed_view_backend import create_speed_view
from modules.eta.serving.speed_view_store import SpeedViewSyncer
from modules.eta.serving.timbus_client import TimBusClient
from modules.eta.web_demo import app as web
from tests.eta._nats_speed_helpers import (
    make_reader,
    make_writer,
    publish_raw,
    requires_broker,
    requires_nats_py,
    worker_credentials,
)

NOW_DAY = datetime(2026, 11, 19, 12, 0, tzinfo=TZ_HANOI).timestamp()
FAST = {"dial_timeout_sec": 0.3, "reconnect_wait_sec": 0.2, "op_timeout_sec": 0.5}


def _record(session, pid, pulse, *, status="running", cycle_epoch=None, counts=None):
    return {
        "worker_id": "w",
        "writer_session_id": session,
        "pid": pid,
        "pulse_epoch": pulse,
        "business_epoch": cycle_epoch,
        "business_health": {
            "status": status,
            "cycle_count": 1 if cycle_epoch else 0,
            "last_cycle_epoch": cycle_epoch,
            "counts": counts or {},
            "circuit_state": "CLOSED",
            "last_error": None,
        },
    }


def _inject(view, records, seen=None, baseline=None):
    with view._workers_lock:
        view._workers_ram = records
        view._workers_seen = dict(seen if seen is not None else records)
        view._takeover_baseline = dict(baseline) if baseline is not None else None


def _local_reader(**overrides):
    base = dict(FAST, role="reader", urls=("nats://127.0.0.1:1",), incidents_refresh_sec=60.0)
    base.update(overrides)
    return NatsSpeedView(NatsSpeedViewConfig(**base))

@requires_nats_py
def test_health_reflects_degraded_worker_stale_progress_and_takeover():
    view = _local_reader()
    try:
        now = NOW_DAY
        # A) Worker tự báo degraded (membership lỗi) dù pulse còn mới -> không được "running".
        _inject(view, {"speed-0": _record("s1", 1, now - 1, status="degraded", cycle_epoch=now - 10)})
        health = view.load_health(now)
        assert health["status"] == "degraded"

        # B) Pulse mới nhưng tiến độ nghiệp vụ cũ 500s -> degraded + progress_stale.
        _inject(view, {"speed-0": _record("s1", 1, now - 1, cycle_epoch=now - 500)})
        health = view.load_health(now)
        assert health["status"] == "degraded" and health["progress_stale"] is True

        # C) Peer vắng sau T, survivor chưa tăng cycle_count so với mốc chụp -> chưa xác nhận tiếp quản.
        baseline = {"speed-0": 2}
        _inject(
            view,
            {"speed-0": _record("s1", 1, now - 1, cycle_epoch=now - 30, counts={"busmap_ok": 1})},
            seen={"speed-0": _record("s1", 1, now - 1), "speed-1": _record("s2", 2, now - 40)},
            baseline=baseline,
        )
        health = view.load_health(now)
        assert health["takeover_pending"] is True and health["status"] == "degraded"

        # Survivor đã tăng cycle_count (2 -> 3) -> hết giai đoạn tiếp quản, không phụ thuộc đồng hồ.
        survivor = _record("s1", 1, now - 1, cycle_epoch=now - 5)
        survivor["business_health"]["cycle_count"] = 3
        _inject(
            view,
            {"speed-0": survivor},
            seen={"speed-0": survivor, "speed-1": _record("s2", 2, now - 40)},
            baseline=baseline,
        )
        health = view.load_health(now)
        assert health["takeover_pending"] is False and health["status"] == "running"
        assert health["workers"]["speed-1"]["live"] is False, "peer hết TTL chỉ còn chẩn đoán"

        # Ngoài giờ: takeover đang chờ không được giữ degraded suốt đêm.
        night = datetime(2026, 11, 19, 2, 15, tzinfo=TZ_HANOI).timestamp()
        _inject(
            view,
            {"speed-0": _record("s1", 1, night - 1, cycle_epoch=night - 400)},
            seen={"speed-0": _record("s1", 1, night - 1), "speed-1": _record("s2", 2, night - 500)},
            baseline=baseline,
        )
        health = view.load_health(night)
        assert health["status"] == "off_hours" and health["takeover_pending"] is True
    finally:
        view.close()


def test_threads_start_only_after_state_is_ready(monkeypatch):
    """Ép kiểm tra ngay tại Thread.start: trạng thái phải đủ trước khi chạy vòng nền."""
    required = (
        "_now_fn", "_stopping", "_health_lock", "_workers_lock", "_incidents_lock", "_transport",
        "_incidents_stop", "_frame_lock", "_takeover_baseline", "_reader_metadata_ok",
    )
    checked = []
    original_start = threading.Thread.start

    def _checked_start(thread):
        owner = getattr(getattr(thread, "_target", None), "__self__", None)
        if isinstance(owner, NatsSpeedView):
            checked.append([name for name in required if not hasattr(owner, name)])
        return original_start(thread)

    monkeypatch.setattr(threading.Thread, "start", _checked_start)
    view = _local_reader()
    writer = NatsSpeedView(NatsSpeedViewConfig(**dict(FAST, role="writer", urls=("nats://127.0.0.1:1",),
                                                      worker_id="speed-0", worker_ids=("speed-0",),
                                                      heartbeat_interval_sec=60.0)))
    try:
        assert checked, "phải bắt được ít nhất một lần start thread"
        for missing in checked:
            assert missing == [], f"thread start trước khi có {missing}"
    finally:
        writer.close()
        view.close()


def test_worker_session_is_shared_from_the_first_heartbeat():
    user, password = worker_credentials(0)
    view = create_speed_view(
        role="writer",
        environ={"SPEED_VIEW_BACKEND": "nats", "SPEED_NATS_URLS": "nats://127.0.0.1:1",
                 "SPEED_WORKER_ID": "speed-0", "SPEED_WORKER_IDS": "speed-0,speed-1",
                 "SPEED_NATS_USER": user, "SPEED_NATS_PASSWORD": password},
        process_session="sess-shared",
    )
    try:
        assert isinstance(view, NatsSpeedView)
        assert view.config.process_session == "sess-shared"
        assert view._writer_session_id == "sess-shared", "heartbeat đầu tiên phải dùng đúng session"
    finally:
        view.close()


def test_shutdown_sets_guards_before_joining(monkeypatch):
    poller = SpeedLayerPoller(type("S", (), {"get_poller_route_ids": lambda self: []})(),
                              poll_interval_sec=45.0)
    poller.request_stop()
    assert poller._stop_event.is_set(), "request_stop phải bật stop guard ngay, không join"

    writer = NatsSpeedView(
        NatsSpeedViewConfig(urls=("nats://127.0.0.1:1",), role="writer", user="u", password="p",
                            worker_id="speed-0", worker_ids=("speed-0",), heartbeat_interval_sec=60.0, **FAST)
    )
    seen = []
    try:
        thread = writer._heartbeat_thread
        original_join = thread.join

        def _probe_join(timeout=None):
            seen.append(writer._stopping.is_set())
            return original_join(timeout)

        monkeypatch.setattr(thread, "join", _probe_join)
        writer.begin_shutdown()
        assert seen == [True], "stop guard phải được bật trước khi join thread nền"
    finally:
        writer.close()


def test_empty_worker_bucket_is_healthy_empty_membership(monkeypatch):
    from nats.js.errors import NoKeysError  # noqa: WPS433 - cần nats-py cho ca này

    view = _local_reader()
    try:
        # 1) Đơn vị: kv.keys() ném NoKeysError phải được hiểu là "rỗng", không phải lỗi.
        class _EmptyKv:
            async def keys(self):
                raise NoKeysError

        class _EmptyJs:
            async def key_value(self, _bucket):
                return _EmptyKv()

        class _FakeClient:
            def jetstream(self, timeout=None):
                return _EmptyJs()

        assert asyncio.run(view._list_worker_records_op(_FakeClient())) == {}

        # 2) Refresh thành công với {} -> backend khỏe, worker đã thấy chuyển live=false.
        _inject(view, {}, seen={"speed-9": _record("s9", 9, NOW_DAY - 30)})
        monkeypatch.setattr(view._transport, "submit", lambda *a, **k: {})
        view._refresh_worker_records()
        assert view._workers_backend_error is None, "bucket rỗng không phải lỗi backend"
        health = view.load_health(NOW_DAY)
        assert health["backend_status"]["state"] == "ok"
        assert health["workers"]["speed-9"]["live"] is False

        # 3) Lỗi thật vẫn đi đường báo lỗi.
        def _broken(*_a, **_k):
            raise RuntimeError("quorum lỗi")

        monkeypatch.setattr(view._transport, "submit", _broken)
        view._refresh_worker_records()
        assert view._workers_backend_error is not None, "lỗi thật vẫn phải được báo"
    finally:
        view.close()


@requires_broker
def test_drain_stops_at_initial_target_even_if_producer_keeps_appending():
    writer, reader = make_writer(0, "speed-0"), make_reader(page_size=2)
    session = f"g1-target-{int(time.time())}"
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        first = _publish(writer, session, [time.time() - 30, time.time() - 25, time.time() - 20])

        service = _CursorService(reader, start_cursor=min(first) - 1)
        original_fetch = reader.fetch_batches_since
        rounds = []

        def _append_every_round(*args, **kwargs):
            rounds.append(args[0])
            result = original_fetch(*args, **kwargs)
            # Append >= page_size mỗi vòng để live head luôn đi trước reader: nếu drain còn phụ thuộc
            # _reader_exhausted của head thì nó sẽ chạy tới hết budget thay vì dừng ở target ban đầu.
            _publish(writer, session, [time.time() - 1, time.time() - 1], start_index=len(rounds) * 10)
            return result

        reader.fetch_batches_since = _append_every_round
        syncer = SpeedViewSyncer(service, reader, bootstrap_budget_sec=10.0)
        try:
            syncer.start()
        finally:
            syncer.stop()

        assert len(rounds) <= 4, f"drain phải dừng theo target ban đầu, chạy {len(rounds)} lượt"
        assert service._speed_view_last_seq >= max(first), "cursor đã xử lý tới target ban đầu"
        assert reader._reader_target_seq > max(first), "live head đã tiến nhưng drain không đuổi"
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_drain_deadline_is_checked_before_each_operation():
    writer, reader = make_writer(0, "speed-0"), make_reader(page_size=1)
    session = f"g1-deadline-{int(time.time())}"
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        seqs = _publish(writer, session, [time.time() - 30 + i for i in range(5)])

        deadlines = []
        original_set = reader.set_operation_deadline
        reader.set_operation_deadline = lambda value: (deadlines.append(value), original_set(value))

        original_fetch = reader.fetch_batches_since
        rounds = []

        def _slow_fetch(*args, **kwargs):
            rounds.append(args[0])
            time.sleep(0.06)
            return original_fetch(*args, **kwargs)

        reader.fetch_batches_since = _slow_fetch
        service = _CursorService(reader, start_cursor=min(seqs) - 1)
        syncer = SpeedViewSyncer(service, reader, bootstrap_budget_sec=0.1)
        try:
            replayed = syncer.start()
        finally:
            syncer.stop()

        assert replayed < len(seqs), "budget 0.1s không thể đọc hết 5 page"
        assert len(rounds) <= 2, f"không được bắt đầu operation sau khi hết budget (đã chạy {len(rounds)})"
        assert deadlines and deadlines[0] is not None, "I/O phải nhận deadline của lượt"
        assert deadlines[-1] is None, "phải xoá deadline sau lượt bootstrap"
    finally:
        writer.close()
        reader.close()


class _CursorService:
    """Mô phỏng luật cursor/batch_error của Serving (store/broker vẫn thật)."""

    def __init__(self, store, start_cursor=0):
        self.store = store
        self._speed_view_last_seq = int(start_cursor)
        self._speed_view_session_id = None
        self._speed_view_db_id = None
        self._speed_view_batch_error = None
        self.applied = []

    def sync_from_speed_view(self, now_epoch=None) -> int:
        now_ts = float(time.time() if now_epoch is None else now_epoch)
        batches, new_seq, session, db_id, reset = self.store.fetch_batches_since(
            self._speed_view_last_seq, self._speed_view_session_id, min_epoch=now_ts - 3600.0,
            known_db_id=self._speed_view_db_id)
        if reset:
            self._speed_view_last_seq = 0
        applied = 0
        self._speed_view_batch_error = None
        for batch in batches:
            if batch.get("decode_error") is not None:
                self._speed_view_batch_error = {"seq": batch["seq"], "error": batch["decode_error"]}
                break
            self.applied.append(batch["seq"])
            self._speed_view_last_seq = batch["seq"]
            applied += 1
        if self._speed_view_batch_error is None and new_seq > self._speed_view_last_seq:
            self._speed_view_last_seq = new_seq
        self._speed_view_session_id = session or self._speed_view_session_id
        self._speed_view_db_id = db_id or self._speed_view_db_id
        return applied


def _publish(writer, session, epochs, start_index=0):
    seqs = []
    for offset, epoch in enumerate(epochs):
        v = BusVehicleDTO(id=900 + start_index + offset, plate=f"G1-{session}-{start_index + offset}",
                          route_id=21, direction=0, lat=21.0, lng=105.8, deg=90.0, speed_kmh=15.0,
                          updated_at=datetime.fromtimestamp(epoch, tz=TZ_HANOI).isoformat())
        seqs.append(writer.append_busmap_batch(session, 21, 0, epoch, [v]))
    return seqs


@requires_broker
def test_real_service_applies_history_and_first_request_features(tmp_path, monkeypatch):
    """Cold-start thật: BusMapServingService + adapter NATS, request đầu phải dùng history 3/5 phút."""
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

    writer = make_writer(0, "speed-0")
    reader = make_reader(page_size=3)
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        session = f"g1-eta-{now_epoch}"
        seqs = [writer.append_busmap_batch(session, route, 0, epoch, [vehicle]) for epoch, vehicle in samples]

        service = serving_service.BusMapServingService(load_model=False, speed_view_store=reader)
        service._speed_view_last_seq = min(seqs) - 1  # bỏ qua log cũ/poison lần chạy trước
        syncer = SpeedViewSyncer(service, reader)
        try:
            replayed = syncer.start()
        finally:
            syncer.stop()
        assert replayed >= len(samples), "drain phải apply đủ 8 batch"
        assert service._speed_view_last_seq >= max(seqs), "cursor apply thật phải tới target"
        assert service._speed_view_batch_error is None

        target = next(s.station_order for s in continuous.get_route_stations(route, 0).stations
                      if s.cum_distance_m > distances[-1] + 500)

        def live(route_id, direction):
            vehicles = [samples[-1][1]] if direction == 0 else []
            from modules.eta.serving.dto import RouteLiveResponse
            return RouteLiveResponse(route_id=route_id, direction=direction, count=len(vehicles),
                                     timestamp=vehicles[0].updated_at if vehicles else "", vehicles=vehicles)

        monkeypatch.setattr(serving_service, "fetch_live_vehicles_for_route", live)
        monkeypatch.setattr(TimBusClient, "query_central_vehicles_with_status",
                            staticmethod(lambda **kwargs: ({}, 1, 0, None)))
        features_seen = []

        class ModelProbe:
            available = True

            def predict_p50_with_reason(self, fields):
                features_seen.append((fields["ego_speed_avg_3min_kmh"], fields["ego_speed_avg_5min_kmh"]))
                return 120.0, None

        monkeypatch.setattr(service, "_runtime", ModelProbe())
        monkeypatch.setattr(web, "service", service)
        monkeypatch.setattr(web, "_SPEED_LAYER_MODE", "external")
        monkeypatch.setattr(web, "speed_view_store", reader)
        monkeypatch.setattr(web, "speed_view_syncer", SpeedViewSyncer(service, reader))
        with TestClient(web.app) as client:
            response = client.get("/api/station-eta", params=dict(route_id=route, direction=0,
                                                                  station_order=target))
            assert response.status_code == 200, response.text
            assert response.json()["approaching_count"] == 1
        assert features_seen and features_seen[0] == pytest.approx(
            (3.6 * 360 / 180, 3.6 * 1035 / 315), abs=0.25
        ), f"request đầu phải dùng history 3/5 phút, nhận {features_seen}"
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_poison_bootstrap_incomplete_by_cursor_while_incident_and_live_still_work():
    writer = make_writer(0, "speed-0")
    reader = make_reader(page_size=5, incidents_refresh_sec=0.2)
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        session = f"g1-poison-{int(time.time())}"
        good = _publish(writer, session, [time.time() - 20])[0]
        poison = publish_raw(21, b'{"kind": "busmap_route"')
        bad = _publish(writer, session, [time.time() - 10], start_index=1)[0]
        writer.save_incidents(
            {"fetched_at": datetime.fromtimestamp(time.time(), tz=TZ_HANOI).isoformat(),
             "incidents": [{"incident_id": "g1-inc", "geometry_type": "Point", "coordinates": [105.85, 21.02]}]},
            time.time())

        deadline = time.time() + 6.0
        while reader.load_incidents() is None and time.time() < deadline:
            time.sleep(0.1)

        service = serving_service.BusMapServingService(load_model=False, speed_view_store=reader)
        service._speed_view_last_seq = good - 1  # bỏ qua log cũ, chỉ xét vùng của ca này
        syncer = SpeedViewSyncer(service, reader)
        try:
            syncer.start()
        finally:
            syncer.stop()

        # Incomplete đúng theo CURSOR áp dụng, không phải theo scan của broker.
        assert service._speed_view_batch_error is not None
        assert service._speed_view_last_seq == good < poison < bad
        assert reader._reader_scanned_seq >= good, "broker đã scan tới phần trước poison"
        # Incident và live vẫn hoạt động.
        assert service.get_live_incidents_snapshot(time.time())["source_available"] is True
        assert [i["incident_id"] for i in service._live_incidents_raw] == ["g1-inc"]
    finally:
        writer.close()
        reader.close()



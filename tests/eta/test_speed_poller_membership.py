"""T07: gate phân công/HF trước nguồn, skip 5s khi membership lỗi, giữ nhịp cũ."""

from datetime import datetime
import threading
import time

from config.system_config import TZ_HANOI
from modules.eta.serving.dto import RouteLiveResponse
from modules.eta.serving.nats_speed_view import NatsSpeedView, NatsSpeedViewConfig
from modules.eta.serving.speed_poller import (
    OFF_HOURS_SLEEP_SEC,
    TIMBUS_GAP_WORKERS,
    TIMBUS_STAGGER_DELAY_SEC,
    TIMBUS_STAGGER_ENV,
    SpeedLayerPoller,
)
from tests.eta._nats_speed_helpers import broker_urls, requires_broker, worker_credentials

NOW_DAY = datetime(2026, 11, 19, 12, 0, tzinfo=TZ_HANOI).timestamp()
NOW_NIGHT = datetime(2026, 11, 19, 2, 15, tzinfo=TZ_HANOI).timestamp()
FETCHED_AT = datetime(2026, 11, 19, 12, 0, tzinfo=TZ_HANOI).isoformat()


class _StubService:
    def __init__(self, route_ids):
        self.route_ids = list(route_ids)

    def get_poller_route_ids(self):
        return list(self.route_ids)

    def get_timbus_anchors(self, route_id, dir_int):
        return False, []

    def get_route_endpoint_s(self, route_id, dir_str):
        return (0.0, 5000.0)

    def get_recent_timbus_plates(self, route_id, dir_int, now_epoch, max_age_sec=45.0):
        return set()

    def ingest_speed_layer_vehicles(self, route_id, dir_int, vehicles, now_epoch):
        return []

    def ingest_speed_layer_timbus_hit(self, route_id, dir_int, bm_v, tb_rec, now_epoch):
        return None


class _StubMembership:
    """Thay adapter NATS trong test poller: frame/kết quả phân công do test quyết định."""

    def __init__(self, frame, assigned=None, is_hf=True):
        self.frame = frame
        self.assigned = assigned
        self.is_hf = is_hf
        self.frames = 0

    def read_membership_frame(self):
        self.frames += 1
        if isinstance(self.frame, Exception):
            raise self.frame
        return self.frame

    def compute_assignment(self, live_worker_ids, route_ids):
        if self.assigned is None:
            return list(route_ids), self.is_hf
        return list(self.assigned), self.is_hf


class _StubStore:
    def __init__(self):
        self.batches = []
        self.timbus = []
        self.health = []
        self.incidents = []

    def append_busmap_batch(self, *args, **kwargs):
        self.batches.append(args)
        return len(self.batches)

    def append_timbus_hit(self, *args, **kwargs):
        self.timbus.append(args)
        return len(self.timbus)

    def save_health(self, *args, **kwargs):
        self.health.append(args)

    def save_incidents(self, payload, updated_epoch):
        self.incidents.append(payload)
        return True

    def prune_expired(self, *args, **kwargs):
        return 0


class _RecordingStopEvent(threading.Event):
    """Ghi lại các khoảng chờ của vòng lặp rồi tự dừng để test không phải chờ thật."""

    def __init__(self, stop_after: int = 1):
        super().__init__()
        self.waits = []
        self._stop_after = stop_after

    def wait(self, timeout=None):
        self.waits.append(timeout)
        if len(self.waits) >= self._stop_after:
            self.set()
            return True
        return False


def _make_poller(service, membership, *, now_fn, poll_interval_sec=45.0, store=None):
    fetches = []
    timbus_calls = []
    incident_calls = []

    def _route_fetcher(route_id, direction):
        fetches.append((route_id, direction))
        return RouteLiveResponse(
            route_id=route_id, direction=direction, count=0, timestamp="", vehicles=[]
        )

    def _timbus_fetcher(**kwargs):
        timbus_calls.append(kwargs)
        return {}, 1, 0, None

    def _incident_fetcher():
        incident_calls.append(1)
        return {"incidents": [], "fetched_at": FETCHED_AT}, None

    poller = SpeedLayerPoller(
        service,
        poll_interval_sec=poll_interval_sec,
        route_fetcher=_route_fetcher,
        timbus_fetcher=_timbus_fetcher,
        incident_fetcher=_incident_fetcher,
        now_fn=now_fn,
        view_store=store,
        membership=membership,
    )
    return poller, fetches, timbus_calls, incident_calls


def _run_loop_collect_waits(poller):
    poller._stop_event = _RecordingStopEvent()
    thread = threading.Thread(target=poller._run_loop, name="t07-loop")
    thread.start()
    thread.join(timeout=10.0)
    assert not thread.is_alive(), "vòng lặp phải thoát theo stop event"
    return poller._stop_event.waits


def test_invalid_or_error_membership_skips_sources_and_does_not_advance_cycle():
    for frame in (
        {"valid": False, "error": "worker_ids_empty"},
        {"valid": False, "error": "self_missing"},
        RuntimeError("đọc membership lỗi giả lập"),
    ):
        store = _StubStore()
        svc = _StubService([1, 2, 3])
        membership = _StubMembership({"valid": True}, is_hf=True)
        poller, fetches, timbus_calls, incident_calls = _make_poller(
            svc, membership, now_fn=lambda: NOW_DAY, store=store
        )

        # Lượt hợp lệ trước đó để có counters/last-cycle thật.
        poller.run_once(now_epoch=NOW_DAY)
        assert poller._cycle_count == 1
        baseline_fetches = len(fetches)

        membership.frame = frame  # membership chuyển sang lỗi
        result = poller.run_once(now_epoch=NOW_DAY + 5.0)

        assert result["skipped"] is True
        assert result["skip_reason"] == "membership"
        assert len(fetches) == baseline_fetches, "không được gọi nguồn thêm"
        assert timbus_calls == [] and incident_calls == [1], "HF chỉ chạy ở lượt hợp lệ"
        assert store.batches == [] and store.timbus == [], "không append batch"
        assert poller._cycle_count == 1, "không tăng cycle"
        assert poller._last_cycle_epoch == NOW_DAY, "giữ mốc lượt trước"
        assert poller._status == "degraded"
        assert "membership" in (poller._last_error or "")

        # Health dùng chung: degraded + lỗi membership, giữ nguyên counters/last-cycle.
        assert len(store.health) == 2, "phải đồng bộ health xuống kho dùng chung"
        _session, _pid, snapshot, hb_epoch = store.health[-1]
        assert snapshot["status"] == "degraded"
        assert "membership" in (snapshot["last_error"] or "")
        assert snapshot["cycle_count"] == 1 and snapshot["last_cycle_epoch"] == NOW_DAY
        assert snapshot["counts"]["busmap_ok"] == 6, "counters nghiệp vụ giữ nguyên"
        assert hb_epoch == NOW_DAY + 5.0


@requires_broker
def test_skip_syncs_degraded_health_into_shared_record_for_heartbeat(monkeypatch):
    """Serving không đọc được RAM của Speed process: health degraded phải tới được KV/heartbeat."""
    user, password = worker_credentials(0)
    view = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=broker_urls(),
            role="writer",
            user=user,
            password=password,
            worker_id="speed-0",
            worker_ids=("speed-0",),
            heartbeat_interval_sec=30.0,
        )
    )
    try:
        assert view.wait_ready(timeout=8.0) is True
        poller, fetches, _timbus, _incidents = _make_poller(
            _StubService([1, 2, 3]), view, now_fn=lambda: NOW_DAY, store=view
        )

        # Lượt hợp lệ trước đó (frame thật của adapter) -> health dùng chung là bản nghiệp vụ.
        poller.run_once(now_epoch=NOW_DAY)
        before = view._read_worker_record("speed-0")
        assert before["business_health"]["status"] == "running"
        assert before["business_health"]["cycle_count"] == 1
        assert before["business_epoch"] == NOW_DAY

        monkeypatch.setattr(
            view, "read_membership_frame", lambda: {"valid": False, "error": "worker_ids_empty"}
        )
        baseline_fetches = len(fetches)

        # Hai lượt skip liên tiếp: business epoch/last-cycle/counters không được đổi.
        result = poller.run_once(now_epoch=NOW_DAY + 5.0)
        assert result["skipped"] is True and len(fetches) == baseline_fetches
        view._heartbeat_once()
        after_first = view._read_worker_record("speed-0")

        result2 = poller.run_once(now_epoch=NOW_DAY + 10.0)
        assert result2["skipped"] is True and len(fetches) == baseline_fetches
        view._heartbeat_once()  # nhịp sau của adapter gửi health dùng chung
        record = view._read_worker_record("speed-0")

        health = record["business_health"]
        assert health["status"] == "degraded", "heartbeat phải gửi degraded, không phải running"
        assert "membership" in (health["last_error"] or "")
        assert record["business_epoch"] == before["business_epoch"], "business epoch giữ nguyên qua skip"
        assert after_first["business_epoch"] == before["business_epoch"]
        assert health["cycle_count"] == 1, "counter nghiệp vụ giữ nguyên"
        assert health["last_cycle_epoch"] == NOW_DAY, "giữ mốc lượt nghiệp vụ trước"
        assert health["counts"]["busmap_ok"] == 6
        assert record["pulse_epoch"] >= after_first["pulse_epoch"], "pulse (liveness) vẫn tiến"
        assert record["writer_session_id"] == view._writer_session_id
    finally:
        view.close()


def test_assignment_limits_routes_and_hf_role_for_the_cycle():
    svc = _StubService([1, 2, 3, 4, 5])

    # Worker không phải ID nhỏ nhất: chỉ tuyến được giao, bỏ HF.
    poller, fetches, _timbus, incident_calls = _make_poller(
        svc,
        _StubMembership({"valid": True, "worker_ids": ["speed-0", "speed-1"]}, assigned=[2, 4], is_hf=False),
        now_fn=lambda: NOW_DAY,
    )
    poller.run_once(now_epoch=NOW_DAY)
    assert fetches == [(2, 0), (2, 1), (4, 0), (4, 1)], "chỉ duyệt tuyến được giao, cả hai chiều"
    assert incident_calls == [], "worker không nhận HF phải bỏ qua incident"
    assert poller._cycle_count == 1

    # Worker ID nhỏ nhất: chạy HF theo interval cũ.
    poller_hf, fetches_hf, _t, incident_hf = _make_poller(
        svc,
        _StubMembership({"valid": True, "worker_ids": ["speed-0", "speed-1"]}, assigned=[1, 3, 5], is_hf=True),
        now_fn=lambda: NOW_DAY,
    )
    poller_hf.run_once(now_epoch=NOW_DAY)
    assert fetches_hf == [(1, 0), (1, 1), (3, 0), (3, 1), (5, 0), (5, 1)]
    assert incident_hf == [1], "chỉ ID nhỏ nhất chạy _maybe_sync_incidents"


def test_timbus_stagger_env_only_affects_stagger(monkeypatch):
    monkeypatch.delenv(TIMBUS_STAGGER_ENV, raising=False)
    svc = _StubService([1, 2, 3])
    assert SpeedLayerPoller(svc).stagger_delay_sec == TIMBUS_STAGGER_DELAY_SEC

    monkeypatch.setenv(TIMBUS_STAGGER_ENV, "0.4")
    with_env = SpeedLayerPoller(svc)
    assert with_env.stagger_delay_sec == 0.4
    assert with_env.timbus_workers == TIMBUS_GAP_WORKERS == 2, "env chỉ cấu hình stagger, không đổi workers"

    monkeypatch.setenv(TIMBUS_STAGGER_ENV, "khong-phai-so")
    assert SpeedLayerPoller(svc).stagger_delay_sec == TIMBUS_STAGGER_DELAY_SEC, "giá trị sai -> mặc định"
    assert SpeedLayerPoller(svc, stagger_delay_sec=0.05).stagger_delay_sec == 0.05, "tham số thắng env"


def test_local_mode_without_membership_keeps_old_route_iteration():
    svc = _StubService([1, 2, 3])
    poller, fetches, _timbus, incident_calls = _make_poller(svc, None, now_fn=lambda: NOW_DAY)
    poller.run_once(now_epoch=NOW_DAY)
    assert fetches == [(1, 0), (1, 1), (2, 0), (2, 1), (3, 0), (3, 1)], "SQLite/embedded giữ đường cũ"
    assert incident_calls == [1], "đường cục bộ vẫn chạy HF"


def test_run_loop_skip_waits_5s_instead_of_cycle_interval():
    svc = _StubService([1, 2, 3])
    poller, _fetches, _timbus, _incidents = _make_poller(
        svc,
        _StubMembership({"valid": False, "error": "worker_ids_empty"}),
        now_fn=lambda: NOW_DAY,
        poll_interval_sec=45.0,
    )
    waits = _run_loop_collect_waits(poller)
    assert waits == [5.0], f"skip phải chờ đúng nhánh 5s, nhận {waits}"


def test_run_loop_normal_cycle_keeps_cycle_interval():
    svc = _StubService([1, 2, 3])
    poller, fetches, _timbus, _incidents = _make_poller(
        svc, _StubMembership({"valid": True}, is_hf=True), now_fn=lambda: NOW_DAY, poll_interval_sec=45.0
    )
    waits = _run_loop_collect_waits(poller)
    assert len(waits) == 1 and waits[0] > 40.0, f"lượt bình thường giữ nhịp cũ, nhận {waits}"
    assert fetches == [(1, 0), (1, 1), (2, 0), (2, 1), (3, 0), (3, 1)]


def test_run_loop_off_hours_waits_30s_without_sources():
    svc = _StubService([1, 2, 3])
    poller, fetches, _timbus, incident_calls = _make_poller(
        svc, _StubMembership({"valid": True}), now_fn=lambda: NOW_NIGHT, poll_interval_sec=45.0
    )
    waits = _run_loop_collect_waits(poller)
    assert waits == [OFF_HOURS_SLEEP_SEC]
    assert fetches == [] and incident_calls == [], "ngoài giờ không gọi nguồn"

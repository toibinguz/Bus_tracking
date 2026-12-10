"""T06: heartbeat/membership + ghi health an toàn (lock chung, TTL broker, assignment)."""

import asyncio
import json
import threading
import time

import pytest

from modules.eta.serving.nats_speed_view import (
    NatsSpeedView,
    NatsSpeedViewConfig,
    NatsSpeedViewError,
)
from tests.eta._nats_speed_helpers import (
    broker_urls,
    requires_broker,
    requires_nats_py,
    worker_credentials,
)

RECEIVE_EPOCH = 1_700_000_000.0


def _writer(index: int, worker_id: str, **overrides) -> NatsSpeedView:
    user, password = worker_credentials(index)
    overrides.setdefault("heartbeat_interval_sec", 30.0)  # test tất định: không để nhịp nền chen vào
    overrides.setdefault("worker_ids", ("speed-0", "speed-1"))
    return NatsSpeedView(
        NatsSpeedViewConfig(
            urls=broker_urls(),
            role="writer",
            user=user,
            password=password,
            worker_id=worker_id,
            **overrides,
        )
    )


def _wait_until(predicate, timeout=5.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


@requires_broker
def test_save_health_record_and_heartbeat_does_not_fake_progress():
    writer = _writer(0, "speed-0")
    snapshot = {"cycle_count": 3, "last_cycle_epoch": 111.0, "status": "running"}
    now = [RECEIVE_EPOCH]
    try:
        assert writer.wait_ready(timeout=8.0) is True
        writer._now_fn = lambda: now[0]
        writer.save_health("sess-health", 4242, snapshot, RECEIVE_EPOCH)

        record = writer._read_worker_record("speed-0")
        assert record["worker_id"] == "speed-0"
        assert record["writer_session_id"] == "sess-health"
        assert record["pid"] == 4242
        assert record["business_health"] == snapshot
        assert record["business_epoch"] == RECEIVE_EPOCH
        assert record["pulse_epoch"] == RECEIVE_EPOCH

        # Heartbeat chỉ đổi pulse; không làm mới tiến độ nghiệp vụ.
        now[0] = RECEIVE_EPOCH + 500.0
        writer._heartbeat_once()
        record2 = writer._read_worker_record("speed-0")
        assert record2["pulse_epoch"] == RECEIVE_EPOCH + 500.0
        assert record2["business_health"] == snapshot, "pulse không được giả progress"
        assert record2["business_epoch"] == RECEIVE_EPOCH
        assert record2["writer_session_id"] == "sess-health"
    finally:
        writer.close()


@requires_broker
def test_heartbeat_and_save_health_are_serialized(monkeypatch):
    writer = _writer(0, "speed-0")
    gate = threading.Event()
    written = []
    original_put = writer._workers_put_op

    async def gated_put(client, key, value):
        written.append(json.loads(value.decode("utf-8")))
        if len(written) == 1:
            # Giữ lượt put đầu tiên ở trong lòng put để ép heartbeat và save_health xen nhau.
            await asyncio.get_running_loop().run_in_executor(None, gate.wait, 10.0)
        return await original_put(client, key, value)

    try:
        assert writer.wait_ready(timeout=8.0) is True
        writer.save_health("sess-race", 7, {"marker": "old"}, RECEIVE_EPOCH)
        monkeypatch.setattr(writer, "_workers_put_op", gated_put)

        heartbeat = threading.Thread(target=writer._heartbeat_once, name="t06-heartbeat")
        heartbeat.start()
        assert _wait_until(lambda: len(written) >= 1), "heartbeat phải vào trong put"
        assert written[0]["business_health"]["marker"] == "old"

        done = threading.Event()

        def _save():
            writer.save_health("sess-race", 7, {"marker": "new"}, RECEIVE_EPOCH + 1.0)
            done.set()

        saver = threading.Thread(target=_save, name="t06-save")
        saver.start()
        assert not done.wait(0.5), "save_health phải chờ lock thay vì vượt qua lượt heartbeat"

        gate.set()
        saver.join(timeout=10.0)
        heartbeat.join(timeout=10.0)

        record = writer._read_worker_record("speed-0")
        assert record["business_health"]["marker"] == "new", "bản cũ không được ghi đè bản mới"
        assert record["business_epoch"] == RECEIVE_EPOCH + 1.0
    finally:
        gate.set()
        writer.close()


@requires_broker
def test_membership_frame_absent_vs_error_and_requires_self(monkeypatch):
    w0 = _writer(0, "speed-0", worker_ids=("speed-0", "speed-1", "speed-9"))
    w1 = _writer(1, "speed-1")
    try:
        assert w0.wait_ready(timeout=8.0) is True
        assert w1.wait_ready(timeout=8.0) is True

        frame = w0.read_membership_frame()
        # Dọn record speed-1 còn trong TTL 20s của file test trước trước khi khẳng định "vắng".
        deadline = time.time() + 25.0
        while "speed-1" in frame["worker_ids"] and time.time() < deadline:
            time.sleep(1.0)
            frame = w0.read_membership_frame()
        assert frame["valid"] is True and frame["self_present"] is True
        assert frame["worker_ids"] == ["speed-0"], "key chưa từng tồn tại = vắng, không phải lỗi"
        assert frame["error"] is None

        w1.save_health("sess-w1", 2, {"marker": "w1"}, RECEIVE_EPOCH)
        frame2 = w0.read_membership_frame()
        assert frame2["worker_ids"] == ["speed-0", "speed-1"]
        assert frame2["workers"]["speed-1"]["business_health"]["marker"] == "w1"

        real_read = w0._read_worker_record

        def _broken(worker_id):
            if worker_id == "speed-1":
                raise RuntimeError("đọc key lỗi giả lập")
            return real_read(worker_id)

        monkeypatch.setattr(w0, "_read_worker_record", _broken)
        frame3 = w0.read_membership_frame()
        assert frame3["valid"] is False, "lỗi đọc một key phải là frame lỗi"
        assert "speed-1" in frame3["error"]
        assert "speed-1" not in frame3["worker_ids"], "lỗi không được biến thành peer vắng"
        assert w0.cached_membership_frame()["valid"] is False
    finally:
        w0.close()
        w1.close()


@requires_broker
def test_membership_ttl_is_broker_side_and_ignores_client_clock(monkeypatch):
    w0 = _writer(0, "speed-0", heartbeat_interval_sec=5.0)
    w1 = _writer(1, "speed-1")
    try:
        assert w0.wait_ready(timeout=8.0) is True
        assert w1.wait_ready(timeout=8.0) is True
        w1.save_health("sess-w1-ttl", 3, {"marker": "ttl"}, time.time())
        assert w0.read_membership_frame()["worker_ids"] == ["speed-0", "speed-1"]

        # Lệch đồng hồ client 1 giờ: membership không phụ thuộc clock worker.
        real_now = w0._now_fn
        monkeypatch.setattr(w0, "_now_fn", lambda: real_now() + 3600.0)
        assert w0.read_membership_frame()["worker_ids"] == ["speed-0", "speed-1"]

        w1.begin_shutdown()  # ngừng gia hạn -> key hết TTL 20s phía broker
        time.sleep(21.0)

        frame = w0.read_membership_frame()
        assert frame["valid"] is True and frame["self_present"] is True
        assert frame["worker_ids"] == ["speed-0"], "peer phải vắng theo TTL broker"
        routes = [1, 2, 3, 4]
        assigned, is_hf = w0.compute_assignment(frame["worker_ids"], routes)
        assert assigned == routes and is_hf is True, (
            "danh sách cấu hình đầy đủ nhưng peer thật sự vắng ⇒ survivor nhận toàn tuyến"
        )
    finally:
        w0.close()
        w1.close()


@requires_broker
def test_publish_failure_keeps_latest_business_for_next_heartbeat(monkeypatch):
    writer = _writer(0, "speed-0")
    original_put = writer._workers_put_op
    fail_next = [True]

    async def flaky_put(client, key, value):
        if fail_next[0]:
            fail_next[0] = False
            raise RuntimeError("put lỗi giả lập")
        return await original_put(client, key, value)

    try:
        assert writer.wait_ready(timeout=8.0) is True
        monkeypatch.setattr(writer, "_workers_put_op", flaky_put)

        with pytest.raises(RuntimeError):
            writer.save_health("sess-flaky", 9, {"marker": "retry-me"}, RECEIVE_EPOCH)
        assert writer._business_health == {"marker": "retry-me"}, "giữ bản business mới nhất để thử lại"

        writer._heartbeat_once()  # nhịp sau put thành công
        record = writer._read_worker_record("speed-0")
        assert record["business_health"] == {"marker": "retry-me"}
    finally:
        writer.close()


@requires_broker
def test_shutdown_blocks_new_puts_and_stops_heartbeat():
    writer = _writer(0, "speed-0", heartbeat_interval_sec=0.1)
    try:
        assert writer.wait_ready(timeout=8.0) is True
        writer.save_health("sess-stop", 5, {"marker": "before"}, RECEIVE_EPOCH)
        assert writer._heartbeat_thread is not None and writer._heartbeat_thread.is_alive()
        before = writer._read_worker_record("speed-0")

        writer.begin_shutdown()
        assert writer._heartbeat_thread is None, "shutdown phải dừng heartbeat"

        # Final health sau stop guard không được put mới (không gia hạn TTL 20s).
        writer.save_health("sess-stop", 5, {"marker": "after"}, RECEIVE_EPOCH + 100.0)
        after = writer._read_worker_record("speed-0")
        assert after["business_health"]["marker"] == "before"
        assert after["pulse_epoch"] == before["pulse_epoch"]
    finally:
        writer.close()


@requires_nats_py
def test_missing_worker_ids_is_config_error_not_self_only_fallback():
    user, password = worker_credentials(0)
    common = {
        "urls": ("nats://127.0.0.1:1",),
        "role": "writer",
        "user": user,
        "password": password,
        "worker_id": "speed-0",
        "heartbeat_interval_sec": 30.0,
    }
    missing = NatsSpeedView(NatsSpeedViewConfig(**common))
    odd = NatsSpeedView(NatsSpeedViewConfig(**common, worker_ids=("speed-1",)))
    try:
        frame = missing.read_membership_frame()
        assert frame["valid"] is False, "thiếu worker_ids không được tự suy ra 'chỉ chính mình'"
        assert frame["worker_ids"] == []
        assert "worker_ids_empty" in frame["error"]

        frame2 = odd.read_membership_frame()
        assert frame2["valid"] is False
        assert "worker_ids_missing_self" in frame2["error"]
        assert "speed-0" in frame2["error"]
    finally:
        missing.close()
        odd.close()


def test_from_env_requires_explicit_worker_ids_containing_self():
    base = {"SPEED_NATS_URLS": "nats://a:4222", "SPEED_WORKER_ID": "speed-0"}
    with pytest.raises(NatsSpeedViewError):
        NatsSpeedViewConfig.from_env(role="writer", environ=dict(base))  # thiếu SPEED_WORKER_IDS
    with pytest.raises(NatsSpeedViewError):
        NatsSpeedViewConfig.from_env(role="writer", environ={**base, "SPEED_WORKER_IDS": "speed-1"})

    config = NatsSpeedViewConfig.from_env(
        role="writer", environ={**base, "SPEED_WORKER_IDS": " speed-1 , speed-0 "}
    )
    assert config.worker_ids == ("speed-1", "speed-0")


@requires_nats_py
def test_compute_assignment_sort_modulo_and_hf_flag():
    w0 = _writer(0, "speed-0")
    w1 = _writer(1, "speed-1")
    try:
        routes = [1, 2, 3, 4, 5]
        live = ["speed-1", "speed-0"]  # truyền lộn xộn: phải sort
        assigned0, hf0 = w0.compute_assignment(live, routes)
        assigned1, hf1 = w1.compute_assignment(live, routes)
        assert assigned0 == [1, 3, 5] and hf0 is True, "ID nhỏ nhất nhận HF"
        assert assigned1 == [2, 4] and hf1 is False
        assert sorted(assigned0 + assigned1) == routes, "phủ đủ tuyến, không trùng"

        alone, hf_alone = w0.compute_assignment(["speed-0"], routes)
        assert alone == routes and hf_alone is True, "survivor nhận cả tuyến + HF"

        none_assigned, hf_none = w0.compute_assignment(["speed-1"], routes)
        assert none_assigned == [] and hf_none is False, "self không sống thì không có assignment"
    finally:
        w0.close()
        w1.close()

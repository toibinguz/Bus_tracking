"""T05: incident `SPEED_INCIDENTS/latest` — CAS + guard source-time, snapshot RAM chỉ đọc.

Mỗi test dùng timestamp nguồn tăng dần duy nhất (`_next_ts`) nên không phụ thuộc snapshot
còn lại trong kho chung từ lần chạy trước.
"""

import asyncio
from datetime import datetime, timedelta
import itertools
import json
import threading
import time
from types import SimpleNamespace

import pytest

from config.system_config import TZ_HANOI
from modules.eta.serving.nats_speed_view import NatsSpeedView, NatsSpeedViewConfig
from tests.eta._nats_speed_helpers import (
    broker_urls,
    make_reader,
    make_writer,
    requires_broker,
    requires_nats_py,
    worker_credentials,
)

REFRESH_SEC = 0.2
RECEIVE_EPOCH = 1_766_000_000.0
_COUNTER = itertools.count()
_COUNTER_LOCK = threading.Lock()


def _next_ts() -> str:
    with _COUNTER_LOCK:
        step = next(_COUNTER)
    return datetime.fromtimestamp(time.time() + step * 0.01, tz=TZ_HANOI).isoformat()


def _shift(ts: str, seconds: float) -> str:
    return (datetime.fromisoformat(ts) + timedelta(seconds=seconds)).isoformat()


def _snap(ts: str, incident_ids) -> dict:
    return {
        "fetched_at": ts,
        "incidents": [
            {"incident_id": i, "geometry_type": "Point", "coordinates": [105.85, 21.02]}
            for i in incident_ids
        ],
    }


def _snap_without_ts(incident_ids) -> dict:
    return {
        "incidents": [
            {"incident_id": i, "geometry_type": "Point", "coordinates": [105.85, 21.02]}
            for i in incident_ids
        ]
    }


def _reader():
    return make_reader(incidents_refresh_sec=REFRESH_SEC)


def _wait_for_incidents(view, predicate, timeout=8.0):
    deadline = time.time() + timeout
    snapshot = view.load_incidents()
    while time.time() < deadline:
        if snapshot is not None and predicate(snapshot):
            return snapshot
        time.sleep(0.05)
        snapshot = view.load_incidents()
    return snapshot


def _ids(snapshot):
    return [item["incident_id"] for item in snapshot[0]["incidents"]]


@requires_broker
def test_shared_store_rejects_older_source_and_fresh_reader_sees_newest():
    writer = make_writer(0, "speed-0")
    ts_new = _next_ts()
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert writer.save_incidents(_snap(ts_new, ["inc-mid"]), RECEIVE_EPOCH) is True
        assert (
            writer.save_incidents(_snap(_shift(ts_new, -3600.0), ["inc-old"]), RECEIVE_EPOCH + 60.0)
            is False
        ), "nguồn cũ phải bị từ chối"

        fresh = _reader()  # reader mới tinh, chỉ đọc lại từ kho chung
        try:
            snapshot = _wait_for_incidents(fresh, lambda snap: _ids(snap) and _ids(snap)[-1] == "inc-mid")
            assert snapshot is not None and "inc-old" not in _ids(snapshot)
        finally:
            fresh.close()
    finally:
        writer.close()


@requires_broker
def test_equal_timestamp_content_and_clear_propagate_with_original_epoch():
    writer = make_writer(0, "speed-0")
    reader = _reader()
    ts = _next_ts()
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True

        assert writer.save_incidents(_snap(ts, ["inc-equal"]), RECEIVE_EPOCH) is True
        first = _wait_for_incidents(reader, lambda snap: _ids(snap) == ["inc-equal"])
        assert first is not None and first[1] == RECEIVE_EPOCH

        # Cùng fetched_at, nội dung rỗng: vẫn phải truyền (không bị guard chặn).
        assert writer.save_incidents(_snap(ts, []), RECEIVE_EPOCH) is True
        cleared = _wait_for_incidents(reader, lambda snap: snap[0]["incidents"] == [])
        assert cleared is not None and cleared[0]["incidents"] == []

        # Cùng fetched_at, nội dung mới: vẫn phải truyền.
        assert writer.save_incidents(_snap(ts, ["inc-equal-v2"]), RECEIVE_EPOCH + 5.0) is True
        updated = _wait_for_incidents(reader, lambda snap: _ids(snap) == ["inc-equal-v2"])
        assert updated is not None

        # Đọc RAM nhiều lần không làm mới tuổi nguồn.
        assert reader.load_incidents()[1] == RECEIVE_EPOCH + 5.0
        assert reader.load_incidents()[1] == RECEIVE_EPOCH + 5.0
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_missing_or_invalid_source_time_never_replaces_timestamped_copy():
    writer = make_writer(0, "speed-0")
    reader = _reader()
    ts = _next_ts()
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert writer.save_incidents(_snap(ts, ["inc-ts"]), RECEIVE_EPOCH) is True
        assert writer.save_incidents(_snap_without_ts(["inc-no-ts"]), RECEIVE_EPOCH + 120.0) is False
        assert writer.save_incidents(_snap("not-a-timestamp", ["inc-bad"]), RECEIVE_EPOCH + 240.0) is False

        snapshot = _wait_for_incidents(reader, lambda snap: _ids(snap) == ["inc-ts"])
        assert snapshot is not None and snapshot[1] == RECEIVE_EPOCH
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_cas_conflict_on_stale_revision_and_concurrent_equal_time_writers():
    writer_a, writer_b = make_writer(0, "speed-0"), make_writer(1, "speed-1")
    ts = _next_ts()
    try:
        assert writer_a.wait_ready(timeout=8.0) is True
        assert writer_b.wait_ready(timeout=8.0) is True
        assert writer_a.save_incidents(_snap(ts, ["inc-cas-0"]), RECEIVE_EPOCH) is True

        # CAS thật: giữ revision cũ rồi để writer khác ghi trước -> update phải bị chặn.
        entry, _payload, _epoch = writer_a._read_incidents_entry()
        stale_revision = entry.revision
        assert writer_b.save_incidents(_snap(ts, ["inc-cas-1"]), RECEIVE_EPOCH + 1.0) is True
        with pytest.raises(Exception) as excinfo:
            writer_a._transport.submit(
                lambda client: writer_a._incidents_update_op(client, b'{"payload":{}}', stale_revision)
            )
        assert writer_a._is_cas_conflict(excinfo.value) is True, "revision cũ phải bị chặn bởi CAS"

        # Hai writer đua nhau với cùng timestamp: mọi bên phải kết thúc trong deadline.
        ts_race = _next_ts()
        results = []
        barrier = threading.Barrier(2)

        def _write(view, incident_id):
            barrier.wait(timeout=10.0)
            results.append(view.save_incidents(_snap(ts_race, [incident_id]), RECEIVE_EPOCH + 2.0))

        threads = [
            threading.Thread(target=_write, args=(writer_a, "inc-race-a")),
            threading.Thread(target=_write, args=(writer_b, "inc-race-b")),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15.0)
        assert results == [True, True], "CAS conflict phải được đọc lại và thử lại trong deadline"

        fresh = _reader()
        try:
            snapshot = _wait_for_incidents(
                fresh, lambda snap: _ids(snap) and _ids(snap)[-1] in {"inc-race-a", "inc-race-b"}
            )
            assert snapshot is not None and _ids(snapshot)[-1] in {"inc-race-a", "inc-race-b"}
        finally:
            fresh.close()
    finally:
        writer_a.close()
        writer_b.close()


@requires_broker
def test_empty_snapshot_is_valid_and_not_none():
    writer = make_writer(0, "speed-0")
    reader = _reader()
    ts = _next_ts()
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True

        assert writer.save_incidents(_snap(ts, []), RECEIVE_EPOCH) is True
        snapshot = _wait_for_incidents(
            reader, lambda snap: snap[1] == RECEIVE_EPOCH and snap[0]["incidents"] == []
        )
        assert snapshot is not None, "snapshot rỗng hợp lệ phải khác trạng thái chưa đọc được"
        assert snapshot[0]["incidents"] == []
    finally:
        writer.close()
        reader.close()


@requires_nats_py
def test_unread_snapshot_is_none_and_reports_backend_error():
    view = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=("nats://127.0.0.1:1",),
            role="reader",
            dial_timeout_sec=0.3,
            reconnect_wait_sec=0.2,
            op_timeout_sec=0.5,
            incidents_refresh_sec=REFRESH_SEC,
        )
    )
    try:
        assert view.load_incidents() is None, "chưa đọc được snapshot thì trả None"
        deadline = time.time() + 4.0
        while view.incidents_backend_error is None and time.time() < deadline:
            time.sleep(0.05)
        assert view.incidents_backend_error is not None, "lỗi backend phải được báo riêng, không thành rỗng"
    finally:
        view.close()


@requires_nats_py
def test_only_reader_owns_refresh_thread_and_close_stops_it():
    common = {"urls": ("nats://127.0.0.1:1",), "dial_timeout_sec": 0.3, "reconnect_wait_sec": 0.2}
    writer = NatsSpeedView(NatsSpeedViewConfig(role="writer", worker_id="speed-0", **common))
    reader = NatsSpeedView(
        NatsSpeedViewConfig(role="reader", incidents_refresh_sec=REFRESH_SEC, **common)
    )
    try:
        assert writer._incidents_thread is None, "writer không cần vòng refresh incident"
        assert reader._incidents_thread is not None and reader._incidents_thread.is_alive()
    finally:
        writer.close()
        reader.close()
    assert reader._incidents_thread is None, "close() phải dừng thread refresh incident"


@requires_broker
def test_backend_error_raises_while_source_rejection_returns_false(monkeypatch):
    writer = make_writer(0, "speed-0")
    ts = _next_ts()
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert writer.save_incidents(_snap(ts, ["inc-err-1"]), RECEIVE_EPOCH) is True

        # Input/source bị từ chối: vẫn trả False, KHÔNG raise.
        assert (
            writer.save_incidents(_snap(_shift(ts, -3600.0), ["inc-err-old"]), RECEIVE_EPOCH + 1.0)
            is False
        )

        # Lỗi backend đọc kho: phải raise để poller ghi incident_error thay vì coi như "không lưu".
        def _broken(timeout=None):
            raise RuntimeError("kho incidents lỗi giả lập")

        monkeypatch.setattr(writer, "_read_incidents_entry", _broken)
        with pytest.raises(RuntimeError):
            writer.save_incidents(_snap(ts, ["inc-err-2"]), RECEIVE_EPOCH + 2.0)
    finally:
        writer.close()


@requires_broker
def test_load_incidents_returns_independent_copy():
    writer = make_writer(0, "speed-0")
    reader = _reader()
    ts = _next_ts()
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        assert writer.save_incidents(_snap(ts, ["inc-copy"]), RECEIVE_EPOCH) is True
        first = _wait_for_incidents(reader, lambda snap: _ids(snap) == ["inc-copy"])
        assert first is not None

        # Caller sửa kết quả đọc: không được đụng vào cache nội bộ.
        first[0]["incidents"][0]["coordinates"][0] = 999.0
        first[0]["incidents"][0]["incident_id"] = "inc-mutated"
        first[0]["incidents"].append({"incident_id": "inc-extra"})
        first[0]["touched"] = True

        second = reader.load_incidents()
        assert second[0]["incidents"][0]["coordinates"][0] == 105.85, "cache bị sửa từ caller"
        assert _ids(second) == ["inc-copy"]
        assert "touched" not in second[0]
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_cas_deadline_bounds_whole_turn(monkeypatch):
    user, password = worker_credentials(0)
    writer = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=broker_urls(),
            role="writer",
            user=user,
            password=password,
            worker_id="speed-0",
            op_timeout_sec=0.05,
        )
    )
    ts = _next_ts()
    stored_value = json.dumps(
        {"payload": _snap(ts, ["inc-slow"]), "receive_epoch": RECEIVE_EPOCH}
    ).encode("utf-8")

    async def slow_get(_client):
        await asyncio.sleep(0.03)
        return SimpleNamespace(revision=1), stored_value

    async def slow_update(_client, _value, _revision):
        await asyncio.sleep(0.03)

    try:
        assert writer.wait_ready(timeout=8.0) is True
        monkeypatch.setattr(writer, "_incidents_get_op", slow_get)
        monkeypatch.setattr(writer, "_incidents_update_op", slow_update)

        started = time.monotonic()
        with pytest.raises(Exception):
            writer.save_incidents(_snap(ts, ["inc-slow"]), RECEIVE_EPOCH + 5.0)
        elapsed = time.monotonic() - started
        assert elapsed < 0.08, f"lượt CAS phải bị chặn bởi budget 0,05s, đo được {elapsed:.3f}s"
    finally:
        writer.close()


@requires_broker
def test_refresh_error_keeps_old_snapshot_and_reports_backend_error(monkeypatch):
    writer = make_writer(0, "speed-0")
    reader = _reader()
    ts = _next_ts()
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert writer.save_incidents(_snap(ts, ["inc-keep"]), RECEIVE_EPOCH) is True
        snapshot = _wait_for_incidents(reader, lambda snap: _ids(snap) == ["inc-keep"])
        assert snapshot is not None and snapshot[1] == RECEIVE_EPOCH

        def _broken():
            raise RuntimeError("backend incidents lỗi giả lập")

        monkeypatch.setattr(reader, "_read_incidents_entry", _broken)
        deadline = time.time() + 4.0
        while reader.incidents_backend_error is None and time.time() < deadline:
            time.sleep(0.05)

        assert reader.incidents_backend_error is not None, "lỗi refresh phải được báo"
        kept = reader.load_incidents()
        assert kept is not None, "lỗi refresh không được thay snapshot cũ bằng rỗng"
        assert _ids(kept) == ["inc-keep"]
        assert kept[1] == RECEIVE_EPOCH, "snapshot cũ giữ nguyên tuổi nguồn"
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_gps_failure_does_not_stop_incident_refresh(monkeypatch):
    writer = make_writer(0, "speed-0")
    reader = _reader()
    ts = _next_ts()
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True

        async def failing_fetch(*_args, **_kwargs):
            raise TimeoutError("GPS fetch lỗi giả lập")

        monkeypatch.setattr(reader, "_fetch_page_op", failing_fetch)
        reader.fetch_batches_since(0, None, 0.0)  # GPS lỗi, không ảnh hưởng incident

        assert writer.save_incidents(_snap(ts, ["inc-after-gps"]), RECEIVE_EPOCH) is True
        snapshot = _wait_for_incidents(reader, lambda snap: _ids(snap) == ["inc-after-gps"])
        assert snapshot is not None, "vòng refresh incident phải chạy độc lập với GPS"
        assert snapshot[1] == RECEIVE_EPOCH
    finally:
        writer.close()
        reader.close()

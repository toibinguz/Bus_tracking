"""T02: chọn backend Speed View (SQLite mặc định / NATS external) và transport adapter.

Nhóm test broker thật tự bỏ qua khi thiếu `nats-py` hoặc cụm NATS chưa chạy
(`SPEED_NATS_URLS` không truy cập được), nên chạy được cả trên máy không có Docker.
"""

import concurrent.futures
import logging
import os
import socket
import threading
import time
from urllib.parse import urlparse

import pytest

from modules.eta.serving import nats_speed_view
from modules.eta.serving.nats_speed_view import (
    NatsSpeedView,
    NatsSpeedViewConfig,
    NatsSpeedViewError,
)
from modules.eta.serving.speed_view_backend import create_speed_view, resolve_speed_view_backend
from modules.eta.serving.speed_view_store import SpeedViewStore

SYNC_API_METHODS = (
    "append_busmap_batch",
    "append_timbus_hit",
    "save_incidents",
    "save_health",
    "prune_expired",
    "fetch_batches_since",
    "load_incidents",
    "load_health",
    "close",
)


def _broker_urls():
    raw = (os.environ.get("SPEED_NATS_URLS") or "").strip()
    return tuple(u.strip() for u in raw.split(",") if u.strip())


def _any_url_reachable(urls) -> bool:
    for url in urls:
        parsed = urlparse(url)
        if not parsed.hostname:
            continue
        try:
            with socket.create_connection((parsed.hostname, parsed.port or 4222), timeout=1.0):
                return True
        except OSError:
            continue
    return False


def _wait_for_thread_shrink(baseline: int, timeout: float = 5.0) -> int:
    deadline = time.time() + timeout
    while threading.active_count() > baseline and time.time() < deadline:
        time.sleep(0.05)
    return threading.active_count()


def test_backend_defaults_to_sqlite_and_matches_role(tmp_path, monkeypatch):
    monkeypatch.setenv("SPEED_VIEW_DB_PATH", str(tmp_path / "speed_view.db"))
    assert resolve_speed_view_backend({}) == "sqlite"
    assert resolve_speed_view_backend({"SPEED_VIEW_BACKEND": " NATS "}) == "nats"

    reader = create_speed_view(role="reader", environ={})
    writer = create_speed_view(role="writer", environ={})
    try:
        assert isinstance(reader, SpeedViewStore)
        assert isinstance(writer, SpeedViewStore)
        assert reader._read_only is True
        assert writer._read_only is False
    finally:
        reader.close()
        writer.close()


def test_unknown_backend_and_role_are_rejected():
    with pytest.raises(ValueError):
        resolve_speed_view_backend({"SPEED_VIEW_BACKEND": "redis"})
    with pytest.raises(ValueError):
        create_speed_view(role="coordinator", environ={})


def test_missing_optional_dependency_reports_install_hint(monkeypatch):
    monkeypatch.setattr(nats_speed_view, "nats", None)
    monkeypatch.setattr(nats_speed_view, "_NATS_IMPORT_ERROR", ImportError("no module named 'nats'"))
    with pytest.raises(NatsSpeedViewError) as excinfo:
        NatsSpeedView(NatsSpeedViewConfig(urls=("nats://127.0.0.1:14222",), role="reader"))
    assert "requirements-speed-nats.txt" in str(excinfo.value)


def test_writer_config_requires_worker_id_and_parses_env():
    config = NatsSpeedViewConfig.from_env(
        role="writer",
        environ={
            "SPEED_NATS_URLS": "nats://a:4222, nats://b:4222",
            "SPEED_WORKER_ID": "speed-1",
            "SPEED_WORKER_IDS": "speed-0,speed-1",
            "SPEED_NATS_USER": "speed1_user",
            "SPEED_NATS_PASSWORD": "secret",
        },
    )
    assert config.urls == ("nats://a:4222", "nats://b:4222")
    assert config.worker_id == "speed-1"
    assert config.worker_ids == ("speed-0", "speed-1")
    assert config.user == "speed1_user"

    with pytest.raises(NatsSpeedViewError):
        NatsSpeedViewConfig.from_env(role="writer", environ={})
    with pytest.raises(NatsSpeedViewError):
        NatsSpeedViewConfig.from_env(role="serving", environ={})


def test_nats_view_keeps_sync_api_shape():
    store_methods = {n for n in dir(SpeedViewStore) if not n.startswith("_")}
    for name in SYNC_API_METHODS:
        assert name in store_methods, f"SpeedViewStore thiếu {name}"
        assert callable(getattr(NatsSpeedView, name, None)), f"NatsSpeedView thiếu method {name}"


@pytest.mark.skipif(nats_speed_view.nats is None, reason="Cần nats-py để chạy transport")
def test_unreachable_seed_fails_fast_without_thread_leak():
    baseline = threading.active_count()
    view = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=("nats://127.0.0.1:1",),
            role="reader",
            dial_timeout_sec=0.3,
            reconnect_wait_sec=0.2,
        )
    )
    try:
        started = time.time()
        assert view.wait_ready(timeout=1.0) is False
        assert time.time() - started < 5.0
        assert view.is_ready() is False
        assert view.last_error is not None
    finally:
        view.close()
        view.close()  # idempotent
    assert _wait_for_thread_shrink(baseline) <= baseline


@pytest.mark.skipif(
    nats_speed_view.nats is None or not _any_url_reachable(_broker_urls()),
    reason="Cần nats-py và cụm NATS thật đang chạy (SPEED_NATS_URLS)",
)
def test_real_broker_connects_and_closes_cleanly():
    baseline = threading.active_count()
    view = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=_broker_urls(),
            role="reader",
            user=os.environ.get("SPEED_NATS_USER"),
            password=os.environ.get("SPEED_NATS_PASSWORD"),
        )
    )
    try:
        assert view.wait_ready(timeout=8.0) is True
        assert view.is_ready() is True
    finally:
        view.close()
        view.close()
    assert _wait_for_thread_shrink(baseline) <= baseline


@pytest.mark.skipif(
    nats_speed_view.nats is None or not _any_url_reachable(_broker_urls()),
    reason="Cần nats-py và cụm NATS thật đang chạy (SPEED_NATS_URLS)",
)
def test_real_broker_verify_stores_reads_only_provisioned():
    view = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=_broker_urls(),
            role="reader",
            user=os.environ.get("SPEED_NATS_USER"),
            password=os.environ.get("SPEED_NATS_PASSWORD"),
        )
    )
    try:
        assert view.wait_ready(timeout=8.0) is True
        summary = view.verify_stores()
        assert set(summary) == {"SPEED_GPS", "SPEED_INCIDENTS", "SPEED_WORKERS"}
        assert summary["SPEED_GPS"]["num_replicas"] == 3
        assert summary["SPEED_INCIDENTS"]["stream"] == "KV_SPEED_INCIDENTS"
    finally:
        view.close()

    missing = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=_broker_urls(),
            role="reader",
            user=os.environ.get("SPEED_NATS_USER"),
            password=os.environ.get("SPEED_NATS_PASSWORD"),
            gps_stream="SPEED_NOT_PROVISIONED",
        )
    )
    try:
        assert missing.wait_ready(timeout=8.0) is True
        started = time.time()
        with pytest.raises(NatsSpeedViewError):
            missing.verify_stores()
        assert time.time() - started < 8.0  # hữu hạn, không treo
        cause = missing.last_error
        assert cause is not None and "permission" in str(cause).lower()
    finally:
        missing.close()


@pytest.mark.skipif(
    nats_speed_view.nats is None or not _any_url_reachable(_broker_urls()),
    reason="Cần nats-py và cụm NATS thật đang chạy (SPEED_NATS_URLS)",
)
def test_real_broker_bad_credentials_report_cause():
    view = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=_broker_urls(),
            role="reader",
            user="reader_user",
            password="definitely-wrong",
            dial_timeout_sec=0.5,
            reconnect_wait_sec=0.2,
        )
    )
    try:
        assert view.wait_ready(timeout=3.0) is False
        with pytest.raises(NatsSpeedViewError) as excinfo:
            view.verify_stores()
        assert "Chưa kết nối được cụm NATS" in str(excinfo.value)
        assert view.last_error is not None  # giữ nguyên nhân thay vì nuốt lỗi
    finally:
        view.close()


def _reader_view(urls):
    return NatsSpeedView(
        NatsSpeedViewConfig(
            urls=urls,
            role="reader",
            user=os.environ.get("SPEED_NATS_USER"),
            password=os.environ.get("SPEED_NATS_PASSWORD"),
        )
    )


def _close_from_loop_thread(view):
    """Gọi view.close() từ chính loop thread (tái hiện nhánh tự-chặn)."""
    loop = view._transport._loop
    done = concurrent.futures.Future()

    def _callback():
        try:
            view.close()
            done.set_result(True)
        except BaseException as exc:  # noqa: BLE001
            done.set_exception(exc)

    loop.call_soon_threadsafe(_callback)
    done.result(timeout=15.0)


@pytest.mark.skipif(nats_speed_view.nats is None, reason="Cần nats-py để dựng transport")
def test_connect_kwargs_wire_lifecycle_callbacks():
    view = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=("nats://127.0.0.1:1",), role="reader", dial_timeout_sec=0.2, reconnect_wait_sec=0.1
        )
    )
    try:
        kwargs = view._transport._connect_kwargs()
        for name in ("error_cb", "disconnected_cb", "reconnected_cb", "closed_cb"):
            assert callable(kwargs.get(name)), f"thiếu callback {name}"
        assert kwargs["allow_reconnect"] is True
        assert kwargs["reconnect_time_wait"] == pytest.approx(0.1)
    finally:
        view.close()


@pytest.mark.skipif(
    nats_speed_view.nats is None or not _any_url_reachable(_broker_urls()),
    reason="Cần nats-py và cụm NATS thật đang chạy (SPEED_NATS_URLS)",
)
def test_wait_ready_reflects_current_state_after_close():
    view = _reader_view(_broker_urls())
    try:
        assert view.wait_ready(timeout=8.0) is True
        assert view.wait_ready(timeout=0) == view.is_ready() is True
    finally:
        view.close()
    assert view.is_ready() is False
    # Trước khi sửa, event không clear nên wait_ready(0) vẫn trả True sau close().
    assert view.wait_ready(timeout=0) is False
    assert view.wait_ready(timeout=0.3) is False


@pytest.mark.skipif(
    nats_speed_view.nats is None or not _any_url_reachable(_broker_urls()),
    reason="Cần nats-py và cụm NATS thật đang chạy (SPEED_NATS_URLS)",
)
def test_close_from_loop_thread_still_closes_client():
    view = _reader_view(_broker_urls())
    assert view.wait_ready(timeout=8.0) is True
    client = view._transport._nc

    _close_from_loop_thread(view)

    deadline = time.time() + 8.0
    while view._transport._thread.is_alive() and time.time() < deadline:
        time.sleep(0.05)
    # Cleanup phải chạy xong (client đóng) trước khi loop dừng.
    assert client.is_closed is True
    assert view.is_ready() is False
    assert view._transport._thread.is_alive() is False


@pytest.mark.skipif(
    nats_speed_view.nats is None or not _any_url_reachable(_broker_urls()),
    reason="Cần nats-py và cụm NATS thật đang chạy (SPEED_NATS_URLS)",
)
def test_close_from_caller_thread_returns_before_timeout(caplog):
    """close() từ thread thường phải hoàn tất ngay, không chờ hết timeout hay cảnh báo giả."""
    view = _reader_view(_broker_urls())
    assert view.wait_ready(timeout=8.0) is True
    client = view._transport._nc

    started = time.time()
    with caplog.at_level(logging.WARNING, logger="modules.eta.serving.nats_speed_view"):
        view.close()
    elapsed = time.time() - started

    assert client.is_closed is True
    assert elapsed < 0.5, f"close() chờ hết timeout ({elapsed:.3f}s) thay vì hoàn tất ngay"
    assert "chưa xong" not in caplog.text
    assert view._transport._thread.is_alive() is False

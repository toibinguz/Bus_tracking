"""T08: entry worker — chọn backend theo vai trò, cùng session, shutdown nhiều process."""

import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

import pytest

from modules.eta.serving.nats_speed_view import NatsSpeedView
from modules.eta.serving.speed_view_store import SpeedViewStore
from modules.eta.serving.speed_worker import create_worker_speed_view
from tests.eta._nats_speed_helpers import (
    broker_urls,
    make_reader,
    requires_broker,
    requires_nats_py,
    worker_credentials,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_worker_entry_keeps_sqlite_cli_precedence(tmp_path, monkeypatch):
    env_view = tmp_path / "env_view.db"
    monkeypatch.setenv("SPEED_VIEW_DB_PATH", str(env_view))
    monkeypatch.delenv("SPEED_VIEW_BACKEND", raising=False)

    cli_view = tmp_path / "cli_view.db"
    store, membership, resolved = create_worker_speed_view(None, str(cli_view))
    try:
        assert isinstance(store, SpeedViewStore) and membership is None
        assert resolved == cli_view.resolve(), "--view-db (CLI) thắng env"
    finally:
        store.close()

    store2, membership2, resolved2 = create_worker_speed_view(None, None)
    try:
        assert isinstance(store2, SpeedViewStore) and membership2 is None
        assert resolved2 == env_view.expanduser().resolve(), "không có CLI thì theo SPEED_VIEW_DB_PATH"
    finally:
        store2.close()


@requires_nats_py
def test_worker_entry_nats_backend_uses_adapter_as_membership(monkeypatch):
    monkeypatch.setenv("SPEED_VIEW_BACKEND", "nats")
    monkeypatch.setenv("SPEED_NATS_URLS", "nats://127.0.0.1:1")
    monkeypatch.setenv("SPEED_WORKER_ID", "speed-0")
    monkeypatch.setenv("SPEED_WORKER_IDS", "speed-0,speed-1")

    store, membership, resolved = create_worker_speed_view(None, None)
    try:
        assert isinstance(store, NatsSpeedView)
        assert membership is store, "adapter vừa là store vừa là nguồn membership"
        assert resolved is None
        assert store.config.role == "writer"
        assert store.config.worker_id == "speed-0"
        assert store.config.worker_ids == ("speed-0", "speed-1")
    finally:
        store.close()


@requires_broker
def test_two_nats_worker_processes_run_and_stop_cleanly(tmp_path):
    """Smoke process thật: hai worker NATS, session riêng, record KV, stop sạch.

    Chạy ngắn rồi dừng để giới hạn số request nguồn (không dùng nguồn công cộng làm load test).
    """
    env = os.environ.copy()
    env.update(
        {
            "SPEED_VIEW_BACKEND": "nats",
            "SPEED_NATS_URLS": ",".join(broker_urls()),
            "SPEED_WORKER_IDS": "speed-0,speed-1",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    popen_kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {}
    procs = []
    drains = []

    def _drain(stream):
        try:
            for _ in stream:
                pass
        except Exception:
            pass

    for worker_id, index in (("speed-0", 0), ("speed-1", 1)):
        user, password = worker_credentials(index)
        proc_env = dict(env, SPEED_WORKER_ID=worker_id, SPEED_NATS_USER=user, SPEED_NATS_PASSWORD=password)
        proc = subprocess.Popen(
            [sys.executable, "scripts/run_speed_layer.py", "--interval", "60"],
            cwd=str(REPO_ROOT),
            env=proc_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            **popen_kwargs,
        )
        # Đọc stdout song song để worker không bị chặn khi pipe đầy (Windows).
        drain = threading.Thread(target=_drain, args=(proc.stdout,), daemon=True)
        drain.start()
        drains.append(drain)
        procs.append(proc)

    reader = make_reader()
    try:
        assert reader.wait_ready(timeout=8.0) is True
        deadline = time.monotonic() + 30.0
        records = {}
        while time.monotonic() < deadline:
            records = {wid: reader._read_worker_record(wid) for wid in ("speed-0", "speed-1")}
            if all(records.values()):
                break
            time.sleep(0.25)

        assert records.get("speed-0") and records.get("speed-1"), "cả hai worker phải công bố record KV"
        assert (
            records["speed-0"]["writer_session_id"] != records["speed-1"]["writer_session_id"]
        ), "mỗi process có session riêng"
        for worker_id, record in records.items():
            assert record["worker_id"] == worker_id
            assert isinstance(record["business_health"], dict) and record["business_health"]
    finally:
        for proc in procs:
            if proc.poll() is None:
                if sys.platform == "win32":
                    os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
                else:
                    proc.send_signal(signal.SIGINT)
        exits = [proc.wait(timeout=40) for proc in procs]
        # Windows: CTRL_BREAK có thể trả 0 hoặc STATUS_CONTROL_C_EXIT (cùng dung sai DoD-7).
        assert all(code in (0, 3221225786, -1073741510) for code in exits), (
            f"worker phải thoát sạch sau một tín hiệu, nhận {exits}"
        )

    try:
        after = {wid: reader._read_worker_record(wid) for wid in records}
        for worker_id in records:
            assert after[worker_id] is not None, "record còn trong TTL ngay sau khi dừng"
            assert (
                after[worker_id]["business_health"].get("status") != "stopped"
            ), "NATS chặn final-health put sau stop guard (khác SQLite)"

        pulses = {wid: after[wid]["pulse_epoch"] for wid in records}
        time.sleep(6.0)  # dài hơn nhịp heartbeat 5s
        later = {wid: reader._read_worker_record(wid) for wid in records}
        for worker_id, pulse in pulses.items():
            assert later[worker_id] is None or later[worker_id]["pulse_epoch"] == pulse, (
                "không còn nhịp heartbeat nào sau khi worker dừng"
            )
    finally:
        reader.close()

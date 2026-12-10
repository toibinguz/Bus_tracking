"""T11: kiểm chứng nhiều process + logic xuyên lớp trên broker NATS thật.

Hai writer process thật, hai reader độc lập, kill/rejoin + TTL takeover, và Serving thật
(`/api/health`, `/api/debug/incidents`, stop sạch). Không thay T12/T14; mock không thay broker.
"""

import asyncio
from datetime import datetime
import json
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

from config.system_config import TZ_HANOI
from modules.eta.serving.nats_speed_view import NatsSpeedView, NatsSpeedViewConfig
from tests.eta._nats_speed_helpers import (
    broker_urls,
    make_reader,
    reader_credentials,
    requires_broker,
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
    from modules.eta.serving.speed_poller import is_operating_hours

    start_seq = _stream_last_seq()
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

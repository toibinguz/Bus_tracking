"""Acceptance at the station ETA HTTP boundary and at the Windows launcher boundary."""

import json
import math
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from datetime import datetime
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from fastapi.testclient import TestClient

from config.system_config import TZ_HANOI
from modules.eta.serving import serving_service
from modules.eta.serving.dto import BusVehicleDTO, RouteLiveResponse
from modules.eta.serving.speed_view_store import SpeedViewStore, SpeedViewSyncer
from modules.eta.serving.timbus_client import TimBusClient


def test_first_station_eta_uses_replayed_three_and_five_minute_speeds(tmp_path, monkeypatch):
    from modules.eta.web_demo import app as web

    continuous = serving_service.BusMapServingService(load_model=False)
    route = continuous.resolve_route_id("02")
    shape = continuous._da.get_shape_points(route, "go")
    now = int(time.time())
    # Three faster intervals followed by four slower ones. This makes copying
    # one feature into the other detectable, even if both paths share that bug.
    distances = [500, 725, 950, 1175, 1265, 1355, 1445, 1535]
    samples = []
    for i, distance in enumerate(distances):
        a, b = next((a, b) for a, b in zip(shape, shape[1:]) if a[3] <= distance < b[3])
        fraction = (distance - a[3]) / (b[3] - a[3])
        epoch = now - 315 + 45 * i
        vehicle = BusVehicleDTO(
            id=701, plate="29B-777.77", route_id=route, direction=0,
            lat=a[1] + fraction * (b[1] - a[1]), lng=a[2] + fraction * (b[2] - a[2]),
            deg=math.degrees(math.atan2((b[2]-a[2])*math.cos(math.radians(a[1])), b[1]-a[1])) % 360,
            speed_kmh=15, updated_at=datetime.fromtimestamp(epoch, TZ_HANOI).isoformat(),
        )
        samples.append((epoch, vehicle))

    db_path = tmp_path / "speed_view.db"
    with closing(SpeedViewStore(db_path)) as writer:
        for epoch, vehicle in samples:
            writer.append_busmap_batch("worker", route, 0, epoch, [vehicle])
            continuous.ingest_speed_layer_vehicles(route, 0, [vehicle], epoch)

    target = next(s.station_order for s in continuous.get_route_stations(route, 0).stations
                  if s.cum_distance_m > distances[-1] + 500)

    def live(route_id, direction):
        vehicles = [samples[-1][1]] if direction == 0 else []
        return RouteLiveResponse(route_id=route_id, direction=direction, count=len(vehicles),
                                 timestamp=vehicles[0].updated_at if vehicles else "", vehicles=vehicles)

    monkeypatch.setattr(serving_service, "fetch_live_vehicles_for_route", live)
    monkeypatch.setattr(TimBusClient, "query_central_vehicles_with_status",
                        staticmethod(lambda **kwargs: ({}, 1, 0, None)))

    def first_request(service, reader):
        features_seen = []

        # Observe the actual model input without requiring a trained model artifact.
        class ModelProbe:
            available = True

            def predict_p50_with_reason(self, fields):
                features_seen.append((fields["ego_speed_avg_3min_kmh"], fields["ego_speed_avg_5min_kmh"]))
                return 120.0, None

        monkeypatch.setattr(service, "_runtime", ModelProbe())
        monkeypatch.setattr(web, "service", service)
        monkeypatch.setattr(web, "_SPEED_LAYER_MODE", "external" if reader else "disabled")
        monkeypatch.setattr(web, "speed_view_store", reader)
        monkeypatch.setattr(web, "speed_view_syncer", SpeedViewSyncer(service, reader) if reader else None)
        with TestClient(web.app) as client:
            response = client.get("/api/station-eta", params=dict(route_id=route, direction=0, station_order=target))
            assert response.status_code == 200, response.text
            assert response.json()["approaching_count"] == 1
        assert len(features_seen) == 1
        return features_seen[0]

    reference = first_request(continuous, None)
    # Allow small differences between catalog distances and the shape projection.
    assert reference == pytest.approx((3.6 * 360 / 180, 3.6 * 1035 / 315), abs=0.25)
    with closing(SpeedViewStore(db_path, read_only=True)) as reader:
        restarted = serving_service.BusMapServingService(load_model=False, speed_view_store=reader)
        assert first_request(restarted, reader) == pytest.approx(reference)


_CTRL_C = """
import ctypes, sys, time
kernel = ctypes.windll.kernel32
kernel.FreeConsole()
assert kernel.AttachConsole(int(sys.argv[1]))
assert kernel.SetConsoleCtrlHandler(None, True)
assert kernel.GenerateConsoleCtrlEvent(0, 0)  # CTRL_C_EVENT for this isolated console
time.sleep(0.3)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows console control events")
@pytest.mark.parametrize("launcher", ["run_demo.ps1", "run_speed_layer.ps1"])
def test_launcher_exits_cleanly_after_one_ctrl_c(tmp_path, launcher):
    root = Path(__file__).resolve().parents[2]
    view = tmp_path / "speed_view.db"
    is_web = launcher == "run_demo.ps1"
    args = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
            str(root / launcher), "-ViewDbPath", str(view)]
    if is_web:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        args += ["-NoBrowser", "-Port", str(port)]

    def worker_health():
        with closing(sqlite3.connect(view.as_uri() + "?mode=ro", uri=True)) as conn:
            row = conn.execute("SELECT snapshot_json FROM poller_health").fetchone()
            return json.loads(row[0])["status"] if row else None

    def ready():
        if is_web:
            with urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1) as response:
                return json.load(response)["poller"]["status"] == "waiting_external"
        return view.exists() and worker_health() in {"starting", "running", "degraded", "off_hours"}

    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    env = os.environ.copy()
    env.pop("DISABLE_SPEED_POLLER", None)
    proc = subprocess.Popen(args, cwd=root, env=env, startupinfo=startup,
                            creationflags=subprocess.CREATE_NEW_CONSOLE)
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            assert proc.poll() is None, f"{launcher} exited before readiness"
            try:
                if ready():
                    break
            except (URLError, TimeoutError, sqlite3.OperationalError):
                pass
            time.sleep(0.15)
        else:
            pytest.fail(f"{launcher} did not become ready")

        subprocess.run([sys.executable, "-c", _CTRL_C, str(proc.pid)], check=True, timeout=5)
        assert proc.wait(timeout=15) == 0
        if is_web:
            with socket.socket() as probe:
                assert probe.connect_ex(("127.0.0.1", port)) != 0
        else:
            assert worker_health() == "stopped"
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            proc.wait(timeout=10)

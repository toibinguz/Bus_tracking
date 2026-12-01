"""Global incident snapshot contract: no route filter, full geometry, cache immutability."""
import time

from fastapi.testclient import TestClient

from modules.eta.serving import BusMapServingService
from modules.eta.serving.serving_service import TOMTOM_LIVE_TTL_SEC


def _service():
    return BusMapServingService(load_model=False)


def _shape_point(svc, route, frac=0.5):
    pts = svc._da.get_shape_points(route, "go")
    return pts[int(len(pts) * frac)]


def test_global_snapshot_includes_off_route_while_route_view_excludes_it():
    svc = _service()
    route = svc.resolve_route_id("02")
    p = _shape_point(svc, route, 0.4)
    now = 1_800_000_000.0
    payload = {
        "fetched_at": None,
        "incidents": [
            {"incident_id": "on", "geometry_type": "Point", "coordinates": [p[2], p[1]],
             "delay_seconds": 60, "magnitude_of_delay": 2, "icon_category": 1},
            {"incident_id": "off", "geometry_type": "Point", "coordinates": [105.0, 10.0],
             "delay_seconds": 30, "magnitude_of_delay": 1, "icon_category": 0},
        ],
    }
    svc.ingest_live_incidents(payload, now_epoch=now)
    route_view, _ = svc.get_live_incidents_for_route(route, 0, now_epoch=now)
    assert [x.incident_id for x in route_view] == ["on"]
    snap = svc.get_live_incidents_snapshot(now_epoch=now)
    assert snap["source_available"] is True
    assert snap["count"] == 2
    assert {x["incident_id"] for x in snap["incidents"]} == {"on", "off"}
    assert snap["incidents"][0]["polylines"]


def test_snapshot_distinguishes_unavailable_empty_and_stale():
    svc = _service()
    now = 1_800_000_000.0
    fresh = svc.get_live_incidents_snapshot(now_epoch=now)
    assert fresh["source_available"] is False and fresh["count"] == 0 and fresh["stale"] is False

    svc.ingest_live_incidents({"incidents": []}, now_epoch=now)
    empty = svc.get_live_incidents_snapshot(now_epoch=now)
    assert empty["source_available"] is True and empty["count"] == 0 and empty["stale"] is False

    svc.ingest_live_incidents({"incidents": [{"incident_id": "x", "geometry_type": "Point",
                                              "coordinates": [105.8, 21.0]}]}, now_epoch=now)
    stale = svc.get_live_incidents_snapshot(now_epoch=now + TOMTOM_LIVE_TTL_SEC + 10)
    assert stale["stale"] is True and stale["count"] == 1


def test_snapshot_copy_does_not_mutate_cache_and_handles_geometry_shapes():
    svc = _service()
    now = 1_800_000_000.0
    payload = {"incidents": [
        {"incident_id": "point", "geometry_type": "Point", "coordinates": [105.8, 21.0]},
        {"incident_id": "line", "geometry_type": "LineString",
         "coordinates": [[105.80, 21.00], [105.81, 21.01]]},
        {"incident_id": "multi", "geometry_type": "MultiLineString",
         "coordinates": [[[105.80, 21.00], [105.81, 21.01]], [[105.82, 21.02], [105.83, 21.03]]]},
        {"incident_id": "none", "geometry_type": "", "coordinates": None},
    ]}
    svc.ingest_live_incidents(payload, now_epoch=now)
    first = svc.get_live_incidents_snapshot(now_epoch=now)
    assert first["count"] == 4
    assert len(first["incidents"][0]["polylines"][0]) == 1
    assert len(first["incidents"][1]["polylines"][0]) == 2
    assert len(first["incidents"][2]["polylines"]) == 2
    assert first["incidents"][3]["polylines"] == []
    first["incidents"][1]["coordinates"][0][0] = 0.0
    second = svc.get_live_incidents_snapshot(now_epoch=now)
    assert second["incidents"][1]["coordinates"][0][0] == 105.80


def test_endpoint_falls_back_to_readonly_store_when_service_has_no_snapshot(monkeypatch):
    from modules.eta.web_demo import app as web
    svc = _service()
    class Store:
        def load_incidents(self):
            return ({"fetched_at": "2020-01-01T00:00:00+07:00",
                     "incidents": [{"incident_id": "sqlite-only", "geometry_type": "Point",
                                    "coordinates": [105.8, 21.0]}]}, time.time())
    monkeypatch.setattr(web, "service", svc)
    monkeypatch.setattr(web, "speed_view_store", Store())
    client = TestClient(web.app)
    res = client.get("/api/debug/incidents")
    assert res.status_code == 200
    body = res.json()
    assert body["source_available"] is True
    assert body["count"] == 1
    assert body["incidents"][0]["incident_id"] == "sqlite-only"
    assert body["stale"] is True
    assert body["age_seconds"] > 86400


def test_endpoint_needs_no_route_and_returns_full_snapshot(monkeypatch):
    from modules.eta.web_demo import app as web
    svc = _service()
    now = time.time()
    svc.ingest_live_incidents({"incidents": [
        {"incident_id": "off", "geometry_type": "Point", "coordinates": [105.0, 10.0]},
    ]}, now_epoch=now)
    monkeypatch.setattr(web, "service", svc)
    client = TestClient(web.app)
    res = client.get("/api/debug/incidents")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 1 and body["source_available"] is True
    assert body["incidents"][0]["incident_id"] == "off"
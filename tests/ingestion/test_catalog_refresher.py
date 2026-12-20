"""Unit tests for non-destructive catalog_refresher health check and route discovery."""

from modules.ingestion.crawler import catalog_refresher


def test_refresh_is_non_destructive_and_reports_new_vehicles(monkeypatch, tmp_path):
    health_file = tmp_path / "daily_catalog_health.json"
    saved = {}
    sample_cfg = {
        "routes": [{"route_no": "02", "route_id": 2}],
        "vehicles": [
            {"id": i, "title": f"29A000{i:02d}", "routeId": 2}
            for i in range(1, 5)
        ],
    }

    monkeypatch.setattr(catalog_refresher, "DAILY_HEALTH_FILE", str(health_file))
    monkeypatch.setattr(catalog_refresher, "load_cluster_config", lambda *a: sample_cfg)
    monkeypatch.setattr(catalog_refresher, "save_cluster_config", lambda cfg, *a: saved.update(cfg))
    monkeypatch.setattr(
        catalog_refresher,
        "audit_vehicle",
        lambda vid: (
            {"id": vid, "status": "ERROR", "error": "timeout"}
            if vid == 2
            else {"id": vid, "status": "STALE", "route_id": 2, "age_h": 72.0}
            if vid == 3
            else {"id": vid, "status": "ACTIVE", "route_id": 27 if vid == 1 else 2, "age_h": 0.1}
        ),
    )
    monkeypatch.setattr(
        catalog_refresher,
        "fetch_route_buses_live_detail",
        lambda rid, direction=0: (
            ([{"Id": 999, "RouteId": 2, "VehicleNumber": "29A-999.99"}], 200, None)
            if direction == 0
            else ([], 200, None)
        ),
    )
    monkeypatch.setattr(catalog_refresher.time, "sleep", lambda *a: None)

    report = catalog_refresher.run_daily_catalog_refresh(write_config=True)

    # Even ERROR & STALE(72h) vehicles are NEVER deleted
    by_id = {v["id"]: v for v in saved["vehicles"]}
    assert {1, 2, 3, 4, 999}.issubset(by_id.keys())
    assert by_id[1]["routeId"] == 27
    assert by_id[999]["routeId"] == 2
    assert report["pruned_zombies_count"] == 0
    assert report["newly_discovered_count"] == 1
    assert health_file.exists()


def test_refresh_default_does_not_mutate_config(monkeypatch, tmp_path):
    health_file = tmp_path / "daily_catalog_health.json"
    saved_called = []
    sample_cfg = {"routes": [{"route_no": "02", "route_id": 2}], "vehicles": []}

    monkeypatch.setattr(catalog_refresher, "DAILY_HEALTH_FILE", str(health_file))
    monkeypatch.setattr(catalog_refresher, "load_cluster_config", lambda *a: sample_cfg)
    monkeypatch.setattr(catalog_refresher, "save_cluster_config", lambda *a: saved_called.append(True))
    monkeypatch.setattr(
        catalog_refresher,
        "fetch_route_buses_live_detail",
        lambda rid, direction=0: ([], 200, None),
    )
    monkeypatch.setattr(catalog_refresher.time, "sleep", lambda *a: None)

    report = catalog_refresher.run_daily_catalog_refresh()
    assert saved_called == []
    assert report["empty_routes"] == ["02"]
    assert report["error_routes"] == []

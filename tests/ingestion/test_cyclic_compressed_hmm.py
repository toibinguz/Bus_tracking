"""Tests for shared CyclicCompressedHMM (v3): Python/C++ parity, cyclic hubs, tie-break isolation, causality."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

import core_cpp.native_bridge as nb
from modules.eta.serving.dto import BusVehicleDTO
from modules.eta.serving.projection_tracker import RouteProjectionTracker
from modules.ingestion.projection.projection_boundary import ProjectableEvent, project_route_events
from modules.ingestion.projection.route_matcher import (
    CyclicCompressedHMM,
    ShapeProjectionModel,
    extract_route_interior_bounds,
)
from modules.lakehouse.pipeline.silver import normalize_bus, project_group

SHAPES = {
    "go": [(1, 21.0, 105.00, 0.0), (2, 21.0, 105.02, 2080.0)],
    "re": [(1, 21.0, 105.02, 0.0), (2, 21.0, 105.00, 2080.0)],
}
STATIONS = [
    {"route_id": 1, "direction": "go", "station_id": 10, "station_order": 0, "cum_distance_m": 0.0},
    {"route_id": 1, "direction": "go", "station_id": 11, "station_order": 1, "cum_distance_m": 200.0},
    {"route_id": 1, "direction": "go", "station_id": 12, "station_order": 2, "cum_distance_m": 1880.0},
    {"route_id": 1, "direction": "go", "station_id": 13, "station_order": 3, "cum_distance_m": 2080.0},
    {"route_id": 1, "direction": "re", "station_id": 20, "station_order": 0, "cum_distance_m": 0.0},
    {"route_id": 1, "direction": "re", "station_id": 21, "station_order": 1, "cum_distance_m": 200.0},
    {"route_id": 1, "direction": "re", "station_id": 22, "station_order": 2, "cum_distance_m": 1880.0},
    {"route_id": 1, "direction": "re", "station_id": 23, "station_order": 3, "cum_distance_m": 2080.0},
]
REFERENCE = {"routes": {"1": "01"}, "shapes": {"1": SHAPES}, "stations": STATIONS}


def _make_norm(ep_s: float, lon: float, direction: int, vid: int = 100):
    ts = datetime.fromtimestamp(1766200000 + ep_s, tz=timezone.utc).isoformat()
    raw = {
        "route_id": 1,
        "vehicle_id": vid,
        "plate": "29B00001",
        "device_update_time": ts,
        "crawled_at": ts,
        "lat": 21.0,
        "lon": lon,
        "direction": direction,
        "current_station_id": 0,
    }
    kind, row = normalize_bus(json.dumps(raw), "b1", REFERENCE)
    assert kind == "event"
    return row


def test_hub_layover_preserves_cyclic_turnaround_and_bracketing():
    # Bus completes GO -> rests 20 min (1200s > 300s!) at H_B -> departs RE with WRONG api_dir=0
    lons_dirs = [
        (0, 105.001, 0),      # H_A (s ~ 104 <= 200) -> hub brackets st_1
        (60, 105.005, 0),     # interior GO
        (120, 105.012, 0),    # interior GO
        (180, 105.017, 0),    # interior GO
        (240, 105.019, 0),    # H_B (s ~ 1976 >= 1880) -> hub brackets st_{N-2}
        (1440, 105.0195, 0),  # 20-min layover at H_B!
        (1500, 105.015, 0),   # departs RE (even with WRONG api_dir=0!)
        (1560, 105.008, 0),   # continues RE (with WRONG api_dir=0!)
    ]
    rows = [_make_norm(t, lon, d) for t, lon, d in lons_dirs]
    res = project_group((1, rows), REFERENCE)
    out = res["rows"]
    assert len(out) == len(lons_dirs)
    # Departing pings after 20-min layover are resolved as 're' despite wrong api_dir=0!
    assert out[-2]["direction"] == "re"
    assert out[-1]["direction"] == "re"
    assert out[-1]["derived_speed_kmh"] is not None
    # Hub pings carry raw_s for bracketing but NEVER produce fake terminal derived_speed_kmh
    assert out[0]["s_bus_m"] < 200.0 and out[0]["derived_speed_kmh"] is None
    assert out[4]["s_bus_m"] > 1880.0 and out[4]["derived_speed_kmh"] is None


def test_cpp_and_python_exact_parity_across_hub_and_glitches(monkeypatch):
    if not nb.is_native_available():
        pytest.skip("C++ native binary not available")
    # Include hub start, interior progress, alternating api_dir glitches, layover, turnaround
    seq = [
        (0, 105.001, 0),
        (50, 105.004, 1),   # glitch
        (100, 105.008, 0),
        (150, 105.013, 1),  # glitch
        (200, 105.017, 0),
        (250, 105.019, 0),  # H_B
        (1200, 105.019, 1), # layover
        (1260, 105.014, 0), # glitch while departing RE
        (1320, 105.009, 0), # glitch while continuing RE
        (1380, 105.004, 1),
    ]
    rows = [_make_norm(t, lon, d) for t, lon, d in seq]
    res_cpp = project_group((1, rows), REFERENCE)
    assert res_cpp["engine"] == "cpp_native"

    monkeypatch.setattr(nb, "is_native_available", lambda: False)
    res_py = project_group((1, rows), REFERENCE)
    assert res_py["engine"] == "python"

    assert len(res_cpp["rows"]) == len(res_py["rows"])
    for a, b in zip(res_cpp["rows"], res_py["rows"]):
        assert a["event_id"] == b["event_id"]
        assert a["direction"] == b["direction"]
        assert a["s_bus_m"] == b["s_bus_m"]
        assert a["cross_track_m"] == b["cross_track_m"]
        if a["derived_speed_kmh"] is None or b["derived_speed_kmh"] is None:
            assert a["derived_speed_kmh"] == b["derived_speed_kmh"]
        else:
            assert abs(a["derived_speed_kmh"] - b["derived_speed_kmh"]) <= 0.01


def test_api_dir_inversion_never_changes_non_ambiguous_decisions():
    sh_go = ShapeProjectionModel.build(SHAPES["go"])
    sh_re = ShapeProjectionModel.build(SHAPES["re"])
    bounds = extract_route_interior_bounds({0: [0, 200, 1880, 2080], 1: [0, 200, 1880, 2080]}, {0: 2080.0, 1: 2080.0})
    pings = [(0, 105.004, 0), (50, 105.007, 0), (100, 105.010, 0), (150, 105.014, 0)]

    h_clean = CyclicCompressedHMM(sh_go, sh_re, bounds_go=bounds[0], bounds_re=bounds[1])
    h_inv = CyclicCompressedHMM(sh_go, sh_re, bounds_go=bounds[0], bounds_re=bounds[1])
    outs_clean = [h_clean.update(t, 21.0, lon, d_hint=d) for t, lon, d in pings]
    outs_inv = [h_inv.update(t, 21.0, lon, d_hint=1 - d) for t, lon, d in pings]

    # Step 0 is ambiguous cold-start; steps 1..3 are kinematically decided and 100% invariant
    assert outs_clean[0].ambiguous is True
    for oc, oi in zip(outs_clean[1:], outs_inv[1:]):
        assert oc.ambiguous is False
        assert oc.dir_int == oi.dir_int == 0
        assert oc.raw_s == oi.raw_s


def test_serving_tracker_blocks_wrong_direction_ghost_ping():
    class _Geo:
        def get_shape_points(self, rid, d_str):
            return SHAPES[d_str]

        def get_corridor_stations(self, rid, d_str):
            return [(1, 11, "s1", 200.0), (2, 12, "s2", 1880.0)]

    tracker = RouteProjectionTracker(_Geo())
    for ep, lon in ((1000, 105.004), (1050, 105.008), (1100, 105.012)):
        dto = BusVehicleDTO(
            id=42, plate="29B00042", route_id=1, direction=0, lat=21.0, lng=lon,
            speed_kmh=25.0, updated_at=datetime.fromtimestamp(ep, timezone.utc).isoformat(),
        )
        out = tracker.project_vehicle(1, 0, dto, ep)
        assert out.matched_projection is not None

    # Upstream glitch reports the same eastbound bus on direction=1 (re) while still moving east!
    glitch_dto = BusVehicleDTO(
        id=42, plate="29B00042", route_id=1, direction=1, lat=21.0, lng=105.015,
        speed_kmh=25.0, updated_at=datetime.fromtimestamp(1150, timezone.utc).isoformat(),
    )
    out_re = tracker.project_vehicle(1, 1, glitch_dto, 1150)
    assert out_re.matched_projection is None
    assert out_re.projection_status == "opposite_direction"

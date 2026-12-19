"""Temporal contract tests for split_at_dates, UTC->Hanoi derivation, and baseline fit cutoffs."""
from datetime import datetime, timedelta
import json

import pytest

from modules.eta.baseline.baseline_core import extract_fit_segment_samples
from modules.eta.temporal_contract import split_at_dates
from modules.lakehouse.pipeline.silver import normalize_bus, project_vehicle_session
from modules.lakehouse.pipeline.spec import PipelineSpec


def test_trip_windows_cannot_share_label_brackets_across_splits():
    pings = [('2026-10-23', 1, 10), ('2026-10-24', 2, 20), ('2026-10-31', 3, 30), ('2026-11-01', 4, 40)]
    groups = split_at_dates(pings, ['2026-10-23', '2026-10-31'])
    assert groups == [pings[:1], pings[1:3], pings[3:]]
    assert [p for group in groups for p in group] == pings


@pytest.mark.parametrize('fit_end,expected_samples', [('2026-10-31', True), ('2026-10-23', False), ('2026-10-26', False)])
def test_validation_day_cannot_fit_earlier_baseline_even_with_utc_timestamp(fit_end, expected_samples):
    # All samples are 27 Oct in Hanoi (+07:00), although UTC ISO strings start on 26 Oct.
    start = datetime.fromisoformat('2026-10-26T20:00:00+00:00')
    stations = [(i, i + 1, str(i), float(i * 200)) for i in range(4)]
    shapes = [[0, 21.0000, 105.8400, 0.0], [1, 21.0054, 105.8400, 600.0]]
    raw_ref = {
        'routes': {'2': '02'},
        'stations': [],
        'shapes': {'2': {'go': shapes}},
    }
    norm_rows = []
    for i in range(5):
        stamp = (start + timedelta(seconds=i * 30)).isoformat()
        frac = (i * 150.0) / 600.0
        payload = json.dumps(
            dict(
                route_id=2,
                vehicle_id=1,
                plate='FIX02',
                lat=21.0000 + frac * 0.0054,
                lon=105.8400,
                device_update_time=stamp,
                crawled_at=stamp,
                direction=0,
            )
        )
        kind, row = normalize_bus(payload, 'batch-utc', raw_ref)
        assert kind == 'event'
        norm_rows.append(row)

    spec = PipelineSpec(stages=('silver',), routes=('02',), silver_start='2026-10-26')
    projected = project_vehicle_session(2, 1, norm_rows, raw_ref, spec=spec)
    assert len(projected['rows']) == 5
    assert all(r['dt'] == '2026-10-27' for r in projected['rows'])

    pings = [(r['dt'], float(r['device_epoch_s']), float(r['s_bus_m'])) for r in projected['rows']]
    samples = extract_fit_segment_samples(pings, 600.0, stations, fit_end)
    assert bool(samples) is expected_samples

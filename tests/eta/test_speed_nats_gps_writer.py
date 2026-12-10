"""T03: GPS writer NATS — envelope/kind/time khớp SQLite, PubAck seq, lỗi không bị che thành success.

Input / ACK / error được phân biệt bằng chính envelope gửi đi, seq trả về từ PubAck và
nội dung đọc lại từ stream (không cần tracing framework).
"""

from datetime import datetime
from types import SimpleNamespace

import pytest

from config.system_config import TZ_HANOI
from modules.eta.serving.dto import BusVehicleDTO
from modules.eta.serving.nats_speed_view import (
    NatsSpeedView,
    NatsSpeedViewConfig,
    NatsSpeedViewError,
)
from modules.eta.serving.speed_view_store import SpeedViewStore
from tests.eta._nats_speed_helpers import (
    broker_urls,
    fetch_all_gps,
    gps_stream_count,
    reader_credentials,
    requires_broker,
    worker_credentials,
)

OBSERVED_EPOCH = 1_766_000_000.0
ROUTE_ID = 7


def _vehicle(route_id: int, direction: int, plate: str, epoch: float, vehicle_id: int = 701) -> BusVehicleDTO:
    return BusVehicleDTO(
        id=vehicle_id,
        plate=plate,
        route_id=route_id,
        direction=direction,
        lat=21.0,
        lng=105.8,
        deg=90.0,
        speed_kmh=15.0,
        updated_at=datetime.fromtimestamp(epoch, TZ_HANOI).isoformat(),
    )


def _writer(user: str, password: str, worker_id: str) -> NatsSpeedView:
    return NatsSpeedView(
        NatsSpeedViewConfig(
            urls=broker_urls(), role="writer", user=user, password=password, worker_id=worker_id
        )
    )


def _sqlite_row(store: SpeedViewStore) -> dict:
    batches, *_ = store.fetch_batches_since(0, None, min_epoch=0.0)
    return batches[-1]


@requires_broker
def test_two_writers_share_stream_and_payload_matches_sqlite(tmp_path):
    session_a, session_b = "sess-w0", "sess-w1"
    w0_user, w0_password = worker_credentials(0)
    w1_user, w1_password = worker_credentials(1)
    writer_a = _writer(w0_user, w0_password, "speed-0")
    writer_b = _writer(w1_user, w1_password, "speed-1")
    store = SpeedViewStore(tmp_path / "speed_view.db")
    try:
        assert writer_a.wait_ready(timeout=8.0) is True
        assert writer_b.wait_ready(timeout=8.0) is True
        before = gps_stream_count()

        v_go = _vehicle(ROUTE_ID, 0, "29B-777.01", OBSERVED_EPOCH)
        v_re = _vehicle(ROUTE_ID, 1, "29B-777.02", OBSERVED_EPOCH + 3.0, vehicle_id=702)
        bm_v = _vehicle(ROUTE_ID, 0, "29B-777.03", OBSERVED_EPOCH + 5.0, vehicle_id=703)
        tb_rec = SimpleNamespace(
            plate="29B-777.03",
            route="07",
            speed_kmh=21.5,
            latitude=21.01,
            longitude=105.81,
            fetch_timestamp="2026-12-10T01:00:00+07:00",
        )

        # Input: hai writer (session + direction khác nhau) cùng ghi vào một stream.
        seq_go = writer_a.append_busmap_batch(session_a, ROUTE_ID, 0, OBSERVED_EPOCH, [v_go])
        seq_re = writer_b.append_busmap_batch(session_b, ROUTE_ID, 1, OBSERVED_EPOCH + 3.0, [v_re])
        seq_tb = writer_a.append_timbus_hit(session_a, ROUTE_ID, 0, bm_v, tb_rec, OBSERVED_EPOCH + 5.0)

        # ACK: seq lấy từ PubAck và tăng đơn điệu theo stream.
        assert 0 < seq_go < seq_re < seq_tb
        assert gps_stream_count() == before + 3

        by_seq = dict(fetch_all_gps())
        assert set(by_seq) >= {seq_go, seq_re, seq_tb}

        go_record = by_seq[seq_go]
        assert go_record["writer_session_id"] == session_a
        assert go_record["kind"] == "busmap_route"
        assert go_record["route_id"] == ROUTE_ID
        assert go_record["dir_int"] == 0
        assert go_record["observed_epoch"] == OBSERVED_EPOCH
        assert go_record["payload"] == [v_go.model_dump(mode="json")]

        re_record = by_seq[seq_re]
        assert re_record["writer_session_id"] == session_b
        assert re_record["dir_int"] == 1
        assert re_record["observed_epoch"] == OBSERVED_EPOCH + 3.0

        tb_record = by_seq[seq_tb]
        assert tb_record["kind"] == "timbus_hit"
        assert tb_record["observed_epoch"] == OBSERVED_EPOCH + 5.0
        assert tb_record["payload"]["bm_v"] == bm_v.model_dump(mode="json")
        assert tb_record["payload"]["tb_rec"]["plate"] == "29B-777.03"

        # Cùng contract với SQLite: payload/kind/time/direction/session phải khớp từng field.
        store.append_busmap_batch(session_a, ROUTE_ID, 0, OBSERVED_EPOCH, [v_go])
        sqlite_go = _sqlite_row(store)
        for field in ("writer_session_id", "kind", "route_id", "dir_int", "observed_epoch", "payload"):
            assert go_record[field] == sqlite_go[field], f"lệch field {field} giữa NATS và SQLite"

        store.append_timbus_hit(session_a, ROUTE_ID, 0, bm_v, tb_rec, OBSERVED_EPOCH + 5.0)
        sqlite_tb = _sqlite_row(store)
        for field in ("writer_session_id", "kind", "route_id", "dir_int", "observed_epoch", "payload"):
            assert tb_record[field] == sqlite_tb[field], f"lệch field {field} giữa NATS và SQLite"
    finally:
        writer_a.close()
        writer_b.close()
        store.close()


@requires_broker
def test_empty_vehicles_writes_nothing_and_returns_zero():
    user, password = worker_credentials(0)
    writer = _writer(user, password, "speed-0")
    try:
        assert writer.wait_ready(timeout=8.0) is True
        before = gps_stream_count()
        assert writer.append_busmap_batch("sess-empty", ROUTE_ID, 0, OBSERVED_EPOCH, []) == 0
        assert gps_stream_count() == before
    finally:
        writer.close()


@requires_broker
def test_publish_denied_raises_and_writes_nothing():
    # Credential reader không có ACL publish `speed.gps.*` -> mô phỏng lỗi persist.
    user, password = reader_credentials()
    writer = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=broker_urls(), role="reader", user=user, password=password, op_timeout_sec=3.0
        )
    )
    try:
        assert writer.wait_ready(timeout=8.0) is True
        before = gps_stream_count()
        vehicle = _vehicle(ROUTE_ID, 0, "29B-777.09", OBSERVED_EPOCH)
        with pytest.raises(NatsSpeedViewError) as excinfo:
            writer.append_busmap_batch("sess-denied", ROUTE_ID, 0, OBSERVED_EPOCH, [vehicle])
        assert "permission" in str(excinfo.value).lower()
        assert gps_stream_count() == before
    finally:
        writer.close()


@requires_broker
def test_oversize_payload_raises_and_writes_nothing():
    user, password = worker_credentials(0)
    writer = _writer(user, password, "speed-0")
    try:
        assert writer.wait_ready(timeout=8.0) is True
        before = gps_stream_count()
        oversize = [{"plate": "29B-OVER", "pad": "x" * 1_100_000}]
        with pytest.raises(Exception) as excinfo:
            writer.append_busmap_batch("sess-oversize", ROUTE_ID, 0, OBSERVED_EPOCH, oversize)
        assert "message size exceeds maximum allowed" in str(excinfo.value)
        assert gps_stream_count() == before
    finally:
        writer.close()

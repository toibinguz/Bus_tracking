"""T04: reader NATS — hai reader độc lập, cursor an toàn, một page, poison/min_epoch/generation.

Record của mỗi lượt chạy mang session riêng (`RUN_TAG`) để test không phụ thuộc record còn lại
trong stream từ lần chạy trước.
"""

from datetime import datetime, timezone
from types import SimpleNamespace
import time
from uuid import uuid4

import pytest

from modules.eta.serving.nats_speed_view import NatsSpeedView, NatsSpeedViewConfig
from tests.eta._nats_speed_helpers import (
    make_reader,
    make_writer,
    publish_raw,
    requires_broker,
    requires_nats_py,
    vehicle,
)

OBSERVED_EPOCH = 1_766_000_000.0
RUN_TAG = uuid4().hex[:8]
ROUTE_A = 11
ROUTE_POISON = 12
ROUTE_FILTERED = 13
ROUTE_PAGE = 14
ROUTE_GEN = 15


def _session(name: str) -> str:
    return f"{name}-{RUN_TAG}"


def _drain(view, match, *, min_epoch=0.0, max_calls=50):
    """Đọc nhiều page theo cursor an toàn; trả record khớp `match` theo thứ tự stream."""
    cursor, session, db_id = 0, None, None
    collected = []
    for _ in range(max_calls):
        previous = cursor
        batches, cursor, session, db_id, _reset = view.fetch_batches_since(cursor, session, min_epoch, db_id)
        collected.extend(batch for batch in batches if match(batch))
        if view._reader_exhausted:
            break
        if cursor == previous and not batches:
            break
    return collected, cursor, db_id


def _by_session(session: str):
    return lambda batch: batch["writer_session_id"] == session


@requires_broker
def test_two_readers_receive_whole_log_in_stream_order():
    session_a, session_b = _session("t04-a"), _session("t04-b")
    writer_a, writer_b = make_writer(0, "speed-0"), make_writer(1, "speed-1")
    reader_a, reader_b = make_reader(), make_reader()
    try:
        for view in (writer_a, writer_b, reader_a, reader_b):
            assert view.wait_ready(timeout=8.0) is True

        published = []
        for index in range(3):
            v = vehicle(ROUTE_A, 0, f"T04-A{index}", OBSERVED_EPOCH + index, vehicle_id=801 + index)
            published.append((writer_a.append_busmap_batch(session_a, ROUTE_A, 0, OBSERVED_EPOCH + index, [v]), v))
        for index in range(2):
            v = vehicle(ROUTE_A, 1, f"T04-B{index}", OBSERVED_EPOCH + 10 + index, vehicle_id=811 + index)
            published.append(
                (writer_b.append_busmap_batch(session_b, ROUTE_A, 1, OBSERVED_EPOCH + 10 + index, [v]), v)
            )

        for reader in (reader_a, reader_b):
            collected, _, _ = _drain(
                reader, lambda b: b["writer_session_id"] in (session_a, session_b)
            )
            seqs = [batch["seq"] for batch in collected]
            assert seqs == sorted(seqs), "reader phải nhận theo thứ tự stream"
            assert seqs == [seq for seq, _ in published], "mỗi reader nhận đủ toàn log, không bị chia"
            assert [batch["writer_session_id"] for batch in collected] == [session_a] * 3 + [session_b] * 2
            assert [batch["dir_int"] for batch in collected] == [0, 0, 0, 1, 1]
            assert [batch["payload"][0]["plate"] for batch in collected] == [v.plate for _, v in published]
    finally:
        for view in (writer_a, writer_b, reader_a, reader_b):
            view.close()


@requires_broker
def test_partial_prefix_kept_and_poison_does_not_advance_cursor():
    writer, reader = make_writer(0, "speed-0"), make_reader()
    session = _session("t04-p")
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True

        v1 = vehicle(ROUTE_POISON, 0, "T04-P1", OBSERVED_EPOCH)
        seq_before = writer.append_busmap_batch(session, ROUTE_POISON, 0, OBSERVED_EPOCH, [v1])
        seq_poison = publish_raw(ROUTE_POISON, b'{"kind": "busmap_route"')  # JSON hỏng
        v2 = vehicle(ROUTE_POISON, 0, "T04-P2", OBSERVED_EPOCH + 5.0)
        seq_after = writer.append_busmap_batch(session, ROUTE_POISON, 0, OBSERVED_EPOCH + 5.0, [v2])

        def mine_of(batches):
            return [b for b in batches if b["route_id"] == ROUTE_POISON and b["seq"] >= seq_before]

        batches, _new_seq, session_seen, db_id, _reset = reader.fetch_batches_since(seq_before - 1, None, 0.0)
        mine = mine_of(batches)
        assert [batch["seq"] for batch in mine] == [seq_before, seq_poison, seq_after]
        assert mine[1]["decode_error"], "record poison phải nổi lên kèm decode_error"
        assert mine[1]["payload"] is None

        # Service dừng tại poison nên cursor an toàn chỉ tới record hợp lệ trước đó.
        safe_cursor = mine[0]["seq"]
        assert safe_cursor < seq_poison

        second, new_seq2, _s2, _db2, _r2 = reader.fetch_batches_since(
            safe_cursor, session_seen, 0.0, db_id
        )
        mine2 = mine_of(second)
        assert mine2 and mine2[0]["seq"] == seq_poison, "phần chưa apply (poison) phải được giữ lại"
        assert mine2[0]["decode_error"]
        assert new_seq2 >= seq_poison
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_min_epoch_filter_still_advances_scan_progress():
    writer, reader = make_writer(0, "speed-0"), make_reader()
    session = _session("t04-f")
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True

        old_epoch = 1_000.0
        seq_old = writer.append_busmap_batch(
            session, ROUTE_FILTERED, 0, old_epoch, [vehicle(ROUTE_FILTERED, 0, "T04-F1", old_epoch)]
        )

        # min_epoch cao hơn mọi record hiện có: record hợp lệ bị lọc, scan vẫn phải tiến.
        batches, new_seq, _session_seen, _db_id, reset = reader.fetch_batches_since(
            seq_old - 1, None, min_epoch=2_000_000_000.0
        )
        assert [b for b in batches if b["writer_session_id"] == session] == []
        assert all(
            b.get("decode_error") is not None or b["observed_epoch"] >= 2_000_000_000.0 for b in batches
        ), "record giải được mà dưới min_epoch thì không được trả về page"
        assert new_seq >= seq_old, "scan phải tiến dù replayed = 0"
        assert reader._reader_scanned_seq >= seq_old
        assert reset is False

        collected, _cursor, _db_id2 = _drain(reader, _by_session(session), min_epoch=OBSERVED_EPOCH)
        assert collected == [], "record cũ bị min_epoch lọc không được xuất hiện lại"
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_page_limit_and_continuation_without_gaps_or_duplicates():
    writer, reader = make_writer(0, "speed-0"), make_reader(page_size=2)
    session = _session("t04-pg")
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True

        expected = []
        for index in range(5):
            v = vehicle(ROUTE_PAGE, 0, f"T04-PG{index}", OBSERVED_EPOCH + index)
            expected.append(writer.append_busmap_batch(session, ROUTE_PAGE, 0, OBSERVED_EPOCH + index, [v]))

        cursor, session_seen, db_id = expected[0] - 1, None, None
        collected = []
        for _ in range(40):
            batches, cursor, session_seen, db_id, _reset = reader.fetch_batches_since(
                cursor, session_seen, 0.0, db_id
            )
            assert len(batches) <= 2, "chỉ một page chờ apply"
            assert len(reader._pending) <= 2, "buffer nội bộ tối đa một page"
            collected.extend(b for b in batches if b["writer_session_id"] == session)
            if len(collected) >= len(expected):
                break
        assert [batch["seq"] for batch in collected] == expected, "không mất/không trùng giữa các page"
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_generation_stable_across_writer_sessions_and_reset_on_other_generation():
    session_a, session_b = _session("t04-g1"), _session("t04-g2")
    writer_a, writer_b, reader = make_writer(0, "speed-0"), make_writer(1, "speed-1"), make_reader()
    try:
        for view in (writer_a, writer_b, reader):
            assert view.wait_ready(timeout=8.0) is True

        _b, _n, _s, db_id, reset = reader.fetch_batches_since(0, None, 0.0)
        assert reset is False and db_id

        seq_g1 = writer_a.append_busmap_batch(
            session_a, ROUTE_GEN, 0, OBSERVED_EPOCH, [vehicle(ROUTE_GEN, 0, "T04-G1", OBSERVED_EPOCH)]
        )
        batches, cursor, session_seen, db_id_2, reset_2 = reader.fetch_batches_since(seq_g1 - 1, None, 0.0, db_id)
        assert db_id_2 == db_id, "writer session mới không đổi generation"
        assert reset_2 is False

        writer_b.append_busmap_batch(
            session_b,
            ROUTE_GEN,
            1,
            OBSERVED_EPOCH + 1.0,
            [vehicle(ROUTE_GEN, 1, "T04-G2", OBSERVED_EPOCH + 1.0, 902)],
        )
        batches_3, cursor_3, session_3, db_id_3, reset_3 = reader.fetch_batches_since(
            cursor, session_seen, 0.0, db_id_2
        )
        assert db_id_3 == db_id and reset_3 is False
        # Giữ batch A đã đọc; chỉ đọc tiếp (forward) để chờ batch B hiện ra khi replica trễ.
        # Truyền `None` cho session_seen để không lọc mất writer session đã thấy trước đó.
        follow = list(batches_3)
        deadline = time.time() + 20.0
        while (
            not any(b["writer_session_id"] == session_b for b in follow)
            and time.time() < deadline
        ):
            time.sleep(0.5)
            follow, _c, _s, _d, _r = reader.fetch_batches_since(cursor, None, 0.0, db_id_2)
        seen_sessions = {
            b["writer_session_id"]
            for b in (batches + follow)
            if b["writer_session_id"] in (session_a, session_b)
        }
        assert seen_sessions == {session_a, session_b}, "hai writer session cùng một log, không reset"

        _b4, _n4, _s4, _db4, reset_4 = reader.fetch_batches_since(
            cursor_3, session_3, 0.0, "SPEED_GPS:generation-khac"
        )
        assert reset_4 is True, "db_id khác => reset"

        _b5, _n5, _s5, _db5, reset_5 = reader.fetch_batches_since(10**9, session_3, 0.0, db_id_3)
        assert reset_5 is True, "cursor vượt last_seq của stream => reset"
    finally:
        writer_a.close()
        writer_b.close()
        reader.close()


@requires_broker
def test_empty_stream_after_retention_advances_cursor_and_marks_exhausted(monkeypatch):
    """Retention xoá hết message nhưng NATS giữ sequence: messages=0, first_seq=11, last_seq=10.

    Metadata được giả lập vì stream đã provision có max_age 3600s (không thể chờ hết hạn trong test
    và không được purge/delete dữ liệu dùng chung).
    """
    reader = make_reader()
    fetch_calls = []

    async def fake_info(_client):
        return SimpleNamespace(
            created=datetime(2026, 12, 10, 4, 0, 0, tzinfo=timezone.utc),
            state=SimpleNamespace(messages=0, first_seq=11, last_seq=10),
        )

    async def fake_fetch(*_args, **_kwargs):
        fetch_calls.append(1)
        raise AssertionError("không được fetch khi metadata đã chứng minh hết record tới target")

    try:
        assert reader.wait_ready(timeout=8.0) is True
        monkeypatch.setattr(reader, "_stream_info_op", fake_info)
        monkeypatch.setattr(reader, "_fetch_page_op", fake_fetch)

        db_id, session = None, None
        for _ in range(3):  # tái hiện 3 lượt liên tiếp như báo lỗi
            batches, cursor, session, db_id, reset = reader.fetch_batches_since(0, session, 0.0, db_id)
            assert batches == []
            assert cursor == 10, "cursor phải tiến tới target theo metadata"
            assert reset is False
            assert reader._reader_exhausted is True
            assert reader._reader_target_seq == 10
        assert fetch_calls == [], "không được fetch/timeout lặp lại khi kho rỗng"
    finally:
        reader.close()


@requires_broker
def test_fetch_error_keeps_incomplete_even_when_stream_has_records(monkeypatch):
    reader = make_reader()

    async def fake_info(_client):
        return SimpleNamespace(
            created=datetime(2026, 12, 10, 4, 0, 0, tzinfo=timezone.utc),
            state=SimpleNamespace(messages=5, first_seq=1, last_seq=99),
        )

    async def failing_fetch(*_args, **_kwargs):
        raise TimeoutError("fetch timeout giả lập")

    try:
        assert reader.wait_ready(timeout=8.0) is True
        monkeypatch.setattr(reader, "_stream_info_op", fake_info)
        monkeypatch.setattr(reader, "_fetch_page_op", failing_fetch)

        batches, cursor, session, db_id, reset = reader.fetch_batches_since(0, None, 0.0)
        assert batches == []
        assert cursor == 0, "fetch lỗi không được tiến cursor"
        assert reset is False
        assert reader._reader_exhausted is False, "timeout không phải bằng chứng hết dữ liệu"
    finally:
        reader.close()


@requires_nats_py
def test_metadata_failure_is_not_empty_success():
    view = NatsSpeedView(
        NatsSpeedViewConfig(
            urls=("nats://127.0.0.1:1",),
            role="reader",
            dial_timeout_sec=0.3,
            reconnect_wait_sec=0.2,
            op_timeout_sec=0.5,
        )
    )
    try:
        assert view.wait_ready(timeout=1.0) is False
        result = view.fetch_batches_since(7, "sess-1", 0.0, "db-1")
        assert result == ([], 7, "sess-1", "db-1", False), "metadata lỗi không được thành empty-success"
        assert view._reader_exhausted is False
        assert view._reader_target_seq == 0
    finally:
        view.close()

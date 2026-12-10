"""T09: drain bootstrap Serving trên backend phân trang — multi-page, rỗng/filter/poison/retention/deadline.

Chỉ phần *điều khiển cursor/batch_error* của Serving được mô phỏng (`_StubSyncService`); store,
broker và adapter là thật. Mỗi ca tự chốt `start_cursor` quanh record của mình nên không phụ thuộc
record còn lại trong stream.
"""

from datetime import datetime, timezone
from types import SimpleNamespace
import time

from modules.eta.serving.speed_view_store import SpeedViewSyncer
from tests.eta._nats_speed_helpers import (
    make_reader,
    make_writer,
    publish_raw,
    requires_broker,
    vehicle,
)

NOW = time.time()
ROUTE = 21


class _StubSyncService:
    """Mô phỏng luật cursor/batch_error của `BusMapServingService.sync_from_speed_view`."""

    def __init__(self, store, now_fn=time.time, start_cursor: int = 0, min_epoch_offset: float = 3600.0):
        self.store = store
        self._now_fn = now_fn
        self._min_epoch_offset = float(min_epoch_offset)
        self._speed_view_last_seq = int(start_cursor)
        self._speed_view_session_id = None
        self._speed_view_db_id = None
        self._speed_view_batch_error = None
        self.calls = []
        self.applied = []
        self.resets = []

    def sync_from_speed_view(self, now_epoch=None) -> int:
        now_ts = float(self._now_fn() if now_epoch is None else now_epoch)
        self.calls.append(now_ts)
        batches, new_seq, session, db_id, reset = self.store.fetch_batches_since(
            self._speed_view_last_seq,
            self._speed_view_session_id,
            min_epoch=now_ts - self._min_epoch_offset,
            known_db_id=self._speed_view_db_id,
        )
        if reset:
            self._speed_view_last_seq = 0
            self.resets.append(now_ts)
        applied = 0
        self._speed_view_batch_error = None
        for batch in batches:
            if batch.get("decode_error") is not None:
                self._speed_view_batch_error = {"seq": batch["seq"], "error": batch["decode_error"]}
                break
            self.applied.append(batch["seq"])
            self._speed_view_last_seq = batch["seq"]
            applied += 1
        if self._speed_view_batch_error is None and new_seq > self._speed_view_last_seq:
            self._speed_view_last_seq = new_seq
        if session is not None:
            self._speed_view_session_id = session
        if db_id is not None:
            self._speed_view_db_id = db_id
        return applied


def _publish(writer, session, epochs, start_index=0):
    seqs = []
    for offset, epoch in enumerate(epochs):
        v = vehicle(ROUTE, 0, f"T09-{session}-{start_index + offset}", epoch, vehicle_id=900 + start_index + offset)
        seqs.append(writer.append_busmap_batch(session, ROUTE, 0, epoch, [v]))
    return seqs


@requires_broker
def test_drain_reaches_target_across_pages():
    writer, reader = make_writer(0, "speed-0"), make_reader(page_size=2)
    session = f"t09-multi-{int(NOW)}"
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        seqs = _publish(writer, session, [NOW - 30 + i for i in range(5)])

        service = _StubSyncService(reader, start_cursor=min(seqs) - 1)
        rounds = []
        original_fetch = reader.fetch_batches_since

        def _counting_fetch(*args, **kwargs):
            rounds.append(args[0])
            return original_fetch(*args, **kwargs)

        reader.fetch_batches_since = _counting_fetch
        syncer = SpeedViewSyncer(service, reader)
        try:
            replayed = syncer.start()
        finally:
            syncer.stop()

        assert replayed == len(seqs), "drain phải apply đủ record của mình"
        assert len(rounds) >= 3, "phải đọc nhiều page (page_size=2, 5 record)"
        assert service.applied == sorted(service.applied), "apply theo thứ tự stream"
        assert set(seqs) <= set(service.applied)
        assert service._speed_view_last_seq >= max(seqs), "cursor tới target"
        assert service._speed_view_batch_error is None
        assert reader._reader_scanned_seq >= max(seqs), "broker đã scan ít nhất tới record của ca này"
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_target_zero_completes_once_while_metadata_error_stays_incomplete(monkeypatch):
    reader = make_reader()
    service = _StubSyncService(reader)
    try:
        assert reader.wait_ready(timeout=8.0) is True

        async def _empty_info(_client):
            return SimpleNamespace(
                created=datetime(2026, 12, 10, 4, 0, 0, tzinfo=timezone.utc),
                state=SimpleNamespace(messages=0, first_seq=1, last_seq=0),
            )

        monkeypatch.setattr(reader, "_stream_info_op", _empty_info)
        syncer = SpeedViewSyncer(service, reader)
        try:
            assert syncer.start() == 0
        finally:
            syncer.stop()
        assert len(service.calls) == 1, "target 0 với metadata thành công -> complete sau một lượt"
        assert reader._reader_exhausted is True

        async def _broken_info(_client):
            raise RuntimeError("metadata lỗi giả lập")

        monkeypatch.setattr(reader, "_stream_info_op", _broken_info)
        service2 = _StubSyncService(reader)
        syncer2 = SpeedViewSyncer(service2, reader)
        try:
            assert syncer2.start() == 0
        finally:
            syncer2.stop()
        assert reader._reader_exhausted is False, "metadata lỗi không được giả thành target 0"
        assert service2._speed_view_last_seq == 0
    finally:
        reader.close()


@requires_broker
def test_page_fully_filtered_by_min_epoch_still_completes():
    writer, reader = make_writer(0, "speed-0"), make_reader(page_size=3)
    session = f"t09-filter-{int(NOW)}"
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        seqs = _publish(writer, session, [NOW - 7200 + i for i in range(3)])

        # min_epoch đặt trên mọi record -> cả page bị lọc nhưng scan vẫn phải tiến.
        service = _StubSyncService(reader, start_cursor=min(seqs) - 1, min_epoch_offset=-1_000_000_000.0)
        syncer = SpeedViewSyncer(service, reader)
        try:
            replayed = syncer.start()
        finally:
            syncer.stop()

        assert replayed == 0, "cả page bị min_epoch lọc: replayed = 0"
        assert service.applied == []
        assert service._speed_view_last_seq >= max(seqs), "cursor vẫn tiến dù replayed = 0"
        assert service._speed_view_batch_error is None
        assert reader._reader_exhausted is True, "replayed==0 không phải EOF nhưng vẫn complete khi tới target"
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_valid_prefix_then_poison_is_incomplete_and_keeps_prefix():
    writer, reader = make_writer(0, "speed-0"), make_reader(page_size=5)
    session = f"t09-poison-{int(NOW)}"
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        good_seq = _publish(writer, session, [NOW - 20])[0]
        poison_seq = publish_raw(ROUTE, b'{"kind": "busmap_route"')
        bad_seq = _publish(writer, session, [NOW - 10], start_index=1)[0]

        service = _StubSyncService(reader, start_cursor=good_seq - 1)
        syncer = SpeedViewSyncer(service, reader)
        try:
            replayed = syncer.start()
        finally:
            syncer.stop()

        assert replayed == 1, "chỉ prefix hợp lệ được apply"
        assert service.applied == [good_seq]
        assert service._speed_view_batch_error is not None, "poison làm drain incomplete"
        assert service._speed_view_last_seq == good_seq < poison_seq, "cursor không vượt poison"
        assert bad_seq > poison_seq

        batches, *_ = reader.fetch_batches_since(service._speed_view_last_seq, None, 0.0)
        window = [b["seq"] for b in batches if b["seq"] >= poison_seq]
        assert window and window[0] == poison_seq, "poison phải được trả lại đúng seq, không bị skip"
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_producer_append_during_drain_is_bounded_and_tail_catches_up():
    writer, reader = make_writer(0, "speed-0"), make_reader(page_size=2)
    session = f"t09-append-{int(NOW)}"
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        first = _publish(writer, session, [NOW - 30, NOW - 25, NOW - 20])

        service = _StubSyncService(reader, start_cursor=min(first) - 1)
        appended = []
        original_fetch = reader.fetch_batches_since
        state = {"published": False}
        rounds = []

        def _append_on_second_round(*args, **kwargs):
            rounds.append(args[0])
            result = original_fetch(*args, **kwargs)
            if not state["published"]:
                state["published"] = True
                appended.extend(_publish(writer, session, [NOW - 15, NOW - 10], start_index=3))
            return result

        reader.fetch_batches_since = _append_on_second_round
        syncer = SpeedViewSyncer(service, reader)
        try:
            syncer.start()
        finally:
            syncer.stop()

        assert len(rounds) <= 8, "drain không đuổi vô hạn theo producer mới"
        assert set(first) <= set(service.applied)
        assert service.resets == [], "generation không đổi nên không reset"

        reader.fetch_batches_since = original_fetch
        for _ in range(10):
            service.sync_from_speed_view()
        assert set(appended) <= set(service.applied), "phần append sau bootstrap do tail nền nhận"
    finally:
        writer.close()
        reader.close()


@requires_broker
def test_deadline_exhausted_is_incomplete_then_background_recovers():
    writer, reader = make_writer(0, "speed-0"), make_reader(page_size=1)
    session = f"t09-deadline-{int(NOW)}"
    try:
        assert writer.wait_ready(timeout=8.0) is True
        assert reader.wait_ready(timeout=8.0) is True
        seqs = _publish(writer, session, [NOW - 30 + i for i in range(4)])

        original_fetch = reader.fetch_batches_since

        def _slow_fetch(*args, **kwargs):
            time.sleep(0.06)
            return original_fetch(*args, **kwargs)

        reader.fetch_batches_since = _slow_fetch
        service = _StubSyncService(reader, start_cursor=min(seqs) - 1)
        syncer = SpeedViewSyncer(service, reader, bootstrap_budget_sec=0.1)
        try:
            replayed = syncer.start()
        finally:
            syncer.stop()

        assert replayed < len(seqs), f"drain phải dừng vì hết budget, replayed={replayed}"
        assert service._speed_view_batch_error is None, "hết budget không phải batch lỗi"

        reader.fetch_batches_since = original_fetch
        for _ in range(20):
            service.sync_from_speed_view()
        assert service._speed_view_last_seq >= max(seqs), "background phải phục hồi hết log"
        assert service.resets == []
    finally:
        writer.close()
        reader.close()

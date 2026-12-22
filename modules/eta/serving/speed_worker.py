"""Standalone CLI Worker cho Speed Layer (tách biệt hoàn toàn khỏi FastAPI/Uvicorn)."""

import argparse
import os
from pathlib import Path
import signal
import sys
import threading
from typing import Any, Optional, Tuple
from uuid import uuid4

from modules.eta.serving.serving_service import BusMapServingService
from modules.eta.serving.speed_poller import SPEED_POLL_INTERVAL_SEC, SpeedLayerPoller
from modules.eta.serving.speed_view_backend import create_speed_view, resolve_speed_view_backend
from modules.eta.serving.speed_view_store import SpeedViewStore, default_speed_view_db_path


def create_worker_speed_view(
    db_path: Optional[str], view_db_path: Optional[str], process_session: Optional[str] = None
) -> Tuple[Any, Optional[Any], Optional[Path]]:
    """Tạo store writer theo `SPEED_VIEW_BACKEND`; trả `(store, membership, view_db)`.

    - `sqlite` (mặc định): giữ nguyên CLI `--view-db`/`--db-path` và thứ tự ưu tiên đường dẫn hiện có.
    - `nats`: dùng factory T02 cho vai trò writer; adapter vừa là store vừa là nguồn membership.
    """
    if resolve_speed_view_backend() == "sqlite":
        resolved = (
            Path(view_db_path).expanduser().resolve() if view_db_path else default_speed_view_db_path(db_path)
        )
        return SpeedViewStore(resolved, read_only=False), None, resolved

    store = create_speed_view(role="writer", serving_db_path=db_path, process_session=process_session)
    return store, store, None


def run_worker(
    db_path: Optional[str] = None,
    view_db_path: Optional[str] = None,
    poll_interval_sec: float = SPEED_POLL_INTERVAL_SEC,
    writer_session_id: Optional[str] = None,
) -> int:
    """Khởi chạy vòng lặp Speed Layer độc lập cho tới khi nhận SIGINT/SIGTERM."""
    session = writer_session_id or uuid4().hex
    store, membership, resolved_view_db = create_worker_speed_view(db_path, view_db_path, session)
    service = BusMapServingService(db_path=db_path, load_model=False)
    poller = SpeedLayerPoller(
        service,
        poll_interval_sec=poll_interval_sec,
        view_store=store,
        writer_session_id=session,
        membership=membership,
    )

    stop_event = threading.Event()

    def _request_stop(_signum, _frame) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _request_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _request_stop)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _request_stop)

    route_count = len(service.get_poller_route_ids())
    if resolved_view_db is not None:
        print(f"[SpeedWorker] View DB: {resolved_view_db} | routes={route_count}", flush=True)
        hyd = poller.hydrate_from_store(lookback_sec=600.0)
        if hyd["batches"] > 0:
            print(
                f"[SpeedWorker] Hydrated {hyd['batches']} batches "
                f"({hyd['vehicles']} active vehicles / {hyd['routes']} routes, last 10m) from speed_view.db",
                flush=True,
            )
    else:
        print(
            f"[SpeedWorker] Backend={resolve_speed_view_backend()} "
            f"worker={os.environ.get('SPEED_WORKER_ID')} routes={route_count}",
            flush=True,
        )
    poller.start()
    try:
        while not stop_event.is_set():
            stop_event.wait(0.5)
    except KeyboardInterrupt:
        stop_event.set()
    finally:
        worker_thread = poller._thread
        # Bật stop guard trước mọi bước chờ: poller ngừng nhận việc mới ngay, rồi mới chặn
        # heartbeat/final-health put mới (NATS) và join các thread hữu hạn.
        poller.request_stop()
        if membership is not None:
            store.begin_shutdown()
        poller.stop(timeout=0.5)
        try:
            store.save_health(session, os.getpid(), poller.get_health_snapshot(), poller._now_fn())
        except Exception:
            pass
        if worker_thread is None or not worker_thread.is_alive():
            store.close()
        if membership is not None:
            # NATS: thoát HỮU HẠN. Thread non-daemon của ThreadPoolExecutor (TimBus) hoặc HTTP đang
            # bay không được giữ interpreter ở atexit — nếu bị giữ, process còn sống và heartbeat
            # vẫn gia hạn TTL sau khi đã stop. Mọi tài nguyên sở hữu đã đóng/ghi health ở trên.
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(0)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Hanoi Bus Speed Layer Standalone Worker (45s)")
    parser.add_argument("--db-path", default=os.environ.get("SERVING_DB_PATH") or None, help="Đường dẫn Serving SQLite DB")
    parser.add_argument("--view-db", default=os.environ.get("SPEED_VIEW_DB_PATH") or None, help="Đường dẫn Speed View WAL DB")
    parser.add_argument("--interval", type=float, default=SPEED_POLL_INTERVAL_SEC, help="Chu kỳ quét Speed Layer (giây)")
    args = parser.parse_args()
    sys.exit(run_worker(db_path=args.db_path, view_db_path=args.view_db, poll_interval_sec=args.interval))


if __name__ == "__main__":
    main()

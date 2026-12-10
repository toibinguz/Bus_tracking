"""
Step 3.4 — Speed Layer Background Poller (chu kỳ 45s).
Module: modules/eta/serving/speed_poller.py

Nhiệm vụ:
  1. Quét BusMap `route_query` 48 tuyến baseline mỗi 45s để làm ấm `MacroSpeedTracker` & `RouteProjectionTracker`
     (triệt tiêu cold-start 3-5 phút khi người dùng mở trang).
  2. Trám TimBus dàn trải (2 workers, `anchors[:1]`) cho xe trễ >= 60s hoặc biến mất giữa tuyến,
     tự động bỏ qua các xe mà chính Speed Layer vừa cập nhật TimBus gần đây (< 45s) trong `_tb_last_valid`.
  3. Phân loại 4 trạng thái (RECOVERED_LIVE / TERMINAL_OR_DEPOT_PARKED / ON_CORRIDOR_GAP / UPSTREAM_ERROR)
     kèm Circuit Breaker (90s) và đóng hoàn toàn ngoài giờ hoạt động (22:30 - 04:45).
"""

from concurrent.futures import CancelledError, ThreadPoolExecutor, as_completed
from datetime import datetime
import logging
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from uuid import uuid4

from config.system_config import (
    MAX_CORRIDOR_CROSS_TRACK_M,
    SPEED_POLLER_END_HHMM,
    SPEED_POLLER_START_HHMM,
    TZ_HANOI,
)
from modules.eta.serving.timbus_client import TimBusClient
from modules.ingestion.crawler.hf_lake_sync import (
    fetch_latest_incidents_from_hf,
)
from modules.eta.serving.dto import BusVehicleDTO
from modules.eta.serving.live_feed import (
    fetch_live_vehicles_for_route,
    parse_ping_epoch,
    parse_strict_incident_epoch,
)

logger = logging.getLogger(__name__)

SPEED_POLL_INTERVAL_SEC = 45.0
STALE_TRIGGER_AGE_SEC = 60.0
PARKED_COOLDOWN_SEC = 180.0
GAP_COOLDOWN_SEC = 45.0
CIRCUIT_BREAKER_SEC = 90.0
CIRCUIT_ERROR_THRESHOLD = 3
TIMBUS_GAP_WORKERS = 2
TIMBUS_STAGGER_DELAY_SEC = 0.15
TIMBUS_STAGGER_ENV = "SPEED_TIMBUS_STAGGER_SEC"
TERMINAL_NEAR_M = 300.0
OFF_HOURS_SLEEP_SEC = 30.0


def _stagger_from_env(default: float = TIMBUS_STAGGER_DELAY_SEC) -> float:
    """Env tùy chọn duy nhất cho TimBus: giãn nhịp stagger (không phải quota/concurrency)."""
    raw = (os.environ.get(TIMBUS_STAGGER_ENV) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        logger.warning("%s không hợp lệ (%r), dùng mặc định %.2f", TIMBUS_STAGGER_ENV, raw, default)
        return default


def is_operating_hours(epoch: Optional[float] = None) -> bool:
    """True trong khung giờ vận hành (SSOT SPEED_POLLER_START_HHMM..SPEED_POLLER_END_HHMM giờ Hà Nội)."""
    ts = time.time() if epoch is None else epoch
    dt = datetime.fromtimestamp(ts, tz=TZ_HANOI)
    hhmm = dt.hour * 60 + dt.minute
    start_m = SPEED_POLLER_START_HHMM[0] * 60 + SPEED_POLLER_START_HHMM[1]
    end_m = SPEED_POLLER_END_HHMM[0] * 60 + SPEED_POLLER_END_HHMM[1]
    return start_m <= hhmm < end_m


class SpeedLayerPoller:
    """Background runner cho Speed Layer (45s BusMap route-query + 2-worker TimBus gap-filler)."""

    def __init__(
        self,
        service: Any,
        poll_interval_sec: float = SPEED_POLL_INTERVAL_SEC,
        stale_trigger_sec: float = STALE_TRIGGER_AGE_SEC,
        timbus_workers: int = TIMBUS_GAP_WORKERS,
        stagger_delay_sec: Optional[float] = None,
        circuit_breaker_sec: float = CIRCUIT_BREAKER_SEC,
        route_fetcher: Optional[Callable[[int, int], Any]] = None,
        timbus_fetcher: Optional[Callable[..., Tuple[Dict[str, Any], int, int, Optional[str]]]] = None,
        incident_fetcher: Optional[Callable[[], Tuple[Optional[dict], Optional[str]]]] = None,
        incident_sync_interval_sec: float = 120.0,
        now_fn: Optional[Callable[[], float]] = None,
        view_store: Optional[Any] = None,
        writer_session_id: Optional[str] = None,
        membership: Optional[Any] = None,
    ):
        self._service = service
        self.poll_interval_sec = float(poll_interval_sec)
        self.stale_trigger_sec = float(stale_trigger_sec)
        self.timbus_workers = max(1, int(timbus_workers))
        self.stagger_delay_sec = max(0.0, float(stagger_delay_sec if stagger_delay_sec is not None else _stagger_from_env()))
        self.circuit_breaker_sec = float(circuit_breaker_sec)
        self._route_fetcher = route_fetcher or (lambda r_id, d: fetch_live_vehicles_for_route(route_id=r_id, direction=d))
        self._timbus_fetcher = timbus_fetcher or TimBusClient.query_central_vehicles_with_status
        self._incident_fetcher = incident_fetcher or fetch_latest_incidents_from_hf
        self.incident_sync_interval_sec = float(incident_sync_interval_sec)
        self._now_fn = now_fn or time.time
        self._view_store = view_store
        self._writer_session_id = writer_session_id or (uuid4().hex if view_store is not None else "")
        #: Chỉ đặt khi chạy chế độ NATS phân tán; None giữ nguyên đường cục bộ (SQLite/embedded).
        self._membership = membership

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._state_lock = threading.Lock()

        # Trạng thái cooldown & tracking giữa các vòng
        self._cooldowns: Dict[Tuple[int, int, str], float] = {}
        self._prev_active: Dict[Tuple[int, int], Dict[str, BusVehicleDTO]] = {}
        self._error_streak = 0
        self._circuit_open_until = 0.0

        # Telemetry giám sát cho /api/health
        self._status = "stopped"
        self._cycle_count = 0
        self._last_cycle_epoch: Optional[float] = None
        self._last_cycle_duration_sec: Optional[float] = None
        self._last_error: Optional[str] = None
        self._counts = {
            "busmap_ok": 0,
            "busmap_error": 0,
            "recovered_live": 0,
            "parked_skip": 0,
            "on_corridor_gap": 0,
            "upstream_error": 0,
            "persist_error": 0,
        }
        self._gap_routes: Dict[int, int] = {}
        self._last_incident_sync_epoch: float = 0.0
        self._incident_fetched_at: Optional[str] = None
        self._incident_count: int = 0
        self._incident_error: Optional[str] = None

    def start(self) -> None:
        """Khởi động thread nền Speed Layer (an toàn khi gọi nhiều lần)."""
        with self._state_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._status = "starting"
            self._thread = threading.Thread(target=self._run_loop, name="SpeedLayerPoller", daemon=True)
            self._thread.start()
            now_str = datetime.fromtimestamp(self._now_fn(), tz=TZ_HANOI).strftime("%H:%M:%S")
        if self._view_store is not None:
            try:
                self._view_store.save_health(
                    self._writer_session_id,
                    os.getpid(),
                    self.get_health_snapshot(),
                    self._now_fn(),
                )
            except Exception as exc:
                logger.warning("Không ghi được health khởi tạo xuống speed_view: %s", exc)
        print(
            f"[SpeedLayer {now_str}] Started (interval={int(self.poll_interval_sec)}s, "
            f"operating_hours={SPEED_POLLER_START_HHMM[0]:02d}:{SPEED_POLLER_START_HHMM[1]:02d}-"
            f"{SPEED_POLLER_END_HHMM[0]:02d}:{SPEED_POLLER_END_HHMM[1]:02d})",
            flush=True,
        )

    def request_stop(self) -> None:
        """Bật stop guard ngay (không join) để ngừng nhận việc mới trước các bước chờ shutdown."""
        self._stop_event.set()

    def stop(self, timeout: float = 5.0) -> None:
        """Dừng thread nền sạch sẽ; chỉ gỡ tham chiếu thread khi thread đã thực sự thoát."""
        self._stop_event.set()
        with self._state_lock:
            thread = self._thread
            was_running = thread is not None
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        still_alive = thread is not None and thread.is_alive()
        with self._state_lock:
            if still_alive:
                self._status = "stopping"
            else:
                if self._thread is thread:
                    self._thread = None
                self._status = "stopped"
        if was_running and not still_alive:
            now_str = datetime.fromtimestamp(self._now_fn(), tz=TZ_HANOI).strftime("%H:%M:%S")
            print(f"[SpeedLayer {now_str}] Stopped.", flush=True)

    def get_health_snapshot(self) -> Dict[str, Any]:
        """Trả snapshot giám sát cho `/api/health`."""
        now_epoch = self._now_fn()
        with self._state_lock:
            circuit_open = self._circuit_open_until > now_epoch
            return {
                "status": self._status,
                "operating_hours": is_operating_hours(now_epoch),
                "cycle_count": self._cycle_count,
                "last_cycle_epoch": self._last_cycle_epoch,
                "last_cycle_age_sec": (
                    round(max(0.0, now_epoch - self._last_cycle_epoch), 1)
                    if self._last_cycle_epoch is not None
                    else None
                ),
                "last_cycle_duration_sec": self._last_cycle_duration_sec,
                "circuit_state": "OPEN" if circuit_open else "CLOSED",
                "circuit_remaining_sec": round(max(0.0, self._circuit_open_until - now_epoch), 1),
                "error_streak": self._error_streak,
                "last_error": self._last_error,
                "counts": dict(self._counts),
                "gap_routes_top": dict(sorted(self._gap_routes.items(), key=lambda kv: -kv[1])[:5]),
                "incidents": {
                    "fetched_at": self._incident_fetched_at,
                    "count": self._incident_count,
                    "last_sync_epoch": self._last_incident_sync_epoch or None,
                    "error": self._incident_error,
                },
            }

    def _run_loop(self) -> None:
        try:
            while not self._stop_event.is_set():
                now_epoch = self._now_fn()
                if not is_operating_hours(now_epoch):
                    with self._state_lock:
                        became_off_hours = self._status != "off_hours"
                        self._status = "off_hours"
                        self._prev_active.clear()
                        expired = [k for k, exp in self._cooldowns.items() if exp <= now_epoch]
                        for k in expired:
                            self._cooldowns.pop(k, None)
                    if became_off_hours:
                        now_str = datetime.fromtimestamp(now_epoch, tz=TZ_HANOI).strftime("%H:%M:%S")
                        print(f"[SpeedLayer {now_str}] Off-hours (sleep mode)", flush=True)
                    if self._view_store is not None:
                        try:
                            self._view_store.save_health(
                                self._writer_session_id,
                                os.getpid(),
                                self.get_health_snapshot(),
                                now_epoch,
                            )
                        except Exception as exc:
                            logger.warning("Không cập nhật được off-hours health xuống speed_view: %s", exc)
                    self._stop_event.wait(OFF_HOURS_SLEEP_SEC)
                    continue

                t0 = time.monotonic()
                try:
                    result = self.run_once(now_epoch=now_epoch)
                except Exception as exc:
                    logger.exception("SpeedLayerPoller cycle failed: %s", exc)
                    with self._state_lock:
                        self._status = "degraded"
                        self._last_error = f"{type(exc).__name__}: {exc}"
                    result = None
                if isinstance(result, dict) and result.get("skipped"):
                    # Membership lỗi/self thiếu: chờ đúng nhánh 5s interruptible,
                    # không rơi vào nhịp max(1.0, poll_interval - elapsed).
                    self._stop_event.wait(5.0)
                    continue
                elapsed = time.monotonic() - t0
                wait_sec = max(1.0, self.poll_interval_sec - elapsed)
                self._stop_event.wait(wait_sec)
        finally:
            with self._state_lock:
                if self._thread is threading.current_thread():
                    self._thread = None
                    if self._stop_event.is_set():
                        self._status = "stopped"

    def _membership_assignment(self) -> Optional[Dict[str, Any]]:
        """Frame + phân công cho lượt này; `None` khi poller chạy đường cục bộ (SQLite/embedded)."""
        membership = self._membership
        if membership is None:
            return None
        try:
            frame = membership.read_membership_frame()
        except Exception as exc:  # noqa: BLE001 - đọc membership lỗi = skip cả lượt
            return {"valid": False, "error": f"{type(exc).__name__}: {exc}"}
        if not isinstance(frame, dict) or not frame.get("valid"):
            error = frame.get("error") if isinstance(frame, dict) else None
            return {"valid": False, "error": error or "membership_invalid"}
        assigned, is_hf = membership.compute_assignment(
            frame.get("worker_ids") or (), self._service.get_poller_route_ids()
        )
        return {"valid": True, "assigned": list(assigned), "is_hf": bool(is_hf)}

    def _membership_skip_result(self, assignment: Dict[str, Any], now_ts: float) -> Dict[str, Any]:
        """Kết quả skip rõ ràng: không gọi nguồn, không append empty, không tăng cycle/progress.

        Vẫn đẩy health dùng chung (degraded + lỗi membership) để Serving/heartbeat đọc được trạng thái,
        nhưng không đụng tiến độ nghiệp vụ: last-cycle/counters/business epoch giữ nguyên.
        """
        detail = str(assignment.get("error") or "membership_invalid")
        with self._state_lock:
            self._last_error = f"membership: {detail}"
            self._status = "degraded"
        if self._view_store is not None and not self._stop_event.is_set():
            snapshot = self.get_health_snapshot()
            diagnostic = getattr(self._view_store, "save_health_diagnostic", None)
            try:
                if callable(diagnostic):
                    # Đường chẩn đoán: chỉ đổi trạng thái/lỗi + pulse, giữ nguyên business epoch.
                    diagnostic(self._writer_session_id, os.getpid(), snapshot, float(now_ts))
                else:
                    self._view_store.save_health(
                        self._writer_session_id, os.getpid(), snapshot, float(now_ts)
                    )
            except Exception as exc:  # noqa: BLE001 - lỗi ghi health không được làm hỏng nhánh skip
                logger.warning("Không ghi được health lượt skip membership: %s", exc)
        return {
            "skipped": True,
            "skip_reason": "membership",
            "skip_error": detail,
            "busmap_ok": 0,
            "busmap_error": 0,
            "candidates": 0,
        }

    def run_once(self, now_epoch: Optional[float] = None) -> Dict[str, Any]:
        """Chạy 1 chu kỳ đồng bộ Speed Layer (48 tuyến BusMap + TimBus gap-fill)."""
        now_ts = self._now_fn() if now_epoch is None else float(now_epoch)
        t_start = time.monotonic()
        # Gate phân công/membership TRƯỚC mọi nghiệp vụ (kể cả _maybe_sync_incidents).
        assignment = self._membership_assignment()
        if assignment is not None and not assignment["valid"]:
            return self._membership_skip_result(assignment, now_ts)
        if assignment is None:
            is_hf = True
            route_ids = self._service.get_poller_route_ids()
        else:
            is_hf = assignment["is_hf"]
            route_ids = assignment["assigned"]  # freeze cho cả lượt
        if is_hf:
            self._maybe_sync_incidents(now_ts)

        candidates: List[Tuple[int, int, int, BusVehicleDTO, float, float]] = []
        busmap_ok = 0
        busmap_err = 0

        for route_id in route_ids:
            if self._stop_event.is_set():
                break
            for dir_int in (0, 1):
                if self._stop_event.is_set():
                    break
                resp = self._route_fetcher(route_id, dir_int)
                if self._stop_event.is_set():
                    break
                if getattr(resp, "upstream_status", "ok") == "upstream_error":
                    busmap_err += 1
                    with self._state_lock:
                        self._last_error = getattr(resp, "upstream_error", None) or "busmap_upstream_error"
                    continue
                busmap_ok += 1
                prepared = self._service.ingest_speed_layer_vehicles(
                    route_id, dir_int, list(getattr(resp, "vehicles", []) or []), now_ts
                )
                if prepared and self._view_store is not None and not self._stop_event.is_set():
                    self._view_store.append_busmap_batch(
                        self._writer_session_id, route_id, dir_int, now_ts, prepared
                    )
                curr_by_plate: Dict[str, BusVehicleDTO] = {}
                for v in prepared:
                    p_norm = TimBusClient.normalize_plate(v.plate)
                    if p_norm:
                        curr_by_plate[p_norm] = v

                timbus_ok, anchors = self._service.get_timbus_anchors(route_id, dir_int)
                if timbus_ok and anchors:
                    primary_anchor = anchors[0]
                    recent_tb: Set[str] = self._service.get_recent_timbus_plates(
                        route_id, dir_int, now_ts, max_age_sec=self.poll_interval_sec
                    )
                    prev_by_plate = self._prev_active.get((route_id, dir_int), {})
                    for p_norm, v in curr_by_plate.items():
                        if p_norm in recent_tb:
                            continue
                        if self._is_in_cooldown(route_id, dir_int, p_norm, now_ts):
                            continue
                        ping_ts, _ = parse_ping_epoch(v.updated_at, now_ts)
                        age = max(0.0, now_ts - ping_ts)
                        if age >= self.stale_trigger_sec:
                            candidates.append((route_id, dir_int, primary_anchor, v, age, v.matched_projection[1] if v.matched_projection else 999.0))
                    # Xe biến mất giữa tuyến từ vòng trước
                    for p_norm, prev_v in prev_by_plate.items():
                        if p_norm in curr_by_plate or p_norm in recent_tb:
                            continue
                        if self._is_in_cooldown(route_id, dir_int, p_norm, now_ts):
                            continue
                        if self._is_near_terminal(route_id, dir_int, prev_v):
                            continue
                        candidates.append((route_id, dir_int, primary_anchor, prev_v, self.stale_trigger_sec + 30.0, prev_v.matched_projection[1] if prev_v.matched_projection else 0.0))

                self._prev_active[(route_id, dir_int)] = curr_by_plate

        # Sắp xếp xe trễ lâu nhất trước và trám TimBus dàn trải
        candidates.sort(key=lambda item: -item[4])
        tb_stats = self._run_timbus_gap_fill(candidates, now_ts)

        duration = round(time.monotonic() - t_start, 2)
        end_ts = self._now_fn() if now_epoch is None else float(now_epoch)
        sweeper = getattr(self._service, "sweep_stale_state", None)
        if callable(sweeper):
            sweeper(end_ts)
        with self._state_lock:
            expired = [k for k, exp in self._cooldowns.items() if exp <= end_ts]
            for k in expired:
                self._cooldowns.pop(k, None)
            self._cycle_count += 1
            self._last_cycle_epoch = end_ts
            self._last_cycle_duration_sec = duration
            self._counts["busmap_ok"] += busmap_ok
            self._counts["busmap_error"] += busmap_err
            circuit_open = self._circuit_open_until > now_ts
            persist_err = int(tb_stats.get("PERSIST_ERROR", 0))
            if not self._stop_event.is_set():
                self._status = (
                    "degraded"
                    if (circuit_open or persist_err > 0 or (busmap_err > 0 and busmap_ok == 0))
                    else "running"
                )
            cycle_num = self._cycle_count
            status_val = self._status
            inc_display = "ERR" if self._incident_error else str(self._incident_count)

        if self._view_store is not None and not self._stop_event.is_set():
            self._view_store.save_health(
                self._writer_session_id,
                os.getpid(),
                self.get_health_snapshot(),
                end_ts,
            )
            self._view_store.prune_expired(end_ts, ttl_sec=3600.0)

        now_str = datetime.fromtimestamp(end_ts, tz=TZ_HANOI).strftime("%H:%M:%S")
        print(
            f"[SpeedLayer {now_str}] Cycle #{cycle_num} | status={status_val} | "
            f"busmap={busmap_ok}/{busmap_ok + busmap_err} | "
            f"timbus_rec={tb_stats.get('recovered_live', 0)} parked={tb_stats.get('parked_skip', 0)} "
            f"gap={tb_stats.get('on_corridor_gap', 0)} err={tb_stats.get('upstream_error', 0)} | "
            f"incidents={inc_display} | {duration:.2f}s",
            flush=True,
        )

        return {
            "busmap_ok": busmap_ok,
            "busmap_error": busmap_err,
            "candidates": len(candidates),
            **tb_stats,
            "duration_sec": duration,
        }

    def _maybe_sync_incidents(self, now_ts: float) -> None:
        """Đồng bộ TomTom live incidents từ Hugging Face (0 TomTom API call); retry ở vòng sau nếu lỗi."""
        if self._stop_event.is_set():
            return
        with self._state_lock:
            if (now_ts - self._last_incident_sync_epoch) < self.incident_sync_interval_sec:
                return
        try:
            payload, err = self._incident_fetcher()
        except Exception as exc:
            if self._stop_event.is_set():
                return
            with self._state_lock:
                self._incident_error = f"{type(exc).__name__}: {exc}"
            return
        if self._stop_event.is_set():
            return
        if err is not None or not isinstance(payload, dict) or not isinstance(payload.get("incidents"), list):
            with self._state_lock:
                self._incident_error = err or "invalid_incident_payload"
            return
        fetched_at = payload.get("fetched_at")
        has_fetched_at = fetched_at is not None and str(fetched_at).strip() != ""
        if has_fetched_at and parse_strict_incident_epoch(fetched_at) is None:
            with self._state_lock:
                self._incident_error = "invalid_incident_fetched_at"
            return
        try:
            saved = True
            if self._view_store is not None:
                if self._view_store.save_incidents(payload, now_ts) is False:
                    saved = False
            ingester = getattr(self._service, "ingest_live_incidents", None)
            cnt = ingester(payload, now_ts) if callable(ingester) else len(payload.get("incidents") or [])
        except Exception as exc:
            logger.warning("Không lưu được TomTom live incidents: %s", exc)
            with self._state_lock:
                self._incident_error = f"{type(exc).__name__}: {exc}"
            return
        with self._state_lock:
            self._last_incident_sync_epoch = now_ts
            if saved:
                svc_fetched = getattr(self._service, "_live_incidents_fetched_at", None)
                self._incident_fetched_at = svc_fetched if svc_fetched is not None else fetched_at
            self._incident_count = cnt
            self._incident_error = None

    def _is_in_cooldown(self, route_id: int, dir_int: int, plate: str, now_ts: float) -> bool:
        with self._state_lock:
            until = self._cooldowns.get((route_id, dir_int, plate), 0.0)
            return until > now_ts

    def _is_near_terminal(self, route_id: int, dir_int: int, v: BusVehicleDTO) -> bool:
        if v.matched_projection is None:
            return False
        s_cur = v.matched_projection[0]
        dir_str = "go" if dir_int == 0 else "re"
        endpoints = self._service.get_route_endpoint_s(route_id, dir_str)
        if endpoints is None:
            return False
        s_start, s_end = endpoints
        return abs(s_cur - s_start) <= TERMINAL_NEAR_M or abs(s_end - s_cur) <= TERMINAL_NEAR_M

    def _classify_and_record(
        self,
        route_id: int,
        dir_int: int,
        bm_v: BusVehicleDTO,
        ct_m: float,
        tb_rec: Optional[Any],
        err_cnt: int,
        last_err: Optional[str],
        now_ts: float,
    ) -> str:
        p_norm = TimBusClient.normalize_plate(bm_v.plate)
        key = (route_id, dir_int, p_norm)

        if tb_rec is not None:
            tb_dto = self._service.ingest_speed_layer_timbus_hit(route_id, dir_int, bm_v, tb_rec, now_ts)
            if tb_dto is not None:
                if self._view_store is not None:
                    try:
                        self._view_store.append_timbus_hit(
                            self._writer_session_id, route_id, dir_int, bm_v, tb_rec, now_ts
                        )
                    except Exception as exc:
                        logger.warning("Không ghi được timbus_hit xuống speed_view: %s", exc)
                        with self._state_lock:
                            self._last_error = f"{type(exc).__name__}: {exc}"
                            self._counts["persist_error"] = self._counts.get("persist_error", 0) + 1
                        return "PERSIST_ERROR"
                with self._state_lock:
                    self._cooldowns.pop(key, None)
                    self._error_streak = 0
                    self._counts["recovered_live"] += 1
                return "RECOVERED_LIVE"

        if err_cnt > 0:
            with self._state_lock:
                self._error_streak += 1
                self._counts["upstream_error"] += 1
                self._last_error = last_err or "timbus_upstream_error"
                if self._error_streak >= CIRCUIT_ERROR_THRESHOLD:
                    self._circuit_open_until = now_ts + self.circuit_breaker_sec
            return "UPSTREAM_ERROR"

        near_term = self._is_near_terminal(route_id, dir_int, bm_v)
        if bm_v.speed_kmh <= 0.1 and (ct_m > MAX_CORRIDOR_CROSS_TRACK_M or near_term):
            with self._state_lock:
                self._cooldowns[key] = now_ts + PARKED_COOLDOWN_SEC
                self._error_streak = 0
                self._counts["parked_skip"] += 1
            return "TERMINAL_OR_DEPOT_PARKED"

        with self._state_lock:
            self._cooldowns[key] = now_ts + GAP_COOLDOWN_SEC
            self._error_streak = 0
            self._counts["on_corridor_gap"] += 1
            self._gap_routes[route_id] = self._gap_routes.get(route_id, 0) + 1
        return "ON_CORRIDOR_GAP"

    def _run_timbus_gap_fill(
        self,
        candidates: List[Tuple[int, int, int, BusVehicleDTO, float, float]],
        now_ts: float,
    ) -> Dict[str, int]:
        stats = {
            "RECOVERED_LIVE": 0,
            "TERMINAL_OR_DEPOT_PARKED": 0,
            "ON_CORRIDOR_GAP": 0,
            "UPSTREAM_ERROR": 0,
            "PERSIST_ERROR": 0,
            "skipped_circuit": 0,
        }
        if not candidates or self._stop_event.is_set():
            return stats

        with self._state_lock:
            if self._circuit_open_until > now_ts:
                stats["skipped_circuit"] = len(candidates)
                return stats

        def _query_one(item: Tuple[int, int, int, BusVehicleDTO, float, float]) -> str:
            if self._stop_event.is_set():
                return "STOPPED"
            route_id, dir_int, anchor_sid, bm_v, _, ct_m = item
            if self.stagger_delay_sec > 0 and self._stop_event.wait(self.stagger_delay_sec):
                return "STOPPED"
            if self._stop_event.is_set():
                return "STOPPED"
            with self._state_lock:
                if self._circuit_open_until > now_ts:
                    return "SKIPPED_CIRCUIT"
            p_norm = TimBusClient.normalize_plate(bm_v.plate)
            tb_map, _, err_cnt, last_err = self._timbus_fetcher(
                station_ids=[anchor_sid],
                plates=[p_norm],
                direction=dir_int,
                timeout=3,
            )
            if self._stop_event.is_set():
                return "STOPPED"
            tb_rec = tb_map.get(p_norm)
            return self._classify_and_record(route_id, dir_int, bm_v, ct_m, tb_rec, err_cnt, last_err, now_ts)

        pool = ThreadPoolExecutor(max_workers=self.timbus_workers)
        try:
            futs = [pool.submit(_query_one, item) for item in candidates]
            for fut in as_completed(futs):
                if self._stop_event.is_set():
                    for pending in futs:
                        pending.cancel()
                try:
                    label = fut.result()
                except CancelledError:
                    continue
                if label == "SKIPPED_CIRCUIT":
                    stats["skipped_circuit"] += 1
                elif label in stats:
                    stats[label] += 1
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
        return stats

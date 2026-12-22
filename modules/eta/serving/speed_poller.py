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
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from uuid import uuid4

from config.system_config import (
    CIRCUIT_BREAKER_SEC,
    CIRCUIT_ERROR_THRESHOLD,
    GAP_COOLDOWN_SEC,
    MAX_CORRIDOR_CROSS_TRACK_M,
    OFF_HOURS_SLEEP_SEC,
    PARKED_COOLDOWN_SEC,
    SPEED_POLL_INTERVAL_SEC,
    SPEED_POLLER_END_HHMM,
    SPEED_POLLER_START_HHMM,
    STALE_TRIGGER_AGE_SEC,
    TERMINAL_NEAR_M,
    TIMBUS_GAP_WORKERS,
    TIMBUS_STAGGER_DELAY_SEC,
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

TIMBUS_STAGGER_ENV = "SPEED_TIMBUS_STAGGER_SEC"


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


def shift_route_health_ages(route_health: List[Dict[str, Any]], delta_sec: float) -> List[Dict[str, Any]]:
    """Tịnh tiến tuổi thiết bị & tuổi crawl trong route_health theo thời gian trôi kể từ cuối chu kỳ."""
    d = max(0.0, float(delta_sec))
    if d <= 0.0 or not route_health:
        return list(route_health)
    shifted: List[Dict[str, Any]] = []
    for item in route_health:
        row = dict(item)
        for field in ("newest_device_age_sec", "newest_crawl_age_sec"):
            stat = row.get(field)
            if isinstance(stat, dict):
                row[field] = {
                    "min": round(float(stat["min"]) + d, 1),
                    "avg": round(float(stat["avg"]) + d, 1),
                    "max": round(float(stat["max"]) + d, 1),
                }
        shifted.append(row)
    return shifted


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
            "timbus_queries": 0,
            "recovered_live": 0,
            "parked_skip": 0,
            "on_corridor_gap": 0,
            "upstream_error": 0,
            "persist_error": 0,
        }
        self._gap_routes: Dict[int, int] = {}
        self._route_timbus_total: Dict[int, Dict[str, int]] = {}
        self._route_health: List[Dict[str, Any]] = []
        self._last_incident_sync_epoch: float = 0.0
        self._incident_fetched_at: Optional[str] = None
        self._incident_count: int = 0
        self._incident_error: Optional[str] = None

    def hydrate_from_store(self, lookback_sec: float = 600.0) -> Dict[str, int]:
        """Nạp lại (hydrate) 10 phút speed_batches gần nhất từ SQLite speed_view.db khi Worker khởi động lại.

        Giúp tránh reset cửa sổ vận tốc 3p/5p, giữ đồng bộ HMM/CausalFeatures với Serving và giữ nguyên
        _prev_active + bộ đếm TimBus khi tắt/bật lại Speed Layer nhanh (chỉ áp dụng cho SQLite standalone).
        """
        if self._view_store is None or self._membership is not None:
            return {"batches": 0, "routes": 0, "vehicles": 0}
        fetch_fn = getattr(self._view_store, "fetch_batches_since", None)
        if not callable(fetch_fn):
            return {"batches": 0, "routes": 0, "vehicles": 0}

        now_ts = self._now_fn()
        min_ep = now_ts - max(60.0, float(lookback_sec))
        replayed = 0
        try:
            batches, _, _, _, _ = fetch_fn(0, None, min_epoch=min_ep)
        except Exception as exc:
            logger.warning("Không thể hydrate speed_batches từ speed_view: %s", exc)
            return {"batches": 0, "routes": 0, "vehicles": 0}

        latest_active: Dict[Tuple[int, int], Dict[str, BusVehicleDTO]] = {}
        for batch in batches:
            if batch.get("decode_error") is not None:
                continue
            kind = batch.get("kind")
            route_id = int(batch["route_id"])
            dir_int = int(batch["dir_int"])
            obs_epoch = float(batch["observed_epoch"])
            payload = batch.get("payload")
            try:
                if kind == "busmap_route" and isinstance(payload, list):
                    vehicles = [BusVehicleDTO.model_validate(item) for item in payload]
                    prepared = self._service.ingest_speed_layer_vehicles(
                        route_id, dir_int, vehicles, obs_epoch, update_live_cache=False
                    )
                    by_plate: Dict[str, BusVehicleDTO] = {}
                    for v in prepared:
                        p_norm = TimBusClient.normalize_plate(v.plate)
                        if p_norm:
                            by_plate[p_norm] = v
                    latest_active[(route_id, dir_int)] = by_plate
                    replayed += 1
                elif kind == "timbus_hit" and isinstance(payload, dict) and "bm_v" in payload and "tb_rec" in payload:
                    bm_v = BusVehicleDTO.model_validate(payload["bm_v"])
                    tb_rec = SimpleNamespace(**payload["tb_rec"])
                    self._service.ingest_speed_layer_timbus_hit(
                        route_id, dir_int, bm_v, tb_rec, obs_epoch, update_live_cache=False
                    )
                    replayed += 1
            except Exception as exc:
                logger.debug("Bỏ qua batch lỗi khi hydrate SpeedWorker (seq=%s): %s", batch.get("seq"), exc)

        # Khôi phục bộ đếm lũy kế & incidents từ poller_health gần nhất nếu còn tươi trong lookback_sec
        prev_health = None
        load_health_fn = getattr(self._view_store, "load_health", None)
        if callable(load_health_fn):
            try:
                cand = load_health_fn(now_ts)
                hb_age = cand.get("heartbeat_age_sec") if isinstance(cand, dict) else None
                if isinstance(cand, dict) and hb_age is not None and float(hb_age) <= float(lookback_sec):
                    prev_health = cand
            except Exception:
                prev_health = None

        health_getter = getattr(self._service, "get_speed_route_health", None)
        route_health_map = health_getter(now_ts) if callable(health_getter) else {}

        with self._state_lock:
            self._prev_active.update(latest_active)
            if prev_health is not None:
                prev_counts = prev_health.get("counts") or {}
                for k in self._counts:
                    if isinstance(prev_counts.get(k), (int, float)):
                        self._counts[k] = int(prev_counts[k])
                if isinstance(prev_health.get("cycle_count"), int):
                    self._cycle_count = int(prev_health["cycle_count"])
                if prev_health.get("last_cycle_epoch") is not None:
                    self._last_cycle_epoch = float(prev_health["last_cycle_epoch"])
                if prev_health.get("last_cycle_duration_sec") is not None:
                    self._last_cycle_duration_sec = float(prev_health["last_cycle_duration_sec"])
                for r in prev_health.get("route_health") or ():
                    if not isinstance(r, dict) or "route_id" not in r:
                        continue
                    rid = int(r["route_id"])
                    tq = int(r.get("timbus_queries_total", 0))
                    tr = int(r.get("timbus_recovered_total", 0))
                    if tq > 0 or tr > 0:
                        self._route_timbus_total[rid] = {"queries": tq, "recovered": tr, "gap": 0, "error": 0}
                prev_inc = prev_health.get("incidents") or {}
                if isinstance(prev_inc, dict) and prev_inc.get("count"):
                    self._incident_count = int(prev_inc["count"])
                    self._incident_fetched_at = prev_inc.get("fetched_at")

            merged_health: List[Dict[str, Any]] = []
            for rid, base in route_health_map.items():
                tb_tot = self._route_timbus_total.get(rid, {"queries": 0, "recovered": 0, "gap": 0, "error": 0})
                entry = dict(base)
                entry["timbus_queries_cycle"] = 0
                entry["timbus_recovered_cycle"] = 0
                entry["timbus_queries_total"] = int(tb_tot.get("queries", 0))
                entry["timbus_recovered_total"] = int(tb_tot.get("recovered", 0))
                merged_health.append(entry)
            merged_health.sort(key=lambda r: str(r.get("route_code", "")))
            if merged_health:
                self._route_health = merged_health

        total_veh = sum(int(r.get("active_vehicles", 0)) for r in route_health_map.values())
        return {"batches": replayed, "routes": len(route_health_map), "vehicles": total_veh}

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
            delta_sec = (
                max(0.0, now_epoch - self._last_cycle_epoch)
                if self._last_cycle_epoch is not None
                else 0.0
            )
            return {
                "status": self._status,
                "operating_hours": is_operating_hours(now_epoch),
                "cycle_count": self._cycle_count,
                "last_cycle_epoch": self._last_cycle_epoch,
                "last_cycle_age_sec": (
                    round(delta_sec, 1)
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
                "route_health": shift_route_health_ages(self._route_health, delta_sec),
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
                    result = self.run_once()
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
                # Đóng dấu thời điểm crawl thực tế ngay khi tuyến/chiều vừa nhận response (tránh cộng oan độ dài cả vòng)
                route_now_ts = self._now_fn() if now_epoch is None else float(now_epoch)
                prepared = self._service.ingest_speed_layer_vehicles(
                    route_id, dir_int, list(getattr(resp, "vehicles", []) or []), route_now_ts
                )
                if prepared and self._view_store is not None and not self._stop_event.is_set():
                    self._view_store.append_busmap_batch(
                        self._writer_session_id, route_id, dir_int, route_now_ts, prepared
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
                        route_id, dir_int, route_now_ts, max_age_sec=self.poll_interval_sec
                    )
                    prev_by_plate = self._prev_active.get((route_id, dir_int), {})
                    for p_norm, v in curr_by_plate.items():
                        if p_norm in recent_tb:
                            continue
                        if self._is_in_cooldown(route_id, dir_int, p_norm, route_now_ts):
                            continue
                        ping_ts, _ = parse_ping_epoch(v.updated_at, route_now_ts)
                        age = max(0.0, route_now_ts - ping_ts)
                        if age >= self.stale_trigger_sec:
                            candidates.append((route_id, dir_int, primary_anchor, v, age, v.matched_projection[1] if v.matched_projection else 999.0))
                    # Xe biến mất giữa tuyến từ vòng trước
                    for p_norm, prev_v in prev_by_plate.items():
                        if p_norm in curr_by_plate or p_norm in recent_tb:
                            continue
                        if self._is_in_cooldown(route_id, dir_int, p_norm, route_now_ts):
                            continue
                        if self._is_near_terminal(route_id, dir_int, prev_v):
                            continue
                        candidates.append((route_id, dir_int, primary_anchor, prev_v, self.stale_trigger_sec + 30.0, prev_v.matched_projection[1] if prev_v.matched_projection else 0.0))

                self._prev_active[(route_id, dir_int)] = curr_by_plate

        # Sắp xếp xe trễ lâu nhất trước và trám TimBus dàn trải
        candidates.sort(key=lambda item: -item[4])
        route_tb_cycle: Dict[int, Dict[str, int]] = {}
        tb_stats = self._run_timbus_gap_fill(
            candidates,
            now_ts,
            route_tb_cycle=route_tb_cycle,
            fixed_now_epoch=(float(now_epoch) if now_epoch is not None else None),
        )

        duration = round(time.monotonic() - t_start, 2)
        end_ts = self._now_fn() if now_epoch is None else float(now_epoch)
        sweeper = getattr(self._service, "sweep_stale_state", None)
        if callable(sweeper):
            sweeper(end_ts)
        health_getter = getattr(self._service, "get_speed_route_health", None)
        route_health_map = health_getter(end_ts) if callable(health_getter) else {}
        with self._state_lock:
            expired = [k for k, exp in self._cooldowns.items() if exp <= end_ts]
            for k in expired:
                self._cooldowns.pop(k, None)
            self._cycle_count += 1
            self._last_cycle_epoch = end_ts
            self._last_cycle_duration_sec = duration
            self._counts["busmap_ok"] += busmap_ok
            self._counts["busmap_error"] += busmap_err
            self._counts["timbus_queries"] += int(tb_stats.get("timbus_queries", 0))
            for rid, r_tb in route_tb_cycle.items():
                tot = self._route_timbus_total.setdefault(
                    rid, {"queries": 0, "recovered": 0, "gap": 0, "error": 0}
                )
                for k in ("queries", "recovered", "gap", "error"):
                    tot[k] += int(r_tb.get(k, 0))
            all_rids = set(route_health_map.keys()) | set(self._route_timbus_total.keys())
            merged_health: List[Dict[str, Any]] = []
            for rid in all_rids:
                base = route_health_map.get(rid)
                tb_tot = self._route_timbus_total.get(rid, {"queries": 0, "recovered": 0, "gap": 0, "error": 0})
                tb_cyc = route_tb_cycle.get(rid, {"queries": 0, "recovered": 0, "gap": 0, "error": 0})
                if base is None:
                    code_fn = getattr(getattr(self._service, "_da", None), "get_route_code", None)
                    code = str(code_fn(rid)) if callable(code_fn) else str(rid)
                    entry = {
                        "route_id": rid,
                        "route_code": code,
                        "active_vehicles": 0,
                        "newest_device_age_sec": None,
                        "newest_crawl_age_sec": None,
                        "window_3m_span_sec": None,
                        "window_5m_span_sec": None,
                        "ready_3m": 0,
                        "warmup_3m": 0,
                        "fallback_3m": 0,
                        "ready_5m": 0,
                        "warmup_5m": 0,
                        "fallback_5m": 0,
                    }
                else:
                    entry = dict(base)
                entry["timbus_queries_cycle"] = int(tb_cyc.get("queries", 0))
                entry["timbus_recovered_cycle"] = int(tb_cyc.get("recovered", 0))
                entry["timbus_queries_total"] = int(tb_tot.get("queries", 0))
                entry["timbus_recovered_total"] = int(tb_tot.get("recovered", 0))
                merged_health.append(entry)
            merged_health.sort(key=lambda r: str(r.get("route_code", "")))
            self._route_health = merged_health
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
            total_tb_queries = int(self._counts.get("timbus_queries", 0))
            total_tb_recovered = int(self._counts.get("recovered_live", 0))
            report_routes = list(merged_health)

        if self._view_store is not None and not self._stop_event.is_set():
            self._view_store.save_health(
                self._writer_session_id,
                os.getpid(),
                self.get_health_snapshot(),
                end_ts,
            )
            self._view_store.prune_expired(end_ts, ttl_sec=3600.0)

        now_str = datetime.fromtimestamp(end_ts, tz=TZ_HANOI).strftime("%H:%M:%S")
        self._print_cycle_report(
            now_str=now_str,
            cycle_num=cycle_num,
            status_val=status_val,
            duration=duration,
            inc_display=inc_display,
            busmap_ok=busmap_ok,
            busmap_err=busmap_err,
            tb_stats=tb_stats,
            total_tb_queries=total_tb_queries,
            total_tb_recovered=total_tb_recovered,
            route_health=report_routes,
        )

        return {
            "busmap_ok": busmap_ok,
            "busmap_error": busmap_err,
            "candidates": len(candidates),
            **tb_stats,
            "duration_sec": duration,
        }

    @staticmethod
    def _print_cycle_report(
        *,
        now_str: str,
        cycle_num: int,
        status_val: str,
        duration: float,
        inc_display: str,
        busmap_ok: int,
        busmap_err: int,
        tb_stats: Dict[str, int],
        total_tb_queries: int,
        total_tb_recovered: int,
        route_health: List[Dict[str, Any]],
    ) -> None:
        """In báo cáo sức khỏe đầy đủ, rõ nghĩa cho từng chu kỳ Speed Layer."""
        active_rt = [r for r in route_health if int(r.get("active_vehicles", 0)) > 0]
        total_veh = sum(int(r.get("active_vehicles", 0)) for r in active_rt)
        total_r3 = sum(int(r.get("ready_3m", 0)) for r in active_rt)
        total_w3 = sum(int(r.get("warmup_3m", 0)) for r in active_rt)
        total_f3 = sum(int(r.get("fallback_3m", max(0, int(r.get("active_vehicles", 0)) - int(r.get("ready_3m", 0)) - int(r.get("warmup_3m", 0))))) for r in active_rt)
        total_r5 = sum(int(r.get("ready_5m", 0)) for r in active_rt)
        total_w5 = sum(int(r.get("warmup_5m", 0)) for r in active_rt)
        total_f5 = sum(int(r.get("fallback_5m", max(0, int(r.get("active_vehicles", 0)) - int(r.get("ready_5m", 0)) - int(r.get("warmup_5m", 0))))) for r in active_rt)

        def _overall_triplet(field: str) -> str:
            mins, maxs = [], []
            w_sum, w_cnt = 0.0, 0
            for r in active_rt:
                stat = r.get(field)
                cnt = int(r.get("active_vehicles", 0))
                if not isinstance(stat, dict) or cnt <= 0:
                    continue
                mins.append(float(stat["min"]))
                maxs.append(float(stat["max"]))
                w_sum += float(stat["avg"]) * cnt
                w_cnt += cnt
            if w_cnt <= 0:
                return "min=-- | avg=-- | max=--"
            return f"min={min(mins):.0f}s | avg={w_sum / w_cnt:.0f}s | max={max(maxs):.0f}s"

        def _fmt_cell(stat: Optional[Dict[str, Any]]) -> str:
            if not isinstance(stat, dict):
                return "   -- /   -- /   --"
            return f"{float(stat['min']):5.0f} /{float(stat['avg']):5.0f} /{float(stat['max']):5.0f}"

        lines = [
            f"[SpeedLayer {now_str}] Cycle #{cycle_num} | status={status_val} | duration={duration:.2f}s | incidents={inc_display}",
            f"  BusMap queries          : ok={busmap_ok}/{busmap_ok + busmap_err} (error={busmap_err}) | active_routes={len(active_rt)} | active_vehicles={total_veh}",
            (
                f"  TimBus gap-fill queries : cycle_queries={tb_stats.get('timbus_queries', 0)} "
                f"(recovered={tb_stats.get('RECOVERED_LIVE', 0)}, parked={tb_stats.get('TERMINAL_OR_DEPOT_PARKED', 0)}, "
                f"on_corridor_gap={tb_stats.get('ON_CORRIDOR_GAP', 0)}, error={tb_stats.get('UPSTREAM_ERROR', 0)}) | "
                f"total_queries={total_tb_queries} (total_recovered={total_tb_recovered})"
            ),
            f"  Newest age (device_time): {_overall_triplet('newest_device_age_sec')}",
            f"  Newest age (crawl_at)   : {_overall_triplet('newest_crawl_age_sec')}",
            f"  Velocity window 3-min   : {_overall_triplet('window_3m_span_sec')} | ready(>=150s)={total_r3} warmup={total_w3} fallback={total_f3} / {total_veh}",
            f"  Velocity window 5-min   : {_overall_triplet('window_5m_span_sec')} | ready(>=270s)={total_r5} warmup={total_w5} fallback={total_f5} / {total_veh}",
        ]
        if route_health:
            lines.append(
                "  Per-route health (unit: seconds | min/avg/max | R/W/F = ready/warmup/fallback):"
            )
            lines.append(
                "    Route  Veh | DeviceAge(min/avg/max) | CrawlAge(min/avg/max) | Win3m(min/avg/max)   R/W/F  | Win5m(min/avg/max)   R/W/F  | TimBus(cycle / total)"
            )
            for r in route_health:
                veh = int(r.get("active_vehicles", 0))
                if veh == 0 and int(r.get("timbus_queries_total", 0)) == 0:
                    continue
                code = str(r.get("route_code") or r.get("route_id"))
                r3, w3 = int(r.get("ready_3m", 0)), int(r.get("warmup_3m", 0))
                f3 = int(r.get("fallback_3m", max(0, veh - r3 - w3)))
                r5, w5 = int(r.get("ready_5m", 0)), int(r.get("warmup_5m", 0))
                f5 = int(r.get("fallback_5m", max(0, veh - r5 - w5)))
                s3_tag = f"{r3}/{w3}/{f3}"
                s5_tag = f"{r5}/{w5}/{f5}"
                tb_c = f"{int(r.get('timbus_queries_cycle', 0))}/{int(r.get('timbus_recovered_cycle', 0))}"
                tb_t = f"{int(r.get('timbus_queries_total', 0))}/{int(r.get('timbus_recovered_total', 0))}"
                lines.append(
                    f"    {code:<6s} {veh:3d} | {_fmt_cell(r.get('newest_device_age_sec'))}    | "
                    f"{_fmt_cell(r.get('newest_crawl_age_sec'))}   | "
                    f"{_fmt_cell(r.get('window_3m_span_sec'))}  {s3_tag:<7s} | "
                    f"{_fmt_cell(r.get('window_5m_span_sec'))}  {s5_tag:<7s} | "
                    f"{tb_c:>5s} / {tb_t}"
                )
        print("\n".join(lines), flush=True)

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
        route_tb_cycle: Optional[Dict[int, Dict[str, int]]] = None,
        fixed_now_epoch: Optional[float] = None,
    ) -> Dict[str, int]:
        stats = {
            "timbus_queries": 0,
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

        def _query_one(item: Tuple[int, int, int, BusVehicleDTO, float, float]) -> Tuple[int, bool, str]:
            if self._stop_event.is_set():
                return item[0], False, "STOPPED"
            route_id, dir_int, anchor_sid, bm_v, _, ct_m = item
            if self.stagger_delay_sec > 0 and self._stop_event.wait(self.stagger_delay_sec):
                return route_id, False, "STOPPED"
            if self._stop_event.is_set():
                return route_id, False, "STOPPED"
            check_ts = fixed_now_epoch if fixed_now_epoch is not None else self._now_fn()
            with self._state_lock:
                if self._circuit_open_until > check_ts:
                    return route_id, False, "SKIPPED_CIRCUIT"
            p_norm = TimBusClient.normalize_plate(bm_v.plate)
            tb_map, _, err_cnt, last_err = self._timbus_fetcher(
                station_ids=[anchor_sid],
                plates=[p_norm],
                direction=dir_int,
                timeout=3,
            )
            if self._stop_event.is_set():
                return route_id, True, "STOPPED"
            tb_now_ts = fixed_now_epoch if fixed_now_epoch is not None else self._now_fn()
            tb_rec = tb_map.get(p_norm)
            return route_id, True, self._classify_and_record(route_id, dir_int, bm_v, ct_m, tb_rec, err_cnt, last_err, tb_now_ts)

        pool = ThreadPoolExecutor(max_workers=self.timbus_workers)
        try:
            futs = [pool.submit(_query_one, item) for item in candidates]
            for fut in as_completed(futs):
                if self._stop_event.is_set():
                    for pending in futs:
                        pending.cancel()
                try:
                    rid, queried, label = fut.result()
                except CancelledError:
                    continue
                if queried:
                    stats["timbus_queries"] += 1
                    if route_tb_cycle is not None:
                        rc = route_tb_cycle.setdefault(rid, {"queries": 0, "recovered": 0, "gap": 0, "error": 0})
                        rc["queries"] += 1
                        if label == "RECOVERED_LIVE":
                            rc["recovered"] += 1
                        elif label == "ON_CORRIDOR_GAP":
                            rc["gap"] += 1
                        elif label == "UPSTREAM_ERROR":
                            rc["error"] += 1
                if label == "SKIPPED_CIRCUIT":
                    stats["skipped_circuit"] += 1
                elif label in stats:
                    stats[label] += 1
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
        return stats

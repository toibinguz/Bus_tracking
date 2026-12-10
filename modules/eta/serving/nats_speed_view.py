"""Adapter NATS JetStream cho hợp đồng Speed View (dùng khi `SPEED_VIEW_BACKEND=nats`).

T02 dựng phần transport: một event loop nền do adapter sở hữu, một kết nối JetStream
sống lâu, và wrapper đồng bộ có deadline hữu hạn. Chữ ký/payload các method giữ nguyên
như `SpeedViewStore`; phần thân dữ liệu (GPS/incident/heartbeat/reader) hoàn thiện ở T03–T06,
nên ở đây chúng chủ động báo chưa cài đặt thay vì trả thành công giả.

Module này chỉ phụ thuộc stdlib + `nats-py` tùy chọn (không import `speed_view_store`)
để đường NATS không kéo theo toàn bộ stack Serving.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import TimeoutError as FutureTimeoutError
import copy
from dataclasses import dataclass
import json
import logging
import os
import threading
import time
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Mapping, Optional, Tuple
from uuid import uuid4

try:  # dependency tùy chọn; chỉ cần khi SPEED_VIEW_BACKEND=nats
    import nats
    from nats.js import api as nats_api
    from nats.js import errors as nats_js_errors
except Exception as _nats_exc:  # pragma: no cover - nhánh thiếu dependency
    nats = None
    nats_api = None
    nats_js_errors = None
    _NATS_IMPORT_ERROR: Optional[BaseException] = _nats_exc
else:
    _NATS_IMPORT_ERROR = None

logger = logging.getLogger(__name__)

ROLE_WRITER = "writer"
ROLE_READER = "reader"
VALID_ROLES = (ROLE_WRITER, ROLE_READER)

#: Khớp mặc định của `SpeedViewStore` mà không import store ở đây.
DEFAULT_SPEED_VIEW_TTL_SEC = 3600.0
DEFAULT_HEALTH_STALE_SEC = 120.0

SPEED_NATS_URLS_ENV = "SPEED_NATS_URLS"
SPEED_NATS_USER_ENV = "SPEED_NATS_USER"
SPEED_NATS_PASSWORD_ENV = "SPEED_NATS_PASSWORD"
SPEED_WORKER_ID_ENV = "SPEED_WORKER_ID"
SPEED_WORKER_IDS_ENV = "SPEED_WORKER_IDS"

DEFAULT_NATS_URLS = "nats://nats-a:4222,nats://nats-b:4222,nats://nats-c:4222"

#: Biên an toàn cho lớp đồng bộ ngoài `asyncio.wait_for`.
_SUBMIT_MARGIN_SEC = 0.5


class NatsSpeedViewError(RuntimeError):
    """Lỗi cấu hình/transport NATS với nguyên nhân rõ ràng (không fallback âm thầm)."""


@dataclass(frozen=True)
class NatsSpeedViewConfig:
    """Cấu hình adapter; seed/auth/timeout đọc từ env theo architect mục 3.1."""

    urls: Tuple[str, ...]
    role: str = ROLE_READER
    user: Optional[str] = None
    password: Optional[str] = None
    worker_id: Optional[str] = None
    worker_ids: Tuple[str, ...] = ()
    dial_timeout_sec: float = 2.0
    reconnect_wait_sec: float = 1.0
    op_timeout_sec: float = 2.0
    #: Giới hạn một page chờ apply (giá trị khởi điểm 200 batch theo architect mục 4).
    page_size: int = 200
    #: Nhịp refresh snapshot incident trong RAM (độc lập GPS), khớp nhịp sync ~2s.
    incidents_refresh_sec: float = 2.0
    #: Nhịp heartbeat nền của worker; TTL 20s do bucket broker quản (không dùng TTL host/per-key).
    heartbeat_interval_sec: float = 5.0
    #: Session của process (dùng chung GPS/health/heartbeat ngay từ nhịp heartbeat đầu tiên).
    process_session: Optional[str] = None
    gps_stream: str = "SPEED_GPS"
    incidents_bucket: str = "SPEED_INCIDENTS"
    workers_bucket: str = "SPEED_WORKERS"

    @classmethod
    def from_env(
        cls,
        *,
        role: str,
        environ: Optional[Mapping[str, str]] = None,
    ) -> "NatsSpeedViewConfig":
        env = os.environ if environ is None else environ
        if role not in VALID_ROLES:
            raise NatsSpeedViewError(f"role không hợp lệ: {role!r} (chỉ hỗ trợ {VALID_ROLES})")

        raw_urls = (env.get(SPEED_NATS_URLS_ENV) or DEFAULT_NATS_URLS).strip()
        urls = tuple(u.strip() for u in raw_urls.split(",") if u.strip())
        if not urls:
            raise NatsSpeedViewError(f"{SPEED_NATS_URLS_ENV} rỗng: cần ít nhất một seed")

        worker_id = (env.get(SPEED_WORKER_ID_ENV) or "").strip() or None
        raw_ids = (env.get(SPEED_WORKER_IDS_ENV) or "").strip()
        worker_ids = tuple(i.strip() for i in raw_ids.split(",") if i.strip())
        if role == ROLE_WRITER:
            if worker_id is None:
                raise NatsSpeedViewError(f"Vai trò {ROLE_WRITER} cần {SPEED_WORKER_ID_ENV}")
            if not worker_ids:
                raise NatsSpeedViewError(
                    f"Vai trò {ROLE_WRITER} cần {SPEED_WORKER_IDS_ENV} rõ ràng (không suy ra danh sách "
                    "chỉ có chính mình, vì hai worker thiếu cấu hình sẽ cùng nhận toàn bộ tuyến/HF)"
                )
            if worker_id not in worker_ids:
                raise NatsSpeedViewError(
                    f"{SPEED_WORKER_IDS_ENV} phải chứa {SPEED_WORKER_ID_ENV}={worker_id!r}, "
                    f"nhận {list(worker_ids)!r}"
                )

        return cls(
            urls=urls,
            role=role,
            user=(env.get(SPEED_NATS_USER_ENV) or "").strip() or None,
            password=(env.get(SPEED_NATS_PASSWORD_ENV) or "").strip() or None,
            worker_id=worker_id,
            worker_ids=worker_ids,
        )


class _NatsTransport:
    """Sở hữu một event loop nền + một kết nối NATS sống lâu; bọc gọi async thành sync có hạn."""

    def __init__(self, config: NatsSpeedViewConfig) -> None:
        if nats is None:
            raise NatsSpeedViewError(
                "Thiếu dependency tùy chọn 'nats-py'. Cài bằng: "
                "pip install -r requirements-speed-nats.txt"
            ) from _NATS_IMPORT_ERROR
        self._config = config
        self._loop = asyncio.new_event_loop()
        self._nc: Optional[Any] = None
        self._connect_task: Optional[asyncio.Task] = None
        self._connected = threading.Event()
        self._closed = False
        self._close_lock = threading.Lock()
        self._last_error: Optional[BaseException] = None
        self._connection_epoch = 0
        self._thread = threading.Thread(
            target=self._run_loop, name="NatsSpeedViewLoop", daemon=True
        )
        self._thread.start()

    # ----------------------------------------------------------- loop-thread side
    async def _on_error(self, exc: BaseException) -> None:
        """Bắt lỗi server/client mà `nats-py` báo qua `error_cb` để giữ nguyên nhân thật."""
        self._last_error = exc

    async def _on_disconnected(self) -> None:
        self._connected.clear()

    async def _on_reconnected(self) -> None:
        # Mỗi lần reconnect, consumer ephemeral cũ đã chết phía server ⇒ tăng epoch
        # để adapter reader dựng lại consumer từ cursor an toàn.
        self._connection_epoch += 1
        self._connected.set()

    async def _on_closed(self) -> None:
        self._connected.clear()

    def _connect_kwargs(self) -> Dict[str, Any]:
        cfg = self._config
        kwargs: Dict[str, Any] = {
            "servers": list(cfg.urls),
            "name": f"speed-view-{cfg.role}",
            "connect_timeout": float(cfg.dial_timeout_sec),
            "allow_reconnect": True,
            "max_reconnect_attempts": -1,
            "reconnect_time_wait": float(cfg.reconnect_wait_sec),
            "error_cb": self._on_error,
            "disconnected_cb": self._on_disconnected,
            "reconnected_cb": self._on_reconnected,
            "closed_cb": self._on_closed,
        }
        if cfg.user:
            kwargs["user"] = cfg.user
        if cfg.password:
            kwargs["password"] = cfg.password
        return kwargs

    async def _connect_forever(self) -> None:
        while not self._closed:
            try:
                client = await nats.connect(**self._connect_kwargs())
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - báo nguyên nhân, thử lại nền
                self._last_error = exc
                logger.warning(
                    "Kết nối NATS thất bại (%s), thử lại sau %.1fs: %s",
                    ", ".join(self._config.urls),
                    self._config.reconnect_wait_sec,
                    exc,
                )
                try:
                    await asyncio.sleep(float(self._config.reconnect_wait_sec))
                except asyncio.CancelledError:
                    raise
                continue
            self._nc = client
            self._last_error = None
            self._connection_epoch += 1
            self._connected.set()
            url = client.connected_url.geturl() if client.connected_url else "?"
            logger.info("Đã kết nối NATS: %s", url)
            return

    async def _shutdown(self) -> None:
        if self._connect_task is not None and not self._connect_task.done():
            self._connect_task.cancel()
            try:
                await self._connect_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        client, self._nc = self._nc, None
        if client is not None:
            try:
                await client.close()
            except Exception as exc:  # noqa: BLE001
                logger.warning("Đóng kết nối NATS gặp lỗi: %s", exc)

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        try:
            self._connect_task = self._loop.create_task(self._connect_forever())
            self._loop.run_forever()
        finally:
            pending = [t for t in asyncio.all_tasks(self._loop) if not t.done()]
            for task in pending:
                task.cancel()
            if pending:
                try:
                    self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                except Exception:  # noqa: BLE001
                    pass
            self._loop.close()

    # ----------------------------------------------------------- caller side
    def wait_ready(self, timeout: Optional[float] = None) -> bool:
        """Chờ kết nối sẵn sàng; luôn trả về trạng thái hiện tại tại thời điểm gọi."""
        if self.is_ready():
            return True
        if timeout is None:
            timeout = float(self._config.dial_timeout_sec) * max(1, len(self._config.urls))
        self._connected.wait(timeout=timeout)
        return self.is_ready()

    def is_ready(self) -> bool:
        if self._closed:
            return False
        client = self._nc
        if client is None:
            return False
        try:
            return bool(client.is_connected)
        except Exception:  # noqa: BLE001
            return self._connected.is_set()

    @property
    def last_error(self) -> Optional[BaseException]:
        """Nguyên nhân gần nhất từ `nats-py` (`error_cb`) hoặc từ lần dial lỗi; None nếu sạch."""
        return self._last_error

    @property
    def connection_epoch(self) -> int:
        """Tăng mỗi lần kết nối/reconnect thành công; dùng để biết consumer cũ còn dùng được không."""
        return self._connection_epoch

    def _error_detail(self) -> str:
        err = self._last_error
        if err is None:
            return ""
        text = str(err).strip()
        return f": {type(err).__name__}: {text}" if text else f": {type(err).__name__}"

    def submit(
        self,
        factory: Callable[[Any], Awaitable[Any]],
        *,
        timeout: Optional[float] = None,
    ) -> Any:
        """Chạy `factory(client)` trên loop nền và chờ hữu hạn; hết hạn thì hủy, không xếp hàng."""
        if self._closed:
            raise NatsSpeedViewError("NatsSpeedView đã đóng, không nhận thao tác mới")
        limit = float(self._config.op_timeout_sec if timeout is None else timeout)

        async def _runner() -> Any:
            client = self._nc
            if client is None:
                raise NatsSpeedViewError(
                    f"Chưa kết nối được cụm NATS ({', '.join(self._config.urls)}){self._error_detail()}"
                )
            return await asyncio.wait_for(factory(client), timeout=limit)

        future = asyncio.run_coroutine_threadsafe(_runner(), self._loop)
        try:
            return future.result(timeout=limit + _SUBMIT_MARGIN_SEC)
        except FutureTimeoutError as exc:
            future.cancel()
            raise NatsSpeedViewError(
                f"Thao tác broker vượt deadline {limit:g}s{self._error_detail()}"
            ) from exc

    async def _shutdown_then_stop(self) -> None:
        """Dọn tài nguyên trước, chỉ dừng loop sau khi cleanup hoàn tất."""
        try:
            await self._shutdown()
        finally:
            self._connected.clear()
            # Hẹn stop qua call_soon để callback hoàn tất Future của run_coroutine_threadsafe
            # chạy trước khi loop dừng (stop() trực tiếp sẽ khiến caller chờ hết timeout).
            self._loop.call_soon(self._loop.stop)

    def close(self, timeout: float = 5.0) -> None:
        """Idempotent; an toàn khi gọi từ thread thường lẫn từ chính loop thread."""
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
        if threading.current_thread() is self._thread:
            # Đang ở loop thread: chờ đồng bộ sẽ tự khóa loop nên chỉ hẹn cleanup rồi trả về.
            self._loop.create_task(self._shutdown_then_stop())
            return
        try:
            asyncio.run_coroutine_threadsafe(self._shutdown_then_stop(), self._loop).result(timeout=timeout)
        except Exception as exc:  # noqa: BLE001 - loop vẫn tự dọn rồi tự dừng
            logger.warning(
                "Shutdown NATS transport chưa xong trong %.1fs (loop vẫn tự dọn): %s", timeout, exc
            )
        self._thread.join(timeout=timeout)


class NatsSpeedView:
    """Bản NATS của hợp đồng `SpeedViewStore`; T02 chỉ hiện thực vòng đời/transport."""

    #: Bootstrap Serving phải drain nhiều page (SQLite trả hết trong một lượt).
    supports_paged_bootstrap = True

    def __init__(self, config: NatsSpeedViewConfig) -> None:
        self.config = config
        self._transport = _NatsTransport(config)
        # --- Trạng thái reader (vai trò Serving). Chỉ dùng cho fetch_batches_since.
        self._reader_lock = threading.Lock()
        self._consumer: Optional[Any] = None
        self._consumer_epoch: int = -1
        self._consumer_stale: bool = False
        self._pending: List[Tuple[int, Dict[str, Any]]] = []
        #: Metadata nội bộ cho T09 (drain bootstrap): target = last_seq của stream, scanned =
        #: đã đọc tới đâu, exhausted = broker đã xác nhận hết log tới target (timeout/lỗi KHÔNG tính là hết).
        self._reader_target_seq: int = 0
        self._reader_scanned_seq: int = 0
        self._reader_exhausted: bool = False
        # --- Snapshot incident trong RAM (vai trò Serving): refresh nền, load chỉ đọc RAM.
        self._incidents_lock = threading.Lock()
        self._incidents_ram: Optional[Tuple[dict, float]] = None
        self._incidents_backend_error: Optional[str] = None
        self._incidents_stop = threading.Event()
        self._incidents_thread: Optional[threading.Thread] = None
        #: Worker metadata cho Serving: đọc từ bucket, không cần cấu hình worker ID.
        self._workers_lock = threading.Lock()
        self._workers_ram: Dict[str, Any] = {}
        self._workers_seen: Dict[str, Any] = {}
        self._takeover_baseline: Optional[Dict[str, int]] = None
        self._reader_metadata_ok: bool = False
        self._workers_backend_error: Optional[str] = None
        self._workers_epoch: Optional[float] = None
        # --- Heartbeat / membership (vai trò worker). Một lock cục bộ cho record của writer.
        self._now_fn: Callable[[], float] = time.time
        self._op_deadline_mono: Optional[float] = None
        self._stopping = threading.Event()
        self._health_lock = threading.Lock()
        self._business_health: Optional[Dict[str, Any]] = None
        self._business_epoch: Optional[float] = None
        self._process_session = config.process_session or uuid4().hex
        self._writer_session_id = self._process_session
        self._pid = os.getpid()
        self._heartbeat_stop = threading.Event()
        self._heartbeat_thread: Optional[threading.Thread] = None
        self._frame_lock = threading.Lock()
        self._frame_cache: Optional[Dict[str, Any]] = None
        # Chỉ start thread SAU khi toàn bộ trạng thái ở trên đã tồn tại (tránh race khởi tạo).
        if config.role == ROLE_READER:
            self._incidents_thread = threading.Thread(
                target=self._incidents_refresh_loop, name="NatsSpeedViewIncidents", daemon=True
            )
            self._incidents_thread.start()
        if config.role == ROLE_WRITER:
            self._heartbeat_thread = threading.Thread(
                target=self._heartbeat_loop, name="NatsSpeedViewHeartbeat", daemon=True
            )
            self._heartbeat_thread.start()

    # ----------------------------------------------------------- lifecycle
    def wait_ready(self, timeout: Optional[float] = None) -> bool:
        """Chờ kết nối sẵn sàng trong hạn cho trước (dùng cho startup/smoke)."""
        return self._transport.wait_ready(timeout=timeout)

    def is_ready(self) -> bool:
        """True khi transport đã kết nối và chưa đóng."""
        return self._transport.is_ready()

    @property
    def last_error(self) -> Optional[BaseException]:
        """Nguyên nhân lỗi backend gần nhất (dial/`-ERR` từ broker); None nếu sạch."""
        return self._transport.last_error

    def verify_stores(self) -> Dict[str, Any]:
        """Chỉ đọc metadata ba kho đã provision (không tạo/xóa/sửa).

        Dùng cho smoke/khởi động: lỗi ACL/cấu hình/thiếu kho được báo kèm nguyên nhân.
        """
        stream_names = {
            self.config.gps_stream: self.config.gps_stream,
            self.config.incidents_bucket: f"KV_{self.config.incidents_bucket}",
            self.config.workers_bucket: f"KV_{self.config.workers_bucket}",
        }

        async def _op(client: Any) -> Dict[str, Any]:
            js = client.jetstream(timeout=self.config.op_timeout_sec)
            summary: Dict[str, Any] = {}
            for bucket, stream in stream_names.items():
                try:
                    info = await js.stream_info(stream)
                except Exception as exc:  # noqa: BLE001 - báo rõ kho nào/nguyên nhân nào
                    raise NatsSpeedViewError(
                        f"Kho {stream} chưa được provision hoặc không đọc được: "
                        f"{type(exc).__name__}: {exc}"
                    ) from exc
                cluster = info.cluster
                summary[bucket] = {
                    "stream": stream,
                    "storage": getattr(info.config.storage, "value", info.config.storage),
                    "num_replicas": info.config.num_replicas,
                    "leader": cluster.leader if cluster else None,
                    "messages": info.state.messages,
                }
            return summary

        return self._transport.submit(_op)

    def close(self) -> None:
        """Idempotent: chặn put mới + dừng thread nền trước, rồi ngừng task/loop/thread transport."""
        self.begin_shutdown()
        self._transport.close()

    # ----------------------------------------------------------- writes (Speed worker)
    def _publish_gps(
        self,
        kind: str,
        writer_session_id: str,
        route_id: int,
        dir_int: int,
        observed_epoch: float,
        payload: Any,
    ) -> int:
        """Publish một bản ghi GPS và trả về stream sequence lấy từ PubAck.

        Không dùng consumer sequence hay bộ đếm riêng; lỗi/kho đầy/quá size để nguyên
        exception đi lên theo đường persist hiện có (không trả thành công giả).
        """
        envelope = {
            "writer_session_id": str(writer_session_id),
            "kind": str(kind),
            "route_id": int(route_id),
            "dir_int": int(dir_int),
            "observed_epoch": float(observed_epoch),
            "payload": payload,
        }
        body = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        subject = f"speed.gps.{int(route_id)}"
        limit = self._clamped_limit()

        async def _op(client: Any) -> int:
            js = client.jetstream(timeout=limit)
            ack = await js.publish(subject, body)
            return int(ack.seq)

        return self._transport.submit(_op)

    def append_busmap_batch(
        self,
        writer_session_id: str,
        route_id: int,
        dir_int: int,
        observed_epoch: float,
        vehicles: Iterable[Any],
        created_at: Optional[float] = None,
    ) -> int:
        # `created_at` chỉ dùng cho prune SQLite; retention NATS do broker quản lý (max_age).
        payload_list = [
            v.model_dump(mode="json") if hasattr(v, "model_dump") else dict(v)
            for v in vehicles
        ]
        if not payload_list:
            return 0
        return self._publish_gps(
            "busmap_route", writer_session_id, route_id, dir_int, observed_epoch, payload_list
        )

    def append_timbus_hit(
        self,
        writer_session_id: str,
        route_id: int,
        dir_int: int,
        bm_v: Any,
        tb_rec: Any,
        now_epoch: float,
    ) -> int:
        bm_payload = bm_v.model_dump(mode="json") if hasattr(bm_v, "model_dump") else dict(bm_v)
        tb_payload = {
            "plate": getattr(tb_rec, "plate", getattr(bm_v, "plate", "")),
            "route": getattr(tb_rec, "route", ""),
            "speed_kmh": float(getattr(tb_rec, "speed_kmh", 0.0)),
            "latitude": float(getattr(tb_rec, "latitude", 0.0)),
            "longitude": float(getattr(tb_rec, "longitude", 0.0)),
            "fetch_timestamp": getattr(tb_rec, "fetch_timestamp", None),
        }
        return self._publish_gps(
            "timbus_hit",
            writer_session_id,
            route_id,
            dir_int,
            now_epoch,
            {"bm_v": bm_payload, "tb_rec": tb_payload},
        )

    def save_health(
        self,
        writer_session_id: str,
        pid: int,
        snapshot: Dict[str, Any],
        heartbeat_epoch: float,
    ) -> None:
        """Ghi record worker (session, pulse, health nghiệp vụ mới nhất) qua cùng lock với heartbeat.

        Lock bao trọn "cập nhật business → dựng record → put → chờ ACK" nên heartbeat không thể
        chen vào ghi bản business cũ sau bản mới. Sau stop guard thì không put mới (không gia hạn TTL).
        """
        if self._stopping.is_set():
            return
        with self._health_lock:
            if self._stopping.is_set():
                return
            self._writer_session_id = str(writer_session_id) if writer_session_id else self._process_session
            self._pid = int(pid)
            self._business_health = copy.deepcopy(snapshot) if isinstance(snapshot, dict) else {}
            self._business_epoch = float(heartbeat_epoch)
            self._put_worker_record(float(heartbeat_epoch), self._now_fn())

    def save_health_diagnostic(
        self, writer_session_id: str, pid: int, snapshot: Dict[str, Any], now_epoch: float
    ) -> None:
        """Cập nhật chẩn đoán (status/lỗi) vào health dùng chung: chỉ đổi pulse + snapshot.

        Giữ nguyên `business_epoch` (đây không phải một lượt nghiệp vụ mới), để hai lượt skip
        liên tiếp không đẩy business epoch mà chỉ đổi trạng thái/lỗi.
        """
        if self._stopping.is_set():
            return
        with self._health_lock:
            if self._stopping.is_set():
                return
            self._writer_session_id = str(writer_session_id) if writer_session_id else self._process_session
            self._pid = int(pid)
            self._business_health = copy.deepcopy(snapshot) if isinstance(snapshot, dict) else {}
            self._put_worker_record(self._business_epoch or 0.0, float(now_epoch))

    def begin_shutdown(self) -> None:
        """Chặn heartbeat/final-health put mới và dừng thread nền hữu hạn (không delete key, chờ TTL)."""
        self._stopping.set()
        self._heartbeat_stop.set()
        self._incidents_stop.set()
        for attr in ("_heartbeat_thread", "_incidents_thread"):
            thread = getattr(self, attr)
            if thread is not None and thread.is_alive():
                thread.join(timeout=3.0)
            if thread is None or not thread.is_alive():
                setattr(self, attr, None)

    def _build_worker_record(self, pulse_epoch: float, heartbeat_epoch: float) -> bytes:
        return json.dumps(
            {
                "worker_id": self.config.worker_id,
                "writer_session_id": self._writer_session_id,
                "pid": int(self._pid),
                "pulse_epoch": float(pulse_epoch),
                "business_epoch": float(heartbeat_epoch),
                "business_health": self._business_health,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")

    def _put_worker_record(self, heartbeat_epoch: float, pulse_epoch: float) -> None:
        """Gọi trong `_health_lock`: dựng record từ health nghiệp vụ mới nhất rồi put và chờ ACK."""
        key = self.config.worker_id
        if not key:
            raise NatsSpeedViewError("Vai trò writer cần SPEED_WORKER_ID để ghi heartbeat")
        value = self._build_worker_record(pulse_epoch, heartbeat_epoch)
        self._transport.submit(lambda client: self._workers_put_op(client, key, value))

    def _heartbeat_once(self) -> None:
        """Một nhịp heartbeat: chỉ đổi pulse và gắn health nghiệp vụ mới nhất (không giả progress)."""
        if self._stopping.is_set():
            return
        with self._health_lock:
            if self._stopping.is_set():
                return
            self._pid = int(self._pid)
            self._put_worker_record(self._business_epoch or 0.0, self._now_fn())

    def _heartbeat_loop(self) -> None:
        while not self._heartbeat_stop.wait(float(self.config.heartbeat_interval_sec)):
            try:
                self._heartbeat_once()
            except Exception as exc:  # noqa: BLE001 - nhịp sau thử lại, không làm chết thread
                logger.debug("Heartbeat NATS lỗi (thử lại nhịp sau): %s", exc)

    def read_membership_frame(self) -> Dict[str, Any]:
        """Frame trước lượt: ACK heartbeat của mình rồi đọc các worker ID đã cấu hình.

        `get` thành công = sống; not-found/hết TTL = vắng; lỗi = frame lỗi (một key lỗi KHÔNG
        được biến thành danh sách peer vắng). Self phải tồn tại thì frame mới hợp lệ.
        """
        frame: Dict[str, Any] = {
            "valid": False,
            "worker_ids": [],
            "workers": {},
            "self_present": False,
            "error": None,
        }
        if not self.config.worker_id or self._stopping.is_set():
            frame["error"] = "no_worker_id" if not self.config.worker_id else "stopping"
            self._cache_frame(frame)
            return frame
        configured = tuple(self.config.worker_ids)
        if not configured:
            # Thiếu danh sách ID là lỗi cấu hình: nếu tự fallback "chỉ chính mình" thì mọi worker
            # thiếu cấu hình đều nhận toàn bộ tuyến/HF (thu trùng kéo dài, khác overlap ngắn cho phép).
            frame["error"] = f"worker_ids_empty: cần {SPEED_WORKER_IDS_ENV} rõ ràng"
            self._cache_frame(frame)
            return frame
        if self.config.worker_id not in configured:
            frame["error"] = (
                f"worker_ids_missing_self: {self.config.worker_id!r} không nằm trong {list(configured)!r}"
            )
            self._cache_frame(frame)
            return frame
        try:
            self._heartbeat_once()  # ACK heartbeat của chính mình trước
        except Exception as exc:  # noqa: BLE001
            frame["error"] = f"heartbeat: {type(exc).__name__}: {exc}"
            self._cache_frame(frame)
            return frame

        ids = configured
        workers: Dict[str, Any] = {}
        errors: List[str] = []
        for worker_id in ids:
            try:
                record = self._read_worker_record(worker_id)
            except Exception as exc:  # noqa: BLE001 - lỗi đọc KHÁC vắng mặt
                errors.append(f"{worker_id}: {type(exc).__name__}: {exc}")
                continue
            if record is not None:
                workers[worker_id] = record

        frame["workers"] = workers
        frame["worker_ids"] = sorted(workers)
        frame["self_present"] = self.config.worker_id in workers
        if errors:
            frame["error"] = "; ".join(errors)
        else:
            frame["valid"] = frame["self_present"]
            if not frame["self_present"]:
                frame["error"] = "self_missing"
        self._cache_frame(frame)
        return frame

    def _cache_frame(self, frame: Dict[str, Any]) -> None:
        with self._frame_lock:
            self._frame_cache = copy.deepcopy(frame)

    def cached_membership_frame(self) -> Optional[Dict[str, Any]]:
        """Bản sao frame gần nhất trong RAM (cho health/chẩn đoán, không I/O)."""
        with self._frame_lock:
            return copy.deepcopy(self._frame_cache) if self._frame_cache is not None else None

    def compute_assignment(
        self, live_worker_ids: Any, route_ids: Any
    ) -> Tuple[List[int], bool]:
        """`R=sorted(route_ids)`, `L=sorted(live)`: tuyến `R[i]` thuộc `L[i mod len(L)]`; HF cho ID nhỏ nhất."""
        live = sorted(str(w) for w in live_worker_ids)
        routes = sorted(int(r) for r in route_ids)
        me = self.config.worker_id
        if not live or me not in live:
            return [], False
        assigned = [route for index, route in enumerate(routes) if live[index % len(live)] == me]
        return assigned, live[0] == me

    async def _workers_put_op(self, client: Any, key: str, value: bytes) -> None:
        kv = await client.jetstream(timeout=float(self.config.op_timeout_sec)).key_value(
            self.config.workers_bucket
        )
        await kv.put(key, value)  # TTL 20s do bucket quản, không set msg_ttl

    async def _workers_get_op(self, client: Any, key: str) -> Optional[bytes]:
        kv = await client.jetstream(timeout=float(self.config.op_timeout_sec)).key_value(
            self.config.workers_bucket
        )
        try:
            entry = await kv.get(key)
        except (nats_js_errors.KeyNotFoundError, nats_js_errors.KeyDeletedError):
            return None
        return entry.value

    def _read_worker_record(self, worker_id: str) -> Optional[dict]:
        raw = self._transport.submit(lambda client: self._workers_get_op(client, worker_id))
        if raw is None:
            return None
        decoded = json.loads(raw.decode("utf-8"))
        if not isinstance(decoded, dict):
            raise NatsSpeedViewError(f"Record worker {worker_id!r} không phải JSON object")
        return decoded

    def prune_expired(
        self,
        now_epoch: float,
        ttl_sec: float = DEFAULT_SPEED_VIEW_TTL_SEC,
    ) -> int:
        """NATS/JetStream quản lý TTL/retention ở broker nên adapter không prune cục bộ."""
        return 0

    # ----------------------------------------------------------- incidents (SPEED_INCIDENTS/latest)
    @staticmethod
    def _incident_epoch_parser() -> Callable[[Any], Optional[float]]:
        """Import trễ để đường NATS không kéo theo stack Serving khi chỉ dùng GPS."""
        from modules.eta.serving.live_feed import parse_strict_incident_epoch

        return parse_strict_incident_epoch

    async def _incidents_get_op(self, client: Any) -> Optional[Tuple[Any, bytes]]:
        kv = await client.jetstream(timeout=float(self.config.op_timeout_sec)).key_value(
            self.config.incidents_bucket
        )
        try:
            entry = await kv.get("latest")
        except (nats_js_errors.KeyNotFoundError, nats_js_errors.KeyDeletedError):
            return None
        return entry, entry.value

    async def _incidents_create_op(self, client: Any, value: bytes) -> None:
        kv = await client.jetstream(timeout=float(self.config.op_timeout_sec)).key_value(
            self.config.incidents_bucket
        )
        await kv.create("latest", value)

    async def _incidents_update_op(self, client: Any, value: bytes, revision: int) -> None:
        kv = await client.jetstream(timeout=float(self.config.op_timeout_sec)).key_value(
            self.config.incidents_bucket
        )
        await kv.update("latest", value, last=int(revision))

    def _read_incidents_entry(
        self, timeout: Optional[float] = None
    ) -> Optional[Tuple[Any, dict, float]]:
        """Đọc `SPEED_INCIDENTS/latest`; trả `(entry, payload, receive_epoch)` hoặc None nếu chưa có.

        Lỗi backend/transport raise (không nuốt) để caller phân biệt với input bị từ chối.
        """
        raw = self._transport.submit(self._incidents_get_op, timeout=timeout)
        if raw is None:
            return None
        entry, value = raw
        decoded = json.loads(value.decode("utf-8"))
        if not isinstance(decoded, dict) or not isinstance(decoded.get("payload"), dict):
            raise NatsSpeedViewError("Giá trị SPEED_INCIDENTS/latest không đúng envelope payload/receive_epoch")
        return entry, decoded["payload"], float(decoded.get("receive_epoch") or 0.0)

    @staticmethod
    def _is_cas_conflict(exc: BaseException) -> bool:
        return nats_js_errors is not None and isinstance(
            exc, nats_js_errors.KeyWrongLastSequenceError
        )

    @classmethod
    def _incident_source_allows(
        cls,
        source_epoch: float,
        has_fetched_at: bool,
        stored_payload: dict,
        stored_receive_epoch: float,
    ) -> bool:
        """Luật monotonic giống `SpeedViewStore.save_incidents`: cũ hơn bị từ chối, bằng thì nhận."""
        stored_fetched_at = stored_payload.get("fetched_at")
        stored_has_ts = stored_fetched_at is not None and str(stored_fetched_at).strip() != ""
        if stored_has_ts and not has_fetched_at:
            return False  # thiếu timestamp không được thay bản có timestamp
        if stored_has_ts:
            current_epoch = cls._incident_epoch_parser()(stored_fetched_at)
            if current_epoch is None:
                current_epoch = float(stored_receive_epoch)
        else:
            current_epoch = float(stored_receive_epoch)
        return float(source_epoch) >= float(current_epoch)

    def _cas_time_left(self, deadline: float) -> float:
        """Thời gian còn lại cho cả lượt CAS; hết deadline thì raise (không nuốt, không chạy quá budget)."""
        left = deadline - time.monotonic()
        if left <= 0:
            raise NatsSpeedViewError(
                f"Hết deadline cập nhật {self.config.incidents_bucket}/latest"
            )
        return left

    def save_incidents(self, payload: dict, updated_epoch: float) -> bool:
        """CAS `SPEED_INCIDENTS/latest`: đọc revision, kiểm guard source-time rồi update (không put mù).

        `False` chỉ dành cho input/source bị từ chối; lỗi persistence/backend raise để đi đúng
        đường chẩn đoán hiện có (poller ghi `incident_error`, không tăng `last_sync_epoch`).
        """
        if not isinstance(payload, dict):
            return False
        fetched_at = payload.get("fetched_at")
        has_fetched_at = fetched_at is not None and str(fetched_at).strip() != ""
        if has_fetched_at:
            source_epoch = self._incident_epoch_parser()(fetched_at)
            if source_epoch is None:
                logger.warning("Bỏ qua snapshot incidents có fetched_at không hợp lệ: %r", fetched_at)
                return False
        else:
            source_epoch = float(updated_epoch)

        value = json.dumps(
            {"payload": payload, "receive_epoch": float(updated_epoch)},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        deadline = time.monotonic() + float(self.config.op_timeout_sec)

        while True:
            stored = self._read_incidents_entry(timeout=self._cas_time_left(deadline))

            if stored is None:
                try:
                    self._transport.submit(
                        lambda client: self._incidents_create_op(client, value),
                        timeout=self._cas_time_left(deadline),
                    )
                except Exception as exc:  # noqa: BLE001 - conflict thì đọc lại trong deadline
                    if self._is_cas_conflict(exc):
                        continue
                    raise
                return True

            entry, stored_payload, stored_receive_epoch = stored
            if not self._incident_source_allows(
                source_epoch, has_fetched_at, stored_payload, stored_receive_epoch
            ):
                return False

            try:
                self._transport.submit(
                    lambda client: self._incidents_update_op(client, value, entry.revision),
                    timeout=self._cas_time_left(deadline),
                )
            except Exception as exc:  # noqa: BLE001 - conflict thì đọc lại/tính lại guard
                if self._is_cas_conflict(exc):
                    continue
                raise
            return True

    # ----------------------------------------------------------- reads (Serving)
    def _generation_id(self, info: Any) -> Optional[str]:
        """`db_id = stream name + stream_info.created`; chỉ stream tạo lại mới đổi."""
        created = getattr(info, "created", None)
        if created is None:
            return f"{self.config.gps_stream}:unknown"
        return f"{self.config.gps_stream}:{created.isoformat()}"

    @staticmethod
    def _route_id_from_subject(subject: Optional[str]) -> Optional[int]:
        if not subject:
            return None
        try:
            return int(str(subject).rsplit(".", 1)[-1])
        except (TypeError, ValueError):
            return None

    @classmethod
    def _decode_envelope(cls, seq: int, subject: Optional[str], data: bytes) -> Dict[str, Any]:
        """Giải envelope JSON; record hỏng giữ đúng shape + `decode_error` để service dừng tại seq đó."""
        item: Dict[str, Any] = {
            "seq": int(seq),
            "writer_session_id": "",
            "kind": "",
            "route_id": cls._route_id_from_subject(subject) or 0,
            "dir_int": 0,
            "observed_epoch": 0.0,
            "payload": None,
        }
        try:
            envelope = json.loads(data.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - poison phải nổi lên, không lọc bỏ
            item["decode_error"] = f"{type(exc).__name__}: {exc}"
            return item
        if not isinstance(envelope, dict):
            item["decode_error"] = f"TypeError: envelope phải là object, nhận {type(envelope).__name__}"
            return item
        try:
            item["writer_session_id"] = str(envelope.get("writer_session_id") or "")
            item["kind"] = str(envelope["kind"])
            item["route_id"] = int(envelope["route_id"])
            item["dir_int"] = int(envelope["dir_int"])
            item["observed_epoch"] = float(envelope["observed_epoch"])
            item["payload"] = envelope.get("payload")
        except Exception as exc:  # noqa: BLE001
            item["decode_error"] = f"{type(exc).__name__}: {exc}"
        return item

    async def _dispose_consumer(self) -> None:
        consumer, self._consumer = self._consumer, None
        self._consumer_epoch = -1
        if consumer is not None:
            try:
                await consumer.unsubscribe()
            except Exception as exc:  # noqa: BLE001
                logger.debug("Bỏ consumer cũ gặp lỗi (bỏ qua): %s", exc)

    async def _fetch_page_op(self, client: Any, start_seq: int, restart: bool) -> List[Tuple[int, str, bytes]]:
        """Chạy trên loop: dựng lại consumer theo cursor an toàn khi cần, rồi pull đúng một page."""
        limit = self._clamped_limit()
        epoch = self._transport.connection_epoch
        if restart or self._consumer is None or self._consumer_epoch != epoch:
            await self._dispose_consumer()
            config = nats_api.ConsumerConfig(
                ack_policy=nats_api.AckPolicy.NONE,
                deliver_policy=nats_api.DeliverPolicy.BY_START_SEQUENCE,
                opt_start_seq=int(start_seq),
                inactive_threshold=120.0,
            )
            self._consumer = await client.jetstream(timeout=limit).pull_subscribe(
                "speed.gps.*", stream=self.config.gps_stream, config=config
            )
            self._consumer_epoch = epoch
        try:
            messages = await self._consumer.fetch(batch=int(self.config.page_size), timeout=limit)
        except Exception:
            # Consumer có thể đã chết (stream/node tạo lại) hoặc inbox hỏng: bỏ để lần sau
            # dựng lại từ cursor an toàn thay vì bám tiếp delivery cursor.
            await self._dispose_consumer()
            raise
        return [
            (int(message.metadata.sequence.stream), message.subject, message.data) for message in messages
        ]

    async def _stream_info_op(self, client: Any) -> Any:
        return await client.jetstream(timeout=self._clamped_limit()).stream_info(
            self.config.gps_stream
        )

    def set_operation_deadline(self, deadline_monotonic: Optional[float]) -> None:
        """Giới hạn I/O của lượt hiện tại theo deadline (bootstrap drain dùng để bao trọn budget)."""
        self._op_deadline_mono = deadline_monotonic

    def _clamped_limit(self) -> float:
        """Timeout thao tác = min(op_timeout, thời gian còn lại của lượt); hết hạn ⇒ raise."""
        base = float(self.config.op_timeout_sec)
        deadline = self._op_deadline_mono
        if deadline is None:
            return base
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise NatsSpeedViewError("Hết deadline bootstrap trước thao tác broker")
        return max(0.01, min(base, remaining))

    def fetch_batches_since(
        self,
        last_seq: int,
        known_session_id: Optional[str],
        min_epoch: float,
        known_db_id: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], int, Optional[str], Optional[str], bool]:
        """Đọc một page GPS từ stream, giữ nguyên tuple trả về của `SpeedViewStore`.

        `last_seq` là cursor an toàn do caller xác nhận (đã apply/scan); chỉ bỏ đúng prefix
        này khỏi buffer, phần chưa apply được giữ lại. Consumer luôn dựng lại từ cursor an toàn
        khi generation đổi hoặc reconnect, không bám theo delivery cursor của AckNone.
        """
        with self._reader_lock:
            return self._fetch_batches_since(last_seq, known_session_id, min_epoch, known_db_id)

    def _fetch_batches_since(
        self,
        last_seq: int,
        known_session_id: Optional[str],
        min_epoch: float,
        known_db_id: Optional[str],
    ) -> Tuple[List[Dict[str, Any]], int, Optional[str], Optional[str], bool]:
        limit = self._clamped_limit()
        try:
            info = self._transport.submit(self._stream_info_op, timeout=limit)
        except Exception as exc:  # noqa: BLE001 - metadata lỗi không được giả thành kho rỗng
            logger.warning("Không đọc được metadata %s (giữ cursor): %s", self.config.gps_stream, exc)
            self._reader_metadata_ok = False
            self._reader_exhausted = False
            return [], int(last_seq), known_session_id, known_db_id, False

        self._reader_metadata_ok = True
        db_id = self._generation_id(info)
        target = int(info.state.last_seq)
        self._reader_target_seq = target

        effective_last_seq = int(last_seq)
        session_reset = (
            (known_db_id is not None and db_id is not None and db_id != known_db_id)
            or target < effective_last_seq
        )
        if session_reset:
            effective_last_seq = 0
            self._pending = []
            self._consumer_stale = True
            self._reader_scanned_seq = 0

        # Chỉ bỏ prefix caller đã xác nhận; giữ phần chưa apply.
        if effective_last_seq > 0:
            self._pending = [entry for entry in self._pending if entry[0] > effective_last_seq]

        # Retention xoá hết message nhưng NATS giữ sequence (messages=0, last_seq>0).
        # Khi metadata chứng minh không còn record nào tới target thì không fetch nữa.
        stream_empty = int(info.state.messages) == 0
        no_records_to_target = stream_empty or effective_last_seq >= target

        fetch_error = False
        if not self._pending and not no_records_to_target:
            restart = self._consumer_stale
            try:
                raw_page = self._transport.submit(
                    lambda client: self._fetch_page_op(client, effective_last_seq + 1, restart),
                    timeout=limit,
                )
            except Exception as exc:  # noqa: BLE001 - fetch lỗi/timeout không phải bằng chứng hết dữ liệu
                logger.warning("Fetch %s lỗi (không tính là hết): %s", self.config.gps_stream, exc)
                self._consumer_stale = True
                fetch_error = True
            else:
                self._consumer_stale = False
                self._pending = [
                    (seq, self._decode_envelope(seq, subject, data)) for seq, subject, data in raw_page
                ]
                if self._pending:
                    self._reader_scanned_seq = max(self._reader_scanned_seq, self._pending[-1][0])

        batches: List[Dict[str, Any]] = []
        new_last_seq = effective_last_seq
        for seq, item in self._pending:
            if seq <= effective_last_seq:
                continue
            new_last_seq = seq
            if item.get("decode_error") is None and float(item["observed_epoch"]) < float(min_epoch):
                continue  # hợp lệ nhưng quá cũ: bỏ khỏi page, vẫn tính là đã scan
            batches.append(item)

        if not self._pending and no_records_to_target:
            # Broker đã chứng minh hết phần log tới target: tiến cursor an toàn tới target.
            new_last_seq = max(new_last_seq, target)
            self._reader_scanned_seq = max(self._reader_scanned_seq, target)

        current_session = known_session_id
        if self._pending:
            last_session = self._pending[-1][1]["writer_session_id"]
            if last_session:
                current_session = last_session

        scanned = max(effective_last_seq, self._reader_scanned_seq, new_last_seq)
        self._reader_scanned_seq = scanned
        self._reader_exhausted = (not fetch_error) and scanned >= target

        return batches, int(new_last_seq), current_session, db_id, session_reset

    def load_incidents(self) -> Optional[Tuple[dict, float]]:
        """Chỉ trả bản sao RAM độc lập (deep copy) nên caller sửa kết quả không đụng cache."""
        with self._incidents_lock:
            snapshot = self._incidents_ram
        if snapshot is None:
            return None
        payload, receive_epoch = snapshot
        return copy.deepcopy(payload), float(receive_epoch)

    @property
    def incidents_backend_error(self) -> Optional[str]:
        """Lỗi backend gần nhất của vòng refresh incident (None khi refresh khỏe)."""
        with self._incidents_lock:
            return self._incidents_backend_error

    def _set_incidents_ram(self, snapshot: Optional[Tuple[dict, float]]) -> None:
        with self._incidents_lock:
            self._incidents_ram = snapshot
            self._incidents_backend_error = None

    def _note_incidents_error(self, message: str) -> None:
        with self._incidents_lock:
            should_log = self._incidents_backend_error != message
            self._incidents_backend_error = message
        if should_log:
            logger.warning("Refresh snapshot incidents lỗi (giữ bản RAM cũ): %s", message)

    def _incidents_refresh_loop(self) -> None:
        """Vòng nền độc lập với GPS fetch/apply: lỗi giữ nguyên bản RAM cũ và báo backend error.

        Refresh incident và worker metadata tách nhau nên lỗi một phần không chặn phần còn lại.
        """
        ready_deadline = time.monotonic() + min(1.0, max(0.1, float(self.config.dial_timeout_sec)))
        while not self._incidents_stop.is_set() and not self._transport.is_ready():
            if time.monotonic() >= ready_deadline:
                break
            self._incidents_stop.wait(0.05)

        while not self._incidents_stop.is_set():
            try:
                entry = self._read_incidents_entry()
            except Exception as exc:  # noqa: BLE001
                self._note_incidents_error(f"{type(exc).__name__}: {exc}")
            else:
                if entry is None:
                    self._set_incidents_ram(None)
                else:
                    _kv_entry, payload, receive_epoch = entry
                    self._set_incidents_ram((payload, receive_epoch))
            self._refresh_worker_records()
            self._incidents_stop.wait(float(self.config.incidents_refresh_sec))

    async def _list_worker_records_op(self, client: Any) -> Dict[str, Any]:
        """Liệt kê key worker trong bucket (Serving không cần cấu hình ID) rồi đọc từng record."""
        kv = await client.jetstream(timeout=self._clamped_limit()).key_value(self.config.workers_bucket)
        records: Dict[str, Any] = {}
        try:
            keys = await kv.keys()
        except nats_js_errors.NoKeysError:
            return records  # bucket rỗng là trạng thái hợp lệ, không phải lỗi backend
        for key in keys:
            try:
                entry = await kv.get(key)
            except (nats_js_errors.KeyNotFoundError, nats_js_errors.KeyDeletedError):
                continue
            try:
                decoded = json.loads(entry.value.decode("utf-8"))
            except Exception:  # noqa: BLE001 - record hỏng không làm hỏng cả lượt đọc
                continue
            if isinstance(decoded, dict):
                records[str(key)] = decoded
        return records

    def _refresh_worker_records(self) -> None:
        """Vòng nền: lỗi operation/quorum báo ngay trong RAM, không chờ stale 120s."""
        try:
            records = self._transport.submit(self._list_worker_records_op)
        except Exception as exc:  # noqa: BLE001
            message = f"{type(exc).__name__}: {exc}"
            with self._workers_lock:
                should_log = self._workers_backend_error != message
                self._workers_backend_error = message
            if should_log:
                logger.warning("Refresh worker metadata lỗi (giữ cache cũ): %s", message)
            return
        now = self._now_fn()
        with self._workers_lock:
            self._workers_ram = records
            self._workers_backend_error = None
            self._workers_epoch = now
            for key, record in records.items():
                self._workers_seen[key] = record
            lost = [key for key in self._workers_seen if key not in records]
            if lost:
                if self._takeover_baseline is None:
                    # Mốc so sánh KHÔNG dùng đồng hồ giữa host: chụp cycle_count của worker còn sống,
                    # hết giai đoạn tiếp quản khi có worker sống tăng cycle_count so với mốc này.
                    self._takeover_baseline = {
                        wid: int((rec.get("business_health") or {}).get("cycle_count") or 0)
                        for wid, rec in records.items()
                    }
            else:
                self._takeover_baseline = None

    def load_health(
        self,
        now_epoch: float,
        stale_after_sec: float = DEFAULT_HEALTH_STALE_SEC,
    ) -> Dict[str, Any]:
        """Tổng hợp health từ RAM (không I/O mạng trên thread gọi).

        Counters chỉ lấy từ session đang sống; progress lấy theo worker chậm nhất đang phủ tuyến;
        circuit OPEN tổng chỉ để chẩn đoán; incident lấy từ snapshot chung nên không bị worker
        không nhận HF ghi đè thành 0.
        """
        from modules.eta.serving.speed_poller import is_operating_hours

        now = float(now_epoch)
        with self._workers_lock:
            records = copy.deepcopy(self._workers_ram)
            seen = copy.deepcopy(self._workers_seen)
            baseline = dict(self._takeover_baseline) if self._takeover_baseline is not None else None
            backend_error = self._workers_backend_error
        incidents_error = self.incidents_backend_error
        with self._incidents_lock:
            incidents_snapshot = self._incidents_ram

        live_ids = sorted(records)
        workers_detail: Dict[str, Any] = {}
        counts_total: Dict[str, int] = {}
        last_cycle_candidates = []
        newest_pulse: Optional[float] = None
        slowest_last_error = None
        circuit_open = False
        error_streak = 0
        for worker_id in sorted(set(seen) | set(live_ids)):
            record = records.get(worker_id) or seen.get(worker_id) or {}
            health = record.get("business_health") if isinstance(record.get("business_health"), dict) else {}
            pulse = record.get("pulse_epoch")
            age = round(max(0.0, now - float(pulse)), 1) if isinstance(pulse, (int, float)) else None
            is_live = worker_id in records
            workers_detail[worker_id] = {
                "worker_id": worker_id,
                "live": is_live,
                "writer_session_id": record.get("writer_session_id"),
                "worker_pid": record.get("pid"),
                "pulse_epoch": pulse,
                "heartbeat_age_sec": age,
                "business_epoch": record.get("business_epoch"),
                "status": health.get("status"),
                "cycle_count": health.get("cycle_count", 0),
                "last_cycle_epoch": health.get("last_cycle_epoch"),
                "counts": dict(health.get("counts") or {}),
                "last_error": health.get("last_error"),
            }
            if not is_live:
                continue
            for key, value in (health.get("counts") or {}).items():
                counts_total[key] = counts_total.get(key, 0) + int(value or 0)
            last_cycle_candidates.append(health.get("last_cycle_epoch"))
            if isinstance(pulse, (int, float)):
                newest_pulse = pulse if newest_pulse is None else max(newest_pulse, float(pulse))
            if health.get("circuit_state") == "OPEN":
                circuit_open = True
            error_streak = max(error_streak, int(health.get("error_streak") or 0))
            if slowest_last_error is None and health.get("last_error"):
                slowest_last_error = health.get("last_error")

        known_cycles = [value for value in last_cycle_candidates if value is not None]
        base: Dict[str, Any] = {
            "mode": "external",
            "status": "degraded",
            "operating_hours": is_operating_hours(now),
            "cycle_count": sum(workers_detail[wid]["cycle_count"] or 0 for wid in live_ids),
            "last_cycle_epoch": min(known_cycles) if known_cycles else None,
            "last_cycle_age_sec": None,
            "last_cycle_duration_sec": None,
            "heartbeat_epoch": newest_pulse,
            "heartbeat_age_sec": (
                round(max(0.0, now - newest_pulse), 1) if newest_pulse is not None else None
            ),
            "circuit_state": "OPEN" if circuit_open else "CLOSED",
            "circuit_remaining_sec": 0.0,
            "error_streak": error_streak,
            "last_error": backend_error or slowest_last_error,
            "counts": counts_total,
            "gap_routes_top": {},
            "incidents": {"fetched_at": None, "count": 0, "last_sync_epoch": None, "error": incidents_error},
            "workers": workers_detail,
            "backend_status": {"state": "error" if backend_error else "ok", "error": backend_error},
            "bootstrap": {
                "target_seq": self._reader_target_seq,
                "scanned_seq": self._reader_scanned_seq,
                "exhausted": self._reader_exhausted,
            },
        }
        representative = live_ids[0] if live_ids else None
        if representative is not None:
            base["writer_session_id"] = workers_detail[representative]["writer_session_id"]
            base["worker_pid"] = workers_detail[representative]["worker_pid"]
        if base["last_cycle_epoch"] is not None:
            base["last_cycle_age_sec"] = round(max(0.0, now - float(base["last_cycle_epoch"])), 1)

        if incidents_snapshot is not None:
            payload, receive_epoch = incidents_snapshot
            base["incidents"] = {
                "fetched_at": payload.get("fetched_at"),
                "count": len(payload.get("incidents") or []),
                "last_sync_epoch": receive_epoch,
                "error": incidents_error,
            }

        # Tiếp quản: peer vừa vắng thì phải có worker sống TĂNG cycle_count so với mốc chụp lúc phát
        # hiện vắng (không so wall-clock giữa host, tránh lệch đồng hồ LAN).
        takeover_pending = bool(live_ids) and baseline is not None and not any(
            workers_detail[wid]["cycle_count"] > int(baseline.get(wid, 0)) for wid in live_ids
        )
        business_age = (
            round(max(0.0, now - float(min(known_cycles))), 1) if known_cycles else None
        )
        business_stale = business_age is not None and business_age > float(stale_after_sec)
        worker_degraded = any(
            workers_detail[wid]["status"] == "degraded" for wid in live_ids
        )

        if not live_ids:
            base["status"] = "degraded"  # mọi worker vắng/chưa có membership
        elif backend_error:
            base["status"] = "degraded"  # lỗi operation/quorum phản ánh ngay, không chờ stale 120s
        elif worker_degraded:
            base["status"] = "degraded"  # worker tự báo degraded (membership lỗi) dù pulse còn mới
        elif not base["operating_hours"]:
            # Ngoài giờ: backend khỏe + còn worker sống là off_hours; giai đoạn tiếp quản không được
            # giữ degraded suốt đêm vì survivor vốn không chạy cycle mới ngoài giờ.
            base["status"] = "off_hours"
        elif takeover_pending:
            base["status"] = "degraded"  # peer vừa vắng, survivor chưa chứng minh đã thu phần tiếp quản
        elif any(value is None for value in last_cycle_candidates):
            base["status"] = "starting"  # chưa có cycle thì chưa coi là thu khỏe
        elif business_stale:
            base["status"] = "degraded"  # pulse còn mới nhưng tiến độ nghiệp vụ đã cũ
        else:
            base["status"] = "running"
        base["progress_stale"] = bool(business_stale)
        base["takeover_pending"] = bool(takeover_pending)
        return base

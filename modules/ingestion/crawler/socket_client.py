"""Low-level diagnostic/fallback transport for BusMap vehicle_hn/get (strict SSL, capped read)."""
from __future__ import annotations

import json
import socket
import threading
import time
from typing import Any

from config.system_config import (
    HTTP_MAX_RESPONSE_BYTES,
    SOCKET_RETRY_TIMEOUT_SEC,
    SOCKET_TIMEOUT_SEC,
    get_hanoi_time,
)

from .device_pool import get_busmap_device_id
from .http_utils import (
    build_ssl_context,
    decode_chunked_body,
    parse_http_status_code,
    read_http_response_capped,
)

_SSL_CONTEXT = build_ssl_context(prefer_certifi=False)
_BUSMAP_HOST = "api.busmap.city"
_BUSMAP_IP_CACHE: str | None = None
_BUSMAP_IP_RESOLVED_AT = 0.0
_IP_CACHE_TTL_SEC = 600.0
_IP_FAIL_BACKOFF_SEC = 30.0
_IP_CACHE_LOCK = threading.Lock()


def get_busmap_ip() -> str:
    """Cache DNS resolution for api.busmap.city in RAM with failure backoff."""
    global _BUSMAP_IP_CACHE, _BUSMAP_IP_RESOLVED_AT
    now = time.time()
    with _IP_CACHE_LOCK:
        ttl = _IP_FAIL_BACKOFF_SEC if _BUSMAP_IP_CACHE == _BUSMAP_HOST else _IP_CACHE_TTL_SEC
        if _BUSMAP_IP_CACHE is None or (now - _BUSMAP_IP_RESOLVED_AT) > ttl:
            try:
                _BUSMAP_IP_CACHE = socket.gethostbyname(_BUSMAP_HOST)
            except OSError:
                _BUSMAP_IP_CACHE = _BUSMAP_HOST
            _BUSMAP_IP_RESOLVED_AT = now
        return _BUSMAP_IP_CACHE


def _decode_http_body(header: bytes, body: bytes) -> bytes:
    return decode_chunked_body(header, body)


def _send_vehicle_get_once(v_id: int, dev_id: str, target_host: str, timeout: float) -> tuple[int | None, bytes]:
    raw_req = (
        f"GET /v2/public/busmap/vehicle_hn/get?id={v_id} HTTP/1.1\r\n"
        f"Host: {_BUSMAP_HOST}\r\n"
        "language: vi\r\n"
        "client-version: android|20600\r\n"
        f"device-id: {dev_id}\r\n"
        "package-name: com.t7.busmaphn\r\n"
        "Connection: close\r\n\r\n"
    )
    with socket.create_connection((target_host, 443), timeout=timeout) as sock:
        sock.settimeout(timeout)
        with _SSL_CONTEXT.wrap_socket(sock, server_hostname=_BUSMAP_HOST) as ssock:
            ssock.settimeout(timeout)
            ssock.sendall(raw_req.encode("utf-8"))
            header, body = read_http_response_capped(ssock, max_bytes=HTTP_MAX_RESPONSE_BYTES)
    status = parse_http_status_code(header)
    decoded = _decode_http_body(header, body) if body else b""
    return status, decoded


def _parse_vehicle_payload(body: bytes) -> dict[str, Any] | None:
    if not body:
        return None
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, list) and data and isinstance(data[0], dict):
        item = dict(data[0])
        item["_crawled_at"] = get_hanoi_time().isoformat()
        return item
    return None


def fetch_single_bus_raw_status(v_id: int) -> tuple[dict[str, Any] | None, int | None, str | None]:
    """Query vehicle_hn/get and return (item, http_status, error_message)."""
    dev_id = get_busmap_device_id(v_id=v_id)
    target_host = get_busmap_ip()
    try:
        status, body = _send_vehicle_get_once(v_id, dev_id, target_host, SOCKET_TIMEOUT_SEC)
        if status == 429 or b"LOCKED" in body:
            new_dev_id = get_busmap_device_id(v_id=v_id, bad_device_id=dev_id, force_rotate=True)
            status, body = _send_vehicle_get_once(v_id, new_dev_id, target_host, SOCKET_RETRY_TIMEOUT_SEC)
        if status is None or not (200 <= status < 300):
            return None, status, f"HTTP {status}"
        return _parse_vehicle_payload(body), status, None
    except Exception as exc:
        return None, None, f"{type(exc).__name__}: {exc}"


def fetch_single_bus_raw(v_id: int) -> dict[str, Any] | None:
    """Backward-compatible wrapper returning raw vehicle dict or None."""
    item, _, _ = fetch_single_bus_raw_status(v_id)
    return item

"""Fleet route catalog & cluster configuration management (atomic I/O, strict SSL)."""
from __future__ import annotations

import json
import socket
from typing import Any

from config.system_config import CONFIG_FILE, HTTP_MAX_RESPONSE_BYTES, SOCKET_TIMEOUT_SEC

from .device_pool import get_busmap_device_id
from .http_utils import (
    atomic_write_json,
    build_ssl_context,
    decode_chunked_body,
    parse_http_status_code,
    read_http_response_capped,
)

_SSL_CONTEXT = build_ssl_context(prefer_certifi=False)


def load_cluster_config(config_path: str = CONFIG_FILE) -> dict[str, Any]:
    """Read cluster route catalog JSON."""
    with open(config_path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def save_cluster_config(config: dict[str, Any], config_path: str = CONFIG_FILE) -> None:
    """Atomically save cluster route catalog JSON."""
    atomic_write_json(config_path, config, indent=2)


def search_vehicles_by_query(query: str, limit: int = 50) -> list[dict[str, Any]]:
    """Search vehicles on BusMap API by route code or license plate."""
    dev_id = get_busmap_device_id()
    raw_req = (
        f"GET /v2/public/busmap/search_vehicle_v2?regionCode=hn&limit={limit}&vehicleId={query}&page=0 HTTP/1.1\r\n"
        "Host: api.busmap.city\r\n"
        "language: vi\r\n"
        "client-version: android|20600\r\n"
        f"device-id: {dev_id}\r\n"
        "package-name: com.t7.busmaphn\r\n"
        "Connection: close\r\n\r\n"
    )
    try:
        with socket.create_connection(("api.busmap.city", 443), timeout=max(5.0, SOCKET_TIMEOUT_SEC)) as sock:
            with _SSL_CONTEXT.wrap_socket(sock, server_hostname="api.busmap.city") as ssock:
                ssock.sendall(raw_req.encode("utf-8"))
                header, body = read_http_response_capped(ssock, max_bytes=HTTP_MAX_RESPONSE_BYTES)
        status = parse_http_status_code(header)
        if status is None or not (200 <= status < 300) or not body:
            return []
        decoded = decode_chunked_body(header, body)
        data = json.loads(decoded.decode("utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []

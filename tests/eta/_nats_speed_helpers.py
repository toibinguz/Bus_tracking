"""Helper dùng chung cho các test adapter NATS Speed View (T02+).

Tên bắt đầu bằng `_` nên pytest không thu thập file này như một test module.
Không cần broker vẫn import được; các test thật dùng `requires_broker`/`requires_nats_py`.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
from typing import Any, List, Optional, Tuple
from urllib.parse import urlparse

import pytest

from modules.eta.serving import nats_speed_view

GPS_STREAM = "SPEED_GPS"
BROKER_SKIP_REASON = "Cần nats-py và cụm NATS thật đang chạy (SPEED_NATS_URLS)"
NATS_PY_SKIP_REASON = "Cần nats-py để chạy transport"


def nats_py_available() -> bool:
    return nats_speed_view.nats is not None


def broker_urls() -> Tuple[str, ...]:
    raw = (os.environ.get("SPEED_NATS_URLS") or "").strip()
    return tuple(url.strip() for url in raw.split(",") if url.strip())


def any_url_reachable(urls: Optional[Tuple[str, ...]] = None) -> bool:
    for url in broker_urls() if urls is None else urls:
        parsed = urlparse(url)
        if not parsed.hostname:
            continue
        try:
            with socket.create_connection((parsed.hostname, parsed.port or 4222), timeout=1.0):
                return True
        except OSError:
            continue
    return False


requires_nats_py = pytest.mark.skipif(not nats_py_available(), reason=NATS_PY_SKIP_REASON)
requires_broker = pytest.mark.skipif(
    not nats_py_available() or not any_url_reachable(),
    reason=BROKER_SKIP_REASON,
)


def reader_credentials() -> Tuple[Optional[str], Optional[str]]:
    """Credential đọc (Serving): ưu tiên `SPEED_NATS_READER_*`, lùi về `SPEED_NATS_*`."""
    user = os.environ.get("SPEED_NATS_READER_USER") or os.environ.get("SPEED_NATS_USER")
    password = os.environ.get("SPEED_NATS_READER_PASSWORD") or os.environ.get("SPEED_NATS_PASSWORD")
    return user, password


def worker_credentials(index: int) -> Tuple[Optional[str], Optional[str]]:
    """Credential writer `speed-<index>`: ưu tiên `SPEED_NATS_WORKER<index>_*`, lùi về `SPEED_NATS_*`."""
    user = os.environ.get(f"SPEED_NATS_WORKER{index}_USER") or os.environ.get("SPEED_NATS_USER")
    password = os.environ.get(f"SPEED_NATS_WORKER{index}_PASSWORD") or os.environ.get("SPEED_NATS_PASSWORD")
    return user, password


async def _connect(user: Optional[str], password: Optional[str]) -> Any:
    import nats

    return await nats.connect(
        servers=list(broker_urls()), user=user, password=password, connect_timeout=2.0
    )


def gps_stream_count() -> int:
    """Số message hiện có trong `SPEED_GPS` (đọc bằng reader độc lập)."""

    async def _run() -> int:
        client = await _connect(*reader_credentials())
        try:
            info = await client.jetstream(timeout=5).stream_info(GPS_STREAM)
            return int(info.state.messages)
        finally:
            await client.close()

    return asyncio.run(_run())


def fetch_all_gps() -> List[Tuple[int, dict]]:
    """Đọc toàn bộ `SPEED_GPS` bằng reader độc lập; trả `[(stream_seq, envelope)]`."""

    async def _run() -> List[Tuple[int, dict]]:
        from nats.js import api as nats_api

        client = await _connect(*reader_credentials())
        try:
            js = client.jetstream(timeout=5)
            subscription = await js.pull_subscribe(
                "speed.gps.*",
                stream=GPS_STREAM,
                config=nats_api.ConsumerConfig(ack_policy=nats_api.AckPolicy.NONE),
            )
            records: List[Tuple[int, dict]] = []
            while True:
                try:
                    messages = await subscription.fetch(batch=100, timeout=2)
                except Exception:  # noqa: BLE001 - hết message khả dụng
                    break
                if not messages:
                    break
                for message in messages:
                    records.append(
                        (int(message.metadata.sequence.stream), json.loads(message.data.decode("utf-8")))
                    )
            return records
        finally:
            await client.close()

    return asyncio.run(_run())

"""Chọn backend Speed View và tạo adapter theo vai trò (SQLite mặc định, NATS khi external).

T02 chỉ dựng factory/config; app và worker vẫn dùng đường SQLite cũ cho tới khi được
nối ở T08/T10.
"""

from __future__ import annotations

import os
from typing import Any, Mapping, Optional, Union

from modules.eta.serving.speed_view_store import SpeedViewStore, default_speed_view_db_path

SPEED_VIEW_BACKEND_ENV = "SPEED_VIEW_BACKEND"
SUPPORTED_SPEED_VIEW_BACKENDS = ("sqlite", "nats")
DEFAULT_SPEED_VIEW_BACKEND = "sqlite"

SPEED_VIEW_ROLE_READER = "reader"
SPEED_VIEW_ROLE_WRITER = "writer"


def resolve_speed_view_backend(environ: Optional[Mapping[str, str]] = None) -> str:
    """Đọc `SPEED_VIEW_BACKEND` (mặc định sqlite); báo lỗi rõ nếu giá trị không hỗ trợ."""
    env = os.environ if environ is None else environ
    backend = (env.get(SPEED_VIEW_BACKEND_ENV) or DEFAULT_SPEED_VIEW_BACKEND).strip().lower()
    if backend not in SUPPORTED_SPEED_VIEW_BACKENDS:
        raise ValueError(
            f"{SPEED_VIEW_BACKEND_ENV} không hợp lệ: {backend!r}; "
            f"chỉ hỗ trợ {SUPPORTED_SPEED_VIEW_BACKENDS}"
        )
    return backend


def create_speed_view(
    *,
    role: str,
    environ: Optional[Mapping[str, str]] = None,
    serving_db_path: Optional[Union[str, os.PathLike]] = None,
    process_session: Optional[str] = None,
) -> Any:
    """Tạo adapter Speed View theo `SPEED_VIEW_BACKEND` và vai trò `reader`/`writer`.

    - `sqlite`: trả `SpeedViewStore` (reader mở read-only), giữ hợp đồng cũ.
    - `nats`: trả `NatsSpeedView`; import `nats-py` trễ nên đường SQLite/disabled không cần nó.
    """
    if role not in (SPEED_VIEW_ROLE_READER, SPEED_VIEW_ROLE_WRITER):
        raise ValueError(f"role không hợp lệ: {role!r}")

    backend = resolve_speed_view_backend(environ)
    if backend == "sqlite":
        db_path = default_speed_view_db_path(serving_db_path)
        return SpeedViewStore(db_path, read_only=(role == SPEED_VIEW_ROLE_READER))

    # Import trễ: chỉ nạp module NATS (và nats-py) khi thực sự dùng backend nats.
    from dataclasses import replace

    from modules.eta.serving.nats_speed_view import NatsSpeedView, NatsSpeedViewConfig

    config = NatsSpeedViewConfig.from_env(role=role, environ=environ)
    if process_session:
        config = replace(config, process_session=str(process_session))
    return NatsSpeedView(config)

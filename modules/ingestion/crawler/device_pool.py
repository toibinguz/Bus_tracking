"""Module 1.1.1: Device Identity Management (re-exports SSOT from config.system_config)."""

from config.system_config import (
    MASTER_DEVICE_POOL,
    MAX_POOL_SIZE,
    get_busmap_device_id as _get_busmap_device_id,
)


__all__ = ["MASTER_DEVICE_POOL", "MAX_POOL_SIZE", "get_busmap_device_id"]


def get_busmap_device_id(v_id=None, bad_device_id=None, force_rotate=False):
    """Allocate a Device-ID from the canonical MAX_POOL_SIZE pool."""
    del v_id
    return _get_busmap_device_id(bad_device_id=bad_device_id, force_rotate=force_rotate)


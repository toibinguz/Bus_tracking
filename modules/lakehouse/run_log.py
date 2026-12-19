"""Lightweight structured file+stdout logger for local Batch reprocessing runs."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import logging
from pathlib import Path
import sys
from typing import Any, Dict, Iterator, Tuple
from uuid import uuid4


def format_hardware_summary(hw: Dict[str, Any]) -> str:
    """Format config.hardware_guard.inspect_hardware() output into one compact log line."""
    gpu = hw.get("gpu")
    if isinstance(gpu, dict):
        gpu_str = (
            f"{gpu.get('name')} "
            f"(vram_free={gpu.get('vram_free_mb')}/{gpu.get('vram_total_mb')}MB, "
            f"temp={gpu.get('temp_c')}C)"
        )
    else:
        gpu_str = "none (CPU only)"
    return (
        f"cpu={hw.get('cpu_physical')}P/{hw.get('cpu_logical')}L "
        f"ram_avail={hw.get('ram_avail_gb')}/{hw.get('ram_total_gb')}GB "
        f"disk_free={hw.get('disk_free_gb')}GB "
        f"gpu={gpu_str}"
    )


class _FlushStreamHandler(logging.StreamHandler):
    def emit(self, record: logging.LogRecord) -> None:
        super().emit(record)
        self.flush()


class _FlushFileHandler(logging.FileHandler):
    def emit(self, record: logging.LogRecord) -> None:
        super().emit(record)
        self.flush()


@contextmanager
def batch_run_log(log_dir: Path, *, tag: str = "batch") -> Iterator[Tuple[logging.Logger, Path]]:
    """Open a per-run logger writing simultaneously to stdout and log_dir/batch_<ts>_<tag>.log."""
    log_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_tag = "".join(c if (c.isalnum() or c in "-_") else "_" for c in tag)
    log_path = log_dir / f"batch_{ts}_{safe_tag}.log"

    logger = logging.getLogger(f"bus.batch.{ts}.{uuid4().hex[:6]}")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    stream_handler = _FlushStreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    file_handler = _FlushFileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    logger.addHandler(file_handler)
    try:
        yield logger, log_path
    finally:
        for h in list(logger.handlers):
            logger.removeHandler(h)
            try:
                h.flush()
            except Exception:
                pass
            if h is not stream_handler:
                try:
                    h.close()
                except Exception:
                    pass

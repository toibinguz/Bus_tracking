"""DataLayout, relative manifest helpers, WindowPolicy, and temp artifact discovery."""
from __future__ import annotations

from datetime import date, timedelta
import os
from pathlib import Path, PurePosixPath
import re
import shutil
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from config.system_config import HDFS_BASE_PREFIX

ROOT = Path(__file__).resolve().parents[2]
BUS_DATA_ROOT_ENV = "BUS_DATA_ROOT"

_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

MANIFEST_RELPATH_KEYS: Dict[str, str] = {
    "silver_path": "silver_relpath",
    "snapshot_path": "snapshot_relpath",
    "incident_facts_path": "incident_facts_relpath",
    "silver_manifest_path": "silver_manifest_relpath",
    "gold_data_path": "gold_data_relpath",
    "data_path": "data_relpath",
    "model_dir": "model_relpath",
}


def resolve_data_root(data_root: Optional[Path | str] = None) -> Path:
    """Resolve data root from explicit argument, BUS_DATA_ROOT env, or <repo>/data."""
    if data_root is not None:
        return Path(data_root).expanduser().resolve()
    env_val = (os.environ.get(BUS_DATA_ROOT_ENV) or "").strip()
    if env_val:
        return Path(env_val).expanduser().resolve()
    return (ROOT / "data").resolve()


class DataLayout:
    """Single source of truth for all Batch and Serving paths derived from data_root."""

    def __init__(self, data_root: Optional[Path | str] = None) -> None:
        self.data_root = resolve_data_root(data_root)

    @property
    def raw_dir(self) -> Path:
        return self.data_root / "raw"

    @property
    def metadata_dir(self) -> Path:
        return self.data_root / "metadata"

    @property
    def logs_dir(self) -> Path:
        return self.data_root / "logs"

    @property
    def lakehouse_dir(self) -> Path:
        return self.data_root / "lakehouse"

    @property
    def silver_dir(self) -> Path:
        return self.lakehouse_dir / "silver"

    @property
    def baseline_dir(self) -> Path:
        return self.lakehouse_dir / "gold" / "agg_segment_travel_times"

    @property
    def features_dir(self) -> Path:
        return self.lakehouse_dir / "gold" / "causal_features"

    @property
    def models_dir(self) -> Path:
        return self.lakehouse_dir / "models"

    @property
    def releases_dir(self) -> Path:
        return self.data_root / "releases"

    @property
    def current_pointer(self) -> Path:
        return self.data_root / "serving_current.json"


def is_remote_uri(value: str) -> bool:
    return value.startswith("hdfs://") or value.startswith(HDFS_BASE_PREFIX + "/")


def to_relpath(path: Path | str, base: Path | str) -> str:
    """Convert path under base into a normalized POSIX relative path."""
    base_resolved = Path(base).resolve()
    target_resolved = Path(path).resolve()
    rel = target_resolved.relative_to(base_resolved)
    posix = rel.as_posix()
    if not posix or posix.startswith("/") or posix.startswith(".."):
        raise ValueError(f"invalid relative path {posix!r} under {base_resolved}")
    return posix


def strip_abs_paths_for_disk(
    manifest: Mapping[str, Any],
    base: Path | str,
    path_keys: Mapping[str, str] = MANIFEST_RELPATH_KEYS,
) -> Dict[str, Any]:
    """Return a manifest copy for disk storage with *_relpath instead of host paths."""
    cleaned: Dict[str, Any] = dict(manifest)
    base_path = Path(base).resolve()
    for abs_key, rel_key in path_keys.items():
        raw_val = cleaned.get(abs_key)
        if raw_val is None:
            continue
        text = str(raw_val)
        if is_remote_uri(text):
            continue
        cleaned[rel_key] = to_relpath(text, base_path)
        cleaned.pop(abs_key, None)
    return cleaned


def resolve_manifest(
    manifest: Mapping[str, Any],
    base: Path | str,
    path_keys: Mapping[str, str] = MANIFEST_RELPATH_KEYS,
) -> Dict[str, Any]:
    """Return an in-memory manifest copy with *_path resolved relative to base."""
    resolved: Dict[str, Any] = dict(manifest)
    base_path = Path(base).resolve()
    for abs_key, rel_key in path_keys.items():
        rel_val = resolved.get(rel_key)
        if isinstance(rel_val, str) and rel_val:
            if "\\" in rel_val or (len(rel_val) >= 2 and rel_val[1] == ":"):
                raise ValueError(f"unsafe relative manifest path {rel_val!r}")
            rel_posix = PurePosixPath(rel_val)
            if rel_posix.is_absolute() or ".." in rel_posix.parts:
                raise ValueError(f"unsafe relative manifest path {rel_val!r}")
            resolved[abs_key] = str((base_path / rel_val).resolve())
    return resolved


def discover_raw_days(raw_dir: Path | str) -> List[str]:
    """List sorted YYYY-MM-DD directories under raw_dir containing at least one bus JSONL."""
    root = Path(raw_dir)
    if not root.is_dir():
        return []
    days: List[str] = []
    for entry in sorted(root.iterdir()):
        if not entry.is_dir() or not _DATE_DIR_RE.fullmatch(entry.name):
            continue
        bus_dir = entry / "bus"
        if bus_dir.is_dir() and any(bus_dir.glob("*.jsonl")):
            days.append(entry.name)
    return days


def find_missing_calendar_days(
    available_days: Sequence[str],
    start_day: str,
    end_day: str,
) -> List[str]:
    """Return sorted ISO calendar dates in [start_day, end_day] absent from available_days."""
    present = {str(d) for d in available_days}
    cur = date.fromisoformat(start_day)
    end = date.fromisoformat(end_day)
    missing: List[str] = []
    while cur <= end:
        iso = cur.isoformat()
        if iso not in present:
            missing.append(iso)
        cur += timedelta(days=1)
    return missing


class WindowPolicy:
    """Resolve non-overlapping date windows from actual available raw/silver days."""

    def __init__(
        self,
        *,
        fit_days: int = 14,
        valid_days: int = 0,
        test_days: int = 7,
        min_train_days: int = 1,
    ) -> None:
        if fit_days < 1 or valid_days < 0 or test_days < 1 or min_train_days < 1:
            raise ValueError("WindowPolicy day counts must be valid non-negative/positive integers")
        self.fit_days = int(fit_days)
        self.valid_days = int(valid_days)
        self.test_days = int(test_days)
        self.min_train_days = int(min_train_days)

    @staticmethod
    def validate_explicit_window(
        *,
        silver_start: str,
        fit_end_date: str,
        from_day: str,
        validation_start: Optional[str],
        test_start: str,
        to_day: str,
        train_end: Optional[str] = None,
        validation_end: Optional[str] = None,
        require_features: bool = True,
    ) -> Dict[str, Optional[str]]:
        d_silver = date.fromisoformat(silver_start)
        d_fit = date.fromisoformat(fit_end_date)
        d_from = date.fromisoformat(from_day)
        d_test = date.fromisoformat(test_start)
        d_to = date.fromisoformat(to_day)
        d_val = date.fromisoformat(validation_start) if validation_start else None
        d_train_end = date.fromisoformat(train_end) if train_end else None
        d_val_end = date.fromisoformat(validation_end) if validation_end else None

        if d_silver > d_fit:
            raise ValueError("silver_start must not exceed fit_end_date")
        if require_features:
            if d_from <= d_fit:
                raise ValueError("from_day must be strictly after fit_end_date")
            if d_val is not None:
                if d_val < d_from:
                    raise ValueError("validation_start must not precede from_day")
                if d_val > d_test:
                    raise ValueError("validation_start must not exceed test_start")
            if d_val_end is not None:
                if d_val is None:
                    raise ValueError("validation_end requires validation_start")
                if d_val_end < d_val:
                    raise ValueError("validation_end must not precede validation_start")
                if d_val_end >= d_test:
                    raise ValueError("validation_end must strictly precede test_start")
            if d_train_end is not None:
                if d_train_end < d_from:
                    raise ValueError("train_end must not precede from_day")
                upper = d_val if d_val is not None else d_test
                if d_train_end >= upper:
                    raise ValueError("train_end must strictly precede next split start")
            if d_test > d_to:
                raise ValueError("test_start must not exceed to_day")
        result: Dict[str, Optional[str]] = {
            "silver_start": silver_start,
            "fit_end_date": fit_end_date,
            "from_day": from_day,
            "validation_start": validation_start,
            "test_start": test_start,
            "to_day": to_day,
        }
        if train_end is not None:
            result["train_end"] = train_end
        if validation_end is not None:
            result["validation_end"] = validation_end
        return result

    def resolve(
        self,
        available_days: Sequence[str],
        *,
        require_features: bool = True,
    ) -> Dict[str, Optional[str]]:
        days = sorted({str(d) for d in available_days})
        for d in days:
            date.fromisoformat(d)
        if not days:
            raise ValueError("no available raw days to resolve WindowPolicy")

        if not require_features:
            if len(days) < self.fit_days:
                raise ValueError(
                    f"insufficient days for baseline_only window: need {self.fit_days}, got {len(days)}"
                )
            silver_start = days[0]
            fit_end_date = days[self.fit_days - 1]
            next_day = (date.fromisoformat(fit_end_date) + timedelta(days=1)).isoformat()
            return {
                "silver_start": silver_start,
                "fit_end_date": fit_end_date,
                "from_day": next_day,
                "validation_start": None,
                "test_start": next_day,
                "to_day": next_day,
            }

        min_required = self.fit_days + self.min_train_days + self.valid_days + self.test_days
        if len(days) < min_required:
            raise ValueError(
                f"insufficient days for full window: need at least {min_required}, got {len(days)}"
            )

        silver_start = days[0]
        fit_end_date = days[self.fit_days - 1]
        from_day = days[self.fit_days]
        test_idx = len(days) - self.test_days
        test_start = days[test_idx]
        to_day = days[-1]
        validation_start: Optional[str] = None
        if self.valid_days > 0:
            val_idx = test_idx - self.valid_days
            validation_start = days[val_idx]

        return self.validate_explicit_window(
            silver_start=silver_start,
            fit_end_date=fit_end_date,
            from_day=from_day,
            validation_start=validation_start,
            test_start=test_start,
            to_day=to_day,
            require_features=True,
        )


def find_temp_artifacts(data_root: Path | str) -> List[Path]:
    """Find leftover temporary files/directories inside data_root (excluding raw/ and metadata/)."""
    root = Path(data_root).resolve()
    if not root.exists():
        return []
    excluded = {"raw", "metadata", "logs"}
    found: List[Path] = []
    for current, dirnames, filenames in os.walk(root):
        cur_path = Path(current)
        if cur_path == root:
            dirnames[:] = [d for d in dirnames if d not in excluded]
        kept_dirs: List[str] = []
        for d in sorted(dirnames):
            if d.startswith(".staging-") or d.startswith("tmp") or d.endswith(".tmp"):
                found.append(cur_path / d)
            else:
                kept_dirs.append(d)
        dirnames[:] = kept_dirs
        for f in sorted(filenames):
            if (
                f.endswith(".tmp")
                or f.startswith("catalog.sqlite")
                or f.startswith("events.db")
                or f.startswith("tmp")
            ):
                found.append(cur_path / f)
    return found


def cleanup_temp_artifacts(data_root: Path | str) -> List[Path]:
    """Remove leftover temporary files/directories inside data_root (excluding raw/ and metadata/)."""
    removed: List[Path] = []
    for item in find_temp_artifacts(data_root):
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
            removed.append(item)
        elif item.exists():
            item.unlink(missing_ok=True)
            removed.append(item)
    return removed

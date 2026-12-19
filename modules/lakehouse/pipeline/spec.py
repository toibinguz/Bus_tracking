"""Resolved business configuration, stage order and publication metadata."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
from typing import Optional, Tuple

try:
    import orjson as _orjson
except ImportError:
    _orjson = None

from config.system_config import TZ_HANOI

FORECAST_SECONDS = 120.0
MAX_SESSION_EVENTS = 20000
MAX_BATCH_BYTES = 16 * 1024 * 1024
STAGES = ("silver", "baseline", "features", "train", "serving")


def encoded(value):
    if _orjson is not None:
        try:
            return _orjson.dumps(value, option=_orjson.OPT_SORT_KEYS)
        except TypeError:
            pass
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(content):
    return sha256(content).hexdigest()


def batch_identity(dataset, path, content_sha256):
    return digest(encoded(dict(dataset=dataset, path=path, content_sha256=content_sha256)))


def resolve_routes(routes, all_routes, catalog):
    if routes:
        if all_routes:
            raise ValueError("choose explicit routes or all routes")
        return tuple(sorted(set(routes)))
    if all_routes:
        return None
    return tuple(sorted({str(item["route_no"]) for item in catalog["routes"] if item.get("route_no") is not None}))


def split_epoch(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=TZ_HANOI)
    return stamp.timestamp()


@dataclass(frozen=True)
class PipelineSpec:
    stages: Tuple[str, ...]
    routes: Optional[Tuple[str, ...]]
    fit_end_date: Optional[str] = None
    from_day: Optional[str] = None
    to_day: Optional[str] = None
    test_start: Optional[str] = None
    validation_start: Optional[str] = None
    forecast_every: float = FORECAST_SECONDS
    silver_start: Optional[str] = None
    feature_routes: Optional[Tuple[str, ...]] = None
    train_end: Optional[str] = None
    validation_end: Optional[str] = None

    def __post_init__(self):
        if not self.stages or set(self.stages).difference(STAGES):
            raise ValueError("unknown or empty pipeline stages")

        if "silver" in self.stages:
            if not self.silver_start or not str(self.silver_start).strip():
                raise ValueError("silver_start is required when 'silver' stage is enabled")
        if "baseline" in self.stages or "serving" in self.stages:
            if not self.fit_end_date or not str(self.fit_end_date).strip():
                raise ValueError("fit_end_date is required when 'baseline' or 'serving' stage is enabled")

        d_silver = date.fromisoformat(self.silver_start) if self.silver_start is not None else None
        d_fit = date.fromisoformat(self.fit_end_date) if self.fit_end_date is not None else None
        if d_silver is not None and d_fit is not None and d_silver > d_fit:
            raise ValueError("silver_start exceeds baseline fit_end_date")

        if self.from_day is None and d_fit is not None:
            object.__setattr__(self, "from_day", (d_fit + timedelta(days=1)).isoformat())

        if "features" in self.stages:
            if not self.from_day or not str(self.from_day).strip():
                raise ValueError("from_day is required when 'features' stage is enabled")
            if not self.to_day or not str(self.to_day).strip():
                raise ValueError("to_day is required when 'features' stage is enabled")
            if not self.test_start or not str(self.test_start).strip():
                raise ValueError("test_start is required when 'features' stage is enabled")
        elif d_fit is not None:
            if self.to_day is None:
                object.__setattr__(self, "to_day", self.fit_end_date)
            if self.test_start is None:
                object.__setattr__(self, "test_start", self.from_day)

        if self.from_day is not None:
            date.fromisoformat(self.from_day)
        if self.to_day is not None:
            date.fromisoformat(self.to_day)
        if self.test_start is not None:
            date.fromisoformat(self.test_start)
        if self.validation_start is not None:
            date.fromisoformat(self.validation_start)
        if self.train_end is not None:
            date.fromisoformat(self.train_end)
        if self.validation_end is not None:
            date.fromisoformat(self.validation_end)

        if self.feature_routes is not None and self.routes is not None and set(self.feature_routes).difference(self.routes):
            raise ValueError("feature routes must belong to Silver scope")
        if "features" in self.stages:
            d_from = date.fromisoformat(self.from_day)
            d_to = date.fromisoformat(self.to_day)
            d_test = date.fromisoformat(self.test_start)
            d_val = date.fromisoformat(self.validation_start) if self.validation_start is not None else None
            d_train_end = date.fromisoformat(self.train_end) if self.train_end is not None else None
            d_val_end = date.fromisoformat(self.validation_end) if self.validation_end is not None else None
            if (d_fit is not None and d_fit >= d_from) or d_from > d_to:
                raise ValueError("feature window overlaps fitting or is reversed")
            if not math.isfinite(self.forecast_every) or self.forecast_every <= 0:
                raise ValueError("forecast cadence must be positive")
            if self.validation_epoch > self.test_epoch:
                raise ValueError("validation split starts after test")
            if d_val is not None and d_val < d_from:
                raise ValueError("validation split starts before train")
            if d_val_end is not None:
                if d_val is None:
                    raise ValueError("validation_end requires validation_start")
                if d_val_end < d_val:
                    raise ValueError("validation_end precedes validation_start")
                if d_val_end >= d_test:
                    raise ValueError("validation_end must strictly precede test_start")
            if d_train_end is not None:
                if d_train_end < d_from:
                    raise ValueError("train_end precedes from_day")
                upper = d_val if d_val is not None else d_test
                if d_train_end >= upper:
                    raise ValueError("train_end must strictly precede next split start")
            if d_test > d_to:
                raise ValueError("test_start exceeds to_day")

    @property
    def train_end_date(self) -> str:
        if self.train_end is not None:
            return self.train_end
        d_test = date.fromisoformat(self.test_start)
        d_from = date.fromisoformat(self.from_day)
        if d_test > d_from:
            return min(date.fromisoformat(self.to_day), d_test - timedelta(days=1)).isoformat()
        if self.fit_end_date is None:
            return str(self.to_day)
        return max(self.fit_end_date, self.to_day)

    @property
    def validation_epoch(self):
        return split_epoch(self.validation_start or self.test_start)

    @property
    def test_epoch(self):
        return split_epoch(self.test_start)

    def includes_silver(self, route, day):
        if self.train_end is None and self.validation_end is None:
            return day >= self.silver_start and (self.routes is None or route in self.routes)
        in_fit = (day >= self.silver_start) & (day <= self.fit_end_date) if self.fit_end_date is not None else (day >= self.silver_start)
        in_scope = in_fit | self.includes_features(day) if "features" in self.stages else in_fit
        return in_scope if self.routes is None else (in_scope & (route in self.routes))

    @property
    def selected_features(self):
        return self.feature_routes if self.feature_routes is not None else self.routes

    def includes_fit(self, day):
        return day <= self.fit_end_date

    def includes_features(self, day):
        if self.train_end is None and self.validation_end is None:
            return (day >= self.from_day) & (day <= self.to_day)
        t_end = self.train_end or self.from_day
        in_train = (day >= self.from_day) & (day <= t_end)
        in_test = (day >= self.test_start) & (day <= self.to_day)
        if self.validation_start is not None:
            v_end = self.validation_end or self.validation_start
            in_val = (day >= self.validation_start) & (day <= v_end)
            return in_train | in_val | in_test
        return in_train | in_test

    def required_days(self) -> list[str]:
        """Return sorted unique ISO calendar dates covered by configured baseline/split ranges."""
        def _span(start_s: str, end_s: str):
            cur = date.fromisoformat(start_s)
            end = date.fromisoformat(end_s)
            while cur <= end:
                yield cur.isoformat()
                cur += timedelta(days=1)

        days: set[str] = set()
        if self.silver_start is not None and self.fit_end_date is not None:
            days.update(_span(self.silver_start, self.fit_end_date))
        if "features" in self.stages:
            if self.train_end is None and self.validation_end is None:
                days.update(_span(self.from_day, self.to_day))
            else:
                days.update(_span(self.from_day, self.train_end or self.from_day))
                if self.validation_start is not None:
                    days.update(_span(self.validation_start, self.validation_end or self.validation_start))
                days.update(_span(self.test_start, self.to_day))
        return sorted(days)

    def manifest(self):
        return dict(asdict(self), timezone="Asia/Ho_Chi_Minh")


def run_pipeline(spec, adapter):
    """Adapters receive the completed builds from this run, in dependency order."""
    dependencies = {
        "silver": (),
        "baseline": ("silver",),
        "features": ("baseline", "silver"),
        "train": ("features", "baseline", "silver"),
        "serving": ("baseline",),
    }
    results = {}
    for stage in STAGES:
        if stage in spec.stages:
            for product in dependencies[stage]:
                if product not in results:
                    results[product] = adapter.pin(product, results)
            if stage == "features":
                if results["silver"]["snapshot_id"] != results["baseline"]["snapshot_id"]:
                    raise ValueError("baseline and Silver snapshot mismatch")
                if date.fromisoformat(results["baseline"]["fit_end_date"]) >= date.fromisoformat(spec.from_day):
                    raise ValueError("feature window overlaps baseline fitting")
                from dataclasses import replace
                spec = replace(spec, fit_end_date=results["baseline"]["fit_end_date"])
            if stage == "train":
                if results["baseline"].get("snapshot_id") != results["silver"].get("snapshot_id"):
                    raise ValueError("baseline and Silver snapshot mismatch")
                if results["features"].get("baseline_build_id") != results["baseline"]["build_id"]:
                    raise ValueError("features and baseline build mismatch")
                if results["features"].get("snapshot_id") != results["silver"]["snapshot_id"]:
                    raise ValueError("features and Silver snapshot mismatch")
                from dataclasses import replace
                feat_spec = results["features"].get("spec") if isinstance(results["features"].get("spec"), dict) else {}
                spec = replace(
                    spec,
                    silver_start=feat_spec.get("silver_start", spec.silver_start),
                    fit_end_date=results["baseline"]["fit_end_date"],
                    from_day=feat_spec.get("from_day", spec.from_day),
                    to_day=feat_spec.get("to_day", spec.to_day),
                    test_start=feat_spec.get("test_start", spec.test_start),
                    validation_start=feat_spec.get("validation_start", spec.validation_start),
                )
            results[stage] = getattr(adapter, stage)(spec, results)
    return results


def logic_version():
    root = Path(__file__).resolve().parents[3]
    sources = list(Path(__file__).parent.glob("*.py"))
    for pattern in ("core_cpp/*.cpp", "core_cpp/*.hpp", "core_cpp/native_bridge.py",
                    "modules/eta/baseline/baseline_core.py", "modules/eta/features/*.py",
                    "modules/eta/temporal_contract.py", "modules/ingestion/projection/*.py",
                    "modules/ingestion/sanitizer/trip_segmenter.py", "config/system_config.py",
                    "modules/lakehouse/hdfs/contract.py"):
        sources.extend(root.glob(pattern))
    return digest(encoded({p.relative_to(root).as_posix(): digest(p.read_bytes().replace(b"\r\n", b"\n"))
                           for p in sources}))


def stage_manifest(stage, spec, engines, **fields):
    fields.setdefault("schema_version", {"silver": "history-snapshot.v1", "baseline": "gold-baseline.v1",
                                         "features": "gold-causal-features.v1", "train": "causal-eta.v1"}[stage])
    return dict(fields, stage=stage, spec=spec.manifest(), engines=sorted(set(engines)),
                logic_version=logic_version())


def validate_counts(counts, total, allowed):
    if sum(counts.values()) != total or set(counts).difference(allowed):
        raise ValueError("invalid published output counts")

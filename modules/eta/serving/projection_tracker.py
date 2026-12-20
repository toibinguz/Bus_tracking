"""
Step 3.4 — RouteProjectionTracker: theo dõi quỹ đạo nhân quả CyclicCompressedHMM (v3).
Module: modules/eta/serving/projection_tracker.py

Dùng chung 1 máy trạng thái CyclicCompressedHMM cho cả hai chiều (go/re) theo từng
(route_id, vehicle_id), đồng bộ 100% với tầng Batch Silver (Python & C++17).
"""
from __future__ import annotations

import threading
from typing import Dict, List, Optional, Tuple

from modules.eta.serving.data_access import DataAccess
from modules.eta.serving.dto import BusVehicleDTO
from modules.eta.serving.live_feed import parse_ping_epoch
from modules.ingestion.projection.route_matcher import (
    CyclicCompressedHMM,
    CyclicMatch,
    ShapeProjectionModel,
    extract_route_interior_bounds,
)


class RouteProjectionTracker:
    """Theo dõi khớp tuyến nhân quả CyclicCompressedHMM theo từng (route_id, vehicle_id) trên RAM."""

    def __init__(self, data_access: DataAccess):
        self._da = data_access
        self._shape_models: Dict[Tuple[int, str], Optional[ShapeProjectionModel]] = {}
        self._interior_bounds: Dict[int, Dict[int, Tuple[float, float]]] = {}
        self._match_lock = threading.RLock()
        self._matchers: Dict[Tuple[int, int], CyclicCompressedHMM] = {}
        self._last_match: Dict[Tuple[int, int], Tuple[float, CyclicMatch]] = {}
        self._matched: Dict[Tuple[int, int, int], Tuple[float, dict, BusVehicleDTO]] = {}
        self._resolved_dir: Dict[Tuple[int, int], Tuple[int, float]] = {}
        self._generations: Dict[Tuple[int, int], int] = {}

    def _get_shape_model(self, route_id: int, dir_str: str) -> Optional[ShapeProjectionModel]:
        key = (route_id, dir_str)
        if key not in self._shape_models:
            points = self._da.get_shape_points(route_id, dir_str)
            self._shape_models[key] = ShapeProjectionModel.build(points) if len(points) >= 2 else None
        return self._shape_models[key]

    def _get_interior_bounds(self, route_id: int) -> Dict[int, Tuple[float, float]]:
        if route_id in self._interior_bounds:
            return self._interior_bounds[route_id]
        lengths: Dict[int, float] = {}
        stations_by_dir: Dict[int, List[float]] = {}
        get_corr = getattr(self._da, "get_corridor_stations", None)
        for d_int, d_str in ((0, "go"), (1, "re")):
            sh = self._get_shape_model(route_id, d_str)
            if sh is None:
                continue
            lengths[d_int] = float(sh._total_len)
            if callable(get_corr):
                corr = get_corr(route_id, d_str) or []
                if len(corr) >= 2:
                    # get_corridor_stations already trims [st_1 .. st_{N-2}]; pad endpoints so
                    # extract_route_interior_bounds extracts exact [corr[0], corr[-1]].
                    stations_by_dir[d_int] = [0.0, *[float(st[3]) for st in corr], lengths[d_int]]
        bounds = extract_route_interior_bounds(stations_by_dir, lengths)
        self._interior_bounds[route_id] = bounds
        return bounds

    def _get_or_create_matcher(self, route_id: int, vehicle_id: int) -> Optional[CyclicCompressedHMM]:
        identity = (route_id, vehicle_id)
        matcher = self._matchers.get(identity)
        if matcher is not None:
            return matcher
        sh_go = self._get_shape_model(route_id, "go")
        sh_re = self._get_shape_model(route_id, "re")
        if sh_go is None and sh_re is None:
            return None
        bounds = self._get_interior_bounds(route_id)
        matcher = CyclicCompressedHMM(
            sh_go,
            sh_re,
            bounds_go=bounds.get(0),
            bounds_re=bounds.get(1),
        )
        self._matchers[identity] = matcher
        return matcher

    def _projection_for_requested_dir(
        self, matcher: CyclicCompressedHMM, match: CyclicMatch, dir_int: int
    ) -> Tuple[Optional[Tuple[float, float, int]], str]:
        if not match.valid:
            return None, match.reason
        if match.dir_int == dir_int:
            return (match.raw_s, match.cross_track, match.segment), match.reason
        if match.is_hub and matcher.best_path:
            alt = matcher._projection_for_dir(matcher.best_path[-1], dir_int)
            if alt is not None:
                return (alt[1], alt[2], alt[3]), match.reason
        return None, "opposite_direction"

    def project_vehicle(
        self, route_id: int, dir_int: int, vehicle: BusVehicleDTO, now_epoch: float
    ) -> BusVehicleDTO:
        """One causal CyclicCompressedHMM projection per source timestamp, reused across consumers."""
        req_dir_str = "go" if dir_int == 0 else "re"
        with self._match_lock:
            if self._get_shape_model(route_id, req_dir_str) is None:
                return vehicle.model_copy(
                    update={"projection_checked": True, "matched_projection": None, "projection_status": "missing_shape"}
                )
            matcher = self._get_or_create_matcher(route_id, vehicle.id)
            if matcher is None:
                return vehicle.model_copy(
                    update={"projection_checked": True, "matched_projection": None, "projection_status": "missing_shape"}
                )

            epoch, _ = parse_ping_epoch(vehicle.updated_at, now_epoch)
            epoch = min(epoch, now_epoch)
            identity = (route_id, vehicle.id)
            key = (route_id, dir_int, vehicle.id)

            prev_res = self._resolved_dir.get(identity)
            if prev_res is not None and prev_res[0] != dir_int and epoch <= prev_res[1]:
                return vehicle.model_copy(
                    update={
                        "projection_checked": True,
                        "matched_projection": None,
                        "projection_status": "old_direction",
                        "projection_generation": self._generations.get(identity, 0),
                    }
                )

            cached = self._matched.get(key)
            if cached and epoch < cached[0]:
                return cached[2]
            if cached and epoch == cached[0]:
                return vehicle.model_copy(update=cached[1])

            last_entry = self._last_match.get(identity)
            if last_entry is not None and epoch == last_entry[0]:
                match = last_entry[1]
            else:
                old_resets = matcher.resets
                match = matcher.update(epoch, vehicle.lat, vehicle.lng, d_hint=dir_int)
                if matcher.resets != old_resets:
                    self._generations[identity] = self._generations.get(identity, 0) + 1
                if match.valid and match.dir_int in (0, 1):
                    if prev_res is not None and prev_res[0] != match.dir_int and not match.is_hub:
                        self._generations[identity] = self._generations.get(identity, 0) + 1
                    self._resolved_dir[identity] = (
                        match.dir_int,
                        max(epoch, prev_res[1] if prev_res is not None else epoch),
                    )
                self._last_match[identity] = (epoch, match)

            matched_proj, status = self._projection_for_requested_dir(matcher, match, dir_int)
            update = dict(
                projection_checked=True,
                matched_projection=matched_proj,
                projection_status=status,
                projection_generation=self._generations.get(identity, 0),
            )
            prepared = vehicle.model_copy(update=update)
            self._matched[key] = (epoch, update, prepared)
            return prepared

    def projection_history(self, route_id: int, dir_int: int, vehicle_id: int) -> Dict[float, float]:
        with self._match_lock:
            matcher = self._matchers.get((route_id, vehicle_id))
            return matcher.best_path_for_dir(dir_int) if matcher else {}

    def update_observation(
        self, route_id: int, dir_int: int, vehicles: List[BusVehicleDTO], now_epoch: float
    ) -> None:
        """Cập nhật phép chiếu CyclicCompressedHMM cho toàn bộ xe trên tuyến/chiều."""
        for v in vehicles:
            self.project_vehicle(route_id, dir_int, v, now_epoch)

"""Shared causal route projection for history processing and ETA serving. No I/O."""
from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

import numpy as np
import shapely

from config.system_config import (
    BATCH_HMM_HORIZON_SEC,
    FRENET_MAX_SPEED_MPS,
    HMM_HUB_LAYOVER_MAX_SEC,
    HMM_TIEBREAK_DELTA,
    MAX_CORRIDOR_CROSS_TRACK_M,
    MAX_GPS_BACKWARD_JITTER_M,
    METERS_PER_DEG_LAT,
    METERS_PER_DEG_LON_EQUATOR,
    STALE_DELTA_T_MAX_SEC,
    TERMINAL_RESET_ZONE_M,
)


class ShapeProjectionModel:
    """Mô hình chiếu trực giao Cartesian 1D cho 1 tim tuyến (route_id, direction)."""

    def __init__(
        self,
        kx: float,
        ky: float,
        x1: np.ndarray,
        y1: np.ndarray,
        dx: np.ndarray,
        dy: np.ndarray,
        safe_lens_sq: np.ndarray,
        seg_lens: np.ndarray,
        cum_starts: np.ndarray,
        total_len: float,
    ):
        self.kx = kx
        self.ky = ky
        self._x1 = x1
        self._y1 = y1
        self._dx = dx
        self._dy = dy
        self._safe_lens_sq = safe_lens_sq
        self._seg_lens = seg_lens
        self._cum_starts = cum_starts
        self._total_len = total_len
        self._rtree: Optional[shapely.STRtree] = None
        self._safe_lens = np.where(self._seg_lens > 1e-9, self._seg_lens, 1.0)
        self._valid_segs = self._seg_lens > 1e-9
        self._unit_dx = np.where(self._valid_segs, self._dx / self._safe_lens, 0.0)
        self._unit_dy = np.where(self._valid_segs, self._dy / self._safe_lens, 0.0)
        x2 = self._x1 + self._dx
        y2 = self._y1 + self._dy
        self._seg_min_x = np.minimum(self._x1, x2)
        self._seg_max_x = np.maximum(self._x1, x2)
        self._seg_min_y = np.minimum(self._y1, y2)
        self._seg_max_y = np.maximum(self._y1, y2)

    def _ensure_rtree(self) -> shapely.STRtree:
        """Khởi tạo lười chỉ mục không gian R-Tree (C/GEOS STRtree) trên bounding box các đoạn tuyến."""
        if self._rtree is None:
            boxes = shapely.box(
                self._seg_min_x,
                self._seg_min_y,
                self._seg_max_x,
                self._seg_max_y,
            )
            self._rtree = shapely.STRtree(boxes)
        return self._rtree

    @classmethod
    def build(cls, shape_points: Sequence[Tuple[float, float, float, float]]) -> "ShapeProjectionModel":
        """shape_points = [(point_order, lat, lon, cum_distance_m)] sắp xếp theo point_order tăng dần."""
        s_lats = np.array([float(p[1]) for p in shape_points], dtype=np.float64)
        s_lons = np.array([float(p[2]) for p in shape_points], dtype=np.float64)
        s_cums = np.array([float(p[3]) for p in shape_points], dtype=np.float64)

        mean_lat = float(np.mean(s_lats))
        kx = METERS_PER_DEG_LON_EQUATOR * math.cos(math.radians(mean_lat))
        ky = METERS_PER_DEG_LAT

        x1 = s_lons[:-1] * kx
        y1 = s_lats[:-1] * ky
        x2 = s_lons[1:] * kx
        y2 = s_lats[1:] * ky

        dx = x2 - x1
        dy = y2 - y1
        seg_lens_sq = dx * dx + dy * dy
        safe_lens_sq = np.maximum(seg_lens_sq, 1e-6)
        seg_lens = np.sqrt(seg_lens_sq)
        cum_starts = s_cums[:-1]

        return cls(
            kx=kx,
            ky=ky,
            x1=x1,
            y1=y1,
            dx=dx,
            dy=dy,
            safe_lens_sq=safe_lens_sq,
            seg_lens=seg_lens,
            cum_starts=cum_starts,
            total_len=float(s_cums[-1]),
        )

    def project_point(self, lat: float, lon: float) -> Tuple[float, float, int]:
        """
        Chiếu trực giao điểm GPS (lat, lon) lên toàn bộ tim tuyến (Global Search).
        Trả về (s_bus_m, d_perp_m, seg_idx) — làm tròn 1 chữ số thập phân như module 1.4.
        """
        px = lon * self.kx
        py = lat * self.ky

        p_dx1 = px - self._x1
        p_dy1 = py - self._y1
        t = np.clip((p_dx1 * self._dx + p_dy1 * self._dy) / self._safe_lens_sq, 0.0, 1.0)
        proj_x = self._x1 + t * self._dx
        proj_y = self._y1 + t * self._dy
        dist_sq = (px - proj_x) ** 2 + (py - proj_y) ** 2
        best_seg = int(np.argmin(dist_sq))

        min_d = math.sqrt(float(dist_sq[best_seg]))
        best_t = float(t[best_seg])
        best_s = round(float(self._cum_starts[best_seg] + best_t * self._seg_lens[best_seg]), 1)
        s_bus = max(0.0, min(self._total_len, best_s))
        return s_bus, round(min_d, 1), best_seg

    def segment_unit_tangent(self, seg_idx: int) -> Tuple[float, float]:
        """Vector đơn vị tiếp tuyến tim tuyến tại đoạn seg_idx theo (East, North)."""
        idx = int(min(max(0, seg_idx), len(self._dx) - 1))
        seg_len = float(self._seg_lens[idx])
        if seg_len < 1e-9:
            return 1.0, 0.0
        return float(self._dx[idx] / seg_len), float(self._dy[idx] / seg_len)

    def project_directed_point(
        self,
        lat: float,
        lon: float,
        ux: float,
        uy: float,
        min_cos_theta: float = 0.5,
        max_d_perp_m: float = 35.0,
    ) -> Optional[Tuple[float, float, int]]:
        """Chiếu điểm có hướng (ux, uy) dùng R-Tree STRtree O(log M), lọc cos_theta >= min_cos_theta TRƯỚC argmin."""
        px = lon * self.kx
        py = lat * self.ky
        pad = max_d_perp_m + 1e-4
        cand = self._ensure_rtree().query(shapely.box(px - pad, py - pad, px + pad, py + pad))
        if len(cand) == 0:
            return None
        cand.sort()
        cos_theta = self._unit_dx[cand] * ux + self._unit_dy[cand] * uy
        mask = self._valid_segs[cand] & (cos_theta >= min_cos_theta)
        cand = cand[mask]
        if len(cand) == 0:
            return None
        t = np.clip(
            ((px - self._x1[cand]) * self._dx[cand] + (py - self._y1[cand]) * self._dy[cand])
            / self._safe_lens_sq[cand],
            0.0,
            1.0,
        )
        dist_sq = (px - (self._x1[cand] + t * self._dx[cand])) ** 2 + (py - (self._y1[cand] + t * self._dy[cand])) ** 2
        best_pos = int(np.argmin(dist_sq))
        min_d = math.sqrt(float(dist_sq[best_pos]))
        if not math.isfinite(min_d) or min_d > max_d_perp_m:
            return None
        best_seg = int(cand[best_pos])
        best_s = round(float(self._cum_starts[best_seg] + float(t[best_pos]) * self._seg_lens[best_seg]), 1)
        s_bus = max(0.0, min(self._total_len, best_s))
        return s_bus, round(min_d, 1), best_seg

    def project_directed_points_batch(
        self,
        lats: Sequence[float],
        lons: Sequence[float],
        uxs: Sequence[float],
        uys: Sequence[float],
        min_cos_theta: float = 0.5,
        max_d_perp_m: float = 35.0,
    ) -> List[Tuple[int, float, float, int]]:
        """Chiếu hàng loạt các đỉnh có hướng bằng R-Tree STRtree + vector hóa NumPy, trả [(idx, s_m, d_perp_m, seg_idx)]."""
        n_pts = len(lats)
        if n_pts == 0:
            return []
        lat_arr = np.asarray(lats, dtype=np.float64)
        lon_arr = np.asarray(lons, dtype=np.float64)
        ux_arr = np.asarray(uxs, dtype=np.float64)
        uy_arr = np.asarray(uys, dtype=np.float64)

        active_mask = (ux_arr != 0.0) | (uy_arr != 0.0)
        if not np.any(active_mask):
            return []

        px = lon_arr * self.kx
        py = lat_arr * self.ky
        pad = max_d_perp_m + 1e-4
        active_indices = np.flatnonzero(active_mask)
        q_boxes = shapely.box(
            px[active_indices] - pad,
            py[active_indices] - pad,
            px[active_indices] + pad,
            py[active_indices] + pad,
        )
        q_pos, seg_idx = self._ensure_rtree().query(q_boxes)
        if len(q_pos) == 0:
            return []

        pt_idx = active_indices[q_pos]
        valid = self._valid_segs[seg_idx]
        cos_theta = self._unit_dx[seg_idx] * ux_arr[pt_idx] + self._unit_dy[seg_idx] * uy_arr[pt_idx]
        valid = valid & (cos_theta >= min_cos_theta)
        if not np.any(valid):
            return []

        pt_idx = pt_idx[valid]
        seg_idx = seg_idx[valid]

        p_x = px[pt_idx]
        p_y = py[pt_idx]
        dx = self._dx[seg_idx]
        dy = self._dy[seg_idx]
        x1 = self._x1[seg_idx]
        y1 = self._y1[seg_idx]
        t = np.clip(((p_x - x1) * dx + (p_y - y1) * dy) / self._safe_lens_sq[seg_idx], 0.0, 1.0)
        dist_sq = (p_x - (x1 + t * dx)) ** 2 + (p_y - (y1 + t * dy)) ** 2

        # Chọn best_seg cho từng pt_idx (giống np.argmin ưu tiên seg_idx nhỏ nhất khi hòa)
        order = np.lexsort((seg_idx, dist_sq, pt_idx))
        pt_s = pt_idx[order]
        seg_s = seg_idx[order]
        dist_sq_s = dist_sq[order]
        t_s = t[order]

        first = np.empty(len(pt_s), dtype=bool)
        first[0] = True
        first[1:] = pt_s[1:] != pt_s[:-1]

        out: List[Tuple[int, float, float, int]] = []
        max_d_sq = max_d_perp_m * max_d_perp_m
        for k in np.flatnonzero(first):
            d_sq = float(dist_sq_s[k])
            if not math.isfinite(d_sq) or d_sq > max_d_sq:
                continue
            min_d = math.sqrt(d_sq)
            if min_d > max_d_perp_m:
                continue
            seg = int(seg_s[k])
            best_s = round(float(self._cum_starts[seg] + float(t_s[k]) * self._seg_lens[seg]), 1)
            s_bus = max(0.0, min(self._total_len, best_s))
            out.append((int(pt_s[k]), s_bus, round(min_d, 1), seg))
        return out

    def project_points_corridor_batch(
        self,
        lats: Sequence[float],
        lons: Sequence[float],
        max_d_perp_m: float = 35.0,
    ) -> List[Optional[Tuple[float, float, int]]]:
        """Chiếu hàng loạt điểm GPS không cần hướng trong hành lang max_d_perp_m bằng R-Tree STRtree."""
        n_pts = len(lats)
        results: List[Optional[Tuple[float, float, int]]] = [None] * n_pts
        if n_pts == 0:
            return results
        lat_arr = np.asarray(lats, dtype=np.float64)
        lon_arr = np.asarray(lons, dtype=np.float64)
        px = lon_arr * self.kx
        py = lat_arr * self.ky
        pad = max_d_perp_m + 1e-4
        q_boxes = shapely.box(px - pad, py - pad, px + pad, py + pad)
        pt_idx, seg_idx = self._ensure_rtree().query(q_boxes)
        if len(pt_idx) == 0:
            return results

        p_x = px[pt_idx]
        p_y = py[pt_idx]
        dx = self._dx[seg_idx]
        dy = self._dy[seg_idx]
        x1 = self._x1[seg_idx]
        y1 = self._y1[seg_idx]
        t = np.clip(((p_x - x1) * dx + (p_y - y1) * dy) / self._safe_lens_sq[seg_idx], 0.0, 1.0)
        dist_sq = (p_x - (x1 + t * dx)) ** 2 + (p_y - (y1 + t * dy)) ** 2

        order = np.lexsort((seg_idx, dist_sq, pt_idx))
        pt_s = pt_idx[order]
        seg_s = seg_idx[order]
        dist_sq_s = dist_sq[order]
        t_s = t[order]

        first = np.empty(len(pt_s), dtype=bool)
        first[0] = True
        first[1:] = pt_s[1:] != pt_s[:-1]

        max_d_sq = max_d_perp_m * max_d_perp_m
        for k in np.flatnonzero(first):
            d_sq = float(dist_sq_s[k])
            if not math.isfinite(d_sq) or d_sq > max_d_sq:
                continue
            min_d = math.sqrt(d_sq)
            if min_d > max_d_perp_m:
                continue
            seg = int(seg_s[k])
            best_s = round(float(self._cum_starts[seg] + float(t_s[k]) * self._seg_lens[seg]), 1)
            s_bus = max(0.0, min(self._total_len, best_s))
            results[int(pt_s[k])] = (s_bus, round(min_d, 1), seg)
        return results


from dataclasses import dataclass


@dataclass(frozen=True)
class Match:
    epoch: float
    s: float
    cross_track: float
    segment: int
    observation: int


class RouteHMM:
    def __init__(
        self,
        shape,
        sigma=15.,
        max_candidates=10,
        window=24,
        horizon=120.,
        allow_terminal_wrap=True,
        backward_window_sec=60.,
        backward_switch_margin=2.,
    ):
        self.shape=shape;self.sigma=sigma;self.max_candidates=max_candidates
        self.window=window;self.horizon=horizon
        self.allow_terminal_wrap=allow_terminal_wrap
        self.backward_window_sec=backward_window_sec
        self.backward_switch_margin=backward_switch_margin
        self.states=[];self.scores=np.array([]);self.paths=[]
        self.last=None;self.best_path=[];self.margin=None;self.reason='uninitialized'
        self.resets=0;self.rejected=0
        self.awaiting_direction=False;self.blocked_at=None;self.reversal=None
        if hasattr(shape,'_seg_min_x'):
            self._seg_min_x=shape._seg_min_x;self._seg_max_x=shape._seg_max_x
            self._seg_min_y=shape._seg_min_y;self._seg_max_y=shape._seg_max_y
        else:
            x2=shape._x1+shape._dx;y2=shape._y1+shape._dy
            self._seg_min_x=np.minimum(shape._x1,x2);self._seg_max_x=np.maximum(shape._x1,x2)
            self._seg_min_y=np.minimum(shape._y1,y2);self._seg_max_y=np.maximum(shape._y1,y2)

    def candidates(self,epoch,lat,lng,index):
        sh=self.shape;px=lng*sh.kx;py=lat*sh.ky
        pad=MAX_CORRIDOR_CROSS_TRACK_M+1e-4
        cand=np.flatnonzero(
            (px>=self._seg_min_x-pad)&(px<=self._seg_max_x+pad)
            &(py>=self._seg_min_y-pad)&(py<=self._seg_max_y+pad)
        )
        if len(cand)==0:return []
        u=np.clip(((px-sh._x1[cand])*sh._dx[cand]+(py-sh._y1[cand])*sh._dy[cand])/sh._safe_lens_sq[cand],0,1)
        d=np.hypot(px-sh._x1[cand]-u*sh._dx[cand],py-sh._y1[cand]-u*sh._dy[cand])
        s=sh._cum_starts[cand]+u*sh._seg_lens[cand]
        out=[]
        for pos in np.argsort(d,kind='mergesort'):
            if d[pos]>MAX_CORRIDOR_CROSS_TRACK_M:break
            # Adjacent polyline vertices at the same position are not independent hypotheses.
            if any(abs(s[pos]-p.s)<10 for p in out):continue
            out.append(Match(epoch,round(float(s[pos]),1),round(float(d[pos]),1),int(cand[pos]),index))
            if len(out)>=self.max_candidates:break
        return out

    def update(self,epoch,lat,lng,index):
        if self.awaiting_direction:
            if epoch-self.blocked_at<=STALE_DELTA_T_MAX_SEC:
                self.reason='direction_change_pending';return None
            self.awaiting_direction=False
        if self.last and epoch<=self.last[0]:
            self.reason='late_or_duplicate';return self.best_path[-1] if self.best_path else None
        new=self.candidates(epoch,lat,lng,index)
        if not new:
            self.rejected+=1;self.reason='outside_corridor';return None
        old=self.last;dt=epoch-old[0] if old else None
        move=np.hypot((lng-old[2])*self.shape.kx,(lat-old[1])*self.shape.ky) if old else 0.
        emission=-.5*(np.array([p.cross_track for p in new])/self.sigma)**2
        # Repeated coordinates with a fresh fetch timestamp are not new independent spatial evidence.
        if old and lat==old[1] and lng==old[2]:emission[:]=0
        if old and dt<=30 and move>=self.sigma:
            mx=(lng-old[2])*self.shape.kx;my=(lat-old[1])*self.shape.ky
            for i,p in enumerate(new):
                ux,uy=self.shape.segment_unit_tangent(p.segment)
                emission[i]-=2*(1-(mx*ux+my*uy)/move)
        if not self.states or dt>STALE_DELTA_T_MAX_SEC:
            if self.states:self.resets+=1
            scores=emission;paths=[[p] for p in new];self.reason='initialized'
        else:
            scores=np.full(len(new),-np.inf);paths=[None]*len(new)
            for j,b in enumerate(new):
                transitions=[]
                for idx_a,a in enumerate(self.states):
                    ds=b.s-a.s
                    recent_floor_ref=a.s
                    if self.backward_window_sec>0 and self.paths[idx_a]:
                        recent_pts=[p.s for p in self.paths[idx_a] if epoch-p.epoch<=self.backward_window_sec]
                        if recent_pts:
                            recent_floor_ref=max(recent_pts)
                    terminal=(self.allow_terminal_wrap and self.shape._total_len>1000 and a.s>=self.shape._total_len-TERMINAL_RESET_ZONE_M and b.s<=TERMINAL_RESET_ZONE_M and b.s<a.s-MAX_GPS_BACKWARD_JITTER_M)
                    if terminal:
                        distance=self.shape._total_len-a.s+b.s
                        penalty=4.
                    elif ds>=-MAX_GPS_BACKWARD_JITTER_M and b.s>=recent_floor_ref-MAX_GPS_BACKWARD_JITTER_M:
                        distance=max(0,ds);penalty=max(0,-ds)/self.sigma
                    else:
                        transitions.append(-np.inf);continue
                    if distance>dt*FRENET_MAX_SPEED_MPS+3*self.sigma:
                        transitions.append(-np.inf);continue
                    transitions.append(-abs(distance-move)/self.sigma-penalty)
                options=self.scores+np.array(transitions);parent=int(np.argmax(options))
                if np.isfinite(options[parent]):
                    scores[j]=options[parent]+emission[j]
                    a=self.states[parent]
                    wrapped=(self.allow_terminal_wrap and self.shape._total_len>1000 and a.s>=self.shape._total_len-TERMINAL_RESET_ZONE_M and b.s<=TERMINAL_RESET_ZONE_M and b.s<a.s-MAX_GPS_BACKWARD_JITTER_M)
                    paths[j]=[b] if wrapped else (self.paths[parent]+[b])[-self.window:]
                    while len(paths[j])>2 and epoch-paths[j][0].epoch>self.horizon:paths[j].pop(0)
            if not np.isfinite(scores).any():
                self.rejected+=1;self.reason='no_feasible_transition'
                prior=self.best_path[-1]
                near_terminal=min(prior.s,self.shape._total_len-prior.s)<=TERMINAL_RESET_ZONE_M
                nearest=min(new,key=lambda p:p.cross_track)
                if near_terminal and nearest.s<prior.s-MAX_GPS_BACKWARD_JITTER_M and move>=8:
                    previous=self.reversal
                    moved_from_previous=np.hypot((lng-previous[4])*self.shape.kx,(lat-previous[3])*self.shape.ky) if previous else 0
                    count=previous[2]+1 if previous and epoch>previous[0] and nearest.s<=previous[1]+MAX_GPS_BACKWARD_JITTER_M and moved_from_previous>=8 else (previous[2] if previous else 1)
                    if previous is None or moved_from_previous>=8:self.reversal=(epoch,nearest.s,count,lat,lng)
                    if count>=2:
                        # The current direction is no longer trustworthy. Do not
                        # serve a returning bus against the old stop sequence.
                        self.states=[];self.scores=np.array([]);self.paths=[];self.best_path=[];self.last=None
                        self.awaiting_direction=True;self.blocked_at=epoch;self.resets+=1
                        self.reason='direction_change_pending'
                else:self.reversal=None
                return None
            self.reason='matched'
            self.reversal=None
        valid=np.isfinite(scores);self.states=[p for p,ok in zip(new,valid) if ok]
        self.paths=[p for p,ok in zip(paths,valid) if ok];self.scores=scores[valid]
        self.scores-=self.scores.max();best=int(np.argmax(self.scores))
        prev_s=self.best_path[-1].s if self.best_path else None
        if (
            self.backward_switch_margin>0
            and prev_s is not None
            and old is not None
            and dt<=STALE_DELTA_T_MAX_SEC
            and self.reason!='initialized'
            and len(self.paths[best])>1
            and self.states[best].s<prev_s-MAX_GPS_BACKWARD_JITTER_M
        ):
            fwd_indices=[k for k,st in enumerate(self.states) if st.s>=prev_s-MAX_GPS_BACKWARD_JITTER_M]
            if fwd_indices:
                fwd_best=max(fwd_indices,key=lambda k:self.scores[k])
                if (self.scores[best]-self.scores[fwd_best])<self.backward_switch_margin:
                    best=fwd_best
        ordered=np.sort(self.scores);self.margin=float(ordered[-1]-ordered[-2]) if len(ordered)>1 else None
        self.best_path=self.paths[best];self.last=(epoch,lat,lng)
        if old and dt<=STALE_DELTA_T_MAX_SEC and len(self.best_path)==1 and self.reason!='initialized':
            self.reason='terminal_reset';self.resets+=1
        return self.best_path[-1]


@dataclass(frozen=True)
class CyclicCandidate:
    """One projected candidate on the compressed cyclic loop u in [0, L*)."""

    u: float
    is_hub: bool
    hub_id: int  # 0=H_A, 1=H_B, -1=interior
    dir_int: int  # primary direction 0=go, 1=re
    raw_s: float
    cross_track: float
    segment: int
    epoch: float
    alt_dir_int: int = -1
    alt_raw_s: float = 0.0
    alt_cross_track: float = 0.0
    alt_segment: int = -1


@dataclass(frozen=True)
class CyclicMatch:
    """Causal projection result shared by Batch Silver, Spark, Speed, and Serving."""

    valid: bool
    is_hub: bool
    hub_id: int
    ambiguous: bool
    used_tiebreak: bool
    dir_int: int  # 0=go, 1=re, -1=invalid
    raw_s: float
    u: float
    theta: float
    cross_track: float
    segment: int
    reason: str


def extract_route_interior_bounds(
    stations_by_dir: dict[int, Sequence[float]],
    lengths_by_dir: dict[int, float],
) -> dict[int, Tuple[float, float]]:
    """Compute per-direction interior corridor bounds [a_d, b_d] from ordered station cum_s.

    Uses [st_1, st_{N-2}] when len >= 4 and b_d > a_d + 50m; otherwise falls back to [0, L_d].
    """
    bounds: dict[int, Tuple[float, float]] = {}
    for d in (0, 1):
        if d not in lengths_by_dir:
            continue
        length = float(lengths_by_dir[d])
        st_s = stations_by_dir.get(d, ())
        if len(st_s) >= 4:
            a_d = float(st_s[1])
            b_d = float(st_s[-2])
            if 0.0 <= a_d and b_d <= length + 1.0 and b_d > a_d + 50.0:
                bounds[d] = (a_d, min(b_d, length))
                continue
        bounds[d] = (0.0, length)
    return bounds


class CyclicCompressedHMM:
    """Causal Cyclic Compressed-Loop HMM (v3) shared across Batch, Spark, Speed, and Serving.

    - Maps both directions (go/re) onto one compressed circle u in [0, L*) where L* = I_0 + I_1.
    - Terminal segments [0, a_d] and [b_d, L_d] collapse to zero-length points H_A (u=0) & H_B (u=I_0).
    - Single uniform directed transition rule on du = (u_b - u_a) mod L*.
    - Viterbi state scores never depend on api_dir (0 state poisoning). api_dir/station_hint is used
      strictly as a read-only readout tie-breaker when |best_go - best_re| < delta_tiebreak.
    - Preserves raw_s, cross_track, and segment for both corridor and hub pings so downstream
      Baseline/Gold station bracketing and Serving live display work without schema breakage.
    """

    def __init__(
        self,
        shape_go: Optional[ShapeProjectionModel],
        shape_re: Optional[ShapeProjectionModel],
        *,
        bounds_go: Optional[Tuple[float, float]] = None,
        bounds_re: Optional[Tuple[float, float]] = None,
        delta_tiebreak: float = HMM_TIEBREAK_DELTA,
        hub_layover_max_sec: float = HMM_HUB_LAYOVER_MAX_SEC,
        sigma: float = 15.0,
        max_per_dir: int = 6,
        window: int = 32,
        horizon: float = BATCH_HMM_HORIZON_SEC,
        backward_window_sec: float = 60.0,
    ):
        self.shapes: dict[int, ShapeProjectionModel] = {}
        self.a: dict[int, float] = {}
        self.b: dict[int, float] = {}
        self.interior_len: dict[int, float] = {}

        for d, sh, bnd in ((0, shape_go, bounds_go), (1, shape_re, bounds_re)):
            if sh is None:
                continue
            self.shapes[d] = sh
            length = float(sh._total_len)
            if bnd is not None and bnd[1] > bnd[0] + 50.0:
                a_d = max(0.0, float(bnd[0]))
                b_d = min(length, float(bnd[1]))
            else:
                a_d, b_d = 0.0, length
            self.a[d] = a_d
            self.b[d] = b_d
            self.interior_len[d] = max(1.0, b_d - a_d)

        self.has_both = (0 in self.shapes) and (1 in self.shapes)
        self.i0 = self.interior_len.get(0, 0.0)
        self.l_star = self.interior_len.get(0, 0.0) + self.interior_len.get(1, 0.0)

        ref_sh = self.shapes.get(0) or self.shapes.get(1)
        self.kx = ref_sh.kx if ref_sh is not None else 0.0
        self.ky = ref_sh.ky if ref_sh is not None else 0.0

        self.delta = float(delta_tiebreak)
        self.hub_layover_max_sec = float(hub_layover_max_sec)
        self.sigma = float(sigma)
        self.max_per_dir = int(max_per_dir)
        self.window = int(window)
        self.horizon = float(horizon)
        self.backward_window_sec = float(backward_window_sec)

        self.states: list[CyclicCandidate] = []
        self.scores: list[float] = []
        self.paths: list[list[CyclicCandidate]] = []
        self.best_path: list[CyclicCandidate] = []
        self.last: Optional[Tuple[float, float, float]] = None
        self.last_interior_dir: int = -1
        self.pending_recovery: Optional[Tuple[float, float, float, list[CyclicCandidate], list[float]]] = None
        self.resets: int = 0
        self.reason: str = "uninitialized"

    def _shape_candidates(self, d: int, epoch: float, lat: float, lng: float) -> list[Tuple[float, float, int]]:
        sh = self.shapes[d]
        px = lng * sh.kx
        py = lat * sh.ky
        pad = MAX_CORRIDOR_CROSS_TRACK_M + 1e-4
        cand = np.flatnonzero(
            (px >= sh._seg_min_x - pad)
            & (px <= sh._seg_max_x + pad)
            & (py >= sh._seg_min_y - pad)
            & (py <= sh._seg_max_y + pad)
        )
        if len(cand) == 0:
            return []
        u = np.clip(
            ((px - sh._x1[cand]) * sh._dx[cand] + (py - sh._y1[cand]) * sh._dy[cand]) / sh._safe_lens_sq[cand],
            0.0,
            1.0,
        )
        dist = np.hypot(px - sh._x1[cand] - u * sh._dx[cand], py - sh._y1[cand] - u * sh._dy[cand])
        s_vals = sh._cum_starts[cand] + u * sh._seg_lens[cand]
        out: list[Tuple[float, float, int]] = []
        for pos in np.argsort(dist, kind="mergesort"):
            if dist[pos] > MAX_CORRIDOR_CROSS_TRACK_M:
                break
            raw_s = float(s_vals[pos])
            if any(abs(raw_s - p[0]) < 10.0 for p in out):
                continue
            out.append((round(raw_s, 1), round(float(dist[pos]), 1), int(cand[pos])))
            if len(out) >= self.max_per_dir:
                break
        return out

    def _map_to_circle(self, d: int, s: float, ct: float, seg: int, epoch: float) -> CyclicCandidate:
        a_d, b_d = self.a[d], self.b[d]
        if not self.has_both:
            return CyclicCandidate(s, False, -1, d, s, ct, seg, epoch)
        if d == 0:
            if s <= a_d and a_d > 0.0:
                return CyclicCandidate(0.0, True, 0, 0, s, ct, seg, epoch)
            if s >= b_d and b_d < self.shapes[0]._total_len:
                return CyclicCandidate(self.i0, True, 1, 0, s, ct, seg, epoch)
            return CyclicCandidate(s - a_d, False, -1, 0, s, ct, seg, epoch)
        if s <= a_d and a_d > 0.0:
            return CyclicCandidate(self.i0, True, 1, 1, s, ct, seg, epoch)
        if s >= b_d and b_d < self.shapes[1]._total_len:
            return CyclicCandidate(0.0, True, 0, 1, s, ct, seg, epoch)
        return CyclicCandidate(self.i0 + (s - a_d), False, -1, 1, s, ct, seg, epoch)

    @staticmethod
    def _merge_hub(existing: CyclicCandidate, incoming: CyclicCandidate) -> CyclicCandidate:
        if incoming.cross_track < existing.cross_track:
            if incoming.dir_int != existing.dir_int:
                return CyclicCandidate(
                    incoming.u, True, incoming.hub_id,
                    incoming.dir_int, incoming.raw_s, incoming.cross_track, incoming.segment, incoming.epoch,
                    existing.dir_int, existing.raw_s, existing.cross_track, existing.segment,
                )
            return CyclicCandidate(
                incoming.u, True, incoming.hub_id,
                incoming.dir_int, incoming.raw_s, incoming.cross_track, incoming.segment, incoming.epoch,
                existing.alt_dir_int, existing.alt_raw_s, existing.alt_cross_track, existing.alt_segment,
            )
        if incoming.dir_int != existing.dir_int and (
            existing.alt_dir_int == -1 or incoming.cross_track < existing.alt_cross_track
        ):
            return CyclicCandidate(
                existing.u, True, existing.hub_id,
                existing.dir_int, existing.raw_s, existing.cross_track, existing.segment, existing.epoch,
                incoming.dir_int, incoming.raw_s, incoming.cross_track, incoming.segment,
            )
        return existing

    def _candidates(self, epoch: float, lat: float, lng: float) -> list[CyclicCandidate]:
        interior: list[CyclicCandidate] = []
        hubs: dict[int, CyclicCandidate] = {}
        for d in (0, 1):
            if d not in self.shapes:
                continue
            for s, ct, seg in self._shape_candidates(d, epoch, lat, lng):
                cc = self._map_to_circle(d, s, ct, seg, epoch)
                if cc.is_hub:
                    prev = hubs.get(cc.hub_id)
                    hubs[cc.hub_id] = cc if prev is None else self._merge_hub(prev, cc)
                else:
                    interior.append(cc)
        for hid in (0, 1):
            if hid in hubs:
                interior.append(hubs[hid])
        return interior

    def _emission(self, cands: list[CyclicCandidate], lat: float, lng: float) -> list[float]:
        if self.last is not None and lat == self.last[1] and lng == self.last[2]:
            return [0.0] * len(cands)
        return [-0.5 * (c.cross_track / self.sigma) ** 2 for c in cands]

    def _transition(
        self,
        a: CyclicCandidate,
        b: CyclicCandidate,
        path_a: list[CyclicCandidate],
        epoch: float,
        dt: float,
        move: float,
    ) -> Optional[float]:
        if not self.has_both:
            if dt > STALE_DELTA_T_MAX_SEC:
                return None
            ds = b.u - a.u
            if path_a and self.backward_window_sec > 0.0:
                rec = [p.u for p in path_a if (epoch - p.epoch) <= self.backward_window_sec]
                if rec and b.u < max(rec) - MAX_GPS_BACKWARD_JITTER_M:
                    return None
            if ds < -MAX_GPS_BACKWARD_JITTER_M:
                return None
            dist = max(0.0, ds)
            if dist > dt * FRENET_MAX_SPEED_MPS + 3.0 * self.sigma:
                return None
            return -abs(dist - move) / self.sigma - max(0.0, -ds) / self.sigma

        if a.is_hub and b.is_hub and a.hub_id == b.hub_id:
            return 0.0 if dt <= self.hub_layover_max_sec else None

        max_dt = self.hub_layover_max_sec if a.is_hub else STALE_DELTA_T_MAX_SEC
        if dt > max_dt:
            return None

        du = (b.u - a.u) % self.l_star
        back = self.l_star - du
        max_fwd = dt * FRENET_MAX_SPEED_MPS + 3.0 * self.sigma

        if du <= max_fwd:
            if not a.is_hub and not b.is_hub and a.dir_int == b.dir_int and path_a and self.backward_window_sec > 0.0:
                rec = [
                    p.u
                    for p in path_a
                    if not p.is_hub and p.dir_int == a.dir_int and (epoch - p.epoch) <= self.backward_window_sec
                ]
                if rec and b.u < max(rec) - MAX_GPS_BACKWARD_JITTER_M:
                    return None
            if a.is_hub or b.is_hub:
                return -max(0.0, du - move - 3.0 * self.sigma) / self.sigma
            return -abs(du - move) / self.sigma
        if back <= MAX_GPS_BACKWARD_JITTER_M and not a.is_hub and not b.is_hub and a.dir_int == b.dir_int:
            return -abs(0.0 - move) / self.sigma - back / self.sigma
        return None

    @staticmethod
    def _projection_for_dir(st: CyclicCandidate, target_dir: int) -> Optional[Tuple[int, float, float, int]]:
        if st.dir_int == target_dir:
            return (st.dir_int, st.raw_s, st.cross_track, st.segment)
        if st.alt_dir_int == target_dir:
            return (st.alt_dir_int, st.alt_raw_s, st.alt_cross_track, st.alt_segment)
        return None

    def _readout(self, d_hint: Optional[int], reason: str) -> CyclicMatch:
        best_idx = 0
        best_sc = self.scores[0]
        for i in range(1, len(self.scores)):
            if self.scores[i] > best_sc:
                best_sc = self.scores[i]
                best_idx = i

        best_go_i = -1
        best_go_sc = -math.inf
        best_re_i = -1
        best_re_sc = -math.inf
        for i, st in enumerate(self.states):
            if st.is_hub:
                continue
            if st.dir_int == 0 and self.scores[i] > best_go_sc:
                best_go_sc = self.scores[i]
                best_go_i = i
            elif st.dir_int == 1 and self.scores[i] > best_re_sc:
                best_re_sc = self.scores[i]
                best_re_i = i

        ambiguous = False
        used_tiebreak = False
        chosen = best_idx

        if best_go_i != -1 and best_re_i != -1 and not self.states[best_idx].is_hub:
            if abs(best_go_sc - best_re_sc) < self.delta:
                ambiguous = True
                if d_hint == 0:
                    chosen = best_go_i
                    used_tiebreak = True
                elif d_hint == 1:
                    chosen = best_re_i
                    used_tiebreak = True

        self.best_path = self.paths[chosen]
        self.reason = reason
        st = self.states[chosen]
        theta = (2.0 * math.pi * st.u / self.l_star) if self.l_star > 0.0 else 0.0

        if st.is_hub:
            picked: Optional[Tuple[int, float, float, int]] = None
            if self.last_interior_dir in (0, 1) and d_hint != (1 - self.last_interior_dir):
                picked = self._projection_for_dir(st, self.last_interior_dir)
            if picked is None and d_hint in (0, 1):
                picked = self._projection_for_dir(st, d_hint)
            if picked is None:
                picked = (st.dir_int, st.raw_s, st.cross_track, st.segment)
            out_dir, out_s, out_ct, out_seg = picked
        else:
            out_dir, out_s, out_ct, out_seg = st.dir_int, st.raw_s, st.cross_track, st.segment
            self.last_interior_dir = out_dir

        return CyclicMatch(
            valid=True,
            is_hub=st.is_hub,
            hub_id=st.hub_id,
            ambiguous=ambiguous,
            used_tiebreak=used_tiebreak,
            dir_int=out_dir,
            raw_s=out_s,
            u=st.u,
            theta=theta,
            cross_track=out_ct,
            segment=out_seg,
            reason=reason,
        )

    def _commit(
        self,
        new_cands: list[CyclicCandidate],
        new_scores: list[float],
        new_paths: list[list[CyclicCandidate]],
        epoch: float,
        lat: float,
        lng: float,
        d_hint: Optional[int],
        reason: str,
    ) -> CyclicMatch:
        max_sc = -math.inf
        kept_cands: list[CyclicCandidate] = []
        kept_scores: list[float] = []
        kept_paths: list[list[CyclicCandidate]] = []
        for j, sc in enumerate(new_scores):
            if math.isfinite(sc):
                kept_cands.append(new_cands[j])
                kept_scores.append(sc)
                kept_paths.append(new_paths[j])
                if sc > max_sc:
                    max_sc = sc
        self.states = kept_cands
        self.scores = [sc - max_sc for sc in kept_scores]
        self.paths = kept_paths
        self.last = (epoch, lat, lng)
        self.pending_recovery = None
        return self._readout(d_hint, reason)

    def update(self, epoch: float, lat: float, lng: float, d_hint: Optional[int] = None) -> CyclicMatch:
        if not self.shapes:
            self.reason = "missing_shape"
            return CyclicMatch(False, False, -1, False, False, -1, 0.0, 0.0, 0.0, 0.0, -1, "missing_shape")
        if self.last is not None and epoch <= self.last[0]:
            if not self.states:
                self.reason = "late_or_duplicate"
                return CyclicMatch(False, False, -1, False, False, -1, 0.0, 0.0, 0.0, 0.0, -1, "late_or_duplicate")
            return self._readout(d_hint, "late_or_duplicate")

        cands = self._candidates(epoch, lat, lng)
        if not cands:
            self.reason = "outside_corridor"
            return CyclicMatch(False, False, -1, False, False, -1, 0.0, 0.0, 0.0, 0.0, -1, "outside_corridor")

        dt = (epoch - self.last[0]) if self.last is not None else None
        move = (
            math.hypot((lng - self.last[2]) * self.kx, (lat - self.last[1]) * self.ky)
            if self.last is not None
            else 0.0
        )
        em = self._emission(cands, lat, lng)

        in_hub = bool(self.best_path) and self.best_path[-1].is_hub
        stale_lim = self.hub_layover_max_sec if in_hub else STALE_DELTA_T_MAX_SEC
        if not self.states or (dt is not None and dt > stale_lim):
            if self.states:
                self.resets += 1
                self.last_interior_dir = -1
            return self._commit(cands, em, [[c] for c in cands], epoch, lat, lng, d_hint, "initialized")

        assert dt is not None
        new_scores = [-math.inf] * len(cands)
        new_paths: list[list[CyclicCandidate]] = [[] for _ in cands]
        any_valid = False
        for j, b in enumerate(cands):
            best_opt = -math.inf
            best_p = -1
            for i, a in enumerate(self.states):
                tsc = self._transition(a, b, self.paths[i], epoch, dt, move)
                if tsc is not None:
                    opt = self.scores[i] + tsc
                    if opt > best_opt:
                        best_opt = opt
                        best_p = i
            if best_p != -1 and math.isfinite(best_opt):
                any_valid = True
                new_scores[j] = best_opt + em[j]
                if b.is_hub or self.states[best_p].is_hub:
                    new_paths[j] = [b]
                else:
                    path = (self.paths[best_p] + [b])[-self.window :]
                    while len(path) > 2 and (epoch - path[0].epoch) > self.horizon:
                        path.pop(0)
                    new_paths[j] = path

        if any_valid:
            return self._commit(cands, new_scores, new_paths, epoch, lat, lng, d_hint, "matched")

        if self.pending_recovery is not None:
            p_ep, p_lat, p_lng, p_cands, p_em = self.pending_recovery
            r_dt = epoch - p_ep
            if 0.0 < r_dt <= STALE_DELTA_T_MAX_SEC:
                r_move = math.hypot((lng - p_lng) * self.kx, (lat - p_lat) * self.ky)
                rec_scores = [-math.inf] * len(cands)
                rec_paths: list[list[CyclicCandidate]] = [[] for _ in cands]
                confirmed = False
                for j, b in enumerate(cands):
                    best_opt = -math.inf
                    best_i = -1
                    for i, a in enumerate(p_cands):
                        tsc = self._transition(a, b, [a], epoch, r_dt, r_move)
                        if tsc is None:
                            continue
                        du = ((b.u - a.u) % self.l_star) if self.has_both else (b.u - a.u)
                        max_rec_fwd = r_dt * FRENET_MAX_SPEED_MPS + 3.0 * self.sigma
                        if (30.0 <= du <= max_rec_fwd) or b.is_hub:
                            opt = p_em[i] + tsc
                            if opt > best_opt:
                                best_opt = opt
                                best_i = i
                    if best_i != -1 and math.isfinite(best_opt):
                        confirmed = True
                        rec_scores[j] = best_opt + em[j]
                        rec_paths[j] = [p_cands[best_i], b] if not b.is_hub else [b]
                if confirmed:
                    self.resets += 1
                    self.last_interior_dir = -1
                    return self._commit(cands, rec_scores, rec_paths, epoch, lat, lng, d_hint, "recovered")

        self.pending_recovery = (epoch, lat, lng, cands, em)
        self.reason = "no_feasible_transition"
        return CyclicMatch(False, False, -1, False, False, -1, 0.0, 0.0, 0.0, 0.0, -1, "no_feasible_transition")

    def best_path_for_dir(self, dir_int: int) -> dict[float, float]:
        """Return {epoch: raw_s} along best_path for Serving MacroSpeedTracker."""
        out: dict[float, float] = {}
        for st in self.best_path:
            if not st.is_hub and st.dir_int == dir_int:
                out[st.epoch] = st.raw_s
            elif st.is_hub:
                proj = self._projection_for_dir(st, dir_int)
                if proj is not None:
                    out[st.epoch] = proj[1]
        return out

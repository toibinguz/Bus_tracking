"""
Web Demo Application - BusMap Discrete Tracking Server
Module: modules/eta/web_demo/app.py

FastAPI server combining BusMap/TimBus live GPS with local ETA serving data.
"""

from contextlib import asynccontextmanager
from pathlib import Path
import copy
import os
import time
from uuid import uuid4
from typing import Optional, List, Union
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from modules.eta.serving import (
    BusMapServingService,
    RouteItemDTO,
    RouteLiveResponse,
    RouteShapeResponse,
    RouteStationsResponse,
    StationEtaResponse,
    GlobalIncidentSnapshotDTO,
    normalize_direction,
)
from modules.eta.serving.speed_poller import is_operating_hours
from modules.eta.serving.speed_view_backend import create_speed_view
from modules.eta.serving.speed_view_store import SpeedViewSyncer


def _resolve_speed_layer_mode() -> str:
    if os.environ.get("DISABLE_SPEED_POLLER") == "1":
        return "disabled"
    mode = (os.environ.get("SPEED_LAYER_MODE") or "external").strip().lower()
    if mode not in ("external", "disabled"):
        raise ValueError(
            f"Unsupported SPEED_LAYER_MODE={mode!r}; expected 'external' or 'disabled' "
            "(embedded speed layer mode has been removed to enforce Serving/Speed decoupling)"
        )
    return mode


def _disabled_poller_snapshot() -> dict:
    return {
        "status": "disabled",
        "mode": "disabled",
        "operating_hours": is_operating_hours(time.time()),
        "cycle_count": 0,
        "last_cycle_epoch": None,
        "last_cycle_age_sec": None,
        "last_cycle_duration_sec": None,
        "circuit_state": "CLOSED",
        "circuit_remaining_sec": 0.0,
        "error_streak": 0,
        "last_error": None,
        "counts": {},
        "gap_routes_top": {},
        "route_health": [],
        "incidents": {"fetched_at": None, "count": 0, "last_sync_epoch": None, "error": None},
    }


# Initialize service singleton + decoupled Speed Layer reader (external or disabled only)
_SERVING_DB_PATH = os.environ.get("SERVING_DB_PATH") or None
_SPEED_LAYER_MODE = _resolve_speed_layer_mode()
speed_view_store = (
    create_speed_view(role="reader", serving_db_path=_SERVING_DB_PATH)
    if _SPEED_LAYER_MODE == "external"
    else None
)
service = BusMapServingService(db_path=_SERVING_DB_PATH, speed_view_store=speed_view_store)
speed_view_syncer = (
    SpeedViewSyncer(service, speed_view_store)
    if speed_view_store is not None
    else None
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if _SPEED_LAYER_MODE == "external" and speed_view_syncer is not None:
        speed_view_syncer.start()
    try:
        yield
    finally:
        if speed_view_syncer is not None:
            speed_view_syncer.stop(timeout=0.5)
        if speed_view_store is not None:
            speed_view_store.close()


app = FastAPI(
    title="Hanoi Bus Live Discrete Tracking",
    description="Theo dõi GPS BusMap/TimBus và dự báo ETA từ dữ liệu phục vụ local",
    version="1.0.0",
    lifespan=lifespan,
)
app.app = app  # Support direct attribute lookup when imported as web_app.app

HEALTH_PAYLOAD = {
    "status": "healthy",
    "healthy": True,
    "provider": "busmap_timbus",
    "mode": "hybrid_live_local_storage",
    "upstream": "https://api.busmap.city/v2/public/busmap/route_bus_gps",
    "upstream_checked": False,
}

LOCAL_DEMO_ORIGINS = [
    "http://127.0.0.1:8000",
    "http://localhost:8000",
]

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=LOCAL_DEMO_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware('http')
async def correlate_request(request, call_next):
    from modules.eta.serving.request_trace import request_id
    from modules.ingestion.crawler.upstream_capture import http_request_id
    # Server-generated identity avoids collisions and untrusted file/path input.
    value = str(uuid4())
    token = request_id.set(value)
    upstream_token=http_request_id.set(value)
    try:
        response = await call_next(request)
        response.headers['X-Request-ID'] = value
        if request.url.path in ('/', '/debug') or request.url.path.startswith('/static/'):
            response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate'
        return response
    finally:
        request_id.reset(token)
        http_request_id.reset(upstream_token)

# Paths
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

# Mount static directory
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", response_class=FileResponse)
def get_root():
    """Phục vụ trang Hành khách (tối giản)."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Giao diện Hành khách chưa được tạo.")
    return FileResponse(index_path)


@app.get("/debug", response_class=FileResponse)
def get_debug():
    """Phục vụ trang Debug & Giám sát tách biệt."""
    debug_path = STATIC_DIR / "debug.html"
    if not debug_path.exists():
        raise HTTPException(status_code=404, detail="Giao diện Debug chưa được tạo.")
    return FileResponse(debug_path)


@app.get("/api/health")
@app.get("/api/v1/health")
def get_health():
    """Process health, pinned local data identity, and Speed Layer poller status."""
    if _SPEED_LAYER_MODE == "external" and speed_view_store is not None:
        poller_snap = speed_view_store.load_health(time.time())
    else:
        poller_snap = _disabled_poller_snapshot()
    model_ok = bool(getattr(service, "_runtime", None) and service._runtime.available)
    serving_info = getattr(service, "source_info", {}) or {}
    release_mode = serving_info.get("release_mode")
    model_missing_unexpected = (not model_ok) and (release_mode != "baseline_only")
    degraded = (
        poller_snap.get("status") == "degraded"
        or poller_snap.get("circuit_state") == "OPEN"
        or model_missing_unexpected
    )
    payload = dict(
        HEALTH_PAYLOAD,
        status="degraded" if degraded else "healthy",
        healthy=not degraded,
        model_available=model_ok,
        model_status=serving_info.get("model_status"),
        release_id=serving_info.get("release_id"),
        release_mode=release_mode,
        batch_snapshot_id=serving_info.get("batch_snapshot_id"),
        batch_build_id=serving_info.get("batch_build_id"),
        batch_fit_end_date=serving_info.get("batch_fit_end_date"),
        baseline_parity=serving_info.get("baseline_parity"),
        poller=poller_snap,
        serving=serving_info,
        capture=dict(
            backend_trace=bool(os.environ.get('ETA_TRACE_DIR')),
            upstream_raw=bool(os.environ.get('ETA_UPSTREAM_RAW_DIR')),
        ),
    )
    return payload


@app.get("/api/debug/incidents", response_model=GlobalIncidentSnapshotDTO)
def get_debug_incidents():
    """Toàn bộ snapshot sự cố mới nhất; không lọc tuyến, không gọi upstream."""
    now_ep = time.time()
    snap = service.get_live_incidents_snapshot(now_ep)
    if not snap["source_available"] and speed_view_store is not None:
        loaded = speed_view_store.load_incidents()
        if loaded is not None:
            payload, epoch = loaded
            fetched_at = payload.get("fetched_at")
            effective_epoch = float(epoch or 0.0)
            if fetched_at:
                from modules.eta.serving.live_feed import parse_ping_epoch
                effective_epoch, _ = parse_ping_epoch(fetched_at, effective_epoch)
            raw = [dict(item) for item in copy.deepcopy(payload.get("incidents", [])) if isinstance(item, dict)]
            from modules.eta.serving.serving_service import TOMTOM_LIVE_TTL_SEC
            age = round(max(0.0, now_ep - effective_epoch), 1) if effective_epoch else None
            for item in raw:
                item["polylines"] = service._extract_incident_polylines(
                    item.get("geometry_type", ""), item.get("coordinates"))
            snap = {
                "fetched_at": fetched_at,
                "observed_epoch": effective_epoch,
                "age_seconds": age,
                "stale": bool(age is not None and age > float(TOMTOM_LIVE_TTL_SEC)),
                "source_available": bool(effective_epoch),
                "count": len(raw),
                "incidents": raw,
            }
    return GlobalIncidentSnapshotDTO(**snap)


@app.get("/api/routes", response_model=List[RouteItemDTO])
def get_routes():
    """Cung cấp danh mục các tuyến xe buýt hỗ trợ."""
    return service.get_routes()


@app.get("/api/live-vehicles", response_model=RouteLiveResponse)
def get_live_vehicles(
    route_id: Optional[int] = Query(None, description="Mã route_id BusMap"),
    route: Optional[str] = Query(None, description="Số hiệu tuyến (ví dụ: '27', '01', 'E01')"),
    direction: Optional[Union[int, str]] = Query(0, description="0: Chiều đi ('go'), 1: Chiều về ('re')")
):
    """
    Truy vấn vị trí xe trực tiếp theo tuyến và chiều hành trình.
    """
    target_ident = route_id if route_id is not None else route
    if target_ident is None:
        raise HTTPException(status_code=400, detail="Cần cung cấp ít nhất một tham số: 'route_id' hoặc 'route'")

    try:
        dir_int, _ = normalize_direction(direction)
    except ValueError:
        raise HTTPException(status_code=400, detail="Tham số 'direction' không hợp lệ. Chỉ chấp nhận 0, 1, 'go', hoặc 're'")

    resolved_id = service.resolve_route_id(target_ident)
    if resolved_id is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tuyến '{target_ident}' trong danh mục")

    return service.get_live_vehicles(resolved_id, dir_int)


@app.get("/api/route-shape", response_model=RouteShapeResponse)
def get_route_shape(
    route_id: Optional[int] = Query(None, description="Mã route_id BusMap"),
    route: Optional[str] = Query(None, description="Số hiệu tuyến (ví dụ: '27', '01', 'E01')"),
    direction: Optional[Union[int, str]] = Query(0, description="0: Chiều đi ('go'), 1: Chiều về ('re')")
):
    """
    Truy vấn tọa độ tim tuyến chi tiết theo số hiệu tuyến hoặc route_id và chiều hành trình.
    """
    target_ident = route_id if route_id is not None else route
    if target_ident is None:
        raise HTTPException(status_code=400, detail="Cần cung cấp ít nhất một tham số: 'route_id' hoặc 'route'")

    try:
        dir_int, _ = normalize_direction(direction)
    except ValueError:
        raise HTTPException(status_code=400, detail="Tham số 'direction' không hợp lệ. Chỉ chấp nhận 0, 1, 'go', hoặc 're'")

    resolved_id = service.resolve_route_id(target_ident)
    if resolved_id is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tuyến '{target_ident}' trong danh mục")

    shape = service.get_route_shape(resolved_id, dir_int)
    if shape is None or shape.point_count == 0:
        raise HTTPException(status_code=404, detail=f"Không có dữ liệu tim tuyến cho tuyến '{target_ident}' chiều {dir_int}")

    return shape


@app.get("/api/route-stations", response_model=RouteStationsResponse)
def get_route_stations(
    route_id: Optional[int] = Query(None, description="Mã route_id BusMap"),
    route: Optional[str] = Query(None, description="Số hiệu tuyến (ví dụ: '27', '01', 'E01')"),
    direction: Optional[Union[int, str]] = Query(0, description="0: Chiều đi ('go'), 1: Chiều về ('re')")
):
    """
    Truy vấn danh sách trạm dừng theo số hiệu tuyến hoặc route_id và chiều hành trình.
    """
    target_ident = route_id if route_id is not None else route
    if target_ident is None:
        raise HTTPException(status_code=400, detail="Cần cung cấp ít nhất một tham số: 'route_id' hoặc 'route'")

    try:
        dir_int, _ = normalize_direction(direction)
    except ValueError:
        raise HTTPException(status_code=400, detail="Tham số 'direction' không hợp lệ. Chỉ chấp nhận 0, 1, 'go', hoặc 're'")

    resolved_id = service.resolve_route_id(target_ident)
    if resolved_id is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tuyến '{target_ident}' trong danh mục")

    stations_res = service.get_route_stations(resolved_id, dir_int)
    if stations_res is None or stations_res.station_count == 0:
        raise HTTPException(status_code=404, detail=f"Không có dữ liệu trạm dừng cho tuyến '{target_ident}' chiều {dir_int}")

    return stations_res


@app.get("/api/station-eta", response_model=StationEtaResponse)
def get_station_eta(
    route_id: Optional[int] = Query(None, description="Mã route_id BusMap"),
    route: Optional[str] = Query(None, description="Số hiệu tuyến (ví dụ: '27', '01', 'E01')"),
    direction: Optional[Union[int, str]] = Query(0, description="0: Chiều đi ('go'), 1: Chiều về ('re')"),
    station_order: Optional[int] = Query(None, description="Thứ tự trạm dừng mục tiêu (0-based)")
):
    """
    Truy vấn dự báo thời gian xe buýt đến trạm dừng mục tiêu (Station ETA) theo SPEC-08.
    """
    target_ident = route_id if route_id is not None else route
    if target_ident is None:
        raise HTTPException(status_code=400, detail="Cần cung cấp ít nhất một tham số: 'route_id' hoặc 'route'")

    if station_order is None or station_order < 0:
        raise HTTPException(status_code=400, detail="Tham số 'station_order' không hợp lệ (phải là số nguyên >= 0)")

    try:
        dir_int, _ = normalize_direction(direction)
    except ValueError:
        raise HTTPException(status_code=400, detail="Tham số 'direction' không hợp lệ. Chỉ chấp nhận 0, 1, 'go', hoặc 're'")

    resolved_id = service.resolve_route_id(target_ident)
    if resolved_id is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tuyến '{target_ident}' trong danh mục")

    stations_res = service.get_route_stations(resolved_id, dir_int)
    if stations_res is None or stations_res.station_count == 0:
        raise HTTPException(status_code=404, detail=f"Không có dữ liệu trạm dừng cho tuyến '{target_ident}' chiều {dir_int}")

    if not any(st.station_order == station_order for st in stations_res.stations):
        raise HTTPException(status_code=404, detail=f"Thứ tự trạm {station_order} không tồn tại trên tuyến")

    eta_res = service.get_station_eta(resolved_id, dir_int, station_order)
    if eta_res is None:
        raise HTTPException(status_code=404, detail="Không thể tính toán dự báo ETA cho trạm này")

    return eta_res


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("modules.eta.web_demo.app:app", host="127.0.0.1", port=8000, reload=True)

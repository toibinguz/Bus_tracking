"""
Centralized Configuration & Constants for Bus Tracking & Traffic Ingestion
Single Source of Truth: All parameters, thresholds, intervals, and credentials.
"""

import os
import hashlib
import random
from datetime import datetime, timezone, timedelta
from typing import Any

# -------------------------------------------------------------
# 1. FILE SYSTEM PATHS & CLOUD IDS
# -------------------------------------------------------------
CONFIG_FILE = "data/metadata/hust_cluster_config.json"
BUS_OUTPUT_DIR = "data/raw/bus"
INCIDENT_OUTPUT_DIR = "data/raw/incidents"
TOMTOM_QUOTA_FILE = "data/metadata/tomtom_quota_tracker.json"
DAILY_HEALTH_FILE = "data/metadata/daily_catalog_health.json"
API_KEY_FILE = "config/TOMTOM_API_KEY.txt"
HF_TOKEN_FILE = "access_token_hf.txt"
HF_DATASET_ID = os.environ.get("HF_DATASET_ID", "Toibinguz/hust-bus-data")

DEFAULT_DB_PATH = "data/serving_bus_system.db"

# HDFS / Spark SSOT endpoints (env-overridable, normalized without trailing slash)
HDFS_BASE_PREFIX = "/" + os.environ.get("HDFS_BASE_PREFIX", "/bus-eta/v1").strip("/")
HDFS_DEFAULT_NAMENODE = os.environ.get("HDFS_NAMENODE_URI", "hdfs://namenode:8020").rstrip("/")
WEBHDFS_DEFAULT_URL = os.environ.get("WEBHDFS_URL", "http://namenode:9870").rstrip("/")
HDFS_DEFAULT_ROOT = f"{HDFS_DEFAULT_NAMENODE}{HDFS_BASE_PREFIX}"

# -------------------------------------------------------------
# 2. TOMTOM FREEMIUM BUDGET & LIMITS
# -------------------------------------------------------------
# Tối đa hóa TomTom Incident API: Sát mốc 80 requests/ngày (Hạn ngạch tháng: 2,500 req/tháng)
MAX_TOMTOM_INCIDENT_DAILY = 80
MAX_TOMTOM_INCIDENT_MONTHLY = 2500
TOMTOM_INCIDENT_INTERVAL_SEC = 750        # ~12.5 phút/lần (17h x 60 / 12.5 ≈ 80 requests/ngày)

# -------------------------------------------------------------
# 3. GEOGRAPHIC BOUNDING BOXES
# -------------------------------------------------------------
# Khung tọa độ rộng vùng Bắc Bộ chống tọa độ rác (0,0) / đảo lat-lon, không cắt cứng tuyến liên tỉnh
HANOI_BBOX = {
    "min_lat": 19.50,
    "max_lat": 22.50,
    "min_lon": 104.50,
    "max_lon": 107.50
}

# Quét sự cố trên toàn bộ vùng lõi đô thị mở rộng Hà Nội
HUST_CORRIDOR_BBOX = "105.7000,20.9400,105.9200,21.0900"

# -------------------------------------------------------------
# 4. PACING, TIMING & SCHEDULING INTERVALS
# -------------------------------------------------------------
BUS_CRAWLER_SOURCE = os.environ.get("BUS_CRAWLER_SOURCE", "route_bus_gps").strip() or "route_bus_gps"
ROUTE_POLL_WORKERS = 8                     # Số luồng song song quét route_bus_gps (98 req/vòng)
ROUTE_POLL_DELAY_SEC = 0.05                # Nghỉ nhẹ giữa các nhóm request route_bus_gps (s)
ROUTE_REQUEST_TIMEOUT_SEC = 8.0            # Timeout chuẩn route_bus_gps (chịu được blip ngắn ~6s)
HTTP_MAX_RESPONSE_BYTES = 4 * 1024 * 1024  # Trần kích thước body HTTP an toàn (4 MiB)
SILENT_EMPTY_MIN_OK_RATE = 0.90            # Ngưỡng tỷ lệ HTTP 200 tối thiểu để nghi lỗi chữ ký khi active_routes == 0
SIGNATURE_PROBE_MAX_STALE_SEC = 900.0      # Tuổi tối đa (15p) của xe probe để xác nhận API BusMap vẫn sống

BUS_MICRO_BATCH_SIZE = 18                  # Batch size cho chẩn đoán / fallback vehicle_hn/get
BUS_MICRO_BATCH_DELAY_SEC = 0.40           # Giãn nhịp cho fallback vehicle_hn/get
BUS_POLL_INTERVAL_SEC = 75                 # Chu kỳ quét chuẩn 75 giây toàn mạng lưới
SESSION_DURATION_SEC = 540                 # 9 phút cho mỗi phiên GitHub Actions runner
HF_SYNC_INTERVAL_SEC = 600                 # 10 phút đồng bộ lên Hugging Face

# -------------------------------------------------------------
# 5. DATA QUALITY, FRENET PROJECTION & KINEMATIC THRESHOLDS
# -------------------------------------------------------------
RAW_DATA_DIR = "data/raw"                    # Thư mục chuẩn duy nhất chứa dữ liệu thô JSONL

METERS_PER_DEG_LON_EQUATOR = 111320.0        # Hệ số quy đổi kinh độ sang mét tại xích đạo (WGS84)
METERS_PER_DEG_LAT = 110540.0                # Hệ số quy đổi vĩ độ sang mét (WGS84)

MAX_CORRIDOR_CROSS_TRACK_M = 35.0            # Ngưỡng lệch tim đường d_perp tối đa (m) cho toàn tầng Silver
MAX_GPS_BACKWARD_JITTER_M = 20.0             # Dung sai nhiễu GPS giật lùi tại chỗ khi xe dừng đỗ (m)
FRENET_MIN_FORWARD_WINDOW_M = 1500.0         # Cửa sổ tìm kiếm tiến tối thiểu trên tim đường (m)
GPS_DRIFT_MAX_SPEED_KMPH = 80.0              # Vận tốc tối đa vật lý xe buýt đô thị Hà Nội (km/h)
GPS_DRIFT_MIN_DIST_M = 250.0                 # Dịch chuyển tối thiểu (m) mới kết luận GPS_DRIFT_JUMP (chống jitter dt nhỏ)
BATCH_HMM_HORIZON_SEC = 300.0                # Cửa sổ thời gian HMM cho chu kỳ Batch 75s
HMM_HUB_LAYOVER_MAX_SEC = 3600.0             # Giới hạn thời gian đỗ bến tại Hub (60 phút)
HMM_TIEBREAK_DELTA = 1.0                     # Ngưỡng chênh lệch điểm Viterbi để dùng api_dir phá hòa chỉ-đọc
FRENET_MAX_SPEED_MPS = GPS_DRIFT_MAX_SPEED_KMPH / 3.6  # Vận tốc tối đa mở cửa sổ tiến (~22.22 m/s)
TERMINAL_RESET_ZONE_M = 800.0                # Vùng đầu/cuối bến cho phép quay đầu bắt đầu chuyến mới (m)

MAX_CONTINUOUS_GAP_SEC = 300.0               # Khoảng cách tối đa (5 phút) coi là ping liên tục trực tiếp
MAX_BRIDGEABLE_DETOUR_GAP_SEC = 1800.0       # Khoảng trống tối đa (30 phút) cho phép nối chuyến qua detour
MIN_DETOUR_BRIDGE_DISPLACEMENT_M = 100.0     # Quãng đường tiến tối thiểu để nối chuyến qua lỗ thủng detour
MIN_DETOUR_BRIDGE_SPEED_KMPH = 2.0           # Vận tốc trung bình tối thiểu qua đoạn detour (km/h)
MAX_DETOUR_BRIDGE_SPEED_KMPH = 60.0          # Vận tốc trung bình tối đa qua đoạn detour (km/h)
MAX_BACKWARD_RESET_M = 200.0                 # Bước lùi xác nhận xe đã quay đầu chuyến mới (m)
MIN_PINGS_PER_TRIP = 5                       # Số bản tin tối thiểu của 1 chuyến hợp lệ
MIN_TRIP_DISTANCE_M = 500.0                  # Quãng đường tối thiểu của 1 chuyến hợp lệ (m)
TERMINAL_STATIONARY_TOL_M = 15.0             # Ngưỡng dịch chuyển cắt bỏ đuôi xe đỗ nghỉ tại bến (m)

TOMTOM_MAX_BATCH_GAP_SEC = 1200              # Khoảng cách tối đa nối 2 batch sự cố TomTom liên tiếp (20 phút)
TOMTOM_DEFAULT_TTL_SEC = 900                 # Thời gian hiệu lực mặc định của 1 snapshot sự cố (15 phút)
TOMTOM_LIVE_TTL_SEC = 2700                   # Thời gian hiệu lực snapshot TomTom live HF relay (45 phút)
TOMTOM_MIN_COS_THETA = 0.50                  # Góc lệch tối đa (<= 60 độ) giữa vector sự cố và hướng tuyến
TOMTOM_GRID_SCALE = 500.0                    # Độ chia lưới không gian O(1) chiếu sự cố (~220m)
TOMTOM_BBOX_PAD_DEG = 0.00045                # Đệm khung bao không gian chiếu sự cố (~46m)
STALE_DELTA_T_MIN_SEC = 3.0              # Khoảng cách tối thiểu để tính đạo hàm vận tốc
STALE_DELTA_T_MAX_SEC = 300.0            # Khoảng cách tối đa (5 phút) coi là ping liên tục
CATALOG_STALE_HOURS = 24.0                # Ngưỡng báo cáo sức khỏe xe treo (chỉ báo cáo, không xóa xe)
EMA_ALPHA = 0.65                         # Hệ số làm mịn vận tốc: v_smooth = 0.65*v_calc + 0.35*v_prev
SOCKET_TIMEOUT_SEC = 2.2                 # Timeout chuẩn gọi BusMap socket/HTTP
SOCKET_RETRY_TIMEOUT_SEC = 1.5           # Timeout khi retry gặp 429

# -------------------------------------------------------------
# 6. OPERATING SCHEDULES, TIMEZONE & MODULE 3 BASELINE CONFIG
# -------------------------------------------------------------
OPERATING_START_HOUR = 5.0
OPERATING_END_HOUR = 22.0
SPEED_POLLER_START_HHMM = (4, 45)
SPEED_POLLER_END_HHMM = (22, 30)

BRACKET_MAX_DT_SEC = 150.0                   # Khoảng kẹp thời gian tối đa nội suy thời điểm qua trạm (s)
BRACKET_MAX_DS_M = 1000.0                    # Khoảng kẹp không gian cơ sở nội suy thời điểm qua trạm (m)
BRACKET_SEG_LEN_FACTOR = 1.35                # Hệ số nới khoảng kẹp thích ứng cho các đoạn trạm dài (>1000m)
SEGMENT_MIN_SPEED_KMPH = 1.5                 # Vận tốc liên trạm tối thiểu vật lý (tránh xe chết máy/nghỉ giữa đường)
SEGMENT_MAX_SPEED_KMPH = 65.0                # Vận tốc liên trạm tối đa vật lý (km/h)

BASELINE_MIN_HOUR_SLOT = 5                   # Khung giờ vận hành bắt đầu (05:00)
BASELINE_MAX_HOUR_SLOT = 21                  # Khung giờ vận hành cuối (21:00+, gộp đuôi sau 21h vào slot 21 -> 17 khung giờ)
DAY_TYPE_WEEKDAY = 0                         # Thứ 2 .. Thứ 6 (15 ngày Train)
DAY_TYPE_SATURDAY = 1                        # Thứ 7 (4 ngày Train - hành vi giao thông riêng biệt)
DAY_TYPE_SUNDAY = 2                          # Chủ Nhật (3 ngày Train - thông thoáng)

BASELINE_TIER0_MIN_SAMPLES = 10              # Tier 0 (Weekday - 15 ngày Train): Đủ mẫu trực tiếp >= 10
BASELINE_TIER0_MIN_SAMPLES_WEEKEND = 5       # Tier 0 (Thứ 7 / Chủ Nhật sau khi gom trượt 3h cùng loại ngày): >= 5 mẫu
BASELINE_SAT_SUN_KERNEL_MIN_DIRECT = 8       # Ngưỡng mẫu trực tiếp tối thiểu trước khi kích hoạt cửa sổ trượt 3h [h-1,h,h+1] cùng loại ngày cho Thứ 7/CN
BASELINE_TIER1_MIN_SAMPLES = 3               # Tier 1: Mẫu thưa trực tiếp (3 <= N < Tier 0)
DEFAULT_URBAN_BUS_SPEED_KMPH = 18.0          # Vận tốc trung bình mặc định toàn mạng khi không có mẫu lịch sử
EXCLUDE_TERMINAL_BOUNDARY_STATIONS = True    # TD-19: Tách biệt 2 trạm đầu cuối (0 và N); chỉ tính ETA động học cho hành lang nội tuyến [1 .. N-1]

TZ_HANOI = timezone(timedelta(hours=7))

def get_hanoi_time():
    """Lấy thời gian chuẩn Hà Nội (UTC + 7) với tzinfo='+07:00' chính xác."""
    return datetime.now(TZ_HANOI)

def is_operating_hours(hn_time=None, run_24x7=False):
    """Kiểm tra khung giờ xe buýt vận hành (05:00 - 22:00)."""
    if run_24x7:
        return True
    if hn_time is None:
        hn_time = get_hanoi_time()
    hour_val = hn_time.hour + hn_time.minute / 60.0
    return OPERATING_START_HOUR <= hour_val <= OPERATING_END_HOUR

# ==============================================================================
# COMMUTER DEVICE POOL (Bể 5.000 Device-ID ổn định cho Crawler)
# ==============================================================================
MAX_POOL_SIZE = 5000

MASTER_DEVICE_POOL = [
    hashlib.sha256(f"hust_commuter_device_{i:04d}".encode("utf-8")).hexdigest()[:16]
    for i in range(MAX_POOL_SIZE)
]

def get_busmap_device_id(bad_device_id=None, force_rotate=False):
    """Cấp phát Device-ID ngẫu nhiên từ bể MAX_POOL_SIZE (ưu tiên BUSMAP_DEVICE_ID nếu có)."""
    env_id = os.environ.get("BUSMAP_DEVICE_ID")
    if env_id and not force_rotate:
        return env_id
    idx = random.randint(0, MAX_POOL_SIZE - 1)
    chosen_id = MASTER_DEVICE_POOL[idx]
    if force_rotate and bad_device_id and chosen_id == bad_device_id and MAX_POOL_SIZE > 1:
        idx = (idx + 1) % MAX_POOL_SIZE
        chosen_id = MASTER_DEVICE_POOL[idx]
    return chosen_id

def get_tomtom_api_key():
    """Lấy TomTom API Key từ biến môi trường hoặc file cục bộ."""
    key = os.environ.get("TOMTOM_KEY", "") or os.environ.get("TOMTOM_API_KEY", "")
    if key:
        return key

    if os.path.exists(API_KEY_FILE):
        try:
            with open(API_KEY_FILE, "r", encoding="utf-8") as f:
                val = f.read().strip()
                if val:
                    return val
        except Exception:
            pass
    return ""

def get_hf_token():
    """Lấy Hugging Face Token từ biến môi trường hoặc file cục bộ."""
    token = os.environ.get("HF_TOKEN", "")
    if not token and os.path.exists(HF_TOKEN_FILE):
        try:
            with open(HF_TOKEN_FILE, "r", encoding="utf-8") as f:
                token = f.read().strip()
        except Exception:
            pass
    return token


def normalize_direction(direction: Any) -> str:
    """
    Chuẩn hóa hướng di chuyển thành 'go' hoặc 're' bất biến với chữ hoa/thường, khoảng trắng và tiếng Việt.
    Single Source of Truth cho toàn bộ các Router, Extractor và Service.
    """
    d_raw = str(direction).strip().lower()
    if d_raw in ("1", "re", "chiều về", "chieu ve", "chieure", "return", "back"):
        return "re"
    return "go"


# -------------------------------------------------------------
# 7. STEP 3.4 ETA SERVING, FEATURES & SPEED POLLER CONSTANTS
# -------------------------------------------------------------
# Hàm bao suy giảm độ đệm cận bến kappa(d) trên [MIN, MAX] (m)
STATION_BUFFER_ATTEN_MIN_M = 30.0
STATION_BUFFER_ATTEN_MAX_M = 150.0

# Lọc độ cũ gói tin viễn trắc (s)
MAX_TELEMETRY_STALE_SEC = 300.0

# Lọc nhất quán hướng vector (Heading Cosine)
HEADING_MIN_SPEED_KMPH = 5.0
HEADING_COS_SIMILARITY_MIN = -0.20

# Ngưỡng trạng thái giao thông (SPEC-15 §5.4)
CONGESTION_SPEED_THRESHOLD_KMPH = 10.0
FREEFLOW_SPEED_THRESHOLD_KMPH = 20.0
REALTIME_DELAY_ALERT_SEC = 120.0
THONG_THOANG_MAX_DELAY_SEC = 30.0

# Cấu hình Hybrid Polling TimBus (5s toàn tuyến / 5s trạm cho tuyến sạch; 15s BusMap-only)
DEFAULT_TIMBUS_DB_PATH = "data/metadata/timbus_hanoi.sqlite"
TIMBUS_ETA_POLL_SEC = 5
DEFAULT_ETA_POLL_SEC = 15
TIMBUS_QUERY_TIMEOUT_SEC = 2.5
TIMBUS_HOLD_FRESH_SEC = 20.0
TIMBUS_LIVE_CACHE_TTL_SEC = 4.0

# Bộ ước lượng vận tốc vĩ mô (Delta s / Delta t với Delta t > 120s)
MACRO_SPEED_MIN_DT_SEC = 120.0
MACRO_SPEED_MAX_DT_SEC = 240.0
MACRO_SPEED_HISTORY_RETENTION_SEC = 360.0
MACRO_SPEED_MIN_SAMPLE_DT_SEC = 4.0
MACRO_SPEED_EMA_ALPHA = 0.35

# Trần độ đệm an toàn
MAX_SAFE_BUFFER_CEILING_SEC = 180.0

# Hệ số độ đệm bất đối xứng LINEX (SPEC-15 §6.2)
BUFFER_ALPHA_SIGMA = 0.60
BUFFER_BETA_TELEMETRY = 0.5
TELEMETRY_HEARTBEAT_SEC = 15.0
BUFFER_GAMMA_HORIZON = 0.04

# Cache RAM live telemetry (s) — SPEC-16 §5.1
LIVE_CACHE_TTL_SEC = 8.0

# Causal ETA feature extraction & label replay (mirrored in core_cpp/bus_native_common.hpp)
INCIDENT_SENTINEL_DIST_M = 25000.0
MAX_POSITION_AGE = 90.0
MAX_FLEET_SKEW = 45.0
MAX_GAP = 120.0
MIN_SPEED_WINDOW = 30.0
WINDOW_TOLERANCE = 30.0
MAX_LABEL_BRACKET_SEC = 90.0
MAX_LABEL_BRACKET_M = 600.0

# Serving proximity-cap & dwell/passed-station state machine thresholds
PROXIMITY_CAP_FULL_M = 80.0
PROXIMITY_CAP_FADE_M = 120.0
PROXIMITY_CAP_SPEED_MPS = 2.5
PROXIMITY_CAP_MARGIN_SEC = 15.0
PASSED_STATION_TTL_SEC = 180.0
PASSED_NEW_TRIP_RESET_M = 150.0
DWELL_TRIM_MIN_SEC = 30.0
DWELL_MOVE_OUT_M = 25.0

# Speed Layer poller & view retention defaults
SPEED_POLL_INTERVAL_SEC = 45.0
STALE_TRIGGER_AGE_SEC = 60.0
PARKED_COOLDOWN_SEC = 180.0
GAP_COOLDOWN_SEC = 45.0
CIRCUIT_BREAKER_SEC = 90.0
CIRCUIT_ERROR_THRESHOLD = 3
TIMBUS_GAP_WORKERS = 2
TIMBUS_STAGGER_DELAY_SEC = 0.15
TERMINAL_NEAR_M = 300.0
OFF_HOURS_SLEEP_SEC = 30.0
DEFAULT_SPEED_VIEW_TTL_SEC = 3600.0
DEFAULT_HEALTH_STALE_SEC = 120.0


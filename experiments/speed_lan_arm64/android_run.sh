#!/usr/bin/env bash
# Dieu khien hop nhat cho broker NATS + Speed worker tren Android ARM64 (proot-distro Ubuntu).
# Cach dung:
#   speed <start|stop|restart|status|logs [nats|speed|all]|debug|info>
#   Tuy chon debug log chi tiet khi start: NATS_DEBUG=1 SPEED_DEBUG=1 speed restart
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_PATH="$SCRIPT_DIR/$(basename "${BASH_SOURCE[0]}")"
EXP_DIR="$SCRIPT_DIR"
REPO_ROOT="$(cd "$EXP_DIR/../.." && pwd)"
ENV_FILE="$EXP_DIR/.env"
LOG_DIR="$EXP_DIR/logs"
RUN_DIR="$LOG_DIR/pids"
VENV_PY="$REPO_ROOT/.venv-android/bin/python"

mkdir -p "$LOG_DIR" "$RUN_DIR"

load_env() {
  if [ ! -f "$ENV_FILE" ]; then
    echo "[ERR] Thieu $ENV_FILE. Copy env.example -> .env va dien IP LAN/mat khau." >&2
    exit 1
  fi
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a

  NODE_ID="${ANDROID_NODE_ID:-android-1}"
  NATS_NAME="${ANDROID_NATS_NAME:-nats-b}"
  WORKER_ID="${ANDROID_WORKER_ID:-speed-1}"
  WORKER_IDS="${ANDROID_WORKER_IDS:-speed-0,speed-1}"
  WORKER_USER="${ANDROID_NATS_USER:-${SPEED_NATS_WORKER1_USER:-}}"
  WORKER_PASS="${ANDROID_NATS_PASSWORD:-${SPEED_NATS_WORKER1_PASSWORD:-}}"
  PC_REPORT_URL="${PC_REPORT_URL:-http://${PC_A_IP:-}:9091/event}"
}

report_pc() {
  local event_name="$1"
  local level="$2"
  local msg="$3"
  [ -n "${PC_REPORT_URL:-}" ] || return 0
  if command -v curl >/dev/null 2>&1; then
    local esc
    esc="$(printf '%s' "$msg" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr '\n\r\t' '   ')"
    curl -fsS --max-time 2 -X POST -H "Content-Type: application/json" \
      -d "{\"node\":\"${NODE_ID}\",\"event\":\"${event_name}\",\"level\":\"${level}\",\"message\":\"${esc}\"}" \
      "$PC_REPORT_URL" >/dev/null 2>&1 || true
    return 0
  fi
  local py_bin="${VENV_PY}"
  [ -x "$py_bin" ] || py_bin="$(command -v python3 || true)"
  [ -n "$py_bin" ] || return 0
  "$py_bin" - "$PC_REPORT_URL" "$NODE_ID" "$event_name" "$level" "$msg" <<'PY' >/dev/null 2>&1 || true
import json, sys, urllib.request
url, node, ev, lvl, msg = sys.argv[1:6]
data = json.dumps({"node": node, "event": ev, "level": lvl, "message": msg}).encode("utf-8")
req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
urllib.request.urlopen(req, timeout=2.0).read()
PY
}

is_running() {
  local name="$1"
  local pidfile="$RUN_DIR/$name.pid"
  if [ -f "$pidfile" ]; then
    local pid
    pid="$(cat "$pidfile" 2>/dev/null || true)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

tcp_probe() {
  local host="$1"
  local port="$2"
  local label="$3"
  local py_bin="${VENV_PY}"
  if [ ! -x "$py_bin" ]; then
    py_bin="$(command -v python3 || true)"
  fi
  if [ -z "$py_bin" ]; then
    echo "  [SKIP] $label ($host:$port) — khong tim thay python3"
    return 0
  fi
  if "$py_bin" - "$host" "$port" <<'PY' 2>/dev/null
import socket, sys
h, p = sys.argv[1], int(sys.argv[2])
with socket.create_connection((h, p), timeout=2.0):
    pass
PY
  then
    echo "  [OK]   $label -> $host:$port"
    return 0
  else
    echo "  [FAIL] $label -> $host:$port (bi chan Firewall / sai IP / PC chua bat)"
    return 1
  fi
}

detect_local_ip() {
  local target_host="${1:-8.8.8.8}"
  local target_port="${2:-80}"
  local py_bin="${VENV_PY}"
  [ -x "$py_bin" ] || py_bin="$(command -v python3 || true)"
  if [ -n "$py_bin" ]; then
    "$py_bin" - "$target_host" "$target_port" <<'PY' 2>/dev/null || true
import socket, sys
h, p = sys.argv[1], int(sys.argv[2])
for probe in ((h, p), ("8.8.8.8", 80)):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(probe)
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            print(ip)
            sys.exit(0)
    except Exception:
        pass
print("khong_xac_dinh")
PY
  else
    echo "khong_xac_dinh"
  fi
}

run_internal_nats() {
  load_env
  export PATH="$HOME/.local/bin:$PATH"
  if ! command -v nats-server >/dev/null 2>&1; then
    echo "[ERR] Chua co nats-server. Chay android_init.sh truoc." >&2
    exit 1
  fi

  local store_dir="$EXP_DIR/data_${NATS_NAME//-/_}"
  mkdir -p "$store_dir"

  # Render common.conf rieng cho Android voi store_dir tro toi local dir;
  # khong truyen them -sd de tranh loi Duplicate 'store_dir'.
  if [ -L "$EXP_DIR/nats/common.conf" ]; then
    rm -f "$EXP_DIR/nats/common.conf"
  fi
  sed "s|/data/jetstream|$store_dir|g" "$REPO_ROOT/infra/speed/nats/common.conf" > "$EXP_DIR/nats/common.conf"

  export NATS_SERVER_NAME="$NATS_NAME"
  export NATS_CLIENT_ADVERTISE="${ANDROID_IP:?set in .env}:4222"
  export NATS_CLUSTER_ADVERTISE="${ANDROID_IP:?set in .env}:6222"
  export SPEED_NATS_ROUTE_PEER1="nats-route://${SPEED_NATS_ROUTE_USER:?}:${SPEED_NATS_ROUTE_PASSWORD:?}@${PC_A_IP:?}:6222"
  export SPEED_NATS_ROUTE_PEER2="nats-route://${SPEED_NATS_ROUTE_USER:?}:${SPEED_NATS_ROUTE_PASSWORD:?}@${PC_B_IP:?}:${NATS_C_ROUTE_PORT:-6222}"

  echo "============================================================"
  echo "[Android $NATS_NAME] Starting JetStream broker"
  echo "  server_name       : $NATS_SERVER_NAME"
  echo "  client_advertise  : $NATS_CLIENT_ADVERTISE (client port 4222)"
  echo "  cluster_advertise : $NATS_CLUSTER_ADVERTISE (route port 6222)"
  echo "  route peer 1 (A)  : ${PC_A_IP}:6222 (user=${SPEED_NATS_ROUTE_USER})"
  echo "  route peer 2 (C)  : ${PC_B_IP}:${NATS_C_ROUTE_PORT:-6222} (user=${SPEED_NATS_ROUTE_USER})"
  echo "  http monitor      : http://127.0.0.1:8222 (/routez, /jsz)"
  echo "  store_dir         : $store_dir"
  echo "  debug mode        : NATS_DEBUG=${NATS_DEBUG:-0} (dat NATS_DEBUG=1 de bat -DV)"
  echo "============================================================"

  if [ "${NATS_DEBUG:-0}" = "1" ]; then
    exec nats-server -c "$EXP_DIR/nats/node.conf" -DV
  else
    exec nats-server -c "$EXP_DIR/nats/node.conf"
  fi
}

run_internal_worker() {
  load_env
  if [ ! -x "$VENV_PY" ]; then
    echo "[ERR] Thieu $VENV_PY. Chay android_init.sh truoc." >&2
    exit 1
  fi
  if [ -z "$WORKER_USER" ] || [ -z "$WORKER_PASS" ]; then
    echo "[ERR] Thieu thong tin user/password cho worker $WORKER_ID trong .env." >&2
    exit 1
  fi

  export PYTHONPATH="$REPO_ROOT"
  export PYTHONUNBUFFERED=1
  export PYTHONUTF8=1
  export SPEED_LAYER_MODE="external"
  export SPEED_VIEW_BACKEND="nats"
  export SPEED_NATS_URLS="${SPEED_NATS_URLS:?set in .env}"
  export SPEED_WORKER_ID="$WORKER_ID"
  export SPEED_WORKER_IDS="$WORKER_IDS"
  export SPEED_NATS_USER="$WORKER_USER"
  export SPEED_NATS_PASSWORD="$WORKER_PASS"
  export SERVING_DB_PATH="$REPO_ROOT/data/serving_bus_system.db"

  echo "============================================================"
  echo "[Android $WORKER_ID] Starting Speed Layer worker"
  echo "  node_id           : $NODE_ID"
  echo "  worker_id         : $SPEED_WORKER_ID (cluster=$SPEED_WORKER_IDS)"
  echo "  backend           : $SPEED_VIEW_BACKEND (mode=$SPEED_LAYER_MODE)"
  echo "  nats_urls         : $SPEED_NATS_URLS"
  echo "  nats_user         : $SPEED_NATS_USER"
  echo "  serving_db        : $SERVING_DB_PATH"
  echo "  android_ip (.env) : ${ANDROID_IP:-unset}"
  echo "  debug mode        : SPEED_DEBUG=${SPEED_DEBUG:-0} (dat SPEED_DEBUG=1 de bat log DEBUG)"
  echo "============================================================"

  cd "$REPO_ROOT"
  if [ "${SPEED_DEBUG:-0}" = "1" ]; then
    exec "$VENV_PY" -c "import logging; logging.basicConfig(level=logging.DEBUG, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'); from modules.eta.serving.speed_worker import main; import sys; sys.argv=['speed_worker', '--interval', '45']; main()"
  else
    exec "$VENV_PY" -m modules.eta.serving.speed_worker --interval 45
  fi
}

cmd_info() {
  load_env
  local dev_ip
  dev_ip="$(detect_local_ip "${PC_A_IP:-8.8.8.8}" 4222)"
  echo "=== THONG SO KET NOI ANDROID (khong in mat khau) ==="
  echo "  Node / Broker / Worker: $NODE_ID / $NATS_NAME / $WORKER_ID (cluster=$WORKER_IDS)"
  echo "  IP LAN thuc te (→PC)  : $dev_ip"
  echo "  ANDROID_IP (.env)     : ${ANDROID_IP:-unset}"
  echo "  PC_A_IP (.env)        : ${PC_A_IP:-unset} (nats-a:4222, route:6222)"
  echo "  PC_B_IP (.env)        : ${PC_B_IP:-unset} (nats-c:${NATS_C_CLIENT_PORT:-4223}, route:${NATS_C_ROUTE_PORT:-6223}, serving:8000)"
  echo "  SPEED_NATS_URLS       : ${SPEED_NATS_URLS:-unset}"
  echo "  NATS broker user      : route=${SPEED_NATS_ROUTE_USER:-unset}"
  echo "  Speed worker user     : worker_id=$WORKER_ID user=$WORKER_USER"
  echo "  PC feedback URL       : $PC_REPORT_URL"
  echo "  URL Serving (/health) : http://${PC_B_IP:-<PC_B_IP>}:8000/api/health"
  echo "  URL NATS local monitor: http://127.0.0.1:8222/routez , /jsz"
  echo "  Thu muc log           : $LOG_DIR"
  if [ "$dev_ip" != "khong_xac_dinh" ] && [ "$dev_ip" != "${ANDROID_IP:-}" ]; then
    echo "  [CANH BAO] IP LAN ($dev_ip) KHAC ANDROID_IP (${ANDROID_IP:-unset}) trong .env!"
  fi
}

cmd_debug() {
  load_env
  cmd_info
  echo ""
  echo "=== [1/4] KIEM TRA KET NOI TCP TOI CAC CONG ==="
  local fail=0
  tcp_probe "${PC_A_IP}" 4222 "PC-A nats-a client" || fail=1
  tcp_probe "${PC_A_IP}" 6222 "PC-A nats-a route " || fail=1
  tcp_probe "${PC_B_IP}" "${NATS_C_CLIENT_PORT:-4223}" "PC-B nats-c client" || fail=1
  tcp_probe "${PC_B_IP}" "${NATS_C_ROUTE_PORT:-6223}" "PC-B nats-c route " || fail=1
  tcp_probe "${PC_B_IP}" 8000 "PC-B Serving HTTP " || fail=1
  tcp_probe "127.0.0.1" 4222 "Android $NATS_NAME" || true

  echo ""
  echo "=== [2/4] TRANG THAI CLUSTER NATS TREN ANDROID (127.0.0.1:8222) ==="
  local py_bin="${VENV_PY}"
  [ -x "$py_bin" ] || py_bin="$(command -v python3 || true)"
  if [ -n "$py_bin" ]; then
    "$py_bin" - <<'PY' 2>/dev/null || echo "  [OFF] Khong doc duoc http://127.0.0.1:8222 (nats chua chay)"
import json, urllib.request
r = json.loads(urllib.request.urlopen("http://127.0.0.1:8222/routez", timeout=2.0).read())
j = json.loads(urllib.request.urlopen("http://127.0.0.1:8222/jsz", timeout=2.0).read())
peers = sorted({x.get("remote_name") or x.get("ip") for x in r.get("routes", [])})
meta = j.get("meta_cluster") or {}
print(f"  server_name={r.get('server_name')} num_routes={r.get('num_routes')} peers={peers}")
print(f"  jetstream meta_cluster={meta.get('name')} leader={meta.get('leader')} cluster_size={meta.get('cluster_size')} streams={j.get('streams')}")
PY
  fi

  echo ""
  echo "=== [3/4] KIEM TRA SERVING /api/health (${PC_B_IP}:8000) ==="
  if [ -n "$py_bin" ]; then
    "$py_bin" - "${PC_B_IP}" <<'PY' 2>/dev/null || echo "  [FAIL] Khong doc duoc http://${PC_B_IP}:8000/api/health"
import json, sys, urllib.request
ip = sys.argv[1]
h = json.loads(urllib.request.urlopen(f"http://{ip}:8000/api/health", timeout=3.0).read())
p = h.get("poller") or {}
print(f"  serving status={h.get('status')} model_available={h.get('model_available')} backend={(p.get('backend_status') or {}).get('state')}")
for wid, info in sorted((p.get("workers") or {}).items()):
    print(f"  worker {wid}: live={info.get('live')} status={info.get('status')} cycle={info.get('cycle_count')} busmap_ok={(info.get('counts') or {}).get('busmap_ok')}")
PY
  fi

  echo ""
  echo "=== [4/4] LOG LOI / CANH BAO GAN DAY ==="
  for name in "$NATS_NAME" "$WORKER_ID"; do
    local lf="$LOG_DIR/$name.log"
    echo "--- $lf ---"
    if [ -f "$lf" ]; then
      grep -iE "err|warn|fail|violation|timeout|refused|chua ket noi|loi|cycle #" "$lf" | tail -n 12 || echo "  (chua co dong loi/cycle)"
    else
      echo "  (chua co file log)"
    fi
  done

  if [ "$fail" -ne 0 ]; then
    report_pc "debug" "WARN" "TCP probe failed to PC (fail=$fail)"
    echo ""
    echo "[GOI Y SUA LOI KET NOI]"
    echo "  1) Kiem tra PC da chay: .\experiments\speed_lan_arm64\pc_run.ps1 status"
    echo "  2) Kiem tra Windows Firewall da mo cong 4222,6222,4223,6223,8000,9090,9091."
    echo "  3) Kiem tra Wi-Fi co bat AP/Client Isolation khong."
  else
    report_pc "debug" "INFO" "TCP probe OK to all PC ports"
  fi
}

cmd_preflight() {
  load_env
  cmd_info
  local lan_ip pfail=0
  lan_ip="$(detect_local_ip "${PC_A_IP:-8.8.8.8}" 4222)"
  echo ""
  echo "=== [Preflight] Kiem tra nhanh ket noi PC truoc khi chay ==="
  tcp_probe "${PC_A_IP}" 4222 "PC-A nats-a client" || pfail=1
  tcp_probe "${PC_A_IP}" 6222 "PC-A nats-a route " || pfail=1
  tcp_probe "${PC_B_IP}" "${NATS_C_ROUTE_PORT:-6223}" "PC-B nats-c route " || pfail=1
  report_pc "preflight" "INFO" "lan_ip=${lan_ip} env_ip=${ANDROID_IP:-unset} tcp_fail=${pfail}"
}

cmd_start() {
  load_env
  cmd_info
  local lan_ip
  lan_ip="$(detect_local_ip "${PC_A_IP:-8.8.8.8}" 4222)"
  echo ""
  echo "=== [Preflight] Kiem tra nhanh ket noi PC truoc khi chay ==="
  local pfail=0
  tcp_probe "${PC_A_IP}" 4222 "PC-A nats-a client" || pfail=1
  tcp_probe "${PC_A_IP}" 6222 "PC-A nats-a route " || pfail=1
  tcp_probe "${PC_B_IP}" "${NATS_C_ROUTE_PORT:-6223}" "PC-B nats-c route " || pfail=1
  report_pc "preflight" "INFO" "lan_ip=${lan_ip} env_ip=${ANDROID_IP:-unset} tcp_fail=${pfail}"

  if is_running "$NATS_NAME"; then
    echo "[SKIP] $NATS_NAME dang chay (PID $(cat "$RUN_DIR/$NATS_NAME.pid"))"
  else
    echo "[START] $NATS_NAME -> log: $LOG_DIR/$NATS_NAME.log"
    nohup bash "$SCRIPT_PATH" _nats </dev/null >"$LOG_DIR/$NATS_NAME.log" 2>&1 &
    echo $! >"$RUN_DIR/$NATS_NAME.pid"
  fi

  sleep 2
  if ! is_running "$NATS_NAME"; then
    local tail_err
    tail_err="$(tail -n 10 "$LOG_DIR/$NATS_NAME.log" 2>/dev/null | tr '\n' '|' || true)"
    report_pc "nats" "ERR" "$NATS_NAME exited early: $tail_err"
    echo "[ERR] $NATS_NAME da thoat som! 20 dong log cuoi:" >&2
    tail -n 20 "$LOG_DIR/$NATS_NAME.log" >&2 || true
    exit 1
  fi
  report_pc "nats" "INFO" "$NATS_NAME up (PID $(cat "$RUN_DIR/$NATS_NAME.pid"))"

  if is_running "$WORKER_ID"; then
    echo "[SKIP] $WORKER_ID dang chay (PID $(cat "$RUN_DIR/$WORKER_ID.pid"))"
  else
    echo "[START] $WORKER_ID -> log: $LOG_DIR/$WORKER_ID.log"
    nohup bash "$SCRIPT_PATH" _worker </dev/null >"$LOG_DIR/$WORKER_ID.log" 2>&1 &
    echo $! >"$RUN_DIR/$WORKER_ID.pid"
  fi

  sleep 2
  if ! is_running "$WORKER_ID"; then
    local tail_werr
    tail_werr="$(tail -n 10 "$LOG_DIR/$WORKER_ID.log" 2>/dev/null | tr '\n' '|' || true)"
    report_pc "worker" "ERR" "$WORKER_ID exited early: $tail_werr"
    echo "[ERR] $WORKER_ID da thoat som! 25 dong log cuoi:" >&2
    tail -n 25 "$LOG_DIR/$WORKER_ID.log" >&2 || true
    exit 1
  fi
  report_pc "ready" "OK" "$NATS_NAME & $WORKER_ID running (cluster=$WORKER_IDS)"

  echo ""
  echo "[OK] Ca hai tien trinh dang chay."
  echo "  Xem log truc tiep : speed logs all"
  echo "  Chan doan ket noi : speed debug"
  echo "  Dung tat ca       : speed stop"
}

stop_one() {
  local name="$1"
  local pidfile="$RUN_DIR/$name.pid"
  if ! [ -f "$pidfile" ]; then
    echo "[STOP] $name: khong co PID file"
    return 0
  fi
  local pid
  pid="$(cat "$pidfile" 2>/dev/null || true)"
  if [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; then
    rm -f "$pidfile"
    echo "[STOP] $name: da dung tu truoc"
    return 0
  fi
  echo "[STOP] Dang gui SIGTERM toi $name (PID $pid)..."
  kill -TERM "$pid" 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$pidfile"
      echo "[STOP] $name: da dung sach"
      return 0
    fi
    sleep 0.5
  done
  echo "[STOP] $name van song sau 5s -> gui SIGKILL"
  kill -KILL "$pid" 2>/dev/null || true
  rm -f "$pidfile"
}

cmd_stop() {
  load_env
  stop_one "$WORKER_ID"
  stop_one "$NATS_NAME"
  report_pc "stop" "INFO" "Stopped $WORKER_ID and $NATS_NAME"
}

cmd_status() {
  load_env
  local st=""
  for name in "$NATS_NAME" "$WORKER_ID"; do
    if is_running "$name"; then
      local pid
      pid="$(cat "$RUN_DIR/$name.pid")"
      echo "[UP]   $name (PID $pid)"
      st="${st}${name}=UP(${pid}) "
    else
      echo "[DOWN] $name"
      st="${st}${name}=DOWN "
    fi
  done
  report_pc "status" "INFO" "$st"
  echo ""
  echo "--- 5 dong log cuoi $NATS_NAME ---"
  tail -n 5 "$LOG_DIR/$NATS_NAME.log" 2>/dev/null || echo "(chua co log)"
  echo "--- 5 dong log cuoi $WORKER_ID ---"
  tail -n 5 "$LOG_DIR/$WORKER_ID.log" 2>/dev/null || echo "(chua co log)"
}

cmd_logs() {
  load_env
  local target="${1:-all}"
  case "$target" in
    nats)  tail -n 40 -f "$LOG_DIR/$NATS_NAME.log" ;;
    speed) tail -n 40 -f "$LOG_DIR/$WORKER_ID.log" ;;
    all)   tail -n 30 -f "$LOG_DIR/$NATS_NAME.log" "$LOG_DIR/$WORKER_ID.log" ;;
    *)     echo "Dung: speed logs [nats|speed|all]" >&2; exit 2 ;;
  esac
}

case "${1:-}" in
  _nats)      run_internal_nats ;;
  _worker)    run_internal_worker ;;
  _preflight) cmd_preflight ;;
  _report)    load_env; report_pc "${2:-info}" "${3:-INFO}" "${4:-}" ;;
  start)      cmd_start ;;
  stop)    cmd_stop ;;
  restart) cmd_stop; sleep 1; cmd_start ;;
  status)  cmd_status ;;
  logs)    cmd_logs "${2:-all}" ;;
  debug)   cmd_debug ;;
  info)    cmd_info ;;
  *)
    echo "Cach dung: speed <start|stop|restart|status|logs [nats|speed|all]|debug|info>"
    exit 2
    ;;
esac

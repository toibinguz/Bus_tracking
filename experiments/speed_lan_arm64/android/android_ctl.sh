#!/usr/bin/env bash
# Dieu khien nhanh va chan doan ket noi cho nats-b + speed-1 tren Android (proot-distro Ubuntu).
# Cach dung:
#   bash experiments/speed_lan_arm64/android/android_ctl.sh <start|stop|restart|status|logs|debug|info>
#   Tuy chon debug log chi tiet khi start: NATS_DEBUG=1 SPEED_DEBUG=1 bash ... start
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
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

detect_local_ips() {
  local py_bin="${VENV_PY}"
  [ -x "$py_bin" ] || py_bin="$(command -v python3 || true)"
  if [ -n "$py_bin" ]; then
    "$py_bin" - <<'PY' 2>/dev/null || true
import os, socket
ips = set()
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))
    ips.add(s.getsockname()[0])
    s.close()
except Exception:
    pass
print(" ".join(sorted(ips)) if ips else "khong_xac_dinh")
PY
  else
    echo "khong_xac_dinh"
  fi
}

cmd_info() {
  load_env
  local dev_ip
  dev_ip="$(detect_local_ips)"
  echo "=== THONG SO KET NOI ANDROID (khong in mat khau) ==="
  echo "  IP thuc te cua may   : $dev_ip"
  echo "  ANDROID_IP (.env)     : ${ANDROID_IP:-unset}"
  echo "  PC_A_IP (.env)        : ${PC_A_IP:-unset} (nats-a:4222, route:6222)"
  echo "  PC_B_IP (.env)        : ${PC_B_IP:-unset} (nats-c:${NATS_C_CLIENT_PORT:-4223}, route:${NATS_C_ROUTE_PORT:-6223}, serving:8000)"
  echo "  SPEED_NATS_URLS       : ${SPEED_NATS_URLS:-unset}"
  echo "  NATS broker user      : route=${SPEED_NATS_ROUTE_USER:-unset}"
  echo "  Speed worker user     : worker_id=speed-1 user=${SPEED_NATS_WORKER1_USER:-unset}"
  echo "  URL Serving (/health) : http://${PC_B_IP:-<PC_B_IP>}:8000/api/health"
  echo "  URL NATS local monitor: http://127.0.0.1:8222/routez , /jsz"
  echo "  Thu muc log           : $LOG_DIR"
  if [ "$dev_ip" != "khong_xac_dinh" ] && [ "$dev_ip" != "${ANDROID_IP:-}" ]; then
    echo "  [CANH BAO] IP may ($dev_ip) KHAC ANDROID_IP (${ANDROID_IP:-unset}) trong .env! Can cap nhat .env ca 2 may."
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
  tcp_probe "127.0.0.1" 4222 "Android nats-b    " || true

  echo ""
  echo "=== [2/4] TRANG THAI CLUSTER NATS TREN ANDROID (127.0.0.1:8222) ==="
  local py_bin="${VENV_PY}"
  [ -x "$py_bin" ] || py_bin="$(command -v python3 || true)"
  if [ -n "$py_bin" ]; then
    "$py_bin" - <<'PY' 2>/dev/null || echo "  [OFF] Khong doc duoc http://127.0.0.1:8222 (nats-b chua chay)"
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
print(f"  serving status={h.get('status')} model_available={h.get('model_available')} backend={p.get('backend_status')}")
for wid, info in sorted((p.get("workers") or {}).items()):
    print(f"  worker {wid}: live={info.get('live')} status={info.get('status')} cycle={info.get('cycle_count')} busmap_ok={(info.get('counts') or {}).get('busmap_ok')}")
PY
  fi

  echo ""
  echo "=== [4/4] LOG LOI / CANH BAO GAN DAY ==="
  for name in nats-b speed-1; do
    local lf="$LOG_DIR/$name.log"
    echo "--- $lf ---"
    if [ -f "$lf" ]; then
      grep -iE "err|warn|fail|violation|timeout|refused|chua ket noi|loi|cycle #" "$lf" | tail -n 12 || echo "  (chua co dong loi/cycle)"
    else
      echo "  (chua co file log)"
    fi
  done

  if [ "$fail" -ne 0 ]; then
    echo ""
    echo "[GOI Y SUA LOI KET NOI]"
    echo "  1) Kiem tra PC da chay: docker compose --env-file experiments/speed_lan_arm64/.env -f experiments/speed_lan_arm64/compose.pc-solo.yml ps"
    echo "  2) Kiem tra Windows Firewall da mo cong 4222,6222,4223,6223,8000 va mang Wi-Fi tren Windows dat la Private."
    echo "  3) Kiem tra Wi-Fi co bat AP/Client Isolation khong (neu co, dung Wi-Fi nha hoac bat Hotspot tu Android)."
  fi
}

cmd_start() {
  load_env
  cmd_info
  echo ""
  echo "=== [Preflight] Kiem tra nhanh ket noi PC truoc khi chay ==="
  tcp_probe "${PC_A_IP}" 4222 "PC-A nats-a client" || true
  tcp_probe "${PC_A_IP}" 6222 "PC-A nats-a route " || true
  tcp_probe "${PC_B_IP}" "${NATS_C_ROUTE_PORT:-6223}" "PC-B nats-c route " || true

  if is_running "nats-b"; then
    echo "[SKIP] nats-b dang chay (PID $(cat "$RUN_DIR/nats-b.pid"))"
  else
    echo "[START] nats-b -> log: $LOG_DIR/nats-b.log"
    nohup bash "$SCRIPT_DIR/run_android_nats_b.sh" </dev/null >"$LOG_DIR/nats-b.log" 2>&1 &
    echo $! >"$RUN_DIR/nats-b.pid"
  fi

  sleep 2
  if ! is_running "nats-b"; then
    echo "[ERR] nats-b da thoat som! 20 dong log cuoi:" >&2
    tail -n 20 "$LOG_DIR/nats-b.log" >&2 || true
    exit 1
  fi

  if is_running "speed-1"; then
    echo "[SKIP] speed-1 dang chay (PID $(cat "$RUN_DIR/speed-1.pid"))"
  else
    echo "[START] speed-1 -> log: $LOG_DIR/speed-1.log"
    nohup bash "$SCRIPT_DIR/run_android_speed1.sh" </dev/null >"$LOG_DIR/speed-1.log" 2>&1 &
    echo $! >"$RUN_DIR/speed-1.pid"
  fi

  sleep 2
  if ! is_running "speed-1"; then
    echo "[ERR] speed-1 da thoat som! 25 dong log cuoi:" >&2
    tail -n 25 "$LOG_DIR/speed-1.log" >&2 || true
    exit 1
  fi

  echo ""
  echo "[OK] Ca hai tien trinh dang chay."
  echo "  Xem log truc tiep : bash experiments/speed_lan_arm64/android/android_ctl.sh logs all"
  echo "  Chan doan ket noi : bash experiments/speed_lan_arm64/android/android_ctl.sh debug"
  echo "  Dung tat ca       : bash experiments/speed_lan_arm64/android/android_ctl.sh stop"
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
  stop_one "speed-1"
  stop_one "nats-b"
}

cmd_status() {
  for name in nats-b speed-1; do
    if is_running "$name"; then
      echo "[UP]   $name (PID $(cat "$RUN_DIR/$name.pid"))"
    else
      echo "[DOWN] $name"
    fi
  done
  echo ""
  echo "--- 5 dong log cuoi nats-b ---"
  tail -n 5 "$LOG_DIR/nats-b.log" 2>/dev/null || echo "(chua co log)"
  echo "--- 5 dong log cuoi speed-1 ---"
  tail -n 5 "$LOG_DIR/speed-1.log" 2>/dev/null || echo "(chua co log)"
}

cmd_logs() {
  local target="${1:-all}"
  case "$target" in
    nats)  tail -n 40 -f "$LOG_DIR/nats-b.log" ;;
    speed) tail -n 40 -f "$LOG_DIR/speed-1.log" ;;
    all)   tail -n 30 -f "$LOG_DIR/nats-b.log" "$LOG_DIR/speed-1.log" ;;
    *)     echo "Dung: $0 logs [nats|speed|all]" >&2; exit 2 ;;
  esac
}

case "${1:-}" in
  start)   cmd_start ;;
  stop)    cmd_stop ;;
  restart) cmd_stop; sleep 1; cmd_start ;;
  status)  cmd_status ;;
  logs)    cmd_logs "${2:-all}" ;;
  debug)   cmd_debug ;;
  info)    cmd_info ;;
  *)
    echo "Cach dung: bash $0 <start|stop|restart|status|logs [nats|speed|all]|debug|info>"
    exit 2
    ;;
esac

#!/data/data/com.termux/files/usr/bin/bash
# Khoi tao toan bo moi truong Android (Termux + proot Ubuntu ARM64 + nats-server + .venv-android + shortcut `speed`).
# Gui phan hoi tien trinh truc tiep ve PC qua HTTP POST /report (best-effort, khong chan neu PC tat).
set -euo pipefail

PC_BOOTSTRAP_URL="__PC_BOOTSTRAP_URL__"
TARGET_IN_UBUNTU="/root/Bus_tracking"
NODE_ID="${ANDROID_NODE_ID:-android-1}"

report_pc() {
  local stage="$1"
  local level="$2"
  local msg="$3"
  local esc
  esc="$(printf '%s' "$msg" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr '\n\r\t' '   ')"
  curl -fsS --max-time 2 -X POST -H "Content-Type: application/json" \
    -d "{\"node\":\"${NODE_ID}\",\"stage\":\"${stage}\",\"level\":\"${level}\",\"message\":\"${esc}\"}" \
    "${PC_BOOTSTRAP_URL}/report" >/dev/null 2>&1 || true
}

trap 'rc=$?; report_pc "error" "ERR" "Init failed at line ${LINENO} (exit=${rc})"' ERR

echo "=== [1/5] Bat wake-lock & cai goi Termux (proot-distro, curl) ==="
termux-wake-lock || true
pkg update -y
pkg upgrade -y -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold"
pkg install -y proot-distro curl
report_pc "termux" "INFO" "Termux packages ready (proot-distro, curl)"

echo "=== [2/5] Cai Ubuntu ARM64 trong proot-distro ==="
if ! proot-distro login ubuntu -- true >/dev/null 2>&1; then
  proot-distro install ubuntu
fi
report_pc "ubuntu" "INFO" "Ubuntu ARM64 ready"

echo "=== [3/5] Tai bundle tu PC & giai nen trong Ubuntu ($TARGET_IN_UBUNTU) ==="
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
curl -fSL "${PC_BOOTSTRAP_URL}/android_bundle.zip" -o "$TMP_DIR/android_bundle.zip"

proot-distro login ubuntu --bind "$TMP_DIR:/mnt/bundle" -- bash -euo pipefail -c '
  TARGET="$1"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y --no-install-recommends unzip
  mkdir -p "$TARGET"
  unzip -o -q /mnt/bundle/android_bundle.zip -d "$TARGET"
  find "$TARGET/experiments/speed_lan_arm64" "$TARGET/infra/speed/nats" -type f \( -name "*.sh" -o -name "*.conf" -o -name ".env" -o -name "env.example" \) -exec sed -i -e "1s/^\xef\xbb\xbf//" -e "s/\r$//" {} +
  chmod +x "$TARGET/experiments/speed_lan_arm64/android_init.sh" "$TARGET/experiments/speed_lan_arm64/android_run.sh"
  test -f "$TARGET/experiments/speed_lan_arm64/android_run.sh"
' _ "$TARGET_IN_UBUNTU"
report_pc "bundle" "INFO" "Bundle unpacked and normalized inside Ubuntu"

echo "=== [4/5] Cai nats-server v2.11.0 (linux-arm64) & .venv-android ==="
proot-distro login ubuntu -- bash -euo pipefail -c '
  TARGET="$1"
  NATS_VERSION="v2.11.0"
  BIN_DIR="$HOME/.local/bin"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y --no-install-recommends python3 python3-venv python3-pip libgomp1 curl ca-certificates tar gzip

  mkdir -p "$BIN_DIR"
  if [ ! -x "$BIN_DIR/nats-server" ] || ! "$BIN_DIR/nats-server" --version 2>&1 | grep -q "2.11.0"; then
    TMP_TAR="$(mktemp /tmp/nats-server.XXXXXX)"
    curl -fsSL "https://github.com/nats-io/nats-server/releases/download/${NATS_VERSION}/nats-server-${NATS_VERSION}-linux-arm64.tar.gz" -o "$TMP_TAR"
    tar -xzf "$TMP_TAR" -C /tmp
    install -m 0755 "/tmp/nats-server-${NATS_VERSION}-linux-arm64/nats-server" "$BIN_DIR/nats-server"
    rm -rf "$TMP_TAR" "/tmp/nats-server-${NATS_VERSION}-linux-arm64"
  fi
  "$BIN_DIR/nats-server" --version

  if [ ! -x "$TARGET/.venv-android/bin/pip" ]; then
    rm -rf "$TARGET/.venv-android"
    python3 -m venv "$TARGET/.venv-android"
  fi
  "$TARGET/.venv-android/bin/pip" install --upgrade pip
  "$TARGET/.venv-android/bin/pip" install --prefer-binary -r "$TARGET/requirements-speed-runtime.txt"

  for rel in "data/serving_bus_system.db" "data/metadata" "data/ground_truth"; do
    test -e "$TARGET/$rel"
  done
  if [ ! -f "$TARGET/experiments/speed_lan_arm64/.env" ]; then
    cp "$TARGET/experiments/speed_lan_arm64/env.example" "$TARGET/experiments/speed_lan_arm64/.env"
  fi
' _ "$TARGET_IN_UBUNTU"
report_pc "setup" "INFO" "Ubuntu nats-server v2.11.0 + .venv-android ready"

echo "=== [5/5] Tao lenh tat 'speed' trong Termux (giu proot song lau dai) ==="
cat >"$PREFIX/bin/speed" <<'EOF'
#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

STATE_DIR="$HOME/.speed_lan_arm64"
PID_DIR="$STATE_DIR/pids"
RUN_SH="/root/Bus_tracking/experiments/speed_lan_arm64/android_run.sh"
BIND_ARG="$STATE_DIR:/root/Bus_tracking/experiments/speed_lan_arm64/logs"

mkdir -p "$STATE_DIR" "$PID_DIR"

is_up() {
  local name="$1"
  local pf="$PID_DIR/$name.pid"
  if [ -f "$pf" ]; then
    local pid
    pid="$(cat "$pf" 2>/dev/null || true)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

report_host() {
  proot-distro login ubuntu --bind "$BIND_ARG" -- bash "$RUN_SH" _report "$1" "$2" "$3" >/dev/null 2>&1 || true
}

stop_proc() {
  local name="$1"
  local pf="$PID_DIR/$name.pid"
  if ! [ -f "$pf" ]; then
    echo "[STOP] $name: khong co PID file"
    return 0
  fi
  local pid
  pid="$(cat "$pf" 2>/dev/null || true)"
  if [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; then
    rm -f "$pf"
    echo "[STOP] $name: da dung tu truoc"
    return 0
  fi
  echo "[STOP] Dang dung $name (host PID $pid)..."
  pkill -TERM -P "$pid" 2>/dev/null || true
  kill -TERM "$pid" 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$pf"
      echo "[STOP] $name: da dung sach"
      return 0
    fi
    sleep 0.5
  done
  pkill -KILL -P "$pid" 2>/dev/null || true
  kill -KILL "$pid" 2>/dev/null || true
  rm -f "$pf"
  echo "[STOP] $name: da buoc dung (SIGKILL)"
}

cmd_start() {
  proot-distro login ubuntu --bind "$BIND_ARG" -- bash "$RUN_SH" _preflight

  if is_up "nats-b"; then
    echo "[SKIP] nats-b dang chay (host PID $(cat "$PID_DIR/nats-b.pid"))"
  else
    echo "[START] nats-b -> log: $STATE_DIR/nats-b.log"
    nohup proot-distro login ubuntu --bind "$BIND_ARG" -- bash "$RUN_SH" _nats </dev/null >"$STATE_DIR/nats-b.log" 2>&1 &
    echo $! >"$PID_DIR/nats-b.pid"
  fi

  sleep 3
  if ! is_up "nats-b"; then
    local tail_err
    tail_err="$(tail -n 10 "$STATE_DIR/nats-b.log" 2>/dev/null | tr '\n' '|' || true)"
    report_host "nats" "ERR" "nats-b exited early: $tail_err"
    echo "[ERR] nats-b da thoat som! 20 dong log cuoi:" >&2
    tail -n 20 "$STATE_DIR/nats-b.log" >&2 || true
    exit 1
  fi
  report_host "nats" "INFO" "nats-b up (host PID $(cat "$PID_DIR/nats-b.pid"))"

  if is_up "speed-1"; then
    echo "[SKIP] speed-1 dang chay (host PID $(cat "$PID_DIR/speed-1.pid"))"
  else
    echo "[START] speed-1 -> log: $STATE_DIR/speed-1.log"
    nohup proot-distro login ubuntu --bind "$BIND_ARG" -- bash "$RUN_SH" _worker </dev/null >"$STATE_DIR/speed-1.log" 2>&1 &
    echo $! >"$PID_DIR/speed-1.pid"
  fi

  sleep 3
  if ! is_up "speed-1"; then
    local tail_werr
    tail_werr="$(tail -n 10 "$STATE_DIR/speed-1.log" 2>/dev/null | tr '\n' '|' || true)"
    report_host "worker" "ERR" "speed-1 exited early: $tail_werr"
    echo "[ERR] speed-1 da thoat som! 25 dong log cuoi:" >&2
    tail -n 25 "$STATE_DIR/speed-1.log" >&2 || true
    exit 1
  fi
  report_host "ready" "OK" "nats-b & speed-1 running persistently"

  echo ""
  echo "[OK] Ca hai tien trinh dang chay ben vung."
  echo "  Xem log truc tiep : speed logs all"
  echo "  Chan doan ket noi : speed debug"
  echo "  Dung tat ca       : speed stop"
}

cmd_stop() {
  stop_proc "speed-1"
  stop_proc "nats-b"
  report_host "stop" "INFO" "Stopped speed-1 and nats-b"
}

cmd_status() {
  local st=""
  for name in nats-b speed-1; do
    if is_up "$name"; then
      local pid
      pid="$(cat "$PID_DIR/$name.pid")"
      echo "[UP]   $name (host PID $pid)"
      st="${st}${name}=UP(${pid}) "
    else
      echo "[DOWN] $name"
      st="${st}${name}=DOWN "
    fi
  done
  report_host "status" "INFO" "$st"
  echo ""
  echo "--- 5 dong log cuoi nats-b ---"
  tail -n 5 "$STATE_DIR/nats-b.log" 2>/dev/null || echo "(chua co log)"
  echo "--- 5 dong log cuoi speed-1 ---"
  tail -n 5 "$STATE_DIR/speed-1.log" 2>/dev/null || echo "(chua co log)"
}

cmd_logs() {
  local target="${1:-all}"
  case "$target" in
    nats)  tail -n 40 -f "$STATE_DIR/nats-b.log" ;;
    speed) tail -n 40 -f "$STATE_DIR/speed-1.log" ;;
    all)   tail -n 30 -f "$STATE_DIR/nats-b.log" "$STATE_DIR/speed-1.log" ;;
    *)     echo "Dung: speed logs [nats|speed|all]" >&2; exit 2 ;;
  esac
}

case "${1:-}" in
  start)   cmd_start ;;
  stop)    cmd_stop ;;
  restart) cmd_stop; sleep 1; cmd_start ;;
  status)  cmd_status ;;
  logs)    cmd_logs "${2:-all}" ;;
  debug|info)
    exec proot-distro login ubuntu --bind "$BIND_ARG" -- bash "$RUN_SH" "$@"
    ;;
  *)
    echo "Cach dung: speed <start|stop|restart|status|logs [nats|speed|all]|debug|info>"
    exit 2
    ;;
esac
EOF
chmod +x "$PREFIX/bin/speed"
report_pc "done" "DONE" "Android init complete! Shortcut 'speed' ready."

cat <<'EOF'

============================================================
[HOAN TAT CAI DAT ANDROID]
Tu nay trong Termux, chi can go:
  speed start              # Bat nats-b + speed-1 va gui trang thai ve PC
  speed status             # Xem PID + 5 dong log cuoi
  speed logs all           # Xem log truc tiep
  speed debug              # Chan doan loi ket noi / cong / NATS / Serving
  speed stop               # Dung sach speed-1 va nats-b
============================================================
EOF

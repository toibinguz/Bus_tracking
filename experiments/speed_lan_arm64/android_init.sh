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

echo "=== [5/5] Tao lenh tat 'speed' trong Termux ==="
cat >"$PREFIX/bin/speed" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
exec proot-distro login ubuntu -- bash "$TARGET_IN_UBUNTU/experiments/speed_lan_arm64/android_run.sh" "\$@"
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

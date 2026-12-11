#!/data/data/com.termux/files/usr/bin/bash
# Bootstrap 1 lenh tren Termux (Android arm64-v8a).
# Tu dong: bat wake-lock -> cai proot-distro + Ubuntu -> tai bundle tu PC -> setup -> tao lenh `speed`.
set -euo pipefail

PC_BOOTSTRAP_URL="__PC_BOOTSTRAP_URL__"
TARGET_IN_UBUNTU="/root/Bus_tracking"
CTL_IN_UBUNTU="$TARGET_IN_UBUNTU/experiments/speed_lan_arm64/android/android_ctl.sh"

echo "=== [1/6] Bat wake-lock giu CPU hoat dong ==="
termux-wake-lock || true

echo "=== [2/6] Cap nhat Termux & cai proot-distro, curl ==="
pkg update -y
pkg upgrade -y -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold"
pkg install -y proot-distro curl

echo "=== [3/6] Cai Ubuntu ARM64 ==="
if ! proot-distro login ubuntu -- true >/dev/null 2>&1; then
  proot-distro install ubuntu
fi

echo "=== [4/6] Tai code, .env va artifact du lieu tu PC ==="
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
  chmod +x "$TARGET"/experiments/speed_lan_arm64/android/*.sh
  test -f "$TARGET/experiments/speed_lan_arm64/android/02_ubuntu_setup.sh"
' _ "$TARGET_IN_UBUNTU"

echo "=== [5/6] Cai dat nats-server ARM64 va Python runtime trong Ubuntu ==="
proot-distro login ubuntu -- bash "$TARGET_IN_UBUNTU/experiments/speed_lan_arm64/android/02_ubuntu_setup.sh"

echo "=== [6/6] Tao lenh tat 'speed' trong Termux ==="
cat >"$PREFIX/bin/speed" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
exec proot-distro login ubuntu -- bash "$CTL_IN_UBUNTU" "\$@"
EOF
chmod +x "$PREFIX/bin/speed"

cat <<'EOF'

============================================================
[HOAN TAT CAI DAT ANDROID]
Tu nay trong Termux, chi can go 1 tu `speed`:
  speed start              # Bat nats-b + speed-1 va kiem tra ket noi
  speed status             # Xem trang thai tien trinh va log cuoi
  speed logs all           # Xem log truc tiep
  speed debug              # Chan doan loi ket noi / cong / NATS / Serving
  speed stop               # Dung sach nats-b va speed-1
============================================================
EOF

#!/usr/bin/env bash
# Chay BEN TRONG Ubuntu (proot-distro login ubuntu) mot lan duy nhat.
# Don CRLF neu co, cai nats-server + .venv-android, kiem tra artifact data va tao .env mau.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$EXP_DIR/../.." && pwd)"

echo "=== [1/4] Don ky tu CRLF (neu copy tu Windows) ==="
sed -i -e '1s/^\xef\xbb\xbf//' -e 's/\r$//' "$SCRIPT_DIR"/*.sh "$EXP_DIR/.env" "$EXP_DIR/env.example" "$EXP_DIR/nats/node.conf" "$REPO_ROOT/infra/speed/nats/common.conf" 2>/dev/null || true
chmod +x "$SCRIPT_DIR"/*.sh

echo "=== [2/4] Cai nats-server arm64 va .venv-android ==="
bash "$SCRIPT_DIR/setup_android_ubuntu.sh"

echo "=== [3/4] Kiem tra 3 artifact du lieu bat buoc ==="
missing=0
for rel in "data/serving_bus_system.db" "data/metadata" "data/ground_truth"; do
  if [ ! -e "$REPO_ROOT/$rel" ]; then
    echo "  [THIEU] $REPO_ROOT/$rel"
    missing=1
  else
    echo "  [OK]    $REPO_ROOT/$rel"
  fi
done

echo "=== [4/4] Khoi tao .env neu chua co ==="
if [ ! -f "$EXP_DIR/.env" ]; then
  cp "$EXP_DIR/env.example" "$EXP_DIR/.env"
  echo "  Da tao $EXP_DIR/.env tu env.example. Hay sua IP LAN + mat khau truoc khi start."
else
  echo "  Da co $EXP_DIR/.env (giu nguyen)."
fi

if [ "$missing" -ne 0 ]; then
  echo ""
  echo "[CANH BAO] Chua du 3 artifact data/. Xem ANDROID_GUIDE.md Buoc 3 de copy tu PC sang." >&2
  exit 2
fi

echo ""
echo "[XONG SETUP UBUNTU] Dung lenh nhanh:"
echo "  bash experiments/speed_lan_arm64/android/android_ctl.sh start"
echo "  bash experiments/speed_lan_arm64/android/android_ctl.sh status"
echo "  bash experiments/speed_lan_arm64/android/android_ctl.sh debug"

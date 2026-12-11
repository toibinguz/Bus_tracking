#!/data/data/com.termux/files/usr/bin/bash
# Chay TRUC TIEP trong Termux (ngoai Ubuntu) mot lan duy nhat.
# Cong dung: bat wake-lock, cap nhat pkg, cai proot-distro + ubuntu + tmux + git.
set -euo pipefail

echo "=== [1/4] Bat wake-lock giu CPU khong ngu khi tat man hinh ==="
if command -v termux-wake-lock >/dev/null 2>&1; then
  termux-wake-lock || true
fi

echo "=== [2/4] Cap nhat Termux packages ==="
pkg update -y
pkg upgrade -y -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold"

echo "=== [3/4] Cai proot-distro, git, openssh, tmux, curl ==="
pkg install -y proot-distro git openssh tmux curl

echo "=== [4/4] Cai Ubuntu ARM64 (bo qua neu da co) ==="
if [ ! -d "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu" ]; then
  proot-distro install ubuntu
else
  echo "Ubuntu proot-distro da ton tai, bo qua buoc tai rootfs."
fi

cat <<'EOF'

[XONG PHAN TERMUX]
Buoc tiep theo:
  1) Dang nhap Ubuntu:   proot-distro login ubuntu
  2) Vao thu muc repo:   cd ~/Bus_tracking
  3) Chay setup Ubuntu:  bash experiments/speed_lan_arm64/android/02_ubuntu_setup.sh

Luu y: Nho tat Toi uu hoa pin (Battery Optimization -> Unrestricted) cho app Termux trong Cai dat Android.
EOF

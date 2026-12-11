#!/usr/bin/env bash
# One-time setup inside Termux proot-distro Ubuntu (arm64-v8a).
# Reuses requirements-speed-runtime.txt and pins nats-server v2.11.0 linux-arm64.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
NATS_VERSION="v2.11.0"
BIN_DIR="$HOME/.local/bin"

echo "[1/3] Installing system packages (python3, venv, libgomp1)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y --no-install-recommends python3 python3-venv python3-pip libgomp1 curl ca-certificates tar gzip

echo "[2/3] Installing nats-server ${NATS_VERSION} (linux-arm64)..."
mkdir -p "$BIN_DIR"
if [ ! -x "$BIN_DIR/nats-server" ] || ! "$BIN_DIR/nats-server" --version 2>&1 | grep -q "2.11.0"; then
  TMP_TAR="$(mktemp /tmp/nats-server.XXXXXX)"
  curl -fsSL "https://github.com/nats-io/nats-server/releases/download/${NATS_VERSION}/nats-server-${NATS_VERSION}-linux-arm64.tar.gz" -o "$TMP_TAR"
  tar -xzf "$TMP_TAR" -C /tmp
  install -m 0755 "/tmp/nats-server-${NATS_VERSION}-linux-arm64/nats-server" "$BIN_DIR/nats-server"
  rm -rf "$TMP_TAR" "/tmp/nats-server-${NATS_VERSION}-linux-arm64"
fi
"$BIN_DIR/nats-server" --version

echo "[3/3] Creating .venv-android and installing runtime dependencies..."
if [ ! -x "$REPO_ROOT/.venv-android/bin/pip" ]; then
  rm -rf "$REPO_ROOT/.venv-android"
  python3 -m venv "$REPO_ROOT/.venv-android"
fi
"$REPO_ROOT/.venv-android/bin/pip" install --upgrade pip
"$REPO_ROOT/.venv-android/bin/pip" install --prefer-binary -r "$REPO_ROOT/requirements-speed-runtime.txt"

echo "Setup complete. Ensure $BIN_DIR is in PATH (handled by run_android_nats_b.sh)."

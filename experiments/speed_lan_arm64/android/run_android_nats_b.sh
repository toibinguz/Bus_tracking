#!/usr/bin/env bash
# Chay broker nats-b tren Android ARM64 (proot-distro Ubuntu) voi banner ket noi + debug log.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$EXP_DIR/../.." && pwd)"
ENV_FILE="$EXP_DIR/.env"

if [ ! -f "$ENV_FILE" ]; then
  echo "[ERR] Thieu $ENV_FILE. Copy env.example -> .env va dien IP LAN/mat khau." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

export PATH="$HOME/.local/bin:$PATH"
if ! command -v nats-server >/dev/null 2>&1; then
  echo "[ERR] Chua co nats-server. Chay 02_ubuntu_setup.sh truoc." >&2
  exit 1
fi

# Noi include "./common.conf" tu infra/speed/nats/common.conf ma khong nhan ban file.
ln -sf "$REPO_ROOT/infra/speed/nats/common.conf" "$EXP_DIR/nats/common.conf"

STORE_DIR="$EXP_DIR/data_nats_b"
mkdir -p "$STORE_DIR"

export NATS_SERVER_NAME="nats-b"
export NATS_CLIENT_ADVERTISE="${ANDROID_IP:?set in .env}:4222"
export NATS_CLUSTER_ADVERTISE="${ANDROID_IP:?set in .env}:6222"
export SPEED_NATS_ROUTE_PEER1="nats-route://${SPEED_NATS_ROUTE_USER:?}:${SPEED_NATS_ROUTE_PASSWORD:?}@${PC_A_IP:?}:6222"
export SPEED_NATS_ROUTE_PEER2="nats-route://${SPEED_NATS_ROUTE_USER:?}:${SPEED_NATS_ROUTE_PASSWORD:?}@${PC_B_IP:?}:${NATS_C_ROUTE_PORT:-6222}"

echo "============================================================"
echo "[Android nats-b] Starting JetStream broker"
echo "  server_name       : $NATS_SERVER_NAME"
echo "  client_advertise  : $NATS_CLIENT_ADVERTISE (client port 4222)"
echo "  cluster_advertise : $NATS_CLUSTER_ADVERTISE (route port 6222)"
echo "  route peer 1 (A)  : ${PC_A_IP}:6222 (user=${SPEED_NATS_ROUTE_USER})"
echo "  route peer 2 (C)  : ${PC_B_IP}:${NATS_C_ROUTE_PORT:-6222} (user=${SPEED_NATS_ROUTE_USER})"
echo "  http monitor      : http://127.0.0.1:8222 (/routez, /jsz)"
echo "  store_dir         : $STORE_DIR"
echo "  debug mode        : NATS_DEBUG=${NATS_DEBUG:-0} (dat NATS_DEBUG=1 de bat -DV)"
echo "============================================================"

if [ "${NATS_DEBUG:-0}" = "1" ]; then
  exec nats-server -c "$EXP_DIR/nats/node.conf" -sd "$STORE_DIR" -DV
else
  exec nats-server -c "$EXP_DIR/nats/node.conf" -sd "$STORE_DIR"
fi

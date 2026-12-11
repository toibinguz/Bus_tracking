#!/usr/bin/env bash
# Chay Speed worker speed-1 tren Android ARM64 (proot-distro Ubuntu).
# Tai su dung nguyen ven modules/eta/serving/speed_worker.py (load_model=False).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$EXP_DIR/../.." && pwd)"
ENV_FILE="$EXP_DIR/.env"
VENV_PY="$REPO_ROOT/.venv-android/bin/python"

if [ ! -f "$ENV_FILE" ]; then
  echo "[ERR] Thieu $ENV_FILE. Copy env.example -> .env va dien IP LAN/mat khau." >&2
  exit 1
fi
if [ ! -x "$VENV_PY" ]; then
  echo "[ERR] Thieu $VENV_PY. Chay 02_ubuntu_setup.sh truoc." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

export PYTHONPATH="$REPO_ROOT"
export PYTHONUNBUFFERED=1
export PYTHONUTF8=1
export SPEED_LAYER_MODE="external"
export SPEED_VIEW_BACKEND="nats"
export SPEED_NATS_URLS="${SPEED_NATS_URLS:?set in .env}"
export SPEED_WORKER_ID="speed-1"
export SPEED_WORKER_IDS="speed-0,speed-1"
export SPEED_NATS_USER="${SPEED_NATS_WORKER1_USER:?set in .env}"
export SPEED_NATS_PASSWORD="${SPEED_NATS_WORKER1_PASSWORD:?set in .env}"
export SERVING_DB_PATH="$REPO_ROOT/data/serving_bus_system.db"

echo "============================================================"
echo "[Android speed-1] Starting Speed Layer worker"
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

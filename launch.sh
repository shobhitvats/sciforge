#!/usr/bin/env bash
set -euo pipefail

# SciForge Open-Source Launcher for Linux & macOS (no login required, single-port :8000)
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

CHECK_ONLY=0
if [[ "${1:-}" == "--check" ]]; then
  CHECK_ONLY=1
fi

if ! command -v uv >/dev/null 2>&1; then
  echo "[SciForge] 'uv' is required. Install it with:"
  echo "  curl -LsSf https://astral.sh/uv/install.sh | sh   (or: brew install uv)"
  exit 1
fi

export SCIPLATFORM_EDITION="${SCIPLATFORM_EDITION:-oss}"
export SCIPLATFORM_AUTH_MODE="${SCIPLATFORM_AUTH_MODE:-local_single_user}"
export SCIPLATFORM_SERVE_WEB_DIST="${SCIPLATFORM_SERVE_WEB_DIST:-true}"
export SCIPLATFORM_DATABASE_URL="${SCIPLATFORM_DATABASE_URL:-sqlite:///./data/sciplatform.db}"
export SCIPLATFORM_STORAGE_DIR="${SCIPLATFORM_STORAGE_DIR:-./data/objects}"
export SCIPLATFORM_WORKDIR_ROOT="${SCIPLATFORM_WORKDIR_ROOT:-./data/workdirs}"
HOST="${SCIPLATFORM_HOST:-127.0.0.1}"
PORT="${SCIPLATFORM_PORT:-8000}"

if [[ "$CHECK_ONLY" -eq 1 ]]; then
  echo "[SciForge] Preflight OK (uv=$(uv --version), OS=$(uname -s), mode=$SCIPLATFORM_EDITION/$SCIPLATFORM_AUTH_MODE)"
  exit 0
fi

echo "[SciForge] Syncing Python 3.12 scientific environment..."
uv sync --python 3.12

if [[ ! -f "applications/web/dist/index.html" ]]; then
  if command -v npm >/dev/null 2>&1; then
    echo "[SciForge] Building frontend bundle (one-time)..."
    (cd applications/web && npm install --no-audit --no-fund && npm run build)
  else
    echo "[SciForge] Note: Node/npm not found and applications/web/dist is missing."
    echo "              To open the full React Workbench UI cleanly, do one of:"
    echo "                1. Download the pre-built Release archive (*-oss-with-ui.tar.gz),"
    echo "                2. Install Node.js 20+ and re-run ./launch.sh, OR"
    echo "                3. Run: docker compose -f infrastructure/docker-compose.oss.yml up --build"
    echo "              Continuing with API + OpenAPI docs at http://${HOST}:${PORT}/docs"
  fi
fi

mkdir -p data/objects data/workdirs
echo "[SciForge] Applying SQLite WAL migrations..."
uv run alembic upgrade head

echo "[SciForge] Starting background execution worker..."
uv run python -m applications.worker.worker &
WORKER_PID=$!

cleanup() {
  echo ""
  echo "[SciForge] Stopping worker ($WORKER_PID)..."
  kill "$WORKER_PID" >/dev/null 2>&1 || true
  wait "$WORKER_PID" >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

URL="http://${HOST}:${PORT}"
echo "[SciForge] Workbench ready at ${URL} (No login required · Press Ctrl+C to stop)"
if command -v xdg-open >/dev/null 2>&1; then
  (sleep 2 && xdg-open "$URL" >/dev/null 2>&1) &
elif command -v open >/dev/null 2>&1; then
  (sleep 2 && open "$URL" >/dev/null 2>&1) &
fi

exec uv run uvicorn applications.api.main:app --host "$HOST" --port "$PORT"

#!/usr/bin/env bash
set -e
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
export PATH="$HOME/.local/bin:$PATH"

echo "Building React frontend..."
(cd "$ROOT_DIR/frontend" && npm run build >/dev/null)

echo "Starting Buy Smart (FastAPI + Built SPA) on http://127.0.0.1:8000 ..."
cd "$ROOT_DIR"
exec "$ROOT_DIR/.venv/bin/uvicorn" api.main:app --host 0.0.0.0 --port 8000

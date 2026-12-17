#!/usr/bin/env bash
set -euo pipefail

HOST="${BACKEND_HOST:-127.0.0.1}"
PORT="${BACKEND_PORT:-8000}"

exec uvicorn backend.app.main:app --reload --host "$HOST" --port "$PORT"

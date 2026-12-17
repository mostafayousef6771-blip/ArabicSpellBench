#!/usr/bin/env bash
set -euo pipefail

OPT_LEVEL="${1:-O2}"

echo "[1/4] Ensuring .env exists..."
if [ ! -f .env ] && [ -f .env.example ]; then
  cp .env.example .env
fi

echo "[2/4] Installing frontend dependencies..."
npm install

echo "[3/4] Setting up Python virtual environment (.venv)..."
if command -v python3 >/dev/null 2>&1; then
  python3 -m venv .venv
  # shellcheck disable=SC1091
  source .venv/bin/activate
  pip install --upgrade pip
  pip install -r backend/requirements.txt
else
  echo "python3 not found on PATH; skipping Python virtual environment setup." >&2
fi

echo "[4/4] Building C++17 engine ($OPT_LEVEL)..."
if command -v cmake >/dev/null 2>&1 || command -v g++ >/dev/null 2>&1; then
  bash scripts/build_cpp_engine.sh "$OPT_LEVEL"
else
  echo "Neither cmake nor g++ found on PATH; skipping C++ engine build."
fi

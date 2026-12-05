#!/usr/bin/env bash
# Start the FastAPI backend and Next.js development server together.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -x .venv/bin/python ]]; then
  echo "Missing .venv. Run: python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt" >&2
  exit 1
fi
if [[ ! -d frontend/node_modules ]]; then
  echo "Installing frontend dependencies (first run)…"
  npm --prefix frontend install
fi

cleanup() {
  trap - EXIT INT TERM
  kill "${API_PID:-}" "${WEB_PID:-}" 2>/dev/null || true
  wait "${API_PID:-}" "${WEB_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(
  cd backend
  ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
) &
API_PID=$!

(
  cd frontend
  npm run dev
) &
WEB_PID=$!

echo "API  http://127.0.0.1:8000/docs"
echo "Web  http://127.0.0.1:3000"
wait -n "$API_PID" "$WEB_PID"

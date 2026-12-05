#!/usr/bin/env bash
# Start QuantLab locally: FastAPI on 8000 and the production Next.js build on 3000.
# Reuses services that are already healthy, builds only when needed.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "Missing .venv. Create it with: python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt" >&2
  exit 1
fi
if [[ ! -d "$ROOT/frontend/node_modules" ]]; then
  echo "Missing frontend/node_modules. Run: cd frontend && npm install" >&2
  exit 1
fi

API_PID=""
WEB_PID=""
cleanup() {
  [[ -n "$WEB_PID" ]] && kill "$WEB_PID" 2>/dev/null || true
  [[ -n "$API_PID" ]] && kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if curl -fsS -o /dev/null http://127.0.0.1:8000/api/v1/health; then
  echo "API already healthy on 127.0.0.1:8000"
else
  ( cd backend && ../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 ) &
  API_PID=$!
  echo "Started API (pid $API_PID)"
fi

if [[ ! -f "$ROOT/frontend/.next/BUILD_ID" ]]; then
  echo "Building the frontend (first run only)…"
  ( cd frontend && npm run build >/dev/null )
fi

if curl -fsS -o /dev/null http://127.0.0.1:3000/; then
  echo "Web already serving on 127.0.0.1:3000"
else
  ( cd frontend && npx next start -p 3000 ) &
  WEB_PID=$!
  echo "Started web (pid $WEB_PID)"
fi

for _ in $(seq 1 40); do
  if curl -fsS -o /dev/null http://127.0.0.1:8000/api/v1/health && curl -fsS -o /dev/null http://127.0.0.1:3000/; then
    echo ""
    echo "QuantLab is up:"
    echo "  Web   http://127.0.0.1:3000"
    echo "  API   http://127.0.0.1:8000"
    echo "  Docs  http://127.0.0.1:8000/docs"
    echo "Press Ctrl+C to stop the processes this script started."
    wait
    exit 0
  fi
  sleep 1
done

echo "Services did not become ready within 40 seconds." >&2
exit 1

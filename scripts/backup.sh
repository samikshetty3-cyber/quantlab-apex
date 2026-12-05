#!/usr/bin/env bash
# Create a local archive of the research database and user uploads.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_DIR="${QUANTLAB_BACKUP_DIR:-$ROOT/backups}"
mkdir -p "$OUT_DIR"
ARCHIVE="$OUT_DIR/quantlab-backup-$STAMP.tar.gz"

paths=()
[[ -d "$ROOT/backend/var" ]] && paths+=(backend/var)
[[ -d "$ROOT/backend/data/uploads" ]] && paths+=(backend/data/uploads)

if [[ ${#paths[@]} -eq 0 ]]; then
  echo "Nothing to back up (backend/var and backend/data/uploads are absent)." >&2
  exit 1
fi

tar -czf "$ARCHIVE" -C "$ROOT" "${paths[@]}"
echo "$ARCHIVE"
echo "Contains the SQLite store, research artifacts, and user uploads. Treat as private."

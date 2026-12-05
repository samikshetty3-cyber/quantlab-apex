#!/usr/bin/env bash
# Restore a backup created by scripts/backup.sh. Requires --yes to overwrite.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ $# -lt 1 ]]; then
  echo "Usage: scripts/restore.sh <archive.tar.gz> --yes" >&2
  exit 2
fi
ARCHIVE="$1"
if [[ ! -f "$ARCHIVE" ]]; then
  echo "Archive not found: $ARCHIVE" >&2
  exit 1
fi
if [[ "${2:-}" != "--yes" ]]; then
  echo "Refusing to overwrite local data without --yes." >&2
  echo "Stop both services before restoring." >&2
  exit 2
fi

tar -tzf "$ARCHIVE" >/dev/null
tar -xzf "$ARCHIVE" -C "$ROOT"
echo "Restored $ARCHIVE into $ROOT/backend."
echo "Restart the API afterward. Existing files not present in the archive are left untouched."

#!/usr/bin/env python3
"""Verify a QuantLab reproducibility bundle.

Usage:
    python scripts/verify_bundle.py path/to/bundle.zip [more.zip ...]

Exit codes: 0 all bundles valid, 1 at least one invalid, 2 usage error.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.repro import verify_path  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__.strip())
        return 2
    failures = 0
    for target in argv[1:]:
        path = Path(target)
        if not path.exists():
            print(f"[missing] {path}")
            failures += 1
            continue
        result = verify_path(str(path))
        status = "valid" if result["valid"] else "INVALID"
        scorecard = result.get("scorecard") or {}
        score = f"{scorecard.get('passed', 0)}/{scorecard.get('total', 0)}" if scorecard else "n/a"
        project = (result.get("manifest") or {}).get("project", {}).get("name", "unknown")
        print(f"[{status}] {path.name}  project={project!r}  files_checked={result['files_checked']}  docs={score}")
        for error in result["errors"]:
            print(f"  error: {error}")
        for warning in result["warnings"]:
            print(f"  warning: {warning}")
        if not result["valid"]:
            failures += 1
        elif "-v" in argv[1:]:
            print(json.dumps(result.get("manifest", {}), indent=2)[:2000])
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

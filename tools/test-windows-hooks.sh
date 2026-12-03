#!/usr/bin/env bash
# Windows-safe hooks test (see tools/test_windows_hooks.py).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1
exec python3 "$HERE/test_windows_hooks.py"

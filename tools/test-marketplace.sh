#!/usr/bin/env bash
# Tests for the plugin generator. Needs the claude CLI for the install tests (REQUIRE_CLAUDE=1 makes a missing CLI a failure).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1 PYTHONWARNINGS=ignore
python3 "$HERE/test_marketplace.py"
python3 "$HERE/test_scan_artifacts.py"

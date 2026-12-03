#!/usr/bin/env bash
# Rebuild the committed plugins/ folders and kit-items.txt from patterns/ + kit/ (run after changing either).
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
python3 "$ROOT/tools/build_marketplace.py" --out "$OUT" >/dev/null
for p in "$OUT"/plugins/*; do
  rm -rf "$ROOT/plugins/$(basename "$p")"
  cp -R "$p" "$ROOT/plugins/$(basename "$p")"
done
cp "$OUT/kit-items.txt" "$ROOT/kit-items.txt"
echo "regenerated: $(ls "$ROOT/plugins" | tr '\n' ' ')"

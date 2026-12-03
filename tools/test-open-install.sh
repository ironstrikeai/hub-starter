#!/usr/bin/env bash
# Open install (install.sh --parts): a part name that is not on the list is refused before anything runs.
# A fake `claude` on PATH records every call; a refused name must leave the record empty.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin"
printf '#!/bin/sh\necho "$@" >> "%s/calls"\nexit 0\n' "$T" > "$T/bin/claude"
chmod +x "$T/bin/claude"
fail=0
for bad in bogus '../x' 'many-chats;id' 'kit-core' 'Many-Chats' '-x'; do
  : > "$T/calls"
  PATH="$T/bin:$PATH" bash "$ROOT/install.sh" --parts "$bad" >"$T/out" 2>&1; rc=$?
  if [ "$rc" -ne 2 ] || [ -s "$T/calls" ]; then echo "FAIL: '$bad' rc=$rc calls=$(wc -l < "$T/calls")"; fail=1; else echo "ok: '$bad' refused"; fi
done
: > "$T/calls"
PATH="$T/bin:$PATH" bash "$ROOT/install.sh" --parts "many-chats,decision-cards" >"$T/out" 2>&1; rc=$?
if [ "$rc" -ne 0 ] || ! grep -q 'install kit-many-chats@ironstrike-kit' "$T/calls" || grep -q 'capped-builder' "$T/calls"; then echo "FAIL: good subset rc=$rc"; fail=1; else echo "ok: subset installs only the picked parts"; fi
# Clean Mac: /usr/bin/git is Apple's placeholder (on PATH, fails when run). The friendly message must show,
# claude must never be called, and the "Replacing the older source" line must not appear.
mkdir -p "$T/shim"
printf '#!/bin/sh\necho "xcode-select: note: No developer tools were found, requesting install." >&2\nexit 1\n' > "$T/shim/git"
chmod +x "$T/shim/git"
: > "$T/calls"
PATH="$T/shim:$T/bin:$PATH" bash "$ROOT/install.sh" --parts many-chats >"$T/out" 2>&1; rc=$?
if [ "$rc" -ne 1 ] || ! grep -q 'xcode-select --install' "$T/out" || ! grep -q 'paste the line again' "$T/out" || grep -q 'Replacing' "$T/out" || [ -s "$T/calls" ]; then
  echo "FAIL: placeholder git rc=$rc"; cat "$T/out"; fail=1
else echo "ok: placeholder git -> friendly message, rc 1, claude never called"; fi
exit $fail

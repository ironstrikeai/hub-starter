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
exit $fail

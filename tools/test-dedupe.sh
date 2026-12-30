#!/usr/bin/env bash
# Same-name check: the installers skip what you already have and say "already have X". No double runs.
# Fake `claude` on PATH records calls; CLAUDE_CONFIG_DIR is a scratch folder holding "your" tools.
# install.ps1 is run too when pwsh exists (PWSH=/path/to/pwsh, or pwsh on PATH); otherwise that half is SKIPPED, said out loud.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin" "$T/mine/agents" "$T/empty"
printf '#!/bin/sh\necho "$@" >> "%s/calls"\nexit 0\n' "$T" > "$T/bin/claude"
chmod +x "$T/bin/claude"
fail=0
ok() { echo "ok: $1"; }
bad() { echo "FAIL: $1"; fail=1; }

# your own setup: the builder agent and the model-guard hook (= everything kit-capped-builder would add), and the judge agent (part of core)
echo "# mine" > "$T/mine/agents/builder.md"; echo "# mine" > "$T/mine/agents/judge.md"
printf '{"hooks":{"PreToolUse":[{"hooks":[{"type":"command","command":"python ~/.claude/hooks/model-guard.py"}]}]}}\n' > "$T/mine/settings.json"

run_sh() { : > "$T/calls"; PATH="$T/bin:$PATH" CLAUDE_CONFIG_DIR="$1" KIT_ITEMS_FILE="$ROOT/kit-items.txt" bash "$ROOT/install.sh" --parts "$2" > "$T/out" 2>&1; echo $?; }

rc=$(run_sh "$T/mine" capped-builder,many-chats)
[ "$rc" = 0 ] && ok "sh: rc 0" || bad "sh: rc=$rc"
grep -q "already have builder (agent)" "$T/out" && ok "sh: says already have builder" || bad "sh: no 'already have builder'"
grep -q "already have model-guard.py (hook)" "$T/out" && ok "sh: says already have model-guard.py" || bad "sh: no 'already have model-guard.py'"
grep -q "already have judge (agent)" "$T/out" && ok "sh: says already have judge (core)" || bad "sh: no 'already have judge'"
grep -q "Skipping kit-capped-builder" "$T/out" && ok "sh: capped-builder skipped" || bad "sh: capped-builder not skipped"
grep -q "kit-capped-builder@" "$T/calls" && bad "sh: capped-builder was installed anyway" || ok "sh: capped-builder never sent to claude"
grep -q "install kit-many-chats@ironstrike-kit" "$T/calls" && ok "sh: many-chats (nothing of yours in it) installed" || bad "sh: many-chats missing"
grep -q "install kit-core@ironstrike-kit" "$T/calls" && ok "sh: core still installed (parts depend on it)" || bad "sh: core missing"

rc=$(run_sh "$T/empty" capped-builder)
grep -q "already have" "$T/out" && bad "sh: clean machine said 'already have'" || ok "sh: clean machine, no false 'already have'"
grep -q "install kit-capped-builder@ironstrike-kit" "$T/calls" && ok "sh: clean machine installs capped-builder" || bad "sh: clean machine did not install"

# hostile: the items file missing or empty must never block an install
: > "$T/calls"; PATH="$T/bin:$PATH" CLAUDE_CONFIG_DIR="$T/mine" KIT_ITEMS_FILE="$T/none.txt" bash "$ROOT/install.sh" --parts capped-builder > "$T/out" 2>&1
grep -q "install kit-capped-builder@ironstrike-kit" "$T/calls" && ok "sh: no items list = installs (fail open)" || bad "sh: no items list blocked the install"

# The end of an install: working mode notes (folder name with a space), closing screen, second run, older Claude Code.
new="$T/new user/.claude"
rc=$(run_sh "$new" many-chats)
[ "$rc" = 0 ] && grep -q "ironstrike-kit working mode" "$new/CLAUDE.md" && ok "sh: working mode written (space in path)" || bad "sh: no working mode rc=$rc"
grep -q "You are set up" "$T/out" && grep -q "Type  /remote-control" "$T/out" && ok "sh: closing screen" || bad "sh: no closing screen"
grep -qx "update" "$T/calls" && ok "sh: Claude Code with no plugin commands is updated first" || bad "sh: older claude not updated"
cp "$new/CLAUDE.md" "$T/first"; run_sh "$new" many-chats >/dev/null
cmp -s "$T/first" "$new/CLAUDE.md" && ! grep -q "your own CLAUDE.md" "$T/out" && ok "sh: second run changes nothing" || bad "sh: second run"
echo "# my own" > "$T/mine/CLAUDE.md"; run_sh "$T/mine" many-chats >/dev/null
[ "$(cat "$T/mine/CLAUDE.md")" = "# my own" ] && grep -q "left as it is" "$T/out" && ok "sh: your CLAUDE.md untouched" || bad "sh: your CLAUDE.md changed"
# claude installed but its folder not on PATH: the shell file gets the line once, over two runs
mkdir -p "$T/home dir/.local/bin"; cp "$T/bin/claude" "$T/home dir/.local/bin/claude"
for i in 1 2; do env HOME="$T/home dir" SHELL=/bin/zsh PATH=/usr/bin:/bin CLAUDE_CONFIG_DIR="$new" KIT_ITEMS_FILE="$ROOT/kit-items.txt" bash "$ROOT/install.sh" --parts many-chats > "$T/out" 2>&1; done
[ "$(grep -c '.local/bin' "$T/home dir/.zshrc" 2>/dev/null)" = 1 ] && ok "sh: PATH line added once" || bad "sh: PATH line"

PW="${PWSH:-$(command -v pwsh || true)}"
if [ -n "$PW" ] && [ -x "$PW" ]; then
  runps() { : > "$T/calls"; PATH="$T/bin:$PATH" CLAUDE_CONFIG_DIR="$1" KIT_ITEMS_FILE="$ROOT/kit-items.txt" "$PW" -NoProfile -File "$ROOT/install.ps1" -Parts "$2" > "$T/out" 2>&1; }
  runps "$T/mine" capped-builder,many-chats
  grep -q "already have builder (agent)" "$T/out" && ok "ps1: says already have builder" || bad "ps1: no 'already have builder'"
  grep -q "already have model-guard.py (hook)" "$T/out" && ok "ps1: says already have model-guard.py" || bad "ps1: no 'already have model-guard.py'"
  grep -q "Skipping kit-capped-builder" "$T/out" && ok "ps1: capped-builder skipped" || bad "ps1: capped-builder not skipped"
  grep -q "kit-capped-builder@" "$T/calls" && bad "ps1: capped-builder installed anyway" || ok "ps1: capped-builder never sent to claude"
  grep -q "install kit-many-chats@ironstrike-kit" "$T/calls" && ok "ps1: many-chats installed" || bad "ps1: many-chats missing"
  runps "$T/empty" capped-builder
  grep -q "already have" "$T/out" && bad "ps1: clean machine said 'already have'" || ok "ps1: clean machine, no false 'already have'"
  grep -q "install kit-capped-builder@ironstrike-kit" "$T/calls" && ok "ps1: clean machine installs" || bad "ps1: clean machine did not install"
  runps "$T/empty" "bogus"
  grep -q "Unknown part: bogus" "$T/out" && [ ! -s "$T/calls" ] && ok "ps1: unknown part refused, zero claude calls" || bad "ps1: bogus part not refused"
  new="$T/ps user/.claude"
  runps "$new" many-chats
  grep -q "ironstrike-kit working mode" "$new/CLAUDE.md" && grep -q "You are set up" "$T/out" && ok "ps1: working mode and closing screen (space in path)" || bad "ps1: end of install"
  cp "$new/CLAUDE.md" "$T/first"; runps "$new" many-chats
  cmp -s "$T/first" "$new/CLAUDE.md" && ok "ps1: second run changes nothing" || bad "ps1: second run"
  runps "$T/mine" many-chats
  [ "$(cat "$T/mine/CLAUDE.md")" = "# my own" ] && ok "ps1: your CLAUDE.md untouched" || bad "ps1: your CLAUDE.md changed"
  # no Git and no winget (or a company computer that refuses): say who to ask, call nothing
  : > "$T/calls"; PATH="$T/bin" "$PW" -NoProfile -File "$ROOT/install.ps1" > "$T/out" 2>&1
  grep -q "ask whoever runs it" "$T/out" && ! grep -q "You are set up" "$T/out" && [ ! -s "$T/calls" ] && ok "ps1: no Git, no winget = ask whoever runs it" || bad "ps1: no-git path"
else
  echo "SKIPPED: pwsh not found, install.ps1 half not run (set PWSH=/path/to/pwsh)"
fi
exit $fail

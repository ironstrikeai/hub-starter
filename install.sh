#!/usr/bin/env bash
# Two installers in one file.
#
# 1) Ironstrike Claude Code starter kit for Mac and Linux (the one-liner; everything from github.com):
#      curl -fsSL https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.sh | bash
#      curl -fsSL https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.sh | bash -s -- --parts many-chats,decision-cards
#    No --parts means Everything. Core is always installed. Nothing but github.com is contacted, except
#    Anthropic's own Claude Code installer when Claude Code is missing.
#
# 2) The developer installer, when this file is run from a clone of the repo with no --parts:
#      ./install.sh [--only a,b | --all | --dry-run | --prefix hk- | --uninstall]
#    (copies patterns into $HUBKIT_HOME, default ~/.claude/hubkit; see README "Developer install")
HERE="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
want_kit=0
for a in "$@"; do case "$a" in --parts|--parts=*) want_kit=1 ;; esac; done
if [ "$want_kit" = 0 ] && [ -n "$HERE" ] && [ -f "$HERE/tools/install.py" ]; then
  case "$(uname -s 2>/dev/null)" in   # Git Bash / MSYS / Cygwin: native Windows. WSL2 reports Linux and is the supported route.
    MINGW*|MSYS*|CYGWIN*) echo "This is native Windows. Use WSL2: see docs/WINDOWS.md" >&2; exit 2 ;;
  esac
  command -v python3 >/dev/null || { echo "install: python3 not found (3.9 or newer needed)"; exit 2; }
  exec python3 "$HERE/tools/install.py" "$@"
fi

set -e
REPO="ironstrikeai/hub-starter"
MARKET="ironstrike-kit"
ALL="many-chats decision-cards capped-builder measure-improve always-running"
PARTS=""
EVERYTHING=1
while [ $# -gt 0 ]; do
  case "$1" in
    --parts) [ $# -ge 2 ] || { echo "--parts needs a list, like --parts many-chats,decision-cards"; exit 2; }; PARTS="$2"; EVERYTHING=0; shift 2 ;;
    --parts=*) PARTS="${1#--parts=}"; EVERYTHING=0; shift ;;
    *) echo "Unknown option: $1. Use --parts a,b or nothing for Everything."; exit 2 ;;
  esac
done
if [ "$EVERYTHING" = 1 ]; then PARTS="$(echo $ALL | tr ' ' ',')"; fi

LIST=""
for p in $(echo "$PARTS" | tr ',' ' '); do
  [ "$p" = "core" ] && continue
  case " $ALL " in
    *" $p "*) case " $LIST " in *" $p "*) ;; *) LIST="$LIST $p" ;; esac ;;
    *) echo "Unknown part: $p"; echo "Parts are: $ALL"; exit 2 ;;
  esac
done

# `command -v git` is not enough: on a Mac with no developer tools, /usr/bin/git is Apple's placeholder that only
# offers to install them and fails when run. So git must actually run.
if ! command -v git >/dev/null 2>&1 || ! git --version >/dev/null 2>&1; then
  echo "Git is needed. On a Mac, run: xcode-select --install   (then paste the line again)."
  echo "On Linux, install git with your package manager, then paste the line again."
  echo "If this computer belongs to a company and it blocks this, ask whoever runs it."
  exit 1
fi

if ! command -v claude >/dev/null 2>&1; then
  if [ ! -x "$HOME/.local/bin/claude" ]; then
    echo "Installing Claude Code..."
    curl -fsSL https://claude.ai/install.sh | bash || true
  fi
  PATH="$HOME/.local/bin:$PATH"; export PATH
  # Anthropic's installer does not add its folder to PATH; without this "claude" is gone in the next window.
  if [ -x "$HOME/.local/bin/claude" ]; then
    case "${SHELL:-}" in
      */bash) if [ "$(uname -s)" = Darwin ]; then rcfile="$HOME/.bash_profile"; else rcfile="$HOME/.bashrc"; fi ;;
      *) rcfile="$HOME/.zshrc" ;;
    esac
    grep -qsF '.local/bin' "$rcfile" || printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$rcfile"
  fi
fi
command -v claude >/dev/null 2>&1 || { echo "Claude Code did not install. Open a new terminal and paste the line again."; echo "If this computer belongs to a company and it blocks this, ask whoever runs it."; exit 1; }
# An older Claude Code has no plugin commands: update it first.
case "$(claude plugin --help 2>&1)" in *marketplace*) ;; *) claude update || true ;; esac

# One fixed source (this GitHub repo). Already added from the same source: fine. Added from a different
# source under the same name: remove it and add it again from GitHub.
if ! claude plugin marketplace add "$REPO"; then
  echo "Replacing the older '$MARKET' source with the GitHub one..."
  claude plugin marketplace remove "$MARKET" || true
  claude plugin marketplace add "$REPO"
fi
claude plugin marketplace update "$MARKET" || true

# Same-name check (no double runs): what the kit would add is compared with what you already have in ~/.claude.
# KIT_ITEMS_FILE (a local copy of kit-items.txt) and CLAUDE_CONFIG_DIR exist for the offline test.
CDIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
if [ -n "${KIT_ITEMS_FILE:-}" ]; then ITEMS="$(cat "$KIT_ITEMS_FILE" 2>/dev/null || true)"
else ITEMS="$(curl -fsSL "https://raw.githubusercontent.com/$REPO/main/kit-items.txt" 2>/dev/null || true)"; fi
have_item() { # kind name
  case "$1" in
    agent) [ -f "$CDIR/agents/$2.md" ] ;;
    command) [ -f "$CDIR/commands/$2.md" ] ;;
    hook) grep -qsF "$2" "$CDIR/settings.json" "$CDIR/settings.local.json" ;;
    *) return 1 ;;
  esac
}
# prints "already have" lines; returns 0 when EVERY item of the plugin is already yours
check_plugin() {
  total=0; got=0
  while read -r pl kind name; do
    [ "$pl" = "$1" ] || continue
    total=$((total+1))
    if have_item "$kind" "$name"; then got=$((got+1)); echo "  already have $name ($kind)"; fi
  done <<EOF2
$(printf '%s\n' "$ITEMS" | grep -v '^#')
EOF2
  [ "$total" -gt 0 ] && [ "$got" -eq "$total" ]
}
check_plugin kit-core || true   # the parts need core, so it is always installed; a same-name hook of yours makes the kit copy switch itself off
claude plugin install "kit-core@$MARKET"
for p in $LIST; do
  if check_plugin "kit-$p"; then echo "Skipping kit-$p: you already have all of it."; continue; fi
  claude plugin install "kit-$p@$MARKET"
done

# Working mode: notes Claude reads at the start of every new chat. Never touches a file you already have.
NOTES="$CDIR/CLAUDE.md"
if [ ! -e "$NOTES" ] && [ ! -L "$NOTES" ]; then
  mkdir -p "$CDIR"
  cat > "$NOTES" <<'MODE'
<!-- ironstrike-kit working mode -->
# How to work with me
I am not a programmer. Use plain words and short answers. If you use a word I may not know, explain it.
- Keep my to-do list in todo.md, in the same folder as this file. Add what I ask for, tick it only when you can show it is done, and tell me what is waiting on me.
- For a bigger job, hand it to a helper and check the result.
- Remember what I tell you about me, my work and how I like answers.
- You may read my email and calendar if I connect them. Never send, delete or buy anything unless I say so that time.
- When I say I am closing the computer, write down what we did and what comes next.
Delete this file to turn this off.
MODE
elif ! grep -qs 'ironstrike-kit working mode' "$NOTES"; then
  echo "You already have your own CLAUDE.md, so it was left as it is."
fi

cat <<'END'
==============================================
 You are set up.

 Any day, three things:
   1. Open Terminal
   2. Type  claude           and press Enter
   3. Type  /remote-control  and press Enter
 Then use the Claude app on your phone or computer
 (same account). Tap Code.

 Only two things: in Claude type /config and turn on
 "Enable Remote Control for all sessions".

 The first time, Claude asks you to sign in.
 First thing to ask:
 Make me a private dashboard page with my to-dos for work and home. Put what needs me on top with buttons I can tap, and keep it up to date.
==============================================
END

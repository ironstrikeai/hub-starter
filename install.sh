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

if ! command -v git >/dev/null 2>&1; then
  echo "Git is needed. On a Mac, run: xcode-select --install   (then paste the line again)."
  echo "On Linux, install git with your package manager, then paste the line again."
  exit 1
fi

if ! command -v claude >/dev/null 2>&1; then
  echo "Claude Code not found. Installing it now..."
  curl -fsSL https://claude.ai/install.sh | bash
  PATH="$HOME/.local/bin:$PATH"; export PATH
fi
command -v claude >/dev/null 2>&1 || { echo "Claude Code did not install. Open a new terminal and paste the line again."; exit 1; }

# One fixed source (this GitHub repo). Already added from the same source: fine. Added from a different
# source under the same name: remove it and add it again from GitHub.
if ! claude plugin marketplace add "$REPO"; then
  echo "Replacing the older '$MARKET' source with the GitHub one..."
  claude plugin marketplace remove "$MARKET" || true
  claude plugin marketplace add "$REPO"
fi
claude plugin marketplace update "$MARKET" || true
claude plugin install "kit-core@$MARKET"
for p in $LIST; do
  claude plugin install "kit-$p@$MARKET"
done
echo "Done. Start Claude Code with: claude"

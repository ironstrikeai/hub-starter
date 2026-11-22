#!/usr/bin/env bash
# Runs the hq-lite tests in a fresh scratch HOME.
#   bash test.sh            run the tests
#   bash test.sh --mutate   also break each guard in a temp copy and check the tests notice
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
unset HUBKIT_HOME LEDGER_PATH HQ
export PYTHONDONTWRITEBYTECODE=1

command -v python3 >/dev/null || { echo "FAIL: python3 not found"; exit 1; }
python3 "$HERE/test_hq.py" || { echo "FAIL: hq-lite tests"; exit 1; }
echo "hq-lite: tests PASS"

[ "${1:-}" = "--mutate" ] || exit 0
rc=0
mutate() {  # name, old text, new text
  local name="$1" old="$2" new="$3" dir="$SCRATCH/mut-$1"
  mkdir -p "$dir"
  python3 - "$HERE/hq.py" "$dir/hq.py" "$old" "$new" <<'PY' || { echo "mutation $name: could not apply"; rc=1; return; }
import sys
src, dst, old, new = sys.argv[1:5]
s = open(src).read()
if old not in s:
    sys.exit(1)
open(dst, "w").write(s.replace(old, new, 1))
PY
  if HQ="$dir/hq.py" python3 "$HERE/test_hq.py" >/dev/null 2>&1; then
    echo "mutation $name: SURVIVED (tests did not notice)"; rc=1
  else
    echo "mutation $name: killed"
  fi
}
mutate no-escape-title   'lis.append(f"<li><b>{e(r['"'"'id'"'"'])}</b> {e(r['"'"'title'"'"'])} {proof}</li>")' 'lis.append(f"<li><b>{e(r['"'"'id'"'"'])}</b> {r['"'"'title'"'"']} {proof}</li>")'
mutate no-escape-heading 'f"<title>{e(title)}</title>"' 'f"<title>{title}</title>"'
mutate bad-line-raises   'continue  # a torn or garbled line never stops the page' 'raise'
mutate drop-open-status  'OPEN = ("open", "active")' 'OPEN = ("open",)'
mutate reused-id-keeps   'rec.update(title="", status="open", proof=[])' 'pass'
mutate reports-read-body 'items.append((os.path.getmtime(p), name))' 'items.append((os.path.getmtime(p), open(p).read()))'
[ $rc -eq 0 ] && echo "hq-lite: mutation check PASS" || echo "hq-lite: mutation check FAIL"
exit $rc

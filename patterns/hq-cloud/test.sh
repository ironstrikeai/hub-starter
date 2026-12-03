#!/usr/bin/env bash
# Runs the hq-cloud tests in a fresh scratch HOME. No network, no Cloudflare account, no wrangler needed.
#   bash test.sh            run the tests
#   bash test.sh --mutate   also break each guard in a temp copy and check the tests notice
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
unset HUBKIT_HOME LEDGER_PATH WORKER PUBLISH SCAN
export PYTHONDONTWRITEBYTECODE=1

command -v python3 >/dev/null || { echo "FAIL: python3 not found"; exit 1; }
command -v node >/dev/null || { echo "FAIL: node not found (the Worker tests need Node 18 or newer)"; exit 1; }
python3 "$HERE/test_publish.py" || { echo "FAIL: hq-cloud publish and scan tests"; exit 1; }
node --test "$HERE/test_worker.mjs" >"$SCRATCH/node.out" 2>&1 || { tail -30 "$SCRATCH/node.out"; echo "FAIL: hq-cloud worker tests"; exit 1; }
grep -E "^# (pass|fail)" "$SCRATCH/node.out"
echo "hq-cloud: tests PASS"

[ "${1:-}" = "--mutate" ] || exit 0
rc=0
mutate() {  # kind(worker|publish|scan), name, old text, new text
  local kind="$1" name="$2" old="$3" new="$4" src dst dir="$SCRATCH/mut-$2"
  mkdir -p "$dir"
  case "$kind" in worker) src="$HERE/worker.mjs";; publish) src="$HERE/hq-publish.sh";; scan) src="$HERE/hq_scan.py";; esac
  dst="$dir/$(basename "$src")"
  python3 - "$src" "$dst" "$old" "$new" <<'PY' || { echo "mutation $name: could not apply"; rc=1; return; }
import sys
src, dst, old, new = sys.argv[1:5]
s = open(src).read()
if old not in s:
    sys.exit(1)
open(dst, "w").write(s.replace(old, new, 1))
PY
  case "$kind" in
    worker) WORKER="$dst" node --test "$HERE/test_worker.mjs" >/dev/null 2>&1; r=$?;;
    publish) cp "$HERE/worker.mjs" "$HERE/hq_scan.py" "$HERE/wrangler.template.json" "$dir/"; PUBLISH="$dst" python3 "$HERE/test_publish.py" >/dev/null 2>&1; r=$?;;
    scan) SCAN="$dst" python3 "$HERE/test_publish.py" >/dev/null 2>&1; r=$?;;
  esac
  if [ "$r" -eq 0 ]; then echo "mutation $name: SURVIVED (tests did not notice)"; rc=1; else echo "mutation $name: killed"; fi
}
mutate worker gate-open-no-cookie   'if (!(await sessionValid(request, gate, now))) return loginPage("");' 'if (false) return loginPage("");'
mutate worker returns-401           'return loginPage("");

    if (request.method !== "GET"' 'return new Response("no", { status: 401 });

    if (request.method !== "GET"'
mutate worker short-secret-ok       'g.length >= MIN_LEN' 'g.length >= 0'
mutate worker expiry-ignored        'if (Number(parts[0]) < nowSec) return false;' ''
mutate worker signature-ignored     'return sameText(parts[1], await hmac(gate, "hq1:" + parts[0]));' 'return true;'
mutate worker wrong-phrase-passes   'if (!sameText(a, b)) return loginPage("Wrong passcode.");' ''
mutate worker cookie-not-httponly   'HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=${SESSION_SECONDS}' 'Secure; SameSite=Strict; Path=/; Max-Age=${SESSION_SECONDS}'
mutate worker allowlist-open        'if (!target) return new Response("Not found"' 'if (false) return new Response("Not found"'
mutate publish scan-skipped         'if ! python3 "$HERE/hq_scan.py" "$WORK"' 'if ! true'
mutate publish scan-no-denylist     '"${deny[@]+"${deny[@]}"}"; then' '; then'
mutate publish build-only-deploys   'if [ $build_only -eq 1 ]; then' 'if false; then'
mutate scan deny-off                'terms.append(t)' 'pass'
mutate scan email-off               '("email", re.compile(r"' '("email", re.compile(r"NOMATCH-'
[ $rc -eq 0 ] && echo "hq-cloud: mutation check PASS" || echo "hq-cloud: mutation check FAIL"
exit $rc

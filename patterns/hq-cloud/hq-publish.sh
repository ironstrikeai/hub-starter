#!/usr/bin/env bash
# hq-publish.sh: build your HQ page, scan it, and only if the scan finds NOTHING deploy it to YOUR OWN
# Cloudflare account with `wrangler deploy`. Run `wrangler login` once yourself first.
#
# Usage: hq-publish.sh --name WORKER_NAME [--ledger FILE] [--reports DIR] [--denylist FILE]... [--build-only]
#   --name       lowercase letters, digits and dashes, 3 to 40 characters (becomes your Worker name)
#   --denylist   your own list of words that must never go online (names, clients); may repeat
#   --build-only build and scan, stop before deploying (the safe first run)
# Exit 0 = built (and deployed unless --build-only), 1 = scan found something (nothing deployed),
# 2 = bad arguments or missing piece. This script never reads, prints or writes a Cloudflare login:
# wrangler holds its own. Your sign-in phrase is set separately, see docs/CLOUD-HQ.md.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
HQ_PY="${HQ_PY:-$HERE/../hq-lite/hq.py}"
WRANGLER="${WRANGLER:-npx wrangler}"
name=""; ledger=""; reports=""; build_only=0; deny=()
usage() { echo "usage: hq-publish.sh --name WORKER_NAME [--ledger FILE] [--reports DIR] [--denylist FILE]... [--build-only]" >&2; exit 2; }
while [ $# -gt 0 ]; do
  case "$1" in
    --name|--ledger|--reports|--denylist)
      [ $# -ge 2 ] || { echo "hq-publish: $1 needs a value" >&2; usage; }
      case "$1" in
        --name) name="$2";;
        --ledger) ledger="$2";;
        --reports) reports="$2";;
        --denylist) deny+=(--denylist "$2");;
      esac
      shift 2;;
    --build-only) build_only=1; shift;;
    *) echo "hq-publish: unknown argument: $1" >&2; exit 2;;
  esac
done
case "$name" in
  *[!a-z0-9-]*|"") echo "hq-publish: --name must be lowercase letters, digits and dashes" >&2; exit 2;;
esac
[ "${#name}" -ge 3 ] && [ "${#name}" -le 40 ] || { echo "hq-publish: --name must be 3 to 40 characters" >&2; exit 2; }
[ -f "$HQ_PY" ] || { echo "hq-publish: hq-lite not found at $HQ_PY (install it first)" >&2; exit 2; }
[ -f "$HERE/worker.mjs" ] && [ -f "$HERE/wrangler.template.json" ] || { echo "hq-publish: worker files missing" >&2; exit 2; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/public"
args=(--out "$WORK/public" --data-json)
[ -n "$ledger" ] && args+=(--ledger "$ledger")
[ -n "$reports" ] && args+=(--reports "$reports")
python3 "$HQ_PY" "${args[@]}" || { echo "hq-publish: build failed" >&2; exit 2; }
cp "$HERE/worker.mjs" "$WORK/worker.mjs"
sed "s/__HQ_NAME__/$name/" "$HERE/wrangler.template.json" > "$WORK/wrangler.json"

# scan everything that would be uploaded; ANY finding stops here and wrangler is never called
if ! python3 "$HERE/hq_scan.py" "$WORK" "${deny[@]+"${deny[@]}"}"; then
  echo "hq-publish: REFUSED, the scan found the items above. Nothing was deployed." >&2
  exit 1
fi
if [ $build_only -eq 1 ]; then echo "hq-publish: build and scan clean (--build-only, not deployed)"; exit 0; fi
( cd "$WORK" && $WRANGLER deploy ) || { echo "hq-publish: wrangler deploy failed" >&2; exit 1; }
echo "hq-publish: deployed as '$name'. Next: set your sign-in phrase as described in docs/CLOUD-HQ.md"

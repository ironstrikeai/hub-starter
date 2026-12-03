# hq-lite

One page that shows your own tickets, with nothing sent anywhere.

## What it fixes

A ledger is a file. `hq.py` turns it into a single `hq.html` you open from your disk: open
tickets, items waiting on you, recently closed items (with their proof line) and the newest
report file names. The page has no scripts, no links out and no fonts, so it works offline and
shows nothing to anyone but you.

## What you need

- python3, 3.9 or newer
- a ledger file (the `ledger` pattern writes one; any file with the same lines works)

## Install

    ./install.sh --only hq-lite

## Use

    python3 ~/.claude/hubkit/hq-lite/hq.py --out ~/hq
    open ~/hq/hq.html

Options: `--ledger FILE` (default `$LEDGER_PATH` or `$HUBKIT_HOME/state/ledger.jsonl`),
`--reports DIR` (lists the newest file NAMES only, never their contents), `--title TEXT`,
`--data-json` (also write `data.json`, which the `hq-cloud` pattern uses).

Garbled ledger lines are skipped. A missing ledger exits 2 and writes nothing. Every word on the
page is HTML-escaped, so a ticket title cannot run code.

## Test

    bash patterns/hq-lite/test.sh            # 12 tests
    bash patterns/hq-lite/test.sh --mutate   # also breaks each guard and checks the tests notice

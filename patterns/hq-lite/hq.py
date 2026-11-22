#!/usr/bin/env python3
"""hq-lite: turn your own ledger into one static page you can open from disk.

Usage:
  hq.py [--ledger FILE] [--reports DIR] --out DIR [--data-json] [--title TEXT]

Reads your ledger (ledger.jsonl, default $LEDGER_PATH or $HUBKIT_HOME/state/ledger.jsonl) and
writes DIR/hq.html: open tickets, open decisions (items waiting on you), recently closed items,
and the newest report file names. With --data-json it also writes DIR/data.json (same facts,
used by the hq-cloud pattern). The page makes no network calls: no scripts, no links out, no
fonts. Everything printed on it is HTML-escaped. It only reads your files; it never edits the ledger.
Exit 0 = written, 2 = bad input (missing or unreadable ledger, bad output folder).
"""
import argparse
import html
import json
import os
import sys

OPEN = ("open", "active")
WAITING = ("needs-operator", "needs-owner", "needs-user")
DONE = ("done", "dropped")


def default_ledger() -> str:
    if os.environ.get("LEDGER_PATH"):
        return os.environ["LEDGER_PATH"]
    home = os.environ.get("HUBKIT_HOME") or os.path.join(os.path.expanduser("~"), ".claude", "hubkit")
    return os.path.join(home, "state", "ledger.jsonl")


def read_events(path: str) -> list:
    events = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue  # a torn or garbled line never stops the page
            if isinstance(e, dict):
                events.append(e)
    return events


def fold(events: list) -> dict:
    """One record per id, last write wins. Same id with a new title starts a new item."""
    recs = {}
    for e in events:
        eid = e.get("id")
        if not eid or not isinstance(eid, str):
            continue
        rec = recs.setdefault(eid, {"id": eid, "title": "", "status": "open", "owner": "", "proof": [], "ts": None})
        kind = e.get("event")
        if kind == "created":
            if rec["title"] and e.get("title") != rec["title"]:
                rec.update(title="", status="open", proof=[])
            rec["title"] = str(e.get("title") or "")
            rec["owner"] = str(e.get("owner") or rec["owner"])
        elif kind == "status" and e.get("status"):
            rec["status"] = str(e["status"]).strip().lower()
            if e.get("owner"):
                rec["owner"] = str(e["owner"])
            if e.get("proof"):
                rec["proof"].append(str(e["proof"]))
        elif kind == "proof" and e.get("proof"):
            rec["proof"].append(str(e["proof"]))
        if e.get("ts"):
            rec["ts"] = e["ts"]
    return recs


def recent_reports(folder, limit=10) -> list:
    if not folder or not os.path.isdir(folder):
        return []
    items = []
    for name in os.listdir(folder):
        p = os.path.join(folder, name)
        if os.path.isfile(p) and not name.startswith("."):
            items.append((os.path.getmtime(p), name))
    items.sort(reverse=True)
    return [n for _, n in items[:limit]]


def build_data(ledger: str, reports) -> dict:
    recs = [r for r in fold(read_events(ledger)).values() if r["title"]]
    return {
        "open": [r for r in recs if r["status"] in OPEN],
        "waiting": [r for r in recs if r["status"] in WAITING],
        "done": [r for r in recs if r["status"] in DONE][-10:],
        "reports": recent_reports(reports),
    }


def _section(title: str, rows: list) -> str:
    e = html.escape
    if not rows:
        return f"<section><h2>{e(title)}</h2><p class=\"none\">Nothing here.</p></section>"
    lis = []
    for r in rows:
        proof = f"<small>proof: {e(r['proof'][-1])}</small>" if r.get("proof") else ""
        lis.append(f"<li><b>{e(r['id'])}</b> {e(r['title'])} {proof}</li>")
    return f"<section><h2>{e(title)} ({len(rows)})</h2><ul>{''.join(lis)}</ul></section>"


def render(data: dict, title: str) -> str:
    e = html.escape
    rep = "".join(f"<li>{e(n)}</li>" for n in data["reports"]) or "<li class=\"none\">No reports yet.</li>"
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<meta name=\"robots\" content=\"noindex,nofollow\">"
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        f"<title>{e(title)}</title>"
        "<style>body{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:0 auto;padding:1rem;"
        "background:#111;color:#eee}h1{font-size:1.4rem}h2{font-size:1.1rem;margin-top:1.6rem}"
        "li{margin:.3rem 0}small{color:#9aa;display:block}.none{color:#9aa}</style></head><body>"
        f"<h1>{e(title)}</h1>"
        + _section("Open tickets", data["open"])
        + _section("Waiting on you", data["waiting"])
        + _section("Recently closed", data["done"])
        + f"<section><h2>Recent reports</h2><ul>{rep}</ul></section>"
        "</body></html>\n"
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build a static HQ page from your ledger.")
    ap.add_argument("--ledger")
    ap.add_argument("--reports")
    ap.add_argument("--out", required=True)
    ap.add_argument("--data-json", action="store_true")
    ap.add_argument("--title", default="My HQ")
    a = ap.parse_args(argv)
    ledger = a.ledger or default_ledger()
    if not os.path.isfile(ledger):
        print(f"hq: ledger not found: {ledger}", file=sys.stderr)
        return 2
    try:
        data = build_data(ledger, a.reports)
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "hq.html"), "w", encoding="utf-8") as f:
            f.write(render(data, a.title))
        if a.data_json:
            with open(os.path.join(a.out, "data.json"), "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
    except OSError as ex:
        print(f"hq: cannot read or write: {ex}", file=sys.stderr)
        return 2
    print(f"hq: wrote {os.path.join(a.out, 'hq.html')} ({len(data['open'])} open, {len(data['waiting'])} waiting)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

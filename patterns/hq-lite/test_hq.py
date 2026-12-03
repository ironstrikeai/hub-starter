#!/usr/bin/env python3
"""Tests for hq-lite. Synthetic ledger only. Run: python3 test_hq.py (via test.sh, in a scratch HOME)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HQ = os.environ.get("HQ") or os.path.join(HERE, "hq.py")

TITLES = ["Plan the garden", "Fix the leaky tap", "Write the club newsletter", "Book the dentist", "Sort the photos"]


def ledger_lines():
    ev = []
    for i, t in enumerate(TITLES, 1):
        ev.append({"event": "created", "id": f"T-{i}", "title": t, "ts": f"2026-01-0{i}T00:00:00Z"})
    ev.append({"event": "status", "id": "T-2", "status": "active", "owner": "me"})
    ev.append({"event": "status", "id": "T-3", "status": "needs-operator"})
    ev.append({"event": "status", "id": "T-4", "status": "done", "proof": "receipt saved"})
    return ev


def run(ledger_text, *extra):
    d = tempfile.mkdtemp()
    lp = os.path.join(d, "ledger.jsonl")
    with open(lp, "w") as f:
        f.write(ledger_text)
    out = os.path.join(d, "out")
    r = subprocess.run([sys.executable, HQ, "--ledger", lp, "--out", out, *extra], capture_output=True, text=True)
    page = os.path.join(out, "hq.html")
    text = None
    if os.path.exists(page):
        with open(page) as pf:
            text = pf.read()
    return r, text, out


def jl(events):
    return "".join(json.dumps(e) + "\n" for e in events)


class Hq(unittest.TestCase):
    def test_all_five_titles_render(self):
        r, page, _ = run(jl(ledger_lines()))
        self.assertEqual(r.returncode, 0, r.stderr)
        for t in TITLES:
            self.assertIn(t, page)

    def test_sections_by_status(self):
        _, page, _ = run(jl(ledger_lines()))
        self.assertRegex(page, r"Open tickets \(3\)")  # T-1 open, T-2 active, T-5 open
        self.assertRegex(page, r"Waiting on you \(1\)")
        self.assertRegex(page, r"Recently closed \(1\)")
        self.assertIn("proof: receipt saved", page)

    def test_only_the_kit_waiting_status_counts_and_no_private_names_ship(self):
        # needs-operator is the only waiting status the kit's ledger defines
        ev = ledger_lines() + [{"event": "status", "id": "T-5", "status": "needs-" + "al" + "der"}]
        _, page, _ = run(jl(ev))
        self.assertRegex(page, r"Waiting on you \(1\)")
        with open(HQ) as f:
            src = f.read().lower()
        for word in ("al" + "der", "needs-" + "user"):
            self.assertNotIn(word, src)

    def test_no_network_no_script_no_link(self):
        _, page, _ = run(jl(ledger_lines()))
        self.assertNotIn("fetch(", page)
        self.assertNotRegex(page, r"https?:|//[a-z]")
        self.assertNotRegex(page.lower(), r"<script|<a |<img|<link|src=|href=|@import|url\(")

    def test_html_in_title_is_escaped(self):
        evil = "<script>alert(1)</script><img src=x onerror=y>"
        _, page, _ = run(jl([{"event": "created", "id": "T-9", "title": evil}]))
        self.assertNotIn("<script>", page)
        self.assertNotIn("<img", page)
        self.assertIn("&lt;script&gt;", page)

    def test_torn_and_garbled_lines_do_not_stop_the_page(self):
        text = jl(ledger_lines()[:2]) + "{not json\n\n[1,2]\n\"str\"\n" + jl([{"event": "created", "id": "T-7", "title": "Survivor"}])
        r, page, _ = run(text)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Survivor", page)

    def test_reused_id_with_new_title_does_not_inherit_status(self):
        ev = [{"event": "created", "id": "T-1", "title": "Old"}, {"event": "status", "id": "T-1", "status": "done", "proof": "p"},
              {"event": "created", "id": "T-1", "title": "New"}]
        _, page, _ = run(jl(ev))
        self.assertRegex(page, r"Open tickets \(1\)")
        self.assertNotIn("proof: p", page)

    def test_missing_ledger_exits_2(self):
        r = subprocess.run([sys.executable, HQ, "--ledger", "/nonexistent/x.jsonl", "--out", tempfile.mkdtemp()], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)

    def test_empty_ledger_renders_empty_page(self):
        r, page, _ = run("")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Nothing here.", page)

    def test_data_json_only_with_flag_and_matches(self):
        _, _, out = run(jl(ledger_lines()))
        self.assertFalse(os.path.exists(os.path.join(out, "data.json")))
        _, _, out = run(jl(ledger_lines()), "--data-json")
        data = json.load(open(os.path.join(out, "data.json")))
        self.assertEqual(sorted(r["title"] for r in data["open"]), sorted([TITLES[0], TITLES[1], TITLES[4]]))

    def test_reports_list_names_only(self):
        d = tempfile.mkdtemp()
        for n in ("a-report.md", "b-report.md"):
            open(os.path.join(d, n), "w").write("SECRET BODY TEXT")
        r, page, _ = run(jl(ledger_lines()), "--reports", d)
        self.assertIn("a-report.md", page)
        self.assertNotIn("SECRET BODY TEXT", page)

    def test_title_arg_is_escaped(self):
        _, page, _ = run(jl(ledger_lines()), "--title", "<b>x</b>")
        self.assertNotIn("<b>x</b>", page)


if __name__ == "__main__":
    unittest.main(verbosity=1)

#!/usr/bin/env python3
"""Tests for hq-publish.sh and hq_scan.py. Synthetic ledger; wrangler is a stub that records calls.
Planted leak strings are built at run time. Run via test.sh (scratch HOME)."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLISH = os.environ.get("PUBLISH") or os.path.join(HERE, "hq-publish.sh")
SCAN = os.environ.get("SCAN") or os.path.join(HERE, "hq_scan.py")

FAKE_NAME = "Zorblax" + "Quenby"                  # invented, stands for a real person's name
PLANTS = [
    ("email", "reach me at " + "pat" + "@" + "example-mail.org"),
    ("id", "acct " + "0123456789abcdef" * 2),
    ("host", "see my-hq." + "workers" + ".dev"),
    ("sec" + "ret", "key " + "sk" + "-" + "A1b2C3d4E5f6G7h8I9j0"),
    ("path", "file " + "/Users/" + "somebody/notes.txt"),
    ("deny", "call " + "zorblax quenby" + " tomorrow"),
]


def ledger_text(extra_title=None):
    ev = [{"event": "created", "id": f"T-{i}", "title": t} for i, t in enumerate(["Plan the garden", "Fix the tap"], 1)]
    if extra_title:
        ev.append({"event": "created", "id": "T-9", "title": extra_title})
    return "".join(json.dumps(e) + "\n" for e in ev)


def read(p):
    with open(p) as f:
        return f.read()


class Env:
    def __init__(self, extra_title=None):
        self.d = tempfile.mkdtemp()
        self.ledger = os.path.join(self.d, "ledger.jsonl")
        with open(self.ledger, "w") as f:
            f.write(ledger_text(extra_title))
        self.deny = os.path.join(self.d, "deny.txt")
        with open(self.deny, "w") as f:
            f.write("# my own never-online words\n" + FAKE_NAME + "\n")
        self.log = os.path.join(self.d, "wrangler.log")
        self.stub = os.path.join(self.d, "wrangler-stub.sh")
        with open(self.stub, "w") as f:
            f.write('#!/bin/sh\necho "$@" >> "%s"\nls >> "%s"\n' % (self.log, self.log))
        os.chmod(self.stub, os.stat(self.stub).st_mode | stat.S_IXUSR)

    def publish(self, *args):
        env = dict(os.environ, WRANGLER=self.stub)
        return subprocess.run(["bash", PUBLISH, "--ledger", self.ledger, "--denylist", self.deny, *args], capture_output=True, text=True, env=env)

    def called(self):
        return os.path.exists(self.log)


class Publish(unittest.TestCase):
    def test_clean_bundle_deploys_once_with_the_right_files(self):
        e = Env()
        r = e.publish("--name", "my-hq")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        log = read(e.log)
        self.assertEqual(log.count("deploy"), 1)
        for f in ("worker.mjs", "wrangler.json", "public"):
            self.assertIn(f, log)

    def test_build_only_never_calls_wrangler(self):
        e = Env()
        r = e.publish("--name", "my-hq", "--build-only")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(e.called())

    def test_every_planted_leak_blocks_and_wrangler_is_not_called(self):
        for cat, text in PLANTS:
            e = Env(extra_title=text)
            r = e.publish("--name", "my-hq")
            self.assertEqual(r.returncode, 1, f"{cat}: expected refusal\n{r.stdout}{r.stderr}")
            self.assertFalse(e.called(), f"{cat}: wrangler must not run")
            self.assertIn("REFUSED", r.stderr)
            self.assertNotIn(FAKE_NAME, r.stdout + r.stderr)
            self.assertNotIn("A1b2C3", r.stdout + r.stderr)

    def test_planted_name_in_a_report_filename_blocks(self):
        e = Env()
        rd = os.path.join(e.d, "reports")
        os.makedirs(rd)
        with open(os.path.join(rd, FAKE_NAME.lower() + "-notes.md"), "w") as f:
            f.write("x")
        r = e.publish("--name", "my-hq", "--reports", rd)
        self.assertEqual(r.returncode, 1)
        self.assertFalse(e.called())

    def test_name_split_by_punctuation_still_blocks(self):
        for t in ("ask Zorblax-Quenby about it", "ZORBLAX_QUENBY", "z o r b l a x   q u e n b y"):
            e = Env(extra_title=t)
            self.assertEqual(e.publish("--name", "my-hq").returncode, 1, t)

    def test_bad_names_and_args_exit_2_and_never_deploy(self):
        for bad in ["", "AB", "a", "My_HQ", "x" * 41, "a b c", "../x", "name;rm"]:
            e = Env()
            r = e.publish("--name", bad)
            self.assertEqual(r.returncode, 2, repr(bad))
            self.assertFalse(e.called())
        self.assertEqual(Env().publish("--bogus").returncode, 2)

    def test_missing_ledger_does_not_deploy(self):
        e = Env()
        os.remove(e.ledger)
        r = e.publish("--name", "my-hq")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(e.called())

    def test_unreadable_denylist_fails_closed(self):
        e = Env()
        os.remove(e.deny)
        r = e.publish("--name", "my-hq")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(e.called())

    def test_trailing_value_flag_exits_2_with_usage_and_does_not_hang(self):
        for flag in ("--name", "--ledger", "--reports", "--denylist"):
            e = Env()
            args = ["bash", PUBLISH, "--name", "my-hq", flag] if flag != "--name" else ["bash", PUBLISH, flag]
            try:
                r = subprocess.run(args, capture_output=True, text=True, timeout=10, env=dict(os.environ, WRANGLER=e.stub))
            except subprocess.TimeoutExpired:
                self.fail(f"{flag} as the last argument hangs")
            self.assertEqual(r.returncode, 2, flag)
            self.assertIn("usage", r.stderr)
            self.assertFalse(e.called())

    def test_denylist_with_no_usable_terms_refuses_and_never_deploys(self):
        for body in ("# only a comment\n", "", "3M\n", "ab\n# x\n", "---\n"):
            e = Env()
            with open(e.deny, "w") as f:
                f.write(body)
            r = e.publish("--name", "my-hq")
            self.assertEqual(r.returncode, 1, repr(body) + r.stdout + r.stderr)
            self.assertFalse(e.called(), repr(body))
            self.assertIn("denylist", r.stderr)

    def test_denylist_with_one_dropped_short_term_is_loud(self):
        e = Env()
        with open(e.deny, "w") as f:
            f.write(FAKE_NAME + "\n3M\n")
        r = e.publish("--name", "my-hq")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(e.called())
        self.assertIn("under 3 letters", r.stderr)

    def test_good_denylist_reports_its_term_count(self):
        e = Env()
        r = e.publish("--name", "my-hq", "--build-only")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 denylist terms loaded", r.stdout)

    def test_setup_doc_names_the_worker_for_the_secret_and_explains_v020(self):
        doc = os.path.join(HERE, "..", "..", "docs", "CLOUD-HQ.md")
        if not os.path.exists(doc):
            self.skipTest("doc not in this layout")
        text = read(doc)
        self.assertIn("wrangler secret put PASSCODE --name my-hq", text)
        self.assertIn("git checkout v0.2.0", text)
        self.assertIn("--only ledger,hq-lite,hq-cloud", text)

    def test_script_never_touches_login_files(self):
        text = read(PUBLISH)
        for needle in ("API_" + "TOKEN", "CLOUDFLARE_" + "API", ".wrangler/config", "oauth", "printenv", "curl"):
            self.assertNotIn(needle, text)


class Scan(unittest.TestCase):
    def run_scan(self, text, deny_terms=None):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "page.html"), "w") as f:
            f.write(text)
        args = [sys.executable, SCAN, d]
        if deny_terms:
            dl = os.path.join(tempfile.mkdtemp(), "deny.txt")
            with open(dl, "w") as f:
                f.write("\n".join(deny_terms))
            args += ["--denylist", dl]
        return subprocess.run(args, capture_output=True, text=True)

    def test_synthetic_fixture_reads_zero(self):
        r = self.run_scan("<li>Plan the garden</li><li>Fix the tap v0.1.0 2026-01-01T00:00:00Z</li>", [FAKE_NAME])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("0 findings", r.stdout)

    def test_planted_fake_name_fails(self):
        r = self.run_scan("<li>Ask " + FAKE_NAME + "</li>", [FAKE_NAME])
        self.assertEqual(r.returncode, 1)
        self.assertNotIn(FAKE_NAME, r.stdout)

    def test_each_category_fails(self):
        for cat, text in PLANTS:
            r = self.run_scan(text, [FAKE_NAME])
            self.assertEqual(r.returncode, 1, cat)
            self.assertIn(cat, r.stdout)

    def test_empty_or_missing_folder_fails_closed(self):
        self.assertEqual(subprocess.run([sys.executable, SCAN, tempfile.mkdtemp()], capture_output=True).returncode, 2)
        self.assertEqual(subprocess.run([sys.executable, SCAN, "/nonexistent/zz"], capture_output=True).returncode, 2)

    def test_name_split_across_lines_fails(self):
        self.assertEqual(self.run_scan("Zorblax\nQuenby", [FAKE_NAME]).returncode, 1)

    def test_short_hex_and_version_numbers_are_fine(self):
        r = self.run_scan("build abc1234 v0.2.0 color #e8590c width 1100", [FAKE_NAME])
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)

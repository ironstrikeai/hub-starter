#!/usr/bin/env python3
"""Tests for the artifact scrub gate. Planted strings are assembled from pieces so this file stays clean."""
import io
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCAN = os.path.join(HERE, "scan_artifacts.py")
BUILD = os.path.join(HERE, "build_marketplace.py")

PLANTS = {
    "home-path": "cfg = '/Us" + "ers/jdoe/projects/x'\n",
    "personal-email": "contact = 'jd" + "oe@gma" + "il.com'\n",
    "ticket-id": "# see L" + "-7751 for why\n",
    "day-job-term": "# deal room for Zorblat" + " Holdings\n",
    "key-shape": "KEY = 'sk-" + "ant-" + "A1b2C3d4E5f6G7h8I9j0'\n",
    "git-identity": "author = Quentin" + " Fakename\n",
}
DENY = "Zorblat" + " Holdings\nQuentin" + " Fakename\n"


def make_zip(path, members):
    with zipfile.ZipFile(path, "w") as z:
        for name, body in members.items():
            z.writestr(name, body)


def run(args):
    r = subprocess.run([sys.executable, SCAN] + args, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="scanart-")
        self.deny = os.path.join(self.d, "deny.txt")
        with open(self.deny, "w") as f:
            f.write(DENY)

    def zip_with(self, body, name="hooks/a.py"):
        p = os.path.join(self.d, "p.zip")
        make_zip(p, {"plugin.json": "{}\n", name: body})
        return p

    def test_clean_zip_passes(self):
        rc, out, _ = run(["--denylist", self.deny, self.zip_with("print('hello')\n")])
        self.assertEqual((rc, out), (0, ""))

    def test_each_planted_string_fails(self):
        for cat, body in PLANTS.items():
            with self.subTest(cat):
                rc, out, err = run(["--denylist", self.deny, self.zip_with(body)])
                self.assertEqual(rc, 1, cat)
                self.assertIn("p.zip!hooks/a.py:1 ", out)
                # output names file:line and a category only, never the matched text
                for needle in ("jdoe", "Quentin", "Zorblat", "7751", "A1b2C3"):
                    self.assertNotIn(needle, out + err)

    def test_worker_bundle_file_and_dir(self):
        w = os.path.join(self.d, "bundle")
        os.makedirs(os.path.join(w, "src"))
        with open(os.path.join(w, "src", "worker.mjs"), "w") as f:
            f.write("export default {};\n" + PLANTS["home-path"])
        rc, out, _ = run([w])
        self.assertEqual(rc, 1)
        self.assertIn("src/worker.mjs:2 path-leak", out)
        rc, _, _ = run([os.path.join(w, "src", "worker.mjs")])
        self.assertEqual(rc, 1)

    def test_hostile_zips(self):
        cases = {
            "traversal": ({"../evil.py": "x=1\n"}, "zip-path"),
            "absolute": ({"/etc/x.py": "x=1\n"}, "zip-path"),
            "binary": ({"a.bin": "ab\x00cd"}, "binary"),
            "leak in member name": ({"/Us" + "ers/jdoe/a.py": "x=1\n"}, "path-leak"),
        }
        for k, (members, cat) in cases.items():
            with self.subTest(k):
                p = os.path.join(self.d, "h.zip")
                make_zip(p, members)
                rc, out, _ = run([p])
                self.assertEqual(rc, 1)
                self.assertIn(cat, out)

    def test_private_term_in_a_member_name(self):
        p = os.path.join(self.d, "m.zip")
        make_zip(p, {"notes-zorblat-holdings.md": "clean body\n"})
        rc, out, _ = run(["--denylist", self.deny, p])
        self.assertEqual(rc, 1)
        self.assertIn("m.zip!notes-zorblat-holdings.md:0 denylist", out)

    def test_nested_zip_and_corrupt_and_missing(self):
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as z:
            z.writestr("deep.py", PLANTS["key-shape"])
        p = os.path.join(self.d, "n.zip")
        make_zip(p, {"inner.zip": inner.getvalue()})
        rc, out, _ = run([p])
        self.assertEqual(rc, 1)
        self.assertIn("n.zip!inner.zip!deep.py:1 secret", out)
        bad = os.path.join(self.d, "bad.zip")
        with open(bad, "wb") as f:
            f.write(b"not a zip")
        rc, out, _ = run([bad])
        self.assertEqual(rc, 1)
        self.assertIn("unreadable", out)
        rc, _, _ = run([os.path.join(self.d, "nope.zip")])
        self.assertEqual(rc, 2)
        rc, _, _ = run([])
        self.assertEqual(rc, 2)

    def test_unreadable_denylist_fails_closed(self):
        rc, _, _ = run(["--denylist", os.path.join(self.d, "missing.txt"), self.zip_with("x=1\n")])
        self.assertEqual(rc, 2)

    def test_build_fails_and_ships_nothing_on_a_leak(self):
        # a deny term that the real build output contains makes the build gate fail and removes dist
        out = os.path.join(self.d, "build")
        deny = os.path.join(self.d, "d2.txt")
        with open(deny, "w") as f:
            f.write("ledger\n")      # real kit content, so the gate must trip
        env = dict(os.environ, HUBSTARTER_DENYLIST=deny)
        r = subprocess.run([sys.executable, BUILD, "--out", out], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("scrub gate FAILED", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(out, "dist")))
        r = subprocess.run([sys.executable, BUILD, "--out", out], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(os.path.join(out, "dist", "kit-core.zip")))


if __name__ == "__main__":
    unittest.main()

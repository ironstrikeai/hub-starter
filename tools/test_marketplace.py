#!/usr/bin/env python3
"""Tests for tools/build_marketplace.py (kit patterns -> Claude Code plugins).

Run: python3 tools/test_marketplace.py        (needs the `claude` CLI for the validate/install tests;
without it those tests print SKIP, and REQUIRE_CLAUDE=1 turns the skip into a failure)
Every install test runs in a throwaway HOME and CLAUDE_CONFIG_DIR: the real ~/.claude is never touched.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import build_marketplace as bm  # noqa: E402

CLAUDE = shutil.which("claude")
SCRATCH = tempfile.mkdtemp(prefix="kit-mkt-")


def build_to(name):
    out = os.path.join(SCRATCH, name)
    bm.build(out)
    return out


def load_manifest(out):
    return json.load(open(os.path.join(out, "dist", "manifest.json")))


def need_claude(tc):
    if not CLAUDE:
        if os.environ.get("REQUIRE_CLAUDE") == "1":
            tc.fail("claude CLI not found and REQUIRE_CLAUDE=1")
        tc.skipTest("SKIP: claude CLI not installed")


def claude_env(home):
    env = dict(os.environ)
    env["HOME"] = home
    env["CLAUDE_CONFIG_DIR"] = os.path.join(home, ".claude")
    return env


def run_claude(home, *args, timeout=240):
    return subprocess.run([CLAUDE] + list(args), capture_output=True, text=True, env=claude_env(home), timeout=timeout)


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = build_to("a")
        cls.man = load_manifest(cls.out)

    def test_six_plugins_core_first_others_depend_on_core(self):
        names = [p["plugin"] for p in self.man["plugins"]]
        self.assertEqual(names[0], "kit-core")
        self.assertEqual(len(names), 6)
        for p in self.man["plugins"]:
            if p["plugin"] == "kit-core":
                self.assertEqual(p["dependencies"], [])
            else:
                self.assertEqual(p["dependencies"], ["kit-core"], p["plugin"])
                pj = json.load(open(os.path.join(self.out, "plugins", p["plugin"], ".claude-plugin", "plugin.json")))
                self.assertEqual(pj["dependencies"], ["kit-core"], "plugin.json must carry the dependency")

    def test_packs_match_the_picker_catalog_rows(self):
        packs = json.load(open(os.path.join(ROOT, "kit", "packs.json")))["packs"]
        self.assertEqual([p["plugin"] for p in packs], [p["plugin"] for p in self.man["plugins"]])
        for p in self.man["plugins"]:
            self.assertTrue(p["part_id"] and p["patterns"], p)

    def test_manifest_sha_and_size_match_the_zip_bytes(self):
        for p in self.man["plugins"]:
            data = open(os.path.join(self.out, "dist", p["zip"]), "rb").read()
            self.assertEqual(hashlib.sha256(data).hexdigest(), p["sha256"])
            self.assertEqual(len(data), p["size"])

    def test_same_input_gives_same_zip_bytes(self):
        import time
        time.sleep(2.2)          # zip timestamps have 2-second resolution: a clock-stamped zip must differ
        again = load_manifest(build_to("b"))
        self.assertEqual([(p["plugin"], p["sha256"]) for p in self.man["plugins"]],
                         [(p["plugin"], p["sha256"]) for p in again["plugins"]])

    def test_zip_hygiene_no_tests_no_escape_paths_plugin_json_at_top(self):
        for p in self.man["plugins"]:
            with zipfile.ZipFile(os.path.join(self.out, "dist", p["zip"])) as z:
                names = z.namelist()
            self.assertIn(".claude-plugin/plugin.json", names)
            for n in names:
                self.assertFalse(n.startswith("/") or ".." in n.split("/"), n)
                base = os.path.basename(n)
                self.assertFalse(base.startswith("test_") or base == "test.sh" or n.endswith(".pyc") or "__pycache__" in n, n)

    def test_every_hook_uses_plugin_root_and_points_at_a_shipped_file(self):
        seen = 0
        for p in self.man["plugins"]:
            hp = os.path.join(self.out, "plugins", p["plugin"], "hooks", "hooks.json")
            if not os.path.isfile(hp):
                continue
            for event, groups in json.load(open(hp))["hooks"].items():
                for g in groups:
                    for h in g["hooks"]:
                        seen += 1
                        cmd = h["command"]
                        self.assertNotIn("HUBKIT_HOME", cmd)
                        self.assertIn('"${CLAUDE_PLUGIN_ROOT}/hubkit/', cmd)
                        rel = cmd.split("${CLAUDE_PLUGIN_ROOT}/")[1].split('"')[0]
                        self.assertTrue(os.path.isfile(os.path.join(self.out, "plugins", p["plugin"], rel)), cmd)
                        script = cmd.split('_run.py" ')[1].split(";")[0]
                        self.assertTrue(os.path.isfile(os.path.join(self.out, "plugins", p["plugin"], "hubkit", script)), cmd)
                        self.assertTrue(cmd.endswith("; done; exit 0"), cmd)   # no interpreter found = silent exit 0
        self.assertGreaterEqual(seen, 6, "ledger, memory x2, report-gate, model-guard, dup-worker should all be wired")

    def test_matchers_equal_the_doctors(self):
        src = open(os.path.join(ROOT, "patterns", "doctor", "doctor.py")).read()
        line = [ln for ln in src.splitlines() if ln.startswith("MATCHERS = ")][0]
        self.assertEqual(eval(line.split("=", 1)[1]), bm.MATCHERS)  # noqa: S307 (our own file, a dict literal)
        guard = json.load(open(os.path.join(self.out, "plugins", "kit-capped-builder", "hooks", "hooks.json")))
        self.assertEqual(guard["hooks"]["PreToolUse"][0]["matcher"], "Agent|Task|Workflow")

    def test_agents_land_in_agents_dir(self):
        self.assertTrue(os.path.isfile(os.path.join(self.out, "plugins", "kit-core", "agents", "bug-gate.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.out, "plugins", "kit-capped-builder", "agents", "builder.md")))

    def test_refuses_pattern_whose_dependency_is_unreachable(self):
        patterns = bm.load_patterns()
        packs = json.load(open(os.path.join(ROOT, "kit", "packs.json")))
        packs["packs"][1]["depends_on"] = []          # many-chats loses kit-core; lane-lock etc need ledger
        with self.assertRaises(bm.Refuse):
            bm.plan(packs, patterns)

    def test_refuses_bad_hook_shapes(self):
        for bad in ("python3 ~/x.py", "python3 $HUBKIT_HOME/../x.py", "python3 $HUBKIT_HOME/a b.py",
                    "$HUBKIT_HOME/a/x.py", "python3 $HUBKIT_HOME//etc/x.py", "python3 $HUBKIT_HOME/a\\x.py", ""):
            with self.assertRaises(bm.Refuse, msg=bad):
                bm.convert_hook(bad)
        self.assertEqual(bm.convert_hook("python3 $HUBKIT_HOME/ledger/h.py")[0],
                         'python3 "${CLAUDE_PLUGIN_ROOT}/hubkit/ledger/h.py"')


class WithClaude(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = build_to("c")

    def test_validate_strict_every_plugin_and_the_marketplace(self):
        need_claude(self)
        r = run_claude(SCRATCH, "plugin", "validate", "--strict", os.path.join(self.out, "marketplace"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for p in load_manifest(self.out)["plugins"]:
            r = run_claude(SCRATCH, "plugin", "validate", "--strict", os.path.join(self.out, "plugins", p["plugin"]))
            self.assertEqual(r.returncode, 0, p["plugin"] + "\n" + r.stdout + r.stderr)

    def test_install_each_pack_hooks_run_doctor_passes_uninstall_clears(self):
        need_claude(self)
        for p in load_manifest(self.out)["plugins"]:
            with self.subTest(plugin=p["plugin"]):
                home = tempfile.mkdtemp(prefix="home-", dir=SCRATCH)
                os.makedirs(os.path.join(home, ".claude"))
                mp = os.path.join(self.out, "marketplace")
                r = run_claude(home, "plugin", "marketplace", "add", mp)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                r = run_claude(home, "plugin", "install", p["plugin"] + "@ironstrike-kit")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                inst = json.load(open(os.path.join(home, ".claude", "plugins", "installed_plugins.json")))["plugins"]
                keys = sorted(k for k in inst if k.endswith("@ironstrike-kit"))
                want = sorted(["kit-core@ironstrike-kit", p["plugin"] + "@ironstrike-kit"])
                self.assertEqual(keys, sorted(set(want)), "dependency must come in with the pack")
                roots = [inst[k][0]["installPath"] for k in keys]
                for root in roots:
                    self.assertTrue(root.startswith(home), "installed outside the throwaway HOME: " + root)
                # doctor in plugin mode
                args = [sys.executable, "-I", os.path.join(ROOT, "patterns", "doctor", "doctor.py")]
                for root in roots:
                    args += ["--plugin-root", root]
                d = subprocess.run(args, capture_output=True, text=True, env=claude_env(home))
                self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
                self.assertNotIn("FAIL", d.stdout)
                # run every installed hook command the way Claude Code would (stdin = hook json), HOME throwaway
                for root in roots:
                    hp = os.path.join(root, "hooks", "hooks.json")
                    if not os.path.isfile(hp):
                        continue
                    for groups in json.load(open(hp))["hooks"].values():
                        for g in groups:
                            for h in g["hooks"]:
                                env = claude_env(home)
                                env["CLAUDE_PLUGIN_ROOT"] = root
                                res = subprocess.run(["/bin/sh", "-c", h["command"]], input="{}", capture_output=True,
                                                     text=True, env=env, timeout=30, cwd=home)
                                self.assertNotIn("Traceback", res.stderr, h["command"] + res.stderr)
                                self.assertNotIn(res.returncode, (127, 126), h["command"] + res.stderr)
                # uninstall leaves nothing enabled
                for key in reversed(keys):
                    run_claude(home, "plugin", "uninstall", key)
                run_claude(home, "plugin", "marketplace", "remove", "ironstrike-kit")
                inst = json.load(open(os.path.join(home, ".claude", "plugins", "installed_plugins.json")))["plugins"]
                self.assertEqual([k for k in inst if k.endswith("@ironstrike-kit")], [])

    def test_doctor_plugin_mode_fails_when_dependency_or_script_is_gone(self):
        doctor = os.path.join(ROOT, "patterns", "doctor", "doctor.py")
        many = os.path.join(self.out, "plugins", "kit-many-chats")
        d = subprocess.run([sys.executable, "-I", doctor, "--plugin-root", many], capture_output=True, text=True)
        self.assertEqual(d.returncode, 1, "kit-many-chats alone (no kit-core) must fail")
        self.assertIn("kit-core", d.stdout)
        broken = os.path.join(SCRATCH, "broken-core")
        shutil.copytree(os.path.join(self.out, "plugins", "kit-core"), broken)
        os.remove(os.path.join(broken, "hubkit", "ledger", "ledger-banner-hook.py"))
        d = subprocess.run([sys.executable, "-I", doctor, "--plugin-root", broken], capture_output=True, text=True)
        self.assertEqual(d.returncode, 1, d.stdout)
        self.assertIn("hook script missing or broken", d.stdout)


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)

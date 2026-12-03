#!/usr/bin/env python3
"""Windows-safe hooks: run EVERY plugin hook the way Claude Code on Windows would (Git Bash + Python).

Windows-like environment built for each run:
- PATH holds ONE folder with only `python` (no python3, no zsh, osascript, launchctl, vm_stat, pmset, sips, ps ...)
- no HOME (only USERPROFILE), HUBKIT_ASSUME_WINDOWS=1, and `import fcntl` fails as it does on Windows
- the hook JSON on stdin for its event
Each hook must exit 0 and print NOTHING on stderr. Also: no interpreter at all = exit 0 silent, and a hook
the user already runs from their own settings.json exits 0 silent (no double run).
Stdlib only.
"""
import json
import os
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_marketplace as bm  # noqa: E402

PAYLOADS = {
    "UserPromptSubmit": {"hook_event_name": "UserPromptSubmit", "prompt": "hello", "session_id": "s1", "cwd": "C:\\Users\\x"},
    "SubagentStop": {"hook_event_name": "SubagentStop", "session_id": "s1", "transcript_path": "C:\\nope\\t.jsonl", "stop_hook_active": False},
    "PreCompact": {"hook_event_name": "PreCompact", "session_id": "s1", "transcript_path": "C:\\nope\\t.jsonl", "trigger": "auto"},
    "SessionStart": {"hook_event_name": "SessionStart", "session_id": "s1", "source": "compact"},
    "PreToolUse": {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Agent",
                   "tool_input": {"subagent_type": "general-purpose", "description": "x", "model": "sonnet", "prompt": "do a thing"}},
}


def hooks_of(out):
    for plugin in sorted(os.listdir(os.path.join(out, "plugins"))):
        hp = os.path.join(out, "plugins", plugin, "hooks", "hooks.json")
        if os.path.isfile(hp):
            for event, groups in json.load(open(hp))["hooks"].items():
                for g in groups:
                    for h in g["hooks"]:
                        yield plugin, event, h["command"]


class WindowsHooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="kit-win-")
        cls.out = os.path.join(cls.tmp, "out")
        bm.build(cls.out)
        cls.bin = os.path.join(cls.tmp, "bin")
        os.makedirs(cls.bin)
        os.symlink(sys.executable, os.path.join(cls.bin, "python"))
        cls.empty = os.path.join(cls.tmp, "emptybin")
        os.makedirs(cls.empty)
        cls.shim = os.path.join(cls.tmp, "shim")
        os.makedirs(cls.shim)
        with open(os.path.join(cls.shim, "sitecustomize.py"), "w") as f:
            f.write("import sys\nfor m in ('fcntl','pwd','grp','termios','resource'):\n    sys.modules[m] = None\n")
        cls.profile = os.path.join(cls.tmp, "profile")
        os.makedirs(cls.profile)

    def env(self, plugin, path):
        e = {"PATH": path, "USERPROFILE": self.profile, "HUBKIT_ASSUME_WINDOWS": "1",
             "PYTHONPATH": self.shim, "PYTHONDONTWRITEBYTECODE": "1",
             "CLAUDE_PLUGIN_ROOT": os.path.join(self.out, "plugins", plugin), "SYSTEMROOT": "C:\\Windows"}
        return e

    def run_hook(self, plugin, event, cmd, path=None):
        return subprocess.run(["/bin/sh", "-c", cmd], input=json.dumps(PAYLOADS[event]), capture_output=True, text=True,
                              env=self.env(plugin, self.bin if path is None else path), timeout=60)

    def test_fcntl_really_missing(self):
        r = subprocess.run([sys.executable, "-c", "import fcntl"], env={"PYTHONPATH": self.shim}, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0, "the Windows-like env must make `import fcntl` fail")

    def test_every_hook_exits_0_with_no_stderr(self):
        n = 0
        for plugin, event, cmd in hooks_of(self.out):
            n += 1
            r = self.run_hook(plugin, event, cmd)
            self.assertEqual((r.returncode, r.stderr), (0, ""), "%s %s -> rc=%s stderr=%r" % (plugin, cmd[-60:], r.returncode, r.stderr))
        self.assertGreaterEqual(n, 6)

    def test_hooks_really_run_not_just_swallowed(self):
        # Same Windows-like env but WITHOUT the "swallow errors" mode: a hook that cannot import would crash with a traceback here.
        for plugin, event, cmd in hooks_of(self.out):
            e = self.env(plugin, self.bin)
            del e["HUBKIT_ASSUME_WINDOWS"]
            r = subprocess.run(["/bin/sh", "-c", cmd], input=json.dumps(PAYLOADS[event]), capture_output=True, text=True, env=e, timeout=60)
            self.assertNotIn("Traceback", r.stderr, plugin + cmd[-50:])
            self.assertEqual((r.returncode, r.stderr), (0, ""), plugin + cmd[-50:])

    def test_no_python_at_all_is_silent_exit_0(self):
        for plugin, event, cmd in hooks_of(self.out):
            r = self.run_hook(plugin, event, cmd, path=self.empty)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""), plugin + cmd[-40:])

    def test_hostile_stdin_never_errors(self):
        for plugin, event, cmd in hooks_of(self.out):
            for junk in ("", "not json", "{", "[]", "null", '{"tool_input": 7}', "\xff\xfe", "x" * 100000):
                r = subprocess.run(["/bin/sh", "-c", cmd], input=junk, capture_output=True, text=True,
                                   env=self.env(plugin, self.bin), timeout=60)
                if "model-guard" in cmd or "report-gate" in cmd:   # guards fail closed (exit 2 + message) on a payload they cannot read; never a traceback
                    self.assertIn(r.returncode, (0, 2))
                    self.assertNotIn("Traceback", r.stderr + r.stdout)
                    continue
                self.assertEqual((r.returncode, r.stderr), (0, ""), "%s junk=%r rc=%s err=%r" % (cmd[-40:], junk[:12], r.returncode, r.stderr))

    def test_same_name_hook_in_user_settings_is_skipped(self):
        os.makedirs(os.path.join(self.profile, ".claude"), exist_ok=True)
        sp = os.path.join(self.profile, ".claude", "settings.json")
        with open(sp, "w") as f:
            json.dump({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python ~/.claude/hooks/ledger-banner-hook.py"}]}]}}, f)
        try:
            for plugin, event, cmd in hooks_of(self.out):
                if "ledger-banner-hook.py" in cmd:
                    r = self.run_hook(plugin, event, cmd)
                    self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
                    return
            self.fail("ledger banner hook not found")
        finally:
            os.remove(sp)

    def test_real_model_guard_block_keeps_its_reason(self):
        # The REAL guard (not a made-up script): an Agent call with no model is refused with exit 2 AND its reason on stderr.
        # model-guard leaves through os._exit(2); the launcher must still hand the message over.
        payload = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Agent",
                   "tool_input": {"subagent_type": "general-purpose", "description": "x", "prompt": "do a thing"}}
        seen = 0
        for plugin, event, cmd in hooks_of(self.out):
            if "model-guard" not in cmd:
                continue
            seen += 1
            for ass in ("1", None):
                e = self.env(plugin, self.bin)
                if ass is None:
                    del e["HUBKIT_ASSUME_WINDOWS"]
                r = subprocess.run(["/bin/sh", "-c", cmd], input=json.dumps(payload), capture_output=True, text=True, env=e, timeout=60)
                self.assertEqual(r.returncode, 2, "assume_windows=%s rc=%s err=%r" % (ass, r.returncode, r.stderr))
                self.assertIn("Blocked", r.stderr, "the block must carry its reason (assume_windows=%s)" % ass)
                self.assertIn("model", r.stderr)
        self.assertGreaterEqual(seen, 1)

    def test_launcher_keeps_block_from_os_exit(self):
        d = os.path.join(self.tmp, "blk2")
        os.makedirs(d)
        import shutil
        shutil.copy(os.path.join(ROOT, "kit", "hook_run.py"), os.path.join(d, "_run.py"))
        with open(os.path.join(d, "exit2.py"), "w") as f:
            f.write("import os, sys\nsys.stderr.write('blocked: why\\n')\nsys.stderr.flush()\nos._exit(2)\n")
        with open(os.path.join(d, "exit1.py"), "w") as f:
            f.write("import os, sys\nsys.stderr.write('oops\\n')\nos._exit(1)\n")
        e = self.env("kit-core", self.bin)
        r = subprocess.run([sys.executable, os.path.join(d, "_run.py"), "exit2.py"], capture_output=True, text=True, env=e)
        self.assertEqual((r.returncode, r.stderr), (2, "blocked: why\n"))
        r = subprocess.run([sys.executable, os.path.join(d, "_run.py"), "exit1.py"], capture_output=True, text=True, env=e)
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_launcher_keeps_a_deliberate_block(self):
        # a script that exits 2 with a message keeps both on Windows (that is a block, not a crash)
        d = os.path.join(self.tmp, "blk")
        os.makedirs(d)
        import shutil
        shutil.copy(os.path.join(ROOT, "kit", "hook_run.py"), os.path.join(d, "_run.py"))
        with open(os.path.join(d, "blocker.py"), "w") as f:
            f.write("import sys\nsys.stderr.write('blocked: reason\\n')\nsys.exit(2)\n")
        with open(os.path.join(d, "crash.py"), "w") as f:
            f.write("import fcntl\nraise RuntimeError('boom')\n")
        e = self.env("kit-core", self.bin)
        r = subprocess.run([sys.executable, os.path.join(d, "_run.py"), "blocker.py"], capture_output=True, text=True, env=e)
        self.assertEqual((r.returncode, r.stderr), (2, "blocked: reason\n"))
        r = subprocess.run([sys.executable, os.path.join(d, "_run.py"), "crash.py"], capture_output=True, text=True, env=e)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        r = subprocess.run([sys.executable, os.path.join(d, "_run.py"), "../../etc/passwd"], capture_output=True, text=True, env=e)
        self.assertEqual((r.returncode, r.stderr), (0, ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)

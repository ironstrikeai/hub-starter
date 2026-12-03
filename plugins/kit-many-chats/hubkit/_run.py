#!/usr/bin/env python3
"""Hook launcher shipped in every kit plugin as hubkit/_run.py (Windows-safe).

Claude Code runs a plugin hook as:  <python> hubkit/_run.py <pattern>/<script.py>   (stdin = the hook JSON)

What it does before it hands over to the real hook script:
- HOME is set from USERPROFILE when Windows leaves it out.
- stdout/stderr never die on a console code page (cp1252): bad characters are replaced.
- `fcntl` does not exist on Windows: a do-nothing stand-in is put in its place so the scripts still import.
- Same-name check: if your own settings.json / settings.local.json already runs a hook script with the
  same file name, this copy exits 0 at once. No double runs next to tools you already have.
- On Windows a hook that cannot work there exits 0 and prints nothing (never an error on every message).
  A deliberate block (exit code 2 from the script) is passed through untouched.
Stdlib only. HUBKIT_ASSUME_WINDOWS=1 makes it behave as on Windows (used by the test).
"""
import os
import runpy
import sys
import types


def _windows():
    return os.name == "nt" or os.environ.get("HUBKIT_ASSUME_WINDOWS") == "1"


def _quiet_io():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _fcntl_standin():
    try:
        import fcntl  # noqa: F401
        return
    except ImportError:
        pass
    m = types.ModuleType("fcntl")
    m.LOCK_SH, m.LOCK_EX, m.LOCK_NB, m.LOCK_UN = 1, 2, 4, 8
    m.flock = lambda fd, op: None
    m.lockf = lambda fd, op, *a: None
    sys.modules["fcntl"] = m


def _user_already_has(name):
    home = os.environ.get("HOME") or os.environ.get("USERPROFILE") or ""
    for fn in ("settings.json", "settings.local.json"):
        try:
            with open(os.path.join(home, ".claude", fn), encoding="utf-8", errors="replace") as f:
                if name in f.read():
                    return True
        except OSError:
            continue
    return False


def main(argv):
    if not os.environ.get("HOME") and os.environ.get("USERPROFILE"):
        os.environ["HOME"] = os.environ["USERPROFILE"]
    _quiet_io()
    if len(argv) != 2:
        return 0
    here = os.path.dirname(os.path.abspath(__file__))
    target = os.path.normpath(os.path.join(here, argv[1]))
    if os.path.commonpath([here, target]) != here or not os.path.isfile(target):
        return 0
    if _user_already_has(os.path.basename(target)):
        return 0
    _fcntl_standin()
    sys.argv = [target]
    sys.path.insert(0, os.path.dirname(target))
    import io
    real_err = sys.stderr
    buf = io.StringIO() if _windows() else None
    real_exit = os._exit
    if buf is not None:
        sys.stderr = buf

        def _exit_keeping_block(code=0):
            # A hook that leaves with os._exit skips the code below, so its message would be lost: hand it over here.
            if code == 2:
                try:
                    real_err.write(buf.getvalue())
                    real_err.flush()
                except BaseException:
                    pass
                real_exit(2)
            real_exit(0)
        os._exit = _exit_keeping_block
    rc = 0
    try:
        runpy.run_path(target, run_name="__main__")
    except SystemExit as e:
        c = e.code
        if isinstance(c, int):
            rc = c
        elif c is not None:
            if buf is not None:
                buf.write(str(c) + "\n")
            rc = 1
    except BaseException:
        if buf is None:
            sys.stderr = real_err
            raise
        rc = 1
    finally:
        sys.stderr = real_err
        os._exit = real_exit
    if buf is not None:
        if rc == 2:
            real_err.write(buf.getvalue())   # a deliberate block keeps its message
        else:
            rc = 0                            # anything else on Windows stays silent
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))

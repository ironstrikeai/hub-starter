#!/usr/bin/env python3
"""Turn the kit's patterns into Claude Code plugins (one plugin per pack), as zips plus a manifest.

  python3 tools/build_marketplace.py [--out DIR] [--marketplace-name NAME]

Reads kit/packs.json (the pack list), patterns/<name>/pattern.json (files, hooks) and VERSION.
Writes under --out (default build/, git-ignored):
  plugins/<plugin>/            the plugin folder (.claude-plugin/plugin.json, hooks/hooks.json, agents/, hubkit/<pattern>/...)
  marketplace/.claude-plugin/marketplace.json   a local marketplace (relative paths) for tests and for trying a build by hand
  dist/<plugin>.zip            one reproducible zip per plugin (fixed timestamps, sorted entries)
  dist/manifest.json           plugin, version, sha256, size, dependencies, pack id, patterns (what a gate Worker serves)

Rules that keep it honest (each is a test in tools/test_marketplace.py):
- Hook commands run hubkit/_run.py (kit/hook_run.py, the Windows-safe launcher) with <pattern>/<script>; the script must be in the zip.
- A pack that needs another pack lists it in plugin.json "dependencies" (everything non-core depends on kit-core).
- A pattern that depends_on another must have it in the same plugin or in a plugin it depends on.
- Same input gives the same zip bytes (same sha256 twice).
- Only files named in pattern.json are shipped: no tests, no caches, no state.
Stdlib only. Exit 0 = built, 1 = refused (a bad input), 2 = usage.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP_TIME = (2026, 1, 1, 0, 0, 0)
# Same matchers the doctor expects (patterns/doctor/doctor.py MATCHERS); a test keeps the two equal.
MATCHERS = {"model-guard.py": "Agent|Task|Workflow", "dup-worker-hook.py": "Agent|Task"}
# Patterns whose .md files are Claude Code agents (they go to agents/, not hubkit/).
AGENT_PATTERNS = {"gate-agents", "turn-cap-builder"}
HOOK_PREFIX = "$HUBKIT_HOME/"
OWNER = "Ironstrike"


class Refuse(Exception):
    pass


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise Refuse("cannot read %s (%s)" % (os.path.relpath(path, ROOT), type(e).__name__))


def convert_hook(command):
    """'python3 $HUBKIT_HOME/ledger/x.py' -> ('python3 "${CLAUDE_PLUGIN_ROOT}/hubkit/ledger/x.py"', 'ledger/x.py')."""
    parts = command.split(None, 1)
    if len(parts) != 2 or not parts[1].startswith(HOOK_PREFIX) or " " in parts[1].strip():
        raise Refuse("hook command is not 'INTERPRETER $HUBKIT_HOME/pattern/script': %r" % command)
    rel = parts[1][len(HOOK_PREFIX):]
    if ".." in rel.split("/") or rel.startswith("/") or "\\" in rel:
        raise Refuse("hook path escapes the plugin: %r" % command)
    # Windows-safe: the first working interpreter (python3, python, py) runs the launcher; none found = exit 0 silently.
    cmd = ('for c in python3 python py; do "$c" -c "" >/dev/null 2>&1 && exec "$c" '
           '"${CLAUDE_PLUGIN_ROOT}/hubkit/_run.py" %s; done; exit 0' % rel)
    return cmd, rel


def load_patterns():
    out = {}
    pdir = os.path.join(ROOT, "patterns")
    for name in sorted(os.listdir(pdir)):
        pj = os.path.join(pdir, name, "pattern.json")
        if os.path.isfile(pj):
            out[name] = read_json(pj)
    return out


def plan(packs_doc, patterns):
    """Validate the pack list against the patterns; return the packs in order."""
    packs = packs_doc.get("packs")
    if not isinstance(packs, list) or not packs:
        raise Refuse("kit/packs.json has no packs")
    by_plugin = {p["plugin"]: p for p in packs}
    if len(by_plugin) != len(packs):
        raise Refuse("two packs share a plugin name")
    owner_of = {}
    for p in packs:
        for pat in p["patterns"]:
            if pat not in patterns:
                raise Refuse("pack %s names pattern %s which does not exist" % (p["id"], pat))
            if pat in owner_of:
                raise Refuse("pattern %s is in two packs (%s, %s)" % (pat, owner_of[pat], p["plugin"]))
            owner_of[pat] = p["plugin"]
        for d in p["depends_on"]:
            if d not in by_plugin:
                raise Refuse("pack %s depends on unknown plugin %s" % (p["id"], d))
    for p in packs:
        reach = {p["plugin"]} | set(p["depends_on"])
        for pat in p["patterns"]:
            for need in patterns[pat].get("depends_on", []):
                if owner_of.get(need) not in reach:
                    raise Refuse("pattern %s needs %s, which is not in %s or its dependencies" % (pat, need, p["plugin"]))
    return packs


def write(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    os.chmod(path, mode)


def build_plugin(pack, patterns, version, out):
    pdir = os.path.join(out, "plugins", pack["plugin"])
    shutil.rmtree(pdir, ignore_errors=True)
    hooks = {}
    for pat in pack["patterns"]:
        spec = patterns[pat]
        src = os.path.join(ROOT, "patterns", pat)
        shipped = list(spec.get("files", []))
        for fn in shipped:
            s = os.path.join(src, fn)
            if not os.path.isfile(s):
                raise Refuse("pattern %s lists %s but it is not there" % (pat, fn))
            if pat in AGENT_PATTERNS and fn.endswith(".md"):
                dest = os.path.join(pdir, "agents", fn)
            else:
                dest = os.path.join(pdir, "hubkit", pat, fn)
            mode = 0o755 if os.stat(s).st_mode & stat.S_IXUSR else 0o644
            write(dest, open(s, "rb").read(), mode)
        readme = os.path.join(src, "README.md")
        if os.path.isfile(readme):
            write(os.path.join(pdir, "hubkit", pat, "README.md"), open(readme, "rb").read())
        for h in spec.get("hooks", []):
            cmd, rel = convert_hook(h["command"])
            if not os.path.isfile(os.path.join(pdir, "hubkit", rel)):
                raise Refuse("hook of %s points at hubkit/%s which is not shipped" % (pat, rel))
            block = {"hooks": [{"type": "command", "command": cmd}]}
            m = MATCHERS.get(os.path.basename(rel))
            if m:
                block["matcher"] = m
            hooks.setdefault(h["event"], []).append(block)
    if hooks:
        write(os.path.join(pdir, "hubkit", "_run.py"), open(os.path.join(ROOT, "kit", "hook_run.py"), "rb").read(), 0o755)
    pj = {
        "name": pack["plugin"],
        "version": version,
        "description": pack["summary"],
        "author": {"name": OWNER},
        "license": "MIT",
    }
    if pack["depends_on"]:
        pj["dependencies"] = list(pack["depends_on"])
    write(os.path.join(pdir, ".claude-plugin", "plugin.json"), json.dumps(pj, indent=2) + "\n")
    if hooks:
        write(os.path.join(pdir, "hooks", "hooks.json"), json.dumps({"hooks": hooks}, indent=2) + "\n")
    return pdir


def zip_plugin(pdir, zpath):
    entries = []
    for base, dirs, files in os.walk(pdir):
        dirs.sort()
        for fn in sorted(files):
            full = os.path.join(base, fn)
            entries.append((os.path.relpath(full, pdir).replace(os.sep, "/"), full))
    entries.sort()
    os.makedirs(os.path.dirname(zpath), exist_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, full in entries:
            zi = zipfile.ZipInfo(rel, ZIP_TIME)
            zi.external_attr = (0o755 if os.stat(full).st_mode & stat.S_IXUSR else 0o644) << 16
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, open(full, "rb").read())
    h = hashlib.sha256()
    with open(zpath, "rb") as f:
        h.update(f.read())
    return h.hexdigest(), os.path.getsize(zpath)


def build(out, marketplace_name="ironstrike-kit"):
    version = open(os.path.join(ROOT, "VERSION")).read().strip()
    patterns = load_patterns()
    packs = plan(read_json(os.path.join(ROOT, "kit", "packs.json")), patterns)
    shutil.rmtree(os.path.join(out, "dist"), ignore_errors=True)
    shutil.rmtree(os.path.join(out, "marketplace"), ignore_errors=True)
    items = []
    manifest = {"kit_version": version, "marketplace": marketplace_name, "plugins": []}
    entries = []
    for pack in packs:
        pdir = build_plugin(pack, patterns, version, out)
        pd = os.path.join(out, "plugins", pack["plugin"])
        for fn in sorted(os.listdir(os.path.join(pd, "agents"))) if os.path.isdir(os.path.join(pd, "agents")) else []:
            items.append("%s agent %s" % (pack["plugin"], fn[:-3]))
        hj = os.path.join(pd, "hooks", "hooks.json")
        if os.path.isfile(hj):
            for blocks in json.load(open(hj))["hooks"].values():
                for b in blocks:
                    for h in b["hooks"]:
                        items.append("%s hook %s" % (pack["plugin"], re.search(r"_run\.py\" (\S+);", h["command"]).group(1).rsplit("/", 1)[-1]))
        digest, size = zip_plugin(pdir, os.path.join(out, "dist", pack["plugin"] + ".zip"))
        manifest["plugins"].append({
            "plugin": pack["plugin"], "part_id": pack["id"], "version": version,
            "zip": pack["plugin"] + ".zip", "sha256": digest, "size": size,
            "dependencies": list(pack["depends_on"]), "patterns": list(pack["patterns"]),
        })
        entries.append({"name": pack["plugin"], "source": "./plugins/" + pack["plugin"], "description": pack["summary"]})
    # the local marketplace points at the plugin folders through relative paths
    mroot = os.path.join(out, "marketplace")
    for pack in packs:
        os.makedirs(os.path.join(mroot, "plugins"), exist_ok=True)
        shutil.copytree(os.path.join(out, "plugins", pack["plugin"]), os.path.join(mroot, "plugins", pack["plugin"]))
    write(os.path.join(mroot, ".claude-plugin", "marketplace.json"), json.dumps({
        "name": marketplace_name, "description": "Ironstrike Claude Code starter kit (local build)",
        "owner": {"name": OWNER}, "plugins": entries}, indent=2) + "\n")
    write(os.path.join(out, "kit-items.txt"), "# plugin kind name (what the installers check against your own ~/.claude before installing)\n" + "\n".join(sorted(set(items))) + "\n")
    write(os.path.join(out, "dist", "manifest.json"), json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv):
    out = os.path.join(ROOT, "build")
    name = "ironstrike-kit"
    it = iter(argv)
    for a in it:
        if a == "--out":
            out = os.path.abspath(next(it, ""))
        elif a == "--marketplace-name":
            name = next(it, "")
        else:
            print(__doc__)
            return 2
    try:
        m = build(out, name)
    except Refuse as e:
        print("build_marketplace: refused: %s" % e)
        return 1
    # scrub gate: the zips and the manifest must pass the leak scan or the build fails and ships nothing
    scan_cmd = [sys.executable, os.path.join(ROOT, "tools", "scan_artifacts.py")]
    deny = os.environ.get("HUBSTARTER_DENYLIST", "")
    if deny:
        scan_cmd += ["--denylist", deny]
    r = subprocess.run(scan_cmd + [os.path.join(out, "dist")], capture_output=True, text=True)
    if r.returncode != 0:
        sys.stdout.write(r.stdout)
        shutil.rmtree(os.path.join(out, "dist"), ignore_errors=True)
        print("build_marketplace: scrub gate FAILED (rc %d); dist removed" % r.returncode)
        return 1
    for p in m["plugins"]:
        print("%-22s %s  %6d bytes  deps=%s" % (p["plugin"], p["sha256"][:12], p["size"], ",".join(p["dependencies"]) or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

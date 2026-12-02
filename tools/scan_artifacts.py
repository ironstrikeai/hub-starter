#!/usr/bin/env python3
"""Scrub gate for built artifacts: plugin zips and the gate Worker bundle.

Usage:
  scan_artifacts.py [--denylist FILE]... [--dynamic] PATH...
    PATH is a .zip, a directory (walked, zips inside it are opened) or a plain file.

Same content rules as scan.py (home paths, infra ids, key shapes, personal emails, ticket ids,
private terms, machine facts), applied to every file inside every zip and to the member names.
Exit 0 clean, 1 findings, 2 usage or unreadable input (fails closed).
Output is one line per finding: LABEL:LINE category. LABEL is zip!member for a zip member.
The matched text is never printed, so the report cannot leak.
"""
import io
import os
import sys
import zipfile

sys.dont_write_bytecode = True      # a .pyc in the tree would fail the manifest check
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan  # noqa: E402

MAX_DEPTH = 3
MAX_MEMBER = 20 * 1024 * 1024


def _text_findings(label, raw, terms):
    out = []
    if b"\x00" in raw:
        out.append((label, 0, "binary"))
    text = raw.decode("utf-8", errors="replace")
    for n, cat in scan.content_findings(text):
        out.append((label, n, cat))
    if terms:
        for n in scan.term_hits_in_text(terms, text):
            out.append((label, n, "denylist"))
    return out


def _name_findings(label, name, terms):
    out = []
    if name.startswith("/") or name.startswith("\\") or ".." in name.replace("\\", "/").split("/") or "\x00" in name:
        out.append((label, 0, "zip-path"))
    if scan.LINE_RULES[0][1].search(name):
        out.append((label, 0, "path-leak"))
    if terms and scan.term_hits_in_text(terms, name):
        out.append((label, 0, "denylist"))
    return out


def scan_zip_bytes(label, data, terms, depth=0):
    out = []
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return [(label, 0, "unreadable")]
    if depth >= MAX_DEPTH:
        return [(label, 0, "nested-too-deep")]
    for zi in infos:
        mlabel = label + "!" + zi.filename
        out += _name_findings(mlabel, zi.filename, terms)
        if zi.is_dir():
            continue
        if (zi.external_attr >> 28) == 0xA:          # unix symlink
            out.append((mlabel, 0, "symlink"))
            continue
        if zi.file_size > MAX_MEMBER:
            out.append((mlabel, 0, "too-large"))
            continue
        try:
            raw = z.read(zi)
        except (zipfile.BadZipFile, RuntimeError, OSError, ValueError, NotImplementedError):
            out.append((mlabel, 0, "unreadable"))
            continue
        if raw[:4] == b"PK\x03\x04":
            out += scan_zip_bytes(mlabel, raw, terms, depth + 1)
            continue
        out += _text_findings(mlabel, raw, terms)
    return out


def scan_path(path, terms, label=None):
    label = label or path
    if os.path.islink(path):
        return [(label, 0, "symlink")]
    if os.path.isdir(path):
        out = []
        for rel in scan.walk(path):
            out += scan_path(os.path.join(path, rel), terms, rel)
        return out
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return [(label, 0, "unreadable")]
    out = _name_findings(label, os.path.basename(path), terms)
    if path.endswith(".zip") or raw[:4] == b"PK\x03\x04":
        return out + scan_zip_bytes(label, raw, terms)
    return out + _text_findings(label, raw, terms)


def main(argv):
    denylists, dynamic, paths = [], False, []
    it = iter(argv)
    for a in it:
        if a == "--denylist":
            denylists.append(next(it, None))
        elif a == "--dynamic":
            dynamic = True
        elif a.startswith("--"):
            print(__doc__)
            return 2
        else:
            paths.append(a)
    if not paths or None in denylists:
        print(__doc__)
        return 2
    for p in paths:
        if not os.path.exists(p):
            print("scan_artifacts: path missing (fails closed)", file=sys.stderr)
            return 2
    terms = scan.load_terms(denylists)
    if dynamic:
        terms += scan.dynamic_terms(os.getcwd())
    findings = []
    for p in paths:
        base = os.path.basename(p.rstrip("/")) or p
        findings += scan_path(p, terms, base)
    findings = sorted(set(findings))
    for label, line, cat in findings:
        print("%s:%d %s" % (label, line, cat))
    print("scan_artifacts: %d finding(s)" % len(findings), file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

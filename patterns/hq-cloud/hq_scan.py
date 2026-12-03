#!/usr/bin/env python3
"""Leak check for an HQ bundle that is about to leave your machine.

Usage: hq_scan.py DIR [--denylist FILE]...
Walks every file under DIR. Exit 0 = clean, 1 = findings, 2 = bad input (missing or empty DIR,
unreadable denylist; fails closed). Output is `FILE:LINE category`, never the matched text.

Categories: secret (key shapes), email, id (32-hex, UUID), host (hosting hostnames), path (home
folders), deny (your own words from --denylist: names you never want online, one per line, matched
ignoring case, spaces and punctuation).
"""
import os
import re
import sys

RULES = [
    ("secret", re.compile(r"(sk-[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{12,}|xox[abprs]-[A-Za-z0-9\-]{10,}|"
                          r"-----BEGIN [A-Z ]*PRIVATE KEY-----|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}|"
                          r"(?i:bearer\s+[A-Za-z0-9._\-]{20,}))")),
    ("email", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")),
    ("id", re.compile(r"(?i)(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])|(?<![0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![0-9a-f])")),
    ("host", re.compile(r"(?i)[a-z0-9\-]+\.(workers\.dev|pages\.dev|supabase\.co|cloudflare\.com|r2\.dev)")),
    ("path", re.compile(r"(/Users/[^/\s\"']+|/home/[^/\s\"']+|[A-Za-z]:\\Users\\[^\\\s\"']+)")),
]


def squash(s: str) -> str:
    return re.sub(r"[\W_]+", "", s.lower())


def load_deny(paths):
    terms = []
    for p in paths:
        got, dropped = 0, 0
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    raw = line.split("#", 1)[0].strip()
                    if not raw:
                        continue
                    t = squash(raw)
                    if len(t) >= 3:
                        terms.append(t)
                        got += 1
                    else:
                        dropped += 1
        except OSError as e:
            print(f"hq_scan: cannot read denylist {p}: {e.strerror}", file=sys.stderr)
            sys.exit(2)
        # a never-online list that protects nothing, or silently skips a word, must be loud
        if got == 0:
            print(f"hq_scan: denylist {p} has no usable terms (comments and words under 3 letters are ignored). "
                  "Refusing: it would protect nothing.", file=sys.stderr)
            sys.exit(2)
        if dropped:
            print(f"hq_scan: denylist {p} has {dropped} term(s) under 3 letters that cannot be matched safely. "
                  "Lengthen them (for example 3M becomes 3M Company) or remove them.", file=sys.stderr)
            sys.exit(2)
    if paths:
        print(f"hq_scan: {len(terms)} denylist terms loaded")
    return terms


def scan(root, deny):
    findings, files = [], 0
    for dp, _dn, fn in os.walk(root):
        for name in sorted(fn):
            p = os.path.join(dp, name)
            rel = os.path.relpath(p, root)
            files += 1
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                findings.append((rel, 0, "unreadable"))
                continue
            lines = text.splitlines()
            for i, line in enumerate(lines, 1):
                for cat, rx in RULES:
                    if rx.search(line):
                        findings.append((rel, i, cat))
                if deny and any(t in squash(line) for t in deny):
                    findings.append((rel, i, "deny"))
            # a word split across lines or joined by tags still counts
            flat = squash(text)
            if deny and any(t in flat for t in deny) and not any(f[0] == rel and f[2] == "deny" for f in findings):
                findings.append((rel, 0, "deny"))
    return findings, files


def main(argv):
    deny_files, root = [], None
    it = iter(argv)
    for a in it:
        if a == "--denylist":
            deny_files.append(next(it, ""))
        elif root is None and not a.startswith("--"):
            root = a
        else:
            print("usage: hq_scan.py DIR [--denylist FILE]...", file=sys.stderr)
            return 2
    if not root or not os.path.isdir(root):
        print("hq_scan: no such folder", file=sys.stderr)
        return 2
    deny = load_deny(deny_files)
    findings, files = scan(root, deny)
    if files == 0:
        print("hq_scan: folder has no files (fails closed)", file=sys.stderr)
        return 2
    for rel, line, cat in findings:
        print(f"{rel}:{line} {cat}")
    print(f"hq_scan: {files} files, {len(findings)} findings")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

# hub-starter

## Install the Claude Code starter kit (Windows, easiest way)

1. Press the **Windows key**.
2. Type **PowerShell** and press **Enter**. A blue window opens.
3. Copy this ONE line, right-click in the blue window to paste it, then press **Enter**:

```
irm https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.ps1 | iex
```

That installs Everything. It sets up Git and Claude Code first if you do not have them (Windows may ask you to say yes), which takes a few minutes. When it says Done, type `claude` and press Enter.

Everything comes from github.com. No other site is needed for the kit itself.

**Mac or Linux:** open Terminal, paste this line, press Return:

```
curl -fsSL https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.sh | bash
```

### What is verified on Windows (read this first)

Honest status. "Verified" means a test that runs the real files in a Windows-like environment (Git Bash plus Python, no Mac tools, no `HOME`, no `fcntl`) and passes. Nobody has yet run the whole kit on a real Windows PC; the first real Windows user is who found the gaps below.

| Part | Windows status |
| --- | --- |
| The six hooks (ledger banner, report check, memory save and pick-up, model check, double-worker check) | Windows-verified by test: each exits 0 with no error text, even with no Python found (the model check keeps its reason when it deliberately refuses a call). Not yet confirmed on a real PC. |
| Same-name check in the installers (`install.ps1`, `install.sh`) | Verified: run under PowerShell 7 and bash with a stand-in `claude`. It says "already have X" and does not install what you already have. Real Windows run: not yet. |
| Helper agents (judge, bug-gate, bottleneck, planner, playtester, check-checker, builder) | Plain text files, no code: they work on Windows. |
| `install.ps1` winget and Claude Code steps | NOT verified (needs a real Windows PC). |
| Command-line tools (ledger, deadman, doctor, sweep, work loops, locks) | NOT verified on Windows. They need `python3` and some use POSIX-only features. Use WSL2 (`docs/WINDOWS.md`) for them. |
| `always-running` schedules, disk guard | Mac and Linux only. The Windows task file is an example, not tested. |

Already have some of these (your own judge, bug-gate, model check...)? The installer checks `~/.claude` first and prints `already have <name>`. A part you already have in full is skipped. A hook with the same file name as one in your `settings.json` switches itself off, so nothing runs twice. Kit agents install under the plugin name (for example `kit-core:judge`), so yours are never overwritten.

### What you can pick

The basics (core) always come with it. The rest are optional parts:

| Part | What it gives you |
| --- | --- |
| `many-chats` | Several Claude chats at once without stepping on each other |
| `decision-cards` | Questions and a tidy to-do list |
| `capped-builder` | A helper with a safety limit |
| `measure-improve` | See what goes wrong, fix it |
| `always-running` | Keeps working while you are away (your computer has to stay awake) |

To install only some parts, add a list.

Windows (paste in PowerShell):

```
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.ps1))) -Parts many-chats,decision-cards
```

Mac or Linux:

```
curl -fsSL https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.sh | bash -s -- --parts many-chats,decision-cards
```

Running it again with different parts adds those parts; it does not remove the ones already there. Remove a part any time with `claude plugin uninstall kit-<part>@ironstrike-kit`.

---

## Developer install (patterns, from a clone)

Small, separate tools that make an AI coding assistant (Claude Code) trustworthy
when you hand it real work. Take one piece or take them all.

**Headline: a scheduled loop can keep the queue moving while you are away.** It writes the next ticket to an
idle lane's inbox file, two lanes never get the same one, and when nothing is left it looks only at measured
problems and otherwise says `IDLE: nothing measured is failing`. It needs a machine that stays awake and a chat
that reads its inbox (or the optional Stop arm). Set it up in `docs/ALWAYS-RUNNING.md`.

## The problems it fixes

- "Done" with nothing to show for it. The `ledger` will not close an item without proof.
- A helper that stops without writing its report. `report-gate` refuses the stop.
- A scheduled job that quietly died. `deadman` alarms when its heartbeat goes stale.
- "Is my setup even working?" `doctor` checks and prints the exact fix.
- A secret about to be committed. `secret-scan-precommit` blocks the commit.
- Two helpers on the same task, or a helper that runs forever. `dup-worker-check`,
  `lane-lock`, `turn-cap-builder`. Plus gate agents that plan first and review last.

Full list: `docs/PATTERN-MATRIX.md`.

## 5-minute install

You need python3 (3.9 or newer), macOS or Linux, and Claude Code.
On Windows 11, use WSL2 and follow `docs/WINDOWS.md` instead.

    cd hub-starter
    ./install.sh --dry-run     # shows what would be copied, writes nothing
    ./install.sh               # copies the core pieces into ~/.claude/hubkit
    python3 ~/.claude/hubkit/doctor/doctor.py

A fresh install shows one FAIL from the doctor, about hooks not being wired in
your settings. That is expected: the installer never edits your `settings.json`.
It prints the entries to merge and saves them at
`~/.claude/hubkit/settings.snippet.json`. Merge them yourself, run the doctor
again, and the FAIL turns into PASS.

What the installer writes, and nowhere else:

- `~/.claude/hubkit/` (everything lives here, including `settings.snippet.json`, `templates/`,
  `HOOKS-VERIFIED.md` and a small `state/` folder with an install record and a local log).
- `~/.claude/agents/*.md`, only for the patterns that ship an agent (`gate-agents`,
  `turn-cap-builder`), and only if that file name is free.
- `~/.claude/commands/hub.md`, only for the default or `--all` install (or `--only ... --with-hub-command`),
  and only if that file name is free.
- Never your `settings.json`. The `doctor` is always installed, so the first troubleshooting step works for any choice.

To remove exactly what was installed, run `./install.sh --uninstall` (add `--dry-run` to preview).
It deletes only files it created and that you have not edited, then tidies empty folders.
Remove the hook entries you merged into `settings.json` yourself.

Other install choices: `./install.sh --only ledger,deadman`, `./install.sh --all`,
`./install.sh --prefix hk-` (renames agent and command files you copy into `~/.claude`).

New to the words (lane, hub, lead chat, operator, brief, breaker)? See `docs/GLOSSARY.md`.

Then do `docs/FIRST-TICKET.md`: one real task from start to finish.

## What it never does

- Never overwrites a file you already have. A different file is kept and reported.
- Never edits `settings.json`. You merge hook entries yourself.
- Never sends anything anywhere. No network calls, no accounts, no telemetry.
- Never deletes your data. `./install.sh --uninstall` removes only what the installer wrote; your ledger and reports are kept.
- Never stores secrets. The secret scanner shows file and line, not the value.

## Where to read next

| you want | read |
|---|---|
| one task end to end | `docs/FIRST-TICKET.md` |
| work that keeps going while you are away | `docs/ALWAYS-RUNNING.md` |
| the measure-then-fix method and plan template | `docs/IMPROVEMENT-LOOP.md` |
| one piece only | `docs/ADOPT-ONE-PIECE.md` |
| which file belongs to which piece | `docs/PATTERN-MATRIX.md` |
| why it is built this way | `docs/LESSONS.md` |
| something is not working | `docs/TROUBLESHOOTING.md` |
| what a word means | `docs/GLOSSARY.md` |

## Check the repo before sharing it

    bash tools/prepush-check.sh --generic-only
    bash tools/test-scan.sh --mutate

Every shipped file is listed in `MANIFEST.txt`. The scan covers the working tree and every file and
commit message in the whole git history, so a leak that was committed and later deleted still fails.
History blobs a person reviewed and accepted are listed by exact hash in `tools/history-allow.txt`.
By default the history scan judges only commits after the reviewed baseline pinned in `tools/history-base.txt`
(none is pinned yet, so it judges all history); `bash tools/prepush-check.sh --generic-only --full` scans ALL history and must
be green before the repo is made public.

Commits must be authored and committed as `hub-starter`. Run `bash tools/install-hooks.sh` once in every clone
(including scratch clones): it sets that identity and installs a commit and merge-commit guard that refuses any
other. `tools/identity-allow.txt` is empty and frozen (`tools/test_scan.py` pins it).

Licensed under the MIT License, see `LICENSE`.

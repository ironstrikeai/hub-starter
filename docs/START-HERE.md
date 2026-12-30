# Start here

For someone who has never used a terminal. Windows or Mac. No coding, no GitHub account, no administrator password for the kit on Windows.

## 1. Before you start

- A paid Claude plan of your own. Pro, the smallest, is enough to begin ([prices](https://claude.com/pricing)). Moving up later is easy: you get credit for the unused time ([how](https://support.claude.com/en/articles/11049752), checked December 30, 2026; Google Play differs). The free plan does not include Claude Code. A work account may not allow it.
- The Claude app on your phone ([get it](https://claude.ai/mobile)), signed in to the **same account**.
- A computer that stays on, plugged in and online.
- Company computer that blocks an install? Ask whoever runs it. Do not work around their rules.

## 2. Install (once)

**Windows:** press the Windows key, type **PowerShell**, press **Enter**. Right-click to paste, press **Enter**:

```
irm https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.ps1 | iex
```

**Mac:** press Command and Space, type **Terminal**, press **Return**. Paste, press **Return**:

```
curl -fsSL https://raw.githubusercontent.com/ironstrikeai/hub-starter/main/install.sh | bash
```

On a Mac it may first ask you to install Apple's developer tools, which can ask for the Mac's password. It takes a few minutes. It ends with **You are set up**.

## 3. First start

Type `claude`, press **Enter**. The first time, it asks:

- Colors: press **Enter**.
- Sign in: choose your **Claude account**. A web page opens. Sign in, come back.
- Trust this folder: **Yes**.

"Not recognized" or "not found"? Close the window, open a new one, try again.

## 4. Your phone

Type `/remote-control`, press **Enter**, say yes. On the phone, open the Claude app, tap **Code**, tap your computer's chat. Keep the computer awake and the window open.

To skip this every time: type `/config` and turn on **Enable Remote Control for all sessions**. Then you only need: open PowerShell (or Terminal), type `claude`.

Not there? Check both use the same account. Still not: run `claude update`, start again.

## 5. You are set up

Remember: **open PowerShell, type `claude`, type `/remote-control`.** First thing to ask:

```
Make me a private dashboard page with my to-dos for work and home. Put what needs me on top with buttons I can tap, and keep it up to date.
```

More ideas: `docs/FIRST-JOBS.md`. A word you do not know? Ask Claude: **"What is this and why do you need it?"**

## 6. When Claude asks permission

It shows what it wants to do, then choices.

- **Yes:** do it this once.
- **Yes, and don't ask again:** do not pick this until you know what it is.
- **No:** safe. Then ask "what would that do?"

Not sure, choose **No**. Claude may check some actions itself and ask less. To be asked first, start with `claude --permission-mode manual`. Do not switch permission questions off.

## 7. Leaving and coming back

Say: **"I am closing the laptop, save everything we did."** Wait for the answer, then close.

Claude keeps notes by itself. That line makes it write down where you stopped. Next time, do your three things. To reopen the very same chat instead, type `claude --continue`.

## 8. Old chats on the phone

The list keeps dead ones. To find the live one, run `/remote-control` again on the computer: it shows a square code. Scan it with the phone's camera. You can also name it: `/remote-control Laptop`.

To clear old ones, on a computer go to [claude.ai/code](https://claude.ai/code), open the **...** menu next to a chat, choose **Archive**.

## 9. "It does not know me"

Old chats stay in the old account. In the **old** account, paste:

```
Write down everything you have learned about me, my work, my projects and how I like answers, as one file.
```

Save that file to Downloads. In the new one, paste:

```
I put a file in Downloads, read it and remember it.
```

From a work account, move only what you are allowed to move.

## What does not work here

On Windows without WSL2, or without Python, the kit's checked to-do list (`ledger`) and its automatic checks do not run. Claude keeps your to-do list in a plain file instead. The full version on Windows: `docs/WINDOWS.md`. Trouble: `docs/TROUBLESHOOTING.md`.

**Later, not now:** a free GitHub account can hold a copy of your work in case the laptop dies.

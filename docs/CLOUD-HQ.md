# Online HQ (optional)

Your HQ page on your phone, behind a sign-in, in your own Cloudflare account. Skip this and
nothing changes: `hq-lite` still gives you the same page on your disk.

## What leaves your computer

Only your own HQ page and its data file (`hq.html`, `data.json`): ticket numbers, titles, status,
proof lines and report file names. They go to YOUR Cloudflare account, nowhere else. We run nothing
and hold nothing. The kit never reads or stores your Cloudflare login; `wrangler` keeps its own.

Because titles are your words, the publish script scans first and refuses on any finding (email
addresses, long ids, key shapes, hosting hostnames, home folder paths, and every word in your own
never-online list). If a ticket title names a client or a person you do not want online, put the
name in your never-online file and the script will stop you instead.

## Before you start

- kit release v0.2.0 or newer. If you set up from v0.1.0 (what the /start page installs first),
  go to the folder where you cloned the kit and run `git fetch --tags && git checkout v0.2.0`
  (or clone again from the same address with `git clone --branch v0.2.0 ADDRESS`). Then run
  `./install.sh --only ledger,hq-lite,hq-cloud` from that folder. Your ledger and tickets are untouched.
- Node 18 or newer
- a free Cloudflare account

## Steps

1. Log in once, in your own terminal: `npx wrangler login`.
2. Make a plain text file `~/never-online.txt`, one word or name per line (people, clients, your employer).
   Every word needs 3 or more letters, and the file needs at least one. A shorter word or an empty
   list makes the script stop and tell you, instead of quietly protecting nothing.
3. Build and scan without deploying:

       bash ~/.claude/hubkit/hq-cloud/hq-publish.sh --name my-hq --denylist ~/never-online.txt --build-only

   Expect `build and scan clean`. If it prints `FILE:LINE category` lines, fix those tickets and rerun.
4. Deploy: the same command without `--build-only`.
5. Set your sign-in phrase (at least 12 characters, a few random words is fine). Run
   `npx wrangler secret put PASSCODE --name my-hq` (the same name you gave in step 3, from any folder),
   and type the phrase when asked.
   Until you do, the page shows the login form and nobody can get in.
6. Open the address wrangler printed, type your phrase, and your tickets appear. The sign-in lasts 7 days.

## Updating and removing

Run step 4 again to refresh the data. Changing the phrase signs every device out. To take it all
down: `npx wrangler delete my-hq`.

## What this does not do

It is a passcode in front of a page, not a login system with accounts. There is no lockout after
wrong guesses, so choose a long phrase. It never sends your data to us and it is off until you run it.

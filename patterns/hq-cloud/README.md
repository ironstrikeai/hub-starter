# hq-cloud

Put your own HQ page online, behind your own sign-in, in your own Cloudflare account.

## What it fixes

`hq-lite` gives you a page on your disk. This pattern lets you open the same page from your phone.
It is a small Cloudflare Worker: anyone without your sign-in cookie gets a login page (HTTP 200,
never a 401) and zero bytes of your data. Nothing goes to us or to anyone else's account. You
deploy it yourself with your own `wrangler login`.

## What you need

- the `hq-lite` pattern installed (this one builds the page with it)
- Node 18 or newer and a free Cloudflare account (you log in with `wrangler login`; the kit never sees that login)
- python3, 3.9 or newer

## Install and use

    ./install.sh --only hq-cloud
    bash ~/.claude/hubkit/hq-cloud/hq-publish.sh --name my-hq --denylist ~/never-online.txt --build-only
    bash ~/.claude/hubkit/hq-cloud/hq-publish.sh --name my-hq --denylist ~/never-online.txt

Step by step, including setting your sign-in phrase: `docs/CLOUD-HQ.md`.

`hq-publish.sh` builds the page, scans everything it would upload, and refuses on ANY finding
(email addresses, 32-character ids, key shapes, hosting hostnames, home folder paths, and every
word in your own denylist file). It prints `FILE:LINE category`, never the matched text. Wrangler is
only called after a clean scan.

## What the Worker never does

- answer 401 or send a `WWW-Authenticate` header
- call the assets binding before the cookie is verified
- accept a sign-in phrase under 12 characters (it fails closed and nobody gets in)
- serve any path except `/`, `/hq.html` and `/data.json`

## Test

    bash patterns/hq-cloud/test.sh            # 15 Python and 11 Node tests, no network
    bash patterns/hq-cloud/test.sh --mutate   # also breaks each guard and checks the tests notice

// hq-cloud: a Cloudflare Worker that puts a gate in front of your own HQ files.
// The gate phrase is the platform secret named PASSCODE (set with `wrangler secret put PASSCODE`); it is never in this file.
// Rules this file keeps, each pinned by test_worker.mjs:
//   - No valid session cookie: HTTP 200 and the login page, on every path and method. Never a 401 and
//     never a WWW-Authenticate header (a browser would pop its own box and some tools treat 401 as "no site").
//   - The assets binding is only called after the cookie checks out, so no data byte leaves without it.
//   - A missing or short (under 12 characters) secret fails closed: login page forever, nobody gets in.
// Session = "<expiry-seconds>.<hmac>" signed with the secret, so changing the secret ends all sessions.

const MIN_LEN = 12;
const SESSION_SECONDS = 7 * 24 * 3600;
const COOKIE = "hq_session";
const ALLOWED = new Map([["/", "/hq.html"], ["/hq.html", "/hq.html"], ["/data.json", "/data.json"]]);
const enc = new TextEncoder();

const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

async function hmac(gate, message) {
  const key = await crypto.subtle.importKey("raw", enc.encode(gate), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, enc.encode(message)));
}

function sameText(a, b) {
  // constant time over equal-length digests; lengths here are fixed (64 hex) after hashing
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function gateOf(env) {
  const g = env.PASSCODE;
  return typeof g === "string" && g.length >= MIN_LEN ? g : null;
}

async function sessionValid(request, gate, nowSec) {
  if (!gate) return false;
  const raw = request.headers.get("cookie") || "";
  const m = raw.split(/;\s*/).find((p) => p.startsWith(COOKIE + "="));
  if (!m) return false;
  const parts = m.slice(COOKIE.length + 1).split(".");
  if (parts.length !== 2 || !/^\d{1,12}$/.test(parts[0]) || !/^[0-9a-f]{64}$/.test(parts[1])) return false;
  if (Number(parts[0]) < nowSec) return false;
  return sameText(parts[1], await hmac(gate, "hq1:" + parts[0]));
}

function loginPage(message) {
  const note = message ? `<p class="n">${message}</p>` : "";
  const body = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">` +
    `<meta name="robots" content="noindex,nofollow"><title>Sign in</title>` +
    `<style>body{font:16px system-ui,sans-serif;background:#111;color:#eee;display:grid;place-items:center;min-height:100vh;margin:0}` +
    `form{display:grid;gap:12px;width:min(90vw,20rem)}input,button{font:inherit;padding:10px;border-radius:4px;border:1px solid #555}` +
    `button{background:#e8590c;color:#fff;border:0}.n{color:#f88}</style></head><body>` +
    `<form method="post" action="/login"><h1>Sign in</h1>${note}` +
    `<input type="password" name="passcode" autocomplete="current-password" aria-label="Passcode" required>` +
    `<button type="submit">Open</button></form></body></html>`;
  return new Response(body, {
    status: 200,
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "no-store",
      "x-robots-tag": "noindex, nofollow",
      "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'",
    },
  });
}

async function readGiven(request) {
  const text = await request.text();
  if (text.length > 1024) return "";
  return new URLSearchParams(text).get("passcode") || "";
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const now = Math.floor(Date.now() / 1000);
    const gate = gateOf(env);

    if (request.method === "POST" && url.pathname === "/login") {
      const given = await readGiven(request);
      if (!gate || !given) return loginPage(gate ? "Wrong passcode." : "");
      // compare digests so length never leaks and the compare is constant time
      const a = await hmac(gate, "cmp:" + given);
      const b = await hmac(gate, "cmp:" + gate);
      if (!sameText(a, b)) return loginPage("Wrong passcode.");
      const exp = String(now + SESSION_SECONDS);
      const token = `${exp}.${await hmac(gate, "hq1:" + exp)}`;
      return new Response(null, {
        status: 303,
        headers: {
          location: "/",
          "cache-control": "no-store",
          "set-cookie": `${COOKIE}=${token}; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=${SESSION_SECONDS}`,
        },
      });
    }

    if (request.method === "POST" && url.pathname === "/logout") {
      return new Response(null, {
        status: 303,
        headers: { location: "/", "cache-control": "no-store", "set-cookie": `${COOKIE}=; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=0` },
      });
    }

    if (!(await sessionValid(request, gate, now))) return loginPage("");

    if (request.method !== "GET" && request.method !== "HEAD") return new Response("Method not allowed", { status: 405 });
    const target = ALLOWED.get(url.pathname);
    if (!target) return new Response("Not found", { status: 404, headers: { "cache-control": "no-store" } });
    const res = await env.ASSETS.fetch(new Request(new URL(target, url), { method: request.method }));
    const out = new Response(res.body, res);
    out.headers.set("cache-control", "no-store");
    out.headers.set("x-robots-tag", "noindex, nofollow");
    return out;
  },
};

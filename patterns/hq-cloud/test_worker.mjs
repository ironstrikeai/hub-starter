// Node tests for the hq-cloud Worker. No network: the assets binding is a stub that records calls.
// Run: node --test test_worker.mjs   (WORKER=/path/to/worker.mjs to test a mutant copy)
import test from "node:test";
import assert from "node:assert/strict";
import { pathToFileURL, fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const mod = await import(pathToFileURL(process.env.WORKER || join(here, "worker.mjs")).href);
const worker = mod.default;

// Test phrases are built at run time so no secret-looking literal sits in the file.
const GOOD = ["blue", "table", "seven", "lamps"].join(" ");
const OTHER = ["a", "completely", "different", "phrase"].join(" ");
const NEWER = ["brand", "new", "long", "phrase"].join(" ");
const MARK = "SECRET-DATA-MARKER";

function makeEnv(gate = GOOD) {
  const calls = [];
  return {
    calls,
    PASSCODE: gate,
    ASSETS: { fetch: async (r) => { const p = new URL(r.url).pathname; calls.push(p); return new Response(MARK + p, { status: 200 }); } },
  };
}
const req = (path, init = {}) => new Request("https://hq.example.test" + path, init);
const login = (env, given) => worker.fetch(req("/login", { method: "POST", headers: { "content-type": "application/x-www-form-urlencoded" }, body: "passcode=" + encodeURIComponent(given) }), env);
async function cookieFor(env, given = GOOD) {
  const r = await login(env, given);
  return (r.headers.get("set-cookie") || "").split(";")[0];
}
async function assertLoginOnly(res, env, why) {
  const body = await res.text();
  assert.equal(res.status, 200, why + ": status 200");
  assert.ok(!res.headers.get("www-authenticate"), why + ": no WWW-Authenticate");
  assert.ok(body.includes('name="passcode"'), why + ": login html");
  assert.ok(!body.includes(MARK), why + ": zero data bytes");
  assert.equal(env.calls.length, 0, why + ": assets never called");
}

test("no cookie: login html, zero data, on / and /data.json and others", async () => {
  for (const p of ["/", "/data.json", "/hq.html", "//data.json", "/%2e%2e/data.json", "/data.json?x=1", "/anything", "/data.json/", "/DATA.JSON"]) {
    const env = makeEnv();
    await assertLoginOnly(await worker.fetch(req(p), env), env, "GET " + p);
  }
});

test("no cookie: other methods and HEAD also get login only", async () => {
  for (const m of ["POST", "PUT", "DELETE", "HEAD", "OPTIONS"]) {
    const env = makeEnv();
    const res = await worker.fetch(req("/data.json", { method: m }), env);
    assert.equal(res.status, 200, m);
    assert.equal(env.calls.length, 0, m);
    assert.ok(!(await res.text()).includes(MARK));
  }
});

test("wrong phrase: login html, no cookie, no data", async () => {
  for (const bad of ["wrong", "", GOOD + "x", GOOD.slice(0, -1), GOOD.toUpperCase(), "a".repeat(5000)]) {
    const env = makeEnv();
    const res = await login(env, bad);
    assert.equal(res.status, 200, "bad=" + bad.slice(0, 8));
    assert.ok(!res.headers.get("set-cookie"));
    assert.ok(!res.headers.get("www-authenticate"));
    assert.ok(!(await res.text()).includes(MARK));
    assert.equal(env.calls.length, 0);
  }
});

test("right phrase: cookie is HttpOnly, Secure, SameSite=Strict and serves data", async () => {
  const env = makeEnv();
  const r = await login(env, GOOD);
  assert.equal(r.status, 303);
  const sc = r.headers.get("set-cookie");
  assert.match(sc, /HttpOnly/); assert.match(sc, /Secure/); assert.match(sc, /SameSite=Strict/); assert.match(sc, /Path=\//);
  assert.ok(!sc.includes(GOOD) && !sc.includes(encodeURIComponent(GOOD)), "phrase never in the cookie");
  const cookie = sc.split(";")[0];
  for (const [p, want] of [["/", "/hq.html"], ["/hq.html", "/hq.html"], ["/data.json", "/data.json"]]) {
    const res = await worker.fetch(req(p, { headers: { cookie } }), env);
    assert.equal(res.status, 200);
    assert.equal(await res.text(), MARK + want);
    assert.equal(res.headers.get("cache-control"), "no-store");
  }
});

test("right cookie, path outside the allowlist: 404 and assets not called", async () => {
  const env = makeEnv();
  const cookie = await cookieFor(env);
  for (const p of ["/.env", "/worker.mjs", "/../x", "/data.json.bak", "/login.html"]) {
    const res = await worker.fetch(req(p, { headers: { cookie } }), env);
    assert.equal(res.status, 404, p);
  }
  assert.equal(env.calls.length, 0);
});

test("forged, expired, malformed and foreign cookies are refused", async () => {
  const env = makeEnv();
  const good = await cookieFor(env);
  const [name, val] = good.split("=");
  const [exp, sig] = val.split(".");
  const foreign = await cookieFor(makeEnv(OTHER), OTHER);
  const flipped = sig.slice(0, -1) + (sig.endsWith("0") ? "1" : "0");
  const past = String(Math.floor(Date.now() / 1000) - 10);
  const forged = [
    `${name}=${exp}.${flipped}`, `${name}=${past}.${sig}`, `${name}=${Number(exp) + 99999}.${sig}`,
    `${name}=${exp}`, `${name}=.`, `${name}=${exp}.${sig}.extra`, `${name}=${"9".repeat(40)}.${sig}`,
    foreign, `${name}=${exp}.${"0".repeat(64)}`, "other=1", `${name}=`,
  ];
  for (const c of forged) {
    const e = makeEnv();
    await assertLoginOnly(await worker.fetch(req("/data.json", { headers: { cookie: c } }), e), e, "cookie " + c.slice(0, 30));
  }
});

test("a correctly signed but expired cookie is refused", async () => {
  const { createHmac } = await import("node:crypto");
  const past = String(Math.floor(Date.now() / 1000) - 10);
  const sig = createHmac("sha256", GOOD).update("hq1:" + past).digest("hex");
  const env = makeEnv();
  await assertLoginOnly(await worker.fetch(req("/data.json", { headers: { cookie: `hq_session=${past}.${sig}` } }), env), env, "expired");
  // the same construction with a future expiry IS accepted, so the test above is not passing by accident
  const future = String(Math.floor(Date.now() / 1000) + 600);
  const sig2 = createHmac("sha256", GOOD).update("hq1:" + future).digest("hex");
  const res = await worker.fetch(req("/data.json", { headers: { cookie: `hq_session=${future}.${sig2}` } }), env);
  assert.equal(await res.text(), MARK + "/data.json");
});

test("missing or short secret fails closed, even when the given text matches it", async () => {
  for (const g of [undefined, "", "short", "x".repeat(11)]) {
    const env = makeEnv(g);
    const res = await login(env, g ?? "");
    assert.equal(res.status, 200);
    assert.ok(!res.headers.get("set-cookie"), "no cookie issued for " + JSON.stringify(g));
    await assertLoginOnly(await worker.fetch(req("/data.json"), env), env, "unconfigured");
  }
});

test("changing the secret ends old sessions", async () => {
  const env = makeEnv();
  const cookie = await cookieFor(env);
  const rotated = makeEnv(NEWER);
  await assertLoginOnly(await worker.fetch(req("/data.json", { headers: { cookie } }), rotated), rotated, "rotated");
});

test("logout clears the cookie", async () => {
  const res = await worker.fetch(req("/logout", { method: "POST" }), makeEnv());
  assert.match(res.headers.get("set-cookie"), /Max-Age=0/);
});

test("authed non-GET is 405, not data", async () => {
  const env = makeEnv();
  const cookie = await cookieFor(env);
  const res = await worker.fetch(req("/data.json", { method: "PUT", headers: { cookie } }), env);
  assert.equal(res.status, 405);
});

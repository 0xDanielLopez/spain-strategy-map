import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const fx = (n) => JSON.parse(readFileSync(new URL(`./fixtures/${n}.json`, import.meta.url), "utf8"));
const store = new Map();
globalThis.caches = {
  default: {
    async match(req) { const r = store.get(req.url); return r ? r.clone() : undefined; },
    async put(req, res) { store.set(req.url, res); },
  },
};
let fail = false;
let noAlerts = false;
const calls = [];
globalThis.fetch = async (url, init) => {
  calls.push({ url: String(url), ua: init.headers["User-Agent"], key: init.headers["x-api-key"] });
  if (fail) throw new Error("down");
  const u = String(url);
  if (u.includes("alerts.json") && noAlerts) throw new Error("alerts down");
  const body = u.includes("alerts.json") ? fx("alerts")
    : u.includes("vehicle_positions_LD") ? fx("vehicle_positions_LD")
    : u.includes("vehicle_positions") ? fx("vehicle_positions")
    : u.includes("trip_updates_LD") ? fx("trip_updates_LD")
    : u.includes("trip_updates") ? fx("trip_updates")
    : { ac: fx("adsb")[0].ac };
  return new Response(JSON.stringify(body));
};
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example,http://localhost:8799" };
const ctx = { waitUntil() {} };
const req = (path, origin, method = "GET") => new Request("https://x.test" + path, { method, headers: origin ? { Origin: origin } : {} });

test("404 and CORS", async () => {
  assert.equal((await worker.fetch(req("/nope"), env, ctx)).status, 404);
  const ok = await worker.fetch(req("/trains", "https://ok.example"), env, ctx);
  assert.equal(ok.status, 200);
  assert.equal(ok.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
  assert.equal(ok.headers.get("Cache-Control"), "public, max-age=15");
  assert.equal(calls[0].ua, "spain-strategy-map/1.0 (open-source map project)");
  const bad = await worker.fetch(req("/trains", "https://evil.example"), env, ctx);
  assert.equal(bad.headers.get("Access-Control-Allow-Origin"), null);
  const pre = await worker.fetch(req("/flights", "http://localhost:8799", "OPTIONS"), env, ctx);
  assert.equal(pre.status, 204);
  assert.equal(pre.headers.get("Access-Control-Allow-Origin"), "http://localhost:8799");
});

test("flights route and stale fallback", async () => {
  const f = await (await worker.fetch(req("/flights"), env, ctx)).json();
  assert.ok(f.flights.length > 0 && f.stale === false);
  // force expiry of the fresh copy, then break upstream
  const real = Date.now;
  Date.now = () => real() + 400_000; // the fresh copy lasts 360 s
  fail = true;
  try {
    const res = await worker.fetch(req("/flights"), env, ctx);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("X-Live-Stale"), "1");
    assert.equal((await res.json()).stale, true);
  } finally { Date.now = real; fail = false; }
});

test("flights: 4 circles, the key goes only to adsb.lol and only when the secret exists", async () => {
  const real = Date.now;
  Date.now = () => real() + 800_000; // past the fresh copy
  try {
    calls.length = 0;
    await worker.fetch(req("/flights"), { ...env, ADSB_LOL_KEY: "test-key" }, ctx);
    const adsb = calls.filter((c) => c.url.includes("api.adsb.lol"));
    assert.equal(adsb.length, 4);
    assert.ok(adsb.every((c) => c.key === "test-key"));
    Date.now = () => real() + 1_600_000;
    calls.length = 0;
    await worker.fetch(req("/flights"), env, ctx);
    assert.ok(calls.filter((c) => c.url.includes("api.adsb.lol")).every((c) => c.key === undefined));
    calls.length = 0;
    await worker.fetch(req("/trains"), { ...env, ADSB_LOL_KEY: "test-key" }, ctx);
    assert.ok(calls.length > 0 && calls.every((c) => c.key === undefined));
  } finally { Date.now = real; }
});

test("trains: adds cancelled and alerts; a failing alerts feed leaves trains working", async () => {
  const before = calls.length;
  const t = await (await worker.fetch(req("/trains"), env, ctx)).json();
  assert.ok(Array.isArray(t.alerts) && t.alerts.length > 0);
  assert.ok(t.cancelled && Number.isInteger(t.cancelled.cercanias));
  assert.ok(t.alerts_error === undefined);
  const real = Date.now;
  Date.now = () => real() + 5_000_000; // past any fake clock set by earlier tests; fresh lasts 25 s
  noAlerts = true;
  try {
    const t2 = await (await worker.fetch(req("/trains"), env, ctx)).json();
    assert.equal(t2.alerts, null);
    assert.equal(t2.alerts_error, true);
    assert.ok(t2.trains.length > 0 && t2.cancelled);
    assert.ok(calls.slice(before).some((c) => c.url.endsWith("alerts.json")));
  } finally { Date.now = real; noAlerts = false; }
});

test("flights with the key: the cron writes a KV snapshot every 6 min and /flights serves it without calling adsb.lol", async () => {
  const kvs = new Map();
  const KV = { async get(k, t) { const v = kvs.get(k); return v == null ? null : t === "json" ? JSON.parse(v) : v; }, async put(k, v) { kvs.set(k, v); } };
  const envK = { ...env, ADSB_LOL_KEY: "test-key", LIVE_KV: KV };
  const waits = [];
  const ctxW = { waitUntil(p) { waits.push(p); } };
  const real = Date.now;
  try {
    calls.length = 0;
    await worker.scheduled({ scheduledTime: 6 * 60000 * 1000 + 60000 }, envK, ctxW); // minute not divisible by 6
    await Promise.all(waits);
    assert.equal(kvs.size, 0);
    assert.equal(calls.filter((c) => c.url.includes("api.adsb.lol")).length, 0);
    await worker.scheduled({ scheduledTime: 6 * 60000 * 1000 }, { ...env, LIVE_KV: KV }, ctxW); // no key: nothing
    await Promise.all(waits);
    assert.equal(kvs.size, 0);
    await worker.scheduled({ scheduledTime: 6 * 60000 * 1000 }, envK, ctxW);
    await Promise.all(waits);
    assert.equal(calls.filter((c) => c.url.includes("api.adsb.lol")).length, 4);
    const snap = JSON.parse(kvs.get("flights"));
    assert.ok(snap.body.flights.length > 0 && Number.isFinite(snap.at));
    Date.now = () => real() + 3_000_000; // fresh caches gone, snapshot is old in wall time: rewrite it as new
    kvs.set("flights", JSON.stringify({ at: Date.now(), body: { ...snap.body, updated: "from-kv" } }));
    calls.length = 0;
    const f = await (await worker.fetch(req("/flights"), envK, ctx)).json();
    assert.equal(f.updated, "from-kv");
    assert.equal(calls.length, 0);
    // snapshot older than 15 min (cron stopped): build on demand
    Date.now = () => real() + 3_000_000 + 16 * 60_000;
    calls.length = 0;
    const g = await (await worker.fetch(req("/flights"), envK, ctx)).json();
    assert.notEqual(g.updated, "from-kv");
    assert.equal(calls.filter((c) => c.url.includes("api.adsb.lol")).length, 4);
  } finally { Date.now = real; }
});

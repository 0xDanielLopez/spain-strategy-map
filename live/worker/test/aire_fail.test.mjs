import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const raw = readFileSync(new URL("./fixtures/miteco_wfs_aire_excerpt.json", import.meta.url), "utf8");
const store = new Map();
globalThis.caches = {
  default: {
    async match(req) { const r = store.get(req.url); return r ? r.clone() : undefined; },
    async put(req, res) { store.set(req.url, res); },
  },
};
let answer = () => new Response(raw, { headers: { "Content-Type": "application/json" } });
const calls = [];
globalThis.fetch = async (url, init) => { calls.push({ url: String(url), ua: init.headers["User-Agent"] }); return answer(); };
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example" };
const get = () => worker.fetch(new Request("https://x.test/aire", { headers: { Origin: "https://ok.example" } }), env, { waitUntil() {} });

test("with no copy and the source down (503) or answering garbage: 502, never cached", async () => {
  answer = () => new Response("boom", { status: 503 });
  let res = await get();
  assert.equal(res.status, 502);
  assert.equal(res.headers.get("Cache-Control"), "no-store");
  assert.equal(res.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
  const b = await res.json();
  assert.equal(b.error, "upstream unavailable");
  assert.match(b.detail, /503/);
  answer = () => new Response("<html>gateway</html>", { status: 200 });
  res = await get();
  assert.equal(res.status, 502);
  assert.match((await res.json()).detail, /not JSON/);
  assert.equal(store.size, 0);
});

test("GET /aire: payload, one call, 30 min fresh; then upstream failure or an exception report -> the stale copy", async () => {
  answer = () => new Response(raw, { headers: { "Content-Type": "application/json" } });
  const n = calls.length;
  const res = await get();
  assert.equal(res.status, 200);
  const b = await res.json();
  assert.deepEqual(Object.keys(b), ["source", "licence_note", "provisional", "updated", "stale", "stations"]);
  assert.match(b.source, /^MITECO, datos provisionales/);
  assert.match(b.licence_note, /Ley 37\/2007/);
  assert.ok(!/CC BY/i.test(b.licence_note));
  assert.equal(b.provisional, true);
  assert.equal(b.stale, false);
  assert.equal(b.stations.length, 10);
  assert.equal(calls.length, n + 1);
  assert.match(calls[n].url, /^https:\/\/gis\.miteco\.gob\.es\/geoserver\/evaluacionambiental\/ows\?service=WFS&version=1\.1\.0/);
  assert.equal(calls[n].ua, "spain-strategy-map/1.0 (open-source map project)");
  assert.ok(store.has("https://live-cache.invalid/fresh/aire") && store.has("https://live-cache.invalid/good/aire"));

  const real = Date.now;
  try {
    Date.now = () => real() + 20 * 60_000;
    await get();
    assert.equal(calls.length, n + 1, "still fresh at 20 min");
    answer = () => { throw new Error("down"); };
    Date.now = () => real() + 40 * 60_000;
    let again = await get();
    assert.equal(again.status, 200);
    assert.equal(again.headers.get("X-Live-Stale"), "1");
    let s = await again.json();
    assert.equal(s.stale, true);
    assert.deepEqual(s.stations, b.stations);
    assert.equal(s.provisional, true);
    answer = () => new Response('{"exceptions":[{"code":"NoApplicableCode"}]}', { status: 200 });
    Date.now = () => real() + 75 * 60_000;
    s = await (await get()).json();
    assert.equal(s.stale, true);
    assert.deepEqual(s.stations, b.stations);
  } finally {
    Date.now = real;
  }
});

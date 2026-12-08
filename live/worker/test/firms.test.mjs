import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Fixture: the first 9 data rows are VERBATIM rows (every 9th) of a real answer of the FIRMS area API captured on
// 2026-12-08, product VIIRS_NOAA21_NRT, box -18.5,27.5,4.5,44.0, 1 day (79 rows; all real rows were confidence "n").
// The last 4 lines are HAND-MADE extras in the same format: a high-confidence row, a low-confidence row with empty frp,
// a row in Paris (outside the box) and a malformed row (bright_ti4 not a number, too few columns).
const raw = readFileSync(new URL("./fixtures/firms_viirs_noaa21_nrt.csv", import.meta.url), "utf8");
const KEY = "TESTKEY0123456789abcdef";

const store = new Map();
globalThis.caches = {
  default: {
    async match(req) { const r = store.get(req.url); return r ? r.clone() : undefined; },
    async put(req, res) { store.set(req.url, res); },
  },
};
let answer = () => new Response(raw, { headers: { "Content-Type": "text/csv" } });
const calls = [];
globalThis.fetch = async (url, init) => { calls.push(String(url)); return answer(); };
const { parseFirms, firmsUrl, firmsUrlRedacted } = await import("../src/firms.js");
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example", FIRMS_MAP_KEY: KEY };
const get = (e = env) => worker.fetch(new Request("https://x.test/firms", { headers: { Origin: "https://ok.example" } }), e, { waitUntil() {} });

test("parse: by header name, malformed and out-of-box rows skipped, sorted newest first, time padded, 4 decimals", () => {
  const items = parseFirms(raw);
  assert.equal(items.length, 11);
  assert.deepEqual(items[0], [-5.9823, 37.3889, "2026-12-08", "1329", "h", 11.8, "D"]);
  assert.ok(items.some((i) => i[0] === -7.2477 && i[1] === 38.8318 && i[3] === "1327" && i[5] === 11.26));
  assert.deepEqual(items[items.length - 1], [3.9874, 32.2749, "2026-12-08", "0028", "n", 4.39, "N"]);
  assert.deepEqual(items.find((i) => i[3] === "0148"), [-16.2501, 28.4601, "2026-12-08", "0148", "l", null, "N"]);
  assert.deepEqual(items.find((i) => i[3] === "0028"), [3.9874, 32.2749, "2026-12-08", "0028", "n", 4.39, "N"]);
  assert.ok(items.some((i) => i[3] === "0206"));
  const keys = items.map((i) => i[2] + i[3]);
  assert.deepEqual(keys, [...keys].sort().reverse());
  assert.equal(new Set(items.map((i) => i[3])).size < items.length, true);
  assert.deepEqual(new Set(items.map((i) => i[4])), new Set(["l", "n", "h"]));
  assert.ok(!items.some((i) => Math.abs(i[1] - 48.8566) < 0.01), "Paris is outside the box");
});

test("parse: box filter edges, padded time, columns in another order, not-a-CSV body throws without echoing it", () => {
  const h = "acq_time,latitude,longitude,acq_date,confidence,daynight,frp\n";
  const rows = parseFirms(h + "5,27.5,-18.5,2026-12-08,h,N,1\n112,44.0,4.5,2026-12-08,l,D,2\n5,27.49,0,2026-12-08,n,D,1\n5,40,4.51,2026-12-08,n,D,1\n");
  assert.deepEqual(rows.map((r) => r[3]), ["0112", "0005"]);
  assert.equal(rows.length, 2);
  assert.throws(() => parseFirms("Invalid MAP_KEY secret-ish text"), /not a FIRMS CSV/);
  assert.throws(() => parseFirms(""), /empty/);
  assert.equal(parseFirms("latitude,longitude,acq_date,acq_time,confidence\n").length, 0);
});

test("URL carries the key only in the path; the redacted form hides it", () => {
  assert.equal(firmsUrl(KEY), `https://firms.modaps.eosdis.nasa.gov/api/area/csv/${KEY}/VIIRS_NOAA21_NRT/-18.5,27.5,4.5,44/1`);
  assert.equal(firmsUrlRedacted(), "https://firms.modaps.eosdis.nasa.gov/api/area/csv/***/VIIRS_NOAA21_NRT/-18.5,27.5,4.5,44/1");
});

test("no key: 503 {error: not configured}, no-store, CORS, upstream never called", async () => {
  const n = calls.length;
  for (const e of [{ ALLOWED_ORIGINS: "https://ok.example" }, { ALLOWED_ORIGINS: "https://ok.example", FIRMS_MAP_KEY: "" }]) {
    const res = await get(e);
    assert.equal(res.status, 503);
    assert.equal(res.headers.get("Cache-Control"), "no-store");
    assert.equal(res.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
    assert.deepEqual(await res.json(), { error: "not configured" });
  }
  assert.equal(calls.length, n);
  assert.equal(store.size, 0);
});

test("upstream fails (500, thrown error with the URL in it, bad-key text) and no good copy: 502, key nowhere, nothing cached", async () => {
  for (const mk of [
    () => new Response("boom", { status: 500 }),
    () => { throw new Error(`fetch failed for ${firmsUrl(KEY)}`); },
    () => new Response(`Invalid MAP_KEY ${KEY}`, { status: 200 }),
  ]) {
    answer = mk;
    const res = await get();
    const text = await res.text();
    assert.equal(res.status, 502);
    assert.equal(res.headers.get("Cache-Control"), "no-store");
    assert.equal(res.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
    assert.equal(JSON.parse(text).error, "upstream unavailable");
    assert.ok(!text.includes(KEY) && !text.includes(encodeURIComponent(KEY)), "key leaked: " + text);
  }
  assert.equal(store.size, 0);
});

test("GET /firms: output shape, 30 min fresh, then failure -> stale good copy; the key is in no body", async () => {
  answer = () => new Response(raw, { headers: { "Content-Type": "text/csv" } });
  const n = calls.length;
  const res = await get();
  assert.equal(res.status, 200);
  const text = await res.text();
  const b = JSON.parse(text);
  assert.deepEqual(Object.keys(b), ["meta", "items"]);
  assert.deepEqual(Object.keys(b.meta), ["source", "fetched", "window_h", "count", "area", "attribution"]);
  assert.equal(b.meta.source, "NASA FIRMS, VIIRS NOAA-21 NRT (375 m)");
  assert.equal(b.meta.window_h, 24);
  assert.match(b.meta.area, /incluye países vecinos: la capa filtra por municipio/);
  assert.equal(b.meta.count, 11);
  assert.equal(b.items.length, 11);
  assert.ok(!Number.isNaN(Date.parse(b.meta.fetched)));
  assert.match(b.meta.attribution, /^Incendios: NASA FIRMS \(VIIRS 375 m, casi en tiempo real\), sistema ESDIS de la NASA\./);
  for (const it of b.items) {
    assert.equal(it.length, 7);
    assert.match(it[2], /^\d{4}-\d{2}-\d{2}$/);
    assert.match(it[3], /^\d{4}$/);
    assert.ok("lnh".includes(it[4]) && "DN".includes(it[6]));
    assert.ok(it[5] === null || typeof it[5] === "number");
  }
  assert.ok(!text.includes(KEY));
  assert.equal(calls.length, n + 1);
  assert.equal(calls[n], firmsUrl(KEY));
  assert.ok(store.has("https://live-cache.invalid/fresh/firms") && store.has("https://live-cache.invalid/good/firms"));

  const real = Date.now;
  try {
    Date.now = () => real() + 20 * 60_000;
    await get();
    assert.equal(calls.length, n + 1, "still fresh at 20 min");
    answer = () => { throw new Error(`down ${firmsUrl(KEY)}`); };
    Date.now = () => real() + 40 * 60_000;
    const again = await get();
    assert.equal(again.status, 200);
    assert.equal(again.headers.get("X-Live-Stale"), "1");
    const st = await again.text();
    assert.ok(!st.includes(KEY));
    const s = JSON.parse(st);
    assert.equal(s.stale, true);
    assert.deepEqual(s.items, b.items);
  } finally {
    Date.now = real;
  }
});

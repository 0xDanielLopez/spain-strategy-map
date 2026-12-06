import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseGdacs, inBox, isoUtc, GDACS_URL } from "../src/gdacs.js";

// Real answer of the official GDACS API, captured 06-12-2026 byte for byte from:
// https://www.gdacs.org/gdacsapi/api/Events/geteventlist/eventsbyarea?days=30&geometryArea=POLYGON((-19 26.5,5 26.5,5 45,-19 45,-19 26.5))
// (5 features: 1 outside the box and not naming Spain, 1 drought that names Spain with its point in Austria).
const raw = readFileSync(new URL("./fixtures/gdacs_eventsbyarea_30d.json", import.meta.url), "utf8");

const feature = (over = {}, coords = [-3.7, 40.4]) => ({
  type: "Feature",
  geometry: { type: "Point", coordinates: coords },
  properties: {
    eventtype: "WF", eventid: 1, episodeid: 1, name: "Forest fires in Spain", alertlevel: "Orange", country: "Spain",
    fromdate: "2026-12-01T00:00:00", todate: "2026-12-03T00:00:00",
    url: { report: "https://www.gdacs.org/report.aspx?eventid=1&episodeid=1&eventtype=WF" },
    affectedcountries: [{ iso2: "ES", iso3: "ESP", countryname: "Spain" }],
    ...over,
  },
});
const fc = (...features) => JSON.stringify({ type: "FeatureCollection", features });

const store = new Map();
globalThis.caches = {
  default: {
    async match(req) { const r = store.get(req.url); return r ? r.clone() : undefined; },
    async put(req, res) { store.set(req.url, res); },
  },
};
let fail = false;
let body = raw;
const calls = [];
globalThis.fetch = async (url, init) => {
  calls.push({ url: String(url), ua: init.headers["User-Agent"] });
  if (fail) throw new Error("down");
  return new Response(body, { headers: { "Content-Type": "application/json" } });
};
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example,http://localhost:8799" };
const ctx = { waitUntil() {} };
const req = (path, origin, method = "GET") => new Request("https://x.test" + path, { method, headers: origin ? { Origin: origin } : {} });

test("verbatim fixture: 5 features, 4 kept (the France flood at 6.13 E is outside and does not name Spain)", () => {
  assert.equal(JSON.parse(raw).features.length, 5);
  const ev = parseGdacs(raw);
  assert.deepEqual(ev.map((e) => e.id), ["DR-1018332", "FL-1104298", "FL-1104287", "FL-1104276"]);
  assert.ok(!ev.some((e) => e.id === "FL-1104270"));
  // the drought is kept because its country list names Spain, although its point is in Austria
  assert.equal(ev[0].lat, 47.431);
  assert.deepEqual(ev[2], {
    id: "FL-1104287", type: "FL", level: "green", name: "Flood in Spain", from: "2026-11-15T01:00:00Z", to: "2026-11-17T01:00:00Z",
    lat: 42.344, lon: -7.857, url: "https://www.gdacs.org/report.aspx?eventid=1104287&episodeid=1&eventtype=FL",
  });
});

test("bbox filter: Madrid kept, Japan dropped, Canarias and Baleares kept, just outside dropped", () => {
  const out = (coords, over) => parseGdacs(fc(feature({ country: "X", affectedcountries: [], ...over }, coords))).length;
  assert.equal(out([-3.7038, 40.4168]), 1); // Madrid
  assert.equal(out([139.69, 35.69]), 0); // Japan
  assert.equal(out([-15.43, 28.12]), 1); // Gran Canaria
  assert.equal(out([3.0, 39.6]), 1); // Mallorca
  assert.equal(out([5.5, 40]), 0);
  assert.equal(out([-3, 45.5]), 0);
  assert.equal(out([-3, 26]), 0);
  assert.ok(inBox(26.5, -19) && inBox(45, 5) && !inBox(45.01, 5));
});

test("a far point is kept when the country list or affected countries name Spain", () => {
  const far = [139.69, 35.69];
  assert.equal(parseGdacs(fc(feature({ affectedcountries: [], country: "France, Spain, Italy" }, far))).length, 1);
  assert.equal(parseGdacs(fc(feature({ country: "", affectedcountries: [{ iso3: "ESP", countryname: "Spain" }] }, far))).length, 1);
  assert.equal(parseGdacs(fc(feature({ country: "Spainland", affectedcountries: [] }, far))).length, 0);
});

test("field types, rounding, lower-case level, null end date, name cap", () => {
  const long = "Drought in " + "Albania, ".repeat(40);
  const [e] = parseGdacs(fc(feature({ alertlevel: "Red", todate: "", name: long }, [-3.70381234, 40.41679876])));
  assert.deepEqual(Object.keys(e), ["id", "type", "level", "name", "from", "to", "lat", "lon", "url"]);
  assert.equal(e.id, "WF-1");
  assert.equal(e.level, "red");
  assert.equal(e.to, null);
  assert.equal(e.lat, 40.417);
  assert.equal(e.lon, -3.704);
  assert.ok(e.name.length <= 120 && e.name.endsWith("..."));
  for (const k of ["id", "type", "level", "name", "from", "url"]) assert.equal(typeof e[k], "string", k);
  for (const k of ["lat", "lon"]) assert.equal(typeof e[k], "number", k);
  assert.match(e.from, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/);
  assert.equal(isoUtc("2026-12-01T05:06:07"), "2026-12-01T05:06:07Z");
  assert.equal(isoUtc("01/12/2026"), null);
  // no free text beyond the name is passed through
  const keys = Object.keys(parseGdacs(fc(feature({ htmldescription: "x", description: "y" })))[0]);
  assert.ok(!keys.includes("description") && !keys.includes("htmldescription"));
});

test("damaged features are skipped; an empty collection is valid; garbage throws", () => {
  const bad = [feature({ eventtype: "ZZ" }), feature({ alertlevel: "Blue" }), feature({ fromdate: "x" }), feature({ url: {} }), { type: "Feature" }, feature()];
  assert.equal(parseGdacs(fc(...bad)).length, 1);
  assert.deepEqual(parseGdacs(fc()), []);
  assert.throws(() => parseGdacs("<html>error</html>"), /not JSON/);
  assert.throws(() => parseGdacs('{"message":"Eventtype is required."}'), /FeatureCollection/);
});

test("GET /gdacs: shape, CORS, cache 10 min and one source call", async () => {
  const res = await worker.fetch(req("/gdacs", "https://ok.example"), env, ctx);
  assert.equal(res.status, 200);
  assert.equal(res.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
  const b = await res.json();
  assert.deepEqual(Object.keys(b), ["source", "updated", "stale", "events"]);
  assert.equal(b.source, "GDACS");
  assert.equal(b.stale, false);
  assert.match(b.updated, /^\d{4}-\d{2}-\d{2}T/);
  assert.equal(b.events.length, 4);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, GDACS_URL);
  assert.equal(calls[0].ua, "spain-strategy-map/1.0 (open-source map project)");
  assert.ok(store.has("https://live-cache.invalid/fresh/gdacs") && store.has("https://live-cache.invalid/good/gdacs"));
  await worker.fetch(req("/gdacs"), env, ctx);
  assert.equal(calls.length, 1);
  const off = await worker.fetch(req("/gdacs", "https://evil.example"), env, ctx);
  assert.equal(off.headers.get("Access-Control-Allow-Origin"), null);
  assert.equal((await worker.fetch(req("/gdacs", "https://ok.example", "OPTIONS"), env, ctx)).status, 204);
  assert.equal((await worker.fetch(req("/gdacs", null, "POST"), env, ctx)).status, 405);
});

test("after 10 min the source is read again; if it fails or answers garbage, the last copy is served with stale: true", async () => {
  const real = Date.now;
  const n = calls.length;
  try {
    Date.now = () => real() + 5 * 60_000;
    await worker.fetch(req("/gdacs"), env, ctx);
    assert.equal(calls.length, n, "still fresh at 5 min");
    Date.now = () => real() + 11 * 60_000;
    const again = await (await worker.fetch(req("/gdacs"), env, ctx)).json();
    assert.equal(calls.length, n + 1);
    assert.equal(again.stale, false);
    fail = true;
    Date.now = () => real() + 22 * 60_000;
    const res = await worker.fetch(req("/gdacs", "https://ok.example"), env, ctx);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("X-Live-Stale"), "1");
    const b = await res.json();
    assert.equal(b.stale, true);
    assert.deepEqual(b.events, again.events);
    fail = false;
    body = '{"message":"Eventtype is required."}';
    Date.now = () => real() + 33 * 60_000;
    const broken = await (await worker.fetch(req("/gdacs"), env, ctx)).json();
    assert.equal(broken.stale, true);
    assert.deepEqual(broken.events, again.events);
  } finally { Date.now = real; fail = false; body = raw; }
});

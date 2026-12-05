import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseQuakes, parseTable, inBoxes, isForeignLand, isoUtc, QUAKES_URL } from "../src/quakes.js";

// Real excerpt of the IGN page (get10dias, 05-12-2026): the table header and 16 rows, byte for byte.
const page = readFileSync(new URL("./fixtures/quakes_ign_10dias.html", import.meta.url), "utf8");

const store = new Map();
globalThis.caches = {
  default: {
    async match(req) { const r = store.get(req.url); return r ? r.clone() : undefined; },
    async put(req, res) { store.set(req.url, res); },
  },
};
let fail = false;
let html = page;
const calls = [];
globalThis.fetch = async (url, init) => {
  calls.push({ url: String(url), ua: init.headers["User-Agent"] });
  if (fail) throw new Error("down");
  return new Response(html, { headers: { "Content-Type": "text/html;charset=UTF-8" } });
};
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example,http://localhost:8799" };
const ctx = { waitUntil() {} };
const req = (path, origin, method = "GET") => new Request("https://x.test" + path, { method, headers: origin ? { Origin: origin } : {} });

test("parseTable: 16 verbatim rows, UTC time (not local), depth and place as published", () => {
  const rows = parseTable(page);
  assert.equal(rows.length, 16);
  assert.deepEqual(rows[0], { id: "es2026xuvwj", lat: 28.0943, lon: -16.1526, mag: 1.8, depth: 8, time: "2026-12-05T15:20:44Z", place: "ATLÁNTICO-CANARIAS" });
  // Peninsula in winter: the page lists 02:58:04 UTC and 03:58:04 local; we keep UTC
  assert.equal(rows[1].time, "2026-12-05T02:58:04Z");
  assert.equal(rows[1].place, "GOLFO DE CÁDIZ");
});

test("parseQuakes: geographic filter keeps Spain and its sea, drops Portugal, France, Morocco, Algeria, Madeira and Azores", () => {
  const q = parseQuakes(page);
  const places = q.map((r) => r[5]);
  assert.deepEqual(places, [
    "ATLÁNTICO-CANARIAS", "GOLFO DE CÁDIZ", "NE VILLAR DEL HUMO.CU", "N BARLOVENTO.ILP", "ALBORÁN SUR",
    "MEDITERRÁNEO-BALEARES", "W FRONTERA.IHI",
  ]);
  for (const gone of ["NE ALCOCHETE.POR", "NW LA MONGIE.FRA", "SE OUAZZANE.MAC", "N SETIF.ARG", "ATLÁNTICO-PORTUGAL", "ATLÁNTICO-MADEIRA", "AZORES-CABO DE SAN VICENTE", "GOLFO DE LEÓN"]) {
    assert.ok(!places.includes(gone), gone);
  }
  for (const kept of ["ATLÁNTICO-CANARIAS", "GOLFO DE CÁDIZ", "N BARLOVENTO.ILP", "ALBORÁN SUR", "MEDITERRÁNEO-BALEARES", "W FRONTERA.IHI"]) {
    assert.ok(places.includes(kept), kept);
  }
});

test("parseQuakes: compact tuple [lon, lat, mag, depth_km, time_iso, place], newest first", () => {
  const q = parseQuakes(page);
  assert.deepEqual(q[0], [-16.1526, 28.0943, 1.8, 8, "2026-12-05T15:20:44Z", "ATLÁNTICO-CANARIAS"]);
  const times = q.map((r) => r[4]);
  assert.deepEqual([...times].sort().reverse(), times);
});

test("parseQuakes: minimum magnitude 1.5 (the page also lists felt events below it)", () => {
  assert.ok(parseTable(page).some((r) => r.mag < 1.5), "fixture has a 1.2 event (W CÁJAR.GR)");
  assert.ok(parseQuakes(page).every((r) => r[2] >= 1.5));
  assert.ok(!parseQuakes(page).some((r) => /CÁJAR/.test(r[5])));
  assert.equal(parseQuakes(page, 1.8).every((r) => r[2] >= 1.8), true);
  assert.ok(parseQuakes(page, 1.8).length < parseQuakes(page).length);
});

test("boxes and foreign land", () => {
  assert.ok(inBoxes(35.31, -2.09)); // Alboran south, near Melilla
  assert.ok(inBoxes(35.89, -5.32)); // Ceuta
  assert.ok(inBoxes(39.5, 4.3)); // Menorca
  assert.ok(inBoxes(28.1, -16.2)); // Tenerife
  assert.ok(inBoxes(27.65, -18.15)); // El Hierro
  assert.ok(!inBoxes(32.05, -15.95)); // Madeira
  assert.ok(!inBoxes(0, 0));
  assert.ok(!inBoxes(34.6, -3.8)); // Morocco, Rif coast, south of 35 N
  assert.ok(isForeignLand("NE ALCOCHETE.POR") && isForeignLand("SE OUAZZANE.MAC") && isForeignLand("N SETIF.ARG"));
  assert.ok(!isForeignLand("W BERJA.AL") && !isForeignLand("GOLFO DE CÁDIZ") && !isForeignLand("N BARLOVENTO.ILP"));
});

test("parser: damaged rows are dropped; a page without the table or the columns throws", () => {
  const bad = page.replace("<td class=\"tar\">28.0943</td>", "<td class=\"tar\">x</td>");
  assert.equal(parseTable(bad).length, 15);
  assert.throws(() => parseTable("<html>mantenimiento</html>"), /no table/);
  assert.throws(() => parseTable(page.replace(/Profundidad/g, "Prof")), /columns/);
  assert.throws(() => parseTable("<table><tr><th>Evento</th></tr></table>"), /columns/);
  assert.equal(isoUtc("05/12/2026", "5:01:02"), "2026-12-05T05:01:02Z");
  assert.equal(isoUtc("2026-12-05", "05:01:02"), null);
});

test("GET /quakes: shape, CORS, cache 5 min and one source call", async () => {
  const res = await worker.fetch(req("/quakes", "https://ok.example"), env, ctx);
  assert.equal(res.status, 200);
  assert.equal(res.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
  assert.equal(res.headers.get("Cache-Control"), "public, max-age=15");
  const b = await res.json();
  assert.deepEqual(Object.keys(b), ["source", "licence", "updated", "stale", "quakes"]);
  assert.match(b.source, /Instituto Geográfico Nacional/);
  assert.match(b.licence, /CC BY 4\.0.*avisolegal/);
  assert.equal(b.stale, false);
  assert.match(b.updated, /^\d{4}-\d{2}-\d{2}T/);
  assert.ok(b.quakes.length > 0);
  assert.equal(calls.length, 1);
  // the Cache API gets both layers (the 5 min fresh copy and the 6 h last good one)
  assert.ok(store.has("https://live-cache.invalid/fresh/quakes") && store.has("https://live-cache.invalid/good/quakes"));
  assert.equal(calls[0].url, QUAKES_URL);
  assert.equal(calls[0].ua, "spain-strategy-map/1.0 (open-source map project)");
  // a second request inside 5 min does not touch the source
  await worker.fetch(req("/quakes"), env, ctx);
  assert.equal(calls.length, 1);
  const off = await worker.fetch(req("/quakes", "https://evil.example"), env, ctx);
  assert.equal(off.headers.get("Access-Control-Allow-Origin"), null);
});

test("OPTIONS, HEAD and other methods", async () => {
  assert.equal((await worker.fetch(req("/quakes", "https://ok.example", "OPTIONS"), env, ctx)).status, 204);
  assert.equal((await worker.fetch(req("/quakes", null, "POST"), env, ctx)).status, 405);
});

test("after 5 min the source is read again; if it fails, the last copy is served with stale: true", async () => {
  const real = Date.now;
  const n = calls.length;
  try {
    Date.now = () => real() + 6 * 60_000;
    const again = await (await worker.fetch(req("/quakes"), env, ctx)).json();
    assert.equal(calls.length, n + 1);
    assert.equal(again.stale, false);
    fail = true;
    Date.now = () => real() + 12 * 60_000;
    const res = await worker.fetch(req("/quakes", "https://ok.example"), env, ctx);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("X-Live-Stale"), "1");
    const b = await res.json();
    assert.equal(b.stale, true);
    assert.deepEqual(b.quakes, again.quakes);
    // a changed page that no longer parses is a failure too, never an empty map
    fail = false;
    html = "<html>sin tabla</html>";
    const broken = await (await worker.fetch(req("/quakes"), env, ctx)).json();
    assert.equal(broken.stale, true);
    assert.deepEqual(broken.quakes, again.quakes);
  } finally { Date.now = real; fail = false; html = page; }
});

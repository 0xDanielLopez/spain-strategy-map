import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseTraffic, inBox, TRAFFIC_URL } from "../src/traffic.js";

// Real answer of the DGT National Access Point (DATEX II v3.7, Spanish profile), fetched 06-12-2026 from:
// https://nap.dgt.es/datex2/v3/dgt/SituationPublication/datex2_v37.xml
// The fixture is a VERBATIM excerpt: the real header and root element, 30 whole <sit:situation> elements (the first 25 of
// the file plus 5 taken further down: Generic, SpeedManagement, PoorEnvironmentConditions, AbnormalTraffic, accident)
// and the real closing tag. 45 records. The full file had 589 situations and 762 records that day.
const raw = readFileSync(new URL("./fixtures/dgt_datex2_v37_excerpt.xml", import.meta.url), "utf8");

// Minimal synthetic record for the cases the excerpt does not cover.
const rec = ({ id = "1", type = "RoadOrCarriagewayOrLaneManagement", lat = "40.4168", lon = "-3.7038", start = "2026-12-01T10:00:00.000+01:00", body = "", road = "A-4" } = {}) =>
  `<sit:situationRecord xsi:type="sit:${type}" id="${id}" version="1"><sit:validity><com:validityTimeSpecification><com:overallStartTime>${start}</com:overallStartTime></com:validityTimeSpecification></sit:validity>` +
  `<sit:locationReference><loc:roadInformation><loc:roadName>${road}</loc:roadName></loc:roadInformation><loc:tpegPointLocation><loc:point><loc:pointCoordinates><loc:latitude>${lat}</loc:latitude><loc:longitude>${lon}</loc:longitude></loc:pointCoordinates></loc:point></loc:tpegPointLocation></sit:locationReference>${body}</sit:situationRecord>`;
const payload = (...recs) => `<?xml version="1.0"?><d2:payload xsi:type="sit:SituationPublication"><sit:situation id="s">${recs.join("")}</sit:situation></d2:payload>`;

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
  return new Response(body, { headers: { "Content-Type": "text/xml" } });
};
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example,http://localhost:8799" };
const ctx = { waitUntil() {} };
const req = (path, origin, method = "GET") => new Request("https://x.test" + path, { method, headers: origin ? { Origin: origin } : {} });

test("verbatim excerpt: 30 situations, 45 records, all kept, ids unique, counts per kind", () => {
  assert.equal((raw.match(/<sit:situation /g) || []).length, 30);
  assert.equal((raw.match(/<sit:situationRecord /g) || []).length, 45);
  const inc = parseTraffic(raw);
  assert.equal(inc.length, 45);
  assert.equal(new Set(inc.map((i) => i.id)).size, 45);
  const by = {};
  for (const i of inc) by[i.kind] = (by[i.kind] || 0) + 1;
  assert.deepEqual(by, { obras: 25, cierre: 6, otro: 11, meteo: 1, retencion: 1, accidente: 1 });
});

test("verbatim records: road works, closure, accident, fog, slow traffic", () => {
  const by = Object.fromEntries(parseTraffic(raw).map((i) => [i.id, i]));
  // segment: the point is the "from" end, km is the km of that end; start time converted to UTC
  assert.deepEqual(by["18811074"], {
    id: "18811074", kind: "obras", what: "Carriles estrechos", road: "N-400", km: 37.1, dir: "ambos sentidos", level: null,
    from: "2025-12-12T07:05:19Z", to: null, lat: 39.9937, lon: -3.6075,
  });
  assert.equal(by["16676270"].kind, "cierre"); // roadClosed
  assert.equal(by["16676270"].what, "Carretera cortada");
  assert.equal(by["16676270"].level, "highest");
  assert.equal(by["20054052"].what, "Calzada cortada"); // carriagewayClosures
  assert.equal(by["23477355"].kind, "accidente");
  assert.equal(by["23477355"].dir, "suroeste");
  assert.equal(by["30574989"].kind, "meteo");
  assert.equal(by["30574989"].what, "Niebla");
  assert.equal(by["25901572"].kind, "retencion"); // AbnormalTraffic, although its cause is rockfalls
  assert.equal(by["25901572"].what, "Tráfico lento");
  assert.equal(by["25901572"].level, "low");
  assert.equal(by["19554092"].to, "2027-01-15T07:00:00Z"); // end time
  assert.equal(by["20394561"].kind, "otro"); // rockfalls
  assert.equal(by["20394561"].what, "Desprendimientos");
});

test("field types, rounding, key order and the allowed values", () => {
  const KINDS = new Set(["obras", "accidente", "retencion", "meteo", "cierre", "otro"]);
  for (const i of parseTraffic(raw)) {
    assert.deepEqual(Object.keys(i), ["id", "kind", "what", "road", "km", "dir", "level", "from", "to", "lat", "lon"]);
    for (const k of ["id", "kind", "what", "from"]) assert.equal(typeof i[k], "string", k);
    for (const k of ["road", "dir", "level", "to"]) assert.ok(i[k] === null || typeof i[k] === "string", k);
    assert.ok(i.km === null || typeof i.km === "number");
    assert.ok(KINDS.has(i.kind));
    assert.ok(i.what.length > 0 && i.what.length <= 40);
    assert.match(i.from, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/);
    assert.ok(inBox(i.lat, i.lon));
    assert.equal(i.lat, Math.round(i.lat * 1e4) / 1e4);
    assert.equal(i.lon, Math.round(i.lon * 1e4) / 1e4);
  }
  const [r] = parseTraffic(payload(rec({ lat: "40.41679876", lon: "-3.70381234" })));
  assert.equal(r.lat, 40.4168);
  assert.equal(r.lon, -3.7038);
  assert.equal(r.km, null);
});

test("kind table: each branch", () => {
  const k = (type, body) => parseTraffic(payload(rec({ type, body })))[0];
  const cause = (c) => `<sit:cause><sit:causeType>${c}</sit:causeType></sit:cause>`;
  assert.equal(k("GenericSituationRecord", cause("roadMaintenance")).kind, "obras");
  assert.equal(k("GenericSituationRecord", cause("accident")).kind, "accidente");
  assert.equal(k("AbnormalTraffic", "<sit:abnormalTrafficType>queuingTraffic</sit:abnormalTrafficType>").kind, "retencion");
  assert.equal(k("PoorEnvironmentConditions", "<sit:poorEnvironmentType>snowfall</sit:poorEnvironmentType>").what, "Nieve");
  assert.equal(k("GenericSituationRecord", cause("poorEnvironment")).kind, "meteo");
  assert.equal(k("RoadOrCarriagewayOrLaneManagement", "<sit:roadOrCarriagewayOrLaneManagementType>roadClosed</sit:roadOrCarriagewayOrLaneManagementType>").kind, "cierre");
  // a lane closure alone does not close the road
  const lane = k("RoadOrCarriagewayOrLaneManagement", "<sit:roadOrCarriagewayOrLaneManagementType>laneClosures</sit:roadOrCarriagewayOrLaneManagementType>");
  assert.equal(lane.kind, "otro");
  assert.equal(lane.what, "Carril cerrado");
  assert.deepEqual([k("GenericSituationRecord", "").kind, k("GenericSituationRecord", "").what], ["otro", "Incidencia"]);
});

test("bbox filter: Madrid, Canarias, Baleares kept; Paris, Japan, just outside dropped", () => {
  const n = (lat, lon) => parseTraffic(payload(rec({ lat: String(lat), lon: String(lon) }))).length;
  assert.equal(n(40.4168, -3.7038), 1);
  assert.equal(n(28.12, -15.43), 1);
  assert.equal(n(39.6, 3.0), 1);
  assert.equal(n(48.85, 2.35), 0);
  assert.equal(n(35.69, 139.69), 0);
  assert.equal(n(45.01, 0), 0);
  assert.equal(n(26.4, -15), 0);
  assert.equal(n(40, 5.01), 0);
  assert.ok(inBox(26.5, -19) && inBox(45, 5) && !inBox(45.01, 5));
});

test("dedupe by record id; damaged records and odd road names are handled", () => {
  assert.equal(parseTraffic(payload(rec({ id: "7" }), rec({ id: "7" }), rec({ id: "8" }))).length, 2);
  // two records of one situation at the same point are both kept
  assert.equal(parseTraffic(payload(rec({ id: "1" }), rec({ id: "2" }))).length, 2);
  const bad = [rec({ id: "a", lat: "x" }), rec({ id: "b", start: "nope" }), rec({ id: "c", lat: "" }), rec({ id: "d" })];
  assert.deepEqual(parseTraffic(payload(...bad)).map((i) => i.id), ["d"]);
  assert.equal(parseTraffic(payload(rec({ road: "Calle del Hacedor, 5 <b>x</b>" })))[0].road, null);
  assert.equal(parseTraffic(payload(rec({ road: "AP-7" })))[0].road, "AP-7");
});

test("no free text is passed through", () => {
  const free = '<sit:generalPublicComment><com:comment><com:values><com:value>Call 600 123 456</com:value></com:values></com:comment></sit:generalPublicComment><loc:roadDestination>Somewhere</loc:roadDestination>';
  const [i] = parseTraffic(payload(rec({ body: free })));
  assert.ok(!JSON.stringify(i).includes("600 123") && !JSON.stringify(i).includes("Somewhere"));
});

test("empty payload is valid; broken bodies throw", () => {
  assert.deepEqual(parseTraffic('<d2:payload xsi:type="sit:SituationPublication"></d2:payload>'), []);
  assert.throws(() => parseTraffic("<html>error</html>"), /not a DATEX II payload/);
  assert.throws(() => parseTraffic(raw.slice(0, raw.length - 20)), /not a DATEX II payload/); // truncated
  assert.throws(() => parseTraffic('{"json":true}'), /not a DATEX II payload/);
  assert.throws(() => parseTraffic('<d2:payload><x:situationRecord id="1"></x:situationRecord></d2:payload>'), /namespace/);
});

test("GET /traffic: shape, CORS, cache 2 min and one source call", async () => {
  const res = await worker.fetch(req("/traffic", "https://ok.example"), env, ctx);
  assert.equal(res.status, 200);
  assert.equal(res.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
  const b = await res.json();
  assert.deepEqual(Object.keys(b), ["source", "updated", "stale", "incidents"]);
  assert.equal(b.source, "DGT");
  assert.equal(b.stale, false);
  assert.match(b.updated, /^\d{4}-\d{2}-\d{2}T/);
  assert.equal(b.incidents.length, 45);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, TRAFFIC_URL);
  assert.equal(calls[0].ua, "spain-strategy-map/1.0 (open-source map project)");
  assert.ok(store.has("https://live-cache.invalid/fresh/traffic") && store.has("https://live-cache.invalid/good/traffic"));
  await worker.fetch(req("/traffic"), env, ctx);
  assert.equal(calls.length, 1);
  const off = await worker.fetch(req("/traffic", "https://evil.example"), env, ctx);
  assert.equal(off.headers.get("Access-Control-Allow-Origin"), null);
  assert.equal((await worker.fetch(req("/traffic", "https://ok.example", "OPTIONS"), env, ctx)).status, 204);
  assert.equal((await worker.fetch(req("/traffic", null, "POST"), env, ctx)).status, 405);
});

test("after 2 min the source is read again; if it fails or answers garbage, the last copy is served with stale: true", async () => {
  const real = Date.now;
  const n = calls.length;
  try {
    Date.now = () => real() + 60_000;
    await worker.fetch(req("/traffic"), env, ctx);
    assert.equal(calls.length, n, "still fresh at 1 min");
    Date.now = () => real() + 3 * 60_000;
    const again = await (await worker.fetch(req("/traffic"), env, ctx)).json();
    assert.equal(calls.length, n + 1);
    assert.equal(again.stale, false);
    fail = true;
    Date.now = () => real() + 6 * 60_000;
    const res = await worker.fetch(req("/traffic", "https://ok.example"), env, ctx);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("X-Live-Stale"), "1");
    const b = await res.json();
    assert.equal(b.stale, true);
    assert.deepEqual(b.incidents, again.incidents);
    fail = false;
    body = "<html>gateway</html>";
    Date.now = () => real() + 9 * 60_000;
    const broken = await (await worker.fetch(req("/traffic"), env, ctx)).json();
    assert.equal(broken.stale, true);
    assert.deepEqual(broken.incidents, again.incidents);
  } finally { Date.now = real; fail = false; body = raw; }
});

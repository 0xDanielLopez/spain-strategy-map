import { trainsFrom, flightsFrom } from "./transform.js";
import { parseForecast, parseWarnings } from "./weather.js";
import { CITIES } from "./cities.js";
import { parseFuel, FUEL_URL, MIN_ROWS } from "./fuel.js";
import { parseQuakes, QUAKES_URL, QUAKES_SOURCE, QUAKES_LICENCE } from "./quakes.js";
import { parseGdacs, GDACS_URL, GDACS_SOURCE } from "./gdacs.js";
import { parseAire, aireUrl, AIRE_SOURCE, AIRE_LICENCE_NOTE } from "./aire.js";
import { parseFirms, firmsUrl, FIRMS_SOURCE, FIRMS_ATTRIBUTION, FIRMS_AREA, FIRMS_WINDOW_H } from "./firms.js";
import { parseTraffic, TRAFFIC_URL, TRAFFIC_SOURCE } from "./traffic.js";

const UA = "spain-strategy-map/1.0 (open-source map project)";
const TIMEOUT_MS = 8000;
const GOOD_TTL_S = 6 * 3600;
const BROWSER_MAX_AGE = 15;

const R = "https://gtfsrt.renfe.com/";
// Four circles of 250 nm (the API's maximum radius): west, east and south of the peninsula (the east one reaches the
// Balearics) and the Canaries. Requests are metered per key: 4 circles every 6 minutes = 960 a day.
const ADSB = [
  "https://api.adsb.lol/v2/lat/40.6/lon/-6.6/dist/250",
  "https://api.adsb.lol/v2/lat/40.4/lon/0.6/dist/250",
  "https://api.adsb.lol/v2/lat/37.9/lon/-3.6/dist/250",
  "https://api.adsb.lol/v2/lat/28.4/lon/-15.6/dist/250",
];
// With the key (04-12) one refresher spends it: the cron writes a snapshot to KV every 6 min (4 circles x 240 = 960
// requests a day, the adhoc key allows 1.000), however many isolates serve the page. /flights reads that snapshot and only
// builds on demand, as before, when there is no KV binding or the snapshot is older than FLIGHTS_KV_MAX_S (cron stopped).
const FLIGHTS_KV_KEY = "flights";
const FLIGHTS_KV_EVERY_MIN = 6;
const FLIGHTS_KV_MAX_S = 15 * 60;
// A held snapshot younger than the cron interval is served without reading KV; once it is older, KV is read again at
// most every 10 s, so a new snapshot reaches the page soon after the cron writes it (04-12: with a flat 60 s memo the
// page saw snapshots up to 417 s old, at the edge of the 420 s dead reckoning cap of directo.js).
const KV_RECHECK_MS = 10_000;
const FLIGHTS_FRESH_S = 360;
const ADSB_MIL = "https://api.adsb.lol/v2/mil";
// 4 circles every 6 min (960) + /v2/mil every 2 h (12) = 972 requests a day, under the adhoc key's 1.000.
const FLOTA_MIL_EVERY_MIN = 120;
const FLOTA_DAYS = 7;
const FLOTA_KEEP_DAYS = 400; // adsb.lol without a key cuts Workers at 1 min (probe 28-11: 175 -> 74 aircraft, stale); the map moves planes by dead reckoning between refreshes

async function getJson(url, extra = {}) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(url, {
      headers: { "User-Agent": UA, Accept: "application/json", ...extra },
      signal: ctl.signal,
    });
    if (!res.ok) throw new Error(`upstream ${res.status}`);
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

const AEMET_FORECAST = "https://www.aemet.es/xml/municipios/localidad_";
const AEMET_WARNINGS = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/rss/CAP_AFAE_wah_RSS.xml";
const WEATHER_CONCURRENCY = 6;

async function getText(url, encoding) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(url, {
      headers: { "User-Agent": UA, Accept: "application/xml, text/xml" },
      signal: ctl.signal,
    });
    if (!res.ok) throw new Error(`upstream ${res.status}`);
    const buf = await res.arrayBuffer();
    return new TextDecoder(encoding).decode(buf);
  } finally {
    clearTimeout(timer);
  }
}

async function buildWeather() {
  const cities = {};
  let ok = 0;
  let next = 0;
  async function worker() {
    while (next < CITIES.length) {
      const c = CITIES[next++];
      const entry = { ine: c.ine, name: c.name, elaborado: null, days: [] };
      try {
        const f = parseForecast(await getText(AEMET_FORECAST + c.ine + ".xml", "iso-8859-15"));
        if (f.days.length) {
          entry.elaborado = f.elaborado;
          entry.days = f.days;
          ok++;
        }
      } catch (_) {
        /* city stays with days: [] */
      }
      cities[c.id] = entry;
    }
  }
  const warningsP = getText(AEMET_WARNINGS, "utf-8").then(parseWarnings).catch(() => ({ warnings: [], warnings_total: null }));
  await Promise.all(Array.from({ length: WEATHER_CONCURRENCY }, worker));
  if (ok * 2 < CITIES.length) throw new Error(`aemet: only ${ok}/${CITIES.length} cities answered`);
  const w = await warningsP;
  return {
    updated: new Date().toISOString(),
    source: "AEMET",
    stale: false,
    cities,
    warnings: w.warnings,
    warnings_total: w.warnings_total,
  };
}

// ~12 MB of JSON: the shared 8 s timeout is too short for it.
async function buildFuel(env) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 25000);
  try {
    const res = await fetch(FUEL_URL, { headers: { "User-Agent": UA, Accept: "application/json" }, signal: ctl.signal });
    if (!res.ok) throw new Error(`upstream ${res.status}`);
    const text = (await res.text()).replace(/^﻿/, "");
    return parseFuel(JSON.parse(text), Number(env && env.FUEL_MIN_ROWS) || MIN_ROWS);
  } finally {
    clearTimeout(timer);
  }
}

// IGN page with the last 10 days of earthquakes (HTML table, no key). Cache API only, never KV.
async function buildQuakes() {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(QUAKES_URL, { headers: { "User-Agent": UA, Accept: "text/html" }, signal: ctl.signal });
    if (!res.ok) throw new Error(`upstream ${res.status}`);
    const quakes = parseQuakes(await res.text());
    return { source: QUAKES_SOURCE, licence: QUAKES_LICENCE, updated: new Date().toISOString(), stale: false, quakes };
  } finally {
    clearTimeout(timer);
  }
}

// GDACS official API, events near Spain of the last 30 days (GeoJSON, no key). Cache API only, never KV.
async function buildGdacs() {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(GDACS_URL, { headers: { "User-Agent": UA, Accept: "application/json" }, signal: ctl.signal });
    if (!res.ok) throw new Error(`upstream ${res.status}`);
    const events = parseGdacs(await res.text());
    return { source: GDACS_SOURCE, updated: new Date().toISOString(), stale: false, events };
  } finally {
    clearTimeout(timer);
  }
}

// MITECO hourly air quality (GeoServer WFS, GeoJSON, no key): latest value per station and pollutant. Cache API only, never KV.
async function buildAire() {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const now = new Date();
    const res = await fetch(aireUrl(now), { headers: { "User-Agent": UA, Accept: "application/json" }, signal: ctl.signal });
    if (!res.ok) throw new Error(`upstream ${res.status}`);
    const { stations } = parseAire(await res.text(), now);
    return { source: AIRE_SOURCE, licence_note: AIRE_LICENCE_NOTE, provisional: true, updated: now.toISOString(), stale: false, stations };
  } finally {
    clearTimeout(timer);
  }
}

// NASA FIRMS VIIRS hotspots of the last 24 h (CSV). Needs the Worker secret FIRMS_MAP_KEY (wrangler secret put
// FIRMS_MAP_KEY); the key lives only in the upstream URL, so any error text is scrubbed of it. Cache API only, never KV.
async function buildFirms(env) {
  const key = env.FIRMS_MAP_KEY;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(firmsUrl(key), { headers: { "User-Agent": UA, Accept: "text/csv" }, signal: ctl.signal });
    if (!res.ok) throw new Error(`upstream ${res.status}`);
    const items = parseFirms(await res.text());
    return {
      meta: { source: FIRMS_SOURCE, fetched: new Date().toISOString(), window_h: FIRMS_WINDOW_H, count: items.length, area: FIRMS_AREA, attribution: FIRMS_ATTRIBUTION },
      items,
    };
  } catch (err) {
    const msg = String(err && err.message || err);
    throw new Error(msg.split(key).join("***").split(encodeURIComponent(key)).join("***"));
  } finally {
    clearTimeout(timer);
  }
}

// DGT road incidents (DATEX II v3.7 XML, no key). Cache API only, never KV.
async function buildTraffic() {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(TRAFFIC_URL, { headers: { "User-Agent": UA, Accept: "application/xml" }, signal: ctl.signal });
    if (!res.ok) throw new Error(`upstream ${res.status}`);
    const incidents = parseTraffic(await res.text());
    return { source: TRAFFIC_SOURCE, updated: new Date().toISOString(), stale: false, incidents };
  } finally {
    clearTimeout(timer);
  }
}

const ROUTES = {
  "/traffic": {
    fresh: 120, // the source refreshes every minute
    build: buildTraffic,
  },
  "/gdacs": {
    fresh: 600, // 10 min
    build: buildGdacs,
  },
  "/aire": {
    fresh: 1800, // 30 min: the source is hourly; at most 48 upstream requests a day
    build: buildAire,
  },
  "/firms": {
    fresh: 1800, // 30 min
    secret: "FIRMS_MAP_KEY", // without it: 503, upstream never called
    build: buildFirms,
  },
  "/quakes": {
    fresh: 300, // 5 min; the IGN edge sends s-maxage=120 but was seen serving a copy 56 min old, so "updated" is when the relay read it, not when the IGN last changed
    build: buildQuakes,
  },
  "/fuel": {
    fresh: 1800, // the source refreshes every 30 min
    build: buildFuel,
  },
  "/weather": {
    fresh: 1800,
    build: buildWeather,
  },
  "/trains": {
    fresh: 25, // Renfe sends max-age=30
    async build() {
      const [pc, pl, tc, tl, al] = await Promise.all([
        getJson(R + "vehicle_positions.json"),
        getJson(R + "vehicle_positions_LD.json"),
        getJson(R + "trip_updates.json").catch(() => null), // delays are optional
        getJson(R + "trip_updates_LD.json").catch(() => null),
        getJson(R + "alerts.json").catch(() => null), // alerts are optional too
      ]);
      const out = trainsFrom(pc, pl, tc, tl, Date.now(), al);
      if (!al) {
        out.alerts = null;
        out.alerts_error = true;
      }
      return out;
    },
  },
  "/flights": {
    fresh: FLIGHTS_FRESH_S,
    kv: FLIGHTS_KV_KEY,
    async build(env) {
      // The key is a Worker secret (wrangler secret put ADSB_LOL_KEY), never in the repo. Without it adsb.lol counts
      // requests per IP, and Workers share theirs.
      const key = env && env.ADSB_LOL_KEY ? { "x-api-key": env.ADSB_LOL_KEY } : {};
      return flightsFrom(await adsbCircles(key));
    },
  },
};

// Two layers: the Cache API (shared per data centre) and a per-isolate map.
// The Cache API is a no-op on some hostnames (workers.dev among them), so the
// map keeps the relay working there; each isolate then refreshes on its own.
const memory = new Map(); // key -> { at, body }
const inflight = new Map(); // route -> Promise<body>

const cacheKey = (kind, route) => new Request(`https://live-cache.invalid/${kind}${route}`);

async function readCache(kind, route, maxAgeS) {
  const mem = memory.get(kind + route);
  if (mem && Date.now() - mem.at < maxAgeS * 1000) return mem.body;
  try {
    const hit = await caches.default.match(cacheKey(kind, route));
    if (hit) {
      const at = Number(hit.headers.get("X-Stored-At")) || 0;
      if (Date.now() - at < maxAgeS * 1000) return await hit.json();
    }
  } catch (_) {
    /* cache unavailable */
  }
  return null;
}

function writeCache(ctx, route, body, freshS) {
  const at = Date.now();
  memory.set("fresh" + route, { at, body });
  memory.set("good" + route, { at, body });
  const mk = (ttl) =>
    new Response(JSON.stringify(body), {
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": `public, max-age=${ttl}`,
        "X-Stored-At": String(at),
      },
    });
  try {
    ctx.waitUntil(
      Promise.all([
        caches.default.put(cacheKey("fresh", route), mk(freshS)),
        caches.default.put(cacheKey("good", route), mk(GOOD_TTL_S)),
      ]).catch(() => {}),
    );
  } catch (_) {
    /* ignore */
  }
}

function corsHeaders(request, env) {
  const origin = request.headers.get("Origin");
  const allowed = String(env.ALLOWED_ORIGINS || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  const h = {
    Vary: "Origin",
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Access-Control-Expose-Headers": "X-Live-Stale",
    "Access-Control-Max-Age": "86400",
  };
  if (origin && allowed.includes(origin)) h["Access-Control-Allow-Origin"] = origin;
  return h;
}

function json(body, status, request, env, extra = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": status === 200 ? `public, max-age=${BROWSER_MAX_AGE}` : "no-store",
      ...corsHeaders(request, env),
      ...extra,
    },
  });
}

async function readKv(env, key, maxS) {
  const now = Date.now();
  let mem = memory.get("kv:" + key);
  const young = mem && mem.v && Number.isFinite(mem.v.at) && now - mem.v.at < FLIGHTS_KV_EVERY_MIN * 60_000;
  if (!mem || (!young && now - mem.read >= KV_RECHECK_MS)) {
    let v = null;
    try { v = await env.LIVE_KV.get(key, "json"); } catch (_) { /* KV unavailable: build on demand */ }
    mem = { read: now, v };
    memory.set("kv:" + key, mem);
  }
  const v = mem.v;
  return v && Number.isFinite(v.at) && now - v.at < maxS * 1000 && v.body ? v.body : null;
}

// One circle at a time: adsb.lol rate-limits bursts.
async function adsbCircles(key) {
  const ok = [], errs = [];
  for (const url of ADSB) {
    try { ok.push(await getJson(url, key)); } catch (e) { errs.push(String(e && e.message || e)); }
  }
  if (!ok.length) throw new Error("all adsb circles failed: " + errs.join("; "));
  return ok;
}

// Cron side: rebuild the flights snapshot and store it; a failed refresh keeps the previous snapshot. The same circles
// feed the State fleet log (Grupo 45), and every FLOTA_MIL_EVERY_MIN one /v2/mil call finds those aircraft abroad.
export async function refreshFlights(env, minute = Math.floor(Date.now() / 60000)) {
  const key = { "x-api-key": env.ADSB_LOL_KEY };
  const raw = await adsbCircles(key);
  const body = flightsFrom(raw);
  await env.LIVE_KV.put(FLIGHTS_KV_KEY, JSON.stringify({ at: Date.now(), body }));
  memory.delete("kv:" + FLIGHTS_KV_KEY);
  let mil = null;
  if (minute % FLOTA_MIL_EVERY_MIN === 0) {
    try { mil = await getJson(ADSB_MIL, key); } catch (_) { /* next time */ }
  }
  try { await logFlota(env, flotaFrom(mil ? [...raw, mil] : raw), Date.now(), !!mil); } catch (_) { /* the map payload is already stored */ }
  return body;
}

// State fleet (decided 27-11): the Grupo 45 aircraft (Falcon 900, A310 and A330 with a Spanish address, 0x340000-0x37FFFF,
// and a military flag or a T. registration). Only aircraft data (hex, registration, type, position, altitude, speed): never passengers or names.
const FLOTA_TYPES = new Set(["F900", "A310", "A332", "A333"]);
export function flotaFrom(responses, now = Date.now()) {
  const by = new Map();
  for (const r of responses) {
    for (const a of (r && Array.isArray(r.ac) ? r.ac : [])) {
      const h = parseInt(a && a.hex, 16);
      if (!(h >= 0x340000 && h <= 0x37ffff) || !FLOTA_TYPES.has(a.t) || !isFiniteNum(a.lat) || !isFiniteNum(a.lon)) continue;
      // the Spanish address block also holds airliners (EC-...): only military-flagged or T.-registered aircraft
      if (!((Number(a.dbFlags) || 0) & 1) && !/^T\.\d/.test(typeof a.r === "string" ? a.r : "")) continue;
      const ts = Math.round(now - (isFiniteNum(a.seen_pos) ? a.seen_pos : 0) * 1000);
      const prev = by.get(a.hex);
      if (prev && prev.ts >= ts) continue;
      const gnd = a.alt_baro === "ground";
      // the registration is published only when it is a State one (T.); never a civil (private) one
      by.set(a.hex, { h: a.hex, r: typeof a.r === "string" && /^T\.\d/.test(a.r) ? a.r : null, t: a.t, la: +a.lat.toFixed(4), lo: +a.lon.toFixed(4),
        alt: gnd ? 0 : (isFiniteNum(a.alt_baro) ? a.alt_baro : null), gnd, gs: isFiniteNum(a.gs) ? Math.round(a.gs) : null,
        tr: isFiniteNum(a.track) ? Math.round(a.track) : null, ts });
    }
  }
  return [...by.values()];
}
const isFiniteNum = (v) => typeof v === "number" && Number.isFinite(v);
const dayKey = (ms) => "flota:" + new Date(ms).toISOString().slice(0, 10);

// One KV value per UTC day: { polls, mil, samples: [...] }. Written only when a poll saw one of the aircraft, plus the
// poll counters every hour, to keep KV writes low.
async function logFlota(env, samples, now, milPolled) {
  const k = dayKey(now);
  const minute = Math.floor(now / 60000);
  if (!samples.length && minute % 60 >= FLIGHTS_KV_EVERY_MIN) return;
  const cur = (await env.LIVE_KV.get(k, "json")) || { polls: 0, mil: 0, samples: [] };
  cur.polls += 1; if (milPolled) cur.mil += 1;
  const seen = new Set(cur.samples.map((x) => x.h + "@" + x.ts));
  for (const x of samples) if (!seen.has(x.h + "@" + x.ts)) cur.samples.push(x);
  await env.LIVE_KV.put(k, JSON.stringify(cur), { expirationTtl: FLOTA_KEEP_DAYS * 86400 });
}

// GET /flota: the last FLOTA_DAYS days of the log (public ADS-B data of State aircraft), cached per isolate for 5 min.
async function readFlota(env) {
  const mem = memory.get("flota");
  if (mem && Date.now() - mem.at < 300_000) return mem.body;
  const days = {};
  for (let i = 0; i < FLOTA_DAYS; i++) {
    const k = dayKey(Date.now() - i * 86400_000);
    const v = await env.LIVE_KV.get(k, "json");
    if (v) days[k.slice(6)] = v;
  }
  const body = { updated: new Date().toISOString(), source: "adsb.lol (ODbL 1.0)", note: "Aeronaves del Grupo 45 (Falcon 900, A310, A330); sin pasajeros ni nombres", days };
  memory.set("flota", { at: Date.now(), body });
  return body;
}

async function serve(route, request, env, ctx) {
  const cfg = ROUTES[route];
  if (cfg.secret && !(env && env[cfg.secret])) return json({ error: "not configured" }, 503, request, env);
  if (cfg.kv && env.LIVE_KV && env.ADSB_LOL_KEY) {
    const snap = await readKv(env, cfg.kv, FLIGHTS_KV_MAX_S);
    if (snap) return json(snap, 200, request, env);
  }
  const fresh = await readCache("fresh", route, cfg.fresh);
  if (fresh) return json(fresh, 200, request, env);

  let pending = inflight.get(route);
  if (!pending) {
    pending = cfg.build(env).finally(() => inflight.delete(route));
    inflight.set(route, pending);
  }
  try {
    const body = await pending;
    writeCache(ctx, route, body, cfg.fresh);
    return json(body, 200, request, env);
  } catch (err) {
    const good = await readCache("good", route, GOOD_TTL_S);
    if (good) {
      return json({ ...good, stale: true }, 200, request, env, { "X-Live-Stale": "1" });
    }
    return json({ error: "upstream unavailable", detail: String(err && err.message || err).slice(0, 200) }, 502, request, env);
  }
}

export { Watch } from "./watch.js";

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const route = url.pathname.replace(/\/+$/, "") || "/";
    if (route === "/flota" && env.LIVE_KV && (request.method === "GET" || request.method === "HEAD")) {
      try { return json(await readFlota(env), 200, request, env); } catch (e) { return json({ error: "flota unavailable" }, 502, request, env); }
    }
    if (route === "/flota" && request.method === "OPTIONS") return new Response(null, { status: 204, headers: corsHeaders(request, env) });
    if (!ROUTES[route]) return json({ error: "not found" }, 404, request, env);
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders(request, env) });
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      return json({ error: "method not allowed" }, 405, request, env, { Allow: "GET, OPTIONS" });
    }
    return serve(route, request, env, ctx);
  },
  async scheduled(event, env, ctx) {
    const minute = Math.floor(Number(event.scheduledTime) / 60000);
    if (env.LIVE_KV && env.ADSB_LOL_KEY && minute % FLIGHTS_KV_EVERY_MIN === 0) {
      ctx.waitUntil(refreshFlights(env, minute).catch((e) => console.log("flights refresh failed: " + String(e && e.message || e).slice(0, 200))));
    }
    if (!env.WATCH || !env.WATCH_DOMAINS) return;
    const stub = env.WATCH.get(env.WATCH.idFromName("watch"));
    ctx.waitUntil(stub.fetch("https://watch.internal/run", { method: "POST", body: new Date(event.scheduledTime).toISOString() }));
  },
};

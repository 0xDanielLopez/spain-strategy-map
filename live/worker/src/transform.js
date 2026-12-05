// Pure functions that turn the upstream feeds into the public contract.
// No I/O and no dependencies, so they run in Workers and in node --test.
import { ROUTES, NUCLEOS, LD_TRAINS, STOPS } from "./renfe_routes.js";

const CALLSIGN_RE = /^[A-Z]{3}[0-9][0-9A-Z]{0,4}$/;
const BOUNDS = { lonMin: -19.5, lonMax: 5, latMin: 26.5, latMax: 44.5 };

const isNum = (v) => typeof v === "number" && Number.isFinite(v);
const str = (v) => (typeof v === "string" && v.trim() !== "" ? v.trim() : null);

// GTFS-RT JSON encodes int64 as strings, so accept both.
function toInt(v) {
  if (v === null || v === undefined || v === "") return null;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? Math.round(n) : null;
}

function entitiesOf(feed) {
  return feed && Array.isArray(feed.entity) ? feed.entity : [];
}

// tripId -> delay in seconds. tripUpdate.delay wins, otherwise the first
// stopTimeUpdate arrival/departure delay.
export function delaysFrom(tripsFeed) {
  const map = new Map();
  for (const e of entitiesOf(tripsFeed)) {
    const tu = e && e.tripUpdate;
    const tripId = tu && tu.trip && tu.trip.tripId;
    if (!tripId) continue;
    let delay = toInt(tu.delay);
    if (delay === null && Array.isArray(tu.stopTimeUpdate)) {
      for (const st of tu.stopTimeUpdate) {
        delay = toInt(st && st.arrival && st.arrival.delay);
        if (delay === null) delay = toInt(st && st.departure && st.departure.delay);
        if (delay !== null) break;
      }
    }
    map.set(tripId, delay);
  }
  return map;
}

// tripId -> stopId of the first stopTimeUpdate. Renfe publishes one update per trip and it is the NEXT stop
// (348/350 in Cercanias, measured 05-12); vehicle.stopId is the stop just reached or left, so it is not used.
function nextStopsFrom(tripsFeed) {
  const map = new Map();
  for (const e of entitiesOf(tripsFeed)) {
    const tu = e && e.tripUpdate;
    const tripId = tu && tu.trip && tu.trip.tripId;
    const first = tu && Array.isArray(tu.stopTimeUpdate) ? tu.stopTimeUpdate[0] : null;
    const id = first && str(first.stopId);
    if (tripId && id) map.set(tripId, id);
  }
  return map;
}

const MIN_HD_M = 50;
// Initial bearing in whole degrees (0 = north, clockwise) from the train to its next stop, or null when the
// stop is unknown ("00000" is not in STOPS) or closer than 50 m (the bearing would be noise).
export function bearingToStop(lat, lon, stopId) {
  const s = stopId && Object.hasOwn(STOPS, stopId) ? STOPS[stopId] : null;
  if (!s) return null;
  const R = Math.PI / 180, p1 = lat * R, p2 = s[1] * R, dl = (s[0] - lon) * R;
  const a = Math.sin((p2 - p1) / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  if (2 * 6371008.8 * Math.asin(Math.sqrt(a)) < MIN_HD_M) return null;
  const y = Math.sin(dl) * Math.cos(p2), x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
  return (Math.round(Math.atan2(y, x) / R) + 360) % 360;
}

function trainsOfNet(net, positions, trips) {
  const delays = delaysFrom(trips), nextStops = nextStopsFrom(trips);
  const out = [];
  for (const e of entitiesOf(positions)) {
    const v = e && e.vehicle;
    const p = v && v.position;
    if (!p || !isNum(p.latitude) || !isNum(p.longitude)) continue;
    if (p.latitude === 0 && p.longitude === 0) continue;
    const tripId = str(v.trip && v.trip.tripId);
    const vid = str(v.vehicle && v.vehicle.id) || str(e.id);
    if (!vid) continue;
    const train = {
      id: `${net}:${vid}`,
      net,
      lat: p.latitude,
      lon: p.longitude,
      trip: tripId,
      label: str(v.vehicle && v.vehicle.label),
      delay: tripId && delays.has(tripId) ? delays.get(tripId) : null,
      status: str(v.currentStatus),
    };
    const hd = tripId ? bearingToStop(p.latitude, p.longitude, nextStops.get(tripId)) : null;
    if (hd !== null) train.hd = hd;
    out.push(train);
  }
  return out;
}

function headerTime(feed) {
  const t = toInt(feed && feed.header && feed.header.timestamp);
  return t && t > 0 ? t * 1000 : null;
}

const MAX_CANCELLED_ITEMS = 80;
const MAX_ALERTS = 60;

// Cancelled trips carry only a tripId, no routeId, so the line comes from the id itself:
// Cercanias "1031S19799C1" = nucleus 10, "S" + number, line C1; long distance "0062112026-11-28" = train 00621
// + 1 digit + service date (LD_TRAINS maps the train number to AVE, Alvia, Intercity...). Unknown ids give null.
const CER_TRIP_RE = /^(\d{2})\d{2}S\d+([A-Za-z][A-Za-z0-9]*)$/;
const LD_TRIP_RE = /^(\d{5})\d\d{4}-\d{2}-\d{2}$/;

const CER_LINES = new Set(Object.keys(ROUTES).map((id) => id.slice(0, 2) + ROUTES[id]));

function routeOfTrip(net, tripId) {
  if (net === "cercanias") {
    const m = CER_TRIP_RE.exec(tripId);
    if (!m || !NUCLEOS[m[1]]) return { route: null, nucleo: null };
    // Only trust the suffix if that nucleus really has that line in the static routes.
    return { route: CER_LINES.has(m[1] + m[2]) ? m[2] : null, nucleo: NUCLEOS[m[1]] };
  }
  const m = LD_TRIP_RE.exec(tripId);
  return { route: (m && LD_TRAINS[m[1]]) || null, nucleo: null };
}

// Trips flagged CANCELED or ADDED in a trip_updates feed. "added" are counted apart and never listed.
// Deduped by tripId. Long distance counts per TRAIN (5-digit number): Renfe models one train as several
// overlapping origin-destination trips. The date at the end of an LD id is the static calendar start, not the
// day it runs, so it is NOT used to drop anything.
export function cancelledFrom(tripsFeed, net, now = Date.now()) {
  const cancelled = [];
  const seen = new Set();
  let added = 0;
  for (const e of entitiesOf(tripsFeed)) {
    const trip = e && e.tripUpdate && e.tripUpdate.trip;
    const tripId = trip && str(trip.tripId);
    if (!tripId) continue;
    if (trip.scheduleRelationship === "CANCELED") {
      const ld = net === "ld" ? LD_TRIP_RE.exec(tripId) : null;
      const key = ld ? "T" + ld[1] : tripId;
      if (seen.has(key)) continue;
      seen.add(key);
      const { route, nucleo } = routeOfTrip(net, tripId);
      cancelled.push({ trip: tripId, net, route, nucleo });
    } else if (trip.scheduleRelationship === "ADDED") added++;
  }
  return { cancelled, added };
}

function routeShort(routeId) {
  const id = str(routeId);
  if (!id) return null;
  return ROUTES[id] || id; // fall back to the raw id when the static map lacks it
}

function pickText(tr) {
  const list = tr && Array.isArray(tr.translation) ? tr.translation : [];
  const es = list.find((t) => t && str(t.text) && /^es/i.test(t.language || ""));
  const any = es || list.find((t) => t && str(t.text));
  return any ? any.text.trim() : null;
}

const isoOf = (sec) => {
  const n = toInt(sec);
  return n && n > 0 ? new Date(n * 1000).toISOString() : null;
};

// Renfe's service alerts, text verbatim. Alerts that already ended are dropped.
export function alertsFrom(alertsFeed, now = Date.now()) {
  return alertsAll(alertsFeed, now).slice(0, MAX_ALERTS);
}

function alertsAll(alertsFeed, now) {
  const byText = new Map();
  for (const e of entitiesOf(alertsFeed)) {
    const a = e && e.alert;
    const text = a && pickText(a.descriptionText);
    if (!text) continue;
    const periods = Array.isArray(a.activePeriod) ? a.activePeriod : [];
    const starts = periods.map((p) => toInt(p && p.start)).filter((n) => n);
    const ends = periods.map((p) => toInt(p && p.end)).filter((n) => n);
    const from = starts.length ? isoOf(Math.min(...starts)) : null;
    const to = ends.length ? isoOf(Math.max(...ends)) : null;
    if (to && Date.parse(to) < now) continue;
    const routes = [];
    const nucleos = [];
    for (const ie of Array.isArray(a.informedEntity) ? a.informedEntity : []) {
      const r = routeShort(ie && ie.routeId);
      if (r && !routes.includes(r)) routes.push(r);
      const nuc = /^(\d{2})T\d{4}/.exec(str(ie && ie.routeId) || "");
      const name = nuc && NUCLEOS[nuc[1]];
      if (name && !nucleos.includes(name)) nucleos.push(name);
    }
    const item = { id: str(e.id), routes, nucleos, text, url: pickText(a.url), from, to };
    const prev = byText.get(text);
    if (!prev || (item.from || "") > (prev.from || "")) byText.set(text, item);
  }
  return [...byText.values()].sort((x, y) => (y.from || "").localeCompare(x.from || ""));
}

// alertsFeed is optional: the caller marks a failed alerts fetch itself (alerts: null, alerts_error: true).
export function trainsFrom(posC, posLD, tripsC, tripsLD, now = Date.now(), alertsFeed = null) {
  const trains = [
    ...trainsOfNet("cercanias", posC, tripsC),
    ...trainsOfNet("ld", posLD, tripsLD),
  ];
  const ts = [headerTime(posC), headerTime(posLD)].filter((t) => t !== null);
  const updated = new Date(ts.length ? Math.max(...ts) : now).toISOString();
  const c = cancelledFrom(tripsC, "cercanias", now);
  const l = cancelledFrom(tripsLD, "ld", now);
  const cancelled = {
    cercanias: c.cancelled.length,
    ld: l.cancelled.length,
    added: c.added + l.added,
    // a missing trip_updates feed would otherwise read as "0 cancelled"
    partial: !tripsC || !tripsLD,
    items: [...c.cancelled, ...l.cancelled].slice(0, MAX_CANCELLED_ITEMS),
  };
  const al = alertsAll(alertsFeed, now);
  return { updated, source: "Renfe (CC BY 4.0)", stale: false, trains, cancelled, alerts: al.slice(0, MAX_ALERTS), alerts_total: al.length };
}

export function flightsFrom(responses, now = Date.now()) {
  const byHex = new Map(); // internal dedupe only, never exposed
  for (const r of responses || []) {
    const list = r && Array.isArray(r.ac) ? r.ac : [];
    for (const a of list) {
      if (!a || !isNum(a.lat) || !isNum(a.lon)) continue;
      const key = a.hex || `${a.flight}|${a.lat}|${a.lon}`;
      if (!byHex.has(key)) byHex.set(key, a);
    }
  }
  const flights = [];
  const ids = new Set(); // a callsign is unique in the output
  for (const a of byHex.values()) {
    if ((Number(a.dbFlags) || 0) & 1) continue; // military
    const callsign = typeof a.flight === "string" ? a.flight.trim().toUpperCase() : "";
    if (!CALLSIGN_RE.test(callsign) || ids.has(callsign)) continue;
    if (a.lon < BOUNDS.lonMin || a.lon > BOUNDS.lonMax) continue;
    if (a.lat < BOUNDS.latMin || a.lat > BOUNDS.latMax) continue;
    ids.add(callsign);
    flights.push({
      id: callsign,
      type: str(a.t),
      lat: a.lat,
      lon: a.lon,
      alt_ft: a.alt_baro === "ground" ? null : isNum(a.alt_baro) ? Math.round(a.alt_baro) : null,
      gs_kt: isNum(a.gs) ? a.gs : null,
      track: isNum(a.track) ? a.track : null,
    });
  }
  return {
    updated: new Date(now).toISOString(),
    source: "adsb.lol (ODbL 1.0)",
    stale: false,
    flights,
  };
}

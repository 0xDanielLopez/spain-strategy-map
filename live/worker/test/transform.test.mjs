import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { STOPS } from "../src/renfe_routes.js";
import { trainsFrom, flightsFrom, delaysFrom, cancelledFrom, alertsFrom } from "../src/transform.js";

const fx = (n) => JSON.parse(readFileSync(new URL(`./fixtures/${n}.json`, import.meta.url), "utf8"));
const pc = fx("vehicle_positions");
const pl = fx("vehicle_positions_LD");
const tc = fx("trip_updates");
const tl = fx("trip_updates_LD");
const adsb = fx("adsb");
// Real Renfe feeds of 2026-11-28, trimmed.
const tcc = fx("trip_updates_cancel");
const tlc = fx("trip_updates_LD_cancel");
const alerts = fx("alerts");
const NOW = Date.parse("2026-11-28T14:00:00Z");

test("trains: contract shape", () => {
  const out = trainsFrom(pc, pl, tc, tl);
  assert.equal(out.source, "Renfe (CC BY 4.0)");
  assert.equal(out.stale, false);
  assert.ok(!Number.isNaN(Date.parse(out.updated)));
  assert.equal(out.trains.length, pc.entity.length + pl.entity.length);
  for (const t of out.trains) {
    assert.deepEqual(Object.keys(t).filter((k) => k !== "hd").sort(), ["delay", "id", "label", "lat", "lon", "net", "status", "trip"]);
    assert.ok(t.hd === undefined || (Number.isInteger(t.hd) && t.hd >= 0 && t.hd < 360));
    assert.ok(["cercanias", "ld"].includes(t.net));
    assert.equal(typeof t.id, "string");
    assert.ok(Number.isFinite(t.lat) && Number.isFinite(t.lon));
    assert.ok(t.delay === null || Number.isInteger(t.delay));
  }
  assert.equal(new Set(out.trains.map((t) => t.id)).size, out.trains.length);
  assert.ok(out.trains.some((t) => t.net === "cercanias") && out.trains.some((t) => t.net === "ld"));
});

test("trains: updated comes from the feed header", () => {
  const out = trainsFrom(pc, pl, tc, tl, 0);
  const max = Math.max(Number(pc.header.timestamp), Number(pl.header.timestamp)) * 1000;
  assert.equal(out.updated, new Date(max).toISOString());
});

test("trains: delay from tripUpdate.delay, matched by tripId", () => {
  const delays = delaysFrom(tc);
  const out = trainsFrom(pc, pl, tc, tl);
  let checked = 0;
  for (const t of out.trains.filter((x) => x.net === "cercanias" && x.trip && delays.get(x.trip) !== undefined)) {
    assert.equal(t.delay, delays.get(t.trip));
    checked++;
  }
  assert.ok(checked > 0);
  assert.ok(out.trains.some((t) => t.delay > 0), "fixture has a delayed train");
});

test("trains: delay falls back to first stopTimeUpdate, missing stays null", () => {
  const trips = {
    entity: [
      { tripUpdate: { trip: { tripId: "A" }, stopTimeUpdate: [{ arrival: { delay: 120 } }] } },
      { tripUpdate: { trip: { tripId: "B" }, stopTimeUpdate: [{ departure: { delay: "60" } }] } },
      { tripUpdate: { trip: { tripId: "C" }, delay: 0 } },
      { tripUpdate: { trip: { tripId: "D" }, stopTimeUpdate: [{ stopId: "1" }] } },
    ],
  };
  const pos = (id, trip) => ({ id, vehicle: { trip: { tripId: trip }, position: { latitude: 40, longitude: -3 }, vehicle: { id } } });
  const out = trainsFrom({ entity: [pos("1", "A"), pos("2", "B"), pos("3", "C"), pos("4", "D"), pos("5", "Z")] }, null, trips, null);
  assert.deepEqual(out.trains.map((t) => t.delay), [120, 60, 0, null, null]);
});

test("trains: missing positions are dropped, not shown at 0,0", () => {
  const out = trainsFrom({ entity: [{ id: "x", vehicle: { vehicle: { id: "1" } } }, { id: "y", vehicle: { position: { latitude: 0, longitude: 0 }, vehicle: { id: "2" } } }] }, null, null, null);
  assert.equal(out.trains.length, 0);
});

test("flights: contract shape and no hex/registration", () => {
  const out = flightsFrom(adsb);
  assert.equal(out.source, "adsb.lol (ODbL 1.0)");
  assert.equal(out.stale, false);
  assert.ok(out.flights.length > 10);
  for (const f of out.flights) {
    assert.deepEqual(Object.keys(f).sort(), ["alt_ft", "gs_kt", "id", "lat", "lon", "track", "type"]);
    assert.match(f.id, /^[A-Z]{3}[0-9][0-9A-Z]{0,4}$/);
  }
  const text = JSON.stringify(out);
  assert.ok(!/"(r|hex)"/.test(text));
  assert.ok(!/dummy|DUMMY/.test(text));
});

test("flights: filtering and merging", () => {
  const out = flightsFrom(adsb);
  const ids = out.flights.map((f) => f.id);
  assert.ok(!ids.includes("RCH456"), "military dropped");
  assert.ok(!ids.includes("ECMXY"), "registration dropped");
  assert.ok(!ids.includes("RYR999"), "outside bounds dropped");
  assert.equal(new Set(ids).size, ids.length, "circles merged, duplicates dropped");
  assert.equal(ids.filter((i) => i === "VKG1455").length, 1);
  assert.ok(ids.includes("VLG77"), "callsign trimmed");
  const g = out.flights.find((f) => f.id === "IBE123");
  assert.equal(g.alt_ft, null, "ground -> null");
  assert.equal(out.flights.find((f) => f.id === "VLG77").alt_ft, 8000);
});

test("flights: missing fields are null, never 0", () => {
  const out = flightsFrom([{ ac: [{ hex: "z", flight: "IBE1 ", lat: 40, lon: -3 }] }]);
  assert.deepEqual(out.flights[0], { id: "IBE1", type: null, lat: 40, lon: -3, alt_ft: null, gs_kt: null, track: null });
});

test("flights: tolerates garbage input", () => {
  assert.equal(flightsFrom([null, {}, { ac: "x" }]).flights.length, 0);
});

test("cancelled: Cercanias trips resolve to line and nucleus from the trip id", () => {
  const { cancelled, added } = cancelledFrom(tcc, "cercanias", NOW);
  assert.equal(added, 0);
  assert.deepEqual(cancelled.map((c) => [c.trip, c.route, c.nucleo]), [
    ["5131S25738R1", "R1", "Barcelona"],
    ["5131S77732R4", "R4", "Barcelona"],
    ["1031S27038C3", "C3", "Madrid"],
  ]);
});

test("cancelled: long distance maps train number to service, does not drop by id date, counts ADDED apart", () => {
  const today = cancelledFrom(tlc, "ld", NOW);
  const later = cancelledFrom(tlc, "ld", Date.parse("2026-12-20T12:00:00Z"));
  assert.equal(later.cancelled.length, today.cancelled.length, "id date must not matter");
  assert.ok(today.cancelled.length > 0);
  assert.ok(today.cancelled.some((c) => c.route === "Intercity" && c.nucleo === null));
  assert.equal(today.added, 1);
  assert.ok(!today.cancelled.some((c) => c.trip.startsWith("SPECIAL")));
});

test("cancelled: LD counts per train number and dedupes repeated ids", () => {
  const e = (id) => ({ tripUpdate: { trip: { tripId: id, scheduleRelationship: "CANCELED" } } });
  const feed = { entity: [e("0062112026-11-28"), e("0062122026-11-28"), e("0062152026-11-28"), e("1500712026-11-27"), e("1500712026-11-27")] };
  assert.equal(cancelledFrom(feed, "ld", NOW).cancelled.length, 2);
  const cer = { entity: [e("1031S1C3"), e("1031S1C3")] };
  assert.equal(cancelledFrom(cer, "cercanias", NOW).cancelled.length, 1);
});

test("alerts: alerts_total counts all, alerts capped at 60", () => {
  const entity = Array.from({ length: 75 }, (_, i) => ({ id: "a" + i, alert: { descriptionText: { translation: [{ language: "es", text: "aviso " + i }] } } }));
  const out = trainsFrom(null, null, null, null, NOW, { entity });
  assert.equal(out.alerts.length, 60);
  assert.equal(out.alerts_total, 75);
});

test("cancelled: unknown ids and junk give route null, never throw", () => {
  const feed = { entity: [
    { tripUpdate: { trip: { tripId: "ZZZ", scheduleRelationship: "CANCELED" } } },
    { tripUpdate: { trip: { tripId: "9931S1C1", scheduleRelationship: "CANCELED" } } },
    { tripUpdate: { trip: { tripId: "1031S1C99", scheduleRelationship: "CANCELED" } } },
    { tripUpdate: {} }, null, {},
  ] };
  const c = cancelledFrom(feed, "cercanias", NOW).cancelled;
  assert.deepEqual(c.map((x) => x.route), [null, null, null]);
  assert.equal(cancelledFrom(null, "ld").cancelled.length, 0);
});

test("trains: output gains cancelled and alerts without changing existing fields", () => {
  const base = trainsFrom(pc, pl, tc, tl, NOW);
  const out = trainsFrom(pc, pl, tcc, tlc, NOW, alerts);
  assert.deepEqual(out.trains.map((t) => t.id), base.trains.map((t) => t.id));
  assert.equal(out.cancelled.cercanias, 3);
  assert.equal(out.cancelled.ld, 20);
  assert.equal(out.cancelled.added, 1);
  assert.equal(out.cancelled.partial, false);
  assert.equal(out.cancelled.items.length, 23);
  assert.ok(Array.isArray(out.alerts) && out.alerts.length > 0);
  assert.equal(trainsFrom(pc, pl, null, tlc, NOW).cancelled.partial, true);
  assert.deepEqual(trainsFrom(pc, pl, tc, tl, NOW).alerts, []);
});

test("cancelled: items capped at 80 but counts stay exact", () => {
  const entity = Array.from({ length: 100 }, (_, i) => ({ tripUpdate: { trip: { tripId: `1031S${i}C3`, scheduleRelationship: "CANCELED" } } }));
  const out = trainsFrom(null, null, { entity }, null, NOW);
  assert.equal(out.cancelled.cercanias, 100);
  assert.equal(out.cancelled.items.length, 80);
});

test("alerts: shape, Spanish text verbatim, short route names, newest first", () => {
  const out = alertsFrom(alerts, NOW);
  assert.ok(out.length > 5 && out.length <= 60);
  for (const a of out) {
    assert.deepEqual(Object.keys(a).sort(), ["from", "id", "nucleos", "routes", "text", "to", "url"]);
    assert.equal(a.text, a.text.trim());
    assert.ok(a.text.length > 0);
    assert.ok(!Number.isNaN(Date.parse(a.from)));
    assert.equal(a.to, null);
  }
  const froms = out.map((a) => a.from);
  assert.deepEqual(froms, [...froms].sort().reverse());
  const c2 = out.find((a) => a.id === "AVISO_528227");
  assert.deepEqual(c2.routes, ["C2"]);
  assert.deepEqual(c2.nucleos, ["Madrid"]);
  assert.match(c2.text, /^#MadC2c Por causas operativas/);
  assert.ok(out.some((a) => a.routes.length === 0), "stop-only alerts keep an empty routes list");
});

test("alerts: dedupe by text, unknown routeId falls back to raw, ended alerts dropped, max 60", () => {
  const al = (id, text, start, routeId, end) => ({ id, alert: {
    activePeriod: [end ? { start, end } : { start }],
    informedEntity: [{ routeId }],
    descriptionText: { translation: [{ text: `  ${text}  `, language: "es" }] },
  } });
  const out = alertsFrom({ entity: [
    al("a", "same", "100", "10T0005C2"),
    al("b", "same", "200", "10T0005C2"),
    al("c", "other", "150", "NOPE123"),
    al("d", "old", "100", "10T0005C2", "500"),
  ] }, NOW);
  assert.deepEqual(out.map((a) => a.id), ["b", "c"]);
  assert.deepEqual(out[1].routes, ["NOPE123"]);
  assert.equal(out[0].text, "same");
  const many = { entity: Array.from({ length: 90 }, (_, i) => al(`x${i}`, `t${i}`, String(1000 + i), "10T0005C2")) };
  assert.equal(alertsFrom(many, NOW).length, 60);
  assert.deepEqual(alertsFrom(null, NOW), []);
});

test("alerts: a long-distance routeId maps to its service name (no nucleus)", () => {
  const out = alertsFrom({ entity: [{ id: "l", alert: {
    activePeriod: [{ start: "10" }],
    informedEntity: [{ routeId: "1700037606GL023" }],
    descriptionText: { translation: [{ text: "x", language: "es" }] },
  } }] }, NOW);
  assert.deepEqual(out[0].routes, ["Intercity"]);
  assert.deepEqual(out[0].nucleos, []);
});

test("alerts: Spanish translation wins over the first one", () => {
  const out = alertsFrom({ entity: [{ id: "t", alert: {
    activePeriod: [{ start: "10" }],
    informedEntity: [],
    descriptionText: { translation: [{ text: "hello", language: "en" }, { text: "hola", language: "es" }] },
  } }] }, NOW);
  assert.equal(out[0].text, "hola");
});

// hd: bearing from the train to the stop of the trip's first stopTimeUpdate (the NEXT stop).
const veh = (trip, lat, lon) => ({ entity: [{ id: "1", vehicle: { trip: { tripId: trip }, vehicle: { id: "V1" }, position: { latitude: lat, longitude: lon } } }] });
const tu = (trip, stopId) => ({ entity: [{ id: "1", tripUpdate: { trip: { tripId: trip }, stopTimeUpdate: [{ stopId }] } }] });
const one = (pos, trips) => trainsFrom(pos, { entity: [] }, trips, { entity: [] }).trains[0];

test("trains: hd points at the next stop (valid stop, whole degrees, 0 = north, clockwise)", () => {
  const [lon, lat] = STOPS["50704"];
  assert.equal(one(veh("T1", lat - 0.02, lon), tu("T1", "50704")).hd, 0); // stop is due north
  const e = one(veh("T1", lat, lon - 0.02), tu("T1", "50704")).hd;
  assert.ok(e >= 89 && e <= 91, `east, got ${e}`);
  const s = one(veh("T1", lat + 0.02, lon), tu("T1", "50704")).hd;
  assert.equal(s, 180);
  const w = one(veh("T1", lat, lon + 0.02), tu("T1", "50704")).hd;
  assert.ok(w >= 269 && w <= 271, `west, got ${w}`);
});

test("trains: stopId 00000 or an unknown stop gives no hd", () => {
  const [lon, lat] = STOPS["50704"];
  assert.ok(!("hd" in one(veh("T1", lat - 0.02, lon), tu("T1", "00000"))));
  assert.ok(!("hd" in one(veh("T1", lat - 0.02, lon), tu("T1", "zzz"))));
  assert.ok(!("hd" in one(veh("T1", lat - 0.02, lon), tu("T1", "__proto__"))));
});

test("trains: no trip_update for the tripId gives no hd", () => {
  const [lon, lat] = STOPS["50704"];
  assert.ok(!("hd" in one(veh("T1", lat - 0.02, lon), tu("OTHER", "50704"))));
  assert.ok(!("hd" in one(veh("T1", lat - 0.02, lon), { entity: [] })));
});

test("trains: a stop under 50 m from the train gives no hd, over 50 m does", () => {
  const [lon, lat] = STOPS["50704"];
  assert.ok(!("hd" in one(veh("T1", lat - 0.0003, lon), tu("T1", "50704")))); // ~33 m
  assert.equal(one(veh("T1", lat - 0.0006, lon), tu("T1", "50704")).hd, 0); // ~67 m
});

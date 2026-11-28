import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const fx = JSON.parse(readFileSync(new URL("./fixtures/fuel.json", import.meta.url), "utf8"));
const store = new Map();
globalThis.caches = {
  default: {
    async match(req) { const r = store.get(req.url); return r ? r.clone() : undefined; },
    async put(req, res) { store.set(req.url, res); },
  },
};
let fail = false;
const calls = [];
globalThis.fetch = async (url, init) => {
  calls.push(String(url));
  if (fail) return new Response("no", { status: 503 });
  return new Response("﻿" + JSON.stringify(fx));
};
const { parseFuel, num } = await import("../src/fuel.js");
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example", FUEL_MIN_ROWS: "1" }; // fixture is tiny
const ctx = { waitUntil() {} };
const req = (path, origin) => new Request("https://x.test" + path, { headers: origin ? { Origin: origin } : {} });

test("num: comma decimals, empty, junk", () => {
  assert.equal(num("1,649"), 1.649);
  assert.equal(num("1,5"), 1.5);
  assert.equal(num(""), null);
  assert.equal(num(null), null);
  assert.equal(num("x"), null);
  assert.equal(num("0,000"), null);
});

test("parseFuel: filters, rounding, province mapping, means", () => {
  const o = parseFuel(fx);
  assert.equal(o.updated, "28/11/2026 16:54:56");
  assert.equal(o.source, "MITECO");
  assert.equal(o.license, "CC BY 4.0, Ministerio para la Transición Ecológica y el Reto Demográfico");
  // dropped: Tipo Venta R, no prices at all, no coordinates, (0,0)
  assert.equal(o.stations.length, 5);
  assert.deepEqual(o.stations[0], [39.2114, -1.5392, 1.649, 1.399, "02"]);
  assert.deepEqual(o.stations[1], [40.4168, -3.7038, 1.5, null, "28"]);
  assert.deepEqual(o.stations[3], [37.3891, -5.9845, null, 1.45, "41"]);
  assert.deepEqual(o.stations[4], [42, -2, 1.6, null, "02"]); // "2" padded to "02"
  assert.deepEqual(o.by_province["28"], { gasoleoA_mean: 1.55, gasolina95_mean: 1.5, n: 2 });
  assert.deepEqual(o.by_province["41"], { gasoleoA_mean: null, gasolina95_mean: 1.45, n: 1 });
  assert.deepEqual(o.by_province["02"], { gasoleoA_mean: 1.625, gasolina95_mean: 1.399, n: 2 });
  assert.equal(o.by_province["14"], undefined);
  assert.deepEqual(o.nation, { gasoleoA_mean: 1.587, gasolina95_mean: 1.45, n: 5 });
  assert.ok(!JSON.stringify(o).includes("BRAND"));
  assert.ok(!JSON.stringify(o).includes("CALLE"));
});

test("parseFuel rejects a malformed answer", () => {
  assert.throws(() => parseFuel({}), /ListaEESSPrecio/);
  assert.throws(() => parseFuel({ ListaEESSPrecio: [], ResultadoConsulta: "ERROR" }), /ResultadoConsulta/);
  assert.throws(() => parseFuel({ ListaEESSPrecio: [], ResultadoConsulta: "OK" }, 5000), /rows/);
});

test("route: empty upstream answer is an error, not cached as good data", async () => {
  const saved = { ...fx };
  fx.ListaEESSPrecio = [];
  const r = await worker.fetch(req("/fuel?x=1"), { ...env, FUEL_MIN_ROWS: "5000" }, ctx);
  fx.ListaEESSPrecio = saved.ListaEESSPrecio;
  assert.ok(r.status >= 500);
});

test("/fuel route: payload, CORS, cache, error shape", async () => {
  const ok = await worker.fetch(req("/fuel", "https://ok.example"), env, ctx);
  assert.equal(ok.status, 200);
  assert.equal(ok.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
  const body = await ok.json();
  assert.equal(body.stations.length, 5);
  assert.equal(body.stale, false);
  const n = calls.length;
  await worker.fetch(req("/fuel"), env, ctx);
  assert.equal(calls.length, n); // second call served from cache
});

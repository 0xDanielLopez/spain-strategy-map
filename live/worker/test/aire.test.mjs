import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseAire, aireUrl, aireWindowStart, AIRE_SOURCE, AIRE_FIELDS } from "../src/aire.js";

// Real answer of the MITECO GeoServer WFS, captured 07-12-2026 around 13:57 UTC with the production URL
// (aireUrl(new Date("2026-12-07T13:57:00Z")), window from 10:00Z, 3 h) via
//   curl -sS "$(node -e 'import("./src/aire.js").then(m=>console.log(m.aireUrl(new Date())))')"
// The full body had 4491 features; the fixture keeps 40 of them in source order, unedited (2 complete stations, a few
// others of each pollutant and every "-9999" and negative reading), inside the original envelope (its counters still
// say 4491).
const raw = readFileSync(new URL("./fixtures/miteco_wfs_aire_excerpt.json", import.meta.url), "utf8");
const NOW = new Date("2026-12-07T13:57:00Z");

const feat = (layer, over = {}) => ({
  type: "Feature",
  id: `ca_vestacion_lecturas_horarias_${layer}.fid-1`,
  geometry: null,
  properties: { cod_nacional: 28079004, cod_estacion_dem: "ES1438A", latitud_g: 40.4238, longitud_g: -3.7122, nombre: "Plaza de España", dato: 12.5, fecha_date: "2026-12-07T12:00:00Z", ...over },
});
const fc = (...features) => JSON.stringify({ type: "FeatureCollection", features });

test("window URL for a fixed Date: WFS 1.1.0, hour-aligned start 3 h back, one filter per layer, propertyName", () => {
  assert.equal(aireWindowStart(NOW), "2026-12-07T10:00:00Z");
  assert.equal(aireWindowStart(new Date("2026-12-07T14:00:00Z")), "2026-12-07T11:00:00Z");
  assert.equal(aireWindowStart(new Date("2026-12-07T13:59:59.999Z")), "2026-12-07T10:00:00Z");
  const u = new URL(aireUrl(NOW));
  assert.equal(u.origin + u.pathname, "https://gis.miteco.gob.es/geoserver/evaluacionambiental/ows");
  assert.equal(u.searchParams.get("version"), "1.1.0");
  assert.equal(u.searchParams.get("outputFormat"), "application/json");
  assert.equal(
    u.searchParams.get("typeName"),
    ["NO2", "O3", "PM10", "PM25", "SO2"].map((p) => `evaluacionambiental:ca_vestacion_lecturas_horarias_${p}`).join(","),
  );
  const filters = u.searchParams.get("CQL_FILTER").split(";");
  assert.equal(filters.length, 5);
  for (const f of filters) assert.equal(f, "fecha_date>='2026-12-07T10:00:00Z'");
  assert.equal(u.searchParams.get("propertyName"), AIRE_FIELDS.join(","));
  assert.ok(!aireUrl(NOW).includes(";") && !aireUrl(NOW).includes(">"), "reserved characters are encoded");
});

test("verbatim fixture: 40 features -> 10 stations sorted by id, newest value per pollutant, ti only when different", () => {
  const body = JSON.parse(raw);
  assert.equal(body.features.length, 40);
  const { stations } = parseAire(raw, NOW);
  assert.deepEqual(stations.map((s) => s.id), ["ES1093A", "ES1602A", "ES1675A", "ES1688A", "ES1746A", "ES1761A", "ES1914A", "ES1915A", "ES1954A", "ES1979A"]);
  const by = Object.fromEntries(stations.map((s) => [s.id, s]));
  // newest of each pollutant: NO2/O3/SO2 at 12Z, PM10 and PM25 at 13Z (the partial newest hour)
  assert.deepEqual(by.ES1602A, {
    id: "ES1602A", code: "26089001", name: "LA CIGÜEÑA", lat: 42.464, lon: -2.428, t: "2026-12-07T13:00:00Z",
    v: { NO2: 16.51, O3: 11.67, PM10: 8.01, PM25: 4.22, SO2: 4.85 },
    ti: { NO2: "2026-12-07T12:00:00Z", O3: "2026-12-07T12:00:00Z", SO2: "2026-12-07T12:00:00Z" },
  });
  // the -9999 sentinel is dropped: GALILEA keeps only its PM10 and has no SO2
  assert.deepEqual(by.ES1746A.v, { PM10: 4.15 });
  assert.equal(by.ES1746A.t, "2026-12-07T10:00:00Z");
  assert.deepEqual(by.ES1746A.ti, {});
  // a negative reading is dropped too (PM25 of ES1602A at 11Z and 12Z was -0.97 / -0.03); the 13Z value wins anyway
  assert.equal(by.ES1602A.v.PM25, 4.22);
  // Canarias is inside the box; name with a non-ASCII letter is kept
  assert.equal(by.ES1979A.name, "LA GRAMA-BREÑA ALTA");
  assert.equal(by.ES1979A.lat, 28.6677);
  assert.equal(by.ES1979A.lon, -17.7756);
  assert.equal(by.ES1979A.v.PM25, 11);
  assert.equal(by.ES1979A.t, "2026-12-07T11:00:00Z");
  assert.deepEqual(by.ES1979A.ti, {});
  for (const s of stations) {
    assert.deepEqual(Object.keys(s), ["id", "code", "name", "lat", "lon", "t", "v", "ti"]);
    assert.equal(typeof s.code, "string");
    assert.match(s.t, /^\d{4}-\d{2}-\d{2}T\d{2}:00:00Z$/);
    for (const x of Object.values(s.v)) assert.ok(Number.isFinite(x) && x >= 0);
  }
  assert.ok(AIRE_SOURCE.startsWith("MITECO"));
});

test("the pollutant comes from the layer name in the feature id (magnitud is not used; PM2.5 is the PM25 layer)", () => {
  const f = JSON.parse(raw).features.find((x) => x.id.includes("_PM25."));
  assert.equal(f.properties.magnitud, undefined, "the captured URL asks for no magnitud");
  const [s] = parseAire(fc(feat("PM25", { magnitud: "PM2.5" }), feat("O3", { dato: 3, magnitud: "wrong" })), NOW).stations;
  assert.deepEqual(s.v, { O3: 3, PM25: 12.5 });
  assert.equal(parseAire(fc(feat("CO")), NOW).stations.length, 0);
  assert.equal(parseAire(fc({ ...feat("NO2"), id: "other_layer.fid-1" }), NOW).stations.length, 0);
});

test("newest hour wins whatever the feature order; coordinates 4 decimals; name trimmed and cut at 80", () => {
  const long = "  " + "Estacion ".repeat(20);
  const body = fc(
    feat("NO2", { dato: 30, fecha_date: "2026-12-07T12:00:00Z", latitud_g: 40.42381234, longitud_g: -3.71228, nombre: long }),
    feat("NO2", { dato: 10, fecha_date: "2026-12-07T10:00:00Z" }),
    feat("NO2", { dato: 20, fecha_date: "2026-12-07T11:00:00Z" }),
  );
  const [s] = parseAire(body, NOW).stations;
  assert.equal(s.v.NO2, 30);
  assert.equal(s.t, "2026-12-07T12:00:00Z");
  assert.equal(s.lat, 40.4238);
  assert.equal(s.lon, -3.7123);
  assert.ok(s.name.length <= 80 && s.name.endsWith("...") && !s.name.startsWith(" "));
  assert.equal(s.code, "28079004");
});

test("Spain box: Madrid, Canarias, Baleares kept; Paris, Algeria and just-outside dropped", () => {
  const at = (lat, lon) => parseAire(fc(feat("NO2", { latitud_g: lat, longitud_g: lon })), NOW).stations.length;
  assert.equal(at(40.4, -3.7), 1);
  assert.equal(at(28.1, -15.4), 1);
  assert.equal(at(39.6, 3.0), 1);
  assert.equal(at(48.85, 2.35), 0);
  assert.equal(at(36.7, 3.05), 1, "Algiers is inside lon -19..5, lat 26.5..45: the box is a coarse filter like in /gdacs");
  assert.equal(at(36.7, 5.5), 0);
  assert.equal(at(26.4, -15), 0);
  assert.equal(at(45.1, 0), 0);
});

test("damaged features are skipped on their own", () => {
  const bad = [
    feat("NO2", { dato: -9999 }),
    feat("NO2", { dato: -0.5 }),
    feat("NO2", { dato: null }),
    feat("NO2", { dato: "12" }),
    feat("NO2", { dato: Infinity }),
    feat("NO2", { cod_estacion_dem: "" }),
    feat("NO2", { cod_estacion_dem: null }),
    feat("NO2", { fecha_date: "07/12/2026" }),
    feat("NO2", { fecha_date: null }),
    feat("NO2", { latitud_g: null }),
    feat("NO2", { longitud_g: "x" }),
    feat("NO2", { fecha_date: "2026-12-07T20:00:00Z" }), // in the future
    { type: "Feature" },
    null,
    feat("O3", { dato: 0 }), // zero is a valid reading
  ];
  const { stations } = parseAire(fc(...bad), NOW);
  assert.equal(stations.length, 1);
  assert.deepEqual(stations[0].v, { O3: 0 });
});

test("a body that is not a GeoJSON FeatureCollection throws; an empty collection is valid", () => {
  assert.throws(() => parseAire("<html>error</html>", NOW), /not JSON/);
  assert.throws(() => parseAire('{"exceptions":[{"code":"NoApplicableCode"}]}', NOW), /FeatureCollection/);
  assert.throws(() => parseAire('{"type":"FeatureCollection"}', NOW), /FeatureCollection/);
  assert.throws(() => parseAire("null", NOW), /FeatureCollection/);
  assert.deepEqual(parseAire(fc(), NOW), { stations: [] });
});

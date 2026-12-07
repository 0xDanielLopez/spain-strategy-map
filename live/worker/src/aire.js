// MITECO air quality: latest hourly value per station and pollutant -> compact payload.
// Pure parsing and URL building, no I/O. Source: the GeoServer WFS of the Ministerio para la Transicion Ecologica
// (the one behind the official ICA viewer), five layers of hourly readings, GeoJSON, no key.
// The data is PROVISIONAL (not validated) and comes from the regional and local networks.
export const AIRE_SOURCE = "MITECO, datos provisionales de las redes autonómicas y locales";
export const AIRE_LICENCE_NOTE =
  "Reutilización según el aviso legal del MITECO (Ley 37/2007, RD 1495/2011), citando la fuente y la fecha, sin sugerir aval. Datos provisionales, sin validar.";
export const AIRE_BASE = "https://gis.miteco.gob.es/geoserver/evaluacionambiental/ows";
// Window: starts 3 whole hours before the current hour (hour-aligned, so the URL changes once an hour and stays
// stable within it). The newest hour arrives partially (a few stations first, most of them later), so the parser keeps,
// per station and pollutant, the newest value inside the window.
export const AIRE_WINDOW_H = 3;
// Only the seven properties the parser reads (GeoServer honours propertyName: geometry comes back null, which is fine
// because the position is read from latitud_g/longitud_g). It halves the body, which is what costs CPU in the Worker.
export const AIRE_FIELDS = ["cod_nacional", "cod_estacion_dem", "latitud_g", "longitud_g", "nombre", "dato", "fecha_date"];
export const AIRE_BOX = { west: -19, east: 5, south: 26.5, north: 45 };
const MAX_NAME = 80;

// Pollutant by layer. The feature id is "<layer>.<fid>", so the layer name tells the pollutant. In the real data
// `magnitud` is a text ("NO2", "O3", "SO2", "PM10" and "PM2.5" with a dot), consistent with the layer, but the layer
// name is the one that is spelled like our keys, so it is the one used. `fecha` is a local-looking string
// ("2026/12/07 11:00:00") while `fecha_date` is the ISO UTC instant: the parser reads `fecha_date`.
// The source marks a missing reading with the sentinel -9999: it is dropped by the "value >= 0" rule.
const LAYER = "ca_vestacion_lecturas_horarias_";
export const AIRE_POLLUTANTS = ["NO2", "O3", "PM10", "PM25", "SO2"];

// Hour-aligned start of the window as `YYYY-MM-DDTHH:00:00Z`.
export function aireWindowStart(now) {
  const t = new Date(Math.floor(now.getTime() / 3600_000) * 3600_000 - AIRE_WINDOW_H * 3600_000);
  return t.toISOString().slice(0, 13) + ":00:00Z";
}

// WFS 1.1.0 with typeName (2.0.0 with typeNames answered 500 on 07-12). One CQL filter per layer, separated by ';'. The time filter is mandatory: without it
// each layer returns ~417k rows.
export function aireUrl(now) {
  const from = aireWindowStart(now);
  const filter = AIRE_POLLUTANTS.map(() => `fecha_date>='${from}'`).join(";");
  const types = AIRE_POLLUTANTS.map((p) => `evaluacionambiental:${LAYER}${p}`).join(",");
  return `${AIRE_BASE}?service=WFS&version=1.1.0&request=GetFeature&outputFormat=application/json&typeName=${encodeURIComponent(types)}&CQL_FILTER=${encodeURIComponent(filter)}&propertyName=${encodeURIComponent(AIRE_FIELDS.join(","))}`;
}

const round4 = (n) => Math.round(n * 10000) / 10000;

// "2026-12-07T12:00:00Z" (accepted with or without millis/zone). Anything else -> null.
function isoHour(s) {
  const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}):\d{2}:\d{2}(\.\d+)?Z?$/.exec(String(s ?? ""));
  return m ? `${m[1]}T${m[2]}:00:00Z` : null;
}

const cut = (s) => (s.length > MAX_NAME ? s.slice(0, MAX_NAME - 3).trimEnd() + "..." : s);

// `now` only matters for dropping values stamped in the future (clock or source errors): more than 1 h ahead is skipped.
// A body that is not a GeoJSON FeatureCollection throws; a damaged feature is skipped on its own.
export function parseAire(text, now = new Date()) {
  let d;
  try { d = JSON.parse(String(text)); } catch { throw new Error("aire: not JSON"); }
  if (!d || d.type !== "FeatureCollection" || !Array.isArray(d.features)) throw new Error("aire: not a FeatureCollection");
  const limit = now.getTime() + 3600_000;
  const by = new Map();
  for (const f of d.features) {
    const p = f?.properties;
    const id = typeof p?.cod_estacion_dem === "string" ? p.cod_estacion_dem.trim() : "";
    const fid = typeof f?.id === "string" ? f.id : "";
    const layer = fid.startsWith(LAYER) ? fid.split(".")[0].slice(LAYER.length) : "";
    const t = isoHour(p?.fecha_date);
    const lat = typeof p?.latitud_g === "number" ? p.latitud_g : NaN, lon = typeof p?.longitud_g === "number" ? p.longitud_g : NaN;
    const v = typeof p?.dato === "number" ? p.dato : NaN; // numbers only: null or "" would pass Number() as 0
    if (!id || !AIRE_POLLUTANTS.includes(layer) || !t) continue;
    if (!Number.isFinite(v) || v < 0 || !Number.isFinite(lat) || !Number.isFinite(lon)) continue;
    if (lat < AIRE_BOX.south || lat > AIRE_BOX.north || lon < AIRE_BOX.west || lon > AIRE_BOX.east) continue;
    if (Date.parse(t) > limit) continue;
    let s = by.get(id);
    if (!s) {
      s = { id, code: String(p.cod_nacional ?? "").trim(), name: cut(String(p.nombre ?? "").replace(/\s+/g, " ").trim()), lat: round4(lat), lon: round4(lon), t, v: {}, ti: {}, _t: {} };
      by.set(id, s);
    }
    if (s._t[layer] && s._t[layer] >= t) continue; // keep the newest hour per pollutant
    s._t[layer] = t;
    s.v[layer] = v;
    if (t > s.t) s.t = t;
  }
  const stations = [];
  for (const s of [...by.values()].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))) {
    const ti = {};
    for (const k of AIRE_POLLUTANTS) if (s._t[k] && s._t[k] !== s.t) ti[k] = s._t[k];
    stations.push({ id: s.id, code: s.code, name: s.name, lat: s.lat, lon: s.lon, t: s.t, v: s.v, ti });
  }
  return { stations };
}

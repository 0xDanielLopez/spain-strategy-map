// NASA FIRMS active fire hotspots (VIIRS NOAA-21 NRT, 375 m), last 24 h over Spain -> compact payload.
// Pure parsing and URL building, no I/O. Needs a MAP_KEY, stored only as the Worker secret FIRMS_MAP_KEY
// (wrangler secret put FIRMS_MAP_KEY). The key appears in the upstream URL and nowhere else: never log or return it.
export const FIRMS_SOURCE = "NASA FIRMS, VIIRS NOAA-21 NRT (375 m)";
export const FIRMS_ATTRIBUTION =
  "Incendios: NASA FIRMS (VIIRS 375 m, casi en tiempo real), sistema ESDIS de la NASA. Son focos de calor detectados por satélite: no todos son incendios.";
// The box also covers Morocco, Algeria, Portugal and southern France: consumers must drop points outside Spain.
export const FIRMS_AREA = "caja de España con Canarias; incluye países vecinos: la capa filtra por municipio";
export const FIRMS_WINDOW_H = 24;
// Box west,south,east,north around Spain with Canarias.
export const FIRMS_BOX = { west: -18.5, south: 27.5, east: 4.5, north: 44.0 };
const FIRMS_BASE = "https://firms.modaps.eosdis.nasa.gov/api/area/csv/";

export function firmsUrl(key) {
  const { west, south, east, north } = FIRMS_BOX;
  return `${FIRMS_BASE}${encodeURIComponent(key)}/VIIRS_NOAA21_NRT/${west},${south},${east},${north}/1`;
}

// Same URL with the key hidden, the only form that may be logged.
export function firmsUrlRedacted() {
  return firmsUrl("KEY").replace("/KEY/", "/***/");
}

const CONF = { l: "l", n: "n", h: "h", low: "l", nominal: "n", high: "h" };

// Parse by header name; skip malformed rows and rows outside the box. Throws when the body is not a FIRMS CSV
// (an empty body, or the plain-text error FIRMS sends with a 200 for a bad key), without echoing the body.
export function parseFirms(text) {
  const lines = String(text || "").split(/\r?\n/).filter((l) => l.trim() !== "");
  if (!lines.length) throw new Error("empty upstream body");
  const head = lines[0].split(",").map((s) => s.trim().toLowerCase());
  const ix = Object.fromEntries(head.map((h, i) => [h, i]));
  for (const need of ["latitude", "longitude", "acq_date", "acq_time", "confidence"]) {
    if (!(need in ix)) throw new Error("upstream is not a FIRMS CSV");
  }
  const { west, south, east, north } = FIRMS_BOX;
  const items = [];
  for (const line of lines.slice(1)) {
    const c = line.split(",").map((s) => s.trim());
    if (c.length < head.length) continue;
    const lat = Number(c[ix.latitude]), lon = Number(c[ix.longitude]);
    if (c[ix.latitude] === "" || c[ix.longitude] === "" || !Number.isFinite(lat) || !Number.isFinite(lon)) continue;
    if (lat < south || lat > north || lon < west || lon > east) continue;
    const date = c[ix.acq_date];
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) continue;
    const tm = c[ix.acq_time];
    if (!/^\d{1,4}$/.test(tm)) continue;
    const time = tm.padStart(4, "0");
    if (Number(time.slice(0, 2)) > 23 || Number(time.slice(2)) > 59) continue;
    const conf = CONF[c[ix.confidence].toLowerCase()];
    if (!conf) continue;
    const frpRaw = "frp" in ix ? c[ix.frp] : "";
    const frp = frpRaw !== "" && Number.isFinite(Number(frpRaw)) ? Number(frpRaw) : null;
    const dn = "daynight" in ix ? c[ix.daynight].toUpperCase() : "";
    items.push([Math.round(lon * 1e4) / 1e4, Math.round(lat * 1e4) / 1e4, date, time, conf, frp, dn === "D" || dn === "N" ? dn : null]);
  }
  items.sort((a, b) => (a[2] < b[2] ? 1 : a[2] > b[2] ? -1 : a[3] < b[3] ? 1 : a[3] > b[3] ? -1 : 0));
  return items;
}

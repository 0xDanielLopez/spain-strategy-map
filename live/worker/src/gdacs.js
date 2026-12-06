// GDACS (European Commission JRC + UN OCHA) disaster alerts that touch Spain or its near sea -> compact payload.
// Pure parsing, no I/O. Source: the official GDACS API, events whose geometry meets a box around Spain (last 30 days).
export const GDACS_BOX = { west: -19, east: 5, south: 26.5, north: 45 };
export const GDACS_URL =
  "https://www.gdacs.org/gdacsapi/api/Events/geteventlist/eventsbyarea?days=30&geometryArea=" +
  encodeURIComponent("POLYGON((-19 26.5,5 26.5,5 45,-19 45,-19 26.5))");
export const GDACS_SOURCE = "GDACS";
const TYPES = new Set(["EQ", "TC", "FL", "VO", "DR", "WF"]);
const LEVELS = new Set(["green", "orange", "red"]);
const MAX_NAME = 120;

export const inBox = (lat, lon) =>
  lat >= GDACS_BOX.south && lat <= GDACS_BOX.north && lon >= GDACS_BOX.west && lon <= GDACS_BOX.east;

const round3 = (n) => Math.round(n * 1000) / 1000;

// GDACS prints UTC without a zone ("2026-11-04T01:00:00"). Anything else -> null.
export function isoUtc(s) {
  const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})(\.\d+)?Z?$/.exec(String(s ?? ""));
  return m ? `${m[1]}T${m[2]}Z` : null;
}

// Point coordinates, else the centre of the bbox. -> [lon, lat] or null.
function lonLat(f) {
  const g = f.geometry;
  if (g?.type === "Point" && Array.isArray(g.coordinates)) return [Number(g.coordinates[0]), Number(g.coordinates[1])];
  const b = f.bbox;
  if (Array.isArray(b) && b.length === 4) return [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
  return null;
}

const namesSpain = (p) =>
  (Array.isArray(p.affectedcountries) && p.affectedcountries.some((c) => c?.iso3 === "ESP" || c?.countryname === "Spain")) ||
  String(p.country ?? "").split(",").some((c) => c.trim() === "Spain");

const cut = (s) => (s.length > MAX_NAME ? s.slice(0, MAX_NAME - 3).trimEnd() + "..." : s);

// Returns the kept events. A body that is not a GeoJSON FeatureCollection throws (a broken answer is not a quiet sea);
// a damaged feature is skipped on its own. An empty collection is a valid answer.
export function parseGdacs(text) {
  let d;
  try { d = JSON.parse(String(text)); } catch { throw new Error("gdacs: not JSON"); }
  if (!d || d.type !== "FeatureCollection" || !Array.isArray(d.features)) throw new Error("gdacs: not a FeatureCollection");
  const events = [];
  for (const f of d.features) {
    const p = f?.properties;
    if (!p) continue;
    const type = String(p.eventtype ?? "");
    const level = String(p.alertlevel ?? "").toLowerCase();
    const from = isoUtc(p.fromdate);
    const pos = lonLat(f);
    const url = p.url?.report;
    if (!TYPES.has(type) || !LEVELS.has(level) || p.eventid == null || !from || !pos || !Number.isFinite(pos[0]) || !Number.isFinite(pos[1]) || typeof url !== "string") continue;
    const [lon, lat] = pos;
    if (!inBox(lat, lon) && !namesSpain(p)) continue;
    events.push({
      id: `${type}-${p.eventid}`, type, level, name: cut(String(p.name ?? "").replace(/\s+/g, " ").trim()),
      from, to: isoUtc(p.todate), lat: round3(lat), lon: round3(lon), url,
    });
  }
  return events;
}

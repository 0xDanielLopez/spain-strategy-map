// IGN "Ultimos terremotos" (last 10 days, magnitude >= 1.5 or felt) -> compact payload. Pure parsing, no I/O.
// The GeoRSS feed (ign.es/ign/RssTools/sismologia.xml) has no depth, no timezone and only the larger events, so the
// relay reads the official page table instead: UTC time, depth and every event of magnitude 1.5 or more.
export const QUAKES_URL =
  "https://www.ign.es/web/ign/portal/ultimos-terremotos/-/ultimos-terremotos/get10dias?_IGNGFSSismoSismicidadReciente_WAR_IGNGFSSismoSismicidadRecienteportlet_dias=10";
export const QUAKES_SOURCE = "Instituto Geográfico Nacional (IGN)";
export const QUAKES_LICENCE = "Licencia IGN compatible con CC BY 4.0 (https://www.ign.es/ign/layoutIn/avisolegal.do)";
export const MIN_MAG = 1.5;

// Boxes [south, north, west, east] in degrees: the peninsula, Baleares, Ceuta, Melilla and the sea around them
// (Gulf of Cadiz, Alboran, Cantabrian, Balearic) and the Canary Islands with their sea.
export const BOXES = [
  [35.0, 44.5, -10.0, 5.0],
  [27.0, 29.8, -18.6, -13.0],
];
// IGN names an event after the nearest town with its province or country code ("W BERJA.AL", "NE ALCOCHETE.POR"):
// these are land events in a neighbour country that fall inside the first box.
const FOREIGN = new Set(["POR", "FRA", "MAC", "ARG"]);

export const inBoxes = (lat, lon) => BOXES.some(([s, n, w, e]) => lat >= s && lat <= n && lon >= w && lon <= e);
// IGN sea regions named after a neighbour country are left out too.
const FOREIGN_SEAS = new Set(["ATLÁNTICO-PORTUGAL", "ATLÁNTICO-MADEIRA"]);
export const isForeignLand = (place) => {
  const m = /\.([A-Z]{2,4})$/.exec(place);
  return (!!m && FOREIGN.has(m[1])) || FOREIGN_SEAS.has(place);
};

const ENTITIES = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&apos;": "'", "&nbsp;": " " };
const cellText = (s) =>
  s
    .replace(/<[^>]*>/g, " ")
    .replace(/&(amp|lt|gt|quot|apos|nbsp);/g, (m) => ENTITIES[m])
    .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(Number(n)))
    .replace(/\s+/g, " ")
    .trim();

const cells = (html, tag) => [...html.matchAll(new RegExp(`<${tag}[^>]*>([\\s\\S]*?)</${tag}>`, "g"))].map((m) => cellText(m[1]));

// "05/12/2026" + "15:20:44" (UTC column) -> "2026-12-05T15:20:44Z"; anything else -> null.
export function isoUtc(date, time) {
  const d = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(date);
  const t = /^(\d{1,2}):(\d{2}):(\d{2})$/.exec(time);
  if (!d || !t) return null;
  return `${d[3]}-${d[2]}-${d[1]}T${t[1].padStart(2, "0")}:${t[2]}:${t[3]}Z`;
}

const num = (s) => (/^-?\d+(\.\d+)?$/.test(s) ? Number(s) : null);

// Returns every table row as { id, lon, lat, mag, depth, time, place } (no filter). Columns are found by header text,
// so a reordered table still parses; a missing column or no rows at all throws (a broken page is not an empty sea).
export function parseTable(html) {
  const t = /<table[\s\S]*?<\/table>/.exec(String(html));
  if (!t) throw new Error("quakes: no table");
  const parts = t[0].split(/(?=<tr>\s*<td>)/);
  const header = cells(parts[0], "th");
  const col = (re) => header.findIndex((h) => re.test(h));
  const ix = {
    id: col(/^Evento/), date: col(/^Fecha/), utc: col(/^Hora UTC/), lat: col(/^Latitud/), lon: col(/^Longitud/),
    depth: col(/^Profundidad/), mag: col(/^Magnitud/), place: col(/^Localizaci/),
  };
  if (Object.values(ix).some((i) => i < 0)) throw new Error("quakes: unexpected columns");
  const rows = [];
  for (const part of parts.slice(1)) {
    const c = cells(part, "td");
    const lat = num(c[ix.lat]), lon = num(c[ix.lon]), mag = num(c[ix.mag]), depth = num(c[ix.depth]);
    const time = isoUtc(c[ix.date], c[ix.utc]);
    if (lat == null || lon == null || mag == null || !time) continue; // a damaged row is dropped, not guessed
    rows.push({ id: c[ix.id], lat, lon, mag, depth, time, place: c[ix.place] || null });
  }
  if (!rows.length) throw new Error("quakes: no rows");
  return rows;
}

// -> [[lon, lat, mag, depth_km, time_iso, place]], newest first as the page lists them, inside the boxes, magnitude >= 1.5.
export function parseQuakes(html, minMag = MIN_MAG) {
  return parseTable(html)
    .filter((q) => q.mag >= minMag && inBoxes(q.lat, q.lon) && !(q.place && isForeignLand(q.place)))
    .map((q) => [q.lon, q.lat, q.mag, q.depth, q.time, q.place]);
}

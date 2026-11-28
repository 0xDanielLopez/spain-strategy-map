// MITECO EstacionesTerrestres (CC BY 4.0) -> compact payload. Pure parsing, no I/O.
export const FUEL_URL =
  "https://sedeaplicaciones.minetur.gob.es/ServiciosRESTCarburantes/PreciosCarburantes/EstacionesTerrestres/";
export const FUEL_LICENSE = "CC BY 4.0, Ministerio para la Transición Ecológica y el Reto Demográfico";

// "1,649" -> 1.649 ; "" / junk / non-positive -> null. Prices are rounded to 3 decimals.
export function num(s) {
  if (s == null) return null;
  const v = parseFloat(String(s).trim().replace(",", "."));
  return Number.isFinite(v) && v > 0 ? Math.round(v * 1000) / 1000 : null;
}

// Live feed has ~11.5k rows; the route rejects fewer than this (broken answer, not good data).
export const MIN_ROWS = 5000;
// Spain incl. Canarias; rejects (0,0) "Null Island" and other junk coordinates.
const inSpain = (lat, lon) => lat >= 27 && lat <= 44.5 && lon >= -19 && lon <= 5;

const round = (v, d) => Math.round(v * 10 ** d) / 10 ** d;
const coord = (s) => parseFloat(String(s == null ? "" : s).trim().replace(",", "."));
const mean = (sum, n) => (n ? round(sum / n, 3) : null);

// Stations that only serve fleets ("Tipo Venta" R) are left out: the public cannot buy there.
// Stations with neither gasóleo A nor gasolina 95 E5 are left out too.
export function parseFuel(raw, minRows = 0) {
  const list = raw && raw.ListaEESSPrecio;
  if (!Array.isArray(list)) throw new Error("fuel: no ListaEESSPrecio");
  if (raw.ResultadoConsulta !== "OK") throw new Error("fuel: ResultadoConsulta " + raw.ResultadoConsulta);
  if (list.length < minRows) throw new Error("fuel: only " + list.length + " rows");
  const stations = [];
  const acc = {}; // province -> { g, gn, p, pn, n }
  const nat = { g: 0, gn: 0, p: 0, pn: 0, n: 0 };
  for (const e of list) {
    if (String(e["Tipo Venta"] || "").trim().toUpperCase() === "R") continue;
    const lat = coord(e["Latitud"]);
    const lon = coord(e["Longitud (WGS84)"]);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || !inSpain(lat, lon)) continue;
    const g = num(e["Precio Gasoleo A"]);
    const p = num(e["Precio Gasolina 95 E5"]);
    if (g == null && p == null) continue;
    const prov = String(e["IDProvincia"] || "").trim().padStart(2, "0").slice(0, 2);
    stations.push([round(lat, 4), round(lon, 4), g, p, prov]);
    const a = (acc[prov] ||= { g: 0, gn: 0, p: 0, pn: 0, n: 0 });
    a.n++;
    nat.n++;
    if (g != null) { a.g += g; a.gn++; nat.g += g; nat.gn++; }
    if (p != null) { a.p += p; a.pn++; nat.p += p; nat.pn++; }
  }
  const by_province = {};
  for (const k of Object.keys(acc).sort()) {
    const a = acc[k];
    by_province[k] = { gasoleoA_mean: mean(a.g, a.gn), gasolina95_mean: mean(a.p, a.pn), n: a.n };
  }
  return {
    updated: raw.Fecha || null,
    source: "MITECO",
    license: FUEL_LICENSE,
    stale: false,
    stations,
    by_province,
    nation: { gasoleoA_mean: mean(nat.g, nat.gn), gasolina95_mean: mean(nat.p, nat.pn), n: nat.n },
  };
}

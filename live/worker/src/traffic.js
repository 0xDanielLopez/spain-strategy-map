// DGT (Spain traffic authority) active road incidents -> compact payload for a map layer.
// Pure parsing, no I/O. Source: the DGT National Access Point, DATEX II v3.7 SituationPublication (Spanish profile).
// The parser is linear: one regex per record, no DOM. The prefixes (sit:, loc:, lse:) are those of the DGT profile.
export const TRAFFIC_URL = "https://nap.dgt.es/datex2/v3/dgt/SituationPublication/datex2_v37.xml";
export const TRAFFIC_SOURCE = "DGT";
export const TRAFFIC_BOX = { west: -19, east: 5, south: 26.5, north: 45 };

export const inBox = (lat, lon) =>
  lat >= TRAFFIC_BOX.south && lat <= TRAFFIC_BOX.north && lon >= TRAFFIC_BOX.west && lon <= TRAFFIC_BOX.east;

const round = (n, d) => Math.round(n * 10 ** d) / 10 ** d;
// Road names are codes such as "A-4" or "AP-7". Anything else is dropped, never passed through.
const ROAD_OK = /^[A-Za-z0-9ÁÉÍÓÚÑáéíóúñ .\/-]{1,20}$/;
const LEVELS = new Set(["lowest", "low", "medium", "high", "highest"]);

// DATEX II tpegDirection -> Spanish. "unknown" and anything else -> null.
const DIRS = {
  northBound: "norte", northEastBound: "noreste", eastBound: "este", southEastBound: "sureste",
  southBound: "sur", southWestBound: "suroeste", westBound: "oeste", northWestBound: "noroeste",
};

// Labels by the most specific DATEX II type found in the record (management type, cause detail).
const LABELS = {
  roadClosed: "Carretera cortada", carriagewayClosures: "Calzada cortada", intermittentShortTermClosures: "Cortes intermitentes",
  laneClosures: "Carril cerrado", singleAlternateLineTraffic: "Circulación alterna", narrowLanes: "Carriles estrechos",
  lanesDeviated: "Carriles desviados", newRoadworksLayout: "Nueva disposición por obras",
  doNotUseSpecifiedLanesOrCarriageways: "Carril o calzada no utilizable",
  weightRestrictionInOperation: "Restricción de peso", speedRestrictionInOperation: "Limitación de velocidad",
  fog: "Niebla", frost: "Hielo", snowfall: "Nieve", visibilityReduced: "Visibilidad reducida",
  vehicleStuck: "Vehículo detenido", vehicleOnFire: "Vehículo en llamas", vehicleWithOverwideLoad: "Carga ancha",
  rockfalls: "Desprendimientos", flooding: "Inundación", objectOnTheRoad: "Objeto en la calzada",
  obstructionOnTheRoad: "Obstáculo en la calzada", damagedRoadSurface: "Firme dañado",
  roadSurfaceInPoorCondition: "Firme en mal estado", slowTraffic: "Tráfico lento",
};

// Kind table. The order matters, the first match wins:
//  1. management type roadClosed, carriagewayClosures or intermittentShortTermClosures -> cierre
//  2. record type AbnormalTraffic (congestion, queues, slow traffic) -> retencion
//  3. cause accident -> accidente
//  4. cause roadMaintenance (road works) -> obras
//  5. record type PoorEnvironmentConditions or cause poorEnvironment -> meteo
//  6. anything else -> otro
const CLOSURES = new Set(["roadClosed", "carriagewayClosures", "intermittentShortTermClosures"]);
const WORKS_LAYOUT = new Set(["laneClosures", "singleAlternateLineTraffic", "narrowLanes", "lanesDeviated", "newRoadworksLayout"]);

const tag = (s, name) => {
  const m = new RegExp(`<${name}>([^<]*)</${name}>`).exec(s);
  return m ? m[1].trim() : null;
};

function isoUtc(s) {
  if (!s) return null;
  const t = Date.parse(s);
  return Number.isFinite(t) ? new Date(t).toISOString().replace(/\.\d{3}Z$/, "Z") : null;
}

function classify(recType, cause, mgmt, detail) {
  let kind = "otro";
  if (mgmt && CLOSURES.has(mgmt)) kind = "cierre";
  else if (recType === "AbnormalTraffic") kind = "retencion";
  else if (cause === "accident") kind = "accidente";
  else if (cause === "roadMaintenance") kind = "obras";
  else if (recType === "PoorEnvironmentConditions" || cause === "poorEnvironment") kind = "meteo";
  let what;
  if (kind === "cierre") what = LABELS[mgmt];
  else if (kind === "obras") what = mgmt && WORKS_LAYOUT.has(mgmt) ? LABELS[mgmt] : "Obras";
  else if (kind === "retencion") what = detail === "slowTraffic" ? LABELS.slowTraffic : "Retención";
  else if (kind === "accidente") what = "Accidente";
  else what = LABELS[detail] ?? LABELS[mgmt] ?? (kind === "meteo" ? "Mal tiempo" : "Incidencia");
  return { kind, what };
}

// Returns the kept incidents. A body that is not a complete DATEX II payload throws (a broken answer is not a quiet road);
// a damaged record is skipped on its own. A payload with no records is valid.
export function parseTraffic(text) {
  const xml = String(text);
  if (!xml.includes("<d2:payload") || !xml.includes("</d2:payload>")) throw new Error("traffic: not a DATEX II payload");
  const incidents = [];
  const seen = new Set();
  let n = 0;
  for (const m of xml.matchAll(/<sit:situationRecord\b([^>]*)>([\s\S]*?)<\/sit:situationRecord>/g)) {
    n++;
    const id = /\bid="([^"]{1,40})"/.exec(m[1])?.[1];
    const recType = /xsi:type="sit:([A-Za-z]+)"/.exec(m[1])?.[1];
    if (!id || !recType || seen.has(id)) continue;
    const b = m[2];
    // First point: the "from" end of a segment, else the single point.
    const pt = /<loc:from\b[\s\S]*?<\/loc:from>/.exec(b)?.[0] ?? b;
    const latS = tag(pt, "loc:latitude");
    const lonS = tag(pt, "loc:longitude");
    const lat = Number(latS);
    const lon = Number(lonS);
    const from = isoUtc(tag(b, "com:overallStartTime"));
    if (!latS || !lonS || !Number.isFinite(lat) || !Number.isFinite(lon) || !from || !inBox(lat, lon)) continue;
    seen.add(id);
    const cause = tag(b, "sit:causeType");
    const mgmt = tag(b, "sit:roadOrCarriagewayOrLaneManagementType");
    // The record's own type wins over the cause detail (an AbnormalTraffic record can have rockfalls as cause).
    const detail = tag(b, "sit:abnormalTrafficType") ?? tag(b, "sit:poorEnvironmentType") ?? tag(b, "sit:speedManagementType") ??
      /<sit:detailedCauseType>\s*<sit:[A-Za-z]+Type>([^<]*)</.exec(b)?.[1]?.trim();
    const { kind, what } = classify(recType, cause, mgmt, detail);
    const road = tag(b, "loc:roadName");
    const kmS = tag(pt, "lse:kilometerPoint");
    let dir = DIRS[tag(b, "loc:tpegDirection")] ?? null;
    if (!dir && tag(b, "lse:tpegDirectionRoad") === "both") dir = "ambos sentidos";
    const sev = tag(b, "sit:overallSeverity") ?? tag(b, "sit:severity");
    incidents.push({
      id, kind, what, road: road && ROAD_OK.test(road) ? road : null,
      km: kmS && Number.isFinite(Number(kmS)) ? round(Number(kmS), 1) : null,
      dir, level: sev && LEVELS.has(sev) ? sev : null,
      from, to: isoUtc(tag(b, "com:overallEndTime")), lat: round(lat, 4), lon: round(lon, 4),
    });
  }
  if (n === 0 && xml.includes("situationRecord")) throw new Error("traffic: records not in the expected namespace");
  return incidents;
}

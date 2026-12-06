// En directo: one big radar with Renfe trains and adsb.lol aircraft over Spain, the card of the chosen one beside it, and live figures below.
// Data comes from the public relay (Worker spain-strategy-map-live), the same one the map uses (home/home.js): GET /trains every 30 s, GET /flights every 60 s.
// Pure parts (parsing, projection to the map box, counts) are exported and run in node; everything that touches the page lives in init().
import { createProjection } from '../js/geo/projection.js';

// Relay for the live layers (a Cloudflare Worker that adds CORS to Renfe and adsb.lol).
// Tests can point to another relay with localStorage "live_url".
const LIVE_URL = "https://spain-strategy-map-live.daniel-l-pez.workers.dev";

function liveUrl() {
  try {
    const v = localStorage.getItem("live_url");
    if (v && /^https?:\/\//.test(v)) return v.replace(/\/+$/, "");
  } catch { /* storage blocked */ }
  return LIVE_URL;
}

const SELF = new URL(import.meta.url);
// data files carry the data version of the page (directo.js?v=N&d=D -> data/x.json?v=D; the map and the report share D so the cache is shared)
const DATA_V = SELF.searchParams.get('d') || SELF.searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, SELF); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };

const TRAIN_EVERY = 30000;
const PLANE_EVERY = 60000, /* the relay refreshes every 6 min: polling faster only spends Worker requests */ PL_MAX_EXTRAP = 480, /* spec said 3 min, raised on purpose: the relay refreshes adsb.lol every 6 min (cron + KV, 04-12) and a snapshot reaches the page up to ~7 min old, plus one 60 s poll: below 8 min planes would freeze at the end of every cycle */ KT = 0.514444, RADAR_MS = 45;
const RAD = Math.PI / 180;
// Renfe sends no heading, so a train's arrow points from where it was to where it is now (the observed heading). Until it
// has moved, the relay's hd (bearing to the train's next stop, 95 % within 60 degrees of the real one in Cercanias, measured
// 05-12) gives a provisional heading, replaced as soon as there is real movement. Measured 04-12 on two relay
// snapshots: Cercanias report 0 m or 50 m and more, Larga distancia jitters up to about 50 m, hence 60 m. Renfe refreshes
// positions in bursts (12 snapshots 04-12: steps of 3-8 km between snapshots 21 s apart are real), so only a step over
// 20 km is a bad fix; after 3 min without a snapshot (hidden tab) the old point is dropped.
const TR_MOVE_M = 60, TR_JUMP_M = 20000, TR_GAP_MS = 180000;
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const isNum = (v) => typeof v === 'number' && Number.isFinite(v);
const plural = (n, one, many) => `${grp(n)} ${n === 1 ? one : many}`;
const SRC_RAIL = 'Trenes: Renfe (CC BY 4.0).', SRC_AIR = 'Aviones: adsb.lol (ODbL 1.0), datos de la comunidad ADS-B; sin aviones militares ni matrículas privadas.';

// ---- reference tables copied verbatim from home/home.js
const TRAIN_STATUS = { INCOMING_AT: 'Llegando a la estación', STOPPED_AT: 'Parado en la estación', IN_TRANSIT_TO: 'En camino a la siguiente parada' };
const PL_LEG = [['#6b7280', 'suelo'], ['#e4572e', '< 10.000'], ['#e9b000', '10.000 - 20.000'], ['#3a86ff', '20.000 - 30.000'], ['#7b2cbf', '> 30.000 ft']];
const AIRLINES = { RYR: 'Ryanair', VLG: 'Vueling', IBE: 'Iberia', IBS: 'Iberia Express', AEA: 'Air Europa', ANE: 'Air Nostrum', EZY: 'easyJet', EJU: 'easyJet Europe', EZS: 'easyJet Switzerland', TAP: 'TAP Air Portugal', TVF: 'Transavia France', TRA: 'Transavia', EWG: 'Eurowings', BAW: 'British Airways', DLH: 'Lufthansa', AFR: 'Air France', KLM: 'KLM', SWR: 'Swiss', UAE: 'Emirates', QTR: 'Qatar Airways', THY: 'Turkish Airlines', BEL: 'Brussels Airlines', WZZ: 'Wizz Air', NAX: 'Norwegian', NOZ: 'Norwegian', VOE: 'Volotea', BCS: 'European Air Transport', IBB: 'Binter Canarias', NTR: 'Binter Canarias', AUI: 'Ukraine International', ITY: 'ITA Airways', AZA: 'ITA Airways', SAS: 'SAS', FIN: 'Finnair', AUA: 'Austrian', LOT: 'LOT Polish', TOM: 'TUI Airways', TUI: 'TUI fly', JAF: 'TUI fly Belgium', EXS: 'Jet2', DAL: 'Delta', AAL: 'American Airlines', UAL: 'United', ELY: 'El Al', RAM: 'Royal Air Maroc', DAH: 'Air Algérie', MSR: 'EgyptAir', ETD: 'Etihad', UPS: 'UPS', FDX: 'FedEx', GEC: 'Lufthansa Cargo', PVG: 'Privilege Style', SWT: 'Swiftair', WFL: 'Fly Air Europa', ABR: 'ASL Airlines', LGL: 'Luxair', EIN: 'Aer Lingus', CFE: 'BA CityFlyer', VIR: 'Virgin Atlantic', CLX: 'Cargolux', ENT: 'Enter Air', LDM: 'Laudamotion', BTI: 'airBaltic', TAR: 'Tunisair', ICE: 'Icelandair', HVN: 'Vietnam Airlines', SXS: 'SunExpress', PGT: 'Pegasus', CPA: 'Cathay Pacific' };
// the relay lets any ICAO operator callsign through; business-jet operators are not airline flights
const BIZJET = new Set(['NJE', 'EJM', 'LXJ', 'VJT', 'XAJ', 'TVJ', 'GJT', 'FPG']);
// Canvas colours come from the theme (shell/shell.css: dark by default, light on request): read from the CSS variables now and on every theme change.
// The light values live in directo.css and are the fallbacks here.
const cssVar = (n, fb) => (typeof document === 'undefined' ? '' : getComputedStyle(document.documentElement).getPropertyValue(n).trim()) || fb;
const TH = {};
function readTheme() {
  Object.assign(TH, {
    land: cssVar('--rd-land', '#dde3df'), line: cssVar('--rd-line', 'rgba(255,255,255,.7)'), line2: cssVar('--rd-line-2', '#fff'),
    frame: cssVar('--rd-frame', '#aeb8b4'), label: cssVar('--rd-label', '#6b7773'), ink: cssVar('--ink', '#16211f'), halo: cssVar('--halo', '#fff'),
    dc: DC.map((d, i) => cssVar('--dc' + i, d)), pl: PL_LEG.map((p, i) => cssVar('--pl' + i, p[0])),
  });
}
const PLANE_D = 'M0 -.5C.06 -.5 .09 -.3 .09 -.18L.5 .08L.5 .17L.09 .06L.07 .3L.2 .4L.2 .47L0 .42L-.2 .47L-.2 .4L-.07 .3L-.09 .06L-.5 .17L-.5 .08L-.09 -.18C-.09 -.3 -.06 -.5 0 -.5Z';
const DC = ['#0f766e', '#d9a400', '#d9480f', '#8f1d1d', '#8a8f8c'], DCL = ['a su hora', '1 a 5 min', '5 a 15 min', 'más de 15 min', 'sin dato o dudoso'];
const NETN = { cercanias: 'Cercanías', ld: 'Larga distancia' };
const DUDOSO = 43200; // delays of 12 h or more are read as bad data and kept out of rankings and counts
const COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'];
const compass = (deg) => COMPASS[Math.round((((deg % 360) + 360) % 360) / 45) % 8];
const airlineOf = (cs) => (/^[A-Z]{3}\d/.test(cs) ? AIRLINES[cs.slice(0, 3)] || null : null);
const band = (a) => (a == null ? 0 : a < 10000 ? 1 : a < 20000 ? 2 : a < 30000 ? 3 : 4);
const dcls = (d) => (!isNum(d) || d >= DUDOSO ? 4 : d < 60 ? 0 : d < 300 ? 1 : d < 900 ? 2 : 3);
const delayText = (d) => (!isNum(d) ? 'retraso sin dato' : d >= DUDOSO ? 'retraso dudoso en el dato' : d < 60 ? 'a su hora' : `${grp(Math.round(d / 60))} min de retraso`);
const trainKey = (t) => t.id + '|' + (t.trip || ''); // relay ids repeat across Cercanías núcleos, so glide and selection key on id + trip
const VIEW = [-80, -10, 1090, 940]; // x0, y0, w, h in box units: the 1000 x 919 box plus a margin on the west for planes over the Atlantic
const onView = (x, y) => x >= VIEW[0] && x <= VIEW[0] + VIEW[2] && y >= VIEW[1] && y <= VIEW[1] + VIEW[3];

// ---- geo: lon/lat -> map box
export function makeGeo(simple, projDoc) {
  const p = createProjection(projDoc), f = simple.shapes.from_world;
  const toBox = (lon, lat) => { const [wx, wy] = p.project(lon, lat); return [f.s * wx + f.dx, f.s * wy + f.dy]; };
  return { hidden: p.hidden, toBox };
}

// ---- parsing (pure)
// Heading of a train, Flightradar style: from the point it last moved from (anchor) to the new report. A train that has not
// moved 60 m yet keeps its last observed heading (a stopped train still shows where it was going). With no observed heading
// yet, hdRot (the relay's bearing to the next stop, in box units) is used and marked provisional (it.prov); no hdRot either = a dot.
// The angle is taken in map box units, so it follows the projection.
export function trainHeading(it, prev, t, x, y, up, hdRot) {
  const fresh = (a) => ({ lat: t.lat, lon: t.lon, x, y, at: a });
  it.rot = prev ? prev.rot : 0; it.hasB = !!prev && prev.hasB && !prev.prov; it.prov = false; // a provisional heading is never carried over: hd is read again each time
  const an = prev && prev.an;
  const observe = () => {
    if (!an || !isNum(up) || !isNum(prev.at) || up - prev.at > TR_GAP_MS) { it.an = fresh(up); it.at = up; return; }
    it.at = up; it.an = an;
    if (up <= an.at) return; // same snapshot again
    const m = Math.hypot((t.lon - an.lon) * 111320 * Math.cos(t.lat * RAD), (t.lat - an.lat) * 111320);
    if (m < TR_MOVE_M) return;
    const dx = x - an.x, dy = y - an.y;
    if (m > TR_JUMP_M || !(Math.hypot(dx, dy) > 0)) { it.hasB = false; it.an = fresh(up); return; } // a jump: start again
    it.rot = Math.atan2(dx, -dy); it.hasB = true; it.an = fresh(up);
  };
  observe();
  if (!it.hasB && isNum(hdRot)) { it.rot = hdRot; it.hasB = true; it.prov = true; }
  return it;
}
// Heading in box units of a train whose relay hd (degrees, 0 = north, clockwise) is known: a short projected step from the train,
// checked against the opposite step so a step that crosses into (or out of) the Canarias inset is dropped. Null when unusable.
function hdRotation(geo, t, x, y) {
  if (!isNum(t.hd) || t.hd < 0 || t.hd >= 360) return null;
  const stepM = 3000, br = t.hd * RAD, kx = 111320 * Math.cos(t.lat * RAD);
  const at = (sg) => { const [x1, y1] = geo.toBox(t.lon + sg * stepM * Math.sin(br) / kx, t.lat + sg * stepM * Math.cos(br) / 111320); return [x1 - x, y1 - y]; };
  const [dx, dy] = at(1), [bx, by] = at(-1), dl = Math.hypot(dx, dy), bl = Math.hypot(bx, by);
  return isNum(dx) && isNum(dy) && isNum(bx) && isNum(by) && dl > 0 && Math.abs(dl - bl) <= 0.1 * dl ? Math.atan2(dx, -dy) : null;
}
export function parseTrains(d, geo, prevMap, tp) {
  if (!d || !Array.isArray(d.trains)) throw new Error('bad payload');
  const out = [], map = new Map(), up = Date.parse(d.updated);
  for (const t of d.trains) {
    if (!t || !isNum(t.lat) || !isNum(t.lon) || typeof t.id !== 'string' || geo.hidden(t.lon, t.lat) || map.has(trainKey(t))) continue;
    const [x, y] = geo.toBox(t.lon, t.lat); if (!isNum(x) || !isNum(y)) continue;
    const key = trainKey(t), prev = prevMap.get(key), m = /^([A-Z]{1,2}\d{1,2}[A-Za-z]?)-(\d+)/.exec(t.label || '');
    // glide from where the dot is now
    const it = { k: 't', id: 't:' + key, key, net: t.net, label: t.label, trip: t.trip, delay: t.delay, status: t.status, tx: x, ty: y, tp, x: prev ? prev.x : x, y: prev ? prev.y : y, dc: dcls(t.delay), line: m ? m[1] : null, num: m ? m[2] : (t.label || '').replace(/-PLATF.*$/, '') || t.trip || null, muni: undefined };
    it.x0 = it.x; it.y0 = it.y;
    trainHeading(it, prev, t, x, y, up, hdRotation(geo, t, x, y));
    out.push(it); map.set(key, it);
  }
  const c = d.cancelled;
  return {
    items: out, map, updated: Date.parse(d.updated) || Date.now(), stale: d.stale === true,
    cancelled: c && isNum(c.cercanias) && isNum(c.ld) ? { cercanias: c.cercanias, ld: c.ld, partial: !!c.partial } : null,
    alerts: Array.isArray(d.alerts) ? d.alerts.length : null,
    alertsTotal: isNum(d.alerts_total) ? d.alerts_total : (Array.isArray(d.alerts) ? d.alerts.length : null),
  };
}
export function parsePlanes(d, geo, prevMap, tp, now) {
  if (!d || !Array.isArray(d.flights)) throw new Error('bad payload');
  const out = [], map = new Map(), up = Date.parse(d.updated), age0 = isNum(up) ? Math.max(0, Math.min(PL_MAX_EXTRAP, (now - up) / 1000)) : 0;
  let off = 0;
  for (const f of d.flights) {
    if (!f || typeof f.id !== 'string' || !isNum(f.lat) || !isNum(f.lon) || geo.hidden(f.lon, f.lat) || map.has(f.id) || BIZJET.has(f.id.slice(0, 3))) continue;
    const [x, y] = geo.toBox(f.lon, f.lat); if (!isNum(x) || !isNum(y)) continue;
    if (!onView(x, y)) { off++; continue; }
    const prev = prevMap.get(f.id), gs = isNum(f.gs_kt) ? f.gs_kt : 0;
    let rot = prev ? prev.rot : 0, vx = 0, vy = 0;
    if (isNum(f.track)) { // heading and speed in box units come from a short projected step (any projection rotation is honoured); a step that crosses into the Canarias inset (or out of it) gives a jump, so it is checked against the opposite step and dropped
      const stepM = 3000, br = f.track * RAD, kx = 111320 * Math.cos(f.lat * RAD);
      const at = (sg) => { const [x1, y1] = geo.toBox(f.lon + sg * stepM * Math.sin(br) / kx, f.lat + sg * stepM * Math.cos(br) / 111320); return [x1 - x, y1 - y]; };
      const [dx, dy] = at(1), [bx, by] = at(-1), dl = Math.hypot(dx, dy), bl = Math.hypot(bx, by);
      if (isNum(dx) && isNum(dy) && isNum(bx) && isNum(by) && dl > 0 && Math.abs(dl - bl) <= 0.1 * dl) {
        rot = Math.atan2(dx, -dy);
        if (gs >= 20) { const m = gs * KT / stepM; vx = dx * m; vy = dy * m; }
      }
    }
    if (d.stale === true) { vx = 0; vy = 0; } // stale fixes are drawn where they were reported, not extrapolated
    const el0 = Math.min(PL_MAX_EXTRAP, age0), sx = x + vx * el0, sy = y + vy * el0;
    const it = { k: 'p', id: 'p:' + f.id, cs: f.id, type: f.type, alt: f.alt_ft, gs: f.gs_kt, track: f.track, b: band(f.alt_ft), air: airlineOf(f.id), x: prev ? prev.x : sx, y: prev ? prev.y : sy, x0: prev ? prev.x : sx, y0: prev ? prev.y : sy, tx: x, ty: y, vx, vy, rot, tp, age0 };
    out.push(it); map.set(f.id, it);
  }
  return { items: out, map, off, updated: isNum(up) ? up : now, stale: d.stale === true };
}
export function stepTrain(it, now, still) { // linear glide from the previous dot to the new report over one poll interval
  const u = still ? 1 : Math.max(0, Math.min(1, (now - it.tp) / TRAIN_EVERY));
  it.x = it.x0 + (it.tx - it.x0) * u; it.y = it.y0 + (it.ty - it.y0) * u;
}
export function stepPlane(it, now, still) { // dead reckoning between polls
  const el = still ? it.age0 : Math.min(PL_MAX_EXTRAP, it.age0 + (now - it.tp) / 1000), tx = it.tx + it.vx * el, ty = it.ty + it.vy * el;
  const u = still ? 1 : Math.min(1, (now - it.tp) / 1000), e = u * (2 - u); // ease-out glide of ~1 s onto the corrected track
  it.x = it.x0 + (tx - it.x0) * e; it.y = it.y0 + (ty - it.y0) * e;
}
// ---- counts (pure): null where the relay gave nothing, so the page says "sin datos ahora" and never shows an invented 0
const countBy = (arr, f) => { const m = new Map(); arr.forEach((x) => { const k = f(x); if (k != null) m.set(k, (m.get(k) || 0) + 1); }); return [...m].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0]))); };
export function trainStats(T) {
  if (!T) return null;
  const ok = T.items.filter((t) => t.dc < 4);
  return { n: T.items.length, cercanias: T.items.filter((t) => t.net !== 'ld').length, ld: T.items.filter((t) => t.net === 'ld').length, ok: ok.length, d5: ok.filter((t) => t.dc >= 2).length, dud: T.items.filter((t) => isNum(t.delay) && t.delay >= DUDOSO).length, byDc: DCL.map((_, i) => T.items.filter((t) => t.dc === i).length) };
}
export function planeStats(P) {
  if (!P) return null;
  return { n: P.items.length, off: P.off, byBand: PL_LEG.map((_, i) => P.items.filter((p) => p.b === i).length), types: countBy(P.items, (p) => p.type), noType: P.items.filter((p) => !p.type).length };
}
export function delayedTop(items, n) { const seen = new Set(); return items.filter((t) => t.dc < 4 && t.delay >= 60).sort((a, b) => b.delay - a.delay).filter((t) => { const k = (t.label || t.id || '').split('-').slice(0, 2).join('-'); if (seen.has(k)) return false; seen.add(k); return true; }).slice(0, n); }

// ---- everything below touches the page
const HMS = (ms) => new Date(ms).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit', second: '2-digit', timeZone: 'Europe/Madrid' });
const HM = (ms) => new Date(ms).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Madrid' });
const kv = (k, v) => `<li><span>${esc(k)}</span><b>${esc(v)}</b></li>`;
const row = (name, val, max, color) => `<div class="brow"><span>${name}</span><b>${grp(val)}</b><div class="track"><i style="width:${val ? Math.max(1, (val / max) * 100) : 0}%;background:${color}"></i></div></div>`;
const NODATA = 'sin datos ahora';
const planeSvg = (c) => `<svg viewBox="-.55 -.55 1.1 1.1" aria-hidden="true"><path d="${PLANE_D}" style="fill:${c};stroke:var(--halo)" stroke-width=".06"/></svg>`;
const CHEV = (oy) => `M0 ${oy - 1.2}L.9 ${oy + .8}L0 ${oy + .3}L-.9 ${oy + .8}Z`;
const trainSvg = (n) => `<svg viewBox="-1.1 -2.05 2.2 3.55" aria-hidden="true"><path d="${n === 2 ? CHEV(.55) + CHEV(-.65) : CHEV(0)}" style="fill:var(--ink);stroke:var(--halo)" stroke-width=".18" stroke-linejoin="round"/></svg>`;
const legendTrains = () => `<div class="g"><em>Tren: retraso</em>${DCL.map((n, i) => `<span><i class="c" style="background:var(--dc${i})"></i>${esc(n)}</span>`).join('')}</div><div class="g"><em>Red y sentido</em><span>${trainSvg(1)}Cercanías</span><span>${trainSvg(2)}Larga distancia</span><span><i class="c" style="background:var(--ink)"></i>aún sin sentido</span></div>`;
const legendPlanes = () => `<div class="g"><em>Avión: altitud</em>${PL_LEG.map(([, n], i) => `<span>${planeSvg('var(--pl' + i + ')')}${esc(n)}</span>`).join('')}</div>`;

function init() {
  const $ = (id) => document.getElementById(id);
  const RM = matchMedia('(prefers-reduced-motion: reduce)');
  const S = { t: true, p: true, sel: null, selId: null, s: 1, ox: 0, oy: 0, w: 0, h: 0, dpr: 1, ready: false };
  const T = { data: null, map: new Map(), err: false, loaded: false, timer: 0, busy: false, got: 0 };
  const P = { data: null, map: new Map(), err: false, loaded: false, timer: 0, busy: false, got: 0 };
  let geo = null, SH = null, NAMES = {}, LIMITS = '';
  let CODES = [], PATHS = {}, BBOX = {}, base = null, raf = 0, last = 0;
  const KIN = 11, CANF = [558, 712, 428, 200];
  const INSETS = [{ code: '51001', name: 'Ceuta', box: [186, 806, 120, 96] }, { code: '52001', name: 'Melilla', box: [318, 806, 120, 96] }];
  const host = $('rm'), cv = document.createElement('canvas'), tip = document.createElement('div');
  tip.className = 'tip'; tip.hidden = true; host.append(cv, tip);
  cv.setAttribute('role', 'img'); cv.setAttribute('aria-label', 'Mapa de trenes y aviones en directo en España. Toca uno para ver su ficha.');

  const trains = () => (T.data ? T.data.items : []), planes = () => (P.data ? P.data.items : []);
  const vis = (it) => (it.k === 't' ? S.t : S.p);
  const sx = (x) => x * S.s + S.ox, sy = (y) => y * S.s + S.oy;
  const phone = () => S.w < 520;

  // ---- sprites: one small canvas per colour/shape (trains) and per colour and 10 degrees of heading (planes), blitted per frame
  readTheme();
  const SPR = { dpr: 0, m: new Map() };
  const PLANE = typeof Path2D === 'function' ? new Path2D(PLANE_D) : null;
  function sprite(key, size, paint) {
    if (SPR.dpr !== S.dpr) { SPR.dpr = S.dpr; SPR.m.clear(); }
    let c = SPR.m.get(key); if (c) return c;
    c = document.createElement('canvas'); c.width = c.height = Math.ceil(size * S.dpr); const g = c.getContext('2d');
    g.setTransform(S.dpr, 0, 0, S.dpr, S.dpr * size / 2, S.dpr * size / 2); g.lineJoin = 'round'; paint(g); SPR.m.set(key, c); return c;
  }
  const ANG = 36, angIdx = (rot) => Math.round((((rot % 6.2832) + 6.2832) % 6.2832) / 6.2832 * ANG) % ANG;
  // variant C (chosen 03-12): an arrow along the heading, two for Larga distancia, a dot while the heading is unknown
  const trainSprite = (it, ph) => {
    const hb = !!it.hasB, ai = hb ? angIdx(it.rot) : 0;
    return sprite('t' + it.net + it.dc + ph + (hb ? '_' + ai : '_n'), ph ? 20 : 24, (g) => {
      g.fillStyle = TH.dc[it.dc]; g.strokeStyle = TH.halo; g.lineWidth = 1.1;
      if (!hb) { g.beginPath(); g.arc(0, 0, ph ? 3.6 : 4.4, 0, 7); g.fill(); g.stroke(); return; }
      g.rotate(ai / ANG * 6.2832); const s = ph ? 4.8 : 6;
      const chev = (oy) => { g.beginPath(); g.moveTo(0, oy - s * 1.2); g.lineTo(s * .9, oy + s * .8); g.lineTo(0, oy + s * .3); g.lineTo(-s * .9, oy + s * .8); g.closePath(); g.fill(); g.stroke(); };
      if (it.net === 'ld') { chev(s * .55); chev(-s * .65); } else chev(0);
    });
  };
  const planeSprite = (it, ph) => sprite('p' + it.b + '_' + angIdx(it.rot) + ph, 26, (g) => { const sz = ph ? 11 : 14; g.rotate(angIdx(it.rot) / ANG * 6.2832); g.scale(sz, sz); g.fillStyle = TH.pl[it.b]; g.lineWidth = 0.09; g.strokeStyle = TH.halo; g.fill(PLANE); g.stroke(PLANE); });

  function layout() {
    const r = host.getBoundingClientRect(); S.w = Math.max(1, r.width); S.h = Math.max(1, r.height); S.dpr = Math.min(devicePixelRatio || 1, 2);
    cv.width = Math.round(S.w * S.dpr); cv.height = Math.round(S.h * S.dpr);
    S.s = Math.min(S.w / VIEW[2], S.h / VIEW[3]); S.ox = (S.w - VIEW[2] * S.s) / 2 - VIEW[0] * S.s; S.oy = (S.h - VIEW[3] * S.s) / 2 - VIEW[1] * S.s; base = null;
  }
  function frame(c, x, y, w, h, name) { c.save(); c.setLineDash([5, 4]); c.strokeStyle = TH.frame; c.lineWidth = 1.5; c.beginPath(); c.roundRect(x, y, w, h, 8); c.stroke(); c.restore(); c.fillStyle = TH.label; c.font = '600 13px Geist,"Segoe UI",system-ui,sans-serif'; c.fillText(name, x + 10, y + 18); }
  function paintBase() {
    base = document.createElement('canvas'); base.width = cv.width; base.height = cv.height; const c = base.getContext('2d');
    c.setTransform(S.dpr * S.s, 0, 0, S.dpr * S.s, S.dpr * S.ox, S.dpr * S.oy);
    c.lineWidth = 0.12; c.strokeStyle = TH.line; c.fillStyle = TH.land;
    for (const k of CODES) { c.fill(PATHS[k]); c.stroke(PATHS[k]); }
    frame(c, ...CANF, 'Canarias');
    INSETS.forEach((ins) => { if (!ins.bb) return; frame(c, ...ins.box, ins.name); c.save(); c.translate(ins.t.tx, ins.t.ty); c.scale(KIN, KIN); c.fillStyle = TH.land; c.fill(PATHS[ins.code]); c.lineWidth = 0.1; c.strokeStyle = TH.line2; c.stroke(PATHS[ins.code]); c.restore(); });
  }
  // Ceuta and Melilla are drawn again, enlarged, in their own frames: items inside their real outline are shown in both places
  const posOf = (it) => { const r = [[sx(it.x), sy(it.y)]]; for (const ins of INSETS) { const b = ins.bb; if (b && it.x >= b[0] - 6 && it.x <= b[2] + 6 && it.y >= b[1] - 6 && it.y <= b[3] + 6) r.push([sx(ins.t.tx + KIN * it.x), sy(ins.t.ty + KIN * it.y)]); } return r; };
  function draw() {
    if (!S.w) layout(); if (!base) paintBase();
    const c = cv.getContext('2d'), ph = phone(), now = performance.now(), still = RM.matches;
    c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, cv.width, cv.height); c.drawImage(base, 0, 0);
    const blit = (sp, x, y) => { const h = sp.width / 2; c.drawImage(sp, Math.round(x * S.dpr - h), Math.round(y * S.dpr - h)); };
    if (S.t) for (const it of trains()) { stepTrain(it, now, still); const sp = trainSprite(it, ph); for (const [x, y] of posOf(it)) blit(sp, x, y); }
    if (S.p) for (const it of planes()) { stepPlane(it, now, still); const sp = planeSprite(it, ph); for (const [x, y] of posOf(it)) blit(sp, x, y); }
    c.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    if (S.sel && vis(S.sel)) { const [x, y] = posOf(S.sel)[0]; c.strokeStyle = TH.ink; c.lineWidth = 2; c.beginPath(); c.arc(x, y, S.sel.k === 'p' || S.sel.hasB ? 13 : 9, 0, 7); c.stroke(); c.strokeStyle = TH.halo; c.lineWidth = 1; c.beginPath(); c.arc(x, y, S.sel.k === 'p' || S.sel.hasB ? 15 : 11, 0, 7); c.stroke(); }
  }
  // one animation loop (about 20 fps), stopped while the tab is hidden
  function loop(ts) {
    raf = 0; if (document.hidden) return;
    if (ts - last >= RADAR_MS) { last = ts; draw(); }
    raf = requestAnimationFrame(loop);
  }
  const kick = () => { if (!raf && !document.hidden && S.ready) raf = requestAnimationFrame(loop); };

  function hit(px, py) {
    const lim = phone() ? 14 : 11; let best = null, bd = lim * lim;
    const scan = (arr) => { for (const it of arr) { for (const [x, y] of posOf(it)) { const d = (x - px) ** 2 + (y - py) ** 2; if (d < bd || (d === bd && it.k === 'p')) { bd = d; best = it; } } } };
    if (S.t) scan(trains()); if (S.p) scan(planes());
    return best;
  }
  const loc = (e) => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const tipHTML = (it) => (it.k === 'p' ? `<b>${esc(it.cs + (it.air ? ' · ' + it.air : ''))}</b><span>${it.alt == null ? 'En tierra' : grp(it.alt * 0.3048) + ' m'}${isNum(it.gs) ? ' · ' + grp(it.gs * 1.852) + ' km/h' : ''}</span>` : `<b>${esc(NETN[it.net] + (it.label ? ' ' + it.label : ''))}</b><span>${esc(delayText(it.delay))}</span>`);
  cv.addEventListener('mousemove', (e) => { const [x, y] = loc(e), it = hit(x, y); if (!it) { tip.hidden = true; return; } tip.innerHTML = tipHTML(it); tip.hidden = false; tip.style.left = Math.max(0, Math.min(x + 14, S.w - 200)) + 'px'; tip.style.top = y + 14 + 'px'; });
  cv.addEventListener('mouseleave', () => (tip.hidden = true));
  cv.addEventListener('click', (e) => select(hit(...loc(e))));

  // ---- municipality of a train (term of the municipal outline it is in), looked up when its card opens
  const SCR = document.createElement('canvas').getContext('2d');
  const muniAt = (x, y) => { for (const c of CODES) { const b = BBOX[c]; if (x >= b[0] && x <= b[2] && y >= b[1] && y <= b[3] && SCR.isPointInPath(PATHS[c], x, y)) return c; } return null; };

  // ---- card
  const trainTitle = (t) => esc(NETN[t.net] + ' ' + (t.line || '') + ' ' + (t.num || '')).replace(/\s+/g, ' ').trim();
  function itemCard(it) {
    if (it.k === 'p') {
      const hd = isNum(it.track) ? `${grp(it.track)}° ${compass(it.track)}` : 'sin dato';
      return `<span class="tag">Avión</span><div class="name">${esc(it.cs)}</div><div class="meta">${esc(it.air || 'Aerolínea sin identificar')}</div><div class="m-lab">Altitud</div><div class="m-val">${it.alt == null ? 'En tierra' : grp(it.alt * 0.3048) + ' m<small>' + grp(it.alt) + ' ft</small>'}</div><ul class="kv">${kv('Aeronave', it.type || 'sin dato')}${kv('Velocidad', isNum(it.gs) ? grp(it.gs * 1.852) + ' km/h' : 'sin dato')}${kv('Rumbo', hd)}</ul><p class="cap" style="margin:12px 0 0">Fuente: adsb.lol (ODbL 1.0). Posición del dato de las ${HM(P.data.updated)}; el avión se mueve en el mapa entre actualizaciones.</p>`;
    }
    if (it.muni === undefined) { const c = muniAt(it.tx, it.ty); it.muni = c ? NAMES[c] || null : null; }
    return `<span class="tag">Tren</span><div class="name">${esc(NETN[it.net])}</div><div class="meta">${esc(it.line ? 'Línea ' + it.line : 'Tren de Renfe')}</div><div class="m-lab">Retraso</div><div class="m-val">${!isNum(it.delay) || it.delay >= DUDOSO ? 'Sin dato fiable' : it.delay < 60 ? 'A su hora' : grp(Math.round(it.delay / 60)) + ' min'}</div><ul class="kv">${kv('Tren', it.num || 'sin dato')}${it.line && it.trip ? kv('Viaje', it.trip) : ''}${kv('Estado', TRAIN_STATUS[it.status] || 'sin dato')}${kv('Término municipal', it.muni || 'sin dato')}</ul><p class="cap" style="margin:12px 0 0">Fuente: Renfe (CC BY 4.0). Posición de las ${HM(T.data.updated)}, cada 30 s.</p>`;
  }
  function idle() {
    const top = T.data ? delayedTop(T.data.items, 5) : [];
    const list = !T.data ? `<p class="cap">${T.loaded || T.err ? 'Los trenes no llegan ahora.' : 'Cargando los trenes…'}</p>`
      : top.length ? '<ul class="toplist">' + top.map((t, i) => `<li><button class="dl" data-id="${esc(t.id)}"><span class="rk">${i + 1}</span><span class="nm">${trainTitle(t)}<small>${esc(muniOf(t) || 'término municipal sin dato')}</small></span><b>${grp(Math.round(t.delay / 60))} min</b></button></li>`).join('') + '</ul><p class="cap" style="margin-top:10px">Los trenes con 12 h o más de retraso en el dato no entran en esta lista.</p>'
        : '<p class="cap">Ningún tren trae un retraso de 1 min o más ahora.</p>';
    return `<span class="tag">Ahora mismo</span><div class="name">España</div><div class="meta">Toca un avión o un tren del mapa</div><div class="m-lab">Trenes con más retraso</div>${list}`;
  }
  const muniOf = (t) => { if (t.muni === undefined) { const c = muniAt(t.tx, t.ty); t.muni = c ? NAMES[c] || null : null; } return t.muni; };
  const cardEl = $('card');
  function renderCard() {
    if (S.sel && !vis(S.sel)) S.sel = null;
    cardEl.innerHTML = S.sel ? itemCard(S.sel) + '<button class="btn2 xbtn" id="clr">Quitar la selección</button>' : idle();
  }
  function select(it) {
    S.sel = it || null; S.selId = it ? it.id : null;
    try { history.replaceState(null, '', it ? '#sel=' + encodeURIComponent(it.id) : location.pathname + location.search); } catch (_) { /* file or sandboxed */ }
    renderCard(); draw();
  }
  cardEl.addEventListener('click', (e) => {
    if (e.target.id === 'clr') { select(null); return; }
    const b = e.target.closest('[data-id]'); if (b) select(trains().find((t) => t.id === b.dataset.id) || null);
  });
  // after each poll the selected item is looked up again by id; if it is gone from the data, the selection goes
  const clearHash = () => { try { if (location.hash) history.replaceState(null, '', location.pathname + location.search); } catch (_) { /* file or sandboxed */ } };
  function resync() {
    if (S.selId) { const it = S.selId.startsWith('t:') ? (T.data && T.data.map.get(S.selId.slice(2))) : (P.data && P.data.map.get(S.selId.slice(2))); S.sel = it || null; if (!it && (S.selId.startsWith('t:') ? T.loaded : P.loaded)) { S.selId = null; clearHash(); } }
  }

  // ---- text on the page
  const planeMin = () => Math.max(1, Math.round((Date.now() - P.data.updated) / 60000));
  const planeOld = () => !!(P.data && (P.data.stale || Date.now() - P.data.updated > 180000));
  const planeAge = () => `hace ${grp(planeMin())} min`;
  const planeLabel = () => (planeOld() ? 'Aviones ' + planeAge() : 'Aviones ahora');
  const setKpis = () => {
    const ts = trainStats(T.data), ps = planeStats(P.data), c = T.data && T.data.cancelled;
    const loadT = !T.loaded && !T.err, loadP = !P.loaded && !P.err;
    const item = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
    const tv = (v) => (ts ? grp(v) : '<small>' + (loadT ? 'cargando…' : NODATA) + '</small>');
    $('kpis').innerHTML =
      item('Trenes ahora', tv(ts ? ts.n : 0), ts ? `${grp(ts.cercanias)} Cercanías y ${grp(ts.ld)} Larga distancia` : '') +
      item('Trenes cancelados', c ? (c.partial ? '<small>no se sabe: falta una red</small>' : grp(c.cercanias + c.ld)) : '<small>' + (loadT ? 'cargando…' : NODATA) + '</small>', c ? (c.partial ? '' : `${grp(c.cercanias)} Cercanías y ${grp(c.ld)} Larga distancia`) : '') +
      item('Avisos de Renfe', T.data && T.data.alertsTotal != null ? grp(T.data.alertsTotal) : '<small>' + (loadT ? 'cargando…' : NODATA) + '</small>', T.data && T.data.alertsTotal != null ? 'activos ahora' : '') +
      item(planeLabel(), ps ? grp(ps.n) : '<small>' + (loadP ? 'cargando…' : NODATA) + '</small>', ps ? (planeOld() ? 'dato de las ' + HM(P.data.updated) : '') : '') +
      item('Trenes con 5 min o más', ts ? grp(ts.d5) : '<small>' + (loadT ? 'cargando…' : NODATA) + '</small>', ts ? `de ${grp(ts.ok)} con retraso fiable` : '');
    $('chip-t').textContent = 'Trenes' + (ts ? ` (${grp(ts.n)})` : ''); $('chip-p').textContent = 'Aviones' + (ps ? ` (${grp(ps.n)}${planeOld() ? ' · ' + planeAge() : ''})` : '');
  };
  const setStatus = () => {
    const el = $('status'), warn = [], parts = [];
    if (T.err) warn.push('No llegan los datos de trenes ahora; se vuelve a intentar cada 30 s.');
    if (P.err) warn.push('No llegan los datos de aviones ahora; se vuelve a intentar cada minuto.');
    if (T.data) parts.push(`trenes de las ${HMS(T.data.updated)}` + (T.data.stale ? ' (dato atrasado)' : ''));
    if (P.data) parts.push(`aviones de las ${HM(P.data.updated)}` + (planeOld() ? ` (${planeAge()}; el relé los refresca cada 6 min si todo va bien)` : ''));
    el.textContent = parts.length ? `Actualizado a las: ${parts.join(', ')}; trenes cada 30 s, aviones cada minuto.` : (warn.length ? 'Sin datos todavía.' : 'Cargando datos en directo…');
    const w = $('warn'); w.hidden = !warn.length; w.textContent = warn.join(' ');
  };
  const setCifras = () => {
    const ps = planeStats(P.data), ts = trainStats(T.data), none = `<p class="cap">${NODATA[0].toUpperCase() + NODATA.slice(1)}.</p>`;
    $('c-alt').innerHTML = ps ? (() => { const m = Math.max(1, ...ps.byBand); return `<p class="cap">Los ${grp(ps.n)} aviones del mapa, por tramos de altitud en pies.</p>` + ps.byBand.map((n, i) => row(`<i class="sw" style="background:var(--pl${i})"></i>${esc(PL_LEG[i][1])}`, n, m, 'var(--pl' + i + ')')).join(''); })() : none;
    $('c-del').innerHTML = ts ? (() => { const m = Math.max(1, ...ts.byDc); return `<p class="cap">Cada tren según el retraso que trae el dato. ${ts.dud ? plural(ts.dud, 'tren', 'trenes') + ' con 12 h o más de retraso se toman como dato dudoso.' : ''}</p>` + ts.byDc.map((n, i) => row(`<i class="sw" style="background:var(--dc${i})"></i>${esc(DCL[i])}`, n, m, 'var(--dc' + i + ')')).join(''); })() : none;
    $('c-typ').innerHTML = ps ? (() => { const top = ps.types.slice(0, 6), m = top.length ? top[0][1] : 1; return `<p class="cap">Tipo que declara cada avión; ${grp(ps.noType)} no lo traen.</p>` + top.map(([n, c]) => row(esc(n), c, m, '#3a86ff')).join(''); })() : none;
    $('omit-off').innerHTML = ps && ps.off ? `<b>Aviones fuera del mapa.</b> ${plural(ps.off, 'avión', 'aviones')} del dato quedan fuera del encuadre.` : '<b>Aviones fuera del mapa.</b> Los que quedan fuera del encuadre no se cuentan.';
    $('omit-dud').innerHTML = `<b>Retrasos de 12 h o más.</b> Se toman como dato dudoso: se pintan en gris y no entran en los recuentos de retraso.${ts && ts.dud ? ' Ahora hay ' + plural(ts.dud, 'tren', 'trenes') + '.' : ''}`;
  };
  const lg = () => ($('leg').innerHTML = (S.t ? legendTrains() : '') + (S.p ? legendPlanes() : ''));
  const refresh = () => { resync(); setKpis(); setStatus(); setCifras(); renderCard(); draw(); kick(); };

  // ---- polling
  const fixture = (k) => { try { return localStorage.getItem(k); } catch (_) { return null; } }; // test hook: localStorage.trainsFixture / flightsFixture = '<JSON of the relay response>' replaces the fetch
  async function getRelay(path, fxKey, ctl) {
    const fx = fixture(fxKey); if (fx) return JSON.parse(fx);
    const r = await fetch(`${liveUrl()}/${path}`, { signal: ctl.signal, cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return r.json();
  }
  async function pollTrains() {
    T.timer = 0; if (document.hidden || T.busy || !geo) return;
    T.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 15000);
    try { const d = await getRelay('trains', 'trainsFixture', ctl); T.data = parseTrains(d, geo, T.map, performance.now()); T.map = T.data.map; T.err = false; T.got = Date.now(); }
    catch (_) { T.data = null; T.map = new Map(); T.err = true; }
    finally { clearTimeout(kill); T.busy = false; T.loaded = true; }
    refresh(); if (!document.hidden && !T.timer) T.timer = setTimeout(pollTrains, TRAIN_EVERY);
  }
  async function pollPlanes() {
    P.timer = 0; if (document.hidden || P.busy || !geo) return;
    P.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 15000);
    try { const d = await getRelay('flights', 'flightsFixture', ctl); P.data = parsePlanes(d, geo, P.map, performance.now(), Date.now()); P.map = P.data.map; P.err = false; P.got = Date.now(); }
    catch (_) { P.data = null; P.map = new Map(); P.err = true; }
    finally { clearTimeout(kill); P.busy = false; P.loaded = true; }
    refresh(); if (!document.hidden && !P.timer) P.timer = setTimeout(pollPlanes, PLANE_EVERY);
  }
  document.addEventListener('visibilitychange', () => {
    clearTimeout(T.timer); clearTimeout(P.timer); T.timer = P.timer = 0;
    if (document.hidden) { if (raf) cancelAnimationFrame(raf); raf = 0; return; }
    pollTrains(); pollPlanes(); kick();
  });

  $('chips').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; const on = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', String(on)); S[b.dataset.l] = on; if (S.sel && !vis(S.sel)) { S.sel = null; S.selId = null; clearHash(); } lg(); renderCard(); draw(); });
  // the theme button of the sidebar (shell/shell.js): repaint the cached base layer, the sprites and the loop frame
  addEventListener('themechange', () => { readTheme(); base = null; SPR.m.clear(); if (S.ready) draw(); });
  new ResizeObserver(() => { if (!S.ready) return; layout(); draw(); }).observe(host);

  // ---- boot: municipal shapes and projection, then both polls
  const getJSON = async (u) => { const r = await fetch(u); if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); };
  Promise.all([getJSON(dataURL('../data/simple.json')), getJSON(dataURL('../data/projection.json'))]).then(([sd, pd]) => {
    SH = sd.shapes; geo = makeGeo(sd, pd);
    sd.munis.rows.forEach((r) => (NAMES[r[0]] = r[1]));
    LIMITS = ((sd.meta && sd.meta.sources || '').match(/Límites municipales:[^.]*\./) || [''])[0];
    CODES = Object.keys(SH.munis);
    CODES.forEach((c) => { const d = SH.munis[c]; PATHS[c] = new Path2D(d); const n = d.match(/-?\d+(?:\.\d+)?/g) || [], xs = [], ys = []; n.forEach((v, j) => (j % 2 ? ys : xs).push(+v)); BBOX[c] = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; });
    INSETS.forEach((ins) => { if (!BBOX[ins.code]) return; const [x0, y0, x1, y1] = BBOX[ins.code], [bx, by, bw, bh] = ins.box; ins.bb = [x0, y0, x1, y1]; ins.t = { tx: bx + bw / 2 - ((x0 + x1) / 2) * KIN, ty: by + 10 + (bh - 10) / 2 - ((y0 + y1) / 2) * KIN }; });
    $('mapcap').textContent = LIMITS;
    $('lim').textContent = LIMITS;
    S.ready = true; layout(); lg(); refresh();
    const m = /^#sel=(.+)$/.exec(location.hash); if (m) { try { S.selId = decodeURIComponent(m[1]); } catch (_) { S.selId = null; } }
    pollTrains(); pollPlanes();
  }).catch(() => { T.err = P.err = true; T.loaded = P.loaded = true; $('warn').hidden = false; $('warn').textContent = 'No se pudo cargar el mapa base. Prueba de nuevo en un rato.'; setKpis(); renderCard(); });
  setKpis(); renderCard(); lg();
}

if (typeof document !== 'undefined' && document.getElementById('rm')) init();

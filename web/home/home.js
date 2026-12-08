// Front page: full-screen map of real municipal boundaries (canvas), side panel, data chips and optional point and live layers.
import { loadProjection } from '../js/geo/projection.js';
import { liveUrl } from '../js/ext/live/config.js';
import { MESES, monthLabel, trEur, dvDate, nuclearHTML as nuclearH, hospHTML as hospH, pmpHTML as pmpH, dvHTML as dvH, cpHTML as cpH, muniElecHTML as muniElecH } from './facts.js?v=2'; // the fact blocks are shared with the full page (simple.js), which keeps its emojis; the map draws them without (diseno-spec: no emojis in the map UI)
const noEmo = (h) => h.replace(/(<p[^>]*>)(?:\p{Extended_Pictographic}\uFE0F?\s*)/gu, '$1');
const nuclearHTML = (...a) => noEmo(nuclearH(...a)), hospHTML = (...a) => noEmo(hospH(...a)), pmpHTML = (...a) => noEmo(pmpH(...a)), dvHTML = (...a) => noEmo(dvH(...a)), cpHTML = (...a) => noEmo(cpH(...a)), muniElecHTML = (...a) => noEmo(muniElecH(...a));

// data files carry the data version of the page (home.js?v=N&d=D -> data/x.json?v=D; home and simple share D so the cache is shared), so a cached older file never meets newer code
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };

const NF0 = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0, useGrouping: 'always' });
const NF3 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 3, maximumFractionDigits: 3 });
const NF1 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1, useGrouping: 'always' });
const NA = 'sin dato';
const NOUN = { income: 'renta', age_mean: 'edad media', growth: 'crecimiento', density: 'densidad', elderly: 'mayores de 65', foreign: 'población extranjera', household: 'personas por hogar', poverty: 'población bajo el umbral de pobreza', higher_education: 'estudios superiores', non_primary: 'viviendas no principales', tourist: 'viviendas turísticas', born_abroad: 'nacidos en el extranjero', immigration: 'llegadas desde el extranjero', crime_rate: 'infracciones penales', unemployment: 'paro registrado', turnout_2023: 'participación en las municipales de 2023', rent_change: 'subida del alquiler desde 2015', single_households: 'hogares de una sola persona', under18: 'menores de 18 años', interior_balance: 'saldo migratorio con el resto de España', census_unemployment: 'tasa de paro del Censo (no es el paro registrado)', gini: 'desigualdad de la renta (índice de Gini)', pensions_income: 'ingresos que vienen de pensiones', companies: 'empresas', mayor_pay: 'sueldo del alcalde' };
const SHORT = { income: 'Renta', age_mean: 'Edad', growth: 'Crecimiento', density: 'Densidad', tourist: 'Viviendas turísticas', foreign: 'Extranjeros', elderly: 'Mayores de 65', household: 'Tamaño del hogar', poverty: 'Pobreza', higher_education: 'Estudios superiores', non_primary: 'Viv. no principales', born_abroad: 'Nacidos fuera', immigration: 'Llegadas', crime_rate: 'Infracciones', unemployment: 'Paro registrado', turnout_2023: 'Participación 2023', rent_change: 'Alquiler', single_households: 'Hogares de 1 persona', under18: 'Menores de 18', interior_balance: 'Saldo interior', census_unemployment: 'Paro del Censo', gini: 'Desigualdad (Gini)', pensions_income: 'Pensiones', companies: 'Empresas', mayor_pay: 'Sueldo del alcalde' };
const MAIN = ['income', 'age_mean', 'growth', 'density', 'tourist', 'foreign'];
const PHRASE = {
  income: ['Más renta que', 'Menos renta que'], age_mean: ['Población más envejecida que', 'Población más joven que'], growth: ['Crece más que', 'Crece menos que'],
  density: ['Más densidad que', 'Menos densidad que'], elderly: ['Más personas de 65 años o más que', 'Menos personas de 65 años o más que'],
  foreign: ['Más población extranjera que', 'Menos población extranjera que'], household: ['Hogares más grandes que', 'Hogares más pequeños que'],
  poverty: ['Más población bajo el umbral de pobreza que', 'Menos población bajo el umbral de pobreza que'], higher_education: ['Más población con estudios superiores que', 'Menos población con estudios superiores que'],
  unemployment: ['Más paro registrado que', 'Menos paro registrado que'],
  turnout_2023: ['Más participación que', 'Menos participación que'],
  rent_change: ['Más subida del alquiler que', 'Menos subida del alquiler que'],
  single_households: ['Más hogares de una sola persona que', 'Menos hogares de una sola persona que'],
  under18: ['Más menores de 18 años que', 'Menos menores de 18 años que'],
  interior_balance: ['Gana más habitantes del resto de España que', 'Gana menos habitantes del resto de España que'],
  census_unemployment: ['Más paro (Censo) que', 'Menos paro (Censo) que'],
  gini: ['Más desigualdad de renta que', 'Menos desigualdad de renta que'],
  pensions_income: ['Más ingresos por pensiones que', 'Menos ingresos por pensiones que'],
  companies: ['Más empresas por habitante que', 'Menos empresas por habitante que'],
  mayor_pay: ['Su alcalde cobra más que en', 'Su alcalde cobra menos que en'] };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const norm = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const isNum = (v) => v != null && !Number.isNaN(v);
const $ = (id) => document.getElementById(id);
const css = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
// Colours the canvas needs from the theme: read from the CSS variables (html[data-theme]) when the theme is set, and again on every change.
const TH = {};
function readTheme() {
  const o = { seq: [1, 2, 3, 4, 5].map((n) => css('--seq-' + n, '#888')), nodata: css('--nodata', '#d6d2c8') };
  Object.assign(TH, { halo: css('--halo', '#fff'), surface: css('--surface', '#fff'), edge: css('--edge', 'rgba(255,255,255,.75)'), veil: css('--veil', 'rgba(255,255,255,.5)'), veil2: css('--veil-2', 'rgba(238,241,237,.78)'),
    hatchBg: css('--hatch-bg', '#ece9e1'), hatchLine: css('--hatch-line', '#bdb8ac'), cvLine: css('--cv-line', 'rgba(22,33,31,.82)'), cvLine2: css('--cv-line-2', 'rgba(22,33,31,.62)'),
    ink: css('--ink', '#16211f'), land: css('--land', '#e8e4d8'), train: css('--train', '#0f766e'), trainLate: css('--train-late', '#d98a0b'), quake: [css('--quake-1', '#ff6a3d'), css('--quake-2', '#e8a13a'), css('--quake-3', '#a99a82')], trEdge: css('--tr-edge', '#fff'), gdEdge: css('--gd-edge', '#16211f') }, o);
}
readTheme();

let D, ROWS, PROJ_P = null, N, COL = {}, IND = [], IND_BY = {}, PROV = {}, CODES = [], IDX = {}, CENT, SW, SH, YEARS, LAST;
function fmt(v, key) {
  if (!isNum(v)) return NA;
  const f = IND_BY[key].format; let s;
  if (f === 'eur') s = NF0.format(v) + ' €'; else if (f === 'years') s = NF1.format(v) + ' años';
  else if (f === 'pct') s = NF1.format(v) + ' %'; else if (f === 'int') s = NF0.format(v); else s = NF1.format(v);
  if ((key === 'growth' || key === 'interior_balance') && v > 0) s = '+' + s;
  if (key === 'density') s += ' hab./km²';
  if (key === 'household') s += ' personas';
  return s;
}
function fmtS(v, key) { // compact, for the legend
  if (!isNum(v)) return NA; const f = IND_BY[key].format;
  if (f === 'eur') return NF0.format(v) + ' €'; if (key === 'density' || f === 'int') return NF0.format(v);
  if (f === 'pct') return (key === 'growth' && v > 0 ? '+' : '') + NF1.format(v) + ' %'; return (key === 'interior_balance' && v > 0 ? '+' : '') + NF1.format(v);
}
const cache = {};
// Income, age, over-65, household size and density can be shown for any year 2015-2024 (series); density adds a last stop,
// the 2026 census (its snapshot). Income comes with simple.json; the other four from simple_series.json, loaded the first time one is active.
const S2 = { data: null, p: null, keys: ['age_mean', 'elderly', 'household', 'density'] };
const hasSeries = (key) => key === 'income' || S2.keys.includes(key);
const seriesReady = (key) => key === 'income' || !!S2.data;
const snapIdx = (key) => (key === 'density' ? LAST + 1 : LAST); // slider stop that shows the snapshot
const yearOn = (key) => key === st.key && hasSeries(key) && seriesReady(key) && st.yi < snapIdx(key);
const CENSUS = 2026;
const yearLabel = (yi) => (yi > LAST ? CENSUS + ' (Censo)' : String(YEARS[yi]));
function seriesOf(code, key) { // array per year, or null
  if (key === 'income') return D.series.munis[code] || null;
  const m = S2.data && S2.data.munis[code]; return m ? m[S2.data.keys.indexOf(key)] || null : null;
}
const seriesNation = (key) => (key === 'income' ? D.series.nation : S2.data ? S2.data.indicators[key].nation : null);
function loadSeries2() {
  if (S2.data) return Promise.resolve(S2.data);
  if (!S2.p) S2.p = fetch(dataURL('../data/simple_series.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => (S2.data = d)).catch((e) => { S2.p = null; throw e; });
  return S2.p;
}
function val(i, key) {
  if (yearOn(key)) { const s = seriesOf(CODES[i], key); const v = s ? s[st.yi] : null; return isNum(v) ? v : null; }
  return ROWS[i][COL[key]];
}
function values(key) {
  const ck = 'v' + key + (yearOn(key) ? st.yi : '');
  if (cache[ck]) return cache[ck];
  const a = new Float64Array(N);
  for (let i = 0; i < N; i++) { const v = val(i, key); a[i] = v == null ? NaN : v; }
  return (cache[ck] = a);
}
const sortedVals = (key) => { const ck = 's' + key + (yearOn(key) ? st.yi : ''); return cache[ck] || (cache[ck] = Float64Array.from(values(key).filter((v) => !Number.isNaN(v))).sort()); };
// Breaks come from the latest snapshot and stay fixed while the year changes, so colours are comparable across years.
// Only indicators whose minimum is a real "none" (not a rounded-to-zero value) get the frequent-minimum class.
const MINCLASS = new Set(['mayor_pay']);
function breaks(key) {
  if (cache['b' + key]) return cache['b' + key];
  const c = COL[key], s = Float64Array.from(ROWS.map((r) => r[c]).filter(isNum)).sort(), n = s.length;
  // A frequent minimum (e.g. 2,291 mayors at 0 EUR) gets its own class: b.min is that value, the rest is split in quartiles.
  if (MINCLASS.has(key) && n && s[Math.floor(0.2 * n)] === s[0] && s[n - 1] > s[0]) {
    const pos = s.filter((v) => v > s[0]), m = pos.length, b = [pos[0], pos[Math.floor(0.25 * m)], pos[Math.floor(0.5 * m)], pos[Math.floor(0.75 * m)]];
    b.min = s[0]; return (cache['b' + key] = b);
  }
  return (cache['b' + key] = [0.2, 0.4, 0.6, 0.8].map((p) => s[Math.floor(p * n)]));
}
function nationOf(key) {
  if (yearOn(key)) { const v = seriesNation(key)[st.yi]; return { value: isNum(v) ? v : null, q: null }; }
  return D.nation[key] || { value: null, q: null };
}
function quantiles(key) {
  const n = nationOf(key); if (n.q) return n.q;
  const s = sortedVals(key), at = (p) => s[Math.min(s.length - 1, Math.floor(p * s.length))];
  return [0.025, 0.25, 0.5, 0.75, 0.975].map(at);
}
function lessCount(s, v) { let lo = 0, hi = s.length; while (lo < hi) { const m = (lo + hi) >> 1; if (s[m] < v) lo = m + 1; else hi = m; } return lo; }
function coverage(key) {
  if (cache['c' + key] == null) { let a = 0, all = 0; for (const r of ROWS) { const p = r[COL.population] || 0; all += p; if (isNum(r[COL[key]])) a += p; } cache['c' + key] = all ? a / all : 1; }
  return cache['c' + key];
}
const partial = (key) => coverage(key) < 0.9;
const isPartial = partial;
const nWithData = (key) => ROWS.reduce((n, r) => n + (isNum(r[COL[key]]) ? 1 : 0), 0);
const isMedian = (key) => !!(IND_BY[key] && IND_BY[key].aggregate === 'median');
const natWord = (key) => (isMedian(key) ? 'mediana de los municipios con dato' : isPartial(key) ? `media de los ${NF0.format(nWithData(key))} municipios con dato` : 'media de España');
const NatWord = (key) => { const w = natWord(key); return w[0].toUpperCase() + w.slice(1); };
const unitTail = (key) => { const i = IND_BY[key]; return i && i.format === 'dec1' && key !== 'household' && i.unit ? ' ' + i.unit : ''; };
function sentenceFor(key, v) {
  if (!isNum(v)) return 'No hay dato para comparar este municipio.';
  const s = sortedVals(key), t = Math.round((10 * lessCount(s, v)) / s.length);
  const noun = NOUN[key]; const ph = PHRASE[key] || ['Más ' + noun + ' que', 'Menos ' + noun + ' que'];
  const tail = s.length / N < 0.9 ? ` entre los ${NF0.format(s.length)} municipios con dato` : '';
  if (t >= 5) return `${ph[0]} ${t >= 10 ? 'casi todos los municipios' : t + ' de cada 10 municipios'}${tail}.`;
  return `${ph[1]} ${t <= 0 ? 'casi todos los municipios' : 10 - t + ' de cada 10 municipios'}${tail}.`;
}
function stripHTML(key, v) {
  if (!isNum(v)) return `<div class="strip strip-na"><span>${NA}</span></div>`;
  const q = quantiles(key), s = sortedVals(key);
  const T = key === 'density' ? (x) => Math.log10(Math.max(x, 0) + 1) : (x) => x;
  const lo = Math.min(T(s[Math.floor(s.length * 0.01)]), T(q[0])), hi = Math.max(T(s[Math.floor(s.length * 0.99)]), T(q[4]));
  const pos = (x) => Math.max(0, Math.min(100, ((T(x) - lo) / (hi - lo)) * 100));
  return `<div class="strip" role="img" aria-label="${esc(sentenceFor(key, v))}"><span class="b95" style="left:${pos(q[0])}%;width:${pos(q[4]) - pos(q[0])}%"></span><span class="b50" style="left:${pos(q[1])}%;width:${pos(q[3]) - pos(q[1])}%"></span><span class="med" style="left:${pos(q[2])}%"></span><span class="dot" style="left:${pos(v)}%"></span></div>`;
}

const st = { key: 'income', sel: null, cmp: null, pick: false, yi: 0, layers: { airports: false, ports: false, heritage: false, trains: false, planes: false, weather: false, energy: false, nuclear: false, hospitals: false, fuel: false, chargers: false, stations: false, radars: false, bano: false, edar: false, quakes: false, gdacs: false, fires: false, aire: false, traffic: false } };
const LAYER_KEYS = ['airports', 'ports', 'heritage', 'trains', 'planes', 'weather', 'energy', 'nuclear', 'hospitals', 'fuel', 'chargers', 'stations', 'radars', 'bano', 'edar', 'quakes', 'gdacs', 'fires', 'aire', 'traffic'];
const PT_KEYS = ['airports', 'ports', 'heritage', 'energy', 'nuclear', 'hospitals']; // layers drawn as point markers
const GROUP_KEYS = ['airports', 'ports', 'heritage', 'energy:nuclear', 'energy:hydro', 'energy:gas', 'nuclear', 'hospitals']; // one group family per point kind; energy is split per plant type so a group never mixes types
const LAYER_DEF = { airports: ['✈️', 'Aeropuertos', '✈︎'], ports: ['⚓', 'Puertos', '⚓︎'], heritage: ['🏛️', 'Patrimonio Mundial', '🏛︎'], trains: ['🚆', 'Trenes en directo', ''], planes: ['✈️', 'Aviones en directo', ''], weather: ['⛅', 'Tiempo hoy (AEMET)', ''], energy: ['⚡', 'Centrales eléctricas', ''], nuclear: ['☢️', 'Centrales nucleares', ''], hospitals: ['🏥', 'Hospitales', ''], fuel: ['⛽', 'Gasolineras: precio hoy', ''], chargers: ['🔌', 'Puntos de recarga eléctrica', ''], stations: ['🚉', 'Estaciones de tren', ''], radars: ['📸', 'Radares de la DGT', ''], bano: ['🏖️', 'Zonas de baño', ''], edar: ['💧', 'Depuradoras', ''], quakes: ['〰️', 'Terremotos (10 días)', ''], gdacs: ['⚠️', 'Alertas GDACS (30 días)', ''], fires: ['🔥', 'Incendios (focos de calor)', ''], aire: ['🌬️', 'Calidad del aire (MITECO)', ''], traffic: ['🚧', 'Incidencias de tráfico (DGT)', ''] };
const hasPoints = (k) => !!(D.points && Array.isArray(D.points[k]) && D.points[k].length);
const hasTrains = () => !!(D.shapes && D.shapes.from_world && isNum(D.shapes.from_world.s));
const MQ = matchMedia('(max-width:1099px)'); // one MediaQueryList: phone() runs thousands of times per redraw
const phone = () => MQ.matches;
const PR = () => innerWidth <= 1279 ? 324 : 384; // right pad: the side panel (300 px on tablets, 360 px on desktops) plus its margin
const LPW = 324; // the Capas panel (300 px) plus its margin
let DOCKH = 0; // height of the phone card (legend, bar, year), measured by an observer
const sheetPx = () => document.body.classList.contains('sheet-peek') ? 68 : 48; // the closed sheet, or the peek
let PATHS, BBOX, CANARY, colors, palette = [];
const map = $('map'), cv = $('cv'), cvt = $('cvt'), gB = cv.getContext('2d'), gT = cvt.getContext('2d'), ov = $('ov'), tip = $('tip');
let W = 0, H = 0, dpr = 1, raf = 0;
const view = { k: 1, cx: 500, cy: 460 };
const VB = { x: 0, y: 0, w: 1, h: 1 }; // the box the view fits: the whole map, or the peninsula in Historia mode
function pads() {
  if (TE.on) { if (phone()) { const open = $('panel').classList.contains('open'); return { l: 0, r: 0, t: 40, b: open ? H * 0.45 - 20 : sheetPx() + 20 + 84 }; } return { l: 0, r: PR(), t: 4, b: 12 + 96 + 8 }; }
  if (phone()) { const open = $('panel').classList.contains('open'); if (HS.on) return { l: 0, r: 0, t: 40, b: (open ? innerHeight * 0.45 + 8 : 48 + 48) + HS.barH + (HS.pobH || 0) }; return { l: 0, r: 0, t: 40, b: (open ? H * 0.45 - 20 : sheetPx()) + Math.max(84, DOCKH + 16) }; }
  if (HS.on) return { l: 0, r: PR(), t: 4, b: 12 + HS.barH + 8 + 8 + (HS.pobH || 0) }; // the timeline bar (the legend has its own card at the right)
  if (EL.on && EL.cards) { return { l: innerWidth < 1280 ? 270 : 330, r: PR(), t: 4, b: 128 }; } // the cards sit at the left (column)
  const lpOn = !phone() && !$('lp').hidden && !$('lp').classList.contains('shut');
  return { l: lpOn ? LPW : 0, r: PR(), t: 4, b: 84 }; // an open Capas panel always takes its own column, so it never covers land (it opens by itself only on wide screens)
}
function frame() { const p = pads(); const fw = W - p.l - p.r, fh = H - p.t - p.b; return { ox: p.l + fw / 2, oy: p.t + fh / 2, s0: Math.min(fw / VB.w, fh / VB.h) }; }
const scale = () => frame().s0 * view.k;
function toScreen(x, y, f = frame()) { const s = f.s0 * view.k; return [(x - view.cx) * s + f.ox, (y - view.cy) * s + f.oy]; }
function toMap(px, py) { const f = frame(), s = f.s0 * view.k; return [(px - f.ox) / s + view.cx, (py - f.oy) / s + view.cy]; }
function clamp() {
  view.k = Math.max(1, Math.min(120, view.k));
  view.cx = Math.max(VB.x, Math.min(VB.x + VB.w, view.cx)); view.cy = Math.max(VB.y, Math.min(VB.y + VB.h, view.cy));
  if (view.k === 1) { view.cx = VB.x + VB.w / 2; view.cy = VB.y + VB.h / 2; }
}
function setT(g) { const f = frame(), s = f.s0 * view.k; g.setTransform(dpr * s, 0, 0, dpr * s, dpr * (f.ox - view.cx * s), dpr * (f.oy - view.cy * s)); }
function visible(i, f) {
  const o = i * 4, [x0, y0] = toScreen(BBOX[o], BBOX[o + 1], f), [x1, y1] = toScreen(BBOX[o + 2], BBOX[o + 3], f);
  return x1 >= -2 && x0 <= W + 2 && y1 >= -2 && y0 <= H + 2;
}
function drawBase() {
  gB.setTransform(dpr, 0, 0, dpr, 0, 0); gB.clearRect(0, 0, W, H); setT(gB);
  const s = scale(); gB.lineJoin = 'round';
  const groups = palette.map(() => []);
  const fr0 = frame(); for (let i = 0; i < N; i++) if (PATHS[i] && visible(i, fr0)) groups[colors[i]].push(i);
  const cong = EL.on && elProvMode() && elReady(), edge = view.k >= 3 && !cong ? TH.edge : null;
  groups.forEach((list, k) => {
    gB.fillStyle = EL.on && EL.kind === 'g' && k === palette.length - 1 ? elHatch(s) : palette[k]; gB.strokeStyle = edge || palette[k]; gB.lineWidth = edge ? 0.5 / s : 0.6 / s;
    list.forEach((i) => { gB.fill(PATHS[i]); gB.stroke(PATHS[i]); });
  });
  if (cong) elDrawBorders();
  if (!EL.on) { gB.fillStyle = TH.veil; gB.fillRect(CANARY[0], CANARY[1], CANARY[2] - CANARY[0], CANARY[3] - CANARY[1]); } // the election views paint the Canary inset in full colour (the veil only marks it as an inset in the other views)
  gB.strokeStyle = css('--muted', '#5b6b68'); gB.lineWidth = 1 / s; gB.strokeRect(CANARY[0], CANARY[1], CANARY[2] - CANARY[0], CANARY[3] - CANARY[1]);
  gB.fillStyle = css('--muted', '#5b6b68'); gB.font = '600 ' + 11 / s + 'px Geist, system-ui, sans-serif'; gB.textBaseline = 'top';
  gB.fillText('Canarias', CANARY[0] + 5 / s, CANARY[1] + 4 / s);
  if (SC.on) drawSections();
}
let hover = null;
function outline(i, w, color, dash) {
  const s = scale(); gT.lineJoin = 'round'; gT.setLineDash([]);
  gT.lineWidth = (w + 2.5) / s; gT.strokeStyle = TH.halo; gT.stroke(PATHS[i]);
  if (dash) gT.setLineDash([6 / s, 4 / s]);
  gT.lineWidth = w / s; gT.strokeStyle = color; gT.stroke(PATHS[i]); gT.setLineDash([]);
  const o = i * 4, sw = (BBOX[o + 2] - BBOX[o]) * s, sh = (BBOX[o + 3] - BBOX[o + 1]) * s;
  if (Math.max(sw, sh) < 14) {
    const c = CENT[CODES[i]]; if (!c) return;
    gT.beginPath(); gT.arc(c[0], c[1], 10 / s, 0, 6.2832); gT.lineWidth = 4 / s; gT.strokeStyle = TH.halo; gT.stroke();
    gT.lineWidth = 2.2 / s; gT.strokeStyle = color; gT.stroke();
  }
}
function drawTop() {
  gT.setTransform(dpr, 0, 0, dpr, 0, 0); gT.clearRect(0, 0, W, H); setT(gT);
  if (SC.on) { drawSecTop(); return; }
  if (EL.on && elProvMode() && elReady()) { elDrawTop(); return; }
  if (EL.on && EL.kind === 'g' && elReady()) { if (hover != null && hover !== EL.muni && PATHS[hover]) outline(hover, 1.4, css('--ink', '#16211f')); if (EL.muni != null && PATHS[EL.muni]) outline(EL.muni, 2.4, css('--b', '#b45309')); return; }
  if (st.cmp != null && PATHS[st.cmp] && !HS.on) outline(st.cmp, 2.4, css('--ink', '#16211f'), true);
  if (hover != null && hover !== st.sel && hover !== st.cmp && PATHS[hover]) outline(hover, 1.4, css('--ink', '#16211f'));
  if (st.sel != null && PATHS[st.sel] && !(HS.on && histCanary(st.sel))) outline(st.sel, 2.4, css('--b', '#b45309'));
  drawFuel();
  drawChargers();
  drawStations();
  drawQuakes();
  drawGdacs();
  drawFires();
  drawAire();
  drawTraffic();
  drawRadars();
  drawBano();
  drawEdar();
  drawRadar(performance.now());
  teDraw();
}
/* city labels */
let LABELS = [], MARKS = [];
const MAX_LABELS = 90;
function labelLimit() { const k = view.k; return Math.round(k <= 1 ? 14 : k <= 2 ? 14 + (k - 1) * 26 : k <= 4 ? 40 + (k - 2) * 25 : 90); }
function buildLabels() {
  const top = ROWS.map((r, i) => [r[4] || 0, i]).sort((a, b) => b[0] - a[0]).slice(0, MAX_LABELS).map((x) => x[1]);
  // Ceuta and Melilla are a few pixels wide at the national zoom: their labels go first (placeLabels shows labels in this order), so
  // they are always there to see and click
  for (const c of ['52001', '51001']) { const i = CODES.indexOf(c); if (i < 0) continue; const j = top.indexOf(i); if (j >= 0) top.splice(j, 1); top.unshift(i); }
  LABELS = top.map((i) => {
    const el = document.createElement('button'); el.className = 'pill'; el.type = 'button'; ov.appendChild(el);
    el.addEventListener('click', () => select(CODES[i]));
    return { i, el, w: 0 };
  });
}
function updateLabels() {
  const key = st.key, b = breaks(key);
  LABELS.forEach((L) => {
    if (PS.on || TE.on || EL.on) { // Personajes / Terrorismo / Municipales: the name only, no value of the indicator (the dot has the colour of the map)
      L.el.innerHTML = `<i style="background:${palette[(PS.on ? PS.data : TE.on ? TE.data : elReady()) ? colors[L.i] : 5]}"></i>${esc(ROWS[L.i][1])}`;
      L.el.style.display = ''; L.w = L.el.offsetWidth; L.el.classList.toggle('on', st.sel === L.i); return;
    }
    const v = val(L.i, key), k = !isNum(v) ? 5 : bucketOf(v, b);
    L.el.innerHTML = `<i style="background:${palette[k]}"></i>${esc(ROWS[L.i][1])}<span>· ${esc(fmt(v, key))}</span>`;
    L.el.style.display = ''; L.w = L.el.offsetWidth; L.el.classList.toggle('on', st.sel === L.i);
  });
}
function bucketOf(v, b) { if (!isNum(v)) return 5; let k = 0; for (let i = 0; i < 4; i++) if (v >= b[i]) k++; return k; }
// UI rectangles (map-relative) are read once per placeMarks/placeLabels call, before any style is written: reading them per mark forced a layout per group.
let UIR = null;
function uiRects() {
  const m = map.getBoundingClientRect(), out = [];
  for (const el of [$('dock'), $('lcard'), $('panel'), $('note'), $('wnote'), $('lp'), $('hint'), $('hbtn')]) {
    if (!el || el.hidden) continue; const r = el.getBoundingClientRect(); if (!r.width) continue;
    out.push([r.left - m.left, r.top - m.top, r.right - m.left, r.bottom - m.top]);
  }
  return out;
}
function overlapsUi(x0, y0, x1, y1) {
  for (const [l, t, r, b] of UIR || uiRects()) if (x1 > l && x0 < r && y1 > t && y0 < b) return true;
  return false;
}
// A label sits above its city, as before layers existed. Only when a visible marker takes that spot does it move to the nearest
// free spot around the city; with none it is left out, except the selected city's, which stays under the markers (drawn above).
function placeLabels() {
  UIR = uiRects();
  const placed = [], limit = labelLimit(); let shown = 0;
  const hitsMark = (x, y, hw) => MK_SHOWN.some((s) => Math.abs(s.x - x) < hw + MK_R + 2 && Math.abs(s.y - y) < 12 + MK_R + 2);
  const hitsLabel = (x, y, hw) => placed.some((q) => Math.abs(q.x - x) < q.hw + hw && Math.abs(q.y - y) < 28);
  const fits = (x, y, hw) => x > hw && y > 14 && x < W - hw && y < H - 14 && !overlapsUi(x - hw, y - 12, x + hw, y + 12);
  LABELS.forEach((L) => {
    const c = CENT[CODES[L.i]]; let at = null;
    if (c && shown < limit) {
      const [cx, cy] = toScreen(c[0], c[1]), hw = L.w / 2 + 2, free = ([x, y]) => fits(x, y, hw) && !hitsLabel(x, y, hw);
      const top = [cx, cy - 20], R = hw + 8;
      if (free(top)) {
        at = !hitsMark(top[0], top[1], hw) ? top
          : [[0, 20], [R, 0], [-R, 0], [0, -46], [0, 46], [R, -26], [-R, -26], [R, 26], [-R, 26]].map(([dx, dy]) => [cx + dx, cy + dy]).find((s) => free(s) && !hitsMark(s[0], s[1], hw))
            || (st.sel === L.i ? top : null);
      }
      if (at) { placed.push({ x: at[0], y: at[1], hw, L }); shown++; }
    }
    L.at = at;
    L.el.style.display = at ? '' : 'none';
    if (at) L.el.style.transform = `translate(${Math.round(at[0] - L.w / 2)}px,${Math.round(at[1] - 12)}px)`;
  });
  placeChips(placed); UIR = null;
}
/* layers: point markers, grouped per kind when they would overlap on screen (a count badge and one tip for the group) */
let MK_R = 13, MK_GROUP = 24;
function buildMarks() {
  for (const kind of PT_KEYS) {
    if (!hasPoints(kind)) continue;
    for (const p of D.points[kind]) {
      if (!isNum(p.x) || !isNum(p.y)) continue;
      const el = document.createElement('div'); el.className = 'mk pt pt-' + kind; el.textContent = LAYER_DEF[kind][2]; el.style.display = 'none';
      el.tabIndex = -1; el.setAttribute('role', 'img'); el.setAttribute('aria-label', p.name);
      const m = { kind, x: p.x, y: p.y, el, name: p.name, html: `<b>${esc(p.name)}</b>${p.city ? `<span>${esc(p.city)}</span>` : ''}`, tip: '' };
      const show = () => { const r = el.getBoundingClientRect(), mr = map.getBoundingClientRect(); showTip(m.tip || m.html, r.left - mr.left + 14, r.top - mr.top + 14); };
      el.addEventListener('mouseenter', show); el.addEventListener('click', (e) => { e.stopPropagation(); show(); });
      el.addEventListener('mouseleave', () => { tip.hidden = true; });
      ov.appendChild(el); MARKS.push(m);
    }
  }
}
/* energy layer: power plants from resources.json (WRI GPPD, 2021 inventory), fetched when the layer is first turned on */
const EN = { p: null, data: null, built: false, err: false };
function energyLoad() {
  if (!EN.p) EN.p = fetch(dataURL('../data/resources.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => { EN.data = d; buildEnergyMarks(); }).catch((e) => { EN.p = null; throw e; });
  return EN.p;
}
/* GPPD names can be company or person names (Michelin, Ence, Jose M Oriol...). The page shows a place when the name has one, else the plain type; "$$" and company suffixes are GPPD noise. */
const EN_NAME = { 'Cristobal Colon': '', 'Sniace': '', 'Repsol Puertollano': 'Puertollano', 'Papelera Guipuzcoana': '', 'Ence Energia Huelva S.l.u. $$': 'Huelva', 'Neumaticos Michelin-vitoria': 'Vitoria', 'Michelin Valladolid $$': 'Valladolid', 'Tortosa Energia': 'Tortosa', 'Michelin Aranda': 'Aranda de Duero', 'Ence - Pontevedra $$': 'Pontevedra', 'Finsa-santiago': 'Santiago', 'Torraspapel-montananesa': '', 'Guascor': '', 'Salinas Bras del Port S.a.': 'Bras del Port', 'Tioxide Europe S.l.': '', 'Jose M Oriol Grupo 4': '', 'Gabriel y Galan': '', 'Ecocarburantes': '', 'Azuliber': '', 'Cotasa': '', 'Colortex': '', 'Gensabon': '', 'Fertimolina': '', 'Nufri': '', 'Truchas del Cinca': '' };
function energyName(p, t) {
  const n = String(p.name || '').trim();
  if (Object.prototype.hasOwnProperty.call(EN_NAME, n)) return EN_NAME[n] || t.name;
  return n.replace(/\s*\$\$\s*$/, '').replace(/\s+S\.[la]\.(u\.)?$/i, '') || t.name;
}
function buildEnergyMarks() {
  if (EN.built || !EN.data || !hasTrains()) return; EN.built = true;
  const f = D.shapes.from_world, types = {}; for (const t of EN.data.types || []) types[t.id] = t;
  const items = (EN.data.items || []).filter((i) => isNum(i.x) && isNum(i.y) && types[i.type]).sort((a, b) => (b.value || 0) - (a.value || 0));
  for (const p of items) {
    const t = types[p.type], mw = isNum(p.value) ? p.value : 0, sz = mw >= 500 ? 3 : mw >= 100 ? 2 : 1;
    const el = document.createElement('div'); el.className = 'mk pt pt-energy en' + sz; el.textContent = t.emoji; el.style.display = 'none'; el.style.borderColor = t.color;
    const nm = energyName(p, t);
    el.tabIndex = -1; el.setAttribute('role', 'img'); el.setAttribute('aria-label', nm);
    const mwTxt = mw ? NF0.format(Math.round(mw)) + ' MW' : '';
    const m = { kind: 'energy', gk: 'energy:' + p.type, x: f.s * p.x + f.dx, y: f.s * p.y + f.dy, el, name: nm, mw, html: `<b>${esc(nm)}</b><span>${[esc(t.name), mwTxt, p.detail ? esc(p.detail) : ''].filter(Boolean).join(' · ')}</span>`, tip: '' };
    const show = () => { const r = el.getBoundingClientRect(), mr = map.getBoundingClientRect(); showTip(m.tip || m.html, r.left - mr.left + 14, r.top - mr.top + 14); };
    el.addEventListener('mouseenter', show); el.addEventListener('click', (e) => { e.stopPropagation(); show(); });
    el.addEventListener('mouseleave', () => { tip.hidden = true; });
    ov.appendChild(el); MARKS.push(m);
  }
}
function setEnergy(on) {
  st.layers.energy = on; EN.err = false;
  if (on && !EN.built) energyLoad().then(() => { placeMarks(); updateLabelsPlace(); renderAttr(); }).catch(() => { EN.err = true; renderAttr(); });
}
function energyAttr() {
  if (!st.layers.energy) return '';
  if (EN.err) return 'Centrales: los datos no llegan ahora.';
  const a = EN.data && EN.data.attribution && EN.data.attribution[0];
  return a ? `Centrales eléctricas: ${a.source} (${a.license}), inventario de 2021.` : 'Centrales eléctricas: World Resources Institute, Global Power Plant Database v1.3 (CC BY 4.0), inventario de 2021.';
}
/* nuclear layer: every Spanish nuclear plant site, open or closed, plus El Cabril (nucleares.json, hand-checked file), fetched when the layer is turned on or a municipality is opened */
const NU = { p: null, data: null, built: false, err: false, svg: null };
function nuclearLoad() {
  if (!NU.p) NU.p = fetch(dataURL('../data/nucleares.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => { NU.data = d; NU.err = false; }).catch((e) => { NU.p = null; NU.err = true; throw e; });
  return NU.p;
}
const NU_ON = '#d99a00', NU_OFF = '#8a8f98';
const monthShort = (ym) => { const a = /^(\d{4})-(\d{2})$/.exec(ym || ''); return a ? MESES[+a[2] - 1].slice(0, 3) + '. ' + a[1] : ''; };
function nuReactor(r) {
  const mw = isNum(r.mw) ? NF0.format(r.mw) + ' MW' : '';
  let end;
  if (r.base === 'real') end = `${r.inicio}-${r.cese}`; else end = `desde ${r.inicio}`;
  const close = r.base === 'real' ? `cerrado en ${r.cese}` : isNum(r.previsto) ? `cierre previsto en ${r.previsto}` : 'sin fecha oficial de cierre';
  const was = r.base === 'autorizacion' && r.pgrr ? ` (el 7º PGRR preveía ${monthShort(r.pgrr)})` : '';
  return `<span>${esc(r.n)} · ${esc([mw, end, close].filter(Boolean).join(' · '))}${esc(was)}</span>`;
}
function nuCard(p) {
  if (p.kind !== 'central') return `<div class="nu-card"><b>${esc(p.name)}</b><span>${esc(p.muni)} · en funcionamiento</span><span class="nu-n">${esc(p.nota || '')}</span></div>`;
  const own = p.owners && p.owners.length && p.estado === 'en funcionamiento' ? `<span class="nu-n">Titulares: ${esc(p.owners.join(', '))}</span>` : '';
  const note = p.nota && p.estado !== 'en funcionamiento' ? `<span class="nu-n">${esc(p.nota)}</span>` : '';
  const tot = p.mw_live ? ` · ${NF0.format(p.mw_live)} MW` : '';
  return `<div class="nu-card"><b>${esc(p.name)}</b><span>${esc(p.muni)} · ${esc(p.estado)}${esc(tot)}</span>${p.reactors.map(nuReactor).join('')}${own}${note}</div>`;
}
function buildNuclearMarks() {
  if (NU.built || !NU.data || !hasTrains()) return; NU.built = true;
  const f = D.shapes.from_world;
  for (const p of NU.data.items || []) {
    if (!isNum(p.x) || !isNum(p.y)) continue;
    const on = p.estado === 'en funcionamiento', big = p.kind === 'central' && on;
    const el = document.createElement('div'); el.className = 'mk pt pt-nuclear nu' + (big ? 3 : 2) + (on ? '' : ' nu-off'); el.textContent = p.kind === 'central' ? '☢️' : '🛢️'; el.style.display = 'none'; el.style.borderColor = on ? NU_ON : NU_OFF;
    el.tabIndex = -1; el.setAttribute('role', 'img'); el.setAttribute('aria-label', p.name);
    const m = { kind: 'nuclear', x: f.s * p.x + f.dx, y: f.s * p.y + f.dy, el, name: p.name, html: nuCard(p), tip: '', site: p };
    const show = () => { const r = el.getBoundingClientRect(), mr = map.getBoundingClientRect(); showTip(m.tip || m.html, r.left - mr.left + 14, r.top - mr.top + 14); };
    el.addEventListener('mouseenter', show); el.addEventListener('click', (e) => { e.stopPropagation(); show(); });
    el.addEventListener('mouseleave', () => { tip.hidden = true; });
    ov.appendChild(el); MARKS.push(m);
  }
  NU.svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); NU.svg.setAttribute('class', 'nu-rings'); NU.svg.setAttribute('aria-hidden', 'true');
  ov.insertBefore(NU.svg, ov.firstChild);
}
/* PLABEN emergency planning zones (10 km and 30 km) of the plants in operation: only with the layer on and zoomed in, thin lines under the markers */
function drawNuclearRings() {
  const svg = NU.svg; if (!svg) return;
  const R = NU.data && NU.data.meta && NU.data.meta.rings;
  if (!st.layers.nuclear || !R || view.k < 3 || HS.on) { if (svg.firstChild) svg.textContent = ''; return; }
  const f = D.shapes.from_world, sc = scale() * f.s, parts = [];
  svg.setAttribute('width', W); svg.setAttribute('height', H);
  for (const p of NU.data.items) {
    if (p.kind !== 'central' || p.estado !== 'en funcionamiento') continue;
    const [x, y] = toScreen(f.s * p.x + f.dx, f.s * p.y + f.dy), r2 = R.ring2_km * sc;
    if (x + r2 < 0 || y + r2 < 0 || x - r2 > W || y - r2 > H) continue;
    parts.push(`<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r2.toFixed(1)}" class="nu-r2"/><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(R.ring1_km * sc).toFixed(1)}" class="nu-r1"/>`);
  }
  svg.innerHTML = parts.join('');
}
/* a layer whose file does not arrive: switch it off, untick its box and say so for a few seconds in #note (also in the history view) */
let noteT = 0;
function flashNote(msg) {
  const el = $('note'); el.hidden = false; el.classList.remove('click', 'rd2'); el.classList.add('warn');
  ['role', 'tabindex', 'aria-label'].forEach((a) => el.removeAttribute(a));
  el.textContent = msg; clearTimeout(noteT);
  noteT = setTimeout(() => { noteT = 0; el.classList.remove('warn'); el.hidden = true; el.textContent = ''; fuelChip(); }, 6000);
}
const noteBusy = () => noteT && $('note').classList.contains('warn');
function layerFailed(k) {
  st.layers[k] = false; syncLayersUI();
  drawNuclearRings(); placeMarks(); updateLabelsPlace(); renderAttr(); writeHash();
  flashNote('No se pudieron cargar los datos de esta capa. Prueba de nuevo en un rato.');
}
function setNuclear(on) {
  st.layers.nuclear = on; NU.err = false;
  if (on && !NU.built) nuclearLoad().then(() => { buildNuclearMarks(); placeMarks(); updateLabelsPlace(); renderAttr(); }).catch(() => { renderAttr(); if (st.layers.nuclear) layerFailed('nuclear'); });
  else drawNuclearRings();
}
function nuclearAttr() {
  const inPanel = st.sel != null && st.cmp == null && !SC.on && !HS.on && NU.data && NU.data.near && NU.data.near[CODES[st.sel]];
  if (!st.layers.nuclear && !inPanel) return '';
  if (NU.err) return 'Centrales nucleares: los datos no llegan ahora.';
  return 'Centrales nucleares: MITECO, BOE (7º PGRR y Orden TED/864/2026), Enresa y World Nuclear Association; coordenadas de Wikidata (CC0). Zonas de emergencia del PLABEN (10 y 30 km).';
}
/* one line in the municipality panel when a nuclear plant site is within 30 km; the file loads only when a municipality is opened */
function nuclearLine(code) {
  if (!NU.data) {
    if (!NU.err && lazyOk(code)) nuclearLoad().then(() => { if (st.sel != null && CODES[st.sel] === code && !HS.on) { renderPanel(); renderAttr(); } }).catch(() => {});
    return '';
  }
  return nuclearHTML(NU.data, code);
}
/* hospitals layer: Catálogo Nacional de Hospitales (hospitales.json), fetched when the layer is turned on or a municipality is opened */
const HO = { p: null, data: null, built: false, err: false };
function hospLoad() {
  if (!HO.p) HO.p = fetch(dataURL('../data/hospitales.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => { HO.data = d; HO.err = false; }).catch((e) => { HO.p = null; HO.err = true; throw e; });
  return HO.p;
}
const HO_DEP = { pu: 'público', pr: 'privado', ot: 'otro' };
function buildHospMarks() {
  if (HO.built || !HO.data) return; HO.built = true;
  const types = {}; for (const t of HO.data.types || []) types[t.id] = t;
  const items = (HO.data.items || []).filter((i) => isNum(i.x) && isNum(i.y)).sort((a, b) => (b.b || 0) - (a.b || 0));
  for (const p of items) {
    const t = types[p.d] || { color: '#8a8a8a' }, beds = isNum(p.b) ? p.b : 0, sz = beds >= 400 ? 3 : beds >= 100 ? 2 : 1;
    const el = document.createElement('div'); el.className = 'mk pt pt-hospitals ho' + sz; el.textContent = '🏥'; el.style.display = 'none'; el.style.borderColor = t.color; el.style.setProperty('--c', t.color);
    el.tabIndex = -1; el.setAttribute('role', 'img'); el.setAttribute('aria-label', p.n);
    const bedsTxt = beds ? NF0.format(beds) + (beds === 1 ? ' cama' : ' camas') : '';
    const m = { kind: 'hospitals', x: p.x, y: p.y, el, name: p.n, beds, html: `<b>${esc(p.n)}</b><span>${[HO_DEP[p.d] || 'otro', bedsTxt, p.f].filter(Boolean).map(esc).join(' · ')}</span>`, tip: '' };
    const show = () => { const r = el.getBoundingClientRect(), mr = map.getBoundingClientRect(); showTip(m.tip || m.html, r.left - mr.left + 14, r.top - mr.top + 14); };
    el.addEventListener('mouseenter', show); el.addEventListener('click', (e) => { e.stopPropagation(); show(); });
    el.addEventListener('mouseleave', () => { tip.hidden = true; });
    ov.appendChild(el); MARKS.push(m);
  }
}
function setHospitals(on) {
  st.layers.hospitals = on; HO.err = false;
  if (on && !HO.built) hospLoad().then(() => { buildHospMarks(); placeMarks(); updateLabelsPlace(); renderAttr(); }).catch(() => { renderAttr(); if (st.layers.hospitals) layerFailed('hospitals'); });
}
function hospAttr() {
  if (!st.layers.hospitals && !(st.sel != null && st.cmp == null && !SC.on && !HS.on && HO.data)) return '';
  if (HO.err) return 'Hospitales: los datos no llegan ahora.';
  return (HO.data && HO.data.meta && HO.data.meta.attribution) || 'Origen de los datos: Ministerio de Sanidad, Catálogo Nacional de Hospitales 2025.';
}
/* one line in the municipality panel, whether or not the layer is on; the file loads only when a municipality is opened */
function hospLine(code) {
  if (!HO.data) {
    if (!HO.err && lazyOk(code)) hospLoad().then(() => { if (st.sel != null && CODES[st.sel] === code && !HS.on) { renderPanel(); renderAttr(); } }).catch(() => {});
    return '';
  }
  return hospHTML(HO.data, code);
}
/* PMP (periodo medio de pago a proveedores, Ministerio de Hacienda): one line + 12-month sparkline for the ~106 town halls that report monthly */
const PM = { p: null, data: null, err: false };
function pmpLoad() {
  if (!PM.p) PM.p = fetch(dataURL('../data/pmp.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => { PM.data = d; PM.err = false; }).catch((e) => { PM.p = null; PM.err = true; throw e; });
  return PM.p;
}
const pmpData = () => PM.data || TR.files.pmp || null;
function pmpLine(code) {
  const d = pmpData();
  if (!d) {
    if (!PM.err && lazyOk(code)) pmpLoad().then(() => { if (st.sel != null && CODES[st.sel] === code && !HS.on) { renderPanel(); renderAttr(); } }).catch(() => {});
    return '';
  }
  return pmpHTML(d, code);
}
function pmpAttr() {
  if (st.sel == null || st.cmp != null || HS.on || SC.on) return '';
  const d = pmpData(); if (!d || !(d.ayuntamientos && d.ayuntamientos[CODES[st.sel]])) return '';
  return 'Periodo medio de pago. ' + (d.meta && d.meta.attribution ? d.meta.attribution : 'Origen de los datos: Ministerio de Hacienda') + '.';
}
function trPmp(d) {
  const m = d.meta || {}, n = d.months.length - 1, lim = m.legal_limit_days || 30;
  const rows = (o, name) => Object.entries(o).map(([k, x]) => { const s = Array.isArray(x) ? x : x.s, v = s ? s[n] : null; return { l: name ? name(k, x) : k, v }; });
  const mk = (list) => list.sort((a, b) => (isNum(b.v) ? b.v : -1) - (isNum(a.v) ? a.v : -1)).map((r) => ({ l: r.l, v: isNum(r.v) ? r.v : 0, t: isNum(r.v) ? NF1.format(r.v) + ' días' : 'Sin dato', c: isNum(r.v) && r.v > lim ? 'bad' : 'hi' }));
  const ay = rows(d.ayuntamientos, (k, x) => x.n), cc = rows(d.ccaa), over = ay.filter((r) => isNum(r.v) && r.v > lim).length, nAy = ay.filter((r) => isNum(r.v)).length;
  let h = `<p class="p-sub">Días medios que tardan en pagar a sus proveedores. El plazo legal es de ${esc(lim)} días; en rojo, quien lo supera.</p>`;
  h += trTiles([['Ayuntamientos', NF0.format(ay.length)], ['Por encima de ' + lim + ' días', nAy ? NF0.format(over) + ' de ' + NF0.format(nAy) : 'Sin dato'], ['Mes', monthLabel(d.months[n]).replace(/^(\S{3})\S* de /, '$1 ')]]);
  h += '<h3 class="m-lab">Comunidades autónomas</h3>' + trBars(mk(cc));
  h += '<h3 class="m-lab">Ayuntamientos que informan cada mes</h3>' + trBars(mk(ay));
  return h + `<p class="cap">Si un ayuntamiento no informó un mes, ese mes sale sin dato.</p>`;
}
/* Deuda viva (Ministerio de Hacienda): one line + sparkline of the 2021-2025 series; 0 = "Sin deuda" (a real value), missing = "sin dato" */
const DV = { p: null, data: null, err: false };
function dvLoad() {
  if (!DV.p) DV.p = fetch(dataURL('../data/deuda_viva.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => { DV.data = d; DV.err = false; }).catch((e) => { DV.p = null; DV.err = true; throw e; });
  return DV.p;
}
const dvData = () => DV.data || TR.files.deuda_viva || null;
function dvLine(code) {
  const d = dvData();
  if (!d) {
    if (!DV.err && lazyOk(code)) dvLoad().then(() => { if (st.sel != null && CODES[st.sel] === code && !HS.on) { renderPanel(); renderAttr(); } }).catch(() => {});
    return '';
  }
  return dvHTML(d, code);
}
function dvAttr() {
  if (st.sel == null || st.cmp != null || HS.on || SC.on) return '';
  const d = dvData(); if (!d || !(d.ayuntamientos && d.ayuntamientos[CODES[st.sel]])) return '';
  return 'Deuda viva. ' + (d.meta && d.meta.attribution ? d.meta.attribution : 'Origen de los datos: Ministerio de Hacienda') + '.';
}
/* Presupuesto ejecutado (CONPREL, Ministerio de Hacienda): one line with the gasto per inhabitant of the liquidación and the % of the budget executed; no figure = "sin dato" */
const CP = { p: null, data: null, err: false };
function cpLoad() {
  if (!CP.p) CP.p = fetch(dataURL('../data/conprel.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => { CP.data = d; CP.err = false; }).catch((e) => { CP.p = null; CP.err = true; throw e; });
  return CP.p;
}
const cpData = () => CP.data || TR.files.conprel || null;
function cpLine(code) {
  const d = cpData();
  if (!d) {
    if (!CP.err && lazyOk(code)) cpLoad().then(() => { if (st.sel != null && CODES[st.sel] === code && !HS.on) { renderPanel(); renderAttr(); } }).catch(() => {});
    return '';
  }
  return cpHTML(d, code);
}
function cpAttr() {
  if (st.sel == null || st.cmp != null || HS.on || SC.on) return '';
  const d = cpData(); if (!d || !(d.ayuntamientos && d.ayuntamientos[CODES[st.sel]] && isNum(d.ayuntamientos[CODES[st.sel]].g))) return '';
  return 'Presupuesto liquidado. ' + (d.meta && d.meta.attribution ? d.meta.attribution : 'Origen de los datos: Ministerio de Hacienda') + '.';
}
function showTip(html, x, y) {
  tip.innerHTML = html; tip.hidden = false;
  tip.style.left = Math.max(4, Math.min(x, W - tip.offsetWidth - 4)) + 'px'; tip.style.top = Math.max(4, Math.min(y, H - tip.offsetHeight - 4)) + 'px';
}
let MK_SHOWN = [];
const EN_PLURAL = { nuclear: 'centrales nucleares', hydro: 'centrales hidroeléctricas', gas: 'centrales de gas' };
function groupTip(kind, ms) {
  if (kind === 'hospitals') { const beds = ms.reduce((a, m) => a + (m.beds || 0), 0), mo = ms.length > 6 ? ms.length - 5 : 0; return `<b>${ms.length} hospitales · ${NF0.format(beds)} camas</b>${(mo ? ms.slice(0, 5) : ms).map((m) => `<span>${esc(m.name)}${m.beds ? ' · ' + NF0.format(m.beds) + ' camas' : ''}</span>`).join('')}${mo ? `<span>y ${mo} más</span>` : ''}`; }
  const en = kind.startsWith('energy:'), more = ms.length > 6 ? ms.length - 5 : 0;
  const row = (m) => en ? `<span>${esc(m.name)}${m.mw ? ' · ' + NF0.format(Math.round(m.mw)) + ' MW' : ''}</span>` : `<span>${esc(m.name)}</span>`;
  const list = (more ? ms.slice(0, 5) : ms).map(row).join('');
  const head = en ? `${ms.length} ${EN_PLURAL[kind.slice(7)] || 'centrales'}` : `${ms.length} ${LAYER_DEF[kind][1].toLowerCase()}`;
  return `<b>${esc(head)}</b>${list}${more ? `<span>y ${more} más</span>` : ''}`;
}
function placeMarks() {
  UIR = uiRects();
  const shown = [], small = view.k < 1.8 || phone();
  ov.classList.toggle('mk-small', small); MK_R = small ? 9 : 13; MK_GROUP = small ? 20 : 24;
  for (const gk of GROUP_KEYS) {
    const kind = gk.split(':')[0], groups = [];
    for (const m of MARKS) {
      if ((m.gk || m.kind) !== gk) continue;
      m.el.style.display = 'none';
      if (!st.layers[kind]) continue;
      const [x, y] = toScreen(m.x, m.y);
      if (x < 0 || y < 0 || x > W || y > H || (!phone() && x > W - 372)) continue;
      const g = groups.find((q) => Math.abs(q.x - x) < MK_GROUP && Math.abs(q.y - y) < MK_GROUP);
      if (g) g.ms.push(m); else groups.push({ x, y, ms: [m] });
    }
    for (const g of groups) {
      const lead = g.ms[0]; let { x, y } = g;
      // a group of another kind on the same spot: put this one beside it
      for (let i = 0; i < 3 && shown.some((s) => Math.abs(s.x - x) < 2 * MK_R && Math.abs(s.y - y) < 2 * MK_R); i++) x += 2 * MK_R + 2;
      if (x < MK_R || y < MK_R || x > W - MK_R - 4 || y > H - MK_R || overlapsUi(x - MK_R, y - MK_R, x + MK_R, y + MK_R)) continue;
      lead.el.style.display = ''; lead.el.style.transform = `translate(${Math.round(x)}px,${Math.round(y)}px)`;
      if (g.ms.length > 1) { lead.el.dataset.n = g.ms.length; if (lead.kind === 'hospitals') lead.el.style.zIndex = 4 + g.ms.length; lead.tip = groupTip(gk, g.ms); lead.el.setAttribute('aria-label', g.ms.map((m) => m.name).join(', ')); }
      else { delete lead.el.dataset.n; if (lead.kind === 'hospitals') lead.el.style.zIndex = ''; lead.tip = ''; lead.el.setAttribute('aria-label', lead.name); }
      shown.push({ x, y });
    }
  }
  MK_SHOWN = shown; UIR = null;
  drawNuclearRings();
}
/* live trains (Renfe, through the public relay); positions are projected with the shared lon/lat module, then mapped into the box */
const TRAIN_EVERY = 30000;
const T = { alertsError: false, items: [], err: false, loading: false, timer: 0, busy: false, updated: 0, cancelled: null, alerts: null, alertsTotal: 0, panel: false, map: new Map() };
const P = { items: [], map: new Map(), err: false, loading: false, timer: 0, busy: false, updated: 0 };
const RS = { sel: null }; // selected aircraft or train: { kind: 'plane' | 'train', id }
const HHMM = (ms) => new Date(ms).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
function toBox(wx, wy) {
  const sh = D.shapes, bb = sh.canarias_world_bbox, can = sh.from_world_canarias;
  const f = can && Array.isArray(bb) && wx >= bb[0] && wx <= bb[2] && wy >= bb[1] && wy <= bb[3] ? can : sh.from_world;
  return [f.s * wx + f.dx, f.s * wy + f.dy];
}
const plural = (n, one, many) => `${NF0.format(n)} ${n === 1 ? one : many}`;
const cancelledTotal = () => (T.cancelled && !T.cancelled.partial ? T.cancelled.cercanias + T.cancelled.ld : null);
// The chip opens the "Trenes ahora" side panel when the relay sent cancellations or alerts (an older relay sends neither).
const chipOpens = () => !T.err && !T.loading && (cancelledTotal() !== null || Array.isArray(T.alerts));
const PL_LEG = [['#6b7280', 'suelo'], ['#e4572e', '< 10.000'], ['#e9b000', '10.000 - 20.000'], ['#3a86ff', '20.000 - 30.000'], ['#7b2cbf', '> 30.000 ft']];
const planeLegend = () => `<span class="rd-lg"><em>Altitud</em>${PL_LEG.map(([c, n]) => `<i style="background:${c}"></i>${esc(n)}`).join(' ')}</span>`;
function planesNow() {
  const age = isNum(P.updated) ? (Date.now() - P.updated) / 1000 : 0, n = plural(P.items.length, 'avión', 'aviones');
  return P.stale || age > 180 ? `${n} · hace ${NF0.format(Math.max(1, Math.round(age / 60)))} min` : `${n} ahora`;
}
function trainChip() { // trains and aircraft share one note; the name stays because every mode switch refreshes it
  if (noteBusy()) return;
  const el = $('note'), tOn = st.layers.trains, pOn = st.layers.planes;
  if (!tOn && !pOn) { fuelChip(); return; }
  el.hidden = false;
  const live = tOn && chipOpens(), segs = [];
  if (tOn) {
    if (T.err) segs.push('No llegan los datos de trenes ahora.');
    else if (T.loading) segs.push('Cargando trenes…');
    else if (live) {
      const parts = [`${NF0.format(T.items.length)} trenes ahora`], c = cancelledTotal();
      if (c !== null) parts.push(plural(c, 'cancelado', 'cancelados'));
      if (Array.isArray(T.alerts)) parts.push(plural(T.alertsTotal, 'aviso', 'avisos'));
      segs.push(pOn && phone() ? parts[0] : parts.join(' · '));
    } else segs.push(pOn ? `${NF0.format(T.items.length)} trenes ahora` : `${NF0.format(T.items.length)} trenes ahora · ${HHMM(T.updated)} · Renfe (CC BY 4.0)`);
  }
  if (pOn) segs.push(P.err ? 'Los aviones no llegan ahora.' : P.loading ? 'Cargando aviones…' : planesNow());
  const label = segs.join(' · ');
  let html = esc(label);
  const lg = pOn && !P.err && !P.loading && !phone();
  if (lg) html += planeLegend();
  if (st.layers.fuel && !SC.on) {
    if (FU.err) html += ' · Los precios no llegan ahora.';
    else if (FU.d && view.k >= FUEL_MIN_K) html += ' · ' + fuelRange();
  }
  el.innerHTML = html; el.classList.toggle('rd2', lg);
  el.classList.toggle('click', live);
  if (live) { el.setAttribute('role', 'button'); el.tabIndex = 0; el.setAttribute('aria-label', label + '. Abrir el detalle.'); }
  else { el.removeAttribute('role'); el.removeAttribute('tabindex'); el.removeAttribute('aria-label'); }
  if (T.panel && !chipOpens()) { T.panel = false; renderPanel(); }
}
function openTrainsPanel() {
  if (!chipOpens()) return;
  elOff(); psOff(); scLeave(); T.panel = true; WX.panel = false; V.on = false; st.sel = null; st.cmp = null; st.pick = false; hover = null; updateLabels(); renderPanel();
  if (phone()) { $('panel').classList.add('open'); syncCaret(); }
  resize(); writeHash();
  $('pbody').scrollTop = 0;
}
function closeTrainsPanel() { T.panel = false; renderPanel(); resize(); }
$('note').addEventListener('click', openTrainsPanel);
$('note').addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openTrainsPanel(); } });
const DDMM = (iso) => {
  const p = Object.fromEntries(new Intl.DateTimeFormat('es-ES', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'Europe/Madrid' }).formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.day}/${p.month} ${p.hour}:${p.minute}`;
};
function trainsPanelHTML() {
  const n = { cercanias: 0, ld: 0 };
  for (const it of T.items) if (it.t.net === 'ld') n.ld++; else n.cercanias++;
  let h = `<button class="x" id="xbtn" aria-label="Cerrar y volver a España de un vistazo">×</button><div class="eyebrow">Trenes ahora</div><h2 class="p-h">${esc(plural(T.items.length, 'tren circulando', 'trenes circulando'))}</h2><p class="p-sub">Datos de las ${esc(HHMM(T.updated))}. Se actualizan solos cada 30 segundos.</p>`;
  h += `<ul class="kv"><li><span>Cercanías</span><b>${esc(NF0.format(n.cercanias))}</b></li><li><span>Larga y media distancia</span><b>${esc(NF0.format(n.ld))}</b></li></ul>`;
  const c = T.cancelled;
  if (c) {
    h += '<h3 class="t-h">Trenes cancelados</h3>';
    if (c.partial) h += '<p class="cap">Falta el dato de cancelaciones de una de las dos redes: la cifra puede quedarse corta.</p>';
    const total = c.cercanias + c.ld;
    if (!total) h += '<p class="t-none">Renfe no marca ningún tren como cancelado ahora.</p>';
    else {
      const g = new Map();
      for (const it of c.items || []) {
        const k = it.net === 'ld' ? (it.route ? 'LD|' + it.route : 'LD|') : 'C|' + (it.nucleo || '') + '|' + (it.route || '');
        const label = it.net === 'ld' ? it.route || 'Larga distancia, sin línea' : (it.nucleo ? it.nucleo + ' ' : '') + (it.route || 'sin línea');
        const e = g.get(k) || { label, net: it.net, n: 0 }; e.n++; g.set(k, e);
      }
      const rows = [...g.values()].sort((a, b) => b.n - a.n || a.label.localeCompare(b.label, 'es'));
      h += `<p class="p-sub">${esc(NF0.format(total))} en total: Cercanías ${esc(NF0.format(c.cercanias))}, larga y media distancia ${esc(NF0.format(c.ld))}.</p><ul class="kv">${rows.map((r) => `<li><span>${esc(r.label)}${r.net === 'ld' ? ' <i class="t-net">LD</i>' : ''}</span><b>${esc(NF0.format(r.n))}</b></li>`).join('')}</ul>`;
      const shown = (c.items || []).length;
      if (shown < total) h += `<p class="cap">Se detallan ${esc(NF0.format(shown))}; el resto no se desglosa.</p>`;
    }
    if (c.added > 0) h += `<p class="cap">Además hay ${esc(plural(c.added, 'tren añadido', 'trenes añadidos'))} sobre el horario.</p>`;
  }
  if (Array.isArray(T.alerts)) {
    h += `<h3 class="t-h">Avisos de Renfe (${esc(NF0.format(T.alertsTotal))})</h3>`;
    if (!T.alerts.length) h += '<p class="t-none">No hay avisos activos.</p>';
    else h += `<ul class="als">${T.alerts.map((a) => {
      const rs = a.routes || [], chips = [...(a.nucleos || []).map((x) => `<i class="lc lc-n">${esc(x)}</i>`), ...rs.slice(0, 8).map((x) => `<i class="lc">${esc(x)}</i>`)];
      if (rs.length > 8) chips.push(`<i class="lc">+${rs.length - 8}</i>`);
      return `<li>${chips.length ? `<div class="lcs">${chips.join('')}</div>` : ''}<p>${esc(a.text)}</p>${a.from ? `<span class="cap">desde ${esc(DDMM(a.from))}</span>` : ''}</li>`;
    }).join('')}</ul>`;
  } else if (T.alertsError) h += '<p class="cap">Los avisos no llegan ahora; el resto de datos sí.</p>';
  return h + '<p class="cap t-src">Fuente: Renfe (CC BY 4.0). Cancelados = trenes, no tramos.</p>';
}
async function pollTrains() {
  T.timer = 0; if (!st.layers.trains || document.hidden || T.busy) return;
  T.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 15000);
  try {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const proj = await PROJ_P;
    // Test hook: localStorage.trainsFixture = '<JSON of a /trains response>' replaces the fetch (the deployed relay may not have
    // the cancelled/alerts fields yet). Remove the key to go back to the relay.
    let fx = null; try { fx = localStorage.getItem('trainsFixture'); } catch (_) { /* storage blocked */ }
    let d;
    if (fx) d = JSON.parse(fx);
    else {
      const r = await fetch(`${liveUrl()}/trains`, { signal: ctl.signal, cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      d = await r.json();
    }
    if (!Array.isArray(d.trains)) throw new Error('bad payload');
    const out = [], map = new Map(), tp = performance.now();
    for (const t of d.trains) {
      if (!isNum(t.lat) || !isNum(t.lon) || proj.hidden(t.lon, t.lat) || typeof t.id !== 'string' || map.has(trainKey(t))) continue;
      const [wx, wy] = proj.project(t.lon, t.lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y)) continue;
      const key = trainKey(t), prev = T.map.get(key); let it;
      if (prev) {
        // glide from where the dot is now; bearing from the last reported move when it was longer than 50 m
        const my = (t.lat - prev.t.lat) * 111320, mx = (t.lon - prev.t.lon) * Math.cos(t.lat * Math.PI / 180) * 111320;
        let rot = prev.rot;
        if (Math.hypot(mx, my) > 50 && (x !== prev.tx || y !== prev.ty)) rot = Math.atan2(x - prev.tx, -(y - prev.ty));
        const hist = prev.hist.slice(-9); if (x !== prev.tx || y !== prev.ty) hist.push([prev.tx, prev.ty]);
        it = { x: prev.x, y: prev.y, x0: prev.x, y0: prev.y, tx: x, ty: y, tp, rot, hist, born: prev.born, t };
      } else it = { x, y, x0: x, y0: y, tx: x, ty: y, tp, rot: null, hist: [], born: tp, t };
      it.key = key; out.push(it); map.set(key, it);
    }
    T.map = map;
    T.items = out; T.err = false; T.updated = Date.parse(d.updated) || Date.now();
    // Optional fields: an older relay has neither, and the page then behaves as before.
    const c = d.cancelled;
    T.cancelled = c && isNum(c.cercanias) && isNum(c.ld) ? { cercanias: c.cercanias, ld: c.ld, added: isNum(c.added) ? c.added : 0, partial: !!c.partial, items: Array.isArray(c.items) ? c.items : [] } : null;
    T.alerts = Array.isArray(d.alerts) ? d.alerts.filter((a) => a && typeof a.text === 'string') : null; T.alertsTotal = isNum(d.alerts_total) && T.alerts && d.alerts_total >= T.alerts.length ? d.alerts_total : (T.alerts ? T.alerts.length : 0); T.alertsError = !!d.alerts_error;
  } catch (_) { T.items = []; T.map = new Map(); T.err = true; T.cancelled = null; T.alerts = null; }
  finally { clearTimeout(kill); T.busy = false; T.loading = false; }
  trainChip(); if (T.panel) renderPanel(); radarSelCheck(); radarKick(); schedule(true);
  if (st.layers.trains && !document.hidden && !T.timer) T.timer = setTimeout(pollTrains, TRAIN_EVERY);
}
function setTrains(on) {
  if (on) scExit();
  st.layers.trains = on; clearTimeout(T.timer); T.timer = 0;
  if (on) { T.loading = true; T.items = []; T.map = new Map(); T.err = false; trainChip(); pollTrains(); radarKick(); } else { T.items = []; T.map = new Map(); radarSelCheck(); renderAttr(); T.cancelled = null; T.alerts = null; trainChip(); if (T.panel) { T.panel = false; renderPanel(); } schedule(true); }
}
document.addEventListener('visibilitychange', () => { if (!st.layers.trains) return; clearTimeout(T.timer); T.timer = 0; if (!document.hidden) pollTrains(); });
// Relay ids repeat across Cercanías núcleos (C4-71891 Bilbao, C1-71891 León), so glide, trail and selection key on id + trip.
const trainKey = (t) => t.id + '|' + (t.trip || '');
const lateTrain = (t) => isNum(t.delay) && t.delay >= 300;
const TRAIN_STATUS = { INCOMING_AT: 'Llegando a la estación', STOPPED_AT: 'Parado en la estación', IN_TRANSIT_TO: 'En camino a la siguiente parada' };
let RNOW = 0;
function stepTrain(it, now) { // linear glide from the previous dot to the new report over one poll interval
  const u = RM.matches ? 1 : Math.max(0, Math.min(1, (now - it.tp) / TRAIN_EVERY));
  it.x = it.x0 + (it.tx - it.x0) * u; it.y = it.y0 + (it.ty - it.y0) * u;
}
/* Pre-rendered marks: one canvas per colour/shape and per 10 degrees of heading, blitted axis-aligned (a rotated drawImage of 1,600 marks per frame
   is what makes software canvases slow). The 5 degree rounding of the heading is not visible at 14 px. */
const ANG = 36, SPR = { dpr: 0, p: new Map(), t: new Map() };
const angIdx = (rot) => Math.round((((rot % 6.2832) + 6.2832) % 6.2832) / 6.2832 * ANG) % ANG;
function mkSprite(size, paint) {
  const c = document.createElement('canvas'); c.width = c.height = Math.ceil(size * dpr);
  const g = c.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, dpr * size / 2, dpr * size / 2); g.lineJoin = 'round'; paint(g); return c;
}
function sprites(m, key, n, paint) {
  if (SPR.dpr !== dpr) { SPR.dpr = dpr; SPR.p.clear(); SPR.t.clear(); }
  let a = m.get(key); if (!a) { a = new Array(n); m.set(key, a); }
  return (i) => a[i] || (a[i] = paint(i));
}
function trainSprite(ld, col, rot) {
  const ai = rot == null ? ANG : angIdx(rot), get = sprites(SPR.t, ld + col, ANG + 1, (i) => mkSprite(30, (g) => {
    const r = ld ? 6 : 4.2;
    if (i < ANG) { g.save(); g.rotate(i / ANG * 6.2832); g.beginPath(); g.moveTo(0, -r - 5); g.lineTo(r * 0.9 + 1, -r + 1); g.lineTo(-r * 0.9 - 1, -r + 1); g.closePath(); g.lineWidth = 2.6; g.strokeStyle = TH.halo; g.stroke(); g.fillStyle = col; g.fill(); g.restore(); }
    g.beginPath(); if (ld) g.rect(-r, -r, 2 * r, 2 * r); else g.arc(0, 0, r, 0, 6.2832);
    g.fillStyle = col; g.fill(); g.lineWidth = 1.5; g.strokeStyle = TH.halo; g.stroke();
  }));
  return get(ai);
}
function drawTrains() {
  if (HS.on || !st.layers.trains || !T.items.length) return;
  const now = RNOW, ph = phone();
  gT.setTransform(1, 0, 0, 1, 0, 0);
  for (const it of T.items) {
    stepTrain(it, now);
    const [x, y] = toScreen(it.x, it.y);
    if (x < -16 || y < -16 || x > W + 16 || y > H + 16 || (!ph && x > W - 372)) continue;
    const sp = trainSprite(it.t.net === 'ld' ? 1 : 0, lateTrain(it.t) ? TH.trainLate : TH.train, it.rot), h = sp.width / 2;
    const fade = Math.min(1, (now - it.born) / 900); if (fade < 1) gT.globalAlpha = fade;
    gT.drawImage(sp, Math.round(x * dpr - h), Math.round(y * dpr - h));
    if (fade < 1) gT.globalAlpha = 1;
  }
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
}
function trainDelayText(t) { const d = t.delay; return !isNum(d) ? 'retraso sin dato' : d < 60 ? 'a su hora' : `${NF0.format(Math.round(d / 60))} min de retraso`; }
function trainTip(t) {
  const kind = t.net === 'ld' ? 'Larga distancia' : 'Cercanías', name = t.label || t.trip;
  return `<b>${esc(name ? kind + ' ' + name : kind)}</b><span>${esc(trainDelayText(t))}</span>`;
}
/* live aircraft (adsb.lol through the public relay, airline callsigns only) and the shared radar: dead reckoning between polls,
   a 20 fps loop on the top canvas while a live layer is on, selection card with a trail of the past polls */
const PLANE_EVERY = 60000, /* the relay refreshes every 6 min: polling faster only spends Worker requests */ PL_MAX_EXTRAP = 480, /* spec said 3 min, raised on purpose: the relay refreshes adsb.lol every 6 min (cron + KV, 04-12) and a snapshot reaches the page up to ~7 min old, plus one 60 s poll: below 8 min planes would freeze at the end of every cycle */ KT = 0.514444, RADAR_MS = 45;
const PLANE = new Path2D('M0 -.5C.06 -.5 .09 -.3 .09 -.18L.5 .08L.5 .17L.09 .06L.07 .3L.2 .4L.2 .47L0 .42L-.2 .47L-.2 .4L-.07 .3L-.09 .06L-.5 .17L-.5 .08L-.09 -.18C-.09 -.3 -.06 -.5 0 -.5Z');
const planeColor = (a) => (a == null ? PL_LEG[0][0] : a < 10000 ? PL_LEG[1][0] : a < 20000 ? PL_LEG[2][0] : a < 30000 ? PL_LEG[3][0] : PL_LEG[4][0]);
const AIRLINES = { RYR: 'Ryanair', VLG: 'Vueling', IBE: 'Iberia', IBS: 'Iberia Express', AEA: 'Air Europa', ANE: 'Air Nostrum', EZY: 'easyJet', EJU: 'easyJet Europe', EZS: 'easyJet Switzerland', TAP: 'TAP Air Portugal', TVF: 'Transavia France', TRA: 'Transavia', EWG: 'Eurowings', BAW: 'British Airways', DLH: 'Lufthansa', AFR: 'Air France', KLM: 'KLM', SWR: 'Swiss', UAE: 'Emirates', QTR: 'Qatar Airways', THY: 'Turkish Airlines', BEL: 'Brussels Airlines', WZZ: 'Wizz Air', NAX: 'Norwegian', NOZ: 'Norwegian', VOE: 'Volotea', BCS: 'European Air Transport', IBB: 'Binter Canarias', NTR: 'Binter Canarias', AUI: 'Ukraine International', ITY: 'ITA Airways', AZA: 'ITA Airways', SAS: 'SAS', FIN: 'Finnair', AUA: 'Austrian', LOT: 'LOT Polish', TOM: 'TUI Airways', TUI: 'TUI fly', JAF: 'TUI fly Belgium', EXS: 'Jet2', DAL: 'Delta', AAL: 'American Airlines', UAL: 'United', ELY: 'El Al', RAM: 'Royal Air Maroc', DAH: 'Air Algérie', MSR: 'EgyptAir', ETD: 'Etihad', UPS: 'UPS', FDX: 'FedEx', GEC: 'Lufthansa Cargo', PVG: 'Privilege Style', SWT: 'Swiftair', WFL: 'Fly Air Europa', ABR: 'ASL Airlines', LGL: 'Luxair', EIN: 'Aer Lingus', CFE: 'BA CityFlyer', VIR: 'Virgin Atlantic', CLX: 'Cargolux', ENT: 'Enter Air', LDM: 'Laudamotion', BTI: 'airBaltic', TAR: 'Tunisair', ICE: 'Icelandair', HVN: 'Vietnam Airlines', SXS: 'SunExpress', PGT: 'Pegasus', CPA: 'Cathay Pacific' };
// the relay lets any ICAO operator callsign through; business-jet operators are not airline flights
const BIZJET = new Set(['NJE', 'EJM', 'LXJ', 'VJT', 'XAJ', 'TVJ', 'GJT', 'FPG']);
const airlineOf = (cs) => (/^[A-Z]{3}\d/.test(cs) ? AIRLINES[cs.slice(0, 3)] || null : null);
const COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'];
const compass = (deg) => COMPASS[Math.round((((deg % 360) + 360) % 360) / 45) % 8];
function stepPlane(it, now) {
  const el = RM.matches ? it.age0 : Math.min(PL_MAX_EXTRAP, it.age0 + (now - it.tp) / 1000), tx = it.tx + it.vx * el, ty = it.ty + it.vy * el;
  const u = RM.matches ? 1 : Math.min(1, (now - it.tp) / 1000), e = u * (2 - u); // ease-out glide of ~1 s onto the corrected track
  it.x = it.x0 + (tx - it.x0) * e; it.y = it.y0 + (ty - it.y0) * e;
}
async function pollPlanes() {
  P.timer = 0; if (!st.layers.planes || document.hidden || P.busy) return;
  P.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 15000);
  try {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const proj = await PROJ_P;
    // Test hook: localStorage.flightsFixture = '<JSON of a /flights response>' replaces the fetch.
    let fx = null; try { fx = localStorage.getItem('flightsFixture'); } catch (_) { /* storage blocked */ }
    let d;
    if (fx) d = JSON.parse(fx);
    else {
      const r = await fetch(`${liveUrl()}/flights`, { signal: ctl.signal, cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      d = await r.json();
    }
    if (!d || !Array.isArray(d.flights)) throw new Error('bad payload');
    const out = [], map = new Map(), tp = performance.now(), up = Date.parse(d.updated), age0 = isNum(up) ? Math.max(0, Math.min(PL_MAX_EXTRAP, (Date.now() - up) / 1000)) : 0;
    for (const f of d.flights) {
      if (!f || typeof f.id !== 'string' || !isNum(f.lat) || !isNum(f.lon) || proj.hidden(f.lon, f.lat) || map.has(f.id) || BIZJET.has(f.id.slice(0, 3))) continue;
      const [wx, wy] = proj.project(f.lon, f.lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y)) continue;
      const prev = P.map.get(f.id), gs = isNum(f.gs_kt) ? f.gs_kt : 0;
      let rot = prev ? prev.rot : 0, vx = 0, vy = 0;
      if (isNum(f.track)) { // heading and speed in box units come from a short projected step (any projection rotation is honoured); a step that crosses into the Canarias inset (or out of it) gives a jump, so it is checked against the opposite step and dropped
        const stepM = 3000, br = f.track * Math.PI / 180, kx = 111320 * Math.cos(f.lat * Math.PI / 180);
        const at = (sg) => { const [wx1, wy1] = proj.project(f.lon + sg * stepM * Math.sin(br) / kx, f.lat + sg * stepM * Math.cos(br) / 111320), [x1, y1] = toBox(wx1, wy1); return [x1 - x, y1 - y]; };
        const [dx, dy] = at(1), [bx, by] = at(-1), dl = Math.hypot(dx, dy), bl = Math.hypot(bx, by);
        if (isNum(dx) && isNum(dy) && isNum(bx) && isNum(by) && dl > 0 && Math.abs(dl - bl) <= 0.1 * dl) {
          rot = Math.atan2(dx, -dy);
          if (gs >= 20) { const m = gs * KT / stepM; vx = dx * m; vy = dy * m; }
        }
      }
      const hist = prev ? prev.hist.slice(-9) : []; if (prev && (x !== prev.tx || y !== prev.ty)) hist.push([prev.tx, prev.ty]);
      const el0 = Math.min(PL_MAX_EXTRAP, age0), sx = x + vx * el0, sy = y + vy * el0;
      const it = { x: prev ? prev.x : sx, y: prev ? prev.y : sy, x0: prev ? prev.x : sx, y0: prev ? prev.y : sy, tx: x, ty: y, vx, vy, rot, tp, age0, hist, f };
      out.push(it); map.set(f.id, it);
    }
    if (!st.layers.planes) return;
    P.items = out; P.map = map; P.err = false; P.updated = isNum(up) ? up : Date.now(); P.stale = d.stale === true;
  } catch (_) { if (!st.layers.planes) return; P.items = []; P.map = new Map(); P.err = true; }
  finally { clearTimeout(kill); P.busy = false; P.loading = false; }
  trainChip(); radarSelCheck(); radarKick(); schedule(true);
  if (st.layers.planes && !document.hidden && !P.timer) P.timer = setTimeout(pollPlanes, PLANE_EVERY);
}
function setPlanes(on) {
  if (on) scExit();
  st.layers.planes = on; clearTimeout(P.timer); P.timer = 0;
  if (on) { P.loading = true; P.items = []; P.map = new Map(); P.err = false; trainChip(); renderAttr(); pollPlanes(); radarKick(); }
  else { P.items = []; P.map = new Map(); radarSelCheck(); trainChip(); renderAttr(); schedule(true); }
}
document.addEventListener('visibilitychange', () => {
  if (st.layers.planes) { clearTimeout(P.timer); P.timer = 0; if (!document.hidden) pollPlanes(); }
  radarKick();
});
function planeSprite(col, rot) {
  return sprites(SPR.p, col, ANG, (i) => mkSprite(26, (g) => { g.rotate(i / ANG * 6.2832); g.scale(14, 14); g.lineWidth = 2.6 / 14; g.strokeStyle = TH.halo; g.stroke(PLANE); g.fillStyle = col; g.fill(PLANE); }))(angIdx(rot));
}
function drawPlanes(now) {
  if (HS.on || !st.layers.planes || !P.items.length) return;
  const ph = phone();
  gT.setTransform(1, 0, 0, 1, 0, 0);
  for (const it of P.items) {
    stepPlane(it, now);
    const [x, y] = toScreen(it.x, it.y);
    if (x < -14 || y < -14 || x > W + 14 || y > H + 14 || (!ph && x > W - 372)) continue;
    const sp = planeSprite(planeColor(it.f.alt_ft), it.rot), h = sp.width / 2;
    gT.drawImage(sp, Math.round(x * dpr - h), Math.round(y * dpr - h));
  }
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
}
const radarSelItem = () => (RS.sel ? (RS.sel.kind === 'plane' ? P.map : T.map).get(RS.sel.id) || null : null);
function radarSelCheck() {
  if (!RS.sel) return;
  const on = RS.sel.kind === 'plane' ? st.layers.planes : st.layers.trains;
  if (!on || !radarSelItem()) clearRadarSel(); else renderRadarCard();
}
function clearRadarSel() { if (!RS.sel) return; RS.sel = null; $('rcard').hidden = true; schedule(false); }
function setRadarSel(kind, id) { RS.sel = { kind, id }; $('rcard').dataset.at = ''; renderRadarCard(); schedule(false); }
function radarAt(px, py) {
  if (HS.on || SC.on) return null;
  const r = phone() ? 13 : 10; let best = null, bd = r * r;
  if (st.layers.trains) for (const it of T.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2; if (d < bd) { bd = d; best = { kind: 'train', id: it.key, it }; } }
  if (st.layers.planes) for (const it of P.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2; if (d <= bd) { bd = d; best = { kind: 'plane', id: it.f.id, it }; } }
  return best;
}
const ftText = (ft) => (ft == null ? 'En tierra' : `${NF0.format(Math.round(ft * 0.3048))} m (${NF0.format(ft)} ft)`);
function radarTip(rd) {
  if (rd.kind === 'train') return trainTip(rd.it.t);
  const f = rd.it.f, al = airlineOf(f.id);
  return `<b>${esc(f.id + (al ? ' · ' + al : ''))}</b><span>${esc(f.alt_ft == null ? 'En tierra' : NF0.format(Math.round(f.alt_ft * 0.3048)) + ' m')}${isNum(f.gs_kt) ? esc(' · ' + NF0.format(Math.round(f.gs_kt * 1.852)) + ' km/h') : ''}</span>`;
}
function renderRadarCard() {
  const it = radarSelItem(), el = $('rcard'); if (!it) return;
  const kv = (k, v) => `<li><span>${esc(k)}</span><b>${esc(v)}</b></li>`; let h;
  if (RS.sel.kind === 'plane') {
    const f = it.f, al = airlineOf(f.id), hd = isNum(f.track) ? `${NF0.format(Math.round(f.track))}° ${compass(f.track)}` : 'sin dato';
    h = `<div class="rc-h"><b>${esc(f.id)}</b><span>${esc(al || 'Aerolínea sin identificar')}</span></div><ul class="rc-kv">${kv('Aeronave', f.type || 'sin dato')}${kv('Altitud', ftText(f.alt_ft))}${kv('Velocidad', isNum(f.gs_kt) ? NF0.format(Math.round(f.gs_kt * 1.852)) + ' km/h' : 'sin dato')}${kv('Rumbo', hd)}</ul><p class="rc-s">Adsb.lol · se mueve entre actualizaciones</p>`;
  } else {
    const t = it.t, kind = t.net === 'ld' ? 'Larga distancia' : 'Cercanías', m = /^([A-Z]{1,2}\d{1,2}[A-Za-z]?)-(\d+)/.exec(t.label || '');
    h = `<div class="rc-h"><b>${esc(kind)}</b><span>${esc(m ? 'Línea ' + m[1] : 'Tren de Renfe')}</span></div><ul class="rc-kv">${kv('Tren', m ? m[2] : (t.label || '').replace(/-PLATF.*$/, '') || t.trip || 'sin dato')}${t.trip && m ? kv('Viaje', t.trip) : ''}${kv('Retraso', trainDelayText(t))}${kv('Estado', TRAIN_STATUS[t.status] || 'sin dato')}${it.rot != null ? kv('Rumbo', compass(it.rot * 180 / Math.PI)) : ''}</ul><p class="rc-s">Renfe · posición cada 30 s</p>`;
  }
  el.innerHTML = `<button class="rc-x" aria-label="Cerrar">×</button>` + h; el.hidden = false;
}
$('map').insertAdjacentHTML('beforeend', '<div class="rcard" id="rcard" role="dialog" aria-label="Detalle del tren o del avión" hidden></div>');
$('rcard').addEventListener('click', (e) => { if (e.target.closest('.rc-x')) clearRadarSel(); });
function placeCard(sx, sy) { // the card goes to the side that does not hide the selected item
  const el = $('rcard'); if (el.hidden) return;
  const cw = el.offsetWidth, ch = el.offsetHeight, ph = phone();
  const lo = ph ? 84 : 56, hi = H - (ph ? $('panel').offsetHeight + 8 : 12), x0 = ph ? 8 : 12;
  const cands = ph ? [[x0, 92]] : [[x0, 56], [x0, Math.round(H * 0.5)]];
  if (sy - 26 - ch >= lo) cands.push([x0, Math.round(sy - 26 - ch)]); // just above the item
  if (sy + 26 + ch <= hi) cands.push([x0, Math.round(sy + 26)]); // just below it
  const hits = (c) => sx > c[0] - 24 && sx < c[0] + cw + 24 && sy > c[1] - 24 && sy < c[1] + ch + 24;
  const cur = el.dataset.at ? el.dataset.at.split(',').map(Number) : null; if (cur && !hits(cur)) return; // keep the side while it is clear: the card must not hop around
  const gap = (c) => Math.hypot(Math.max(c[0] - sx, 0, sx - (c[0] + cw)), Math.max(c[1] - sy, 0, sy - (c[1] + ch))); // distance from the item to the card box
  let pick = cands[0];
  const clear = cands.find((c) => !hits(c));
  if (clear) pick = clear;
  else { // nothing is clear: take the side that covers the item least; on a phone the other side is the bottom edge above the sheet
    if (ph) cands.push([x0, lo], [x0, Math.max(lo, Math.round(hi - ch))]);
    pick = cands.reduce((a, c) => (gap(c) > gap(a) ? c : a));
  }
  const key = pick[0] + ',' + pick[1];
  if (el.dataset.at !== key) { el.dataset.at = key; el.style.left = pick[0] + 'px'; el.style.top = pick[1] + 'px'; }
}
function drawRadar(now) {
  RNOW = now;
  const sel = HS.on ? null : radarSelItem(), kind = RS.sel && RS.sel.kind;
  if (sel) {
    if (kind === 'plane') stepPlane(sel, now); else stepTrain(sel, now);
    const col = kind === 'plane' ? planeColor(sel.f.alt_ft) : lateTrain(sel.t) ? TH.trainLate : TH.train;
    const pts = sel.hist.map((q) => toScreen(q[0], q[1])); pts.push(toScreen(sel.x, sel.y));
    if (pts.length > 1) {
      gT.setTransform(dpr, 0, 0, dpr, 0, 0); gT.lineJoin = 'round'; gT.lineCap = 'round';
      for (const [w, c] of [[5, TH.halo], [2.4, col]]) { gT.beginPath(); pts.forEach((q, i) => (i ? gT.lineTo(q[0], q[1]) : gT.moveTo(q[0], q[1]))); gT.lineWidth = w; gT.strokeStyle = c; gT.stroke(); }
    }
  }
  drawTrains(); drawPlanes(now);
  if (sel) {
    const [x, y] = toScreen(sel.x, sel.y);
    gT.setTransform(dpr, 0, 0, dpr, 0, 0);
    gT.beginPath(); gT.arc(x, y, 13, 0, 6.2832); gT.lineWidth = 4.5; gT.strokeStyle = TH.halo; gT.stroke(); gT.lineWidth = 2; gT.strokeStyle = css('--ink', '#16211f'); gT.stroke();
    placeCard(x, y);
  }
}
const RD = { raf: 0, last: 0, ms: 0, n: 0 }, RM = matchMedia('(prefers-reduced-motion: reduce)');
/* Reduced motion: no frame loop; each vehicle jumps to its latest position and is repainted only when data arrives or the map moves. */
const radarActive = () => (st.layers.planes || st.layers.trains) && !document.hidden && !HS.on && !SC.on && !RM.matches;
function radarLoop(ts) {
  RD.raf = 0; if (!radarActive()) return;
  RD.raf = requestAnimationFrame(radarLoop);
  if (ts - RD.last < Math.max(RADAR_MS, RD.ms * 2) || raf) return; RD.last = ts; // a slow canvas lowers the frame rate instead of freezing the page
  const t0 = performance.now(); drawTop(); const dt = performance.now() - t0;
  RD.ms = RD.ms ? RD.ms * 0.9 + dt * 0.1 : dt; RD.n++;
  try { if (localStorage.getItem('radarDebug') === '1') document.documentElement.dataset.radarMs = RD.ms.toFixed(2) + ',' + RD.n; } catch (_) { /* storage blocked */ }
}
function radarKick() { if (!RD.raf && radarActive()) RD.raf = requestAnimationFrame(radarLoop); }
/* fuel layer: stations of the relay /fuel (MITECO, CC BY 4.0) drawn on the top canvas (11k points, no DOM markers), coloured by gasóleo A
   in 5 quantile classes; dots show from zoom 2, below that only the chip with the national mean */
const FUEL_EVERY = 30 * 60 * 1000, FUEL_MIN_K = 2, FUEL_COLORS = ['#2a9d8f', '#8cb369', '#e9c46a', '#f4a261', '#c1121f'];
const FU = { items: [], d: null, q: [], min: 0, max: 0, err: false, loading: false, timer: 0, busy: false, zoomed: false };
const EUR3 = (v) => NF3.format(v);
const fuelRange = () => `Gasóleo A hoy: <b>${esc(EUR3(FU.min))} – ${esc(EUR3(FU.max))} €/l</b> <span class="fu-sw">${FUEL_COLORS.map((c) => `<i style="background:${c}"></i>`).join('')}</span>`;
function fuelChip() {
  if (noteBusy()) return;
  const el = $('note');
  if (SC.on) return; // census sections show no dots: the note belongs to the sections mode
  if (st.layers.trains || st.layers.planes) { trainChip(); return; }
  if (!st.layers.fuel) { if (!HS.on) { el.hidden = true; el.textContent = ''; } return; }
  el.hidden = false; el.classList.remove('click'); el.removeAttribute('role'); el.removeAttribute('tabindex'); el.removeAttribute('aria-label');
  if (FU.err) el.textContent = 'Los precios no llegan ahora.';
  else if (FU.loading || !FU.d) el.textContent = 'Cargando precios…';
  else if (view.k >= FUEL_MIN_K) el.innerHTML = fuelRange();
  else { const m = FU.d.nation && FU.d.nation.gasoleoA_mean; el.textContent = isNum(m) ? (phone() ? `Gasóleo A hoy: media ${EUR3(m)} €/l · haz zoom` : `Gasóleo A hoy: media de España ${EUR3(m)} €/l · acerca el mapa para ver las gasolineras`) : 'Acerca el mapa para ver las gasolineras'; }
}
async function pollFuel() {
  FU.timer = 0; if (!st.layers.fuel || document.hidden || FU.busy) return;
  FU.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 20000);
  try {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const proj = await PROJ_P;
    const r = await fetch(`${liveUrl()}/fuel`, { signal: ctl.signal, cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!Array.isArray(d.stations) || !d.stations.length) throw new Error('bad payload');
    const out = [], gs = [];
    for (const s of d.stations) {
      const [lat, lon, g, p, prov] = s;
      if (!isNum(lat) || !isNum(lon) || proj.hidden(lon, lat)) continue;
      const [wx, wy] = proj.project(lon, lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y)) continue;
      out.push({ x, y, g: isNum(g) ? g : null, p: isNum(p) ? p : null }); if (isNum(g)) gs.push(g);
    }
    if (!gs.length) throw new Error('no prices');
    gs.sort((a, b) => a - b);
    FU.q = [0.2, 0.4, 0.6, 0.8].map((q) => gs[Math.floor(q * gs.length)]); FU.min = gs[0]; FU.max = gs[gs.length - 1];
    for (const it of out) it.c = it.g == null ? -1 : FU.q.filter((b) => it.g >= b).length;
    FU.items = out; FU.d = d; FU.err = false;
  } catch (_) { FU.items = []; FU.d = null; FU.err = true; }
  finally { clearTimeout(kill); FU.busy = false; FU.loading = false; }
  fuelChip(); renderAttr(); schedule(true); // full redraw: the chip width changed, labels must be placed again
  if (st.sel != null && !HS.on && !SC.on) renderPanel();
  if (st.layers.fuel && !document.hidden && !FU.timer) FU.timer = setTimeout(pollFuel, FUEL_EVERY);
}
function setFuel(on) {
  if (on) scExit();
  st.layers.fuel = on; clearTimeout(FU.timer); FU.timer = 0; FU.err = false;
  if (on) { FU.loading = true; FU.items = []; FU.d = null; fuelChip(); pollFuel(); } else { FU.items = []; FU.d = null; fuelChip(); schedule(false); if (st.sel != null && !HS.on && !SC.on) renderPanel(); }
  renderAttr();
}
document.addEventListener('visibilitychange', () => { if (!st.layers.fuel) return; clearTimeout(FU.timer); FU.timer = 0; if (!document.hidden) pollFuel(); });
function drawFuel() {
  if (HS.on || !st.layers.fuel || !FU.items.length) return;
  if ((view.k >= FUEL_MIN_K) !== FU.zoomed) { FU.zoomed = view.k >= FUEL_MIN_K; fuelChip(); }
  if (view.k < FUEL_MIN_K) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372, by = [[], [], [], [], [], []];
  for (const it of FU.items) {
    const [x, y] = toScreen(it.x, it.y);
    if (x < -4 || y < -4 || x > lim || y > H + 4) continue;
    by[it.c + 1].push(x, y);
  }
  const r = view.k >= 6 ? 3.2 : 2.4;
  for (let c = 0; c < 6; c++) {
    const a = by[c]; if (!a.length) continue;
    gT.beginPath(); for (let i = 0; i < a.length; i += 2) { gT.moveTo(a[i] + r, a[i + 1]); gT.arc(a[i], a[i + 1], r, 0, 6.2832); }
    gT.globalAlpha = 0.85; gT.fillStyle = c === 0 ? '#8a8f8d' : FUEL_COLORS[c - 1]; gT.fill();
  }
  gT.globalAlpha = 1;
}
function fuelAt(px, py) {
  if (HS.on || !st.layers.fuel || view.k < FUEL_MIN_K || !FU.items.length) return null; let best = null, bd = 25;
  for (const it of FU.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2; if (d < bd) { bd = d; best = it; } }
  return best;
}
const fuelTip = (it) => `<b>${esc(it.g != null ? 'Gasóleo A ' + EUR3(it.g) + ' €/l' : 'Gasóleo A sin precio')}</b><span>${esc(it.p != null ? 'Gasolina 95 ' + EUR3(it.p) + ' €/l' : 'Gasolina 95 sin precio')}</span>`;
function fuelLine(prov) {
  if (!st.layers.fuel || !FU.d || !FU.d.by_province) return '';
  const bp = FU.d.by_province[String(prov).padStart(2, '0')], nm = FU.d.nation && FU.d.nation.gasoleoA_mean;
  if (!bp || !isNum(bp.gasoleoA_mean)) return '';
  return `<p class="cap m-extra m-fuel">Media de su provincia hoy: gasóleo A ${esc(EUR3(bp.gasoleoA_mean))} €/l${isNum(nm) ? ` (España ${esc(EUR3(nm))})` : ''}</p>`;
}
function fuelAttr() {
  if (!st.layers.fuel || SC.on) return '';
  if (FU.err) return 'Precios de carburantes: los datos no llegan ahora.';
  return 'Precios: Ministerio para la Transición Ecológica y el Reto Demográfico (CC BY 4.0)' + (FU.d && FU.d.updated ? ', ' + FU.d.updated : '') + '.';
}
/* stations layer: every station of Renfe's static GTFS (estaciones.json, CC BY 4.0), fetched when the layer is turned on. More than 500 points,
   so they are drawn on the top canvas like the petrol stations (no DOM markers); the file has lon/lat and is projected here */
const ST = { items: [], data: null, p: null, err: false };
async function stationsLoad() {
  if (ST.p) return ST.p;
  ST.p = (async () => {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const [proj, r] = await Promise.all([PROJ_P, fetch(dataURL('../data/estaciones.json'))]);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json(), nu = d.nucleos || [], ld = (d.meta && d.meta.ld_label) || 'Larga y Media Distancia', out = [];
    if (!Array.isArray(d.items) || !d.items.length) throw new Error('bad payload');
    for (const [n, lon, lat, l, cs] of d.items) {
      if (!isNum(lon) || !isNum(lat) || proj.hidden(lon, lat)) continue;
      const [wx, wy] = proj.project(lon, lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y)) continue;
      out.push({ x, y, n, s: [...(cs || []).map((c) => 'Cercanías de ' + nu[c]), ...(l ? [ld] : [])].join(' · ') });
    }
    ST.items = out; ST.data = d; ST.err = false;
  })().catch((e) => { ST.p = null; ST.err = true; throw e; });
  return ST.p;
}
function setStations(on) {
  if (on) scExit();
  st.layers.stations = on; ST.err = false;
  if (on) stationsLoad().then(() => { renderAttr(); schedule(false); }).catch(() => { renderAttr(); if (st.layers.stations) layerFailed('stations'); });
  else schedule(false);
  renderAttr();
}
function drawStations() {
  if (HS.on || !st.layers.stations || !ST.items.length) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372, a = view.k >= 4 ? 4 : view.k >= 2 ? 3 : 2.2;
  gT.fillStyle = '#1d4e89'; gT.strokeStyle = TH.halo; gT.lineWidth = 1;
  for (const it of ST.items) {
    const [x, y] = toScreen(it.x, it.y);
    if (x < -4 || y < -4 || x > lim || y > H + 4) continue;
    gT.fillRect(x - a, y - a, 2 * a, 2 * a); gT.strokeRect(x - a, y - a, 2 * a, 2 * a);
  }
}
function stationAt(px, py) {
  if (HS.on || !st.layers.stations || !ST.items.length) return null; let best = null, bd = phone() ? 100 : 49;
  for (const it of ST.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2; if (d < bd) { bd = d; best = it; } }
  return best;
}
const stationTip = (it) => `<b>${esc(it.n)}</b><span>${esc(it.s)}</span>`;
function pointTipAt(px, py) { const s = stationAt(px, py); if (s) return stationTip(s); const r = radarPtAt(px, py); if (r) return radarPtTip(r); const ed = edarAt(px, py); if (ed) return edarTip(ed); const bn = banoAt(px, py); if (bn) return banoTip(bn); const cg = chargerAt(px, py); if (cg) return chargerTip(cg); const f = fuelAt(px, py); if (f) return fuelTip(f); const q = quakeAt(px, py); if (q) return quakeTip(q); const ga = gdacsAt(px, py); if (ga) return gdacsTip(ga); const fi = fireAt(px, py); if (fi) return fireTip(fi); const ai = aireAt(px, py); if (ai) return aireTip(ai); const tf = trafficAt(px, py); return tf ? trafficTip(tf) : null; } // station first: there are fewer and they are bigger
function stationsAttr() {
  if (!st.layers.stations || SC.on) return '';
  if (ST.err) return 'Estaciones de tren: los datos no llegan ahora.';
  return (ST.data && ST.data.meta && ST.data.meta.attribution) || 'Estaciones de tren: GTFS estático de Renfe (CC BY 4.0).';
}
/* chargers layer: the electric vehicle charging sites of the MITERD (recarga.json, CC BY 4.0), fetched when the layer is turned on.
   12 thousand points, so they are drawn on the top canvas in two batches (one path per colour, no stroke per point); the file has lon/lat and is projected here.
   Items are [lon, lat, operator, municipality, kW, points, connectors]; the two names are indexes into `operators` and `municipalities` */
const CG = { items: [], data: null, p: null, err: false };
const numEs = (v) => (Math.round(v * 10) / 10).toString().replace('.', ',');
async function chargersLoad() {
  if (CG.p) return CG.p;
  CG.p = (async () => {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const [proj, r] = await Promise.all([PROJ_P, fetch(dataURL('../data/recarga.json'))]);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json(), out = [];
    if (!Array.isArray(d.items) || !d.items.length || !Array.isArray(d.operators) || !Array.isArray(d.municipalities)) throw new Error('bad payload');
    for (const [lon, lat, op, mu, kw, pts, con] of d.items) {
      if (!isNum(lon) || !isNum(lat) || proj.hidden(lon, lat)) continue;
      const [wx, wy] = proj.project(lon, lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y)) continue;
      out.push({ x, y, f: kw != null && kw >= 50 ? 1 : 0, n: d.operators[op] || '', s: [d.municipalities[mu] || '', kw != null ? 'hasta ' + numEs(kw) + ' kW' : '', pts + (pts === 1 ? ' punto' : ' puntos'), con + (con === 1 ? ' conector' : ' conectores')].filter(Boolean).join(' · ') });
    }
    CG.items = out; CG.data = d; CG.err = false;
  })().catch((e) => { CG.p = null; CG.err = true; throw e; });
  return CG.p;
}
function setChargers(on) {
  if (on) scExit();
  st.layers.chargers = on; CG.err = false;
  if (on) chargersLoad().then(() => { renderAttr(); schedule(false); }).catch(() => { renderAttr(); if (st.layers.chargers) layerFailed('chargers'); });
  else schedule(false);
  renderAttr();
}
function drawChargers() {
  if (HS.on || !st.layers.chargers || !CG.items.length) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372, a = view.k >= 4 ? 3.6 : view.k >= 2 ? 2.8 : 2;
  gT.lineWidth = 0.8; gT.strokeStyle = css('--halo', '#fff'); const dark = document.documentElement.dataset.theme === 'dark'; // dark theme: light greens on the dark halo
  for (const fast of [0, 1]) {
    const r = fast ? a + 1 : a;
    gT.fillStyle = dark ? (fast ? '#b7f7d9' : '#3ddc97') : (fast ? '#0b6b3a' : '#2f9e6e'); gT.beginPath();
    for (const it of CG.items) {
      if (it.f !== fast) continue;
      const [x, y] = toScreen(it.x, it.y);
      if (x < -5 || y < -5 || x > lim || y > H + 5) continue;
      gT.moveTo(x + r, y); gT.arc(x, y, r, 0, 6.2832);
    }
    gT.fill(); gT.stroke();
  }
}
function chargerAt(px, py) {
  if (HS.on || !st.layers.chargers || !CG.items.length) return null; let best = null, bd = phone() ? 100 : 49;
  for (const it of CG.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2; if (d < bd) { bd = d; best = it; } }
  return best;
}
const chargerTip = (it) => `<b>${esc(it.n)}</b><span>${esc(it.s)}</span>`;
function chargersAttr() {
  if (!st.layers.chargers || SC.on) return '';
  if (CG.err) return 'Puntos de recarga: los datos no llegan ahora.';
  const m = CG.data && CG.data.meta;
  return (m && m.attribution) || 'Puntos de recarga: MITERD, Punto de Acceso Nacional (CC BY 4.0).';
}
/* radars layer: the fixed speed cameras and average-speed sections of the DGT (radares.json, CC BY), fetched when the layer is turned on.
   737 points, so they are drawn on the top canvas like the stations; the file has lon/lat and is projected here. No Cataluña, no País Vasco: the note says so */
const RP = { items: [], data: null, p: null, err: false };
const kmTxt = (v) => (Math.round(v * 10) / 10).toString().replace('.', ',');
async function radarsLoad() {
  if (RP.p) return RP.p;
  RP.p = (async () => {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const [proj, r] = await Promise.all([PROJ_P, fetch(dataURL('../data/radares.json'))]);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json(), kinds = d.kinds || ['Radar fijo', 'Radar de tramo'], out = [];
    if (!Array.isArray(d.items) || !d.items.length) throw new Error('bad payload');
    for (const [road, lon, lat, k, km, kmEnd, dir] of d.items) {
      if (!isNum(lon) || !isNum(lat) || proj.hidden(lon, lat)) continue;
      const [wx, wy] = proj.project(lon, lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y)) continue;
      out.push({ x, y, n: road, k: k ? 1 : 0, s: [kinds[k ? 1 : 0], 'km ' + kmTxt(km) + (kmEnd != null ? ' a ' + kmTxt(kmEnd) : ''), ...(dir ? ['sentido ' + dir] : [])].join(' · ') });
    }
    RP.items = out; RP.data = d; RP.err = false;
  })().catch((e) => { RP.p = null; RP.err = true; throw e; });
  return RP.p;
}
function setRadars(on) {
  if (on) scExit();
  st.layers.radars = on; RP.err = false;
  if (on) radarsLoad().then(() => { renderAttr(); schedule(false); }).catch(() => { renderAttr(); if (st.layers.radars) layerFailed('radars'); });
  else schedule(false);
  renderAttr();
}
function drawRadars() {
  if (HS.on || !st.layers.radars || !RP.items.length) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372, a = view.k >= 4 ? 4.5 : view.k >= 2 ? 3.5 : 2.6;
  gT.lineWidth = 1; gT.strokeStyle = '#fff';
  for (const it of RP.items) {
    const [x, y] = toScreen(it.x, it.y);
    if (x < -5 || y < -5 || x > lim || y > H + 5) continue;
    gT.fillStyle = it.k ? '#6d28d9' : '#b91c1c'; gT.beginPath();
    if (it.k) { gT.moveTo(x, y - a - 1); gT.lineTo(x + a + 1, y); gT.lineTo(x, y + a + 1); gT.lineTo(x - a - 1, y); gT.closePath(); } else gT.arc(x, y, a, 0, 6.2832);
    gT.fill(); gT.stroke();
  }
}
function radarPtAt(px, py) {
  if (HS.on || !st.layers.radars || !RP.items.length) return null; let best = null, bd = phone() ? 100 : 49;
  for (const it of RP.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2; if (d < bd) { bd = d; best = it; } }
  return best;
}
const radarPtTip = (it) => `<b>${esc(it.n)}</b><span>${esc(it.s)}</span>`;
function radarsAttr() {
  if (!st.layers.radars || SC.on) return '';
  if (RP.err) return 'Radares de la DGT: los datos no llegan ahora.';
  const m = RP.data && RP.data.meta;
  return ((m && m.attribution) || 'Radares: DGT, Punto de Acceso Nacional (CC BY).') + ' ' + ((m && m.note) || 'La DGT no cubre Cataluña ni el País Vasco.');
}
/* bathing-water layer (bano) and wastewater-plant layer (edar): MITECO files (aguas_bano.json, depuradoras.json), fetched once when the layer is turned on.
   Same projection, hit radius and Canary Islands box as radars; dots on the top canvas. Credit = the file's meta.attribution, only while the layer is on */
const BA = { items: [], data: null, p: null, err: false }, ED = { items: [], data: null, p: null, err: false };
async function areaLoad(S, file, mk) {
  if (S.p) return S.p;
  S.p = (async () => {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const [proj, r] = await Promise.all([PROJ_P, fetch(dataURL('../data/' + file))]);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json(), out = [];
    if (!Array.isArray(d.items) || !d.items.length) throw new Error('bad payload');
    for (const row of d.items) {
      const lon = row[2], lat = row[3];
      if (!isNum(lon) || !isNum(lat) || proj.hidden(lon, lat)) continue;
      const [wx, wy] = proj.project(lon, lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y)) continue;
      out.push({ x, y, ...mk(row, d) });
    }
    S.items = out; S.data = d; S.err = false;
  })().catch((e) => { S.p = null; S.err = true; throw e; });
  return S.p;
}
const banoLoad = () => areaLoad(BA, 'aguas_bano.json', (r, d) => ({ n: r[1], t: (d.types || ['costa', 'rio', 'lago', 'transicion'])[r[4]] || 'costa' }));
const edarLoad = () => areaLoad(ED, 'depuradoras.json', (r, d) => ({ n: r[1], ld: r[4], cp: r[5], sz: (d.sizes || [])[r[6]] || null, tr: (d.treatments || ['primario', 'secundario', 'mas_riguroso'])[r[7]] || null, bad: r[8] }));
function setBano(on) {
  if (on) scExit();
  st.layers.bano = on; BA.err = false;
  if (on) banoLoad().then(() => { renderAttr(); schedule(false); }).catch(() => { renderAttr(); if (st.layers.bano) layerFailed('bano'); });
  else schedule(false);
  renderAttr();
}
function setEdar(on) {
  if (on) scExit();
  st.layers.edar = on; ED.err = false;
  if (on) edarLoad().then(() => { renderAttr(); schedule(false); }).catch(() => { renderAttr(); if (st.layers.edar) layerFailed('edar'); });
  else schedule(false);
  renderAttr();
}
function drawAreaDots(S, key, col) {
  if (HS.on || !st.layers[key] || !S.items.length) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372, a = view.k >= 4 ? 4.5 : view.k >= 2 ? 3.5 : 2.6;
  gT.lineWidth = 1; gT.strokeStyle = '#fff'; gT.fillStyle = col;
  for (const it of S.items) {
    const [x, y] = toScreen(it.x, it.y);
    if (x < -5 || y < -5 || x > lim || y > H + 5) continue;
    gT.beginPath(); gT.arc(x, y, a, 0, 6.2832); gT.fill(); gT.stroke();
  }
}
const drawBano = () => drawAreaDots(BA, 'bano', '#1aa7b5');
const drawEdar = () => drawAreaDots(ED, 'edar', '#6f8f3a');
function areaPtAt(S, key, px, py) {
  if (HS.on || !st.layers[key] || !S.items.length) return null; let best = null, bd = phone() ? 100 : 49;
  for (const it of S.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2; if (d < bd) { bd = d; best = it; } }
  return best;
}
const banoAt = (px, py) => areaPtAt(BA, 'bano', px, py), edarAt = (px, py) => areaPtAt(ED, 'edar', px, py);
const BANO_TYPE = { costa: 'Zona de baño costera', rio: 'Zona de baño de río', lago: 'Zona de baño de lago', transicion: 'Zona de baño de transición (estuario)' };
const banoTip = (it) => `<b>${esc(it.n)}</b><span>${esc(BANO_TYPE[it.t] || BANO_TYPE.costa)}</span><span>Censo de 2025 (MITECO)</span>`;
const EDAR_TREAT = { primario: 'primario', secundario: 'secundario', mas_riguroso: 'más riguroso (elimina nitrógeno o fósforo)' };
const heTxt = (v) => (isNum(v) ? NF0.format(v) + ' h.e.' : 'sin dato');
const edarTip = (it) => `<b>${esc(it.n)}</b>` + (it.sz ? `<span>Tamaño: ${esc(it.sz)}</span>` : '') + `<span>Carga que recibe: ${heTxt(it.ld)} · capacidad: ${heTxt(it.cp)}</span>`
  + `<span>Tratamiento: ${esc(EDAR_TREAT[it.tr] || 'sin dato')}</span><span>Rendimiento declarado (cuestionario 2023): ${it.bad === true ? 'insuficiente' : it.bad === false ? 'correcto' : 'sin dato'}</span>`;
function banoAttr() {
  if (!st.layers.bano || SC.on) return '';
  if (BA.err) return 'Zonas de baño: los datos no llegan ahora.';
  const m = BA.data && BA.data.meta;
  return (m && m.attribution) || 'Zonas de baño: MITECO, censo de 2025.';
}
function edarAttr() {
  if (!st.layers.edar || SC.on) return '';
  if (ED.err) return 'Depuradoras: los datos no llegan ahora.';
  const m = ED.data && ED.data.meta;
  return (m && m.attribution) || 'Depuradoras: MITECO, cuestionario 2023.';
}
/* quakes layer: earthquakes of the last 10 days of the IGN through the relay /quakes (licence compatible with CC BY 4.0), fetched only when the layer is turned on
   (and again when it is turned on after 5 min). One circle per event on the top canvas: radius by magnitude, colour by age (last 24 h strongest). Same projection
   as radars and stations, so the Canary Islands sit in their box */
const QUAKE_TTL = 5 * 60 * 1000, QK = { items: [], d: null, at: 0, err: false, busy: false };
const quakeR = (m) => (2.4 + 2.2 * Math.sqrt(Math.max(0, m - 1.5))) * (view.k >= 4 ? 1.25 : 1);
const quakeBand = (t) => { const h = (Date.now() - t) / 3600000; return h < 24 ? 0 : h < 96 ? 1 : 2; };
async function quakesLoad() {
  if (QK.busy) return;
  QK.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 20000);
  try {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const proj = await PROJ_P;
    const r = await fetch(`${liveUrl()}/quakes`, { signal: ctl.signal, cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!d || !Array.isArray(d.quakes)) throw new Error('bad payload');
    const out = [];
    for (const [lon, lat, mag, dep, iso, place] of d.quakes) {
      const t = Date.parse(iso);
      if (!isNum(lon) || !isNum(lat) || !isNum(mag) || !isNum(t) || proj.hidden(lon, lat)) continue;
      const [wx, wy] = proj.project(lon, lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y)) continue;
      out.push({ x, y, m: mag, dep: isNum(dep) ? dep : null, t, place: place ? String(place) : '' });
    }
    out.sort((a, b) => a.m - b.m); // the biggest are drawn last, on top
    QK.items = out; QK.d = d; QK.err = false; QK.at = Date.now();
  } catch (_) { QK.items = []; QK.d = null; QK.err = true; QK.at = 0; }
  finally { clearTimeout(kill); QK.busy = false; }
}
function setQuakes(on) {
  if (on) scExit();
  st.layers.quakes = on; QK.err = false;
  if (on && (!QK.at || Date.now() - QK.at > QUAKE_TTL)) quakesLoad().then(() => { renderAttr(); schedule(false); if (QK.err && st.layers.quakes) layerFailed('quakes'); });
  else schedule(false);
  renderAttr();
}
function drawQuakes() {
  if (HS.on || !st.layers.quakes || !QK.items.length) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372, now = Date.now(), alpha = [0.9, 0.7, 0.5];
  gT.lineWidth = 1; gT.strokeStyle = TH.halo;
  for (const it of QK.items) {
    const [x, y] = toScreen(it.x, it.y), r = quakeR(it.m);
    if (x < -r || y < -r || x > lim + r || y > H + r) continue;
    const b = quakeBand(it.t); gT.globalAlpha = alpha[b]; gT.fillStyle = TH.quake[b];
    gT.beginPath(); gT.arc(x, y, r, 0, 6.2832); gT.fill(); gT.globalAlpha = b === 0 ? 0.9 : 0.5; gT.stroke();
  }
  gT.globalAlpha = 1;
}
function quakeAt(px, py) {
  if (HS.on || !st.layers.quakes || !QK.items.length) return null; let best = null, bd = Infinity;
  for (const it of QK.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2, r = Math.max(quakeR(it.m) + 2, phone() ? 10 : 7); if (d <= r * r && d < bd) { bd = d; best = it; } }
  return best;
}
const quakeWhen = (t) => new Date(t).toLocaleString('es-ES', { timeZone: 'Europe/Madrid', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }) + ' hora peninsular';
const quakeTip = (it) => `<b>${esc(it.place || 'Sin localización')}</b><span>Magnitud ${esc(NF1.format(it.m))} · ${it.dep == null ? 'profundidad sin dato' : 'profundidad ' + esc(NF0.format(it.dep)) + ' km'}</span><span>${esc(quakeWhen(it.t))}</span>${QK.d && QK.d.stale ? '<span>Datos de hace un rato</span>' : ''}`;
function quakesAttr() {
  if (!st.layers.quakes || SC.on) return '';
  if (QK.err) return 'Terremotos: los datos no llegan ahora.';
  return 'Terremotos: Instituto Geográfico Nacional (IGN), licencia compatible con CC BY 4.0.' + (QK.items.length ? ' Tamaño: magnitud; color intenso: últimas 24 h.' : '') + (QK.d && QK.d.stale ? ' Datos de hace un rato.' : '');
}
/* fires layer: active fire hotspots of the last 24 h (NASA FIRMS, VIIRS 375 m) through the relay /firms, fetched only when the layer is turned on (and again when it is
   turned on after 30 min). The relay box also covers Morocco, Algeria, Portugal and France, so a point is kept ONLY when it falls inside the path of a Spanish municipality
   (the exact test of hitAt, without its nearest-centroid fallback); the municipality is kept for the tooltip. If the paths are not ready when the data arrives, the filter runs at draw time */
const FIRE_TTL = 30 * 60 * 1000, FR = { raw: [], items: null, d: null, at: 0, err: false, busy: false };
const FIRE_CONF = { l: 'baja', n: 'nominal', h: 'alta' }, FIRE_RANK = { l: 0, n: 1, h: 2 };
const fireStamp = (date, hhmm) => { // UTC acquisition instant from "YYYY-MM-DD" and "HHMM"; NaN when either is malformed
  const m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(date || ''), h = /^([01]\d|2[0-3])([0-5]\d)$/.exec(hhmm || ''); if (!m || !h) return NaN;
  const t = Date.UTC(+m[1], +m[2] - 1, +m[3], +h[1], +h[2]); return new Date(t).getUTCDate() === +m[3] ? t : NaN;
};
const fireWhen = (t, now = Date.now()) => { const d = gdDay(t), hm = aiMadrid(t, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }); return (d === gdDay(now) ? `hoy a las ${hm}` : `el ${d} a las ${hm}`) + ' (hora peninsular)'; };
const fireR = (f) => (3.2 + Math.min(3, Math.sqrt(Math.max(0, isNum(f) ? f : 0)) * 0.45)) * (view.k >= 4 ? 1.25 : 1);
function fireMuni(x, y) { // the municipality whose path holds the point, -1 outside Spain
  for (let i = 0; i < N; i++) { const o = i * 4; if (x < BBOX[o] || x > BBOX[o + 2] || y < BBOX[o + 1] || y > BBOX[o + 3] || !PATHS[i]) continue; if (probe.isPointInPath(PATHS[i], x, y)) return i; }
  return -1;
}
function firesKeep() {
  if (FR.items || !PATHS) return;
  const out = [];
  for (const p of FR.raw) { const i = fireMuni(p.x, p.y); if (i >= 0) out.push(Object.assign({ i }, p)); }
  out.sort((a, b) => FIRE_RANK[a.c] - FIRE_RANK[b.c] || (a.frp || 0) - (b.frp || 0)); // high confidence last, so on top
  FR.items = out;
}
async function firesLoad() {
  if (FR.busy) return;
  FR.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 20000);
  try {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const proj = await PROJ_P;
    const r = await fetch(`${liveUrl()}/firms`, { signal: ctl.signal, cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!d || !d.meta || !Array.isArray(d.items)) throw new Error('bad payload');
    const raw = [];
    for (const [lon, lat, date, hhmm, c, frp] of d.items) {
      const t = fireStamp(date, hhmm);
      if (!isNum(lon) || !isNum(lat) || !isNum(t) || !(c in FIRE_CONF) || proj.hidden(lon, lat)) continue;
      const [wx, wy] = proj.project(lon, lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y)) continue;
      raw.push({ x, y, t, c, frp: isNum(frp) ? frp : null });
    }
    FR.raw = raw; FR.items = null; FR.d = d; FR.err = false; FR.at = Date.now(); firesKeep();
  } catch (_) { FR.raw = []; FR.items = null; FR.d = null; FR.err = true; FR.at = 0; }
  finally { clearTimeout(kill); FR.busy = false; }
}
function setFires(on) {
  if (on) scExit();
  st.layers.fires = on; FR.err = false;
  if (on && (!FR.at || Date.now() - FR.at > FIRE_TTL)) firesLoad().then(() => { renderAttr(); applyCapas(); schedule(false); if (FR.err && st.layers.fires) layerFailed('fires'); });
  else schedule(false);
  renderAttr();
}
function drawFires() {
  if (HS.on || !st.layers.fires) return; firesKeep(); if (!FR.items || !FR.items.length) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372;
  gT.lineWidth = 1; gT.strokeStyle = '#fff'; gT.fillStyle = '#e8590c'; gT.globalAlpha = 1;
  for (const it of FR.items) {
    const [x, y] = toScreen(it.x, it.y), r = fireR(it.frp);
    if (x < -r || y < -r || x > lim + r || y > H + r) continue;
    gT.beginPath(); gT.arc(x, y, r, 0, 6.2832); gT.fill(); gT.stroke();
  }
}
function fireAt(px, py) {
  if (HS.on || !st.layers.fires) return null; firesKeep(); if (!FR.items || !FR.items.length) return null; let best = null, bd = Infinity;
  for (const it of FR.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2, r = Math.max(fireR(it.frp) + 2, phone() ? 10 : 7); if (d <= r * r && d <= bd) { bd = d; best = it; } } // ties go to the later one, the one drawn on top
  return best;
}
function fireTip(it) {
  const m = ROWS[it.i], pv = PROV[m[2]];
  return `<b>Foco de calor detectado por satélite</b><span>${esc(m[1])}${pv ? ' (' + esc(pv.name) + ')' : ''}</span><span>${esc(fireWhen(it.t))}</span><span>Confianza: ${FIRE_CONF[it.c]}</span>${it.frp != null ? `<span>Potencia radiativa: ${esc(NF1.format(it.frp))} MW</span>` : ''}<span>No todos los focos son incendios (también industria o quemas).</span>${FR.d && FR.d.stale ? '<span>Datos de hace un rato</span>' : ''}`;
}
function firesAttr() {
  if (!st.layers.fires || SC.on) return '';
  if (FR.err) return 'Incendios: los datos no llegan ahora.';
  const m = FR.d && FR.d.meta;
  return ((m && m.attribution) || 'Incendios: NASA FIRMS (VIIRS 375 m, casi en tiempo real), sistema ESDIS de la NASA. Son focos de calor detectados por satélite: no todos son incendios.') + (FR.d && FR.d.stale ? ' Datos de hace un rato.' : '');
}
/* gdacs layer: disaster alerts of the last 30 days (GDACS, European Commission JRC and UN OCHA) through the relay /gdacs, fetched only when the layer is turned on
   (and again when it is turned on after 5 min). One triangle per event inside the drawn map, filled with the GDACS alert colour (a data colour, the same in both themes),
   with an outline of the theme; events already ended are hollow. Same projection as quakes, so events outside the map (a drought centred in Austria) are not drawn */
const GDACS_TTL = 5 * 60 * 1000, GD = { items: [], d: null, at: 0, err: false, busy: false };
const GD_COL = { green: '#3fae5a', orange: '#f28c28', red: '#d7263d' }, GD_LEVEL = { green: 'verde', orange: 'naranja', red: 'roja' };
const GD_TYPE = { EQ: 'Terremoto', TC: 'Ciclón tropical', FL: 'Inundación', VO: 'Volcán', DR: 'Sequía', WF: 'Incendio forestal' };
function inMapBox(x, y) { // the box of all the drawn municipalities, Canary Islands box included
  let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
  for (let o = 0; o < BBOX.length; o += 4) { if (BBOX[o] < a) a = BBOX[o]; if (BBOX[o + 1] < b) b = BBOX[o + 1]; if (BBOX[o + 2] > c) c = BBOX[o + 2]; if (BBOX[o + 3] > d) d = BBOX[o + 3]; }
  return x >= a && x <= c && y >= b && y <= d;
}
const gdR = () => 6.5 * (view.k >= 4 ? 1.25 : 1);
async function gdacsLoad() {
  if (GD.busy) return;
  GD.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 20000);
  try {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const proj = await PROJ_P;
    const r = await fetch(`${liveUrl()}/gdacs`, { signal: ctl.signal, cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!d || !Array.isArray(d.events)) throw new Error('bad payload');
    const out = [];
    for (const e of d.events) {
      const t0 = Date.parse(e && e.from), t1 = e && e.to ? Date.parse(e.to) : NaN;
      if (!e || !GD_COL[e.level] || !isNum(e.lon) || !isNum(e.lat) || !isNum(t0) || proj.hidden(e.lon, e.lat)) continue;
      const [wx, wy] = proj.project(e.lon, e.lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y) || !inMapBox(x, y)) continue; // a point outside the drawn map (a drought centred in Austria) is not drawn
      out.push({ x, y, type: String(e.type || ''), level: e.level, name: e.name ? String(e.name) : '', t0, t1: isNum(t1) ? t1 : null, url: /^https:\/\/www\.gdacs\.org\//.test(e.url || '') ? e.url : '' });
    }
    const rank = { green: 0, orange: 1, red: 2 };
    out.sort((a, b) => rank[a.level] - rank[b.level]); // red is drawn last, on top
    GD.items = out; GD.d = d; GD.err = false; GD.at = Date.now();
  } catch (_) { GD.items = []; GD.d = null; GD.err = true; GD.at = 0; }
  finally { clearTimeout(kill); GD.busy = false; }
}
function setGdacs(on) {
  if (on) scExit();
  st.layers.gdacs = on; GD.err = false;
  if (on && (!GD.at || Date.now() - GD.at > GDACS_TTL)) gdacsLoad().then(() => { renderAttr(); applyCapas(); schedule(false); if (GD.err && st.layers.gdacs) layerFailed('gdacs'); });
  else schedule(false);
  renderAttr();
}
const gdEnded = (it) => it.t1 != null && it.t1 < Date.now();
function drawGdacs() {
  if (HS.on || !st.layers.gdacs || !GD.items.length) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372, r = gdR();
  gT.lineWidth = 1.5; gT.lineJoin = 'round';
  for (const it of GD.items) {
    const [x, y] = toScreen(it.x, it.y);
    if (x < -r || y < -r || x > lim + r || y > H + r) continue;
    gT.beginPath(); gT.moveTo(x, y - r); gT.lineTo(x + r * 0.9, y + r * 0.7); gT.lineTo(x - r * 0.9, y + r * 0.7); gT.closePath();
    if (gdEnded(it)) { gT.globalAlpha = 0.9; gT.strokeStyle = GD_COL[it.level]; gT.lineWidth = 2; gT.stroke(); }
    else { gT.globalAlpha = 0.95; gT.fillStyle = GD_COL[it.level]; gT.fill(); gT.strokeStyle = TH.gdEdge; gT.lineWidth = 1.5; gT.stroke(); }
  }
  gT.globalAlpha = 1;
}
function gdacsAt(px, py) {
  if (HS.on || !st.layers.gdacs || !GD.items.length) return null; let best = null, bd = Infinity;
  for (const it of GD.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2, rr = Math.max(gdR() + 3, phone() ? 11 : 8); if (d <= rr * rr && d < bd) { bd = d; best = it; } }
  return best;
}
const gdDay = (t) => new Date(t).toLocaleDateString('es-ES', { timeZone: 'Europe/Madrid', day: '2-digit', month: '2-digit', year: 'numeric' }).replace(/\//g, '-');
/* GDACS names its floods, droughts and earthquakes in English ("Flood in Portugal"); the tooltip says the place in Spanish
   and keeps a proper name (a storm such as "LORENZO-19") as it comes */
const GD_PAIS = { Spain: 'España', Portugal: 'Portugal', France: 'Francia', Morocco: 'Marruecos', Algeria: 'Argelia', Andorra: 'Andorra', Italy: 'Italia', Gibraltar: 'Gibraltar', Tunisia: 'Túnez', 'Western Sahara': 'Sáhara Occidental', Mauritania: 'Mauritania', 'United Kingdom': 'Reino Unido', Ireland: 'Irlanda', Belgium: 'Bélgica', Switzerland: 'Suiza', Germany: 'Alemania', Austria: 'Austria', Monaco: 'Mónaco' };
function gdTitle(it) {
  const type = GD_TYPE[it.type] || 'Alerta', m = /^(?:flood|drought|earthquake|forest fires?|wildfires?|tropical cyclone|volcano|volcanic eruption)s?\s+in\s+(.+)$/i.exec(it.name || '');
  if (!m) return it.name ? `${type}: ${it.name}` : type;
  const more = /\.\.\.$|…$/.test(m[1]), list = m[1].replace(/(\.\.\.|…)$/, '').split(/\s*,\s*/).filter(Boolean), es = list.map((c) => GD_PAIS[c]);
  if (list.length > 3 || more) return `${type} en ${more ? 'más de ' : ''}${list.length} países`;
  if (es.every(Boolean)) return `${type} en ${es.length > 1 ? es.slice(0, -1).join(', ') + ' y ' + es[es.length - 1] : es[0]}`;
  return list.length > 1 ? `${type} en ${list.length} países` : type;
}
const gdacsTip = (it) => `<b>${esc(gdTitle(it))}</b><span>Alerta ${esc(GD_LEVEL[it.level])}${gdEnded(it) ? ' · ya terminada' : ''}</span><span>Desde ${esc(gdDay(it.t0))}${it.t1 != null ? ' hasta ' + esc(gdDay(it.t1)) : ''} (hora peninsular)</span>${GD.d && GD.d.stale ? '<span>Datos de hace un rato</span>' : ''}`;
function gdacsAttr() {
  if (!st.layers.gdacs || SC.on) return '';
  if (GD.err) return 'Alertas GDACS: los datos no llegan ahora.';
  if (GD.at && !GD.items.length) return 'Alertas: GDACS (Comisión Europea JRC y ONU OCHA), solo indicativas. Ninguna alerta en los últimos 30 días dentro del mapa.' + (GD.d && GD.d.stale ? ' Datos de hace un rato.' : '');
  return 'Alertas: GDACS (Comisión Europea JRC y ONU OCHA), solo indicativas.' + (GD.items.length ? ' Triángulo relleno: alerta en curso; vacío: ya terminada.' : '') + (GD.d && GD.d.stale ? ' Datos de hace un rato.' : '');
}
/* aire layer: the last hourly reading of ~490 air quality stations (MITECO; NO2, O3, PM10, PM2.5 and SO2 in ug/m3) through the relay /aire, fetched only when the layer is turned on
   (and again when it is turned on after 30 min). One dot per station inside the drawn map, coloured by the official ICA category (Orden TEC/351/2019 as amended, BOE-A-2020-10426) of the
   hourly NO2 with the MITECO viewer colours (data colours, the same in both themes); a hollow grey dot when the station does not measure NO2 */
const AIRE_TTL = 30 * 60 * 1000, AI = { items: [], d: null, at: 0, err: false, busy: false, lgHtml: null };
const AI_POLS = ['NO2', 'O3', 'PM10', 'PM25', 'SO2'], AI_NAME = { NO2: 'NO₂', O3: 'O₃', PM10: 'PM10', PM25: 'PM2,5', SO2: 'SO₂' };
const AI_BANDS = { SO2: [100, 200, 350, 500, 750, 1250], PM25: [10, 20, 25, 50, 75, 800], PM10: [20, 40, 50, 100, 150, 1200], O3: [50, 100, 130, 240, 380, 800], NO2: [40, 90, 120, 230, 340, 1000] };
const AI_CAT = ['Buena', 'Razonablemente buena', 'Regular', 'Desfavorable', 'Muy desfavorable', 'Extremadamente desfavorable'];
const AI_COL = ['rgb(56,162,206)', 'rgb(50,161,94)', 'rgb(241,229,73)', 'rgb(200,52,65)', 'rgb(110,22,29)', 'rgb(162,91,164)'];
const aiCat = (pol, v) => { // ICA category index of a value (rounded to an integer first: the bands are integers); null when it is above the maximum of the table (wrong data, ignored) or not a number
  if (!isNum(v) || v < 0) return null;
  const r = Math.round(v), b = AI_BANDS[pol];
  for (let i = 0; i < b.length; i++) if (r <= b[i]) return i;
  return null;
};
const aiMadrid = (t, o) => new Date(t).toLocaleString('es-ES', Object.assign({ timeZone: 'Europe/Madrid' }, o));
const aiNoData = () => css('--al-nodata', '#55595d');
const aiColor = (s) => (s.cat.NO2 != null ? [AI_COL[s.cat.NO2], s.cat.NO2] : [null, -1]); // [fill colour or null when the dot is hollow, level used to draw the worst on top]
async function aireLoad() {
  if (AI.busy) return;
  AI.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 20000);
  try {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const proj = await PROJ_P;
    const r = await fetch(`${liveUrl()}/aire`, { signal: ctl.signal, cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!d || !Array.isArray(d.stations)) throw new Error('bad payload');
    const out = [];
    for (const e of d.stations) {
      const t = Date.parse(e && e.t);
      if (!e || !e.v || !isNum(e.lon) || !isNum(e.lat) || !isNum(t) || proj.hidden(e.lon, e.lat)) continue;
      const [wx, wy] = proj.project(e.lon, e.lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y) || !inMapBox(x, y)) continue; // a station outside the drawn map is not drawn
      const s = { x, y, id: String(e.id || ''), name: String(e.name || ''), t, v: {}, ti: {}, cat: {} };
      for (const k of AI_POLS) { if (isNum(e.v[k]) && e.v[k] >= 0) s.v[k] = e.v[k]; if (e.ti && e.ti[k]) { const tk = Date.parse(e.ti[k]); if (isNum(tk)) s.ti[k] = tk; } const c = aiCat(k, s.v[k]); if (c != null) s.cat[k] = c; }
      out.push(s);
    }
    AI.items = out; AI.d = d; AI.err = false; AI.at = Date.now();
  } catch (_) { AI.items = []; AI.d = null; AI.err = true; AI.at = 0; }
  finally { clearTimeout(kill); AI.busy = false; }
}
function setAire(on) {
  if (on) scExit();
  st.layers.aire = on; AI.err = false;
  if (on && (!AI.at || Date.now() - AI.at > AIRE_TTL)) aireLoad().then(() => { renderAttr(); aireLegend(); applyCapas(); schedule(false); if (AI.err && st.layers.aire) layerFailed('aire'); });
  else schedule(false);
  renderAttr(); aireLegend();
}
const aiR = () => 4.5 * (view.k >= 4 ? 1.3 : 1);
function drawAire() {
  if (HS.on || !st.layers.aire || !AI.items.length) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372, r = aiR(), nd = aiNoData(), list = [];
  for (const s of AI.items) { const [x, y] = toScreen(s.x, s.y); if (x < -r || y < -r || x > lim + r || y > H + r) continue; const [col, lv] = aiColor(s); list.push([x, y, col, lv]); }
  list.sort((a, b) => a[3] - b[3]); // hollow first, the worst category last (on top)
  for (const [x, y, col] of list) {
    gT.beginPath(); gT.arc(x, y, r, 0, 6.2832);
    if (col) { gT.globalAlpha = 0.95; gT.fillStyle = col; gT.fill(); gT.strokeStyle = TH.gdEdge; gT.lineWidth = 1.2; gT.stroke(); }
    else { gT.globalAlpha = 0.9; gT.strokeStyle = nd; gT.lineWidth = 1.6; gT.stroke(); }
  }
  gT.globalAlpha = 1;
}
const aiElHidden = () => EL.on && elReady() && (elProvMode() || EL.kind === 'g'); // the election views where drawTop() returns before drawAire()
function aireAt(px, py) {
  if (HS.on || !st.layers.aire || !AI.items.length || aiElHidden()) return null; let best = null, bd = Infinity;
  for (const s of AI.items) { const [x, y] = toScreen(s.x, s.y), d = (x - px) ** 2 + (y - py) ** 2, rr = Math.max(aiR() + 3, phone() ? 11 : 8); if (d <= rr * rr && d < bd) { bd = d; best = s; } }
  return best;
}
function aireTip(s) {
  const today = gdDay(Date.now()), when = (t) => { const d = gdDay(t), hm = aiMadrid(t, { hour: '2-digit', minute: '2-digit', hour12: false }); return d === today ? `de las ${hm}` : `del ${d} a las ${hm}`; }; // es-ES drops the 2-digit day without a year, so the date is gdDay's dd-mm-aaaa
  let h = `<b>${esc(s.name || s.id)}</b><span>Lectura ${esc(when(s.t))} (hora peninsular)</span>`;
  for (const k of AI_POLS) {
    if (!isNum(s.v[k])) continue;
    h += `<span>${AI_NAME[k]}: ${esc(NF1.format(s.v[k]))} µg/m³${s.ti[k] && s.ti[k] !== s.t ? ' (' + esc(when(s.ti[k])) + ')' : ''}${k === 'NO2' ? (s.cat[k] != null ? ' · ' + AI_CAT[s.cat[k]] : ' · fuera de rango, se ignora') : ''}</span>`;
  }
  if (!AI_POLS.some((k) => isNum(s.v[k]))) h += '<span>Sin valores en la última lectura</span>';
  if (!isNum(s.v.NO2)) h += '<span>No mide NO₂</span>';
  return h + (AI.d && AI.d.stale ? '<span>Datos de hace un rato</span>' : '');
}
function aireAttr() {
  if (!st.layers.aire || SC.on) return '';
  if (AI.err) return 'Calidad del aire: los datos no llegan ahora.';
  return 'Aire: MITECO, datos provisionales de las redes autonómicas y locales.' + (AI.at && !AI.items.length ? ' Ninguna estación dentro del mapa.' : '') + (AI.d && AI.d.stale ? ' Datos de hace un rato.' : '');
}
function aireLegend() { // a block inside the legend card
  let el = $('aireLg');
  if (!el) { el = document.createElement('div'); el.id = 'aireLg'; el.className = 'al'; el.hidden = true; $('lcard').append(el); }
  const show = st.layers.aire && !SC.on && !HS.on && !aiElHidden() && !AI.err && AI.items.length > 0;
  let html = '';
  if (show) {
    const sw = (c, t, hollow) => `<li><i class="${hollow ? 'al-h' : ''}"${c ? ` style="background:${c}"` : ''}></i>${esc(t)}</li>`;
    html = `<h4 class="al-t">Calidad del aire: NO₂ de la última hora</h4><ul class="al-l">${AI_CAT.map((t, i) => sw(AI_COL[i], t)).join('')}${sw(null, 'no mide NO₂', true)}</ul><p class="lc-s">NO₂ de la última hora; categorías del índice oficial (ICA).</p>`;
  }
  if (html !== AI.lgHtml) { AI.lgHtml = html; el.innerHTML = html; }
  el.hidden = !show;
}
/* traffic layer: the active road incidents of the DGT (National Access Point, CC BY) through the relay /traffic, fetched only when the layer is turned on
   (and again when it is turned on after 2 min). One small mark per incident inside the drawn map, filled with a data colour by kind (the same in both themes)
   with an outline of the theme; cuts are drawn last, on top. Same projection as GDACS, so a point outside the drawn map is not drawn */
const TRAFFIC_TTL = 2 * 60 * 1000, DGI = { items: [], d: null, at: 0, err: false, busy: false };
const TR_COL = { cierre: '#d7263d', accidente: '#9b1d64', obras: '#f2a516', retencion: '#f28c28', meteo: '#3b82c4', otro: '#8a949b' };
const TR_ORDER = ['otro', 'obras', 'meteo', 'retencion', 'accidente', 'cierre']; // draw order: the last one is on top
const TR_NAME = { cierre: 'Corte', accidente: 'Accidente', obras: 'Obras', retencion: 'Retención', meteo: 'Tiempo', otro: 'Otras' };
const trR = () => (view.k >= 4 ? 4 : 2.5);
async function trafficLoad() {
  if (DGI.busy) return;
  DGI.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 20000);
  try {
    if (!PROJ_P) PROJ_P = loadProjection(dataURL('../data/projection.json').href);
    const proj = await PROJ_P;
    const r = await fetch(`${liveUrl()}/traffic`, { signal: ctl.signal, cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!d || !Array.isArray(d.incidents)) throw new Error('bad payload');
    const out = [];
    for (const e of d.incidents) {
      const t0 = Date.parse(e && e.from), t1 = e && e.to ? Date.parse(e.to) : NaN;
      if (!e || !TR_COL[e.kind] || !isNum(e.lon) || !isNum(e.lat) || proj.hidden(e.lon, e.lat)) continue;
      const [wx, wy] = proj.project(e.lon, e.lat), [x, y] = toBox(wx, wy);
      if (!isNum(x) || !isNum(y) || !inMapBox(x, y)) continue;
      out.push({ x, y, kind: e.kind, what: String(e.what || ''), road: e.road ? String(e.road) : '', km: isNum(e.km) ? e.km : null, dir: e.dir ? String(e.dir) : '', t0: isNum(t0) ? t0 : null, t1: isNum(t1) ? t1 : null });
    }
    out.sort((a, b) => TR_ORDER.indexOf(a.kind) - TR_ORDER.indexOf(b.kind));
    DGI.items = out; DGI.d = d; DGI.err = false; DGI.at = Date.now();
  } catch (_) { DGI.items = []; DGI.d = null; DGI.err = true; DGI.at = 0; }
  finally { clearTimeout(kill); DGI.busy = false; }
}
function setTraffic(on) {
  if (on) scExit();
  st.layers.traffic = on; DGI.err = false;
  if (on && (!DGI.at || Date.now() - DGI.at > TRAFFIC_TTL)) trafficLoad().then(() => { renderAttr(); applyCapas(); schedule(false); if (DGI.err && st.layers.traffic) layerFailed('traffic'); });
  else schedule(false);
  renderAttr();
}
function drawTraffic() {
  if (HS.on || !st.layers.traffic || !DGI.items.length) return;
  gT.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lim = phone() ? W + 4 : W - 372, r = trR();
  gT.lineWidth = 1; gT.strokeStyle = TH.trEdge; let last = '';
  for (const it of DGI.items) {
    const [x, y] = toScreen(it.x, it.y);
    if (x < -r || y < -r || x > lim + r || y > H + r) continue;
    if (it.kind !== last) { gT.fillStyle = TR_COL[it.kind]; last = it.kind; }
    gT.beginPath(); gT.arc(x, y, r, 0, 6.2832); gT.fill(); gT.stroke();
  }
}
function trafficAt(px, py) {
  if (HS.on || !st.layers.traffic || !DGI.items.length) return null; let best = null, bd = Infinity;
  for (const it of DGI.items) { const [x, y] = toScreen(it.x, it.y), d = (x - px) ** 2 + (y - py) ** 2, rr = Math.max(trR() + 3, phone() ? 11 : 8); if (d <= rr * rr && d <= bd) { bd = d; best = it; } } // <= : on a tie the later one, drawn on top, wins
  return best;
}
const trWhen = (t) => new Date(t).toLocaleString('es-ES', { timeZone: 'Europe/Madrid', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).replace(/\//g, '-').replace(', ', ' ');
const trafficTip = (it) => `<b>${esc(it.what || TR_NAME[it.kind])}</b>${it.road ? `<span>${esc(it.road)}${it.km != null ? ', km ' + esc(NF1.format(it.km)) : ''}</span>` : ''}${it.dir ? `<span>${it.dir === 'ambos sentidos' ? 'ambos sentidos' : 'sentido ' + esc(it.dir)}</span>` : ''}${it.t0 != null ? `<span>desde ${esc(trWhen(it.t0))}${it.t1 != null ? ' hasta ' + esc(trWhen(it.t1)) : ''} (hora peninsular)</span>` : ''}${DGI.d && DGI.d.stale ? '<span>Datos de hace un rato</span>' : ''}`;
function trafficAttr() {
  if (!st.layers.traffic || SC.on) return '';
  if (DGI.err) return 'Incidencias de tráfico: los datos no llegan ahora.';
  return 'Tráfico: DGT (CC BY).' + (DGI.at && !DGI.items.length ? ' Ninguna incidencia ahora dentro del mapa.' : '') + (DGI.d && DGI.d.stale ? ' Datos de hace un rato.' : '');
}
function trafficLegend() { // coloured dots by kind, built here (the credit text goes through esc): only while the layer is on and has marks
  if (!st.layers.traffic || SC.on || HS.on || DGI.err || !DGI.items.length) return '';
  return [...TR_ORDER].reverse().map((k) => `<span class="tleg"><i class="tdot" style="background:${TR_COL[k]}"></i>${esc(TR_NAME[k])}</span>`).join(' ');
}
/* weather layer (AEMET, through the live relay /weather): a forecast chip next to each city label, a chip in the note bar with the
   warnings, and the warnings panel. Only data of the relay; nothing is altered. */
const WX_EVERY = 30 * 60 * 1000, AEMET_LEGAL = 'https://www.aemet.es/es/nota_legal', AEMET_AVISOS = 'https://www.aemet.es/es/eltiempo/prediccion/avisos';
const WX = { data: null, err: false, loading: false, timer: 0, busy: false, panel: false, chips: [], tomorrow: false };
const WX_LEVELS = [['rojo', 'Rojo'], ['naranja', 'Naranja'], ['amarillo', 'Amarillo']];
const madridDay = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'Europe/Madrid' });
const madridHour = () => +new Date().toLocaleString('en-GB', { timeZone: 'Europe/Madrid', hour: '2-digit', hourCycle: 'h23' });
// AEMET sky code ("11", "12n", ...) -> emoji; null when unknown
function wxIcon(code) {
  if (code == null) return null;
  const n = Number(String(code).replace(/n$/i, '')); if (!Number.isInteger(n)) return null;
  if (n === 11) return '☀️'; if (n === 12) return '🌤️'; if (n === 13) return '⛅'; if (n >= 14 && n <= 17) return '☁️';
  if ((n >= 23 && n <= 26) || (n >= 43 && n <= 46)) return '🌧️'; if (n >= 51 && n <= 64) return '⛈️';
  if ((n >= 33 && n <= 36) || (n >= 71 && n <= 74)) return '🌨️'; if (n >= 81 && n <= 83) return '🌫️';
  return null;
}
// Day shown on the chip: today, or tomorrow from 20:00 (Madrid time) when the feed has it. A payload older than today shows its first day.
function wxPick(days) {
  const list = Array.isArray(days) ? days.filter((d) => d && typeof d === 'object') : [], today = madridDay();
  let i = list.findIndex((d) => d.date === today); const late = i < 0 && list.length > 0; if (i < 0) i = list.length ? 0 : -1;
  if (i < 0) return { day: null, next: null, tomorrow: false, late: false };
  const next = list[i + 1] || null;
  if (!late && madridHour() >= 20 && next) return { day: next, next: null, tomorrow: true, late: false };
  return { day: list[i], next, tomorrow: false, late };
}
const wxDeg = (n) => `${NF0.format(n)}°`;
function wxText(d) {
  if (!d || (!isNum(d.tmax) && !isNum(d.tmin))) return '';
  return `${isNum(d.tmax) ? wxDeg(d.tmax) : '–'} / ${isNum(d.tmin) ? wxDeg(d.tmin) : '–'}`;
}
function wxLine(d) {
  if (!d) return '';
  const p = [], t = [];
  if (d.sky_text) p.push(d.sky_text);
  if (isNum(d.tmax)) t.push(`máx. ${NF0.format(d.tmax)} °C`); if (isNum(d.tmin)) t.push(`mín. ${NF0.format(d.tmin)} °C`);
  if (t.length) p.push(t.join(', '));
  if (isNum(d.rain_prob)) p.push(`lluvia ${NF0.format(d.rain_prob)} %`);
  if (isNum(d.wind_kmh)) p.push(`viento ${d.wind_dir ? d.wind_dir + ' ' : ''}${NF0.format(d.wind_kmh)} km/h`);
  return p.join(' · ');
}
function wxElaborado(iso) {
  // AEMET sends a wall-clock time with no offset ("2026-11-28T13:45:10"): print it as is, so it does not depend on the viewer's timezone.
  const str = String(iso || ''), m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$/.exec(str);
  if (m && !m[6]) {
    const mo = +m[2]; if (mo < 1 || mo > 12 || +m[3] < 1 || +m[3] > 31) return '';
    const name = new Date(Date.UTC(2000, mo - 1, 1)).toLocaleString('es-ES', { timeZone: 'UTC', month: 'long' });
    return `${+m[3]} de ${name} a las ${m[4]}:${m[5]}`;
  }
  const t = Date.parse(str); if (!Number.isFinite(t)) return '';
  return new Date(t).toLocaleString('es-ES', { timeZone: 'Europe/Madrid', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
}
function wxTip(name, e, pk) {
  const rows = [], first = wxLine(pk.day);
  rows.push(`<b>${esc(name)}</b>`);
  rows.push(`<span>${pk.tomorrow ? 'Mañana: ' : pk.late && pk.day && pk.day.date ? esc(pk.day.date) + ': ' : ''}${esc(first || 'sin predicción de AEMET')}</span>`);
  const sec = wxLine(pk.next); if (sec) rows.push(`<span>Mañana: ${esc(sec)}</span>`);
  const el = wxElaborado(e && e.elaborado); if (el) rows.push(`<span>Predicción de AEMET elaborada el ${esc(el)}</span>`);
  return rows.join('');
}
function wxBuildChips() {
  WX.chips.forEach((c) => c.el.remove()); WX.chips = []; WX.tomorrow = false;
  const by = new Map(); for (const e of Object.values((WX.data && WX.data.cities) || {})) if (e && e.ine) by.set(String(e.ine), e);
  for (const L of LABELS) {
    const code = CODES[L.i], e = by.get(code); if (!e) continue;
    const pk = wxPick(e.days), icon = wxIcon(pk.day && pk.day.sky), txt = wxText(pk.day); if (!icon && !txt) continue;
    if (pk.tomorrow) WX.tomorrow = true;
    const el = document.createElement('button'); el.type = 'button'; el.className = 'wchip'; el.tabIndex = -1; el.style.display = 'none';
    el.innerHTML = `${icon ? `<i>${icon}</i>` : ''}${esc(txt)}`;
    el.setAttribute('aria-label', `Tiempo en ${e.name || ROWS[L.i][1]}${pk.tomorrow ? ' mañana' : ''}: ${wxLine(pk.day)}`);
    const tip1 = wxTip(e.name || ROWS[L.i][1], e, pk);
    const show = () => { const r = el.getBoundingClientRect(), mr = map.getBoundingClientRect(); showTip(tip1, r.left - mr.left + 10, r.top - mr.top + 26); };
    el.addEventListener('mouseenter', show); el.addEventListener('mouseleave', () => { tip.hidden = true; });
    el.addEventListener('click', (ev) => { ev.stopPropagation(); select(code); });
    ov.appendChild(el); el.style.display = ''; WX.chips.push({ el, L, w: el.offsetWidth }); el.style.display = 'none';
  }
}
// Chips go after the pills are placed: right of the pill, else left; hidden when they would touch another pill, chip, marker or control.
function placeChips(pills) {
  const used = [];
  for (const c of WX.chips) c.el.style.display = 'none';
  if (!st.layers.weather || !WX.chips.length) return;
  for (const c of WX.chips) {
    const L = c.L; if (!L.at) continue;
    const hw = c.w / 2, [px, py] = L.at, y = py;
    const free = (x) => x - hw > 2 && x + hw < W - 2 && y > 12 && y < H - 12 && !overlapsUi(x - hw, y - 10, x + hw, y + 10)
      && !pills.some((q) => q.L !== L && Math.abs(q.x - x) < q.hw + hw + 2 && Math.abs(q.y - y) < 23)
      && !used.some((q) => Math.abs(q.x - x) < q.hw + hw + 3 && Math.abs(q.y - y) < 22)
      && !MK_SHOWN.some((s) => Math.abs(s.x - x) < hw + MK_R + 2 && Math.abs(s.y - y) < 10 + MK_R + 2);
    const x = [px + L.w / 2 + 3 + hw, px - L.w / 2 - 3 - hw].find(free); if (x == null) continue;
    used.push({ x, y, hw }); c.el.style.display = ''; c.el.style.transform = `translate(${Math.round(x - hw)}px,${Math.round(y - 10)}px)`;
  }
}
const wxTotal = () => { const d = WX.data; return d ? (isNum(d.warnings_total) ? d.warnings_total : Array.isArray(d.warnings) ? d.warnings.length : 0) : 0; };
const wxOpens = () => !!WX.data && wxTotal() > 0 && Array.isArray(WX.data.warnings) && WX.data.warnings.length > 0;
function wxNote() {
  const el = $('wnote');
  if (!st.layers.weather) { el.hidden = true; return; }
  el.hidden = false; const live = wxOpens();
  let t;
  if (!WX.data) t = WX.err ? 'Los datos de AEMET no llegan ahora' : 'Cargando el tiempo…';
  else {
    const n = wxTotal(); t = n > 0 ? `${NF0.format(n)} ${n === 1 ? 'aviso' : 'avisos'} de AEMET` : 'Sin avisos de AEMET';
    if (WX.err || WX.data.stale) t += ' · sin actualizar';
    if (WX.tomorrow) t += ' · tiempo de mañana';
  }
  el.textContent = t; el.classList.toggle('click', live);
  if (live) { el.setAttribute('role', 'button'); el.tabIndex = 0; el.setAttribute('aria-label', t + '. Abrir el detalle.'); }
  else { el.removeAttribute('role'); el.removeAttribute('tabindex'); el.removeAttribute('aria-label'); }
  if (WX.panel && !live) { WX.panel = false; renderPanel(); }
}
function openWxPanel() {
  if (!wxOpens() || !st.layers.weather) return;
  elOff(); psOff(); scLeave(); WX.panel = true; T.panel = false; V.on = false; st.sel = null; st.cmp = null; st.pick = false; hover = null; updateLabels(); renderPanel();
  if (phone()) { $('panel').classList.add('open'); syncCaret(); }
  resize(); writeHash(); $('pbody').scrollTop = 0;
}
function closeWxPanel() { WX.panel = false; renderPanel(); resize(); }
$('wnote').addEventListener('click', openWxPanel);
$('wnote').addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openWxPanel(); } });
function wxWarnText(w) {
  let t = String(w.title || '').replace(/^Aviso\.\s*(Nivel\s+\w+\.\s*)?/i, '').trim();
  const area = w.area ? String(w.area) : '';
  if (area && t.endsWith(area)) t = t.slice(0, t.length - area.length).replace(/[.\s]+$/, '');
  return t || String(w.title || 'Aviso');
}
function wxMerge(list) { // same level + title + area (different CAP files, no date in the payload) -> one row with a count
  const m = new Map();
  for (const w of list) { const k = [w.level, wxWarnText(w), w.area || ''].join('\u0001'); const e = m.get(k); if (e) e[1]++; else m.set(k, [w, 1]); }
  return [...m.values()];
}
function wxPanelHTML() {
  const d = WX.data, ws = (d && Array.isArray(d.warnings) ? d.warnings : []), total = wxTotal();
  let h = `<button class="x" id="xbtn" aria-label="Cerrar y volver a España de un vistazo">×</button><div class="eyebrow">Tiempo hoy</div><h2 class="p-h">${esc(plural(total, 'aviso activo', 'avisos activos'))} de AEMET</h2>`;
  h += `<p class="p-sub">Avisos oficiales por zona, del más grave al menos. Se actualizan solos cada 30 minutos.${d && d.updated ? ' Datos de las ' + esc(HHMM(Date.parse(d.updated))) + '.' : ''}</p>`;
  const groups = WX_LEVELS.map(([k, n]) => [k, n, ws.filter((w) => w.level === k)]); const rest = ws.filter((w) => !WX_LEVELS.some(([k]) => k === w.level));
  if (rest.length) groups.push(['otro', 'Sin nivel', rest]);
  for (const [k, n, list] of groups) {
    if (!list.length) continue;
    h += `<h3 class="t-h">${esc(n)} (${esc(NF0.format(list.length))})</h3><ul class="als wxl lv-${k}">${wxMerge(list).map(([w, n]) => {
      const href = w.link && /^https:\/\/www\.aemet\.es\//.test(w.link) ? (/\.xml(\?|$)|\/cap\//i.test(w.link) ? AEMET_AVISOS : w.link) : null;
      return `<li><p>${esc(wxWarnText(w))}${n > 1 ? ` <b>×${esc(NF0.format(n))}</b>` : ''}</p><span class="cap">${esc(w.area || 'zona sin indicar')}${href ? ` · <a href="${esc(href)}" target="_blank" rel="noopener">Ver en AEMET</a>` : ''}</span></li>`;
    }).join('')}</ul>`;
  }
  if (total > ws.length) h += `<p class="cap">Se detallan ${esc(NF0.format(ws.length))} de ${esc(NF0.format(total))}; el resto está en <a href="${AEMET_AVISOS}" target="_blank" rel="noopener">aemet.es</a>.</p>`;
  return h + `<p class="cap t-src">Fuente: <a href="${AEMET_LEGAL}" target="_blank" rel="noopener">© AEMET</a>. Los avisos se muestran como los emite AEMET.</p>`;
}
async function pollWeather() {
  WX.timer = 0; if (!st.layers.weather || document.hidden || WX.busy) return;
  WX.busy = true; const ctl = new AbortController(), kill = setTimeout(() => ctl.abort(), 20000);
  try {
    // Test hook: localStorage.weatherFixture = '<JSON of a /weather response>' replaces the fetch.
    let fx = null; try { fx = localStorage.getItem('weatherFixture'); } catch (_) { /* storage blocked */ }
    let d;
    if (fx) d = JSON.parse(fx);
    else { const r = await fetch(`${liveUrl()}/weather`, { signal: ctl.signal, cache: 'no-store' }); if (!r.ok) throw new Error('HTTP ' + r.status); d = await r.json(); }
    if (!d || typeof d !== 'object' || !d.cities || typeof d.cities !== 'object') throw new Error('bad payload');
    WX.data = d; WX.err = false;
  } catch (_) { WX.err = true; } // the last data (if any) stays
  finally { clearTimeout(kill); WX.busy = false; WX.loading = false; }
  if (!st.layers.weather) return;
  wxBuildChips(); wxNote(); if (WX.panel) renderPanel(); schedule(true);
  if (!document.hidden && !WX.timer) WX.timer = setTimeout(pollWeather, WX_EVERY);
}
function setWeather(on) {
  st.layers.weather = on; clearTimeout(WX.timer); WX.timer = 0;
  if (on) { WX.loading = true; WX.err = false; wxNote(); pollWeather(); }
  else { WX.data = null; WX.err = false; WX.chips.forEach((c) => c.el.remove()); WX.chips = []; WX.tomorrow = false; wxNote(); if (WX.panel) { WX.panel = false; renderPanel(); } renderAttr(); schedule(true); }
}
document.addEventListener('visibilitychange', () => { if (!st.layers.weather) return; clearTimeout(WX.timer); WX.timer = 0; if (!document.hidden) pollWeather(); });
function redraw() { if (HS.on) { drawHist(); drawTop(); return; } drawBase(); drawTop(); placeMarks(); placeLabels(); }
function schedule(full) { if (raf) return; raf = requestAnimationFrame(() => { raf = 0; if (full) redraw(); else { drawTop(); } }); }
function resize() {
  const w = map.clientWidth, h = map.clientHeight; if (!w || !colors) return;
  dpr = Math.min(window.devicePixelRatio || 1, 2); W = w; H = h;
  if (HS.on && HS.data) histBarFit();
  [cv, cvt].forEach((c) => { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); c.style.width = W + 'px'; c.style.height = H + 'px'; });
  clamp(); redraw();
}
/* hit test */
const probe = document.createElement('canvas').getContext('2d');
function hitAt(px, py) {
  const [x, y] = toMap(px, py);
  for (let i = 0; i < N; i++) { const o = i * 4; if (x < BBOX[o] || x > BBOX[o + 2] || y < BBOX[o + 1] || y > BBOX[o + 3] || !PATHS[i]) continue; if (probe.isPointInPath(PATHS[i], x, y)) return i; }
  let best = -1, bd = 144;
  for (let i = 0; i < N; i++) { const c = CENT[CODES[i]]; if (!c) continue; const q = toScreen(c[0], c[1]), dx = q[0] - px, dy = q[1] - py, dd = dx * dx + dy * dy; if (dd < bd) { bd = dd; best = i; } }
  return best;
}
function zoomAt(k, px, py) {
  const [mx, my] = toMap(px, py); view.k = k; clamp();
  const f = frame(), s = f.s0 * view.k; view.cx = mx - (px - f.ox) / s; view.cy = my - (py - f.oy) / s; clamp();
}
const ptrs = new Map(); let g = null, pinch = null;
const rel = (e) => { const r = cvt.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
cvt.addEventListener('pointerdown', (e) => {
  const p = rel(e); ptrs.set(e.pointerId, p); try { cvt.setPointerCapture(e.pointerId); } catch (_) {}
  if (ptrs.size === 1) g = { x: p[0], y: p[1], cx: view.cx, cy: view.cy, moved: false };
  else if (ptrs.size === 2) { const [a, b] = [...ptrs.values()]; const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, k: view.k, mid, mp: toMap(mid[0], mid[1]) }; if (g) g.moved = true; }
});
cvt.addEventListener('pointermove', (e) => {
  const p = rel(e); if (ptrs.has(e.pointerId)) ptrs.set(e.pointerId, p);
  if (ptrs.size === 2 && pinch) {
    const [a, b] = [...ptrs.values()]; const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    view.k = pinch.k * (Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.d); clamp();
    const f = frame(), s = f.s0 * view.k; view.cx = pinch.mp[0] - (mid[0] - f.ox) / s; view.cy = pinch.mp[1] - (mid[1] - f.oy) / s; clamp(); schedule(true); return;
  }
  if (g && ptrs.size === 1 && (e.pointerType !== 'mouse' || (e.buttons & 1))) {
    const dx = p[0] - g.x, dy = p[1] - g.y; if (Math.abs(dx) + Math.abs(dy) > 6) g.moved = true;
    if (g.moved && view.k > 1) { const s = scale(); view.cx = g.cx - dx / s; view.cy = g.cy - dy / s; clamp(); hover = null; SC.hov = null; tip.hidden = true; schedule(true); }
    return;
  }
  if (e.pointerType === 'mouse') {
    if (SC.on) { scHover(p); return; }
    if (HS.on) { histHover(p); return; }
    const fu = pointTipAt(p[0], p[1]), rd = radarAt(p[0], p[1]);
    if (!rd && fu) { if (hover != null) { hover = null; schedule(false); } cvt.style.cursor = 'pointer'; showTip(fu, p[0] + 14, p[1] + 14); return; }
    if (rd) { if (hover != null) { hover = null; schedule(false); } cvt.style.cursor = 'pointer'; showTip(radarTip(rd), p[0] + 14, p[1] + 14); return; }
    const i = hitAt(p[0], p[1]), h = i >= 0 ? i : null;
    if (h !== hover) { hover = h; cvt.style.cursor = h == null ? 'default' : 'pointer'; schedule(false); }
    if (h == null) tip.hidden = true; else {
      showTip(EL.on && elReady() ? elTip(h) : TE.on && TE.data ? teTip(h) : PS.on && PS.data ? psTip(h) : `<b>${esc(ROWS[h][1])}</b><span>${esc(SHORT[st.key])}: ${esc(fmt(val(h, st.key), st.key) + unitTail(st.key))}</span>`, p[0] + 14, p[1] + 14);
    }
  }
});
const endp = (e) => {
  const p = rel(e), was = ptrs.size; ptrs.delete(e.pointerId);
  if (was === 2) { pinch = null; g = null; return; } if (!g) return;
  const tap = !g.moved && Math.abs(p[0] - g.x) + Math.abs(p[1] - g.y) <= 6, sx = p[0] - g.x, sy = p[1] - g.y; g = null;
  // Historia on a phone: a horizontal swipe on the map at zoom 1 goes to the previous or next cut
  if (HS.on && e.type === 'pointerup' && e.pointerType !== 'mouse' && view.k === 1 && Math.abs(sx) > 50 && Math.abs(sx) > 1.5 * Math.abs(sy)) { histSetCut(HS.ci + (sx < 0 ? 1 : -1)); return; }
  if (e.type === 'pointercancel' || !tap) return;
  if (SC.on) { scTap(p); return; }
  if (HS.on) { histTap(p, e.pointerType); return; }
  const rd = radarAt(p[0], p[1]); if (rd) { setRadarSel(rd.kind, rd.id); tip.hidden = true; return; }
  clearRadarSel();
  if (EL.on && elProvMode() && elReady()) { const j = hitAt(p[0], p[1]); elPick(j >= 0 ? ROWS[j][2] : null); return; }
  if (EL.on && EL.kind === 'g' && elReady()) { elPickMuni(hitAt(p[0], p[1])); return; }
  const i = hitAt(p[0], p[1]), fu = pointTipAt(p[0], p[1]);
  // a tap selects the municipality; the station tooltip only when that municipality is already the selected one (or none is under the finger)
  if (fu && (i < 0 || i === st.sel)) { showTip(fu, p[0] + 14, p[1] + 14); return; }
  if (i >= 0) select(CODES[i]);
};
cvt.addEventListener('pointerup', endp); cvt.addEventListener('pointercancel', endp);
cvt.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') { hover = null; SC.hov = null; tip.hidden = true; schedule(false); } });
cvt.addEventListener('wheel', (e) => { e.preventDefault(); const p = rel(e); zoomAt(view.k * (e.deltaY < 0 ? 1.25 : 0.8), p[0], p[1]); redraw(); }, { passive: false });
document.querySelector('.zoom').addEventListener('click', (e) => {
  const b = e.target.closest('[data-z]'); if (!b) return; const z = b.dataset.z; const f = frame();
  if (z === 'reset') { if (SC.on) scFit(); else { view.k = 1; clamp(); } } else zoomAt(view.k * (z === 'in' ? 1.8 : 1 / 1.8), f.ox, f.oy); redraw();
});
new ResizeObserver(resize).observe(map);

/* indicator */
function setIndicator(key, yi, keepView) { // yi: slider stop to show; omitted = the snapshot
  if (yi == null) { yi = snapIdx(key); stopPlay(); }
  st.key = key; st.yi = hasSeries(key) ? Math.min(yi, snapIdx(key)) : LAST;
  if (S2.keys.includes(key) && !S2.data) loadSeries2().then(() => { if (st.key === key && !HS.on) setIndicator(key, st.yi, V.on || T.panel || WX.panel || EL.on || PS.on || TE.on); }).catch(() => {});
  if (!keepView) { T.panel = false; WX.panel = false; V.on = false; EL.on = false; PS.on = false; teOff(true); } // the late data load must not close Sueldos / trains
  const b = breaks(key), v = values(key);
  palette = [1, 2, 3, 4, 5].map((n) => css('--seq-' + n, '#888')).concat([css('--nodata', '#d6d2c8')]);
  colors = new Uint8Array(N); for (let i = 0; i < N; i++) colors[i] = Number.isNaN(v[i]) ? 5 : bucketOf(v[i], b);
  if (EL.on && elReady()) elPaint();
  if (PS.on && PS.data) psPaint();
  if (TE.on && TE.data) tePaint();
  if (SC.on) scCompute();
  renderBar(); renderLegend(); renderNat(); renderYear(); updateLabels(); renderPanel();
  mapLabel();
  if (W) redraw();
  if (!playT) writeHash();
}
function mapLabel() {
  if (SC.on) { cvt.setAttribute('aria-label', `Mapa de ${SC.d.name} por secciones censales: ${IND_BY[SC.key].label}. Pulsa una sección para ver sus datos.`); return; }
  if (EL.on && elReady()) { cvt.setAttribute('aria-label', EL.kind === 'c' ? `Mapa de España por provincias: grupo más votado en el Congreso (${EL.cid}). Pulsa una provincia para ver su resultado.` : EL.kind === 'r' ? `Mapa de España por provincias: diferencia entre el Sí y el No en el referéndum de ${EL.ry}. Pulsa una provincia para ver su resultado.` : EL.kind === 'g' ? `Mapa de España por municipios: categoría del Atlas con más votos en las generales de ${EL.gy}. Pulsa un municipio para ver su resultado.` : `Mapa de España por municipios: lista más votada en las municipales de ${EL.year}. Pulsa un municipio para abrir su ficha.`); return; }
  if (TE.on) { cvt.setAttribute('aria-label', 'Mapa de España por municipios: víctimas mortales del terrorismo por municipio del atentado, todas las autorías. Pulsa un municipio para ver su dato.'); return; }
  if (PS.on && PS.data) { cvt.setAttribute('aria-label', 'Mapa de España por municipios: personajes con artículo en Wikipedia nacidos en cada municipio. Pulsa un municipio para abrir su ficha.'); return; }
  cvt.setAttribute('aria-label', `Mapa de España por municipios: ${IND_BY[st.key].label}${yearOn(st.key) ? ', ' + yearLabel(st.yi) : ''}. Pulsa un municipio para abrir su ficha.`);
}
function renderBar() {
  const cur = SC.on ? SC.key : st.key, name = !SC.on && EL.on ? 'Elecciones' : !SC.on && PS.on ? 'Personajes' : SHORT[cur];
  $('bar').innerHTML = `<button type="button" class="cby" id="cby" aria-haspopup="true" aria-expanded="false">${svgI('palette')}<span class="cby-l">Colorear por</span><b>${esc(name)}</b>${svgI('chevron-down', 'ic chev')}</button>`;
}
function legendCard(title, src) {
  $('lctitle').textContent = title; const e = $('lcsrc'); e.hidden = !src; e.textContent = src || '';
}
function renderLegend() {
  aireLegend();
  $('legend').classList.remove('lga');
  $('legend').classList.toggle('el', !!((EL.on && elReady() || PS.on && PS.data || TE.on && TE.data) && !SC.on && !HS.on));
  if (TE.on && TE.data && !SC.on && !HS.on) { legendCard('Terrorismo', ''); $('legend').innerHTML = teLegendHTML(); return; }
  if (PS.on && PS.data && !SC.on && !HS.on) { legendCard('Personajes', ''); $('legend').innerHTML = psLegendHTML(); return; }
  if (EL.on && elReady() && !SC.on && !HS.on) { legendCard('Elecciones', ''); $('legend').innerHTML = elLegendHTML(); return; }
  const key = SC.on ? SC.key : st.key, b = SC.on ? SC.b : breaks(key), f = (v) => fmtS(v, key);
  const labs = b.min != null ? [key === 'mayor_pay' ? '0 € (sin sueldo)' : f(b.min), `< ${f(b[1])}`, `${f(b[1])} a ${f(b[2])}`, `${f(b[2])} a ${f(b[3])}`, `≥ ${f(b[3])}`, NA] : [`< ${f(b[0])}`, `${f(b[0])} a ${f(b[1])}`, `${f(b[1])} a ${f(b[2])}`, `${f(b[2])} a ${f(b[3])}`, `≥ ${f(b[3])}`, NA];
  const unit = key === 'density' ? ' hab./km²' : key === 'household' ? ' personas' : key === 'age_mean' ? ' años' : unitTail(key);
  const ind = IND_BY[key], ttl = ind.label + (ind.unit ? ` (${ind.unit})` : '') + (!SC.on && yearOn(key) ? ', ' + yearLabel(st.yi) : '');
  if (!SC.on && !HS.on) { legendCard(ttl, 'Fuente: ' + String(ind.source || '').replace(/\.$/, '') + '.'); $('legend').classList.add('lga'); $('legend').innerHTML = bandLegend(key, b); return; }
  legendCard(ind.label + (SC.on ? ', secciones censales' : ''), '');
  $('legend').innerHTML = labs.map((t, k) => `<li><i style="background:${palette[k]}"></i>${esc(t)}${k === 4 ? esc(unit) : ''}</li>`).join('');
}
// Legend A: each of the five bands names the lowest and highest value shown on the map for the municipalities inside it (same fmt() as the card),
// so no value on the map falls outside its label. The bands come from bucketOf(), the rule that paints the map; an empty band says so.
function bandLegend(key, b) {
  const v = values(key), bs = [0, 1, 2, 3, 4].map(() => ({ n: 0, lo: Infinity, hi: -Infinity })), nb = (t) => t.replace(/ (?=€|%|años|hab\.|personas|por )/g, '\u00a0');
  for (let i = 0; i < N; i++) { if (Number.isNaN(v[i])) continue; const o = bs[bucketOf(v[i], b)]; o.n++; if (v[i] < o.lo) o.lo = v[i]; if (v[i] > o.hi) o.hi = v[i]; }
  return bs.map((o, k) => {
    const x = fmt(o.lo, key), y = fmt(o.hi, key), t = !o.n ? 'sin municipios' : nb(x === y ? x : `de ${x} a ${y}`) + unitTail(key);
    return `<li${o.n ? '' : ' class="emp"'}><i style="background:${palette[k]}"></i>${esc(t)}</li>`;
  }).join('') + `<li><i style="background:${palette[5]}"></i>${esc(NA)}</li>`;
}
function renderNat() {
  $('lcmed').hidden = true; // only the indicator view has a figure for Spain
  if (SC.on) { const d = SC.d, k = SC.key, i = SC.ki; $('nat').innerHTML = `<span><b>${esc(d.name)}</b> · ${NF0.format(d.raw.sections.length)} secciones censales</span><span>${esc(SHORT[k])}: <b>${esc(fmt(d.raw.city[i], k) + unitTail(k))}</b> · municipio</span>`; return; }
  if (EL.on || PS.on) { $('nat').innerHTML = ''; return; }
  if (TE.on) { $('nat').innerHTML = (TE.data ? `<span>Terrorismo: <b>${NF0.format(TE.data.meta.total)}</b> víctimas mortales</span>` : ''); return; }
  const key = st.key, nv = nationOf(key).value; $('nat').innerHTML = ''; // the figure for Spain goes in the legend card
  const lm = $('lcmed'); lm.innerHTML = `${esc(NatWord(key))}: <b>${esc(fmt(nv, key) + unitTail(key))}</b>`; lm.hidden = false;
}
/* year control (every indicator with a series) */
let playT = 0;
function stopPlay() { const was = playT; clearInterval(playT); playT = 0; const b = $('play'); if (b) { b.textContent = '▶'; b.setAttribute('aria-label', 'Reproducir los años'); }
  if (was) writeHash(); } // setIndicator skips the hash while playing: write the stop it ended on
function renderYear() {
  const on = hasSeries(st.key); $('yr').hidden = !on || HS.on || SC.on || EL.on || PS.on || TE.on; if (!on || SC.on) return;
  const top = snapIdx(st.key); $('yrr').max = String(top);
  $('yrbig').innerHTML = st.yi > LAST ? `${CENSUS}<small>Censo</small>` : esc(YEARS[st.yi]); $('yrr').value = String(st.yi);
}
function setYear(yi) { setIndicator(st.key, yi); }
function togglePlay() {
  if (playT) { stopPlay(); return; }
  const top = snapIdx(st.key);
  if (st.yi >= top) st.yi = -1;
  $('play').textContent = '❚❚'; $('play').setAttribute('aria-label', 'Parar');
  const step = () => { if (st.yi >= top) { stopPlay(); return; } const keep = playT; setIndicator(st.key, st.yi + 1); playT = keep; if (st.yi >= top) stopPlay(); };
  step(); playT = setInterval(step, 1000);
}
/* panel */
const CA = 'var(--b)', CB = 'var(--ink)'; // colours of municipality A and B in a comparison
const CHART_NAME = { income: 'Renta por persona', age_mean: 'Edad media', elderly: 'Mayores de 65', household: 'Personas por hogar', density: 'Densidad' };
// Yearly chart of the active indicator (income when it has no series): one municipality against Spain, or two municipalities and Spain.
function trendHTML(codes) {
  const key = hasSeries(st.key) && seriesReady(st.key) ? st.key : 'income', n = seriesNation(key);
  const L = codes.map((c) => seriesOf(c, key)).map((a) => (a && a.filter(isNum).length >= 2 ? a : null));
  if (!n || L.some((a) => !a)) return '';
  const two = L.length === 2, col = two ? [CA, CB] : ['var(--accent)'];
  const w = 300, h = 90, x0 = 8, y0 = 26, y1 = h - 22, lab = (v) => fmt(v, key), lastV = (a) => a[a.length - 1 - [...a].reverse().findIndex(isNum)];
  const x1 = w - (L.length === 2 ? Math.ceil(Math.max(...L.map((a) => lab(lastV(a)).length)) * 6.2) + 16 : 8); // two lines: the end labels sit to the right of the lines
  const all = L.flat().concat(n).filter(isNum), lo = Math.min(...all), hi = Math.max(...all);
  const X = (i) => x0 + (i * (x1 - x0)) / (YEARS.length - 1), Y = (v) => y1 - ((v - lo) / (hi - lo || 1)) * (y1 - y0);
  const line = (a) => { let d = '', pen = false; a.forEach((v, i) => { if (!isNum(v)) { pen = false; return; } d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); pen = true; }); return d; };
  const last = (a) => a.length - 1 - [...a].reverse().findIndex(isNum), first = (a) => a.findIndex(isNum);
  const fi = Math.min(...L.map(first)), li = Math.max(...L.map(last));
  const ends = L.map((a, k) => ({ k, i: last(a), v: a[last(a)] })), ty = ends.map((e) => Y(e.v) + 4);
  if (two) { const [u, d] = ty[0] <= ty[1] ? [0, 1] : [1, 0]; if (ty[d] - ty[u] < 13) ty[d] = ty[u] + 13; } // keep the two labels apart
  const paths = L.map((a, k) => `<path d="${line(a)}" fill="none" stroke="${col[k]}" stroke-width="2.5" stroke-linejoin="round"/>`).join('');
  const dots = ends.map((e) => `<circle cx="${X(e.i)}" cy="${Y(e.v)}" r="4" fill="${col[e.k]}" style="stroke:var(--surface)" stroke-width="2"/>`).join('');
  const sel = yearOn(key) && st.yi <= LAST ? L.map((a, k) => (isNum(a[st.yi]) ? `<circle cx="${X(st.yi)}" cy="${Y(a[st.yi])}" r="3" style="fill:var(--surface)" stroke="${col[k]}" stroke-width="2"/>` : '')).join('') : '';
  const above = (e) => !two || e.v > ends[1 - e.k].v || (e.v === ends[1 - e.k].v && e.k === 0);
  const txt = ends.map((e) => two ? `<text x="${X(e.i) + 8}" y="${ty[e.k]}" style="fill:var(--ink);font-weight:600">${esc(lab(e.v))}</text>` : `<text x="${X(e.i) - 8}" y="${above(e) ? Y(e.v) - 8 : Y(e.v) + 15}" text-anchor="end" style="fill:var(--ink);font-weight:600">${esc(lab(e.v))}</text>`).join('');
  const name = CHART_NAME[key] || IND_BY[key].label;
  const cap = two ? `${esc(name)} ${YEARS[fi]}-${YEARS[li]}: <span class="lg lg-a"></span>${esc(ROWS[st.sel][1])} <span class="lg lg-b"></span>${esc(ROWS[st.cmp][1])}. Línea discontinua: media de España.` : `${esc(name)} ${YEARS[fi]}-${YEARS[li]}. Línea discontinua: media de España.`;
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(name)} de ${YEARS[0]} a ${YEARS[LAST]}"><path d="${line(n)}" fill="none" stroke="#a9bdb8" stroke-width="2" stroke-dasharray="4 3"/>${paths}${dots}${sel}<text x="${x0}" y="${h - 6}">${YEARS[fi]}</text><text x="${x1}" y="${h - 6}" text-anchor="end">${YEARS[li]}</text>${txt}</svg><div class="cap">${cap}</div>`;
}
/* comparison of two municipalities (st.sel = A, st.cmp = B) */
let pickQ = '';
const suggestHTML = (res, pre = 'q', act = -1) => (res.length ? res.map((i, n) => `<li role="option" id="${pre}-opt${n}" aria-selected="${n === act}"${n === act ? ' class="on"' : ''} data-i="${i}"><b>${esc(ROWS[i][1])}</b><span>${esc(PROV[ROWS[i][2]] ? PROV[ROWS[i][2]].name : '')}</span></li>`).join('') : '<li class="muted" role="presentation">No encontramos ese municipio</li>');
function stripHTML2(key, a, b) { // one strip with two dots: where each municipality sits among all of them
  if (!isNum(a) || !isNum(b)) return '';
  const html = stripHTML(key, a); if (html.includes('strip-na')) return '';
  const q = quantiles(key), s = sortedVals(key), T = key === 'density' ? (x) => Math.log10(Math.max(x, 0) + 1) : (x) => x;
  const lo = Math.min(T(s[Math.floor(s.length * 0.01)]), T(q[0])), hi = Math.max(T(s[Math.floor(s.length * 0.99)]), T(q[4]));
  const pos = (x) => Math.max(0, Math.min(100, ((T(x) - lo) / (hi - lo)) * 100));
  return `<div class="strip" role="img" aria-label="${esc(`${ROWS[st.sel][1]}: ${sentenceFor(key, a)} ${ROWS[st.cmp][1]}: ${sentenceFor(key, b)}`)}"><span class="b95" style="left:${pos(q[0])}%;width:${pos(q[4]) - pos(q[0])}%"></span><span class="b50" style="left:${pos(q[1])}%;width:${pos(q[3]) - pos(q[1])}%"></span><span class="med" style="left:${pos(q[2])}%"></span><span class="dot dot-b" style="left:${pos(b)}%"></span><span class="dot dot-a" style="left:${pos(a)}%"></span></div>`;
}
function cmpRow(key) {
  const ind = IND_BY[key], a = val(st.sel, key), b = val(st.cmp, key);
  const v = (x, c) => `<b class="${c}${isNum(x) ? '' : ' miss'}">${esc(isNum(x) ? fmt(x, key) + unitTail(key) : NA)}</b>`;
  const mx = Math.max(Math.abs(a), Math.abs(b)), bars = isNum(a) && isNum(b) && a >= 0 && b >= 0 && mx > 0
    ? `<div class="cmp-bars"><div class="track"><i class="ba" style="width:${Math.max(2, (a / mx) * 100)}%"></i></div><div class="track"><i class="bb" style="width:${Math.max(2, (b / mx) * 100)}%"></i></div></div>` : '';
  return `<div class="cmp-r${key === st.key ? ' act' : ''}"><h3 class="cmp-l">${esc(SHORT[key])}${key === st.key && yearOn(key) ? ' · ' + esc(yearLabel(st.yi)) : ''}</h3><div class="cmp-v">${v(a, 'va')}${v(b, 'vb')}</div>${bars}${stripHTML2(key, a, b)}</div>`;
}
function compareHTML() {
  const A = ROWS[st.sel], B = ROWS[st.cmp], pa = PROV[A[2]], pb = PROV[B[2]];
  const keys = MAIN.includes(st.key) ? MAIN : MAIN.concat(st.key);
  const head = (r, p, c, x) => `<div class="cmp-n ${c}"><h2 class="cmp-name"><i class="sw-${c}"></i><span>${esc(r[1])}</span></h2><p class="cmp-meta">${esc(p ? p.name : '')} · ${esc(NF0.format(r[4] || 0))} hab.</p>${x}</div>`;
  const xb = `<button class="cmp-x" id="cmpx" aria-label="Quitar ${esc(B[1])} y volver a ${esc(A[1])}">×</button>`;
  return `<button class="x" id="xbtn" aria-label="Volver a España de un vistazo">×</button>
  <div class="cmp-head">${head(A, pa, 'a', '')}${head(B, pb, 'b', xb)}</div>
  ${keys.map(cmpRow).join('')}<p class="cap">Los puntos son los dos municipios. La barra es donde están casi todos; la raya, la mediana.</p>
  ${trendHTML([A[0], B[0]])}<div class="cmp-links"><a class="full" href="municipio.html#m=${esc(A[0])}&i=${esc(st.key)}">Ficha de ${esc(A[1])}</a><a class="full" href="municipio.html#m=${esc(B[0])}&i=${esc(st.key)}">Ficha de ${esc(B[1])}</a></div>`;
}
function pickHTML() {
  return st.pick ? `<div class="cmp-pick"><input id="cq" type="search" role="combobox" aria-autocomplete="list" aria-expanded="${pickQ.trim() ? 'true' : 'false'}" aria-controls="cq-list" placeholder="Busca el otro municipio" autocomplete="off" aria-label="Busca el otro municipio" value="${esc(pickQ)}"><ul class="suggest" id="cq-list" role="listbox" aria-label="Municipios encontrados"${pickQ.trim() ? '' : ' hidden'}>${pickQ.trim() ? suggestHTML(search(pickQ).filter((i) => i !== st.sel), 'cq') : ''}</ul></div>`
    : '<button class="btn cmp-btn" id="cmpb" type="button">Comparar con otro municipio</button>';
}
function setCompare(code) { // code of B, or null to go back to the single view
  scLeave();
  st.pick = false; pickQ = '';
  st.cmp = code == null || IDX[code] == null || IDX[code] === st.sel ? null : IDX[code];
  hover = null; updateLabels(); renderPanel(); if (st.cmp != null) fitBoth(); resize(); writeHash();
}
// Zoom so both municipalities show in the free part of the map.
function fitBoth() {
  if (st.sel == null || st.cmp == null || HS.on) return;
  const a = st.sel * 4, b = st.cmp * 4, x0 = Math.min(BBOX[a], BBOX[b]), y0 = Math.min(BBOX[a + 1], BBOX[b + 1]), x1 = Math.max(BBOX[a + 2], BBOX[b + 2]), y1 = Math.max(BBOX[a + 3], BBOX[b + 3]);
  if (!(x1 > x0) || !(y1 > y0) || x1 > 1e8) return;
  const f = frame(), fw = Math.max(1, W - pads().l - pads().r), fh = Math.max(1, H - pads().t - pads().b);
  view.k = Math.max(1, Math.min(12, Math.min(fw / ((x1 - x0) * 1.5), fh / ((y1 - y0) * 1.5)) / f.s0)); view.cx = (x0 + x1) / 2; view.cy = (y0 + y1) / 2; clamp();
}
function renderPanel() {
  shellSync();
  if (HS.on) { histPanel(); return; }
  if (TE.on) { tePanel(); return; }
  const key = st.key, ind = IND_BY[key], body = $('pbody'), tt = $('ptitle'); $('pval').textContent = '';
  if (T.panel && st.sel == null && st.layers.trains) {
    tt.textContent = 'Trenes ahora'; body.innerHTML = trainsPanelHTML(); $('xbtn').onclick = closeTrainsPanel; syncCaret(); renderAttr(); return;
  }
  if (WX.panel && st.sel == null && st.layers.weather) { tt.textContent = 'Avisos de AEMET'; body.innerHTML = wxPanelHTML(); $('xbtn').onclick = closeWxPanel; syncCaret(); renderAttr(); return; }
  if (V.on && V.kind === 'transp' && st.sel == null) { tt.textContent = 'Transparencia'; body.innerHTML = transpHTML(); $('xbtn').onclick = closeSueldos; syncCaret(); renderAttr(); return; }
  if (V.on && st.sel == null) { tt.textContent = 'Sueldos públicos'; body.innerHTML = sueldosHTML(); $('xbtn').onclick = closeSueldos; syncCaret(); renderAttr(); return; }
  if (PS.on && st.sel == null) { tt.textContent = 'Personajes'; body.innerHTML = psHTML(); $('xbtn').onclick = closePers; syncCaret(); renderAttr(); return; }
  if (EL.on && st.sel == null) { tt.textContent = 'Elecciones'; body.innerHTML = elecHTML(); elCardsPane(); $('xbtn').onclick = closeElec; syncCaret(); renderAttr(); return; }
  if (st.sel == null) {
    tt.textContent = 'España de un vistazo';
    const nv = nationOf(key).value;
    const head = key === 'income' && !yearOn(key) && D.findings && D.findings.income ? D.findings.income[0] : `${ind.label}: ${natWord(key)}, ${fmt(nv, key)}${unitTail(key)}${yearOn(key) ? ' en ' + yearLabel(st.yi) : ''}`.replace(/\.?$/, '.');
    const list = D.provinces.map((p) => ({ n: p.name, v: p.values[key] })).filter((x) => isNum(x.v)).sort((a, b) => b.v - a.v);
    const hi = list.slice(0, 5), lo = list.slice(-5).reverse(), mx = Math.max(...list.map((x) => Math.abs(x.v))) || 1;
    const rows = (a, cls) => a.map((x) => `<li class="row"><span>${esc(x.n)}</span><div class="track ${cls}"><i style="width:${Math.max(3, Math.abs(x.v) / mx * 100)}%"></i></div><span class="row-v">${esc(fmt(x.v, key))}</span></li>`).join('');
    const lists = isMedian(key) && key === 'mayor_pay' ? '<p class="cap">Las provincias van por la mediana de sus municipios y muchas empatan en 0 €, por eso no hay lista de las 5 con menos.</p>' : partial(key) || yearOn(key) ? (partial(key) ? `<p class="cap">Este dato solo existe para ${esc(NF0.format(nWithData(key)))} municipios, no para todos. Por eso no hay lista de provincias.</p>` : '') : `<div class="bars"><h3>Las 5 provincias con más</h3><ul>${rows(hi, 'hi')}</ul><h3>Las 5 con menos</h3><ul>${rows(lo, 'lo')}</ul></div>`;
    body.innerHTML = `<div class="eyebrow">${esc(SHORT[key])}</div><h2 class="p-h">${esc(head)}</h2><p class="p-sub">Haz clic en un municipio o en una etiqueta para ver su ficha.</p>${lists}`;
    syncCaret(); renderAttr(); return;
  }
  if (SC.on && st.sel != null && st.cmp == null) { scPanel(); return; }
  const r = ROWS[st.sel], code = r[0], p = PROV[r[2]], v = val(st.sel, key), nat = nationOf(key).value;
  if (st.cmp != null) { tt.textContent = r[1] + ' y ' + ROWS[st.cmp][1]; body.innerHTML = compareHTML(); $('xbtn').onclick = () => select(null); $('cmpx').onclick = () => setCompare(null); syncCaret(); renderAttr(); return; }
  tt.textContent = r[1]; $('pval').textContent = isNum(v) ? fmt(v, key) + unitTail(key) : 'sin dato'; // shown in the peek next to the name
  const others = ['income', 'age_mean', 'growth', 'density'].filter((k) => k !== key).slice(0, 2);
  body.innerHTML = `<button class="x" id="xbtn" aria-label="Volver a España de un vistazo">×</button>
  <h2 class="name">${esc(r[1])}</h2><p class="meta">${esc(p ? p.name : '')} · <b>${esc(NF0.format(r[4] || 0))}</b> habitantes</p>
  ${pickHTML()}${scButton(code)}${cityPageLink(code)}
  <h3 class="m-lab">${esc(ind.label)}</h3><div class="m-val${isNum(v) ? '' : ' miss'}">${esc(fmt(v, key) + (isNum(v) ? unitTail(key) : ''))}</div>${mayorLine(st.sel, v)}${povertyLine(st.sel, v)}${balanceLine(st.sel, v)}${employmentLine(st.sel, v)}${giniLine(st.sel, v)}${mixLine(st.sel, v)}${companiesLine(st.sel, v)}
  <p class="m-sent">${esc(sentenceFor(key, v))}</p>${stripHTML(key, v)}<p class="cap">El punto es este municipio. La barra es donde están casi todos. La frase de arriba cuenta municipios, no personas.</p>
  ${panelFacts(code, r[2])}<ul class="kv"><li><span>${esc(NatWord(key))}</span><b>${esc(fmt(nat, key) + unitTail(key))}</b></li>${others.map((k) => `<li><span>${esc(SHORT[k])}</span><b>${esc(fmt(val(st.sel, k), k) + unitTail(k))}</b></li>`).join('')}</ul>
  ${trendHTML([code])}<a class="full" id="fullbtn" href="municipio.html#m=${esc(code)}&i=${esc(key)}">Ver ficha completa</a>`;
  $('xbtn').onclick = () => select(null); renderAttr(); lazyWatch();
  if (st.pick && $('cq')) { const q = $('cq'); q.focus(); q.setSelectionRange(q.value.length, q.value.length); }
}
/* The national files behind the panel facts (plants, hospitals, debt, elections, people...) load when the facts block scrolls into view, not when the panel opens:
   on a phone the sheet shows none of them until it is scrolled. One 1px sentinel stands in for the block until then. */
const LZ = { code: null, io: null, off: null };
const lazyOk = (code) => LZ.code === code;
const lazyPending = () => (!NU.data && !NU.err) || (!HO.data && !HO.err) || (!pmpData() && !PM.err) || (!dvData() && !DV.err) || (!cpData() && !CP.err) || (!EL.data && !EL.err) || (!PS.data && !PS.err);
function lazyWatch() {
  if (LZ.io) { LZ.io.disconnect(); LZ.io = null; } if (LZ.off) { LZ.off(); LZ.off = null; }
  const el = $('pbody').querySelector('[data-lz]'); if (!el) return;
  if (!('IntersectionObserver' in window)) { LZ.code = el.dataset.lz; renderPanel(); return; }
  let seen = false, timer = 0; // wait 500 ms while the panel settles: late rows push the facts down and it must not count as "on screen"
  const go = () => {
    timer = 0; if (!seen || !el.isConnected) return;
    LZ.io.disconnect(); LZ.io = null; LZ.off(); LZ.off = null; const code = el.dataset.lz;
    if (st.sel == null || CODES[st.sel] !== code) return;
    LZ.code = code; panelFacts(code, ROWS[st.sel][2]); // starts every pending load; each one re-renders the panel when it arrives
  };
  let vis = false; const sc = $('panel'), chk = () => { // an observer says nothing when the sentinel jumps from below the screen to above the panel (fast fling to the end), so the scroll event checks too
    const pr = sc.getBoundingClientRect(), r = el.getBoundingClientRect();
    seen = vis || r.bottom <= pr.top + 1;
    if (seen && !timer) timer = setTimeout(go, 500);
  };
  sc.addEventListener('scroll', chk, { passive: true }); LZ.off = () => sc.removeEventListener('scroll', chk);
  LZ.io = new IntersectionObserver((es) => { vis = es[es.length - 1].isIntersecting; chk(); });
  LZ.io.observe(el);
}
function panelFacts(code, prov) { const lz = !lazyOk(code) && lazyPending() ? `<div class="m-lazy" data-lz="${esc(code)}"></div>` : ''; const h = nuclearLine(code) + hospLine(code) + pmpLine(code) + dvLine(code) + cpLine(code) + fuelLine(prov) + elecLine(code) + persBlock(code); return lz + (h ? `<div class="m-facts">${h}</div>` : ''); }
function renderAttr() {
  aireLegend();
  if (EL.on && st.sel == null && !SC.on) { // the election view credits its own source and the municipal limits (GISCO asks for it on every view of the map)
    const lim = ((D.meta && D.meta.sources || '').match(/Límites municipales:[^.]*\./) || [''])[0];
    $('attr').innerHTML = elecAttrHTML() + (lim ? ' ' + esc(lim) : ''); return;
  }
  if (HS.on) { $('attr').textContent = [HS.data.meta.attribution, ...histTraced(histCut()).map((k) => (HS.data.meta.trazados[k] || {}).credito)].filter(Boolean).join(' '); return; }
  const pts = PT_KEYS.some((k) => k !== 'energy' && k !== 'nuclear' && k !== 'hospitals' && st.layers[k]);
  const teCredit = 'Origen de los datos: Ministerio del Interior, listado de fallecidos indemnizados (PDF de 21-03-2022). Elaboración propia.';
  const limits = ((D.meta && D.meta.sources || '').match(/Límites municipales:[^.]*\./) || [''])[0]; // GISCO credit: the licence asks for it on every view that draws the municipal map
  const at = $('attr'), wasOpen = !!at.querySelector('details[open]');
  const air = st.layers.planes ? 'Aviones: adsb.lol (ODbL 1.0), datos de la comunidad ADS-B; sin aviones militares ni matrículas privadas.' : '', rail = st.layers.trains ? 'Trenes: Renfe (CC BY 4.0).' : '';
  const indView = !(V.on || T.panel || WX.panel || EL.on || PS.on || TE.on) && IND_BY[st.key];
  // what the view shows (always visible, with the licence notices) and the rest of the site's sources (a disclosure), so the fixed footer stays short and never covers the panel button
  const now = (TE.on ? [air, rail, teCredit, energyAttr(), nuclearAttr(), hospAttr(), fuelAttr(), chargersAttr(), stationsAttr(), radarsAttr(), banoAttr(), edarAttr(), quakesAttr(), gdacsAttr(), firesAttr(), aireAttr(), trafficAttr()] : [air, rail, indView ? 'Fuente: ' + indView.source.replace(/\.$/, '') + '.' : '', PS.on ? psAttr() : '', transpAttr(), st.layers.energy ? energyAttr() : '', st.layers.nuclear ? nuclearAttr() : '', st.layers.hospitals ? hospAttr() : '', st.layers.fuel ? fuelAttr() : '', st.layers.chargers ? chargersAttr() : '', st.layers.stations ? stationsAttr() : '', st.layers.radars ? radarsAttr() : '', st.layers.bano ? banoAttr() : '', st.layers.edar ? edarAttr() : '', st.layers.quakes ? quakesAttr() : '', st.layers.gdacs ? gdacsAttr() : '', st.layers.fires ? firesAttr() : '', st.layers.aire ? aireAttr() : '', st.layers.traffic ? trafficAttr() : '', SC.on && SC.d ? 'Secciones censales: ' + SC.d.raw.meta.sources.join('; ') + '.' : '', pts && D.meta && D.meta.points_sources, sueldosAttr()]).filter(Boolean).filter((x, i, all) => !all.some((y, j) => j !== i && y.includes(x) && (y.length > x.length || j < i))).map(esc); // a credit already inside another one (same sentence from two sources) shows once
  if (!TE.on && EL.on) { const e = elecAttrHTML(); if (e) now.push(e); }
  { const tl = trafficLegend(); if (tl) now.push(tl); }
  if (limits) now.push(esc(limits));
  const panelCr = TE.on ? [] : [!PS.on && psAttr(), !EL.on && elecAttr(), !st.layers.energy && energyAttr(), !st.layers.nuclear && nuclearAttr(), !st.layers.hospitals && hospAttr(), pmpAttr(), dvAttr(), cpAttr(), !st.layers.fuel && fuelAttr()].filter(Boolean); // credits of blocks inside the municipality panel go in the disclosure
  const metaSrc = (D.meta && D.meta.sources || '').replace(limits, '');
  const more = TE.on ? '' : [...panelCr.filter((x) => !metaSrc.replace(/\s+/g, ' ').includes(x.replace(/\s+/g, ' ').trim())), metaSrc].join(' ').replace(/\s+/g, ' ').trim(); // a panel credit already inside the site sources shows once
  const nMore = more ? more.split(/\.\s+(?=[A-ZÁÉÍÓÚ])/).length : 0;
  at.textContent = '';
  if (st.layers.weather) { // credit with its link (AEMET asks for it), first so the footer scroll never hides it
    const a = document.createElement('a'); a.href = AEMET_LEGAL; a.target = '_blank'; a.rel = 'noopener'; a.textContent = '© AEMET';
    at.append(document.createTextNode('Tiempo: '), a, document.createTextNode('. Predicción tal como la emite AEMET. '));
  }
  const nowEl = document.createElement('span'); nowEl.innerHTML = now.join(' '); at.append(nowEl);
  if (nMore) {
    const d = document.createElement('details'); d.className = 'src'; d.open = wasOpen;
    const sm = document.createElement('summary'); sm.textContent = `Fuentes (${nMore})`; d.append(sm, document.createTextNode(more)); at.append(d);
  }
}
function select(code) {
  if (code != null && !booting && !inApply) wantPush();
  scLeave();
  st.sel = code == null ? null : IDX[code]; hover = null; if (st.sel != null) { T.panel = false; WX.panel = false; V.on = false; }
  if (st.sel == null || st.cmp === st.sel) st.cmp = null;
  if (st.sel == null || !HS.on) { st.pick = false; pickQ = ''; }
  if (st.sel != null) {
    const c = CENT[CODES[st.sel]]; if (c && !HS.on) { view.k = 4; view.cx = c[0]; view.cy = c[1]; clamp(); }
    if (phone()) { const pn = $('panel'); if (!pn.classList.contains('open')) pn.classList.add(HS.on || TE.on || PS.on ? 'open' : 'peek'); syncCaret(); } // a municipality starts as a peek (name + value) so the bar and legend stay visible
    if (st.cmp != null) { resize(); fitBoth(); }
  }
  updateLabels(); renderPanel(); resize(); writeHash();
}
/* state in the hash: m = municipality, i = indicator, ly = layers */
let booting = true;
function writeHash() {
  syncLayersUI();
  if (booting || HS.pending) return;
  const p = new URLSearchParams();
  if (HS.on) { p.set('h', HS.data.cortes[HS.ci].year); if (st.sel != null) p.set('m', CODES[st.sel]); histPobHash(p); commitHash(p.toString().replace(/%2C/gi, ','), p); return; }
  if (st.sel != null) p.set('m', CODES[st.sel]);
  if (SC.on) p.set('sec', '1');
  if (st.sel != null && st.cmp != null) p.set('c', CODES[st.cmp]);
  if (st.key !== 'income' || st.sel != null) p.set('i', st.key);
  if (hasSeries(st.key) && st.yi !== snapIdx(st.key)) p.set('y', st.yi > LAST ? CENSUS : YEARS[st.yi]);
  const ly = LAYER_KEYS.filter((k) => st.layers[k]); if (ly.length) p.set('ly', ly.join(','));
  if (V.on) p.set('v', V.kind === 'transp' ? 'transparencia' : 'sueldos');
  if (PS.on) p.set('v', 'personajes');
  if (TE.on) p.set('v', 'terrorismo');
  if (EL.on) { p.set('v', 'elecciones'); if (elSpec() !== '2023') p.set('ey', elSpec()); if (elProvMode() && EL.prov) p.set('ep', EL.prov);  }
  commitHash(p.toString().replace(/%2C/gi, ','), p);
}
/* Back button: opening a municipality, opening a view or entering Historia adds a history entry (pushState); every other change
   (indicator, year, layers, election, province, closing) rewrites the current one. applyHash never pushes. */
let inApply = 0, lastHref = location.href, pushUntil = 0;
const wantPush = () => { pushUntil = Date.now() + 2000; }; // a user action that opens something: its next hash write adds a history entry
function commitHash(h, p) {
  const opens = p.has('h') || p.has('v') || p.has('m'), url = location.pathname + location.search + (h ? '#' + h : '');
  let push = false;
  if (pushUntil && !inApply) {
    if (Date.now() > pushUntil) pushUntil = 0;
    else if (!opens) return; // transitional state while the view switches (the old one closes first): keep the current entry as it is
    else { push = ('#' + h) !== location.hash; pushUntil = 0; }
  }
  try { history[push ? 'pushState' : 'replaceState'](null, '', url); } catch (_) { /* sandboxed frame */ }
  lastHref = location.href;
}
function layerAvail(k) { return k === 'trains' || k === 'planes' ? hasTrains() : k === 'weather' ? true : k === 'energy' || k === 'nuclear' ? hasTrains() : k === 'hospitals' ? true : k === 'fuel' || k === 'chargers' || k === 'stations' || k === 'radars' || k === 'bano' || k === 'edar' || k === 'quakes' || k === 'gdacs' || k === 'fires' || k === 'aire' || k === 'traffic' ? hasTrains() : hasPoints(k); }
function applyHash() { inApply++; pushUntil = 0; try { applyHash1(); } finally { inApply--; } }
function applyHash1() {
  const p = new URLSearchParams(location.hash.replace(/^#/, '')), i = p.get('i'), m = p.get('m'), ly = (p.get('ly') || '').split(',');
  if (/^-?\d+(?:\.\d+)?$/.test(p.get('h') || '')) { teOff(false); histPobParse(p); histApply(+p.get('h'), m); return; }
  if (HS.on) { histOff(false); redraw(); }
  const key = i && IND_BY[i] ? i : 'income', yn = YEARS.indexOf(+p.get('y')), yi = hasSeries(key) && yn >= 0 ? yn : snapIdx(key);
  if (key !== st.key || yi !== st.yi) setIndicator(key, yi);
  for (const k of LAYER_KEYS) {
    const on = ly.includes(k) && layerAvail(k);
    if (k === 'trains') { if (on !== st.layers.trains) setTrains(on); } else if (k === 'planes') { if (on !== st.layers.planes) setPlanes(on); } else if (k === 'weather') { if (on !== st.layers.weather) setWeather(on); } else if (k === 'energy') { if (on !== st.layers.energy) setEnergy(on); } else if (k === 'nuclear') { if (on !== st.layers.nuclear) setNuclear(on); } else if (k === 'hospitals') { if (on !== st.layers.hospitals) setHospitals(on); } else if (k === 'fuel') { if (on !== st.layers.fuel) setFuel(on); } else if (k === 'chargers') { if (on !== st.layers.chargers) setChargers(on); } else if (k === 'stations') { if (on !== st.layers.stations) setStations(on); } else if (k === 'radars') { if (on !== st.layers.radars) setRadars(on); } else if (k === 'bano') { if (on !== st.layers.bano) setBano(on); } else if (k === 'edar') { if (on !== st.layers.edar) setEdar(on); } else if (k === 'quakes') { if (on !== st.layers.quakes) setQuakes(on); } else if (k === 'gdacs') { if (on !== st.layers.gdacs) setGdacs(on); } else if (k === 'fires') { if (on !== st.layers.fires) setFires(on); } else if (k === 'aire') { if (on !== st.layers.aire) setAire(on); } else if (k === 'traffic') { if (on !== st.layers.traffic) setTraffic(on); } else st.layers[k] = on;
  }
  syncLayersUI();
  const vk = { sueldos: 'sueldos', transparencia: 'transp' }[p.get('v')], wantV = !!vk && !m;
  if (wantV && (!V.on || V.kind !== vk)) (vk === 'transp' ? openTransp : openSueldos)(); else if (!wantV && V.on) { V.on = false; renderPanel(); resize(); }
  const wantE = p.get('v') === 'elecciones';
  if (wantE) { const ns = elNorm(p.get('ey')), ep = p.get('ep'), np = (ns[0] === 'c' || ns[0] === 'r') && /^\d\d$/.test(ep || '') ? ep : null; EL.prov = np; if (!EL.on || elSpec() !== ns) openElec(ns, true); else elRefresh(false); if (p.has('lay')) writeHash(); } else if (EL.on) elOff(); // an old &lay=a|b|c link opens the view and loses the parameter
  const wantT = p.get('v') === 'terrorismo';
  if (wantT) { if (!TE.on) openTerr(true); } else teOff(false);
  const wantP = p.get('v') === 'personajes';
  if (wantP) { if (!PS.on) openPers(true); } else if (PS.on) psOff();
  renderAttr(); placeMarks(); placeLabels();
  const c = p.get('c'), wantC = m && c && IDX[m] != null && IDX[c] != null && c !== m ? IDX[c] : null;
  if (m && IDX[m] != null) { if (st.sel !== IDX[m] || st.cmp !== wantC) { st.cmp = wantC; if (st.sel === IDX[m]) { st.pick = false; updateLabels(); renderPanel(); fitBoth(); redraw(); } else select(m); } }
  else if (!m && st.sel != null) { st.sel = null; st.cmp = null; st.pick = false; updateLabels(); renderPanel(); redraw(); }
  if (m && IDX[m] != null && p.get('sec') === '1' && !c && !wantV && !ly.includes('trains') && !ly.includes('planes')) scEnter(m); else if (SC.on) { scExit(); if (st.cmp != null) { fitBoth(); redraw(); } }
  writeHash(); // setIndicator/teOff/elOff rewrote it without the view when the hash carried one: restore what is on screen
}
function onNav() { if (booting || location.href === lastHref) return; lastHref = location.href; applyHash(); }
window.addEventListener('hashchange', onNav); window.addEventListener('popstate', onNav);

/* sueldos: the "Sueldos públicos" view (national pay tables from sueldos.json, fetched when first needed) and the mayor's-pay lines of the municipality panel */
const V = { on: false, kind: 'sueldos', g: 0, data: null, p: null, err: false };
const GRP_SHORT = { gobierno: 'Gobierno', policia: 'Policía', justicia: 'Justicia', funcionarios: 'Funcionarios', cargos_autonomicos: 'Autonomías', salario_sector: 'Por sector' };
const fmtEur = (v) => NF0.format(v) + ' €';
function loadSueldos() {
  if (V.data) return Promise.resolve(V.data);
  if (!V.p) V.p = fetch(dataURL('../data/sueldos.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => (V.data = d)).catch((e) => { V.p = null; throw e; });
  return V.p;
}
function openSueldos() { teOff(true);
  const wasH = HS.on; if (wasH) histOff(false); // opening a view closes Historia
  elOff(); psOff(); scExit(); V.on = true; V.kind = 'sueldos'; V.err = false; st.sel = null; st.cmp = null; st.pick = false; hover = null; T.panel = false; WX.panel = false;
  if (phone()) { $('panel').classList.add('open'); syncCaret(); }
  updateLabels(); renderPanel(); resize(); writeHash(); $('pbody').scrollTop = 0; if (wasH) redraw();
  if (!V.data) loadSueldos().then(() => { if (V.on) renderPanel(); }).catch(() => { V.err = true; if (V.on) renderPanel(); });
}
function closeSueldos() { V.on = false; renderPanel(); resize(); writeHash(); }
// Short wording of a row's note; null when the note has to be shown as it is.
function rowNote(n) {
  if (/^Suelo calculado/.test(n)) return 'suelo calculado';
  if (/^Solo sueldo base/.test(n)) return 'solo sueldo base';
  const m = /^Total percibido en \d{4} por persona(?:; (\d+ personas?))?\.?$/.exec(n);
  return m ? 'total por persona' + (m[1] ? ', ' + m[1] : '') : null;
}
function sueldosRows(g, notas) {
  const rows = g.filas, cuerpos = [...new Set(rows.map((f) => f.cuerpo))], flat = cuerpos.length > 8, heads = cuerpos.length > 1 && !flat;
  const hasSuelo = rows.some((f) => /^Suelo calculado/.test(notas[f.nota] || '')), TAIL = 12;
  const max = Math.max(...rows.map((f) => f.importe)) / (hasSuelo ? 1 - TAIL / 100 : 1), w = (x) => (x / max) * 100;
  let h = '<div class="bars">', cur = null, prevNote = null;
  for (const f of rows) {
    if (heads && f.cuerpo !== cur) { h += `${cur === null ? '' : '</ul>'}<h3>${esc(f.cuerpo)}</h3><ul>`; cur = f.cuerpo; prevNote = null; } else if (cur === null) { h += '<ul>'; cur = f.cuerpo; }
    const n = notas[f.nota] || '', short = rowNote(n), suelo = short === 'suelo calculado', c = f.componentes;
    const bar = c ? `<div class="track stk" role="img" aria-label="${esc(`Base ${fmtEur(c.base)}, destino ${fmtEur(c.destino)}, específico ${fmtEur(c.especifico)}`)}"><i class="s1" style="width:${w(c.base)}%"></i><i class="s2" style="width:${w(c.destino)}%"></i><i class="s3" style="width:${w(c.especifico)}%"></i>${suelo ? `<i class="s0" style="width:${TAIL}%"></i>` : ''}</div>`
      : `<div class="track hi"><i style="width:${Math.max(1, w(f.importe))}%"></i></div>`;
    const long = !short && n && n !== prevNote ? n : ''; if (!short && n) prevNote = n;
    const meta = [f.ano, short, long].filter(Boolean).join(' · ');
    h += `<li class="sr"><div class="sr-t"><span>${esc(flat ? f.cuerpo + ' · ' + f.cargo : f.cargo)}</span><b class="row-v">${esc(fmtEur(f.importe))}</b></div>${bar}<div class="cap">${esc(meta)}</div></li>`;
  }
  return { html: h + '</ul></div>', stacked: rows.some((f) => f.componentes), suelo: hasSuelo };
}
function sueldosGroup() { return V.data.grupos[Math.min(V.g, V.data.grupos.length - 1)]; }
function sueldosHTML() {
  let h = `<button class="x" id="xbtn" aria-label="Cerrar y volver a España de un vistazo">×</button><div class="eyebrow">Sueldos públicos</div><h2 class="p-h sw-h">Cuánto cobra quien trabaja para lo público</h2><p class="p-sub">Euros brutos al año. Cada cifra con su fuente y su año; la nota de cada fila dice qué incluye.</p>`;
  if (!V.data) return h + `<p class="cap">${V.err ? 'No se pudieron cargar los sueldos. Prueba de nuevo en un rato.' : 'Cargando…'}</p>`;
  const d = V.data, g = sueldosGroup(), r = sueldosRows(g, d.notas), a = d.alcaldes;
  h += `<div class="seg" role="group" aria-label="Grupo de sueldos">${d.grupos.map((x, i) => `<button type="button" data-sg="${i}" aria-pressed="${x === g}"${x === g ? ' class="on"' : ''}>${esc(GRP_SHORT[x.id] || x.titulo)}</button>`).join('')}</div>`;
  h += `<h3 class="m-lab">${esc(g.titulo)}</h3><p class="cap">${esc(g.nota)}</p>`;
  if (r.stacked) h += `<ul class="sw-leg"><li><i class="s1"></i>Base</li><li><i class="s2"></i>Destino</li><li><i class="s3"></i>Específico</li>${r.suelo ? '<li><i class="s0"></i>No publicado</li>' : ''}</ul>`;
  h += r.html;
  if (a) h += `<div class="sw-al"><p><b>Alcaldes:</b> mediana ${esc(fmtEur(a.mediana))}, ${esc(NF0.format(a.n_con_dato))} ayuntamientos con dato (${esc(a.ano)}).</p><button type="button" class="full" id="sw-map">Ver en el mapa</button></div>`;
  return h;
}
// Footer: the credits (licence wording from meta.creditos) of the visible group's sources, added after the map's own credits.
const CREDIT_RE = { boe_sueldos: /Bolet[ií]n Oficial/, gencat_mossos: /Generalitat/, hacienda_sepg: /Ministerio de Hacienda/, ine_salarios: /\bINE\b/, ispa: /ISPA/ };
let capShown = false;
function sueldosAttr() {
  if (!V.data) return '';
  const ids = new Set();
  if (V.on && V.kind === 'sueldos' && st.sel == null && !T.panel) { sueldosGroup().filas.forEach((f) => ids.add(f.fuente)); ids.add('ispa'); }
  else if (st.sel != null && capShown) ids.add('boe_sueldos'); else if (st.sel != null && st.key === 'mayor_pay') ids.add('ispa');
  if (D.meta && /Origen de los datos: Ministerio para la Transformación Digital/.test(D.meta.sources || '')) ids.delete('ispa'); // the base credits already carry the ISPA sentence
  if (!ids.size) return '';
  const cr = V.data.meta.creditos || [];
  return [...ids].map((id) => cr.find((c) => CREDIT_RE[id] && CREDIT_RE[id].test(c))).filter(Boolean).join(' ');
}
// Municipality panel, mayor_pay active: the dedication of the mayor.
// Panel-only detail blocks (poverty_more, balance_more, ...) live in simple_more.json, loaded the first time a panel needs one;
// the panel renders without those lines first and is drawn again when the file arrives. On error the lines are just left out.
const MORE = { p: null, data: null, err: false };
function moreLoad() {
  if (!MORE.p) MORE.p = fetch(dataURL('../data/simple_more.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => { MORE.data = d; MORE.err = false; }).catch((e) => { MORE.p = null; MORE.err = true; throw e; });
  return MORE.p;
}
function moreBlock(name) {
  if (MORE.data) return MORE.data[name] || null;
  if (!MORE.err && st.sel != null) { const code = CODES[st.sel]; moreLoad().then(() => { if (st.sel != null && CODES[st.sel] === code && !HS.on) { renderPanel(); renderAttr(); } }).catch(() => {}); }
  return null;
}
// Municipality panel, poverty active: two more lines of the same INE table (30829), with Spain's value; no value = "sin dato".
function povertyLine(i, v) {
  if (st.key !== 'poverty') return '';
  const m = moreBlock('poverty_more');
  if (!m) return '';
  const row = (label, arr) => `<li><span>${label}</span><b>${esc(isNum(arr[i]) ? NF1.format(arr[i]) + ' %' : NA)}</b></li>`;
  return `<ul class="kv m-pov">${row('Con ingresos de más del doble de la mediana', m.rich)}${row('Bajo el 40 % de la mediana (pobreza severa)', m.severe)}</ul>`
    + `<p class="cap">España: ${esc(NF1.format(m.nation[0]))} % y ${esc(NF1.format(m.nation[1]))} %. Ingresos por unidad de consumo, ${m.year} (INE, tabla 30829).</p>`;
}
// Municipality panel, interior_balance active: the total balance and its two parts (INE table 69767), per 1,000 inhabitants a year.
function balanceLine(i, v) {
  if (st.key !== 'interior_balance') return '';
  const m = moreBlock('balance_more');
  if (!m) return '';
  const s = (x) => (isNum(x) ? (x > 0 ? '+' : '') + NF1.format(x) : NA);
  const row = (label, arr) => `<li><span>${label}</span><b>${esc(s(arr[i]))}</b></li>`;
  return `<ul class="kv m-pov">${row('Saldo total', m.total)}${row('Con el extranjero', m.foreign)}${row('Con el resto de España', m.interior)}</ul>`
    + `<p class="cap">Por 1.000 habitantes al año, media ${m.years[0]}-${m.years[1]}. España: saldo total ${esc(s(m.nation))}; con el resto de España es 0 por definición. INE, tabla 69767.</p>`;
}
// Municipality panel, census_unemployment active: the employment rate under the unemployment rate (INE tables 67078 and 67080).
function employmentLine(i, v) {
  if (st.key !== 'census_unemployment') return '';
  const m = moreBlock('employment_more');
  if (!m) return '';
  const x = m.rate[i];
  return `<ul class="kv m-pov"><li><span>Tasa de empleo</span><b>${esc(isNum(x) ? NF1.format(x) + ' %' : NA)}</b></li></ul>`
    + `<p class="cap">Censo ${m.year}, personas de 16 años o más. Paro = parados entre ocupados y parados. Tasa de empleo = ocupados entre población de 16 años o más (España: ${esc(NF1.format(m.nation))} %). No es el paro registrado del SEPE. INE, tablas 67078 y 67080.</p>`;
}
// Municipality panel, gini active: P80/P20 under the Gini index (INE table 37677).
function giniLine(i, v) {
  if (st.key !== 'gini') return '';
  const m = moreBlock('gini_more');
  if (!m) return '';
  const x = m.p80p20[i];
  return `<ul class="kv m-pov"><li><span>${isNum(x) ? `La renta que abre el 20 % más rico es <b>${esc(NF1.format(x))} veces</b> la que cierra el 20 % más pobre` : 'Renta del 20 % más rico frente al 20 % más pobre'}</span>${isNum(x) ? '' : `<b>${NA}</b>`}</li></ul>`
    + `<p class="cap">Renta de los hogares por unidad de consumo, ${m.year} (relación P80/P20). Gini: 0 es igualdad total y 100 es que una persona tiene todo. España y las provincias: mediana de los municipios con dato (España: ${esc(NF1.format(m.nation))} veces). INE, tabla 37677.</p>`;
}
// Municipality panel, pensions_income active: the split of the income among its five sources (INE table 30825).
const MIX_LABELS = { salary: 'Salarios', pensions: 'Pensiones', unemployment: 'Prestaciones por desempleo', benefits: 'Otras prestaciones', other: 'Otros ingresos' };
function mixLine(i, v) {
  if (st.key !== 'pensions_income') return '';
  const m = moreBlock('income_mix_more');
  if (!m) return '';
  const row = (k) => `<li><span>${MIX_LABELS[k]}</span><b>${esc(isNum(m.rate[k][i]) ? NF1.format(m.rate[k][i]) + ' %' : NA)}</b></li>`;
  return `<ul class="kv m-pov">${m.keys.map(row).join('')}</ul>`
    + `<p class="cap">De dónde viene la renta de los hogares, ${m.year}. España y las provincias: media ponderada por la renta total de cada municipio. INE, tabla 30825.</p>`;
}
// Municipality panel, companies active: the number of companies and the weight of three groups in them (INE table 4721, DIRCE).
const DIRCE_LABELS = { commerce: 'Comercio, transporte y hostelería', industry: 'Industria', construction: 'Construcción' };
function companiesLine(i, v) {
  if (st.key !== 'companies') return '';
  const m = moreBlock('companies_more');
  if (!m) return '';
  const n = m.count[i], row = (k) => `<li><span>${DIRCE_LABELS[k]} (% de las empresas)</span><b>${esc(isNum(m.rate[k][i]) ? NF1.format(m.rate[k][i]) + ' %' : NA)}</b></li>`;
  return `<ul class="kv m-pov"><li><span>Empresas</span><b>${esc(isNum(n) ? NF0.format(n) : NA)}</b></li>${m.keys.map(row).join('')}</ul>`
    + `<p class="cap">Empresas activas a 1 de enero de ${m.year}. Cada empresa cuenta en el municipio de su sede, no donde tiene sus locales. No incluye agricultura ni pesca, administración pública, comunidades de propietarios ni servicio doméstico. Los grupos solo se publican en municipios de unos 1.000 habitantes o más: en los demás, o si el INE oculta la cifra, sale sin dato. Por 1.000 habitantes: empresas entre habitantes de 2025. España: ${esc(NF1.format(m.nation.commerce))} % comercio, transporte y hostelería, ${esc(NF1.format(m.nation.industry))} % industria, ${esc(NF1.format(m.nation.construction))} % construcción. INE, tabla 4721.</p>`;
}
function mayorLine(i, v) {
  if (st.key !== 'mayor_pay' || !isNum(v)) return '';
  capShown = false;
  const ded = { e: 'Dedicación exclusiva', p: 'Dedicación parcial', s: 'Sin dedicación' }[(D.munis.mayor_ded || '')[i]], out = [];
  if (ded) out.push(`${ded} · ${IND_BY.mayor_pay.year}`);
  // The 2023 legal cap is not shown here: the 2024 pay includes items outside the cap (asistencias) and the 2024 cap
  // table is not in the data, so pay above the cap would read as a breach. The caps stay in the Sueldos view.
  return out.length ? `<p class="cap m-extra">${out.map(esc).join('<br>')}</p>` : '';
}
$('snav').addEventListener('click', (e) => { const a = e.target.closest('#m-transp, #m-elec'); if (!a) return; e.preventDefault(); closeNav(); wantPush(); if (a.id === 'm-transp') openTransp(); else openElec('c2023'); });
$('pbody').addEventListener('click', (e) => {
  if (!V.on) return;
  if (V.kind === 'transp') {
    const t = e.target.closest('[data-tt]'), y = e.target.closest('[data-ty]');
    if (t) { TR.tab = t.dataset.tt; renderPanel(); loadTransp(TR.tab); const on = $('pbody').querySelector('.seg .on'); if (on) on.focus(); return; }
    if (y) { TR.y[TR.tab] = y.dataset.ty; renderPanel(); const on = $('pbody').querySelectorAll('.seg')[1]?.querySelector('.on'); if (on) on.focus(); return; }
    if (e.target.closest('#tr-map')) { setIndicator('crime_rate'); if (phone()) { $('panel').classList.remove('open'); syncCaret(); resize(); } }
    return;
  }
  const s = e.target.closest('[data-sg]');
  if (s) { V.g = +s.dataset.sg; renderPanel(); const on = $('pbody').querySelector('.seg .on'); if (on) on.focus(); return; }
  if (e.target.closest('#sw-map')) { setIndicator('mayor_pay'); if (phone()) { $('panel').classList.remove('open'); syncCaret(); resize(); } }
});
/* elecciones: ONE view over three data sets, each fetched lazily the first time it is needed:
   Congreso 1977-2023 and referéndums 1976-2005 by province (historia_votos.json), Segunda República 1933/1936 by municipality (Atlas, own licence), municipales 2019/2023 (elecciones.json) and 1979 (elecciones_1979.json) by municipality.
   Hash: ey=c<id> Congreso (c2023, c2019-11), r<year> referéndum, g<year> Atlas 1933/1936, ey=<year> municipales (2019, 2023, 1979; m<year> also read), ep=<INE2> selected province. The old &lay=a|b|c is ignored. */
const EL = { kind: 'm', year: '2023', cid: '2023', gy: '1936', ry: '1986', muni: null, cards: '', G: null, prov: null, my: '2023', myCode: null, data: null, d79: null, H: null, p: {}, err: false, tally: {} };
let elOn = false;
function elBodyClass() { document.body.classList.toggle('el-on', elOn); }
Object.defineProperty(EL, 'on', { enumerable: true, get: () => elOn, set: (v) => { elOn = !!v; elBodyClass(); } }); // every view that clears EL.on also clears the body class
const EL_CIDS = ['1977', '1979', '1982', '1986', '1989', '1993', '1996', '2000', '2004', '2008', '2011', '2015', '2016', '2019-04', '2019-11', '2023'];
const EL_YEARS = ['1979', '2019', '2023'], EL_REF = ['1976', '1978', '1986', '2005'], EL_GY = ['1933', '1936'];
const elProvMode = () => EL.kind === 'c' || EL.kind === 'r'; // painted by province
const elProvs = () => (EL.kind === 'r' ? EL.H.referendums[EL.ry] : elCong());
const EL_FILES = { data: 'elecciones.json', d79: 'elecciones_1979.json', H: 'historia_votos.json', G: 'historia_elecciones_republica.json' };
// colour per grupo (the municipal palette where the same party exists); each is label-independent
const EL_GC = { psoe: '#D7263D', pp: '#1F6FB5', ucd: '#7FB7E6', cds: '#5FA8A0', cd: '#4A86B8', vox: '#5CA83A', cs: '#EE7C1A', upyd: '#E6007E', 'pce-iu': '#8B1E2D', 'podemos-up': '#A3236E', sumar: '#C4467F', 'mas-pais': '#7DBF6A', erc: '#F2A900', ciu: '#1BA7A0', cdc: '#1BA7A0', junts: '#14867F', pdpc: '#5BB9B3', udc: '#5BB9B3', fdc: '#5BB9B3', icv: '#6A9E3C', pnv: '#0B7A3E', hb: '#A8C400', bildu: '#8DAA00', ee: '#B5CC3A', ea: '#7FA83C', nabai: '#3F8F6F', gbai: '#3F8F6F', bng: '#6FA8DC', cg: '#9CC3E6', cc: '#E8C500', nc: '#D9A441', aic: '#D9A441', upc: '#D9A441', upn: '#4B5FB3', 'navarra-suma': '#6C7CC4', pa: '#3E8E4A', par: '#7A8B2E', cha: '#9B4F96', uv: '#C48B2C', compromis: '#C7691B', prc: '#B03A6E', fac: '#4E7DA8', 'teruel-existe': '#3E8E7E', cup: '#E5B800', 'psp-us': '#E27A86', otros: '#B8B8B8' };
const elGC = (id) => EL_GC[id] || '#8C8C8C';
const elSpec = () => (EL.kind === 'c' ? 'c' + EL.cid : EL.kind === 'g' ? 'g' + EL.gy : EL.kind === 'r' ? 'r' + EL.ry : EL.year);
function elNorm(s) { s = String(s || ''); if (/^g(1933|1936)$/.test(s) || /^r(1976|1978|1986|2005)$/.test(s)) return s; const c = /^c(\d{4}(?:-\d{2})?)$/.exec(s); if (c && EL_CIDS.includes(c[1])) return 'c' + c[1]; const m = /^m?(\d{4})$/.exec(s); return m && EL_YEARS.includes(m[1]) ? m[1] : '2023'; }
function elApply(s) { const n = elNorm(s); if (n[0] === 'g') { EL.kind = 'g'; EL.gy = n.slice(1); } else if (n[0] === 'r') { EL.kind = 'r'; EL.ry = n.slice(1); } else if (n[0] === 'c') { EL.kind = 'c'; EL.cid = n.slice(1); } else { EL.kind = 'm'; EL.year = n; } return n; }
const elKey = () => (EL.kind === 'c' || EL.kind === 'r' ? 'H' : EL.kind === 'g' ? 'G' : EL.year === '1979' ? 'd79' : 'data');
const elReady = () => !!EL[elKey()];
function elLoadKey(k) {
  if (EL[k]) return Promise.resolve(EL[k]);
  if (!EL.p[k]) { EL.err = false; EL.p[k] = fetch(dataURL('../data/' + EL_FILES[k])).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => (EL[k] = d)).catch((e) => { EL.p[k] = null; EL.err = true; throw e; }); }
  return EL.p[k];
}
const loadElec = () => elLoadKey('data'); // the 2019/2023 file also feeds the municipality panel
const elLoad = () => elLoadKey(elKey());
const elD = () => (EL.year === '1979' ? EL.d79 : EL.data); // municipal data set of the current year
const elCong = () => EL.H.congreso[EL.cid] || EL.H.congreso['2023'];
function elTally(y) { // totals of the lists published per municipality (top 8 in 2023, top 5 in 2019), by party key
  if (EL.tally[y]) return EL.tally[y];
  const t = {}, E = y === '1979' ? EL.d79 : EL.data; let n = 0;
  for (const k in E.parties) t[k] = { votes: 0, seats: 0, won: 0 };
  for (const code in E.munis) {
    const e = E.munis[code][y]; if (!e) continue; n++;
    if (e.win && t[e.win]) t[e.win].won++;
    for (const l of e.lists) if (t[l[0]]) { t[l[0]].votes += l[2] || 0; t[l[0]].seats += l[3] || 0; }
  }
  return (EL.tally[y] = { t, n });
}
/* Congreso: per province the votes and seats by grupo, in votes order (otros last) */
function elProvAgg(e, code) {
  if (!code) return { ...e.total, groups: e.grupos.map((g) => ({ id: g.id, votos: g.votos, escanos: g.escanos || 0 })) };
  const pr = e.provincias[code]; if (!pr) return null;
  const sg = {}; for (const p of e.partidos) sg[p.siglas] = p.grupo;
  const by = {};
  for (const s in pr.votos) { const g = sg[s] || 'otros'; (by[g] ||= { id: g, votos: 0, escanos: 0 }).votos += pr.votos[s]; }
  for (const s in pr.escanos) { const g = sg[s] || 'otros'; (by[g] ||= { id: g, votos: 0, escanos: 0 }).escanos += pr.escanos[s]; }
  const groups = Object.values(by).sort((a, b) => (a.id === 'otros') - (b.id === 'otros') || b.votos - a.votos);
  return { ...pr, groups };
}
const EL_QP = ['#d9a21b', '#7a5ea8', '#2a9d8f', '#c8643b', '#6b8e23', '#8c6d46', '#4a90a4', '#b5547c', '#9aa84a', '#5f6b7a', '#d98cb3', '#3d7a5a', '#a67c00', '#8f9fb3', '#b0603a']; // qualitative, no left/right hues; one per Atlas category in the order of meta.categorias
const EL_RD = ['#8a3d06', '#c9772b', '#ecc08f', '#f1e6a6', '#9ad0c7', '#3f958a', '#0b4f49'], EL_RE = [-70, -40, -10, 10, 40, 70]; // Sí menos No, 7 classes centred on Sí = No
const elRefV = (r) => r.si + r.no + r.blanco; // valid votes of a referendum: sí + no + blancos
const elRefD = (r) => { const v = elRefV(r); return v > 0 ? (r.si - r.no) / v * 100 : null; };
const elRefC = (d) => { let k = 0; while (k < EL_RE.length && d >= EL_RE[k]) k++; return k; };
let hatchP = null;
function elHatch(s) { // 'sin dato' fill: light grey with diagonal lines, 6 css px tile whatever the zoom
  if (!hatchP) { const c = document.createElement('canvas'); c.width = c.height = 8; const g = c.getContext('2d'); g.fillStyle = TH.hatchBg; g.fillRect(0, 0, 8, 8); g.strokeStyle = TH.hatchLine; g.lineWidth = 1.4; g.beginPath(); g.moveTo(-1, 9); g.lineTo(9, -1); g.moveTo(-1, 1); g.lineTo(1, -1); g.moveTo(7, 9); g.lineTo(9, 7); g.stroke(); hatchP = gB.createPattern(c, 'repeat'); }
  try { hatchP.setTransform(new DOMMatrix().scale(1 / s)); } catch (e) {}
  return hatchP;
}
function elPaint() { // colour the map: municipales by the party key of the most-voted list; Congreso by the grupo that won the province; Referéndum by Sí - No; Atlas by the category with most votes
  hatchP = null;
  if (EL.kind === 'r') {
    const P = EL.H.referendums[EL.ry].provincias; palette = EL_RD.concat([css('--nodata', '#d6d2c8')]); colors = new Uint8Array(N);
    for (let i = 0; i < N; i++) { const pr = P[ROWS[i][2]], d = pr ? elRefD(pr) : null; colors[i] = d == null ? EL_RD.length : elRefC(d); }
    return;
  }
  if (EL.kind === 'g') {
    const e = EL.G.elecciones[EL.gy], all = Object.keys(EL.G.meta.categorias), ix = {}; all.forEach((k, i) => (ix[k] = i));
    palette = all.map((k, i) => EL_QP[i % EL_QP.length]).concat([css('--nodata', '#d6d2c8')]); colors = new Uint8Array(N);
    for (let i = 0; i < N; i++) { const r = e.municipios[CODES[i]]; colors[i] = r && r[0] > 0 && r[6] != null && ix[e.categorias[r[6]]] != null ? ix[e.categorias[r[6]]] : all.length; }
    return;
  }
  if (EL.kind === 'c') {
    const e = elCong(), ids = [...new Set(Object.values(e.provincias).map((p) => p.gana))], ix = {}; ids.forEach((k, i) => (ix[k] = i));
    palette = ids.map(elGC).concat([css('--nodata', '#d6d2c8')]); colors = new Uint8Array(N);
    for (let i = 0; i < N; i++) { const p = e.provincias[ROWS[i][2]]; colors[i] = p && ix[p.gana] != null ? ix[p.gana] : ids.length; }
    return;
  }
  const E = elD(), keys = Object.keys(E.parties), ix = {}; keys.forEach((k, i) => (ix[k] = i));
  palette = keys.map((k) => E.parties[k].color).concat([css('--nodata', '#d6d2c8')]);
  colors = new Uint8Array(N);
  for (let i = 0; i < N; i++) { const m = E.munis[CODES[i]], e = m && m[EL.year], w = e && e.win; colors[i] = w && ix[w] != null ? ix[w] : keys.length; }
}
/* province borders: the municipal edges do not match one to one across provinces, so the province map is rasterised once (3 px per map unit, one flat colour per province)
   and the borders are the pixel boundaries between two different provinces (anti-aliased pixels are skipped); result = vector segments in map units, drawn at any zoom */
let PB = null;
function elBorders() {
  if (PB) return PB;
  const K = 3, w = Math.ceil(SW * K), h = Math.ceil(SH * K), cv = document.createElement('canvas'); cv.width = w; cv.height = h;
  const g = cv.getContext('2d', { willReadFrequently: true }), codes = [...new Set(ROWS.map((r) => r[2]))].sort(), idOf = {}; codes.forEach((c, i) => (idOf[c] = i + 1));
  g.fillStyle = 'rgb(0,255,0)'; g.fillRect(0, 0, w, h); g.setTransform(K, 0, 0, K, 0, 0); g.lineWidth = 0.8; g.lineJoin = 'round';
  const byId = codes.map(() => []); for (let i = 0; i < N; i++) if (PATHS[i]) byId[idOf[ROWS[i][2]] - 1].push(PATHS[i]);
  byId.forEach((list, i) => { const c = `rgb(${(i + 1) * 4},${255 - (i + 1) * 4},${((i + 1) * 7) % 256})`; g.fillStyle = c; g.strokeStyle = c; for (const P of list) { g.fill(P); g.stroke(P); } });
  const px = g.getImageData(0, 0, w, h).data, all = [], by = codes.map(() => []);
  const add = (a, b, seg) => { if (a && b) all.push(seg); if (a) by[a - 1].push(seg); if (b) by[b - 1].push(seg); };
  const val = (o) => { const v = px[o]; return v % 4 === 0 && px[o + 1] === 255 - v && px[o + 2] === ((v >> 2) * 7) % 256 && px[o + 3] === 255 ? v >> 2 : -1; }; // -1 = anti-aliased pixel (the three channels must agree)
  for (let y = 0; y < h; y++) { let prev = -1, pos = 0; for (let x = 0; x < w; x++) { const v = val((y * w + x) * 4); if (v < 0) continue; if (prev >= 0 && v !== prev) add(prev, v, `M${((pos + x) / 2 + 0.5) / K} ${y / K}v${1 / K}`); prev = v; pos = x; } }
  for (let x = 0; x < w; x++) { let prev = -1, pos = 0; for (let y = 0; y < h; y++) { const v = val((y * w + x) * 4); if (v < 0) continue; if (prev >= 0 && v !== prev) add(prev, v, `M${x / K} ${((pos + y) / 2 + 0.5) / K}h${1 / K}`); prev = v; pos = y; } }
  const P = {}; codes.forEach((c, i) => (P[c] = new Path2D(by[i].join(''))));
  return (PB = { all: new Path2D(all.join('')), by: P });
}
function elDrawBorders() { // called by drawBase in Congreso mode, municipal strokes already left out
  const s = scale(), fr = frame();
  if (EL.prov) { gB.fillStyle = TH.veil; for (let i = 0; i < N; i++) if (PATHS[i] && ROWS[i][2] !== EL.prov && visible(i, fr)) gB.fill(PATHS[i]); }
  gB.lineCap = 'round'; gB.lineJoin = 'round'; gB.strokeStyle = TH.cvLine; gB.lineWidth = 1.15 / s; gB.stroke(elBorders().all);
}
function elDrawTop() {
  const B = elBorders(), s = scale(), hp = hover != null && ROWS[hover] ? ROWS[hover][2] : null;
  gT.lineJoin = 'round'; gT.lineCap = 'round';
  if (hp && hp !== EL.prov && B.by[hp]) { gT.lineWidth = 2 / s; gT.strokeStyle = css('--ink', '#16211f'); gT.stroke(B.by[hp]); }
  if (EL.prov && B.by[EL.prov]) { gT.lineWidth = 4.5 / s; gT.strokeStyle = TH.halo; gT.stroke(B.by[EL.prov]); gT.lineWidth = 2.4 / s; gT.strokeStyle = css('--b', '#b45309'); gT.stroke(B.by[EL.prov]); }
}
function elOff() { if (!EL.on) return; EL.on = false; setIndicator(st.key, st.yi, true); } // back to the indicator colours
function closeElec() { elOff(); renderPanel(); resize(); writeHash(); }
function elRefresh(hash) { if (!EL.on) return; if (elReady()) elPaint(); renderLegend(); mapLabel(); updateLabels(); renderPanel(); renderAttr(); redraw(); if (hash !== false) writeHash(); }
function openElec(spec, fromHash) { teOff(true);
  const wasH = HS.on; if (wasH) histOff(false); // opening a view closes Historia
  psOff(); scExit(); EL.on = true; elApply(spec || 'c2023'); EL.muni = null; if (!fromHash || !elProvMode()) EL.prov = null; V.on = false; T.panel = false; WX.panel = false; hover = null;
  if (!fromHash) { st.sel = null; st.cmp = null; st.pick = false; if (phone()) { $('panel').classList.add('open'); syncCaret(); } }
  if (elReady()) elPaint();
  renderBar(); renderNat(); renderLegend(); renderYear(); mapLabel(); updateLabels(); renderPanel(); resize(); if (!fromHash) writeHash(); $('pbody').scrollTop = 0; if (wasH) redraw();
  elLoad().then(() => { if (EL.on) elRefresh(false); }).catch(() => { if (EL.on) renderPanel(); });
}
function elGo(spec) { // the selector, or the 2019/2023 toggle of a municipality panel: another election, same view
  elApply(spec); EL.prov = null; EL.muni = null; hover = null; if (elReady()) elPaint(); renderLegend(); mapLabel(); renderPanel(); redraw(); writeHash();
  elLoad().then(() => { if (EL.on) elRefresh(false); }).catch(() => { if (EL.on) renderPanel(); });
}
const elSetYear = (y) => elGo(y);
function elPickMuni(j) { EL.muni = j >= 0 && j !== EL.muni ? j : null; renderPanel(); redraw(); const b = $('pbody'); if (b) b.scrollTop = 0; }
function elPick(code) { if (EL.kind === 'g') { EL.muni = null; renderPanel(); redraw(); return; } if (!elProvMode() || !EL.H) return; EL.prov = code && code !== EL.prov && elProvs().provincias[code] ? code : null; renderPanel(); redraw(); writeHash(); const b = $('pbody'); if (b) b.scrollTop = 0; }
const elDot = (c) => `<i class="el-dot" style="background:${esc(c)}"></i>`;
const elFecha = (s) => { const a = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ''); return a ? `${+a[3]} de ${MESES[+a[2] - 1]} de ${a[1]}` : String(s || ''); };
const elDate = (id) => { const e = elD().meta.elections.find((x) => x.id === id); return e ? elFecha(e.date) : id; };
const elCidLabel = (id) => { const a = /^(\d{4})-(\d{2})$/.exec(id); return a ? MESES[+a[2] - 1] + ' ' + a[1] : id; };
/* the group's short name, unless that name did not exist in this election (AP in 1977-1986, PCE in 1977-1982): then the siglas printed that year */
function elGS(e, id) {
  const m = (EL.H && EL.H.meta.grupos[id]) || {}, sc = (m.siglas_corta || id).toUpperCase(), ps = (e && e.partidos || []).filter((x) => x.grupo === id);
  if (!ps.length || ps.some((x) => x.siglas.replace(/\./g, '').toUpperCase().split(/[^A-Z0-9ÁÉÍÓÚÑÇ']+/).includes(sc))) return m.siglas_corta || id;
  return ps[0].siglas.replace(/\.$/, '');
}
function elTip(i) {
  if (EL.kind === 'c') {
    const e = elCong(), code = ROWS[i][2], pr = e.provincias[code], nm = PROV[code] ? PROV[code].name : code;
    if (!pr) return `<b>${esc(nm)}</b><span>Congreso: sin dato</span>`;
    const ag = elProvAgg(e, code), g = ag.groups.find((x) => x.id === pr.gana), gm = EL.H.meta.grupos[pr.gana] || {};
    return `<b>${esc(nm)}</b><span>Más votado: ${esc(elGS(e, pr.gana))}${g && pr.validos ? ' · ' + esc(NF1.format(g.votos / pr.validos * 100)) + ' % de los votos válidos' : ''}</span>`;
  }
  if (EL.kind === 'r') { const code = ROWS[i][2], pr = EL.H.referendums[EL.ry].provincias[code], nm = PROV[code] ? PROV[code].name : code, v = pr && elRefV(pr); return `<b>${esc(nm)}</b><span>${pr && v ? `Sí ${esc(NF1.format(pr.si / v * 100))} % · No ${esc(NF1.format(pr.no / v * 100))} % de los votos válidos` : 'sin dato'}</span>`; }
  if (EL.kind === 'g') { const r = EL.G.elecciones[EL.gy].municipios[CODES[i]], k = r && r[0] > 0 && r[6] != null ? EL.G.elecciones[EL.gy].categorias[r[6]] : null; return `<b>${esc(ROWS[i][1])}</b><span>${k ? esc(EL.G.meta.categorias[k].etiqueta) + ': ' + esc(NF1.format(r[8 + r[6]] / 10)) + ' % de los votos' : 'Sin dato o sin ganador claro'}</span>`; }
  const E = elD(), m = E.munis[CODES[i]], e = m && m[EL.year], w = e && e.win && E.parties[e.win];
  return `<b>${esc(ROWS[i][1])}</b><span>Municipales ${esc(EL.year)}: ${w ? 'lista más votada ' + esc(w.label) : 'sin dato'}</span>`;
}
function elLegendHTML() {
  if (EL.kind === 'r') { const L = ['No: más de 70', 'No: 40 a 70', 'No: 10 a 40', 'Sí = No (±10)', 'Sí: 10 a 40', 'Sí: 40 a 70', 'Sí: más de 70']; return `<li class="el-lh">Sí menos No, en puntos sobre los votos válidos (sí + no + blancos):</li>` + L.map((t, i) => `<li><i style="background:${EL_RD[i]}"></i>${t}</li>`).join('') + `<li><i style="background:var(--nodata)"></i>${NA}</li>`; }
  if (EL.kind === 'g') {
    const e = EL.G.elecciones[EL.gy], all = Object.keys(EL.G.meta.categorias), n = {}; let none = 0;
    for (const c in e.municipios) { const r = e.municipios[c]; if (r[0] > 0 && r[6] != null) { const k = e.categorias[r[6]]; n[k] = (n[k] || 0) + 1; } else none++; }
    return `<li class="el-lh">Categoría del Atlas con más votos en el municipio:</li>` + all.filter((k) => n[k]).sort((a, b) => n[b] - n[a]).map((k) => `<li><i style="background:${EL_QP[all.indexOf(k) % EL_QP.length]}"></i>${esc(EL.G.meta.categorias[k].etiqueta)} ${esc(NF0.format(n[k]))}</li>`).join('') + `<li><i class="hatch"></i>Sin dato o sin ganador claro ${esc(NF0.format(none))}</li>`;
  }
  if (EL.kind === 'c') {
    const e = elCong(), n = {}; for (const c in e.provincias) n[e.provincias[c].gana] = (n[e.provincias[c].gana] || 0) + 1;
    return `<li class="el-lh">Provincias donde fue el grupo más votado:</li>` + Object.keys(n).sort((a, b) => n[b] - n[a]).map((k) => `<li><i style="background:${esc(elGC(k))}"></i>${esc(elGS(e, k))} ${n[k]}</li>`).join('');
  }
  const E = elD(), t = elTally(EL.year).t;
  const top = Object.keys(t).filter((k) => t[k].won > 0).sort((a, b) => t[b].won - t[a].won).slice(0, 10);
  return `<li class="el-lh">Municipios donde fue la lista más votada (${EL.year}):</li>` + top.map((k) => `<li><i style="background:${esc(E.parties[k].color)}"></i>${esc(E.parties[k].label)} ${esc(NF0.format(t[k].won))}</li>`).join('') + `<li><i style="background:var(--nodata)"></i>${NA}</li>`;
}
function elecAttrHTML() {
  if (EL.on && EL.kind === 'g' && elReady()) { const m = EL.G.meta; return `${esc(String(m.cita).replace(m.licencia_url, '').trim())} Licencia <a href="${esc(m.licencia_url)}" target="_blank" rel="noopener">${esc(m.licencia)}</a>. Uso no comercial y con la misma licencia.`; }
  return esc(elecAttr());
}
function elecAttr() {
  if (EL.on) { if (!elReady()) return ''; return EL.kind === 'c' ? `Congreso: resultados por provincia del Ministerio del Interior (${EL.H.meta.licencia}).` : EL.kind === 'r' ? `Referéndums: resultados por provincia del Ministerio del Interior (${EL.H.meta.licencia}).` : EL.kind === 'g' ? `${EL.G.meta.cita} ${EL.G.meta.licencia}.` : elD().meta.attribution; }
  return EL.data && st.sel != null && !SC.on && !HS.on ? EL.data.meta.attribution : '';
}
// One block in the municipality panel (inside .m-facts), whether or not the view is on; the file loads when a municipality is opened.
function elecLine(code) {
  if (!EL.data) {
    if (!EL.err && lazyOk(code)) loadElec().then(() => { if (st.sel != null && CODES[st.sel] === code && !HS.on) { renderPanel(); renderAttr(); } }).catch(() => {});
    return '';
  }
  return muniElecHTML(EL.data, code, EL.on && EL.kind === 'm' && EL.year !== '1979' ? EL.year : (EL.myCode === code ? EL.my : '2023'));
}
function elSelHTML() {
  const cur = elSpec(), o = (v, t) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(t)}</option>`;
  return `<label class="el-sel"><span class="sr-only">Elección</span><select id="el-sel" aria-label="Elección"><optgroup label="Congreso de los Diputados">${EL_CIDS.map((id) => o('c' + id, 'Congreso ' + elCidLabel(id))).join('')}</optgroup><optgroup label="Elecciones municipales">${EL_YEARS.map((y) => o(y, 'Municipales ' + y)).join('')}</optgroup><optgroup label="Referéndums">${EL_REF.map((y) => o('r' + y, 'Referéndum ' + y)).join('')}</optgroup><optgroup label="Segunda República">${EL_GY.map((y) => o('g' + y, 'Generales ' + y + ' (Atlas)')).join('')}</optgroup></select></label>`;
}
// one party card: siglas + name, big seats figure, % and votes line, thin bar in the party colour
function elCard(c, sig, nom, big, bigLab, l1, l2, w) {
  return `<li class="el-card"><div class="el-ct"><span class="el-cs">${elDot(c)}${esc(sig)}</span><span class="el-cn">${esc(nom)}</span><span class="el-cv"><b>${esc(big)}</b>${bigLab ? ' <small>' + esc(bigLab) + '</small>' : ''}</span></div><div class="el-cm"><span>${esc(l1)}</span><span>${esc(l2)}</span></div><div class="track"><i style="width:${Math.max(1, Math.min(100, w))}%;background:${esc(c)}"></i></div></li>`;
}
function elHemi(groups, total) {
  const seats = []; for (const g of groups) for (let i = 0; i < g.escanos; i++) seats.push(g.id);
  const n = seats.length; if (!n) return '';
  const R = n > 200 ? 8 : n > 90 ? 6 : n > 30 ? 4 : n > 16 ? 3 : n > 4 ? 2 : 1, r1 = n > 30 ? 94 : 80, sp = R === 1 ? 12 : Math.min(n > 30 ? 8.5 : 20, (r1 - (n > 30 ? 38 : 40)) / (R - 1)), r0 = R === 1 ? r1 : r1 - sp * (R - 1);
  const radii = Array.from({ length: R }, (_, i) => (R === 1 ? r1 : r0 + sp * i)), sum = radii.reduce((a, b) => a + b, 0); let left = n;
  const cnt = radii.map((r, i) => { const c = i === R - 1 ? left : Math.round(n * r / sum); left -= c; return c; });
  // standard parliament chart: every seat position (rows of growing radius), sorted by angle from left to right (ties by radius), then dealt to the groups in order: one contiguous wedge per group
  const pts = []; radii.forEach((r, i) => { for (let j = 0; j < cnt[i]; j++) pts.push([Math.PI * (1 - (cnt[i] === 1 ? 0.5 : j / (cnt[i] - 1))), r]); });
  pts.sort((p, q) => (Math.abs(q[0] - p[0]) > 1e-9 ? q[0] - p[0] : p[1] - q[1]));
  const dot = Math.min(sp * 0.42, 9, cnt[R - 1] > 1 ? Math.PI * r1 / (cnt[R - 1] - 1) * 0.42 : 9, n > 30 ? 7 : 8);
  const body = pts.map((p, i) => `<circle cx="${(100 + p[1] * Math.cos(p[0])).toFixed(1)}" cy="${(100 - p[1] * Math.sin(p[0])).toFixed(1)}" r="${dot.toFixed(2)}" fill="${esc(elGC(seats[i]))}"/>`).join('');
  return `<svg class="el-hemi" viewBox="0 0 200 108" role="img" aria-label="Hemiciclo: ${n} escaños">${body}<text x="100" y="94" text-anchor="middle" class="el-ht">${n}</text><text x="100" y="104" text-anchor="middle" class="el-hs">escaños</text></svg>`;
}
function elecHead(h2) {
  return `<button class="x" id="xbtn" aria-label="Cerrar y volver a España de un vistazo">×</button><div class="eyebrow">Elecciones</div>${elSelHTML()}<h2 class="p-h sw-h">${esc(h2)}</h2>`;
}
function elecCongHTML() {
  const e = elCong(), M = EL.H.meta.grupos, code = EL.prov, ag = elProvAgg(e, code), pn = code && PROV[code] ? PROV[code].name : '';
  let h = elecHead('Congreso ' + elFecha(e.fecha));
  if (!ag) return h + `<p class="cap">Sin dato de esta provincia.</p>`;
  const tot = ag.groups.reduce((a, g) => a + g.escanos, 0);
  h += code ? `<div class="el-scope"><b>${esc(pn)}</b><button type="button" class="el-tg" data-elnat="1">España</button></div>` : `<div class="el-scope"><b>España</b><span class="cap">Pulsa una provincia del mapa para ver su resultado.</span></div>`;
  h += elHemi(ag.groups, tot);
  const val = ag.validos, rows = ag.groups.filter((g) => g.id !== 'otros' && (g.escanos > 0 || g.votos / val >= 0.01)), mx = Math.max(0.01, ...rows.map((g) => g.votos / val * 100));
  h += `<ul class="el-cards" aria-label="Resultado por grupo">${rows.map((g) => { const m = M[g.id] || {}, pc = g.votos / val * 100; return elCard(elGC(g.id), elGS(e, g.id), m.nombre || g.id, g.escanos, 'escaños', NF1.format(pc) + ' %', NF0.format(g.votos) + ' votos', pc / mx * 100); }).join('')}</ul>`;
  const shown = new Set(rows.map((g) => g.id)), rest = ag.groups.filter((g) => !shown.has(g.id)), rv = rest.reduce((a, g) => a + g.votos, 0), rs = rest.reduce((a, g) => a + g.escanos, 0);
  if (rv > 0) h += `<p class="cap el-note">Otras candidaturas: ${esc(NF1.format(rv / val * 100))} % de los votos válidos${rs ? ', ' + rs + ' escaños' : ''}.</p>`;
  if (ag.censo) h += `<p class="cap el-note">Participación ${esc(NF1.format(ag.votantes / ag.censo * 100))} % (${esc(NF0.format(ag.votantes))} de ${esc(NF0.format(ag.censo))} electores). Votos en blanco: ${esc(NF0.format(ag.blancos || 0))}; nulos: ${esc(NF0.format(ag.nulos || 0))}.</p>`;
  h += `<p class="cap el-note">El % es sobre los votos válidos. Los grupos reúnen las candidaturas del mismo partido y sus federaciones; no son bloques. El color de cada provincia es el del grupo más votado, no el de quien obtuvo más escaños.</p>`;
  return h;
}
function elecMuniHTML() {
  let h = elecHead('Municipales ' + (elReady() ? elDate(EL.year) : EL.year));
  if (!elReady()) return h + `<p class="cap">${EL.err ? 'No se pudieron cargar las elecciones. Prueba de nuevo en un rato.' : 'Cargando…'}</p>`;
  const E = elD(), { t, n } = elTally(EL.year);
  h += `<p class="p-sub">El color es el de la lista más votada, no el del alcalde: la alcaldía depende de los pactos. ${esc(NF0.format(n))} municipios con dato; los demás salen en gris.</p>`;
  const ks = Object.keys(t).filter((k) => t[k].votes > 0 || t[k].seats > 0).sort((a, b) => t[b].votes - t[a].votes), mx = Math.max(1, ...ks.map((k) => t[k].won));
  h += `<ul class="el-cards" aria-label="Listas por municipios ganados">${ks.map((k) => elCard(E.parties[k].color, E.parties[k].label, '', NF0.format(t[k].seats), 'concejales', NF0.format(t[k].won) + ' municipios', NF0.format(t[k].votes) + ' votos', t[k].won / mx * 100)).join('')}</ul>`;
  h += `<p class="cap el-note">Municipios: aquellos donde la lista fue la más votada. Votos y concejales: suma de las listas publicadas por municipio (las 8 más votadas en 2023, las 5 en 2019). ${E.parties.sumar && E.parties.sumar.note ? esc(E.parties.sumar.note) + ' ' : ''}${esc(E.meta.notes[0] || '')}</p>`;
  return h;
}
function elecRefHTML() {
  const R = EL.H.referendums[EL.ry], code = EL.prov, P = R.provincias, pn = code && PROV[code] ? PROV[code].name : '';
  let h = elecHead('Referéndum ' + elFecha(R.fecha));
  const a = code ? P[code] : Object.values(P).reduce((t, x) => { for (const k of ['censo', 'votantes', 'si', 'no', 'blanco', 'nulos']) t[k] = (t[k] || 0) + (x[k] || 0); return t; }, {});
  if (!a) return h + `<p class="cap">Sin dato de esta provincia.</p>`;
  const v = elRefV(a);
  h += `<p class="p-sub">${esc(R.consulta)}. ${esc(R.pregunta)}</p>`;
  h += code ? `<div class="el-scope"><b>${esc(pn)}</b><button type="button" class="el-tg" data-elnat="1">España</button></div>` : `<div class="el-scope"><b>España</b><span class="cap">Pulsa una provincia del mapa para ver su resultado.</span></div>`;
  const rows = [['Sí', 'Votos a favor', a.si, '#0f766e', v], ['No', 'Votos en contra', a.no, '#b45309', v], ['Blanco', 'Votos en blanco', a.blanco, '#8a96a3', v], ['Nulos', 'Votos nulos', a.nulos, '#b8b8b8', a.votantes]];
  h += `<ul class="el-cards" aria-label="Resultado del referéndum">${rows.map((r) => { const pc = r[4] ? r[2] / r[4] * 100 : 0; return elCard(r[3], r[0], r[1], NF1.format(pc) + ' %', '', NF0.format(r[2]) + ' votos', r[0] === 'Nulos' ? 'de los votantes' : 'de los válidos', pc); }).join('')}</ul>`;
  if (a.censo) h += `<p class="cap el-note">Participación ${esc(NF1.format(a.votantes / a.censo * 100))} % (${esc(NF0.format(a.votantes))} de ${esc(NF0.format(a.censo))} electores).</p>`;
  h += `<p class="cap el-note">El color de cada provincia es la diferencia entre el Sí y el No, en puntos sobre los votos válidos (sí + no + blancos), con el centro en Sí = No. Los nulos se cuentan sobre los votantes.</p>`;
  return h;
}
function elecRepHTML() {
  const e = EL.G.elecciones[EL.gy], M = EL.G.meta, cat = M.categorias;
  let h = elecHead('Generales ' + elFecha(e.fecha));
  const all = Object.keys(cat);
  if (EL.muni != null) {
    const code = CODES[EL.muni], r = e.municipios[code];
    h += `<div class="el-scope"><b>${esc(ROWS[EL.muni][1])}</b><button type="button" class="el-tg" data-elnat="1">Todos</button></div>`;
    if (!r || !r[0]) return h + `<p class="cap el-note">Sin dato: el Atlas no tiene resultados de este municipio en esta elección${e.parte_de && e.parte_de[code] ? ' (en los años 30 formaba parte de otro municipio)' : ''}.</p>`;
    const sh = e.categorias.map((k, i) => [k, r[8 + i]]).filter((x) => x[1] != null).sort((a, b) => b[1] - a[1]), mx = Math.max(1, ...sh.map((x) => x[1]));
    h += `<p class="cap el-note">${esc(M.estados[r[0]] || '')}${r[1] > 1 ? '; agrupa ' + r[1] + ' municipios de los años 30' : ''}. Porcentaje sobre el total de votos emitidos (candidaturas, blancos y nulos).</p>`;
    h += `<ul class="el-cards wide" aria-label="Votos por categoría">${sh.map((x) => elCard(EL_QP[all.indexOf(x[0]) % EL_QP.length], cat[x[0]].etiqueta, '', NF1.format(x[1] / 10) + ' %', '', '', '', x[1] / mx * 100)).join('')}</ul>`;
    if (r[7]) h += `<p class="cap el-note">${esc(NF1.format(r[7] / 10))} % de los votos no están en ninguna categoría (tablas agregadas de la fuente).</p>`;
    return h + `<p class="cap el-note">El voto era limitado y los bloques cambian de una circunscripción a otra: no compares porcentajes entre municipios de distintas circunscripciones.</p>`;
  }
  const n = {}; let tot = 0; for (const c in e.municipios) { const r = e.municipios[c]; if (r[0] > 0 && r[6] != null) { const k = e.categorias[r[6]]; n[k] = (n[k] || 0) + 1; tot++; } }
  const cv = (M.cobertura[EL.gy] || {})._total || {}, ks = all.filter((k) => n[k]).sort((a, b) => n[b] - n[a]), mx = Math.max(1, ...ks.map((k) => n[k]));
  h += `<p class="p-sub">El color es la categoría del Atlas con más votos en cada municipio. No hay escaños ni total nacional: el voto era limitado y los bloques cambian por circunscripción. Pulsa un municipio para ver sus porcentajes.</p>`;
  h += `<ul class="el-cards wide" aria-label="Categorías por municipios">${ks.map((k) => elCard(EL_QP[all.indexOf(k) % EL_QP.length], cat[k].etiqueta, '', NF0.format(n[k]), 'municipios', NF1.format(n[k] / tot * 100) + ' % de los municipios con ganador', '', n[k] / mx * 100)).join('')}</ul>`;
  h += `<p class="cap el-note">Cada cifra cuenta los municipios donde esa categoría fue la más votada; no es un porcentaje de voto nacional.</p>`;
  h += `<p class="cap el-note"><b>Cobertura:</b> ${esc(NF0.format(cv.completo || 0))} municipios con dato completo, ${esc(NF0.format(cv.incompleto || 0))} incompletos y ${esc(NF0.format(cv.sin_dato || 0))} sin dato (de ${esc(NF0.format(cv.municipios || 0))}).${EL.gy === '1933' ? ' Faltan provincias enteras en 1933.' : ''} Sin dato = gris con rayas.</p>`;
  return h;
}
function elecHTML() {
  if (!elReady()) return elecHead(EL.kind === 'c' ? 'Congreso ' + elCidLabel(EL.cid) : 'Municipales ' + EL.year) + `<p class="cap">${EL.err ? 'No se pudieron cargar las elecciones. Prueba de nuevo en un rato.' : 'Cargando…'}</p>`;
  let h = EL.kind === 'c' ? elecCongHTML() : EL.kind === 'r' ? elecRefHTML() : EL.kind === 'g' ? elecRepHTML() : elecMuniHTML();
  const m = /<ul class="el-cards"[\s\S]*?<\/ul>/.exec(h); EL.cards = m ? m[0] : ''; if (m) h = h.replace(m[0], ''); // the cards go to the column beside the map
  return h;
}
function elCardsPane() {
  let n = $('elc'); if (!n) { n = document.createElement('aside'); n.id = 'elc'; n.className = 'elc'; n.setAttribute('aria-label', 'Resultados por candidatura'); $('map').appendChild(n); }
  n.innerHTML = EL.on ? EL.cards : '';
}
$('pbody').addEventListener('change', (e) => { const s = e.target.closest && e.target.closest('#el-sel'); if (s && EL.on) { elGo(s.value); const n = $('el-sel'); if (n) n.focus(); } });
$('pbody').addEventListener('click', (e) => {
  if (e.target.closest('[data-elnat]') && EL.on) { elPick(null); return; }
  const m = e.target.closest('[data-eym]'); if (m) { if (EL.on && EL.data) elSetYear(m.dataset.eym); else { EL.my = m.dataset.eym; EL.myCode = st.sel != null ? CODES[st.sel] : null; renderPanel(); } const b = $('pbody').querySelector('[data-eym]'); if (b) b.focus(); }
});
/* personajes: famous people born in each municipality (personajes.json, 1.2 MB: fetched once, the first time a municipality or the view is opened) */
const PS = { on: false, data: null, p: null, err: false, scope: 'nat' };
function loadPers() {
  if (PS.data) return Promise.resolve(PS.data);
  if (!PS.p) PS.p = fetch(dataURL('../data/personajes.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => (PS.data = d)).catch((e) => { PS.p = null; PS.err = true; throw e; });
  return PS.p;
}
const psCls = (n) => (n <= 0 ? 5 : n === 1 ? 0 : n === 2 ? 1 : n <= 4 ? 2 : n <= 9 ? 3 : 4);
function psPaint() {
  palette = [1, 2, 3, 4, 5].map((n) => css('--seq-' + n, '#888')).concat([css('--nodata', '#d6d2c8')]);
  colors = new Uint8Array(N);
  for (let i = 0; i < N; i++) { const m = PS.data.munis[CODES[i]]; colors[i] = psCls(m ? m.length : 0); }
}
function psOff() { if (!PS.on) return; PS.on = false; setIndicator(st.key, st.yi, true); }
function closePers() { psOff(); renderPanel(); resize(); writeHash(); }
function openPers(fromHash) { teOff(true);
  const wasH = HS.on; if (wasH) histOff(false);
  elOff(); scExit(); PS.on = true; V.on = false; T.panel = false; WX.panel = false; hover = null;
  if (!fromHash) { st.sel = null; st.cmp = null; st.pick = false; if (phone()) { $('panel').classList.add('open'); syncCaret(); } }
  if (PS.data) psPaint();
  renderBar(); renderNat(); renderLegend(); renderYear(); mapLabel(); updateLabels(); renderPanel(); resize(); if (!fromHash) writeHash(); $('pbody').scrollTop = 0; if (wasH) redraw();
  loadPers().then(() => { if (PS.on) { psPaint(); renderLegend(); mapLabel(); updateLabels(); renderPanel(); renderAttr(); redraw(); } }).catch(() => { if (PS.on) renderPanel(); });
}
function psTip(i) { const m = PS.data.munis[CODES[i]], n = m ? m.length : 0; return `<b>${esc(ROWS[i][1])}</b><span>${n ? esc(NF0.format(n)) + (n === 1 ? ' personaje nacido aquí' : ' personajes nacidos aquí') : 'sin personajes en el fichero'}</span>`; }
function psLegendHTML() {
  const L = ['1', '2', '3 o 4', '5 a 9', '10 o más'];
  return `<li class="el-lh">Personajes con artículo en Wikipedia nacidos en el municipio:</li>` + L.map((t, k) => `<li><i style="background:${palette[k]}"></i>${esc(t)}</li>`).join('') + `<li><i style="background:var(--nodata)"></i>Ninguno</li>`;
}
function psAttr() { return PS.data && (PS.on || (st.sel != null && !SC.on && !HS.on && (PS.data.munis[CODES[st.sel]] || []).length)) ? 'Personajes: Wikidata (CC0).' : ''; }
function psYears(p, short) { const b = p[2], d = p[3]; if (!isNum(b)) return isNum(d) ? '† ' + d : ''; return isNum(d) ? `${b}-${d}` : (short ? 'n. ' : 'nacido en ') + b; }
function psName(p) { return p[6] ? `<a href="https://es.wikipedia.org/wiki/${encodeURIComponent(p[6])}" target="_blank" rel="noopener">${esc(p[1])}</a>` : esc(p[1]); }
function psRow(p, withMuni) {
  const ix = withMuni && p[7] != null ? IDX[p[7]] : null, where = ix != null ? ` · <button type="button" class="ps-m" data-psm="${esc(CODES[ix])}">${esc(ROWS[ix][1])}</button>` : '';
  return `<li class="ps-r"><b>${psName(p)}</b> <span class="ps-y">${esc(psYears(p, true))}</span>${p[4] ? `<span class="ps-o">${esc(p[4])}${where}</span>` : where ? `<span class="ps-o">${where.slice(3)}</span>` : ''}</li>`;
}
// Compact block in the municipality panel (inside .m-facts): top 3; the file loads when a municipality is opened.
function persBlock(code) {
  if (!PS.data) {
    if (!PS.err && lazyOk(code)) loadPers().then(() => { if (st.sel != null && CODES[st.sel] === code && !HS.on) { renderPanel(); renderAttr(); } }).catch(() => {});
    return '';
  }
  const l = PS.data.munis[code]; if (!l || !l.length) return '';
  return `<div class="m-pe"><p class="cap m-extra">Nacidos aquí</p><ul class="ps-l">${l.slice(0, 3).map((p) => psRow(p, false)).join('')}</ul>${l.length > 3 ? `<a class="ps-more" href="municipio.html#m=${esc(code)}">Ver los ${esc(NF0.format(l.length))} en la ficha</a>` : ''}</div>`;
}
function psScopeList() {
  const D2 = PS.data, sc = PS.scope;
  if (sc.startsWith('p:') && D2.provinces[sc.slice(2)]) return { title: 'Provincia de ' + ((PROV[sc.slice(2)] || {}).name || ''), list: D2.provinces[sc.slice(2)] };
  if (sc.startsWith('c:') && D2.ccaa[sc.slice(2)]) { const pr = Object.values(PROV).find((x) => x.ccaa === sc.slice(2)); return { title: pr ? pr.ccaa_name : '', list: D2.ccaa[sc.slice(2)] }; }
  return { title: 'España', list: D2.national.slice(0, 20) };
}
function psHTML() {
  let h = `<button class="x" id="xbtn" aria-label="Cerrar y volver a España de un vistazo">×</button><div class="eyebrow">Personajes</div><h2 class="p-h sw-h">Personajes famosos nacidos en cada municipio</h2>`;
  if (!PS.data) return h + `<p class="cap">${PS.err ? 'No se pudieron cargar los personajes. Prueba de nuevo en un rato.' : 'Cargando…'}</p>`;
  const pv = Object.entries(PROV).sort((a, b) => a[1].name.localeCompare(b[1].name, 'es')), cc = [], seen = {};
  for (const [, x] of pv) if (!seen[x.ccaa]) { seen[x.ccaa] = 1; cc.push([x.ccaa, x.ccaa_name]); }
  cc.sort((a, b) => a[1].localeCompare(b[1], 'es'));
  const opt = (v, t) => `<option value="${esc(v)}"${PS.scope === v ? ' selected' : ''}>${esc(t)}</option>`;
  const { title, list } = psScopeList();
  h += `<p class="p-sub">${esc(PS.data.meta.note)}. El color cuenta cuántos hay por municipio (hasta 10 por municipio en el fichero). Pulsa un municipio del mapa para ver los suyos.</p>`;
  h += `<label class="ps-sel"><span>Ver los más famosos de</span><select id="ps-scope">${opt('nat', 'España (los 20 primeros)')}<optgroup label="Comunidades">${cc.map(([c, n]) => opt('c:' + c, n)).join('')}</optgroup><optgroup label="Provincias">${pv.map(([c, x]) => opt('p:' + c, x.name)).join('')}</optgroup></select></label>`;
  h += `<h3 class="m-lab">${esc(title)}</h3><ol class="ps-l ps-top">${list.map((p) => psRow(p, true)).join('')}</ol><p class="cap el-note">Fama = número de Wikipedias con artículo. Fuente: Wikidata (CC0).</p>`;
  return h;
}
$('pbody').addEventListener('click', (e) => { const b = e.target.closest('[data-psm]'); if (b && IDX[b.dataset.psm] != null) select(b.dataset.psm); });
$('pbody').addEventListener('change', (e) => { if (e.target.id === 'ps-scope' && PS.on) { PS.scope = e.target.value; renderPanel(); const s = $('ps-scope'); if (s) s.focus(); } });
/* terrorismo: persons killed by terrorism per municipality of the act (terrorismo.json, Ministerio del Interior list, all authorships):
   proportional circles over the map, annual chart and notes in the panel. */
const TE = { on: false, data: null, p: null, err: false, svg: null };
const TE_COL = '#3f5163', TE_EXT = '#a9b8c6';
function loadTerr() {
  if (TE.data) return Promise.resolve(TE.data);
  if (!TE.p) TE.p = fetch(dataURL('../data/terrorismo.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => (TE.data = d)).catch((e) => { TE.p = null; TE.err = true; throw e; });
  return TE.p;
}
const teN = (code) => { const v = TE.data && TE.data.municipios[code]; return v == null ? 0 : v === '1-4' ? -1 : v; }; // 0 none, -1 "1 a 4", else the count
const teRad = (n) => (n < 0 ? 3 : 34 * Math.sqrt(n / 400));
const teSentence = (n) => (n > 0 ? `${NF0.format(n)} personas fallecidas (todas las autorías)` : n < 0 ? 'entre 1 y 4 personas fallecidas' : 'Sin registros en este listado');
function tePaint() { // base map in the neutral colour; the data are the circles
  const nod = css('--nodata', '#d6d2c8');
  palette = [nod, nod, nod, nod, nod, nod]; colors = new Uint8Array(N).fill(5);
}
/* view chrome: dock chips hidden while the view is on */
function teChrome() { $('bar').hidden = TE.on; document.body.classList.toggle('terr', TE.on); }
function teOff(quiet) {
  if (!TE.on) return; TE.on = false; teChrome(); if (TE.svg) TE.svg.textContent = '';
  renderBar(); renderNat(); renderAttr();
  if (!quiet) setIndicator(st.key, st.yi, true);
}
function closeTerr() { teOff(false); renderPanel(); resize(); writeHash(); }
function openTerr(fromHash) {
  const wasH = HS.on; if (wasH) histOff(false);
  elOff(); scExit(); PS.on = false; TE.on = true; V.on = false; T.panel = false; WX.panel = false; hover = null;
  if (!fromHash) { st.sel = null; st.cmp = null; st.pick = false; if (phone()) { $('panel').classList.add('open'); syncCaret(); } }
  if (TE.data) tePaint(); else { palette = palette.slice(); colors = new Uint8Array(N).fill(5); palette[5] = css('--nodata', '#d6d2c8'); }
  teChrome(); renderBar(); renderLegend(); renderNat(); renderYear(); mapLabel(); updateLabels(); renderPanel(); resize(); if (!fromHash) writeHash(); $('pbody').scrollTop = 0; if (wasH) redraw();
  loadTerr().then(() => { if (TE.on) { tePaint(); teChrome(); renderLegend(); renderNat(); mapLabel(); renderPanel(); renderAttr(); resize(); } }).catch(() => { if (TE.on) renderPanel(); });
}
/* circles over the municipal map: SVG in the overlay, area proportional to the count, larger first so small ones stay on top */
function teDraw() {
  if (!TE.svg) { TE.svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); TE.svg.setAttribute('class', 'te-circles'); TE.svg.setAttribute('aria-hidden', 'true'); ov.insertBefore(TE.svg, ov.firstChild); }
  if (!TE.on || !TE.data || HS.on) { if (TE.svg.firstChild) TE.svg.textContent = ''; return; }
  TE.svg.setAttribute('width', W); TE.svg.setAttribute('height', H);
  const list = [];
  for (const code in TE.data.municipios) { const c = CENT[code]; if (!c) continue; const n = teN(code), [x, y] = toScreen(c[0], c[1]), r = teRad(n); if (x + r < 0 || y + r < 0 || x - r > W || y - r > H) continue; list.push([n, x, y, r]); }
  list.sort((p, q) => q[0] - p[0]); // "1 a 4" (-1) last, so on top
  const sc = st.sel != null && CENT[CODES[st.sel]] ? toScreen(...CENT[CODES[st.sel]]) : null, sn = sc ? teN(CODES[st.sel]) : 0;
  TE.svg.innerHTML = list.map(([n, x, y, r]) => (n < 0 ? `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3" class="te-h"/>` : `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" class="te-c"/>`)).join('') + (sn ? `<circle cx="${sc[0].toFixed(1)}" cy="${sc[1].toFixed(1)}" r="${(teRad(sn) + 3).toFixed(1)}" class="te-s"/>` : '');
}
function teTip(i) { const n = teN(CODES[i]); return `<b>${esc(ROWS[i][1])}</b><span>${esc(n ? teSentence(n) : 'Sin registros en este listado')}</span>`; }
function teLegendHTML() {
  const sm = phone() ? 0.6 : 1; // phones: smaller reference circles (not to scale) so the legend fits in two rows
  const ref = (n) => { const r = teRad(n) * sm, s = Math.ceil(r * 2 + 2); return `<li><svg width="${s}" height="${s}" aria-hidden="true"><circle cx="${s / 2}" cy="${s / 2}" r="${r.toFixed(1)}" class="te-c"/></svg>${n}</li>`; };
  return '<li class="te-lh">Personas fallecidas por municipio:</li>' + [5, 50, 400].map(ref).join('') + '<li><svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="3" class="te-h"/></svg>1 a 4</li>' + (phone() ? '<li class="te-ns">tamaño no a escala</li>' : '');
}
/* annual bars (1960-2021): España in the view colour, extranjero stacked on top; the 3 tallest labelled */
function teChartSVG(w, h) {
  const A = TE.data.anual, Y0 = 1960, Y1 = 2021, L = 28, R = 6, T = 16, B = 18, pw = w - L - R, ph = h - T - B, bw = pw / (Y1 - Y0 + 1);
  const es = (y) => A.espana[y] || 0, ex = (y) => A.extranjero[y] || 0, tot = (y) => es(y) + ex(y), ys = []; for (let y = Y0; y <= Y1; y++) ys.push(y);
  const max = Math.ceil(Math.max(...ys.map(tot)) / 50) * 50, Y = (v) => T + ph - (v / max) * ph, X = (y) => L + (y - Y0) * bw;
  let s = `<svg class="te-ch" viewBox="0 0 ${w} ${h}" width="100%" height="${h}" role="img" aria-label="Gráfico de barras: personas fallecidas por año, de 1960 a 2021, todas las autorías">`;
  for (let v = 0; v <= max; v += 50) s += `<line x1="${L}" x2="${w - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" class="te-g"/>` + (v % 100 === 0 ? `<text x="${L - 4}" y="${(Y(v) + 3).toFixed(1)}" text-anchor="end" class="te-t">${v}</text>` : '');
  for (const y of ys) {
    const a = es(y), b = ex(y), x = (X(y) + 0.5).toFixed(1), wd = Math.max(1, bw - 1).toFixed(1);
    if (a) s += `<rect x="${x}" y="${Y(a).toFixed(1)}" width="${wd}" height="${(Y(0) - Y(a)).toFixed(1)}" fill="${TE_COL}"/>`;
    if (b) s += `<rect x="${x}" y="${Y(a + b).toFixed(1)}" width="${wd}" height="${(Y(a) - Y(a + b)).toFixed(1)}" fill="${TE_EXT}"/>`;
  }
  for (let y = Y0; y <= 2020; y += 10) s += `<line x1="${(X(y) + bw / 2).toFixed(1)}" x2="${(X(y) + bw / 2).toFixed(1)}" y1="${Y(0)}" y2="${Y(0) + 3}" class="te-g"/><text x="${(X(y) + bw / 2).toFixed(1)}" y="${h - 4}" text-anchor="middle" class="te-t">${y}</text>`;
  const placed = [], top = ys.slice().sort((p, q) => tot(q) - tot(p)).slice(0, 3);
  for (const y of top) { // label above its bar; slide to a side where no taller bar is under the text and no other label is
    const txt = `${y} · ${tot(y)}`, tw = txt.length * 5.6 + 2, cx = X(y) + bw / 2, ly = Y(tot(y)) - 4;
    for (const [x0, anchor] of [[cx - tw / 2, 'middle'], [cx - 2, 'start'], [cx - tw + 2, 'end']]) {
      const x1 = x0 + tw, under = ys.filter((q) => X(q) + bw > x0 && X(q) < x1 && q !== y).map(tot);
      if (x0 < 0 || x1 > w || (under.length && Math.max(...under) > tot(y)) || placed.some((p) => x0 < p[1] && x1 > p[0] && Math.abs(ly - p[2]) < 12)) continue;
      placed.push([x0, x1, ly]); s += `<text x="${(anchor === 'middle' ? cx : anchor === 'start' ? cx - 2 : cx + 2).toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="${anchor}" class="te-l">${txt}</text>`; break;
    }
  }
  return s + '</svg>';
}
function teHTML() {
  const x = st.sel != null ? `<button class="x" id="xbtn" aria-label="Quitar la selección">×</button>` : `<button class="x" id="xbtn" aria-label="Cerrar y volver a España de un vistazo">×</button>`;
  let h = `${x}<div class="eyebrow te-eb">Terrorismo</div><h2 class="p-h sw-h">Víctimas mortales del terrorismo</h2><p class="p-sub">Todas las autorías · listado de indemnizados del Ministerio del Interior (PDF de 21-03-2022)</p>`;
  if (!TE.data) return h + `<p class="cap">${TE.err ? 'No se pudieron cargar los datos. Prueba de nuevo en un rato.' : 'Cargando…'}</p>`;
  const m = TE.data.meta;
  if (st.sel != null) h += `<p class="te-sel"><b>${esc(ROWS[st.sel][1])}</b>: ${esc(teSentence(teN(CODES[st.sel])))}</p>`;
  h += `<ul class="te-n"><li><b>${NF0.format(m.total)}</b><span>personas fallecidas</span></li><li><b>${NF0.format(m.en_espana)}</b><span>en España</span></li><li><b>${NF0.format(m.extranjero)}</b><span>en el extranjero</span></li></ul>`;
  h += `<div class="te-chart">${teChartSVG(328, 160)}</div><p class="cap">Personas por año del atentado, todas las autorías</p>`;
  h += `<p class="cap te-note">Se cuentan personas fallecidas, no atentados. El municipio es el del lugar del atentado, no el de residencia. La fuente no identifica la autoría. Los municipios con menos de 5 víctimas se muestran como «1 a 4».</p>`;
  h += `<p class="cap te-src">Origen de los datos: <a href="${esc(m.url)}" target="_blank" rel="noopener">Ministerio del Interior</a> (PDF de 21-03-2022). Elaboración propia; el Ministerio no participa ni respalda este mapa.</p>`;
  return h + `<a class="full te-eta" href="historia.html#h=1983">Hitos de ETA en el modo Historia</a>`;
}
function tePanel() {
  $('ptitle').textContent = 'Terrorismo'; $('pbody').innerHTML = teHTML();
  $('xbtn').onclick = st.sel != null ? () => select(null) : closeTerr; syncCaret(); renderAttr();
}
/* transparencia: the "Transparencia" view (Junta contracts, BOJA, crime; aggregates only, each file fetched when its tab is first shown) */
const TR = { tab: 'c', y: {}, files: {}, err: {}, muni: null };
const TR_TABS = [['c', 'Contratos de la Junta', 'contracts_junta'], ['b', 'Boletín (BOJA)', 'boja'], ['d', 'Delitos', 'safety'], ['p', 'Pago a proveedores', 'pmp'], ['v', 'Deuda viva', 'deuda_viva'], ['e', 'Presupuesto ejecutado', 'conprel']];
const TR_FILE = { c: 'contracts_junta', b: 'boja', d: 'safety', p: 'pmp', v: 'deuda_viva', e: 'conprel' };
function loadTransp(tab) {
  const n = TR_FILE[tab]; if (!n || TR.files[n] || TR.err[n] === 'loading') return;
  TR.err[n] = 'loading'; delete TR.err[n + '!'];
  fetch(dataURL('../data/' + n + '.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then((d) => { TR.files[n] = d; delete TR.err[n]; }).catch(() => { TR.err[n] = 'err'; })
    .finally(() => { if (V.on && V.kind === 'transp') renderPanel(); });
}
function openTransp() { teOff(true);
  const wasH = HS.on; if (wasH) histOff(false); // opening a view closes Historia
  const muni = st.sel != null ? CODES[st.sel] : null;
  elOff(); psOff(); scExit(); V.on = true; V.kind = 'transp'; V.err = false; TR.muni = muni; st.sel = null; st.cmp = null; st.pick = false; hover = null; T.panel = false; WX.panel = false;
  if (phone()) { $('panel').classList.add('open'); syncCaret(); }
  updateLabels(); renderPanel(); resize(); writeHash(); $('pbody').scrollTop = 0; if (wasH) redraw();
  loadTransp(TR.tab);
}
const trN = (v) => (isNum(v) ? NF0.format(v) : 'Sin dato');
const trPct = (a, b) => (isNum(a) && isNum(b) && b > 0 ? NF1.format(a / b * 100) + ' %' : 'Sin dato');
const trChange = (a, b) => (isNum(a) && isNum(b) && b > 0 ? (a >= b ? '+' : '−') + NF1.format(Math.abs(a / b - 1) * 100) + ' %' : 'Sin dato');
function trTiles(a) { return `<ul class="tr-t">${a.map((x) => `<li><b>${esc(x[1])}</b><span>${esc(x[0])}</span></li>`).join('')}</ul>`; }
// rows: [{l, v (bar value), t (text), s (small line)?}]
function trBars(rows, cls) {
  const mx = Math.max(1, ...rows.map((r) => r.v || 0));
  return `<div class="bars"><ul>${rows.map((r) => `<li class="sr"><div class="sr-t"><span>${esc(r.l)}</span><b class="row-v">${esc(r.t)}</b></div><div class="track ${r.c || cls || 'hi'}"><i style="width:${Math.max(1, (r.v || 0) / mx * 100)}%"></i></div>${r.s ? `<div class="cap">${esc(r.s)}</div>` : ''}</li>`).join('')}</ul></div>`;
}
function trYears(ys, tab) { const y = TR.y[tab] && ys.includes(TR.y[tab]) ? TR.y[tab] : ys[ys.length - 1]; return [y, `<div class="seg" role="group" aria-label="Año">${ys.map((x) => `<button type="button" data-ty="${esc(x)}" aria-pressed="${x === y}"${x === y ? ' class="on"' : ''}>${esc(x)}</button>`).join('')}</div>`]; }
function trContracts(d) {
  const ys = (d.years || []).map(String); if (!ys.length || !d.provinces) return '<p class="cap">Sin datos de contratos.</p>';
  const [y, seg] = trYears(ys, 'c');
  const ps = Object.values(d.provinces).map((p) => ({ name: p.name, ...(p[y] || {}) })).filter((p) => isNum(p.n));
  const n = ps.reduce((a, p) => a + p.n, 0), amt = ps.reduce((a, p) => a + (p.amount || 0), 0);
  const sg = ps.reduce((a, p) => a + (p.single_bidder || 0), 0), bk = ps.reduce((a, p) => a + (p.bidders_known || 0), 0);
  const organs = (d.organs || []).map((o) => ({ name: o.name, ...((o.by_year || {})[y] || {}) })).filter((o) => isNum(o.amount)).sort((a, b) => b.amount - a.amount).slice(0, 5);
  let h = seg + trTiles([['Contratos menores ' + y, trN(n)], ['Importe adjudicado', trEur(amt)], ['Con un solo licitador', trPct(sg, bk)]]);
  h += '<h3 class="m-lab">Importe por provincia</h3>' + trBars(ps.sort((a, b) => (b.amount || 0) - (a.amount || 0)).map((p) => ({ l: p.name, v: p.amount, t: trEur(p.amount), s: NF0.format(p.n) + ' contratos' })));
  if (organs.length) h += '<h3 class="m-lab">Órganos con más importe</h3>' + trBars(organs.map((o) => ({ l: o.name, v: o.amount, t: trEur(o.amount), s: isNum(o.n) ? NF0.format(o.n) + ' contratos' : '' })), 'lo');
  return h + `<p class="cap">${esc([d.note, d.year_meaning && 'Año: ' + d.year_meaning + '.', d.amount_basis && 'Importes ' + d.amount_basis + '.'].filter(Boolean).join(' '))}</p>`;
}
function trBoja(d) {
  const ys = (d.years || Object.keys(d.by_year_section || {})).map(String); if (!ys.length) return '<p class="cap">Sin datos del BOJA.</p>';
  const [y, seg] = trYears(ys, 'b'), o = (d.by_year_section || {})[y] || {};
  const tot = Object.values(o).filter(isNum).reduce((a, b) => a + b, 0);
  const secs = (d.sections || []).map((s) => ({ l: s.name, v: o[s.id] || 0, t: trN(o[s.id]) })).sort((a, b) => b.v - a.v);
  const orgs = (d.by_organisation || []).map((g) => ({ l: g.name, v: (g.counts || {})[y], t: trN((g.counts || {})[y]) })).filter((g) => isNum(g.v)).sort((a, b) => b.v - a.v).slice(0, 6);
  let h = seg + trTiles([['Disposiciones ' + y, trN(tot)], ['Secciones', trN((d.sections || []).length)]]);
  h += '<h3 class="m-lab">Por sección</h3>' + trBars(secs);
  if (orgs.length) h += '<h3 class="m-lab">Quién más publica</h3>' + trBars(orgs, 'lo');
  return h + `<p class="cap">${esc(d.note || '')}${y === ys[ys.length - 1] ? ' El último año puede estar incompleto.' : ''}</p>`;
}
function trSafety(d) {
  const ys = (d.years || []).map(String).sort(), yN = ys[ys.length - 1], yP = ys.length > 1 ? ys[ys.length - 2] : null;
  if (!yN || !d.national) return '<p class="cap">Sin datos de delitos.</p>';
  const tot = (o, y) => (o && o[y] && isNum(o[y].total) ? o[y].total : null), rate = (o, y) => (tot(o, y) != null && o.population > 0 ? tot(o, y) / o.population * 1000 : null);
  const nat = d.national;
  let h = '';
  const mu = TR.muni && d.municipalities && d.municipalities[TR.muni];
  if (mu) h += `<div class="sw-al tr-mu"><p><b>${esc(mu.name)}</b>: ${esc(trN(tot(mu, yN)))} hechos conocidos en ${esc(yN)} (${isNum(rate(mu, yN)) ? esc(NF1.format(rate(mu, yN))) : 'sin dato'} por 1.000 habitantes)${yP ? ', ' + esc(trChange(tot(mu, yN), tot(mu, yP))) + ' frente a ' + esc(yP) : ''}.</p></div>`;
  h += trTiles([['Hechos conocidos ' + yN, trN(tot(nat, yN))], ['Por 1.000 habitantes', isNum(rate(nat, yN)) ? NF1.format(rate(nat, yN)) : 'Sin dato'], ['Cambio' + (yP ? ' ' + yP + '-' + yN : ''), yP ? trChange(tot(nat, yN), tot(nat, yP)) : 'Sin dato']]);
  const typ = (d.typologies || []).filter((t) => t.additive && t.key !== 'conventional' && nat[yN] && isNum(nat[yN][t.key])).map((t) => ({ l: t.label, v: nat[yN][t.key], t: NF0.format(nat[yN][t.key]) })).sort((a, b) => b.v - a.v).slice(0, 6);
  if (typ.length) h += `<h3 class="m-lab">Por tipo de hecho, ${esc(yN)}</h3>` + trBars(typ);
  const prov = Object.values(d.provinces || {}).map((p) => ({ l: p.name, v: rate(p, yN) })).filter((p) => isNum(p.v)).sort((a, b) => b.v - a.v).slice(0, 8).map((p) => ({ ...p, t: NF1.format(p.v) }));
  if (prov.length) h += `<h3 class="m-lab">Provincias con más hechos por 1.000 habitantes</h3>` + trBars(prov, 'lo');
  h += `<p class="cap">${esc(d.note || '')} Es una tasa sobre los residentes: no es un ranking de seguridad.</p><button type="button" class="full" id="tr-map">Ver en el mapa</button>`;
  return h;
}
function trDeuda(d) {
  const m = d.meta || {}, t = d.totals || {}, y = d.years[d.years.length - 1];
  const cc = (d.ccaa || []).slice().sort((a, b) => b.pc - a.pc).map((r) => ({ l: r.n, v: r.pc, t: NF0.format(Math.round(r.pc)) + ' €' }));
  let h = `<p class="p-sub">Deuda viva de los ayuntamientos a ${esc(dvDate(y))}. En barras, euros por habitante en cada comunidad.</p>`;
  h += trTiles([['Deuda total', trEur(t.debt)], ['Sin deuda', isNum(t.n_zero) && t.n_data ? NF0.format(t.n_zero) + ' de ' + NF0.format(t.n_data) : 'Sin dato'], ['Año', String(y)]]);
  h += '<h3 class="m-lab">Comunidades autónomas, € por habitante</h3>' + trBars(cc);
  return h + `<p class="cap">${esc(m.population_basis ? m.population_basis + '. ' : '')}Un ayuntamiento sin cifra un año sale sin dato.</p>`;
}
function trPresup(d) {
  const m = d.meta || {}, t = d.totals || {}, c = m.counts || {};
  const cc = (d.ccaa || []).slice().sort((a, b) => b.pc - a.pc).map((r) => ({ l: r.n, v: r.pc, t: NF0.format(Math.round(r.pc)) + ' €' }));
  let h = `<p class="p-sub">Lo que gastaron los ayuntamientos en ${esc(d.year)}, según sus cuentas liquidadas. En barras, euros por habitante en cada comunidad.</p>`;
  h += trTiles([['Gasto liquidado', trEur(t.g)], ['Ejecutado del presupuesto', isNum(t.ex) ? NF0.format(Math.round(t.ex)) + ' %' : 'Sin dato'], ['Con cuentas', isNum(t.n_data) && t.n ? NF0.format(t.n_data) + ' de ' + NF0.format(t.n) : 'Sin dato']]);
  h += '<h3 class="m-lab">Comunidades autónomas, € por habitante</h3>' + trBars(cc);
  return h + `<p class="cap">${esc(m.population_basis ? m.population_basis + '. ' : '')}${isNum(c.sin_dato) ? esc(NF0.format(c.sin_dato)) + ' ayuntamientos no rindieron cuentas (toda Álava, casi toda Navarra y varios pueblos pequeños) y salen sin dato. ' : ''}Cuentas consolidadas con sus entes dependientes.</p>`;
}
function transpHTML() {
  let h = `<button class="x" id="xbtn" aria-label="Cerrar y volver a España de un vistazo">×</button><div class="eyebrow">Transparencia</div><h2 class="p-h sw-h">Qué publica y qué registra lo público</h2><p class="p-sub">Solo agregados: recuentos e importes, sin nombres de personas ni de empresas adjudicatarias.</p>`;
  h += `<div class="seg" role="group" aria-label="Apartado">${TR_TABS.map((x) => `<button type="button" data-tt="${x[0]}" aria-pressed="${x[0] === TR.tab}"${x[0] === TR.tab ? ' class="on"' : ''}>${esc(x[1])}</button>`).join('')}</div>`;
  const n = TR_FILE[TR.tab], d = TR.files[n];
  if (!d) return h + `<p class="cap">${TR.err[n] === 'err' ? 'No se pudieron cargar estos datos. Prueba de nuevo en un rato.' : 'Cargando…'}</p>`;
  h += TR.tab === 'c' ? trContracts(d) : TR.tab === 'b' ? trBoja(d) : TR.tab === 'p' ? trPmp(d) : TR.tab === 'v' ? trDeuda(d) : TR.tab === 'e' ? trPresup(d) : trSafety(d);
  return h + (d.updated ? `<p class="cap">Datos a fecha de ${esc(d.updated)}.</p>` : '');
}
function trShort(l) { const m = /Origen de los datos: ([^".]+)/.exec(l || ''); return /CC BY 4\.0|BY 4\.0/.test(l || '') ? 'CC BY 4.0' : m ? 'Origen de los datos: ' + m[1].trim() : ''; }
function transpAttr() {
  if (!V.on || V.kind !== 'transp' || st.sel != null || T.panel || WX.panel) return '';
  const d = TR.files[TR_FILE[TR.tab]]; if (d && (TR.tab === 'p' || TR.tab === 'v' || TR.tab === 'e')) return (d.meta && d.meta.attribution ? d.meta.attribution : 'Origen de los datos: Ministerio de Hacienda') + '.';
  if (!d || !d.attribution) return '';
  return d.attribution.map((a) => `${a.source}${trShort(a.license) ? ' (' + trShort(a.license) + ')' : ''}.`).join(' ');
}
/* search */
const ART_RE = /^(?:a|o|os|as|el|la|los|las|l'|les|es|sa)(?: |(?<=l')(?=.))/;
// Exact name (also without the leading article and per "A / B" part) -> 0; starts with or a word starts with -> 1; contains -> 2.
function searchRank(n, nq) {
  if (n === nq) return 0;
  for (const part of n.split(' / ')) { if (part === nq || part.replace(ART_RE, '') === nq) return 0; }
  if (n.startsWith(nq) || n.includes(' ' + nq) || n.includes('-' + nq) || n.includes('/' + nq)) return 1;
  return n.includes(nq) ? 2 : 9;
}
function search(q) {
  const nq = norm(q.trim()); if (!nq) return []; const out = [];
  ROWS.forEach((r, i) => { const rank = searchRank(norm(r[1]), nq); if (rank < 9) out.push([rank, -(r[4] || 0), i]); });
  return out.sort((a, b) => a[0] - b[0] || a[1] - b[1]).slice(0, 8).map((x) => x[2]);
}
const input = $('q'), qlist = $('q-list'); let results = [], qAct = -1;
const announce = (t) => { const a = $('sr-live'); if (a) a.textContent = t; };
function focusPanelHead(n = 0) {
  // The ficha can re-render when its data arrives (the new h2 replaces the focused one): refocus while nothing else holds the focus.
  const ae = document.activeElement;
  if (n > 0 && ae && ae !== document.body) return;
  const h = $('panel').querySelector('h2.name, h2'); if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
  if (n < 30) setTimeout(() => focusPanelHead(n + 1), 150);
}
function qPaint() {
  if (!input.value.trim()) { qlist.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); return; }
  qlist.innerHTML = suggestHTML(results, 'q', qAct); qlist.hidden = false; input.setAttribute('aria-expanded', 'true');
  if (qAct >= 0) input.setAttribute('aria-activedescendant', 'q-opt' + qAct); else input.removeAttribute('aria-activedescendant');
}
function qClose() { qlist.hidden = true; qAct = -1; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); }
function qChoose(i) { closeNav(); qClose(); input.value = ''; select(CODES[i]); input.blur(); focusPanelHead(); announce(ROWS[i][1] + ': datos en el panel'); }
input.addEventListener('input', () => { results = search(input.value); qAct = -1; qPaint(); });
input.addEventListener('keydown', (e) => {
  if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && results.length && !qlist.hidden) { e.preventDefault(); qAct = e.key === 'ArrowDown' ? (qAct + 1) % results.length : (qAct <= 0 ? results.length - 1 : qAct - 1); qPaint(); }
  else if (e.key === 'Enter' && results.length) { e.preventDefault(); qChoose(results[qAct >= 0 ? qAct : 0]); }
  else if (e.key === 'Escape') { qClose(); input.value = ''; results = []; }
});
qlist.addEventListener('pointerdown', (e) => { const li = e.target.closest('li[data-i]'); if (li) { e.preventDefault(); qChoose(+li.dataset.i); } });
// Inline search of the comparison: button -> input with suggestions -> pick B.
$('pbody').addEventListener('click', (e) => {
  if (e.target.closest('#cmpb')) { st.pick = true; pickQ = ''; renderPanel(); }
  if (e.target.closest('#scb') && st.sel != null) scEnter(CODES[st.sel]);
  if (e.target.closest('[data-scq]')) scExit();
  if (e.target.closest('#scx')) { SC.sec = null; renderPanel(); schedule(false); }
});
let cqRes = [], cqAct = -1;
function cqPaint() {
  const l = $('cq-list'), c = $('cq'); if (!l || !c) return;
  l.hidden = !pickQ.trim(); l.innerHTML = pickQ.trim() ? suggestHTML(cqRes, 'cq', cqAct) : ''; c.setAttribute('aria-expanded', String(!l.hidden));
  if (cqAct >= 0) c.setAttribute('aria-activedescendant', 'cq-opt' + cqAct); else c.removeAttribute('aria-activedescendant');
}
$('pbody').addEventListener('input', (e) => {
  if (e.target.id !== 'cq') return;
  pickQ = e.target.value; cqRes = search(pickQ).filter((i) => i !== st.sel); cqAct = -1; cqPaint();
});
$('pbody').addEventListener('keydown', (e) => {
  if (e.target.id !== 'cq') return;
  if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && cqRes.length) { e.preventDefault(); cqAct = e.key === 'ArrowDown' ? (cqAct + 1) % cqRes.length : (cqAct <= 0 ? cqRes.length - 1 : cqAct - 1); cqPaint(); }
  if (e.key === 'Enter') { const res = search(pickQ).filter((i) => i !== st.sel); if (res.length) setCompare(CODES[res[cqAct >= 0 && cqAct < res.length ? cqAct : 0]]); }
  if (e.key === 'Escape') { e.stopPropagation(); st.pick = false; pickQ = ''; renderPanel(); }
});
$('pbody').addEventListener('pointerdown', (e) => { const li = e.target.closest('#cq-list li[data-i]'); if (li) { e.preventDefault(); setCompare(CODES[+li.dataset.i]); } });
/* bar, menus, layers */
$('bar').addEventListener('click', (e) => {
  const b = e.target.closest('#cby'); if (!b || b.disabled) return;
  const m = $('mmenu'), open = m.hidden;
  if (open) {
    const cur = SC.on ? SC.key : st.key, view3 = !SC.on && (EL.on || PS.on || TE.on), it = (i) => `<button class="it${cur === i.key && !view3 ? ' on' : ''}${SC.on && !scHas(i.key) ? ' off' : ''}" data-k="${i.key}"${SC.on && !scHas(i.key) ? ' disabled' : ''}>${esc(SHORT[i.key])}</button>`;
    m.innerHTML = `<div class="mh">Principales</div>${IND.filter((i) => MAIN.includes(i.key)).map(it).join('')}<div class="mh">Más datos</div>${IND.filter((i) => !MAIN.includes(i.key)).map(it).join('')}`;
    m.hidden = false; const r = b.getBoundingClientRect(); m.style.left = Math.max(8, Math.min(innerWidth - m.offsetWidth - 8, r.left + r.width / 2 - m.offsetWidth / 2)) + 'px'; m.style.maxHeight = Math.max(120, r.top - 16) + 'px'; m.style.top = Math.max(8, r.top - m.offsetHeight - 8) + 'px';
    const on = m.querySelector('.on'); if (on) on.scrollIntoView({ block: 'nearest' });
  } else m.hidden = true;
  b.setAttribute('aria-expanded', String(open));
});
$('mmenu').addEventListener('click', (e) => { const b = e.target.closest('[data-k]'); if (!b || b.disabled) return; $('mmenu').hidden = true; if ($('cby')) $('cby').setAttribute('aria-expanded', 'false'); setIndicator(b.dataset.k); });
/* Capas panel: one setLayer for the checkbox, the bulk buttons and the hash; syncLayersUI keeps checkboxes and counts in step with st.layers */
function setLayer(k, on) {
  on = !!on;
  if (k === 'trains') setTrains(on); else if (k === 'planes') setPlanes(on); else if (k === 'weather') setWeather(on); else if (k === 'energy') setEnergy(on); else if (k === 'nuclear') setNuclear(on);
  else if (k === 'hospitals') setHospitals(on); else if (k === 'fuel') setFuel(on); else if (k === 'chargers') setChargers(on); else if (k === 'stations') setStations(on); else if (k === 'radars') setRadars(on); else if (k === 'bano') setBano(on); else if (k === 'edar') setEdar(on); else if (k === 'quakes') setQuakes(on); else if (k === 'gdacs') setGdacs(on); else if (k === 'fires') setFires(on); else if (k === 'aire') setAire(on); else if (k === 'traffic') setTraffic(on); else st.layers[k] = on;
}
function layersChanged() { tip.hidden = true; syncLayersUI(); renderAttr(); placeMarks(); updateLabelsPlace(); writeHash(); }
$('lplist').addEventListener('change', (e) => { const l = e.target.dataset.l; if (!l) return; setLayer(l, e.target.checked); layersChanged(); });
$('lpall').addEventListener('click', () => { for (const k of LAYER_KEYS) if (layerAvail(k) && !LAYER_LIVE.includes(k)) setLayer(k, true); layersChanged(); });
$('lpnone').addEventListener('click', () => { for (const k of LAYER_KEYS) if (st.layers[k]) setLayer(k, false); layersChanged(); });
$('lpq').addEventListener('input', filterLayers);
$('lplist').addEventListener('click', (e) => {
  const h = e.target.closest('.lg-h'); if (!h) return; const body = h.nextElementSibling, open = body.hidden;
  body.hidden = !open; h.setAttribute('aria-expanded', String(open)); h.parentElement.classList.toggle('shut', !open);
});
function lpOpen(open, user) {
  const lp = $('lp'); if (user) lp.dataset.user = '1';
  if (phone()) { document.body.classList.toggle('lp-open', open); $('lfab').setAttribute('aria-expanded', String(open)); } else lp.classList.toggle('shut', !open);
  $('layers').setAttribute('aria-expanded', String(open)); if (W) resize();
}
$('layers').addEventListener('click', () => lpOpen(phone() ? false : $('lp').classList.contains('shut'), true));
$('lfab').addEventListener('click', () => lpOpen(!document.body.classList.contains('lp-open'), true));
function updateLabelsPlace() { placeLabels(); }
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  const ae = document.activeElement, inL = phone() && ae && ae.closest && ae.closest('#lp');
  closeNav(); $('mmenu').hidden = true; if ($('cby')) $('cby').setAttribute('aria-expanded', 'false'); qlist.hidden = true; tip.hidden = true;
  if (phone() && document.body.classList.contains('lp-open')) { lpOpen(false, true); if (inL) $('lfab').focus(); return; }
  if (RS.sel) clearRadarSel(); else if (SC.on) scExit(); else if (WX.panel) closeWxPanel(); else if (V.on) closeSueldos(); else if (st.pick) { st.pick = false; pickQ = ''; renderPanel(); } else if (st.cmp != null) setCompare(null); else if (st.sel != null) select(null); else if (EL.on && (elProvMode() && EL.prov || EL.kind === 'g' && EL.muni != null)) elPick(null); else if (EL.on) closeElec(); else if (PS.on) closePers(); else if (HS.on && !(e.target.closest && e.target.closest('#q'))) histOff();
});
document.addEventListener('click', (e) => {
  if (!e.target.closest('#cby') && !e.target.closest('#mmenu')) { $('mmenu').hidden = true; if ($('cby')) $('cby').setAttribute('aria-expanded', 'false'); }
  if (phone() && document.body.classList.contains('lp-open') && !e.target.closest('#lp') && !e.target.closest('#lfab')) lpOpen(false, true);
  if (!e.target.closest('.search')) qlist.hidden = true;
});
$('yrr').addEventListener('input', (e) => { stopPlay(); setYear(+e.target.value); });
$('play').addEventListener('click', togglePlay);
function syncCaret() {
  const pn = $('panel'), o = pn.classList.contains('open');
  if (o || st.sel == null || st.cmp != null || HS.on || V.on || T.panel || WX.panel || PS.on || TE.on || SC.on) pn.classList.remove('peek');
  const pk = pn.classList.contains('peek');
  $('phead').setAttribute('aria-expanded', String(o)); $('pcar').textContent = o ? '▾' : '▴';
  document.body.classList.toggle('sheet-open', o); document.body.classList.toggle('sheet-peek', pk);
  shellSync();
}
$('phead').addEventListener('click', () => { if (swallowClick) { swallowClick = false; return; } const pn = $('panel'); if (pn.classList.contains('peek')) { pn.classList.remove('peek'); pn.classList.add('open'); } else pn.classList.toggle('open'); syncCaret(); resize(); });
let swallowClick = false, dragY = null; // dragging the sheet head up opens a peeking sheet, as a tap does
$('phead').addEventListener('touchstart', (e) => { dragY = e.touches.length === 1 ? e.touches[0].clientY : null; }, { passive: true });
$('phead').addEventListener('touchend', (e) => { const pn = $('panel'); if (dragY != null && pn.classList.contains('peek') && dragY - e.changedTouches[0].clientY > 24) { swallowClick = true; setTimeout(() => { swallowClick = false; }, 400); pn.classList.remove('peek'); pn.classList.add('open'); syncCaret(); resize(); } dragY = null; }, { passive: true });
window.addEventListener('resize', () => resize());

/* Historia mode: the peninsula through the cuts of historia.json (entities are SVG paths in the same box as the municipality paths).
   Self-contained block: state in HS, entry points histOn / histOff / histApply; hooks in redraw, renderPanel, renderAttr, writeHash, applyHash. */
const HS = { on: false, data: null, loading: null, ci: 0, play: 0, muni: {}, land: null, hatch: {}, start: 722, barH: 150, drag: null, ct: 0, pf: 0, lc: null, lk: '', drawn: false, fr: null, bw: 0, eq: false, leg: '', pcut: -1 };
function histLoad() {
  if (HS.data) return Promise.resolve(HS.data);
  return (HS.loading = HS.loading || fetch(dataURL('../data/historia.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => {
    for (const c of d.cortes) for (const e of c.entidades) if (e.d) e.p = new Path2D(e.d);
    return (HS.data = d);
  }).catch((err) => { HS.loading = null; throw err; }));
}
// Traced zones (the Civil War cuts): their paths live in a separate file, fetched the first time one of those cuts is drawn.
function histZonas() {
  if (HS.zonas || HS.zonasErr) return;
  HS.zonas = fetch(dataURL('../data/' + (HS.data.meta.zonas_fichero || 'historia_zonas.json'))).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((z) => {
    for (const c of HS.data.cortes) for (const e of c.entidades) if (e.ext && z.d[e.ext]) { e.d = z.d[e.ext]; e.p = new Path2D(e.d); }
    HS.shapes = null; HS.lk = '';
    if (HS.on) { redraw(); histLegend(); }
  }).catch(() => { HS.zonas = null; HS.zonasErr = true; if (HS.on) { $('note').hidden = false; $('note').textContent = 'No se pudieron cargar las zonas de este corte. Prueba de nuevo en un rato.'; } });
}
const histTraced = (cut) => [...new Set(cut.entidades.filter((e) => e.trazado).map((e) => e.trazado))];
// A municipality is never given a Civil War zone: the zones are approximate and the front moved every week.
const HIST_NOZONE = { nombre: 'zonas aproximadas, sin asignar por municipio', linaje: null };
const histCut = () => HS.data.cortes[HS.ci];
const BASE_TITLE = document.title;
const syncDocTitle = () => { const t = ($('ptitle').textContent || '').trim(); document.title = !t || t === 'España de un vistazo' ? BASE_TITLE : HS.on && HS.data && t === HS.data.cortes[HS.ci].titulo ? 'Historia ' + Math.floor(histCut().year) + ' | ' + BASE_TITLE : t.replace(/^\p{Extended_Pictographic}\s*/u, '') + ' | ' + BASE_TITLE; };
new MutationObserver(syncDocTitle).observe($('ptitle'), { childList: true, characterData: true, subtree: true });
const histColor = (e) => HS.data.linajes[e.linaje] || '#9aa0a6';
// OHM start/end dates belong to this version of the borders, not to the entity's whole life, so say so.
const histName = (e) => e.nombre.replace(/\s*\(.*\)\s*$/, '');
const histDates = (e) => { if (e.trazado) { const t = HS.data.meta.trazados[e.trazado]; return t ? `zona aproximada según «${t.titulo}» (${t.autor}, ${t.licencia})` : 'zona aproximada'; } const a = e.desde && histFmtDate(e.desde), b = e.hasta && histFmtDate(e.hasta), v = a && b ? `de ${a} a ${b}` : a ? `desde ${a}` : b ? `hasta ${b}` : ''; return v ? `límites dibujados según OpenHistoricalMap (versión ${v})` : ''; };
const histFmtDate = (t) => { const m = /^(-?)(\d+)/.exec(t); return m ? m[2].replace(/^0+(?=\d)/, '') + (m[1] ? ' a. C.' : '') : t; };
const histCanary = (i) => { const o = i * 4, cx = (BBOX[o] + BBOX[o + 2]) / 2, cy = (BBOX[o + 1] + BBOX[o + 3]) / 2; return cx > CANARY[0] && cx < CANARY[2] && cy > CANARY[1] && cy < CANARY[3]; };
// A whole year (#h=1937) opens the first cut of that year (1937.9, end of 1937), as its tick label says; any other value, the nearest cut.
const histNear = (year) => { const c = HS.data.cortes; if (Number.isInteger(year)) { const k = c.findIndex((x) => Math.floor(x.year) === year); if (k >= 0) return k; } let b = 0; c.forEach((x, i) => { if (Math.abs(x.year - year) < Math.abs(c[b].year - year)) b = i; }); return b; };
// Peninsula land: every municipality outside the Canary Islands inset, in one neutral colour.
function histLand() {
  if (!HS.land) {
    HS.land = [];
    for (let i = 0; i < N; i++) {
      if (PATHS[i] && !histCanary(i)) HS.land.push(i);
    }
  }
  return HS.land;
}
function histShapes() { return HS.shapes || (HS.shapes = HS.data.cortes.flatMap((c) => c.entidades.filter((e) => e.p).map((e) => e.p))); }
function histHatch(col) {
  const key = col + dpr; if (HS.hatch[key]) return HS.hatch[key];
  const sz = Math.round(8 * dpr), c = document.createElement('canvas'); c.width = c.height = sz; const g = c.getContext('2d');
  g.fillStyle = col; g.globalAlpha = 0.3; g.fillRect(0, 0, sz, sz); g.globalAlpha = 1; g.strokeStyle = col; g.lineWidth = 2 * dpr;
  g.beginPath(); for (const o of [0, -sz / 2, sz / 2]) { g.moveTo(o, sz + o); g.lineTo(sz + o, o); } g.stroke();
  return (HS.hatch[key] = gB.createPattern(c, 'repeat'));
}
// Label point of an entity, computed once: the grid point inside the largest ring farthest from every edge, plus the half width of the run there.
function histLabelPoint(e) {
  if (e.lp !== undefined) return e.lp;
  if (!e.d) return null; // a traced zone not loaded yet
  const rings = e.d.split('M').filter(Boolean).map((r) => { const n = r.match(/-?\d+(?:\.\d+)?/g).map(Number), pts = []; for (let k = 0; k + 1 < n.length; k += 2) pts.push([n[k], n[k + 1]]); return pts; });
  const area = (r) => { let a = 0; for (let i = 0; i < r.length; i++) { const q = r[(i + 1) % r.length]; a += r[i][0] * q[1] - q[0] * r[i][1]; } return Math.abs(a); };
  const big = rings.reduce((a, r) => (area(r) > area(a) ? r : a), rings[0]);
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (const [x, y] of big) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  const segs = []; for (const r of rings) for (let i = 0; i < r.length; i++) segs.push([r[i], r[(i + 1) % r.length]]);
  const dist = (x, y) => {
    let m = 1e18;
    for (const [a, b] of segs) { const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy; let t = l ? ((x - a[0]) * dx + (y - a[1]) * dy) / l : 0; t = Math.max(0, Math.min(1, t)); const ex = a[0] + t * dx - x, ey = a[1] + t * dy - y; m = Math.min(m, ex * ex + ey * ey); }
    return Math.sqrt(m);
  };
  let best = null, bd = -1; const G = 18;
  for (let i = 0; i < G; i++) for (let j = 0; j < G; j++) {
    const x = x0 + ((i + 0.5) / G) * (x1 - x0), y = y0 + ((j + 0.5) / G) * (y1 - y0);
    if (!probe.isPointInPath(e.p, x, y)) continue; const d = dist(x, y); if (d > bd) { bd = d; best = [x, y]; }
  }
  if (!best) return (e.lp = null);
  const step = Math.max((x1 - x0) / 60, 0.2); let l = 0, r = 0;
  while (l < 60 && probe.isPointInPath(e.p, best[0] - (l + 1) * step, best[1])) l++;
  while (r < 60 && probe.isPointInPath(e.p, best[0] + (r + 1) * step, best[1])) r++;
  return (e.lp = { x: best[0] + ((r - l) * step) / 2, y: best[1], hw: ((l + r) * step) / 2, r: bd });
}
// The land under every cut (municipalities + the shapes of all cuts) never changes between cuts: paint it once into an offscreen canvas per view and reuse it.
function histLandLayer(f, s) {
  const key = [W, H, dpr, f.ox, f.oy, f.s0, view.k, view.cx, view.cy].join('|');
  if (HS.lc && HS.lk === key) return HS.lc;
  const c = HS.lc || (HS.lc = document.createElement('canvas')); c.width = Math.round(W * dpr); c.height = Math.round(H * dpr);
  const g = c.getContext('2d'); g.setTransform(dpr * s, 0, 0, dpr * s, dpr * (f.ox - view.cx * s), dpr * (f.oy - view.cy * s));
  g.lineJoin = 'round'; g.fillStyle = g.strokeStyle = TH.land; g.lineWidth = 0.6 / s;
  const all = view.k === 1; // at zoom 1 the whole peninsula is on screen: no per-municipality culling
  for (const i of histLand()) if (all || visible(i, f)) { g.fill(PATHS[i]); g.stroke(PATHS[i]); }
  for (const q of histShapes()) { g.fill(q); g.stroke(q); } // Portugal and the rest: wherever any cut draws land
  HS.lk = key; return c;
}
function drawHist() {
  const f = frame(), s = f.s0 * view.k;
  gB.setTransform(1, 0, 0, 1, 0, 0); gB.clearRect(0, 0, cv.width, cv.height); gB.drawImage(histLandLayer(f, s), 0, 0);
  setT(gB); gB.lineJoin = 'round'; HS.drawn = true;
  const cut = histCut(), pobOn = histPobOn();
  if (pobOn) histPobDraw(f);
  if (cut.entidades.some((e) => e.ext && !e.p)) histZonas();
  for (const e of cut.entidades) {
    if (!e.p) continue;
    const col = histColor(e);
    if (pobOn) { gB.strokeStyle = TH.halo; gB.lineWidth = 3.4 / s; gB.stroke(e.p); gB.strokeStyle = col; gB.lineWidth = 1.7 / s; gB.stroke(e.p); continue; } // outlines only: the population layer stays readable
    if (e.relleno || e.aprox) { const pt = histHatch(col); pt.setTransform(new DOMMatrix().scale(1 / (dpr * s))); gB.fillStyle = pt; } else gB.fillStyle = col;
    gB.fill(e.p); gB.strokeStyle = TH.halo; gB.lineWidth = 1 / s; gB.stroke(e.p);
  }
  // Labels in screen space, only where the text fits the shape; the roomiest shapes first, no two overlapping.
  gB.setTransform(dpr, 0, 0, dpr, 0, 0); gB.font = '600 12px system-ui, sans-serif'; gB.textAlign = 'center'; gB.textBaseline = 'middle'; gB.lineJoin = 'round';
  const ph = phone(), placed = [], order = cut.entidades.map((e) => [e, histLabelPoint(e)]).filter((x) => x[1]).sort((a, b) => b[1].r - a[1].r);
  for (const [e, lp] of order) {
    const name = histName(e), [x, y] = toScreen(lp.x, lp.y, f), room = lp.hw * 2 * s * 0.92;
    if (x < 0 || y < 0 || x > W || y > H || (!ph && x > W - 372)) continue;
    let lines = [name];
    if (gB.measureText(name).width > room) {
      const w = name.split(' '), k = Math.round(w.length / 2); lines = [w.slice(0, k).join(' '), w.slice(k).join(' ')];
      if (w.length < 2 || Math.max(...lines.map((t) => gB.measureText(t).width)) > room) continue;
    }
    const h = lines.length * 14, w = Math.max(...lines.map((t) => gB.measureText(t).width));
    if (lp.r * 2 * s < h + 2) continue;
    const box = [x - w / 2 - 3, y - h / 2 - 2, x + w / 2 + 3, y + h / 2 + 2];
    if (placed.some((q) => box[0] < q[2] && box[2] > q[0] && box[1] < q[3] && box[3] > q[1])) continue;
    placed.push(box); gB.strokeStyle = TH.halo; gB.lineWidth = 3; gB.fillStyle = TH.ink;
    lines.forEach((t, k) => { const yy = y + (k - (lines.length - 1) / 2) * 14; gB.strokeText(t, x, yy); gB.fillText(t, x, yy); });
  }
  gB.textAlign = 'start';
}
// Label points are computed lazily; warm them all while the browser is idle so no cut pays for it while dragging.
function histWarm() {
  if (HS.warm) return; HS.warm = true;
  const jobs = HS.data.cortes.flatMap((c) => c.entidades), idle = window.requestIdleCallback || ((fn) => setTimeout(() => fn({ timeRemaining: () => 8 }), 60));
  const run = (dl) => { while (jobs.length && dl.timeRemaining() > 4) histLabelPoint(jobs.shift()); if (jobs.length) idle(run); };
  idle(run);
}
// The land municipality under a screen point (never the hidden Canary ones).
function histMuniAt(p) {
  const [x, y] = toMap(p[0], p[1]);
  for (const i of histLand()) { const o = i * 4; if (x >= BBOX[o] && x <= BBOX[o + 2] && y >= BBOX[o + 1] && y <= BBOX[o + 3] && probe.isPointInPath(PATHS[i], x, y)) return i; }
  return -1;
}
// A click or a tap selects the land municipality under it, the same on desktop and phone.
function histTap(p) { const i = histMuniAt(p); if (i >= 0) select(CODES[i]); }
function histHover(p) {
  const [x, y] = toMap(p[0], p[1]), e = histCut().entidades.find((q) => q.p && probe.isPointInPath(q.p, x, y));
  cvt.style.cursor = histMuniAt(p) >= 0 ? 'pointer' : 'default';
  if (histPobHover(p, e)) return;
  if (!e) { tip.hidden = true; return; }
  const names = HS.data.meta.linajes_nombres || {};
  showTip(`<b>${esc(histName(e))}</b><span>${esc(names[e.linaje] || '')}</span>`, p[0] + 14, p[1] + 14);
}
// Which entity held this municipality's centroid in each cut (computed once per municipality).
function histMuni(code) {
  if (HS.muni[code]) return HS.muni[code];
  const c = CENT[code];
  return (HS.muni[code] = HS.data.cortes.map((cut) => (histTraced(cut).length ? HIST_NOZONE : c ? cut.entidades.find((e) => e.p && probe.isPointInPath(e.p, c[0], c[1])) || null : null)));
}
// Legend: one entry per colour, named like the entities the map labels (a colour with more than two entities shows its lineage and the count).
function histLegend() {
  if (histPobOn()) { histPobLegend(); return; }
  const cut = histCut(), g = new Map(), hatched = cut.entidades.some((e) => e.relleno || e.aprox), names = HS.data.meta.linajes_nombres || {};
  for (const e of cut.entidades) { if (!g.has(e.linaje)) g.set(e.linaje, []); const a = g.get(e.linaje), n = histName(e); if (!a.includes(n)) a.push(n); }
  const html = [...g].map(([l, ns]) => `<li><i style="background:${esc(HS.data.linajes[l] || '#9aa0a6')}"></i>${esc(ns.length > 3 ? `${names[l] || l} (${ns.length})` : ns.length > 2 ? ns.slice(0, -1).join(', ') + ' y ' + ns[ns.length - 1] : ns.join(' y '))}</li>`).join('') + (hatched ? '<li><i class="hatch"></i>límites aproximados</li>' : '');
  if (html !== HS.leg) { HS.leg = html; $('legend').innerHTML = html; HS.legH = $('legend').offsetHeight || HS.legH; }
}
/* Timeline bar: fixed along the bottom of the map; its place depends on nothing but the viewport. Desktop = proportional to time with era bands, a tick per cut and
   diamonds for the hitos; phone = equal steps (>= 16 px per cut). Pointer events with capture, snapping to the nearest tick in pixels. */
const HERAS = [['Hispania romana', 'Roma', -218, 409, '#8e6bb0'], ['Visigodos', 'Visig.', 409, 711, '#a07b3c'], ['al-Ándalus y reinos cristianos', 'al-Ándalus y reinos', 711, 1440, '#2a9d8f'], ['Monarquía hispánica', 'Monarquía', 1440, 1716, '#b5483a'], ['De 1716 a hoy', '1716-hoy', 1716, 2026, '#6b7280']];
const histYear = (c) => (c.year < 0 ? `${-c.year} a. C.` : String(Math.floor(c.year))); // 1936.9 (end of 1936) shows 1936
const histPct = (f) => (f * 100).toFixed(3) + '%';
function histBarBuild() {
  const cs = HS.data.cortes, n = cs.length, trk = $('htrk'), eq = phone(), y0 = cs[0].year, y1 = cs[n - 1].year, wpx = trk.clientWidth || 600;
  const fr = cs.map((c, i) => (eq ? i / (n - 1) : (c.year - y0) / (y1 - y0)));
  HS.fr = fr; HS.eq = eq; HS.bw = Math.round(trk.clientWidth);
  let h = '';
  for (const [name, short, a0, a1, col] of HERAS) {
    const ia = cs.findIndex((c) => c.year >= a0), ib = cs.reduce((b, c, i) => (c.year < a1 || (a1 === y1 && c.year <= a1) ? i : b), 0);
    const l = Math.max(0, eq ? (ia - 0.5) / (n - 1) : (a0 - y0) / (y1 - y0)), r = Math.min(1, eq ? (ib + 0.5) / (n - 1) : (a1 - y0) / (y1 - y0));
    h += `<div class="hb-era" style="--c:${col};left:${histPct(l)};width:${histPct(r - l)}">${esc(eq ? short : name)}</div>`;
  }
  h += '<div class="hb-prog" id="hbprog"></div>';
  cs.forEach((c, i) => { h += `<div class="hb-tick" data-t="${i}" style="left:${histPct(fr[i])}"></div>`; });
  // Year labels: as many as fit without touching (the first is left-aligned, the last right-aligned so neither is clipped).
  const cw = eq ? 5.8 : 6.3, lw = (c) => histYear(c).length * cw, put = [];
  let endLimit = wpx - lw(cs[n - 1]) - 6; put[n - 1] = 'l'; let lastEnd = -1e9;
  cs.forEach((c, i) => {
    if (i === n - 1) return; const px = fr[i] * wpx, w = lw(c), a = i === 0 ? px : px - w / 2, b = a + w;
    if (a >= lastEnd + 6 && b <= endLimit) { put[i] = i === 0 ? 'f' : 'm'; lastEnd = b; }
  });
  cs.forEach((c, i) => { if (put[i]) h += `<div class="hb-yr${put[i] === 'f' ? ' f' : put[i] === 'l' ? ' l' : ''}" data-t="${i}" style="left:${histPct(fr[i])}">${esc(histYear(c))}</div>`; });
  if (!eq) HS.data.hitos.forEach((x, k) => { h += `<div class="hb-h" data-h="${k}" title="${esc(x.label + ' · ' + x.titulo)}" style="left:${histPct((x.year - y0) / (y1 - y0))}"></div>`; });
  h += '<div class="hb-hd" id="hbhd"></div>';
  trk.innerHTML = h; trk.setAttribute('aria-valuemin', '0'); trk.setAttribute('aria-valuemax', String(n - 1));
  histBarPos();
}
// Re-fit the bar when the viewport changes: measure its height (the map frame leaves room for it) and rebuild it when its width or mode changed.
function histBarFit() {
  const bar = $('hbar'); if (bar.hidden) return;
  const trk = $('htrk'); if (trk.clientWidth && (Math.round(trk.clientWidth) !== HS.bw || phone() !== HS.eq)) histBarBuild();
  const lh = $('legend').offsetHeight; if (lh) HS.legH = lh;
  const bh = bar.offsetHeight; if (bh && bh !== HS.barH) HS.barH = bh;
  document.documentElement.style.setProperty('--hb-h', HS.barH + 'px');
}
function histBarPos() {
  if (!HS.fr) return;
  const i = HS.ci, trk = $('htrk'), hd = $('hbhd'); if (!hd) return;
  hd.style.left = histPct(HS.fr[i]);
  { // the year labels that the handle circle would cover are hidden (the year is already shown big in #hbig)
    const tr = trk.getBoundingClientRect(), hx = tr.left + HS.fr[i] * tr.width;
    trk.querySelectorAll('.hb-yr').forEach((y) => { y.style.visibility = ''; const q = y.getBoundingClientRect(); if (q.width && q.right > hx - 14 && q.left < hx + 14) y.style.visibility = 'hidden'; });
  }
  const old = trk.querySelector('.hb-tick.on'); if (old) old.classList.remove('on');
  const t = trk.querySelector(`.hb-tick[data-t="${i}"]`); if (t) t.classList.add('on');
  const cut = HS.data.cortes[i];
  trk.setAttribute('aria-valuenow', String(i)); trk.setAttribute('aria-valuetext', `${cut.label}: ${cut.titulo}`);
}
// Hit zones: the midpoints between ticks, pushed apart so that no cut gets less than a minimum width (the dense 711-722 and 1480-1492 clusters borrow from their roomier neighbours).
function histZones(w) {
  const n = HS.fr.length, m = Math.min(12, (w * 0.9) / n), b = HS.fr.slice(0, -1).map((f, i) => ((f + HS.fr[i + 1]) / 2) * w);
  for (let i = 0; i < b.length; i++) b[i] = Math.max(b[i], i ? b[i - 1] + m : m);
  for (let i = b.length - 1; i >= 0; i--) b[i] = Math.min(b[i], i < b.length - 1 ? b[i + 1] - m : w - m);
  return b;
}
function histBarAt(cx, rect) {
  if (!HS.zk || HS.zk[0] !== rect.width || HS.zk[1] !== HS.fr) HS.zk = [rect.width, HS.fr, histZones(rect.width)];
  const z = HS.zk[2], x = cx - rect.left; let i = 0; while (i < z.length && x >= z[i]) i++;
  return i;
}
function histPlayBtn() {
  const b = $('hplay'); if (!b || !HS.data) return;
  const again = !HS.play && HS.ci >= HS.data.cortes.length - 1;
  b.className = 'hb-play' + (again ? ' again' : '');
  b.textContent = HS.play ? '❚❚' : again ? '↺ Volver a empezar' : '▶';
  b.setAttribute('aria-label', HS.play ? 'Parar' : again ? 'Volver a empezar' : 'Reproducir los cortes');
}
// Progress while playing: the filled part of the timeline slides to the next cut during the 2.5 s of each step.
function histProg() {
  const p = $('hbprog'); if (!p || !HS.fr) return;
  const i = HS.ci, last = HS.data.cortes.length - 1;
  p.style.transition = 'none'; p.style.width = histPct(HS.fr[i]);
  if (HS.play && i < last) { void p.offsetWidth; p.style.transition = 'width 2.5s linear'; p.style.width = histPct(HS.fr[i + 1]); }
}
// Cheap part of a cut change (also the drag preview): index, year, title, handle, legend, chip, aria. No panel, no hash, no redraw.
function histShow() {
  const cut = histCut();
  $('hbig').textContent = cut.label; $('hbig').classList.toggle('long', cut.label.length > 15); $('hbt').textContent = cut.titulo; histBarPos(); histLegend(); histPobDock(); histPlayBtn(); histProg();
  $('nat').innerHTML = `<span><b>${esc(cut.label)}</b> · ${esc(cut.titulo)}</span>`;
  cvt.setAttribute('aria-label', `Mapa histórico de la península, corte de ${cut.label}: ${cut.titulo}. Límites aproximados.`);
  tip.hidden = true;
}
// Cross-fade: the previous frame is copied onto #cvx, which then fades out over the new map (250 ms).
const cvx = $('cvx'), reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
function histSnap() {
  if (cvx.width !== cv.width || cvx.height !== cv.height) { cvx.width = cv.width; cvx.height = cv.height; cvx.style.width = cv.style.width; cvx.style.height = cv.style.height; }
  const g = cvx.getContext('2d'); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, cvx.width, cvx.height); g.drawImage(cv, 0, 0);
  cvx.style.transition = 'none'; cvx.style.opacity = '1';
}
function histFade() { void cvx.offsetWidth; cvx.style.transition = 'opacity .25s ease-out'; cvx.style.opacity = '0'; }
// Full cut change: preview + panel + hash + redraw (with the cross-fade).
function histSetCut(i, keepPlay) {
  if (!keepPlay) histStop();
  clearTimeout(HS.ct); cancelAnimationFrame(HS.pf); HS.pf = 0;
  i = Math.max(0, Math.min(HS.data.cortes.length - 1, i));
  const fade = HS.on && HS.drawn && i !== HS.ci && !HS.drag && !reduceMotion.matches;
  if (fade) histSnap();
  HS.ci = i; histShow(); histPanel(); redraw(); writeHash();
  if (fade) histFade();
}
// While dragging: only the preview (one rAF-throttled map draw + year + legend); the panel and the hash follow on release or after 150 ms of calm.
function histPreview(i) {
  if (!HS.on) return;
  i = Math.max(0, Math.min(HS.data.cortes.length - 1, i));
  if (i !== HS.ci) {
    HS.ci = i; histShow();
    if (!HS.pf) HS.pf = requestAnimationFrame(() => { HS.pf = 0; drawHist(); drawTop(); });
  }
  clearTimeout(HS.ct); HS.ct = setTimeout(histCommit, 150);
}
function histCommit() { clearTimeout(HS.ct); HS.ct = 0; if (HS.on) { histPanel(); writeHash(); } }
function histStop() { clearInterval(HS.play); HS.play = 0; histPlayBtn(); histProg(); }
function histStep() {
  if (HS.ci >= HS.data.cortes.length - 1) { histStop(); return; }
  histSetCut(HS.ci + 1, true);
  if (HS.ci >= HS.data.cortes.length - 1) histStop();
}
// Play: the first step happens at once, then one cut every 2.5 s; at the end it stops and offers "Volver a empezar".
function histTogglePlay() {
  if (HS.play) { histStop(); return; }
  HS.play = setInterval(histStep, 2500);
  if (HS.ci >= HS.data.cortes.length - 1) histSetCut(0, true); else histStep();
}
function histGoHito(k) {
  const x = HS.data.hitos[k]; HS.focus = k; histSetCut(x.corte - 1);
  if (phone()) { $('panel').classList.add('open'); syncCaret(); resize(); }
  const el = $('pbody').querySelector('.hh li.on'); if (el) el.scrollIntoView({ block: 'nearest' });
}
const histMonths = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const histFmtFull = (t) => { const m = /^(-?)(\d+)(?:-(\d\d)(?:-(\d\d))?)?$/.exec(t); if (!m) return t; return (m[4] ? +m[4] + ' ' : '') + (m[3] ? histMonths[+m[3] - 1] + ' ' : '') + (+m[2]) + (m[1] ? ' a. C.' : ''); };
// "Qué cambió": entities added and removed against the previous cut (or against the `antes` state, when the cut has one), straight from the data.
function histChange(i) {
  const cs = HS.data.cortes, cut = cs[i], prev = cs[i - 1], nm = (list) => [...new Set(list.map(histName))];
  const list = (a) => (a.length > 6 ? a.slice(0, 6).join(', ') + ` y ${a.length - 6} más` : a.join(', '));
  if (!prev && !cut.antes) return '<li>Primer corte de la serie: aquí empieza el mapa.</li>';
  const cur = nm(cut.entidades), baseNames = nm(cut.antes ? cut.antes.entidades : prev.entidades), bset = new Set(baseNames), cset = new Set(cur);
  let added = cur.filter((n) => !bset.has(n)), gone = baseNames.filter((n) => !cset.has(n)); const out = [];
  // Entering or leaving the traced Civil War zones: one sentence instead of the mechanical diff (it would read "Deja de dibujar: España").
  const zones = (c) => c.entidades.filter((e) => e.trazado).map(histName), zin = zones(cut), zout = cut.antes ? [] : zones(prev);
  if (!cut.antes && zin.length && !zout.length) { const g = gone.filter((n) => n !== 'España'); if (g.length !== gone.length) { gone = g; added = added.filter((n) => !zin.includes(n)); out.push(`El mapa dibuja dos zonas (${esc(list(zin))}) en lugar de España como un solo territorio.`); } }
  if (!cut.antes && zout.length && !zin.length) { const a = added.filter((n) => n !== 'España'); if (a.length !== added.length) { added = a; gone = gone.filter((n) => !zout.includes(n)); out.push(`El mapa vuelve a dibujar España como un solo territorio, en lugar de las dos zonas (${esc(list(zout))}).`); } }
  if (cut.antes) out.push(`Justo antes (${esc(histFmtFull(cut.antes.fecha))}) el mapa dibujaba: ${esc(list(baseNames))}.`);
  if (added.length) out.push(`${cut.antes ? 'Después el mapa empieza a dibujar' : 'El mapa empieza a dibujar'}: ${esc(list(added))}.`);
  if (gone.length) out.push(`${cut.antes ? 'Después deja de dibujar' : 'Deja de dibujar'}: ${esc(list(gone))}.`);
  if (!out.length || (cut.antes && !added.length && !gone.length)) out.push(`Mismas entidades que ${cut.antes ? 'justo antes' : 'en el corte de ' + esc(prev.label)}; cambian los límites dibujados.`);
  return out.map((t) => `<li>${t}</li>`).join('');
}
// The credit of a traced map: the Commons file title links to the file page and "CC BY 4.0" to the licence (CC BY asks for both URIs).
const CC_BY = 'https://creativecommons.org/licenses/by/4.0/deed.es';
function histCredit(t) {
  let h = esc(t.atribucion || '');
  const a = (href, txt) => `<a href="${esc(href)}" target="_blank" rel="noopener">${txt}</a>`;
  if (t.url && t.titulo) { const q = '«' + esc(t.titulo.replace(/\.svg$/, '')) + '»'; if (h.includes(q)) h = h.replace(q, '«' + a(t.url, q.slice(1, -1)) + '»'); }
  const l = esc(t.licencia || 'CC BY 4.0'); if (l === 'CC BY 4.0') h = h.replace(l, a(CC_BY, l));
  return h;
}
function histPanel() {
  const cs = HS.data.cortes, cut = histCut(), D2 = HS.data, body = $('pbody'), i = HS.ci; $('ptitle').textContent = cut.titulo;
  const prev = cs[i - 1], next = cs[i + 1];
  // hitos: the cut they carry (`corte`); only a hito without one goes by YEAR, inside this cut's own window (halfway to the neighbouring cuts, at most 100 years either side)
  const lo = Math.max(cut.year - 100, prev ? (prev.year + cut.year) / 2 : -1e9), hi = Math.min(cut.year + 100, next ? (next.year + cut.year) / 2 : 1e9);
  const hitos = D2.hitos.map((x, k) => [x, k]).filter(([x]) => x.corte != null ? x.corte - 1 === i : x.year >= lo && x.year < hi || (!next && x.year >= lo && x.year <= hi)).sort((a, b) => a[0].year - b[0].year);
  let h = `<div class="eyebrow">HISTORIA</div><h2 class="p-h">${esc(cut.titulo)}</h2><p class="p-sub">Mapa de ${esc(cut.label)}</p><p class="h-text">${esc(cut.texto)}</p>`;
  if (cut.parcial) h += `<p class="cap">${esc(cut.parcial)}</p>`;
  h += histPobPanel();
  h += `<div class="h-chg"><b>Qué cambió${cut.antes || !prev ? '' : ' desde ' + esc(prev.label)}</b><ul>${histChange(i)}</ul></div>`;
  if (st.sel != null) {
    const r = ROWS[st.sel], rows = histMuni(CODES[st.sel]), runs = [];
    rows.forEach((e, k) => { const n = e ? histName(e) : null, L = runs[runs.length - 1]; if (L && L.n === n) L.b = k; else runs.push({ n, a: k, b: k }); });
    h += `<h3 class="t-h">Tu municipio en la historia</h3><p class="cap"><b>${esc(r[1])}</b> · ${esc(PROV[r[2]] ? PROV[r[2]].name : '')}. Según la posición de su centro en cada corte.</p><ul class="hm">${runs.map((q) => { const on = i >= q.a && i <= q.b; return `<li><button type="button" data-m="${on ? i : q.a}"${on ? ' class="on"' : ''}>${esc(q.a === q.b ? cs[q.a].label : cs[q.a].label + ' a ' + cs[q.b].label)} · ${q.n === HIST_NOZONE.nombre ? `<span class="muted">${esc(q.n)}</span>` : q.n ? esc(q.n) : '<span class="muted">sin entidad dibujada</span>'}</button></li>`; }).join('')}</ul><button type="button" class="full h-quit" id="hq">Quitar el municipio</button>`;
  }
  const ents = cut.entidades.map((e) => `<li><span class="n"><i class="sw${e.relleno || e.aprox ? ' hatch' : ''}" style="--c:${esc(histColor(e))}"></i>${esc(e.nombre)}</span>${histDates(e) ? `<small>${esc(histDates(e))}</small>` : ''}</li>`).join('');
  h += `<h3 class="t-h">Entidades en este corte</h3><ul class="hl2">${ents}</ul><p class="cap">${esc(D2.meta.aviso || 'Límites aproximados')}. Lo rayado es aproximado o sin fuente. Las fechas son las de la versión del dibujo, no la vida del reino.</p>`;
  for (const k of histTraced(cut)) h += `<p class="cap">${histCredit(D2.meta.trazados[k] || {})}</p>`;
  if (hitos.length) h += `<h3 class="t-h">Hitos de este periodo</h3><ul class="hh">${hitos.map(([x, k]) => `<li${HS.focus === k ? ' class="on"' : ''}><button type="button" data-h="${k}"><b>${esc(x.label)}</b> ${esc(x.titulo)}</button><p class="cap">${esc(x.texto)}${x.debatida ? ' Fecha debatida.' : ''}${x.fuente && /^https:\/\//.test(x.fuente) ? ` <a href="${esc(x.fuente)}" target="_blank" rel="noopener">Fuente</a>` : ''}</p></li>`).join('')}</ul>`;
  const keep = HS.pcut === i; HS.pcut = i; HS.focus = null;
  body.innerHTML = h; if (!keep) { body.scrollTop = 0; $('panel').scrollTop = 0; }
  histPobWire(body);
  body.querySelectorAll('[data-m]').forEach((b) => { b.onclick = () => { const t = body.scrollTop; histSetCut(+b.dataset.m); body.scrollTop = t; }; });
  body.querySelectorAll('[data-h]').forEach((b) => { b.onclick = () => histGoHito(+b.dataset.h); });
  const q = $('hq'); if (q) q.onclick = () => select(null);
  syncCaret(); renderAttr();
}
function histUi(on) {
  document.body.classList.toggle('hist', on);
  $('bar').hidden = on; $('yr').hidden = on || !hasSeries(st.key); $('hbar').hidden = !on;
  if (!on) { cvx.style.transition = 'none'; cvx.style.opacity = '0'; HS.drawn = false; HS.pcut = -1; }
  const b = $('hbtn'); b.textContent = on ? 'Salir de Historia' : 'Historia'; b.setAttribute('aria-pressed', String(on));
  b.setAttribute('aria-label', on ? 'Salir de Historia y volver al mapa de hoy' : 'Ver la historia de la península');
  if (on) { legendCard('Entidades del corte', ''); $('lcmed').hidden = true; }
  histPobDock();
}
// Historia frames the peninsula (all cuts, with a margin), not the Canary Islands inset.
function histBox(on) {
  if (!on) { Object.assign(VB, { x: 0, y: 0, w: SW, h: SH }); return; }
  if (!HS.box) {
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const c of HS.data.cortes) for (const e of c.entidades) { if (!e.d) continue; const n = e.d.match(/-?\d+(?:\.\d+)?/g); for (let k = 0; k + 1 < n.length; k += 2) { x0 = Math.min(x0, +n[k]); x1 = Math.max(x1, +n[k]); y0 = Math.min(y0, +n[k + 1]); y1 = Math.max(y1, +n[k + 1]); } }
    HS.box = { x: x0 - 10, y: y0 - 10, w: x1 - x0 + 20, h: y1 - y0 + 20 };
  }
  Object.assign(VB, HS.box);
}
async function histOn(year) { teOff(false); // not quiet: like elOff/psOff, restore the indicator colours so leaving Historia does not keep the grey Terrorismo palette
  try { await histLoad(); } catch (_) { $('note').hidden = false; $('note').textContent = 'No se pudo cargar la historia. Prueba de nuevo en un rato.'; return; }
  const was = HS.on; stopPlay(); T.panel = false; elOff(); psOff(); scExit(); HS.on = true; V.on = false; HS.zonasErr = false; histUi(true); hover = null;
  if (!was) { HS.saved = { k: view.k, cx: view.cx, cy: view.cy }; histBox(true); view.k = 1; clamp(); }
  HS.bw = -1; histBarFit(); if (!HS.fr || HS.bw < 0) histBarBuild();
  histSetCut(histNear(year == null ? HS.start : year), true); histStop(); const bh0 = HS.barH; histBarFit(); if (HS.barH !== bh0) resize(); histWarm();
}
function histOff(redo) {
  histStop(); clearTimeout(HS.ct); HS.ct = 0; cancelAnimationFrame(HS.pf); HS.pf = 0;
  { const d = HS.drag; HS.drag = null; if (d) try { $('htrk').releasePointerCapture(d.id); } catch (_) { /* already released */ } }
  HS.on = false; HS.leg = ''; histBox(false); view.k = 1;
  // Back to the view from before Historia; a selection made inside it (or a direct entry at k=1) zooms onto that municipality as select() does.
  const c = st.sel != null ? CENT[CODES[st.sel]] : null;
  if (HS.saved && !(HS.saved.k === 1 && c)) Object.assign(view, HS.saved); else if (c) { view.k = 4; view.cx = c[0]; view.cy = c[1]; }
  HS.saved = null; clamp(); histUi(false); tip.hidden = true; trainChip(); mapLabel(); radarKick();
  renderLegend(); renderNat(); renderYear(); renderAttr(); renderPanel();
  if (redo !== false) { redraw(); writeHash(); }
}
async function histApply(year, m) { inApply++; try { await histApply1(year, m); } finally { inApply--; } }
async function histApply1(year, m) {
  if (!HS.on || !HS.data || histCut().year !== histNear2(year)) { HS.pending = true; try { await histOn(year); } finally { HS.pending = false; } }
  if (!HS.on) return;
  if (m && IDX[m] != null) { if (st.sel !== IDX[m]) select(m); } else if (!m && st.sel != null) { st.sel = null; histPanel(); redraw(); }
  writeHash();
}
const histNear2 = (year) => HS.data.cortes[histNear(year)].year;
/* Population layer inside Historia (#h=<year>&pob=1, plus pc=<census> when a census chip was picked): circles, area proportional to the population of every present-day
   municipality at the census nearest to the cut (at or before it; 1939 -> 1940). The data loads lazily the first time the layer is shown. */
const POB = { on: false, data: null, loading: null, pc: null, pcCut: -1, pcWant: null, key: '', circ: null, dock: '' };
const POB_Y = [1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991, 2001, 2011];
const POB_RMAX = 40, POB_PMAX = 3.2e6; // Madrid 2011 ~ 3.2 M = 40 px at the default zoom, the same scale for every census
function histPobCensus() {
  const cut = histCut(); if (!HS.on || cut.year < 1900) return null;
  if (POB.pcWant != null) { POB.pc = POB.pcWant; POB.pcCut = HS.ci; POB.pcWant = null; }
  if (POB.pc != null && POB.pcCut === HS.ci) return POB.pc;
  return histPobNear(cut);
}
const histPobNear = (cut) => { let y = Math.floor(cut.year); if (y === 1939) y = 1940; return POB_Y.filter((c) => c <= y).pop() || 1900; };
const histPobOn = () => POB.on && HS.on && !!POB.data && histPobCensus() != null;
function histPobLoad() {
  if (POB.data || POB.loading) return;
  POB.loading = fetch(dataURL('../data/historia_poblacion.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => { POB.data = d; POB.loading = null; POB.key = ''; if (HS.on) { histShow(); histPanel(); redraw(); } }).catch(() => { const was = POB.on; POB.loading = null; POB.on = false; if (HS.on) histPanel(); if (was) flashNote('No se pudieron cargar los datos de población. Prueba de nuevo en un rato.'); });
}
function histPobParse(p) {
  POB.on = p.get('pob') === '1'; const c = +p.get('pc'); POB.pcWant = POB_Y.includes(c) ? c : null; POB.pc = null; if (POB.on) histPobLoad();
}
function histPobHash(p) { if (!POB.on || histPobCensus() == null) return; p.set('pob', '1'); if (POB.pc != null && POB.pcCut === HS.ci) p.set('pc', POB.pc); }
const histPobVal = (code, y) => { const a = POB.data.municipios[code]; return a ? a[POB_Y.indexOf(y)] : null; };
// One circle per municipality with a figure, biggest first (cached per census).
function histPobBuild() {
  const y = histPobCensus(); if (POB.key === y) return; POB.key = y;
  const a = [];
  for (const i of histLand()) { const v = histPobVal(CODES[i], y), c = CENT[CODES[i]]; if (v > 0 && c) a.push([c[0], c[1], Math.sqrt(v / POB_PMAX)]); }
  POB.circ = a.sort((p, q) => q[2] - p[2]);
}
// Called from drawHist; the circles are drawn in screen space and the map transform is restored after.
function histPobDraw(f) {
  histPobBuild(); gB.setTransform(dpr, 0, 0, dpr, 0, 0);
  const sc = histPobScale(), tiny = new Path2D(); gB.fillStyle = 'rgba(74,96,120,.75)'; gB.strokeStyle = TH.halo; gB.lineWidth = 0.5;
  for (const [mx, my, r0] of POB.circ) {
    const [x, y] = toScreen(mx, my, f), r = r0 * POB_RMAX * sc * Math.sqrt(view.k); if (x < -r || y < -r || x > W + r || y > H + r) continue;
    if (r < 0.7) { tiny.moveTo(x + r, y); tiny.arc(x, y, r, 0, 6.2832); continue; }
    gB.beginPath(); gB.arc(x, y, r, 0, 6.2832); gB.fill(); gB.stroke();
  }
  gB.fill(tiny); setT(gB);
}
const histPobScale = () => (phone() ? 0.6 : Math.max(0.6, Math.min(1, Math.min(W, H) / 800)));
function histPobLegend() {
  const sc = histPobScale(), h = `<li><b>Censo de ${histPobCensus()}</b></li><li>Habitantes:</li>` + [1e3, 1e5, 1e6].map((v) => { const r = Math.max(1.5, Math.sqrt(v / POB_PMAX) * POB_RMAX * sc); return `<li><i class="pc" style="width:${(2 * r).toFixed(1)}px;height:${(2 * r).toFixed(1)}px"></i>${NF0.format(v)}</li>`; }).join('');
  HS.leg = '\u0001' + h; if ($('legend').innerHTML !== h) $('legend').innerHTML = h;
}
function histPobDock() {
  const row = $('pobrow'), c = histPobOn() ? histPobCensus() : null; row.hidden = c == null; if (c == null) { POB.dock = ''; histPobFit(0); return; }
  if (POB.dock !== String(c)) {
    POB.dock = String(c);
    row.innerHTML = '<span class="pr-l">Censo</span>' + POB_Y.map((y) => `<button type="button" data-pc="${y}" class="${y === c ? 'on' : ''}" aria-pressed="${y === c}">${y}</button>`).join('');
    row.querySelectorAll('[data-pc]').forEach((b) => { b.onclick = () => { POB.pc = +b.dataset.pc; POB.pcCut = HS.ci; POB.dock = ''; histPobRefresh(); }; });
    const a = row.querySelector('.on'); if (a) row.scrollLeft = a.offsetLeft - row.clientWidth / 2 + a.offsetWidth / 2;
  }
  histPobFit(row.offsetHeight + 8);
}
// The chips row and the legend above the timeline take room: the map frame leaves it free (re-fit only when it changes).
function histPobFit(h) {
  const lh = $('legend').offsetHeight; if (lh) HS.legH = lh;
  if (h !== (HS.pobH || 0) || (h && lh !== HS.pobL)) { HS.pobH = h; HS.pobL = lh; resize(); }
}
function histPobRefresh() { histPobDock(); histLegend(); histPanel(); redraw(); writeHash(); }
function histPobLine(i) {
  const y = histPobCensus(), code = CODES[i], name = ROWS[i][1], v = histPobVal(code, y), par = POB.data.parte_de[code] && POB.data.parte_de[code][y];
  if (v != null) return `${name}: ${NF0.format(v)} habitantes en ${y}`;
  return par && IDX[par] != null ? `${name}: formaba parte de ${ROWS[IDX[par]][1]} en ${y}` : `${name}: sin dato en ${y}`;
}
function histPobHover(p, e) {
  if (!histPobOn()) return false;
  const i = histMuniAt(p); if (i < 0) return false;
  showTip(`<b>${esc(histPobLine(i))}</b>${e ? `<span>${esc(histName(e))}</span>` : ''}`, p[0] + 14, p[1] + 14); return true;
}
function histPobPanel() {
  if (!HS.on || histCut().year < 1900) return '';
  const y = histPobCensus();
  let h = `<button type="button" class="full h-pob${POB.on ? ' on' : ''}" id="hpob" aria-pressed="${POB.on}">${POB.on ? 'Quitar la población por municipio' : 'Ver población por municipio (censo de ' + (y || histPobNear(histCut())) + ')'}</button>`;
  if (POB.on && !POB.data) return h + '<p class="cap">Cargando la población…</p>';
  if (POB.on && y != null) {
    h += `<p class="cap">Población del censo de ${y} en los municipios de hoy. Los municipios que se fusionaron se suman; los que aún no existían aparecen como parte del municipio del que formaban parte.</p>`;
    if (st.sel != null) h += `<p class="h-pl"><b>${esc(histPobLine(st.sel))}</b></p>`;
    h += `<p class="cap">Población por censo: Vall-Prat (2026), mapSpainHist, Zenodo <a href="https://doi.org/10.5281/zenodo.23663208" target="_blank" rel="noopener">doi 10.5281/zenodo.23663208</a>, CC BY 4.0, a partir del INE y el IGN; cifras sumadas a los municipios de hoy.</p>`;
    h += `<details class="cap"><summary>Más sobre la fuente</summary><p class="cap">${esc(POB.data.meta.attribution)}</p></details>`;
  }
  return h;
}
function histPobWire(body) {
  const b = body.querySelector('#hpob'); if (!b) return;
  b.onclick = () => { POB.on = !POB.on; POB.dock = ''; if (POB.on) histPobLoad(); histPobRefresh(); };
}
$('hbtn').addEventListener('click', () => { if (HS.on) histOff(); else location.href = 'historia.html'; });
$('hplay').addEventListener('click', histTogglePlay);
$('hprev').addEventListener('click', () => histSetCut(HS.ci - 1));
$('hnext').addEventListener('click', () => histSetCut(HS.ci + 1));
{
  const trk = $('htrk');
  trk.addEventListener('pointerdown', (e) => {
    if (!HS.on || !HS.fr || (e.pointerType === 'mouse' && e.button !== 0)) return;
    try { trk.setPointerCapture(e.pointerId); } catch (_) { /* synthetic pointer */ }
    const hit = e.target.closest('[data-h]');
    HS.drag = { id: e.pointerId, rect: trk.getBoundingClientRect(), x: e.clientX, hito: hit ? +hit.dataset.h : null, moved: false };
    histStop(); if (!hit) histPreview(histBarAt(e.clientX, HS.drag.rect));
    e.preventDefault();
  });
  trk.addEventListener('pointermove', (e) => {
    const d = HS.drag; if (!HS.on || !d || d.id !== e.pointerId) return;
    if (d.hito != null && !d.moved && Math.abs(e.clientX - d.x) < 5) return;
    d.moved = true; d.hito = null; histPreview(histBarAt(e.clientX, d.rect));
  });
  const end = (e) => {
    const d = HS.drag; if (!d || d.id !== e.pointerId) return; HS.drag = null;
    if (!HS.on) return;
    if (d.hito != null && !d.moved && e.type === 'pointerup') histGoHito(d.hito); else histCommit();
  };
  ['pointerup', 'pointercancel', 'lostpointercapture'].forEach((t) => trk.addEventListener(t, end));
}
// Arrow keys, Home and End move between cuts anywhere in Historia (never while typing in a field).
document.addEventListener('keydown', (e) => {
  if (!HS.on || !HS.data || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.target.closest && e.target.closest('input,textarea,select,[contenteditable]')) return;
  const n = HS.data.cortes.length, k = e.key, to = k === 'ArrowRight' ? HS.ci + 1 : k === 'ArrowLeft' ? HS.ci - 1 : k === 'Home' ? 0 : k === 'End' ? n - 1 : null;
  if (to == null) return;
  e.preventDefault(); if (e.repeat) { histStop(); histPreview(to); } else histSetCut(to);
});
/* Census-section mode: a city drawn by sections (secciones/<code>.json, lazy) over the dimmed national map. Self-contained block: state in SC,
   entry points scEnter / scExit / scLeave; hooks in drawBase, drawTop, pointer handlers, setIndicator, renderBar/Legend/Nat/Panel/Attr, writeHash, applyHash. */
const SC = { on: false, code: null, d: null, index: null, files: {}, key: 'income', ki: 0, b: null, cls: null, note: '', sec: null, hov: null, loading: null, err: false };
function scIndex() {
  if (!SC.index) SC.index = fetch(dataURL('../data/secciones/index.json')).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((j) => (SC.list = j.cities || [])).catch((e) => { SC.index = null; throw e; });
  return SC.index;
}
const scListed = (code) => !!(SC.list && SC.list.some((c) => c.code === code));
const scHas = (key) => !!(SC.d && SC.d.raw.keys.some((k) => k.key === key));
function scLoad(code) {
  if (!SC.files[code]) {
    const c = SC.list.find((x) => x.code === code);
    SC.files[code] = fetch(dataURL('../data/secciones/' + c.file)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((raw) => {
      const re = /-?\d+(?:\.\d+)?/g, n = raw.sections.length, BB = new Float32Array(n * 4);
      const P = raw.sections.map((s, i) => {
        const a = s.p.match(re); let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
        for (let k = 0; k + 1 < a.length; k += 2) { const x = +a[k], y = +a[k + 1]; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
        BB.set([x0, y0, x1, y1], i * 4); return new Path2D(s.p);
      });
      const dist = Object.entries(raw.districts).map(([k, d]) => {
        const a = d.path.match(re); let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
        for (let q = 0; q + 1 < a.length; q += 2) { const x = +a[q], y = +a[q + 1]; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
        return { k, name: d.name, P: new Path2D(d.path), label: d.label, bw: x1 - x0, bh: y1 - y0 };
      });
      return { raw, name: raw.name, P, BB, dist, outline: new Path2D(raw.outline), dname: Object.fromEntries(Object.entries(raw.districts).map(([k, d]) => [k, d.name])) };
    }).catch((e) => { delete SC.files[code]; throw e; });
  }
  return SC.files[code];
}
// Colours: 5 classes with the same number of sections each (quantiles over this city), plus "sin dato".
function scCompute() {
  const d = SC.d, keys = d.raw.keys;
  SC.key = scHas(st.key) ? st.key : 'income'; SC.ki = keys.findIndex((k) => k.key === SC.key);
  SC.note = scHas(st.key) ? '' : 'Este dato no existe por sección; se muestra la renta.';
  const vs = d.raw.sections.map((s) => s.v[SC.ki]), s = Float64Array.from(vs.filter(isNum)).sort(), n = s.length;
  SC.b = [0.2, 0.4, 0.6, 0.8].map((p) => s[Math.floor(p * n)]);
  SC.cls = Uint8Array.from(vs, (v) => (isNum(v) ? bucketOf(v, SC.b) : 5));
  const nt = $('note'); nt.classList.remove('click'); nt.removeAttribute('role'); nt.removeAttribute('tabindex'); nt.removeAttribute('aria-label');
  nt.hidden = !SC.note; nt.textContent = SC.note;
}
const scCap = (key, v) => {
  const c = SC.d.raw.meta.caps && SC.d.raw.meta.caps[key]; if (!c || !isNum(v)) return '';
  return c.max != null && v >= c.max ? ' o más' : c.min != null && v <= c.min ? ' o menos' : '';
};
const scVal = (key, v) => (isNum(v) ? fmt(v, key) + scCap(key, v) + unitTail(key) : NA);
function scFit() {
  const [x0, y0, x1, y1] = SC.d.raw.bbox, f = frame(), p = pads(), fw = Math.max(1, W - p.l - p.r), fh = Math.max(1, H - p.t - p.b);
  view.k = Math.max(1, Math.min(120, Math.min(fw / ((x1 - x0) * 1.1), fh / ((y1 - y0) * 1.1)) / f.s0)); view.cx = (x0 + x1) / 2; view.cy = (y0 + y1) / 2; clamp();
}
async function scEnter(code) {
  if (SC.on && SC.code === code) return;
  const i = IDX[code]; if (i == null || HS.on) return;
  SC.err = false; SC.loading = code; renderPanel(); let d;
  try { await scIndex(); if (!scListed(code)) throw new Error('not listed'); d = await scLoad(code); } catch (_) { SC.loading = null; SC.err = true; if (st.sel === i && !SC.on) renderPanel(); return; }
  SC.loading = null;
  if (st.sel !== i || st.cmp != null || HS.on || V.on || T.panel || WX.panel || SC.on) return; // the page moved on while the file loaded
  if (st.layers.trains) setTrains(false);
  if (st.layers.planes) setPlanes(false);
  syncLayersUI();
  st.pick = false; stopPlay(); hover = null; SC.d = d; SC.code = code; SC.sec = null; SC.hov = null; SC.on = true;
  document.body.classList.add('sc'); tip.hidden = true;
  if (phone()) { $('panel').classList.remove('open'); syncCaret(); } // the map, legend and bar stay visible; a tap on a section opens the sheet
  setIndicator(st.key); // snapshot of the current indicator (the sections have no years); recolours, rebuilds bar, legend and panel
  scFit(); resize(); writeHash(); $('pbody').scrollTop = 0;
}
// Leave without touching the view or the panel (the caller re-renders): select(), trains, Sueldos, Historia, comparison.
function scLeave() {
  SC.loading = null;
  if (!SC.on) return;
  SC.on = false; SC.sec = null; SC.hov = null; document.body.classList.remove('sc'); tip.hidden = true;
  renderBar(); renderLegend(); renderNat(); renderYear(); mapLabel(); renderAttr(); trainChip();
}
function scExit() {
  if (!SC.on) return;
  scLeave();
  const c = st.sel != null ? CENT[CODES[st.sel]] : null; if (c) { view.k = 4; view.cx = c[0]; view.cy = c[1]; clamp(); }
  updateLabels(); renderPanel(); resize(); writeHash();
}
function secAt(px, py) {
  const [x, y] = toMap(px, py), d = SC.d, BB = d.BB;
  for (let i = 0; i < d.P.length; i++) { const o = i * 4; if (x < BB[o] || x > BB[o + 2] || y < BB[o + 1] || y > BB[o + 3]) continue; if (probe.isPointInPath(d.P[i], x, y)) return i; }
  return -1;
}
function scHover(p) {
  const i = secAt(p[0], p[1]);
  if (i !== (SC.hov == null ? -1 : SC.hov)) { SC.hov = i < 0 ? null : i; schedule(false); }
  cvt.style.cursor = i < 0 ? 'default' : 'pointer';
  if (i < 0) { tip.hidden = true; return; }
  const s = SC.d.raw.sections[i], k = SC.key;
  showTip(`<b>Sección ${esc(s.c)} · ${esc(SC.d.dname[s.d.slice(-2)] || '')}</b><span>${esc(SHORT[k])}: ${esc(scVal(k, s.v[SC.ki]))}</span>`, p[0] + 14, p[1] + 14);
}
function scTap(p) {
  const i = secAt(p[0], p[1]);
  if (i >= 0) { SC.sec = i; SC.hov = null; tip.hidden = true; if (phone()) $('panel').classList.add('open'); renderPanel(); syncCaret(); resize(); $('pbody').scrollTop = 0; return; }
  const j = hitAt(p[0], p[1]);
  if (j >= 0 && j !== st.sel) { select(CODES[j]); return; }
  if (SC.sec != null) { SC.sec = null; renderPanel(); schedule(false); }
}
function drawSections() {
  const d = SC.d, s = scale();
  gB.setTransform(dpr, 0, 0, dpr, 0, 0); gB.fillStyle = TH.veil2; gB.fillRect(0, 0, W, H); setT(gB);
  gB.lineJoin = 'round'; gB.fillStyle = TH.surface; gB.fill(d.outline);
  const groups = palette.map(() => []);
  for (let i = 0; i < d.P.length; i++) groups[SC.cls[i]].push(i);
  gB.strokeStyle = TH.edge; gB.lineWidth = 0.7 / s;
  groups.forEach((list, k) => { gB.fillStyle = palette[k]; list.forEach((i) => { gB.fill(d.P[i]); gB.stroke(d.P[i]); }); });
  gB.strokeStyle = TH.cvLine2; gB.lineWidth = 1.7 / s; d.dist.forEach((q) => gB.stroke(q.P));
  gB.strokeStyle = css('--ink', '#16211f'); gB.lineWidth = 2.6 / s; gB.stroke(d.outline);
  // District names in screen space: only where the text fits the district, no two overlapping, none under the panel or the dock.
  gB.setTransform(dpr, 0, 0, dpr, 0, 0); gB.font = '700 12px system-ui, sans-serif'; gB.textAlign = 'center'; gB.textBaseline = 'middle';
  const placed = [], order = [...d.dist].sort((a, b) => b.bw * b.bh - a.bw * a.bh);
  for (const q of order) {
    const [x, y] = toScreen(q.label[0], q.label[1]), room = q.bw * s * 0.95;
    if (x < 0 || y < 0 || x > W || y > H) continue;
    let lines = [q.name];
    if (gB.measureText(q.name).width > room) {
      const w = q.name.split(/(?<=[ -])/), k = Math.ceil(w.length / 2); lines = [w.slice(0, k).join('').trim(), w.slice(k).join('').trim()];
      if (w.length < 2 || Math.max(...lines.map((t) => gB.measureText(t).width)) > room) continue;
    }
    const h = lines.length * 14, wd = Math.max(...lines.map((t) => gB.measureText(t).width)), box = [x - wd / 2 - 3, y - h / 2 - 2, x + wd / 2 + 3, y + h / 2 + 2];
    if (h > q.bh * s || overlapsUi(box[0], box[1], box[2], box[3]) || placed.some((o) => box[0] < o[2] && box[2] > o[0] && box[1] < o[3] && box[3] > o[1])) continue;
    placed.push(box); gB.strokeStyle = TH.halo; gB.lineWidth = 3.5; gB.fillStyle = TH.ink;
    lines.forEach((t, k) => { const yy = y + (k - (lines.length - 1) / 2) * 14; gB.strokeText(t, x, yy); gB.fillText(t, x, yy); });
  }
  gB.textAlign = 'start';
}
function secOutline(i, w, color) {
  const s = scale(), P = SC.d.P[i]; gT.lineJoin = 'round'; gT.setLineDash([]);
  gT.lineWidth = (w + 2.5) / s; gT.strokeStyle = TH.halo; gT.stroke(P); gT.lineWidth = w / s; gT.strokeStyle = color; gT.stroke(P);
}
function drawSecTop() {
  if (SC.hov != null && SC.hov !== SC.sec) secOutline(SC.hov, 1.4, css('--ink', '#16211f'));
  if (SC.sec != null) secOutline(SC.sec, 2.6, css('--b', '#b45309'));
}
// Cities with their own report page (web/ciudad.html#c=<code>); keep in step with data/ciudad/index.json (tests/test_city_links.py checks it).
const CITY_PAGES = ['41091'];
function cityPageLink(code) {
  if (!CITY_PAGES.includes(code)) return '';
  return `<a class="btn cmp-btn city-btn" href="ciudad.html#c=${esc(code)}" target="_blank" rel="noopener">Abrir ${esc(ROWS[IDX[code]][1])} aparte</a>`;
}
function scButton(code) {
  if (!scListed(code)) return !SC.list && SC.err ? '<p class="cap">No se pudieron cargar las secciones. Prueba de nuevo en un rato.</p>' : '';
  if (SC.loading === code) return '<button class="btn cmp-btn" id="scb" type="button" disabled>Cargando las secciones…</button>';
  return `<button class="btn cmp-btn" id="scb" type="button">Ver por secciones censales</button>${SC.err ? '<p class="cap">No se pudieron cargar las secciones. Prueba de nuevo en un rato.</p>' : ''}`;
}
// "Más renta que Sevilla (15.925 €) y que España (15.940 €)." / "..., pero menos renta que España (...)."
function scSentence(key, v, city, nat) {
  if (!isNum(v)) return `Esta sección no tiene dato: el Atlas es de ${esc(SC.d.raw.meta.adrh_year)} y las secciones de ${esc(SC.d.raw.meta.census_year)}, y no hay equivalencia entre sus códigos.`;
  const noun = NOUN[key], ph = PHRASE[key] || ['Más ' + noun + ' que', 'Menos ' + noun + ' que'], lc = (t) => t[0].toLowerCase() + t.slice(1);
  const dir = (ref) => (v > ref ? 0 : v < ref ? 1 : -1), f = (ref) => `(${fmt(ref, key)}${unitTail(key)})`;
  const a = isNum(city) ? dir(city) : -2, b = isNum(nat) ? dir(nat) : -2, parts = [];
  if (a >= 0) parts.push(`${ph[a]} ${SC.d.name} ${f(city)}`); else if (a === -1) parts.push(`Igual que ${SC.d.name} ${f(city)}`);
  if (b >= 0) parts.push(a === b ? `y que España ${f(nat)}` : `${a >= 0 ? ', pero ' + lc(ph[b]) : ph[b]} España ${f(nat)}`); else if (b === -1) parts.push(`${a >= 0 ? ' e igual' : 'Igual'} que España ${f(nat)}`);
  return parts.join(' ').replace(/ ,/g, ',') + '.';
}
function scBlock(s, k, i) {
  const key = k.key, v = s.v[i], cls = SC.d.raw.sections.indexOf(s), act = key === SC.key;
  const nat = D.nation[key] ? D.nation[key].value : null, sw = act && isNum(v) ? `<i class="sw" style="--c:${palette[SC.cls[cls]]}"></i>` : '';
  return `<div class="sc-r${act ? ' act' : ''}"><h3 class="cmp-l">${esc(SHORT[key])}</h3><div class="sc-v${isNum(v) ? '' : ' miss'}">${sw}${esc(scVal(key, v))}</div><p class="m-sent">${scSentence(key, v, SC.d.raw.city[i], nat)}</p>${key === 'density' && isNum(v) ? '<p class="cap">La superficie incluye río y puerto.</p>' : ''}</div>`;
}
function scPanel() {
  const d = SC.d, raw = d.raw, body = $('pbody'), tt = $('ptitle'), q = '<button class="btn full h-quit" data-scq type="button">Salir de las secciones</button>';
  if (SC.sec != null) {
    const s = raw.sections[SC.sec]; tt.textContent = 'Sección ' + s.c;
    body.innerHTML = `<button class="x" id="scx" aria-label="Cerrar la sección">×</button><div class="eyebrow">Sección censal</div><h2 class="name">Sección ${esc(s.c)}</h2>
    <p class="meta">${esc(d.dname[s.d.slice(-2)] || '')} · ${esc(d.name)} · <b>${esc(NF0.format(s.pop))}</b> habitantes</p>
    ${raw.keys.map((k, i) => scBlock(s, k, i)).join('')}<p class="cap">Los valores de renta y pobreza están acotados por el INE: "o más" y "o menos" marcan ese límite.</p>${q}`;
    syncCaret(); renderAttr(); return;
  }
  tt.textContent = d.name + ' por secciones';
  const k = SC.key, ki = SC.ki, ind = raw.keys[ki], vs = raw.sections.map((s, i) => [s.v[ki], i]).filter((x) => isNum(x[0])).sort((a, b) => a[0] - b[0]);
  const ext = (x, w) => { const s = raw.sections[x[1]]; return `<li><span>${w}: sección ${esc(s.c)} · ${esc(d.dname[s.d.slice(-2)] || '')}</span><b>${esc(scVal(k, x[0]))}</b></li>`; };
  const nat = D.nation[k] ? D.nation[k].value : null, anyCap = raw.meta.caps && raw.meta.caps[k];
  body.innerHTML = `<button class="x" data-scq aria-label="Salir de las secciones">×</button><div class="eyebrow">Secciones censales</div><h2 class="name">${esc(d.name)}</h2>
  <p class="meta"><b>${esc(NF0.format(raw.sections.length))}</b> secciones · ${esc(NF0.format(d.dist.length))} distritos · <b>${esc(NF0.format(raw.meta.population))}</b> habitantes</p>
  ${SC.note ? `<p class="cap sc-note">${esc(SC.note)}</p>` : ''}
  <h3 class="m-lab">${esc(ind.label)}</h3><div class="m-val">${esc(fmt(raw.city[ki], k) + unitTail(k))}</div><p class="m-sent">Cifra de todo el municipio. Cada color agrupa una quinta parte de las secciones.</p>
  <ul class="kv sc-kv">${vs.length ? ext(vs[vs.length - 1], 'Más alta') + ext(vs[0], 'Más baja') : ''}<li><span>España</span><b>${esc(fmt(nat, k) + unitTail(k))}</b></li></ul>
  ${anyCap ? '<p class="cap">El INE acota la renta y la pobreza de cada sección: "o más" y "o menos" marcan ese límite.</p>' : ''}
  <p class="cap">Haz clic en una sección para ver todos sus datos.</p>
  <details class="sc-det"><summary>Cómo se calculan estos datos</summary><p class="cap">${esc(raw.meta.note)}</p></details>${q}`;
  syncCaret(); renderAttr();
}
const LOAD_NOTE = 'Cargando el mapa…'; // index.html ships #note with this text so a slow connection shows it before the data arrives
function loadNoteOff() { const n = $('note'); if (n && n.textContent === LOAD_NOTE) { n.hidden = true; n.textContent = ''; } }
async function boot() {
  const r = await fetch(dataURL('../data/simple.json')); D = await r.json();
  ROWS = D.munis.rows; N = ROWS.length; D.munis.cols.forEach((c, i) => (COL[c] = i));
  IND = D.indicators; IND.forEach((i) => (IND_BY[i.key] = i)); D.provinces.forEach((p) => (PROV[p.code] = p));
  CODES = ROWS.map((r) => r[0]); CODES.forEach((c, i) => (IDX[c] = i));
  CENT = D.munis_centroid; SW = D.shapes.w; SH = D.shapes.h; Object.assign(VB, { x: 0, y: 0, w: SW, h: SH }); YEARS = D.series.years; LAST = YEARS.length - 1;
  PATHS = new Array(N); BBOX = new Float32Array(N * 4); const re = /-?\d+(?:\.\d+)?/g;
  for (let i = 0; i < N; i++) {
    const d = D.shapes.munis[CODES[i]]; if (!d) { PATHS[i] = null; BBOX.set([1e9, 1e9, -1e9, -1e9], i * 4); continue; }
    PATHS[i] = new Path2D(d); const nums = d.match(re); let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (let k = 0; k + 1 < nums.length; k += 2) { const x = +nums[k], y = +nums[k + 1]; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    BBOX.set([x0, y0, x1, y1], i * 4);
  }
  const a = D.provinces_bbox['35'], b = D.provinces_bbox['38'], pad = 8;
  CANARY = [Math.min(a[0], b[0]) - pad, Math.min(a[1], b[1]) - pad, Math.max(a[2], b[2]) + pad, Math.max(a[3], b[3]) + pad];
  buildLabels(); buildMarks(); buildLayerMenu(); st.yi = LAST; setIndicator('income'); resize(); scIndex().then(() => { if (st.sel != null && !SC.on) renderPanel(); }).catch(() => {}); applyHash(); booting = false; writeHash(); loadNoteOff();
}
/* Capas panel: groups with a filter, a coloured dot with a Lucide icon per layer, and the real count of capas.json (nothing is printed when a count is not known) */
const LAYER_LIVE = ['trains', 'planes']; // opt-in: they cost network, so "Mostrar todo" leaves them off
const LAYER_GROUPS = [['Transporte', ['airports', 'ports', 'stations', 'trains', 'planes']], ['Energía', ['energy', 'nuclear', 'fuel', 'chargers']], ['Servicios', ['hospitals']], ['Agua', ['bano', 'edar']], ['Tráfico', ['radars', 'traffic']], ['Riesgos', ['quakes', 'gdacs', 'fires']], ['Cultura', ['heritage']], ['Tiempo', ['weather', 'aire']]];
const LAYER_ICON = { airports: ['plane', '#4c9be8'], ports: ['anchor', '#2f78c4'], stations: ['train-front', '#8a74dc'], trains: ['train-front', '#e0782c'], planes: ['plane', '#2fb5c9'], energy: ['zap', '#e0b020'], nuclear: ['atom', '#d9593a'], fuel: ['fuel', '#cf6fa0'], chargers: ['ev-charger', '#2f9e6e'], hospitals: ['hospital', '#dc4a63'], heritage: ['castle', '#b8914f'], weather: ['cloud-sun', '#5aa4dc'], radars: ['gauge', '#e05a4f'], bano: ['waves', '#1aa7b5'], edar: ['droplets', '#6f8f3a'], quakes: ['activity', '#e8743b'], gdacs: ['triangle-alert', '#f28c28'], fires: ['flame', '#e8590c'], aire: ['wind', '#38a2ce'], traffic: ['traffic-cone', '#f2a516'] };
const ICONS = 'icons/lucide-sprite.svg?v=9#i-';
const svgI = (n, c = 'ic') => `<svg class="${c}" aria-hidden="true"><use href="${ICONS}${n}"/></svg>`;
let CAPAS = null;
const plain = (t) => String(t).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
function buildLayerMenu() {
  const avail = new Set(LAYER_KEYS.filter(layerAvail));
  $('lplist').innerHTML = LAYER_GROUPS.map(([name, keys], g) => {
    const rows = keys.filter((k) => avail.has(k)); if (!rows.length) return '';
    return `<section class="lgr" data-g="${g}"><button type="button" class="lg-h" aria-expanded="true" aria-controls="lgb${g}">${svgI('chevron-down', 'ic chev')}<span>${esc(name)}</span><em class="lg-c"></em></button><div class="lgbody" id="lgb${g}">`
      + rows.map((k) => `<label class="lr" data-k="${k}"><input type="checkbox" data-l="${k}"><span class="ld" style="--c:${LAYER_ICON[k][1]}">${svgI(LAYER_ICON[k][0])}</span><span class="ln">${esc(LAYER_DEF[k][1])}</span><span class="lcn"></span></label>`).join('') + '</div></section>';
  }).join('');
  $('lp').hidden = !avail.size; $('lfab').hidden = !avail.size;
  if (!$('lp').dataset.user) lpOpen(!phone() && innerWidth >= 1700, false);
  applyCapas(); syncLayersUI();
}
function applyCapas() {
  document.querySelectorAll('#lplist .lr').forEach((row) => {
    const c = CAPAS && CAPAS[row.dataset.k], el = row.querySelector('.lcn');
    el.textContent = row.dataset.k === 'fires' && FR.at && FR.items ? (FR.items.length === 1 ? '1 foco' : FR.items.length ? `${NF0.format(FR.items.length)} focos` : 'ninguno ahora') : row.dataset.k === 'traffic' && DGI.at ? (DGI.items.length === 1 ? '1 incidencia' : DGI.items.length ? `${NF0.format(DGI.items.length)} incidencias` : 'ninguna ahora') : row.dataset.k === 'aire' && AI.at ? (AI.items.length === 1 ? '1 estación' : AI.items.length ? `${NF0.format(AI.items.length)} estaciones` : 'ninguna ahora') : row.dataset.k === 'gdacs' && GD.at ? (GD.items.length === 1 ? '1 alerta' : GD.items.length ? `${GD.items.length} alertas` : 'ninguna ahora') : c && c.live ? 'en directo' : c && isNum(c.count) ? NF0.format(c.count) : '';
  });
}
function syncLayersUI() {
  const list = $('lplist'); if (!list) return;
  let n = 0;
  list.querySelectorAll('input[data-l]').forEach((cb) => { const on = !!st.layers[cb.dataset.l]; cb.checked = on; if (on) n++; });
  list.querySelectorAll('.lgr').forEach((g) => { const all = g.querySelectorAll('input[data-l]'), on = [...all].filter((c) => c.checked).length; g.querySelector('.lg-c').textContent = on ? `${on} de ${all.length}` : ''; });
  $('lpn').textContent = n ? (n === 1 ? '1 encendida' : `${n} encendidas`) : 'ninguna encendida'; $('lfn').textContent = n ? String(n) : '';
}
function filterLayers() {
  const q = plain($('lpq').value.trim()); let any = false;
  document.querySelectorAll('#lplist .lgr').forEach((g) => {
    let hit = 0; g.querySelectorAll('.lr').forEach((r) => { const ok = !q || plain(r.querySelector('.ln').textContent).includes(q); r.hidden = !ok; if (ok) hit++; });
    g.hidden = !hit; if (hit) any = true;
    if (q) { g.querySelector(".lgbody").hidden = false; g.classList.remove('shut'); g.querySelector('.lg-h').setAttribute('aria-expanded', 'true'); }
  });
  $('lpempty').hidden = any;
}
fetch(dataURL('../data/capas.json')).then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((j) => { CAPAS = j.layers || null; applyCapas(); }).catch(() => {}); // no counts if it fails: the layers still work
/* shell: theme, sidebar and drawer, figures strip */
const rootEl = document.documentElement;
function applyTheme(t, save) {
  const old = { seq: TH.seq.slice(), nodata: TH.nodata };
  rootEl.setAttribute('data-theme', t);
  if (save) { try { localStorage.setItem('theme', t); } catch (e) { /* private mode: the choice lasts until the page closes */ } }
  readTheme();
  const m = new Map(); old.seq.forEach((c, i) => m.set(c, TH.seq[i])); m.set(old.nodata, TH.nodata);
  if (palette) palette = palette.map((c) => m.get(c) || c);
  hatchP = null; SPR.p.clear(); SPR.t.clear();
  const dark = t === 'dark', b = $('theme');
  b.setAttribute('aria-label', dark ? 'Cambiar al tema claro' : 'Cambiar al tema oscuro'); b.title = b.getAttribute('aria-label');
  const tc = $('tcolor'); if (tc) tc.setAttribute('content', dark ? '#101214' : '#f7f8f6');
  if (D) { renderLegend(); if (W) redraw(); }
}
$('theme').addEventListener('click', () => applyTheme(rootEl.getAttribute('data-theme') === 'dark' ? 'light' : 'dark', true));
applyTheme(rootEl.getAttribute('data-theme') === 'light' ? 'light' : 'dark', false);
const navMQ = matchMedia('(max-width:1099px)');
function openNav() { document.body.classList.add('nav-open'); $('scrim').hidden = false; $('mmenub').setAttribute('aria-expanded', 'true'); }
function closeNav() { if (!document.body.classList.contains('nav-open')) return; document.body.classList.remove('nav-open'); $('scrim').hidden = true; $('mmenub').setAttribute('aria-expanded', 'false'); }
$('mmenub').addEventListener('click', () => (document.body.classList.contains('nav-open') ? closeNav() : openNav()));
$('sclose').addEventListener('click', () => { closeNav(); $('mmenub').focus(); });
$('scrim').addEventListener('click', closeNav);
$('snav').addEventListener('click', (e) => { if (e.target.closest('a')) closeNav(); });
$('side').addEventListener('click', (e) => { if (e.target.closest('.sfoot a')) closeNav(); });
navMQ.addEventListener('change', () => { if (!navMQ.matches) closeNav(); });
function focusSearch() { if (navMQ.matches) openNav(); input.focus(); input.select(); }
$('msearch').addEventListener('click', () => { openNav(); setTimeout(() => input.focus(), 220); });
document.addEventListener('keydown', (e) => {
  const t = e.target, typing = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
  if ((e.key === 'k' || e.key === 'K') && (e.ctrlKey || e.metaKey) && !e.altKey) { e.preventDefault(); focusSearch(); }
  else if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); focusSearch(); }
});
// Figures strip: the kpis of informe.json, as they come (no changes or arrows: the file has none).
const KPI_SHORT = { population: ['Población', 'hab.', 0], municipalities: ['Municipios', '', 0], income: ['Renta neta media', '€', 0], age_mean: ['Edad media', 'años', 1], elderly: ['65 años o más', '%', 1], unemployment: ['Paro registrado', '%', 1] };
fetch(dataURL('../data/informe.json')).then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((j) => {
  const ks = (j.kpis || []).filter((k) => KPI_SHORT[k.key] && isNum(k.value)); if (!ks.length) return;
  const yrs = ks.map((k) => k.year).filter(isNum);
  $('nat').insertAdjacentHTML('beforebegin', ks.map((k) => { const [lab, unit, dec] = KPI_SHORT[k.key], v = (dec ? NF1 : NF0).format(k.value);
    return `<div class="kp" title="${esc(`${k.label}, ${k.year}. Fuente: ${k.source}`)}"><span>${esc(lab)}</span><b>${esc(v)}${unit ? `<small>${esc(unit)}</small>` : ''}</b></div>`; }).join('')
    + (yrs.length ? `<p class="kp-help">Año y fuente: pasa el cursor.</p>` : ''));
}).catch(() => {});
// Legend card and panel: the card folds when a municipality is open (the panel takes the column), the hint shows while the panel is idle
const lcState = { sel: undefined, user: null };
function shellSync() {
  const idle = st.sel == null && st.cmp == null && !(HS.on || TE.on || T.panel || WX.panel || V.on || PS.on || EL.on || SC.on || st.pick);
  document.body.classList.toggle('p-idle', idle); $('hint').hidden = !idle || phone();
  if (lcState.el !== EL.on) { lcState.el = EL.on; if (!phone() && !$('lp').hidden) { if (EL.on) lpOpen(false, false); else if (!$('lp').dataset.user) lpOpen(innerWidth >= 1500, false); } } // the cards of the elections sit where the panel opens
  const sel = st.sel != null || st.cmp != null;
  if (lcState.sel !== sel) { lcState.sel = sel; lcState.user = null; lcFold(phone() || sel); }
}
function lcFold(fold) { $('lcard').classList.toggle('shut', fold); $('lchead').setAttribute('aria-expanded', String(!fold)); }
$('lchead').addEventListener('click', () => { lcState.user = true; lcFold(!$('lcard').classList.contains('shut')); });
// On a phone the legend card lives inside the dock, over the bar: one folding card
const lcIn = () => { const lc = $('lcard'), dock = $('dock'); if (phone() ? lc.parentNode !== dock : lc.parentNode !== map) { if (phone()) dock.insertBefore(lc, $('bar')); else map.appendChild(lc); lcFold(phone() || st.sel != null || st.cmp != null); } };
MQ.addEventListener('change', () => { lcIn(); document.body.classList.remove('lp-open'); $('lfab').setAttribute('aria-expanded', 'false'); $('layers').setAttribute('aria-expanded', String(!$('lp').classList.contains('shut'))); shellSync(); resize(); });
lcIn();
if (window.ResizeObserver) {
  new ResizeObserver(() => { map.style.setProperty('--lc-h', ($('lcard').offsetHeight || 0) + 'px'); if (phone()) { const h = $('dock').offsetHeight; if (h !== DOCKH) { DOCKH = h; if (W) resize(); } } }).observe($('lcard'));
  new ResizeObserver(() => { if (phone()) { const h = $('dock').offsetHeight; if (h !== DOCKH) { DOCKH = h; if (W) resize(); } } }).observe($('dock'));
}
boot().catch(() => { loadNoteOff(); document.body.insertAdjacentHTML('beforeend', '<p class="fatal">No se pudieron cargar los datos. Prueba de nuevo en un rato.</p>'); });

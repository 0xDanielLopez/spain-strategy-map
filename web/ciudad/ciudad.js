/* Informe de la ciudad (web/ciudad.html#c=<código INE>). Datos: data/secciones/<código>.json y data/ciudad/<código>.json. Sin dependencias.
   Los ficheros de datos llevan la versión de datos de la página (ciudad.js?v=N&d=D -> data/x.json?v=D), igual que la portada. */
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
import { shell } from '../shell/shell.js?v=1';
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const NF = (d) => new Intl.NumberFormat('es-ES', { maximumFractionDigits: d, minimumFractionDigits: d, useGrouping: 'always' });
const N0 = NF(0), N1 = NF(1), N2 = NF(2);
const isNum = (v) => typeof v === 'number' && isFinite(v);
const SVGNS = 'http://www.w3.org/2000/svg';
const UNITS = / (€|%|años|personas|hab\.\/km²)$/;
const SHORT = { income: 'Renta', age_mean: 'Edad media', elderly: 'Mayores de 65', household: 'Hogar', foreign: 'Extranjeros', poverty: 'Pobreza', density: 'Densidad', tourist: 'Vivienda turística' };
const FMT = { income: (v) => N0.format(v) + ' €', age_mean: (v) => N1.format(v) + ' años', elderly: (v) => N1.format(v) + ' %', household: (v) => N1.format(v) + ' personas', foreign: (v) => N1.format(v) + ' %', poverty: (v) => N1.format(v) + ' %', density: (v) => N0.format(v) + ' hab./km²', tourist: (v) => N1.format(v) + ' %' };
const ORDER = ['income', 'age_mean', 'elderly', 'household', 'foreign', 'poverty', 'density', 'tourist'];
// Palette from the theme (shell/shell.css): read from the CSS variables now and on every theme change.
const cssVar = (n, d) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || d;
let TEAL, AMB, NODATA;
function readTheme() {
  TEAL = [1, 2, 3, 4, 5].map((n, i) => cssVar('--seq-' + n, ['#e6f2ef', '#b7dcd5', '#7fbfb5', '#3f958a', '#0b4f49'][i]));
  AMB = [1, 2, 3, 4, 5].map((n, i) => cssVar('--a' + n, ['#fbf0dd', '#f3d29c', '#e8a85a', '#cc7a22', '#8a4a0b'][i]));
  NODATA = cssVar('--nodata', '#d6d2c8');
}
readTheme();
// a few district labels sit on top of each other at city scale: nudge them (box units), per city
const LABEL_OFF = { '41091': { '01': [0.3, 0.3], '06': [-0.45, -0.12] } };
const st = { key: 'income', sel: null /* {t:'d'|'s', id} */, lane: true, park: true, barrios: false };
let CODE = '', NAME = '', S, CI, KEYIDX = {}, SEC = [], DIST = {}, CITY = {}, TUR = [], BAR = [], BUS = null;

const fv = (k, v) => (isNum(v) ? FMT[k](v) : 'sin dato');
const bare = (k, v) => FMT[k](v).replace(UNITS, '');
const sval = (s, k) => (k === 'tourist' ? (TUR[s.i] && isNum(TUR[s.i][2]) ? TUR[s.i][2] : null) : s.v[KEYIDX[k]]);
const dOf = (s) => s.d.slice(-2);
const SMALL = new Set(['de', 'del', 'la', 'las', 'el', 'los', 'y', 'e']);
const nice = (n) => (n === n.toUpperCase() ? n.toLowerCase().replace(/(^|[\s(\-\/.])(\S)/g, (m, a, c, o) => { const w = n.toLowerCase().slice(o + a.length).split(/[\s)\-\/.]/)[0]; const seg = /^[\s(]?$/.test(a) || a === '' ? false : a === '-'; return a + (o && SMALL.has(w) && !seg ? c : c.toUpperCase()); }).replace(/\b([A-Z]) y e\b/g, '$1 y E').replace(/\b(Ii|Iii|Iv|Vi|Vii|Viii|Ix|Xi|Xii|Xiii|Xiv|Xv|Xxi|Xxiii)\b/g, (r) => r.toUpperCase()) : n);
const barrioOf = (s) => { const b = CI.sections[s.i] && CI.sections[s.i].b; return isNum(b) && BAR[b] ? nice(BAR[b].name) : null; };
const secLabel = (s) => 'Sección ' + s.c.slice(-3) + (barrioOf(s) ? ' · ' + barrioOf(s) : '');
const SGN = (v) => (v > 0 ? '+' : '') + N1.format(v) + ' %';
const dsel = () => (st.sel ? (st.sel.t === 'd' ? st.sel.id : dOf(SEC.find((s) => s.c === st.sel.id))) : null);

function getCode() {
  const h = new URLSearchParams(location.hash.replace(/^#/, '')).get('c');
  const q = new URLSearchParams(location.search).get('c');
  return (h || q || '').trim();
}
function backHref(code) { return /^\d{5}$/.test(code) ? 'mapa.html#m=' + code : 'mapa.html'; }

function noData() {
  $('loading').hidden = true; $('report').hidden = true; $('nodata').hidden = false;
  $('back2').href = backHref(CODE);
  document.title = 'Sin informe | España, municipio a municipio';
  $('credits').innerHTML = ''; $('fuentes').hidden = true;
}

async function getJSON(u) { const r = await fetch(u); if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }

async function start() {
  CODE = getCode();
  if (!/^\d{5}$/.test(CODE)) return noData();
  let ci, s;
  let ix;
  try { ix = await getJSON(dataURL('../data/ciudad/index.json')); if (!ix.cities.some((c) => c.code === CODE)) return noData(); } catch (_) { return noData(); }
  try { ci = await getJSON(dataURL('../data/ciudad/' + CODE + '.json')); } catch (_) { return noData(); }
  try { s = await getJSON(dataURL('../data/secciones/' + CODE + '.json')); } catch (_) { return noData(); }
  // bus data only where the index says the city has it (no request, no error for the others); a failure just leaves the section hidden
  const bf = ix.cities.find((c) => c.code === CODE).bus;
  if (bf) { try { BUS = await getJSON(dataURL('../data/ciudad/' + bf)); } catch (_) { BUS = null; } }
  S = s; CI = ci; init();
}
start();

function init() {
  NAME = S.name;
  document.title = NAME + ' | España, municipio a municipio';
  const meta = document.querySelector('meta[name="description"]');
  S.keys.forEach((k, i) => (KEYIDX[k.key] = i));
  SEC = S.sections.map((s, i) => ({ ...s, i }));
  TUR = CI.sections.map((x) => x.t);
  BAR = CI.barrios || [];
  Object.entries(S.districts).forEach(([id, d]) => {
    const rows = SEC.filter((s) => dOf(s) === id), c = CI.districts[id];
    DIST[id] = { id, name: d.name, path: d.path, rows, pop: rows.reduce((a, s) => a + s.pop, 0), nsec: rows.length, km: c.lane_km, hoops: c.hoops, stands: c.stands, tur: c.tourist };
    DIST[id].poly = parsePath(d.path); DIST[id].rent = c.rent || null;
  });
  ORDER.forEach((k) => Object.values(DIST).forEach((d) => (d['v_' + k] = k === 'tourist' ? d.tur.share_pct : wmean(d.rows, k))));
  CITY = Object.fromEntries(S.keys.map((k, i) => [k.key, S.city[i]]));
  CITY.tourist = CI.city.tourist.share_pct;
  const nd = Object.keys(DIST).length;
  if (meta) meta.setAttribute('content', 'Informe de ' + NAME + ' por secciones censales y distritos: renta, edad, hogares, extranjeros, carril bici, aparcabicis y vivienda turística, cada dato con su fuente.');
  $('h-ciudad').textContent = NAME;
  $('lede').textContent = NAME + ' leída por secciones censales y distritos: cómo se reparte cada indicador, dónde están los carriles bici y dónde pesa la vivienda turística.';
  $('back').href = backHref(CODE); $('wordlink').href = './';
  $('h-dist').textContent = 'Los ' + nd + ' distritos, ordenados';
  $('h-mapa').textContent = NAME + ' por secciones censales';
  $('src-mov').textContent = 'Fuente: ' + srcOf('ide_sevilla_carril_bici').source + ' (' + licShort('ide_sevilla_carril_bici') + ') y ' + srcOf('ide_sevilla_aparcabicis').source + ' (' + licShort('ide_sevilla_aparcabicis') + ').';
  $('src-tur').textContent = 'Fuente: ' + srcOf('ine_viv_turisticas').source + ', ' + periodText(CI.meta.dates.tourist) + ' (' + licShort('ine_viv_turisticas') + ').';
  kpis(nd);
  buildChips();
  buildMaps();
  applyHash(true);
  renderAll();
  buildBus();
  shell.setMunicipality(CODE);
  addEventListener('themechange', () => { readTheme(); renderAll(); }); // the theme button of the sidebar (shell/shell.js)
  credits();
  $('loading').hidden = true; $('report').hidden = false;
  addEventListener('hashchange', () => { const hc = new URLSearchParams(location.hash.replace(/^#/, '')).get('c'); if (!hc) return; if (getCode() !== CODE) location.reload(); else { applyHash(false); renderAll(); } });
}

const srcOf = (id) => CI.meta.sources.find((x) => x.id === id);
const licShort = (id) => srcOf(id).license.split(/\.\s|\(|:|\.$/)[0].trim();
const MONTHS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
function periodText(p) { const m = /^(\d{4})M(\d{2})$/.exec(p || ''); return m ? MONTHS[+m[2] - 1] + ' de ' + m[1] : (p || 'fecha no indicada'); }
function dateText(d) { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(d || ''); return m ? MONTHS[+m[2] - 1] + ' de ' + m[1] : 'fecha no indicada'; }

function applyHash(first) {
  const h = new URLSearchParams(location.hash.replace(/^#/, ''));
  if (ORDER.includes(h.get('i'))) st.key = h.get('i');
  const d = h.get('d'), s = h.get('s');
  if (/^\d{2}$/.test(d || '') && DIST[d]) st.sel = { t: 'd', id: d };
  else if (/^\d{10}$/.test(s || '') && SEC.some((x) => x.c === s)) st.sel = { t: 's', id: s };
  else if (!first) st.sel = null;
}
function setHash() {
  try { const h = new URLSearchParams({ c: CODE, i: st.key }); if (st.sel) h.set(st.sel.t, st.sel.id); history.replaceState(null, '', location.pathname + location.search + '#' + h); } catch (_) { /* sin historial: no pasa nada */ }
}

// media de los valores de sección ponderada por habitantes (la densidad: habitantes totales entre superficie total)
function wmean(rows, k) {
  if (k === 'density') { const a = rows.filter((s) => isNum(s.v[KEYIDX.density]) && s.v[KEYIDX.density] > 0); const pop = a.reduce((x, s) => x + s.pop, 0), area = a.reduce((x, s) => x + s.pop / s.v[KEYIDX.density], 0); return area ? pop / area : null; }
  let w = 0, t = 0;
  rows.forEach((s) => { const v = sval(s, k); if (isNum(v) && s.pop > 0) { w += s.pop; t += v * s.pop; } });
  return w ? t / w : null;
}
function parsePath(p) { return p.split('M').filter(Boolean).map((sub) => { const n = sub.match(/-?\d+\.?\d*/g).map(Number); const r = []; for (let i = 0; i < n.length - 1; i += 2) r.push([n[i], n[i + 1]]); return r; }); }
function centroid(d) { const r = d.poly.slice().sort((a, b) => b.length - a.length)[0]; let a = 0, cx = 0, cy = 0; for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const f = r[j][0] * r[i][1] - r[i][0] * r[j][1]; a += f; cx += (r[j][0] + r[i][0]) * f; cy += (r[j][1] + r[i][1]) * f; } return [cx / (3 * a), cy / (3 * a)]; }
const li = (a) => `<li><span class="k-l">${esc(a[0])}</span><span class="k-v">${esc(a[1])}</span><span class="k-s">${esc(a[2])}</span></li>`;

function kpis(nd) {
  const m = S.meta, c = CI.city, inc = S.keys[KEYIDX.income], tr = c.tourist;
  $('kpis').innerHTML = [
    ['Población', N0.format(m.population), 'Censo anual de población, ' + m.census_year],
    ['Superficie', N1.format(m.area_km2) + ' km²', N0.format(m.population / m.area_km2) + ' hab./km²'],
    ['Secciones censales', N0.format(SEC.length), nd + ' distritos'],
    ['Renta neta media por persona', N0.format(CITY.income) + ' €', 'Atlas de renta, ' + inc.year],
    ['Edad media', N1.format(CITY.age_mean) + ' años', N1.format(CITY.elderly) + ' % tiene 65 años o más'],
  ].map(li).join('');
  $('kpis-bici').innerHTML = [
    ['Carril bici', N1.format(c.lane_km) + ' km', 'toda la ciudad; ' + N1.format(c.lane_km_districts) + ' km dentro de los distritos'],
    ['Por cada 10.000 habitantes', N1.format(c.lane_km / m.population * 1e4) + ' km', 'carril de toda la ciudad entre habitantes'],
    ['Aparcabicis', N0.format(c.stands), 'toda la ciudad; ' + N0.format(c.stands_districts) + ' dentro de los distritos'],
    ['Aros', N0.format(c.hoops), 'toda la ciudad; ' + N0.format(c.hoops_districts) + ' dentro de los distritos'],
  ].map(li).join('');
  $('kpis-tur').innerHTML = [
    ['Viviendas turísticas', N0.format(tr.dwellings), 'según el INE, ' + periodText(CI.meta.dates.tourist)],
    ['Plazas', N0.format(tr.places), 'plazas en esas viviendas'],
    ['Por cada 100 viviendas', N1.format(tr.share_pct), 'viviendas turísticas entre viviendas totales, en las ' + N0.format(tr.sections_used) + ' secciones con viviendas turísticas'],
    ['Secciones con viviendas turísticas', N0.format(tr.sections_used), 'de ' + N0.format(SEC.length) + ''],
  ].map(li).join('');
}

function buildChips() {
  $('chips').innerHTML = ORDER.map((k) => `<button class="chip" type="button" data-k="${k}" aria-pressed="${k === st.key}">${esc(SHORT[k])}</button>`).join('');
  if (BAR.length) $('chips').insertAdjacentHTML('beforeend', '<span class="ciu-sep" aria-hidden="true"></span><button class="chip" type="button" data-l="barrios" aria-pressed="false">Barrios</button>');
  $('chips').addEventListener('click', (e) => { const b = e.target.closest('.chip'); if (!b) return; if (b.dataset.l) { st.barrios = !st.barrios; renderBarrios(); return; } st.key = b.dataset.k; renderAll(); setHash(); });
  $('chips-bici').innerHTML = '<button class="chip" type="button" data-l="lane" aria-pressed="true">Carril bici</button><button class="chip" type="button" data-l="park" aria-pressed="true">Aparcabicis</button>';
  $('chips-bici').addEventListener('click', (e) => { const b = e.target.closest('.chip'); if (!b) return; st[b.dataset.l] = !st[b.dataset.l]; renderMobility(); });
}

/* ---------- mapas ---------- */
let URBAN = null;
function urbanBox() {
  if (URBAN) return URBAN;
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  SEC.filter((s) => (s.v[KEYIDX.density] || 0) >= 2500).forEach((s) => parsePath(s.p).forEach((r) => r.forEach(([x, y]) => { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); })));
  if (x0 > x1) return (URBAN = S.bbox);
  return (URBAN = [x0 - 0.3, y0 - 0.3, x1 + 0.3, y1 + 0.3]);
}
const vbStr = (full) => { const [x0, y0, x1, y1] = full ? S.bbox : urbanBox(), p = 0.35; return `${x0 - p} ${y0 - p} ${x1 - x0 + 2 * p} ${y1 - y0 + 2 * p}`; };
const FULL = { m1: false, m2: false, m3: false, m4: false };
const ALL = 'Ver todo el término municipal', URB = 'Ver solo la zona urbana';
function viewBtn(box, tag, svg) {
  const b = document.createElement('button'); b.type = 'button'; b.className = 'vbtn'; b.textContent = ALL;
  b.onclick = () => { FULL[tag] = !FULL[tag]; svg.setAttribute('viewBox', vbStr(FULL[tag])); b.textContent = FULL[tag] ? URB : ALL; };
  box.appendChild(b);
}
function mk(tag, attrs, parent) { const e = document.createElementNS(SVGNS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }
function baseSvg(host) { const svg = mk('svg', { viewBox: vbStr(false), preserveAspectRatio: 'xMidYMid meet', role: 'img' }); host.appendChild(svg); return svg; }
const SECEL = {}, DEL = { m1: {}, m2: {}, m3: {} };
function buildMaps() {
  [['map1', 'm1'], ['map3', 'm3']].forEach(([id, tag]) => {
    const svg = baseSvg($(id)); viewBtn($(id).parentNode, tag, svg);
    svg.setAttribute('aria-label', tag === 'm1' ? 'Mapa de ' + NAME + ' por secciones censales' : 'Mapa de la vivienda turística por sección');
    mk('path', { d: S.outline, class: 'land' }, svg);
    const g = mk('g', {}, svg); SECEL[tag] = {};
    SEC.forEach((s) => { SECEL[tag][s.c] = mk('path', { d: s.p, class: 'sec', 'data-c': s.c }, g); });
    addWater(svg);
    if (tag === 'm1' && BAR.length) { const gb = mk('g', { id: 'g-barrios', class: 'ciu-barrios' }, svg); BAR.forEach((b) => mk('path', { d: b.path, class: 'ciu-barrio' }, gb)); }
    const gd = mk('g', {}, svg);
    Object.values(DIST).forEach((d) => { DEL[tag][d.id] = mk('path', { d: d.path, class: 'dist' }, gd); });
    svg.addEventListener('click', (e) => { const p = e.target.closest('.sec'); if (p) select({ t: 's', id: p.dataset.c }); });
    svg.addEventListener('mousemove', (e) => hover(e, svg.closest('.mapbox'), tag === 'm1' ? null : 'tourist'));
    svg.addEventListener('mouseleave', () => ($('tip').hidden = true));
  });
  const svg = baseSvg($('map2')); viewBtn($('map2').parentNode, 'm2', svg); svg.setAttribute('aria-label', 'Mapa de carriles bici y aparcabicis de ' + NAME + ', por distritos');
  mk('path', { d: S.outline, class: 'land' }, svg);
  const gf = mk('g', {}, svg);
  Object.values(DIST).forEach((d) => { DEL.m2['f' + d.id] = mk('path', { d: d.path, class: 'dfill', 'data-d': d.id }, gf); });
  addWater(svg);
  const lanes = mk('g', { id: 'g-lane' }, svg);
  CI.lanes.forEach((l) => { let dd = 'M'; for (let i = 0; i < l.length; i += 2) dd += (i ? 'L' : '') + l[i] + ' ' + l[i + 1]; mk('path', { d: dd, class: 'lane' }, lanes); });
  const park = mk('g', { id: 'g-park' }, svg);
  CI.parking.forEach((p) => mk('circle', { cx: p[0], cy: p[1], r: 0.035 + 0.012 * Math.sqrt(p[2]), class: 'pk' }, park));
  const gd = mk('g', {}, svg), offs = LABEL_OFF[CODE] || {};
  Object.values(DIST).forEach((d) => { DEL.m2[d.id] = mk('path', { d: d.path, class: 'dist' }, gd); const c = centroid(d), off = offs[d.id] || [0, 0]; const t = mk('text', { x: c[0] + off[0], y: c[1] + off[1], class: 'dlab' }, gd); t.textContent = d.name.split(/\s*-\s*/)[0]; });
  svg.addEventListener('click', (e) => { const p = e.target.closest('.dfill'); if (p) select({ t: 'd', id: p.dataset.d }); });
}
function addWater(svg) { if (CI.water) mk('path', { d: CI.water, class: 'ciu-water', 'fill-rule': 'evenodd' }, svg); }
function renderBarrios() {
  const g = $('g-barrios'); if (g) g.style.display = st.barrios ? '' : 'none';
  const b = document.querySelector('#chips .chip[data-l="barrios"]'); if (b) b.setAttribute('aria-pressed', !!st.barrios);
}
function hover(e, box, key) {
  key = key || st.key;
  const p = e.target.closest('.sec'), tip = $('tip');
  if (!p) { tip.hidden = true; return; }
  const s = SEC.find((x) => x.c === p.dataset.c), r = box.getBoundingClientRect();
  tip.innerHTML = `<b>Sección ${esc(s.c)} · ${esc(DIST[dOf(s)].name)}</b><span>${esc(SHORT[key])}: ${esc(fv(key, sval(s, key)))}</span>${barrioOf(s) ? `<span>Barrio: ${esc(barrioOf(s))}</span>` : ''}`;
  tip.hidden = false; tip.style.left = Math.min(e.clientX - r.left + 14, r.width - 230) + 'px'; tip.style.top = (e.clientY - r.top + 14) + 'px';
  if (tip.parentNode !== box) box.appendChild(tip);
}

function breaks(k) {
  let a = SEC.map((s) => sval(s, k)).filter(isNum).sort((x, y) => x - y);
  if (k === 'tourist') { a = a.filter((v) => v > 0); return [0, 0.25, 0.5, 0.75].map((q, i) => (i ? a[Math.floor(q * a.length)] : 0)); } // clase 0 = sin viviendas; el resto, cuartiles de las secciones con alguna
  const n = a.length;
  return [0.2, 0.4, 0.6, 0.8].map((q) => a[Math.floor(q * n)]);
}
const bucket = (v, b, k) => { if (k === 'tourist') { if (v <= 0) return 0; let i = 1; while (i < 4 && v >= b[i]) i++; return i; } let i = 0; while (i < 4 && v >= b[i]) i++; return i; };
function paint(tag, k, pal) {
  const b = breaks(k);
  SEC.forEach((s) => {
    const v = sval(s, k), el = SECEL[tag][s.c], t = TUR[s.i];
    el.setAttribute('fill', isNum(v) ? pal[bucket(v, b, k)] : NODATA);
    el.setAttribute('fill-opacity', (k === 'tourist' && t && (t[0] || 0) < 40 && isNum(v) && v > 0) ? 0.4 : 1);
    el.classList.toggle('sel', !!st.sel && st.sel.t === 's' && st.sel.id === s.c);
  });
  return b;
}
function legendHTML(b, k, pal) {
  const sw = (i, l) => `<span><i style="background:${pal[i]}"></i>${l}</span>`, nd = `<span><i style="background:${NODATA}"></i>sin dato</span>`;
  if (k === 'tourist') { const t = (v) => N1.format(v); return ['sin viviendas turísticas', `hasta ${t(b[1])} %`, `${t(b[1])} a ${t(b[2])} %`, `${t(b[2])} a ${t(b[3])} %`, `${t(b[3])} % o más`].map((l, i) => sw(i, l)).join('') + nd; }
  const f = (v) => bare(k, v);
  return [`menos de ${f(b[0])}`, `${f(b[0])} a ${f(b[1])}`, `${f(b[1])} a ${f(b[2])}`, `${f(b[2])} a ${f(b[3])}`, `${f(b[3])} o más`].map((l, i) => sw(i, l)).join('') + nd;
}

function select(sel) {
  if (sel && st.sel && sel.t === st.sel.t && sel.id === st.sel.id) sel = null;
  st.sel = sel; renderAll(); setHash();
}
function renderAll() { renderBarrios(); renderMap1(); renderDistricts(); renderMobility(); renderTourism(); }
function markDistricts() {
  const d = dsel();
  ['m1', 'm2', 'm3'].forEach((t) => Object.keys(DEL[t]).forEach((id) => DEL[t][id].classList.toggle('on', (id[0] === 'f' ? id.slice(1) : id) === d)));
}

function renderMap1() {
  const k = st.key, pal = k === 'tourist' ? AMB : TEAL;
  document.querySelectorAll('#chips .chip[data-k]').forEach((c) => c.setAttribute('aria-pressed', c.dataset.k === k));
  const b = paint('m1', k, pal); $('legend1').innerHTML = legendHTML(b, k, pal);
  const n = N0.format(SEC.length);
  $('src-mapa').textContent = 'Fuente: ' + (k === 'tourist' ? srcOf('ine_viv_turisticas').source + ', ' + periodText(CI.meta.dates.tourist) + ' (' + licShort('ine_viv_turisticas') + ')' : S.keys[KEYIDX[k]].source) + '. Colores por quintiles de las ' + n + ' secciones' + (k === 'tourist' ? ' (cuartiles de las que tienen alguna vivienda turística).' : '.') + ' Licencias en Fuentes.';
  $('map1').firstChild.setAttribute('aria-label', 'Mapa de ' + NAME + ' por secciones censales: ' + SHORT[k]);
  markDistricts(); renderCard();
}
function rankOf(k, id) { const a = Object.values(DIST).filter((d) => isNum(d['v_' + k])).sort((x, y) => y['v_' + k] - x['v_' + k]); return [a.findIndex((d) => d.id === id) + 1, a.length]; }
const cityNote = (k) => (k === 'tourist' ? 'Ciudad: ' + fv(k, CITY[k]) + ' (secciones con viviendas turísticas).' : 'Ciudad: ' + fv(k, CITY[k]) + '.');
function renderCard() {
  const k = st.key, el = $('card'), sel = st.sel, cityV = CITY[k];
  if (!sel) {
    const a = Object.values(DIST).filter((d) => isNum(d['v_' + k])).sort((x, y) => y['v_' + k] - x['v_' + k]);
    el.innerHTML = `<p class="eyebrow">Ciudad</p><div class="name">${esc(NAME)}</div><p class="meta">Pulsa una sección del mapa o un distrito de la tabla.</p>
      <div class="m-lab">${esc(SHORT[k])}</div><div class="m-val">${esc(fv(k, cityV))}</div>
      <p class="m-sent">${a.length ? `Más alto: <b>${esc(a[0].name)}</b> (${esc(fv(k, a[0]['v_' + k]))}). Más bajo: <b>${esc(a[a.length - 1].name)}</b> (${esc(fv(k, a[a.length - 1]['v_' + k]))}).` : ''}${k === 'tourist' ? ' Valores sobre las secciones con viviendas turísticas.' : ''}</p>
      <h3>Distritos</h3><div class="bars">${barsHTML(k)}</div>`;
    return;
  }
  if (sel.t === 'd') {
    const d = DIST[sel.id], v = d['v_' + k], [r, n] = rankOf(k, d.id);
    el.innerHTML = `<p class="eyebrow">Distrito ${esc(d.id)}</p><div class="name">${esc(d.name)}</div><p class="meta">${N0.format(d.pop)} habitantes · ${d.nsec} secciones</p>
      <div class="m-lab">${esc(SHORT[k])}</div><div class="m-val">${esc(fv(k, v))}</div><p class="m-sent">${isNum(v) ? `Puesto ${r} de ${n} distritos. ${esc(cityNote(k))}` : ''}</p>
      <h3>Todos los indicadores</h3><ul class="kv">${ORDER.map((x) => `<li><span>${esc(SHORT[x])}</span><b>${esc(fv(x, d['v_' + x]))}</b></li>`).join('')}<li><span>Carril bici</span><b>${N1.format(d.km)} km</b></li><li><span>Aros de aparcabicis</span><b>${N0.format(d.hoops)}</b></li>${rentLis(d)}</ul>${rentNote(d)}
      <button class="xbtn" type="button" id="clr">Quitar selección</button>`;
  } else {
    const s = SEC.find((x) => x.c === sel.id), d = DIST[dOf(s)], v = sval(s, k);
    el.innerHTML = `<p class="eyebrow">Sección censal</p><div class="name">${esc(s.c)}</div><p class="meta">${esc(d.name)} · ${N0.format(s.pop)} habitantes</p>
      <div class="m-lab">${esc(SHORT[k])}</div><div class="m-val">${esc(fv(k, v))}</div><p class="m-sent">${isNum(v) ? `Distrito: ${esc(fv(k, d['v_' + k]))}. ${esc(cityNote(k))}` : 'El INE no da este valor para la sección.'}</p>
      <h3>Todos los indicadores</h3><ul class="kv">${ORDER.map((x) => `<li><span>${esc(SHORT[x])}</span><b>${esc(fv(x, sval(s, x)))}</b></li>`).join('')}</ul>${barrioLine(s)}
      <button class="xbtn" type="button" id="clr">Quitar selección</button>`;
  }
  const c = $('clr'); if (c) c.onclick = () => select(null);
}
const rentLis = (d) => (d.rent ? `<li><span>Alquiler desde 2015 (en ${esc(d.rent.year)}: ${esc(SGN(d.rent.annual))})</span><b>${esc(SGN(d.rent.rise))}</b></li>` : ''); // one line: the card must fit 76vh on a laptop
const rentNote = (d) => (d.rent ? `<p class="ciu-note">${esc(CI.meta.rent_note || '')}</p>` : '');
const barrioLine = (s) => (barrioOf(s) ? `<p class="ciu-bline"><b>Barrio:</b> ${esc(barrioOf(s))}<small>Es el barrio donde cae el centro de la sección. Los barrios no son una unidad de datos: no se agrega ningún indicador por barrio.</small></p>` : '');
function barsHTML(k) {
  const a = Object.values(DIST).filter((d) => isNum(d['v_' + k])).sort((x, y) => y['v_' + k] - x['v_' + k]), mx = a[0] ? a[0]['v_' + k] : 1;
  return a.map((d) => `<div class="br"><span>${esc(d.name)}</span><div class="track${k === 'tourist' ? ' am' : ''}"><i style="width:${(d['v_' + k] / mx * 100).toFixed(1)}%"></i></div><b>${esc(bare(k, d['v_' + k]))}</b></div>`).join('');
}

/* ---------- distritos ---------- */
function renderDistricts() {
  const k = st.key, a = Object.values(DIST).filter((d) => isNum(d['v_' + k])).sort((x, y) => y['v_' + k] - x['v_' + k]), mx = a[0]['v_' + k], cv = CITY[k], cur = dsel();
  $('cap-dist').textContent = SHORT[k] + ': valor de cada distrito (' + (k === 'tourist' ? 'viviendas turísticas entre viviendas totales de sus secciones con viviendas turísticas' : 'media ponderada por habitantes de sus secciones') + '). La marca es el valor de la ciudad. Pulsa una fila para verla en los mapas.';
  $('src-dist').textContent = 'Cálculo propio sobre ' + (k === 'tourist' ? srcOf('ine_viv_turisticas').source + ', ' + periodText(CI.meta.dates.tourist) : S.keys[KEYIDX[k]].source) + ', y carril bici y aparcabicis de ' + srcOf('ide_sevilla_carril_bici').source + '. Licencias en Fuentes.';
  const head = `<thead><tr><th scope="col" class="rk"><span class="sr">Puesto</span></th><th scope="col">Distrito</th><th scope="col" class="vcol">${esc(SHORT[k])}</th><th scope="col" class="num">Habitantes</th><th scope="col" class="num">Carril bici</th><th scope="col" class="num">Aros de aparcabicis</th></tr></thead>`;
  const body = a.map((d, i) => `<tr data-d="${d.id}" class="${cur === d.id ? 'on' : ''}"><td class="rk">${i + 1}</td><th scope="row"><button class="dbtn" type="button" data-d="${d.id}" aria-pressed="${cur === d.id}">${esc(d.name)}</button></th><td class="vcol"><span class="vv"><span class="track${k === 'tourist' ? ' am' : ''}"><i style="width:${(d['v_' + k] / mx * 100).toFixed(1)}%"></i><u style="left:${Math.min(99, cv / mx * 100).toFixed(1)}%"></u></span><b>${esc(fv(k, d['v_' + k]))}</b></span></td><td class="num">${N0.format(d.pop)}</td><td class="num">${N1.format(d.km)} km</td><td class="num">${N0.format(d.hoops)}</td></tr>`).join('');
  $('dtable').innerHTML = `<table><caption class="sr">Distritos de ${esc(NAME)} ordenados por ${esc(SHORT[k])}</caption>${head}<tbody>${body}</tbody></table>`;
  $('dtable').onclick = (e) => { const r = e.target.closest('tr[data-d]'); if (r) select({ t: 'd', id: r.dataset.d }); };
}

/* ---------- movilidad ---------- */
function renderMobility() {
  $('chips-bici').querySelectorAll('.chip').forEach((c) => c.setAttribute('aria-pressed', !!st[c.dataset.l]));
  $('g-lane').style.display = st.lane ? '' : 'none'; $('g-park').style.display = st.park ? '' : 'none';
  $('legend2').innerHTML = '<span><i class="ln"></i>carril bici</span><span><i class="dt"></i>aparcabicis (tamaño = aros)</span>';
  markDistricts();
  const d = dsel(), a = Object.values(DIST).sort((x, y) => y.km - x.km), mx = a[0].km, c = CI.city;
  const per = (x) => x.km / x.pop * 1e4;
  $('card-bici').innerHTML = `<p class="eyebrow">Kilómetros de carril por distrito</p><div class="bars">${a.map((x) => `<div class="br${d === x.id ? ' on' : ''}"><span>${esc(x.name)}</span><div class="track"><i style="width:${(x.km / mx * 100).toFixed(1)}%"></i></div><b>${N1.format(x.km)}</b></div>`).join('')}</div>
    <h3>${d ? esc(DIST[d].name) : 'Ciudad'}</h3><ul class="kv">${d ? `<li><span>Carril bici del distrito</span><b>${N1.format(DIST[d].km)} km</b></li><li><span>Por 10.000 habitantes</span><b>${N1.format(per(DIST[d]))} km</b></li><li><span>Puntos de aparcabicis del distrito</span><b>${N0.format(DIST[d].stands)}</b></li><li><span>Aros del distrito</span><b>${N0.format(DIST[d].hoops)}</b></li>` : `<li><span>Carril bici de toda la ciudad</span><b>${N1.format(c.lane_km)} km</b></li><li><span>Puntos de aparcabicis de toda la ciudad</span><b>${N0.format(c.stands)}</b></li><li><span>Pulsa un distrito del mapa</span><b></b></li>`}</ul>`;
  $('note-bici').textContent = `Los totales de la ciudad cuentan toda la red: ${N1.format(c.lane_km)} km de carril y ${N0.format(c.stands)} puntos de aparcabicis. Los datos por distrito solo cuentan lo que cae dentro de los ${Object.keys(DIST).length} distritos: ${N1.format(c.lane_km_districts)} km de carril (${N1.format(c.lane_km_outside)} km quedan fuera) y ${N0.format(c.stands_districts)} puntos de aparcabicis (${N0.format(c.stands_outside)} fuera). Los kilómetros se miden sobre el eje de la vía, en los tramos en servicio. La capa de aparcabicis se editó por última vez en ${dateText(CI.meta.dates.parking)} y la ficha dice que se actualiza cada año: puede faltar lo instalado después. La capa de carril bici, en ${dateText(CI.meta.dates.lanes)}.`;
}

/* ---------- vivienda turística ---------- */
function renderTourism() {
  const b = paint('m3', 'tourist', AMB); $('legend3').innerHTML = legendHTML(b, 'tourist', AMB);
  const rows = SEC.map((s) => ({ s, t: TUR[s.i] })).filter((r) => r.t && isNum(r.t[2])).sort((x, y) => y.t[2] - x.t[2]).slice(0, 10);
  $('card-tur').innerHTML = `<p class="eyebrow">Las 10 secciones con más peso</p><ul class="toplist">${rows.map((r, i) => `<li><button class="tb" type="button" data-c="${r.s.c}"><span class="rk">${i + 1}</span><span>${esc(secLabel(r.s))}<small>${esc(r.s.c)}</small><small>${esc(DIST[dOf(r.s)].name)} · ${N0.format(r.t[0])} viviendas · ${N0.format(r.t[1])} plazas</small></span><b>${N1.format(r.t[2])} %</b></button></li>`).join('')}</ul>`;
  $('card-tur').onclick = (e) => { const x = e.target.closest('.tb'); if (x) select({ t: 's', id: x.dataset.c }); };
  const c = CI.city;
  $('note-tur').textContent = `El INE da, por sección, las viviendas turísticas y el porcentaje que suponen sobre todas las viviendas de la sección. El total de viviendas se deduce de ese porcentaje, así que solo se conoce en las ${N0.format(c.tourist.sections_used)} secciones con viviendas turísticas: el peso de la ciudad y de cada distrito es viviendas turísticas entre viviendas totales de esas secciones, no una media de porcentajes, y es un máximo respecto a todo el municipio. Las secciones con menos de 40 viviendas turísticas se ven más claras, porque un porcentaje alto sobre pocas viviendas pesa poco. Las secciones sin viviendas turísticas valen 0; las protegidas por secreto estadístico o ausentes de la tabla quedan en gris. El INE usa las secciones del censo de 2021 y aquí se cruzan por código con las de 2026: ${N0.format(c.tourist_sections_with_row)} de ${N0.format(SEC.length)} secciones cruzan, ${N0.format(c.tourist_sections_with_pct)} con porcentaje.`;
}

// ---- Líneas de autobús (data/ciudad/<code>-bus.json; only cities whose index entry has `bus`)
const hmDate = (d) => { const m = /^(\d{4})(\d{2})(\d{2})$/.exec(d || ''); return m ? m[3] + '-' + m[2] + '-' + m[1] : 'fecha no indicada'; };
function buildBus() {
  if (!BUS || !BUS.lines.length) { const e = $('eb-tur'); if (e) e.innerHTML = '4 &middot; Vivienda turística'; return; }
  const M = BUS.meta, colour = Object.fromEntries(BUS.families.map((f) => [f.id, f.colour]));
  $('autobus').hidden = false; $('tnav-bus').hidden = false;
  const sb = $('src-bus'), pw = document.createElement('a');
  sb.textContent = 'Fuente: Ministerio de Transportes y Movilidad Sostenible (' + M.source + '), datos explotados, ' + M.license + '; datos del ' + hmDate(M.feed_start) + ' al ' + hmDate(M.feed_end) + '. ';
  pw.href = M.powered_url; pw.rel = 'noopener'; pw.textContent = M.powered; sb.append(pw); /* the LDA licence asks for this credit with a link */
  $('note-bus').textContent = M.note;
  const svg = baseSvg($('map4')); viewBtn($('map4').parentNode, 'm4', svg); svg.setAttribute('aria-label', 'Recorrido de una línea de autobús de ' + NAME);
  mk('path', { d: S.outline, class: 'land' }, svg);
  addWater(svg);
  const gd = mk('g', {}, svg);
  Object.values(DIST).forEach((d) => mk('path', { d: d.path, class: 'dist' }, gd));
  const path = (ids) => 'M' + ids.map((i) => BUS.stops[i][1] + ' ' + BUS.stops[i][2]).join('L');
  const gAll = mk('g', { 'pointer-events': 'none' }, svg);
  BUS.lines.forEach((l) => l.dirs.forEach((d) => d.length > 1 && mk('path', { d: path(d), fill: 'none', stroke: '#8a9693', 'stroke-opacity': 0.4, 'stroke-width': 0.014, 'stroke-linejoin': 'round' }, gAll)));
  const gSel = mk('g', { 'pointer-events': 'none' }, svg);
  $('bus-list').innerHTML = BUS.families.map((f) => { const ls = BUS.lines.filter((l) => l.family === f.id); return ls.length ? `<h3>${esc(f.name)}</h3>` + ls.map((l) => `<button type="button" class="bl-i" role="option" aria-selected="false" data-id="${esc(l.id)}"><span class="badge" style="background:${colour[l.family]}">${esc(l.short)}</span><span class="nm">${esc(l.long)}</span><span class="dp">${l.wk ? N0.format(l.wk) + ' salidas' : 'fin de semana'}</span></button>`).join('') : ''; }).join('');
  function pick(id) {
    const l = BUS.lines.find((x) => x.id === id), c = colour[l.family], ids = [...new Set(l.dirs.flat())];
    document.querySelectorAll('#bus-list .bl-i').forEach((b) => { const on = b.dataset.id === id; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
    gSel.innerHTML = '';
    l.dirs.forEach((d) => d.length > 1 && mk('path', { d: path(d), fill: 'none', stroke: '#fff', 'stroke-width': 0.09, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, gSel));
    l.dirs.forEach((d) => d.length > 1 && mk('path', { d: path(d), fill: 'none', stroke: c, 'stroke-width': 0.055, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, gSel));
    ids.forEach((i) => { const p = BUS.stops[i]; const e = mk('circle', { cx: p[1], cy: p[2], r: 0.045, fill: '#fff', stroke: c, 'stroke-width': 0.025, 'pointer-events': 'all' }, gSel); mk('title', {}, e).textContent = p[0]; });
    $('legend4').innerHTML = `<span><i class="bl" style="background:${c};height:5px"></i>línea ${esc(l.short)}</span><span><i class="sw" style="background:#fff;box-shadow:0 0 0 2px ${c}"></i>parada</span><span><i class="bl" style="background:#8a9693;opacity:.6"></i>resto de líneas</span>`;
    $('card-bus').innerHTML = `<div class="head"><span class="badge" style="background:${c};font-size:18px;padding:8px 10px">${esc(l.short)}</span><div class="t">${esc(l.long)}</div></div>
      <div class="kk"><div><span>Primer autobús (lunes a jueves)</span><b>${esc(l.first || '-')}</b></div><div><span>Último autobús (lunes a jueves)</span><b>${esc(l.last || '-')}</b></div><div><span>Salidas de lunes a jueves</span><b>${N0.format(l.wk)}</b></div><div><span>Salidas en viernes</span><b>${N0.format(l.fri ?? 0)}</b></div><div><span>Salidas en sábado</span><b>${N0.format(l.sat)}</b></div><div><span>Salidas en domingo o festivo</span><b>${N0.format(l.sun)}</b></div><div><span>Paradas</span><b>${N0.format(ids.length)}</b></div></div>
      <p class="bus-note">Salidas de los dos sentidos. Primer y último autobús: hora de salida de la cabecera de lunes a jueves. Pasa el ratón por una parada para ver su nombre.</p>`;
  }
  $('bus-list').addEventListener('click', (e) => { const b = e.target.closest('.bl-i'); if (b) pick(b.dataset.id); });
  const top = BUS.lines.reduce((a, l) => (l.wk > a.wk ? l : a), BUS.lines[0]); // the line with most weekday trips
  pick(top.id);
  // #report is still hidden here (init shows it after the builders): scroll the list to the chosen line once it has a layout box
  requestAnimationFrame(() => { const lst = $('bus-list'), on = lst.querySelector('.bl-i.on'); if (on) lst.scrollTop = Math.max(0, lst.scrollTop + on.getBoundingClientRect().top - lst.getBoundingClientRect().top - 120); });
}
function credits() {
  const rows = CI.meta.sources.map((x) => `<li><b>${esc(x.data.charAt(0).toUpperCase() + x.data.slice(1))}.</b> ${esc(x.source)}. ${esc(x.license)}${x.id === 'ine_viv_turisticas' ? ' Edición: ' + esc(periodText(CI.meta.dates.tourist)) + '.' : ''}</li>`);
  rows.splice(1, 0, `<li><b>Renta, edad, mayores, hogar y pobreza.</b> INE, Atlas de distribución de renta de los hogares ${esc(S.meta.adrh_year)}. Fuente: INE. <b>Población y extranjeros.</b> INE, Censo anual de población ${esc(S.meta.census_year)}. Fuente: INE.</li>`);
  if (BUS) rows.push(`<li><b>Líneas de autobús.</b> ${esc(BUS.meta.source)}. Datos explotados. <a href="${esc(BUS.meta.license_url)}" rel="noopener">${esc(BUS.meta.license)}</a>. Datos del ${hmDate(BUS.meta.feed_start)} al ${hmDate(BUS.meta.feed_end)}. <a href="${esc(BUS.meta.dataset_url)}" rel="noopener">Conjunto de datos en el NAP</a>. <a href="${esc(BUS.meta.powered_url)}" rel="noopener">${esc(BUS.meta.powered)}</a>.</li>`);
  $('credits').innerHTML = rows.join('');
  $('foot-note').textContent = S.meta.note;
}

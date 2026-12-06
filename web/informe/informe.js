// Informe de España: front page as a report (hero, canvas map, comunidades table, extra views, sources).
// Data: data/simple.json (the map: municipalities, shapes) and data/informe.json (aggregates). Both carry the data version of the page
// (informe.js?v=N&d=D -> data/x.json?v=D), the same D the map page uses, so the browser cache is shared.
// State stays in memory: this page never writes key=value pairs to location.hash (the redirect in index.html would send them to the map).
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const mkNF = (d) => new Intl.NumberFormat('es-ES', { maximumFractionDigits: d, minimumFractionDigits: d, useGrouping: 'always' });
const N0 = mkNF(0), N1 = mkNF(1), N2 = mkNF(2);
const isNum = (v) => typeof v === 'number' && isFinite(v);

// Party colours: a copy of EL_GC, the constant of the map page script (the map page keeps the original; moving it to the shared facts module was not worth touching the map page cache versions).
const EL_GC = { psoe: '#D7263D', pp: '#1F6FB5', vox: '#5CA83A', sumar: '#C4467F', erc: '#F2A900', junts: '#14867F', bildu: '#8DAA00', pnv: '#0B7A3E', bng: '#6FA8DC', cc: '#E8C500', nc: '#D9A441', gbai: '#3F8F6F', upn: '#4B5FB3', par: '#7A8B2E', cup: '#E5B800', otros: '#B8B8B8' };
const elGC = (id) => EL_GC[id] || '#8C8C8C';

const SHORT = { income: 'Renta', age_mean: 'Edad', growth: 'Crecimiento', density: 'Densidad', tourist: 'Viviendas turísticas', foreign: 'Extranjeros', unemployment: 'Paro registrado', poverty: 'Pobreza', elderly: 'Mayores de 65', higher_education: 'Estudios superiores', gini: 'Desigualdad (Gini)', household: 'Tamaño del hogar', non_primary: 'Viviendas no principales', born_abroad: 'Nacidos fuera', immigration: 'Llegadas del extranjero', crime_rate: 'Infracciones penales', turnout_2023: 'Participación 2023', rent_change: 'Subida del alquiler', single_households: 'Hogares de una persona', under18: 'Menores de 18', interior_balance: 'Saldo migratorio', census_unemployment: 'Paro del Censo', pensions_income: 'Renta de pensiones', companies: 'Empresas', mayor_pay: 'Sueldo del alcalde' };
const MAIN = ['income', 'age_mean', 'growth', 'density', 'tourist', 'foreign'];
const AMBER = ['tourist', 'unemployment', 'poverty', 'gini'];
// Map colours come from the theme (shell/shell.css: dark by default, light on request): read from the CSS variables now and on every theme change.
const cssVar = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
let TEAL, AMB, NODATA; const TH = {};
function readTheme() {
  TEAL = [1, 2, 3, 4, 5].map((n, i) => cssVar('--seq-' + n, ['#e6f2ef', '#b7dcd5', '#7fbfb5', '#3f958a', '#0b4f49'][i]));
  AMB = [1, 2, 3, 4, 5].map((n, i) => cssVar('--a' + n, ['#fbf0dd', '#f3d29c', '#e8a85a', '#cc7a22', '#8a4a0b'][i]));
  NODATA = cssVar('--nodata', '#d6d2c8');
  Object.assign(TH, { inset: cssVar('--inset', '#aeb8b4'), label: cssVar('--muted', '#6b7773'), ink: cssVar('--ink', '#16211f'), edge: cssVar('--edge', 'rgba(255,255,255,.8)'), edge2: cssVar('--edge-2', 'rgba(255,255,255,.55)') });
}
readTheme();
const FONT13 = '600 13px Geist,"Segoe UI",system-ui,sans-serif';
const KPI_SUB = { population: 'Censo anual, 2026', municipalities: '17 comunidades, Ceuta y Melilla', income: 'neta por persona, 2024', age_mean: 'Atlas de renta, 2024', elderly: 'de la población, 2024', unemployment: 'de 15 a 64 años, octubre de 2026' };
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const dateEs = (s) => { const a = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ''); return a ? `${+a[3]} de ${MESES[+a[2] - 1]} de ${a[1]}` : String(s || ''); };

let S, I; // simple.json, informe.json
let ROWS = [], COL = {}, IND = {}, NAT = {}, BRK = {}, CC = {}, CCN = {};
const PATHS = [];
const st = { key: 'income', sel: null, cc: null };
const val = (r, k) => r[COL[k]];
const fmt = (k, v) => {
  if (!isNum(v)) return 'sin dato';
  const ind = IND[k];
  if (k === 'density') return N0.format(v) + ' hab./km²';
  if (k === 'household') return N2.format(v) + ' personas';
  if (ind.format === 'eur') return N0.format(v) + ' €';
  if (ind.format === 'years') return N1.format(v) + ' años';
  if (ind.format === 'pct') return N1.format(v) + ' %';
  if (ind.format === 'int') return N0.format(v);
  return N1.format(v) + (/^por 1\.000/.test(ind.unit || '') ? ' ' + ind.unit : '');
};
const isPartial = (k) => { const c = COL[k]; let a = 0, all = 0; for (const r of ROWS) { const p = r[COL.population] || 0; all += p; if (isNum(r[c])) a += p; } return all > 0 && a / all < 0.9; };
const natWord = (k) => (IND[k] && IND[k].aggregate === 'median' ? 'mediana de los municipios con dato' : isPartial(k) ? `media de los ${N0.format(ROWS.reduce((n, r) => n + (isNum(r[COL[k]]) ? 1 : 0), 0))} municipios con dato` : 'media de España');
const short = (k) => SHORT[k] || IND[k].label;

// informe.json (6 kB) paints the KPIs, the views and the credits as soon as it arrives; simple.json (1 MB) fills in the map, chips, comunidades table and card later.
// The two failures are separate: no informe.json = the old message; no simple.json = the report stays and the map box says so.
const pI = getJSON('../data/informe.json'), pS = getJSON('../data/simple.json');
pS.catch(() => {}); // handled below, once informe.json is in
pI.then((i) => { I = i; initReport(); })
  .then(() => pS.then((s) => { try { initMap(s); } catch (e) { mapFail(e); throw e; } }, mapFail))
  .catch((e) => { if (!I) $('loading').textContent = 'No se han podido cargar los datos (' + e.message + ').'; else console.error(e); });

function initReport() {
  $('loading').hidden = true; $('report').hidden = false;
  I.comunidades.forEach((c) => (CCN[c.code] = c.name));
  kpis(); views(); credits();
}
function mapFail(e) {
  const m = $('map-loading'); if (m) { m.textContent = 'No se ha podido cargar el mapa (' + e.message + ').'; m.hidden = false; }
  $('map1').hidden = true; S = null;
  $('mapa').dataset.fail = ''; // chips, legend and card stay hidden (see informe.css)
}

function initMap(s) {
  S = s;
  S.munis.cols.forEach((c, n) => (COL[c] = n));
  S.indicators.forEach((i) => (IND[i.key] = i));
  ROWS = S.munis.rows;
  S.indicators.forEach((i) => {
    const k = i.key;
    NAT[k] = S.nation[k] ? S.nation[k].value : null;
    const a = ROWS.map((r) => val(r, k)).filter(isNum).sort((x, y) => x - y);
    BRK[k] = [0.2, 0.4, 0.6, 0.8].map((q) => a[Math.floor(q * (a.length - 1))]);
  });
  ROWS.forEach((r) => { const c = val(r, 'ccaa'); CC[c] = (CC[c] || 0) + 1; });
  ROWS.forEach((r) => PATHS.push(S.shapes.munis[r[0]] ? new Path2D(S.shapes.munis[r[0]]) : null));
  delete $('mapa').dataset.wait; $('map-loading').hidden = true; $('map1').hidden = false; $('comunidades').hidden = false;
  document.querySelectorAll('a[href="#comunidades"]').forEach((a) => (a.hidden = false));
  chips(); mapInit(); setKey(st.key); credits();
}

const quint = (k, v) => { if (!isNum(v)) return 5; const b = BRK[k]; return v <= b[0] ? 0 : v <= b[1] ? 1 : v <= b[2] ? 2 : v <= b[3] ? 3 : 4; };
const pal = (k) => (AMBER.includes(k) ? AMB : TEAL);

function kpis() {
  $('eyebrow').textContent = `Informe de España · ${N0.format(I.kpis.find((k) => k.key === 'municipalities').value)} municipios`;
  const f = (k) => (k.key === 'population' ? N1.format(k.value / 1e6) + ' M' : k.key === 'municipalities' ? N0.format(k.value) : k.unit === '€' ? N0.format(k.value) + ' €' : k.unit === 'años' ? N1.format(k.value) + ' años' : k.unit.startsWith('%') ? N1.format(k.value) + ' %' : N1.format(k.value));
  $('kpis').innerHTML = I.kpis.map((k) => `<li><span class="k-l">${esc(k.key === 'unemployment' ? 'Paro registrado (SEPE, no la tasa de la EPA)' : k.label)}</span><span class="k-v">${esc(f(k))}</span><span class="k-s">${esc(KPI_SUB[k.key] || k.unit)}</span></li>`).join('');
}

function chips() {
  const el = $('chips'), more = S.indicators.filter((i) => !MAIN.includes(i.key));
  el.innerHTML = MAIN.map((k) => `<button class="chip" type="button" data-k="${k}" aria-pressed="false">${esc(short(k))}</button>`).join('')
    + `<select id="more" aria-label="Más datos"><option value="">Más datos</option>${more.map((i) => `<option value="${i.key}">${esc(short(i.key))}</option>`).join('')}</select>`;
  el.addEventListener('click', (e) => { const b = e.target.closest('.chip'); if (b) setKey(b.dataset.k); });
  $('more').addEventListener('change', (e) => { if (e.target.value) setKey(e.target.value); });
}
function syncChips() {
  document.querySelectorAll('#chips .chip').forEach((b) => b.setAttribute('aria-pressed', b.dataset.k === st.key));
  const m = $('more'); m.classList.toggle('on', !MAIN.includes(st.key)); m.value = MAIN.includes(st.key) ? '' : st.key;
}
const fullHref = () => 'mapa.html#i=' + st.key + (st.sel ? '&m=' + st.sel : '');
function setKey(k) {
  st.key = k; syncChips();
  $('src-mapa').textContent = IND[k].source + '; límites municipales de GISCO, © EuroGeographics (uso no comercial).';
  $('full').href = fullHref();
  draw(); legend(); card(); ccaaTable();
}

// ---- canvas map ----
const cv = () => $('cv');
const G = { W: 1000, H: 919, s: 1, ox: 0, oy: 0, w: 0, h: 0, dpr: 1, pick: null, pc: null, ids: null };
// Ceuta and Melilla are a few box units wide: each one is drawn again, enlarged, in its own framed inset (like Canarias) in the sea
// south of the peninsula. Same scale for both, so their sizes stay comparable. The inset is a second drawing of the same municipality:
// hover, click and the comunidad highlight work on it too.
const INSETS = [{ code: '51001', name: 'Ceuta', box: [186, 806, 120, 96] }, { code: '52001', name: 'Melilla', box: [318, 806, 120, 96] }];
const INSET_K = 11;
function insetT(ins) { // translate/scale that puts the municipality's own bbox in the middle of its inset box
  if (!ins.bb) { const n = (S.shapes.munis[ins.code] || '').match(/-?\d+(?:\.\d+)?/g) || []; const xs = n.filter((_, j) => j % 2 === 0).map(Number), ys = n.filter((_, j) => j % 2 === 1).map(Number); ins.bb = xs.length ? [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] : null; }
  if (!ins.bb) return null;
  const [x0, y0, x1, y1] = ins.bb, [bx, by, bw, bh] = ins.box, cx = bx + bw / 2, cy = by + 10 + (bh - 10) / 2;
  return { k: INSET_K, tx: cx - ((x0 + x1) / 2) * INSET_K, ty: cy - ((y0 + y1) / 2) * INSET_K };
}
function drawInsets(ctx, fillOf, frames) { // frames: draw the dashed frame and the name (not on the picking canvas)
  INSETS.forEach((ins) => {
    const i = IDX[ins.code], p = PATHS[i], t = p && insetT(ins); if (!t) return;
    const [bx, by, bw, bh] = ins.box;
    if (frames) {
      ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = TH.inset; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.roundRect(bx, by, bw, bh, 8); ctx.stroke(); ctx.restore();
      ctx.fillStyle = TH.label; ctx.font = FONT13; ctx.fillText(ins.name, bx + 10, by + 18);
    }
    ctx.save(); ctx.translate(t.tx, t.ty); ctx.scale(t.k, t.k);
    const f = fillOf(i); if (f) { ctx.globalAlpha = f.alpha ?? 1; ctx.fillStyle = f.fill; ctx.fill(p); }
    if (frames) { ctx.globalAlpha = 1; ctx.lineWidth = (st.sel === ins.code ? 1.8 : 0.6) / (t.k * G.s); ctx.strokeStyle = st.sel === ins.code ? TH.ink : TH.edge; ctx.stroke(p); }
    ctx.restore();
  });
}
function layout() {
  const c = cv(), r = $('map1').getBoundingClientRect();
  G.W = S.shapes.w; G.H = S.shapes.h; G.w = Math.max(1, r.width); G.h = Math.max(1, r.height);
  G.dpr = Math.min(window.devicePixelRatio || 1, 2);
  c.width = Math.round(G.w * G.dpr); c.height = Math.round(G.h * G.dpr);
  G.s = Math.min(G.w / G.W, G.h / G.H); G.ox = (G.w - G.W * G.s) / 2; G.oy = (G.h - G.H * G.s) / 2;
  G.pick = null; // picking canvas is rebuilt lazily
}
function draw() {
  if (!G.w) layout();
  const c = cv(), ctx = c.getContext('2d'), k = st.key, P = pal(k);
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, c.width, c.height);
  ctx.setTransform(G.dpr * G.s, 0, 0, G.dpr * G.s, G.dpr * G.ox, G.dpr * G.oy);
  // Canarias inset frame (the shapes already come placed in this box)
  ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = TH.inset; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.roundRect(558, 712, 428, 200, 8); ctx.stroke(); ctx.restore();
  ctx.fillStyle = TH.label; ctx.font = FONT13; ctx.fillText('Canarias', 568, 730);
  ctx.lineWidth = 0.12; ctx.strokeStyle = TH.edge2;
  ROWS.forEach((r, i) => {
    const p = PATHS[i]; if (!p) return;
    const v = val(r, k);
    ctx.globalAlpha = st.cc && val(r, 'ccaa') !== st.cc ? 0.18 : 1;
    ctx.fillStyle = isNum(v) ? P[quint(k, v)] : NODATA;
    ctx.fill(p); ctx.stroke(p);
  });
  ctx.globalAlpha = 1;
  drawInsets(ctx, (i) => { const v = val(ROWS[i], k); return { fill: isNum(v) ? P[quint(k, v)] : NODATA, alpha: st.cc && val(ROWS[i], 'ccaa') !== st.cc ? 0.18 : 1 }; }, true);
  ctx.globalAlpha = 1;
  if (st.sel != null) { const p = PATHS[IDX[st.sel]]; if (p) { ctx.strokeStyle = TH.ink; ctx.lineWidth = 1.8 / G.s; ctx.stroke(p); } }
}
const IDX = {};
function legend() {
  const k = st.key, P = pal(k), b = BRK[k];
  $('legend1').innerHTML = `<span><b>${esc(short(k))}</b></span>` + [0, 4].map((i) => `<span><i style="background:${P[i]}"></i>${i ? 'más alto' : 'más bajo'}</span>`).join('') + `<span><i style="background:${NODATA}"></i>sin dato</span>`;
  $('legend1').title = [`hasta ${fmt(k, b[0])}`, `${fmt(k, b[0])} a ${fmt(k, b[1])}`, `${fmt(k, b[1])} a ${fmt(k, b[2])}`, `${fmt(k, b[2])} a ${fmt(k, b[3])}`, `más de ${fmt(k, b[3])}`].join(' · ');
}
// Picking: an offscreen canvas where each municipality is filled with its index+1 as an RGB colour; edge pixels (alpha < 255) are ignored and the 4 neighbours are tried.
function buildPick() {
  const c = document.createElement('canvas'); c.width = Math.round(G.w); c.height = Math.round(G.h);
  const ctx = c.getContext('2d', { willReadFrequently: true });
  ctx.imageSmoothingEnabled = false; ctx.setTransform(G.s, 0, 0, G.s, G.ox, G.oy);
  ROWS.forEach((r, i) => { const p = PATHS[i]; if (!p) return; const n = i + 1; ctx.fillStyle = `rgb(${n & 255},${(n >> 8) & 255},${n >> 16})`; ctx.fill(p); });
  drawInsets(ctx, (i) => { const n = i + 1; return { fill: `rgb(${n & 255},${(n >> 8) & 255},${n >> 16})` }; }, false);
  G.pc = ctx; G.pick = c;
}
function pickAt(x, y) { // x, y: CSS pixels inside the map area
  if (!S) return null;
  if (!G.pick) buildPick();
  for (const [dx, dy] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) {
    const px = Math.round(x + dx), py = Math.round(y + dy);
    if (px < 0 || py < 0 || px >= G.pick.width || py >= G.pick.height) continue;
    const d = G.pc.getImageData(px, py, 1, 1).data, n = d[0] | (d[1] << 8) | (d[2] << 16);
    if (!n || d[3] < 255) continue;
    const i = n - 1;
    if (i < ROWS.length && PATHS[i]) return ROWS[i][0]; // alpha 255 = pixel fully covered by one municipality (edges are antialiased, so they are skipped)
  }
  return null;
}
function mapInit() {
  ROWS.forEach((r, i) => (IDX[r[0]] = i));
  layout();
  const c = cv(), tip = $('tip'), box = $('mapbox');
  let raf = 0, tw = innerWidth;
  new ResizeObserver(() => { cancelAnimationFrame(raf); raf = requestAnimationFrame(() => { layout(); draw(); }); }).observe($('map1'));
  addEventListener('themechange', () => { readTheme(); draw(); legend(); }); // the theme button of the sidebar (shell/shell.js)
  const local = (e) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  c.addEventListener('mousemove', (e) => {
    const [x, y] = local(e), code = pickAt(x, y);
    if (!code) { tip.hidden = true; return; }
    const r = ROWS[IDX[code]], b = box.getBoundingClientRect();
    tip.innerHTML = `<b>${esc(r[1])}</b><span>${esc(short(st.key))}: ${esc(fmt(st.key, val(r, st.key)))}</span>`;
    tip.hidden = false; tip.style.left = Math.max(0, Math.min(e.clientX - b.left + 14, b.width - 220)) + 'px'; tip.style.top = e.clientY - b.top + 14 + 'px';
  });
  c.addEventListener('mouseleave', () => (tip.hidden = true));
  c.addEventListener('pointerdown', (e) => { if (e.pointerType !== 'mouse') tip.hidden = true; });
  c.addEventListener('click', () => { if (matchMedia('(hover: none)').matches) tip.hidden = true; });
  c.addEventListener('click', (e) => { const [x, y] = local(e); select(pickAt(x, y)); });
  void tw;
}

function select(code) {
  st.sel = code && st.sel !== code ? code : null;
  $('full').href = fullHref();
  draw(); card();
}
function card() {
  const k = st.key, el = $('card'), ind = IND[k];
  const sel = st.sel ? ROWS[IDX[st.sel]] : null;
  if (sel) {
    const v = val(sel, k), prov = S.provinces.find((p) => p.code === val(sel, 'province'));
    el.innerHTML = `<h3 class="name" style="font:700 26px/1.1 var(--head);margin:0 0 4px">${esc(sel[1])}</h3><p class="meta">${esc(prov ? prov.name : '')} &middot; ${esc(prov ? prov.ccaa_name : '')} &middot; ${N0.format(val(sel, 'population'))} habitantes</p>
      <p class="m-lab">${esc(ind.label)}</p><p class="m-val">${esc(fmt(k, v))}</p>
      <p class="m-sent">${isNum(v) ? `La ${esc(natWord(k))} es ${esc(String(fmt(k, NAT[k])).replace(/\.$/, ''))}.` : 'Este municipio no tiene dato en este indicador.'}</p>
      <h3>Datos del municipio</h3><ul class="kv">${['income', 'age_mean', 'growth', 'density', 'foreign', 'unemployment'].map((x) => `<li><span>${esc(short(x))}</span><b>${esc(fmt(x, val(sel, x)))}</b></li>`).join('')}</ul>
      <a class="lnk" href="mapa.html#m=${encodeURIComponent(sel[0])}&i=${k}">Abrir en el mapa completo</a>
      <a class="lnk alt" href="municipio.html#m=${encodeURIComponent(sel[0])}&i=${k}">Ficha del municipio</a>
      <a class="lnk alt" href="tarjeta.html#m=${encodeURIComponent(sel[0])}">Tarjeta para compartir</a>
      <a class="lnk alt" href="comparar.html#m=${encodeURIComponent(sel[0])}">Comparar con otro</a>
      <button class="xbtn" type="button" id="xs">Quitar selección</button>`;
    $('xs').onclick = () => select(null); return;
  }
  const big = ROWS.filter((r) => val(r, 'population') >= 20000 && isNum(val(r, k))).sort((x, y) => val(y, k) - val(x, k));
  const list = (rs, lab) => `<h3>${lab}</h3><ul class="toplist">${rs.map((r, i) => `<li data-m="${r[0]}"><span class="rk">${i + 1}</span><span>${esc(r[1])}<small>${esc((S.provinces.find((p) => p.code === val(r, 'province')) || {}).ccaa_name || '')}</small></span><b>${esc(fmt(k, val(r, k)))}</b></li>`).join('')}</ul>`;
  const q = BRK[k];
  // real shares, counted: with ties (2.291 municipios at 0 EUR of mayor pay) "the lowest 20 %" is not 20 %
  const vals = ROWS.map((r) => val(r, k)).filter(isNum);
  const shareOf = (f) => N0.format(Math.round(100 * vals.filter(f).length / vals.length));
  el.innerHTML = `<p class="tag">España</p><p class="m-lab">${esc(ind.label)}${/\d{4}/.test(ind.label) ? '' : ', ' + ind.year}</p><p class="m-val">${esc(fmt(k, NAT[k]))}</p>
    <p class="m-sent">El ${shareOf((v) => v <= q[0])} % de los municipios tiene ${esc(fmt(k, q[0]))} o menos y el ${shareOf((v) => v >= q[3])} % tiene ${esc(fmt(k, q[3]))} o más. Pulsa un municipio del mapa para ver sus datos.</p>
    ${list(big.slice(0, 5), 'Más alto (más de 20.000 hab.)')}${list(big.slice(-5).reverse(), 'Más bajo (más de 20.000 hab.)')}
    <p class="note" style="margin-top:12px">${esc(ind.source)}</p>`;
  el.querySelectorAll('li[data-m]').forEach((li) => (li.onclick = () => select(li.dataset.m)));
}

function ccaaTable() {
  const k = st.key, ind = IND[k], method = I.meta.methods[k], mtxt = I.meta.method_text[method] || '';
  $('src-ccaa').textContent = ind.source + '. Elaboración propia.';
  const box = $('dtable');
  const all = I.comunidades.map((c) => ({ ...c, v: c.values[k] })), rows = all.filter((c) => isNum(c.v)).sort((a, b) => b.v - a.v), nod = all.filter((c) => !isNum(c.v)); // a comunidad without data stays in the table as 'sin dato', at the end
  if (!rows.length) {
    $('cap-ccaa').textContent = `${ind.label}${ind.year && !/\d{4}/.test(ind.label) ? ', ' + ind.year : ''}. ${mtxt}`;
    box.innerHTML = `<p class="cc-note">Este indicador no se publica por comunidad autónoma, así que no hay tabla. España: ${esc(fmt(k, NAT[k]))}.</p>`;
    return;
  }
  $('cap-ccaa').textContent = `${ind.label}${ind.year && !/\d{4}/.test(ind.label) ? ', ' + ind.year : ''}. ${mtxt} La marca negra es la ${natWord(k)} (${fmt(k, NAT[k])}). Cambia el indicador con los botones del mapa.`;
  const max = Math.max(...rows.map((c) => c.v), NAT[k] || 0) * 1.05, min = Math.min(0, ...rows.map((c) => c.v));
  const span = max - min || 1, w = (v) => Math.max(1, ((v - min) / span) * 100);
  box.innerHTML = `<div class="dh"><span>#</span><span>Comunidad</span><span>${esc(short(k))}</span><span class="num">Habitantes</span><span class="num">Municipios</span></div>` + rows.concat(nod).map((c, i) => `<button type="button" class="dr" data-c="${c.code}" aria-pressed="${st.cc === c.code}"><span class="rk">${isNum(c.v) ? i + 1 : ''}</span><span class="nm">${esc(c.name)}</span><span class="vv"><span class="track${AMBER.includes(k) ? ' am' : ''}">${isNum(c.v) ? `<i style="width:${w(c.v)}%"></i>` : ''}${isNum(NAT[k]) ? `<u style="left:${w(NAT[k])}%"></u>` : ''}</span><b>${esc(fmt(k, c.v))}</b></span><span class="num">${N0.format(c.population)}</span><span class="num">${N0.format(c.municipalities)}</span></button>`).join('');
  box.querySelectorAll('.dr').forEach((b) => (b.onclick = () => { st.cc = st.cc === b.dataset.c ? null : b.dataset.c; draw(); ccaaTable(); if (st.cc) $('mapa').scrollIntoView({ behavior: 'smooth' }); }));
}

// ---- views ----
const yr = (y) => (y < 0 ? Math.abs(y) + ' a. C.' : String(y));
function views() {
  const E = I.congreso2023, T = I.terrorismo, H = I.servicios.hospitales, NU = I.servicios.nucleares, P = I.personajes, HI = I.historia, M = I.meta;
  const seats = E.groups.filter((g) => g.seats > 0), tot = E.total_seats;
  const y0 = T.first_year, y1 = T.last_year, ps = T.per_year.spain, mx = Math.max(...Object.values(ps));
  const sp = []; for (let y = y0; y <= y1; y++) sp.push([y, ps[y] || 0]);
  // terrorismo: a yearly count under 5 is shown as "1-4" (bar drawn at a fixed low height)
  const lab = (v) => (v === 0 ? '0' : v < 5 ? '1-4' : N0.format(v));
  const nu = (kind, status) => (NU.by_kind_status.find((x) => x.kind === kind && x.status === status) || { count: 0 }).count;
  const nOp = nu('central', 'en funcionamiento'), nDes = nu('central', 'en desmantelamiento'), nSt = nu('almacen', 'en funcionamiento');
  const col = { pu: '#2b79a6', pr: '#e8833a', ot: '#8a8a8a' };
  const own = H.by_ownership, plural = (n, a, b) => (n === 1 ? a : b);
  const OWN = { pu: 'públicos', pr: 'privados', ot: 'de mutuas y ONG' }, andList = (a) => (a.length > 1 ? a.slice(0, -1).join(', ') + ' y ' + a[a.length - 1] : a.join(''));
  const src = (a, b) => `<p class="vsrc">${a}${b ? ' Licencia: ' + b : ''}</p>`;
  $('views').innerHTML = `
  <article class="vc w"><h3>Elecciones</h3>
    <p>Congreso de los Diputados, ${esc(dateEs(E.date))}: ${tot} escaños y una participación del ${N1.format(E.participation)} %.</p>
    <div class="seatbar" role="img" aria-label="Escaños por partido">${seats.map((s) => `<i style="width:${(s.seats / tot) * 100}%;background:${elGC(s.id)}" title="${esc(s.label)}: ${s.seats}"></i>`).join('')}</div>
    <ul class="seatlist">${seats.map((s) => `<li><i style="background:${elGC(s.id)}"></i><span>${esc(s.label)}</span><b>${s.seats}</b></li>`).join('')}</ul>
    <p class="nuc">${esc(E.note)}</p>
    <a class="go" href="mapa.html#v=elecciones">Abrir la vista Elecciones</a>
    ${src(esc(M.sources.congreso2023) + ' Elaboración propia; el Ministerio no respalda este mapa.', esc(M.licences.congreso2023))}</article>
  <article class="vc"><h3>Historia</h3>
    <p class="big">${HI.cuts}<small>cortes en el tiempo, de ${esc(yr(HI.first_year))} a ${esc(yr(HI.last_year))}</small></p>
    <p>Un mapa de las fronteras de España a lo largo de la historia, con una línea del tiempo para moverse por ellas.</p>
    <a class="go" href="historia.html#h=${HI.last_year}">Abrir la vista Historia</a>
    ${src(esc(M.sources.historia), esc(M.licences.historia))}</article>
  <article class="vc"><h3>Sueldos públicos</h3>
    <p>Cuánto cobra el alcalde de cada municipio frente al tope legal, y lo que cobran el Gobierno, las autonomías, la policía autonómica, la justicia y los funcionarios.</p>
    <a class="go" href="sueldos.html">Abrir la vista Sueldos</a>
    <p class="vsrc">Fuentes: BOE, ISPA, Ministerio de Hacienda, Generalitat e INE.</p></article>
  <article class="vc"><h3>Personajes</h3>
    <p class="big">${N0.format(P.people)}<small>personas en ${N0.format(P.municipalities)} de ${N0.format(P.municipalities_total)} municipios</small></p>
    <p>Quién nació en cada municipio, según los artículos de la enciclopedia libre. Aquí solo se cuentan.</p>
    <a class="go" href="personajes.html">Abrir la vista Personajes</a>
    ${src(esc(M.sources.personajes) + ', ' + esc(dateEs(P.date)) + '.', esc(M.licences.personajes))}</article>
  <article class="vc"><h3>Terrorismo</h3>
    <p class="big">${N0.format(T.total)}<small>víctimas mortales: ${N0.format(T.in_spain)} en España y ${N0.format(T.abroad)} en el extranjero</small></p>
    <div class="spark" role="img" aria-label="Víctimas mortales por año en España, de ${y0} a ${y1}">${sp.map(([y, v]) => `<i${v > 0 && v < 5 ? ' class="lo"' : ''} style="height:${v === 0 ? 0 : (v < 5 ? 4 : v) / mx * 100}%" title="${y}: ${lab(v)}"></i>`).join('')}</div><div class="sparkx"><span>${y0}</span><span>${y1}</span></div>
    <p class="nuc">Barras: víctimas por año en España. Un año con menos de 5 se muestra como 1-4.</p>
    <a class="go" href="terrorismo.html">Abrir la vista Terrorismo</a>
    ${src(esc(M.sources.terrorismo) + ', listado de ' + esc(dateEs(T.document_date)) + '. ' + esc(T.note), esc(M.licences.terrorismo))}</article>
  <article class="vc"><h3>Servicios</h3>
    <p class="big">${N0.format(H.total)}<small>hospitales</small></p>
    <div class="split" role="img" aria-label="Hospitales por titularidad">${own.map((o) => `<i style="width:${(o.hospitals / H.total) * 100}%;background:${col[o.id] || '#8a8a8a'}" title="${esc(o.label)}: ${o.hospitals}"></i>`).join('')}</div>
    <p>${andList(own.map((o) => `${N0.format(o.hospitals)} ${esc(OWN[o.id] || o.label.toLowerCase())}`))}. Además, ${nOp} ${plural(nOp, 'central nuclear en funcionamiento', 'centrales nucleares en funcionamiento')}, ${nDes} en desmantelamiento y ${nSt} ${plural(nSt, 'almacén', 'almacenes')} de residuos radiactivos.</p>
    <p class="nuc">${esc(NU.note)}.</p>
    <a class="go" href="servicios.html">Abrir la vista Servicios</a>
    ${src(esc(H.source) + '; ' + esc(NU.source), esc(H.licence) + ' ' + esc(M.licences.nucleares) + '.')}</article>
  <article class="vc"><h3>Gasto de los ayuntamientos</h3>
    <p>En qué gasta cada ayuntamiento: un mapa de los municipios coloreado por el peso de una política de gasto, con el reparto de cada 100 euros de cada municipio con datos.</p>
    <a class="go" href="gasto-espana.html">Abrir la vista Gasto</a>
    <p class="vsrc">Fuente: Ministerio de Hacienda, liquidación de 2024 (CONPREL).</p></article>
  <article class="vc"><h3>En directo</h3>
    <p>Los trenes de Renfe y los aviones sobre España ahora mismo, en un solo mapa, con la ficha del que elijas y cómo van los retrasos.</p>
    <a class="go" href="directo.html">Abrir la vista En directo</a>
    <p class="vsrc">Trenes: Renfe (CC BY 4.0). Aviones: adsb.lol (ODbL 1.0), datos de la comunidad ADS-B.</p></article>
  <article class="vc"><h3>Vista 3D</h3>
    <p>El relieve de España en hexágonos de 10 km y Sevilla en hexágonos de 150 m que suben según su población estimada. Se gira y se acerca.</p>
    <a class="go" href="vista3d.html">Abrir la vista 3D</a>
    <p class="vsrc">Altitud: NOAA ETOPO1 (dominio público). Sevilla: INE, secciones censales y Censo anual de población.</p></article>`;
}

function credits() {
  const M = I.meta, li = [
    ...(S ? [['Indicadores del mapa y de las comunidades', S.meta.sources + ' ' + M.licences.kpis]] : []),
    ['Elecciones (Congreso 2023)', M.sources.congreso2023],
    ['Terrorismo', M.sources.terrorismo + '. ' + M.licences.terrorismo + '.'],
    ['Hospitales y centrales nucleares', M.sources.servicios + ' ' + M.licences.hospitales],
    ['Personajes', M.sources.personajes + ', ' + M.licences.personajes + '.'],
    ['Historia', M.sources.historia + ' Licencia: ' + M.licences.historia + '.'],
  ];
  $('credits').innerHTML = li.map(([a, b]) => `<li><b>${esc(a)}</b>: ${esc(b)}</li>`).join('') + '<li><b>Límites municipales</b>: Eurostat GISCO, © EuroGeographics (uso no comercial).</li>';
  $('credit-note').innerHTML = 'Elaboración propia a partir de estos ficheros; los organismos citados no participan ni respaldan este mapa. <a href="mapa.html">Abrir el mapa completo</a>.';
}

window.informe = { G, pickAt, select, state: st, get ready() { return !!S; }, index: (code) => IDX[code] };
// an old map link pasted while this page is open only changes the hash (no load, so the app-redirect block in the head does not run):
// reload, and the block sends key=value hashes of the map to mapa.html; plain anchors (#mapa, #fuentes...) have no '=' and stay
addEventListener('hashchange', () => { if (location.hash.includes('=')) location.reload(); });

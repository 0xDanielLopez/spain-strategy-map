// Gasto de España (web/gasto-espana.html#m=<código INE>&p=<política>): the municipal map coloured by the weight of one política de gasto in each Ayuntamiento's spending, with a card per municipality.
// Data: data/simple.json (shapes, names, provinces, population) and data/gasto_municipios.json (spending 2024), both with the data version of the page
// (gasto-espana.js?v=N&d=D -> data/x.json?v=D), the same D the map page uses, so the browser cache is shared.
// Guard: only bodies (Ayuntamientos and their organismos) and numbers; no persons, and no list of municipalities ordered by an amount (the search lists by name; the colours group, they do not rank).
// Pure parts (exported, no DOM): de100, r1, classify, splitPols. The page starts only where there is a document.
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const dec = (n, d = 1) => { const [i, f] = Math.abs(Number(n)).toFixed(d).split('.'); const s = Number(n) < 0 && Number(i + (f || '')) !== 0 ? '-' : ''; return s + i.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + (f ? ',' + f : ''); };
const eur = (n) => grp(n) + ' €';
const meur = (n, d = 1) => dec(n / 1e6, d) + ' M€';
const amt = (n) => (Math.abs(n) >= 1e6 ? meur(n) : eur(n)); // M€ with 1 decimal; under 1 M€, whole euros
const pc1 = (x) => (x > 0 && x < 0.05 ? '< 0,1' : dec(x, 1));
const sent = (s) => { s = String(s).toLowerCase(); return s.charAt(0).toUpperCase() + s.slice(1); };
const norm = (s) => String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

// ---- pure parts
export const de100 = (v, nofin) => 100 * v / nofin; // "de cada 100 €" of the non-financial spending
export const r1 = (x) => Math.round(x * 10) / 10;
// Quantile classes (5 groups with the same number of municipalities, except ties) over the municipalities WITH data; municipalities without data are not in the input.
export function classify(munis, pol) {
  const vals = {}, arr = [];
  Object.keys(munis).forEach((c) => { const m = munis[c], v = r1(de100(m.pol[pol] || 0, m.nofin)); vals[c] = v; arr.push(v); });
  arr.sort((a, b) => a - b);
  const breaks = [];
  for (let i = 1; i <= 4; i++) { const b = arr[Math.floor(arr.length * i / 5) - 1]; if (!breaks.length || b > breaks[breaks.length - 1]) breaks.push(b); }
  const cls = {}, bins = new Array(breaks.length + 1).fill(0);
  Object.keys(vals).forEach((c) => { let k = 0; while (k < breaks.length && vals[c] > breaks[k]) k++; cls[c] = k; bins[k]++; });
  return { vals, breaks, cls, bins };
}
// Positive políticas as de-cada-100 rows, largest first, and negative ones (adjustments) apart.
export function splitPols(pol, nofin) {
  const all = Object.entries(pol);
  const pos = all.filter(([, v]) => v > 0).map(([k, v]) => ({ k, v, p: de100(v, nofin) })).sort((a, b) => b.p - a.p);
  const neg = all.filter(([, v]) => v < 0).sort((a, b) => a[1] - b[1]).map(([k, v]) => ({ k, v }));
  return { pos, neg };
}

// Colours come from the theme (gasto-espana.css --xx-*, shell/shell.css): the HTML uses var(--xx-*) directly; the canvas reads them in readTheme() now and on every theme change.
const cssVar = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
const palVar = (i) => 'var(--xx-p' + (i + 1) + ')';
let PAL = [], NODATA = '', EDGE = '', HL = '';
function readTheme() {
  PAL = [1, 2, 3, 4, 5].map((n, i) => cssVar('--xx-p' + n, ['#e9f4f1', '#aedacf', '#5fb0a3', '#26817a', '#0b4f49'][i]));
  NODATA = cssVar('--xx-nodata', '#bdb8ad'); EDGE = cssVar('--xx-edge', 'rgba(255,255,255,.9)'); HL = cssVar('--xx-hl', '#16211f');
}
if (typeof document !== 'undefined') readTheme();
const DEF_POL = '23', DEF_MUNI = '41091';
const GUARD = ['2024 · Ayuntamiento y organismos autónomos; sin las cuentas completas de las sociedades municipales.', 'Sin gasto en una política no significa que falte el servicio: puede prestarlo la diputación, una mancomunidad, un consorcio o la comunidad autónoma.', 'Es el reparto del gasto registrado: no mide calidad, eficiencia ni necesidades.'];
const MAPGUARD = ['Los colores ordenan a la vista: en municipios pequeños una sola obra o una subvención mueve mucho el reparto.', 'Gris = sin datos en la descarga de 2024, no gasto cero.'];
const kpi = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
const hbar = (v, max, col) => `<div class="track" aria-hidden="true"><i style="width:${Math.max(v / max * 100, 0.5).toFixed(2)}%;background:${col}"></i></div>`;
const bul = (a) => `<ul class="bul">${a.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>`;

let SI, GM, M, MUNIS, NAMES, PROV, ROWS, IDX, ALL, INDEX, POLCODES;
let curPol = DEF_POL, sel = null, hov = null, cls = {}, breaks = [], binCount = [], S = 1, DPR = 1;
let paths, bbox, allPath, cv, ctx, tt;

const nameOf = (c) => (IDX[c] != null ? ROWS[IDX[c]][1] : c);
const provOf = (c) => (IDX[c] != null ? (PROV[ROWS[IDX[c]][2]] || '') : '');
const popOf = (c) => (IDX[c] != null ? ROWS[IDX[c]][4] : 0);
const label = (c) => nameOf(c) + ' (' + provOf(c) + ')';
const polName = (k) => sent(NAMES[k] || k);
const areaOfPol = (k) => k.charAt(0);

function prepare() {
  const c = SI.munis.cols, iPop = c.indexOf('population'), iProv = c.indexOf('province');
  ROWS = SI.munis.rows.map((r) => [r[0], r[1], r[iProv], null, r[iPop]]);
  IDX = {}; ROWS.forEach((r, i) => (IDX[r[0]] = i));
  PROV = {}; SI.provinces.forEach((p) => { PROV[p.code] = p.name; });
  MUNIS = GM.municipios; NAMES = GM.nombres; M = GM.meta;
  const polSet = new Set(); Object.values(MUNIS).forEach((m) => Object.keys(m.pol).forEach((k) => polSet.add(k)));
  POLCODES = [...polSet].filter((k) => NAMES[k] && k.length === 2).sort();
  ALL = Object.keys(SI.shapes.munis);
  INDEX = ALL.map((c) => ({ c, n: norm(nameOf(c)), l: label(c) }));
}

function bars(c) {
  const m = MUNIS[c], { pos, neg } = splitPols(m.pol, m.nofin), max = pos.length ? pos[0].p : 1;
  let h = `<div>${pos.map((r) => `<div class="pb${r.k === curPol ? ' sel' : ''}"><span class="n">${esc(polName(r.k))}<small>${esc(amt(r.v))}</small></span><span class="p">${pc1(r.p)}<small>de cada 100 €</small></span>${hbar(r.p, max, 'var(--xx-c' + (/^\d$/.test(areaOfPol(r.k)) ? areaOfPol(r.k) : '9') + ')')}</div>`).join('')}</div>`;
  if (neg.length) h += `<ul class="neg">${neg.map((r) => `<li>Ajuste negativo en ${esc(polName(r.k).toLowerCase())}: -${grp(Math.abs(r.v))} €</li>`).join('')}<li class="muted">Por estos ajustes, las barras suman algo más de 100.</li></ul>`;
  return h;
}
function ficha(c) {
  const t = label(c);
  if (!MUNIS[c]) return `<h2>${esc(t)}</h2><div class="nodata">Sin datos de gasto en la descarga de 2024. No significa gasto cero.</div>`;
  const m = MUNIS[c];
  return `<h2>${esc(t)}</h2><ul class="kpis small">${kpi('Gasto no financiero ' + M.year, amt(m.nofin))}${kpi('Por habitante', m.pc == null ? 'sin dato' : eur(m.pc))}${kpi('Población ' + M.year, m.pop ? grp(m.pop) : 'sin dato', 'INE')}</ul>
<h3 id="h-c100">De cada 100 € de gasto no financiero</h3>${bars(c)}
<div style="margin-top:10px">${bul(GUARD)}</div>${c === DEF_MUNI ? '<a class="sev" href="gasto.html">Ver el detalle de Sevilla: programas, capítulos y años</a>' : ''}`;
}

function page() {
  const opts = [...new Set(POLCODES.map(areaOfPol))].map((a) => `<optgroup label="${esc(sent(NAMES[a] || a))}">${POLCODES.filter((k) => areaOfPol(k) === a).map((k) => `<option value="${k}">${esc(polName(k))}</option>`).join('')}</optgroup>`).join('');
  $('app').innerHTML = `<section class="band" aria-labelledby="h-gasto-es"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1 id="h-gasto-es">En qué gastan los ayuntamientos</h1><p class="lede">Reparto del gasto no financiero de ${M.year} por política de gasto. Elige una política, mira el mapa y pulsa un municipio para ver su reparto completo.</p></div></section>
<section class="wrap lay" id="mapa" aria-label="Mapa del gasto por política">
<div class="ctl">
 <div class="card"><label class="fld"><span>Política de gasto en el mapa</span><select id="pol">${opts}</select></label>
 <div class="fld cb"><span id="qlab">Buscar un municipio</span><input id="q" type="text" role="combobox" aria-labelledby="qlab" aria-autocomplete="list" aria-expanded="false" aria-controls="lb" autocomplete="off" spellcheck="false" placeholder="Nombre del municipio"><ul class="lb" id="lb" role="listbox" hidden></ul></div></div>
 <div class="card lg" id="lg"></div>
 <div class="card gd">${bul(MAPGUARD)}</div>
</div>
<div class="mapc"><div class="mapbox" id="mb"><canvas id="cv" role="img" aria-label="Mapa de España con los ${grp(ALL.length)} municipios coloreados por el peso de la política elegida. Para elegir un municipio con teclado, usa el buscador."></canvas><div class="tt" id="tt" hidden></div></div></div>
<aside class="pan" aria-live="polite"><div class="card" id="fi"></div></aside>
</section>`;
  const lic = String(M.license).replace(/\s*https?:\/\/\S+\s*$/, '');
  $('foot').innerHTML = `<h2>Fuentes</h2><ul>
<li><b>Gasto</b>: ${esc(M.attribution)}. <a href="${esc(M.url)}" target="_blank" rel="noopener">CONPREL, Ministerio de Hacienda</a></li>
<li><b>Qué se cuenta</b>: ${esc(M.magnitud)}. ${esc(M.base)}. ${esc(M.perimetro)}.</li>
<li><b>Licencia</b>: ${esc(lic)} <a href="https://www.hacienda.gob.es/es-ES/Paginas/Avisolegal.aspx" target="_blank" rel="noopener">Aviso legal</a></li>
<li><b>Cobertura</b>: ${grp(M.counts.municipios)} de ${grp(ALL.length)} municipios con dato; ${grp(M.counts.sin_dato)} sin dato en esta descarga (sin dato no significa gasto cero).</li>
<li><b>Mapa y población</b>: límites municipales de Eurostat GISCO, © EuroGeographics (uso no comercial); nombres y provincias del INE, población a 1 de enero de ${esc(M.year)} en la ficha y de 2026 en el buscador.</li></ul><p>Elaboración propia a partir de datos oficiales; el Ministerio no respalda esta página.</p>`;
  $('fuentes').hidden = false;
}

function shapes() {
  paths = {}; bbox = {}; allPath = new Path2D();
  ALL.forEach((c) => {
    const d = SI.shapes.munis[c], p = new Path2D(d); paths[c] = p; allPath.addPath(p);
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; const re = /(-?[\d.]+) (-?[\d.]+)/g; let r;
    while ((r = re.exec(d))) { const x = +r[1], y = +r[2]; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    bbox[c] = [x0, y0, x1, y1];
  });
}
function doClassify() { const r = classify(MUNIS, curPol); breaks = r.breaks; cls = r.cls; binCount = r.bins; }
function legend() {
  const nb = breaks.length + 1, rows = [];
  for (let k = 0; k < nb; k++) {
    const lo = k === 0 ? null : breaks[k - 1], hi = k < breaks.length ? breaks[k] : null;
    let t;
    if (lo === null) t = hi === 0 ? '0 o menos de 0,05' : 'De 0 a ' + dec(hi, 1);
    else if (hi === null) t = dec(lo + 0.1, 1) + ' o más';
    else t = 'De ' + dec(lo + 0.1, 1) + ' a ' + dec(hi, 1);
    rows.push(`<li><i style="background:${palVar(Math.round(k * 4 / Math.max(nb - 1, 1)))}"></i><span>${t}</span><b>${grp(binCount[k])} mun.</b></li>`);
  }
  rows.push(`<li><i style="background:var(--xx-nodata)"></i><span>Sin datos</span><b>${grp(ALL.length - Object.keys(MUNIS).length)} mun.</b></li>`);
  $('lg').innerHTML = `<h3>De cada 100 € de gasto no financiero, a «${esc(polName(curPol))}»</h3><ul>${rows.join('')}</ul><p class="qn">${nb} grupos con el mismo número de municipios con dato (${grp(Object.keys(MUNIS).length)}), salvo empates.</p>`;
}
function size() {
  const w = cv.parentNode.clientWidth; DPR = window.devicePixelRatio || 1; S = w / SI.shapes.w;
  cv.width = Math.round(w * DPR); cv.height = Math.round(w * SI.shapes.h / SI.shapes.w * DPR);
  cv.style.height = (w * SI.shapes.h / SI.shapes.w) + 'px';
}
function draw() {
  const k = S * DPR;
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height);
  ctx.setTransform(k, 0, 0, k, 0, 0);
  const nb = breaks.length + 1, cols = [];
  for (let i = 0; i < nb; i++) cols.push(PAL[Math.round(i * 4 / Math.max(nb - 1, 1))]);
  const byCol = {};
  ALL.forEach((c) => { const col = MUNIS[c] ? cols[cls[c]] : NODATA; (byCol[col] = byCol[col] || new Path2D()).addPath(paths[c]); });
  Object.keys(byCol).forEach((col) => { ctx.fillStyle = col; ctx.fill(byCol[col]); });
  ctx.lineJoin = 'round'; ctx.strokeStyle = EDGE; ctx.lineWidth = 0.45 / S; ctx.stroke(allPath);
  [[hov, HL, 1.2], [sel, HL, 2.4]].forEach(([c, col, lw]) => {
    if (!c || !paths[c]) return;
    ctx.lineWidth = lw / S; ctx.strokeStyle = col; ctx.stroke(paths[c]);
    if (c === sel) { const b = bbox[c]; if ((b[2] - b[0]) * S < 14 && (b[3] - b[1]) * S < 14) { const ct = (SI.munis_centroid || {})[c] || [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]; ctx.beginPath(); ctx.arc(ct[0], ct[1], 9 / S, 0, 6.2832); ctx.lineWidth = 2.5 / S; ctx.strokeStyle = HL; ctx.stroke(); } }
  });
}
function hit(ev) {
  const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top, ux = x / S, uy = y / S;
  ctx.setTransform(S * DPR, 0, 0, S * DPR, 0, 0);
  let best = null, ba = 1e12;
  for (const c of ALL) {
    const b = bbox[c]; if (ux < b[0] - 0.5 || ux > b[2] + 0.5 || uy < b[1] - 0.5 || uy > b[3] + 0.5) continue;
    if (ctx.isPointInPath(paths[c], x * DPR, y * DPR)) { const a = (b[2] - b[0]) * (b[3] - b[1]); if (a < ba) { ba = a; best = c; } }
  }
  return best;
}
const ttText = (c) => (MUNIS[c] ? label(c) + ': ' + pc1(de100(MUNIS[c].pol[curPol] || 0, MUNIS[c].nofin)) + ' de cada 100 €' : label(c) + ': sin datos');

// ---- state in the hash: #m=<INE code>&p=<política>. Plain anchors (#mapa, #fuentes) leave the state alone.
function hashState() {
  const p = new URLSearchParams(location.hash.replace(/^#/, '')), m = p.get('m'), k = p.get('p');
  return { m: m && /^\d{5}$/.test(m) && paths[m] ? m : null, p: k && POLCODES.includes(k) ? k : null };
}
function writeHash(push) {
  const h = '#m=' + sel + (curPol !== DEF_POL ? '&p=' + curPol : '');
  try { if (location.hash !== h) history[push ? 'pushState' : 'replaceState'](null, '', h); } catch (_) { /* file:// or blocked: state stays in memory */ }
}
let SH = null; // the shell of the sidebar (shell/shell.js), loaded after the page is drawn
function show(c) { sel = c; draw(); $('fi').innerHTML = ficha(c); if (SH) SH.setMunicipality(c); }
function choose(c, fromSearch) { show(c); writeHash(true); if (!fromSearch) $('q').value = ''; }
function setPol(k, fromHash) { curPol = k; $('pol').value = k; doClassify(); legend(); draw(); if (sel) { $('fi').innerHTML = ficha(sel); if (!fromHash) writeHash(false); } }
function onNav() {
  const h = location.hash.replace(/^#/, ''), p = new URLSearchParams(h);
  if (!p.has('m') && !p.has('p')) return;
  const s = hashState();
  if (s.p && s.p !== curPol) setPol(s.p, true);
  if (s.m && s.m !== sel) show(s.m);
}

// ---- search (combobox), by name
let act = -1, items = [];
function render() { const lb = $('lb'), q = $('q'); lb.innerHTML = items.map((it, i) => `<li role="option" id="o${i}" data-c="${it.c}" aria-selected="${i === act}">${esc(it.l)}${popOf(it.c) ? `<small>${grp(popOf(it.c))} hab.</small>` : ''}</li>`).join(''); lb.hidden = !items.length; q.setAttribute('aria-expanded', String(!!items.length)); if (act >= 0) q.setAttribute('aria-activedescendant', 'o' + act); else q.removeAttribute('aria-activedescendant'); }
function suggest() {
  const t = norm($('q').value.trim()); act = -1;
  if (!t) { items = []; return render(); }
  const a = [], b = [];
  for (const it of INDEX) { const i = it.n.indexOf(t); if (i === 0) a.push(it); else if (i > 0) b.push(it); }
  const f = (x, y) => x.n.localeCompare(y.n, 'es') || x.l.localeCompare(y.l, 'es');
  items = a.sort(f).concat(b.sort(f)).slice(0, 8); render();
}
function pick(i) { const it = items[i]; if (!it) return; $('q').value = it.l; items = []; act = -1; render(); choose(it.c, true); }

function wire() {
  cv.addEventListener('pointermove', (ev) => {
    if (ev.pointerType !== 'mouse') return;
    const c = hit(ev);
    if (c !== hov) { hov = c; draw(); }
    if (c) { const r = cv.parentNode.getBoundingClientRect(); tt.textContent = ttText(c); tt.hidden = false; const w = tt.offsetWidth / 2 + 4; tt.style.left = Math.min(Math.max(ev.clientX - r.left, w), r.width - w) + 'px'; tt.style.top = (ev.clientY - r.top) + 'px'; } else tt.hidden = true;
  });
  cv.addEventListener('pointerleave', () => { hov = null; tt.hidden = true; draw(); });
  cv.addEventListener('click', (ev) => { const c = hit(ev); if (c) choose(c); });
  $('pol').addEventListener('change', (e) => setPol(e.target.value));
  const q = $('q'), lb = $('lb');
  q.addEventListener('input', suggest);
  q.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); if (!items.length) suggest(); act = items.length ? (act + 1) % items.length : -1; render(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); act = items.length ? (act <= 0 ? items.length - 1 : act - 1) : -1; render(); }
    else if (e.key === 'Enter') { if (items.length) { e.preventDefault(); pick(act >= 0 ? act : 0); } }
    else if (e.key === 'Escape') { items = []; act = -1; render(); }
  });
  lb.addEventListener('mousedown', (e) => { const li = e.target.closest('li'); if (li) { e.preventDefault(); pick(items.findIndex((x) => x.c === li.dataset.c)); } });
  q.addEventListener('blur', () => { items = []; act = -1; render(); });
  let rt; new ResizeObserver(() => { const w = cv.parentNode.clientWidth; if (Math.abs(w * (window.devicePixelRatio || 1) - cv.width) > 1) { clearTimeout(rt); rt = setTimeout(() => { size(); draw(); }, 30); } }).observe(cv.parentNode);
  addEventListener('themechange', () => { readTheme(); draw(); }); // the theme button of the sidebar (shell/shell.js)
  addEventListener('popstate', onNav);
  addEventListener('hashchange', onNav);
}

async function start() {
  try { [SI, GM] = await Promise.all([getJSON('../data/simple.json'), getJSON('../data/gasto_municipios.json')]); }
  catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se han podido cargar los datos del gasto (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try {
    prepare(); page(); shapes();
    cv = $('cv'); ctx = cv.getContext('2d'); tt = $('tt');
    const hs = hashState();
    curPol = hs.p || (POLCODES.includes(DEF_POL) ? DEF_POL : POLCODES[0]); $('pol').value = curPol;
    size(); doClassify(); legend(); sel = hs.m || DEF_MUNI; draw(); $('fi').innerHTML = ficha(sel); wire();
  } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se ha podido mostrar la página del gasto (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try { // the sidebar search picks a municipality as a click on the map does; it reuses the rows already loaded
    SH = (await import('../shell/shell.js?v=1')).shell;
    SH.setRows(SI.munis.rows, PROV); SH.onPick((code) => choose(code, true)); SH.setMunicipality(sel);
  } catch (_) { /* without the sidebar the page still works */ }
  window.gastoEspana = { choose, setPol, get ready() { return !!MUNIS; } };
}
if (typeof document !== 'undefined') start();

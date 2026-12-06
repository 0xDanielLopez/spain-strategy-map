// Comparar dos municipios (web/comparar.html#m=<INE A>&c=<INE B>): the figures of two municipalities side by side, one bar per indicator, and which one has the higher value.
// Data: data/simple.json (shapes, centroids, municipalities, indicators), loaded with the data version of the page (comparar.js?v=N&d=D -> data/simple.json?v=D), the same D the map page uses.
// Guard: only municipal aggregates, no persons. No similarity score and no ranking of the two: it is a comparison of figures.
import { buildSearchIndex, bestMatch } from '../simple/search.js?v=1';
import { shell } from '../shell/shell.js?v=1';
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const dec = (n, d) => { const [a, b] = Math.abs(n).toFixed(d).split('.'); return (n < 0 ? '-' : '') + grp(a) + (b ? ',' + b : ''); };

const DEF_A = '41091', DEF_B = '50297';
const KEYS = ['income', 'age_mean', 'unemployment', 'density', 'foreign', 'higher_education', 'single_households', 'under18', 'growth', 'elderly', 'poverty'];
// Colours of the two municipalities and of the map come from the theme (comparar.css, shell/shell.css): read from the CSS variables now and on every theme change.
const cssVar = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
const COL = { A: 'var(--cmp-a)', B: 'var(--cmp-b)' };
const TH = {};
function readTheme() {
  Object.assign(TH, { a: cssVar('--cmp-a', '#0b4f49'), b: cssVar('--cmp-b', '#cc7a22'), on: cssVar('--cmp-on', '#fff'), land: cssVar('--cmp-land', '#cfd7d3'), inset: cssVar('--inset', '#aeb8b4'), label: cssVar('--cmp-label', '#7b8985'), ring: cssVar('--surface', '#fff') });
}
readTheme();
let S, ROWS, IDX, IND, PROV, SHAPES, CENT, PATHS, W3, H3;
let A = DEF_A, B = DEF_B, mapv;

const colOf = (k) => (k === 'population' ? 4 : 5 + KEYS.indexOf(k));
const valOf = (code, k) => ROWS[IDX[code]][colOf(k)];
const fmtV = (k, v) => { if (v == null) return 'sin dato'; const f = IND[k].format; return f === 'eur' ? grp(v) + ' €' : f === 'pct' ? dec(v, 1) + ' %' : f === 'years' ? dec(v, 1) + ' años' : f === 'dec1' ? dec(v, 1) : grp(v); };
const fmtD = (k, d) => { const f = IND[k].format, a = Math.abs(d); return '+' + (f === 'eur' ? grp(a) + ' €' : f === 'pct' ? dec(a, 1) + ' pp' : f === 'years' ? dec(a, 1) + ' años' : f === 'dec1' ? dec(a, 1) : grp(a)); };
const optName = (r) => `${r[1]} (${PROV[r[2]].name})`;
const info = (code) => { const r = ROWS[IDX[code]], p = PROV[r[2]]; return { code, name: r[1], pop: r[4], prov: p.name, ccaa: p.ccaa_name }; };
const SORTED = {};
const sortedOf = (k) => SORTED[k] || (SORTED[k] = ROWS.map((r) => r[colOf(k)]).filter((v) => v != null).sort((a, b) => a - b));
function rankOf(code, k) { const v = valOf(code, k); if (v == null) return null; const a = sortedOf(k); let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] <= v) lo = m + 1; else hi = m; } return { rank: a.length - lo + 1, n: a.length }; }

function prepare() {
  const cols = S.munis.cols, ix = {}; cols.forEach((c, i) => (ix[c] = i));
  ROWS = S.munis.rows.map((r) => [r[ix.code], r[ix.name], r[ix.province], r[ix.ccaa], r[ix.population]].concat(KEYS.map((k) => r[ix[k]])));
  IDX = {}; ROWS.forEach((r, i) => (IDX[r[0]] = i));
  PROV = {}; S.provinces.forEach((p) => (PROV[p.code] = { name: p.name, ccaa_name: p.ccaa_name }));
  IND = { population: { label: 'Población (2026)', unit: 'habitantes', format: 'int', year: 2026, source: 'INE, Censo anual de población 2026' } };
  S.indicators.forEach((i) => { if (KEYS.includes(i.key)) IND[i.key] = i; });
  SHAPES = S.shapes.munis; CENT = S.munis_centroid; W3 = S.shapes.w; H3 = S.shapes.h;
}

// ---- search box: a name (with or without the province) from the list
function searchBox(inp, get, set, msg) {
  const SIDX = buildSearchIndex(ROWS), byOpt = {}; ROWS.forEach((r) => (byOpt[optName(r).toLowerCase()] = r[0]));
  inp.addEventListener('change', () => {
    const v = inp.value.trim().toLowerCase(); let c = byOpt[v];
    if (!v) { msg.textContent = ''; inp.value = optName(ROWS[IDX[get()]]); return; }
    if (!c) c = bestMatch(ROWS, SIDX, v);
    if (c) { msg.textContent = ''; set(c); } else { msg.textContent = 'No encuentro ese municipio. Elige uno de la lista.'; inp.value = optName(ROWS[IDX[get()]]); }
  });
  inp.addEventListener('focus', () => inp.select());
  return { show: (c) => (inp.value = optName(ROWS[IDX[c]])) };
}

// ---- mini map: the whole country (Canarias in its box) with the two municipalities marked
function mapView(box) {
  const cv = document.createElement('canvas'), tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true; box.prepend(cv); box.appendChild(tip);
  cv.setAttribute('role', 'img'); cv.setAttribute('aria-label', 'Mapa de España con los dos municipios marcados');
  let marks = [], Wd = 0, Hd = 0, s = 1, ox = 0, oy = 0, dpr = 1, off = null;
  const P = (x, y) => [ox + x * s, oy + y * s];
  function base() {
    if (!PATHS) PATHS = ROWS.map((r) => (SHAPES[r[0]] ? new Path2D(SHAPES[r[0]]) : null));
    off = document.createElement('canvas'); off.width = Wd * dpr; off.height = Hd * dpr; const c = off.getContext('2d'); c.setTransform(dpr * s, 0, 0, dpr * s, dpr * ox, dpr * oy);
    c.fillStyle = TH.land; PATHS.forEach((p) => p && c.fill(p)); c.setLineDash([5, 4]); c.strokeStyle = TH.inset; c.lineWidth = 1.5; c.beginPath(); c.roundRect(558, 712, 428, 200, 8); c.stroke();
    c.setTransform(dpr, 0, 0, dpr, 0, 0); c.font = '600 11px Geist,"Segoe UI",system-ui,sans-serif'; c.fillStyle = TH.label; c.fillText('Canarias', ox + 566 * s, oy + 727 * s);
  }
  function size() { const r = box.getBoundingClientRect(); if (!r.width) return; Wd = r.width; Hd = r.height; dpr = window.devicePixelRatio || 1; s = Math.min(Wd / W3, Hd / H3); ox = (Wd - W3 * s) / 2; oy = (Hd - H3 * s) / 2; cv.width = Wd * dpr; cv.height = Hd * dpr; cv.style.width = Wd + 'px'; cv.style.height = Hd + 'px'; base(); draw(); }
  function draw() {
    if (!off) return; const c = cv.getContext('2d'); c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, cv.width, cv.height); c.drawImage(off, 0, 0); c.setTransform(dpr, 0, 0, dpr, 0, 0);
    marks.forEach((m) => { const cc = CENT[m.code]; if (!cc) return; const [x, y] = P(cc[0], cc[1]), r = 13;
      c.beginPath(); c.arc(x, y, r + 2.5, 0, 7); c.fillStyle = TH.ring; c.fill(); c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = m.label === 'A' ? TH.a : TH.b; c.fill();
      c.fillStyle = TH.on; c.font = '700 12px Geist,"Segoe UI",system-ui,sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(m.label, x, y + 0.5); });
  }
  const near = (e) => { const b = cv.getBoundingClientRect(), px = e.clientX - b.left, py = e.clientY - b.top; let best = null, bd = 18; marks.forEach((m) => { const cc = CENT[m.code]; if (!cc) return; const [x, y] = P(cc[0], cc[1]), d = Math.hypot(x - px, y - py); if (d < bd) { bd = d; best = m; } }); return best && { m: best, px, py }; };
  cv.addEventListener('pointermove', (e) => { const n = near(e); if (!n) { tip.hidden = true; return; } tip.textContent = n.m.tip; tip.hidden = false; tip.style.left = Math.max(4, Math.min(Wd - tip.offsetWidth - 6, n.px + 12)) + 'px'; tip.style.top = Math.max(4, n.py - 8 - tip.offsetHeight) + 'px'; });
  cv.addEventListener('pointerleave', () => (tip.hidden = true));
  new ResizeObserver(size).observe(box);
  return { set(m) { marks = m; draw(); }, repaint() { base(); draw(); } };
}

// ---- state in the hash: #m=<INE A>&c=<INE B>; empty = Sevilla and Zaragoza (not written until someone changes a municipality)
const pairFromHash = () => {
  const p = new URLSearchParams(location.hash.replace(/^#/, '')), a0 = p.get('m'), b0 = p.get('c');
  const a = a0 && IDX[a0] != null ? a0 : DEF_A; let b = b0 && IDX[b0] != null ? b0 : DEF_B;
  if (!(b0 && IDX[b0] != null) && a === DEF_B) b = DEF_A; // only m given (or none valid): never the same municipality twice
  return { a, b };
};
const link = (i) => `<a href="municipio.html#m=${i.code}">${esc(i.name)}</a>`;
const bar = (v, mx) => `<span class="bar2${v < 0 ? ' neg' : ''}"><i style="width:${mx ? Math.max(1.5, Math.abs(v) / mx * 100) : 0}%"></i></span>`;

function page() {
  $('app').innerHTML = `<section class="band" aria-labelledby="h-comparar"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1 id="h-comparar">Comparar dos municipios</h1>
<p class="lede">Elige dos municipios y verás sus cifras lado a lado, con una barra por indicador y el municipio que tiene el valor más alto. Es solo una comparación de cifras.</p><ul class="kpis" id="kp"></ul></div></section>
<section class="blk" id="comparar"><div class="wrap"><div class="bh"><div><p class="eyebrow">Comparar</p><h2 id="h-c">Dos municipios, cifra a cifra</h2></div><p class="src">Fuente: INE y otros organismos; cada indicador con su año abajo, en Fuentes y licencias.</p></div>
<div class="cmpbar"><div class="srch"><label for="qa"><span class="dotl" style="background:${COL.A}">A</span> Municipio A</label><input id="qa" type="search" list="dl" autocomplete="off" placeholder="Sevilla"></div>
<div class="srch"><label for="qb"><span class="dotl" style="background:${COL.B}">B</span> Municipio B</label><input id="qb" type="search" list="dl" autocomplete="off" placeholder="Zaragoza"></div><p class="msg" id="qm" role="status"></p></div>
<div class="cmpgrid"><div class="cmpbox"><div class="cr ch"><div class="cl">Indicador</div><div class="cv a"><b id="na"></b></div><div class="cv b"><b id="nb"></b></div><div class="cw">Valor más alto</div></div><div id="rows"></div></div>
<aside class="cmpside"><div class="mapbox gm" id="map"><div class="legend"><span><i class="dt" style="background:${COL.A};box-shadow:0 0 0 1px ${COL.A}"></i>A</span><span><i class="dt" style="background:${COL.B};box-shadow:0 0 0 1px ${COL.B}"></i>B</span></div></div><div class="card sm" id="side" aria-live="polite"></div></aside></div>
<p class="note">La longitud de cada barra es relativa a la mayor de las dos cifras de esa fila; las rayadas son valores negativos. El puesto es entre los municipios con dato en ese indicador. pp: diferencia entre dos porcentajes. «Sin dato» significa que la fuente no publica la cifra para ese municipio.</p></div></section>
<datalist id="dl">${ROWS.map((r) => `<option value="${esc(optName(r))}"></option>`).join('')}</datalist>`;
  const msg = $('qm');
  const go = (a, b) => { A = a; B = b; render(); history.pushState(null, '', '#m=' + a + '&c=' + b); };
  const sa = searchBox($('qa'), () => A, (c) => go(c, B), msg), sb = searchBox($('qb'), () => B, (c) => go(A, c), msg);
  mapv = mapView($('map'));
  addEventListener('themechange', () => { readTheme(); mapv.repaint(); }); // the theme button of the sidebar (shell/shell.js)
  page.sa = sa; page.sb = sb;
}

function render() {
  const ia = info(A), ib = info(B); page.sa.show(A); page.sb.show(B);
  document.title = `${ia.name} y ${ib.name}, comparación | España, municipio a municipio`;
  const kpi = (i, l) => `<li><span class="k-l">${l}: ${esc(i.name)}</span><span class="k-v">${grp(i.pop)}</span><span class="k-s">habitantes · ${esc(i.prov)}</span></li>`;
  $('kp').innerHTML = kpi(ia, 'A') + kpi(ib, 'B');
  $('qm').textContent = A === B ? 'Has elegido el mismo municipio dos veces: las dos columnas son iguales. Cambia uno de los dos para compararlos.' : '';
  $('na').textContent = ia.name; $('nb').textContent = ib.name;
  $('rows').innerHTML = ['population'].concat(KEYS).map((k, n) => {
    const a = valOf(A, k), b = valOf(B, k), both = a != null && b != null, mx = both ? Math.max(Math.abs(a), Math.abs(b)) : Math.abs(a ?? b ?? 0);
    const same = both && fmtV(k, a) === fmtV(k, b), win = !both ? 'Falta algún dato' : same ? 'Igual' : `${esc(a > b ? ia.name : ib.name)} <small>${fmtD(k, Math.abs(a - b))}</small>`;
    const rk = (c) => { const r = rankOf(c, k); return r ? `puesto ${grp(r.rank)} de ${grp(r.n)}` : ''; };
    return `<div class="cr${n === 0 ? ' pop' : ''}"><div class="cl">${esc(IND[k].label)}<small>${esc(IND[k].unit)} · ${IND[k].year}</small></div>
<div class="cv a"><small class="nm">${esc(ia.name)}</small><b>${fmtV(k, a)}</b>${a != null && both ? bar(a, mx) : ''}<small>${rk(A)}</small></div><div class="cv b"><small class="nm">${esc(ib.name)}</small><b>${fmtV(k, b)}</b>${b != null && both ? bar(b, mx) : ''}<small>${rk(B)}</small></div><div class="cw">${win}</div></div>`;
  }).join('');
  $('side').innerHTML = `<p class="name sm">${link(ia)} y ${link(ib)}</p><p class="meta">${esc(ia.prov)}, ${esc(ia.ccaa)} · ${grp(ia.pop)} habitantes<br>${esc(ib.prov)}, ${esc(ib.ccaa)} · ${grp(ib.pop)} habitantes</p>`
    + (A === B ? '<p class="msg2" role="status">Has elegido el mismo municipio dos veces: las dos columnas son iguales. Cambia uno de los dos para compararlos.</p>' : '')
    + `<p class="muted" style="font-size:13px;margin:10px 0 0">Cada nombre abre la ficha de su municipio.</p>`;
  shell.setMunicipality(A);
  mapv.set([{ code: A, label: 'A', tip: ia.name + ' (' + ia.prov + ')' }, { code: B, label: 'B', tip: ib.name + ' (' + ib.prov + ')' }]);
}

function footer() {
  const src = [...new Set(['population'].concat(KEYS).map((k) => IND[k].source))];
  $('foot').innerHTML = `<h2>Fuentes y licencias</h2><ul><li>${esc(S.meta.sources)}</li>${src.map((x) => `<li>${esc(x)}</li>`).join('')}<li>${esc(S.meta.shapes_note)} Las marcas A y B del mapa están en el centro de cada municipio (límites municipales de Eurostat GISCO).</li></ul>
<p>Elaboración propia con datos del INE y otros organismos; el INE no participa ni respalda este mapa. Solo cifras agregadas por municipio, sin datos de personas.</p>`;
  $('fuentes').hidden = false;
}

function onNav() { const h = location.hash.replace(/^#/, ''), q = new URLSearchParams(h); if (!q.has('m') && !q.has('c') && h) return; const p = pairFromHash(); if (p.a !== A || p.b !== B) { A = p.a; B = p.b; render(); } }

async function boot() {
  try { S = await getJSON('../data/simple.json'); }
  catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se han podido cargar los datos (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try {
    prepare(); page(); footer();
    const pm = {}; Object.keys(PROV).forEach((c) => (pm[c] = PROV[c].name));
    shell.setRows(ROWS, pm); shell.onPick((code) => { if (IDX[code] == null) return; A = code; render(); history.pushState(null, '', '#m=' + A + '&c=' + B); });
    const p = pairFromHash(); A = p.a; B = p.b; render();
    addEventListener('popstate', onNav); addEventListener('hashchange', onNav);
  } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se ha podido mostrar la comparación (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; }
}
boot();

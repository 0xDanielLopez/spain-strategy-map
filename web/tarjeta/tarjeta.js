// Tarjeta de municipio (web/tarjeta.html#m=<código INE>): a 1080 x 1350 image with the silhouette, a position map and six figures, each with its percentile bar.
// Outline: data/silueta/<province>.json (GISCO LAU 2024 1:1M, Albers like the shapes of simple.json, unit 0,01 km), only the province of the card.
// Data: data/simple.json (shapes, municipalities, indicators, nation, provinces). Version of the data = the page's own d= (tarjeta.js?v=N&d=D -> data/simple.json?v=D),
// the same D the map page uses, so the browser cache is shared. Only aggregates per municipality; no data about people.
import { buildSearchIndex, bestMatch } from '../simple/search.js?v=1';
import { shell } from '../shell/shell.js?v=1';
// Theme: the CARD (the canvas that is downloaded and its on-screen preview) keeps its light design in both themes, so the shared image never
// depends on the theme of whoever made it. That is why the colours below are fixed on purpose and are not read from CSS variables.
// Everything around the card (panel, buttons, table, page) follows the theme through the CSS variables of the shell.
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const dec = (n, d) => { const [a, b] = Math.abs(n).toFixed(d).split('.'); return (n < 0 ? '-' : '') + grp(a) + (b ? ',' + b : ''); };
const SITE = '0xdaniellopez.github.io/spain-strategy-map';
const SRC_CARD = 'Fuente: INE y otras; ver la web';
const SRC_IMG = 'Fuente: INE y otras. Límites: Eurostat GISCO, © EuroGeographics (uso no comercial).';
const SIL_V = '1'; // version of data/silueta/*.json (own, apart from the data version d= of simple.json)
const DEFAULT = '41091';
const KEYS = ['income', 'unemployment', 'age_mean', 'density', 'elderly', 'foreign', 'poverty', 'higher_education', 'growth', 'gini'];
const PREF = ['population', 'income', 'age_mean', 'unemployment', 'density', 'elderly'];
const KPI_KEYS = ['population', 'income', 'unemployment', 'age_mean'];

let SIDX, SI, M, ROWS, IDX, IND, NAT, POP_TOTAL, code = DEFAULT, ctx, cv, msg, q, byOpt;
const SORTED = {};

// ---- data: the same shape the design mock-up read (rows: code, name, province, ccaa, population, then KEYS)
function prepare() {
  const ix = {}; SI.munis.cols.forEach((c, i) => (ix[c] = i));
  const prov = {}; SI.provinces.forEach((p) => (prov[p.code] = { name: p.name, ccaa: p.ccaa, ccaa_name: p.ccaa_name }));
  ROWS = SI.munis.rows.map((r) => [r[ix.code], r[ix.name], r[ix.province], r[ix.ccaa], r[ix.population]].concat(KEYS.map((k) => r[ix[k]])));
  M = { w: SI.shapes.w, h: SI.shapes.h, shapes: SI.shapes.munis, cent: SI.munis_centroid, prov };
  IDX = {}; ROWS.forEach((r, i) => (IDX[r[0]] = i));
  IND = { population: { label: 'Población (2026)', format: 'int', higher_is: 'neutral' } };
  SI.indicators.forEach((i) => { if (KEYS.includes(i.key)) IND[i.key] = i; });
  NAT = {}; KEYS.forEach((k) => (NAT[k] = SI.nation[k] ? SI.nation[k].value : null));
  POP_TOTAL = ROWS.reduce((a, r) => a + r[4], 0);
  shell.setRows(ROWS, Object.fromEntries(SI.provinces.map((p) => [p.code, p.name])));
  shell.onPick((c) => goTo(c));
  SIDX = buildSearchIndex(ROWS); byOpt = {}; ROWS.forEach((r) => (byOpt[optName(r).toLowerCase()] = r[0]));
}
const optName = (r) => `${r[1]} (${M.prov[r[2]].name})`;
const colOf = (k) => (k === 'population' ? 4 : 5 + KEYS.indexOf(k));
const valOf = (c, k) => (IDX[c] == null ? null : ROWS[IDX[c]][colOf(k)]);
const fmtV = (k, v) => { if (v == null) return 'sin dato'; const f = IND[k].format; return f === 'eur' ? grp(v) + ' €' : f === 'pct' ? dec(v, 1) + ' %' : f === 'years' ? dec(v, 1) + ' años' : f === 'dec1' ? dec(v, 1) : grp(v) + (f === 'int' && IND[k].unit ? ' ' + IND[k].unit : ''); };
// ranks: descending order of the values with data; rank 1 = the highest value
const sortedOf = (k) => SORTED[k] || (SORTED[k] = ROWS.map((r) => r[colOf(k)]).filter((v) => v != null).sort((a, b) => a - b));
function upper(a, v) { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] <= v) lo = m + 1; else hi = m; } return lo; }
function rankOf(c, k) { const v = valOf(c, k); if (v == null) return null; const a = sortedOf(k), lo = upper(a, v); return { rank: a.length - lo + 1, n: a.length, pct: 1 - (a.length - lo) / a.length }; }
const natPos = (k) => (NAT[k] == null ? null : upper(sortedOf(k), NAT[k]) / sortedOf(k).length);
function cmpNat(k, v) {
  if (k === 'population') { const p = v / POP_TOTAL * 100; return dec(p, p < 1 ? 2 : 1) + ' % de la población de España'; }
  const n = NAT[k]; if (n == null || v == null) return '';
  const near = Math.abs(v - n) < Math.abs(n) * 0.005 + 1e-9;
  return (near ? 'igual que España' : (v > n ? 'por encima de España' : 'por debajo de España')) + ' (' + fmtV(k, n) + ')';
}
// A figure with no data is kept in its place and says "sin dato": no bar, no rank.
function figData(c, k) {
  const v = valOf(c, k), r = rankOf(c, k);
  return { k, label: IND[k].label, v, txt: fmtV(k, v), rank: r, rankTxt: r ? 'puesto ' + grp(r.rank) + ' de ' + grp(r.n) : 'sin puesto', cmp: v == null ? '' : cmpNat(k, v), nat: NAT[k] == null ? null : fmtV(k, NAT[k]) };
}
const info = (c) => { const r = ROWS[IDX[c]], p = M.prov[r[2]]; return { code: c, name: r[1], pop: r[4], prov: p.name, ccaa: p.ccaa_name }; };
const cardUrl = (c) => SITE + '/municipio.html#m=' + c;
const slug = (s) => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

// ---- silhouette and position map (canvas)
const bbOf = (c) => { const n = (M.shapes[c] || '').match(/-?\d+(?:\.\d+)?/g) || [], xs = [], ys = []; n.forEach((v, j) => (j % 2 ? ys : xs).push(+v)); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
// Real outline of one municipality: the province file is fetched the first time and kept. Until it arrives (or if it fails) the card
// draws the coarse shape of simple.json without scale bar or area, and draws again when the file is there.
const SIL = {}, SILQ = {};
function silFile(c) {
  const p = c.slice(0, 2);
  if (!SIL[p]) SIL[p] = fetch(new URL('../data/silueta/' + p + '.json?v=' + SIL_V, import.meta.url)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).catch(() => null);
  return SIL[p];
}
function silRings(c, f) {
  if (SILQ[c]) return SILQ[c]; const e = f && f.m && f.m[c]; if (!e) return null;
  const g = e[1], re = /M(-?\d+) (-?\d+)l([^z]*)z/g; let m, x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  while ((m = re.exec(g))) { let x = +m[1], y = +m[2]; const n = m[3].split(' ').map(Number); x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); for (let i = 0; i + 1 < n.length; i += 2) { x += n[i]; y += n[i + 1]; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); } }
  return (SILQ[c] = { path: new Path2D(g), bb: [x0, y0, x1, y1], km2: e[0], unit: f.unit_km });
}
const silReady = (c) => silFile(c).then((f) => silRings(c, f));
function drawSil(c, x, y, w, h, fill, stroke) {
  const R = SILQ[c]; if (R) return drawReal(R, x, y, w, h, fill, stroke);
  if (!M.shapes[c]) return; const [x0, y0, x1, y1] = bbOf(c), bw = Math.max(x1 - x0, 1e-3), bh = Math.max(y1 - y0, 1e-3), s = Math.min(w / bw, h / bh);
  ctx.save(); ctx.translate(x + (w - bw * s) / 2 - x0 * s, y + (h - bh * s) / 2 - y0 * s); ctx.scale(s, s); const p = new Path2D(M.shapes[c]);
  ctx.fillStyle = fill; ctx.fill(p); if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 2 / s; ctx.lineJoin = 'round'; ctx.stroke(p); } ctx.restore();
}
// Scale bar in km (the projection is equal-area: lengths are exact within about 1 %) and the area of the municipality (GISCO, 1 decimal).
function drawReal(R, x, y, w, h, fill, stroke) {
  const [x0, y0, x1, y1] = R.bb, bw = Math.max(x1 - x0, 1), bh = Math.max(y1 - y0, 1), fh = h - 50, s = Math.min(w / bw, fh / bh);
  ctx.save(); ctx.translate(x + (w - bw * s) / 2 - x0 * s, y + (fh - bh * s) / 2 - y0 * s); ctx.scale(s, s);
  ctx.fillStyle = fill; ctx.fill(R.path, 'evenodd'); if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 2 / s; ctx.lineJoin = 'round'; ctx.stroke(R.path); } ctx.restore();
  const pxkm = s / R.unit, nice = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100], L = nice.filter((n) => n * pxkm <= bw * s * 0.5 && n * pxkm <= 300).pop() || nice[0], bx = x + (w - bw * s) / 2, by = y + h - 22;
  ctx.fillStyle = INK; ctx.fillRect(bx, by, L * pxkm, 5); ctx.fillRect(bx, by - 7, 3, 19); ctx.fillRect(bx + L * pxkm - 3, by - 7, 3, 19);
  const sx = bx + L * pxkm + 14, sw = fitText(dec(L, L < 0.1 ? 2 : L < 1 ? 1 : 0) + ' km', sx, by + 6, 120, 22, '600', INK);
  // the area takes what the scale label leaves free (it shrinks instead of running into it); one decimal, as the source has (two below 0.1 km², where GISCO gives two)
  fitText('Superficie ' + dec(R.km2, R.km2 < 0.1 ? 2 : 1) + ' km²', x + w, by + 6, Math.min(300, x + w - (sx + width(dec(L, L < 0.1 ? 2 : L < 1 ? 1 : 0) + ' km', sw, '600') + 24)), 24, '700', DARK, 'right');
}
let MINI = null;
function drawMini(c, x, y, w, base, dot) {
  const h = w * M.h / M.w; if (!MINI) MINI = ROWS.map((r) => (M.shapes[r[0]] ? new Path2D(M.shapes[r[0]]) : null));
  const s = w / M.w; ctx.save(); ctx.translate(x, y); ctx.scale(s, s); ctx.fillStyle = base; MINI.forEach((p) => p && ctx.fill(p));
  ctx.setLineDash([5 / s, 4 / s]); ctx.strokeStyle = '#aeb8b4'; ctx.lineWidth = 1.5 / s; ctx.beginPath(); ctx.roundRect(558, 712, 428, 200, 8); ctx.stroke(); ctx.setLineDash([]);
  const p = M.cent[c]; if (p) { ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(p[0], p[1], 20, 0, 7); ctx.fill(); ctx.fillStyle = dot; ctx.beginPath(); ctx.arc(p[0], p[1], 13, 0, 7); ctx.fill(); }
  ctx.restore(); return h;
}

// ---- text primitives
const FONT = '"Segoe UI",system-ui,-apple-system,sans-serif';
const font = (w, px) => `${w} ${px}px ${FONT}`;
function fitText(txt, x, y, maxW, px, w, color, align) { let s = px; ctx.font = font(w, s); while (ctx.measureText(txt).width > maxW && s > 10) { s -= 1; ctx.font = font(w, s); } ctx.fillStyle = color; ctx.textAlign = align || 'left'; ctx.fillText(txt, x, y); return s; }
const width = (txt, px, w) => { ctx.font = font(w, px); return ctx.measureText(txt).width; };
// Split a long name in two lines: at " / " when it has one, else at the space nearest to the middle.
function splitName(txt) {
  const k = txt.indexOf(' / '); if (k > 0) return [txt.slice(0, k + 2), txt.slice(k + 3)];
  let best = -1; for (let i = 0; i < txt.length; i++) if (txt[i] === ' ' && (best < 0 || Math.abs(i - txt.length / 2) < Math.abs(best - txt.length / 2))) best = i;
  return best < 0 ? [txt] : [txt.slice(0, best), txt.slice(best + 1)];
}
const rr = (x, y, w, h, r, fill) => { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); ctx.fillStyle = fill; ctx.fill(); };
function pctBar(x, y, w, h, p, natp, col) { rr(x, y, w, h, h / 2, '#e3e8e5'); rr(x, y, Math.max(h, w * p), h, h / 2, col); if (natp != null) { ctx.fillStyle = '#16211f'; ctx.fillRect(x + w * natp - 1.5, y - 4, 3, h + 8); } }
const INK = '#16211f', MUT = '#5b6b68', ACC = '#0f766e', DARK = '#0b4f49', ORG = '#cc7a22', LINE = '#dfe5e2';
const W = 1080, H = 1350;

function draw(i, figs) {
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, W, H); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H); ctx.fillStyle = DARK; ctx.fillRect(0, 0, W, 8);
  const prov = 'Provincia de ' + i.prov + ', ' + i.ccaa;
  if (width(i.name, 84, '700') <= W - 120) { fitText(i.name, 60, 112, W - 120, 84, '700', INK); fitText(prov, 60, 158, W - 120, 30, '400', MUT); }
  else { const [a, b] = splitName(i.name); fitText(a, 60, 86, W - 120, 56, '700', INK); if (b) fitText(b, 60, 140, W - 120, 56, '700', INK); fitText(prov, 60, 178, W - 120, 26, '400', MUT); }
  rr(60, 190, W - 120, 470, 20, '#eef1ed'); drawSil(i.code, 100, 215, 600, 430, ACC, '#fff');
  const mw = 260; drawMini(i.code, W - 60 - mw - 20, 215, mw, '#c9d3cf', ORG);
  fitText('Posición en España', W - 60 - mw - 20, 215 + mw * M.h / M.w + 26, mw, 20, '400', MUT);
  const y0 = 700, rh = 88;
  figs.forEach((f, n) => {
    const y = y0 + n * rh; fitText(f.label, 60, y + 24, 640, 24, '400', MUT); fitText(f.txt, W - 60, y + 30, 360, 36, '700', f.v == null ? MUT : INK, 'right');
    if (f.rank) { pctBar(60, y + 44, 720, 14, f.rank.pct, natPos(f.k), ACC); fitText(f.rankTxt, W - 60, y + 60, 230, 21, '600', ACC, 'right'); }
    else { fitText('sin puesto', W - 60, y + 60, 230, 21, '400', MUT, 'right'); }
  });
  fitText('La barra llena es el puesto entre los municipios con dato; la marca negra es España.', 60, y0 + 6 * rh + 4, W - 120, 20, '400', MUT);
  ctx.fillStyle = LINE; ctx.fillRect(60, H - 84, W - 120, 1); fitText(SRC_IMG, 60, H - 48, W - 120, 20, '400', MUT); fitText(cardUrl(i.code), 60, H - 18, W - 120, 22, '600', ACC);
}

// ---- page
const kpi = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
const bh = (num, title, id, src) => `<div class="bh"><div><p class="eyebrow">${num}</p><h2 id="${id}">${esc(title)}</h2></div><p class="src">${esc(src)}</p></div>`;
const WHAT = ['Nombre, provincia y comunidad.', 'Contorno real con barra de escala y superficie, y mini mapa con la posición.', 'Seis cifras en lista, cada una con su barra de percentil.', 'La marca negra de la barra es el valor de España.', 'Fuente y dirección de la web con el municipio.'];

function page() {
  $('app').innerHTML = `<section class="band" aria-labelledby="h-tarjeta"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1 id="h-tarjeta">La tarjeta de tu municipio</h1>
<p class="lede">Busca un municipio y tendrás una imagen con sus cifras principales, su puesto entre los ${grp(ROWS.length)} municipios y su comparación con España. Descárgala o compártela.</p><ul class="kpis" id="kp"></ul></div></section>
<section class="blk" id="tarjeta"><div class="wrap">${bh('1 · Tarjeta', 'Tarjeta vertical (1080 x 1350 px)', 'h-t', SRC_CARD)}
<div class="tgrid"><div class="tctl"><label for="q">Municipio (escribe el nombre y elige)</label><input id="q" type="search" list="dl" autocomplete="off" placeholder="Sevilla"><datalist id="dl"></datalist><p class="msg" id="msg" role="status"></p>
<div class="tbtn"><button type="button" id="dl-png">Descargar PNG</button><button type="button" id="share" class="sec">Compartir</button></div><p class="url" id="url"></p>
<h3>Qué lleva la tarjeta</h3><ul class="lst">${WHAT.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
<h3>Cómo se lee el puesto</h3><p class="muted" style="font-size:14px">El puesto 1 es el valor más alto entre los municipios con dato en ese indicador. Si un municipio no tiene dato en un indicador, la tarjeta lo dice y no dibuja barra ni puesto.</p></div>
<div class="tstage v"><canvas id="cv" width="${W}" height="${H}" role="img" aria-label="Tarjeta del municipio"></canvas></div></div></div></section>
<section class="blk alt" id="cifras"><div class="wrap">${bh('2 · Cifras', 'Las cifras de la tarjeta, en texto', 'h-c', 'Fuente: INE y otras; ver las fuentes al pie')}<div class="tw"><table class="mtab" id="tb"></table></div></div></section>`;
  $('dl').innerHTML = ROWS.map((r) => `<option value="${esc(optName(r))}"></option>`).join('');
  cv = $('cv'); ctx = cv.getContext('2d'); msg = $('msg'); q = $('q');
  q.addEventListener('change', onSearch);
  q.addEventListener('focus', () => q.select());
  $('dl-png').onclick = download; $('share').onclick = share;
}
function footer() {
  $('foot').innerHTML = `<h2>Fuentes y licencias</h2><ul><li>${esc(SI.meta.sources)}</li><li>${esc(SI.meta.shapes_note)} El contorno es el límite municipal de Eurostat GISCO (LAU 2024, 1:1 millón), © EuroGeographics, uso no comercial; la superficie es la de Eurostat GISCO, redondeada a 1 decimal.</li></ul><p>Elaboración propia con datos del INE y otros organismos; el INE no participa ni respalda este mapa. Solo cifras agregadas por municipio, sin datos de personas.</p>`;
  $('foot').parentElement.hidden = false;
}

function render() {
  const i = info(code), figs = PREF.map((k) => figData(code, k));
  shell.setMunicipality(code); q.value = optName(ROWS[IDX[code]]); $('url').textContent = 'https://' + cardUrl(code);
  document.title = 'Tarjeta de ' + i.name + ' | España, municipio a municipio';
  draw(i, figs);
  if (!SILQ[code]) { const c = code; silReady(c).then((R) => { if (R && code === c) draw(info(c), PREF.map((k) => figData(c, k))); }); } // the real outline arrives: draw the card again
  cv.setAttribute('aria-label', 'Tarjeta de ' + i.name + ': ' + figs.map((f) => f.label + ' ' + f.txt + (f.rank ? ', ' + f.rankTxt : '')).join('; '));
  $('kp').innerHTML = KPI_KEYS.map((k) => { const v = valOf(code, k); return v == null ? kpi(IND[k].label, 'sin dato', 'este municipio no tiene dato') : kpi(IND[k].label, fmtV(k, v), k === 'population' ? i.prov + ', ' + i.ccaa : figData(code, k).rankTxt); }).join('');
  $('tb').innerHTML = '<thead><tr><th>Indicador</th><th class="num">' + esc(i.name) + '</th><th class="num">Puesto</th><th class="num">España</th></tr></thead><tbody>' + figs.map((f) => `<tr><td>${esc(f.label)}</td><td class="num">${esc(f.txt)}</td><td class="num">${esc(f.rank ? f.rankTxt : 'sin dato')}</td><td class="num">${esc(f.nat || (f.k === 'population' ? f.cmp : ''))}</td></tr>`).join('') + '</tbody>';
}
function codeFromHash() { const c = new URLSearchParams(location.hash.slice(1)).get('m'); return c && IDX[c] != null ? c : DEFAULT; }
function onNav() { const h = location.hash.slice(1); if (h && !new URLSearchParams(h).has('m')) return; const c = codeFromHash(); if (c !== code) { code = c; msg.textContent = ''; render(); } }
function onSearch() {
  const v = q.value.trim().toLowerCase(); let c = byOpt[v];
  if (!c && v) c = bestMatch(ROWS, SIDX, v);
  if (!c) { msg.textContent = 'No encuentro ese municipio. Elige uno de la lista.'; return; }
  msg.textContent = ''; goTo(c);
}
function goTo(c) {
  if (IDX[c] == null) return; msg.textContent = ''; if (c === code) { render(); return; }
  code = c; render(); try { history.pushState(null, '', '#m=' + c); } catch (_) { /* file:// or blocked */ }
}
const blob = () => new Promise((res) => cv.toBlob(res, 'image/png'));
const fname = () => 'tarjeta-' + slug(info(code).name) + '.png';
async function download() { await silReady(code); const b = await blob(), a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = fname(); document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); msg.textContent = 'Imagen descargada: ' + fname(); }
async function share() {
  await silReady(code); const url = 'https://' + cardUrl(code), b = await blob(), file = new File([b], fname(), { type: 'image/png' });
  try {
    if (navigator.canShare && navigator.canShare({ files: [file] })) { await navigator.share({ files: [file], title: 'España, municipio a municipio: ' + info(code).name, url }); msg.textContent = ''; return; }
    await navigator.clipboard.writeText(url); msg.textContent = 'Enlace copiado: ' + url;
  } catch (e) { msg.textContent = e && e.name === 'AbortError' ? '' : 'No se pudo compartir ni copiar. Enlace: ' + url; }
}

(async function init() {
  try { SI = await getJSON('../data/simple.json'); }
  catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se han podido cargar los datos de la tarjeta (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try {
    prepare(); code = codeFromHash(); page(); footer(); render();
    addEventListener('popstate', onNav); addEventListener('hashchange', onNav);
  } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se ha podido mostrar la tarjeta (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; }
})();

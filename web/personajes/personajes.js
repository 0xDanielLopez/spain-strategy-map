// Personajes (web/personajes.html#m=<código INE>): people with a Wikipedia article born in each municipality (canvas map coloured by how many are listed) and, beside it, the card with their names.
// Data: data/simple.json (shapes, municipalities, provinces) and data/personajes.json (Wikidata, CC0). Both carry the data version of the page
// (personajes.js?v=N&d=D -> data/x.json?v=D), the same D the map page uses, so the browser cache is shared.
// Guard: only name, years, occupation, link to Wikipedia and the number of Wikipedias ("fama"); no photos, nothing new about people. The names come from the JSON, none is written here.
import { shell } from '../shell/shell.js?v=1';
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const dateEs = (iso) => { const [y, m, d] = String(iso).split('-'); return `${+d}-${+m}-${y}`; };

let SI, P, M, ROWS, IDX, PATHS, PROV, CCN, AGG, CCA, ST;
const WIKI = 'https://es.wikipedia.org/wiki/';
const FAMA = 'Fama = número de Wikipedias con artículo';
// Colours come from the CSS variables (light values = the old literals, dark ones in personajes.css) and are read again on 'themechange'.
const cssVar = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
const CNT_PAL = ['#ebe8df', '#e6f2ef', '#b7dcd5', '#7fbfb5', '#3f958a', '#0b4f49'];
const TH = {};
function readTheme() {
  CNT_PAL[0] = cssVar('--pers-0', '#ebe8df');
  [1, 2, 3, 4, 5].forEach((n, i) => (CNT_PAL[n] = cssVar('--seq-' + n, ['#e6f2ef', '#b7dcd5', '#7fbfb5', '#3f958a', '#0b4f49'][i])));
  Object.assign(TH, { out: cssVar('--pers-out', '#f2f0ea'), inset: cssVar('--inset', '#aeb8b4'), label: cssVar('--muted', '#6b7773'), line: cssVar('--edge-2', 'rgba(255,255,255,.55)'), sel: cssVar('--ink', '#16211f') });
}
readTheme();
const FONT13 = '600 13px Geist,"Segoe UI",system-ui,sans-serif';
const CNT_LAB = ['ninguno', '1', '2', '3-4', '5-9', '10 (tope del fichero)'];
const INSETS = [{ code: '51001', name: 'Ceuta', box: [186, 806, 120, 96] }, { code: '52001', name: 'Melilla', box: [318, 806, 120, 96] }];
const KIN = 11;
const GG = { s: 1, ox: 0, oy: 0, w: 0, h: 0, dpr: 1 };

// ---- text and sources
const SRC_WD = () => 'Wikidata, ' + dateEs(P.meta.query_date);
const srcLine = (k) => k === 'both'
  ? 'Fuente: ' + SRC_WD() + '; límites de Eurostat GISCO. Licencias: ' + P.meta.license + '; © EuroGeographics (uso no comercial).'
  : 'Fuente: ' + SRC_WD() + '. Licencia: ' + P.meta.license + '.';
const kpi = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
const bh = (num, title, id, src) => `<div class="bh"><div><p class="eyebrow">${num}</p><h2 id="${id}">${esc(title)}</h2></div><p class="src">${esc(src)}</p></div>`;
const kv = (a) => `<ul class="kv">${a.map(([l, v]) => `<li><span>${esc(l)}</span><b>${v}</b></li>`).join('')}</ul>`;

// ---- people: q = [qid, name, birth, death, occupation, n_wikipedias, eswiki_title(, municipality code)]
const yrs = (q) => { const y = (v) => (v == null ? '' : v < 0 ? Math.abs(v) + ' a. C.' : String(v)); if (q[2] == null && q[3] == null) return 'sin años'; return q[3] == null ? 'n. ' + y(q[2]) : (q[2] == null ? '?' : y(q[2])) + ' - ' + y(q[3]); };
const pName = (q) => (q[6] ? `<a href="${WIKI}${encodeURIComponent(q[6])}" target="_blank" rel="noopener">${esc(q[1])}</a>` : esc(q[1]));
const personLi = (q, o = {}) => `<li class="pl"><b>${pName(q)}</b> <span class="muted">${esc(yrs(q))}</span>${q[4] ? `<span class="muted pers-o">${esc(q[4])}</span>` : ''}<span class="fama-n" title="${esc(FAMA)}">${grp(q[5])}</span>${o.muni && q[7] ? ` <button class="lk" data-c="${q[7]}">${esc(muniName(q[7]))}</button>` : ''}</li>`;

// ---- municipalities
const muniName = (c) => (IDX[c] != null ? ROWS[IDX[c]][1] : c);
const muniPop = (c) => (IDX[c] != null ? ROWS[IDX[c]][4] : 0);
const provOf = (c) => PROV[ROWS[IDX[c]][2]];
const ccaaOf = (c) => ROWS[IDX[c]][3];
const countOf = (c) => (P.munis[c] ? P.munis[c].length : 0);
const cntClass = (n) => (n <= 0 ? 0 : n === 1 ? 1 : n === 2 ? 2 : n <= 4 ? 3 : n <= 9 ? 4 : 5);
const listFor = (scope, code) => (scope === 'es' ? P.national : scope === 'ccaa' ? (P.ccaa[code] || []) : (P.munis[code] || []));
const ccaaOptions = () => Object.entries(CCN).sort((a, b) => a[1].localeCompare(b[1], 'es'));
const optHtml = (a, sel) => a.map(([k, n]) => `<option value="${k}"${k === sel ? ' selected' : ''}>${esc(n)}</option>`).join('');
const inScope = (c) => ST.scope === 'es' || ccaaOf(c) === ST.cc;
const fillOf = (i) => { const c = ROWS[i][0]; return inScope(c) ? CNT_PAL[cntClass(countOf(c))] : TH.out; };
const scopeName = () => (ST.scope === 'es' ? 'España' : CCN[ST.cc]);

// Rows of the comunidad table: bar = % of the comunidad's municipios with at least one person listed (no names here). key 'name' = A-Z, 'pct' = highest first.
const ccaaSorted = (k) => CCA.slice().sort(k === 'pct' ? (a, b) => b.pct - a.pct || a.name.localeCompare(b.name, 'es') : (a, b) => a.name.localeCompare(b.name, 'es'));
const ccaaRows = (k) => ccaaSorted(k).map((r) => `<tr class="clk" data-cc="${r.code}" tabindex="0"><td>${esc(r.name)}</td><td class="num">${grp(r.munis)}</td><td class="num">${grp(r.personas)}</td><td class="bar"><div class="track" title="${grp(r.munis)} de ${grp(r.total)} municipios"><i style="width:${r.pct ? Math.max(1, r.pct) : 0}%"></i></div><span class="pct">${r.pct.toLocaleString('es-ES', { maximumFractionDigits: 0 })} %</span></td></tr>`).join('');

function prepare() {
  const c = SI.munis.cols, iPop = c.indexOf('population');
  ROWS = SI.munis.rows.map((r) => [r[0], r[1], r[c.indexOf('province')], r[c.indexOf('ccaa')], r[iPop]]);
  IDX = {}; ROWS.forEach((r, i) => (IDX[r[0]] = i));
  PROV = Object.fromEntries(SI.provinces.map((p) => [p.code, { name: p.name, ccaa: p.ccaa, ccaa_name: p.ccaa_name }]));
  CCN = {}; SI.provinces.forEach((p) => (CCN[p.ccaa] = p.ccaa_name));
  const byC = {}, tot = {}, mc = Object.keys(P.munis);
  ROWS.forEach((r) => (tot[r[3]] = (tot[r[3]] || 0) + 1));
  let entradas = 0;
  mc.forEach((code) => { if (IDX[code] == null) return; const l = P.munis[code], a = byC[ccaaOf(code)] || (byC[ccaaOf(code)] = { munis: 0, personas: 0 }); a.munis++; a.personas += l.length; entradas += l.length; });
  AGG = { entradas, full: mc.filter((code) => P.munis[code].length === 10).length };
  CCA = Object.entries(CCN).map(([k, n]) => ({ code: k, name: n, munis: (byC[k] || {}).munis || 0, total: tot[k] || 0, pct: tot[k] ? ((byC[k] || {}).munis || 0) / tot[k] * 100 : 0, personas: (byC[k] || {}).personas || 0 })).sort((a, b) => a.name.localeCompare(b.name, 'es'));
}

function footer() {
  const c = P.meta.counts, t = P.meta.thresholds;
  $('foot').innerHTML = `<h2>Fuentes y licencias</h2><ul>
<li><b>Wikidata</b>, consulta del ${esc(dateEs(P.meta.query_date))}. Licencia ${esc(P.meta.license)}. <a href="${esc(P.meta.url)}" rel="noopener">${esc(P.meta.url)}</a></li>
<li><b>Límites municipales</b>: Eurostat GISCO, © EuroGeographics (uso no comercial). Población: INE, elaboración propia con datos extraídos del sitio web del INE; el INE no participa ni respalda este mapa.</li></ul>
<h3>Cómo se cuenta</h3><ul class="omit"><li>${esc(P.meta.note)}.</li>
<li><b>Fama.</b> ${esc(P.meta.fame)}</li>
<li><b>Umbrales.</b> Fallecidos: al menos ${t.deceased_min_wikipedias} Wikipedias. Vivos: al menos ${t.living_min_wikipedias} Wikipedias y ${t.living_min_age} años; hay ${grp(c.living)}.</li>
<li><b>Tope por municipio.</b> El fichero lista como máximo 10 personas por municipio: son ${grp(c.listed_in_municipalities)} entradas, no las ${grp(c.people)} personas (${grp(c.municipalities)} municipios con alguna).</li>
<li><b>Lugar de nacimiento.</b> ${esc(P.meta.via_p131)} Hay ${grp(c.unknown_code)} personas sin código de municipio y ${grp(c.several_places)} con varios lugares de nacimiento.</li></ul>
<h3>Lo que no está en los datos</h3><ul class="omit"><li>Fotos, direcciones y cualquier dato nuevo de personas: aquí solo van el nombre, los años, el oficio, el enlace a Wikipedia y la fama.</li><li>Personas vivas con menos de ${t.living_min_wikipedias} Wikipedias.</li></ul>
<p>Los nombres son los de personas con artículo en Wikipedia; el nombre enlaza a ese artículo. Aquí solo se cuentan, sin valoración.</p>`;
  $('fuentes').hidden = false;
}

function page() {
  const C = P.meta.counts, T = P.meta.thresholds, sumM = CCA.reduce((a, r) => a + r.munis, 0), sumP = CCA.reduce((a, r) => a + r.personas, 0);
  const capNote = `Hay hasta 10 personajes por municipio en el fichero: las ${grp(C.listed_in_municipalities)} entradas listadas no son el total de personas (${grp(C.people)}).`;
  $('app').innerHTML = `<section class="band" aria-labelledby="h-personajes"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1 id="h-personajes">Personajes</h1>
<p class="lede">Personas con artículo en Wikipedia nacidas en cada municipio. Elige un municipio en el mapa y verás quiénes son, con sus años y su oficio. Solo se cuentan y se nombran, sin valoración.</p>
<ul class="kpis">${kpi('Personas', grp(C.people), 'con lugar de nacimiento en España, Wikidata')
  + kpi('Municipios con alguna', grp(C.municipalities), 'de ' + grp(ROWS.length) + ' municipios')
  + kpi('Vivas', grp(C.living), 'al menos ' + T.living_min_wikipedias + ' Wikipedias y ' + T.living_min_age + ' años')
  + kpi('Entradas listadas', grp(AGG.entradas), 'hasta 10 por municipio en el fichero')
  + kpi('Municipios en el tope', grp(AGG.full), 'con 10 personajes en el fichero')}</ul></div></section>
<section class="blk" id="mapa" aria-labelledby="h-m"><div class="wrap">${bh('1 · Mapa', 'Personajes en el fichero, por municipio de nacimiento', 'h-m', srcLine('both'))}
<div class="scopebar chips" id="chips" role="group" aria-label="Alcance"><button class="chip" aria-pressed="true" data-s="es">España</button><button class="chip" aria-pressed="false" data-s="ccaa">Comunidad</button><select class="sel" id="ccsel" aria-label="Comunidad" hidden>${optHtml(ccaaOptions(), ST.cc)}</select></div>
<div class="mapgrid"><div class="mapbox" id="mapbox"><div class="legend" id="legend1"></div><div class="svgwrap" id="map1"><canvas id="cv" role="img" aria-label="Mapa de los municipios de España coloreado por personajes en el fichero"></canvas></div><div class="tip" id="tip" hidden></div></div>
<aside class="card" id="card" aria-live="polite"></aside></div>
<p class="note">${esc(capNote)} Los municipios en gris quedan fuera del alcance elegido.</p></div></section>
<section class="blk alt" id="comunidad" aria-labelledby="h-c"><div class="wrap">${bh('2 · Por comunidad', 'Qué parte de los municipios de cada comunidad tiene personajes', 'h-c', srcLine('wd'))}
<p class="cap">La barra es el porcentaje de municipios de la comunidad con al menos un personaje listado; las personas listadas son entradas (hasta 10 por municipio), no las ${grp(C.people)} personas. Pulsa una fila para verla en el mapa o el título de una columna para ordenar.</p>
<div class="tw"><table class="mtab" id="ctab"><thead><tr><th aria-sort="ascending"><button type="button" class="srt" data-k="name">Comunidad</button></th><th class="num">Municipios con personajes</th><th class="num">Personas listadas</th><th class="bar" aria-sort="none"><button type="button" class="srt" data-k="pct">% de municipios con personajes</button></th></tr></thead><tbody id="ctb">${ccaaRows('name')}</tbody><tfoot><tr><td>Total</td><td class="num">${grp(sumM)}</td><td class="num">${grp(sumP)}</td><td class="bar"></td></tr></tfoot></table></div></div></section>
<section class="blk" id="como" aria-labelledby="h-k"><div class="wrap">${bh('3 · Cómo se cuenta', 'Umbrales y límites del fichero', 'h-k', srcLine('wd'))}
<div class="twocol"><div class="fcard"><h3>Quién entra</h3>${kv([['Personas en total', grp(C.people)], ['Municipios con alguna', grp(C.municipalities) + ' de ' + grp(ROWS.length)], ['Fallecidas: al menos', T.deceased_min_wikipedias + ' Wikipedias'], ['Vivas: al menos', T.living_min_wikipedias + ' Wikipedias y ' + T.living_min_age + ' años'], ['Vivas en el fichero', grp(C.living)]])}</div>
<div class="fcard"><h3>Qué muestra cada lista</h3>${kv([['Municipio', 'hasta 10 personajes'], ['Provincia y comunidad', (listFor('ccaa', ST.cc).length || 15) + ' personajes'], ['España', P.national.length + ' (aquí, los 20 primeros)'], ['Orden', 'por fama']])}<p class="cap" style="margin-top:8px"><b>Fama.</b> ${esc(P.meta.fame)}</p></div></div></div></section>`;
}

// ---- canvas map (shapes in a 1000x919 box, Canarias already placed, Ceuta and Melilla enlarged in insets)
const bbOf = (code) => { const n = (M.munis[code] || '').match(/-?\d+(?:\.\d+)?/g) || [], xs = n.filter((_, j) => j % 2 === 0).map(Number), ys = n.filter((_, j) => j % 2 === 1).map(Number); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
const cv = () => $('cv');
function layout() { const r = $('map1').getBoundingClientRect(); GG.w = Math.max(1, r.width); GG.h = Math.max(1, r.height); GG.dpr = Math.min(devicePixelRatio || 1, 2); cv().width = Math.round(GG.w * GG.dpr); cv().height = Math.round(GG.h * GG.dpr); GG.s = Math.min(GG.w / M.w, GG.h / M.h); GG.ox = (GG.w - M.w * GG.s) / 2; GG.oy = (GG.h - M.h * GG.s) / 2; }
function draw() {
  if (!GG.w) layout(); const ctx = cv().getContext('2d'); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv().width, cv().height);
  ctx.setTransform(GG.dpr * GG.s, 0, 0, GG.dpr * GG.s, GG.dpr * GG.ox, GG.dpr * GG.oy);
  ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = TH.inset; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.roundRect(558, 712, 428, 200, 8); ctx.stroke(); ctx.restore();
  ctx.fillStyle = TH.label; ctx.font = FONT13; ctx.fillText('Canarias', 568, 730);
  ctx.lineWidth = 0.12; ctx.strokeStyle = TH.line;
  PATHS.forEach((p, i) => { if (!p) return; ctx.fillStyle = fillOf(i); ctx.fill(p); ctx.stroke(p); });
  INSETS.forEach((ins) => { const i = IDX[ins.code], [bx, by, bw, bh_] = ins.box; ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = TH.inset; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.roundRect(bx, by, bw, bh_, 8); ctx.stroke(); ctx.restore(); ctx.fillStyle = TH.label; ctx.font = FONT13; ctx.fillText(ins.name, bx + 10, by + 18);
    ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.fillStyle = fillOf(i); ctx.fill(PATHS[i]); ctx.restore(); });
  if (ST.sel) { const i = IDX[ST.sel], ins = INSETS.find((x) => x.code === ST.sel); ctx.strokeStyle = TH.sel; ctx.lineWidth = 1.8 / GG.s; ctx.stroke(PATHS[i]); if (ins) { ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.lineWidth = 1.8 / (KIN * GG.s); ctx.stroke(PATHS[i]); ctx.restore(); } }
}
let pick = null;
function buildPick() { const c = document.createElement('canvas'); c.width = Math.round(GG.w); c.height = Math.round(GG.h); const ctx = c.getContext('2d', { willReadFrequently: true }); ctx.imageSmoothingEnabled = false; ctx.setTransform(GG.s, 0, 0, GG.s, GG.ox, GG.oy); const col = (i) => `rgb(${(i + 1) & 255},${((i + 1) >> 8) & 255},${(i + 1) >> 16})`;
  PATHS.forEach((p, i) => { if (p) { ctx.fillStyle = col(i); ctx.fill(p); } });
  INSETS.forEach((ins) => { const i = IDX[ins.code]; ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.fillStyle = col(i); ctx.fill(PATHS[i]); ctx.restore(); }); pick = ctx; }
function pickAt(x, y) { if (!pick) buildPick(); for (const [dx, dy] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) { const px = Math.round(x + dx), py = Math.round(y + dy); if (px < 0 || py < 0 || px >= pick.canvas.width || py >= pick.canvas.height) continue; const d = pick.getImageData(px, py, 1, 1).data, n = d[0] | (d[1] << 8) | (d[2] << 16); if (n && d[3] === 255 && n - 1 < ROWS.length) return ROWS[n - 1][0]; } return null; }

function card() {
  const el = $('card'), li = (l, n) => `<ul class="pers">${l.map((q) => personLi(q, { muni: n })).join('')}</ul>`;
  if (!ST.sel) {
    const l = ST.scope === 'es' ? listFor('es').slice(0, 20) : listFor('ccaa', ST.cc);
    el.innerHTML = `<div class="name">${esc(scopeName())}</div><div class="meta">${ST.scope === 'es' ? 'Los ' + l.length + ' más famosos de España' : 'Los ' + l.length + ' más famosos de la comunidad'}</div><p class="m-sent">${esc(FAMA)}: el número junto a cada nombre. Toca un municipio del mapa para ver sus personajes.</p><h3>Por fama</h3>${li(l, true)}<p class="ciu-note">${esc(srcLine('wd'))}</p>`; return;
  }
  const l = listFor('muni', ST.sel), n = l.length, pv = provOf(ST.sel);
  el.innerHTML = `<div class="name">${esc(muniName(ST.sel))}</div><div class="meta">${esc(pv.name)} · ${esc(pv.ccaa_name)} · ${muniPop(ST.sel) ? grp(muniPop(ST.sel)) + ' habitantes' : 'población sin dato'}</div><div class="m-lab">Personajes en el fichero</div><div class="m-val">${n}</div><p class="m-sent">${n === 10 ? 'Hay hasta 10 por municipio en el fichero: este está en el tope, puede haber más.' : n ? 'Con artículo en Wikipedia y nacidos aquí.' : 'Ningún personaje en el fichero para este municipio.'}</p>${n ? li(l, false) : ''}<button class="xbtn" id="clr">Volver a ${esc(scopeName())}</button><p class="ciu-note">${esc(srcLine('wd'))}</p>`;
}
const legend = () => { $('legend1').innerHTML = '<span><b>Personajes en el fichero</b></span>' + CNT_PAL.map((c, i) => `<span><i style="background:${c}"></i>${CNT_LAB[i]}</span>`).join(''); };

// ---- state in the hash: #m=<INE code>. Plain anchors (#mapa, #comunidad...) leave the selection alone.
const hashCode = () => { const m = new URLSearchParams(location.hash.replace(/^#/, '')).get('m'); return m && IDX[m] != null ? m : null; };
function apply(c) { ST.sel = c; shell.setMunicipality(c); card(); draw(); }
function select(c) {
  if (c === ST.sel) return;
  try { history.pushState(null, '', c ? '#m=' + c : location.pathname + location.search); } catch (_) { /* file:// or blocked: state stays in memory */ }
  apply(c);
}
function onNav() {
  const h = location.hash.replace(/^#/, '');
  if (new URLSearchParams(h).has('m')) apply(hashCode());
  else if (!h) apply(null);
}
// .tnav anchors: scroll + focus WITHOUT touching location.hash (it holds #m=<code>); hrefs stay for no-JS.
document.querySelector('.tnav')?.addEventListener('click', (e) => {
  const a = e.target.closest('a[href^="#"]'), t = a && document.getElementById(a.getAttribute('href').slice(1));
  if (!t || t.hidden) return;
  e.preventDefault();
  t.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  if (!t.hasAttribute('tabindex')) t.setAttribute('tabindex', '-1');
  t.focus({ preventScroll: true });
});
function setScope(s, cc) {
  ST.scope = s; if (cc) ST.cc = cc;
  document.querySelectorAll('#chips .chip').forEach((x) => x.setAttribute('aria-pressed', x.dataset.s === s));
  const sl = $('ccsel'); sl.hidden = s !== 'ccaa'; sl.value = ST.cc;
  document.querySelectorAll('#ctab tr.clk').forEach((r) => r.classList.toggle('sel', s === 'ccaa' && r.dataset.cc === ST.cc));
  if (ST.sel) select(null); else { card(); draw(); }
}

function wire() {
  const tip = $('tip'), box = $('mapbox'), loc = (e) => { const r = cv().getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  new ResizeObserver(() => { layout(); pick = null; draw(); }).observe($('map1'));
  cv().addEventListener('mousemove', (e) => { const c = pickAt(...loc(e)); if (!c) { tip.hidden = true; return; } const n = countOf(c), b = box.getBoundingClientRect(); tip.innerHTML = `<b>${esc(muniName(c))}</b><span>${n ? n + (n === 1 ? ' personaje' : ' personajes') + ' en el fichero' : 'ninguno en el fichero'}</span>`; tip.hidden = false; tip.style.left = Math.max(0, Math.min(e.clientX - b.left + 14, b.width - 200)) + 'px'; tip.style.top = e.clientY - b.top + 14 + 'px'; });
  cv().addEventListener('mouseleave', () => (tip.hidden = true));
  cv().addEventListener('click', (e) => select(pickAt(...loc(e))));
  $('card').addEventListener('click', (e) => { const b = e.target.closest('[data-c]'); if (b) select(b.dataset.c); if (e.target.id === 'clr') select(null); });
  $('chips').addEventListener('click', (e) => { const b = e.target.closest('button.chip'); if (b) setScope(b.dataset.s); });
  $('ccsel').addEventListener('change', (e) => setScope('ccaa', e.target.value));
  const row = (r) => { setScope('ccaa', r.dataset.cc); $('mapa').scrollIntoView({ behavior: 'smooth' }); };
  $('ctab').addEventListener('click', (e) => { const r = e.target.closest('tr.clk'); if (r) row(r); });
  $('ctab').addEventListener('keydown', (e) => { const r = e.target.closest('tr.clk'); if (r && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); row(r); } });
  $('ctab').addEventListener('click', (e) => {
    const b = e.target.closest('button.srt'); if (!b) return;
    $('ctb').innerHTML = ccaaRows(b.dataset.k);
    document.querySelectorAll('#ctab thead th').forEach((th) => { const o = th.querySelector('button.srt'); if (o) th.setAttribute('aria-sort', o === b ? (b.dataset.k === 'pct' ? 'descending' : 'ascending') : 'none'); });
    document.querySelectorAll('#ctab tr.clk').forEach((r) => r.classList.toggle('sel', ST.scope === 'ccaa' && r.dataset.cc === ST.cc));
  });
  addEventListener('themechange', () => { readTheme(); legend(); draw(); }); // the theme button of the sidebar (shell/shell.js)
  addEventListener('popstate', onNav);
  addEventListener('hashchange', onNav);
}

async function start() {
  try { [SI, P] = await Promise.all([getJSON('../data/simple.json'), getJSON('../data/personajes.json')]); }
  catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se han podido cargar los datos de personajes (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try {
    M = SI.shapes; prepare();
    ST = { scope: 'es', cc: ccaaOptions()[0][0], sel: null };
    page(); footer();
    PATHS = ROWS.map((r) => (M.munis[r[0]] ? new Path2D(M.munis[r[0]]) : null));
    INSETS.forEach((ins) => { const [x0, y0, x1, y1] = bbOf(ins.code), [bx, by, bw, bh_] = ins.box; ins.t = { tx: bx + bw / 2 - ((x0 + x1) / 2) * KIN, ty: by + 10 + (bh_ - 10) / 2 - ((y0 + y1) / 2) * KIN }; });
    ST.sel = hashCode();
    shell.setRows(ROWS, Object.fromEntries(SI.provinces.map((p) => [p.code, p.name])));
    shell.onPick((code) => { if (IDX[code] != null) { if (ST.scope === 'ccaa' && ccaaOf(code) !== ST.cc) setScope('es'); select(code); $('mapa').scrollIntoView({ block: 'start' }); } });
    shell.setMunicipality(ST.sel);
    readTheme(); layout(); legend(); card(); draw(); wire();
  } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se ha podido mostrar la página de personajes (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  window.personajes = { select, state: ST, get ready() { return !!ROWS; } };
}
start();

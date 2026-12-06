// Sueldos públicos (web/sueldos.html#m=<código INE>): the mayor's pay by municipality (canvas map) and, below, the legal cap by size and the other public pay tables.
// Data: data/simple.json (shapes + municipalities, mayor_pay / mayor_ded) and data/sueldos.json (groups, notes, aggregates). Both carry the data version of the page
// (sueldos.js?v=N&d=D -> data/x.json?v=D), the same D the map page uses, so the browser cache is shared.
// Guard: the mayor's pay is per town hall; ISPA publishes no names and none is added here.
import { shell } from '../shell/shell.js?v=1';
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const eur = (n) => grp(n) + ' €';
const med = (a) => { const s = [...a].sort((x, y) => x - y), n = s.length; return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2; };

let SI, S, M, G, SRC, AL, ROWS, IDX, PATHS, withData, BRK, LAB, TR, topN, nz;
// Colours of the drawing: read from the CSS variables of the theme (page css + shell) at paint time, see readTheme().
const cssVar = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
let PAL, NODATA; const TH = {};
function readTheme() {
  PAL = [1, 2, 3, 4, 5].map((n, i) => cssVar('--seq-' + n, ['#e6f2ef', '#b7dcd5', '#7fbfb5', '#3f958a', '#0b4f49'][i]));
  NODATA = cssVar('--nodata', '#d6d2c8');
  Object.assign(TH, { inset: cssVar('--inset', '#aeb8b4'), label: cssVar('--so-label', '#6b7773'), ink: cssVar('--ink', '#16211f'), edge2: cssVar('--edge-2', 'rgba(255,255,255,.55)'), off: cssVar('--so-off', '#eceae3') });
}
readTheme();
const FONT13 = '600 13px Geist,"Segoe UI",system-ui,sans-serif';
// Grey municipalities on the map: the ones ISPA lists as not remitted, any other without data, and Ceuta and Melilla.
function greyNote() {
  const grey = ROWS.filter((r) => r[3] == null && r[0] !== '51001' && r[0] !== '52001').length, nr = AL.n_sin_remitir, other = grey - nr;
  return `Salen en gris ${grp(grey)} municipios sin dato: ${grp(nr)} ayuntamientos que no remitieron datos a ISPA${other > 0 ? ` y ${grp(other)} sin dato por otro motivo` : ''}, además de Ceuta y Melilla, que no tienen dato de alcalde en ISPA.`;
}
const DED = { e: 'Dedicación exclusiva', p: 'Dedicación parcial', s: 'Sin dedicación', '-': 'Sin dato' };
const ST = { filt: '', sel: null };
const INSETS = [{ code: '51001', name: 'Ceuta', box: [186, 806, 120, 96] }, { code: '52001', name: 'Melilla', box: [318, 806, 120, 96] }];
const KIN = 11;
const GG = { s: 1, ox: 0, oy: 0, w: 0, h: 0, dpr: 1 };

// ---- sources: short lines for the blocks and the credits of the footer
const CRE = { boe_sueldos: /Bolet[ií]n Oficial/, gencat_mossos: /Generalitat/, hacienda_sepg: /Ministerio de Hacienda/, ine_salarios: /\bINE\b/, ispa: /Transformación Digital/ };
const credit = (id) => S.meta.creditos.find((c) => CRE[id].test(c)) || '';
const SHORT = { boe_sueldos: 'BOE', gencat_mossos: 'Generalitat de Catalunya', hacienda_sepg: 'Ministerio de Hacienda', ine_salarios: 'INE', ispa: 'ISPA, Ministerio para la Transformación Digital' };
const YR = { boe_sueldos: '2023', gencat_mossos: '2026', hacienda_sepg: '2026', ine_salarios: '2024', ispa: '2024' };
const TAGSRC = { boe_sueldos: 'BOE', gencat_mossos: 'Generalitat', hacienda_sepg: 'Hacienda', ine_salarios: 'INE', ispa: 'ISPA' };
const LIC = { boe_sueldos: 'texto consolidado del BOE, informativo', gencat_mossos: 'licencia abierta de la Generalitat', hacienda_sepg: 'origen: Ministerio de Hacienda', ine_salarios: 'elaboración propia con datos del INE', ispa: 'origen: Ministerio para la Transformación Digital' };
const srcLine = (ids) => 'Fuente: ' + ids.map((i) => TAGSRC[i] + ' ' + YR[i]).join(', ') + '. Licencias: ' + ids.map((i) => LIC[i]).join('; ') + '.';

const kpi = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
const bh = (num, title, id, src) => `<div class="bh"><div><p class="eyebrow">${num}</p><h2 id="${id}">${esc(title)}</h2></div><p class="src">${esc(src)}</p></div>`;
const kv = (a) => `<ul class="kv">${a.map(([l, v]) => `<li><span>${esc(l)}</span><b>${v}</b></li>`).join('')}</ul>`;
const mini = (title, rowsH, src) => `<div class="vc"><h3>${esc(title)}</h3>${rowsH}<p class="vsrc">${esc(src)}</p></div>`;
function ccaaByCargo() { const m = new Map(); G.cargos_autonomicos.filas.forEach((f) => { const k = f.cargo.replace('/a', ''); if (!m.has(k)) m.set(k, []); m.get(k).push(f); }); return m; }
const ext = (fs) => { const s = [...fs].sort((a, b) => a.importe - b.importe); return { lo: s[0], hi: s[s.length - 1], n: s.length }; };

function footer() {
  const used = ['ispa', 'boe_sueldos', 'hacienda_sepg', 'gencat_mossos', 'ine_salarios'];
  $('foot').innerHTML = `<h2>Fuentes y licencias</h2><ul>${used.map((i) => `<li><b>${esc(SRC[i].editor)}</b>. ${esc(SRC[i].vintage)}. ${esc(credit(i))}</li>`).join('')}</ul>
<h3>Documentos leídos</h3><ul>${S.documentos.map((d) => `<li><b>${esc(SHORT[d.fuente])}</b>: <a href="${esc(d.url)}" rel="noopener">${esc(d.url)}</a></li>`).join('')}</ul>
<h3>Lo que no está en los datos</h3><ul class="omit">${S.omitidas.map((o) => `<li><b>${esc(o.que)}.</b> ${esc(o.motivo)}</li>`).join('')}<li><b>Guardia Civil y Policía Nacional.</b> Los datos traen un suelo calculado, pero no es el sueldo real y esta página no lo muestra.</li></ul>
<p>Límites municipales: Eurostat GISCO, © EuroGeographics (uso no comercial).</p>
<p>${esc(S.meta.nota)} Datos actualizados el ${esc(S.meta.updated)}. Las cifras de alcaldes son el pago de una persona identificable: ISPA no publica nombres y aquí no se añaden.</p>`;
  $('fuentes').hidden = false;
}

// ---- data -> rows of the map: [code, name, population, pay, dedication]
function prepare() {
  const c = SI.munis.cols, iPay = c.indexOf('mayor_pay'), iPop = c.indexOf('population'), ded = SI.munis.mayor_ded || '';
  ROWS = SI.munis.rows.map((r, i) => [r[0], r[1], r[iPop], r[iPay], ded[i] || '-']);
  IDX = {}; ROWS.forEach((r, i) => (IDX[r[0]] = i));
  withData = ROWS.filter((r) => r[3] != null);
  const pos = withData.map((r) => r[3]).filter((v) => v > 0).sort((a, b) => a - b), q = (p) => pos[Math.floor(pos.length * p)];
  BRK = [0, q(1 / 3), q(2 / 3), q(0.9)];
  LAB = ['0 €', 'hasta ' + eur(BRK[1]), eur(BRK[1]) + ' a ' + eur(BRK[2]), eur(BRK[2]) + ' a ' + eur(BRK[3]), 'más de ' + eur(BRK[3])];
  nz = withData.filter((r) => r[3] === 0).length;
  topN = [...withData].sort((a, b) => b[3] - a[3]).slice(0, 10);
  const t = AL.tope_por_tramo.filter((x) => !x.dedicacion), small = AL.tope_por_tramo.filter((x) => x.dedicacion);
  TR = t.map((x) => ({ n: x.tramo, lo: x.desde || 0, hi: x.hasta || 1e12, tope: x.tope, tlo: x.tope, ded: null }));
  TR.push({ n: 'Menos de 1.000 habitantes', lo: 0, hi: 999, tope: Math.max(...small.map((x) => x.tope)), tlo: Math.min(...small.map((x) => x.tope)), ded: 'dedicación parcial al 25, 50 o 75 %' });
  TR.forEach((r) => { const v = withData.filter((x) => x[2] != null && x[2] >= r.lo && x[2] <= r.hi).map((x) => x[3]); r.nn = v.length; r.med = v.length ? med(v) : null; r.mx = v.length ? Math.max(...v) : null; r.z = v.filter((x) => x === 0).length; });
  TR.sort((a, b) => b.lo - a.lo);
}
const cls = (v) => v === 0 ? 0 : v <= BRK[1] ? 1 : v <= BRK[2] ? 2 : v <= BRK[3] ? 3 : 4;

function page() {
  const SS = G.salario_sector.filas, gov = G.gobierno.filas, dd = AL.por_dedicacion;
  const mt = ccaaByCargo(), pe = ext(mt.get('Presidente')), mos = G.policia.filas.filter((f) => f.cuerpo.startsWith('Mossos'));
  const mosMo = mos.filter((f) => /^Mosso/.test(f.cargo)).map((f) => f.importe);
  $('app').innerHTML = `<section class="band" aria-labelledby="h-sueldos"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1 id="h-sueldos">Sueldos públicos</h1>
<p class="lede">Cuánto cobra el alcalde de cada municipio y, debajo, lo que fija el Estado para el resto de puestos. Euros brutos al año; cada cifra con su fuente y su año.</p>
<ul class="kpis">${kpi('Alcalde, mediana', eur(AL.mediana), grp(AL.n_con_dato) + ' ayuntamientos con dato, 2024') + kpi('Alcalde, el más alto', eur(AL.maximo), topN[0][1] + ', 2024') + kpi('Alcaldes con 0 € percibidos', grp(nz), 'de ' + grp(AL.n_con_dato) + ' con dato') + kpi('Presidente del Gobierno', eur(gov[0].importe), 'Bruto anual, 2026') + kpi('Salario medio, administración pública', eur(SS[1].importe), 'Todos los sectores: ' + eur(SS[0].importe) + ', 2024')}</ul></div></section>
<section class="blk" id="mapa" aria-labelledby="h-m"><div class="wrap">${bh('1 · Mapa', 'Lo que cobra el alcalde en cada municipio', 'h-m', srcLine(['ispa']))}
<div class="chips" id="chips" role="group" aria-label="Dedicación"><button class="chip" aria-pressed="true" data-f="">Todos (${grp(AL.n_con_dato)})</button><button class="chip" aria-pressed="false" data-f="e">Exclusiva (${grp(dd.exclusiva)})</button><button class="chip" aria-pressed="false" data-f="p">Parcial (${grp(dd.parcial)})</button><button class="chip" aria-pressed="false" data-f="s">Sin dedicación (${grp(dd['sin dedicación'])})</button></div>
<div class="mapgrid"><div class="mapbox" id="mapbox"><div id="map1" class="svgwrap"><canvas id="cv" role="img" aria-label="Mapa de los municipios de España coloreado por el sueldo del alcalde"></canvas></div><div class="legend" id="legend1"></div><div class="tip" id="tip" hidden></div></div>
<aside class="card" id="card" aria-live="polite"></aside></div>
<p class="note">${esc(AL.nota)} ${greyNote()}</p></div></section>
<section class="blk alt" id="tramos" aria-labelledby="h-t"><div class="wrap">${bh('2 · Por tamaño', 'Lo cobrado frente al tope legal, según habitantes', 'h-t', srcLine(['ispa', 'boe_sueldos']))}
<p class="cap">Cada fila compara la mediana real de los alcaldes de ese tramo (ISPA, 2024) con el tope legal (BOE, 2023). ${esc(AL.tope_nota)} Los tramos se calculan aquí con la población del mapa, que puede diferir de la cifra oficial en municipios cerca del límite.</p>
<div class="legline"><span><i style="background:var(--seq-2)"></i>Tope legal</span><span><i style="background:var(--seq-5)"></i>Mediana cobrada</span><span><u></u>Máximo cobrado</span></div>
<div class="rk-list"><div class="rk-h tr"><span>Tramo</span><span>De 0 a 120.000 €</span><span style="text-align:right">Mediana</span><span style="text-align:right">Tope legal</span><span style="text-align:right">Con dato</span></div>
${TR.map((r) => `<div class="rk-r tr"><span class="nm">${esc(r.n)}<small>${r.nn ? grp(r.z) + ' con 0 €' : 'sin dato'}${r.ded ? ' · tope: ' + r.ded : ''}</small></span><div class="track rg"><i style="left:0;width:${r.tope / 1200}%;background:var(--seq-2)"></i>${r.med != null ? `<i style="left:0;width:${Math.max(0.6, r.med / 1200)}%;background:var(--seq-5)"></i><u style="left:${r.mx / 1200}%"></u>` : ''}</div><span class="vl" data-l="Mediana">${r.med != null ? eur(r.med) : 'sin dato'}</span><span class="vl" data-l="Tope legal">${r.tlo !== r.tope ? grp(r.tlo) + ' a ' + eur(r.tope) : eur(r.tope)}</span><span class="vl" data-l="Con dato">${grp(r.nn)}</span></div>`).join('')}</div></div></section>
<section class="blk" id="nacional" aria-labelledby="h-n"><div class="wrap">${bh('3 · Otros sueldos', 'Lo que cobran el Gobierno, las autonomías, la policía y la justicia', 'h-n', srcLine(['hacienda_sepg', 'gencat_mossos', 'ispa', 'ine_salarios']))}
<div class="views v3">
${mini('Gobierno de España', kv(gov.map((f) => [f.cargo, eur(f.importe)])), srcLine(['hacienda_sepg']))}
${mini('Presidentes autonómicos', `<p class="big">${eur(pe.hi.importe)}<small>${esc(pe.hi.cuerpo)}</small></p><p>De ${eur(pe.lo.importe)} en ${esc(pe.lo.cuerpo)} a ${eur(pe.hi.importe)} en ${esc(pe.hi.cuerpo)}, entre ${pe.n} comunidades. Total percibido por persona, 2024. ${esc(G.cargos_autonomicos.nota.split('. ')[1] || '')}</p>`, srcLine(['ispa']))}
${mini("Mossos d'Esquadra", kv([['Mosso/a, escalas 1 a 4', grp(Math.min(...mosMo)) + ' a ' + eur(Math.max(...mosMo))], ['Major B', eur(mos.find((f) => f.cargo.startsWith('Major B')).importe)]]) + `<p class="cap" style="margin-top:8px">${esc(G.policia.nota.split(' Guardia Civil y Policía Nacional: ')[0])}</p>`, srcLine(['gencat_mossos', 'hacienda_sepg']))}
${mini('Justicia', kv(G.justicia.filas.map((f) => [f.cargo, eur(f.importe)])) + `<p class="cap" style="margin-top:8px">${esc(G.justicia.nota)}</p>`, srcLine(['hacienda_sepg']))}
${mini('Funcionarios', kv(G.funcionarios.filas.filter((f) => f.cuerpo.startsWith('Sueldo base')).map((f) => ['Sueldo base, ' + f.cargo, eur(f.importe)])) + `<p class="cap" style="margin-top:8px">${esc(G.funcionarios.nota)}</p>`, srcLine(['hacienda_sepg']))}
${mini('Salario medio por sector', kv(SS.map((f) => [f.cargo.length > 34 ? f.cargo.split(';')[0] : f.cargo, eur(f.importe)])) + `<p class="cap" style="margin-top:8px">${esc(G.salario_sector.nota)}</p>`, srcLine(['ine_salarios']))}
</div></div></section>`;
}

// ---- canvas map (same drawing as the report: shapes in a 1000x919 box, Canarias already placed, Ceuta and Melilla enlarged in insets)
const bbOf = (code) => { const n = (M.munis[code] || '').match(/-?\d+(?:\.\d+)?/g) || [], xs = n.filter((_, j) => j % 2 === 0).map(Number), ys = n.filter((_, j) => j % 2 === 1).map(Number); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
const fillOf = (i) => { const v = ROWS[i][3]; if (v == null) return NODATA; if (ST.filt && ROWS[i][4] !== ST.filt) return TH.off; return PAL[cls(v)]; };
const cv = () => $('cv');
function layout() { const r = $('map1').getBoundingClientRect(); GG.w = Math.max(1, r.width); GG.h = Math.max(1, r.height); GG.dpr = Math.min(devicePixelRatio || 1, 2); cv().width = Math.round(GG.w * GG.dpr); cv().height = Math.round(GG.h * GG.dpr); GG.s = Math.min(GG.w / M.w, GG.h / M.h); GG.ox = (GG.w - M.w * GG.s) / 2; GG.oy = (GG.h - M.h * GG.s) / 2; }
function draw() {
  if (!GG.w) layout(); const ctx = cv().getContext('2d'); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv().width, cv().height);
  ctx.setTransform(GG.dpr * GG.s, 0, 0, GG.dpr * GG.s, GG.dpr * GG.ox, GG.dpr * GG.oy);
  ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = TH.inset; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.roundRect(558, 712, 428, 200, 8); ctx.stroke(); ctx.restore();
  ctx.fillStyle = TH.label; ctx.font = FONT13; ctx.fillText('Canarias', 568, 730);
  ctx.lineWidth = 0.12; ctx.strokeStyle = TH.edge2;
  PATHS.forEach((p, i) => { if (!p) return; ctx.fillStyle = fillOf(i); ctx.fill(p); ctx.stroke(p); });
  INSETS.forEach((ins) => { const i = IDX[ins.code], [bx, by, bw, bh_] = ins.box; ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = TH.inset; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.roundRect(bx, by, bw, bh_, 8); ctx.stroke(); ctx.restore(); ctx.fillStyle = TH.label; ctx.font = FONT13; ctx.fillText(ins.name, bx + 10, by + 18);
    ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.fillStyle = fillOf(i); ctx.fill(PATHS[i]); ctx.restore(); });
  if (ST.sel) { const i = IDX[ST.sel], ins = INSETS.find((x) => x.code === ST.sel); ctx.strokeStyle = TH.ink; ctx.lineWidth = 1.8 / GG.s; ctx.stroke(PATHS[i]); if (ins) { ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.lineWidth = 1.8 / (KIN * GG.s); ctx.stroke(PATHS[i]); ctx.restore(); } }
}
let pick = null;
function buildPick() { const c = document.createElement('canvas'); c.width = Math.round(GG.w); c.height = Math.round(GG.h); const ctx = c.getContext('2d', { willReadFrequently: true }); ctx.imageSmoothingEnabled = false; ctx.setTransform(GG.s, 0, 0, GG.s, GG.ox, GG.oy); const col = (i) => `rgb(${(i + 1) & 255},${((i + 1) >> 8) & 255},${(i + 1) >> 16})`;
  PATHS.forEach((p, i) => { if (p) { ctx.fillStyle = col(i); ctx.fill(p); } });
  INSETS.forEach((ins) => { const i = IDX[ins.code]; ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.fillStyle = col(i); ctx.fill(PATHS[i]); ctx.restore(); }); pick = ctx; }
function pickAt(x, y) { if (!pick) buildPick(); for (const [dx, dy] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) { const d = pick.getImageData(Math.round(x + dx), Math.round(y + dy), 1, 1).data, n = d[0] | (d[1] << 8) | (d[2] << 16); if (n && d[3] === 255 && n - 1 < ROWS.length) return ROWS[n - 1][0]; } return null; }
function card() {
  const el = $('card');
  if (!ST.sel) { el.innerHTML = `<div class="name">España</div><div class="meta">Sueldo del alcalde, 2024</div><div class="m-lab">Mediana</div><div class="m-val">${eur(AL.mediana)}</div><p class="m-sent">${grp(nz)} de ${grp(AL.n_con_dato)} alcaldes con dato percibieron 0 €. Toca un municipio para ver el suyo.</p><h3>Los 10 más altos</h3><ul class="toplist">${topN.map((r, i) => `<li><button class="tb" data-c="${r[0]}"><span class="rk">${i + 1}</span><span>${esc(r[1])}<small>${grp(r[2])} habitantes</small></span><b>${eur(r[3])}</b></button></li>`).join('')}</ul><p class="ciu-note">${esc(AL.nota.split(' Es el pago')[0])}</p>`; return; }
  const r = ROWS[IDX[ST.sel]], v = r[3], t = r[2] == null ? null : TR.find((x) => r[2] >= x.lo && r[2] <= x.hi);
  el.innerHTML = `<div class="name">${esc(r[1])}</div><div class="meta">${r[2] == null ? 'Población sin dato' : grp(r[2]) + ' habitantes'}</div><div class="m-lab">Sueldo del alcalde, 2024</div><div class="m-val">${v == null ? 'Sin dato' : eur(v)}</div><p class="m-sent">${v == null ? 'ISPA no trae el sueldo del alcalde de este ayuntamiento.' : DED[r[4]] + '.'}</p>${v == null || !t ? '' : `<ul class="kv"><li><span>Mediana de su tramo (${esc(t.n.toLowerCase())})</span><b>${t.med != null ? eur(t.med) : 'sin dato'}</b></li><li><span>Tope legal del tramo, 2023</span><b>${t.tlo !== t.tope ? grp(t.tlo) + ' a ' : ''}${eur(t.tope)}</b></li><li><span>Mediana de España</span><b>${eur(AL.mediana)}</b></li></ul>`}<button class="xbtn" id="clr">Volver a España</button><p class="ciu-note">${esc(srcLine(['ispa']))}</p>`;
}
function legend() { $('legend1').innerHTML = '<span><b>Sueldo del alcalde</b></span>' + PAL.map((c, i) => `<span><i style="background:${c}"></i>${LAB[i]}</span>`).join('') + `<span><i style="background:${NODATA}"></i>sin dato</span>`; }

// ---- state in the hash: #m=<INE code>. Plain anchors (#mapa, #tramos...) leave the selection alone.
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

function wire() {
  const tip = $('tip'), box = $('mapbox'), loc = (e) => { const r = cv().getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  new ResizeObserver(() => { layout(); pick = null; draw(); }).observe($('map1'));
  cv().addEventListener('mousemove', (e) => { const c = pickAt(...loc(e)); if (!c) { tip.hidden = true; return; } const r = ROWS[IDX[c]], b = box.getBoundingClientRect(); tip.innerHTML = `<b>${esc(r[1])}</b><span>${r[3] == null ? 'Sin dato' : eur(r[3])}</span>`; tip.hidden = false; tip.style.left = Math.max(0, Math.min(e.clientX - b.left + 14, b.width - 200)) + 'px'; tip.style.top = e.clientY - b.top + 14 + 'px'; });
  cv().addEventListener('mouseleave', () => (tip.hidden = true));
  cv().addEventListener('click', (e) => select(pickAt(...loc(e))));
  $('card').addEventListener('click', (e) => { const b = e.target.closest('[data-c]'); if (b) select(b.dataset.c); if (e.target.id === 'clr') select(null); });
  $('chips').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; ST.filt = b.dataset.f; document.querySelectorAll('#chips .chip').forEach((x) => x.setAttribute('aria-pressed', x === b)); draw(); });
  addEventListener('themechange', () => { readTheme(); draw(); legend(); }); // the theme button of the sidebar (shell/shell.js)
  addEventListener('popstate', onNav);
  addEventListener('hashchange', onNav);
}

async function start() {
  try { [SI, S] = await Promise.all([getJSON('../data/simple.json'), getJSON('../data/sueldos.json')]); }
  catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se han podido cargar los datos de sueldos (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try {
    M = SI.shapes; G = Object.fromEntries(S.grupos.map((g) => [g.id, g])); SRC = Object.fromEntries(S.meta.sources.map((s) => [s.id, s])); AL = S.alcaldes;
    prepare(); page(); footer();
    PATHS = ROWS.map((r) => (M.munis[r[0]] ? new Path2D(M.munis[r[0]]) : null));
    INSETS.forEach((ins) => { const [x0, y0, x1, y1] = bbOf(ins.code), [bx, by, bw, bh_] = ins.box; ins.t = { tx: bx + bw / 2 - ((x0 + x1) / 2) * KIN, ty: by + 10 + (bh_ - 10) / 2 - ((y0 + y1) / 2) * KIN }; });
    ST.sel = hashCode(); shell.setMunicipality(ST.sel);
    shell.setRows(SI.munis.rows, Object.fromEntries(SI.provinces.map((p) => [p.code, p.name])));
    shell.onPick((c) => { if (IDX[c] != null) select(c); });
    layout(); legend(); card(); draw(); wire();
  } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se ha podido mostrar la página de sueldos (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  window.sueldos = { select, state: ST, get ready() { return !!ROWS; } };
}
start();

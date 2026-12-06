// Servicios (web/servicios.html#m=<código INE> o #n=<id de central>): the 848 hospitals and the nuclear sites on the municipal map, with a card, and a table by comunidad below.
// Data: data/simple.json (shapes, municipalities, population), data/hospitales.json and data/nucleares.json. All carry the data version of the page
// (servicios.js?v=N&d=D -> data/x.json?v=D), the same D the map page uses, so the browser cache is shared.
// Guard: only bodies (hospitals, power plants) and municipalities; no persons. A plant's power is that of its reactors in operation (mw_live); El Cabril is a store, with no zones.
// Distances are straight lines between municipality centres (hospitales.meta.distance).
import { shell } from '../shell/shell.js?v=1';
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const dec = (n, d = 1) => Number(n).toFixed(d).replace('.', ',').replace(/\B(?=(\d{3})+(?!,))/g, '.');
const km = (n) => dec(n, 1) + ' km';
const pct = (n, d = 1) => dec(n, d) + ' %';

let SI, M, HO, NU, ROWS, IDX, PATHS, CENT, HOSP, NUC, HBY, TIT, FUN, CC, PROV, CCAA, TOT, NOTAS, RING;
const ST = { sel: null, nuc: null, show: 'a', fun: '' };
const GG = { s: 1, ox: 0, oy: 0, w: 0, h: 0, dpr: 1 };
const KIN = 11;
const INSETS = [{ code: '51001', name: 'Ceuta', box: [186, 806, 120, 96] }, { code: '52001', name: 'Melilla', box: [318, 806, 120, 96] }];
// Canvas colours come from the theme (CSS variables, light values in servicios.css): read at paint time and on every 'themechange'.
const cssVar = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
let MUTED, WITHH; const TC = {}; const TH = {};
function readTheme() {
  MUTED = cssVar('--sv-muted', '#eceae3'); WITHH = cssVar('--sv-withh', '#dcd8cc');
  TC.central = cssVar('--sv-central', '#16211f'); TC.almacen = cssVar('--sv-almacen', '#7a7f7c');
  Object.assign(TH, { ink: cssVar('--ink', '#16211f'), label: cssVar('--muted', '#6b7773'), inset: cssVar('--inset', '#aeb8b4'), halo: cssVar('--halo', '#fff'), edge2: cssVar('--edge-2', 'rgba(255,255,255,.55)'), ring1: cssVar('--ring1', '#b4262b'), ring2: cssVar('--ring2', '#cc7a22') });
}
readTheme();
const FUN_SHORT = { general: 'General', especializado: 'Especializado', 'larga estancia': 'Media y larga estancia', 'salud mental': 'Salud mental', otros: 'Otros con internamiento' };
const FUN_ORDER = ['general', 'especializado', 'larga estancia', 'salud mental', 'otros'];

const SRC_HOSP = 'Fuente: Ministerio de Sanidad, Catálogo Nacional de Hospitales 2025 (hospitales en funcionamiento a 31-12-2024). Licencia: reutilización permitida citando la fuente y la fecha.';
const SRC_NUC = 'Fuente: MITECO, BOE, Enresa y World Nuclear Association; coordenadas contrastadas con Wikidata (CC0). Licencia: fichero propio revisado a mano a partir de datos públicos.';
const SRC_POP = 'Población: INE, censo anual 2026. Límites municipales: Eurostat GISCO, © EuroGeographics. Licencias: INE, reutilización citando la fuente; GISCO, © EuroGeographics, uso no comercial.';
const srcLine = (ids) => ids.map((i) => ({ hosp: SRC_HOSP, nuc: SRC_NUC, pop: SRC_POP }[i])).join(' ');

const kpi = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
const bh = (num, title, id, src) => `<div class="bh"><div><p class="eyebrow">${num}</p><h2 id="${id}">${esc(title)}</h2></div><p class="src">${esc(src)}</p></div>`;
const track = (v, max, o = {}) => `<div class="track"><i style="width:${Math.max(1, v / max * 100)}%;${o.color ? 'background:' + o.color : ''}"></i></div>`;
const stack = (parts) => { const t = parts.reduce((a, p) => a + p.v, 0) || 1; return `<div class="track stk" role="img" aria-label="${esc(parts.map((p) => p.label + ' ' + grp(p.v)).join(', '))}">${parts.map((p) => `<i style="width:${p.v / t * 100}%;background:${p.color}"></i>`).join('')}</div>`; };
const rowOf = (code) => ROWS[IDX[code]];
const nameOf = (code) => (rowOf(code) || [, code])[1];
const popOf = (code) => (rowOf(code) || [])[4] || 0;
const provOf = (code) => PROV[rowOf(code)[2]];
const titBadge = (d) => `<span class="badge" style="--bc:${TIT[d].color}"><i></i>${esc(TIT[d].name)}</span>`;
const hospCard = (h) => `<div class="hcard"><b>${esc(h.n)}</b><span class="hmeta">${esc(nameOf(h.m))} · ${grp(h.b)} camas</span><span class="hbadges">${titBadge(h.d)}<span class="badge fn"><i></i>${esc(FUN_SHORT[h.f] || h.f)}</span></span></div>`;
const sumB = (l) => l.reduce((a, h) => a + h.b, 0);
const fits = (h) => !ST.fun || h.f === ST.fun;
const used = () => HOSP.filter(fits);
const hospR = (beds) => 1.6 + 5.2 * Math.sqrt(beds / 1500);

// ---- Ceuta and Melilla enlarged in insets; position of a municipality in the 1000x919 box
const bbOf = (code) => { const n = (M.munis[code] || '').match(/-?\d+(?:\.\d+)?/g) || [], xs = n.filter((_, j) => j % 2 === 0).map(Number), ys = n.filter((_, j) => j % 2 === 1).map(Number); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
function boxPos(code) { const ins = INSETS.find((x) => x.code === code); if (ins) { const [bx, by, bw, bh_] = ins.box; return [bx + bw / 2, by + 10 + (bh_ - 10) / 2]; } return CENT[code] || null; }

// ---- data -> everything the maquette precomputed (aggregates by comunidad, nuclear zones, ring radius in box units)
function prepare() {
  const c = SI.munis.cols, iPop = c.indexOf('population');
  ROWS = SI.munis.rows.map((r) => [r[0], r[1], r[c.indexOf('province')], r[c.indexOf('ccaa')], r[iPop]]);
  IDX = {}; ROWS.forEach((r, i) => (IDX[r[0]] = i));
  CENT = SI.munis_centroid;
  PROV = {}; CCAA = {};
  SI.provinces.forEach((p) => { PROV[p.code] = { name: p.name, ccaa: p.ccaa, ccaa_name: p.ccaa_name, pop: p.population }; CCAA[p.ccaa] = p.ccaa_name; });
  TIT = Object.fromEntries(HO.types.map((t) => [t.id, t]));
  FUN = HO.meta.classes;
  HOSP = HO.items;
  HBY = {}; HOSP.forEach((h, i) => (HBY[h.m] = HBY[h.m] || []).push(i));
  TOT = { pop: ROWS.reduce((a, r) => a + (r[4] || 0), 0), beds: sumB(HOSP) };
  const por = {};
  Object.keys(CCAA).forEach((k) => (por[k] = { ccaa: k, name: CCAA[k], hospitals: 0, beds: 0, pub_beds: 0, pop: 0 }));
  HOSP.forEach((h) => { const a = por[rowOf(h.m)[3]]; a.hospitals++; a.beds += h.b; if (h.d === 'pu') a.pub_beds += h.b; });
  ROWS.forEach((r) => { por[r[3]].pop += r[4] || 0; });
  CC = Object.values(por).map((a) => ({ ...a, per1000: a.pop ? a.beds / a.pop * 1000 : null, pctPub: a.beds ? a.pub_beds / a.beds * 100 : null })).sort((a, b) => b.beds - a.beds);
  // nuclear: sites in the box, live power, zones, km per box unit (median of km / distance over the municipalities of near)
  const fw = SI.shapes.from_world;
  NUC = NU.items.map((it) => ({ ...it, bx: it.x * fw.s + fw.dx, by: it.y * fw.s + fw.dy }));
  const ratios = [];
  Object.entries(NU.near).forEach(([code, [k, idx]]) => {
    if (k < 3 || code === '51001' || code === '52001' || !CENT[code]) return;
    const d = Math.hypot(CENT[code][0] - NUC[idx].bx, CENT[code][1] - NUC[idx].by); if (d > 5) ratios.push(k / d);
  });
  ratios.sort((a, b) => a - b);
  const kpu = ratios.length % 2 ? ratios[(ratios.length - 1) / 2] : (ratios[ratios.length / 2 - 1] + ratios[ratios.length / 2]) / 2;
  const r1 = NU.meta.rings.ring1_km, r2 = NU.meta.rings.ring2_km;
  RING = { r1: r1 / kpu, r2: r2 / kpu };
  NUC.forEach((n, i) => {
    const z1 = [], z2 = [];
    Object.entries(NU.near).forEach(([code, [k, ix]]) => { if (ix !== i) return; if (k <= r1) z1.push(code); else if (k <= r2) z2.push(code); });
    n.zona1 = { munis: z1.length, pop: z1.reduce((a, c) => a + popOf(c), 0) };
    n.zona2 = { munis: z2.length, pop: z2.reduce((a, c) => a + popOf(c), 0) };
    const live = (n.reactors || []).filter((r) => !r.cese);
    n.mw_live = live.reduce((a, r) => a + (r.mw || 0), 0); n.n_live = live.length;
    n.parados = (n.reactors || []).filter((r) => r.cese).map((r) => ({ n: r.n, mw: r.mw, cese: r.cese }));
  });
  NOTAS = { distancia: HO.meta.distance, ring: NU.meta.rings.note, nearest_nuc: 'Cada municipio a 30 km o menos de una central se cuenta en una sola: en la central en funcionamiento más cercana o, si no hay ninguna en funcionamiento a esa distancia, en la parada más cercana. El Cabril, que es un almacén, no tiene zonas.', pop: 'Población de los municipios según el mapa base (INE, censo anual de población, 2026).' };
}

function footer() {
  const t = NU.meta;
  $('foot').innerHTML = `<h2>Fuentes y licencias</h2><ul>
<li><b>Hospitales.</b> ${esc(HO.meta.source)}. ${esc(HO.meta.date)}. ${esc(HO.meta.license)} <a href="${esc(HO.meta.url)}" rel="noopener">${esc(HO.meta.url)}</a></li>
<li><b>Centrales nucleares.</b> ${esc(t.attribution)} Fecha del fichero: ${esc(t.date)}.</li>
<li><b>Población y límites.</b> INE, censo anual de población 2026. Límites municipales: Eurostat GISCO, © EuroGeographics (uso no comercial).</li></ul>
<h3>Documentos leídos</h3><ul>${Object.values(NU.sources).map((d) => `<li>${esc(d.titulo)}: <a href="${esc(d.url)}" rel="noopener">${esc(d.url)}</a></li>`).join('')}</ul>
<h3>Lo que hay que saber</h3><ul class="omit">
<li><b>Distancias.</b> ${esc(NOTAS.distancia)}</li>
<li><b>Hospitales.</b> No hay coordenadas de hospitales: cada uno se dibuja en el centro de su municipio, así que varios hospitales de un municipio se superponen. Las funciones (general, especializado, media y larga estancia, salud mental, otros) son tipos de hospital, no clases de distancia.</li>
<li><b>Centrales nucleares.</b> ${esc(NOTAS.ring)} ${esc(NOTAS.nearest_nuc)} El Cabril es un almacén de residuos radiactivos, no una central.</li>
<li><b>Población.</b> ${esc(NOTAS.pop)} Los municipios sin población en el mapa base cuentan como 0.</li>
<li><b>Lo que no se publica.</b> Nada de personas: solo hospitales, centrales y municipios.</li></ul>
<p>Elaboración propia a partir de datos públicos. Cada bloque cita su fuente y su licencia.</p>`;
  $('fuentes').hidden = false;
}


// ---- Nuclear plants block: a table of the plants (same figures as nucCard; selecting = select({sel:null,nuc:i}), like the map marker)
const mwTxt = (n) => (n.n_live ? grp(n.mw_live) + ' MW' : 'ninguna');
const paradoTxt = (n) => n.parados.map((p) => (p.mw ? grp(p.mw) + ' MW' : 'sin dato') + ' hasta ' + p.cese + ' (' + esc(p.n) + ', parado)').join('; ');
const nucList = () => NUC.map((n, i) => ({ n, i }));
const centrales = () => nucList().filter((x) => x.n.kind === 'central');
const almacenes = () => nucList().filter((x) => x.n.kind !== 'central');
const zmax = () => Math.max(1, ...centrales().map((x) => Math.max(x.n.zona1.pop, x.n.zona2.pop)));
const tmax = () => Math.max(1, ...centrales().map((x) => x.n.zona1.pop + x.n.zona2.pop));
const nucSel = (i) => (ST.nuc === i ? 'true' : 'false');
function almacenHTML() {
  return almacenes().map((x) => `<div class="nq-alm"><div><p class="nq-k">Almacén de residuos radiactivos, no es una central</p><b>${esc(x.n.name)}</b><span class="nq-s">${esc(x.n.muni)} · ${esc(x.n.estado)} · sin reactores ni zonas de 10 y 30 km</span></div><button class="xbtn" type="button" data-nuc="${x.i}" aria-pressed="${nucSel(x.i)}">Ver en el mapa</button></div>`).join('');
}
function nucBlock() {
  return `<section class="blk" id="nucleares" aria-labelledby="h-nu"><div class="wrap">${bh('2 · Centrales nucleares', 'Las centrales nucleares', 'h-nu', srcLine(['nuc', 'pop']))}
<p class="cap">Potencia y reactores en funcionamiento, y habitantes de los municipios a 10 km o menos y de 10 a 30 km de cada central. Pulsa una central para verla en el mapa.</p>
<div id="nucblk">${nucBody()}</div>
<p class="nq-nota">Cómo se cuentan los habitantes: se suma la población de los municipios asignados a cada central (la central en funcionamiento más cercana a 30 km o menos; si no hay ninguna, la parada más cercana). Cada municipio se coloca por su distancia municipal del conjunto de datos, en línea recta entre el centro del municipio y la central: hasta 10 km, o de 10 a 30 km. No son los habitantes que viven exactamente dentro de los círculos.</p></div></section>`;
}
function markNuc() { document.querySelectorAll('#nucblk [data-nuc]').forEach((b) => b.setAttribute('aria-pressed', nucSel(+b.dataset.nuc))); document.querySelectorAll('#nucblk [data-row]').forEach((r) => r.classList.toggle('on', ST.nuc === +r.dataset.row)); }
function wireNuc() {
  $('nucblk').addEventListener('click', (e) => {
    const b = e.target.closest('[data-nuc]'); if (!b) return;
    select({ sel: null, nuc: +b.dataset.nuc });
    const m = document.getElementById('mapa'); if (m) m.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  });
}
function nucBody() {
  const rows = centrales().map(({ n, i }) => `<tr data-row="${i}"><td data-l="Central"><button class="nq-link" type="button" data-nuc="${i}" aria-pressed="${nucSel(i)}">${esc(n.name)}</button></td><td data-l="Municipio">${esc(n.muni)}</td><td data-l="Estado">${esc(n.estado)}</td><td class="num" data-l="Reactores en funcionamiento">${n.n_live}</td><td class="num" data-l="Potencia neta en funcionamiento">${mwTxt(n)}${n.parados.length ? `<small>${paradoTxt(n)}</small>` : ''}</td><td class="num" data-l="Habitantes hasta 10 km">${grp(n.zona1.pop)}<small>${grp(n.zona1.munis)} municipios</small></td><td class="num" data-l="De 10 a 30 km">${grp(n.zona2.pop)}<small>${grp(n.zona2.munis)} municipios</small></td></tr>`).join('');
  return `<div class="tw"><table class="stab nq-tab"><thead><tr><th>Central</th><th>Municipio</th><th>Estado</th><th class="num">Reactores en funcionamiento</th><th class="num">Potencia neta en funcionamiento</th><th class="num">Habitantes hasta 10 km</th><th class="num">De 10 a 30 km</th></tr></thead><tbody>${rows}</tbody></table></div>${almacenHTML()}`;
}

function page() {
  const byTit = (d) => { const l = HOSP.filter((h) => h.d === d); return { n: l.length, b: sumB(l) }; };
  const pubT = byTit('pu'), prT = byTit('pr'), otT = byTit('ot'), per1000 = TOT.beds / TOT.pop * 1000;
  const nMun = Object.keys(HBY).length, nCentral = NUC.filter((n) => n.kind === 'central').length;
  const cc = CC.filter((c) => c.per1000 != null), ccMax = Math.max(...cc.map((c) => c.per1000));
  const ccTop = cc.reduce((a, c) => (c.per1000 > a.per1000 ? c : a)), ccMin = cc.reduce((a, c) => (c.per1000 < a.per1000 ? c : a));
  const funOpts = '<option value="">Todas las funciones (' + grp(HOSP.length) + ')</option>' + FUN_ORDER.map((f) => `<option value="${f}">${esc(FUN_SHORT[f])} (${grp(HOSP.filter((h) => h.f === f).length)})</option>`).join('');
  const funStat = (f) => { const l = HOSP.filter((h) => h.f === f); return { n: l.length, b: sumB(l) }; };
  $('app').innerHTML = `<section class="band" aria-labelledby="h-servicios"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1 id="h-servicios">Servicios</h1>
<p class="lede">Dónde están los hospitales con internamiento y cuántas camas tienen, y dónde están las centrales nucleares con sus zonas de 10 y 30 km. Cada hospital se dibuja en el centro de su municipio.</p>
<ul class="kpis">${kpi('Hospitales', grp(HOSP.length), 'en ' + grp(nMun) + ' municipios') + kpi('Camas', grp(TOT.beds), 'todos los hospitales del catálogo') + kpi('Camas por 1.000 habitantes', dec(per1000, 2), 'media de España; de ' + dec(ccMin.per1000, 2) + ' (' + ccMin.name + ') a ' + dec(ccTop.per1000, 2) + ' (' + ccTop.name + ')') + kpi('Camas en hospitales públicos', pct(pubT.b / TOT.beds * 100), grp(pubT.n) + ' de ' + grp(HOSP.length) + ' hospitales son públicos') + kpi('Centrales nucleares', grp(nCentral), 'en funcionamiento o desmantelamiento, y un almacén de residuos')}</ul></div></section>
<section class="blk" id="mapa" aria-labelledby="h-m"><div class="wrap">${bh('1 · Mapa', 'Hospitales y centrales nucleares', 'h-m', srcLine(['hosp', 'nuc', 'pop']))}
<div class="mapctl"><div class="chips" id="chips" role="group" aria-label="Qué mostrar"><button class="chip" aria-pressed="false" data-s="h">Hospitales</button><button class="chip" aria-pressed="false" data-s="n">Centrales nucleares</button><button class="chip" aria-pressed="true" data-s="a">Ambos</button></div>
<label class="fsel">Función<select id="fun" aria-label="Filtrar hospitales por función">${funOpts}</select></label></div>
<div class="mapgrid"><div class="mapbox" id="mapbox"><div id="map1" class="svgwrap"><canvas id="cv" role="img" aria-label="Mapa de España con hospitales y centrales nucleares"></canvas></div><div class="legend" id="legend1"></div><div class="tip" id="tip" hidden></div></div>
<aside class="card" id="card" aria-live="polite"></aside></div>
<p class="mapnote">El tamaño del punto sigue las camas. Los hospitales de un mismo municipio se superponen: no hay coordenadas propias de cada hospital. Toca un municipio o una central para ver su ficha.</p></div></section>
${nucBlock()}
<section class="blk alt" id="ccaa" aria-labelledby="h-c"><div class="wrap">${bh('3 · Por comunidad', 'Hospitales, camas y camas por 1.000 habitantes', 'h-c', srcLine(['hosp', 'pop']))}
<p class="cap">Camas por 1.000 habitantes: todas las camas del catálogo (públicas, privadas y de mutuas) entre la población de cada comunidad. Ceuta y Melilla salen como comunidades en este reparto.</p>
<div class="tw"><table class="stab"><thead><tr><th>Comunidad</th><th class="num">Hospitales</th><th class="num">Camas</th><th>Camas por 1.000 hab.</th><th class="num">% camas públicas</th><th class="num hm">Población</th></tr></thead><tbody>
${CC.map((c) => `<tr><td>${esc(c.name)}</td><td class="num">${grp(c.hospitals)}</td><td class="num">${grp(c.beds)}</td><td>${c.per1000 == null ? 'sin dato' : `<div class="bar">${track(c.per1000, ccMax, { color: 'var(--seq-5)' })}<b>${dec(c.per1000, 2)}</b></div>`}</td><td class="num">${c.pctPub == null ? '-' : pct(c.pctPub, 0)}</td><td class="num hm">${grp(c.pop)}</td></tr>`).join('')}
</tbody><tfoot><tr><td>España</td><td class="num">${grp(HOSP.length)}</td><td class="num">${grp(TOT.beds)}</td><td class="num">${dec(per1000, 2)}</td><td class="num">${pct(pubT.b / TOT.beds * 100, 0)}</td><td class="num hm">${grp(TOT.pop)}</td></tr></tfoot></table></div></div></section>
<section class="blk" id="tipos" aria-labelledby="h-t"><div class="wrap">${bh('4 · Titularidad y función', 'Quién gestiona los hospitales y de qué tipo son', 'h-t', srcLine(['hosp']))}
<div class="dgrid"><div class="pane"><h3>Por titularidad</h3>${stack([{ v: pubT.b, color: TIT.pu.color, label: 'Públicos' }, { v: prT.b, color: TIT.pr.color, label: 'Privados' }, { v: otT.b, color: TIT.ot.color, label: 'Otros' }])}
<div class="fnrow">${['pu', 'pr', 'ot'].map((d) => { const t = byTit(d); return `<span>${titBadge(d)}</span><span>${grp(t.n)} hospitales · ${grp(t.b)} camas</span>`; }).join('')}</div><p class="note2">Barra: reparto de las camas.</p></div>
<div class="pane"><h3>Por función</h3><div class="fnrow">${FUN_ORDER.map((f) => { const t = funStat(f); return `<span>${esc(FUN_SHORT[f])}</span><span>${grp(t.n)} · ${grp(t.b)} camas</span>`; }).join('')}</div><p class="note2">La función es el tipo de hospital, no una distancia.</p></div>
<div class="pane"><h3>Qué es cada función</h3><ul class="kv">${FUN_ORDER.map((f) => `<li><span>${esc(FUN_SHORT[f])}</span><b style="font-weight:400;text-align:right;max-width:60%;white-space:normal">${esc(FUN[f])}</b></li>`).join('')}</ul></div></div></div></section>
<section class="blk alt" id="como" aria-labelledby="h-n"><div class="wrap">${bh('5 · Cómo se cuenta', 'Lo que hay que tener en cuenta', 'h-n', srcLine(['hosp', 'nuc']))}
<ul class="omit"><li><b>Distancias.</b> ${esc(NOTAS.distancia)}</li><li><b>Zonas de las centrales.</b> ${esc(NOTAS.ring)} Los anillos del mapa son círculos en línea recta de ${grp(NU.meta.rings.ring1_km)} y ${grp(NU.meta.rings.ring2_km)} km.</li><li><b>El Cabril.</b> Es un almacén de residuos radiactivos, no una central: no genera electricidad.</li></ul></div></section>`;
}

// ---- cards
function nucCard(n) {
  const r = n.reactors || [];
  const yr = (x) => (x.cese ? 'cese ' + x.cese : x.previsto ? 'previsto ' + x.previsto : 'sin fecha de cese');
  return `<div class="name">${esc(n.name)}</div><div class="meta">${n.kind === 'almacen' ? 'Almacén de residuos radiactivos, no es una central' : 'Central nuclear'} · ${esc(n.muni)} · ${esc(n.estado)}</div>
${n.kind === 'central' ? `<div class="stat2"><div><span>Reactores en funcionamiento</span><b>${n.n_live}</b></div><div><span>Potencia neta en funcionamiento</span><b>${n.n_live ? grp(n.mw_live) + ' MW' : 'ninguna'}</b>${n.parados.length ? `<span>${n.parados.map((p) => (p.mw ? grp(p.mw) + ' MW' : 'sin dato') + ' hasta ' + p.cese + ' (' + esc(p.n) + ', parado)').join('; ')}</span>` : ''}</div></div>` : ''}
${r.length ? `<h3 class="sub3">Reactores</h3><ul class="rx">${r.map((x) => `<li><span>${esc(x.n)}<br><small>${x.inicio ? 'desde ' + x.inicio + ' · ' : ''}${yr(x)}</small></span><b>${x.mw ? grp(x.mw) + ' MW' : 'sin dato'}</b></li>`).join('')}</ul>` : ''}
${n.kind === 'central' ? `<div class="stat2"><div><span>Hasta 10 km</span><b>${grp(n.zona1.pop)} hab.</b><span>${grp(n.zona1.munis)} municipios</span></div><div><span>De 10 a 30 km</span><b>${grp(n.zona2.pop)} hab.</b><span>${grp(n.zona2.munis)} municipios</span></div></div>` : ''}
${n.owners && n.owners.length ? `<p class="m-sent">Titulares: ${n.owners.map(esc).join('; ')}.</p>` : ''}${n.nota ? `<p class="m-sent">${esc(n.nota)}</p>` : ''}
<p class="ciu-note">${esc(NOTAS.nearest_nuc)} ${esc(SRC_NUC)}</p><button class="xbtn" id="clr">Volver a España</button>`;
}
function card() {
  const el = $('card'), L = used();
  if (ST.nuc != null) { el.innerHTML = nucCard(NUC[ST.nuc]); return; }
  if (!ST.sel) {
    const pu = L.filter((h) => h.d === 'pu'), pr = L.filter((h) => h.d === 'pr'), ot = L.filter((h) => h.d === 'ot'), b = sumB(L);
    const top = [...L].sort((x, y) => y.b - x.b).slice(0, 5);
    el.innerHTML = `<div class="name">España</div><div class="meta">${ST.fun ? esc(FUN_SHORT[ST.fun]) : 'Todos los hospitales con internamiento'}</div>
<div class="stat2"><div><span>Hospitales</span><b>${grp(L.length)}</b></div><div><span>Camas</span><b>${grp(b)}</b></div></div>
${stack([{ v: sumB(pu), color: TIT.pu.color, label: 'Públicos' }, { v: sumB(pr), color: TIT.pr.color, label: 'Privados' }, { v: sumB(ot), color: TIT.ot.color, label: 'Otros' }])}
<div class="fnrow"><span>${titBadge('pu')}</span><span>${grp(pu.length)} · ${grp(sumB(pu))} camas</span><span>${titBadge('pr')}</span><span>${grp(pr.length)} · ${grp(sumB(pr))} camas</span><span>${titBadge('ot')}</span><span>${grp(ot.length)} · ${grp(sumB(ot))} camas</span></div>
<p class="m-sent">Toca un municipio para ver sus hospitales y el hospital general más cercano.</p>
<h3 class="sub3">Los 5 con más camas</h3>${top.map(hospCard).join('')}<p class="ciu-note">${esc(SRC_HOSP)}</p>`;
    return;
  }
  const c = ST.sel, r = rowOf(c), ids = HBY[c] || [], nn = HO.nearest[c], nh = nn ? { km: nn[0], h: HOSP[nn[1]] } : null, nu = NU.near[c], pop = popOf(c);
  const hs = ids.map((i) => HOSP[i]).filter(fits).sort((x, y) => y.b - x.b), b = sumB(hs);
  el.innerHTML = `<div class="name">${esc(r[1])}</div><div class="meta">${esc(provOf(c).name)} · ${esc(CCAA[r[3]] || '')} · ${pop ? grp(pop) + ' habitantes' : 'población sin dato'}</div>
${ST.fun ? `<p class="m-sent">Con la función: ${esc(FUN_SHORT[ST.fun] || ST.fun)}</p>` : ''}
<div class="stat2"><div><span>Hospitales</span><b>${grp(hs.length)}</b></div><div><span>Camas</span><b>${grp(b)}</b>${pop && b ? `<span>${dec(b / pop * 1000, 2)} por 1.000 hab.</span>` : ''}</div></div>
${nh ? `<div class="near">${nh.km === 0 ? '<b>Tiene hospital general.</b>' : `Hospital general más cercano: <b>${esc(nh.h.n)}</b> en ${esc(nameOf(nh.h.m))}, a <b>${km(nh.km)}</b> en línea recta.`}</div>` : ''}
${nu ? `<div class="near">A <b>${km(nu[0])}</b> de ${esc(NUC[nu[1]].name)}: ${nu[0] <= NU.meta.rings.ring1_km ? 'zona de 10 km' : 'zona de 10 a 30 km'}.</div>` : ''}
${hs.length ? hs.map(hospCard).join('') : `<p class="m-sent">${ST.fun ? 'Este municipio no tiene ningún hospital con esa función.' : 'Este municipio no tiene ningún hospital en el catálogo.'}</p>`}
<p class="ciu-note">${esc(NOTAS.distancia)}</p><button class="xbtn" id="clr">Volver a España</button>`;
}
function legend() {
  const dots = (title, items) => `<span><b>${esc(title)}</b></span>` + items.map((it) => `<span><i class="dt" style="background:${it[0]}"></i>${esc(it[1])}</span>`).join('');
  let h = '';
  if (ST.show !== 'n') h += dots('Hospitales (color: titularidad)', HO.types.map((t) => [t.color, t.name]));
  if (ST.show !== 'h') h += `<span><b>Centrales</b></span><span><i class="dt" style="background:${TC.central}"></i>sitio nuclear</span><span><i class="ring"></i>10 km</span><span><i class="ring r2"></i>30 km</span>`;
  h += `<span><i style="background:${WITHH}"></i>con hospital</span>`;
  $('legend1').innerHTML = h;
}

// ---- canvas map (shapes in a 1000x919 box, Canarias already placed, Ceuta and Melilla enlarged in insets)
const cv = () => $('cv');
const fillOf = (i) => (HBY[ROWS[i][0]] && ST.show !== 'n' ? WITHH : MUTED);
function dot(ctx, x, y, r, color, o = {}) { ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fillStyle = color; ctx.globalAlpha = o.alpha == null ? 0.82 : o.alpha; ctx.fill(); ctx.globalAlpha = 1; ctx.lineWidth = o.lw || 0.6; ctx.strokeStyle = o.stroke || TH.halo; ctx.stroke(); }
function ring(ctx, x, y, r, color, o = {}) { ctx.save(); ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); if (o.fill) { ctx.globalAlpha = o.fill; ctx.fillStyle = color; ctx.fill(); ctx.globalAlpha = 1; } ctx.setLineDash([4, 3]); ctx.lineWidth = o.lw || 1.2; ctx.strokeStyle = color; ctx.stroke(); ctx.restore(); }
function layout() { const r = $('map1').getBoundingClientRect(); GG.w = Math.max(1, r.width); GG.h = Math.max(1, r.height); GG.dpr = Math.min(devicePixelRatio || 1, 2); cv().width = Math.round(GG.w * GG.dpr); cv().height = Math.round(GG.h * GG.dpr); cv().style.width = GG.w + 'px'; cv().style.height = GG.h + 'px'; GG.s = Math.min(GG.w / M.w, GG.h / M.h); GG.ox = (GG.w - M.w * GG.s) / 2; GG.oy = (GG.h - M.h * GG.s) / 2; }
function draw() {
  if (!GG.w) layout(); const ctx = cv().getContext('2d'); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv().width, cv().height);
  ctx.setTransform(GG.dpr * GG.s, 0, 0, GG.dpr * GG.s, GG.dpr * GG.ox, GG.dpr * GG.oy);
  ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = TH.inset; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.roundRect(558, 712, 428, 200, 8); ctx.stroke(); ctx.restore();
  ctx.fillStyle = TH.label; ctx.font = '600 13px Geist,"Segoe UI",system-ui,sans-serif'; ctx.fillText('Canarias', 568, 730);
  ctx.lineWidth = 0.12; ctx.strokeStyle = TH.edge2;
  PATHS.forEach((p, i) => { if (!p) return; ctx.fillStyle = fillOf(i); ctx.fill(p); ctx.stroke(p); });
  INSETS.forEach((ins) => { const i = IDX[ins.code], [bx, by, bw, bh_] = ins.box; ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = TH.inset; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.roundRect(bx, by, bw, bh_, 8); ctx.stroke(); ctx.restore(); ctx.fillStyle = TH.label; ctx.font = '600 13px Geist,"Segoe UI",system-ui,sans-serif'; ctx.fillText(ins.name, bx + 10, by + 18);
    ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.fillStyle = fillOf(i); ctx.fill(PATHS[i]); ctx.restore(); });
  ctx.save();
  if (ST.show !== 'n') used().slice().sort((x, y) => y.b - x.b).forEach((h) => { const p = boxPos(h.m); if (p) dot(ctx, p[0], p[1], hospR(h.b), TIT[h.d].color); });
  if (ST.show !== 'h') NUC.forEach((n) => { if (n.kind !== 'almacen') { ring(ctx, n.bx, n.by, RING.r2, TH.ring2, { lw: 1.4 / GG.s }); ring(ctx, n.bx, n.by, RING.r1, TH.ring1, { fill: 0.12, lw: 1.4 / GG.s }); } dot(ctx, n.bx, n.by, 4.5, TC[n.kind], { alpha: 1, lw: 1.2 }); });
  ctx.restore();
  if (ST.nuc != null) { const n = NUC[ST.nuc]; ctx.beginPath(); ctx.arc(n.bx, n.by, 8, 0, 7); ctx.lineWidth = 2 / GG.s; ctx.strokeStyle = TH.ink; ctx.stroke(); }
  if (ST.sel && PATHS[IDX[ST.sel]]) {
    const i = IDX[ST.sel], ins = INSETS.find((x) => x.code === ST.sel); ctx.strokeStyle = TH.ink; ctx.lineWidth = 1.8 / GG.s; ctx.stroke(PATHS[i]);
    if (ins) { ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.lineWidth = 1.8 / (KIN * GG.s); ctx.stroke(PATHS[i]); ctx.restore(); }
    else { const p = boxPos(ST.sel); if (p) { ctx.beginPath(); ctx.arc(p[0], p[1], 7, 0, 7); ctx.lineWidth = 2 / GG.s; ctx.stroke(); } }
  }
}
let pick = null;
function buildPick() { const c = document.createElement('canvas'); c.width = Math.round(GG.w); c.height = Math.round(GG.h); const ctx = c.getContext('2d', { willReadFrequently: true }); ctx.imageSmoothingEnabled = false; ctx.setTransform(GG.s, 0, 0, GG.s, GG.ox, GG.oy); const col = (i) => `rgb(${(i + 1) & 255},${((i + 1) >> 8) & 255},${(i + 1) >> 16})`;
  PATHS.forEach((p, i) => { if (p) { ctx.fillStyle = col(i); ctx.fill(p); } });
  INSETS.forEach((ins) => { const i = IDX[ins.code]; ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.fillStyle = col(i); ctx.fill(PATHS[i]); ctx.restore(); }); pick = ctx; }
function pickAt(x, y) { if (!pick) buildPick(); for (const [dx, dy] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) { const px = Math.round(x + dx), py = Math.round(y + dy); if (px < 0 || py < 0 || px >= pick.canvas.width || py >= pick.canvas.height) continue; const d = pick.getImageData(px, py, 1, 1).data, n = d[0] | (d[1] << 8) | (d[2] << 16); if (n && d[3] === 255 && n - 1 < ROWS.length) return ROWS[n - 1][0]; } return null; }
const unbox = (px, py) => [(px - GG.ox) / GG.s, (py - GG.oy) / GG.s];
// a nuclear site under the pointer (only when the chip shows them)
function nucAt(px, py) { if (ST.show === 'h') return -1; const [bx, by] = unbox(px, py); return NUC.findIndex((n) => Math.hypot(bx - n.bx, by - n.by) < 8); }

// ---- state in the hash: #m=<INE code> or #n=<nuclear site id>. Plain anchors (#mapa, #ccaa...) leave the selection alone.
const hashParams = () => new URLSearchParams(location.hash.replace(/^#/, ''));
function hashState() {
  const p = hashParams(), m = p.get('m'), n = p.get('n');
  if (m && IDX[m] != null) return { sel: m, nuc: null };
  const i = n ? NUC.findIndex((x) => x.id === n) : -1;
  return i >= 0 ? { sel: null, nuc: i } : { sel: null, nuc: null };
}
function apply(s) { ST.sel = s.sel; ST.nuc = s.nuc; shell.setMunicipality(s.sel); card(); draw(); if (document.getElementById('nucblk')) markNuc(); }
function select(s) {
  if (s.sel === ST.sel && s.nuc === ST.nuc) return;
  const h = s.sel ? '#m=' + s.sel : s.nuc != null ? '#n=' + NUC[s.nuc].id : '';
  try { history.pushState(null, '', h || location.pathname + location.search); } catch (_) { /* file:// or blocked: state stays in memory */ }
  apply(s);
}
function onNav() {
  const h = location.hash.replace(/^#/, ''), p = new URLSearchParams(h);
  if (p.has('m') || p.has('n')) apply(hashState());
  else if (!h) apply({ sel: null, nuc: null });
}

function wire() {
  const tip = $('tip'), box = $('mapbox'), loc = (e) => { const r = cv().getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const showTip = (e, html) => { const b = box.getBoundingClientRect(); tip.innerHTML = html; tip.hidden = false; tip.style.left = Math.max(0, Math.min(e.clientX - b.left + 14, b.width - 210)) + 'px'; tip.style.top = e.clientY - b.top + 14 + 'px'; };
  new ResizeObserver(() => { layout(); pick = null; draw(); }).observe($('map1'));
  cv().addEventListener('mousemove', (e) => {
    const [px, py] = loc(e), ni = nucAt(px, py);
    if (ni >= 0) { const n = NUC[ni]; cv().style.cursor = 'pointer'; showTip(e, `<b>${esc(n.name)}</b><span>${n.kind === 'almacen' ? 'almacén de residuos' : (n.n_live ? grp(n.mw_live) + ' MW' : 'sin potencia en funcionamiento')} · ${esc(n.muni)}</span>`); return; }
    const c = pickAt(px, py); if (!c) { tip.hidden = true; cv().style.cursor = ''; return; }
    cv().style.cursor = 'pointer'; const ids = HBY[c] || [];
    showTip(e, `<b>${esc(nameOf(c))}</b><span>${ids.length ? (ids.length === 1 ? '1 hospital' : grp(ids.length) + ' hospitales') + ' · ' + grp(sumB(ids.map((i) => HOSP[i]))) + ' camas' : 'sin hospital'}</span>`);
  });
  cv().addEventListener('mouseleave', () => (tip.hidden = true));
  cv().addEventListener('click', (e) => { const [px, py] = loc(e), ni = nucAt(px, py); if (ni >= 0) select({ sel: null, nuc: ni }); else select({ sel: pickAt(px, py), nuc: null }); });
  $('card').addEventListener('click', (e) => { if (e.target.id === 'clr') select({ sel: null, nuc: null }); });
  $('chips').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; ST.show = b.dataset.s; document.querySelectorAll('#chips .chip').forEach((x) => x.setAttribute('aria-pressed', x === b)); legend(); draw(); });
  $('fun').addEventListener('change', (e) => { ST.fun = e.target.value; card(); draw(); });
  addEventListener('themechange', () => { readTheme(); legend(); draw(); }); // the theme button of the sidebar (shell/shell.js)
  addEventListener('popstate', onNav);
  addEventListener('hashchange', onNav);
}

async function start() {
  try { [SI, HO, NU] = await Promise.all([getJSON('../data/simple.json'), getJSON('../data/hospitales.json'), getJSON('../data/nucleares.json')]); }
  catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se han podido cargar los datos de servicios (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try {
    M = SI.shapes; prepare(); page(); footer();
    PATHS = ROWS.map((r) => (M.munis[r[0]] ? new Path2D(M.munis[r[0]]) : null));
    INSETS.forEach((ins) => { const [x0, y0, x1, y1] = bbOf(ins.code), [bx, by, bw, bh_] = ins.box; ins.t = { tx: bx + bw / 2 - ((x0 + x1) / 2) * KIN, ty: by + 10 + (bh_ - 10) / 2 - ((y0 + y1) / 2) * KIN }; });
    const hs = hashState(); ST.sel = hs.sel; ST.nuc = hs.nuc;
    shell.setRows(ROWS, Object.fromEntries(SI.provinces.map((p) => [p.code, p.name])));
    shell.onPick((code) => select({ sel: IDX[code] != null ? code : null, nuc: null }));
    shell.setMunicipality(ST.sel);
    layout(); legend(); card(); draw(); wire(); wireNuc(); markNuc();
  } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se ha podido mostrar la página de servicios (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  window.servicios = { select, state: ST, nucCard, NUC: () => NUC, get ready() { return !!ROWS; } };
}
start();

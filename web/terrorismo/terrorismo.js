// Terrorismo (web/terrorismo.html#m=<código INE>): people killed by terrorism per municipality of the act (proportional circles on a canvas map), a yearly chart and a table by community.
// Data: data/simple.json (shapes, municipalities, provinces), data/terrorismo.json (counts) and data/informe.json (licence, first and last year). All carry the data version
// of the page (terrorismo.js?v=N&d=D -> data/x.json?v=D), the same D the map page uses, so the browser cache is shared.
// Guards (public repo): people killed are counted, never attacks; no names of victims and no detail of any single attack. Any count under the threshold (umbral, 5) per municipality,
// province, community or year is shown as "1-4"; a total that adds "1-4" municipalities is a range "N a M" (or "al menos N"), never an invented exact number.
import { shell } from '../shell/shell.js?v=1';
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const dateEs = (s) => { const [y, m, d] = s.split('-').map(Number); return d + ' de ' + MESES[m - 1] + ' de ' + y; };

const LO = '1-4';
// Canvas colours come from the theme (shell/shell.css, terrorismo.css): read at paint time and again on every theme change.
const cssVar = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
const TH = {};
function readTheme() {
  Object.assign(TH, {
    nodata: cssVar('--t-nodata', '#e4e2db'), line: cssVar('--t-stroke', 'rgba(255,255,255,.7)'), frame: cssVar('--inset', '#aeb8b4'), label: cssVar('--t-frame-t', '#6b7773'),
    ink: cssVar('--ink', '#16211f'), circ: cssVar('--t-circ', 'rgba(180,83,9,.5)'), circLo: cssVar('--t-circ-lo', 'rgba(180,83,9,.18)'), circS: cssVar('--t-circ-s', '#8a4a0b'),
  });
}
readTheme();
const ST = { sel: null };
let M, ROWS, IDX, PATHS, TM, MV, PROV, CCAA, SPAIN, CCAAS, ANUAL, EXACT, TOP10, NMUNI, NEXACT, NLO, SORTED, PTS, mv1, UMBRAL;

// ---- values: 0 (sin registros) | "1-4" | integer >= 5. Nothing below the threshold is ever a number.
const isLo = (v) => v === LO;
const fmt = (v) => (v === 0 || v == null ? '0' : isLo(v) ? '1-4' : grp(v));
const sent = (v) => (v === 0 || v == null ? 'Sin registros en este listado' : isLo(v) ? 'Entre 1 y 4 personas fallecidas' : grp(v) + ' personas fallecidas');
// aggregate {ex, nlo, n, lo, hi}: territory totals. No "1-4" municipality -> exact; else range.
const rng = (o) => (o.n === 0 ? '0' : o.nlo === 0 ? grp(o.lo) : o.hi <= 4 ? '1-4' : grp(o.lo) + ' a ' + grp(o.hi));
const munisTxt = (o) => grp(o.n) + (o.nlo ? ' (' + grp(o.nlo) + ' con 1-4)' : '');
const mv = (c) => (MV[c] == null ? 0 : MV[c]);
const prow = (c) => ROWS[IDX[c]]; // [code, name, province, ccaa, population]
const CLS_LAB = ['Sin registros', '1-4', '5 a 19', '20 a 99', '100 o más'];
const clsMuni = (v) => (v === 0 || v == null ? 0 : isLo(v) ? 1 : v < 20 ? 2 : v < 100 ? 3 : 4);
// proportional circles: r = 34*sqrt(n/400) in box units; "1-4" = small fixed circle
const circR = (v) => (v === 0 || v == null ? 0 : isLo(v) ? 3 : 34 * Math.sqrt(v / 400));
const circLegend = () => '<span><b>Personas fallecidas</b></span>' + [5, 50, 400].map((n) => `<span><i class="cc" style="width:${Math.max(8, 2 * circR(n) * 0.5)}px;height:${Math.max(8, 2 * circR(n) * 0.5)}px"></i>${n}</span>`).join('') + '<span><i class="cc lo" style="width:8px;height:8px"></i>1-4</span>';

const kpi = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
const bh = (num, title, id) => `<div class="bh"><div><p class="eyebrow">${num}</p><h2 id="${id}">${esc(title)}</h2></div><p class="src">Fuente: Ministerio del Interior <a class="cond" href="#condiciones">(ver condiciones)</a></p></div>`;
const kv = (a) => `<ul class="kv">${a.map(([l, v]) => `<li><span>${esc(l)}</span><b>${v}</b></li>`).join('')}</ul>`;
const AVISO = 'Se cuentan personas fallecidas, no atentados. El municipio es el del lugar del atentado, no el de residencia. La fuente no identifica la autoría. Los municipios, provincias, comunidades o años con menos de 5 se muestran como «1-4»; cuando un total suma municipios «1-4» se da como rango.';
const LEG = '<div class="legline"><span><i class="es"></i>España</span><span><i class="ex"></i>Extranjero</span><span><i class="lo"></i>1-4 (altura fija)</span></div>';
const condiciones = () => `<section class="cond-box" id="condiciones" tabindex="-1" aria-labelledby="h-cond"><h3 id="h-cond">Datos y condiciones de uso</h3><ul class="kv2">
<li><span>Origen</span><b>${esc(TM.origen.replace(/^Origen de los datos: /, ''))}: listado de fallecidos indemnizados</b></li>
<li><span>Fecha del documento</span><b>${esc(dateEs(TM.fecha_documento))}</b></li>
<li><span>Licencia</span><b>${esc(TM.licencia)}.</b></li>
<li><span>Elaboración</span><b>${esc(TM.elaboracion)}</b></li></ul></section>`;
const avisos = () => `<ul class="tavisos"><li><b>Qué se cuenta.</b> ${esc(AVISO)}</li><li><b>Autoría.</b> ${esc(TM.universo)}</li></ul>`;

// ---- data -> what the maqueta precomputed in build_data.py (same result)
function prepare(SI, TT, INF) {
  const ix = Object.fromEntries(SI.munis.cols.map((c, i) => [c, i]));
  M = { w: SI.shapes.w, h: SI.shapes.h, shapes: SI.shapes.munis, cent: SI.munis_centroid };
  ROWS = SI.munis.rows.map((r) => [r[ix.code], r[ix.name], r[ix.province], r[ix.ccaa], r[ix.population]]);
  IDX = {}; ROWS.forEach((r, i) => (IDX[r[0]] = i));
  UMBRAL = TT.meta.umbral;
  const TI = INF.terrorismo;
  TM = { ...TT.meta, licencia: INF.meta.licences.terrorismo + '; se cita el origen y no se desvirtúa el contenido', first_year: TI.first_year, last_year: TI.last_year };
  MV = TT.municipios;
  const agg = (codes) => {
    const ex = codes.reduce((s, c) => s + (MV[c] === LO ? 0 : MV[c]), 0), nlo = codes.filter((c) => MV[c] === LO).length;
    return { ex, nlo, n: codes.length, lo: ex + nlo, hi: ex + (UMBRAL - 1) * nlo };
  };
  const codes = Object.keys(MV).filter((c) => IDX[c] != null);
  const byProv = {}, byCcaa = {};
  codes.forEach((c) => { (byProv[ROWS[IDX[c]][2]] ||= []).push(c); (byCcaa[ROWS[IDX[c]][3]] ||= []).push(c); });
  PROV = {}; CCAA = {};
  SI.provinces.forEach((p) => { PROV[p.code] = { name: p.name, ccaa: p.ccaa, ccaa_name: p.ccaa_name, pop: p.population, ...agg(byProv[p.code] || []) }; (CCAA[p.ccaa] ||= { name: p.ccaa_name, pop: 0 }).pop += p.population; });
  CCAAS = Object.entries(CCAA).map(([code, c]) => ({ code, ...c, ...agg(byCcaa[code] || []) }));
  CCAAS.forEach((c) => (CCAA[c.code] = c));
  SPAIN = agg(codes);
  if (!(SPAIN.lo <= TM.en_espana && TM.en_espana <= SPAIN.hi)) throw new Error('el total municipal no cuadra con el del listado');
  // yearly: integer >= threshold, 0 (sin registros) or "1-4"; never a number below the threshold
  const guard = (n) => (!n ? 0 : n < UMBRAL ? LO : n);
  const E = TT.anual.espana, X = TT.anual.extranjero, ys = Object.keys(E).concat(Object.keys(X)).map(Number);
  const y0 = Math.min(...ys), y1 = Math.max(...ys);
  ANUAL = []; for (let y = y0; y <= y1; y++) ANUAL.push({ y, e: guard(E[y] || 0), x: guard(X[y] || 0) });
  EXACT = codes.filter((c) => !isLo(mv(c))).sort((a, b) => mv(b) - mv(a));
  TOP10 = EXACT.slice(0, 10);
  NMUNI = codes.length; NEXACT = EXACT.length; NLO = NMUNI - NEXACT;
  SORTED = codes.sort((a, b) => circR(mv(b)) - circR(mv(a)));
}

// ---- table by community
function rbar(o, max) { const col = 'var(--t-es)'; return `<div class="track rg" role="img" aria-label="${esc(rng(o))} personas fallecidas"><i style="left:0;width:${Math.max(0.8, o.lo / max * 100)}%;background:${col}"></i>${o.hi > o.lo ? `<i class="hi" style="left:${o.lo / max * 100}%;width:${(o.hi - o.lo) / max * 100}%;background:${col};opacity:.35"></i>` : ''}</div>`; }
function tablaCcaa() {
  const a = CCAAS.filter((c) => c.n > 0).sort((x, y) => y.hi - x.hi || y.lo - x.lo), max = Math.max(...a.map((c) => c.hi));
  return `<div class="tw"><table class="mtab"><thead><tr><th>Comunidad</th><th class="num">Municipios con víctimas</th><th class="num">Personas fallecidas</th><th class="rep">Reparto</th></tr></thead><tbody>${a.map((c) => `<tr><td data-l="Comunidad">${esc(c.name)}</td><td class="num" data-l="Municipios con víctimas">${grp(c.n)}${c.nlo ? `<small>${grp(c.nlo)} con 1-4</small>` : ''}</td><td class="num" data-l="Personas fallecidas">${rng(c)}${c.nlo ? '<small>rango: incluye «1-4»</small>' : ''}</td><td class="rep">${rbar(c, max)}</td></tr>`).join('')}<tr class="sub"><td data-l="Comunidad">España</td><td class="num" data-l="Municipios con víctimas">${grp(SPAIN.n)}</td><td class="num" data-l="Personas fallecidas">${rng(SPAIN)}<small>suma municipal; el total del listado en España es ${grp(TM.en_espana)}</small></td><td class="rep"></td></tr></tbody></table></div>`;
}

// ---- yearly chart (convention of informe.js `views`: a year with 1 to 4 is a FIXED low bar, class lo, label "1-4"; never an exact height)
let _ach = 0;
function anual(o = {}) {
  const ext = o.ext !== false, id = ++_ach, A = ANUAL, LOH = 4, val = (v) => (v === 0 ? 0 : isLo(v) ? LOH : v);
  const mx = Math.max(...A.map((a) => val(a.e) + (ext ? val(a.x) : 0))), step = mx > 150 ? 50 : 20, top = Math.ceil(mx / step) * step;
  const build = (W, H, ml, mr, mt, mb, every, fs) => {
    const iw = W - ml - mr, ih = H - mt - mb, bw = iw / A.length, y = (v) => mt + ih - v / top * ih, x = (i) => ml + i * bw;
    let s = `<svg class="${W > 500 ? 'wide' : 'narrow'}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Personas fallecidas por año, de ${A[0].y} a ${A[A.length - 1].y}${ext ? ', España y extranjero' : ', España'}. Un año con menos de 5 se dibuja con altura fija y etiqueta 1-4."><defs><pattern id="hlo${id}${W}" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" style="fill:var(--t-lo-bg)"/><rect width="2.6" height="6" style="fill:var(--t-lo)"/></pattern></defs>`;
    for (let t = 0; t <= top; t += step) s += `<line class="gl" x1="${ml}" x2="${W - mr}" y1="${y(t)}" y2="${y(t)}"/><text class="axt" x="${ml - 6}" y="${y(t) + 4}" text-anchor="end" style="font-size:${fs}px">${t}</text>`;
    A.forEach((a, i) => {
      const e = val(a.e), xx = ext ? val(a.x) : 0, tipTxt = `${a.y}: España ${fmt(a.e)}${ext ? '; extranjero ' + fmt(a.x) : ''}`;
      s += `<g class="yr" tabindex="0" data-tip="${esc(tipTxt)}"><title>${esc(tipTxt)}</title><rect class="hit" x="${x(i)}" y="${mt}" width="${bw}" height="${ih}"/>`;
      if (e) s += `<rect class="b-es${isLo(a.e) ? ' lo' : ''}" x="${x(i) + bw * 0.12}" width="${bw * 0.76}" y="${y(e)}" height="${y(0) - y(e)}"${isLo(a.e) ? ` style="fill:url(#hlo${id}${W})"` : ''}/>`;
      if (xx) s += `<rect class="b-ex${isLo(a.x) ? ' lo' : ''}" x="${x(i) + bw * 0.12}" width="${bw * 0.76}" y="${y(e + xx)}" height="${y(e) - y(e + xx)}"${isLo(a.x) ? ` style="fill:url(#hlo${id}${W})"` : ''}/>`;
      s += '</g>';
      if (a.y % every === 0) s += `<text class="axt" x="${x(i) + bw / 2}" y="${H - mb + 16}" text-anchor="middle" style="font-size:${fs}px">${a.y}</text>`;
    });
    return s + `<line class="ax" x1="${ml}" x2="${W - mr}" y1="${y(0)}" y2="${y(0)}"/></svg>`;
  };
  const wH = o.h || 280;
  return `<div class="ach" data-ach>${build(1000, wH, 40, 10, 10, 26, 10, 12)}${build(400, Math.round(wH * 0.85), 30, 6, 8, 24, 20, 11)}<div class="tip" hidden></div></div>`;
}
// hover/touch tooltip for every yearly chart under root
function anualTip(root) {
  (root || document).querySelectorAll('[data-ach]').forEach((box) => {
    const tip = box.querySelector('.tip'), show = (g, e) => { const b = box.getBoundingClientRect(); tip.innerHTML = `<b>${esc(g.dataset.tip)}</b>`; tip.hidden = false; const r = g.getBoundingClientRect(); tip.style.left = Math.max(0, Math.min(r.left - b.left + r.width / 2 - 60, b.width - 190)) + 'px'; tip.style.top = Math.max(0, (e && e.clientY ? e.clientY - b.top : r.top - b.top) - 48) + 'px'; };
    box.addEventListener('mouseover', (e) => { const g = e.target.closest('g.yr'); if (g) show(g, e); });
    box.addEventListener('focusin', (e) => { const g = e.target.closest('g.yr'); if (g) show(g); });
    box.addEventListener('click', (e) => { const g = e.target.closest('g.yr'); if (g) show(g, e); });
    box.addEventListener('mouseleave', () => (tip.hidden = true));
    box.addEventListener('focusout', () => (tip.hidden = true));
  });
}

// ---- map engine (canvas, 1000x919 box, Canarias already placed in its dashed frame, Ceuta and Melilla enlarged in insets)
const INSETS = [{ code: '51001', name: 'Ceuta', box: [186, 806, 120, 96] }, { code: '52001', name: 'Melilla', box: [318, 806, 120, 96] }];
const KIN = 11;
const bbOf = (code) => { const n = (M.shapes[code] || '').match(/-?\d+(?:\.\d+)?/g) || [], xs = n.filter((_, j) => j % 2 === 0).map(Number), ys = n.filter((_, j) => j % 2 === 1).map(Number); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
const posOf = (code) => { const ins = INSETS.find((x) => x.code === code); return ins ? ins.c : M.cent[code] || null; };
function mapView(o) {
  const el = o.el;
  let wrap = el.querySelector('.svgwrap'), tip = el.querySelector('.tip');
  if (!wrap) { wrap = document.createElement('div'); wrap.className = 'svgwrap'; wrap.innerHTML = '<canvas role="img" aria-label="' + esc(o.label) + '"></canvas>'; el.prepend(wrap); }
  const cv = wrap.querySelector('canvas');
  if (!tip) { tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true; el.appendChild(tip); }
  const G = { s: 1, ox: 0, oy: 0, w: 0, h: 0, dpr: 1 }, LW = o.lw || 0.12;
  let pick = null;
  const T_ = (x, y) => [G.ox + x * G.s, G.oy + y * G.s];
  T_.px = (n) => n / G.s; T_.pos = posOf; Object.defineProperty(T_, 's', { get: () => G.s });
  function layout() { const r = wrap.getBoundingClientRect(); G.w = Math.max(1, r.width); G.h = Math.max(1, r.height); G.dpr = Math.min(devicePixelRatio || 1, 2); cv.width = Math.round(G.w * G.dpr); cv.height = Math.round(G.h * G.dpr); G.s = Math.min(G.w / M.w, G.h / M.h); G.ox = (G.w - M.w * G.s) / 2; G.oy = (G.h - M.h * G.s) / 2; pick = null; }
  function frame(ctx, x, y, w, h, name) { ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = TH.frame; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.roundRect(x, y, w, h, 8); ctx.stroke(); ctx.restore(); ctx.fillStyle = TH.label; ctx.font = '600 13px "Segoe UI",system-ui,sans-serif'; ctx.fillText(name, x + 10, y + 18); }
  function draw() {
    if (!G.w) layout();
    const ctx = cv.getContext('2d'); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height);
    ctx.setTransform(G.dpr * G.s, 0, 0, G.dpr * G.s, G.dpr * G.ox, G.dpr * G.oy);
    frame(ctx, 558, 712, 428, 200, 'Canarias');
    ctx.lineWidth = LW; ctx.strokeStyle = TH.line;
    PATHS.forEach((p, i) => { if (!p) return; ctx.fillStyle = TH.nodata; ctx.fill(p); ctx.stroke(p); });
    INSETS.forEach((ins) => { const i = IDX[ins.code], [bx, by, bw, bh_] = ins.box; frame(ctx, bx, by, bw, bh_, ins.name); ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.fillStyle = TH.nodata; ctx.fill(PATHS[i]); ctx.restore(); });
    const sel = o.selected();
    if (sel) { const i = IDX[sel], ins = INSETS.find((x) => x.code === sel); if (i != null && PATHS[i]) { ctx.strokeStyle = TH.ink; ctx.lineWidth = 1.8 / G.s; ctx.stroke(PATHS[i]); if (ins) { ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.lineWidth = 1.8 / (KIN * G.s); ctx.stroke(PATHS[i]); ctx.restore(); } } }
    ctx.save(); o.overlay(ctx, T_); ctx.restore();
  }
  function buildPick() { const c = document.createElement('canvas'); c.width = Math.round(G.w); c.height = Math.round(G.h); const ctx = c.getContext('2d', { willReadFrequently: true }); ctx.imageSmoothingEnabled = false; ctx.setTransform(G.s, 0, 0, G.s, G.ox, G.oy); const col = (i) => `rgb(${(i + 1) & 255},${((i + 1) >> 8) & 255},${(i + 1) >> 16})`;
    PATHS.forEach((p, i) => { if (p) { ctx.fillStyle = col(i); ctx.fill(p); } });
    INSETS.forEach((ins) => { const i = IDX[ins.code]; ctx.save(); ctx.translate(ins.t.tx, ins.t.ty); ctx.scale(KIN, KIN); ctx.fillStyle = col(i); ctx.fill(PATHS[i]); ctx.restore(); }); pick = ctx; }
  function pickAt(x, y) {
    const bx = (x - G.ox) / G.s, by = (y - G.oy) / G.s; let best = null;
    o.points().forEach((p) => { const d = Math.hypot(p.x - bx, p.y - by), r = Math.max(p.r, 5 / G.s); if (d <= r && (!best || p.r < best.r)) best = p; });
    if (best) return best.code;
    if (!pick) buildPick();
    for (const [dx, dy] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) { const px = Math.round(x + dx), py = Math.round(y + dy); if (px < 0 || py < 0 || px >= pick.canvas.width || py >= pick.canvas.height) continue; const d = pick.getImageData(px, py, 1, 1).data, n = d[0] | (d[1] << 8) | (d[2] << 16); if (n && d[3] === 255 && n - 1 < ROWS.length) return ROWS[n - 1][0]; }
    return null;
  }
  const loc = (e) => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  cv.addEventListener('mousemove', (e) => { const c = pickAt(...loc(e)), h = c ? o.tip(c) : null; if (!h) { tip.hidden = true; return; } const b = el.getBoundingClientRect(); tip.innerHTML = h; tip.hidden = false; tip.style.left = Math.max(0, Math.min(e.clientX - b.left + 14, b.width - 210)) + 'px'; tip.style.top = e.clientY - b.top + 14 + 'px'; });
  cv.addEventListener('mouseleave', () => (tip.hidden = true));
  cv.addEventListener('click', (e) => o.onPick(pickAt(...loc(e))));
  layout(); draw();
  new ResizeObserver(() => { layout(); draw(); }).observe(wrap);
  return { redraw: draw };
}

// ---- page
function page() {
  const nav = `<section class="band" aria-labelledby="h-terr"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1 id="h-terr">Terrorismo</h1>
<p class="lede ta-lead">Personas fallecidas por terrorismo en el listado del Ministerio del Interior, municipio a municipio y año a año, de ${TM.first_year} a ${TM.last_year}. Se cuentan personas, no atentados, y la fuente no identifica la autoría.</p>
<ul class="kpis">${kpi('Personas fallecidas', grp(TM.total), 'Todas las autorías, listado de ' + dateEs(TM.fecha_documento)) + kpi('En España', grp(TM.en_espana), 'Municipio del lugar del atentado') + kpi('En el extranjero', grp(TM.extranjero), 'Fuera de España') + kpi('Municipios con víctimas', grp(SPAIN.n), grp(SPAIN.n - SPAIN.nlo) + ' con 5 o más y ' + grp(SPAIN.nlo) + ' con 1-4')}</ul></div></section>`;
  $('app').innerHTML = nav + `<section class="blk" id="mapa" aria-labelledby="h-m"><div class="wrap">${bh('1 · Mapa', 'Personas fallecidas por municipio del atentado', 'h-m')}
<div class="mapgrid"><div class="mapbox" id="mapbox"><div class="legend wrap2">${circLegend()}</div></div>
<aside class="card" id="card" aria-live="polite"></aside></div>
<p class="mapnote">El área del círculo es proporcional al número de personas fallecidas; los círculos con borde discontinuo son municipios con 1-4.</p>
${condiciones()}${avisos()}</div></section>
<section class="blk alt" id="anual" aria-labelledby="h-a"><div class="wrap">${bh('2 · Por año', 'Personas fallecidas por año, ' + ANUAL[0].y + '-' + ANUAL[ANUAL.length - 1].y, 'h-a')}
${LEG}<div id="ach">${anual({ ext: true, h: 300 })}</div>
<p class="acap">Todas las autorías. Un año con 1 a 4 personas se dibuja con altura fija baja y su etiqueta dice «1-4».</p></div></section>
<section class="blk" id="comunidades" aria-labelledby="h-c"><div class="wrap">${bh('3 · Por comunidad', 'Municipios con víctimas y personas fallecidas por comunidad', 'h-c')}
${tablaCcaa()}
<p class="note">Cuando una comunidad suma municipios con 1-4, su total es un rango «N a M»; nunca una cifra exacta.</p></div></section>`;
}
function footer() {
  $('foot').innerHTML = `<h2>Fuentes y licencias</h2><ul>
<li><b>Ministerio del Interior</b>. Listado de fallecidos indemnizados, documento de ${esc(dateEs(TM.fecha_documento))}: <a href="${esc(TM.url)}" rel="noopener">${esc(TM.url)}</a>. Licencia: ${esc(TM.licencia)}. <a class="cond" href="#condiciones">Ver «Datos y condiciones de uso»</a>.</li>
<li><b>Mapa base</b>. Límites municipales: Eurostat GISCO, © EuroGeographics (uso no comercial). Población: INE.</li></ul>
<h3>Cómo se cuenta</h3><ul class="omit"><li><b>Personas fallecidas, no atentados.</b> El municipio es el del lugar del atentado, no el de residencia.</li><li><b>Todas las autorías.</b> ${esc(TM.universo)}</li><li><b>Menos de 5 es «1-4».</b> Vale para cada municipio, provincia, comunidad y año. Un total que suma municipios «1-4» se da como rango o como «al menos».</li><li><b>Lo que no está.</b> Nombres de las víctimas y detalle de cada atentado: no se publican.</li></ul>
<p>${esc(TM.elaboracion)}</p>`;
  $('fuentes').hidden = false;
}

function card() {
  const el = $('card');
  if (!ST.sel) {
    el.innerHTML = `<div class="name">España</div><div class="meta">Todas las autorías, hasta ${TM.last_year}</div><div class="m-lab">Personas fallecidas</div><div class="big3">${grp(TM.total)}<small>${grp(TM.en_espana)} en España</small></div>
<p class="tsent">${grp(NMUNI)} municipios con víctimas: ${grp(NEXACT)} con 5 o más y ${grp(NLO)} con 1-4. Toca un círculo para ver su municipio.</p>
<h3>Por año</h3>${anual({ ext: true, h: 220 })}${LEG}
<h3>Los 10 municipios con más personas fallecidas</h3><ul class="toplist">${TOP10.map((c, i) => `<li><button class="tb" data-c="${c}"><span class="rk">${i + 1}</span><span>${esc(prow(c)[1])}<small>${esc(PROV[prow(c)[2]].name)}</small></span><b>${fmt(mv(c))}</b></button></li>`).join('')}</ul>
`;
    anualTip(el); return;
  }
  const r = prow(ST.sel), v = mv(ST.sel), p = PROV[r[2]], cc = CCAA[r[3]];
  el.innerHTML = `<div class="name">${esc(r[1])}</div><div class="meta">${esc(p ? p.name : '')}${cc ? ' · ' + esc(cc.name) : ''} · ${r[4] ? grp(r[4]) + ' habitantes' : 'población sin dato'}</div>
<div class="m-lab">Lugar del atentado</div><div class="big3">${v === 0 ? 'Sin registros' : fmt(v)}${v === 0 ? '' : '<small>personas fallecidas</small>'}</div>
<p class="tsent">${sent(v)}. Clase: ${CLS_LAB[clsMuni(v)]}.</p>
${p && p.n > 0 ? kv([['Provincia de ' + p.name, rng(p)], ['Municipios con víctimas en la provincia', munisTxt(p)]]) : ''}
${cc && cc.n > 0 ? kv([[cc.name, rng(cc)]]) : ''}
<p class="note">El municipio es el del lugar del atentado, no el de residencia. Menos de 5 se muestra como «1-4».</p>
<button class="xbtn" id="clr">Volver a España</button>`;
}

// ---- state in the hash: #m=<INE code>. Plain anchors (#mapa, #anual...) leave the selection alone.
const hashCode = () => { const m = new URLSearchParams(location.hash.replace(/^#/, '')).get('m'); return m && IDX[m] != null ? m : null; };
function apply(c) { ST.sel = c; shell.setMunicipality(c); card(); mv1.redraw(); }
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

document.addEventListener('click', (e) => {
  const a = e.target.closest('a.cond'), t = a && document.getElementById('condiciones');
  if (!t) return;
  e.preventDefault();
  t.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  t.focus({ preventScroll: true });
});

async function start() {
  let SI, TT, INF;
  try { [SI, TT, INF] = await Promise.all([getJSON('../data/simple.json'), getJSON('../data/terrorismo.json'), getJSON('../data/informe.json')]); }
  catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se han podido cargar los datos de terrorismo (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  try {
    PATHS = SI.munis.rows.map((r) => (SI.shapes.munis[r[0]] ? new Path2D(SI.shapes.munis[r[0]]) : null));
    prepare(SI, TT, INF);
    INSETS.forEach((ins) => { const [x0, y0, x1, y1] = bbOf(ins.code), [bx, by, bw, bh_] = ins.box; ins.t = { tx: bx + bw / 2 - ((x0 + x1) / 2) * KIN, ty: by + 10 + (bh_ - 10) / 2 - ((y0 + y1) / 2) * KIN }; ins.c = [bx + bw / 2, by + 10 + (bh_ - 10) / 2]; });
    PTS = SORTED.map((c) => { const p = posOf(c); return p ? { code: c, x: p[0], y: p[1], r: circR(mv(c)) } : null; }).filter(Boolean);
    page(); footer();
    shell.setRows(ROWS, Object.fromEntries(Object.entries(PROV).map(([k, v]) => [k, v.name])));
    shell.onPick((c) => { select(c); document.getElementById('mapa')?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' }); });
    ST.sel = hashCode(); shell.setMunicipality(ST.sel);
    mv1 = mapView({
      el: $('mapbox'),
      lw: 0.1,
      onPick: (c) => select(c),
      tip: (c) => `<b>${esc(prow(c)[1])}</b><span>${sent(mv(c))}</span>`,
      selected: () => ST.sel,
      points: () => PTS,
      label: 'Mapa de círculos: personas fallecidas por terrorismo por municipio',
      overlay: (ctx, Tc) => {
        SORTED.forEach((c) => { const p = Tc.pos(c); if (!p) return; const v = mv(c);
          ctx.beginPath(); ctx.arc(p[0], p[1], circR(v), 0, 6.283); ctx.fillStyle = isLo(v) ? TH.circLo : TH.circ; ctx.fill();
          ctx.lineWidth = Tc.px(1); ctx.strokeStyle = TH.circS; if (isLo(v)) ctx.setLineDash([Tc.px(3), Tc.px(2)]); ctx.stroke(); ctx.setLineDash([]); });
        if (ST.sel && Tc.pos(ST.sel)) { const p = Tc.pos(ST.sel); ctx.beginPath(); ctx.arc(p[0], p[1], Math.max(circR(mv(ST.sel)), Tc.px(5)) + Tc.px(2), 0, 6.283); ctx.lineWidth = Tc.px(2); ctx.strokeStyle = TH.ink; ctx.stroke(); }
      },
    });
    addEventListener('themechange', () => { readTheme(); mv1.redraw(); }); // the theme button of the sidebar (shell/shell.js)
    anualTip();
    card();
    $('card').addEventListener('click', (e) => { const b = e.target.closest('[data-c]'); if (b) select(b.dataset.c); if (e.target.id === 'clr') select(null); });
    addEventListener('popstate', onNav);
    addEventListener('hashchange', onNav);
  } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se ha podido mostrar la página de terrorismo (${esc(e.message)}). Recarga la página o vuelve a <a href="./">España</a>.</p>`; return; }
  window.terrorismo = { select, state: ST, get ready() { return !!ROWS; } };
}
start();

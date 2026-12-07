// Flota del Estado: the HTML of the page as pure functions (no DOM, no network), so node can test them. Every piece of text that comes from the data goes through esc():
// the relay only checks prefixes, so a registration can carry markup and must show as text (also inside attributes and SVG titles).
import { BBOX, W, H, project, fmtInt, fmtDur } from './episodes.js?v=1';

export const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const TCLASS = { 'Falcon 900': 't-a', A310: 't-b', A330: 't-c' };
const tcl = (g) => TCLASS[g] || 't-a';
export const alt = (ft) => (ft ? fmtInt(ft) + ' pies' : 'en tierra');
const ZERO = 'fl-not';

// lookups over one analysis
export function index(F) {
  const AC = new Map(F.aeronaves.map((a) => [a.h, a]));
  const ac = (h) => AC.get(h) || { h, r: null, tipo: 'Avión', grupo: '' };
  const day = (iso) => F.dias.find((d) => d.dia === iso);
  const short = (iso) => { const d = day(iso); if (!d) return iso; const p = d.etiqueta.split(' '); return p[0].slice(0, 3) + ' ' + p[1]; };
  const mat = (h) => ac(h).r || 'sin matrícula';
  return { ac, day, short, mat };
}

export const typeChip = (grupo, text) => `<span class="fl-type ${tcl(grupo)}"><i aria-hidden="true"></i>${esc(text || grupo)}</span>`;
const epKey = (e) => e.h + '|' + e.ts0;
export const keyOf = epKey;

export function filtered(F, st) {
  const ok = (x) => (st.day === 'all' || x.dia === st.day) && st.gs.has(index(F).ac(x.h).grupo);
  return { eps: F.episodios.filter(ok), loose: F.sueltas.filter(ok) };
}

export function band(F) {
  const T = F.total, m = F.meta;
  const kpi = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
  const per = F.grupos.map((g) => `${g.grupo}: ${g.aeronaves}`).join(' · ');
  const rec = m.recogida ? `<span>${esc(m.recogida)}</span>` : '';
  return `<section class="band" aria-labelledby="h-flota"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Dinero público</p><h1 id="h-flota">Flota del Estado</h1>
<p class="lede">Los aviones de transporte del Ala 45 (Ejército del Aire y del Espacio), tal como los ve la red abierta de receptores ADS-B. Solo aeronaves: ni pasajeros ni nombres de personas.</p>
<p class="fl-notice"><b>Fuente no oficial y cobertura parcial</b>${rec}<span>Actualizado a las ${esc(m.actualizadoHora)}</span><span>Hora peninsular</span></p>
<ul class="kpis">${kpi('Aeronaves distintas vistas', fmtInt(T.aeronaves), per)}${kpi('Episodios observados', fmtInt(T.episodios), 'en los últimos 7 días')}${kpi('Tiempo en los tramos observados', esc(T.dur), 'estimación parcial, no el viaje entero')}${kpi('Distancia entre posiciones registradas', esc(T.kmTxt), 'línea recta entre posiciones')}${kpi('Posiciones sueltas', fmtInt(T.sueltas), 'fuera de la zona vigilada, no se suman')}</ul></div></section>`;
}

export function chips(F, st) {
  const I = index(F);
  const days = [['all', 'Todos'], ...F.dias.map((d) => [d.dia, I.short(d.dia)])];
  const d = `<div class="chips" role="group" aria-label="Día">${days.map(([k, l]) => `<button type="button" class="chip" data-day="${esc(k)}" aria-pressed="${st.day === k}">${esc(l)}</button>`).join('')}</div>`;
  const t = `<div class="chips" role="group" aria-label="Tipo de avión">${F.grupos.map((g) => `<button type="button" class="chip" data-g="${esc(g.grupo)}" aria-pressed="${st.gs.has(g.grupo)}">${typeChip(g.grupo, g.modelo)}</button>`).join('')}</div>`;
  return `<div class="mqb-chips"><span class="mqb-lab" id="l-d">Día</span>${d}<span class="mqb-lab" id="l-t">Tipo</span>${t}</div>`;
}

export function mapSection(F, st) {
  return `<section class="blk" id="mapa" aria-labelledby="h-mapa"><div class="wrap"><div class="bh"><div><p class="eyebrow">1 · Mapa</p><h2 id="h-mapa">Dónde se vio actividad</h2></div><p class="src">Fuente: adsb.lol (ODbL), elaboración propia</p></div>
<p class="cap">Cada línea es un tramo observado de un avión. El punto marca la última posición vista. Pulsa un tramo del mapa o una fila de la lista para ver su ficha. Si dos líneas se cruzan, elígelas desde la lista.</p>
<div id="fl-chips">${chips(F, st)}</div>
<div class="mapgrid"><div class="mqb-map" id="mqb-map"></div><div class="card mqb-card" id="mqb-card" aria-live="polite"></div></div>
<div id="lista" tabindex="-1"></div></div></section>`;
}

export function rules(F, num) {
  const m = F.meta;
  return `<section class="blk alt" id="reglas" aria-labelledby="h-como"><div class="wrap"><div class="bh"><div><p class="eyebrow">${esc(num)} · Cómo se cuenta</p><h2 id="h-como">Qué se ve y qué no</h2></div><p class="src">Elaboración propia con datos de adsb.lol</p></div>
<ul class="fl-rules">${m.reglas.map((r) => `<li>${esc(r)}</li>`).join('')}<li>${esc(m.cobertura)} Canarias: cobertura sin comprobar.</li><li>Coste y CO₂ quedan fuera hasta tener un modelo de consumo por tipo de avión con fuentes citadas.</li><li>Que un día no salga ningún avión no quiere decir que no volara: puede que no pasara por la zona vigilada.</li></ul></div></section>`;
}

export function footer(F) {
  const m = F.meta;
  return `<h2>Fuentes y licencias</h2><ul><li><b>adsb.lol</b>. Posiciones ADS-B de la comunidad, licencia <a href="${esc(m.licenciaUrl)}" rel="noopener">ODbL 1.0</a>. <a href="${esc(m.fuenteUrl)}" rel="noopener">adsb.lol</a>. Cambios de este proyecto: solo aviones Falcon 900, A310 y A330 con dirección de España y marca militar o matrícula T.; agrupados en episodios.</li><li><b>Natural Earth</b>. Contornos de los países, dominio público.</li><li><b>Ejército del Aire y del Espacio</b>. <a href="https://ejercitodelaire.defensa.gob.es/" rel="noopener">Ficha de la unidad Ala 45</a> (antes Grupo 45), para el nombre de la unidad.</li></ul>`;
}

export function page(F, st) {
  return band(F) + mapSection(F, st) + rules(F, '2');
}

const ringPath = (ring) => {
  const pts = ring.map(([lo, la]) => project(la, lo));
  const out = [];
  for (const p of pts) { const l = out[out.length - 1]; if (!l || l[0] !== p[0] || l[1] !== p[1]) out.push(p); }
  return out.length < 4 ? '' : 'M' + out.map(([x, y]) => `${x} ${y}`).join('L') + 'Z';
};
export function landPaths(mapa) {
  return mapa.countries.map((c) => ({ n: c.n, es: c.es, d: c.p.map((poly) => poly.map(ringPath).join('')).join('') })).filter((l) => l.d);
}

const inBox = (x, y) => x >= 0 && x <= W && y >= 0 && y <= H;
const pxPts = (e) => e.ll.map(([la, lo]) => project(la, lo));

// crop of the SVG: around what is drawn, never outside the bbox of the map
export function fitBox(pts, aspect) {
  if (!pts.length) return [0, 0, W, H];
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const pad = 18, ar = aspect || 1.55;
  let x0 = Math.min(...xs) - pad, y0 = Math.min(...ys) - pad, w = Math.max(...xs) + pad - x0, h = Math.max(...ys) + pad - y0;
  if (w / h < ar) { const nw = h * ar; x0 -= (nw - w) / 2; w = nw; } else { const nh = w / ar; y0 -= (nh - h) / 2; h = nh; }
  if (w < 150) { const k = 150 / w; x0 -= (w * k - w) / 2; y0 -= (h * k - h) / 2; w *= k; h *= k; }
  // keep the box inside the map: shrink to the map's shape first, then shift
  if (w > W) { h *= W / w; w = W; }
  if (h > H) { w *= H / h; h = H; }
  x0 = Math.min(Math.max(x0, 0), W - w); y0 = Math.min(Math.max(y0, 0), H - h);
  return [x0, y0, w, h];
}

// opts: { eps, loose, dim: Set of episode keys, on: key, aspect, title, lands }
export function mapSvg(F, opts) {
  const I = index(F), eps = opts.eps || [], lp = (opts.loose || []).filter((p) => !p.fuera && inBox(p.x, p.y));
  const fit = [];
  for (const e of eps) for (const p of pxPts(e)) if (inBox(p[0], p[1])) fit.push(p);
  for (const p of lp) fit.push([p.x, p.y]);
  const [x0, y0, w, h] = fitBox(fit, opts.aspect);
  const land = (opts.lands || []).map((l) => `<path class="land${l.es ? ' es' : ''}" d="${l.d}"><title>${esc(l.n)}</title></path>`).join('');
  const lines = eps.map((e) => {
    const k = epKey(e), c = tcl(I.ac(e.h).grupo), P = pxPts(e), pts = P.map((p) => p.join(',')).join(' ');
    const cls = (opts.dim && opts.dim.has(k) ? ' dim' : '') + (opts.on === k ? ' on' : '');
    const [ex, ey] = P[P.length - 1];
    const ttl = `${I.ac(e.h).r ? I.ac(e.h).r + ' · ' : ''}${I.ac(e.h).tipo}, ${I.short(e.dia)} de ${e.desde} a ${e.hasta}`;
    const idx = F.episodios.indexOf(e);
    return `<g data-ep="${idx}"><polyline class="ep ${c}${cls}" points="${pts}"/><polyline class="end-ring" points="${ex},${ey} ${ex},${ey}"/><polyline class="end ${c}" points="${ex},${ey} ${ex},${ey}"/><polyline class="hit" points="${pts}"><title>${esc(ttl)}</title></polyline></g>`;
  }).join('');
  const dots = lp.map((p) => `<g class="loose-g"><polyline class="loose" points="${p.x},${p.y} ${p.x},${p.y}"/><polyline class="loose-in" points="${p.x},${p.y} ${p.x},${p.y}"/><title>${esc((I.ac(p.h).r ? I.ac(p.h).r + ' · ' : '') + I.ac(p.h).tipo + ', posición suelta a las ' + p.hora + ', ' + p.lugar)}</title></g>`).join('');
  return `<svg class="fl-map" viewBox="${x0.toFixed(1)} ${y0.toFixed(1)} ${w.toFixed(1)} ${h.toFixed(1)}" role="img" aria-label="${esc(opts.title || 'Mapa de los tramos observados')}">${land}${lines}${dots}</svg>`;
}

export const legend = (F) => `<div class="fl-leg">${F.grupos.map((g) => typeChip(g.grupo, g.modelo)).join('')}<span class="loose-k"><svg viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="4.5" fill="none" stroke="currentColor" stroke-width="2"/></svg>Posición suelta</span><span>El punto marca la última posición vista</span></div>`;

const kv = (a) => `<ul class="kv">${a.map(([l, v]) => `<li><span>${esc(l)}</span><b>${v}</b></li>`).join('')}</ul>`;

// card of the chosen episode, or the summary of the filter. `sel` is {h, ts0} or null; E = filtered episodes
export function cardHtml(F, st, E, L) {
  const I = index(F), e = st.sel && F.episodios.find((x) => x.h === st.sel.h && x.ts0 === st.sel.ts0);
  if (e) {
    const g = I.ac(e.h).grupo, lastDay = F.dias[F.dias.length - 1], today = !!lastDay && e.dia === lastDay.dia;
    const open = e.fin === 'en vuelo';
    const fin = open ? `En vuelo, visto por última vez a las ${e.hasta}` : e.fin;
    const last = !open && today ? [['Visto por última vez', 'a las ' + esc(e.hasta)]] : [];
    return `<h3>Episodio elegido</h3><p class="big">${esc(e.desde)}-${esc(e.hasta)}</p><p class="meta">${esc((I.day(e.dia) || { etiqueta: e.dia }).etiqueta)}</p>
<p>${typeChip(g, I.ac(e.h).tipo)} <span class="${ZERO}">${esc(I.mat(e.h))}</span></p>
${kv([['Inicio', esc(e.inicio)], ['Primer lugar', esc(e.lugar0)], ['Primera posición', esc(e.coord0)], ['Fin', esc(fin)], ...last, ['Última posición vista', esc(e.lugar1)], ['Coordenadas', esc(e.coord1)], ['Tiempo observado', esc(e.dur)], ['Distancia', esc(e.kmTxt)], ['Altura máxima', esc(alt(e.altMax))], ['Posiciones registradas', fmtInt(e.muestras)]])}
<button type="button" class="mqb-clear" id="mqb-clear">Quitar la elección</button>`;
  }
  const min = E.reduce((s, x) => s + x.min, 0), km = E.reduce((s, x) => s + x.km, 0);
  const what = (st.day === 'all' ? 'Todos los días' : (I.day(st.day) || { etiqueta: st.day }).etiqueta) + ' · ' + (st.gs.size === F.grupos.length ? `los ${F.grupos.length} tipos` : [...st.gs].join(', ') || 'ningún tipo');
  return `<h3>Resumen del filtro</h3><p class="meta">${esc(what)}</p><p class="big">${fmtInt(E.length)}</p><p class="meta">episodios</p>
${kv([['Tiempo en los tramos observados', esc(fmtDur(min))], ['Distancia entre posiciones', fmtInt(Math.round(km)) + ' km'], ['Posiciones sueltas', fmtInt(L.length)]])}
<p class="hint">Estimación parcial: solo cuenta lo visto por la red de receptores. Elige un tramo para ver su ficha.</p>`;
}

export function listHtml(F, st, E, L) {
  const I = index(F);
  if (!E.length && !L.length) return `<div class="mqb-tw"><p class="mqb-empty">Ningún episodio ni posición suelta con este filtro.</p></div>`;
  const sel = st.sel ? st.sel.h + '|' + st.sel.ts0 : null;
  const rows = E.map((e) => {
    const i = F.episodios.indexOf(e), on = sel === epKey(e), a = I.ac(e.h);
    const fin = e.fin === 'en vuelo' ? 'En vuelo, visto por última vez a las ' + e.hasta : e.fin;
    return `<tr data-ep="${i}" class="${on ? 'on' : ''}"><td class="first" data-l="Hora"><button type="button" class="mqb-pick" data-pick="${i}" aria-pressed="${on}" aria-label="${esc('Elegir el episodio de ' + I.short(e.dia) + ' de ' + e.desde + ' a ' + e.hasta)}">${esc(I.short(e.dia))} · ${esc(e.desde)}-${esc(e.hasta)}</button></td>
<td data-l="Avión">${typeChip(a.grupo, a.tipo)}<span class="${ZERO}">${esc(I.mat(e.h))}</span></td>
<td data-l="Inicio">${esc(e.inicio)} · ${esc(e.lugar0)}</td><td data-l="Última posición vista">${esc(fin)} · ${esc(e.lugar1)}</td>
<td class="num" data-l="Tiempo">${esc(e.dur)}</td><td class="num" data-l="Distancia">${esc(e.kmTxt)}</td><td class="num" data-l="Altura máx.">${esc(alt(e.altMax))}</td></tr>`;
  }).join('');
  const lrows = L.map((p) => {
    const a = I.ac(p.h);
    const where = p.fuera ? `Posición suelta, fuera del mapa (${p.coord}). No se dibuja ni se une a ningún tramo.` : `Posición suelta, ${p.lugar} (${p.coord}). No se une a ningún tramo.`;
    return `<tr><td class="first" data-l="Hora">${esc(I.short(p.dia))} · ${esc(p.hora)}</td><td data-l="Avión">${typeChip(a.grupo, a.tipo)}<span class="${ZERO}">${esc(I.mat(p.h))}</span></td>
<td data-l="Posición suelta" colspan="3">${esc(where)}</td><td class="num" data-l="Distancia">no se suma</td><td class="num" data-l="Altura">${esc(alt(p.alt))}</td></tr>`;
  }).join('');
  return `<div class="mqb-tw"><table><caption class="mqb-lab">Lista de los episodios y posiciones sueltas del filtro (${fmtInt(E.length)} ${E.length === 1 ? 'episodio' : 'episodios'}, ${fmtInt(L.length)} ${L.length === 1 ? 'posición suelta' : 'posiciones sueltas'})</caption><thead><tr><th scope="col">Día y hora</th><th scope="col">Avión</th><th scope="col">Inicio</th><th scope="col">Última posición vista</th><th scope="col" class="num">Tiempo</th><th scope="col" class="num">Distancia</th><th scope="col" class="num">Altura máx.</th></tr></thead><tbody>${rows}${lrows}</tbody></table></div>`;
}

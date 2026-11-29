// Municipality fact blocks (plants, hospitals, payment period, debt, budget, municipal elections) shared by the front-page panel (home.js) and the full page (simple.js).
// Pure renderers: they take the loaded file and return HTML; each caller owns its loading and its state.
const NF0 = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0, useGrouping: 'always' });
const NF1 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1, useGrouping: 'always' });
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const isNum = (v) => v != null && !Number.isNaN(v);
export const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
export const monthLabel = (m) => { const a = /^(\d{4})-(\d{2})$/.exec(m || ''); return a ? MESES[+a[2] - 1] + ' de ' + a[1] : String(m || ''); };
export const trEur = (v) => (isNum(v) ? (v >= 1e6 ? NF1.format(v / 1e6) + ' M€' : NF0.format(v) + ' €') : 'Sin dato');
const elDot = (c) => `<i class="el-dot" style="background:${esc(c)}"></i>`;
// file name -> data/<file>.json
export const FACT_FILES = { nuclear: 'nucleares', hosp: 'hospitales', pmp: 'pmp', deuda: 'deuda_viva', conprel: 'conprel', elec: 'elecciones' };

export function nuclearHTML(d, code) {
  const n = d.near && d.near[code], it = n && d.items[n[1]];
  if (!it) return '';
  const nm = it.name.replace(/^Central nuclear (de |José )?/, (m, a) => (a === 'José ' ? 'José ' : '')), off = it.estado === 'en funcionamiento' ? '' : ` (${it.estado})`;
  const txt = n[0] === 0 ? `Tiene la central nuclear de ${esc(nm)}${esc(off)}` : `Central nuclear de ${esc(nm)}${esc(off)} a ${esc(NF0.format(Math.round(n[0])))} km`;
  return `<p class="cap m-extra m-nuc">☢️ ${txt}</p>`;
}

export function hospHTML(d, code) {
  const n = d.nearest && d.nearest[code], items = d.items || [];
  if (!n || !items[n[1]]) return '';
  const h = items[n[1]];
  const txt = n[0] === 0 ? `Tiene hospital general: ${esc(h.n)}` : `Hospital general más cercano: ${esc(h.n)}, a ${esc(NF1.format(n[0]))} km (línea recta)`;
  return `<p class="cap m-extra m-hosp">🏥 ${txt}</p>`;
}

function pmpLast(s) { for (let i = s.length - 1; i >= 0; i--) if (isNum(s[i])) return i; return -1; }
function pmpSpark(s, bad) {
  const a = s.slice(-12), W = 96, H = 22, vs = a.filter(isNum); if (vs.length < 2) return '';
  const lo = Math.min(0, ...vs), hi = Math.max(30, ...vs) * 1.05, X = (i) => 2 + i * (W - 4) / (a.length - 1), Y = (v) => H - 2 - (v - lo) / (hi - lo) * (H - 4);
  let d = '', pen = false; a.forEach((v, i) => { if (isNum(v)) { d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); pen = true; } else pen = false; });
  const li = a.length - 1 - [...a].reverse().findIndex(isNum);
  return `<svg class="pm-sp${bad ? ' bad' : ''}" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Últimos 12 meses, en días; la línea de puntos es el plazo legal de 30"><line x1="0" x2="${W}" y1="${Y(30).toFixed(1)}" y2="${Y(30).toFixed(1)}"/><path d="${d}"/><circle cx="${X(li).toFixed(1)}" cy="${Y(a[li]).toFixed(1)}" r="2"/></svg>`;
}

export function pmpHTML(d, code) {
  const o = d.ayuntamientos && d.ayuntamientos[code]; if (!o || !o.s) return '';
  const i = pmpLast(o.s); if (i < 0) return '';
  const v = o.s[i], lim = (d.meta && d.meta.legal_limit_days) || 30, bad = v > lim, mes = monthLabel(d.months[i]);
  return `<p class="cap m-extra m-pmp">🧾 Paga a sus proveedores en <b>${esc(NF1.format(v))} días</b> (${esc(mes)}; plazo legal ${esc(lim)})${bad ? ' <span class="pm-badge">Por encima del plazo</span>' : ''}${pmpSpark(o.s.slice(0, i + 1), bad)}</p>`;
}

function dvSpark(s, y0) {
  const W = 96, H = 22, vs = s.filter(isNum); if (vs.length < 2 || Math.max(...vs) <= 0) return '';
  const hi = Math.max(...vs) * 1.05, X = (i) => 2 + i * (W - 4) / (s.length - 1), Y = (v) => H - 2 - v / hi * (H - 4);
  let d = '', pen = false; s.forEach((v, i) => { if (isNum(v)) { d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); pen = true; } else pen = false; });
  const li = s.length - 1 - [...s].reverse().findIndex(isNum);
  return `<svg class="pm-sp" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Deuda viva de ${esc(y0)} a ${esc(y0 + s.length - 1)}"><path d="${d}"/><circle cx="${X(li).toFixed(1)}" cy="${Y(s[li]).toFixed(1)}" r="2"/></svg>`;
}

export const dvDate = (y) => '31-12-' + y;

export function dvHTML(d, code) {
  const o = d.ayuntamientos && d.ayuntamientos[code]; if (!o || !o.s) return '';
  const n = o.s.length - 1, v = o.s[n], when = dvDate(d.years[n]);
  const txt = !isNum(v) ? '<b>sin dato</b>' : v === 0 ? '<b>Sin deuda</b>' : isNum(o.pc) ? `<b>${esc(NF0.format(Math.round(o.pc)))} € por habitante</b>` : `<b>${esc(trEur(v))}</b>`;
  return `<p class="cap m-extra m-deuda">💶 Deuda viva: ${txt} (${esc(when)})${dvSpark(o.s, d.years[0])}</p>`;
}

export function cpHTML(d, code) {
  const o = d.ayuntamientos && d.ayuntamientos[code]; if (!o) return '';
  const txt = !isNum(o.g) ? '<b>sin dato</b>' : isNum(o.gp) ? `Gastó <b>${esc(NF0.format(Math.round(o.gp)))} € por habitante</b>${isNum(o.ex) ? ' (' + esc(NF0.format(Math.round(o.ex))) + ' % de lo presupuestado)' : ''}` : `Gastó <b>${esc(trEur(o.g))}</b>${isNum(o.ex) ? ' (' + esc(NF0.format(Math.round(o.ex))) + ' % de lo presupuestado)' : ''}`;
  return `<p class="cap m-extra m-presup">📊 Presupuesto ${esc(d.year)}: ${txt}</p>`;
}

// y = the municipal election year to show ('2023' or '2019')
export function muniElecHTML(d, code, y) {
  const E = d, ms = E.munis[code] || {}, e = ms[y], other = y === '2023' ? '2019' : '2023';
  const tg = ms[other] ? `<button type="button" class="el-tg" data-eym="${other}">${other === '2019' ? 'Ver 2019' : 'Ver 2023'}</button>` : '';
  if (!e) return `<div class="m-el"><p class="cap m-extra">🗳️ Municipales ${y}: sin datos en el fichero de Interior.</p>${tg}</div>`;
  const w = e.win && E.parties[e.win], wl = e.lists.find((l) => l[0] === e.win);
  let t = `🗳️ Municipales ${y}: `;
  t += w ? `lista más votada ${elDot(w.color)}<b>${esc(w.label)}</b>${wl && isNum(wl[3]) && isNum(e.concejales) ? `, ${wl[3]} concejales de ${e.concejales}` : ''}` : 'sin votos por lista';
  if (isNum(e.part)) t += `; participación ${esc(NF1.format(e.part))} %`;
  // top 5 lists plus any further list that won seats; open-list towns (votes do not add up to the valid votes) show votes, not %
  const shown = e.lists.filter((l, i) => i < 5 || (isNum(l[3]) && l[3] > 0)), sumV = e.lists.reduce((a, l) => a + (l[2] || 0), 0);
  const open = !e.validos || sumV > e.validos || e.lists.some((l) => l[2] > e.validos);
  const rows = shown.map((l) => {
    const c = (E.parties[l[0]] || {}).color || '#b8b8b8', pc = e.validos ? l[2] / e.validos * 100 : null;
    const nm = String(l[1]).replace(/\s*-\s*EQUIPO\b.*$/i, '');
    return `<li class="el-r"><span class="el-a">${elDot(c)}${esc(nm)}</span><div class="track"><i style="width:${pc == null ? 0 : Math.max(2, Math.min(100, pc))}%;background:${esc(c)}"></i></div><span class="row-v">${open ? esc(NF0.format(l[2] || 0)) + ' votos · ' : (pc == null ? '' : esc(NF1.format(pc)) + ' % · ')}${isNum(l[3]) ? l[3] : '–'}</span></li>`;
  }).join('');
  const seatsShown = shown.reduce((a, l) => a + (l[3] || 0), 0), rest = isNum(e.concejales) ? e.concejales - seatsShown : 0;
  const more = e.lists.length > shown.length || rest > 0 ? ` Solo se muestran las listas más votadas${rest > 0 ? '; ' + rest + (rest === 1 ? ' concejal queda' : ' concejales quedan') + ' en listas no mostradas' : ''}.` : '';
  const cap = open ? 'Cada fila: votos de la lista y concejales (lista abierta: los votos pueden no sumar los votos válidos).' : 'Cada fila: % de votos válidos y concejales.';
  return `<div class="m-el"><p class="cap m-extra">${t}</p><ul class="el-bars" aria-label="Listas más votadas: votos y concejales">${rows}</ul><p class="cap el-note">${cap}${more} La lista más votada no siempre gobierna: la alcaldía depende de los pactos.</p>${tg}</div>`;
}

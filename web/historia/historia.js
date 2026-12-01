// Historia de España: the history view as a report page (hero, slider of cuts with the map, what changed, lineages, milestones, sources).
// Data: data/historia.json (cuts, lineages, milestones), data/historia_zonas.json (traced Civil War zones) and data/simple.json
// (municipal shapes: the land under the cuts and Ceuta / Melilla). Each carries the data version of the page (historia.js?v=N&d=D
// -> data/x.json?v=D), the same D the map page uses, so the browser cache is shared.
// State: #h=<year of the cut> (same meaning as the h of mapa.html). Back / forward move between cuts.
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status + ' en ' + p.split('/').pop()); return r.json(); });

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const N0 = new Intl.NumberFormat('es-ES');

let H, Z, L, LN; // historia.json, zonas d, land + Ceuta/Melilla, lineage names
Promise.all([getJSON('../data/historia.json'), getJSON('../data/historia_zonas.json'), getJSON('../data/simple.json')])
  .then(([h, z, s]) => { H = h; Z = z; LN = h.meta.linajes_nombres; L = landFrom(s); init(); })
  .catch((e) => { $('loading').setAttribute('role', 'alert'); $('loading').textContent = 'No se han podido cargar los datos (' + e.message + ').'; });

// The land under every cut: all municipal shapes except the Canary Islands inset, in one path; Ceuta and Melilla keep their own shapes for the insets.
function landFrom(s) {
  const c = s.munis.cols, iP = c.indexOf('province'), iN = c.indexOf('name'), iPop = c.indexOf('population'), sh = s.shapes.munis;
  const parts = [], one = {};
  for (const r of s.munis.rows) {
    const d = sh[r[0]]; if (!d) continue;
    if (r[0] === '51001' || r[0] === '52001') one[r[0]] = { name: r[iN], d, pop: r[iPop] };
    if (r[iP] === '35' || r[iP] === '38') continue;
    parts.push(d);
  }
  const bb = (d) => { const n = d.match(/-?\d+(?:\.\d+)?/g).map(Number); let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; for (let k = 0; k + 1 < n.length; k += 2) { x0 = Math.min(x0, n[k]); x1 = Math.max(x1, n[k]); y0 = Math.min(y0, n[k + 1]); y1 = Math.max(y1, n[k + 1]); } return [x0, y0, x1, y1]; };
  const ceuta = one['51001'], melilla = one['52001'];
  ceuta.bb = bb(ceuta.d); melilla.bb = bb(melilla.d);
  return { d: parts.join(''), ceuta, melilla, poblacion_year: s.meta.years.population, limites: 'Límites municipales: Eurostat GISCO, © EuroGeographics (uso no comercial).' };
}

const nm = (e) => e.nombre.replace(/\s*\(.*\)\s*$/, ''), col = (e) => H.linajes[e.linaje] || '#9aa0a6', hex = (c) => c.replace('#', '');
const MON = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const fmtFull = (t) => { const m = /^(-?)(\d+)(?:-(\d\d)(?:-(\d\d))?)?$/.exec(t || ''); if (!m) return t || ''; return (m[4] ? +m[4] + ' ' : '') + (m[3] ? MON[+m[3] - 1] + ' ' : '') + (+m[2]) + (m[1] ? ' a. C.' : ''); };
const ERAS = [{ n: 'Hispania romana', a: 1, b: 3 }, { n: 'Hispania visigoda', a: 4, b: 7 }, { n: 'Al-Ándalus y primeros reinos', a: 8, b: 14 }, { n: 'Reinos cristianos', a: 15, b: 21 }, { n: 'Monarquía hispánica', a: 22, b: 24 }, { n: 'España contemporánea', a: 25, b: 35 }];
const INSET = new Set([34, 35]); // cuts whose own text places Ceuta and Melilla in Spain as autonomous cities (id 35) and the autonomies state (id 34)
const VBW = 1060, VBX = -50, VBY = -45, VBH_T = 905, VBH_S = 835;

function defsSvg() {
  const cols = [...new Set(Object.values(H.linajes).concat(['#9aa0a6']))];
  const base = H.cortes[H.cortes.length - 1].entidades.filter((e) => e.linaje === 'portugal' || e.linaje === 'otros').map((e) => `<path d="${e.d}"/>`).join('');
  return `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><g id="land" fill="#e8e4d8" stroke="#e8e4d8" stroke-width=".6" stroke-linejoin="round"><path d="${L.d}"/>${base}</g>`
    + cols.map((c) => `<pattern id="hp-${hex(c)}" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="8" fill="#fff"/><rect width="3.2" height="8" fill="${c}"/></pattern>`).join('') + '</defs></svg>';
}
function lp(e) { // label point: centroid of the biggest ring of the entity
  if (e._lp !== undefined) return e._lp; let best = null;
  for (const sp of e.d.split(/(?=M)/)) {
    const n = sp.match(/-?\d+(?:\.\d+)?/g); if (!n || n.length < 6) continue; const p = []; for (let k = 0; k + 1 < n.length; k += 2) p.push([+n[k], +n[k + 1]]);
    let a = 0, cx = 0, cy = 0; for (let k = 0; k < p.length; k++) { const q = p[(k + 1) % p.length], f = p[k][0] * q[1] - q[0] * p[k][1]; a += f; cx += (p[k][0] + q[0]) * f; cy += (p[k][1] + q[1]) * f } a /= 2; if (!a) continue;
    const xs = p.map((v) => v[0]), ys = p.map((v) => v[1]), r = { a: Math.abs(a), x: cx / (6 * a), y: cy / (6 * a), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) }; if (!best || r.a > best.a) best = r;
  }
  return (e._lp = best);
}
function insetSvg(fs, k) {
  const C = L.ceuta, M = L.melilla, spain = H.linajes.espana, out = [];
  // real position rings + magnified copies (Ceuta and Melilla x k): the real shapes of the municipal limits
  const box = (m, fx, fy, fw, fh, x0, y0, w, h, kk) => {
    const tx = fx + (fw - w * kk) / 2 - x0 * kk, ty = fy + (fh - h * kk) / 2 - y0 * kk;
    return `<rect class="inset" x="${fx}" y="${fy}" width="${fw}" height="${fh}" rx="6" fill="none" stroke="#aeb8b4" stroke-width="1.5" stroke-dasharray="5 4"/><g transform="translate(${tx} ${ty}) scale(${kk})"><path d="${m.d}" fill="${spain}" stroke="#fff" stroke-width="${(1 / kk).toFixed(3)}"/></g>`
      + `<text class="cn" x="${fx + 6}" y="${fy - 6}" font-size="${fs * 1.05}" stroke-width="${fs * 0.3}">${esc(m.name)}</text>`;
  };
  const bc = C.bb, bm = M.bb, kk = k;
  const cw = (bc[2] - bc[0] + 1) * kk + 24, ch = (bc[3] - bc[1] + 1) * kk + 24, mw = (bm[2] - bm[0] + 1) * kk + 24, mh = (bm[3] - bm[1] + 1) * kk + 24;
  const cx = 560, cy = VBY + VBH_T - ch - 8, mx = cx + cw + 30, my = VBY + VBH_T - mh - 8;
  out.push(box(C, cx, cy, cw, ch, bc[0], bc[1], bc[2] - bc[0], bc[3] - bc[1], kk), box(M, mx, my, mw, mh, bm[0], bm[1], bm[2] - bm[0], bm[3] - bm[1], kk));
  [[(bc[0] + bc[2]) / 2, (bc[1] + bc[3]) / 2, C.name, -1], [(bm[0] + bm[2]) / 2, (bm[1] + bm[3]) / 2, M.name, 1]].forEach((r) => {
    out.push(`<circle class="ring" cx="${r[0]}" cy="${r[1]}" r="8"/><text class="cn" x="${r[0] + (r[3] < 0 ? -12 : 12)}" y="${r[1] + (r[3] < 0 ? 18 : 6)}" text-anchor="${r[3] < 0 ? 'end' : 'start'}" font-size="${fs}" stroke-width="${fs * 0.3}">${esc(r[2])}</text>`);
  });
  return out.join('');
}
// opts: fs (label font size in px), px (map width in px), ins (force inset), tall (always the tall viewBox), k (inset magnification)
function mapSvg(i, o = {}) {
  const c = H.cortes[i], ins = INSET.has(c.id) || o.ins, tall = ins || o.tall, vbh = tall ? VBH_T : VBH_S, pxw = o.px || 900, fs = (o.fs || 11) * VBW / pxw;
  let s = `<svg class="hm" viewBox="${VBX} ${VBY} ${VBW} ${vbh}" role="img" aria-label="Mapa histórico de la península, corte de ${esc(c.label)}: ${esc(c.titulo)}. Límites aproximados."><use href="#land"/>`;
  for (const e of c.entidades) { if (!e.d) continue; const k = col(e), f = (e.relleno || e.aprox) ? `url(#hp-${hex(k)})` : k; s += `<path d="${e.d}" fill="${f}" stroke="#fff" stroke-width="${o.fs ? 1.1 : 1.6}" stroke-linejoin="round"><title>${esc(nm(e))}</title></path>`; }
  if (o.fs) {
    const pl = [], ord = c.entidades.filter((e) => e.d && lp(e)).sort((a, b) => lp(b).a - lp(a).a);
    for (const e of ord) {
      const p = lp(e), n = nm(e), w = n.length * fs * 0.56; if (p.w * 0.8 < w || p.h < fs * 1.4) continue;
      const b = [p.x - w / 2, p.y - fs * 0.7, p.x + w / 2, p.y + fs * 0.7]; if (pl.some((q) => b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1])) continue;
      pl.push(b); s += `<text class="ml" x="${p.x.toFixed(1)}" y="${p.y.toFixed(1)}" font-size="${fs.toFixed(1)}" stroke-width="${(fs * 0.28).toFixed(1)}">${esc(n)}</text>`;
    }
  }
  if (ins) s += insetSvg(Math.min(fs, 26), o.k || 14);
  return s + '</svg>';
}
function legendHtml(i) {
  const c = H.cortes[i], g = new Map(); c.entidades.forEach((e) => { if (!g.has(e.linaje)) g.set(e.linaje, []); g.get(e.linaje).push(nm(e)); });
  let h = [...g].map(([l, n]) => `<li><i style="--c:${esc(H.linajes[l] || '#9aa0a6')}"></i>${esc(n.length > 3 ? `${LN[l] || l} (${n.length})` : n.join(', '))}</li>`).join('');
  if (c.entidades.some((e) => e.relleno || e.aprox)) h += '<li><i class="hatch"></i>límite aproximado o sin fuente</li>';
  return h;
}
function change(i) {
  const cs = H.cortes, cut = cs[i], prev = cs[i - 1], names = (l) => [...new Set(l.map(nm))], list = (a) => (a.length > 6 ? a.slice(0, 6).join(', ') + ` y ${a.length - 6} más` : a.join(', '));
  if (!prev && !cut.antes) return ['Primer corte de la serie: aquí empieza el mapa.'];
  const cur = names(cut.entidades), base = names(cut.antes ? cut.antes.entidades : prev.entidades), bs = new Set(base), cset = new Set(cur);
  let added = cur.filter((n) => !bs.has(n)), gone = base.filter((n) => !cset.has(n)); const out = [];
  const zones = (c) => c.entidades.filter((e) => e.trazado).map(nm), zin = zones(cut), zout = cut.antes ? [] : zones(prev);
  if (!cut.antes && zin.length && !zout.length) { const g = gone.filter((n) => n !== 'España'); if (g.length !== gone.length) { gone = g; added = added.filter((n) => !zin.includes(n)); out.push(`El mapa dibuja dos zonas (${list(zin)}) en lugar de España como un solo territorio.`); } }
  if (!cut.antes && zout.length && !zin.length) { const a = added.filter((n) => n !== 'España'); if (a.length !== added.length) { added = a; gone = gone.filter((n) => !zout.includes(n)); out.push(`El mapa vuelve a dibujar España como un solo territorio, en lugar de las dos zonas (${list(zout)}).`); } }
  if (cut.antes) out.push(`Justo antes (${fmtFull(cut.antes.fecha)}) el mapa dibujaba: ${list(base)}.`);
  if (added.length) out.push(`${cut.antes ? 'Después el mapa empieza a dibujar' : 'El mapa empieza a dibujar'}: ${list(added)}.`);
  if (gone.length) out.push(`${cut.antes ? 'Después deja de dibujar' : 'Deja de dibujar'}: ${list(gone)}.`);
  if (!out.length || (cut.antes && !added.length && !gone.length)) out.push(`Mismas entidades que ${cut.antes ? 'justo antes' : 'en el corte de ' + prev.label}; cambian los límites dibujados.`);
  return out;
}
const chgHtml = (i) => `<div class="chg"><b>Qué cambió${H.cortes[i].antes || !H.cortes[i - 1] ? '' : ' desde ' + esc(H.cortes[i - 1].label)}</b><ul>${change(i).map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
const hitosOf = (i) => H.hitos.filter((x) => x.corte - 1 === i).sort((a, b) => a.year - b.year);
const hitosHtml = (i) => { const h = hitosOf(i); return h.length ? `<h3>Hitos de este corte</h3><ul class="hh">${h.map((x) => `<li><b>${esc(x.label)}</b>${esc(x.titulo)}<p>${esc(x.texto)}${x.debatida ? ' Fecha debatida.' : ''}</p></li>`).join('')}</ul>` : ''; };
const entsHtml = (i) => `<ul class="ents">${H.cortes[i].entidades.map((e) => `<li><i class="sw${e.relleno || e.aprox ? ' hatch' : ''}" style="--c:${esc(col(e))}"></i><span>${esc(nm(e))}</span></li>`).join('')}</ul>`;
const ceuHtml = (i) => (INSET.has(H.cortes[i].id) ? `<div class="ceu"><div>${esc(L.ceuta.name)}<b>${N0.format(L.ceuta.pop)}</b>habitantes, ${L.poblacion_year}</div><div>${esc(L.melilla.name)}<b>${N0.format(L.melilla.pop)}</b>habitantes, ${L.poblacion_year}</div></div>` : '');
const credOf = (i) => [...new Set(H.cortes[i].entidades.filter((e) => e.trazado).map((e) => (H.meta.trazados[e.trazado] || {}).credito).filter(Boolean))];
const attrHtml = (i) => `<p class="hnote"><details><summary>Fuente y licencia de este mapa</summary>${esc(H.meta.attribution)} ${esc(H.meta.ohm_credit)}${credOf(i).map((t) => ' ' + esc(t)).join('')}${INSET.has(H.cortes[i].id) ? ' ' + esc(L.limites) + ' Población de Ceuta y Melilla: INE, Censo anual de población ' + L.poblacion_year + '.' : ''}</details></p>`;
function kpisHtml() {
  const ne = H.cortes.reduce((a, c) => a + c.entidades.length, 0), nl = Object.keys(H.linajes).filter((k) => k !== 'otros').length, k = (l, v, s) => `<li><span class="k-l">${l}</span><span class="k-v">${esc(v)}</span><span class="k-s">${esc(s)}</span></li>`;
  return k('Cortes', H.cortes.length, 'de ' + H.cortes[0].label + ' a hoy') + k('Entidades dibujadas', N0.format(ne), 'sumadas en todos los cortes') + k('Linajes', nl, 'más «otros»') + k('Hitos', H.hitos.length, 'fechas clave con su texto') + k('Primer corte', H.cortes[0].label, H.cortes[0].titulo);
}
function footHtml() {
  const tz = [...new Set(Object.values(H.meta.trazados).map((t) => t.credito))];
  return `<li><b>Fronteras históricas</b>: ${esc(H.meta.attribution)}</li><li><b>OpenHistoricalMap</b>: ${esc(H.meta.ohm_credit)}</li>` + tz.map((t) => `<li><b>Zonas de la Guerra Civil</b>: ${esc(t.replace(/^Zonas de la Guerra Civil: /, ''))}</li>`).join('')
    + `<li><b>Ceuta y Melilla</b>: ${esc(L.limites)} Población: INE, Censo anual de población ${L.poblacion_year}.</li><li><b>Licencia de los datos históricos</b>: ${esc(H.meta.licencia)}. Datos del ${esc(H.meta.snapshot)}. ${esc(H.meta.aviso)}.</li>`;
}

// ---- state: #h=<year> ----
let cur = 0, timer = null, LAST = 0;
const histNear = (year) => { const c = H.cortes; if (Number.isInteger(year)) { const k = c.findIndex((x) => Math.floor(x.year) === year); if (k >= 0) return k; } let b = 0; c.forEach((x, i) => { if (Math.abs(x.year - year) < Math.abs(c[b].year - year)) b = i; }); return b; };
function hashCut() { const v = new URLSearchParams(location.hash.replace(/^#/, '')).get('h'); const y = v == null || v === '' ? NaN : Number(v); return isFinite(y) ? histNear(y) : null; }
function writeHash(replace) {
  const want = '#h=' + H.cortes[cur].year;
  if (location.hash === want) return;
  if (replace) history.replaceState(null, '', want); else location.hash = want;
}

function render() {
  const c = H.cortes[cur]; $('report').hidden = false; $('loading').hidden = true;
  { const pl = $('pobl'); if (pl) pl.href = 'mapa.html#h=' + c.year + '&pob=1'; }
  const px = $('map').clientWidth || 900;
  $('map').innerHTML = mapSvg(cur, { fs: 11, px }); $('leg').innerHTML = legendHtml(cur); $('rng').value = cur; $('yr').textContent = c.label;
  $('card').innerHTML = `<p class="tag">Corte ${c.id} de ${H.cortes.length}</p><h3 class="ttl">${esc(c.titulo)}</h3><p class="sub">Mapa de ${esc(c.label)}</p><p class="htext">${esc(c.texto)}</p>${c.parcial ? `<p class="cap">${esc(c.parcial)}</p>` : ''}${chgHtml(cur)}${ceuHtml(cur)}<h3>Entidades en este corte</h3>${entsHtml(cur)}${hitosHtml(cur)}<p class="cap" style="margin-top:10px">${esc(H.meta.aviso)}. Lo rayado es aproximado o sin fuente.</p>`;
  $('attr').innerHTML = attrHtml(cur);
  document.querySelectorAll('#eras .chip').forEach((b) => { const e = ERAS[+b.dataset.k]; b.setAttribute('aria-pressed', c.id >= e.a && c.id <= e.b); });
  document.querySelectorAll('#lin .cells button').forEach((b) => b.classList.toggle('cur', +b.dataset.i === cur));
  document.title = 'Historia: ' + c.label + ' | España, municipio a municipio';
}
// mode: 'push' (default, a history entry per deliberate move), 'replace' (slider, playback) or 'none' (the hash already says it)
function go(i, mode) {
  cur = Math.max(0, Math.min(LAST, i)); render();
  if (mode !== 'none') writeHash(mode === 'replace');
}

function init() {
  H.cortes.forEach((c) => c.entidades.forEach((e) => { if (e.ext && Z.d[e.ext]) e.d = Z.d[e.ext]; }));
  LAST = H.cortes.length - 1; cur = LAST;
  $('eyebrow').textContent = 'Historia · ' + H.cortes.length + ' cortes';
  $('lede').textContent = `La península a través de ${H.cortes.length} cortes, de ${H.cortes[0].label} a hoy: qué reinos y territorios dibuja cada momento, qué cambió respecto al anterior y qué hitos lo explican. Los límites son aproximados.`;
  document.body.insertAdjacentHTML('afterbegin', defsSvg());
  $('kpis').innerHTML = kpisHtml(); $('credits').innerHTML = footHtml();
  $('rng').max = LAST;
  $('eras').innerHTML = ERAS.map((e, k) => `<button class="chip" type="button" data-k="${k}" aria-pressed="false">${esc(e.n)}</button>`).join('');
  $('ticks').innerHTML = [0, 8, 19, 24, 34].filter((k) => k <= LAST).map((k) => `<span>${esc(H.cortes[k].label)}</span>`).join('');
  $('rng').oninput = (e) => go(+e.target.value, 'replace'); $('prev').onclick = () => go(cur - 1); $('next').onclick = () => go(cur + 1);
  document.querySelectorAll('#eras .chip').forEach((b) => (b.onclick = () => go(ERAS[+b.dataset.k].b - 1)));
  $('play').onclick = () => {
    if (timer) { clearInterval(timer); timer = null; $('play').innerHTML = '&#9654; Reproducir'; return; }
    $('play').innerHTML = '&#10074;&#10074; Pausa'; if (cur >= LAST) go(0, 'replace');
    timer = setInterval(() => { if (cur >= LAST) { $('play').click(); return; } go(cur + 1, 'replace'); }, 1400);
  };
  // lineages
  const order = []; H.cortes.forEach((c) => c.entidades.forEach((e) => { if (!order.includes(e.linaje)) order.push(e.linaje); }));
  $('lin').innerHTML = order.map((l) => {
    const has = H.cortes.map((c) => c.entidades.some((e) => e.linaje === l)), n = has.filter(Boolean).length, cc = esc(H.linajes[l] || '#9aa0a6');
    return `<div class="lr"><span class="nm"><i class="sw" style="--c:${cc}"></i>${esc(LN[l] || l)}</span><span class="cells">${has.map((h, i) => `<button type="button" data-i="${i}" class="${h ? 'on' : ''}" style="--c:${cc}" aria-label="${esc(LN[l] || l)}, ${esc(H.cortes[i].label)}${h ? '' : ' (sin entidades)'}"${h ? '' : ' disabled'}></button>`).join('')}</span><span class="num">${n} ${n > 1 ? 'cortes' : 'corte'}</span></div>`;
  }).join('');
  $('lin').onclick = (e) => { const b = e.target.closest('button[data-i]'); if (b) { go(+b.dataset.i); $('mapa').scrollIntoView(); } };
  $('hit').innerHTML = H.hitos.map((x) => `<button class="hit" type="button" data-c="${x.corte - 1}"><b class="d">${esc(x.label)}</b><span class="t">${esc(x.titulo)}${x.debatida ? ' (fecha debatida)' : ''}</span><small>${esc(x.texto)}</small></button>`).join('');
  $('hit').onclick = (e) => { const b = e.target.closest('.hit'); if (b) { go(+b.dataset.c); $('mapa').scrollIntoView(); } };
  addEventListener('resize', () => { clearTimeout(window._rt); window._rt = setTimeout(render, 150); });
  addEventListener('hashchange', () => { const h = location.hash.replace(/^#/, ''); const k = h ? hashCut() : LAST; if (k != null && k !== cur) { if (timer) $('play').click(); go(k, 'none'); } });
  const k0 = hashCut(); go(k0 != null ? k0 : LAST, 'none');
}

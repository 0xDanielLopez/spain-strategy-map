// Gasto (web/gasto.html): what the Ayuntamiento de Sevilla and its organismos spend on, by política de gasto (Ministerio de Hacienda, CONPREL).
// Data: data/gasto.json only, with the data version of the page (gasto.js?v=N&d=D -> data/gasto.json?v=D), the same D the map page uses.
// Guard: only bodies and numbers; no persons. Amounts are obligaciones reconocidas netas of the consolidated accounts, rounded once, when shown.
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const dec = (n, d = 1) => { const [i, f] = Math.abs(Number(n)).toFixed(d).split('.'); const s = Number(n) < 0 && Number(i + (f || '')) !== 0 ? '-' : ''; return s + i.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + (f ? ',' + f : ''); };
const eur = (n) => grp(n) + '\u00a0€';
const eur2 = (n) => { const [a, b] = Number(n).toFixed(2).split('.'); return grp(a) + ',' + b + '\u00a0€'; };
const eurx = (n) => (Number.isInteger(n) ? eur(n) : eur2(n));
const meur = (n, d = 1) => dec(n / 1e6, d) + '\u00a0M€';
const mq = (n) => (n > 0 && n < 5e4 ? '< 0,1 M€' : meur(n));
const pc1 = (x) => (x > 0 && x < 0.05 ? '< 0,1' : dec(x, 1));
const pc2 = (x) => (x > 0 && x < 0.005 ? '< 0,01' : dec(x, 2));
const dmy = (iso) => iso.split('-').reverse().join('-');
const sentence = (s) => { const t = String(s).toLowerCase(); return t.charAt(0).toUpperCase() + t.slice(1); };

// Centenario bridge: published with the user's OK (03-12), official facts only (BOE, Consejo de Ministros, Congreso, Plataforma de Contratación del Sector Público); own calculations are labelled.
const CENTENARIO = true;

const CHN = { 1: 'Personal', 2: 'Compras y servicios', 3: 'Intereses', 4: 'Transferencias corrientes', 5: 'Fondo de contingencia', 6: 'Inversiones', 7: 'Transferencias de capital', 8: 'Activos financieros', 9: 'Devolución de préstamos' };
const AREA_COL = { 0: '#b0457a', 1: '#0f766e', 2: '#b8620f', 3: '#6b4f93', 4: '#2f6db0', 5: '#8c5a2b', 6: '#a33a3a', 7: '#4d7a1f', 8: '#5a6470', 9: '#5f6b68' };
const areaCol = (c) => AREA_COL[String(c)] || '#5f6b68';
const FUENTE_CUADRE = 'https://www.sevilla.org/ayuntamiento/unidad-organica/servicio-de-gestion-presupuestaria/presupuestos-municipales/presupuesto-2026/archivos/19-liquidacion-presupuesto-2024.pdf';

let G, NOF, POP, POLS, AREAS, MAXP;
const gname = (s) => String(s).replace(/\.\s*$/, '').replace(/([:,])(?=\S)/g, '$1 ');
const hbar = (v, max, col) => `<div class="track" aria-hidden="true"><i style="width:${Math.max(v / max * 100, 0.5).toFixed(2)}%;background:${col}"></i></div>`;
const kpi = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
const bh = (num, title, id, src) => `<div class="bh"><div><p class="eyebrow">${num}</p><h2 id="${id}">${esc(title)}</h2></div><p class="src">${esc(src)}</p></div>`;
const srcLink = (u, t) => (u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>` : esc(t));
const dtl = (sum, body) => `<details class="dt"><summary>${esc(sum)}</summary><div class="dtb">${body}</div></details>`;
const srcGasto = () => 'Ministerio de Hacienda, CONPREL (liquidación ' + G.sevilla.arbol.year + ')';
const atribucion = (y) => `Origen de los datos: Ministerio de Hacienda (liquidación de ${y}; fichero actualizado el ${dmy(G.meta.files[y])})`;

// the programme tree + the year's totals -> what the page shows (políticas sorted, areas, shares)
function prepare() {
  const y = String(G.sevilla.arbol.year), Y = G.sevilla.por_ano[y], nm = G.nombres;
  NOF = Y.nofin; POP = Y.pop;
  AREAS = G.sevilla.arbol.areas.map((a) => ({ c: a.c, n: sentence(nm[a.c] || 'Área ' + a.c), v: a.nofin, p100: a.nofin / NOF * 100 }));
  POLS = [];
  G.sevilla.arbol.areas.forEach((a) => a.pol.forEach((p) => {
    const ch = {}; Object.keys(p.cap).forEach((k) => { if ('1234567'.includes(k) && p.cap[k] > 0) ch[k] = p.cap[k]; });
    POLS.push({ c: p.c, n: nm[p.c] || 'Política ' + p.c, v: p.nofin, p100: p.nofin / NOF * 100, ph: p.nofin / POP, area: a.c, ch, gr: p.grupos.map((g) => ({ c: g.c, n: nm[g.c] || 'Grupo ' + g.c, v: g.nofin })) });
  }));
  POLS.sort((a, b) => b.v - a.v);
  MAXP = POLS[0].p100;
}

// "Incluye: <los 2-3 grupos con más gasto>", official names from the data
const incluye = (pol) => {
  const norm = (s) => String(s).toLowerCase().replace(/[.\s]+$/, '').trim();
  const seen = new Set([norm(pol.n)]), gs = [];
  pol.gr.slice().sort((a, b) => b.v - a.v).forEach((g) => { const n = gname(g.n); if (!seen.has(norm(n)) && gs.length < 3) { seen.add(norm(n)); gs.push(n); } });
  if (!gs.length) return '';
  const last = gs[gs.length - 1], y = /^(i|hi)(?!e)/i.test(last) ? ' e ' : ' y ';
  return `<small class="inc">Incluye: ${esc(gs.length > 1 ? gs.slice(0, -1).join(', ') + y + last : last)}</small>`;
};

function detalle(p) {
  const gr = p.gr.slice().sort((a, b) => b.v - a.v), gmax = gr.length ? gr[0].v : 1;
  const grs = gr.map((g) => `<div class="gbar mini"><span class="gn">${esc(gname(g.n))}</span>${hbar(g.v, gmax, areaCol(p.area))}<span class="gv">${mq(g.v)}</span><span class="gp">${pc2(g.v / NOF * 100)}<small>de cada 100</small></span></div>`).join('');
  const ks = Object.keys(p.ch).sort((a, b) => p.ch[b] - p.ch[a]);
  const chs = ks.map((k) => `<div class="gbar mini"><span class="gn">${esc(CHN[k] || 'Capítulo ' + k)}</span>${hbar(p.ch[k], p.v, areaCol(p.area))}<span class="gv">${mq(p.ch[k])}</span><span class="gp">${pc1(p.ch[k] / p.v * 100)} %<small>de la política</small></span></div>`).join('');
  return `<h3>Grupos de programas de ${esc(p.n)}</h3>${grs}<h3>Reparto por capítulo (en qué tipo de gasto)</h3>${chs}`;
}
const fila = (p) => `<div class="grow"><button type="button" class="gbar" id="b-${p.c}" aria-expanded="false" aria-controls="d-${p.c}"><span class="gn"><span class="chev" aria-hidden="true">›</span>${esc(p.n)}${incluye(p)}</span>${hbar(p.p100, MAXP, areaCol(p.area))}<span class="gv">${mq(p.v)}<small>${eur(p.ph)} por habitante</small></span><span class="gp">${pc1(p.p100)}<small>de cada 100 €</small></span></button><div class="gdet" id="d-${p.c}" hidden>${detalle(p)}</div></div>`;

const stackAreas = () => `<div class="stackbar" role="img" aria-label="Reparto por áreas: ${esc(AREAS.map((a) => a.n + ' ' + dec(a.p100) + ' de cada 100').join('; '))}">${AREAS.map((a) => `<i title="${esc(a.n)}: ${dec(a.p100)} de cada 100" style="width:${a.p100}%;background:${areaCol(a.c)}"></i>`).join('')}</div>`;
const legendAreas = () => '<div class="legline">' + AREAS.map((a) => `<span><i class="tdot" style="background:${areaCol(a.c)}"></i>${esc(a.n)}</span>`).join('') + '</div>';

function band() {
  const y = String(G.sevilla.arbol.year), Y = G.sevilla.por_ano[y];
  const kpis = `<ul class="kpis">${kpi('Gasto no financiero ' + y, meur(NOF), 'Ayuntamiento y sus organismos; obligaciones reconocidas')}${kpi('Por habitante', eur(NOF / POP), grp(POP) + ' hab., INE ' + y)}${kpi('Devolución de préstamos', meur(Y.cap9), 'aparte del reparto')}${kpi('Gasto total ' + y, meur(Y.total), 'con la devolución de préstamos y los activos financieros')}</ul>`;
  return `<section class="band" aria-labelledby="h-gasto"><div class="wrap"><a class="back" href="ciudad.html#c=41091">Volver a Sevilla</a> <a class="back" href="gasto-espana.html">El gasto de todos los ayuntamientos</a><p class="eyebrow">Informe de Sevilla</p><h1 id="h-gasto">En qué gasta el Ayuntamiento de Sevilla</h1><p class="lede">Reparto del gasto no financiero de ${y} del Ayuntamiento y sus organismos por política de gasto. Son obligaciones reconocidas: el gasto que el Ayuntamiento reconoce deber en el año, no lo pagado ni lo presupuestado.</p>${kpis}</div></section>`;
}

function bridge() {
  const y = String(G.sevilla.arbol.year), Y = G.sevilla.por_ano[y], C = G.sevilla.cuadre, M = G.meta;
  const cuadre = `El gasto del Ayuntamiento en ${C.year} según CONPREL (${eur2(C.total)}) coincide al céntimo, capítulo a capítulo, con la liquidación oficial (${C.fuente.replace(/ \(.*\)$/, '')}).`;
  return `<section class="bridgeband"><div class="wrap"><div class="bridge"><div class="bl"><div class="bs"><span>Ayuntamiento</span><b>${meur(C.total)}</b></div><span class="ba" aria-hidden="true">→</span><div class="bs"><span>con sus organismos</span><b>${meur(Y.total)}</b></div><span class="ba" aria-hidden="true">→</span><div class="bs last"><span>sin activos financieros ni devolución de préstamos</span><b>${meur(NOF)}</b></div></div>
${dtl('¿Qué se cuenta?', `<ul><li><b>Perímetro.</b> ${esc(M.perimetro)}.</li><li><b>Magnitud.</b> ${esc(M.magnitud)}: el gasto que el Ayuntamiento reconoce deber en el año, no lo pagado ni lo presupuestado.</li><li><b>Base del reparto.</b> ${esc(M.base)}.</li><li><b>Cuadre.</b> ${esc(cuadre)} ${srcLink(FUENTE_CUADRE, 'Fuente del cuadre')}</li></ul>`)}</div></div></section>`;
}

function cada100() {
  const y = G.sevilla.arbol.year, n = POLS.length;
  return `<section class="blk" id="cada100"><div class="wrap">${bh('1 · Cada 100 euros', 'De cada 100 € de gasto no financiero', 'h-g', srcGasto() + '. Gasto no financiero de ' + y + ': ' + meur(NOF))}
<p class="cap">Las ${n} políticas de gasto, de mayor a menor. Pulsa una barra para ver sus grupos de programas y en qué tipo de gasto se reparte.</p>
<div class="areasum">${stackAreas()}</div>${legendAreas()}
<div class="gbox" style="margin-top:14px"><div class="gcols" aria-hidden="true"><span>Política de gasto</span><span>Peso</span><span>Importe y por habitante</span><span>De cada 100 €</span></div>${POLS.slice(0, 8).map(fila).join('')}
<details class="more"><summary>Ver las ${n}</summary>${POLS.slice(8).map(fila).join('')}</details></div>
<p class="cnota">Las barras tienen escala común. Importes en millones de euros y euros por habitante (${grp(POP)} hab., INE ${y}). La suma exacta de las ${n} políticas es 100; al redondear a un decimal, los valores que se ven pueden sumar unas décimas menos.</p></div></section>`;
}

function proyectos() {
  const P = ((G.proyectos && G.proyectos.items) || []).concat(CENTENARIO && G.centenario ? [G.centenario.proyecto] : []);
  if (!P.length) return '';
  const cifra = (p) => `${esc(eurx(p.importe))}<small>${esc(p.iva)} · ${esc(meur(p.importe, p.importe === 128740000 ? 2 : 1))}</small>`;
  return `<section class="blk" id="proyectos"><div class="wrap">${bh('2 · Grandes proyectos', 'Grandes proyectos en Sevilla', 'h-p', 'BOE y PLACSP; cada fila con su fuente')}
<p class="cap">Son importes de contratos y convenios de varios años, algunos de otras administraciones: no se suman al gasto anual de arriba.</p>
<div class="tw"><table class="mtab ptab"><thead><tr><th>Proyecto</th><th>Administración</th><th class="num">Cifra</th><th>Qué es la cifra</th><th>Fecha</th><th>Estado</th><th>Fuente</th></tr></thead><tbody>${P.map((p) => `<tr><td class="pn" data-l="Proyecto">${esc(p.n)}</td><td data-l="Administración">${esc(p.adm)}</td><td class="num" data-l="Cifra">${cifra(p)}</td><td data-l="Qué es la cifra">${esc(p.tipo)}</td><td data-l="Fecha" style="white-space:nowrap">${esc(p.fecha)}</td><td data-l="Estado">${esc(p.estado)}</td><td class="pf" data-l="Fuente">${srcLink(p.url, p.fuente)}</td></tr>`).join('')}</tbody></table></div>
<p class="pnota">${esc(G.proyectos.nota)}</p></div></section>`;
}

// Centenario block: the ladder of amounts (bars only for amounts with VAT), the dated milestones and what is not on record. Official sources only.
const TAG = { oficial: 'oficial', calculo: 'cálculo propio' };
const tag = (t) => `<span class="tag t-${esc(t)}">${esc(TAG[t] || t)}</span>`;
function escalera(C) {
  const con = (s) => s.iva === 'con IVA', mx = Math.max(...C.escalera.filter(con).map((s) => s.valor));
  return `<p class="cnota">Las barras comparan solo los importes con IVA; los que van sin IVA, o sin IVA indicado en la fuente, no llevan barra.</p><div class="esc">${C.escalera.map((s) => `<div class="er"><span class="el">${esc(s.label)}<small>${esc([s.fecha, s.iva].filter(Boolean).join(' · '))}</small></span>${con(s) ? `<div class="track" role="img" aria-label="${esc(eur2(s.valor))} con IVA"><i style="width:${(s.valor / mx * 100).toFixed(2)}%"></i></div>` : '<span class="nbar">sin barra</span>'}<b class="ev">${esc(eur2(s.valor))}</b><span class="et">${tag(s.tipo)} ${srcLink(s.url, s.fuente)}${s.nota ? `<small>${esc(s.nota)}</small>` : ''}</span></div>`).join('')}</div>`;
}
const hitos = (C) => `<ol class="hl">${C.hitos.map((h) => `<li><span class="tf">${esc(h.fecha)}</span><div><p>${esc(h.hecho)}${h.importe ? ` <span class="himp">${esc(h.importe)}</span>` : ''}</p><p class="muted">${tag('oficial')} ${srcLink(h.url, h.fuente)}</p></div></li>`).join('')}</ol>`;
function centenario() {
  const C = G.centenario;
  if (!CENTENARIO || !C) return '';
  return `<section class="blk alt cent" id="centenario"><div class="wrap">${bh('3 · Puente del Centenario', 'El puente del Centenario', 'h-c', 'BOE, Consejo de Ministros, Congreso y Plataforma de Contratación')}
<p class="cmeta">${esc(C.nombre)}. Contrato ${esc(C.contrato)}, ${esc(C.organismo)}. Adjudicado a ${esc(C.contratista)}. Plazo previsto: ${esc(C.plazo_previsto)}.</p>
<h3>Importes</h3>${escalera(C)}
<h3>Fechas</h3>${hitos(C)}
<h3>Lo que no consta en fuentes oficiales</h3><ul class="omit">${C.no_consta.map((t) => `<li>${esc(t)}</li>`).join('')}</ul></div></section>`;
}

function foot() {
  const M = G.meta, y = String(G.sevilla.arbol.year), C = G.sevilla.cuadre, P = (G.proyectos && G.proyectos.items) || [];
  const avance = (M.avance || []).map((a) => `<li><b>Datos de ${esc(a)}</b>: son un avance de Hacienda, no definitivos.</li>`).join('');
  $('foot').innerHTML = `<h2>Fuentes y licencias</h2><ul>
<li><b>Gasto del Ayuntamiento</b>: ${srcLink(M.url, 'Ministerio de Hacienda, CONPREL: liquidación de los presupuestos de las entidades locales')}. ${esc(atribucion(y))}.</li>
<li><b>Licencia</b>: reutilización permitida citando la fuente y la fecha de la última actualización (aviso legal del Ministerio de Hacienda). Esta página no sugiere que el Ministerio participe, patrocine o apoye su elaboración.</li>
<li><b>Cuadre</b>: ${esc(C.fuente)}. ${srcLink(FUENTE_CUADRE, 'Liquidación del presupuesto de 2024')}</li>${avance}
<li><b>Clasificación</b>: ${esc(M.clasificacion)}.</li>
${P.length ? `<li><b>Grandes proyectos</b>: ${P.concat(CENTENARIO && G.centenario ? [G.centenario.proyecto] : []).map((p) => esc(p.fuente)).join('; ')}.</li>` : ''}
${CENTENARIO && G.centenario ? `<li><b>Puente del Centenario</b>: ${esc(G.centenario.fuente)}</li>` : ''}
<li><b>Población</b>: INE, población a 1 de enero de ${esc(y)} (Censo anual).</li></ul>
<p>Elaboración propia a partir de datos públicos de organismos. Sin personas, solo organismos y cifras.</p>`;
  $('fuentes').hidden = false;
}

async function main() {
  try { G = await getJSON('../data/gasto.json'); }
  catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se han podido cargar los datos de gasto (${esc(e.message)}). Recarga la página o vuelve a <a href="ciudad.html#c=41091">Sevilla</a>.</p>`; return; }
  try {
    prepare();
    $('app').innerHTML = band() + bridge() + cada100() + proyectos() + centenario();
    foot();
    document.querySelectorAll('button.gbar').forEach((b) => b.addEventListener('click', () => {
      const d = $(b.getAttribute('aria-controls')), o = b.getAttribute('aria-expanded') === 'true';
      b.setAttribute('aria-expanded', String(!o)); d.hidden = o;
    }));
  } catch (e) { $('app').innerHTML = `<p class="wrap errmsg" role="alert">No se ha podido mostrar la página de gasto (${esc(e.message)}). Recarga la página o vuelve a <a href="ciudad.html#c=41091">Sevilla</a>.</p>`; }
}
main();

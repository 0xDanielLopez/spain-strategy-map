// Satélite: the IGN orthophoto (PNOA, WMTS) with the outlines of the 8,132 municipalities, drawn with MapLibre GL JS.
// A reader finds a municipality (sidebar search, a click or #m=<code>), sees it from above and goes back to its data.
// The photo looks the same in both themes; outline colours are read from CSS variables and set again on 'themechange'.
// Layers: six point layers (heritage, airports, ports, stations, energy, nuclear) that the reader turns on from the 'Capas' button next to the
// three view buttons (a popover on desktop, a bottom sheet with a Cerrar button on phones, where the button sits in the Península/Canarias row).
// The layers are created hidden at style load in a fixed order; their data (data/satelite/<layer>.json) is fetched the first time a layer is
// turned on, then only the visibility changes. Which layers are on is never written to the URL (the hash only holds #m=<code>).
// A click on a point opens its card (with 'Volver a <municipio>'); the credits of the layers that are on are listed in a fixed order.
// Thematic maps (usos del suelo, zonas inundables, altitud): three official raster services chosen inside the same Capas popover, one at a time,
// added as a raster source only when chosen (never at load), above the photo and below the limits; the choice is never written to the URL.
import * as maplibregl from '../vendor/maplibre-6.21.0/maplibre-gl.mjs';
import { shell } from '../shell/shell.js?v=1';

const $ = (id) => document.getElementById(id);
const ORTO = 'https://www.ign.es/wmts/pnoa-ma?request=GetTile&service=WMTS&VERSION=1.0.0&Layer=OI.OrthoimageCoverage&Style=default'
  + '&Format=image/jpeg&TileMatrixSet=GoogleMapsCompatible&TileMatrix={z}&TileRow={y}&TileCol={x}';
const IGNB = (layer, fmt = 'png') => 'https://www.ign.es/wmts/ign-base?request=GetTile&service=WMTS&VERSION=1.0.0&Layer=' + layer + '&Style=default'
  + '&Format=image/' + fmt + '&TileMatrixSet=GoogleMapsCompatible&TileMatrix={z}&TileRow={y}&TileCol={x}';
const ORTO_CR = 'Ortofoto: <a href="https://pnoa.ign.es/" rel="noopener">PNOA</a>, <a href="https://www.ign.es/" rel="noopener">IGN</a> (CC BY 4.0 scne.es)';
const LIM_CR = 'Límites: Eurostat GISCO, © EuroGeographics para los límites administrativos';
const CALLEJERO = 'Callejero: <a href="https://www.ign.es/" rel="noopener">IGN Base</a> (CC BY 4.0 scne.es)';
// the three views (owner's choice 06-12): the clean photo, the photo with IGN Base streets and names, the grey street map
const ORTO_DOWN = 'La ortofoto del IGN no responde ahora mismo. Los límites siguen aquí.';
const GRIS_DOWN = 'El callejero del IGN no responde ahora mismo. La foto sigue en «Foto».';
const VIEWS = [['foto', 'Foto'], ['calles', 'Foto con calles'], ['gris', 'Callejero']];
const GEO = new URL('../data/municipios_geo.json?v=1', import.meta.url).href;
const NAMES = new URL('../data/buscar.json?v=1', import.meta.url).href; // the same URL as the sidebar search: one download
const TERR = { pen: [[-9.6, 35.1], [4.6, 43.9]], can: [[-18.3, 27.5], [-13.3, 29.5]] };
const still = matchMedia('(prefers-reduced-motion: reduce)');
const narrow = matchMedia('(max-width:1099px)');
const S = { on: new Set(), filled: new Set(), data: {}, load: {}, pt: null, cif: null, map: null, sel: null, hover: null, boxes: new Map(), rows: new Map(), prov: {}, ready: false, tileErr: 0, grisErr: 0, thm: null, thmSrc: null, thmGen: 0, thmSc: 'T100', thmHidden: false, thmOp: 1, thmT: { ok: 0, err: 0 }, thmStatus: 'off', pane: 'map', thmRetry: 0, thmRT: 0 };
const css = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
const code5 = (id) => String(id).padStart(5, '0');
const isCanarias = (c) => c.startsWith('35') || c.startsWith('38');

const ICONS = 'icons/lucide-sprite.svg?v=9#i-';
const svgI = (n, c = 'sh-ic') => `<svg class="${c}" aria-hidden="true"><use href="${ICONS}${n}"/></svg>`;
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const NF = new Intl.NumberFormat('es-ES', { useGrouping: 'always', maximumFractionDigits: 0 });
const NF1 = new Intl.NumberFormat('es-ES', { useGrouping: 'always', maximumFractionDigits: 1 });
const DATA = (f) => new URL('../data/' + f + '?v=1', import.meta.url).href; // web/data/<f>
const SAT = (f) => DATA('satelite/' + f);
// key, name, short name, Lucide icon, colour (LAYER_ICON of home.js), count (null: read from web/data/capas.json at start), base radius, short source
const LAYER_LIST = [
  ['heritage', 'Patrimonio Mundial', 'Patrimonio', 'castle', '#b8914f', null, 4.5, 'Wikidata (CC0)'],
  ['airports', 'Aeropuertos', 'Aeropuertos', 'plane', '#4c9be8', null, 4, 'OurAirports (dominio público); pasajeros: Eurostat (avia_paoa), a partir de datos de Aena'],
  ['ports', 'Puertos', 'Puertos', 'anchor', '#2f78c4', null, 4, 'Natural Earth (dominio público)'],
  ['stations', 'Estaciones de tren', 'Estaciones', 'train-front', '#8a74dc', null, 2.2, 'Renfe, GTFS estático (CC BY 4.0)'],
  ['energy', 'Centrales eléctricas', 'Centrales', 'zap', '#e0b020', null, 3.2, 'World Resources Institute, Global Power Plant Database v1.3 (CC BY 4.0)'],
  ['nuclear', 'Centrales nucleares', 'Nucleares', 'atom', '#d9593a', null, 4.5, 'MITECO, BOE, Enresa y World Nuclear Association (fichero revisado a mano); coordenadas contrastadas con Wikidata (CC0)'],
];
// the credit of each layer (the same texts as mapa.html: points_sources of simple.json, resources/estaciones/nucleares meta.attribution);
// the sources are declared up front in this order, so MapLibre lists them in this order (then Límites, then Ortofoto)
const ATTR = {
  heritage: 'Patrimonio Mundial: Wikidata (CC0).',
  airports: 'Aeropuertos: OurAirports (dominio público). Pasajeros: Eurostat (avia_paoa), a partir de datos de Aena.',
  ports: 'Puertos: Natural Earth (dominio público).',
  stations: 'Estaciones de tren: GTFS estático de Renfe (CC BY 4.0).',
  energy: 'Centrales eléctricas: World Resources Institute, Global Power Plant Database v1.3 (CC BY 4.0), inventario de 2021.',
  nuclear: 'Centrales nucleares: fichero revisado a mano a partir del MITECO, el BOE, Enresa y la World Nuclear Association; coordenadas contrastadas con Wikidata (CC0).',
};
// fixed drawing order, bottom to top (fix: it no longer depends on the order of the clicks)
const DRAW = ['stations', 'energy', 'ports', 'airports', 'heritage', 'nuclear'];
const NOUN = { heritage: 'bienes', airports: 'aeropuertos', ports: 'puertos', stations: 'estaciones', energy: 'centrales', nuclear: 'instalaciones' };
const coarse = matchMedia('(pointer:coarse)');
const LAY = Object.fromEntries(LAYER_LIST.map(([k, name, short, icon, color, n, sz, src]) => [k, { k, name, short, icon, color, n, sz, src }]));
const fmt = (n) => NF.format(n);
const dash = (v, f) => (v == null || v === '' || Number.isNaN(Number(v)) ? 'sin dato' : f(Number(v)));

function state(text) { const el = $('sat-state'); el.textContent = text || ''; el.hidden = !text; }

// The box to frame a municipality: its largest part plus the parts within 42 km of it (measured on the GISCO outlines):
// Palma keeps Cabrera (36 to 41 km away); Melilla's Chafarinas (45 km), Castelló's Columbretes (55 km), Almería's Alborán
// (98 km) and the islets GISCO files with Ceuta and Melilla (84 to 118 km) stay out of the frame.
function bbox(geom) {
  const polys = geom.type === 'Polygon' ? [geom.coordinates] : geom.coordinates;
  const boxes = polys.map((poly) => {
    let x0 = 180, y0 = 90, x1 = -180, y1 = -90;
    for (const [x, y] of poly[0]) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    return [x0, y0, x1, y1];
  });
  const size = (b) => (b[2] - b[0]) * (b[3] - b[1]);
  const main = boxes.reduce((a, b) => (size(b) > size(a) ? b : a));
  const kx = 111 * Math.cos(((main[1] + main[3]) / 2) * Math.PI / 180), ky = 111;
  const out = main.slice();
  for (const b of boxes) {
    const cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2;
    const dx = Math.max(main[0] - cx, 0, cx - main[2]) * kx, dy = Math.max(main[1] - cy, 0, cy - main[3]) * ky;
    if (Math.hypot(dx, dy) <= 42) { out[0] = Math.min(out[0], b[0]); out[1] = Math.min(out[1], b[1]); out[2] = Math.max(out[2], b[2]); out[3] = Math.max(out[3], b[3]); }
  }
  return [[out[0], out[1]], [out[2], out[3]]];
}

function theme() {
  return { line: css('--sat-line', 'rgba(255,255,255,.78)'), cas: css('--sat-case', 'rgba(10,14,16,.55)'), sel: css('--sat-sel', '#ffd84d'),
    selCase: css('--sat-sel-case', 'rgba(10,14,16,.85)') };
}

const dark = () => document.documentElement.getAttribute('data-theme') !== 'light';
function grisPaint() { return dark() ? { 'raster-brightness-min': 0.92, 'raster-brightness-max': 0.08, 'raster-hue-rotate': 180 } : { 'raster-brightness-min': 0, 'raster-brightness-max': 1, 'raster-hue-rotate': 0 }; }
function layers(t) {
  const none = ['==', ['id'], -1];
  const out = [
    { id: 'orto', type: 'raster', source: 'orto' },
    { id: 'gris', type: 'raster', source: 'gris', layout: { visibility: 'none' }, paint: grisPaint() },
    { id: 'm-hit', type: 'fill', source: 'm', paint: { 'fill-color': '#000', 'fill-opacity': 0 } },
  ];
  // every outline: from zoom 6, gone past zoom 13 (the 1:1 million lines drift from the photo up close)
  const fade = ['interpolate', ['linear'], ['zoom'], 5.5, 0, 6.5, 1, 12, 1, 13, 0];
  out.push({ id: 'm-case', type: 'line', source: 'm', paint: { 'line-color': t.cas, 'line-width': ['interpolate', ['linear'], ['zoom'], 6, 1.6, 12, 3], 'line-opacity': fade } });
  out.push({ id: 'm-line', type: 'line', source: 'm', paint: { 'line-color': t.line, 'line-width': ['interpolate', ['linear'], ['zoom'], 6, 0.5, 12, 1.2], 'line-opacity': fade } });
  out.push({ id: 'calles', type: 'raster', source: 'calles', layout: { visibility: 'none' } }); // roads and names above the thin limits
  out.push({ id: 'm-hover', type: 'line', source: 'm', filter: none, paint: { 'line-color': t.line, 'line-width': 2.5 } });
  out.push({ id: 'm-sel-case', type: 'line', source: 'm', filter: none, paint: { 'line-color': t.selCase, 'line-width': 6 } });
  out.push({ id: 'm-sel', type: 'line', source: 'm', filter: none, paint: { 'line-color': t.sel, 'line-width': 3 } });
  for (const k of DRAW) { // the six point layers, created once, hidden, in the fixed order; turning a layer on only fills its data and shows it
    const z = LAY[k].sz, rad = (a, b, c) => ['interpolate', ['linear'], ['zoom'], 4, a, 8, b, 14, c];
    out.push({ id: 'p-' + k + '-case', type: 'circle', source: 'p-' + k, layout: { visibility: 'none' }, paint: { 'circle-radius': rad(z + 2.2, z * 1.5 + 2.6, z * 2.5 + 3.4), 'circle-color': 'rgba(10,14,16,.62)', 'circle-blur': 0.2 } });
    out.push({ id: 'p-' + k, type: 'circle', source: 'p-' + k, layout: { visibility: 'none' }, paint: { 'circle-radius': rad(z, z * 1.5, z * 2.5), 'circle-color': LAY[k].color, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': rad(1, 1.4, 2) } });
  }
  out.push({ id: 'pt-sel', type: 'circle', source: 'pt-sel', paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, 9, 14, 20], 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-color': t.sel, 'circle-stroke-width': 3 } });
  return out;
}

function repaint() {
  // S.ready, not isStyleLoaded(): that one is false while any tile loads, so a view or theme change made mid-pan was lost
  const m = S.map; if (!m || !S.ready) return;
  const t = theme();
  const lightMap = S.base === 'gris' && !dark();
  m.setPaintProperty('m-case', 'line-color', lightMap ? 'rgba(0,0,0,0)' : t.cas); m.setPaintProperty('m-line', 'line-color', lightMap ? 'rgba(22,33,31,.55)' : t.line);
  m.setPaintProperty('m-hover', 'line-color', lightMap ? '#16211f' : t.line);
  m.setPaintProperty('m-sel-case', 'line-color', t.selCase); m.setPaintProperty('m-sel', 'line-color', t.sel); m.setPaintProperty('pt-sel', 'circle-stroke-color', t.sel);
  for (const [k, v] of Object.entries(grisPaint())) m.setPaintProperty('gris', k, v);
}

function setTerr(key) { document.querySelectorAll('.sat-terr button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.terr === key))); }
// room for what covers the map: the rows of buttons (phone), the card (phone)
function pad() {
  const mr = $('sat-map').getBoundingClientRect(), below = (sel) => { const e = document.querySelector(sel); if (!e || e.hidden) return 0; const r = e.getBoundingClientRect(); return r.height ? r.bottom - mr.top + 12 : 0; };
  if (narrow.matches) { const c = $('sat-card').getBoundingClientRect(); return { top: Math.max(110, below('.sat-r1')), bottom: Math.round(c.height + 28), left: 24, right: 24 }; }
  return { top: 70, bottom: 70, left: 400, right: 70 };
}

function goTerr(key) {
  setTerr(key);
  S.map.fitBounds(TERR[key], { padding: narrow.matches ? 16 : { top: 60, bottom: 30, left: 30, right: 30 }, duration: still.matches ? 0 : 900 });
}

function card(c) {
  const r = S.rows.get(c);
  const pick = $('sat-pick');
  if (!c || !r) { pick.hidden = true; $('sat-hint').hidden = false; return; }
  const p = S.prov[r[2]];
  $('sat-name').textContent = r[1];
  const pn = typeof p === 'string' ? p : p && p.name;
  $('sat-sub').textContent = [pn && 'Provincia de ' + pn, r[4] ? fmt(r[4]) + ' habitantes' : ''].filter(Boolean).join(' · ');
  figures(c);
  $('sat-ficha').href = 'municipio.html#m=' + c;
  $('sat-mapa').href = 'mapa.html#m=' + c;
  pick.hidden = !!S.pt; $('sat-hint').hidden = true;
}

// the three figures of the municipality card (cifras.json: [población, densidad, renta] per INE code)
function figures(c) {
  const el = $('sat-figs'), j = S.cif, v = j && j.m[c];
  if (!j) { el.hidden = true; return; }
  const y = j.meta, row = (label, unit, year, val) => `<div><dt>${label} <span>(${unit}, ${year})</span></dt><dd>${val}</dd></div>`;
  el.innerHTML = row('Población', 'habitantes', y.pop_year, dash(v && v[0], fmt))
    + row('Densidad', 'hab./km²', y.density_year, dash(v && v[1], (n) => (n < 10 ? NF1.format(n) : fmt(n))))
    + row('Renta neta media por persona', '€', y.income_year, dash(v && v[2], (n) => fmt(n) + ' €'));
  el.hidden = false;
  const note = document.querySelector('.sat-note');
  if (note && !note.dataset.cif) { note.dataset.cif = '1'; note.innerHTML = `<span class="ly-cif">Cifras: INE, Censo anual de población ${y.pop_year} (densidad con superficie de Eurostat GISCO); INE, Atlas de distribución de renta de los hogares, ${y.income_year}.</span> <span class="ly-rest">${note.innerHTML}</span>`; }
}

function select(c, { push = true, fly = true } = {}) {
  if (!S.boxes.has(c)) return;
  S.sel = c;
  if (S.pt) closePt(false);
  const f = ['==', ['id'], Number(c)], m = S.map;
  m.setFilter('m-sel', f); m.setFilter('m-sel-case', f);
  card(c);
  if (S.thm) setPane('muni');
  shell.setMunicipality(c);
  setTerr(isCanarias(c) ? 'can' : 'pen');
  document.title = S.rows.get(c)[1] + ' desde arriba | España, municipio a municipio';
  if (fly) m.fitBounds(S.boxes.get(c), { padding: pad(), maxZoom: 15, duration: still.matches ? 0 : 900 });
  if (push && location.hash !== '#m=' + c) location.hash = 'm=' + c; // a history entry: Back returns to the previous municipality
}

function hashCode() { const m = /(?:^#|&)m=(\d{5})(?:&|$)/.exec(location.hash); return m ? m[1] : null; }

// the point under the cursor: the nearest one; those of the same layer within 1 px of it come with it (same coordinates, e.g. two groups of a plant)
function ptHit(point) {
  const ids = [...S.on].map((k) => 'p-' + k).filter((id) => S.map.getLayer(id));
  if (!ids.length) return null;
  const r = coarse.matches ? 14 : 6, f = S.map.queryRenderedFeatures([[point.x - r, point.y - r], [point.x + r, point.y + r]], { layers: ids });
  if (!f.length) return null;
  const seen = new Set(), c = [];
  for (const x of f) {
    const layer = x.layer.id.slice(2), key = layer + ':' + x.properties.i; if (seen.has(key)) continue; seen.add(key);
    const q = S.map.project(x.geometry.coordinates);
    c.push({ layer, index: x.properties.i, px: q, d: Math.hypot(q.x - point.x, q.y - point.y), rank: DRAW.indexOf(layer) });
  }
  c.sort((a, b) => (Math.abs(a.d - b.d) < 1 ? b.rank - a.rank : a.d - b.d)); // the nearest; on a tie the layer drawn on top
  const n = c[0], group = c.filter((x) => x.layer === n.layer && Math.hypot(x.px.x - n.px.x, x.px.y - n.px.y) < 1).map((x) => x.index).sort((a, b) => a - b);
  return { layer: n.layer, index: group[0], group };
}

function onMove(e) {
  const hit = ptHit(e.point), tip0 = $('sat-tip');
  if (hit) {
    if (S.hover != null) { S.hover = null; S.map.setFilter('m-hover', ['==', ['id'], -1]); }
    S.map.getCanvas().style.cursor = 'pointer';
    if (narrow.matches) { tip0.hidden = true; return; }
    tip0.textContent = S.data[hit.layer].items[hit.index].name + (hit.group.length > 1 ? ' y ' + (hit.group.length - 1) + ' más' : ''); tip0.style.left = e.point.x + 'px'; tip0.style.top = e.point.y + 'px'; tip0.hidden = false;
    return;
  }
  const f = S.map.queryRenderedFeatures(e.point, { layers: ['m-hit'] })[0];
  const id = f ? Number(f.id) : null, tip = $('sat-tip');
  if (id !== S.hover) { S.hover = id; S.map.setFilter('m-hover', ['==', ['id'], id == null ? -1 : id]); }
  S.map.getCanvas().style.cursor = id == null ? '' : 'pointer';
  const r = id == null ? null : S.rows.get(code5(id));
  if (!r || narrow.matches) { tip.hidden = true; return; }
  tip.textContent = r[1]; tip.style.left = e.point.x + 'px'; tip.style.top = e.point.y + 'px'; tip.hidden = false;
}

async function main() {
  let map;
  try {
    map = new maplibregl.Map({
      container: 'sat-map',
      style: { version: 8, sources: {
        ...Object.fromEntries(LAYER_LIST.map(([k]) => ['p-' + k, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } }])),
        m: { type: 'geojson', data: { type: 'FeatureCollection', features: [] } },
        orto: { type: 'raster', tiles: [ORTO], tileSize: 256, maxzoom: 19 },
        gris: { type: 'raster', tiles: [IGNB('IGNBase-gris', 'jpeg')], tileSize: 256, maxzoom: 20 },
        // IGNBaseOrto only has tiles inside -19..5 E, 27..44 N (its GetCapabilities TileMatrixLimits): no requests outside, they answer 400
        calles: { type: 'raster', tiles: [IGNB('IGNBaseOrto')], tileSize: 256, maxzoom: 20, bounds: [-18.99, 27.01, 4.99, 43.99] },
        'pt-sel': { type: 'geojson', data: { type: 'FeatureCollection', features: [] } },
      }, layers: layers(theme()) },
      bounds: TERR.pen, fitBoundsOptions: { padding: 16 }, maxBounds: [[-24, 24], [9, 47]], minZoom: 4, maxZoom: 19,
      renderWorldCopies: false, hash: false, attributionControl: false, dragRotate: false, pitchWithRotate: false,
    });
  } catch (e) {
    state('Tu navegador no puede pintar este mapa (necesita WebGL2).');
    const a = document.createElement('a'); a.href = 'mapa.html'; a.textContent = 'Abre el mapa de municipios';
    $('sat-state').append(' ', a, '.');
    return;
  }
  S.map = map;
  map.touchZoomRotate.disableRotation();
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
  // on a phone the credits start folded behind their (i) button, so they never cover the territory buttons
  if (narrow.matches) map.once('load', () => document.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show'));
  map.on('error', (ev) => { // a missing photo tile is not a page error: count them and say so if the IGN stops answering
    if (ev && ev.sourceId === 'calles') return; // a street tile missing over the photo: the photo and the lines still work
    if (ev && ev.sourceId === 'gris') { if (++S.grisErr === 12 && S.base === 'gris') state(GRIS_DOWN); return; }
    if (ev && ev.sourceId === 'orto') { if (++S.tileErr === 12) state(ORTO_DOWN); return; }
    if (ev && typeof ev.sourceId === 'string' && ev.sourceId.startsWith('thm-')) { thmErr(ev); return; }
    if (!S.ready) state('No se pudo pintar el mapa.');
  });
  map.on('sourcedata', (ev) => { if (ev.sourceId === 'gris' && ev.tile) S.grisErr = 0; }); // count failures in a row, not since the page opened
  fetch(SAT('cifras.json')).then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((j) => { S.cif = j; if (S.sel) figures(S.sel); }).catch(() => null);
  const loaded = new Promise((r) => map.once('load', r));
  // the counts of the Capas rows: web/data/capas.json, the one source of truth (no count is printed if it fails)
  const capas = fetch(DATA('capas.json')).then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((j) => { for (const k of Object.keys(LAY)) LAY[k].n = (j.layers && j.layers[k] && j.layers[k].count) ?? null; }).catch(() => null);
  const [geo, names] = await Promise.all([
    fetch(GEO).then((r) => (r.ok ? r.json() : Promise.reject(r.status))),
    fetch(NAMES).then((r) => (r.ok ? r.json() : Promise.reject(r.status))).catch(() => null),
    loaded,
    capas,
  ]).catch(() => [null, null]);
  if (!geo) { state('No se pudieron cargar los límites de los municipios. Vuelve a cargar la página.'); return; }
  if (names) { S.prov = names.provinces || {}; for (const r of names.rows) S.rows.set(String(r[0]), r); }
  for (const f of geo.features) S.boxes.set(f.properties.c, bbox(f.geometry));
  map.getSource('m').setData(geo);
  S.ready = true; state('');
  map.on('mousemove', onMove);
  map.on('mouseout', () => { $('sat-tip').hidden = true; S.hover = null; map.setFilter('m-hover', ['==', ['id'], -1]); });
  map.on('click', (e) => { const hit = ptHit(e.point); if (hit) { if (S.sheetClose) S.sheetClose(); openPoint(hit.layer, hit.index, { fly: false, group: hit.group }); return; } const f = map.queryRenderedFeatures(e.point, { layers: ['m-hit'] })[0]; if (f) select(code5(f.id), { fly: map.getZoom() < 9 }); });
  ptCard();
  baseControl(); setBase('foto'); layerUI(); mqInit(); // always the clean photo on entry; the view is never written to the URL
  const c = hashCode(); if (c) select(c, { push: false }); // after the controls exist, so pad() can leave room for them
}
function setBase(b) {
  S.base = b;
  setCredits();
  if (b !== 'gris' && S.grisErr >= 12) state(S.tileErr >= 12 ? ORTO_DOWN : ''); // the street-map warning only stays on its own view
  const vis = { orto: b !== 'gris', gris: b === 'gris', calles: b === 'calles' };
  for (const [id, on] of Object.entries(vis)) S.map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none');
  document.querySelectorAll('.sat-base button').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.base === b)));
  repaint();
}
function baseControl() {
  const g = $('sat-base');
  for (const [k, label] of VIEWS) {
    const b = document.createElement('button'); b.type = 'button'; b.dataset.base = k; b.textContent = label; b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', () => S.map && setBase(k));
    g.append(b);
  }
  g.hidden = false;
}

shell.onPick((code) => select(String(code)));
addEventListener('hashchange', () => { const c = hashCode(); if (c && c !== S.sel && S.ready) select(c, { push: false }); });
addEventListener('themechange', repaint);
document.querySelectorAll('.sat-terr button').forEach((b) => b.addEventListener('click', () => S.map && goTerr(b.dataset.terr)));
main();


// ---------------------------------------------------------------- fase 2: capas, ficha del punto, créditos
function loadLayer(k) {
  if (S.data[k]) return Promise.resolve(S.data[k]);
  return (S.load[k] ||= fetch(SAT(k + '.json')).then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((j) => (S.data[k] = j)).catch((e) => { delete S.load[k]; throw e; }));
}

// the sources and layers exist from the start (fixed order, hidden); a layer loads its data the first time it is turned on, then only shows or hides
function fillLayer(k) {
  const j = S.data[k]; if (S.filled.has(k)) return;
  S.map.getSource('p-' + k).setData({ type: 'FeatureCollection', features: j.items.map((it, i) => ({ type: 'Feature', properties: k === 'energy' ? { i, t: it.type } : { i }, geometry: { type: 'Point', coordinates: [it.lon, it.lat] } })) });
  S.filled.add(k);
}
function showLayer(k, on) {
  for (const l of ['p-' + k, 'p-' + k + '-case']) S.map.setLayoutProperty(l, 'visibility', on ? 'visible' : 'none');
  // the 5 nuclear plants of the energy layer are the same objects as 'Centrales nucleares': with that layer on they are not drawn twice
  const f = S.on.has('nuclear') ? ['!=', ['get', 't'], 'Central nuclear'] : null;
  for (const l of ['p-energy', 'p-energy-case']) S.map.setFilter(l, f);
}

async function setLayer(k, on) {
  if (!LAY[k] || !S.ready) return;
  if (on) {
    if (S.on.has(k) && S.filled.has(k)) return;
    S.on.add(k); syncUI();
    try { await loadLayer(k); } catch (e) {
      S.on.delete(k); syncUI(); state('No se pudo cargar la capa «' + LAY[k].name + '». Prueba otra vez en un momento.');
      setTimeout(() => state(S.tileErr >= 12 ? ORTO_DOWN : ''), 4000); return;
    }
    if (S.on.has(k)) { fillLayer(k); showLayer(k, true); }
  } else {
    S.on.delete(k); showLayer(k, false);
    if (S.pt && S.pt.layer === k) closePt();
  }
  syncUI();
}

// the credits are written in one string, so their order is fixed (MapLibre sorts several by length): the layers on, in the order of the panel,
// then Límites, then the photo and/or the street map of the view
function setCredits() {
  const m = S.map; if (!m) return;
  if (S.attr) m.removeControl(S.attr);
  const parts = [...LAYER_LIST.map((l) => l[0]).filter((k) => S.on.has(k)).map((k) => ATTR[k]), ...(S.thm && !S.thmHidden ? [THM[S.thm].credit] : []), LIM_CR, ...(S.base === 'gris' ? [CALLEJERO] : S.base === 'calles' ? [ORTO_CR, CALLEJERO] : [ORTO_CR])];
  S.attr = new maplibregl.AttributionControl({ compact: narrow.matches, customAttribution: parts.join(' | ') });
  m.addControl(S.attr, 'bottom-right');
  if (narrow.matches) document.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show'); // on a phone folded behind its (i) button
}
function syncUI() {
  const n = S.on.size;
  if (S.base) setCredits();
  document.querySelectorAll('.ly-lr input').forEach((i) => { i.checked = S.on.has(i.dataset.l); });
  document.querySelectorAll('.ly-cn').forEach((e) => { e.textContent = n ? String(n) : ''; e.hidden = !n; });
  // the words of mapa.html: 'N encendidas' / 'ninguna encendida'
  document.querySelectorAll('.ly-sum').forEach((e) => { e.textContent = n ? (n === 1 ? '1 encendida' : n + ' encendidas') : 'ninguna encendida'; });
}

function rowsHTML() {
  return LAYER_LIST.map(([k, name, , icon, color]) => `<label class="ly-lr"><input type="checkbox" data-l="${k}"><span class="ly-ld" style="--c:${color}">${svgI(icon)}</span><span class="ly-ln">${esc(name)}</span><span class="ly-lc">${LAY[k].n == null ? '' : fmt(LAY[k].n)}</span></label>`).join('');
}
// the header (as in mapa.html: icon, 'Capas', how many are on)
const headHTML = () => `${svgI('layers')}<span>Capas</span><span class="ly-sum"></span>`;

function layerUI() {
  const main = document.getElementById('app');
  const row = document.createElement('div'); row.className = 'sat-row';
  const r1 = document.createElement('div'); r1.className = 'sat-r1';
  r1.append($('sat-base')); row.append(r1); main.append(row);
  const bind = (root) => root.addEventListener('change', (e) => { const i = e.target.closest('input[data-l]'); if (i) setLayer(i.dataset.l, i.checked); });
  // on a phone the Capas button sits in the row of Península / Canarias, so the photo gains height
  const top = document.createElement('div'); top.className = 'ly-toprow'; main.append(top); top.append(document.querySelector('.sat-terr'));
  const btn = document.createElement('button'); btn.type = 'button'; btn.className = 'ly-btn'; btn.setAttribute('aria-expanded', 'false'); btn.setAttribute('aria-controls', 'ly-pop');
  btn.innerHTML = svgI('layers') + '<span>Capas</span><b class="ly-cn" hidden></b>';
  const pop = document.createElement('div'); pop.className = 'ly-pop'; pop.id = 'ly-pop'; pop.hidden = true; pop.setAttribute('role', 'group'); pop.setAttribute('aria-label', 'Capas del mapa');
  pop.innerHTML = `<div class="ly-lp-h ly-hd">${headHTML()}</div><p class="tm-h">Puntos de interés</p><div class="ly-lp-list">${rowsHTML()}</div>${radiosHTML()}<button type="button" class="ly-lp-x">${svgI('x')}<span>Cerrar</span></button>`;
  row.append(pop); bind(pop);
  const open = (o) => { pop.hidden = !o; btn.setAttribute('aria-expanded', String(o)); };
  btn.addEventListener('click', (e) => { e.stopPropagation(); open(pop.hidden); });
  pop.querySelector('.ly-lp-x').addEventListener('click', () => { open(false); btn.focus(); });
  document.addEventListener('pointerdown', (e) => { if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) open(false); });
  addEventListener('keydown', (e) => { if (e.key === 'Escape' && !pop.hidden) { open(false); btn.focus(); } });
  $('sat-map').addEventListener('pointerdown', () => open(false));
  S.sheetClose = () => open(false);
  const placeBtn = () => (narrow.matches ? top : r1).append(btn);
  placeBtn(); narrow.addEventListener('change', placeBtn);
  syncUI();
}

// the card of a point: it takes the place of the municipality card; the button brings the municipality back
function ptCard() {
  const d = document.createElement('div'); d.id = 'sat-pt'; d.hidden = true;
  d.innerHTML = `<button type="button" class="ly-x" id="sat-pt-x" aria-label="Cerrar">${svgI('x')}</button>`
    + '<p class="ly-pt-l" id="sat-pt-l"></p><h2 id="sat-pt-name"></h2><dl class="ly-attrs" id="sat-pt-attrs"></dl><ul class="ly-grp" id="sat-pt-grp" hidden></ul><p class="ly-src" id="sat-pt-src"></p>'
    + '<p class="sat-links"><button type="button" class="ly-back" id="sat-pt-back"></button></p>';
  $('sat-card').insertBefore(d, document.querySelector('.sat-note'));
  const pick = $('sat-pick');
  const figs = document.createElement('dl'); figs.className = 'ly-figs'; figs.id = 'sat-figs'; figs.hidden = true;
  pick.insertBefore(figs, pick.querySelector('.sat-links'));
  $('sat-pt-x').addEventListener('click', () => closePt());
  $('sat-pt-back').addEventListener('click', () => closePt());
  addEventListener('keydown', (e) => { if (e.key === 'Escape' && S.pt && ($('ly-pop') || { hidden: true }).hidden) closePt(); });
}

function ptAttrs(k, it) {
  const out = [];
  if (k === 'airports') {
    out.push(['Pasajeros', it.passengers == null ? 'sin dato' : fmt(it.passengers) + (it.year ? ' (' + it.year + ', llegadas y salidas)' : '')]);
    if (it.icao) out.push(['Código OACI', it.icao]);
  } else if (k === 'ports') {
    out.push(['Rango de escala', it.scalerank + ' de Natural Earth (prioridad en el mapa, no tamaño)']);
  } else if (k === 'heritage') {
    out.push(['Tipo', it.kind + (it.serial ? ', bien en serie' : '')]);
    out.push(['Código UNESCO', it.unesco]);
    if (it.serial) out.push(['Punto', 'es una referencia: el bien tiene varias partes']);
  } else if (k === 'energy') {
    out.push(['Tecnología', it.type]);
    out.push(['Potencia', fmt(it.mw) + ' MW (inventario de 2021)']);
    if (it.year) out.push(['Puesta en servicio', String(it.year)]);
    if (it.ap) out.push(['Posición', 'aproximada']);
  } else if (k === 'nuclear') {
    out.push(['Estado', it.estado.charAt(0).toUpperCase() + it.estado.slice(1)]);
    out.push([it.kind === 'Central' ? 'Potencia' : 'Tipo', it.kind === 'Central' ? (it.mw ? fmt(it.mw) + ' MW' : 'sin reactores en servicio') : it.kind]);
  } else if (k === 'stations') {
    out.push(['Servicio', it.ld ? 'Larga y Media Distancia' : 'Solo Cercanías']);
    if (it.nucleos && it.nucleos.length) out.push([it.nucleos.length === 1 ? 'Cercanías, núcleo' : 'Cercanías, núcleos', it.nucleos.join(', ')]);
  }
  return out;
}

// group: indices of the same layer at the same spot (more than one = a list in the card)
function openPoint(k, i, { fly = true, group = null } = {}) {
  const L = LAY[k]; if (!L || !S.ready) return Promise.resolve();
  const go = async () => {
    if (!S.on.has(k) || !S.filled.has(k)) await setLayer(k, true);
    const it = S.data[k] && S.data[k].items[i]; if (!it) return;
    const g = group && group.length > 1 ? group : [i], many = g.length > 1;
    S.pt = { layer: k, index: i, group: g };
    S.map.getSource('pt-sel').setData({ type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: [it.lon, it.lat] } });
    $('sat-pt-l').innerHTML = `<span class="ly-ld" style="--c:${L.color}">${svgI(L.icon)}</span><span>${esc(L.name)}</span>`;
    $('sat-pt-name').textContent = many ? g.length + ' ' + NOUN[k] + ' en este punto' : it.name;
    $('sat-pt-attrs').innerHTML = many ? '' : ptAttrs(k, it).map(([a, b]) => `<div><dt>${esc(a)}</dt><dd>${esc(b)}</dd></div>`).join('');
    const ul = $('sat-pt-grp'); ul.hidden = !many;
    ul.innerHTML = many ? g.map((j) => { const x = S.data[k].items[j]; return `<li><b>${esc(x.name)}</b><span>${esc(ptAttrs(k, x).map(([a, b]) => (a === 'Posición' ? 'posición ' + b : b)).join(' · '))}</span></li>`; }).join('') : '';
    $('sat-pt-src').textContent = 'Fuente: ' + L.src + '.';
    const r = S.sel && S.rows.get(S.sel), back = $('sat-pt-back');
    back.hidden = !r; if (r) back.textContent = 'Volver a ' + r[1];
    $('sat-pt').hidden = false; $('sat-pick').hidden = true; $('sat-hint').hidden = true; $('sat-card').classList.add('has-pt'); if (S.thm) setPane('muni');
    if (fly) S.map.easeTo({ center: [it.lon, it.lat], zoom: Math.max(S.map.getZoom(), k === 'stations' ? 12 : 10), duration: still.matches ? 0 : 700, padding: pad() });
  };
  return go();
}

function closePt(refresh = true) {
  if (!S.pt) return;
  S.pt = null; S.map.getSource('pt-sel').setData({ type: 'FeatureCollection', features: [] });
  $('sat-pt').hidden = true; $('sat-card').classList.remove('has-pt');
  if (refresh) card(S.sel);
}

// ---------------------------------------------------------------- mapas temáticos (three official raster services)
const IDEE = 'https://servicios.idee.es';
const WMS = (path, layer) => IDEE + path + '?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0&LAYERS=' + layer + '&STYLES=&CRS=EPSG:3857&BBOX={bbox-epsg-3857}&WIDTH=256&HEIGHT=256&FORMAT=image/png&TRANSPARENT=TRUE';
const SCEN = { T10: '10 años', T100: '100 años', T500: '500 años' };
// Official legends, copied byte for byte from the LegendURL of each service (GetCapabilities):
//   usos:  https://servicios.idee.es/wms-inspire/ocupacion-suelo/leyendas/lu.existinglanduse.default.png
//   inund: https://servicios.idee.es/wms-inspire/riesgos-naturales/inundaciones/leyendas/riesgos-naturales-fluvial.png
//   alt:   https://servicios.idee.es/wmts/mdt/leyendas/Elevaciones.png
const THM = {
  usos: { name: 'Usos del suelo', short: 'usos del suelo', blurb: 'Cultivos, bosque, ciudad, industria', maxzoom: 18,
    tiles: () => WMS('/wms-inspire/ocupacion-suelo', 'LU.ExistingLandUse'), credit: 'Usos del suelo: IGN, Sistema Cartográfico Nacional (CC BY 4.0 scne.es)',
    legend: 'satelite/legends/usos.png', ph: [84, 72],
    desc: ['Datos de tres fuentes según el zoom, clases HILUCS (Inspire)', 'Zoom lejano (más lejos de 1:50.000): CORINE Land Cover 2018', 'Zoom medio (1:50.000 a 1:10.000): SIOSE 2014', 'Zoom cercano (más cerca de 1:10.000): SIOSE de Alta Resolución 2017', 'Capa LU.ExistingLandUse, servicio WMS de IDEE'] },
  inund: { name: 'Zonas inundables (ríos)', short: 'zonas inundables', blurb: 'Hasta dónde llega el agua de un río en una crecida', maxzoom: 18,
    tiles: (sc) => WMS('/wms-inspire/riesgos-naturales/inundaciones', 'NZ.Flood.Fluvial' + sc), credit: 'Zonas inundables: Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), autor y propietario de la información',
    legend: 'satelite/legends/inund.png', ph: [150, 112],
    desc: ['Escenarios de probabilidad, no avisos de inundación', 'Sin sombreado no significa ausencia de peligro: solo se estudian los tramos con riesgo potencial', 'Peligrosidad fluvial de las áreas de riesgo potencial significativo (ARPSI)', 'Los colores de la leyenda son el calado (profundidad del agua)', 'Capas NZ.Flood.FluvialT10, T100 y T500, servicio WMS de IDEE'] },
  alt: { name: 'Altitud', short: 'altitud', blurb: 'Altura sobre el nivel del mar, en grises', maxzoom: 18,
    tiles: () => IDEE + '/wmts/mdt?request=GetTile&service=WMTS&VERSION=1.0.0&Layer=EL.ElevationGridCoverage&Style=default&Format=image/jpeg&TileMatrixSet=GoogleMapsCompatible&TileMatrix={z}&TileRow={y}&TileCol={x}',
    credit: 'Altitud: IGN, Modelo Digital del Terreno (CC BY 4.0 scne.es)', legend: 'satelite/legends/alt.png', ph: [58, 58],
    desc: ['Modelo Digital del Terreno del IGN, estilo Inspire', 'Escala de grises: negro 0 m, blanco 3.711 m', 'En las zonas bajas casi todo sale negro: el contraste está pensado para toda España', 'Leyenda oficial del servicio WMTS'] },
};
const THM_IDS = ['usos', 'inund', 'alt'];
const RETRY_MAX = 2, RETRY_MS = 3000; // a source that answers some tiles with 503 is reloaded at most twice per selection, 3 s apart

function radiosHTML() {
  return '<p class="tm-h">Mapas temáticos</p><div class="tm-rg" role="radiogroup" aria-label="Mapas temáticos">'
    + `<label class="tm-tr"><input type="radio" name="thm" value="" checked><span class="tm-tn">Ninguno</span></label>`
    + THM_IDS.map((k) => `<label class="tm-tr"><input type="radio" name="thm" value="${k}"><span class="tm-tn">${esc(THM[k].name)}<small>${esc(THM[k].blurb)}</small></span></label>`).join('')
    + '</div><div class="tm-sc tm-sc-a" id="tm-sc-a" hidden></div>';
}
const scHTML = () => `<label>Escenario · periodo de retorno <select class="tm-scsel">${Object.entries(SCEN).map(([k, v]) => `<option value="${k}"${k === S.thmSc ? ' selected' : ''}>${v}</option>`).join('')}</select></label>`;

function thmRemove() {
  const m = S.map; if (m.getLayer('thm')) m.removeLayer('thm');
  if (S.thmSrc && m.getSource(S.thmSrc)) m.removeSource(S.thmSrc);
  S.thmSrc = null; clearTimeout(S.thmRT); S.thmRT = 0;
}
function thmAdd() {
  const m = S.map, T = THM[S.thm]; thmRemove();
  const src = 'thm-' + S.thm + '-' + (++S.thmGen); // a new id each time: late events of the old source are ignored
  m.addSource(src, { type: 'raster', tiles: [T.tiles(S.thmSc)], tileSize: 256, maxzoom: T.maxzoom, bounds: [-19.2, 26.9, 5.2, 44.1] });
  m.addLayer({ id: 'thm', type: 'raster', source: src, layout: { visibility: S.thmHidden ? 'none' : 'visible' }, paint: { 'raster-opacity': S.thmOp, 'raster-fade-duration': 0 } }, 'm-case'); // above the photo, below the limits and the points
  S.thmSrc = src; S.thmT = { ok: 0, err: 0 }; S.thmRetry = 0; S.thmStatus = S.thmHidden ? 'ok' : 'loading';
}
function thmErr(ev) { if (ev.sourceId !== S.thmSrc) return; S.thmT.err++; setTimeout(thmCheck, 900); }
// failure = tiles refused and none loaded once the source settles (a transparent PNG that loads counts as loaded)
function thmCheck() {
  if (!S.thm || !S.thmSrc || S.thmHidden || !S.map.getSource(S.thmSrc)) return;
  let st = 'loading';
  if (S.map.isSourceLoaded(S.thmSrc)) st = S.thmT.err > 0 && S.thmT.ok === 0 ? 'fail' : 'ok';
  if (st !== S.thmStatus) { S.thmStatus = st; thmUI(); }
  // some tiles refused (the flood service answers 503 now and then) but others loaded: reload once after 3 s, at most twice per selection.
  // With no tile loaded this is the failure state above: no retry, the reader decides ('Reintentar').
  if (st === 'ok' && S.thmT.err > 0 && S.thmT.ok > 0 && S.thmRetry < RETRY_MAX && !S.thmRT) S.thmRT = setTimeout(thmRetry, RETRY_MS, S.thmSrc);
}
function thmRetry(src) {
  S.thmRT = 0;
  if (src !== S.thmSrc || !S.thm || S.thmHidden) return;
  const s = S.map.getSource(src); if (!s || !s.setTiles) return;
  S.thmRetry++; S.thmT.err = 0; // count the refusals of this round again
  s.setTiles([THM[S.thm].tiles(S.thmSc) + '&_r=' + S.thmRetry]); // a new URL: every tile is asked again
}
function setMap(id, sc) {
  if (!S.ready) return Promise.resolve();
  if (!id || id === 'none') { S.thm = null; thmRemove(); S.thmStatus = 'off'; S.thmHidden = false; closeFull(); setCredits(); thmUI(); return Promise.resolve(); }
  if (sc) S.thmSc = sc;
  S.thm = id; S.thmHidden = false; thmAdd(); setPane('map'); setCredits(); thmUI();
  return new Promise((r) => setTimeout(r, 50));
}
function setFoto(hidden) {
  if (!S.thm) return; S.thmHidden = hidden;
  S.map.setLayoutProperty('thm', 'visibility', hidden ? 'none' : 'visible');
  if (!hidden) { S.thmStatus = 'loading'; setTimeout(thmCheck, 300); } else S.thmStatus = 'ok';
  setCredits(); thmUI();
}
function setPane(p) { S.pane = p; thmUI(); }

function mqInit() {
  const card = $('sat-card'), map = S.map, q = (s, r = document) => r.querySelector(s);
  const d = document.createElement('div'); d.id = 'tm-card'; d.hidden = true;
  d.innerHTML = '<div class="tm-tabs" id="tm-tabs" role="group" aria-label="Qué ver en la ficha" hidden><button type="button" data-pane="map" id="tm-tab-map"></button><button type="button" data-pane="muni" id="tm-tab-muni"></button></div>'
    + '<div class="tm-body" id="tm-body"><p class="tm-l">Mapa temático</p><h2 id="tm-name"></h2><p class="tm-st" id="tm-st" role="status"></p>'
    + '<div class="tm-sc" id="tm-sc" hidden></div>'
    + '<div class="tm-ok" id="tm-ok"><button type="button" class="tm-leg" id="tm-leg" aria-label="Leyenda completa"><img alt="Leyenda oficial" id="tm-leg-img"></button>'
    + '<p class="tm-links"><button type="button" id="tm-full" class="tm-b">Leyenda completa</button><button type="button" id="tm-foto" class="tm-b"></button><button type="button" id="tm-off" class="tm-b tm-b2">Quitar mapa</button></p>'
    + '<label class="tm-op"><span>Opacidad <b id="tm-opv">100 %</b></span><input type="range" id="tm-op" min="20" max="100" step="5" value="100" aria-label="Opacidad del mapa"></label><p class="tm-under" id="tm-under">La foto queda debajo</p></div>'
    + '<div class="tm-fail" id="tm-fail" hidden><p id="tm-fail-t"></p><p class="tm-links"><button type="button" class="tm-b tm-b1" id="tm-retry">Reintentar</button><button type="button" class="tm-b tm-b2" id="tm-off2">Quitar mapa</button></p></div></div>';
  card.insertBefore(d, card.firstChild);
  const panel = document.createElement('section'); panel.id = 'tm-full-panel'; panel.hidden = true; panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-label', 'Leyenda completa');
  panel.innerHTML = `<div class="tm-fh"><h2 id="tm-fh-t"></h2><button type="button" class="tm-fx" id="tm-fx" aria-label="Cerrar la leyenda">${svgI('x')}</button></div><div class="tm-fb"><div class="tm-plate"><img alt="Leyenda oficial completa" id="tm-fimg"></div><h3>Datos</h3><ul id="tm-fl"></ul><p class="tm-fc" id="tm-fc"></p></div>`;
  $('sat-map').parentElement.append(panel);
  q('#tm-full').addEventListener('click', () => openFull(true)); q('#tm-leg').addEventListener('click', () => openFull(true));
  q('#tm-fx', panel).addEventListener('click', () => openFull(false));
  q('#tm-foto').addEventListener('click', () => setFoto(!S.thmHidden));
  for (const id of ['tm-off', 'tm-off2']) $(id).addEventListener('click', () => setMap(null));
  $('tm-retry').addEventListener('click', () => { S.thmHidden = false; thmAdd(); thmUI(); });
  $('tm-op').addEventListener('input', (e) => { S.thmOp = Number(e.target.value) / 100; if (S.thm) S.map.setPaintProperty('thm', 'raster-opacity', S.thmOp); thmUI(); });
  $('tm-tab-map').addEventListener('click', () => setPane('map')); $('tm-tab-muni').addEventListener('click', () => setPane('muni'));
  d.addEventListener('change', (e) => { if (e.target.classList.contains('tm-scsel')) onSc(e); });
  $('ly-pop').addEventListener('change', (e) => { const r = e.target.closest('input[name="thm"]'); if (r) setMap(r.value || null); if (e.target.classList.contains('tm-scsel')) onSc(e); });
  map.on('sourcedata', (ev) => { if (ev.sourceId === S.thmSrc && ev.tile) { S.thmT.ok++; thmCheck(); } });
  map.on('idle', thmCheck);
  addEventListener('keydown', (e) => { if (e.key === 'Escape' && !panel.hidden) openFull(false); });
  thmUI();
}
function onSc(e) { S.thmSc = e.target.value; if (S.thm === 'inund') { thmAdd(); thmUI(); } }
function openFull(o) {
  const p = $('tm-full-panel'); if (!p) return;
  if (o && !S.thm) return;
  if (o) {
    const T = THM[S.thm];
    $('tm-fh-t').textContent = 'Leyenda y datos: ' + T.name; $('tm-fimg').src = T.legend;
    $('tm-fl').innerHTML = T.desc.map((x) => `<li>${esc(x)}</li>`).join('') + (S.thm === 'inund' ? `<li>Escenario mostrado: ${SCEN[S.thmSc]}</li>` : '');
    $('tm-fc').textContent = T.credit + '.';
  }
  p.hidden = !o;
}
function closeFull() { const p = $('tm-full-panel'); if (p) p.hidden = true; }
function thmUI() {
  const d = $('tm-card'); if (!d) return;
  const on = !!S.thm, T = on ? THM[S.thm] : null, card = $('sat-card');
  d.hidden = !on; card.toggleAttribute('data-map', on);
  const hasOther = !!(S.sel || S.pt);
  if (!on) {
    document.querySelectorAll('input[name="thm"]').forEach((r) => { r.checked = r.value === ''; });
    const sa = $('tm-sc-a'); if (sa) sa.hidden = true;
    return;
  }
  if (!hasOther) S.pane = 'map';
  card.dataset.pane = S.pane; d.dataset.st = S.thmStatus; d.dataset.hidden = S.thmHidden ? '1' : '0';
  $('tm-tabs').hidden = !hasOther;
  $('tm-tab-map').textContent = 'Mapa: ' + T.name;
  const r = S.sel && S.rows.get(S.sel); $('tm-tab-muni').textContent = S.pt ? 'Punto de interés' : r ? r[1] : 'Municipio';
  $('tm-tab-map').setAttribute('aria-pressed', String(S.pane === 'map')); $('tm-tab-muni').setAttribute('aria-pressed', String(S.pane === 'muni'));
  $('tm-name').textContent = T.name;
  $('tm-st').textContent = S.thmHidden ? 'Mapa oculto: se ve la foto' : S.thmStatus === 'loading' ? 'Cargando el mapa de ' + T.short + '…' : S.thmStatus === 'ok' ? 'Mapa cargado' : '';
  $('tm-st').hidden = !$('tm-st').textContent;
  const sc = $('tm-sc'); sc.hidden = S.thm !== 'inund'; if (S.thm === 'inund') { sc.innerHTML = scHTML(); }
  const img = $('tm-leg-img'); if (img.getAttribute('src') !== T.legend) img.src = T.legend;
  $('tm-leg').style.setProperty('--ph', T.ph[0] + 'px'); $('tm-leg').style.setProperty('--phm', T.ph[1] + 'px');
  $('tm-foto').textContent = S.thmHidden ? 'Volver al mapa' : 'Ver foto';
  $('tm-op').value = Math.round(S.thmOp * 100); $('tm-opv').textContent = Math.round(S.thmOp * 100) + ' %';
  $('tm-under').hidden = S.thmOp < 1;
  $('tm-fail').hidden = S.thmStatus !== 'fail';
  $('tm-fail-t').textContent = 'El mapa de ' + T.short + ' no responde ahora. La foto sigue aquí.';
  document.querySelectorAll('input[name="thm"]').forEach((rd) => { rd.checked = rd.value === S.thm; });
  const sa = $('tm-sc-a'); if (sa) { sa.hidden = S.thm !== 'inund'; if (S.thm === 'inund') sa.innerHTML = scHTML(); }
}

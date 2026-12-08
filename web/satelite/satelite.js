// Satélite: the IGN orthophoto (PNOA, WMTS) with the outlines of the 8,132 municipalities, drawn with MapLibre GL JS.
// A reader finds a municipality (sidebar search, a click or #m=<code>), sees it from above and goes back to its data.
// The photo looks the same in both themes; outline colours are read from CSS variables and set again on 'themechange'.
// Layers: six point layers (heritage, airports, ports, stations, energy, nuclear) that the reader turns on from the 'Capas' button next to the
// three view buttons (a popover on desktop, a bottom sheet with a Cerrar button on phones, where the button sits in the Península/Canarias row).
// The layers are created hidden at style load in a fixed order; their data (data/satelite/<layer>.json) is fetched the first time a layer is
// turned on, then only the visibility changes. Which layers are on is never written to the URL (the hash only holds #m=<code>).
// A click on a point opens its card (with 'Volver a <municipio>'); the credits of the layers that are on are listed in a fixed order.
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
const S = { on: new Set(), filled: new Set(), data: {}, load: {}, pt: null, cif: null, map: null, sel: null, hover: null, boxes: new Map(), rows: new Map(), prov: {}, ready: false, tileErr: 0, grisErr: 0 };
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
  baseControl(); setBase('foto'); layerUI(); // always the clean photo on entry; the view is never written to the URL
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
  const parts = [...LAYER_LIST.map((l) => l[0]).filter((k) => S.on.has(k)).map((k) => ATTR[k]), LIM_CR, ...(S.base === 'gris' ? [CALLEJERO] : S.base === 'calles' ? [ORTO_CR, CALLEJERO] : [ORTO_CR])];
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
  pop.innerHTML = `<div class="ly-lp-h ly-hd">${headHTML()}</div><div class="ly-lp-list">${rowsHTML()}</div><button type="button" class="ly-lp-x">${svgI('x')}<span>Cerrar</span></button>`;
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
    $('sat-pt').hidden = false; $('sat-pick').hidden = true; $('sat-hint').hidden = true; $('sat-card').classList.add('has-pt');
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

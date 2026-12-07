// Satélite: the IGN orthophoto (PNOA, WMTS) with the outlines of the 8,132 municipalities, drawn with MapLibre GL JS.
// A reader finds a municipality (sidebar search, a click or #m=<code>), sees it from above and goes back to its data.
// The photo looks the same in both themes; outline colours are read from CSS variables and set again on 'themechange'.
import * as maplibregl from '../vendor/maplibre-6.21.0/maplibre-gl.mjs';
import { shell } from '../shell/shell.js?v=1';

const $ = (id) => document.getElementById(id);
const ORTO = 'https://www.ign.es/wmts/pnoa-ma?request=GetTile&service=WMTS&VERSION=1.0.0&Layer=OI.OrthoimageCoverage&Style=default'
  + '&Format=image/jpeg&TileMatrixSet=GoogleMapsCompatible&TileMatrix={z}&TileRow={y}&TileCol={x}';
const IGNB = (layer, fmt = 'png') => 'https://www.ign.es/wmts/ign-base?request=GetTile&service=WMTS&VERSION=1.0.0&Layer=' + layer + '&Style=default'
  + '&Format=image/' + fmt + '&TileMatrixSet=GoogleMapsCompatible&TileMatrix={z}&TileRow={y}&TileCol={x}';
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
const S = { map: null, sel: null, hover: null, boxes: new Map(), rows: new Map(), prov: {}, ready: false, tileErr: 0, grisErr: 0 };
const css = (n, fb) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
const code5 = (id) => String(id).padStart(5, '0');
const isCanarias = (c) => c.startsWith('35') || c.startsWith('38');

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
  return out;
}

function repaint() {
  // S.ready, not isStyleLoaded(): that one is false while any tile loads, so a view or theme change made mid-pan was lost
  const m = S.map; if (!m || !S.ready) return;
  const t = theme();
  const lightMap = S.base === 'gris' && !dark();
  m.setPaintProperty('m-case', 'line-color', lightMap ? 'rgba(0,0,0,0)' : t.cas); m.setPaintProperty('m-line', 'line-color', lightMap ? 'rgba(22,33,31,.55)' : t.line);
  m.setPaintProperty('m-hover', 'line-color', lightMap ? '#16211f' : t.line);
  m.setPaintProperty('m-sel-case', 'line-color', t.selCase); m.setPaintProperty('m-sel', 'line-color', t.sel);
  for (const [k, v] of Object.entries(grisPaint())) m.setPaintProperty('gris', k, v);
}

function setTerr(key) { document.querySelectorAll('.sat-terr button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.terr === key))); }
function pad() { return narrow.matches ? { top: 104, bottom: 170, left: 24, right: 24 } : { top: 70, bottom: 70, left: 400, right: 70 }; }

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
  $('sat-sub').textContent = [pn && 'Provincia de ' + pn, r[4] ? Number(r[4]).toLocaleString('es-ES') + ' habitantes' : ''].filter(Boolean).join(' · ');
  $('sat-ficha').href = 'municipio.html#m=' + c;
  $('sat-mapa').href = 'mapa.html#m=' + c;
  pick.hidden = false; $('sat-hint').hidden = true;
}

function select(c, { push = true, fly = true } = {}) {
  if (!S.boxes.has(c)) return;
  S.sel = c;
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

function onMove(e) {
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
        orto: { type: 'raster', tiles: [ORTO], tileSize: 256, maxzoom: 19, attribution: 'Ortofoto: <a href="https://pnoa.ign.es/" rel="noopener">PNOA</a>, <a href="https://www.ign.es/" rel="noopener">IGN</a> (CC BY 4.0 scne.es)' },
        gris: { type: 'raster', tiles: [IGNB('IGNBase-gris', 'jpeg')], tileSize: 256, maxzoom: 20, attribution: CALLEJERO },
        // IGNBaseOrto only has tiles inside -19..5 E, 27..44 N (its GetCapabilities TileMatrixLimits): no requests outside, they answer 400
        calles: { type: 'raster', tiles: [IGNB('IGNBaseOrto')], tileSize: 256, maxzoom: 20, bounds: [-18.99, 27.01, 4.99, 43.99], attribution: CALLEJERO },
        m: { type: 'geojson', data: { type: 'FeatureCollection', features: [] }, attribution: 'Límites: Eurostat GISCO, © EuroGeographics para los límites administrativos' },
      }, layers: layers(theme()) },
      bounds: TERR.pen, fitBoundsOptions: { padding: 16 }, maxBounds: [[-24, 24], [9, 47]], minZoom: 4, maxZoom: 19,
      renderWorldCopies: false, hash: false, attributionControl: { compact: narrow.matches }, dragRotate: false, pitchWithRotate: false,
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
  const loaded = new Promise((r) => map.once('load', r));
  const [geo, names] = await Promise.all([
    fetch(GEO).then((r) => (r.ok ? r.json() : Promise.reject(r.status))),
    fetch(NAMES).then((r) => (r.ok ? r.json() : Promise.reject(r.status))).catch(() => null),
    loaded,
  ]).catch(() => [null, null]);
  if (!geo) { state('No se pudieron cargar los límites de los municipios. Vuelve a cargar la página.'); return; }
  if (names) { S.prov = names.provinces || {}; for (const r of names.rows) S.rows.set(String(r[0]), r); }
  for (const f of geo.features) S.boxes.set(f.properties.c, bbox(f.geometry));
  map.getSource('m').setData(geo);
  S.ready = true; state('');
  map.on('mousemove', onMove);
  map.on('mouseout', () => { $('sat-tip').hidden = true; S.hover = null; map.setFilter('m-hover', ['==', ['id'], -1]); });
  map.on('click', (e) => { const f = map.queryRenderedFeatures(e.point, { layers: ['m-hit'] })[0]; if (f) select(code5(f.id), { fly: map.getZoom() < 9 }); });
  const c = hashCode(); if (c) select(c, { push: false });
  baseControl(); setBase('foto'); // always the clean photo on entry; the view is never written to the URL
}
function setBase(b) {
  S.base = b;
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

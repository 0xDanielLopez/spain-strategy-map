// Flota del Estado (flota.html): the Ala 45 transport aircraft the open ADS-B network saw in the last 7 days, on a map (variant B of the mock-up).
// Data: web/data/flota_mapa.json (country outlines, Natural Earth) and GET /flota of the public relay (KV only, cached 5 min; this page adds no call to adsb.lol).
// Segmentation and figures: episodes.js (pure). HTML: view.js (pure, every text from the data is escaped). Here only the page: fetches, state, events, refresh.
import { analyse } from './episodes.js?v=1';
import { page, footer, landPaths, mapSvg, legend, cardHtml, listHtml, filtered, keyOf } from './view.js?v=1';
import '../shell/shell.js?v=1';

const LIVE_URL = 'https://spain-strategy-map-live.daniel-l-pez.workers.dev';
const EVERY = 5 * 60 * 1000;
const SELF = new URL(import.meta.url);
const DATA_V = SELF.searchParams.get('d') || SELF.searchParams.get('v') || '';
const $ = (id) => document.getElementById(id);

function relayUrl() {
  try {
    const v = localStorage.getItem('live_url');
    if (v && /^https?:\/\//.test(v)) return v.replace(/\/+$/, '');
  } catch { /* storage blocked */ }
  return LIVE_URL;
}
const getJSON = (u) => fetch(u, { cache: 'no-store' }).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const mapaUrl = () => { const u = new URL('../data/flota_mapa.json', SELF); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };

let F = null, LANDS = null, MAPA = null;
const st = { day: 'all', gs: new Set(), sel: null, seen: new Set() };
let lastFetch = 0, busy = false;

function say(html, cls) { $('app').innerHTML = `<div class="wrap ${cls}">${html}</div>`; $('fuentes').hidden = true; }

function syncState() {
  // keep the filter and the choice across refreshes; new groups come on, days that left the window go back to "Todos"
  for (const g of F.grupos) if (!st.seen.has(g.grupo)) { st.seen.add(g.grupo); st.gs.add(g.grupo); }
  for (const g of [...st.gs]) if (!F.grupos.some((x) => x.grupo === g)) st.gs.delete(g);
  if (st.day !== 'all' && !F.dias.some((d) => d.dia === st.day)) st.day = 'all';
  if (st.sel && !F.episodios.some((e) => e.h === st.sel.h && e.ts0 === st.sel.ts0)) st.sel = null;
}

function draw() {
  const { eps, loose } = filtered(F, st);
  if (st.sel && !eps.some((e) => e.h === st.sel.h && e.ts0 === st.sel.ts0)) st.sel = null;
  const sk = st.sel ? st.sel.h + '|' + st.sel.ts0 : null;
  const dim = sk ? new Set(eps.map(keyOf).filter((k) => k !== sk)) : null;
  $('mqb-map').innerHTML = legend(F) + mapSvg(F, { eps: eps.slice().sort((a, b) => b.km - a.km), loose, lands: LANDS, dim, on: sk || undefined, aspect: window.innerWidth < 760 ? 0.9 : 1.55, title: 'Mapa de los tramos observados según el filtro' });
  $('mqb-card').innerHTML = cardHtml(F, st, eps, loose);
  $('lista').innerHTML = listHtml(F, st, eps, loose);
  document.querySelectorAll('[data-day]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.day === st.day)));
  document.querySelectorAll('[data-g]').forEach((b) => b.setAttribute('aria-pressed', String(st.gs.has(b.dataset.g))));
}

function render() {
  const y = window.scrollY;
  if (!F.episodios.length && !F.sueltas.length) {
    say('<p class="fl-state-msg">En los últimos 7 días no se ha visto ningún avión del Ala 45 en la zona vigilada.</p>', '');
    $('foot').innerHTML = footer(F); $('fuentes').hidden = false;
    return;
  }
  $('app').innerHTML = page(F, st);
  $('foot').innerHTML = footer(F); $('fuentes').hidden = false;
  draw();
  window.scrollTo(0, y);
}

function pick(i) {
  const e = F.episodios[i]; if (!e) return;
  st.sel = st.sel && st.sel.h === e.h && st.sel.ts0 === e.ts0 ? null : { h: e.h, ts0: e.ts0 };
  draw();
}

document.addEventListener('click', (ev) => {
  if (!F) return;
  const t = ev.target; if (!(t instanceof Element)) return;
  const d = t.closest('[data-day]'); if (d) { st.day = d.dataset.day; draw(); return; }
  const g = t.closest('[data-g]'); if (g) { const k = g.dataset.g; if (st.gs.has(k)) st.gs.delete(k); else st.gs.add(k); draw(); return; }
  if (t.closest('#mqb-clear')) { st.sel = null; draw(); const b = document.querySelector('[data-day][aria-pressed="true"]'); if (b) b.focus(); return; }
  const p = t.closest('[data-pick]'); if (p) { const i = +p.dataset.pick; pick(i); const b = document.querySelector(`[data-pick="${i}"]`); if (b) b.focus(); return; }
  const m = t.closest('#mqb-map [data-ep]'); if (m) { pick(+m.dataset.ep); return; }
  const r = t.closest('#lista tr[data-ep]'); if (r) pick(+r.dataset.ep);
});

async function load(first) {
  if (busy) return; busy = true;
  try {
    const [mapa, relay] = await Promise.all([MAPA ? Promise.resolve(MAPA) : getJSON(mapaUrl()), getJSON(relayUrl() + '/flota')]);
    if (!MAPA) { MAPA = mapa; LANDS = landPaths(mapa); }
    F = analyse(relay, MAPA, Date.now());
    lastFetch = Date.now();
    syncState(); render();
  } catch (e) {
    lastFetch = Date.now(); // a failed read waits for the next 5 min too
    // on a refresh keep what is on screen; on the first load say it
    if (first || !F) say('<p class="fl-err">No se pudieron leer los datos del relé ahora mismo. Vuelve a intentarlo en unos minutos.</p>', '');
  } finally { busy = false; }
}

function tick() { if (document.visibilityState === 'visible' && Date.now() - lastFetch >= EVERY - 1000) load(false); }
setInterval(tick, 30000);
document.addEventListener('visibilitychange', tick);
load(true);

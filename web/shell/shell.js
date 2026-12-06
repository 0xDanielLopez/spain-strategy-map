// Shared shell of the document pages: theme button, drawer, municipality search in the sidebar and the "Ver también" links.
// The sidebar HTML is generated into each page by tools/shell.py; this module only wires it. It is loaded by the page head
// (<script type="module" src="shell/shell.js?v=N">) and a page that needs more imports the SAME URL, so both get one instance:
//   import { shell } from '../shell/shell.js?v=N';
//   shell.onPick((code, row) => selectOnMyMap(code));  // the page takes a pick of the search (default: open the ficha)
//   shell.setRows(rowsPromise);                         // the page already has the simple.json rows (no extra download)
//   shell.setMunicipality(code | null);                 // the municipality the page shows, for the "Ver también" links
//   addEventListener('themechange', repaint);           // fired after the theme changes; read colours with shell.css('--ink')
import { buildSearchIndex, search } from '../simple/search.js?v=1';

const $ = (id) => document.getElementById(id);
const root = document.documentElement;
const BUSCAR = new URL('../data/buscar.json?v=1', import.meta.url).href;
const FICHA = 'municipio.html#m=';
const S = { pick: null, rows: null, prov: null, index: null, loading: null, code: null, items: [], on: -1 };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const css = (n, fb) => getComputedStyle(root).getPropertyValue(n).trim() || fb;
const theme = () => (root.getAttribute('data-theme') === 'light' ? 'light' : 'dark');

/* theme */
function applyTheme(t, save) {
  root.setAttribute('data-theme', t);
  if (save) { try { localStorage.setItem('theme', t); } catch (e) { /* private mode: the choice lasts until the page closes */ } }
  const b = $('sh-theme'), dark = t === 'dark';
  if (b) { b.setAttribute('aria-label', dark ? 'Cambiar al tema claro' : 'Cambiar al tema oscuro'); b.title = b.getAttribute('aria-label'); }
  const tc = $('sh-tcolor'); if (tc) tc.setAttribute('content', dark ? '#101214' : '#f7f8f6');
  dispatchEvent(new CustomEvent('themechange', { detail: { theme: t } }));
}

/* drawer (below 1100 px) */
const navMQ = matchMedia('(max-width:1099px)');
let lastFocus = null;
const isOpen = () => document.body.classList.contains('sh-open');
function openNav(focusEl) {
  if (!navMQ.matches) { if (focusEl) focusEl.focus(); return; }
  lastFocus = document.activeElement;
  document.body.classList.add('sh-open'); $('sh-scrim').hidden = false; $('sh-menu')?.setAttribute('aria-expanded', 'true');
  setTimeout(() => (focusEl || $('sh-close')).focus(), 60);
}
function closeNav(back) {
  if (!isOpen()) return;
  document.body.classList.remove('sh-open'); $('sh-scrim').hidden = true; $('sh-menu')?.setAttribute('aria-expanded', 'false');
  if (back !== false && lastFocus && lastFocus.focus) lastFocus.focus();
}
function trap(e) {
  if (!isOpen() || e.key !== 'Tab') return;
  const f = [...$('sh-side').querySelectorAll('a[href],button,input')].filter((el) => el.offsetParent !== null);
  if (!f.length) return;
  const a = f[0], z = f[f.length - 1];
  if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); } else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
}

/* "En esta página": the section links of the strip, inside the drawer (the strip hides them on a phone) */
function cloneOnPage() {
  const box = $('sh-onpage'), tnav = document.querySelector('.top .tnav');
  if (!box || !tnav) return;
  const links = [...tnav.querySelectorAll('a')].filter((a) => !a.hidden);
  box.innerHTML = links.length ? '<h5>En esta página</h5>' + links.map((a, i) => `<a class="sh-a" href="${esc(a.getAttribute('href') || '#')}" data-i="${i}">${esc(a.textContent)}</a>`).join('') : '';
}
function onPageClick(e) {
  const a = e.target.closest('a[data-i]'); if (!a) return;
  const src = [...document.querySelectorAll('.top .tnav a')].filter((x) => !x.hidden)[+a.dataset.i];
  e.preventDefault(); closeNav(false);
  if (src) src.click(); // the page's own handler (some pages scroll without touching the hash, which holds #m=)
}

/* search */
function loadRows() {
  if (S.index) return Promise.resolve();
  if (!S.loading) {
    S.loading = (S.rows ? Promise.resolve(S.rows) : fetch(BUSCAR).then((r) => (r.ok ? r.json() : Promise.reject(r.status))))
      .then((j) => {
        const rows = Array.isArray(j) ? j : j.rows, prov = Array.isArray(j) ? S.prov : j.provinces;
        S.rows = rows; if (prov) S.prov = prov; S.index = buildSearchIndex(rows);
      })
      .catch(() => { S.loading = null; throw new Error('search'); });
  }
  return S.loading;
}
function provName(r) { const p = S.prov && r[2] != null ? S.prov[r[2]] : null; return typeof p === 'string' ? p : p && p.name ? p.name : ''; }
function render(q) {
  const list = $('sh-q-list'), inp = $('sh-q');
  if (!q.trim()) { list.hidden = true; inp.setAttribute('aria-expanded', 'false'); inp.removeAttribute('aria-activedescendant'); S.items = []; return; }
  S.items = search(S.rows, S.index, q); S.on = S.items.length ? 0 : -1;
  list.innerHTML = S.items.length
    ? S.items.map((ri, k) => { const r = S.rows[ri]; return `<li role="option" id="sh-o${k}" data-k="${k}"${k === S.on ? ' class="on" aria-selected="true"' : ' aria-selected="false"'}><b>${esc(r[1])}</b><span>${esc(provName(r))}</span></li>`; }).join('')
    : '<li class="sh-empty" role="option" aria-disabled="true">Ningún municipio con ese nombre</li>';
  list.hidden = false; inp.setAttribute('aria-expanded', 'true');
  if (S.on >= 0) inp.setAttribute('aria-activedescendant', 'sh-o' + S.on); else inp.removeAttribute('aria-activedescendant');
  const live = $('sh-live'); if (live) live.textContent = S.items.length ? `${S.items.length} municipios encontrados` : 'Ningún municipio encontrado';
}
function move(d) {
  if (!S.items.length) return;
  S.on = (S.on + d + S.items.length) % S.items.length;
  [...$('sh-q-list').children].forEach((li, k) => { li.classList.toggle('on', k === S.on); li.setAttribute('aria-selected', String(k === S.on)); });
  $('sh-q').setAttribute('aria-activedescendant', 'sh-o' + S.on);
}
function choose(k) {
  const ri = S.items[k]; if (ri == null) return;
  const r = S.rows[ri], code = r[0], inp = $('sh-q');
  inp.value = r[1]; render(''); closeNav(false); inp.blur();
  if (S.pick) S.pick(code, r); else location.href = FICHA + encodeURIComponent(code);
}
const searchBox = () => document.querySelector('#sh-side .sh-search input');
function focusSearch() { const inp = searchBox(); if (!inp) return; if (navMQ.matches) openNav(inp); else { inp.focus(); inp.select(); } }

/* "Ver también" and every sidebar link with a municipality form: data-mhref="page.html#m={m}" */
function setMunicipality(code) {
  S.code = /^\d{5}$/.test(String(code || '')) ? String(code) : null;
  document.querySelectorAll('#sh-side a[data-mhref]').forEach((a) => {
    if (!a.dataset.base) a.dataset.base = a.getAttribute('href');
    a.setAttribute('href', S.code ? a.dataset.mhref.replace('{m}', S.code) : a.dataset.base);
  });
}
function hashCode() { const m = /(?:^#|&)m=(\d{5})(?:&|$)/.exec(location.hash); return m ? m[1] : null; }

function init() {
  const side = $('sh-side'); if (!side) return;
  applyTheme(theme(), false);
  $('sh-theme')?.addEventListener('click', () => applyTheme(theme() === 'dark' ? 'light' : 'dark', true));
  $('sh-menu')?.addEventListener('click', () => (isOpen() ? closeNav() : openNav()));
  $('sh-msearch')?.addEventListener('click', () => openNav(searchBox() || undefined));
  $('sh-close')?.addEventListener('click', () => closeNav());
  $('sh-scrim')?.addEventListener('click', () => closeNav());
  side.addEventListener('click', (e) => { if (e.target.closest('a.sh-a:not([data-i])')) closeNav(false); });
  $('sh-onpage')?.addEventListener('click', onPageClick);
  navMQ.addEventListener('change', () => { if (!navMQ.matches) closeNav(false); });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && isOpen()) { closeNav(); return; }
    trap(e);
    const t = e.target, typing = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
    if ((e.key === 'k' || e.key === 'K') && (e.ctrlKey || e.metaKey) && !e.altKey) { e.preventDefault(); focusSearch(); }
    else if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); focusSearch(); }
  });
  const inp = $('sh-q');
  if (inp) {
    const go = () => loadRows().then(() => render(inp.value)).catch(() => { const l = $('sh-q-list'); l.innerHTML = '<li class="sh-empty">No se pudo cargar la lista de municipios</li>'; l.hidden = false; });
    inp.addEventListener('focus', () => { loadRows().catch(() => {}); });
    inp.addEventListener('input', go);
    inp.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') { e.preventDefault(); move(1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); move(-1); }
      else if (e.key === 'Enter') { e.preventDefault(); if (S.index) { if (!S.items.length) render(inp.value); choose(Math.max(0, S.on)); } else go().then(() => choose(0)); }
      else if (e.key === 'Escape' && !$('sh-q-list').hidden) { e.stopPropagation(); render(''); }
    });
    inp.addEventListener('blur', () => setTimeout(() => render(''), 150));
    $('sh-q-list').addEventListener('mousedown', (e) => { const li = e.target.closest('li[data-k]'); if (li) { e.preventDefault(); choose(+li.dataset.k); } });
  }
  cloneOnPage();
  const tnav = document.querySelector('.top .tnav');
  if (tnav && window.MutationObserver) new MutationObserver(cloneOnPage).observe(tnav, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['hidden', 'href'] });
  if (!side.hasAttribute('data-nohash')) { setMunicipality(hashCode()); addEventListener('hashchange', () => setMunicipality(hashCode())); }
}

export const shell = {
  onPick(fn) { S.pick = typeof fn === 'function' ? fn : null; },
  setRows(p, provinces) { if (provinces) S.prov = provinces; S.rows = null; S.index = null; S.loading = Promise.resolve(p).then((rows) => { S.rows = rows; S.index = buildSearchIndex(rows); }); },
  setMunicipality,
  css,
  theme,
  focusSearch,
};

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();

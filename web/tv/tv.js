/* TV and radio page, variant A (remote with guide). Data: data/canales.json (docs/DATA_CONTRACTS.md, canales.json):
   tv rows   [n, name, group, ambit, community, hls, geo]
   radio rows [n, name, group, ambit, community, url]
   `group` and `ambit` index `groups` and `ambits`; `community` is an INE code or null (the group name already says the community).
   Nothing is kept in the URL: the page always opens on La 1 (number 1). */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  function h(t, a) {
    var e = document.createElement(t), k = [].slice.call(arguments, 2);
    Object.keys(a || {}).forEach(function (n) {
      var v = a[n];
      if (n === 'class') e.className = v; else if (n.slice(0, 2) === 'on') e.addEventListener(n.slice(2), v);
      else if (v === true) e.setAttribute(n, ''); else if (v !== false && v != null) e.setAttribute(n, v);
    });
    k.flat(9).forEach(function (c) { if (c != null) e.append(c.nodeType ? c : document.createTextNode(String(c))); });
    return e;
  }
  var norm = function (s) { return String(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, ''); };
  var badge = function (n) { return h('span', { class: 'tv-n', style: 'background:hsl(' + ((n * 47) % 360) + ' 50% 34%)' }, String(n)); };
  var AMB = { 'Nacional': 'Nacionales', 'Autonómica': 'Autonómicas', 'Local': 'Locales', 'Temática': 'Temáticas' };
  var S = { tv: [], radio: [], cur: null, curR: null, getList: function () { return S.tv; } };
  var tvp, rb;

  /* ---------- TV player ---------- */
  function TVPlayer() {
    var video = h('video', { muted: true, playsinline: true, autoplay: true, 'aria-label': 'Vídeo del canal' }); video.muted = true;
    var num = h('span', { class: 'tv-n' }), nm = h('span', { class: 't' }), geo = h('span', { class: 'pl-geo' });
    var ov = h('div', { class: 'pl-ov' }, num, nm, geo);
    var err = h('div', { class: 'pl-err', hidden: true }, h('p', {}, 'Este canal no responde ahora'), h('button', { class: 'btn pri', type: 'button', onclick: function () { step(1); } }, 'Siguiente canal'));
    var snd = h('button', { class: 'pl-snd', type: 'button', hidden: true, onclick: function () { video.muted = false; sync(); } }, 'Activar sonido');
    var mute = h('button', { class: 'btn', type: 'button', onclick: function () { video.muted = !video.muted; sync(); } }, 'Silenciar');
    var bp = h('button', { class: 'btn', type: 'button', 'aria-label': 'Canal anterior', onclick: function () { step(-1); } }, '‹ Anterior');
    var bn = h('button', { class: 'btn', type: 'button', 'aria-label': 'Canal siguiente', onclick: function () { step(1); } }, 'Siguiente ›');
    var extra = h('span', { class: 'sp' });
    var ctl = h('div', { class: 'pl-ctl' }, bp, bn, extra, mute);
    var el = h('div', { class: 'pl' }, video, ov, ctl, snd, err);
    var hls = null, tok = 0, timer = 0;
    function sync() { snd.hidden = !video.muted || !S.cur || !err.hidden; mute.textContent = 'Silenciar'; mute.hidden = video.muted; }
    function fail(my) { if (my !== tok) return; err.hidden = false; sync(); }
    function play(ch) {
      var my = ++tok, native = false; S.cur = ch; err.hidden = true; clearTimeout(timer);
      num.textContent = ch.n; num.style.background = 'hsl(' + ((ch.n * 47) % 360) + ' 50% 34%)'; nm.textContent = ch.name; geo.textContent = ch.geo ? 'Zona: ' + ch.geo : '';
      if (hls) { hls.destroy(); hls = null; } video.removeAttribute('src'); video.load();
      if (window.Hls && Hls.isSupported()) {
        hls = new Hls({ maxBufferLength: 8, manifestLoadingMaxRetry: 1, levelLoadingMaxRetry: 1, fragLoadingMaxRetry: 2 });
        hls.on(Hls.Events.ERROR, function (e, d) {
          if (!d.fatal || my !== tok) return;
          /* hls.js needs CORS; a browser with native HLS (Safari) may still play the address directly, once per channel */
          if (!native && video.canPlayType('application/vnd.apple.mpegurl')) {
            native = true; hls.destroy(); hls = null; video.src = ch.hls; var q = video.play(); if (q) q.catch(function () {});
          } else fail(my);
        });
        hls.on(Hls.Events.MANIFEST_PARSED, function () { var p = video.play(); if (p) p.catch(function () {}); });
        hls.loadSource(ch.hls); hls.attachMedia(video);
      } else if (video.canPlayType('application/vnd.apple.mpegurl')) { video.src = ch.hls; var p = video.play(); if (p) p.catch(function () {}); }
      else fail(my);
      timer = setTimeout(function () { if (video.readyState < 2) fail(my); }, 20000);
      sync(); refreshOn();
    }
    video.addEventListener('playing', function () { clearTimeout(timer); err.hidden = true; sync(); });
    video.addEventListener('error', function () { if (S.cur && video.getAttribute('src')) fail(tok); });
    function stop() { tok++; clearTimeout(timer); if (hls) { hls.destroy(); hls = null; } video.removeAttribute('src'); video.load(); S.cur = null; sync(); refreshOn(); }
    function step(d) {
      var l = S.getList(); if (!l.length) l = S.tv;
      var i = l.indexOf(S.cur); i = i < 0 ? (d > 0 ? 0 : l.length - 1) : (i + d + l.length) % l.length; play(l[i]);
    }
    return { el: el, play: play, step: step, stop: stop, video: video, ctl: ctl, extra: extra, mute: function () { video.muted = !video.muted; sync(); } };
  }

  /* ---------- Radio bar ---------- */
  function RadioBar() {
    var audio = h('audio', { preload: 'none' }), nm = h('b', {}, 'Ninguna emisora'), st = h('small', {}, 'Elige una emisora de la lista');
    var tg = h('button', { class: 'btn', type: 'button', onclick: function () { if (!S.curR) return; if (audio.paused) audio.play().catch(function () {}); else audio.pause(); } }, 'Pausa');
    var cl = h('button', { class: 'btn', type: 'button', onclick: function () { stop(); } }, 'Parar');
    var el = h('div', { class: 'rbar', 'data-st': 'idle', role: 'region', 'aria-label': 'Reproductor de radio' }, h('div', { class: 'rn' }, nm, st), tg, cl, audio);
    var hls = null, tok = 0;
    function set(s, t) { el.dataset.st = s; st.textContent = t; tg.textContent = audio.paused ? 'Reanudar' : 'Pausa'; }
    function play(r) {
      var my = ++tok, native = false; S.curR = r; el.classList.add('live'); nm.textContent = r.name; set('load', 'Conectando…');
      if (hls) { hls.destroy(); hls = null; }
      var isH = /\.m3u8(\?|$)/i.test(r.url);
      var bad = function () { if (my !== tok) return; set('error', 'Esta emisora no responde ahora'); };
      if (isH && window.Hls && Hls.isSupported()) { hls = new Hls(); hls.on(Hls.Events.ERROR, function (e, d) {
        if (!d.fatal || my !== tok) return;
        if (!native && audio.canPlayType('application/vnd.apple.mpegurl')) { native = true; hls.destroy(); hls = null; audio.src = r.url; audio.play().catch(function () { bad(); }); }
        else bad();
      }); hls.loadSource(r.url); hls.attachMedia(audio); }
      else audio.src = r.url;
      audio.play().catch(function (e) { bad(); });
      refreshOn();
    }
    function stop() { tok++; if (hls) { hls.destroy(); hls = null; } audio.pause(); audio.removeAttribute('src'); audio.load(); S.curR = null; el.classList.remove('live'); nm.textContent = 'Ninguna emisora'; set('idle', 'Elige una emisora de la lista'); refreshOn(); }
    audio.addEventListener('playing', function () { set('play', 'Sonando'); });
    audio.addEventListener('pause', function () { if (S.curR && el.dataset.st === 'play') set('pause', 'En pausa'); });
    audio.addEventListener('error', function () { if (S.curR) { set('error', 'Esta emisora no responde ahora'); } });
    return { el: el, play: play, stop: stop, audio: audio };
  }

  /* ---------- lists and filters ---------- */
  function refreshOn() {
    document.querySelectorAll('[data-k]').forEach(function (e) {
      var on = (e.dataset.k === 'tv' && S.cur && +e.dataset.n === S.cur.n) || (e.dataset.k === 'radio' && S.curR && +e.dataset.n === S.curR.n);
      e.classList.toggle('on', !!on); if (on) e.setAttribute('aria-current', 'true'); else e.removeAttribute('aria-current');
    });
  }
  function sub(c) { return c.group; }
  function rowEl(c, kind, play) {
    var b = h('button', { type: 'button', 'data-k': kind, 'data-n': c.n, onclick: function () { play(c); } }, badge(c.n),
      h('span', {}, h('span', { class: 'nm' }, c.name), h('span', { class: 'sb' }, c.ambit + ' · ' + sub(c))), c.geo ? h('span', { class: 'geo', title: 'Señal con restricción geográfica' }, 'Geo') : h('span'));
    return h('li', {}, b);
  }
  function Filter(all, onChange, ph) {
    var f = { q: '', amb: '', grp: '' }, amb = [];
    ['Nacional', 'Autonómica', 'Local', 'Temática'].forEach(function (a) { if (all.some(function (c) { return c.ambit === a; })) amb.push(a); });
    var groups = []; all.forEach(function (c) { if (groups.indexOf(c.group) < 0) groups.push(c.group); });
    var q = h('input', { type: 'search', placeholder: ph || 'Buscar canal', 'aria-label': 'Buscar', autocomplete: 'off', oninput: function () { f.q = norm(q.value); onChange(); } });
    var chips = h('div', { class: 'fc', role: 'group', 'aria-label': 'Filtros' });
    function chip(label, val) { var b = h('button', { type: 'button', 'aria-pressed': String(f.amb === val), onclick: function () { f.amb = val; chips.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); }); onChange(); } }, label); return b; }
    chips.append(chip('Todos', '')); amb.forEach(function (a) { chips.append(chip(AMB[a], a)); });
    var sel = h('select', { 'aria-label': 'Grupo', onchange: function () { f.grp = sel.value; onChange(); } }, h('option', { value: '' }, 'Todos los grupos'), groups.map(function (g) { return h('option', { value: g }, g); }));
    var el = h('div', { class: 'flt' }, q, chips, h('div', { class: 'row' }, sel));
    return { el: el, f: f, apply: function (items) { return items.filter(function (c) { return (!f.amb || c.ambit === f.amb) && (!f.grp || c.group === f.grp) && (!f.q || norm(c.name + ' ' + sub(c)).indexOf(f.q) >= 0); }); }, setAmb: function (v) { f.amb = v; chips.querySelectorAll('button').forEach(function (x, i) { x.setAttribute('aria-pressed', String((i === 0 && !v) || x.textContent === AMB[v])); }); onChange(); } };
  }
  function listBlock(items, kind, play, limit) {
    var ul = h('ul', { class: 'gl' }), cnt = h('p', { class: 'cnt', 'aria-live': 'polite' });
    return { ul: ul, cnt: cnt, set: function (l) { ul.replaceChildren.apply(ul, l.map(function (c) { return rowEl(c, kind, play); })); cnt.textContent = l.length + ' de ' + items.length + (kind === 'tv' ? ' canales' : ' emisoras'); refreshOn(); } };
  }

  /* ---------- keyboard ---------- */
  function keys() {
    var buf = '', bt = 0;
    document.addEventListener('keydown', function (e) {
      if (/^(INPUT|SELECT|TEXTAREA)$/.test((e.target.tagName || '')) || e.ctrlKey || e.metaKey || e.altKey) return;
      var inList = e.target.closest && e.target.closest('.gl'); /* up/down keep scrolling a list that has focus */
      if (inList && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) return;
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') { e.preventDefault(); tvp.step(1); }
      else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') { e.preventDefault(); tvp.step(-1); }
      else if (e.key === 'm' || e.key === 'M') tvp.mute();
      else if (/^\d$/.test(e.key)) { buf += e.key; clearTimeout(bt); bt = setTimeout(function () { var c = S.tv.filter(function (x) { return x.n === +buf; })[0]; buf = ''; if (c) tvp.play(c); }, 900); }
    });
  }

  /* ---------- page ---------- */
  function view(root) {
    var f = Filter(S.tv, upd), lb = listBlock(S.tv, 'tv', function (c) { tvp.play(c); });
    function upd() { var l = f.apply(S.tv); S.getList = function () { return l; }; lb.set(l); }
    var rf = Filter(S.radio, rupd, 'Buscar emisora'), rl = listBlock(S.radio, 'radio', function (r) { rb.play(r); });
    function rupd() { rl.set(rf.apply(S.radio)); }
    root.append(
      h('div', { class: 'a-top' },
        h('div', { class: 'a-pl' }, tvp.el, h('ul', { class: 'keys' }, h('li', {}, 'Flechas: canal anterior o siguiente'), h('li', {}, 'Números: ir a un canal'), h('li', {}, 'M: silenciar'))),
        h('aside', { class: 'a-gwrap', 'aria-label': 'Guía de canales' }, h('div', { class: 'a-gin gcard' }, h('h2', {}, 'Guía de canales'), f.el, lb.cnt, lb.ul))),
      h('section', { class: 'a-radio', 'aria-labelledby': 'h-radio' }, h('h2', { id: 'h-radio' }, 'Radio'), rf.el, rl.cnt, rl.ul),
      rb.el);
    upd(); rupd(); tvp.play(S.tv.filter(function (c) { return c.n === 1; })[0] || S.tv[0]);
  }

  /* ---------- boot ---------- */
  function load(d) {
    var rows = function (list) {
      return list.map(function (r) {
        return { n: r[0], name: r[1], group: d.groups[r[2]], ambit: d.ambits[r[3]], community: r[4], url: r[5], hls: r[5], geo: r[6] || null };
      });
    };
    S.tv = rows(d.tv); S.radio = rows(d.radio);
  }
  var root = $('#mq-root');
  /* the data carries the page's data version (tv.js?v=N&d=D -> canales.json?v=D), as the module pages do */
  var DATA_Q = (function () { try { var u = new URL(document.currentScript.src), v = u.searchParams.get('d') || u.searchParams.get('v'); return v ? '?v=' + encodeURIComponent(v) : ''; } catch (e) { return ''; } })();
  fetch('data/canales.json' + DATA_Q).then(function (r) { if (!r.ok) throw new Error('canales.json ' + r.status); return r.json(); }).then(function (d) {
    load(d);
    if (!S.tv.length) throw new Error('no channels');
    tvp = TVPlayer(); rb = RadioBar(); keys();
    root.replaceChildren(); root.removeAttribute('aria-live');
    view(root);
  }).catch(function (e) { root.textContent = 'No se pudieron cargar los canales.'; console.error(e); });
})();

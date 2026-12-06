// Vista 3D (web/vista3d.html, hash #t=sevilla; vacío = relieve de España): two tabs on one page.
// "Relieve de España": 10 km hexagons, height = mean altitude of the cell (ETOPO1), exaggerated, Canarias in its inset. Data: data/world.json.
// "Sevilla": 150 m hexagons, height = estimated population (not buildings). Data: data/city/sevilla/world.json, loaded only when its tab opens.
// Both files carry the data version of the page (vista3d.js?v=N&d=D -> data/x.json?v=D), the same D the map page uses.
// Guard: aggregates only (cells, districts, regions); no individuals.
// The 3D engine below is a plain canvas 2D painter (no libraries).
const DATA_V = new URL(import.meta.url).searchParams.get('d') || new URL(import.meta.url).searchParams.get('v') || '';
const dataURL = (p) => { const u = new URL(p, import.meta.url); if (DATA_V) u.searchParams.set('v', DATA_V); return u; };
const getJSON = (p) => fetch(dataURL(p)).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const grp = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const dec = (n, d = 1) => Number(n).toFixed(d).replace('.', ',').replace(/\B(?=(\d{3})+(?!\d))/g, '.');

/* ---------- color ---------- */
const hex2 = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const rgbs = (c, k = 1) => `rgb(${(c[0] * k) | 0},${(c[1] * k) | 0},${(c[2] * k) | 0})`;
// rampa: stops = [[valor, '#rrggbb'], ...] ordenados
function ramp(stops) {
  const S = stops.map(([v, h]) => [v, hex2(h)]);
  return (v) => { if (v <= S[0][0]) return S[0][1]; for (let i = 1; i < S.length; i++) if (v <= S[i][0]) return mix(S[i - 1][1], S[i][1], (v - S[i - 1][0]) / (S[i][0] - S[i - 1][0])); return S[S.length - 1][1]; };
}
/* Theme colours: read from CSS variables (vista3d.css, light values = the old literals) and repainted on 'themechange' (shell/shell.js). */
const cssVar = (n, d) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || d;
const TH = {};
function readTheme() {
  Object.assign(TH, { ink: cssVar('--v3-ink', '#16211f'), sub: cssVar('--v3-sub', '#4c5b57'), sub2: cssVar('--v3-sub2', '#6b7773'), panel: cssVar('--v3-panel', 'rgba(255,255,255,.93)'), panelLine: cssVar('--v3-panel-line', 'rgba(22,33,31,.16)'),
    compass: cssVar('--v3-compass', 'rgba(255,255,255,.9)'), compassLine: cssVar('--v3-compass-line', 'rgba(22,33,31,.25)'), dash: cssVar('--v3-dash', '#7d8a86'), border: cssVar('--v3-border', 'rgba(22,33,31,.75)'),
    muted: hex2(cssVar('--v3-foreign', '#d8d6cf')), coast: hex2(cssVar('--v3-coast', '#a9c7d9')), lake: hex2(cssVar('--v3-lake', '#78a8cd')), fade: hex2(cssVar('--v3-fade', '#eceae4')), other: hex2(cssVar('--v3-other', '#c8c8c3')),
    r: [1, 2, 3, 4, 5].map((n, i) => cssVar('--v3-r' + n, ['#e6f2ef', '#b7dcd5', '#7fbfb5', '#3f958a', '#0b4f49'][i])) });
}
readTheme();

/* ---------- malla hexagonal (igual que web/js/hex.js: punta arriba, filas impares desplazadas) ---------- */
function makeGrid(g) {
  const R = g.radius, W = Math.sqrt(3) * R, H = 1.5 * R, cols = g.cols, rows = g.rows;
  const NB = [[[1, 0], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1]], [[1, 0], [1, 1], [0, 1], [-1, 0], [0, -1], [1, -1]]];
  const corners = []; for (let k = 0; k < 6; k++) { const a = ((60 * k - 30) * Math.PI) / 180; corners.push([R * Math.cos(a), R * Math.sin(a)]); }
  const n = cols * rows, X = new Float32Array(n), Y = new Float32Array(n);
  for (let i = 0; i < n; i++) { const r = (i / cols) | 0; X[i] = W * ((i % cols) + 0.5 * (r & 1)); Y[i] = H * r; }
  return { R, W, H, cols, rows, n, corners, X, Y, neighbour(i, d) { const c = i % cols, r = (i / cols) | 0, [dc, dr] = NB[r & 1][d], nc = c + dc, nr = r + dr; return nc < 0 || nr < 0 || nc >= cols || nr >= rows ? -1 : nr * cols + nc; } };
}

/* ---------- motor 3D ----------
   View3D({el, scene:{gw, gh, gz}, draw(ctx, P), pick(mx, my)->id|null, tip(id)->html|null, onPick(id), onCam(cam), yaw, tilt})
   Suelo en unidades de mundo (x a la derecha, y hacia abajo = sur), altura z en las mismas unidades.
   P = {W, H, dpr, S, sT, cT, cs, sn, cx, cy, ox, oy, pt(x,y,z)->[sx,sy] (array reutilizado), dp(x,y)->profundidad, px(u)->px de una distancia en el suelo} */
function View3D(o) {
  const el = o.el, cv = document.createElement('canvas'), tip = document.createElement('div'), hint = document.createElement('div');
  cv.setAttribute('role', 'img'); cv.setAttribute('aria-label', o.label || 'Vista 3D'); tip.className = 'tip'; tip.hidden = true; hint.className = 'v3hint'; hint.textContent = 'Arrastra para girar · rueda para acercar · Mayús + arrastrar para mover';
  el.appendChild(cv); el.appendChild(tip); el.appendChild(hint);
  const cam = { yaw: o.yaw == null ? 0 : o.yaw, tilt: o.tilt == null ? 55 : o.tilt, zoom: 1, px: 0, py: 0 };
  let W = 1, H = 1, dpr = 1, S0 = 1, raf = 0, interacting = false;
  const OUT = [0, 0];
  const P = { cam, interacting: false, pt: null, dp: null, px: null };
  function frame() {
    const yaw = (cam.yaw * Math.PI) / 180, tl = (cam.tilt * Math.PI) / 180;
    P.W = W; P.H = H; P.dpr = dpr; P.S = S0 * cam.zoom; P.sT = Math.sin(tl); P.cT = Math.cos(tl); P.cs = Math.cos(yaw); P.sn = Math.sin(yaw);
    P.cx = o.scene.gw / 2; P.cy = o.scene.gh / 2; P.ox = W / 2 + cam.px; P.oy = H / 2 + cam.py + P.S * P.cT * o.scene.gz * 0.35; P.interacting = interacting;
    P.pt = (x, y, z) => { const dx = x - P.cx, dy = y - P.cy; OUT[0] = P.ox + P.S * (dx * P.cs - dy * P.sn); OUT[1] = P.oy + P.S * P.sT * (dx * P.sn + dy * P.cs) - P.S * P.cT * z; return OUT; };
    P.dp = (x, y) => (x - P.cx) * P.sn + (y - P.cy) * P.cs;
    P.px = (u) => u * P.S;
  }
  function layout() {
    const r = el.getBoundingClientRect(); W = Math.max(1, r.width); H = Math.max(1, r.height); dpr = Math.min(window.devicePixelRatio || 1, 2);
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    const t = (55 * Math.PI) / 180; S0 = 0.86 * Math.min(W / o.scene.gw, H / (o.scene.gh * Math.sin(t) + (o.scene.fz != null ? o.scene.fz : o.scene.gz) * Math.cos(t) * 0.7));
  }
  function render() {
    raf = 0; frame(); const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    o.draw(ctx, P); compass(ctx);
  }
  function compass(ctx) {
    const cx = W - 34, cy = 34, dx = P.sn, dy = -P.cs * P.sT, l = Math.hypot(dx, dy) || 1, ux = dx / l, uy = dy / l;
    ctx.save(); ctx.fillStyle = TH.compass; ctx.strokeStyle = TH.compassLine; ctx.beginPath(); ctx.arc(cx, cy, 22, 0, 6.2832); ctx.fill(); ctx.stroke();
    ctx.strokeStyle = TH.ink; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(cx - ux * 8, cy - uy * 8); ctx.lineTo(cx + ux * 12, cy + uy * 12); ctx.stroke();
    ctx.fillStyle = TH.ink; ctx.beginPath(); ctx.arc(cx + ux * 12, cy + uy * 12, 3, 0, 6.2832); ctx.fill(); ctx.font = '700 11px Geist,"Segoe UI",system-ui,sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('N', cx + ux * 19 - ux * 0, cy + uy * 19); ctx.restore();
  }
  const redraw = () => { if (!raf) raf = requestAnimationFrame(render); };
  const changed = () => { if (o.onCam) o.onCam(cam); redraw(); };
  /* orientacion con animacion */
  let tw = 0;
  function yawTo(deg) {
    let d = ((deg - cam.yaw + 540) % 360) - 180; const from = cam.yaw, t0 = performance.now(); cancelAnimationFrame(tw);
    const step = (t) => { const k = Math.min(1, (t - t0) / 320), e = 1 - Math.pow(1 - k, 3); cam.yaw = from + d * e; changed(); if (k < 1) tw = requestAnimationFrame(step); else cam.yaw = ((deg % 360) + 360) % 360; };
    tw = requestAnimationFrame(step);
  }
  function zoomAt(k, mx, my) { const z = Math.max(0.6, Math.min(14, cam.zoom * k)), r = z / cam.zoom; cam.px = mx - W / 2 - (mx - W / 2 - cam.px) * r; cam.py = my - H / 2 - (my - H / 2 - cam.py) * r; cam.zoom = z; changed(); }
  const loc = (e) => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  let down = null;
  cv.addEventListener('pointerdown', (e) => { down = { x: e.clientX, y: e.clientY, lx: e.clientX, ly: e.clientY, moved: false, shift: e.shiftKey, t: e.pointerType }; try { cv.setPointerCapture(e.pointerId); } catch (_) {} });
  cv.addEventListener('pointermove', (e) => {
    if (down) {
      const dx = e.clientX - down.lx, dy = e.clientY - down.ly; down.lx = e.clientX; down.ly = e.clientY;
      if (Math.hypot(e.clientX - down.x, e.clientY - down.y) > 4) { down.moved = true; interacting = true; cv.classList.add('drag'); tip.hidden = true; }
      if (down.moved) { if (down.shift || e.shiftKey) { cam.px += dx; cam.py += dy; } else { cam.yaw = (cam.yaw - dx * 0.4 + 360) % 360; if (down.t !== 'touch') cam.tilt = Math.max(20, Math.min(85, cam.tilt + dy * 0.3)); } changed(); }
      return;
    }
    if (!o.pick || !o.tip) return; const [mx, my] = loc(e), id = o.pick(mx, my), h = id != null ? o.tip(id) : null;
    if (!h) { tip.hidden = true; return; } const b = el.getBoundingClientRect(); tip.innerHTML = h; tip.hidden = false; tip.style.left = Math.max(0, Math.min(e.clientX - b.left + 14, b.width - 220)) + 'px'; tip.style.top = Math.max(0, Math.min(e.clientY - b.top + 14, b.height - 70)) + 'px';
  });
  const up = (e) => { if (!down) return; const was = down; down = null; cv.classList.remove('drag'); if (interacting) { interacting = false; redraw(); } if (!was.moved && o.onPick) { const [mx, my] = loc(e); o.onPick(o.pick ? o.pick(mx, my) : null); } };
  cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', () => { down = null; interacting = false; cv.classList.remove('drag'); redraw(); });
  cv.addEventListener('mouseleave', () => (tip.hidden = true));
  cv.addEventListener('wheel', (e) => { e.preventDefault(); const [mx, my] = loc(e); zoomAt(Math.exp(-e.deltaY * 0.0015), mx, my); }, { passive: false });
  layout(); redraw();
  new ResizeObserver(() => { layout(); redraw(); }).observe(el);
  addEventListener('themechange', () => { readTheme(); redraw(); }); // the theme button of the sidebar (shell/shell.js)
  return { cam, redraw, yawTo, zoomBy: (k) => zoomAt(k, W / 2, H / 2), setTilt: (t) => { cam.tilt = t; changed(); }, reset: () => { cam.zoom = 1; cam.px = 0; cam.py = 0; cam.tilt = o.tilt == null ? 55 : o.tilt; yawTo(o.yaw == null ? 0 : o.yaw); changed(); }, canvas: cv };
}

/* ---------- capa de prismas hexagonales ----------
   hexLayer(G, {h(i)->z mundo, col(i)->[r,g,b]|null (null = no dibujar), edge(i)->mascara de aristas con borde (opcional), sel()->i|null})
   Devuelve {draw(ctx, P), pick(mx,my)}. Ordena de atras a delante (painter) y dibuja tapa + caras laterales visibles. */
function hexLayer(G, L) {
  const n = G.n, order = new Int32Array(n), depth = new Float32Array(n), sx = new Float32Array(n), sy = new Float32Array(n);
  let drawn = [], rpx = 6, lastP = null;
  const idx = Array.from({ length: n }, (_, i) => i);
  function draw(ctx, P) {
    lastP = P; const { S, sT, cT, cs, sn, ox, oy, cx, cy } = P, R = G.R;
    for (let i = 0; i < n; i++) depth[i] = (G.X[i] - cx) * sn + (G.Y[i] - cy) * cs;
    idx.sort((a, b) => depth[a] - depth[b]);
    const rx = [], ry = []; for (let k = 0; k < 6; k++) { const [x, y] = G.corners[k]; rx.push(S * (x * cs - y * sn)); ry.push(S * sT * (x * sn + y * cs)); }
    const face = [], shade = []; for (let d = 0; d < 6; d++) { const a = (d * Math.PI) / 3 + Math.atan2(sn, cs); face.push(Math.sin(a) > 0.02); shade.push(0.62 - 0.17 * Math.cos(a)); }
    const sel = L.sel ? L.sel() : null; drawn = []; rpx = S * G.W * 0.5 * 0.9; ctx.lineJoin = 'round';
    for (let q = 0; q < n; q++) {
      const i = idx[q], c = L.col(i); if (!c) continue; const h = L.h(i), dx = G.X[i] - cx, dy = G.Y[i] - cy;
      const bx = ox + S * (dx * cs - dy * sn), by = oy + S * sT * (dx * sn + dy * cs), ty = by - S * cT * h;
      sx[i] = bx; sy[i] = ty; drawn.push(i);
      if (h > 0) for (let d = 0; d < 6; d++) {
        if (!face[d]) continue; const j = G.neighbour(i, d), hj = j < 0 || !L.col(j) ? 0 : L.h(j); if (hj >= h) continue;
        const k2 = (d + 1) % 6, zb = S * cT * hj;
        ctx.fillStyle = ctx.strokeStyle = rgbs(c, shade[d]); ctx.beginPath(); ctx.moveTo(bx + rx[d], ty + ry[d]); ctx.lineTo(bx + rx[k2], ty + ry[k2]); ctx.lineTo(bx + rx[k2], by + ry[k2] - zb); ctx.lineTo(bx + rx[d], by + ry[d] - zb); ctx.closePath(); ctx.lineWidth = 0.5; ctx.fill(); ctx.stroke();
      }
      ctx.fillStyle = ctx.strokeStyle = rgbs(c, 1); ctx.beginPath(); for (let k = 0; k < 6; k++) (k ? ctx.lineTo(bx + rx[k], ty + ry[k]) : ctx.moveTo(bx + rx[k], ty + ry[k])); ctx.closePath(); ctx.lineWidth = 0.6; ctx.fill(); ctx.stroke();
      const e = L.edge ? L.edge(i) : 0;
      if (e) { ctx.strokeStyle = TH.border; ctx.lineWidth = Math.max(1, S * 0.12 / (G.R / 0.15 > 5 ? 1 : 1)); for (let d = 0; d < 6; d++) if (e & (1 << d)) { const k2 = (d + 1) % 6; ctx.beginPath(); ctx.moveTo(bx + rx[d], ty + ry[d]); ctx.lineTo(bx + rx[k2], ty + ry[k2]); ctx.stroke(); } }
      if (i === sel) { ctx.strokeStyle = TH.ink; ctx.lineWidth = 2; ctx.beginPath(); for (let k = 0; k < 6; k++) (k ? ctx.lineTo(bx + rx[k], ty + ry[k]) : ctx.moveTo(bx + rx[k], ty + ry[k])); ctx.closePath(); ctx.stroke(); }
    }
  }
  function pick(mx, my) { let best = null; const r2 = rpx * rpx; for (let q = drawn.length - 1; q >= 0; q--) { const i = drawn[q], dx = mx - sx[i], dy = (my - sy[i]) / (lastP ? Math.max(0.5, lastP.sT) : 1); if (dx * dx + dy * dy <= r2 && (!L.pickable || L.pickable(i))) { best = i; break; } } return best; }
  return { draw, pick };
}

/* ---------- leyenda con escala real de la altura y del suelo ----------
   legendBars(ctx, P, {zUnit: altura mundo de 1 unidad real, zLabel, gUnit: distancia mundo, gLabel, ramp: [{c,l}], title, extra}) */
function legendBars(ctx, P, o) {
  const pad = 10, hZ = Math.max(4, P.S * P.cT * o.zUnit), bh_ = Math.min(hZ, 110), rampW = o.ramp ? 150 : 0, hasG = o.gUnit != null, wG = hasG ? Math.max(8, P.S * o.gUnit) : 0;
  ctx.save(); ctx.font = '700 12px Geist,"Segoe UI",system-ui,sans-serif'; const wT = ctx.measureText(o.title).width; ctx.font = '12px Geist,"Segoe UI",system-ui,sans-serif';
  const wZ = ctx.measureText(o.zLabel + (hZ > 110 ? ' (barra recortada)' : '')).width + 24, wGl = hasG ? wG + 8 + ctx.measureText(o.gLabel).width : 0;
  ctx.font = '11px Geist,"Segoe UI",system-ui,sans-serif'; const wE = o.extra ? ctx.measureText(o.extra).width : 0;
  const boxW = Math.min(P.W - 24, Math.max(rampW, wT, wZ, wGl, wE) + 2 * pad), boxH = 28 + (o.ramp ? 36 : 0) + bh_ + 16 + (hasG ? 22 : 0) + (o.extra ? 18 : 0), x = 10, y = P.H - boxH - 10;
  ctx.fillStyle = TH.panel; ctx.strokeStyle = TH.panelLine; ctx.beginPath(); ctx.roundRect(x, y, boxW, boxH, 10); ctx.fill(); ctx.stroke();
  ctx.fillStyle = TH.ink; ctx.font = '700 12px Geist,"Segoe UI",system-ui,sans-serif'; ctx.textBaseline = 'alphabetic'; ctx.fillText(o.title, x + pad, y + 18);
  let yy = y + 26;
  if (o.ramp) { const w = (rampW - 4) / o.ramp.length; o.ramp.forEach((r, i) => { ctx.fillStyle = r.c; ctx.fillRect(x + pad + i * w, yy, w, 12); }); ctx.fillStyle = TH.sub; ctx.font = '11px Geist,"Segoe UI",system-ui,sans-serif'; ctx.textAlign = 'left'; ctx.fillText(o.ramp[0].l, x + pad, yy + 25); ctx.textAlign = 'right'; ctx.fillText(o.ramp[o.ramp.length - 1].l, x + pad + rampW - 4, yy + 25); ctx.textAlign = 'left'; yy += 36; }
  ctx.fillStyle = TH.ink; ctx.fillRect(x + pad, yy + 4, 5, bh_); ctx.fillRect(x + pad - 3, yy + 4, 11, 2); ctx.fillRect(x + pad - 3, yy + 2 + bh_, 11, 2);
  ctx.font = '12px Geist,"Segoe UI",system-ui,sans-serif'; ctx.fillText(o.zLabel + (hZ > 110 ? ' (barra recortada)' : ''), x + pad + 16, yy + 4 + bh_ / 2 + 4);
  yy += bh_ + 14;
  if (hasG) { yy += 6; ctx.fillRect(x + pad, yy, wG, 3); ctx.fillRect(x + pad, yy - 3, 2, 9); ctx.fillRect(x + pad + wG - 2, yy - 3, 2, 9); ctx.fillText(o.gLabel, x + pad + wG + 8, yy + 4); yy += 8; }
  if (o.extra) { ctx.fillStyle = TH.sub2; ctx.font = '11px Geist,"Segoe UI",system-ui,sans-serif'; ctx.fillText(o.extra, x + pad, yy + 12); }
  ctx.restore();
}

/* ---------- controles comunes (orientacion, inclinacion, zoom) ---------- */
function camBar(id, extraHtml) {
  return `<div class="v3bar" id="${id}"><div class="chips" role="group" aria-label="Orientación"><button class="chip" data-yaw="0" aria-pressed="true">Norte</button><button class="chip" data-yaw="90" aria-pressed="false">Este</button><button class="chip" data-yaw="180" aria-pressed="false">Sur</button><button class="chip" data-yaw="270" aria-pressed="false">Oeste</button></div>
<label>Inclinación <input type="range" min="25" max="80" value="55" data-tilt aria-label="Inclinación"></label><button class="xbtn" data-z="1.3" aria-label="Acercar">+</button><button class="xbtn" data-z="0.77" aria-label="Alejar">−</button><button class="xbtn" data-reset>Restablecer</button>${extraHtml || ''}</div>`;
}
function wireBar(id, view) {
  const bar = document.getElementById(id);
  const sync = (c) => { const near = [0, 90, 180, 270].find((a) => Math.abs((((c.yaw - a) % 360) + 540) % 360 - 180) < 0.5); bar.querySelectorAll('[data-yaw]').forEach((b) => b.setAttribute('aria-pressed', near != null && +b.dataset.yaw === near)); bar.querySelector('[data-tilt]').value = c.tilt; };
  bar.addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.yaw != null) view.yawTo(+b.dataset.yaw); if (b.dataset.z) view.zoomBy(+b.dataset.z); if (b.hasAttribute('data-reset')) view.reset(); });
  bar.querySelector('[data-tilt]').addEventListener('input', (e) => view.setTilt(+e.target.value));
  return sync;
}

/* ---------- page ---------- */
const kpi = (l, v, s) => `<li><span class="k-l">${esc(l)}</span><span class="k-v">${v}</span><span class="k-s">${esc(s || '')}</span></li>`;
const bh = (num, title, id, src) => `<div class="bh"><div><p class="eyebrow">${num}</p><h2 id="${id}">${esc(title)}</h2></div><p class="src">${esc(src)}</p></div>`;
const kv = (a) => `<ul class="kv">${a.map(([l, v]) => `<li><span>${esc(l)}</span><b>${v}</b></li>`).join('')}</ul>`;
const attrLi = (list) => list.map((a) => `<li><b>${esc(a.source)}</b> (${esc(a.data)}). ${esc(a.license)}</li>`).join('');
const TABS = [{ id: 'relieve', label: 'Relieve de España', title: 'Relieve de España en 3D', nav: [['vista-r', 'Vista 3D'], ['tabla-r', 'Por comunidad'], ['como-r', 'Cómo se lee'], ['fuentes', 'Fuentes']] },
  { id: 'sevilla', label: 'Sevilla', title: 'Sevilla en 3D', nav: [['vista-s', 'Vista 3D'], ['tabla-s', 'Por distrito'], ['como-s', 'Cómo se lee'], ['fuentes', 'Fuentes']] }];
const PANELS = {}; // id -> {host, foot, built}
let CUR = null;

function buildRelieve(E, host) {
  const G = makeGrid(E.grid), N = G.n, ST = { exa: 40, color: 'alt', sel: null };
  const COVER = {}; E.tables.cover.forEach((c) => (COVER[c.id] = c));
  const MUNI = (i) => { const k = (E.county || [])[i]; return k >= 0 && E.counties[k] ? E.counties[k].name : 'zona sin municipio'; };
  const STATE = (o) => (o >= 0 && E.states[o] ? E.states[o].name : o === -2 ? 'Fuera de España (tierra vecina)' : 'Mar');
  const isLand = (i) => E.water[i] === 0, mine = (i) => isLand(i) && E.owner[i] >= 0;
  const ALT = ramp([[0, '#8fb069'], [300, '#c3cf83'], [700, '#dcc77c'], [1200, '#bf9460'], [2000, '#8e6b52'], [2700, '#f3f1ec']]);
  let nLand = 0, nMine = 0, maxE = -1e9, maxEmax = -1e9;
  for (let i = 0; i < N; i++) { if (isLand(i)) nLand++; if (mine(i)) { nMine++; if (E.elev[i] > maxE) maxE = E.elev[i]; if (E.elev_max[i] > maxEmax) maxEmax = E.elev_max[i]; } }
  const AREA = 1.5 * Math.sqrt(3) * E.grid.radius * E.grid.radius;
  const BYC = E.states.map((s, k) => ({ k, name: s.name, n: 0, sum: 0, max: -1e9 }));
  for (let i = 0; i < N; i++) if (mine(i)) { const b = BYC[E.owner[i]]; b.n++; b.sum += Math.max(0, E.elev[i]); if (E.elev[i] > b.max) b.max = E.elev[i]; }
  BYC.sort((a, b) => b.sum / b.n - a.sum / a.n);
  const maxMean = BYC[0].sum / BYC[0].n;
  const SRC = 'Fuente: NOAA ETOPO1 (dominio público); límites de Eurostat GISCO (© EuroGeographics, uso no comercial); cobertura: ESA WorldCover 2021 (CC BY 4.0).';
  host.innerHTML = `<section class="band"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1>Relieve de España en 3D</h1>
<p class="lede">España como una maqueta de hexágonos: cada uno sube según su altitud media. Gira la vista con el ratón, acércate con la rueda y cambia la exageración. Es la altitud de una malla de 10 km, no un modelo del terreno.</p>
<ul class="kpis">${kpi('Hexágonos de España', grp(nMine), 'de ' + dec(AREA, 0) + ' km² cada uno')
 + kpi('Altitud media de la celda más alta', grp(maxE) + ' m', 'la media más alta entre todas las celdas')
 + kpi('Punto más alto', grp(maxEmax) + ' m', 'el punto más alto dentro de una celda')}</ul></div></section>
<section class="blk" id="vista-r"><div class="wrap">${bh('1 · Vista 3D', 'Cada hexágono es la altitud media de su celda', 'h-v-r', SRC)}
<p class="honest">Malla de 10 km: cada hexágono es la altitud media de su celda, no un monte concreto. La altura está exagerada (se indica en la leyenda de la vista) y Canarias va en su recuadro.</p>
${camBar('bar-r', `<label>Exageración <select id="exa" aria-label="Exageración vertical"><option value="20">× 20</option><option value="40" selected>× 40</option><option value="80">× 80</option></select></label><label>Color <select id="col-r" aria-label="Color"><option value="alt">Por altitud</option><option value="cov">Por cobertura del suelo</option></select></label>`)}
<div class="mapgrid"><div class="v3box" id="v3-r"></div><aside class="card" id="card-r" aria-live="polite"></aside></div>
<p class="note">Agua plana: costa y lagos a nivel 0; el mar abierto no se dibuja. La tierra de Portugal, Francia y Marruecos sale en tono apagado.</p></div></section>
<section class="blk alt" id="tabla-r"><div class="wrap">${bh('2 · Por comunidad', 'Altitud media de los hexágonos', 'h-c', SRC)}
<p class="cap">Media de la altitud de los hexágonos de cada comunidad (el mar y las alturas negativas cuentan como 0).</p>
<div class="tw"><table class="dtab"><thead><tr><th>Comunidad</th><th class="num">Hexágonos</th><th class="num">Altitud media</th><th class="num">Máxima de una celda</th><th class="bar">Altitud media</th></tr></thead><tbody>${BYC.map((b) => `<tr><td>${esc(b.name)}</td><td class="num">${grp(b.n)}</td><td class="num">${grp(b.sum / b.n)} m</td><td class="num">${grp(b.max)} m</td><td class="bar"><div class="track"><i style="width:${Math.max(1, (b.sum / b.n) / maxMean * 100)}%"></i></div></td></tr>`).join('')}</tbody></table></div></div></section>
<section class="blk" id="como-r"><div class="wrap">${bh('3 · Cómo se lee', 'Lo que es y lo que no es', 'h-k-r', SRC)}
<div class="twocol"><div class="fcard"><h3>Qué se dibuja</h3>${kv([['Celdas en total', grp(N)], ['Celdas de tierra', grp(nLand) + ' (' + grp(nMine) + ' de España)'], ['Radio del hexágono', E.grid.radius + ' km'], ['Superficie del hexágono', dec(AREA, 0) + ' km²'], ['Altura', 'altitud media de la celda × exageración']])}</div>
<div class="fcard"><h3>Lo que no hay</h3><p class="cap">Nada de valles, ríos ni pueblos: a 10 km un valle estrecho desaparece dentro de la media. La altura de la maqueta se compara con la de otros hexágonos, no con el terreno real. Fuente de altitud: NOAA ETOPO1 (resolución de 1 minuto de arco, unos 1,8 km).</p></div></div></div></section>`;
  const col = (i) => {
    const w = E.water[i]; if (w === 1) return null; if (w === 2) return TH.coast; if (w === 3) return TH.lake;
    const foreign = E.owner[i] === -2;
    const c = ST.color === 'alt' ? ALT(Math.max(0, E.elev[i])) : (COVER[E.cover[i]] && COVER[E.cover[i]].color ? hex2(COVER[E.cover[i]].color) : TH.other);
    return foreign ? mix(c, TH.muted, 0.6) : c;
  };
  // Morocco hexagons (owner -2) under the Canarias inset stay at ground level (0 m): the inset sits on that strip.
  const insB = E.insets[0], underInset = (i) => E.owner[i] === -2 && G.X[i] >= insB.x0 && G.X[i] <= insB.x1 && G.Y[i] >= insB.y0 && G.Y[i] <= insB.y1;
  const hgt = (i) => (E.water[i] === 0 && !underInset(i) ? (Math.max(0, E.elev[i]) / 1000) * ST.exa : 0);
  const layer = hexLayer(G, { h: hgt, col, sel: () => ST.sel });
  const legendRamp = () => [0, 500, 1000, 1500, 2000, 2500].map((v) => ({ c: rgbs(ALT(v)), l: v === 0 ? '0 m' : v === 2500 ? '2.500 m' : '' }));
  let sync;
  const view = View3D({ el: host.querySelector('#v3-r'), scene: { gw: E.width, gh: E.height, gz: 2.4 * 40 }, label: 'Relieve de España en prismas hexagonales', yaw: 0, tilt: 55,
    onCam: (c) => sync && sync(c),
    draw(ctx, P) {
      const ins = E.insets[0], a = P.pt(ins.x0, ins.y0, 0).slice(), b = P.pt(ins.x1, ins.y0, 0).slice(), c = P.pt(ins.x1, ins.y1, 0).slice(), d = P.pt(ins.x0, ins.y1, 0).slice();
      ctx.save(); ctx.setLineDash([6, 5]); ctx.strokeStyle = TH.dash; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.lineTo(...c); ctx.lineTo(...d); ctx.closePath(); ctx.stroke(); ctx.restore();
      ctx.fillStyle = TH.sub; ctx.font = '600 12px Geist,"Segoe UI",system-ui,sans-serif'; ctx.fillText('Canarias', Math.min(a[0], b[0], c[0], d[0]) + 6, Math.min(a[1], b[1], c[1], d[1]) + 14);
      layer.draw(ctx, P);
      legendBars(ctx, P, { title: ST.color === 'alt' ? 'Altitud media de la celda' : 'Cobertura del suelo (WorldCover)', ramp: ST.color === 'alt' ? legendRamp() : null, zUnit: ST.exa, zLabel: '1.000 m de altitud, exagerada × ' + ST.exa, gUnit: 100, gLabel: '100 km en el suelo' });
    },
    pick: (mx, my) => layer.pick(mx, my),
    tip: (i) => `<b>${esc(STATE(E.owner[i]))}</b><span>${E.water[i] === 0 ? 'altitud media ' + grp(E.elev[i]) + ' m' : E.water[i] === 3 ? 'lago' : 'costa (agua)'}</span>`,
    onPick: (i) => { ST.sel = i; card(); view.redraw(); } });
  sync = wireBar('bar-r', view);
  host.querySelector('#exa').addEventListener('change', (e) => { ST.exa = +e.target.value; view.redraw(); });
  host.querySelector('#col-r').addEventListener('change', (e) => { ST.color = e.target.value; view.redraw(); card(); });
  const TOP = []; { const l = []; for (let i = 0; i < N; i++) if (mine(i)) l.push(i); l.sort((a, b) => E.elev[b] - E.elev[a]); TOP.push(...l.slice(0, 5)); }
  const cardEl = host.querySelector('#card-r');
  function card() {
    const i = ST.sel;
    if (i == null || E.water[i] !== 0) { cardEl.innerHTML = `<div class="name">España en 3D</div><div class="meta">Toca un hexágono para ver sus datos</div><p class="m-sent">Cada prisma es una celda de 10 km. Su altura es la altitud media de la celda por la exageración que elijas. Abajo, los cinco hexágonos más altos de España.</p><h3>Hexágonos más altos de España</h3>${kv(TOP.map((t) => [STATE(E.owner[t]) + ' (' + MUNI(t) + ')', grp(E.elev[t]) + ' m']))}<p class="ciu-note">${esc(SRC)}</p>`; return; }
    const cv = COVER[E.cover[i]];
    cardEl.innerHTML = `<div class="name">${esc(STATE(E.owner[i]))}</div><div class="meta">Hexágono de ${E.grid.radius} km de radio, en ${esc(MUNI(i))}</div><div class="m-lab">Altitud media de la celda</div><div class="m-val">${grp(E.elev[i])} m</div><p class="m-sent">Dentro de esta celda hay alturas de hasta ${grp(E.elev_max[i])} m.</p>${kv([['Altitud máxima interna', grp(E.elev_max[i]) + ' m'], ['Relieve', ((E.tables.relief || []).find((r) => r.id === (E.relief || [])[i]) || { name: '-' }).name], ['Cobertura', cv ? '<span class="swatch" style="background:' + (cv.color || '#ccc') + '"></span>' + esc(cv.name) : '-']])}<button class="xbtn" id="clr-r">Quitar selección</button><p class="ciu-note">${esc(SRC)}</p>`;
  }
  cardEl.addEventListener('click', (e) => { if (e.target.id === 'clr-r') { ST.sel = null; card(); view.redraw(); } });
  card();
  return `<h2>Fuentes y licencias</h2><ul>${attrLi(E.attribution)}</ul><p>Hexágonos, altitudes y límites: elaboración propia sobre esos datos. Población y nombres de comunidades: INE, elaboración propia con datos extraídos del sitio web del INE; el INE no participa ni respalda este mapa.</p>`;
}

function buildSevilla(E, host) {
  const G = makeGrid(E.grid), N = G.n, SC = E.scope, ST = { metric: 'pop', color: 'val', sel: null, dist: null };
  const COVER = {}; E.tables.cover.forEach((c) => (COVER[c.id] = c));
  const inCity = (i) => E.owner[i] >= 0, land = (i) => E.water[i] === 0;
  const DNAME = (o) => (o >= 0 && E.states[o] ? E.states[o].name : o === -2 ? 'Fuera del término municipal' : 'Agua');
  const POP = (i) => E.pop[i] || 0, DEV = (i) => E.developed[i] || 0;
  const RAMP = (v) => ramp([[0, TH.r[0]], [600, TH.r[1]], [1500, TH.r[2]], [2400, TH.r[3]], [3200, TH.r[4]]])(v);
  const RAMP_D = (v) => ramp([[0, TH.r[0]], [25, TH.r[1]], [55, TH.r[2]], [80, TH.r[3]], [100, TH.r[4]]])(v);
  let nPop = 0, sumPop = 0, maxPop = 0;
  const BYD = E.states.map((s, k) => ({ k, name: s.name, n: 0, pop: 0, dev: 0, cells: 0 }));
  for (let i = 0; i < N; i++) { if (E.pop[i] != null) { nPop++; sumPop += E.pop[i]; if (E.pop[i] > maxPop) maxPop = E.pop[i]; } if (inCity(i)) { const b = BYD[E.owner[i]]; b.cells++; if (E.pop[i] != null) { b.n++; b.pop += E.pop[i]; } } }
  BYD.sort((a, b) => b.pop - a.pop); const maxD = BYD[0].pop;
  const EDG = new Uint8Array(N);
  for (let i = 0; i < N; i++) if (inCity(i)) for (let d = 0; d < 6; d++) { const j = G.neighbour(i, d); if (j < 0 || E.owner[j] !== E.owner[i]) EDG[i] |= 1 << d; }
  const SRC = 'Fuente: INE (secciones censales, Atlas de renta y Censo anual, elaboración propia: el INE no participa ni respalda este mapa); ESA WorldCover 2021 (CC BY 4.0); IECA DERA, Hidrografía (CC BY 4.0).';
  const KM = { pop: 0.8, dev: 0.02 };
  host.innerHTML = `<section class="band"><div class="wrap"><a class="back" href="./">Volver a España</a><p class="eyebrow">Informe de España</p><h1>Sevilla en 3D</h1>
<p class="lede">La ciudad como una maqueta: la malla de hexágonos de 150 m sube según la población estimada de cada uno. Se ve de un vistazo dónde se concentra la gente y dónde queda vacío el río, el puerto o el campo.</p>
<ul class="kpis">${kpi('Población estimada', grp(SC.hex_population), 'repartida en ' + grp(nPop) + ' hexágonos con población')
 + kpi('Hexágono más poblado', grp(maxPop) + ' hab.', 'estimación, no un recuento')
 + kpi('Distritos', E.states.length, SC.sections + ' secciones censales')
 + kpi('Hexágono', E.grid.radius * 1000 + ' m', 'de radio, unos ' + dec(1.5 * Math.sqrt(3) * E.grid.radius * E.grid.radius * 100, 1) + ' hectáreas')}</ul></div></section>
<section class="blk" id="vista-s"><div class="wrap">${bh('1 · Vista 3D', 'Cada hexágono de 150 m sube según su población estimada', 'h-v-s', SRC)}
<p class="honest">No son edificios: cada hexágono de 150 m sube según su población estimada. La estimación reparte la población de cada sección censal entre sus hexágonos según el suelo construido (WorldCover).</p>
${camBar('bar-s', `<label>Altura <select id="met" aria-label="Qué mide la altura"><option value="pop">Población estimada</option><option value="dev">% de suelo construido</option></select></label><label>Color <select id="col-s" aria-label="Color"><option value="val">Según la altura</option><option value="cov">Cobertura del suelo</option></select></label>`)}
<div class="mapgrid"><div class="v3box" id="v3-s"></div><aside class="card" id="card-s" aria-live="polite"></aside></div>
<p class="note">Los trazos son los límites de los ${E.states.length} distritos. Los hexágonos azules son agua (río, dársenas, canales). La tierra fuera del término se dibuja plana y en tono apagado.</p></div></section>
<section class="blk alt" id="tabla-s"><div class="wrap">${bh('2 · Por distrito', 'Población estimada por distrito', 'h-d', SRC)}
<p class="cap">Suma de la población estimada de los hexágonos de cada distrito (total ${grp(sumPop)}, la del ${esc(SC.census_year)}). Pulsa una fila para resaltarlo en la vista.</p>
<div class="tw"><table class="dtab" id="dtab"><thead><tr><th>Distrito</th><th class="num">Habitantes estimados</th><th class="num">Hexágonos con población</th><th class="num">Media por hexágono</th><th class="bar">Reparto</th></tr></thead><tbody>${BYD.map((b) => `<tr class="clk" data-d="${b.k}" tabindex="0"><td>${esc(b.name)}</td><td class="num">${grp(b.pop)}</td><td class="num">${grp(b.n)}</td><td class="num">${grp(b.pop / b.n)}</td><td class="bar"><div class="track"><i style="width:${Math.max(1, b.pop / maxD * 100)}%"></i></div></td></tr>`).join('')}</tbody></table></div></div></section>
<section class="blk" id="como-s"><div class="wrap">${bh('3 · Cómo se lee', 'Lo que es y lo que no es', 'h-k-s', SRC)}
<div class="twocol"><div class="fcard"><h3>Qué se dibuja</h3>${kv([['Malla', E.grid.cols + ' × ' + E.grid.rows + ' hexágonos de ' + E.grid.radius * 1000 + ' m'], ['Dentro del término', grp(E.owner.filter((o) => o >= 0).length) + ' hexágonos'], ['Altura (población)', '1.000 hab. = ' + grp(KM.pop * 1000) + ' m en la maqueta'], ['Altura (construido)', '100 % = ' + grp(KM.dev * 100 * 1000) + ' m en la maqueta']])}</div>
<div class="fcard"><h3>Lo que no hay</h3><p class="cap">${esc(SC.note)} No hay edificios ni alturas de construcción: dibujar los edificios reales necesitaría la cartografía del Catastro (INSPIRE), que no se usa aquí. La altitud del suelo tampoco se usa: toda la tierra se dibuja llana.</p></div></div></div></section>`;
  const hgt = (i) => { if (!inCity(i) || !land(i)) return 0; return ST.metric === 'pop' ? (POP(i) / 1000) * KM.pop : DEV(i) * KM.dev; };
  const col = (i) => {
    if (E.water[i] !== 0) return E.water[i] === 3 ? TH.lake : TH.coast;
    const cv = COVER[E.cover[i]], cc = cv && cv.color ? hex2(cv.color) : TH.other;
    if (!inCity(i)) return mix(cc, TH.muted, 0.7);
    let c = ST.color === 'cov' ? cc : ST.metric === 'pop' ? RAMP(POP(i)) : RAMP_D(DEV(i));
    if (ST.dist != null && E.owner[i] !== ST.dist) c = mix(c, TH.fade, 0.7);
    return c;
  };
  const layer = hexLayer(G, { h: hgt, col, edge: (i) => EDG[i], sel: () => ST.sel });
  let sync;
  const view = View3D({ el: host.querySelector('#v3-s'), scene: { gw: E.width, gh: E.height, gz: 1.3 }, label: 'Sevilla en prismas hexagonales de 150 m', yaw: 0, tilt: 55, onCam: (c) => sync && sync(c),
    draw(ctx, P) {
      layer.draw(ctx, P);
      const pop = ST.metric === 'pop';
      const rampL = [0, 600, 1500, 2400, 3200].map((v, k, a) => ({ c: rgbs(pop ? RAMP(v) : RAMP_D(v / 32)), l: k === 0 ? '0' : k === a.length - 1 ? (pop ? '3.200 hab.' : '100 %') : '' }));
      legendBars(ctx, P, { title: pop ? 'Habitantes estimados por hexágono' : '% de suelo construido del hexágono', ramp: ST.color === 'val' ? rampL : null, zUnit: pop ? KM.pop : KM.dev * 50, zLabel: pop ? '1.000 habitantes por hexágono' : '50 % de suelo construido', gUnit: 1, gLabel: '1 km en el suelo', extra: pop ? 'En la maqueta: 1.000 hab. = ' + grp(KM.pop * 1000) + ' m' : 'En la maqueta: 100 % = ' + grp(KM.dev * 100 * 1000) + ' m' });
    },
    pick: (mx, my) => layer.pick(mx, my),
    tip: (i) => E.water[i] !== 0 ? `<b>Agua</b><span>${E.water[i] === 3 ? 'río, dársena o canal' : 'costa'}</span>` : inCity(i) ? `<b>${esc(DNAME(E.owner[i]))}</b><span>${grp(POP(i))} hab. estimados · ${DEV(i)} % construido</span>` : `<b>${esc(DNAME(-2))}</b><span>sin población estimada</span>`,
    onPick: (i) => { ST.sel = i; card(); view.redraw(); } });
  sync = wireBar('bar-s', view);
  const rows = host.querySelectorAll('#dtab tr.clk');
  const setDist = (k) => { ST.dist = ST.dist === k ? null : k; rows.forEach((r) => r.classList.toggle('sel', +r.dataset.d === ST.dist)); card(); view.redraw(); };
  host.querySelector('#met').addEventListener('change', (e) => { ST.metric = e.target.value; view.redraw(); });
  host.querySelector('#col-s').addEventListener('change', (e) => { ST.color = e.target.value; view.redraw(); });
  const pickRow = (e) => { const r = e.target.closest('tr.clk'); if (r) { setDist(+r.dataset.d); host.querySelector('#vista-s').scrollIntoView({ behavior: 'smooth' }); } };
  host.querySelector('#dtab').addEventListener('click', pickRow);
  host.querySelector('#dtab').addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pickRow(e); } });
  const TOP = []; { const l = []; for (let i = 0; i < N; i++) if (E.pop[i] != null) l.push(i); l.sort((a, b) => E.pop[b] - E.pop[a]); TOP.push(...l.slice(0, 5)); }
  const cardEl = host.querySelector('#card-s');
  function card() {
    const i = ST.sel;
    if (ST.dist != null && i == null) { const b = BYD.find((x) => x.k === ST.dist); cardEl.innerHTML = `<div class="name">${esc(b.name)}</div><div class="meta">Distrito de Sevilla</div><div class="m-lab">Población estimada</div><div class="m-val">${grp(b.pop)}</div><p class="m-sent">En ${grp(b.n)} hexágonos con población: ${grp(b.pop / b.n)} de media por hexágono.</p><button class="xbtn" id="clr-s">Quitar resaltado</button><p class="ciu-note">${esc(SRC)}</p>`; return; }
    if (i == null || !inCity(i) || !land(i)) { cardEl.innerHTML = `<div class="name">Sevilla en 3D</div><div class="meta">Toca un hexágono para ver sus datos</div><p class="m-sent">Cada prisma es un hexágono de 150 m. Su altura es la población estimada, no edificios.</p><h3>Hexágonos más poblados</h3>${kv(TOP.map((t) => [DNAME(E.owner[t]) + ' (hexágono ' + t + ')', grp(E.pop[t]) + ' hab.']))}<p class="ciu-note">${esc(SRC)}</p>`; return; }
    const cv = COVER[E.cover[i]];
    cardEl.innerHTML = `<div class="name">${esc(DNAME(E.owner[i]))}</div><div class="meta">Hexágono de 150 m, número ${i}</div><div class="m-lab">Población estimada</div><div class="m-val">${grp(POP(i))}</div><p class="m-sent">Estimación repartida desde la sección censal; no es un recuento por manzana.</p>${kv([['Suelo construido', DEV(i) + ' %'], ['Cobertura', cv ? '<span class="swatch" style="background:' + (cv.color || '#ccc') + '"></span>' + esc(cv.name) : '-']])}<button class="xbtn" id="clr-s">Quitar selección</button><p class="ciu-note">${esc(SRC)}</p>`;
  }
  cardEl.addEventListener('click', (e) => { if (e.target.id === 'clr-s') { ST.sel = null; ST.dist = null; rows.forEach((r) => r.classList.remove('sel')); card(); view.redraw(); } });
  card();
  return `<h2>Fuentes y licencias</h2><ul>${attrLi(E.attribution.filter((a) => /seccion|población|WorldCover|DERA|Hidrograf/i.test(a.data + a.source)))}</ul><p>Estimación de población por hexágono: elaboración propia a partir de esos datos.</p>`;
}

const LOADERS = {
  relieve: async (host) => buildRelieve(await getJSON('../data/world.json'), host),
  sevilla: async (host) => { const c = await getJSON('../data/city/sevilla/world.json'); c.developed = c.pct.developed; return buildSevilla(c, host); },
};
const tabFromHash = () => (new URLSearchParams(location.hash.replace(/^#/, '')).get('t') === 'sevilla' ? 'sevilla' : 'relieve');

function showNav(t) {
  $('tnav').innerHTML = t.nav.map(([id, l]) => `<a href="#${id}" data-go="${id}">${esc(l)}</a>`).join('');
  $('app').querySelectorAll('.chip[data-t]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.t === t.id));
  document.title = t.title + ' | España, municipio a municipio';
}
async function show(id) {
  CUR = id; const t = TABS.find((x) => x.id === id), p = PANELS[id];
  Object.values(PANELS).forEach((q) => (q.host.hidden = q !== p));
  showNav(t);
  if (!p.built) {
    $('fuentes').hidden = true;
    if (!p.loading) p.host.innerHTML = '<p class="wrap loading">Cargando…</p>';
    try { p.loading = p.loading || LOADERS[id](p.host); p.foot = await p.loading; p.built = true; }
    catch (e) { p.loading = null; p.host.innerHTML = `<p class="wrap" role="alert">No se han podido cargar los datos de esta vista (${esc(e.message)}). Recarga la página para reintentarlo.</p>`; return; }
  }
  if (CUR !== id) return;
  $('foot').innerHTML = p.foot; $('fuentes').hidden = false;
}
function init() {
  $('app').innerHTML = `<div class="wrap v3tabs"><div class="chips" role="group" aria-label="Vista">${TABS.map((t) => `<button class="chip" data-t="${t.id}" aria-pressed="false">${esc(t.label)}</button>`).join('')}</div></div>` + TABS.map((t) => `<div id="p-${t.id}" hidden></div>`).join('');
  TABS.forEach((t) => (PANELS[t.id] = { host: $('p-' + t.id), built: false, foot: '' }));
  $('app').querySelector('.v3tabs').addEventListener('click', (e) => {
    const b = e.target.closest('.chip[data-t]'); if (!b || b.dataset.t === CUR) return;
    if (b.dataset.t === 'sevilla') location.hash = 't=sevilla'; else { history.pushState(null, '', location.pathname + location.search); show('relieve'); }
  });
  document.addEventListener('click', (e) => { const a = e.target.closest('a[data-go]'); if (!a) return; e.preventDefault(); const el = a.dataset.go === 'app' ? $('app') : (PANELS[CUR].host.querySelector('#' + a.dataset.go) || $(a.dataset.go)); if (el) el.scrollIntoView({ behavior: 'smooth' }); });
  const onNav = () => { const t = tabFromHash(); if (t !== CUR) show(t); };
  addEventListener('popstate', onNav); addEventListener('hashchange', onNav);
  show(tabFromHash());
}
init();

// Pure logic of the "Flota del Estado" page (no DOM, no network): turns the relay snapshot (/flota) into episodes, loose
// positions, days and totals. Port of the rules of the mock-up builder (see docs/DATA_CONTRACTS.md "flota_mapa.json" for the map).
//
// Rules:
// - Episode = a maximal run of samples of one aircraft (hex) whose consecutive gaps are <= 15 min, cut at the first ground
//   sample after an airborne run (landing) and starting at the last ground sample before one (take-off roll). Parked ground
//   samples (after a landing, or with no airborne neighbour) are not flight.
// - A sample with no neighbour within 15 min is a loose position: a point, never a line, never an episode, never summed.
// - Time = last ts - first ts. Distance = sum of great-circle distances (radius 6371.0088 km).
// - Start: "despegue observado" (first sample on the ground) or "entra en cobertura"; end: "aterrizaje observado" (last on
//   the ground), "en vuelo" (airborne and not older than 15 min at `now`: the flight is still open) or "sale de cobertura".
// - Place: "en tierra en Torrejón (Madrid)" on the ground within 5 km of the airfield, else the Natural Earth country under
//   the point ("sobre Francia", "en tierra en Francia") or "sobre el mar"; outside BBOX: "fuera del mapa" (fuera: true).
// - Days and hours in Europe/Madrid.

export const BBOX = [-20.5, 25.5, 21.5, 47.5]; // lon min, lat min, lon max, lat max of the drawn map
export const K = 20; // px per degree of latitude
export const CX = Math.cos((37 * Math.PI) / 180); // x is scaled by cos 37 degrees
export const W = Math.round((BBOX[2] - BBOX[0]) * K * CX);
export const H = Math.round((BBOX[3] - BBOX[1]) * K);
export const GAP = 15 * 60 * 1000;
export const FIRST_DAY = '2026-12-04'; // first day of the collection: its day is partial
export const MAX_DAYS = 7;

const TYPES = { F900: 'Dassault Falcon 900', A310: 'Airbus A310', A332: 'Airbus A330', A333: 'Airbus A330' };
const TYPE_GROUP = { F900: 'Falcon 900', A310: 'A310', A332: 'A330', A333: 'A330' };
const GROUP_ORDER = ['Falcon 900', 'A310', 'A330'];
const AIRFIELDS = [['Torrejón (Madrid)', 40.4967, -3.4458]];
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const DIAS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']; // index = getUTCDay()

const REGLAS = [
  'Episodio observado: posiciones seguidas de una aeronave con huecos de 15 min como mucho.',
  'Empieza con el despegue si se ve en tierra; si no, cuando entra en la zona vigilada. Igual al final.',
  'Tiempo y distancia: solo de los tramos observados; no son el viaje completo ni un mínimo.',
  'Una posición suelta (sin otra a menos de 15 min) se pinta como punto y no se suma.',
  'Nunca se dice adónde va un avión: solo dónde se vio por última vez.',
];

// Round half to even, like the builder of the mock-up (Python round), so the figures are identical.
function pyRound(x) {
  const f = Math.floor(x);
  const d = x - f;
  if (d < 0.5) return f;
  if (d > 0.5) return f + 1;
  return f % 2 === 0 ? f : f + 1;
}

export function havKm(a, b) {
  const r = 6371.0088;
  const p1 = (a[0] * Math.PI) / 180;
  const p2 = (b[0] * Math.PI) / 180;
  const dp = p2 - p1;
  const dl = ((b[1] - a[1]) * Math.PI) / 180;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(h));
}

const FMT = new Intl.DateTimeFormat('es-ES', {
  timeZone: 'Europe/Madrid', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});

function parts(ms) {
  const o = {};
  for (const p of FMT.formatToParts(new Date(ms))) o[p.type] = p.value;
  return { y: +o.year, mo: +o.month, d: +o.day, h: +o.hour, mi: +o.minute };
}

const p2 = (n) => String(n).padStart(2, '0');
export const hhmm = (ms) => { const p = parts(ms); return `${p2(p.h)}:${p2(p.mi)}`; };
export const isoDay = (ms) => { const p = parts(ms); return `${p.y}-${p2(p.mo)}-${p2(p.d)}`; };

export function dayLabel(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  const wd = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
  return `${DIAS[wd]} ${d} de ${MESES[m - 1]}`;
}

function addDays(iso, n) {
  const [y, m, d] = iso.split('-').map(Number);
  const t = new Date(Date.UTC(y, m - 1, d + n));
  return `${t.getUTCFullYear()}-${p2(t.getUTCMonth() + 1)}-${p2(t.getUTCDate())}`;
}

export function fmtInt(n) {
  return String(Math.abs(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}

export function fmtDur(minutes) {
  const t = pyRound(minutes);
  const h = Math.floor(t / 60);
  const m = t % 60;
  return h ? `${h} h ${p2(m)} min` : `${m} min`;
}

export function coord(la, lo) {
  const ns = la >= 0 ? 'N' : 'S';
  const eo = lo >= 0 ? 'E' : 'O';
  return `${Math.abs(la).toFixed(2).replace('.', ',')}° ${ns}; ${Math.abs(lo).toFixed(2).replace('.', ',')}° ${eo}`;
}

export function outside(la, lo) {
  return !(BBOX[0] <= lo && lo <= BBOX[2] && BBOX[1] <= la && la <= BBOX[3]);
}

// Projection of the map: equirectangular, x scaled by cos 37, y down; one decimal.
export function project(la, lo) {
  return [Math.round((lo - BBOX[0]) * K * CX * 10) / 10, Math.round((BBOX[3] - la) * K * 10) / 10];
}

function inside(x, y, ring) {
  let c = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}

export function place(mapa, la, lo, gnd) {
  if (outside(la, lo)) return 'fuera del mapa';
  if (gnd) {
    for (const [name, a, b] of AIRFIELDS) if (havKm([la, lo], [a, b]) <= 5) return `en tierra en ${name}`;
  }
  for (const c of (mapa && mapa.countries) || []) {
    for (const poly of c.p) {
      if (inside(lo, la, poly[0]) && !poly.slice(1).some((h) => inside(lo, la, h))) return (gnd ? 'en tierra en ' : 'sobre ') + c.n;
    }
  }
  return 'sobre el mar';
}

function toMs(now) {
  if (now instanceof Date) return now.getTime();
  if (typeof now === 'string') return Date.parse(now);
  return now;
}

function totals(eps, lp) {
  const mins = eps.reduce((s, e) => s + e.min, 0);
  const km = eps.reduce((s, e) => s + e.km, 0);
  const hs = new Set([...eps.map((e) => e.h), ...lp.map((p) => p.h)]);
  const ds = new Set([...eps.map((e) => e.dia), ...lp.map((p) => p.dia)]);
  return { aeronaves: hs.size, episodios: eps.length, min: mins, dur: fmtDur(mins), km, kmTxt: `${fmtInt(km)} km`, sueltas: lp.length, dias: ds.size };
}

const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

/**
 * analyse(relay, mapa, now) -> same object as the FLOTA global of the mock-up, except `mapa` and `pts` (episodes keep `ll`).
 * relay: the JSON of GET /flota ({updated, days: {"YYYY-MM-DD": {samples: [{h, r, t, la, lo, alt, gnd, ts, ...}]}}}).
 * mapa:  web/data/flota_mapa.json ({countries: [{n, es, p}]}), used to name the country under a point.
 * now:   epoch ms, Date or ISO string; decides which flights are still open (last sample airborne, <= 15 min old) and "today".
 * Returns {meta, aeronaves, grupos, dias, episodios, sueltas, total}.
 */
export function analyse(relay, mapa, now) {
  const NOW = toMs(now);
  const byHex = new Map();
  const dayKeys = Object.keys(relay.days || {}).sort();
  for (const k of dayKeys) {
    for (const s of relay.days[k].samples || []) {
      if (!byHex.has(s.h)) byHex.set(s.h, []);
      byHex.get(s.h).push(s);
    }
  }
  const episodes = [];
  const loose = [];
  const aircraft = new Map();
  for (const [h, ss] of byHex) {
    ss.sort((a, b) => a.ts - b.ts);
    const reg = (ss.find((s) => s.r) || {}).r || null;
    const typ = ss[0].t;
    aircraft.set(h, { h, r: reg, t: typ, tipo: TYPES[typ] || typ, grupo: TYPE_GROUP[typ] || typ });
    const runs = [];
    let cur = [ss[0]];
    for (let i = 1; i < ss.length; i++) {
      if (ss[i].ts - ss[i - 1].ts <= GAP) cur.push(ss[i]);
      else { runs.push(cur); cur = [ss[i]]; }
    }
    runs.push(cur);
    for (const run of runs) {
      const air = [];
      run.forEach((s, i) => { if (!s.gnd) air.push(i); });
      if (!air.length) continue; // parked only
      let i0 = air[0];
      let i1 = air[air.length - 1];
      if (i0 > 0) i0 -= 1; // the ground sample just before take-off
      if (i1 < run.length - 1) i1 += 1; // the first ground sample after landing
      const seg = run.slice(i0, i1 + 1);
      const last = seg[seg.length - 1];
      const first = seg[0];
      const open = !last.gnd && NOW - last.ts <= GAP;
      if (seg.length === 1 && !open) {
        const s = seg[0];
        const [x, y] = project(s.la, s.lo);
        loose.push({
          h, ts: s.ts, hora: hhmm(s.ts), dia: isoDay(s.ts), la: s.la, lo: s.lo, x, y, alt: s.alt,
          lugar: place(mapa, s.la, s.lo, s.gnd), coord: coord(s.la, s.lo), fuera: outside(s.la, s.lo),
        });
        continue;
      }
      let km = 0;
      for (let i = 1; i < seg.length; i++) km += havKm([seg[i - 1].la, seg[i - 1].lo], [seg[i].la, seg[i].lo]);
      const mins = (last.ts - first.ts) / 60000;
      const kmR = pyRound(km);
      episodes.push({
        h, dia: isoDay(first.ts), desde: hhmm(first.ts), hasta: hhmm(last.ts), ts0: first.ts, ts1: last.ts,
        inicio: first.gnd ? 'despegue observado' : 'entra en cobertura',
        fin: last.gnd ? 'aterrizaje observado' : (open ? 'en vuelo' : 'sale de cobertura'),
        lugar0: place(mapa, first.la, first.lo, first.gnd), lugar1: place(mapa, last.la, last.lo, last.gnd),
        coord0: coord(first.la, first.lo), coord1: coord(last.la, last.lo),
        min: pyRound(mins), dur: fmtDur(mins), km: kmR, kmTxt: `${fmtInt(kmR)} km`,
        altMax: Math.max(...seg.map((s) => s.alt || 0)), muestras: seg.length,
        ll: seg.map((s) => [s.la, s.lo]),
      });
    }
  }
  episodes.sort((a, b) => a.ts0 - b.ts0);
  loose.sort((a, b) => a.ts - b.ts);

  // Days (Madrid dates): today going back to the first day of the relay, at most MAX_DAYS.
  const today = isoDay(NOW);
  const firstKey = dayKeys[0] || today;
  let start = firstKey < today ? firstKey : today;
  const lim = addDays(today, -(MAX_DAYS - 1));
  if (start < lim) start = lim;
  const days = [];
  for (let d = start; d <= today; d = addDays(d, 1)) {
    const eps = episodes.filter((e) => e.dia === d);
    const lp = loose.filter((p) => p.dia === d);
    days.push({
      dia: d, etiqueta: dayLabel(d),
      estado: d === FIRST_DAY ? 'parcial: la recogida empezó por la tarde' : (d === today ? 'en curso' : 'completo'),
      episodios: eps.length,
      aeronaves: [...new Set([...eps.map((e) => e.h), ...lp.map((p) => p.h)])].sort(),
      min: eps.reduce((s, e) => s + e.min, 0), km: eps.reduce((s, e) => s + e.km, 0), sueltas: lp.length,
    });
  }

  const groups = GROUP_ORDER.map((g) => {
    const hs = [...aircraft.values()].filter((a) => a.grupo === g).map((a) => a.h);
    const eps = episodes.filter((e) => hs.includes(e.h));
    const lp = loose.filter((p) => hs.includes(p.h));
    const key = Object.keys(TYPE_GROUP).find((k) => TYPE_GROUP[k] === g);
    return {
      ...totals(eps, lp), grupo: g, modelo: TYPES[key],
      activos: days.filter((dd) => eps.some((e) => e.dia === dd.dia) || lp.some((p) => p.dia === dd.dia)).map((dd) => dd.dia),
    };
  });

  const upd = Date.parse(relay.updated);
  const up = parts(upd);
  return {
    meta: {
      actualizado: `${p2(up.d)}-${p2(up.mo)}-${up.y} ${p2(up.h)}:${p2(up.mi)}`, actualizadoHora: hhmm(upd), actualizadoTs: upd,
      actualizadoTxt: `${dayLabel(isoDay(upd))} a las ${hhmm(upd)}`,
      desde: dayLabel(start), primerDia: start,
      recogida: start === FIRST_DAY ? `Recogida desde el ${dayLabel(FIRST_DAY)}` : null, // only while the relay still reaches the first day
      fuente: 'adsb.lol (ODbL 1.0), datos de la comunidad ADS-B', fuenteUrl: 'https://www.adsb.lol/',
      licenciaUrl: 'https://opendatacommons.org/licenses/odbl/1-0/', mapa: 'Natural Earth (dominio público)',
      huso: 'Hora peninsular (Europe/Madrid)',
      cobertura: 'Dentro de la península, Baleares y su mar, una posición cada 6 min; fuera, como mucho una cada 2 h.',
      reglas: REGLAS,
    },
    aeronaves: [...aircraft.values()].sort((a, b) => cmp(a.grupo, b.grupo) || cmp(a.r || a.h, b.r || b.h)),
    grupos: groups, dias: days, episodios: episodes, sueltas: loose, total: totals(episodes, loose),
  };
}

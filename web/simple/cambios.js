// "Lo que ha cambiado": the strip at the top of the municipality page (simple.js). ES module, no dependencies, pure renderers.
// ctx = { D, IND_BY, COL, SER, MORE, fmt, NF0, NF1, esc }. MORE: simple_more.json ({} while it loads or if it fails). SER: undefined = simple_series.json still loading, null = it failed, object = loaded.
// Every figure comes from simple.json (income series, indicator years, meta) or simple_series.json; nothing is estimated.
// A change is only drawn for a municipality that has a series for that indicator; without one the page says so.

const isNum = (v) => v != null && !Number.isNaN(v);
const MES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];

// Sources of the indicators of the card (those of Servicios y cuentas have their own block). The date of each one is read from simple.json.
const SOURCES = [
  { short: 'INE, Atlas de renta', keys: ['income', 'age_mean', 'elderly', 'household', 'poverty', 'higher_education', 'single_households', 'under18', 'gini', 'pensions_income'] },
  { short: 'INE, Censo anual', keys: ['growth', 'foreign', 'born_abroad', 'density'] },
  { short: 'INE, Censo anual (actividad)', keys: ['census_unemployment'] },
  { short: 'INE, Censo de viviendas', keys: ['non_primary'] },
  { short: 'INE, viviendas turísticas', keys: ['tourist'], when: (s) => (/\(([^)]*\d{4})\)/.exec(s) || [])[1] },
  { short: 'INE, Migraciones', keys: ['immigration', 'interior_balance'], when: (s) => { const m = /media anual (\d{4}-\d{4})/.exec(s); return m && 'media de ' + m[1]; } },
  { short: 'INE, alquiler', keys: ['rent_change'] },
  { short: 'INE, empresas', keys: ['companies'], when: (s) => (/(\d+ de [a-zé]+ de \d{4})/.exec(s) || [])[1] },
  { short: 'SEPE, paro registrado', keys: ['unemployment'], when: (s, ctx) => { const m = /^(\d{4})-(\d{2})$/.exec(String(ctx.D.meta.unemployment_month || '')); return m && MES[+m[2] - 1] + ' de ' + m[1]; } },
  { short: 'Interior, criminalidad', keys: ['crime_rate'] },
  { short: 'Interior, municipales', keys: ['turnout_2023'] },
  { short: 'Transformación Digital, SETELECO (banda ancha)', keys: ['density'], more: 'broadband_more' },
  { short: 'Seguridad Social, afiliados', keys: ['unemployment'], more: 'affiliates_more' },
  { short: 'AEAT, IRPF por municipios', keys: ['income'], more: 'irpf_more', hasRow: (m, row) => !!m.by_code[row[0]] },
  { short: 'ISPA, retribuciones', keys: ['mayor_pay'] },
];
const CHANGE_ORDER = ['income', 'age_mean', 'elderly', 'household', 'density'];
// decimals shown for the change of each indicator
const DEC = { income: 0, density: 0, age_mean: 1, elderly: 1, household: 1 };
const NOTE = { income: 'En euros de cada año, sin quitar la inflación.', density: 'La serie es del Atlas del INE (superficie de Eurostat GISCO). La cifra grande de la ficha es del Censo de 2026.' };

export function sourceDate(src, ctx) {
  if (src.more) { const m = ctx.MORE && ctx.MORE[src.more]; return m ? (m.month ? m.month + ' de ' + m.year : 'ejercicio ' + m.year) : ''; }
  const k = src.keys.find((x) => ctx.IND_BY[x]);
  if (!k) return '';
  const ind = ctx.IND_BY[k];
  return (src.when && src.when(String(ind.source || ''), ctx)) || String(ind.year);
}

// { key: { v: [...], years: [...] } } for the indicators this municipality has a series for (income: simple.json, the rest: simple_series.json)
export function seriesOf(ctx, code) {
  const out = {}, inc = ctx.D.series.munis[code], ok = (a) => Array.isArray(a) && a.filter(isNum).length >= 2;
  if (ok(inc)) out.income = { v: inc, years: ctx.D.series.years };
  const S = ctx.SER;
  if (S && S.munis && S.munis[code]) S.keys.forEach((k, i) => { const a = S.munis[code][i]; if (ok(a) && a.length === S.years.length) out[k] = { v: a, years: S.years }; });
  return out;
}

// first to last year with a value; the change is rounded to the decimals shown so "Sube +0,0" never appears
export function delta(key, s) {
  const a = s.v;
  let i1 = -1; for (let i = a.length - 1; i >= 0; i--) if (isNum(a[i])) { i1 = i; break; }
  const i0 = a.findIndex(isNum);
  if (i1 <= i0) return null;
  const f = 10 ** (DEC[key] || 0), d = Math.round((a[i1] - a[i0]) * f) / f;
  return { y0: s.years[i0], y1: s.years[i1], v0: a[i0], v1: a[i1], d, p: a[i0] ? (a[i1] / a[i0] - 1) * 100 : null, dir: d === 0 ? 0 : d > 0 ? 1 : -1 };
}

export function changeTxt(ctx, key, c) {
  const { NF0, NF1 } = ctx, sg = c.d > 0 ? '+' : c.d < 0 ? '−' : '', ab = Math.abs(c.d);
  const pc = c.p == null ? '' : ` (${sg}${NF1.format(Math.abs(c.p))} %)`;
  if (c.dir === 0) return 'sin cambio';
  if (key === 'income') return `${sg}${NF0.format(ab)} €${pc}`;
  if (key === 'density') return `${sg}${NF0.format(ab)} hab./km²${pc}`;
  if (key === 'age_mean') return `${sg}${NF1.format(ab)} años`;
  if (key === 'elderly') return `${sg}${NF1.format(ab)} puntos`;
  return `${sg}${NF1.format(ab)} personas por hogar`;
}
// the household series has one decimal, as on the card
const vfmt = (ctx, v, k) => (k === 'household' ? ctx.NF1.format(v) + ' personas' : ctx.fmt(v, k));
const DIRW = { 1: ['▲', 'Sube'], '-1': ['▼', 'Baja'], 0: ['=', 'Sin cambio'] };
const arrow = (c) => `<span class="ch-dir ch-d${c.dir}"><span aria-hidden="true">${DIRW[c.dir][0]}</span> <b>${DIRW[c.dir][1]}</b></span>`;

function body(ctx, code, name) {
  const { esc, IND_BY } = ctx, ser = seriesOf(ctx, code);
  const items = CHANGE_ORDER.filter((k) => ser[k]).map((k) => ({ k, c: delta(k, ser[k]) })).filter((x) => x.c);
  const li = items.map(({ k, c }) => `<li><b>${esc(IND_BY[k].label)}</b>: de ${esc(vfmt(ctx, c.v0, k))} en ${c.y0} a ${esc(vfmt(ctx, c.v1, k))} en ${c.y1}. ${arrow(c)}${c.dir ? ' ' + esc(changeTxt(ctx, k, c)) : ''}${NOTE[k] ? `<span class="ch-n">${esc(NOTE[k])}</span>` : ''}</li>`).join('');
  const waiting = ctx.SER === undefined; // the other four series are still on their way
  const wait = waiting ? '<li class="ch-wait">Cargando la edad media, los mayores de 65, el tamaño del hogar y la densidad…</li>' : '';
  let foot = '';
  if (!waiting) {
    if (ctx.SER === null) foot = '<p class="ch-n">No se han podido cargar las series de edad, mayores de 65, hogar y densidad. Recarga la página para verlas.</p>';
    else if (items.length === 0) foot = `<p class="ch-n">${esc(name)} no tiene serie por año: no hay con qué comparar. Las cifras de abajo llevan solo su fecha.</p>`;
    else if (items.length < 3) foot = `<p class="ch-n">Solo ${items.length === 1 ? 'un indicador tiene' : items.length + ' indicadores tienen'} serie por año en ${esc(name)}. El resto de cifras llevan solo su fecha.</p>`;
  }
  const list = li || wait ? `<ul class="ch-list">${li}${wait}</ul>` : '';
  return list + foot;
}

function datesHTML(ctx, row) {
  const { esc, COL, IND_BY } = ctx;
  const have = SOURCES.filter((s) => (!s.more || (sourceDate(s, ctx) && (!s.hasRow || s.hasRow(ctx.MORE[s.more], row)))) && s.keys.some((k) => IND_BY[k] && isNum(row[COL[k]])));
  return have.map((s) => `<li><span>${esc(s.short)}</span><b>${esc(sourceDate(s, ctx))}</b></li>`).join('');
}

// the inside of the strip; simple.js calls it again when simple_series.json arrives (innerHTML of #changes)
export function changesInner(ctx, code, row, name) {
  const { esc } = ctx, y = ctx.D.series.years;
  return `<h2 class="h2" id="ch-h">Lo que ha cambiado</h2>
    <p class="note">Cambio entre el primer y el último año con serie de cada indicador (${y[0]} a ${y[y.length - 1]}). No son predicciones.</p>
    ${body(ctx, code, name)}
    <h3 class="ch-sub">Fecha de los datos más recientes de cada fuente (las de Servicios y cuentas van en su bloque)</h3>
    <ul class="ch-dates">${datesHTML(ctx, row)}</ul>
    <p class="src">Series: INE, Atlas de distribución de renta de los hogares, ${y[0]} a ${y[y.length - 1]} (ficheros simple.json y simple_series.json). Las fechas vienen de los metadatos de cada indicador.</p>`;
}

export function changesHTML(ctx, code, row, name) {
  return `<section class="ch-strip" id="changes-strip" aria-labelledby="ch-h"${ctx.SER === undefined ? ' aria-busy="true"' : ''}>${changesInner(ctx, code, row, name)}</section>`;
}

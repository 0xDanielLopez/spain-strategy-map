// Municipality search shared by comparar and tarjeta: accent-insensitive, ranks exact / prefix-or-word / contains, then larger population first.
// Same ranking as the front-page search in simple.js. ES module, no dependencies. rows: [code, name, province, ccaa, population, ...].
export const norm = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const ART_RE = /^(?:a|o|os|as|el|la|los|las|l'|les|es|sa)(?: |(?<=l')(?=.))/;
export function buildSearchIndex(rows) {
  return rows.map((r, i) => {
    const mt = /^(.*) \((.+)\)$/.exec(r[1]);
    return { i, n: norm(r[1]), alt: mt ? norm(mt[2] + ' ' + mt[1]) : '' };
  });
}
export function searchRank(e, nq) {
  if (e.n === nq) return 0;
  for (const part of e.n.split(' / ')) { if (part === nq || part.replace(ART_RE, '') === nq) return 0; }
  if (e.alt && e.alt === nq) return 0;
  if (e.alt && e.alt.startsWith(nq)) return 1;
  if (e.n.startsWith(nq) || e.n.includes(' ' + nq) || e.n.includes('-' + nq) || e.n.includes('/' + nq)) return 1;
  return e.n.includes(nq) || (e.alt && e.alt.includes(nq)) ? 2 : 9;
}
// Row indexes of the best matches (max 8).
export function search(rows, index, q) {
  const nq = norm(q.trim()); if (!nq) return [];
  const out = [];
  for (const e of index) { const rank = searchRank(e, nq); if (rank < 9) out.push([rank, -(rows[e.i][4] || 0), e.i]); }
  out.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  return out.slice(0, 8).map((x) => x[2]);
}
// Best row's code for what was typed, or undefined.
export function bestMatch(rows, index, q) { const r = search(rows, index, q)[0]; return r == null ? undefined : rows[r][0]; }

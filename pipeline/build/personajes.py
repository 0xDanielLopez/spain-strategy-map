"""personajes.json: famous people born in each municipality (Wikidata, CC0), top 10 per municipality, top 15 per province and
autonomous community, top 50 of Spain.

Fame = number of WIKIPEDIA articles of the person (sitelinks to Wikipedia editions only, not Commons or Wikisource), counted
by the source `wikidata_personajes`. The owner's rule is applied again here (`wp.keep_person`, constants of the source, never the
values the interim carries): deceased people with 2 or more Wikipedias, living people only with 30 or more (never under 18).
Years come from dates with at least year precision only. A person born in several municipalities (several places of birth) is
listed in each of them; in a province or community list and in the Spanish one it appears once. Municipality codes are checked
against `simple.json`: a person born in a code it does not know is dropped (counted in `meta.counts.unknown_code`).

Row of `munis` (occupation = the Spanish Wikidata description, else the P106 label): [qid, name, birth_year, death_year | null, occupation | null, sitelinks, eswiki_title | null]. The Spanish
Wikipedia URL is `https://es.wikipedia.org/wiki/` + eswiki_title (already with underscores, not percent-encoded). Rows of
`provinces`, `ccaa` and `national` are the same 7 fields plus the INE code of the municipality (an 8th, 5-digit string).

Format: see docs/DATA_CONTRACTS.md "personajes.json".
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from ..check import privacy_violations
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ..sources import wikidata_personajes as wp

REQUIRES = ["wikidata_personajes", "simple.json"]
PRODUCES = ["personajes.json"]

PER_MUNI, PER_PROVINCE, PER_CCAA, NATIONAL = 10, 15, 15, 50
MIN_MUNIS = 3000
MAX_BYTES = 2_000_000
ROW_FIELDS = ["qid", "name", "birth_year", "death_year", "occupation", "sitelinks", "eswiki_title"]
NOTE = "Personas con artículo en Wikipedia nacidas en el municipio según Wikidata; los vivos solo si tienen artículo en 30 Wikipedias o más"
FAME = "Fama = número de Wikipedias (ediciones por idioma) en las que la persona tiene artículo; no se cuentan Commons ni otros proyectos."
THRESHOLDS = {"deceased_min_wikipedias": wp.MIN_WIKIPEDIAS_DEAD, "living_min_wikipedias": wp.MIN_WIKIPEDIAS_LIVING, "living_min_age": wp.ADULT_AGE}


def _rank(p: dict):
    return (-p["sl"], int(p["qid"][1:]))


def privacy_scan(doc: dict) -> list[str]:
    """`privacy_violations` without the QID column: a QID with 8 digits (Q12345678) looks like the NIF of an entity."""
    def strip(rows):
        return [r[1:] for r in rows]
    stripped = {"meta": doc.get("meta"), "munis": {k: strip(v) for k, v in (doc.get("munis") or {}).items()},
                "provinces": {k: strip(v) for k, v in (doc.get("provinces") or {}).items()},
                "ccaa": {k: strip(v) for k, v in (doc.get("ccaa") or {}).items()}, "national": strip(doc.get("national") or [])}
    return privacy_violations(stripped)


def row(p: dict) -> list:
    return [p["qid"], p["name"], p["born"], p["died"], p["occupation"], p["sl"], p["es"]]


def top(entries: list[tuple[dict, str]], n: int) -> list[list]:
    """The `n` best rows (8 fields: the 7 + the INE code), one per person. `entries` = (person, INE code of the place of birth in
    this scope); of a person with several places in the scope, the best `via` and then the lowest code."""
    out, seen = [], set()
    for p, muni in sorted(entries, key=lambda e: (_rank(e[0]), wp.VIA_RANK[e[0]["places"].get(e[1])], e[1])):
        if p["qid"] in seen:
            continue
        seen.add(p["qid"])
        out.append(row(p) + [muni])
        if len(out) == n:
            break
    return out


def build_doc(interim: dict, muni_rows: list[list], query_date: str | None = None, this_year: int | None = None) -> dict:
    """personajes.json from the source interim and the `munis.rows` of simple.json ([code, name, province, ccaa, ...])."""
    this_year = this_year or date.today().year
    prov_of = {r[0]: r[2] for r in muni_rows}
    ccaa_of = {r[0]: r[3] for r in muni_rows}
    people, unknown, rule_dropped = [], 0, 0
    for p in interim["people"]:
        p = dict(p, places={m: v for m, v in (p.get("places") or {p["muni"]: p["via"]}).items() if m in prov_of})
        if not p["places"]:
            unknown += 1
            continue
        p["muni"], p["via"] = min(p["places"].items(), key=lambda kv: (wp.VIA_RANK[kv[1]], kv[0]))
        if not wp.keep_person(p, this_year):
            rule_dropped += 1  # the rules of the source, again: they are the owner's, not the interim's
            continue
        people.append(p)
    by_muni: dict[str, list[tuple[dict, str]]] = {}
    by_prov: dict[str, list[tuple[dict, str]]] = {}
    by_ccaa: dict[str, list[tuple[dict, str]]] = {}
    every: list[tuple[dict, str]] = []
    for p in people:
        for m in p["places"]:
            by_muni.setdefault(m, []).append((p, m))
            by_prov.setdefault(prov_of[m], []).append((p, m))
            by_ccaa.setdefault(ccaa_of[m], []).append((p, m))
            every.append((p, m))
    munis = {c: [row(p) for p, _ in sorted(es, key=lambda e: _rank(e[0]))[:PER_MUNI]] for c, es in sorted(by_muni.items())}
    return {
        "meta": {
            "source": "Wikidata",
            "license": "CC0 1.0",
            "url": "https://www.wikidata.org/",
            "query_date": query_date or interim["query_date"],
            "thresholds": dict(THRESHOLDS),
            "counts": {
                "people": len(people), "municipalities": len(by_muni),
                "living": sum(1 for p in people if not p["dead"] and p["died"] is None),
                "via_p131": sum(1 for p in people if p["via"] in ("p131", "p131_2")),
                "via_p131_two_levels": sum(1 for p in people if p["via"] == "p131_2"),
                "via_entity_code": sum(1 for p in people if p["via"] == "entity"),
                "several_places": sum(1 for p in people if len(p["places"]) > 1),
                "listed_in_municipalities": sum(len(v) for v in munis.values()),
                "unknown_code": unknown, "dropped_by_rules": rule_dropped,
                "provinces": len(by_prov), "ccaa": len(by_ccaa),
            },
            "note": NOTE,
            "fame": FAME,
            "fields": ROW_FIELDS,
            "aggregate_fields": ROW_FIELDS + ["ine"],
            "eswiki_base": wp.ES_WIKI,
            "via_p131": "Quienes nacieron en un lugar sin código INE (parroquia, barrio, edificio) se asignan al municipio del que ese "
                        "lugar es parte (propiedad «ubicado en» de Wikidata, hasta dos niveles); quienes nacieron en una entidad de "
                        "población (código INE de 11 cifras) se asignan al municipio de sus 5 primeras cifras. Quien tiene varios "
                        "lugares de nacimiento figura en cada municipio.",
        },
        "munis": munis,
        "provinces": {k: top(v, PER_PROVINCE) for k, v in sorted(by_prov.items())},
        "ccaa": {k: top(v, PER_CCAA) for k, v in sorted(by_ccaa.items())},
        "national": top(every, NATIONAL),
    }


def build() -> None:
    interim = load_interim("wikidata_personajes")
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    doc = build_doc(interim, simple["munis"]["rows"])
    bad = privacy_scan(doc)
    if bad:
        raise AssertionError(f"personajes.json: possible personal data, not written: {bad[:5]}")
    write_web("personajes.json", doc)
    c = doc["meta"]["counts"]
    print(f"    personajes: {c['people']} people in {c['municipalities']} municipalities, {c['living']} living, {c['via_p131']} via P131")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "personajes.json"
    if not path.exists():
        return [("NOTE", "personajes.json not built")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    simple_path = Path(web_dir) / "simple.json"
    simple = json.loads(simple_path.read_text(encoding="utf-8")) if simple_path.exists() else None
    return check_doc(doc, path.stat().st_size, simple, date.today().year)


def check_doc(doc: dict, size: int, simple: dict | None = None, this_year: int | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str, level: str = "FAIL"):
        out.append(("PASS" if ok else level, msg))

    this_year = this_year or date.today().year
    meta = doc.get("meta") or {}
    munis = doc.get("munis") or {}
    living_min, dead_min = wp.MIN_WIKIPEDIAS_LIVING, wp.MIN_WIKIPEDIAS_DEAD  # the owner's rule, never the file's own meta
    line(meta.get("thresholds") == THRESHOLDS, f"meta.thresholds are the owner's ({living_min} Wikipedias for the living, {dead_min} for the deceased, {wp.ADULT_AGE} years)")
    line(len(munis) >= MIN_MUNIS, f"{len(munis)} municipalities with at least one person (>= {MIN_MUNIS})")
    line(size <= MAX_BYTES, f"personajes.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    line(meta.get("note") == NOTE and meta.get("license") == "CC0 1.0" and meta.get("source") == "Wikidata", "meta cites Wikidata, CC0 1.0 and the note")
    lists = [(f"munis/{c}", rows, 7) for c, rows in munis.items()]
    lists += [(f"provinces/{c}", rows, 8) for c, rows in (doc.get("provinces") or {}).items()]
    lists += [(f"ccaa/{c}", rows, 8) for c, rows in (doc.get("ccaa") or {}).items()]
    lists.append(("national", doc.get("national") or [], 8))
    shape_bad, living_bad, minor_bad, dead_bad, order_bad, years_bad = [], [], [], [], [], []
    for where, rows, width in lists:
        sl_prev = None
        for r in rows:
            ok = (isinstance(r, list) and len(r) == width and isinstance(r[0], str) and re.fullmatch(r"Q\d+", r[0])
                  and isinstance(r[1], str) and r[1] and (r[2] is None or isinstance(r[2], int)) and (r[3] is None or isinstance(r[3], int))
                  and (r[4] is None or isinstance(r[4], str)) and isinstance(r[5], int) and (r[6] is None or isinstance(r[6], str))
                  and (width == 7 or (isinstance(r[7], str) and re.fullmatch(r"\d{5}", r[7]))))
            if not ok:
                shape_bad.append(where)
                continue
            looks_living = r[3] is None and not (r[2] is not None and this_year - r[2] > wp.MAX_AGE)
            if looks_living and r[5] < living_min:
                living_bad.append((where, r[0]))
            if looks_living and (r[2] is None or this_year - r[2] < wp.ADULT_AGE):
                minor_bad.append((where, r[0]))
            if not looks_living and r[5] < dead_min:
                dead_bad.append((where, r[0]))
            if r[2] is not None and r[3] is not None and (r[3] < r[2] or r[3] - r[2] > wp.MAX_AGE):
                years_bad.append((where, r[0]))
            if sl_prev is not None and r[5] > sl_prev:
                order_bad.append(where)
            sl_prev = r[5]
    line(not shape_bad, "every row has exactly the allowed fields (7, +INE code in the province, community and national lists)" + (f" (bad: {shape_bad[:3]})" if shape_bad else ""))
    line(not living_bad, f"no living person (no death year) under {living_min} Wikipedias" + (f" (e.g. {living_bad[:3]})" if living_bad else ""))
    line(not minor_bad, f"no living person under {wp.ADULT_AGE} or without a birth year" + (f" (e.g. {minor_bad[:3]})" if minor_bad else ""))
    line(not dead_bad, f"no deceased person under {dead_min} Wikipedias" + (f" (e.g. {dead_bad[:3]})" if dead_bad else ""))
    line(not years_bad, f"no death year before the birth year, no life longer than {wp.MAX_AGE} years" + (f" (e.g. {years_bad[:3]})" if years_bad else ""))
    line(not order_bad, "every list is sorted by Wikipedias, highest first" + (f" (e.g. {order_bad[:3]})" if order_bad else ""))
    line(all(len(v) <= PER_MUNI for v in munis.values()) and all(len(v) <= PER_PROVINCE for v in (doc.get("provinces") or {}).values())
         and all(len(v) <= PER_CCAA for v in (doc.get("ccaa") or {}).values()) and len(doc.get("national") or []) <= NATIONAL,
         f"list sizes within {PER_MUNI} / {PER_PROVINCE} / {PER_CCAA} / {NATIONAL}")
    if simple is not None:
        known = {r[0] for r in simple["munis"]["rows"]}
        unknown = sorted(set(munis) - known)
        line(not unknown, "every municipality code is in simple.json" + (f" (unknown: {unknown[:3]})" if unknown else ""))
        provs = {r[2] for r in simple["munis"]["rows"]}
        ccaas = {r[3] for r in simple["munis"]["rows"]}
        line(set(doc.get("provinces") or {}) <= provs and set(doc.get("ccaa") or {}) <= ccaas, "province and community codes are those of simple.json")
    line(not privacy_scan(doc), "privacy_violations: clean (QID column left out)")
    c = meta.get("counts") or {}
    out.append(("NOTE", f"{c.get('people')} people, {c.get('living')} living, {c.get('via_p131')} through P131, {c.get('municipalities')} municipalities"))
    return out

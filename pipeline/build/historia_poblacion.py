"""historia_poblacion.json: population of every present-day municipality at the 12 censuses 1900-2011 (mapSpainHist, Vall-Prat 2026).

Decision D4, option A: the figures are assigned to TODAY's municipalities (the 8,132 of `gisco_lau`), so the map of the front page can
be reused. Reads the interim of pipeline/sources/mapspainhist_censos.py (figures per code and census, plus the crosswalk from the
historical codes that are not current to a current code) and adds up:
  figure of a present-day municipality = its own figure (same INE code) + the figures of the historical municipalities that merged
  into it. `sumados` says how many historical municipalities were added in each census.
A present-day municipality that did not exist in a census is `null` (never 0, never a guessed split); `parte_de` names, when the
polygons of the source allow it, the present-day municipality whose figure included it (only when that municipality has a figure).
A historical municipality that was divided among several present-day ones, or that has no usable polygon, is UNMATCHED: its population
is counted per census in meta.unmatched and is in no municipality.

Format: docs/DATA_CONTRACTS.md "historia_poblacion.json". Build: uv run python -m pipeline build historia_poblacion
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources.mapspainhist_censos import CENSUS_YEARS, DOI, FILES, MIN_SHARE, MIN_SHARE_AUTHOR, RECORD_URL, VERSION

REQUIRES = ["mapspainhist_censos", "gisco_lau"]
PRODUCES = ["historia_poblacion.json"]

MAX_BYTES = 1_500_000
MIN_COVERAGE = 0.97  # share of the present-day municipalities with a figure in every census (measured: 0.978 in 1900, 0.998 in 2011)
MAX_UNMATCHED_SHARE = 0.001  # of the census total (measured: under 0.05 % in every census)
MIN_TOWN_HALLS = 8000

ATTRIBUTION = (
    "Población por censo: Vall Prat, P. (2026), Historical municipal boundaries of Spain, 1900-2001, Zenodo, "
    f"doi {DOI} ({VERSION}), CC BY 4.0, a partir de los censos del Instituto Nacional de Estadística (INE) y de las líneas límite "
    "municipales del Instituto Geográfico Nacional (IGN; SIANE, CC BY 4.0, ign.es). "
    "Cambios de este proyecto: las cifras de los municipios históricos que se fusionaron se suman al municipio actual que los absorbió "
    "(emparejado con los polígonos del mismo autor y los límites actuales de GISCO), los municipios creados después salen sin cifra "
    "y la tabla se ha reducido a los 12 censos de 1900 a 2011."
)
NOTE = (
    "Habitantes de cada municipio actual en los censos de 1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991, 2001 y 2011 "
    "(población de derecho cuando el censo la da, y de hecho si no). Cada cifra suma al municipio actual los municipios históricos que se "
    "fusionaron con él (cuántos, en `sumados`). Un municipio que aún no existía sale vacío (null), nunca 0, y `parte_de` dice de qué "
    "municipio actual formaba parte cuando los polígonos lo permiten. Los municipios históricos que se repartieron entre varios "
    "actuales o que no tienen polígono no se asignan: su población está en meta.unmatched. Los polígonos históricos son aproximados "
    "y solo sirven para emparejar, no para áreas ni distancias. El censo de 1940 es de posguerra."
)
CROSSWALK = (
    "El código INE de cada fila del fichero es el de su municipio histórico. Si es un código actual, la cifra va a ese municipio. Si no, "
    "el fichero no trae tabla de sucesores: se toman puntos dentro de su polígono en la última capa en que existe y se mira en qué "
    "polígono de la capa de 2001 caen (mismo autor, mismas líneas); si ese código tampoco es actual, se repite con los polígonos "
    f"actuales de GISCO. Solo se asigna si al menos el {round(MIN_SHARE_AUTHOR * 100)} % de los puntos cae en el mismo municipio dentro de las líneas del autor "
    f"y el {round(MIN_SHARE * 100)} % frente a GISCO (un municipio que se reparte entre varios queda sin asignar)."
)


def assemble(interim: dict, current: list[str]) -> dict:
    """The output document from the interim `interim` and the sorted list of present-day codes `current`."""
    years = interim["years"]
    if years != CENSUS_YEARS:
        raise ValueError(f"historia_poblacion: years are {years}, expected {CENSUS_YEARS}")
    known = set(current)
    to = interim["to"]
    series = {c: [None] * len(years) for c in current}
    merged = {c: [0] * len(years) for c in current}
    source_total, unmatched_pop, unmatched_n = [], [], []
    unmatched_codes: set[str] = set()
    for i, y in enumerate(years):
        tot = un = n_un = 0
        for code, v in interim["pop"][str(y)].items():
            tot += v
            if code in known:
                target = code
            else:
                target = (to.get(code) or {}).get("to")
                if target is not None and target not in known:
                    raise ValueError(f"historia_poblacion: {code} maps to {target}, which is not a current code")
            if target is None:
                un += v
                n_un += 1
                unmatched_codes.add(code)
                continue
            series[target][i] = (series[target][i] or 0) + v
            if target != code:
                merged[target][i] += 1
        source_total.append(tot)
        unmatched_pop.append(un)
        unmatched_n.append(n_un)
    assigned = [sum(s[i] for s in series.values() if s[i] is not None) for i in range(len(years))]
    for i, y in enumerate(years):
        if assigned[i] + unmatched_pop[i] != source_total[i]:
            raise ValueError(f"historia_poblacion: {y}: assigned {assigned[i]} + unmatched {unmatched_pop[i]} != source {source_total[i]}")
    parte_de: dict[str, dict[str, str]] = {}
    for code, d in interim["parents"].items():
        if code not in known:
            continue
        for ys, parent in d.items():
            i = years.index(int(ys))
            if series[code][i] is None and parent in known and series[parent][i] is not None:
                parte_de.setdefault(code, {})[ys] = parent
    sumados = {c: m for c, m in merged.items() if any(m)}
    return {
        "series": series, "sumados": sumados, "parte_de": parte_de, "source_total": source_total, "assigned_total": assigned,
        "unmatched_pop": unmatched_pop, "unmatched_n": unmatched_n, "unmatched_codes": sorted(unmatched_codes),
    }


def build_doc(interim: dict, current: list[str]) -> dict:
    a = assemble(interim, current)
    info = BY_ID["mapspainhist_censos"].info
    years = interim["years"]
    n = len(current)
    coverage = [sum(s[i] is not None for s in a["series"].values()) for i in range(len(years))]
    return {
        "meta": {
            "source": "mapSpainHist (Vall-Prat 2026): población por censo",
            "attribution": ATTRIBUTION,
            "license": info.license,
            "url": info.homepage,
            "doi": DOI,
            "version": VERSION,
            "md5": {name: md5 for name, (_u, md5) in FILES.items()},
            "layer_url": RECORD_URL,
            "unit": "habitantes",
            "note": NOTE,
            "crosswalk": CROSSWALK,
            "min_share": MIN_SHARE, "min_share_author": MIN_SHARE_AUTHOR,
            "counts": {"municipios": n, "censos": len(years), "con_dato": coverage, "con_sumados": [sum(1 for m in a["sumados"].values() if m[i]) for i in range(len(years))],
                       "con_parte_de": len(a["parte_de"])},
            "totales": {"fuente": a["source_total"], "asignado": a["assigned_total"]},
            "unmatched": {"n": a["unmatched_n"], "pop": a["unmatched_pop"],
                          "share": [round(p / t, 6) for p, t in zip(a["unmatched_pop"], a["source_total"])], "codes": a["unmatched_codes"]},
        },
        "years": years,
        "municipios": a["series"],
        "sumados": a["sumados"],
        "parte_de": a["parte_de"],
    }


def build() -> None:
    interim = load_interim("mapspainhist_censos")
    current = sorted(m["code"] for m in load_interim("gisco_lau")["municipalities"])
    doc = build_doc(interim, current)
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"historia_poblacion.json: possible personal data, not written: {bad[:5]}")
    write_web("historia_poblacion.json", doc)
    m = doc["meta"]
    print(f"    historia_poblacion: {m['counts']['municipios']} municipalities, {len(doc['years'])} censuses, "
          f"unmatched {max(m['unmatched']['share']) * 100:.3f} % at most, {len(doc['parte_de'])} with parent notes")


def check(web_dir, today=None) -> list[tuple[str, str]]:
    path = Path(web_dir) / "historia_poblacion.json"
    if not path.exists():
        return [("NOTE", "historia_poblacion.json no construido (opcional)")]
    size = path.stat().st_size
    d = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    years = d.get("years")
    if years != CENSUS_YEARS:
        return [("FAIL", f"historia_poblacion.json: years must be exactly the 12 censuses {CENSUS_YEARS}, got {years}")]
    out.append(("PASS", "historia_poblacion.json: the 12 censuses 1900-2011"))
    towns = d.get("municipios") or {}
    bad_len = [c for c, s in towns.items() if not isinstance(s, list) or len(s) != len(years)]
    out.append(("FAIL", f"historia_poblacion.json: series with the wrong length: {bad_len[:3]}") if bad_len else ("PASS", f"historia_poblacion.json: {len(towns)} series, one value per census"))
    wrong = [c for c, s in towns.items() for v in s if v is not None and not (isinstance(v, int) and not isinstance(v, bool) and v >= 0)]
    out.append(("FAIL", f"historia_poblacion.json: values that are not whole numbers of 0 or more: {wrong[:3]}") if wrong else ("PASS", "historia_poblacion.json: every value is null or a whole number of 0 or more"))
    out.append(("PASS" if len(towns) >= MIN_TOWN_HALLS else "FAIL", f"historia_poblacion.json: {len(towns)} municipalities (at least {MIN_TOWN_HALLS})"))
    badc = [c for c in towns if not (len(c) == 5 and c.isdigit())]
    counties = Path(web_dir) / "counties.json"
    if counties.exists():
        known = {r[0] for r in json.loads(counties.read_text(encoding="utf-8")).get("rows", [])}
        badc += [c for c in towns if c not in known]
    out.append(("FAIL", f"historia_poblacion.json: codes that are not known INE codes: {sorted(set(badc))[:5]}") if badc else ("PASS", "historia_poblacion.json: every code is a known INE code"))
    for i, y in enumerate(years):
        have = sum(1 for s in towns.values() if i < len(s) and s[i] is not None)
        share = have / len(towns) if towns else 0
        out.append(("PASS" if share >= MIN_COVERAGE else "FAIL", f"historia_poblacion.json: {y}: {have} municipalities with a figure ({share * 100:.1f} %, at least {MIN_COVERAGE * 100:.0f} %)"))
    m = d.get("meta") or {}
    um, tot = m.get("unmatched") or {}, m.get("totales") or {}
    shares = um.get("share") or []
    ok_len = len(shares) == len(years) and len(tot.get("fuente") or []) == len(years) and len(tot.get("asignado") or []) == len(years) and len(um.get("pop") or []) == len(years)
    if not ok_len or bad_len:
        out.append(("FAIL", "historia_poblacion.json: meta.unmatched and meta.totales need one value per census, and every series one per census"))
    else:
        worst = max(shares)
        out.append(("PASS" if worst <= MAX_UNMATCHED_SHARE else "FAIL", f"historia_poblacion.json: unmatched population is at most {worst * 100:.3f} % of a census (limit {MAX_UNMATCHED_SHARE * 100:.1f} %)"))
        sums = [sum(s[i] for s in towns.values() if s[i] is not None) for i in range(len(years))]
        exact = sums == tot["asignado"] and all(a + u == f for a, u, f in zip(tot["asignado"], um["pop"], tot["fuente"]))
        out.append(("PASS", "historia_poblacion.json: per census, the municipalities add up to the assigned total, and assigned + unmatched = source total") if exact
                   else ("FAIL", "historia_poblacion.json: the series do not add up to meta.totales (assigned + unmatched = source)"))
        grows = all(b > a for a, b in zip(tot["fuente"], tot["fuente"][1:]))
        out.append(("PASS" if grows else "FAIL", "historia_poblacion.json: the national total grows census after census"))
    parte = d.get("parte_de") or {}
    bad_p = []
    for c, by in parte.items():
        for ys, p in by.items():
            i = years.index(int(ys)) if ys.isdigit() and int(ys) in years else -1
            if i < 0 or c not in towns or p not in towns or towns[c][i] is not None or towns[p][i] is None or p == c:
                bad_p.append((c, ys, p))
    out.append(("FAIL", f"historia_poblacion.json: parte_de entries that do not hold (the municipality needs null and its parent a figure that census): {bad_p[:3]}") if bad_p else ("PASS", f"historia_poblacion.json: {len(parte)} municipalities with a parent note, all consistent"))
    sum_bad = [c for c, s in (d.get("sumados") or {}).items() if c not in towns or len(s) != len(years) or any(not isinstance(v, int) or v < 0 for v in s)]
    out.append(("FAIL", f"historia_poblacion.json: bad sumados entries: {sum_bad[:3]}") if sum_bad else ("PASS", "historia_poblacion.json: sumados consistent"))
    att = m.get("attribution") or ""
    need = ("Vall Prat", DOI, "IGN", "INE", "Cambios")
    miss = [w for w in need if w not in att] + ([] if "CC BY 4.0" in (m.get("license") or "") else ["license CC BY 4.0"])
    out.append(("FAIL", f"historia_poblacion.json: meta needs the author, DOI, IGN, INE, the changes made and the licence: missing {miss}") if miss else ("PASS", "historia_poblacion.json: attribution names the author, DOI, IGN, INE and the changes"))
    out.append(("PASS" if size < MAX_BYTES else "FAIL", f"historia_poblacion.json: {size / 1e6:.2f} MB (limit {MAX_BYTES / 1e6:.1f} MB)"))
    bad = privacy_violations(d)
    out.append(("FAIL", f"historia_poblacion.json: possible personal data {bad[:3]}") if bad else ("PASS", "historia_poblacion.json: privacy structure clean (codes and numbers only)"))
    return out

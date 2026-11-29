"""deuda_viva.json: deuda viva of every town hall at 31 December, in euros, 2021-2025 (Ministerio de Hacienda).

`meta.file_date` is the Last-Modified date of the latest workbook (what the licence calls the date of the last update).

`years` is the ascending list of years; every `s` has one value per year (euros, or null when the file has no figure for that
town hall that year). 0 is a real value ("Sin deuda"), never a missing one.

* `ayuntamientos`: {INE code: {s: [...], pc: euros per inhabitant of the latest year or null}}. `pc` = latest debt / INE population
  of the same year (`ine_series`, "pop" of `latest_year`, the Censo anual at 1 January); null if the town hall has no figure or no population.
* `ccaa`: [{n, debt, pop, pc}] for the latest year: debt and population added up over the town halls that have both, `pc` = debt / pop.
* `totals`: latest year: `debt` (sum of the town halls with a figure), `n` (town halls in the file), `n_data` (with a figure), `n_zero` (with 0).

Only public bodies and numbers: no persons. The file's own TOTAL equals the sum of the rows plus the "Diferencias de conciliación con el
Banco de España" row (checked in the builder), which belongs to no town hall and is not here.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources._spain import CCAA, PROVINCE_TO_CCAA
from ..sources.hacienda_deuda_viva import ATTRIBUTION, date_dmy

REQUIRES = ["hacienda_deuda_viva", "gisco_lau"]
PRODUCES = ["deuda_viva.json"]

MIN_TOWN_HALLS = 8000
MAX_STALE_YEARS = 2
MAX_PC = 20000  # euros per inhabitant; the real maximum is about 8,600 (a 3,000-inhabitant town with 27 M EUR)
MAX_TOTAL_ROUNDING = 8200  # the rows are rounded to whole euros (8,132 of them, half a euro at most each) + the TOTAL itself


def date_label(year: int) -> str:
    return f"31 de diciembre de {year}"


def build_doc(p: dict) -> dict:
    info = BY_ID["hacienda_deuda_viva"].info
    years, latest = p["years"], p["latest_year"]
    for y, t in p["totals"].items():
        if t["file_total"] is not None and t["conciliation"] is not None and abs(t["rows_sum"] + t["conciliation"] - t["file_total"]) > MAX_TOTAL_ROUNDING:
            raise ValueError(f"deuda_viva: {y}: rows {t['rows_sum']} + conciliation {t['conciliation']} do not add up to the file total {t['file_total']}")
    towns = sorted(p["ayuntamientos"], key=lambda a: a["code"])
    ccaa_of = {c["code"]: c["name"] for c in CCAA}
    prov_ccaa = {m["code"]: PROVINCE_TO_CCAA[m["province"]] for m in load_interim("gisco_lau")["municipalities"]}
    agg: dict[str, dict] = {}
    for a in towns:
        v = a["s"][-1]
        if v is None or a["pop"] is None:
            continue
        g = agg.setdefault(ccaa_of[prov_ccaa[a["code"]]], {"debt": 0, "pop": 0})
        g["debt"] += v
        g["pop"] += a["pop"]
    ccaa = [{"n": n, "debt": g["debt"], "pop": g["pop"], "pc": round(g["debt"] / g["pop"], 1)} for n, g in sorted(agg.items())]
    last = [a["s"][-1] for a in towns]
    totals = {"debt": sum(v for v in last if v is not None), "n": len(towns), "n_data": sum(v is not None for v in last), "n_zero": sum(v == 0 for v in last)}
    return {
        "meta": {
            "source": f"{info.publisher}: {info.title.removeprefix('Hacienda: ')}",
            "attribution": f"{ATTRIBUTION} (deuda a {date_dmy(f'{latest}-12-31')}; fichero actualizado el {date_dmy(p.get('last_modified'))})",
            "file_date": p.get("last_modified"),
            "license": info.license,
            "url": info.homepage,
            "latest_year": latest,
            "latest_label": date_label(latest),
            "unit": "euros",
            "population_basis": f"Población INE de {latest} (Censo anual a 1 de enero, ine_series), el mismo año que la deuda",
            "counts": {"years": len(years), "ayuntamientos": len(towns)},
            "unmatched_codes": p["unmatched_codes"],
            "note": ("Deuda viva a 31 de diciembre de cada año, en euros (el fichero la da en miles de euros). Solo ayuntamientos: no incluye "
                     "diputaciones, cabildos ni entes dependientes. La serie empieza en 2021 porque los ficheros de 2017 a 2020 están en "
                     "formato .xls y no se leen. 0 es un dato real (sin deuda); un ayuntamiento sin cifra un año sale vacío (null), nunca 0. "
                     "La deuda por habitante usa la población del mismo año. El total no incluye las diferencias de conciliación con el Banco de España."),
        },
        "years": years,
        "ayuntamientos": {a["code"]: {"s": a["s"], "pc": a["pc"]} for a in towns},
        "ccaa": ccaa,
        "totals": totals,
    }


def build() -> None:
    doc = build_doc(load_interim("hacienda_deuda_viva"))
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"deuda_viva.json: possible personal data, not written: {bad[:5]}")
    write_web("deuda_viva.json", doc)
    t, m = doc["totals"], doc["meta"]
    print(f"    deuda_viva: {m['counts']['ayuntamientos']} town halls, {len(doc['years'])} years up to {m['latest_year']}, "
          f"{t['n_zero']} without debt, {t['debt'] / 1e9:.2f} bn EUR")


def check(web_dir, today=None) -> list[tuple[str, str]]:
    from datetime import date
    path = Path(web_dir) / "deuda_viva.json"
    if not path.exists():
        return [("NOTE", "deuda_viva.json no construido (opcional)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    years = d.get("years") or []
    if not years or years != list(range(years[0], years[-1] + 1)):
        return [("FAIL", "deuda_viva.json: years must be consecutive and ascending")]
    towns = d.get("ayuntamientos") or {}
    bad_len = [c for c, a in towns.items() if not isinstance(a.get("s"), list) or len(a["s"]) != len(years)]
    out.append(("FAIL", f"deuda_viva.json: series with the wrong length: {bad_len[:3]}") if bad_len else ("PASS", f"deuda_viva.json: {len(towns)} series, one value per year ({len(years)})"))
    outside = [c for c, a in towns.items() for v in a.get("s", []) if v is not None and not (isinstance(v, int) and v >= 0)]
    out.append(("FAIL", f"deuda_viva.json: negative or non-integer euros: {outside[:3]}") if outside else ("PASS", "deuda_viva.json: every value is a whole number of euros, 0 or more"))
    badpc = [c for c, a in towns.items() if a.get("pc") is not None and not (isinstance(a["pc"], (int, float)) and 0 <= a["pc"] <= MAX_PC)]
    out.append(("FAIL", f"deuda_viva.json: per-inhabitant values outside 0-{MAX_PC}: {badpc[:3]}") if badpc else ("PASS", f"deuda_viva.json: debt per inhabitant between 0 and {MAX_PC} euros"))
    out.append(("PASS" if len(towns) >= MIN_TOWN_HALLS else "FAIL", f"deuda_viva.json: {len(towns)} town halls (at least {MIN_TOWN_HALLS})"))
    codes = set(towns)
    badc = [c for c in codes if not (len(c) == 5 and c.isdigit())]
    counties = Path(web_dir) / "counties.json"
    if counties.exists():
        known = {r[0] for r in json.loads(counties.read_text(encoding="utf-8")).get("rows", [])}
        badc += [c for c in codes if c not in known]
    out.append(("FAIL", f"deuda_viva.json: codes that are not known INE codes: {sorted(set(badc))[:5]}") if badc else ("PASS", "deuda_viva.json: every code is a known INE code"))
    t = d.get("totals") or {}
    last = [a["s"][-1] for a in towns.values() if a.get("s")]
    ok = t.get("n") == len(towns) and t.get("n_zero") == sum(v == 0 for v in last) and t.get("debt") == sum(v for v in last if v is not None)
    out.append(("PASS", "deuda_viva.json: totals match the series") if ok else ("FAIL", "deuda_viva.json: totals do not match the series"))
    age = (today or date.today()).year - years[-1]
    out.append(("PASS" if age <= MAX_STALE_YEARS else "WARN", f"deuda_viva.json: latest year {years[-1]} is {age} years old (limit {MAX_STALE_YEARS})"))
    m = d.get("meta") or {}
    if not m.get("attribution") or not m.get("license") or "Ministerio de Hacienda" not in m["attribution"] or not m.get("file_date") or "fichero actualizado el" not in m["attribution"]:
        out.append(("FAIL", "deuda_viva.json: meta needs attribution (Origen de los datos: Ministerio de Hacienda + file update date) and license"))
    bad = privacy_violations(d)
    out.append(("FAIL", f"deuda_viva.json: possible personal data {bad[:3]}") if bad else ("PASS", "deuda_viva.json: privacy structure clean (codes and numbers only)"))
    return out

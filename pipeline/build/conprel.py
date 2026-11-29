"""conprel.json: budget outturn (liquidación) of every town hall for 2024 (Ministerio de Hacienda, CONPREL).

`meta.file_date` is the date of the Access file inside the zip (the portal gives no update date, and the licence asks for it).

* `ayuntamientos`: {INE code: {g, i, cd, gp, ip, ex, ch}} for EVERY town hall of the map; the ones that are not in the file (they did not
  send their accounts: all of Álava, most of Navarra, some small towns elsewhere) have every value null ("sin dato", never 0).
  - `g` gasto liquidado = obligaciones reconocidas netas, euros, chapters 1-9 added up; `i` ingresos liquidados = derechos reconocidos
    netos, chapters 1-9; `cd` créditos definitivos of the gastos (the budget after changes), chapters 1-9.
  - `gp`, `ip`: `g`, `i` per inhabitant (INE population of the same year, `ine_series`, Censo anual at 1 January).
  - `ex` = 100 * g / cd, % of the budget executed; null when `cd` is 0 or missing.
  - `ch`: gasto liquidado per inhabitant by economic chapter 1-9 (list of 9; null where the file has no figure for a chapter).
* `ccaa`: [{n, g, cd, pop, pc, ex}]: gasto and credits added up over the town halls that have both and a population, `pc` = g / pop.
* `totals`: `g`, `i`, `cd` (sums over the town halls with a figure), `ex`, `n` (town halls of the map), `n_data` (with gasto), `pop_data` (their inhabitants).

Only public bodies and numbers: no persons.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources._spain import CCAA, PROVINCE_TO_CCAA
from ..sources.hacienda_conprel import ATTRIBUTION, CHAPTERS, date_dmy

REQUIRES = ["hacienda_conprel", "gisco_lau"]
PRODUCES = ["conprel.json"]

MIN_WITH_DATA = 6000  # 6,853 of the 8,132 in 2024
MAX_STALE_YEARS = 3
MAX_PC = 60000  # euros per inhabitant; tiny towns with a big one-off project go high, Madrid is about 2,000
MAX_EX = 400  # percent; a town hall that executes more than 4 times its credits is an error of the file, not data


def chapter_sum(chapters: dict, k: int) -> int | None:
    """Sum of the chapters 1-9 for the index k (0 = credits, 1 = recognised); None when the file has no chapter at all or a chapter has no figure."""
    vals = [chapters[c][k] for c in CHAPTERS if c in chapters]
    if not vals or any(v is None for v in vals):
        return None
    return sum(vals)


def town(a: dict) -> dict:
    g, i, cd, pop = chapter_sum(a["G"], 1), chapter_sum(a["I"], 1), chapter_sum(a["G"], 0), a["pop"]
    pc = (lambda v: round(v / pop, 1) if v is not None and pop else None)
    ch = [round(a["G"][c][1] / pop, 1) if c in a["G"] and a["G"][c][1] is not None and pop else None for c in CHAPTERS]
    return {"g": g, "i": i, "cd": cd, "gp": pc(g), "ip": pc(i), "ex": round(100 * g / cd, 1) if g is not None and cd else None, "ch": ch}


def build_doc(p: dict) -> dict:
    info = BY_ID["hacienda_conprel"].info
    year = p["year"]
    lau = load_interim("gisco_lau")["municipalities"]
    present = {a["code"]: a for a in p["ayuntamientos"]}
    towns = {}
    for m in sorted(lau, key=lambda m: m["code"]):
        a = present.get(m["code"])
        towns[m["code"]] = town(a) if a else {"g": None, "i": None, "cd": None, "gp": None, "ip": None, "ex": None, "ch": [None] * 9}
    ccaa_of = {c["code"]: c["name"] for c in CCAA}
    prov_ccaa = {m["code"]: ccaa_of[PROVINCE_TO_CCAA[m["province"]]] for m in lau}
    agg: dict[str, dict] = {}
    for c, t in towns.items():
        pop = present[c]["pop"] if c in present else None
        if t["g"] is None or t["cd"] is None or not pop:
            continue
        g = agg.setdefault(prov_ccaa[c], {"g": 0, "cd": 0, "pop": 0})
        g["g"] += t["g"]
        g["cd"] += t["cd"]
        g["pop"] += pop
    ccaa = [{"n": n, "g": s["g"], "cd": s["cd"], "pop": s["pop"], "pc": round(s["g"] / s["pop"], 1),
             "ex": round(100 * s["g"] / s["cd"], 1) if s["cd"] else None} for n, s in sorted(agg.items())]
    with_g = [t for t in towns.values() if t["g"] is not None]
    g_all = sum(t["g"] for t in with_g)
    cd_all = sum(t["cd"] for t in with_g if t["cd"] is not None)
    totals = {"g": g_all, "i": sum(t["i"] for t in towns.values() if t["i"] is not None), "cd": cd_all,
              "ex": round(100 * g_all / cd_all, 1) if cd_all else None, "n": len(towns), "n_data": len(with_g),
              "pop_data": sum(present[c]["pop"] or 0 for c, t in towns.items() if t["g"] is not None and c in present)}
    return {
        "meta": {
            "source": f"{info.publisher}: {info.title.removeprefix('Hacienda: ')}",
            "attribution": f"{ATTRIBUTION} (liquidación de {year}; fichero actualizado el {date_dmy(p.get('file_date'))})",
            "file_date": p.get("file_date"),
            "license": info.license,
            "url": info.homepage,
            "year": year,
            "unit": "euros",
            "population_basis": f"Población INE de {year} (Censo anual a 1 de enero, ine_series), el mismo año que la liquidación",
            "counts": {"ayuntamientos": len(towns), "con_dato": len(with_g), "sin_dato": len(towns) - len(with_g)},
            "unmatched_codes": p["unmatched_codes"],
            "note": (f"Liquidación definitiva de {year}: lo que cada ayuntamiento gastó (obligaciones reconocidas netas) e ingresó (derechos "
                     "reconocidos netos), frente a sus créditos definitivos. Cuentas consolidadas del ayuntamiento y sus entes dependientes "
                     "(organismos autónomos, patronatos, empresas municipales de capital público incluidas en la consolidación). No incluye diputaciones, "
                     "cabildos ni mancomunidades. Los ayuntamientos que no rindieron cuentas salen sin dato (null), nunca 0: faltan toda Álava, casi toda "
                     "Navarra y varios pueblos pequeños. Euros por habitante con la población del mismo año."),
        },
        "year": year,
        "ayuntamientos": towns,
        "ccaa": ccaa,
        "totals": totals,
    }


def build() -> None:
    doc = build_doc(load_interim("hacienda_conprel"))
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"conprel.json: possible personal data, not written: {bad[:5]}")
    write_web("conprel.json", doc)
    t, m = doc["totals"], doc["meta"]
    print(f"    conprel: {t['n_data']} of {t['n']} town halls with data for {m['year']}, "
          f"{t['g'] / 1e9:.2f} bn EUR spent of {t['cd'] / 1e9:.2f} bn budgeted ({t['ex']} %)")


def check(web_dir, today=None) -> list[tuple[str, str]]:
    from datetime import date
    path = Path(web_dir) / "conprel.json"
    if not path.exists():
        return [("NOTE", "conprel.json no construido (opcional)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    towns = d.get("ayuntamientos") or {}
    t = d.get("totals") or {}
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    wrong = [c for c, a in towns.items() if not (isinstance(a.get("ch"), list) and len(a["ch"]) == 9)]
    out.append(("FAIL", f"conprel.json: town halls without the 9 chapters list: {wrong[:3]}") if wrong else ("PASS", f"conprel.json: {len(towns)} town halls, 9 chapter values each"))
    neg = [c for c, a in towns.items() for k in ("g", "cd") if a.get(k) is not None and not (isinstance(a[k], int) and a[k] >= 0)]
    out.append(("FAIL", f"conprel.json: negative or non-integer gasto or credits: {neg[:3]}") if neg else ("PASS", "conprel.json: gasto and credits are whole euros, 0 or more"))
    badpc = [c for c, a in towns.items() if a.get("gp") is not None and not (num(a["gp"]) and 0 <= a["gp"] <= MAX_PC)]
    out.append(("FAIL", f"conprel.json: gasto per inhabitant outside 0-{MAX_PC}: {badpc[:3]}") if badpc else ("PASS", f"conprel.json: gasto per inhabitant between 0 and {MAX_PC} euros"))
    badex = [c for c, a in towns.items() if a.get("ex") is not None and not (num(a["ex"]) and 0 <= a["ex"] <= MAX_EX)]
    out.append(("FAIL", f"conprel.json: % executed outside 0-{MAX_EX}: {badex[:3]}") if badex else ("PASS", f"conprel.json: % executed between 0 and {MAX_EX}"))
    zero = [c for c, a in towns.items() if a.get("g") is None and (a.get("gp") is not None or a.get("ex") is not None)]
    out.append(("FAIL", f"conprel.json: a derived figure without a total gasto (a missing value must stay null): {zero[:3]}") if zero else ("PASS", "conprel.json: no total gasto means no per-inhabitant or % figure (null, never 0)"))
    n_data = sum(a.get("g") is not None for a in towns.values())
    out.append(("PASS" if n_data >= MIN_WITH_DATA else "FAIL", f"conprel.json: {n_data} town halls with data (at least {MIN_WITH_DATA})"))
    badc = [c for c in towns if not (len(c) == 5 and c.isdigit())]
    counties = Path(web_dir) / "counties.json"
    if counties.exists():
        known = {r[0] for r in json.loads(counties.read_text(encoding="utf-8")).get("rows", [])}
        badc += [c for c in towns if c not in known]
    out.append(("FAIL", f"conprel.json: codes that are not known INE codes: {sorted(set(badc))[:5]}") if badc else ("PASS", "conprel.json: every code is a known INE code"))
    ok = t.get("n") == len(towns) and t.get("n_data") == n_data and t.get("g") == sum(a["g"] for a in towns.values() if a.get("g") is not None)
    out.append(("PASS", "conprel.json: totals match the town halls") if ok else ("FAIL", "conprel.json: totals do not match the town halls"))
    year = d.get("year")
    age = (today or date.today()).year - year if isinstance(year, int) else 99
    out.append(("PASS" if age <= MAX_STALE_YEARS else "WARN", f"conprel.json: liquidación of {year} is {age} years old (limit {MAX_STALE_YEARS})"))
    m = d.get("meta") or {}
    if not m.get("attribution") or not m.get("license") or "Ministerio de Hacienda" not in m["attribution"] or not m.get("file_date") or "fichero actualizado el" not in m["attribution"]:
        out.append(("FAIL", "conprel.json: meta needs attribution (Origen de los datos: Ministerio de Hacienda + file update date) and license"))
    bad = privacy_violations(d)
    out.append(("FAIL", f"conprel.json: possible personal data {bad[:3]}") if bad else ("PASS", "conprel.json: privacy structure clean (codes and numbers only)"))
    return out

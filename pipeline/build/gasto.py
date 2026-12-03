"""gasto.json: what the town halls spend on, by programme (política de gasto) and economic chapter (Ministerio de Hacienda, CONPREL liquidaciones).

Source `hacienda_conprel_programas` (2015-2025; 2025 is an AVANCE, 2015-2024 are definitive). Amounts: obligaciones reconocidas netas, euros with 2 decimals,
CONSOLIDATED accounts (the Ayuntamiento plus its organismos autónomos; the full accounts of the sociedades mercantiles are not in it).
`nofin` = gasto no financiero = chapters 1-7; chapters 8 (activos financieros) and 9 (pasivos financieros) are kept apart (`cap8`, `cap9`).

* `meta`: source, url, attribution, licence, `files` (date of each Access file), `estado` (year -> definitiva | avance), perímetro, magnitud, base, clasificación,
  población, counts.
* `nombres`: programme code (1-4 digits) -> official name (areas, políticas, grupos and programas that appear).
* `sevilla` (INE 41091): `cuadre` (the Ayuntamiento alone, 2024, by chapter, to tie out with the Intervención General), `por_ano`
  {year: {total, nofin, cap8, cap9, cap {1..9}, pol {código: nofin}, pop, pc}}, `arbol` (2024: area -> política -> grupo -> programa, nofin and, per política, the split by chapter).
* `proyectos`: the big projects shown under the spending page (official rows only, each with its source; amounts of other administrations and other years, never added to the Ayuntamiento's spending).
* `municipios`: {INE: {nofin, pol {código de política (2 dígitos): nofin}, pop, pc}} for 2024, every town hall with data; the rest are absent (counted in meta).

A level of the classification is never added to another one: a política is the rows with a 2-digit code. Only public bodies and numbers: no persons.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources.hacienda_conprel import date_dmy

REQUIRES = ["hacienda_conprel_programas", "gisco_lau", "ine_series"]
PRODUCES = ["gasto.json"]

MUNI_YEAR = 2024
SEVILLA = "41091"
NOFIN = "1234567"
MAX_BYTES = 2_000_000
# Intervención General del Ayuntamiento de Sevilla, expediente 9/2025: Ayuntamiento alone, 2024, euros by chapter
CUADRE_2024 = {"1": 297996198.24, "2": 154650434.50, "3": 11632864.66, "4": 370105668.35, "6": 28698559.17, "7": 50751011.56,
               "8": 6168300.00, "9": 39129905.05}
CUADRE_TOTAL_2024 = 959132941.53
CONSOLIDADO_TOTAL_2024 = 981142395.26
CONSOLIDADO_NOFIN_2024 = 935586190.21
# Big projects in Sevilla: only rows with an official source. Not part of the Ayuntamiento's annual spending, never summed with it.
PROYECTOS = [
    {"n": "Línea 3 del metro, tramo norte (Pino Montano - Prado de San Sebastián)", "adm": "Junta de Andalucía y Estado, 50 % cada uno",
     "importe": 1301265429.19, "tipo": "Importe del convenio de financiación (obras, instalaciones, dirección y asistencias técnicas)", "iva": "con IVA", "fecha": "25-01-2023",
     "estado": "Obras iniciadas el 08-04-2024 (acto oficial)", "fuente": "BOE-A-2023-4307 (convenio) y La Moncloa, 25-01-2023",
     "url": "https://www.boe.es/boe/dias/2023/02/17/pdfs/BOE-A-2023-4307.pdf"},
    {"n": "Carril bus Torreblanca - Sevilla Este - Santa Justa", "adm": "Ayuntamiento de Sevilla (fondos europeos de recuperación)",
     "importe": 18473593.55, "tipo": "Adjudicado 17.176.016,55 + modificado 1.297.577", "iva": "sin IVA", "fecha": "2025",
     "estado": "Contrato con modificación en 2025", "fuente": "PLACSP, archivo de contratos 2025, expediente 2022/000389",
     "url": "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=T%2FWtJObu7CsSugstABGr5A%3D%3D"},
]
PROYECTOS_NOTA = "Importes de contratos y convenios de varios años, algunos de otras administraciones: no se suman al gasto anual del Ayuntamiento."


def eur(cents: int) -> float:
    return round(cents / 100, 2)


def nofin_cents(caps: dict) -> int:
    return sum(v for c, v in caps.items() if c in NOFIN)


def population(ine: dict, code: str, year) -> int | None:
    p = ((ine.get(code) or {}).get("pop") or {}).get(str(year))
    return p if isinstance(p, int) and not isinstance(p, bool) and p > 0 else None


def per_capita(v: float, pop: int | None) -> float | None:
    return round(v / pop, 2) if pop else None


def sevilla_year(block: dict, pop: int | None) -> dict:
    pol = (block["pol"].get(SEVILLA) or {})
    cap = {c: 0 for c in "123456789"}
    pols = {}
    for code, caps in sorted(pol.items()):
        for c, v in caps.items():
            cap[c] += v
        n = nofin_cents(caps)
        if n:
            pols[code] = eur(n)
    total = sum(cap.values())
    nofin = nofin_cents(cap)
    return {"total": eur(total), "nofin": eur(nofin), "cap8": eur(cap["8"]), "cap9": eur(cap["9"]),
            "cap": {c: eur(v) for c, v in cap.items()}, "pol": pols, "pop": pop, "pc": per_capita(eur(nofin), pop)}


def tree(block: dict) -> tuple[list, list[str]]:
    """Sevilla's programme tree from the level 1-4 rows: [area {c, nofin, pol: [{c, nofin, cap, grupos: [{c, nofin, programas: [{c, nofin}]}]}]}]
    and the codes whose parent is missing (left out)."""
    t = block["sevilla"]["tree"]
    orphans = []
    areas: dict[str, dict] = {}
    for code in sorted((c for c in t if len(c) == 1), key=str):
        areas[code] = {"c": code, "nofin": eur(nofin_cents(t[code])), "pol": {}}
    for code in sorted(c for c in t if len(c) == 2):
        a = areas.get(code[:1])
        if a is None:
            orphans.append(code)
            continue
        caps = t[code]
        a["pol"][code] = {"c": code, "nofin": eur(nofin_cents(caps)), "cap": {c: eur(v) for c, v in sorted(caps.items())}, "grupos": {}}
    for code in sorted(c for c in t if len(c) == 3):
        a = areas.get(code[:1])
        p = a["pol"].get(code[:2]) if a else None
        if p is None:
            orphans.append(code)
            continue
        p["grupos"][code] = {"c": code, "nofin": eur(nofin_cents(t[code])), "programas": []}
    for code in sorted(c for c in t if len(c) == 4):
        a = areas.get(code[:1])
        p = a["pol"].get(code[:2]) if a else None
        g = p["grupos"].get(code[:3]) if p else None
        if g is None:
            orphans.append(code)
            continue
        g["programas"].append({"c": code, "nofin": eur(nofin_cents(t[code]))})
    out = []
    for a in areas.values():
        pols = []
        for p in a["pol"].values():
            p["grupos"] = list(p["grupos"].values())
            pols.append(p)
        a["pol"] = pols
        out.append(a)
    return out, orphans


def build_doc(p: dict) -> dict:
    info = BY_ID["hacienda_conprel_programas"].info
    years = p["years"]
    ine = load_interim("ine_series")["municipalities"]
    lau = {m["code"] for m in load_interim("gisco_lau")["municipalities"]}
    blocks = p["por_ano"]
    muni_year = str(MUNI_YEAR)
    if muni_year not in blocks:
        raise ValueError(f"gasto: the year {muni_year} is not in the interim (CONPREL_YEARS?)")
    mb = blocks[muni_year]
    municipios, unmatched = {}, []
    for code, pols in sorted(mb["pol"].items()):
        if code not in lau:
            unmatched.append(code)
            continue
        pol = {k: eur(nofin_cents(c)) for k, c in sorted(pols.items()) if nofin_cents(c)}
        nofin = round(sum(nofin_cents(c) for c in pols.values()) / 100, 2)
        pop = population(ine, code, muni_year)
        municipios[code] = {"nofin": nofin, "pol": pol, "pop": pop, "pc": per_capita(nofin, pop)}
    por_ano = {y: sevilla_year(blocks[y], population(ine, SEVILLA, y)) for y in years if blocks[y]["pol"].get(SEVILLA)}
    arbol, orphans = tree(mb)
    cuadre_cap = {c: eur(v) for c, v in sorted(mb["sevilla"]["cuadre"].items())}
    nombres = {}
    codes = {k for a in arbol for k in [a["c"]] + [q["c"] for q in a["pol"]] + [g["c"] for q in a["pol"] for g in q["grupos"]]
             + [r["c"] for q in a["pol"] for g in q["grupos"] for r in g["programas"]]}
    codes |= {k for m in municipios.values() for k in m["pol"]} | {k for y in por_ano.values() for k in y["pol"]}
    for k in sorted(codes, key=lambda s: (len(s), s)):
        if k in p["nombres"]:
            nombres[k] = p["nombres"][k]
    files = {y: blocks[y]["file_date"] for y in years}
    estado = {y: blocks[y]["estado"] for y in years}
    lo, hi = years[0], years[-1]
    avance = [y for y in years if estado[y] == "avance"]
    return {
        "meta": {
            "source": f"{info.publisher}: {info.title.removeprefix('Hacienda: ')}",
            "attribution": f"Origen de los datos: Ministerio de Hacienda (liquidaciones {lo}-{hi}; ficheros actualizados el "
                           + ", ".join(f"{date_dmy(files[y])} ({y})" for y in years) + ")",
            "license": info.license,
            "url": info.homepage,
            "files": files,
            "estado": estado,
            "avance": avance,
            "perimetro": "Consolidado: Ayuntamiento y organismos autónomos; no incluye las cuentas completas de las sociedades mercantiles",
            "magnitud": "Obligaciones reconocidas netas, en euros",
            "base": "Gasto no financiero (capítulos 1-7); los capítulos 8 (activos financieros) y 9 (pasivos financieros) van aparte",
            "clasificacion": "Clasificación por programas de la Orden EHA/3565/2008 (área, política, grupo, programa)",
            "poblacion": f"Población INE del año del gasto (Censo anual a 1 de enero, ine_series); sin dato de población, el gasto per cápita es null",
            "municipios_year": MUNI_YEAR,
            "unit": "euros",
            "counts": {"municipios": len(municipios), "sin_dato": len(lau - set(municipios)), "no_en_el_mapa": unmatched},
            "no_cuadran": {y: blocks[y]["mismatch"] for y in years if blocks[y]["mismatch"]},
            "duplicados": {y: blocks[y].get("duplicados") for y in years if blocks[y].get("duplicados")},
            "arbol_sin_padre": orphans,
            "note": ("2025 es un avance de la liquidación (datos a 30-11-2026), no definitivo; " if avance else "")
                    + "Los ayuntamientos que no rindieron cuentas no aparecen (sin dato), nunca como 0.",
        },
        "nombres": nombres,
        "sevilla": {"cuadre": {"year": MUNI_YEAR, "total": round(sum(cuadre_cap.values()), 2), "cap": cuadre_cap,
                               "fuente": "Intervención General del Ayuntamiento de Sevilla, expediente 9/2025 (Ayuntamiento solo, sin organismos autónomos)"},
                    "por_ano": por_ano, "arbol": {"year": MUNI_YEAR, "areas": arbol}},
        "proyectos": {"nota": PROYECTOS_NOTA, "items": PROYECTOS},
        "municipios": municipios,
    }


def build() -> None:
    doc = build_doc(load_interim("hacienda_conprel_programas"))
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"gasto.json: possible personal data, not written: {bad[:5]}")
    write_web("gasto.json", doc)
    s = doc["sevilla"]["por_ano"].get(str(MUNI_YEAR), {})
    print(f"    gasto: {len(doc['municipios'])} town halls for {MUNI_YEAR}; Sevilla {MUNI_YEAR}: total {s.get('total')}, nofin {s.get('nofin')}, "
          f"cuadre {doc['sevilla']['cuadre']['total']}")


def _close(a, b, tol=0.015) -> bool:
    return isinstance(a, (int, float)) and abs(a - b) <= tol


def check(web_dir, today=None) -> list[tuple[str, str]]:
    path = Path(web_dir) / "gasto.json"
    if not path.exists():
        return [("NOTE", "gasto.json no construido (opcional)")]
    raw = path.read_bytes()
    d = json.loads(raw)
    out: list[tuple[str, str]] = []
    out.append(("PASS" if len(raw) < MAX_BYTES else "FAIL", f"gasto.json: {len(raw) / 1e6:.2f} MB (limit {MAX_BYTES / 1e6:.0f} MB)"))
    m, sv = d.get("meta") or {}, d.get("sevilla") or {}
    cap = (sv.get("cuadre") or {}).get("cap") or {}
    bad = [c for c, v in CUADRE_2024.items() if not _close(cap.get(c), v)]
    ok = not bad and _close((sv.get("cuadre") or {}).get("total"), CUADRE_TOTAL_2024)
    out.append(("PASS", f"gasto.json: Sevilla 2024 (Ayuntamiento solo) cuadra con la Intervención General: {CUADRE_TOTAL_2024:,.2f}") if ok
               else ("FAIL", f"gasto.json: Sevilla 2024 no cuadra con la Intervención General (capítulos {bad}, total {(sv.get('cuadre') or {}).get('total')})"))
    por_ano = sv.get("por_ano") or {}
    y24 = por_ano.get(str(MUNI_YEAR))
    if y24:
        ok = _close(y24.get("total"), CONSOLIDADO_TOTAL_2024) and _close(y24.get("nofin"), CONSOLIDADO_NOFIN_2024)
        out.append(("PASS", "gasto.json: Sevilla 2024 consolidado: total 981.142.395,26 y no financiero 935.586.190,21") if ok
                   else ("FAIL", f"gasto.json: Sevilla 2024 consolidado fuera de cifra: total {y24.get('total')}, nofin {y24.get('nofin')}"))
    else:
        out.append(("FAIL", "gasto.json: sin Sevilla 2024"))
    bad = []
    for y, s in por_ano.items():
        caps = s.get("cap") or {}
        if not (_close(sum(caps.values()), s["total"], 0.05) and _close(sum(v for c, v in caps.items() if c in NOFIN), s["nofin"], 0.05)
                and _close(s["nofin"] + s["cap8"] + s["cap9"], s["total"], 0.05) and _close(sum((s.get("pol") or {}).values()), s["nofin"], 0.05)):
            bad.append(y)
    out.append(("FAIL", f"gasto.json: Sevilla por_ano: totales, capítulos y políticas no cuadran en {bad}") if bad
               else ("PASS", f"gasto.json: Sevilla por_ano ({len(por_ano)} años): capítulos, políticas y totales cuadran"))
    areas = (sv.get("arbol") or {}).get("areas") or []
    bad = []
    if not _close(sum(a["nofin"] for a in areas), (y24 or {}).get("nofin", -1), 0.05):
        bad.append("áreas")
    for a in areas:
        if not _close(sum(q["nofin"] for q in a["pol"]), a["nofin"], 0.05):
            bad.append(a["c"])
        for q in a["pol"]:
            if not _close(sum(q["cap"].get(c, 0) for c in NOFIN), q["nofin"], 0.05):
                bad.append(q["c"])
            if q["grupos"] and not _close(sum(g["nofin"] for g in q["grupos"]), q["nofin"], 0.05):
                bad.append(q["c"] + "/grupos")
            for g in q["grupos"]:
                if g["programas"] and not _close(sum(r["nofin"] for r in g["programas"]), g["nofin"], 0.05):
                    bad.append(g["c"] + "/programas")
    out.append(("FAIL", f"gasto.json: el árbol de Sevilla no cuadra entre niveles: {bad[:5]}") if bad
               else ("PASS", "gasto.json: árbol de Sevilla: cada nivel suma el del nivel superior y el total"))
    mun = d.get("municipios") or {}
    bad = [c for c, a in mun.items() if not _close(sum(a["pol"].values()), a["nofin"], 0.05)
           or (a.get("pc") is not None and not a.get("pop"))]
    out.append(("FAIL", f"gasto.json: municipios con políticas que no suman o per cápita sin población: {bad[:3]}") if bad
               else ("PASS", f"gasto.json: {len(mun)} municipios, políticas suman el no financiero, sin población el per cápita es null"))
    badc = [c for c in mun if not (len(c) == 5 and c.isdigit())]
    out.append(("FAIL", f"gasto.json: códigos que no son INE: {badc[:3]}") if badc else ("PASS", "gasto.json: códigos INE de 5 dígitos"))
    est = m.get("estado") or {}
    if "2025" in est:
        out.append(("PASS" if est["2025"] == "avance" and "2025" in (m.get("avance") or []) else "FAIL", "gasto.json: 2025 marcado como avance"))
    else:
        out.append(("NOTE", "gasto.json: sin el año 2025 (no se comprueba la marca de avance)"))
    if any(v != "definitiva" for y, v in est.items() if y != "2025"):
        out.append(("FAIL", "gasto.json: un año anterior a 2025 no es definitivo"))
    att = m.get("attribution") or ""
    if "Origen de los datos: Ministerio de Hacienda" not in att or not m.get("license") or not m.get("files"):
        out.append(("FAIL", "gasto.json: meta necesita atribución (Origen de los datos: Ministerio de Hacienda), fecha de cada fichero y licencia"))
    nm = d.get("nombres") or {}
    miss = [k for a in areas for k in [a["c"]] + [q["c"] for q in a["pol"]] if k not in nm]
    out.append(("WARN", f"gasto.json: áreas o políticas de Sevilla sin nombre: {miss[:5]}") if miss else ("PASS", "gasto.json: áreas y políticas de Sevilla con nombre"))
    pr = (d.get("proyectos") or {}).get("items") or []
    out.append(("PASS", f"gasto.json: {len(pr)} grandes proyectos con fuente") if pr and all(x.get("url") and x.get("fuente") for x in pr)
               else ("WARN", "gasto.json: sin grandes proyectos con fuente (vuelve a construir)"))
    pv = privacy_violations(d)
    out.append(("FAIL", f"gasto.json: posibles datos personales {pv[:3]}") if pv else ("PASS", "gasto.json: estructura sin datos personales (códigos y cifras)"))
    return out

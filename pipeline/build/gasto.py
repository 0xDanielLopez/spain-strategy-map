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
* `centenario`: the Centenario bridge block (official facts only, each with its BOE / La Moncloa / Congreso URL; own calculations labelled).
* `gasto_municipios.json` (own file, so gasto.html never downloads it): {meta, nombres (area and política names), municipios {INE: {nofin, pol {código de política (2 dígitos): nofin}, pop, pc}}} for 2024, every town hall with data; the rest are absent (counted in meta).

A level of the classification is never added to another one: a política is the rows with a 2-digit code. Only public bodies and numbers: no persons.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources.hacienda_conprel import date_dmy

REQUIRES = ["hacienda_conprel_programas", "gisco_lau", "ine_series"]
PRODUCES = ["gasto.json", "gasto_municipios.json"]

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
BOE = "https://www.boe.es/diario_boe/txt.php?id="
CM_0920 = "https://www.lamoncloa.gob.es/consejodeministros/referencias/documents/2020/refc20200901.pdf"
CM_0523 = "https://www.lamoncloa.gob.es/consejodeministros/referencias/Paginas/2023/refc20230523.aspx"
CONGRESO = "https://www.congreso.es/entradap/l15p/e6/e_0066876_n_000.pdf"
# the contract file on the Plataforma de Contratación del Sector Público (expediente 654204150900), as linked from BOE-B-2020-32552; its fields
# (award with and without VAT, signature date, modification n.º 1, final term) read from the PLACSP ATOM files of 2021 and 2023 (entry of 20-06-2023)
PLACSP = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=UYevMaFeWDDnSoTX3z%2F7wA%3D%3D"
PLACSP_SRC = "Plataforma de Contratación del Sector Público, expediente 654204150900"
# Puente del Centenario (contrato 14-SE-5090): ONLY official facts (BOE, Consejo de Ministros, Congreso, Plataforma de Contratación); own calculations are labelled. No press, no company or person names.
CENTENARIO = {
    "nombre": "Sustitución de tirantes del puente del Centenario (SE-30, p. k. 10+000 a 12+000, Sevilla)",
    "contrato": "14-SE-5090",
    "organismo": "Dirección General de Carreteras (Ministerio de Transportes)",
    "contratista": "una UTE de tres empresas",
    "plazo_previsto": "27 meses desde el contrato (anuncio de licitación); 45 meses en total tras la modificación n.º 1 (Plataforma de Contratación)",
    "fuente": "BOE, Consejo de Ministros (La Moncloa), Congreso de los Diputados y Plataforma de Contratación del Sector Público. Solo documentos oficiales; los cálculos propios van rotulados.",
    "escalera": [
        {"label": "Valor estimado de la licitación", "valor": 88066903.43, "iva": "sin IVA", "tipo": "oficial", "fecha": "30-09-2020",
         "fuente": "BOE-B-2020-32552", "url": BOE + "BOE-B-2020-32552"},
        {"label": "Valor estimado con IVA", "valor": 106560953.15, "iva": "con IVA", "tipo": "oficial", "fecha": "01-09-2020",
         "fuente": "Consejo de Ministros, 01-09-2020", "url": CM_0920, "nota": "Igual a 88.066.903,43 x 1,21."},
        {"label": "Adjudicado", "valor": 71404645.30, "iva": "sin IVA", "tipo": "oficial", "fecha": "14-05-2021",
         "fuente": PLACSP_SRC, "url": PLACSP, "nota": "Es la cifra del anuncio del BOE (BOE-B-2021-33054), que no indicaba el IVA."},
        {"label": "Adjudicado con IVA", "valor": 86399620.81, "iva": "con IVA", "tipo": "oficial", "fecha": "14-05-2021",
         "fuente": PLACSP_SRC, "url": PLACSP},
        {"label": "Modificación n.º 1", "valor": 13578721.05, "iva": "sin IVA", "tipo": "oficial", "fecha": "20-06-2023",
         "fuente": PLACSP_SRC, "url": PLACSP, "nota": "No añade plazo (0 meses). El motivo y el texto de la modificación no constan en la ficha."},
        {"label": "Modificación n.º 1 con IVA", "valor": 16430252.47, "iva": "con IVA", "tipo": "oficial", "fecha": "23-05-2023",
         "fuente": "Consejo de Ministros, referencia del 23-05-2023", "url": CM_0523,
         "nota": "La referencia no indica el IVA; es igual a 13.578.721,05 x 1,21, el importe sin IVA de la Plataforma de Contratación."},
        {"label": "Importe del contrato tras la modificación n.º 1", "valor": 84983366.35, "iva": "sin IVA", "tipo": "oficial", "fecha": "20-06-2023",
         "fuente": PLACSP_SRC, "url": PLACSP, "nota": "Adjudicado más la modificación n.º 1, sin IVA."},
        {"label": "Importe tras la modificación n.º 1, con IVA (x 1,21)", "valor": 102829873.28, "iva": "con IVA", "tipo": "calculo", "fecha": "20-06-2023",
         "fuente": "Cálculo propio: 84.983.366,35 x 1,21", "url": "",
         "nota": "Igual a 86.399.620,81 + 16.430.252,47, los dos importes oficiales con IVA."},
        {"label": "Presupuesto total vigente según el Gobierno", "valor": 128740000, "iva": "IVA no indicado", "tipo": "oficial", "fecha": "29-04-2025",
         "fuente": "Respuesta del Gobierno a la pregunta 184/021860, 29-04-2025 (BOCG D-334, 12-05-2025)", "url": CONGRESO,
         "nota": "La respuesta no dice si lleva IVA ni desglosa el importe."},
        {"label": "Certificado hasta esa fecha", "valor": 65450000, "iva": "IVA no indicado", "tipo": "oficial", "fecha": "29-04-2025",
         "fuente": "Respuesta del Gobierno a la pregunta 184/021860, 29-04-2025 (BOCG D-334, 12-05-2025)", "url": CONGRESO},
    ],
    "hitos": [
        {"fecha": "ago-2018", "hecho": "Declaración de emergencia por las patologías de los tirantes tras una inspección especial.", "importe": "",
         "fuente": "BOE-B-2020-4130", "url": BOE + "BOE-B-2020-4130"},
        {"fecha": "abr-2019", "hecho": "Declaración de emergencia para monitorización continua y trabajos previos de sustitución.", "importe": "",
         "fuente": "BOE-B-2020-4130", "url": BOE + "BOE-B-2020-4130"},
        {"fecha": "06-08-2019", "hecho": "Información pública de los proyectos de desvíos por el Puerto 33-SE-5180 y 33-SE-5170.",
         "importe": "Base de licitación con IVA: 6.471.332,43 y 5.304.176,75 €", "fuente": "BOE-B-2019-34571", "url": BOE + "BOE-B-2019-34571"},
        {"fecha": "11-12-2019", "hecho": "Aprobación definitiva del proyecto 33-SE-5180 (BOE del 11-02-2020).",
         "importe": "Base de licitación con IVA: 6.471.332,43 €", "fuente": "BOE-B-2020-5998", "url": BOE + "BOE-B-2020-5998"},
        {"fecha": "11-06-2020", "hecho": "Aprobación definitiva del proyecto 33-SE-5170 (BOE del 30-06-2020).",
         "importe": "Base de licitación con IVA: 5.311.996,68 €", "fuente": "BOE-B-2020-19610", "url": BOE + "BOE-B-2020-19610"},
        {"fecha": "01-09-2020", "hecho": "El Consejo de Ministros autoriza licitar el contrato de obras.",
         "importe": "Valor estimado 88,07 millones sin IVA; 106,56 millones con IVA",
         "fuente": "La Moncloa, referencia del Consejo de Ministros de 01-09-2020", "url": CM_0920},
        {"fecha": "30-09-2020", "hecho": "Anuncio de licitación en el BOE: procedimiento abierto acelerado, plazo de 27 meses y ofertas hasta el 26-11-2020 (el anuncio se envió al DOUE el 23-09-2020).",
         "importe": "Valor estimado 88.066.903,43 € sin IVA", "fuente": "BOE-B-2020-32552", "url": BOE + "BOE-B-2020-32552"},
        {"fecha": "05-01-2021", "hecho": "Licitación del contrato aparte de control y vigilancia de las obras, con plazo estimado de 32 meses.",
         "importe": "Valor estimado 4.282.903,37 € sin IVA", "fuente": "BOE-B-2021-452", "url": BOE + "BOE-B-2021-452"},
        {"fecha": "14-05-2021", "hecho": "Adjudicación del contrato de obras a una UTE de tres empresas, entre 6 ofertas.",
         "importe": "71.404.645,30 € sin IVA; 86.399.620,81 € con IVA (Plataforma de Contratación)", "fuente": "BOE-B-2021-33054", "url": BOE + "BOE-B-2021-33054"},
        {"fecha": "16-06-2021", "hecho": "Adjudicación del contrato de control y vigilancia, entre 9 ofertas.",
         "importe": "2.837.066,57 € (el anuncio no dice si lleva IVA)", "fuente": "BOE-B-2021-33944", "url": BOE + "BOE-B-2021-33944"},
        {"fecha": "07-07-2021", "hecho": "Firma (formalización) del contrato de obras, con un plazo de 27 meses. El anuncio de formalización se envió al BOE el 08-07-2021 (BOE-B-2021-33054).", "importe": "",
         "fuente": PLACSP_SRC, "url": PLACSP},
        {"fecha": "22-06-2021 y 25-10-2021", "hecho": "Convenio con la Autoridad Portuaria de Sevilla sobre recepción, puesta en servicio, conservación y explotación de los desvíos 33-SE-5170 y 33-SE-5180 (Consejo de Administración del 22-06-2021; firma del 25-10-2021).",
         "importe": "Sin importe", "fuente": "BOE-B-2021-32632 y BOE-A-2022-329", "url": BOE + "BOE-A-2022-329"},
        {"fecha": "23-05-2023", "hecho": "El Consejo de Ministros autoriza la modificación n.º 1 del contrato de obras.",
         "importe": "16.430.252,47 € con IVA (13.578.721,05 € sin IVA en la Plataforma de Contratación)",
         "fuente": "La Moncloa, referencia del Consejo de Ministros de 23-05-2023", "url": CM_0523},
        {"fecha": "20-06-2023", "hecho": "La Plataforma de Contratación publica la modificación n.º 1: no añade plazo y deja el contrato en 45 meses en total (eran 27 al firmarlo).",
         "importe": "13.578.721,05 € sin IVA; contrato tras la modificación: 84.983.366,35 € sin IVA", "fuente": PLACSP_SRC, "url": PLACSP},
        {"fecha": "03-02-2025", "hecho": "Concesión portuaria a la UTE para un sistema de monitorización del tablero durante las obras, del 01-01-2025 al 31-12-2025, prorrogable hasta el 30-06-2026 (BOE del 02-04-2025).",
         "importe": "Tasas, no es precio del contrato", "fuente": "BOE-B-2025-12095", "url": BOE + "BOE-B-2025-12095"},
        {"fecha": "02-04-2025", "hecho": "Pregunta escrita al Gobierno sobre el grado de ejecución, el plazo de finalización y el presupuesto total actualizado (contestada el 29-04-2025).", "importe": "",
         "fuente": "Congreso, BOCG serie D n.º 315, expediente 184/021860", "url": "https://www.congreso.es/public_oficiales/L15/CONG/BOCG/D/BOCG-15-D-315.PDF"},
        {"fecha": "29-04-2025", "hecho": "Respuesta del Gobierno: certificados 65,45 millones de euros en trabajos hasta esa fecha; presupuesto total vigente de 128,74 millones. No da nuevo plazo de fin.",
         "importe": "Certificado 65,45 M€; vigente 128,74 M€ (IVA no indicado)",
         "fuente": "Respuesta del Gobierno a la pregunta 184/021860, 29-04-2025 (BOCG D-334, 12-05-2025)", "url": CONGRESO},
        {"fecha": "27-11-2025", "hecho": "Adenda: el convenio portuario se prorroga cuatro años, hasta el 03-12-2029, y se extingue un año después del acta de recepción de las obras (BOE del 12-12-2025). Es el límite del convenio, no una fecha de fin de obra.",
         "importe": "Sin importe", "fuente": "BOE-A-2025-25485", "url": BOE + "BOE-A-2025-25485"},
    ],
    "no_consta": [
        "Fecha del acta de replanteo (inicio real de la obra).",
        "Motivo y texto de la modificación n.º 1.",
        "Cuándo y por qué el plazo pasó de 27 a 45 meses: la Plataforma de Contratación da el plazo total, no las prórrogas.",
        "Fecha oficial de fin de obra: ninguna publicada.",
        "Desglose del presupuesto total vigente de 128,74 millones.",
    ],
    "proyecto": {"n": "Puente del Centenario: sustitución de tirantes (SE-30)", "adm": "Ministerio de Transportes (Dirección General de Carreteras)",
                 "importe": 128740000, "tipo": "Presupuesto total vigente de las obras, según el Gobierno", "iva": "IVA no indicado", "fecha": "29-04-2025",
                 "estado": "Certificado 65,45 M€ a esa fecha; sin fecha oficial de fin publicada",
                 "fuente": "Respuesta del Gobierno a la pregunta 184/021860 (Congreso)", "url": CONGRESO},
}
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
    """The whole thing, municipios included; `split` cuts it in the two files."""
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
        "centenario": CENTENARIO,
        "municipios": municipios,
        "_nombres_municipios": {k: v for k, v in sorted(p["nombres"].items(), key=lambda kv: (len(kv[0]), kv[0])) if len(k) <= 2},
    }


def split(doc: dict) -> tuple[dict, dict]:
    """(gasto.json, gasto_municipios.json): the per-town spending lives in its own file."""
    doc = dict(doc)
    municipios, nombres = doc.pop("municipios"), doc.pop("_nombres_municipios")
    m, files = doc["meta"], doc["meta"]["files"]
    att24 = f"Origen de los datos: Ministerio de Hacienda (liquidación de {MUNI_YEAR}; fichero actualizado el {date_dmy(files[str(MUNI_YEAR)])})"
    meta = {"source": m["source"], "attribution": att24, "license": m["license"], "url": m["url"], "file_date": files[str(MUNI_YEAR)],
            "perimetro": m["perimetro"], "magnitud": m["magnitud"], "base": m["base"], "poblacion": m["poblacion"],
            "year": MUNI_YEAR, "counts": {"municipios": m["counts"]["municipios"], "sin_dato": m["counts"]["sin_dato"]}}
    return doc, {"meta": meta, "nombres": nombres, "municipios": municipios}


def build() -> None:
    doc, muni = split(build_doc(load_interim("hacienda_conprel_programas")))
    bad = privacy_violations(doc) + privacy_violations(muni)
    if bad:
        raise AssertionError(f"gasto: possible personal data, not written: {bad[:5]}")
    write_web("gasto.json", doc)
    write_web("gasto_municipios.json", muni)
    s = doc["sevilla"]["por_ano"].get(str(MUNI_YEAR), {})
    print(f"    gasto: {len(muni['municipios'])} town halls for {MUNI_YEAR}; Sevilla {MUNI_YEAR}: total {s.get('total')}, nofin {s.get('nofin')}, "
          f"cuadre {doc['sevilla']['cuadre']['total']}")


def _close(a, b, tol=0.015) -> bool:
    return isinstance(a, (int, float)) and abs(a - b) <= tol


def _check_municipios(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "gasto_municipios.json"
    if not path.exists():
        return [("FAIL", "gasto_municipios.json no construido (gasto.json ya no lleva los municipios: vuelve a construir)")]
    raw = path.read_bytes()
    d = json.loads(raw)
    out: list[tuple[str, str]] = []
    out.append(("PASS" if len(raw) < MAX_BYTES else "FAIL", f"gasto_municipios.json: {len(raw) / 1e6:.2f} MB (limit {MAX_BYTES / 1e6:.0f} MB)"))
    m, mun, nm = d.get("meta") or {}, d.get("municipios") or {}, d.get("nombres") or {}
    bad = [c for c, a in mun.items() if not _close(sum(a["pol"].values()), a["nofin"], 0.05)
           or (a.get("pc") is not None and not a.get("pop"))]
    out.append(("FAIL", f"gasto_municipios.json: municipios con políticas que no suman o per cápita sin población: {bad[:3]}") if bad
               else ("PASS", f"gasto_municipios.json: {len(mun)} municipios, políticas suman el no financiero, sin población el per cápita es null"))
    badc = [c for c in mun if not (len(c) == 5 and c.isdigit())]
    out.append(("FAIL", f"gasto_municipios.json: códigos que no son INE: {badc[:3]}") if badc else ("PASS", "gasto_municipios.json: códigos INE de 5 dígitos"))
    cnt = m.get("counts") or {}
    out.append(("FAIL", f"gasto_municipios.json: meta.counts.municipios {cnt.get('municipios')} != {len(mun)}") if cnt.get("municipios") != len(mun)
               else ("PASS", "gasto_municipios.json: meta.counts cuadra con los municipios"))
    if "Origen de los datos: Ministerio de Hacienda" not in (m.get("attribution") or "") or not m.get("license") or not m.get("file_date") or m.get("year") != MUNI_YEAR:
        out.append(("FAIL", "gasto_municipios.json: meta necesita atribución (Origen de los datos: Ministerio de Hacienda), fecha del fichero, licencia y año"))
    miss = sorted({k for a in mun.values() for k in a["pol"]} - set(nm))
    out.append(("WARN", f"gasto_municipios.json: políticas sin nombre: {miss[:5]}") if miss else ("PASS", "gasto_municipios.json: políticas con nombre"))
    if any(len(k) > 2 for k in nm):
        out.append(("FAIL", "gasto_municipios.json: nombres solo de áreas y políticas (1-2 dígitos)"))
    pv = privacy_violations(d)
    out.append(("FAIL", f"gasto_municipios.json: posibles datos personales {pv[:3]}") if pv else ("PASS", "gasto_municipios.json: estructura sin datos personales (códigos y cifras)"))
    return out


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
    out += _check_municipios(web_dir)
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
    cen = d.get("centenario")
    if cen is not None:
        urls = [x.get("url") for x in cen.get("escalera", []) + cen.get("hitos", []) + [cen.get("proyecto", {})] if x.get("url")]
        hosts = {re.sub(r"^https?://(?:www\.)?([^/]+)/.*$", r"\1", u) for u in urls}
        blob = json.dumps(cen, ensure_ascii=False)
        press = re.search(r"El Español|Europa Press|Andalucía Información|prensa", blob, flags=re.I)
        bad_u = [u for u in urls if not re.match(r"https://(www\.boe\.es|www\.lamoncloa\.gob\.es|www\.congreso\.es|contrataciondelestado\.es)/", u)]
        no_src = [x.get("label") or x.get("fecha") for x in cen.get("escalera", []) + cen.get("hitos", []) if not x.get("fuente") or (x.get("tipo") != "calculo" and "label" in x and not x.get("url")) or ("label" not in x and not x.get("url"))]
        ok = not press and not bad_u and not no_src and len(cen.get("hitos", [])) > 0
        out.append(("PASS", f"gasto.json: centenario solo con fuentes oficiales {sorted(hosts)}, sin prensa") if ok
                   else ("FAIL", f"gasto.json: centenario con prensa ({bool(press)}), URL no oficial {bad_u[:2]} o elementos sin fuente {no_src[:2]}"))
    pv = privacy_violations(d)
    out.append(("FAIL", f"gasto.json: posibles datos personales {pv[:3]}") if pv else ("PASS", "gasto.json: estructura sin datos personales (códigos y cifras)"))
    return out

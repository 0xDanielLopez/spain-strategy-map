"""INE Índice de Precios de Vivienda en Alquiler (IPVA): rent index per municipality (table 59060) and province (59058).

The IPVA is built from tax data (annual). Table 59060 covers the municipalities over 10,000 inhabitants (about 765); table
59058 has the provinces (general index and by building type: only the Total rows are kept). Both are bulk ";" CSVs with the
Spanish number format. The index has base 2015 = 100; it is an index, not euros. The national row comes from 59060 and is the
INE's own figure for Spain. "Variación anual" is the INE annual change in % (kept per municipality).
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo
from .ine import municipal_code, parse_number

MUNI_TABLE = "59060"
PROV_TABLE = "59058"
CSV_URL = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{id}.csv"
TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t={id}"
MUNI_HEADER = ["Municipio", "Tipo de dato", "Periodo", "Total"]
PROV_HEADER = ["Total Nacional", "Provincias", "Tipo de edificación", "Tipo de dato", "Periodo", "Total"]
KINDS = {"Índice": "index", "Variación anual": "variation"}
BASE_YEAR = "2015"
MIN_MUNICIPALITIES = 700


def read_rows(path, header: list[str], table: str):
    """Yield data rows of a bulk CSV after validating its header."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        got = [h.strip() for h in next(rd)]
        if got != header:
            raise ValueError(f"INE table {table}: unexpected header {got!r}, expected {header!r}")
        yield from rd


def parse_municipal(rows):
    """Table 59060 rows -> ({code: {"index": {year: float|None}, "variation": {...}}}, national {same shape})."""
    munis: dict[str, dict[str, dict]] = {}
    national: dict[str, dict] = {}
    for r in rows:
        if len(r) != 4:
            continue
        kind = KINDS.get(r[1].strip())
        if kind is None:
            continue
        value = parse_number(r[3])
        if r[0].strip() == "Total Nacional":
            national.setdefault(kind, {})[r[2].strip()] = value
            continue
        code = municipal_code(r[0])
        if code is not None:
            munis.setdefault(code, {}).setdefault(kind, {})[r[2].strip()] = value
    return munis, national


def parse_provincial(rows):
    """Table 59058 rows -> {province code (2 digits): {"index": {year: float|None}, "variation": {...}}}; building type Total only."""
    provs: dict[str, dict[str, dict]] = {}
    for r in rows:
        if len(r) != 6 or not r[1].strip() or r[2].strip() != "Total":
            continue
        kind = KINDS.get(r[3].strip())
        code = r[1].strip()[:2]
        if kind is None or not code.isdigit():
            continue
        provs.setdefault(code, {}).setdefault(kind, {})[r[4].strip()] = parse_number(r[5])
    return provs


def change_since_base(series: dict | None, year: str, base: str = BASE_YEAR) -> float | None:
    """(index of `year` / index of the base year - 1) x 100, None if either index is missing or the base is not positive."""
    s = series or {}
    a, b = s.get(year), s.get(base)
    if a is None or b is None or b <= 0:
        return None
    return (a / b - 1) * 100


class IneIpva(Source):
    info = SourceInfo(
        id="ine_ipva",
        title="INE: Índice de Precios de Vivienda en Alquiler (IPVA)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=TABLE_URL.format(id=MUNI_TABLE),
        license="Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del "
        "sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización.",
        description="Índice de precios de vivienda en alquiler (base 2015 = 100, a partir de datos tributarios, anual) de los "
        "municipios de más de 10.000 habitantes (tabla 59060), de las provincias (tabla 59058, solo el total) y de España.",
        used_for=["Portada: subida del alquiler desde 2015"],
    )

    def fetch(self, force=False):
        for t in (MUNI_TABLE, PROV_TABLE):
            self.download(CSV_URL.format(id=t), f"{t}.csv", force=force, expect_binary=False)

    def process(self):
        munis, national = parse_municipal(read_rows(self.raw_dir / f"{MUNI_TABLE}.csv", MUNI_HEADER, MUNI_TABLE))
        provs = parse_provincial(read_rows(self.raw_dir / f"{PROV_TABLE}.csv", PROV_HEADER, PROV_TABLE))
        if len(munis) < MIN_MUNICIPALITIES:
            raise ValueError(f"only {len(munis)} municipalities in INE table {MUNI_TABLE} (expected about 765)")
        years = sorted({y for m in munis.values() for y in m.get("index", {})})
        latest = years[-1]
        return {
            "vintage": f"INE: Índice de Precios de Vivienda en Alquiler (base {BASE_YEAR} = 100), hasta {latest}",
            "_files": [f"{MUNI_TABLE}.csv", f"{PROV_TABLE}.csv"],
            "base_year": BASE_YEAR,
            "latest": latest,
            "years": years,
            "tables": {
                MUNI_TABLE: {"title": "Índices por municipio (municipios mayores de 10.000 habitantes)", "url": TABLE_URL.format(id=MUNI_TABLE)},
                PROV_TABLE: {"title": "Índices provinciales: general y por tipo de edificación", "url": TABLE_URL.format(id=PROV_TABLE)},
            },
            "national": national,
            "provinces": provs,
            "municipalities": munis,
            "coverage": {"municipalities": sum(1 for m in munis.values() if (m.get("index") or {}).get(latest) is not None),
                         "provinces": len(provs)},
        }

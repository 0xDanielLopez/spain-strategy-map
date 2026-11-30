"""INE Índice de Precios de Vivienda en Alquiler (IPVA): rent index per municipality (table 59060) and province (59058).

The IPVA is built from tax data (annual). Table 59060 covers the municipalities over 10,000 inhabitants (about 765); table
59058 has the provinces (general index and by building type: only the Total rows are kept). Both are bulk ";" CSVs with the
Spanish number format. The index has base 2015 = 100; it is an index, not euros. The national row comes from 59060 and is the
INE's own figure for Spain. "Variación anual" is the INE annual change in % (kept per municipality).

Table 59061 has the same index by district ("4109101 Sevilla distrito 01": 5-digit municipality code + 2-digit district). Only
the districts of the cities that have a report page (DISTRICT_CITIES) are kept. Each district is compared with ITSELF in 2015
(base 2015 = 100 in every district): the levels of two districts are not comparable, only their rise since 2015 is.
"""

from __future__ import annotations

import csv
import re

from ..core.source import Source, SourceInfo
from .ine import municipal_code, parse_number

MUNI_TABLE = "59060"
PROV_TABLE = "59058"
DISTRICT_TABLE = "59061"
DISTRICT_CITIES = {"41091"}  # cities with a report page (web/ciudad.html): only their districts are kept
CSV_URL = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{id}.csv"
TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t={id}"
MUNI_HEADER = ["Municipio", "Tipo de dato", "Periodo", "Total"]
PROV_HEADER = ["Total Nacional", "Provincias", "Tipo de edificación", "Tipo de dato", "Periodo", "Total"]
DISTRICT_HEADER = ["Total Nacional", "Distritos", "Tipo de dato", "Periodo", "Total"]
DISTRICT_RE = re.compile(r"^(\d{5})(\d{2}) (.+)$")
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


def parse_districts(rows, cities=DISTRICT_CITIES):
    """Table 59061 rows -> {district code (7 digits): {"name", "index": {year: float|None}, "variation": {...}}} for the districts of `cities`.

    The first column is always "Total Nacional"; rows without a district ("Total Nacional" itself) are skipped."""
    out: dict[str, dict] = {}
    for r in rows:
        if len(r) != 5:
            continue
        m = DISTRICT_RE.match(r[1].strip())
        kind = KINDS.get(r[2].strip())
        if not m or kind is None or m.group(1) not in cities:
            continue
        d = out.setdefault(m.group(1) + m.group(2), {"name": m.group(3).strip()})
        d.setdefault(kind, {})[r[3].strip()] = parse_number(r[4])
    return out


def read_districts(cities=DISTRICT_CITIES, path=None) -> dict:
    """The districts of `cities` read from the raw table 59061 (fetching it when missing)."""
    if path is None:
        src = IneIpva()
        path = src.raw_dir / f"{DISTRICT_TABLE}.csv"
        if not path.exists():
            src.fetch()
    return parse_districts(read_rows(path, DISTRICT_HEADER, DISTRICT_TABLE), cities)


def rise_since_base(series: dict | None, year: str, base: str = BASE_YEAR) -> float | None:
    """The rise in % of the index of `year` over the base year (index - 100 when the base is 100), rounded to 1 decimal."""
    v = change_since_base(series, year, base)
    return None if v is None else round(v, 1)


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
        "municipios de más de 10.000 habitantes (tabla 59060), de las provincias (tabla 59058, solo el total) y de España; también los distritos de las ciudades con página de ciudad (tabla 59061).",
        used_for=["Portada: subida del alquiler desde 2015"],
    )

    def fetch(self, force=False):
        for t in (MUNI_TABLE, PROV_TABLE, DISTRICT_TABLE):
            self.download(CSV_URL.format(id=t), f"{t}.csv", force=force, expect_binary=False)

    def process(self):
        munis, national = parse_municipal(read_rows(self.raw_dir / f"{MUNI_TABLE}.csv", MUNI_HEADER, MUNI_TABLE))
        provs = parse_provincial(read_rows(self.raw_dir / f"{PROV_TABLE}.csv", PROV_HEADER, PROV_TABLE))
        districts = parse_districts(read_rows(self.raw_dir / f"{DISTRICT_TABLE}.csv", DISTRICT_HEADER, DISTRICT_TABLE))
        if len(munis) < MIN_MUNICIPALITIES:
            raise ValueError(f"only {len(munis)} municipalities in INE table {MUNI_TABLE} (expected about 765)")
        years = sorted({y for m in munis.values() for y in m.get("index", {})})
        latest = years[-1]
        return {
            "vintage": f"INE: Índice de Precios de Vivienda en Alquiler (base {BASE_YEAR} = 100), hasta {latest}",
            "_files": [f"{MUNI_TABLE}.csv", f"{PROV_TABLE}.csv", f"{DISTRICT_TABLE}.csv"],
            "base_year": BASE_YEAR,
            "latest": latest,
            "years": years,
            "tables": {
                MUNI_TABLE: {"title": "Índices por municipio (municipios mayores de 10.000 habitantes)", "url": TABLE_URL.format(id=MUNI_TABLE)},
                PROV_TABLE: {"title": "Índices provinciales: general y por tipo de edificación", "url": TABLE_URL.format(id=PROV_TABLE)},
                DISTRICT_TABLE: {"title": "Índices por distrito (solo las ciudades con página de ciudad)", "url": TABLE_URL.format(id=DISTRICT_TABLE)},
            },
            "districts": districts,
            "national": national,
            "provinces": provs,
            "municipalities": munis,
            "coverage": {"municipalities": sum(1 for m in munis.values() if (m.get("index") or {}).get(latest) is not None),
                         "provinces": len(provs)},
        }

"""INE migration balance by municipality (Estadística de Migraciones y Cambios de Residencia, table 69767, 2021-2024).

Balance = arrivals minus departures, split into the total, the balance with abroad ("Saldo exterior") and the balance
with the rest of Spain ("Saldo interior"). The national interior balance is 0 by definition. The file is read line by
line; only both sexes are kept.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo
from .ine import municipal_code, parse_number

TABLE = "69767"
CSV_URL = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{id}.csv"
TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t={id}"
HEADER = ["Total Nacional", "Provincias", "Municipios", "Sexo", "Tipo de saldo", "Periodo", "Total"]
KINDS = {"Saldo total": "total", "Saldo exterior": "foreign", "Saldo interior": "interior"}
MIN_MUNICIPALITIES = 8000


def read_rows(path):
    """Stream the rows of the CSV after validating the header."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        got = [h.strip() for h in next(rd)]
        if got != HEADER:
            raise ValueError(f"INE table {TABLE}: unexpected header {got!r}, expected {HEADER!r}")
        yield from rd


def parse_balance(rows):
    """Rows -> ({code: {kind: {year: int|None}}}, {kind: {year: national int|None}}); both sexes only, provinces skipped."""
    munis: dict[str, dict[str, dict[str, int | None]]] = {}
    national: dict[str, dict[str, int | None]] = {}
    for r in rows:
        if len(r) != len(HEADER) or r[3].strip() != "Ambos sexos":
            continue
        kind = KINDS.get(r[4].strip())
        if kind is None:
            continue
        year, value = r[5].strip(), parse_number(r[6])
        if not (r[1].strip() or r[2].strip()):
            national.setdefault(kind, {})[year] = value
            continue
        code = municipal_code(r[2])
        if code is not None:
            munis.setdefault(code, {}).setdefault(kind, {})[year] = value
    return munis, national


def coverage(munis: dict) -> dict:
    """Per kind and year: municipalities with a value and secrets (present but None)."""
    out: dict[str, dict] = {}
    for k in KINDS.values():
        years = sorted({y for m in munis.values() for y in m.get(k, {})})
        out[k] = {y: {"municipalities": sum(1 for m in munis.values() if m.get(k, {}).get(y) is not None),
                      "secret": sum(1 for m in munis.values() if y in m.get(k, {}) and m[k][y] is None)} for y in years}
    return out


class IneBalance(Source):
    info = SourceInfo(
        id="ine_balance",
        title="INE: saldo migratorio por municipio (total, exterior e interior)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=TABLE_URL.format(id=TABLE),
        license="Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del "
        "sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización.",
        description="Saldo migratorio (llegadas menos salidas) de cada municipio, 2021-2024: total, con el extranjero y con el "
        "resto de España (Estadística de Migraciones y Cambios de Residencia, tabla 69767). Solo ambos sexos.",
        used_for=["Portada: saldo migratorio con el resto de España", "Panel del municipio: saldo total, exterior e interior"],
    )

    def fetch(self, force=False):
        self.download(CSV_URL.format(id=TABLE), f"{TABLE}.csv", force=force, expect_binary=False)

    def process(self):
        munis, national = parse_balance(read_rows(self.raw_dir / f"{TABLE}.csv"))
        if len(munis) < MIN_MUNICIPALITIES:
            raise ValueError(f"only {len(munis)} municipalities in INE table {TABLE} (expected about 8,132)")
        years = sorted({y for m in munis.values() for y in m.get("interior", {})})
        return {
            "vintage": f"INE: Estadística de Migraciones y Cambios de Residencia, saldo migratorio {years[0]}-{years[-1]}",
            "_files": [f"{TABLE}.csv"],
            "years": years,
            "tables": {TABLE: {"title": "Estadística de migraciones: saldo migratorio por municipios", "period": ", ".join(years),
                               "url": TABLE_URL.format(id=TABLE)}},
            "national": national,
            "municipalities": dict(sorted(munis.items())),
            "coverage": coverage(munis),
        }

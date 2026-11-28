"""INE Censo anual de población: residents by municipality and five-year age group (table 68535).

Used as the denominator of the unemployment rate: residents aged 15 to 64 on 1 January of the latest year. The age groups
are five-year groups, so 16-64 cannot be rebuilt: the 15 to 19 group starts at 15. The table is a bulk CSV of about 1 GB
(all nationalities and years); it is streamed row by row and only the totals (sex Total, nationality Total) are kept.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo
from .ine import municipal_code, parse_number

TABLE = "68535"
CSV_URL = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{id}.csv"
TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t={id}"
TITLE = "Censo anual de población: población por municipios, sexo, edad (grupos quinquenales) y nacionalidad"
HEADER = ["Total Nacional", "Provincias", "Municipios", "Sexo", "Edad", "Nacionalidad", "Periodo", "Total"]
ALL_AGES = "Todas las edades"
# The ten five-year groups from 15-19 to 60-64: residents aged 15 to 64.
WORKING_AGE = [f"De {a} a {a + 4} años" for a in range(15, 65, 5)]
MIN_MUNICIPALITIES = 8000


def read_rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        got = [h.strip() for h in next(rd)]
        if got != HEADER:
            raise ValueError(f"INE table {TABLE}: unexpected header {got!r}, expected {HEADER!r}")
        yield from rd


def parse(rows) -> dict[str, dict[str, dict]]:
    """Rows -> {code: {period: {"all": int|None, "groups": {label: int|None}}}} for municipal rows, sex and nationality Total."""
    out: dict[str, dict[str, dict]] = {}
    wanted = set(WORKING_AGE) | {ALL_AGES}
    for r in rows:
        if len(r) != 8 or r[3].strip() != "Total" or r[5].strip() != "Total":
            continue
        age = r[4].strip()
        if age not in wanted:
            continue
        code = municipal_code(r[2])
        if code is None:
            continue
        slot = out.setdefault(code, {}).setdefault(r[6].strip(), {"all": None, "groups": {}})
        value = parse_number(r[7])
        if age == ALL_AGES:
            slot["all"] = value
        else:
            slot["groups"][age] = value
    return out


def working_age(slot: dict):
    """Residents aged 15 to 64 of a municipality-period slot; None unless all ten groups have a value."""
    vals = [slot["groups"].get(g) for g in WORKING_AGE]
    return None if any(v is None for v in vals) else sum(vals)


def build_payload(parsed: dict) -> dict:
    """Interim payload for the latest period that has any municipality: {code: {"pop", "pop_15_64"}}."""
    periods = sorted({p for per in parsed.values() for p in per})
    if not periods:
        raise ValueError("INE age table: no municipal rows")
    period = periods[-1]
    munis = {}
    for code in sorted(parsed):
        slot = parsed[code].get(period)
        if slot is not None:
            munis[code] = {"pop": slot["all"], "pop_15_64": working_age(slot)}
    return {"period": period, "municipalities": munis}


class IneAge(Source):
    info = SourceInfo(
        id="ine_age",
        title="INE: población por municipio y grupo de edad (Censo anual)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=TABLE_URL.format(id=TABLE),
        license="Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del "
        "sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización.",
        description="Residentes de cada municipio por grupos quinquenales de edad a 1 de enero de la última cifra del "
        "Censo anual de población (tabla 68535). Solo se guarda el total de 15 a 64 años y el total de residentes.",
        used_for=["Denominador del paro registrado (población de 15 a 64 años)"],
    )

    def fetch(self, force=False):
        self.download(CSV_URL.format(id=TABLE), f"{TABLE}.csv", force=force, expect_binary=True)

    def process(self):
        payload = build_payload(parse(read_rows(self.raw_dir / f"{TABLE}.csv")))
        n = len(payload["municipalities"])
        if n < MIN_MUNICIPALITIES:
            raise ValueError(f"only {n} municipalities in INE table {TABLE} (expected about 8,100)")
        payload["vintage"] = f"INE: Censo anual de población {payload['period']} por grupos de edad"
        payload["_files"] = [f"{TABLE}.csv"]
        payload["table"] = {"id": TABLE, "title": TITLE, "period": payload["period"], "url": TABLE_URL.format(id=TABLE)}
        return payload

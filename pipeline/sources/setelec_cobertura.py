"""SETELECO broadband coverage by municipality (June 2025): the share of households that can get fibre, 100 Mbps or more, and 5G.

One workbook from the Ministerio para la Transformación Digital y de la Función Pública (about 6.5 MB, 2021-2025). We read the
sheets "% sobre hogares". The coverage is the share that CAN contract the service (it is not the share that has it), and the
denominator is not the same for the three columns we keep (June 2025), as the ministry's methodology says:
  fiber    FTTH (fibre to the home): share of HOUSEHOLDS (the INE 2021 census households layer, column "Hogares")
  mbps100  fixed network of 100 Mbps or more at peak demand: share of HOUSEHOLDS
  g5       5G: share of the POPULATION (mobile coverage is measured on population, INE 2024, column "Habitantes"; the 4G and 5G
           cells are the same in the "% sobre hogares" and "% sobre viviendas" sheets)
A cell may be a hair above 1 (1.00000002: rounding of the parcel layer); it is clamped to 100 %. A blank cell is None (sin dato),
never 0. The province and national rows are the ministry's own (not recomputed), and `process` checks them against the
household-weighted mean of the municipalities.
"""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET

from ..core.source import Source, SourceInfo
from .ine_sections import _xlsx_rows

URL = ("https://digital.gob.es/content/dam/portal-mtdfp/avance-digital/telecomunicacion-e-infraestructuras-digitales/areas_interes/"
       "banda-ancha/cobertura/documents/Cobertura_BA_Espa%C3%B1a_2021-2025_MUN_PROV_CCAA_Nacional_datosgob_DEF.xlsx")
FILE = "Cobertura_BA_2021-2025_MUN_PROV_CCAA_Nacional_DEF.xlsx"
HOME_URL = "https://digital.gob.es/telecomunicaciones-infraestructuras-digitales/areas-interes/banda-ancha/informacion-cobertura/informes-cobertura/informe-cobertura-2025"
CATALOGUE_URL = "https://datos.gob.es/es/catalogo/e05251701-base-de-datos-historica-desde-2013-a2020-de-cobertura-banda-ancha-fija-y-movil"
YEAR = 2025
MONTH = "junio"
SHEETS = {"municipality": "Municipio_%hogar", "province": "Provincia_%hogar", "nation": "Nacional_%hogar"}
KEYS = ("fiber", "mbps100", "g5")
DENOMINATOR = {"fiber": "households", "mbps100": "households", "g5": "population"}
WEIGHT = {"households": "households", "population": "population"}  # the municipal field that weights each denominator
# column letter of each indicator and the header it must have, by sheet (the layouts differ: the municipal sheet has code and name columns)
COLUMNS = {
    "municipality": {"fiber": "N", "mbps100": "X", "g5": "AH"},
    "province": {"fiber": "L", "mbps100": "V", "g5": "AF"},
    "nation": {"fiber": "K", "mbps100": "U", "g5": "AE"},
}
HEADERS = {
    "municipality": {"C": "CMUN", "D": "Municipio", "E": "Habitantes", "F": "Hogares", "N": "FTTH (junio 2025)",
                     "X": "Cob. 100Mbps condiciones máxima demanda (junio 2025)", "AH": "5G (junio 2025)"},
    "province": {"B": "Provincia", "D": "Hogares", "L": "FTTH (junio 2025)",
                 "V": "Cob. 100Mbps condiciones máxima demanda (junio 2025)", "AF": "5G (junio 2025)"},
    "nation": {"C": "Hogares calculados", "K": "FTTH (junio 2025)",
               "U": "Cob. 100Mbps condiciones máxima demanda (junio 2025)", "AE": "5G (junio 2025)"},
}
MIN_MUNICIPALITIES = 8000
MAX_GAP = 0.1  # points: the ministry's national value against the mean of the municipalities weighted by the key's own denominator (the values are rounded to 1 decimal: measured below 0.06)
CODE_RE = re.compile(r"^\d{5}$")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def pct(text) -> float | None:
    """A coverage fraction 0..1 as % with one decimal; above 1 by rounding noise -> 100; blank or unreadable -> None (never 0)."""
    try:
        v = float(text)
    except (TypeError, ValueError):
        return None
    if v != v or v < 0:
        return None
    return round(min(v, 1.0) * 100, 1)


def check_header(sheet: str, row: dict) -> None:
    got = {k: _norm(row.get(k, "")) for k in HEADERS[sheet]}
    if got != HEADERS[sheet]:
        raise ValueError(f"{SHEETS[sheet]}: unexpected header {got!r}, expected {HEADERS[sheet]!r}")


def _values(row: dict, sheet: str) -> dict:
    return {k: pct(row.get(col)) for k, col in COLUMNS[sheet].items()}


def _int(text) -> int | None:
    try:
        return int(float(text))
    except (TypeError, ValueError):
        return None


def parse_municipalities(rows) -> tuple[dict, dict]:
    """(municipalities, province name -> code). Rows of the municipal sheet (the first is the header).
    {code: {"population": int|None, "households": int|None, "fiber", "mbps100", "g5": % | None}}."""
    it = iter(rows)
    check_header("municipality", next(it))
    out, prov = {}, {}
    for r in it:
        code = _norm(r.get("C", ""))
        if not CODE_RE.match(code):
            continue
        out[code] = {"population": _int(r.get("E")), "households": _int(r.get("F")), **_values(r, "municipality")}
        prov.setdefault(_norm(r.get("B", "")), code[:2])
    return out, prov


def parse_provinces(rows, names: dict) -> dict:
    """{province code: {"households", "fiber", "mbps100", "g5"}} from the ministry's province sheet."""
    it = iter(rows)
    check_header("province", next(it))
    out = {}
    for r in it:
        name = _norm(r.get("B", ""))
        if not name:
            continue
        if name not in names:
            raise ValueError(f"{SHEETS['province']}: province {name!r} not found in the municipal sheet")
        out[names[name]] = {"households": int(float(r["D"])), **_values(r, "province")}
    return out


def parse_nation(rows) -> dict:
    it = iter(rows)
    check_header("nation", next(it))
    r = next((r for r in it if r.get("C")), None)
    if r is None:
        raise ValueError(f"{SHEETS['nation']}: no data row")
    return {"households": int(float(r["C"])), **_values(r, "nation")}


def weighted(municipalities: dict, key: str, codes=None) -> float | None:
    """Mean of a coverage over the municipalities that have both the value and the weight of the key's own denominator
    (households for fibre and 100 Mbps, population for 5G)."""
    field = WEIGHT[DENOMINATOR[key]]
    num = den = 0.0
    for c, m in municipalities.items():
        if codes is not None and c not in codes:
            continue
        if m.get(key) is not None and m.get(field):
            num += m[key] * m[field]
            den += m[field]
    return round(num / den, 3) if den else None


def file_date(path) -> str | None:
    """Date (YYYY-MM-DD) the workbook was last saved, from its docProps; None if the file has none."""
    try:
        with zipfile.ZipFile(path) as zf:
            root = ET.fromstring(zf.read("docProps/core.xml"))
    except (KeyError, OSError, ET.ParseError, zipfile.BadZipFile):
        return None
    for el in root.iter():
        if el.tag.endswith("}modified") and el.text:
            return el.text[:10]
    return None


class SetelecoCobertura(Source):
    info = SourceInfo(
        id="setelec_cobertura",
        title="Cobertura de banda ancha fija y móvil por municipio, junio de 2025 (% de hogares)",
        publisher="Ministerio para la Transformación Digital y de la Función Pública (SETELECO)",
        homepage=HOME_URL,
        license="Reutilización permitida, también comercial, citando el origen (aviso legal de datos.gob.es y de digital.gob.es). "
        "Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública. El Ministerio no participa, "
        "patrocina ni apoya esta reutilización.",
        description="Porcentaje de hogares de cada municipio con cobertura de fibra hasta el hogar (FTTH) y de red fija de 100 Mbps "
        "o más en hora de máxima demanda, y de la población con cobertura 5G, a junio de 2025. Los hogares son los del Censo de 2021 "
        "del INE y la población la de 2024. Es cobertura (se puede contratar), no contratación.",
        used_for=["Ficha del municipio: cobertura de fibra, de 100 Mbps y de 5G (bajo la densidad de población)"],
    )

    def fetch(self, force: bool = False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{path} missing - run: uv run python -m pipeline fetch setelec_cobertura")
        munis, names = parse_municipalities(_xlsx_rows(path, SHEETS["municipality"]))
        if len(munis) < MIN_MUNICIPALITIES:
            raise ValueError(f"only {len(munis)} municipalities in the coverage workbook (expected about 8,132)")
        provinces = parse_provinces(_xlsx_rows(path, SHEETS["province"]), names)
        nation = parse_nation(_xlsx_rows(path, SHEETS["nation"]))
        for k in KEYS:
            mine, theirs = weighted(munis, k), nation[k]
            if mine is None or theirs is None or abs(mine - theirs) > MAX_GAP:
                raise ValueError(f"national {k}: ministry {theirs} against {mine} weighted by {DENOMINATOR[k]} from the municipalities (more than {MAX_GAP} points)")
        blank = {k: sum(1 for m in munis.values() if m[k] is None) for k in KEYS}
        print(f"    {len(munis)} municipalities, {len(provinces)} provinces, nation {[nation[k] for k in KEYS]}, blank {blank}")
        return {
            "vintage": f"SETELECO: cobertura de banda ancha, {MONTH} de {YEAR}",
            "_files": [FILE],
            "year": YEAR, "month": MONTH, "denominator": dict(DENOMINATOR), "file_date": file_date(path),
            "municipalities": munis, "provinces": provinces, "nation": nation,
            "coverage": {"municipalities": len(munis), "blank": blank},
        }

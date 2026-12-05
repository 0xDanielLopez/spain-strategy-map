"""Social Security affiliates by municipality (last day of the month, latest month published).

One XLSX per month from the Seguridad Social statistics ("Datos Municipios. Último día del mes", "Total Afiliados por
Régimen", about 0.5 MB): a row per municipality (INE code + name) with the number of workers registered ("en alta") on the
last day of the month in six regimes and the total, plus a "NO DISTRIBUIDOS" row and a "PROVINCIAL" row per province and a
"NACIONAL" row. What the file says and does not say:
  - It counts affiliations (workers registered in the system), not people living in the municipality. The file does NOT say
    whether a worker is placed by the municipality of the workplace or by the residence, so we never divide it by the
    population and never call it "empleo en el municipio".
  - Statistical secrecy: a cell with 1 to 4 workers is written " <5" (no figure, never 0). A total written ">=1.014" is a lower
    bound: it adds the cells that have a figure and 1 for each hidden cell (the dot is the thousands separator).
    A total without ">=" is exact.
  - "NO DISTRIBUIDOS" (workers the file does not place in a municipality, it includes the non-professional carers) counts in
    the provincial and national rows, not in any municipality.
Regimes: Reg. General (without the agrarian and household special systems), R. G.-S.E. Agrario, R. G.-S.E. Hogar, R. E. del Mar,
R. E. Trabajadores Autónomos, R. E. Minería del Carbón.
"""

from __future__ import annotations

import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

from ..core import fetch
from ..core.source import Source, SourceInfo
from .ine_sections import _xlsx_rows

PAGE = ("https://www.seg-social.es/wps/portal/wss/internet/EstadisticasPresupuestosEstudios/Estadisticas/EST8/EST10/EST305/"
        "c43ad8ea-fe79-4329-ac8e-e5758f3c4d7a/6609c55f-65e4-4e64-b1ab-8917fce27a84")
DOWNLOAD = "https://www.seg-social.es/descarga/es/{name}"
SHEET = "ParaExportar"
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
HEADER = {"A": "PROVINCIA", "B": "MUNICIPIO", "C": "TRAB", "D": "Reg. General(1)", "E": "R. G.- S.E.Agrario", "F": "R. G.- S.E.Hogar",
          "G": "R. E. MAR", "H": "R. E. T. Autónomos", "I": "R. E. M. Carbón", "J": "TOTAL"}
KEYS = {"general": "D", "agrarian": "E", "household": "F", "sea": "G", "self": "H", "coal": "I"}
MUN_RE = re.compile(r"^(\d{5}) (.+)$")
PROV_RE = re.compile(r"^(\d{2}) ")
DATE_RE = re.compile(r"FECHA DE DATOS:\s*([A-ZÁÉÍÓÚ]+) DE (\d{4})", re.I)
LINK_RE = re.compile(r'name="(Muni\w+)">\s*\w+</a>\s*([A-Za-zÁÉÍÓÚáéíóú]+) (\d{4})')
MIN_MUNICIPALITIES = 8000
# The file still uses the pre-merger codes of two municipalities that merged (INE 15902 Oza-Cesuras, 36902 Cerdedo-Cotobade) and,
# for two more, a code that is not the INE one (same name, found by name): the map uses the INE code.
MERGED = {"15902": ("15026", "15063"), "36902": ("36011", "36012")}
ALIASES = {"13099": "13903", "36062": "36901"}  # Arenales de San Gregorio, A Illa de Arousa


def _norm(text) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def parse_cell(text):
    """A regime cell: digits -> int; "<5" (1 to 4 workers) and blanks -> None, never 0. Anything else is an error."""
    t = _norm(text)
    if t in ("", "<5"):
        return None
    if not t.isdigit():
        raise ValueError(f"unexpected affiliates cell {text!r}")
    return int(t)


def parse_total(text) -> tuple[int, bool]:
    """(number, exact). ">=1.014" is (1014, False): a lower bound, the hidden cells count 1 each. The dot is the thousands separator."""
    t = _norm(text)
    exact = not t.startswith(">=")
    digits = t.removeprefix(">=").replace(".", "")
    if not digits.isdigit():
        raise ValueError(f"unexpected affiliates total {text!r}")
    return int(digits), exact


def check_header(row: dict) -> None:
    got = {k: _norm(row.get(k, "")) for k in HEADER}
    if got != HEADER:
        raise ValueError(f"affiliates: unexpected header {got!r}, expected {HEADER!r}")


def _regimes(r: dict) -> dict:
    return {k: parse_cell(r.get(col)) for k, col in KEYS.items()}


def parse_rows(rows) -> dict:
    """The rows of the sheet -> {"period": (month name, year), "municipalities", "undistributed", "provincial", "nation"}.
    municipalities: {code: {"name", "total", "exact", regimes...}}; undistributed and provincial: {province code: {...}};
    nation: {"total", regimes...} (the national row has exact figures)."""
    it = iter(rows)
    first = next(it)
    m = DATE_RE.search(_norm(first.get("A", "")))
    if not m:
        raise ValueError(f"affiliates: no 'FECHA DE DATOS' line, got {first!r}")
    period = (m.group(1).lower(), int(m.group(2)))
    check_header(next(it))
    muni, und, prov, nation = {}, {}, {}, None
    for r in it:
        a, b = _norm(r.get("A", "")), _norm(r.get("B", ""))
        if a == "NACIONAL":
            total, exact = parse_total(r.get("J"))
            nation = {"total": total, "exact": exact, **_regimes(r)}
            continue
        if r.get("C") is None or _norm(r.get("C")) != "TRAB.":
            continue  # notes at the foot
        total, exact = parse_total(r.get("J"))
        row = {"total": total, "exact": exact, **_regimes(r)}
        mm = MUN_RE.match(b)
        pp = PROV_RE.match(a)
        if mm:
            muni[mm.group(1)] = {"name": mm.group(2), **row}
        elif pp and b.startswith("NO DISTRIBUIDOS"):
            und[pp.group(1)] = row
        elif pp and b == "PROVINCIAL":
            prov[pp.group(1)] = row
        else:
            raise ValueError(f"affiliates: unexpected row {a!r} / {b!r}")
    if nation is None:
        raise ValueError("affiliates: no NACIONAL row")
    return {"period": period, "municipalities": muni, "undistributed": und, "provincial": prov, "nation": nation}


def verify(d: dict) -> None:
    """Internal consistency of one file; raises ValueError. A municipal total is the sum of the cells with a figure (exact when no
    cell is hidden), the provincial rows add up to the national one, and the municipalities plus the undistributed rows never
    exceed their province (the difference is the hidden cells, at most 4 workers each)."""
    for code, r in d["municipalities"].items():
        s = sum(r[k] or 0 for k in KEYS)
        hidden = sum(1 for k in KEYS if r[k] is None)
        if r["exact"] and (hidden or s != r["total"]):
            raise ValueError(f"affiliates {code}: exact total {r['total']} against cells {s} with {hidden} hidden")
        if not r["exact"] and s + hidden != r["total"]:  # each hidden cell holds at least 1 worker
            raise ValueError(f"affiliates {code}: lower bound {r['total']} is not the cells with a figure ({s}) plus 1 per hidden cell ({hidden})")
    nat = d["nation"]
    if sum(r["total"] for r in d["provincial"].values()) != nat["total"]:
        raise ValueError("affiliates: the provincial totals do not add up to the national one")
    for p, pr in d["provincial"].items():
        rows = [r for c, r in d["municipalities"].items() if c[:2] == p] + ([d["undistributed"][p]] if p in d["undistributed"] else [])
        low = sum(r["total"] for r in rows)
        room = 3 * sum(1 for r in rows for k in KEYS if r[k] is None)  # a hidden cell counted 1 can hold up to 4
        if not low <= pr["total"] <= low + room:
            raise ValueError(f"affiliates province {p}: municipalities and undistributed {low} (room {room}) against the provincial row {pr['total']}")


def to_ine_codes(muni: dict) -> dict:
    """A copy of the municipalities with the INE codes: aliases renamed, merged ones summed (a sum is exact only if every part is
    exact, and a regime is None as soon as one part has it hidden). Codes the map does not have are left as they are."""
    out = {ALIASES.get(c, c): dict(r) for c, r in muni.items()}
    for new, olds in MERGED.items():
        if not all(o in out for o in olds):
            continue
        parts = [out.pop(o) for o in olds]
        merged = {"name": " + ".join(p["name"] for p in parts), "total": sum(p["total"] for p in parts), "exact": all(p["exact"] for p in parts)}
        for k in KEYS:
            merged[k] = None if any(p[k] is None for p in parts) else sum(p[k] for p in parts)
        out[new] = merged
    return out


def latest_link(html: str) -> tuple[str, str, int]:
    """(download name, month, year) of the first (newest) row of the page's table of monthly files."""
    m = LINK_RE.search(html)
    if not m:
        raise ValueError("affiliates: no monthly file found in the statistics page")
    month = m.group(2).lower()
    if month not in MONTHS:
        raise ValueError(f"affiliates: unknown month {m.group(2)!r}")
    return m.group(1), month, int(m.group(3))


def rel_name(month: str, year: int) -> str:
    return f"afiliados_municipios_{year}{MONTHS.index(month) + 1:02d}.xlsx"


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


class SsAfiliados(Source):
    info = SourceInfo(
        id="ss_afiliados",
        title="Seguridad Social: afiliados por municipio y régimen (último día del mes)",
        publisher="Seguridad Social (Ministerio de Inclusión, Seguridad Social y Migraciones)",
        homepage=PAGE,
        license="Reutilización permitida, también comercial, con tres condiciones (aviso legal de seg-social.es): citar la fuente, "
        "mencionar la fecha de la última actualización y no alterar el contenido de la información.",
        description="Trabajadores afiliados en alta el último día del mes en cada municipio, por régimen (general, agrario, hogar, "
        "mar, autónomos, carbón) y en total. La Seguridad Social oculta con \"<5\" las cifras de 1 a 4 personas: salen sin dato, "
        "nunca con 0, y un total con \">=\" es un mínimo. El fichero no dice si el municipio es el del centro de trabajo o el de "
        "residencia: no es una tasa de empleo de los vecinos. Los no distribuidos (cuidadores no profesionales y otros) no están en ningún municipio.",
        used_for=["Ficha del municipio: afiliados a la Seguridad Social, régimen general y autónomos (bajo el paro registrado)"],
    )

    def _cached(self):
        return sorted(self.raw_dir.glob("afiliados_municipios_*.xlsx"))

    def fetch(self, force: bool = False):
        if self.offline and self._cached():
            return
        with urllib.request.urlopen(fetch._request(PAGE), timeout=60) as r:
            html = r.read().decode("utf-8", "replace")
        name, month, year = latest_link(html)
        self.download(DOWNLOAD.format(name=name), rel_name(month, year), force=force, expect_binary=True)

    def process(self) -> dict:
        files = self._cached()
        if not files:
            raise FileNotFoundError("no affiliates file in data/raw/ss_afiliados - run: uv run python -m pipeline fetch ss_afiliados")
        path = files[-1]
        d = parse_rows(_xlsx_rows(path, SHEET))
        month, year = d["period"]
        if path.name != rel_name(month, year):
            raise ValueError(f"{path.name}: the file says {month} {year}")
        if len(d["municipalities"]) < MIN_MUNICIPALITIES:
            raise ValueError(f"only {len(d['municipalities'])} municipalities in the affiliates file (expected about 8,125)")
        verify(d)
        exact = sum(1 for r in d["municipalities"].values() if r["exact"])
        muni = to_ine_codes(d["municipalities"])
        print(f"    {len(d['municipalities'])} municipalities ({exact} with an exact total), nation {d['nation']['total']}, {month} {year}")
        return {
            "vintage": f"Seguridad Social: afiliados por municipio, {month} de {year}",
            "_files": [path.name], "year": year, "month": month, "file_date": file_date(path),
            "municipalities": muni, "undistributed": d["undistributed"], "provincial": d["provincial"],
            "nation": d["nation"], "coverage": {"municipalities": len(d["municipalities"]), "exact_total": exact},
        }

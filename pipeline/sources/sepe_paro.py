"""SEPE registered unemployment ("paro registrado") per municipality and month (datos abiertos del SEPE).

One CSV per calendar year (ISO-8859-1, separator ";", CRLF, a title line above the header), one row per municipality
and month, with the INE 5-digit municipality code. This source fetches the newest year the SEPE has published and the
year before it (for a 12-month comparison) and keeps per municipality only counts: the monthly total and, for the
latest month, the split by sex and by sector. The file has no personal data.

Statistical secrecy: the SEPE writes "<5" in a cell with 1 to 4 people. That is "no figure", never 0: it becomes None.
A real 0 is written "0". The sex and sector splits are None as soon as one of their cells is "<5" (a partial sum would
understate the count). The monthly files of the current year grow by one month at a time: `fetch --force` refreshes them.
"""

from __future__ import annotations

import csv
import re
import urllib.error
import urllib.request
from datetime import date

from ..core import fetch
from ..core.source import Source, SourceInfo

URL = "https://sede.sepe.gob.es/es/portaltrabaja/resources/sede/datos_abiertos/datos/Paro_por_municipios_{year}_csv.csv"
LEGAL_URL = "https://sede.sepe.gob.es/portalSede/datos-abiertos/aviso-legal.html"
ENCODING = "iso-8859-1"
HEADER = [
    "Código mes", "mes", "Código de CA", "Comunidad Autónoma", "Codigo Provincia", "Provincia", "Codigo Municipio",
    "Municipio", "total Paro Registrado", "Paro hombre edad < 25", "Paro hombre edad 25 -45", "Paro hombre edad >=45",
    "Paro mujer edad < 25", "Paro mujer edad 25 -45", "Paro mujer edad >=45", "Paro Agricultura", "Paro Industria",
    "Paro Construcción", "Paro Servicios", "Paro Sin empleo Anterior",
]
MEN = (9, 10, 11)
WOMEN = (12, 13, 14)
SECTORS = {"agriculture": 15, "industry": 16, "construction": 17, "services": 18, "no_previous_job": 19}
MONTH_RE = re.compile(r"^(\d{4})(0[1-9]|1[0-2])$")
CODE_RE = re.compile(r"^\d{5}$")
MIN_MUNICIPALITIES = 8000
# The SEPE still publishes the two municipalities that merged in 2013 and 2016 under their old codes, and the merged code
# (INE 15902 Oza-Cesuras, 36902 Cerdedo-Cotobade) is missing or a false 0. Merged code -> the old codes that add up to it.
MERGED = {"15902": ("15026", "15063"), "36902": ("36011", "36012")}


def parse_count(text: str):
    """Integer cell -> int; "<5" (statistical secrecy) and blanks -> None. Anything else is an error."""
    t = (text or "").strip()
    if t in ("", "<5"):
        return None
    if not t.isdigit():
        raise ValueError(f"unexpected unemployment cell {text!r}")
    return int(t)


def read_rows(path):
    """Yield the data rows (20 cells) of a yearly CSV after validating the header (line 2, below a title line)."""
    with open(path, encoding=ENCODING, newline="") as f:
        rd = csv.reader(f, delimiter=";")
        next(rd)  # title line
        got = [h.strip() for h in next(rd)]
        if got != [h.strip() for h in HEADER]:
            raise ValueError(f"SEPE paro: unexpected header {got!r}")
        for r in rd:
            if r and any(c.strip() for c in r):
                yield r


def _sum_or_none(cells: list):
    return None if any(c is None for c in cells) else sum(cells)


def parse(rows):
    """Rows -> ({code: {month: total|None}}, {code: {month: detail}}, {month: label}).

    `detail` = {"men", "women", "sectors"} of that row (sums are None when a cell is secret). Only municipal codes of
    5 digits are kept; a row with a bad month or width is an error.
    """
    totals: dict[str, dict[str, int | None]] = {}
    details: dict[str, dict[str, dict]] = {}
    labels: dict[str, str] = {}
    for r in rows:
        if len(r) != len(HEADER):
            raise ValueError(f"SEPE paro: row with {len(r)} cells, expected {len(HEADER)}")
        month, code = r[0].strip(), r[6].strip()
        if not MONTH_RE.match(month):
            raise ValueError(f"SEPE paro: bad month code {month!r}")
        if not CODE_RE.match(code):
            continue
        labels[month] = r[1].strip()
        cells = [parse_count(c) if i >= 8 else None for i, c in enumerate(r)]
        totals.setdefault(code, {})[month] = cells[8]
        details.setdefault(code, {})[month] = {
            "men": _sum_or_none([cells[i] for i in MEN]),
            "women": _sum_or_none([cells[i] for i in WOMEN]),
            "sectors": {k: cells[i] for k, i in SECTORS.items()},
        }
    return totals, details, labels


def _add(values: list):
    return None if any(v is None for v in values) else sum(values)


def merge_municipalities(totals: dict, details: dict, merged: dict = MERGED) -> None:
    """Replace each merged municipality by the sum of its old codes (in place). A month where one of the parts is secret
    (None) is None for the merged one; a part missing in a month leaves that month out. The old codes are dropped."""
    for new, olds in merged.items():
        if not all(o in totals for o in olds):
            continue
        months = set.intersection(*(set(totals[o]) for o in olds))
        totals[new] = {m: _add([totals[o][m] for o in olds]) for m in sorted(months)}
        details[new] = {}
        for m in sorted(months):
            ds = [details[o][m] for o in olds]
            details[new][m] = {
                "men": _add([d["men"] for d in ds]), "women": _add([d["women"] for d in ds]),
                "sectors": {k: _add([d["sectors"][k] for d in ds]) for k in SECTORS},
            }
        for o in olds:
            del totals[o], details[o]


def build_payload(totals: dict, details: dict, labels: dict) -> dict:
    """Interim payload: monthly totals for every month, detail only for the latest month, national sums and coverage."""
    months = sorted(labels)
    if not months:
        raise ValueError("SEPE paro: no rows")
    latest = months[-1]
    year_ago = f"{int(latest[:4]) - 1}{latest[4:]}"
    munis = {}
    for code in sorted(totals):
        t = totals[code]
        d = details[code].get(latest) or {}
        munis[code] = {"months": {m: t.get(m) for m in months}, "latest": d or None}
    national = {}
    for m in months:
        vals = [t.get(m) for t in totals.values() if m in t]
        national[m] = {"sum": sum(v for v in vals if v is not None), "municipalities": len(vals),
                       "secret": sum(1 for v in vals if v is None)}
    return {
        "latest": latest, "latest_label": labels[latest], "year_ago": year_ago if year_ago in labels else None,
        "months": months, "labels": labels, "municipalities": munis, "national": national,
        "note": "National sums add the municipalities with a figure; municipalities with 1 to 4 people (\"<5\") have no "
                "figure (None), so the sum is a little below the true total.",
    }


def year_served(url: str, timeout: int = 30) -> bool:
    """True if the SEPE serves a data file at `url`. The SEPE answers a missing year with HEAD 404 but a ranged GET 206
    with a text/html JS redirect page, so `fetch.url_exists` says yes for every year: a text/html answer is "missing"."""
    if not fetch.url_exists(url, timeout):
        return False
    try:
        with urllib.request.urlopen(fetch._request(url, "GET", {"Range": "bytes=0-0"}), timeout=timeout) as r:
            return r.status in (200, 206) and "html" not in (r.headers.get("Content-Type") or "").lower()
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return False


def years_to_fetch(offline: bool, cached: list[int], today: date | None = None) -> list[int]:
    """[previous year, latest year]. Online: this calendar year if the SEPE already serves it, else last year. Offline:
    the two newest cached years."""
    if offline:
        ys = sorted(cached)[-2:]
        if not ys:
            raise FileNotFoundError("no SEPE paro file cached")
        return ys if len(ys) == 2 else [ys[0] - 1, ys[0]]
    y = (today or date.today()).year
    if not year_served(URL.format(year=y)):
        y -= 1
    return [y - 1, y]


class SepeParo(Source):
    info = SourceInfo(
        id="sepe_paro",
        title="SEPE: paro registrado por municipios",
        publisher="Servicio Público de Empleo Estatal (SEPE)",
        homepage="https://sede.sepe.gob.es/portalSede/datos-abiertos/",
        license="Reutilización permitida, también con fines comerciales (aviso legal de datos abiertos del SEPE, Real "
        "Decreto 1495/2011). Condiciones: no desnaturalizar el sentido de la información; citar la fuente (\"Origen de los "
        "datos: Servicio Público de Empleo Estatal\"); mencionar la fecha de la última actualización; no sugerir que el "
        "SEPE participa, patrocina o apoya la reutilización. " + LEGAL_URL,
        description="Personas demandantes de empleo en paro registrado en cada municipio y mes, y para el último mes el "
        "reparto por sexo y por sector. El SEPE oculta con \"<5\" las cifras de 1 a 4 personas: esos municipios salen "
        "sin dato, nunca con 0. Sin datos personales.",
        used_for=["Mapa: lente de paro registrado", "Portada: indicador de paro", "Ficha de cada municipio"],
    )

    def _cached_years(self) -> list[int]:
        return sorted(int(p.stem.rsplit("_", 1)[1]) for p in self.raw_dir.glob("paro_*.csv"))

    def fetch(self, force=False):
        for y in years_to_fetch(self.offline, self._cached_years()):
            self.download(URL.format(year=y), f"paro_{y}.csv", force=force, expect_binary=True)

    def process(self):
        years = self._cached_years()[-2:]
        if not years:
            raise FileNotFoundError("no SEPE paro file in data/raw/sepe_paro (run fetch)")
        totals: dict[str, dict] = {}
        details: dict[str, dict] = {}
        labels: dict[str, str] = {}
        for y in years:
            t, d, lb = parse(read_rows(self.raw_dir / f"paro_{y}.csv"))
            labels.update(lb)
            for code in t:
                totals.setdefault(code, {}).update(t[code])
                details.setdefault(code, {}).update(d[code])
        merge_municipalities(totals, details)
        payload = build_payload(totals, details, labels)
        if len(payload["municipalities"]) < MIN_MUNICIPALITIES:
            raise ValueError(f"only {len(payload['municipalities'])} municipalities in the SEPE files (expected about 8,100)")
        payload["vintage"] = f"SEPE: paro registrado de {payload['latest_label'].lower()}"
        payload["_files"] = [f"paro_{y}.csv" for y in years]
        return payload

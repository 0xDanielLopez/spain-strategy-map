"""Deuda viva of the town halls at 31 December, Ministerio de Hacienda (Central de Información, "Deuda viva de las entidades locales").

One workbook per year with every ayuntamiento (about 8,130 rows), amounts in MILES de euros. The links are not predictable (the file
names change from year to year), so `fetch` reads them from the index page `DeudaViva.aspx` and keeps the "ayuntamientos" workbook
of each year. Years 2017-2020 are published as legacy `.xls` (and 2016 as a lone `.xlsx` before them): the repository reads only
`.xlsx` with the standard library (no new dependency), so the series starts at the first year of the unbroken `.xlsx` run, 2021.

Sheet "Datos": header row with "Código Provincia" (D), "Código Municipio" (F) and "Deuda viva ..." (H). INE code = province (2) +
municipality (3). The rows "Diferencias de conciliacion con el Banco de España" and "TOTAL" are not municipalities and are skipped
(the TOTAL is only used to check that the municipal rows add up). 0 is a real value here (a town hall with no debt, "Sin deuda");
an empty cell is None (no figure), never 0. Nothing about people: public bodies and amounts only. Standard library only.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path

from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text, load_interim
from .ine_sections import _xlsx_rows

PAGE_URL = "https://www.hacienda.gob.es/es-ES/CDI/Paginas/SistemasFinanciacionDeuda/InformacionEELLs/DeudaViva.aspx"
SITE = "https://www.hacienda.gob.es"
LEGAL_URL = "https://www.hacienda.gob.es/es-ES/Paginas/Avisolegal.aspx"
ATTRIBUTION = "Origen de los datos: Ministerio de Hacienda"
FIRST_YEAR = 2021  # first year of the unbroken .xlsx run (2017-2020 are .xls, see the module docstring)
SHEET = "Datos"
HREF_RE = re.compile(r'href="([^"]*/informacioneells/(\d{4})/[^"]*deuda[-_ ]viva[-_ ]ayuntamientos[^"]*\.(xlsx?))"', re.I)
HEADER = {"D": "Código Provincia", "F": "Código Municipio"}
EUR_PER_MILE = 1000
LAST_MODIFIED_FILE = "last_modified.json"


def date_dmy(iso: str | None) -> str:
    """'2026-06-30' -> '30-06-2026'; None -> 'fecha desconocida'."""
    return f"{iso[8:10]}-{iso[5:7]}-{iso[:4]}" if iso else "fecha desconocida"


def _plain(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def discover_links(html: str) -> dict[int, str]:
    """{year: absolute URL of the town-hall workbook} for the .xlsx files of the index page (a year listed twice is an error)."""
    out: dict[int, str] = {}
    for href, year, ext in HREF_RE.findall(html):
        if ext.lower() != "xlsx" or int(year) < FIRST_YEAR:
            continue
        url = urllib.parse.urljoin(SITE, urllib.parse.quote(urllib.parse.unquote(href), safe="/:"))
        if int(year) in out and out[int(year)] != url:
            raise ValueError(f"hacienda_deuda_viva: two town-hall workbooks for {year}: {out[int(year)]} and {url}")
        out[int(year)] = url
    return out


def parse_amount(text) -> int | None:
    """A cell in miles de euros -> whole euros. Blank -> None; 0 stays 0; anything that is not a finite number is an error."""
    t = _plain(text)
    if t == "":
        return None
    try:
        v = float(t)
    except ValueError:
        raise ValueError(f"unexpected deuda viva cell {text!r}") from None
    if v != v or v in (float("inf"), float("-inf")) or v < 0:
        raise ValueError(f"unexpected deuda viva cell {text!r}")
    return round(v * EUR_PER_MILE)


def parse_workbook(path) -> dict:
    """{"year": int, "rows": {INE code: euros or None}, "total": euros or None, "conciliation": euros or None} of one yearly workbook."""
    rows: dict[str, int | None] = {}
    total = conciliation = None
    year = None
    header_ok = False
    for r in _xlsx_rows(path, SHEET):
        if not header_ok:
            if _plain(r.get("D")) == HEADER["D"]:
                got = {k: _plain(r.get(k)) for k in HEADER}
                if got != HEADER:
                    raise ValueError(f"{Path(path).name}: unexpected header {got!r}")
                m = re.search(r"31/12/(\d{4})", r.get("H") or "")
                if not m:
                    raise ValueError(f"{Path(path).name}: no 31/12/YYYY in the amount header {r.get('H')!r}")
                year, header_ok = int(m.group(1)), True
            continue
        if _plain(r.get("G")).upper() == "TOTAL":
            total = parse_amount(r.get("H"))
            continue
        if _plain(r.get("D")).lower().startswith("diferencias de conciliaci"):
            conciliation = parse_amount(r.get("H"))
            continue
        prov, mun = _plain(r.get("D")), _plain(r.get("F"))
        if not (re.fullmatch(r"\d{2}", prov) and re.fullmatch(r"\d{3}", mun)):
            continue
        code = prov + mun
        if code in rows:
            raise ValueError(f"{Path(path).name}: {code} twice")
        rows[code] = parse_amount(r.get("H"))
    if not header_ok:
        raise ValueError(f"{Path(path).name}: header row not found")
    return {"year": year, "rows": rows, "total": total, "conciliation": conciliation}


def assemble(files: dict[int, dict], municipalities: list[dict], population: dict[str, dict]) -> dict:
    """{year: parsed workbook} -> interim payload. `population`: {code: {year(str): inhabitants}} of the same years (INE)."""
    if not files:
        raise ValueError("hacienda_deuda_viva: no yearly files")
    years = sorted(files)
    if years != list(range(years[0], years[-1] + 1)):
        raise ValueError(f"hacienda_deuda_viva: years are not consecutive: {years}")
    known = {m["code"] for m in municipalities}
    latest = years[-1]
    codes = sorted({c for y in years for c in files[y]["rows"] if c in known})
    unmatched = sorted({c for y in years for c in files[y]["rows"] if c not in known})
    out = []
    for c in codes:
        s = [files[y]["rows"].get(c) for y in years]
        pop = (population.get(c) or {}).get(str(latest))
        last = s[-1]
        out.append({"code": c, "s": s, "pop": pop if isinstance(pop, int) and pop > 0 else None,
                    "pc": round(last / pop, 1) if last is not None and isinstance(pop, int) and pop > 0 else None})
    return {
        "years": years,
        "latest_year": latest,
        "ayuntamientos": out,
        "unmatched_codes": unmatched,
        "totals": {str(y): {"file_total": files[y]["total"], "conciliation": files[y]["conciliation"],
                            "rows_sum": sum(v for v in files[y]["rows"].values() if v is not None)} for y in years},
    }


class HaciendaDeudaViva(Source):
    info = SourceInfo(
        id="hacienda_deuda_viva",
        title="Hacienda: deuda viva de las entidades locales (ayuntamientos)",
        publisher="Ministerio de Hacienda (Central de Información)",
        homepage=PAGE_URL,
        license="Reutilización permitida, también con fines comerciales (aviso legal del Ministerio de Hacienda, Real Decreto "
        "1495/2011). Condiciones: no desnaturalizar el sentido de la información; citar la fuente (\"Origen de los datos: "
        "Ministerio de Hacienda\"); mencionar la fecha de la última actualización; no sugerir que el Ministerio participa, "
        "patrocina o apoya la reutilización. " + LEGAL_URL,
        description="Deuda viva de cada ayuntamiento a 31 de diciembre, en euros, de 2021 a 2025 (los ficheros de 2017 a 2020 son "
        ".xls y no se leen). Con la población INE del mismo año sale la deuda por habitante. Sin datos personales.",
        used_for=["Datos: deuda viva de los ayuntamientos, por habitante y su evolución"],
    )

    def _cached(self) -> dict[int, Path]:
        return {int(p.stem.removeprefix("ayuntamientos_")): p for p in sorted(self.raw_dir.glob("ayuntamientos_*.xlsx"))}

    def fetch(self, force=False):
        if self.offline:
            if not self._cached():
                raise FileNotFoundError("no Hacienda deuda viva file cached")
            return
        index = self.download(PAGE_URL, "index.html", force=True)
        links = discover_links(index.read_text(encoding="utf-8", errors="replace"))
        if not links:
            raise ValueError("hacienda_deuda_viva: the index page lists no town-hall .xlsx (layout changed?)")
        for year, url in sorted(links.items()):
            self.download(url, f"ayuntamientos_{year}.xlsx", force=force, expect_binary=True)
        # the licence asks for the date of the last update: keep each workbook's Last-Modified (the reference date is not that)
        stamp = self.raw_dir / LAST_MODIFIED_FILE
        have = json.loads(stamp.read_text()).get("files", {}) if stamp.exists() else {}
        names = {f"ayuntamientos_{y}.xlsx": u for y, u in links.items()}
        if not self.offline and (force or any(n not in have for n in names)):
            for n, u in sorted(names.items()):
                with urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=60) as resp:
                    lm = resp.headers.get("Last-Modified")
                if lm:
                    have[n] = lm
            if have:
                atomic_write_text(stamp, json.dumps({"files": have}))

    def _last_modified(self, year: int) -> str | None:
        """ISO date of the last update of the workbook of `year` (None when unknown)."""
        stamp = self.raw_dir / LAST_MODIFIED_FILE
        if not stamp.exists():
            return None
        lm = json.loads(stamp.read_text()).get("files", {}).get(f"ayuntamientos_{year}.xlsx")
        return parsedate_to_datetime(lm).date().isoformat() if lm else None

    def process(self):
        cached = {y: p for y, p in self._cached().items() if y >= FIRST_YEAR}
        if not cached:
            raise FileNotFoundError("no Hacienda deuda viva file in data/raw/hacienda_deuda_viva (run fetch)")
        files = {}
        for y, p in cached.items():
            f = parse_workbook(p)
            if f["year"] != y:
                raise ValueError(f"{p.name}: the file says 31/12/{f['year']}")
            files[y] = f
        ine = load_interim("ine_series")["municipalities"]
        population = {c: v.get("pop") or {} for c, v in ine.items()}
        payload = assemble(files, load_interim("gisco_lau")["municipalities"], population)
        lm = self._last_modified(payload["latest_year"])
        payload["last_modified"] = lm
        payload["vintage"] = f"Hacienda: deuda viva a 31/12/{payload['latest_year']}, fichero actualizado el {date_dmy(lm)}"
        payload["_files"] = [f"ayuntamientos_{y}.xlsx" for y in sorted(files)]
        return payload

"""Referendums (1976, 1978, 1986, 2005) and every general election to the Congreso (1977-2023, 16 elections) by province, from the Ministerio del Interior
dataset "Resultados Electorales" (datos.gob.es e00003801-resultados-electorales; CC BY 4.0).

Two workbooks, one sheet each, WIDE columns and LONG metrics: Fecha | Código Elección | Tipo Elección | Descripción
[| Consulta | Pregunta (Referendum only)] | one column per province "N - Name" | national total ("Totales" in Referendum,
"Total Escaños Nacional" in Congreso, filled only on the seat rows). Interior's province number 1..52 is the INE province code
(Ceuta 51, Melilla 52). Dates are Excel serials. Only the four referendum dates and the 16 Congreso dates of CONGRESO_DATES are kept.

Parties are organisations. A list row is "Votos (NAME - SIGLAS)" followed by its "Escaños (NAME - SIGLAS)" row. The same party
prints one list per province (PP, PSOE...) and the provincial independent candidacies of 1977 all carry INDEP: lists with the same
siglas are ONE party, votes and seats added (its name: INDEP "Candidaturas independientes (agrupadas)", otherwise the name of its
biggest list). Siglas are kept as printed in each election and never merged across years (e.g. "P.P." of 2011 is not "PP"). No candidate names are in the files and none is stored.

Interior publishes no checksum: the pins below are the sha256 of the files fetched on 2026-11-29. A changed file fails the fetch
(ChecksumError, nothing cached): read the new file, then re-pin.

TLS: as interior_municipales (stored FNMT intermediate, verification ON). Standard library only.
"""

from __future__ import annotations

import json
import re
import urllib.request
from collections import Counter
from datetime import date
from email.utils import parsedate_to_datetime

from ..core import fetch
from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text
from .interior_municipales import BASE, HEADERS, excel_date, iter_rows, ssl_context

CONGRESO, REFERENDUM = "Elecciones-Congreso.xlsx", "Referendum.xlsx"
FILES = [CONGRESO, REFERENDUM]
PINS = {
    CONGRESO: ("sha256", "dba3394f1812f338067231bce68acf56af1e13ddf8cfb709a814bcc46357ebc2"),
    REFERENDUM: ("sha256", "6dbb2b454db1707d322748d2b15df8057cc881f770aac536dcb28ffd80de9700"),
}
LAST_MODIFIED_FILE = "last_modified.json"
FICHA_URL = "https://datos.gob.es/es/catalogo/e00003801-resultados-electorales"
# Read by hand from the datos.gob.es ficha on 2026-11-29 ("Fecha de última actualización de la distribución"). The Referendum
# distribution shows no such date; the dataset as a whole shows 2026-08-21.
FICHA_DISTRIBUTION = {CONGRESO: "2024-01-01", REFERENDUM: None}
FICHA_DATASET = "2026-08-21"
REFERENDUMS = {"1976": date(1976, 12, 15), "1978": date(1978, 12, 6), "1986": date(1986, 3, 12), "2005": date(2005, 2, 20)}
CONGRESO_DATES = {"1977": date(1977, 6, 15), "1979": date(1979, 3, 1), "1982": date(1982, 10, 28), "1986": date(1986, 6, 22),
                  "1989": date(1989, 10, 29), "1993": date(1993, 6, 6), "1996": date(1996, 3, 3), "2000": date(2000, 3, 12),
                  "2004": date(2004, 3, 14), "2008": date(2008, 3, 9), "2011": date(2011, 11, 20), "2015": date(2015, 12, 20),
                  "2016": date(2016, 6, 26), "2019-04": date(2019, 4, 28), "2019-11": date(2019, 11, 10), "2023": date(2023, 7, 23)}
EXPECTED_CODES = [f"{i:02d}" for i in range(1, 53)]
REF_METRICS = {"electores": "censo", "votantes": "votantes", "votos a favor": "si", "votos en contra": "no",
               "votos en blanco": "blanco", "votos nulos": "nulos"}
CONG_METRICS = {"Electores": "censo", "Electores CER": "censo_cer", "Votantes": "votantes", "Votos válidos": "validos",
                "Votos nulos": "nulos", "Votos en blanco": "blancos", "Votos a candidaturas": "candidaturas"}
# From 1986 the workbook adds rows "... CERA" (electors abroad) that are a BREAKDOWN of the plain rows (Electores = CER + CERA); only
# "Electores CERA" is kept, to check that. The other CERA rows are skipped.
CERA_ROW = re.compile(r"^(Electores|Votantes|Votos [^(]*?|Escaños) CERA\b|^(Votos|Escaños) CERA \(")
PARTY = re.compile(r"^(Votos|Escaños) \((.*) - (.+)\)$")  # siglas = what follows the LAST " - " (names may hold " - " and parentheses)
INDEP = "INDEP"
INDEP_NAME = "Candidaturas independientes (agrupadas)"


class ParseError(ValueError):
    pass


def _header(rows: list[list[str]]) -> tuple[int, list[str]]:
    for i, r in enumerate(rows):
        if r and r[0] == "Fecha":
            return i, r
    raise ParseError("header row (starting with 'Fecha') not found")


def province_columns(header: list[str]) -> dict[str, int]:
    """{"01": column index, ...} from the headers "N - Name"; a gap or duplicate is an error."""
    cols: dict[str, int] = {}
    for i, h in enumerate(header):
        m = re.match(r"^(\d{1,2}) - (.+)$", h)
        if m:
            code = f"{int(m.group(1)):02d}"
            if code in cols:
                raise ParseError(f"province {code} appears twice in the header")
            cols[code] = i
    if sorted(cols) != EXPECTED_CODES:
        raise ParseError(f"expected the 52 provinces 01..52, got {len(cols)}: missing {sorted(set(EXPECTED_CODES) - set(cols))}")
    return cols


def province_names(header: list[str]) -> dict[str, str]:
    return {f"{int(m.group(1)):02d}": m.group(2) for h in header if (m := re.match(r"^(\d{1,2}) - (.+)$", h))}


def _num(cell: str) -> int:
    if cell == "":
        return 0
    v = float(cell)
    if v != int(v) or v < 0:
        raise ParseError(f"not a count: {cell!r}")
    return int(v)


def parse_referendum(rows: list[list[str]]) -> dict:
    """{year: {"fecha", "consulta", "pregunta", "provincias": {code: {...}}, "total": {...}, "names": {code: name}}}"""
    hi, header = _header(rows)
    cols = province_columns(header)
    names = province_names(header)
    try:
        total_col = header.index("Totales")
        q_col, c_col, d_col = header.index("Pregunta"), header.index("Consulta"), header.index("Descripción")
    except ValueError as exc:
        raise ParseError(f"Referendum header lacks a column: {exc}") from None
    wanted = {d: y for y, d in REFERENDUMS.items()}
    out: dict = {}
    for r in rows[hi + 1:]:
        if len(r) <= total_col or not r[0]:
            continue
        d = excel_date(r[0])
        if d not in wanted:
            continue
        year = wanted[d]
        metric = REF_METRICS.get(re.sub(r"\s+", " ", r[d_col].lower()))
        if metric is None:
            raise ParseError(f"{year}: unknown metric {r[d_col]!r}")
        e = out.setdefault(year, {"fecha": d.isoformat(), "consulta": r[c_col], "pregunta": r[q_col], "provincias": {c: {} for c in cols},
                                  "total": {}, "names": names})
        if (e["consulta"], e["pregunta"]) != (r[c_col], r[q_col]):
            raise ParseError(f"{year}: the question changes between rows")
        if metric in e["total"]:
            raise ParseError(f"{year}: metric {metric} appears twice")
        for code, ci in cols.items():
            e["provincias"][code][metric] = _num(r[ci])
        e["total"][metric] = _num(r[total_col])
    missing = set(REFERENDUMS) - set(out)
    if missing:
        raise ParseError(f"referendums not in the workbook: {sorted(missing)}")
    for year, e in out.items():
        if set(e["total"]) != set(REF_METRICS.values()):
            raise ParseError(f"{year}: metrics {sorted(e['total'])} are not the 6 expected")
    return out


def parse_congreso(rows: list[list[str]]) -> dict:
    """Every Congreso election of the workbook: {id: {"fecha", "provincias": {code: {metrics, "votos": {siglas: n}, "escanos": {siglas: n}}},
    "partidos": {siglas: {"nombre", "nacional_escanos"}}, "escanos_fila"}}. The id is the year, or YYYY-MM when two elections share a year.
    Votes and seats are added over the lists that share siglas (the same party's list in each province; INDEP in 1977). The siglas are
    printed as the workbook prints them (they differ between years and are not merged)."""
    hi, header = _header(rows)
    cols = province_columns(header)
    try:
        nat_col, d_col = header.index("Total Escaños Nacional"), header.index("Descripción")
    except ValueError as exc:
        raise ParseError(f"Congreso header lacks a column: {exc}") from None
    by_date: dict[date, list[list[str]]] = {}
    for r in rows[hi + 1:]:
        if len(r) > d_col and r[0]:
            by_date.setdefault(excel_date(r[0]), []).append(r)
    if sorted(by_date) != sorted(CONGRESO_DATES.values()):
        raise ParseError(f"the Congreso elections of the workbook are {sorted(map(str, by_date))}, expected {sorted(map(str, CONGRESO_DATES.values()))}")
    out: dict = {}
    for eid, d in CONGRESO_DATES.items():
        out[eid] = _parse_election(eid, d, by_date[d], cols, nat_col, d_col)
    return out


def _parse_election(eid: str, d: date, rows: list[list[str]], cols: dict[str, int], nat_col: int, d_col: int) -> dict:
    prov = {c: {"votos": {}, "escanos": {}} for c in cols}
    parties: dict[str, dict] = {}
    names: dict[str, dict[str, int]] = {}  # siglas -> {nombre: votes}, to pick the name of the biggest list
    seats_total_row: dict[str, int] | None = None
    pending: tuple[str, str, int] | None = None  # (nombre, siglas, votes of the row) of a "Votos" row waiting for its "Escaños" row
    national = Counter()
    for r in rows:
        desc = r[d_col]
        cells = {c: _num(r[ci]) if ci < len(r) else 0 for c, ci in cols.items()}
        if desc == "Electores CERA":
            for c, v in cells.items():
                prov[c]["censo_cera"] = v
            continue
        if CERA_ROW.match(desc):
            continue
        if desc in CONG_METRICS:
            for c, v in cells.items():
                prov[c][CONG_METRICS[desc]] = v
            continue
        if desc == "Escaños":
            seats_total_row = cells
            continue
        m = PARTY.match(desc)
        if not m:
            raise ParseError(f"{eid}: unknown row {desc!r}")
        kind, nombre, siglas = m.groups()
        if kind == "Votos":
            if pending is not None:
                raise ParseError(f"{eid}: list {pending[1]} has votes but no seats row")
            pending = (nombre, siglas, sum(cells.values()))
            for c, v in cells.items():
                if v:
                    prov[c]["votos"][siglas] = prov[c]["votos"].get(siglas, 0) + v
        else:
            if pending is None or pending[:2] != (nombre, siglas):
                raise ParseError(f"{eid}: seats row {siglas} does not follow its votes row")
            names.setdefault(siglas, {})
            names[siglas][nombre] = names[siglas].get(nombre, 0) + pending[2]
            pending = None
            for c, v in cells.items():
                if v:
                    prov[c]["escanos"][siglas] = prov[c]["escanos"].get(siglas, 0) + v
            national[siglas] += _num(r[nat_col]) if nat_col < len(r) else 0
    if pending is not None:
        raise ParseError(f"{eid}: list {pending[1]} has votes but no seats row")
    if seats_total_row is None or not names:
        raise ParseError(f"{eid}: rows not found in the Congreso workbook")
    for s, nm in names.items():
        parties[s] = {"nombre": INDEP_NAME if s == INDEP else max(nm.items(), key=lambda kv: (kv[1], kv[0]))[0], "nacional_escanos": national[s]}
    for c in cols:
        if sum(prov[c]["escanos"].values()) != seats_total_row[c]:
            raise ParseError(f"{eid} province {c}: party seats {sum(prov[c]['escanos'].values())} != the 'Escaños' row {seats_total_row[c]}")
        prov[c].setdefault("censo_cera", 0)
        if set(prov[c]) - {"votos", "escanos", "censo_cera"} != set(CONG_METRICS.values()):
            raise ParseError(f"{eid} province {c}: metric rows missing")
    return {"fecha": d.isoformat(), "provincias": prov, "partidos": parties, "escanos_fila": seats_total_row}


class InteriorHistoriaVotos(Source):
    info = SourceInfo(
        id="interior_historia_votos",
        title="Referendos nacionales (1976, 1978, 1986, 2005) y elecciones generales al Congreso (1977-2023) por provincia (Resultados Electorales)",
        publisher="Ministerio del Interior",
        homepage="https://datos.gob.es/es/catalogo/e00003801-resultados-electorales",
        license="CC BY 4.0 (declarada en la distribución de datos.gob.es). Se debe citar la fuente y no desnaturalizar el sentido de "
        "la información. Origen de los datos: Ministerio del Interior.",
        description="Censo, votantes, votos a favor, en contra, en blanco y nulos de los referendos de 1976 (Ley para la Reforma "
        "Política), 1978 (Constitución), 1986 (OTAN) y 2005 (Tratado constitucional europeo), y votos y escaños por candidatura "
        "(partidos y coaliciones, nunca nombres de personas) de las 16 elecciones generales al Congreso (1977 a 2023), en las 52 provincias. "
        "Interior no publica suma de control: los ficheros están fijados por el sha256 de la copia de 2026-11-29.",
        used_for=["Voto histórico por provincia: referendos de 1976, 1978, 1986 y 2005 y generales de 1977 a 2023"],
    )

    def fetch(self, force=False):
        ctx = ssl_context()
        for f in FILES:
            fetch.download(self.id, BASE + f, f, force=force, headers=HEADERS, expect_binary=True, context=ctx, expect_hash=PINS[f])
        stamp = self.raw_dir / LAST_MODIFIED_FILE
        if (force or not stamp.exists()) and not self.offline:
            files = {}
            for f in FILES:
                req = urllib.request.Request(BASE + f, method="HEAD", headers=HEADERS)
                with urllib.request.urlopen(req, timeout=60, context=ctx) as resp:
                    lm = resp.headers.get("Last-Modified")
                if lm:
                    files[f] = lm
            if files:
                atomic_write_text(stamp, json.dumps({"files": files}))

    def _last_modified(self) -> dict[str, str]:
        stamp = self.raw_dir / LAST_MODIFIED_FILE
        if not stamp.exists():
            return {}
        return {f: parsedate_to_datetime(lm).date().isoformat() for f, lm in json.loads(stamp.read_text()).get("files", {}).items()}

    def process(self):
        refs = parse_referendum(list(iter_rows(self.raw_dir / REFERENDUM)))
        cong = parse_congreso(list(iter_rows(self.raw_dir / CONGRESO)))
        return {
            "vintage": f"Resultados Electorales del Ministerio del Interior; ficha del conjunto actualizada el {FICHA_DATASET}",
            "last_modified": self._last_modified(),
            "ficha_distribution": FICHA_DISTRIBUTION,
            "ficha_dataset": FICHA_DATASET,
            "referendums": refs,
            "congreso": cong,
            "_files": FILES,
        }

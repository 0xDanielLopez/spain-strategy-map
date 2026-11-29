"""Interior Ministry list "Fallecidos terrorismo indemnizados Ministerio Interior": deaths per municipality and year of the act.

The PDF has one row per victim: date, place, province, the victim's NAME, indemnity law. The name is counted and dropped the moment a
row is parsed: no name is ever stored, printed or published, and no per-act record either (date + place + count). `process` keeps
only totals per (municipality) and per (year, in Spain / abroad). All authorships; the list does not say who did it.

Layout (pdftotext -layout, fields apart by 2+ spaces): a date line "dd/mm/yyyy  PLACE  PROVINCE  NAME  LEY x/y"; an act with several
victims continues in lines "NAME  LEY x/y"; a further act on the same date has no date: "PLACE  PROVINCE  NAME  LEY x/y"; extra laws
of one victim are lines "LEY x/y" alone. The last page prints "TOTAL n": the count must equal it exactly.

Places are matched to the current municipality with data/terrorismo/lugares.yaml (reviewed overrides, "PLACE|PROVINCE" -> INE code) first,
then by normalised name inside the province. An unmatched place, or a count that differs from the printed TOTAL, is an error.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from ..core import fetch
from ..core.miniyaml import load as load_yaml
from ..core.paths import DATA
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from .ispa import PROVINCE_NAMES, name_keys, side_key

OFFICIAL_URL = ("https://www.interior.gob.es/opencms/pdf/prensa/balances-e-informes/Lucha-contra-el-terrorismo/"
                "Fallecidos-por-terrorismo/FALLECIDOS-INDEMNIZADOS-POR-EL-MINISTERIO-INTERIOR.pdf")
# The ministry answers 403 to scripts; the Wayback copy (id_ = original bytes) is byte-identical, pinned by hash.
WAYBACK_URL = "https://web.archive.org/web/20251119160950id_/" + OFFICIAL_URL
PDF = "fallecidos-2025-11-19.pdf"
SHA1 = ("sha1", "07eef60c643bc24df265d8f378386a034906ec7d")
LUGARES = DATA / "terrorismo" / "lugares.yaml"
ABROAD = "PAISES EXTRANJEROS"

DATE = re.compile(r"^\s*(\d{2})/(\d{2})/(\d{4})\s{2,}(.+)$")
LEY = re.compile(r"^LEY \d+/\d{4}$")
FIELD_SEP = re.compile(r"\s{2,}")
NAME = re.compile(r"^[^,]+,\s*\S")  # "SURNAMES, NAME"
TOTAL = re.compile(r"^TOTAL\s+(\d+)$")
HEADER = re.compile(r"^FECHA ACTO\s{2,}LUGAR DEL ACTO")


class ParseError(ValueError):
    pass


def parse_layout(text: str) -> dict:
    """Layout text -> {"total": parsed victims, "printed": the TOTAL line, "acts": Counter {(year, place, province): victims}}.

    Victim names are read only to be counted. Anything between the table header and the TOTAL line that is not a
    recognised line raises ParseError (with the line number, never the line)."""
    acts: Counter = Counter()
    cur = None  # (year, place, province) of the current act
    year = None
    total = printed = 0
    started = False
    for no, raw in enumerate(text.split("\n"), 1):
        line = raw.strip()
        if not line:
            continue
        if not started:
            started = bool(HEADER.match(line))
            continue
        if (m := TOTAL.match(line)):
            printed = int(m.group(1))
            break
        d = DATE.match(raw)
        fields = FIELD_SEP.split(d.group(4).strip() if d else line)
        if d:
            year = int(d.group(3))
        if LEY.match(line):
            continue  # one more law of the current victim
        if len(fields) == 4 and LEY.match(fields[3]) and NAME.match(fields[2]):
            cur = (year, fields[0], fields[1])  # a date line, or a further act on the same date
        elif len(fields) == 2 and LEY.match(fields[1]) and NAME.match(fields[0]) and cur and not d:
            pass  # another victim of the current act
        else:
            raise ParseError(f"line {no}: not a recognised table line ({len(fields)} fields)")
        if cur is None or cur[0] is None:
            raise ParseError(f"line {no}: victim before any date")
        acts[cur] += 1
        total += 1
    if not started:
        raise ParseError("table header not found")
    if not printed:
        raise ParseError("no TOTAL line")
    if total != printed:
        raise ParseError(f"parsed {total} victims, the document prints TOTAL {printed}")
    return {"total": total, "printed": printed, "acts": acts}


def load_lugares() -> dict[str, dict]:
    doc = load_yaml(LUGARES) or {}
    for k, v in doc.items():
        if "|" not in k or not (isinstance(v, dict) and re.fullmatch(r"\d{5}", str(v.get("ine", ""))) and v.get("nota")):
            raise ValueError(f"lugares.yaml {k!r}: needs 'PLACE|PROVINCE' key and {{ine: 5 digits, nota: text}}")
    return doc


def province_code(text: str) -> str | None:
    """INE province code from the province as the PDF writes it ("GUIPÚZCOA", "CORUÑA, LA", "VIZCAYA")."""
    key = side_key(text)
    old = {"alava": "01", "guipuzcoa": "20", "vizcaya": "48", "lacoruna": "15", "baleares": "07", "gerona": "17", "lerida": "25",
           "orense": "32", "alicante": "03", "castellon": "12", "castellondelaplana": "12", "valencia": "46", "larioja": "26", "laspalmas": "35"}
    if key in old:
        return old[key]
    for code, ine in PROVINCE_NAMES.items():
        if key in name_keys(ine)[1]:
            return code
    return None


def match_places(acts: Counter, municipalities: list[dict], lugares: dict[str, dict]) -> dict:
    """Totals only: {"municipios": {ine: n}, "espana": {year: n}, "extranjero": {year: n}, "sin_lugar": {"PLACE|PROVINCE": n}}."""
    whole: dict[tuple[str, str], set[str]] = {}
    sides: dict[tuple[str, str], set[str]] = {}
    codes = {m["code"] for m in municipalities}
    for m in municipalities:
        full, parts = name_keys(m["name"])
        whole.setdefault((m["province"], full), set()).add(m["code"])
        for s in parts:
            sides.setdefault((m["province"], s), set()).add(m["code"])
    munis: Counter = Counter()
    esp: Counter = Counter()
    ext: Counter = Counter()
    missing: Counter = Counter()
    for (year, place, prov), n in acts.items():
        if prov == ABROAD:
            ext[year] += n
            continue
        key = f"{place}|{prov}"
        code = None
        if key in lugares:
            code = lugares[key]["ine"]
            if code not in codes:
                raise ValueError(f"lugares.yaml {key!r}: {code} is not a municipality")
        else:
            pc = province_code(prov)
            full, parts = name_keys(place)
            hit = whole.get((pc, full), set())
            if len(hit) != 1:
                cands = set().union(*(sides.get((pc, s), set()) for s in parts)) if parts else set()
                hit = cands if len(cands) == 1 else hit
            code = next(iter(hit)) if len(hit) == 1 else None
        if code is None:
            missing[key] += n
            continue
        munis[code] += n
        esp[year] += n
    return {"municipios": dict(munis), "espana": dict(esp), "extranjero": dict(ext), "sin_lugar": dict(missing)}


def read_pdf_text(path: Path) -> str:
    if not shutil.which("pdftotext"):
        raise RuntimeError("pdftotext (poppler-utils) is required")
    return subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True).stdout


class InteriorFallecidos(Source):
    info = SourceInfo(
        id="interior_fallecidos",
        title="Ministerio del Interior: Fallecidos por terrorismo indemnizados por el Ministerio del Interior",
        publisher="Ministerio del Interior, Dirección General de Apoyo a Víctimas del Terrorismo",
        homepage="https://www.interior.gob.es/opencms/es/prensa/balances-e-informes/lucha-contra-el-terrorismo/",
        license="Reutilización de la información del Ministerio del Interior según la Ley 37/2007 y su aviso legal: se permite la "
        "reutilización citando la fuente (\"Origen de los datos: Ministerio del Interior\"), sin desnaturalizar el sentido de la "
        "información, indicando la fecha de la última actualización cuando el documento la incluye (este PDF no trae ninguna impresa; su fichero es del 21/03/2022) y sin sugerir que el Ministerio participa o respalda "
        "la reutilización. Fuente de las condiciones: https://www.interior.gob.es/opencms/es/aviso-legal/",
        description="Listado de personas fallecidas por terrorismo (todas las autorías; la fuente no la identifica) incluidas en el "
        "listado de indemnizados. Solo se publican recuentos por municipio del acto y por año, nunca nombres ni detalle por atentado. "
        "Copia obtenida del archivo web (Wayback), idéntica byte a byte a la oficial y fijada por hash, porque el sitio responde 403 a scripts.",
        used_for=["Mapa: víctimas mortales del terrorismo por municipio del acto (recuentos; menos de 5 agrupados)"],
    )

    def fetch(self, force=False):
        fetch.download(self.id, WAYBACK_URL, PDF, force=force, expect_binary=True, expect_hash=SHA1)

    def process(self):
        parsed = parse_layout(read_pdf_text(self.raw_dir / PDF))
        res = match_places(parsed["acts"], load_interim("gisco_lau")["municipalities"], load_lugares())
        if res["sin_lugar"]:
            raise ValueError(f"{len(res['sin_lugar'])} place(s) without a municipality, add them to data/terrorismo/lugares.yaml: "
                             f"{sorted(res['sin_lugar'])}")
        en_espana, extranjero = sum(res["espana"].values()), sum(res["extranjero"].values())
        if en_espana + extranjero != parsed["printed"]:
            raise ValueError(f"matched {en_espana} + abroad {extranjero} != TOTAL {parsed['printed']}")
        return {
            "vintage": "Listado del Ministerio del Interior, documento de 21/03/2022",
            "total": parsed["total"], "printed_total": parsed["printed"], "en_espana": en_espana, "extranjero": extranjero,
            "municipios": res["municipios"], "anual": {"espana": res["espana"], "extranjero": res["extranjero"]},
            "_files": [PDF],
        }

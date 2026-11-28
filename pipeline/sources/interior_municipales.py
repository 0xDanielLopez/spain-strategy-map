"""Municipal elections per municipality (Ministerio del Interior, "Resultados Electorales", datos abiertos).

Two workbooks, one sheet each, LONG format (one row per metric): Fecha | Código Elección | Tipo Elección | Descripción |
Código Municipio | Municipio | Código Provincia | Provincia | Resultados | Concejales. The first rows are a title block;
the header is the row that starts with "Fecha".

* Elecciones-a-municipios-de-mas-de-250-hab.xlsx: towns above 250 inhabitants (closed lists: the "Descripción" of a list row
  is the party or coalition acronym).
* Elecciones-a-municipios-de-hasta-250-hab.xlsx: towns up to 250 (open lists: the votes can be per CANDIDATE).

Only the elections of 2023-05-28 and 2019-05-26 are kept. The workbook "more than 250" in fact holds EVERY municipality
(8,087 in 2023, the small ones too, with electores, votantes and the votes by list), so it is the base; the workbook "up to
250" (a row per candidate) only fills a town the first one lacks. NO names of people are ever stored: an independent
candidate appears as a "list" named after the person (in both workbooks), and those lists are replaced by one list
"Candidaturas independientes" with the votes and seats added (see `sanitize_lists`); the totals are never touched.

The Interior municipality code is province (1-2 digits, no zero) + municipality (1-3 digits, no zeros) as numbers; the
INE code is province (2) + municipality (3) digits, so `ine_code` pads both. The CERA vote (residents abroad) is counted
at province level, so it is not in a municipality. The workbook is 36 MB: it is read as a stream (iterparse), keeping only
the two wanted dates, never the whole sheet in memory.

TLS: descargas.interior.gob.es sends only its leaf certificate (incomplete chain). Verification stays ON: the missing
intermediate CA (FNMT "AC Componentes Informáticos", from the AIA "CA Issuers" URL of the leaf) is stored in
pipeline/certs/ and added to the system CAs for this host only (`ssl_context`).
Standard library only.
"""

from __future__ import annotations

import json
import re
import ssl
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text, load_interim
from .auf import NS, col_index, read_shared_strings, sheet_path

BASE = "https://descargas.interior.gob.es/datasets/resultados_electorales/"
BIG, SMALL = "Elecciones-a-municipios-de-mas-de-250-hab.xlsx", "Elecciones-a-municipios-de-hasta-250-hab.xlsx"
FILES = [BIG, SMALL]
HEADERS = {"User-Agent": "spain-strategy-map/1.0 (open-source map project)"}
CERT = Path(__file__).resolve().parent.parent / "certs" / "fnmt_ac_componentes.pem"
LAST_MODIFIED_FILE = "last_modified.json"
ELECTIONS = {"2023": date(2023, 5, 28), "2019": date(2019, 5, 26)}
# Metric rows of "Descripción" (compared without accents, lower case); everything else is a list (party) row.
METRICS = {
    "electores": "electores", "votantes": "votantes", "votos validos": "validos", "votos en blanco": "blancos",
    "votos nulos": "nulos", "votos a candidaturas": "candidaturas",
}
# Rows that are neither a metric of the table nor a list: ignored (never a party).
IGNORED = {"mesas", "numero de mesas", "censo", "votos cera", "abstencion"}


def ssl_context() -> ssl.SSLContext:
    """System CAs + the stored FNMT intermediate. Certificate verification and host name check stay ON."""
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=str(CERT))
    return ctx


def plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text or "") if not unicodedata.combining(c)).lower().strip()


def ine_code(province: str, municipality: str) -> str:
    """INE 5-digit code from Interior's province and municipality codes (numbers without leading zeros)."""
    return f"{int(float(province)):02d}{int(float(municipality)):03d}"


def excel_date(serial: str) -> date:
    return date(1899, 12, 30) + timedelta(days=int(float(serial)))


def iter_rows(path: Path):
    """Rows of the first sheet as lists of strings, one at a time (the sheet is never held in memory)."""
    with zipfile.ZipFile(path) as zf:
        strings = read_shared_strings(zf)
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        first = wb.find("m:sheets", NS)[0].get("name")
        member = sheet_path(zf, first)
        row_tag, cell_tag, v_tag, t_tag = (f"{{{NS['m']}}}{t}" for t in ("row", "c", "v", "t"))
        with zf.open(member) as fh:
            for _, el in ET.iterparse(fh, events=("end",)):
                if el.tag != row_tag:
                    continue
                cells: dict[int, str] = {}
                for c in el.findall(cell_tag):
                    kind = c.get("t")
                    if kind == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(t_tag))
                    else:
                        v = c.find(v_tag)
                        val = "" if v is None or v.text is None else v.text
                        if kind == "s" and val != "":
                            val = strings[int(val)]
                    cells[col_index(c.get("r"))] = val.strip()
                el.clear()
                if cells:
                    yield [cells.get(i, "") for i in range(max(cells) + 1)]


def _norm_name(text: str) -> str:
    """Words without accents or punctuation, lower case, for comparing a list name with a candidate name."""
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", plain(text)).split())


def is_person_list(candidatura: str, cargos: set[str]) -> bool:
    """True when the "Candidatura" of an open-list row is a PERSON, not a party or a group of voters.

    Independent candidates are published as their own name in both columns. A list is a person when its normalised text
    equals the normalised name of any candidate of the same town, or when it has 2+ words that are all words of one
    candidate's name. Nothing else is judged here: groups like "AGRUPACION DE ELECTORES ..." stay lists."""
    cand = _norm_name(candidatura)
    if not cand:
        return True
    words = set(cand.split())
    return any(cand == c or (len(words) >= 2 and words <= set(c.split())) for c in cargos)


def _description_text(description: str) -> str:
    text = re.sub(r"^votos\s*\(", "", description.strip(), flags=re.I)
    return text[:-1] if text.endswith(")") else text


def acronym_of(description: str) -> str:
    """The acronym published at the end of a list description "Votos (PARTIDO POPULAR - PP)" -> "PP".

    The text has the shape "NAME - ACRONYM", but names and acronyms can both hold " - " ("... - ERC - AM"). Walking from
    the end, trailing segments that are short (<= 12 characters when they hold a space, <= 14 otherwise) belong to the
    acronym; a repeated segment ("VOX - VOX") counts once. With no short segment the whole text is returned."""
    text = _description_text(description)
    parts = [p.strip() for p in re.split(r"\s+-\s+", text) if p.strip()]
    out: list[str] = []
    for p in reversed(parts):
        if len(p) <= (12 if " " in p else 14):
            if not out or out[0] != p:
                out.insert(0, p)
        else:
            break
    if len(parts) == 2 and parts[0] == parts[1]:  # "FORO ASTURIAS - FORO ASTURIAS"
        return parts[0]
    return " - ".join(out) if out else text


def list_name(description: str) -> str:
    """The full name of a list row: the text of "Votos (NAME - ACRONYM)" before the acronym."""
    text = _description_text(description)
    acr = acronym_of(description)
    if acr and text.endswith(acr) and len(text) > len(acr):
        text = text[: -len(acr)].rstrip(" -")
    return text.strip()


def _num(text) -> int | None:
    try:
        return int(round(float(text)))
    except (TypeError, ValueError):
        return None


def new_entry() -> dict:
    return {"electores": None, "votantes": None, "validos": None, "blancos": None, "nulos": None, "lists": []}


def _is_data_row(r: list[str]) -> bool:
    return bool(r) and bool(re.fullmatch(r"\d+(\.0+)?", r[0] or ""))


def parse_closed(rows, wanted: dict[date, str]) -> tuple[dict, Counter]:
    """Towns of more than 250 inhabitants. Returns ({election id: {INE code: entry}}, unknown descriptions).

    `rows` are the rows of the sheet (rows whose first cell is not a date number, like the title block and the header, are
    skipped). An entry has electores, votantes, validos, blancos, nulos and lists [[name, acronym, votes, seats]];
    concejales = the sum of the seats."""
    out: dict[str, dict[str, dict]] = {e: {} for e in wanted.values()}
    unknown: Counter = Counter()
    for r in rows:
        if len(r) < 9 or not _is_data_row(r):
            continue
        eid = wanted.get(excel_date(r[0]))
        if eid is None:
            continue
        code = ine_code(r[6], r[4])
        e = out[eid].setdefault(code, {**new_entry(), "name": r[5], "province": r[7]})
        key = plain(r[3])
        votes = _num(r[8])
        if key in METRICS:
            if METRICS[key] != "candidaturas":
                e[METRICS[key]] = votes
        elif key in IGNORED or key.startswith("votos cera"):  # abroad: counted by province
            continue
        elif key.startswith("votos (") and votes is not None:
            seats = _num(r[9]) if len(r) > 9 else 0
            e["lists"].append([list_name(r[3]), acronym_of(r[3]), votes, seats or 0])
        else:
            unknown[r[3]] += 1
    return out, unknown


def parse_open(rows, wanted: dict[date, str]) -> tuple[dict, dict]:
    """Towns of up to 250 inhabitants (open lists, a row per candidate).

    Returns ({election id: {INE code: entry}}, {election id: {INE code: set of normalised candidate names}}). The name
    sets are NEVER written anywhere: they only let `sanitize_lists` recognise a person standing as a "list".

    Columns: Fecha, Código Elección, Tipo Elección, Código Municipio, Municipio, Código Provincia, Provincia, Cargos (the
    CANDIDATE's name: read only to recognise independent candidates, never stored), Candidatura, Siglas Candidatura,
    Cargo Electo (S/N), Votos. Votes and seats are added up per list; the rows of independent persons are added into one
    list "Candidaturas independientes" (no name, no initials). electores, votantes, validos, blancos and nulos do not
    exist in this file: they stay None."""
    raw: dict[str, dict[str, list]] = {e: defaultdict(list) for e in wanted.values()}
    for r in rows:
        if len(r) < 12 or not _is_data_row(r):
            continue
        eid = wanted.get(excel_date(r[0]))
        if eid is None:
            continue
        raw[eid][ine_code(r[5], r[3])].append(r)
    out: dict[str, dict[str, dict]] = {}
    names: dict[str, dict[str, set]] = {}
    for eid, towns in raw.items():
        out[eid], names[eid] = {}, {}
        for code, trs in towns.items():
            cargos = {_norm_name(t[7]) for t in trs}
            names[eid][code] = cargos
            agg: dict[tuple[str, str], list[int]] = {}
            for t in trs:
                person = is_person_list(t[8], cargos)
                k = (INDEPENDENT_NAME, INDEPENDENT_ACRONYM) if person else (t[8].strip(), t[9].strip())
                a = agg.setdefault(k, [0, 0])
                a[0] += _num(t[11]) or 0
                a[1] += 1 if plain(t[10]) in ("si", "s") else 0
            e = {**new_entry(), "name": trs[0][4], "province": trs[0][6]}
            e["lists"] = [[n, a, v, s] for (n, a), (v, s) in agg.items()]
            out[eid][code] = e
    return out, names


INDEPENDENT_NAME, INDEPENDENT_ACRONYM = "Candidaturas independientes", "Independientes"
PERSON_MAX_VOTES = 1500  # a person standing alone gets few votes (the name-shape rule is not applied above this)
# Words that make a list name a group or a party, never a person ("AGRUPACION DE ELECTORES ..."): a name without any of them
# is a candidate for the name-shape rule of `looks_like_person`.
_GROUP_WORDS = re.compile(
    r"\b(partido|partit|agrupa\w*|electores|electors|independ\w*|candidatura\w*|coalicion|coalicio|unio\w*|union|izquierda|"
    r"esquerra|vecin\w*|veins|plataforma|alternativa|asamblea|movimiento|bloque|bloc|grupo|frente|foro|iniciativa|"
    r"ciudadan\w*|ciutadans|podemos|podem|sumar|verdes|unidas|unidos|compromis\w*|junts|por|per|de|del|la|el|los|las|en|y|i|"
    r"con|sin|mas|mes|si|no|nueva|nuevo|tierra|pueblo|pobo|gente|gent|vecinal|municipal|popular|socialista|liberal)\b")
_PARTICLES = {"de", "del", "la", "las", "los", "el", "y", "i", "da", "do", "dos", "das", "van", "von"}


def looks_like_person(name: str, acronym: str, cargos: set[str]) -> bool:
    """True for a list whose name is exactly a person's name: 2-4 words of only letters, none of them a party or group
    word, an acronym of only letters (no "+", digits or hyphen) that is a prefix of the initials of the words, and every
    word is a word of some candidate name of the same town (`cargos`: a person is on the candidate file; "CENDEA AURRERA" +
    "CA" is not, its words are nobody's name). "JAÉN MERECE MÁS" + "JM+" is not one either."""
    words = _norm_name(name).split()
    if not cargos or not set(words) <= {w for c in cargos for w in c.split()}:
        return False
    if not re.fullmatch(r"[A-Za-z. ]{2,8}", acronym or "") or not 2 <= len(words) <= 4 or _GROUP_WORDS.search(" ".join(words)):
        return False
    if re.search(r"[^a-z ]", plain(name).replace("'", "")) or any(len(w) < 2 for w in words if w not in _PARTICLES):
        return False
    acr = re.sub(r"[^a-z]", "", plain(acronym))
    letters = "".join(w[0] for w in words if w not in _PARTICLES)
    return len(acr) >= 2 and letters.startswith(acr)


def name_corpus(names: dict) -> tuple[frozenset, frozenset]:
    """(given names, name words) from every candidate name of the "up to 250" file, all towns and elections: a first
    word used by at least 5 candidates counts as a given name. Only kept in memory, never written."""
    first: dict[str, int] = defaultdict(int)
    words: set[str] = set()
    for towns in names.values():
        for cargos in towns.values():
            for c in cargos:
                w = c.split()
                if len(w) >= 2:
                    first[w[0]] += 1
                    words.update(w)
    return frozenset(w for w, n in first.items() if n >= 5), frozenset(words)


def person_shaped(name: str, acronym: str, corpus: tuple[frozenset, frozenset] | None) -> bool:
    """For towns WITHOUT a candidate file: True when a list's name has the shape of a person's name by the national
    corpus (2-4 words of letters only, no party or group word, the first a common given name, every word a word of some
    candidate's name, an acronym that is the initials). Measured on 2023 and 2019: no list in those towns matches; this
    guards later files."""
    if not corpus:
        return False
    given, known = corpus
    words = _norm_name(name).split()
    core = [w for w in words if w not in _PARTICLES]
    if not 2 <= len(core) <= 4 or _GROUP_WORDS.search(" ".join(words)) or re.search(r"[^a-z ]", plain(name).replace("'", "")):
        return False
    if core[0] not in given or not all(w in known for w in core) or core[-1] in {"vivo", "viva", "vive", "verde"}:
        return False
    acr = re.sub(r"[^a-z]", "", plain(acronym or ""))
    return len(acr) >= 2 and "".join(w[0] for w in core).startswith(acr)


def sanitize_lists(lists: list[list], cargos: set[str] | None, corpus: tuple[frozenset, frozenset] | None = None) -> list[list]:
    """Replace the lists that are a PERSON by one list "Candidaturas independientes" (votes and seats added, no name, no
    initials). Towns with candidate names (those of up to 250 inhabitants, `cargos`) are judged as below; other towns
    by `person_shaped` against the national corpus of candidate names (`corpus`). With `cargos`, a list is a person
    when `is_person_list` finds its name inside a candidate name of the town, or when `looks_like_person` says its name is
    exactly a person's name (votes up to PERSON_MAX_VOTES). Everywhere else, and for every other list, the list stays as
    published: a party, a group of voters or a platform is never relabelled and distinct lists are never merged (only the
    persons, who are one anonymous list). Totals are never touched."""
    keep, indep = [], None
    for name, acr, votes, seats in lists:
        if cargos:
            person = is_person_list(name, cargos) or (votes <= PERSON_MAX_VOTES and looks_like_person(name, acr, cargos))
        else:
            person = votes <= PERSON_MAX_VOTES and person_shaped(name, acr, corpus)
        if person:
            indep = indep or [INDEPENDENT_NAME, INDEPENDENT_ACRONYM, 0, 0]
            indep[2] += votes
            indep[3] += seats
        else:
            keep.append([name, acr, votes, seats])
    return keep + ([indep] if indep else [])


def merge_elections(closed: dict, opened: dict, names: dict) -> tuple[dict, dict]:
    """One {election: {INE code: entry}} from the two workbooks, plus {election: how the towns were filled}.

    The workbook "more than 250" holds EVERY municipality of the election (also the small ones, with electores,
    votantes and the votes by list), so it is the base. The workbook "up to 250" (a row per candidate) only fills a town the
    first one lacks; its lists have votes per candidate, which are not comparable. Every list is sanitized."""
    out, how = {}, {}
    corpus = name_corpus(names)
    for eid in closed:
        out[eid], how[eid] = {}, {"closed": 0, "open_only": 0, "both": 0}
        for code, e in closed[eid].items():
            both = code in opened.get(eid, {})
            how[eid]["both" if both else "closed"] += 1
            out[eid][code] = {**e, "lists": sanitize_lists(e["lists"], names.get(eid, {}).get(code), corpus)}
        for code, e in opened.get(eid, {}).items():
            if code not in out[eid]:
                how[eid]["open_only"] += 1
                out[eid][code] = {**e, "lists": sanitize_lists(e["lists"], names.get(eid, {}).get(code), corpus)}
    return out, how


def dates_text(lms: dict[str, str]) -> str:
    """'26-06-2026' when both files share a date, else one date per file."""
    fmt = lambda d: f"{d[8:10]}-{d[5:7]}-{d[:4]}"  # noqa: E731
    if not lms:
        return "fecha desconocida"
    if len(set(lms.values())) == 1:
        return fmt(next(iter(lms.values())))
    return "; ".join(f"{fmt(d)} ({f})" for f, d in sorted(lms.items()))


class InteriorMunicipales(Source):
    info = SourceInfo(
        id="interior_municipales",
        title="Elecciones municipales de 2023 y 2019 por municipio (Resultados Electorales)",
        publisher="Ministerio del Interior",
        homepage="https://datos.gob.es/es/catalogo/e00003801-resultados-electorales",
        license="CC BY 4.0 (declarada en la distribución de datos.gob.es). Se debe citar la fuente y no desnaturalizar el "
        "sentido de la información. Origen de los datos: Ministerio del Interior.",
        description="Electores, votantes, votos válidos, en blanco y nulos, votos y concejales por candidatura en cada "
        "municipio, en las municipales del 28 de mayo de 2023 y del 26 de mayo de 2019. Sin voto CERA (residentes en el "
        "extranjero, que se cuenta por provincia). Sin nombres de personas: los candidatos independientes se agrupan.",
        used_for=["Resultados de las municipales por municipio", "Participación en las municipales de 2023"],
    )

    def fetch(self, force=False):
        ctx = ssl_context()
        for f in FILES:
            self.download(BASE + f, f, force=force, headers=HEADERS, expect_binary=True, context=ctx)
        stamp = self.raw_dir / LAST_MODIFIED_FILE
        if (force or not stamp.exists()) and not self.offline:
            files = {}
            for f in FILES:  # each file has its own date: the terms ask for the source and the date of what is reused
                req = urllib.request.Request(BASE + f, method="HEAD", headers=HEADERS)
                with urllib.request.urlopen(req, timeout=60, context=ctx) as resp:
                    lm = resp.headers.get("Last-Modified")
                if lm:
                    files[f] = lm
            if files:
                atomic_write_text(stamp, json.dumps({"files": files}))

    def _last_modified_files(self) -> dict[str, str]:
        stamp = self.raw_dir / LAST_MODIFIED_FILE
        if not stamp.exists():
            return {}
        data = json.loads(stamp.read_text())
        return {f: parsedate_to_datetime(lm).date().isoformat() for f, lm in data.get("files", {}).items()}

    def process(self):
        wanted = {d: e for e, d in ELECTIONS.items()}
        closed, unknown = parse_closed(iter_rows(self.raw_dir / BIG), wanted)
        opened, names = parse_open(iter_rows(self.raw_dir / SMALL), wanted)
        if unknown:
            print(f"    ! descriptions not understood (ignored): {unknown.most_common(5)}")
        merged, how = merge_elections(closed, opened, names)
        known = {m["code"] for m in load_interim("gisco_lau")["municipalities"]}
        unmatched, no_data, munis = [], {}, {}
        for eid, towns in merged.items():
            munis[eid] = {}
            for code, e in towns.items():
                name, province = e.pop("name"), e.pop("province")
                if code in known:
                    munis[eid][code] = e
                else:  # a code the municipal list does not have (merged or renamed municipality): reported, never guessed
                    unmatched.append({"election": eid, "code": code, "name": name, "province": province})
            no_data[eid] = sorted(known - set(munis[eid]))
            print(f"    {eid}: {len(munis[eid])} municipalities matched, {len([u for u in unmatched if u['election'] == eid])} "
                  f"unmatched, {len(no_data[eid])} municipalities of the list without a result; {how[eid]}")
        lms = self._last_modified_files()
        return {
            "vintage": f"Resultados Electorales (Interior), municipales 2023 y 2019, ficheros actualizados el {dates_text(lms)}",
            "_files": FILES,
            "elections": {e: d.isoformat() for e, d in ELECTIONS.items()},
            "files_last_modified": lms,
            "munis": munis,
            "unmatched": unmatched,
            "no_data": no_data,
            "filled_from": how,
        }

"""Municipal election of 3 April 1979 per municipality (Ministerio del Interior, "Resultados Electorales", datos abiertos).

The SAME two workbooks that `interior_municipales.py` reads for 2019 and 2023 hold the elections from 1979 on; this source keeps
ONLY the rows of 1979-04-03 and does not touch the interim of the other source (which stays as it is, so `elecciones.json` is not
affected). Layout, list-name rule, CERA and TLS: see the docstring of `interior_municipales.py` (its parsers are reused here).

* "more than 250" (7,870 municipalities in 1979): holds EVERY municipality of the election, with electores, votantes, valid, blank
  and null votes and the votes and seats of each list. It is the base.
* "up to 250" (1,716 municipalities, all of them also in the first one): one row per CANDIDATE. It is used ONLY to recognise a
  person standing as a list (candidate names are never stored; the votes per candidate are not used).

No names of people are ever stored: a list that is a person is replaced by "Candidaturas independientes" (see
`interior_municipales.sanitize_lists`). Measured on the 1979 rows the rule finds no person standing as a list, and it has one false
positive that this module guards: a candidate row whose "name" is the party itself (a placeholder: the same text is the list of 2 or
more candidates of the town) would turn the party list into "independents" (Escorca, UCD). Those names are removed from the
candidate set of the town before the rule runs (`guarded_names`).

The codes are the ones of Interior (province + municipality, padded like INE). The crosswalk to today's municipalities is done by
the builder `elecciones_1979`. The Interior files carry no checksum, so nothing is pinned by hash: the manifest records the sha256
and the date of each download. Standard library only.
"""

from __future__ import annotations

import json
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from email.utils import parsedate_to_datetime

from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text
from . import interior_municipales as im

ELECTION_ID, ELECTION_DATE = "1979", date(1979, 4, 3)
LAST_MODIFIED_FILE = "last_modified.json"


def guarded_names(rows, wanted: dict[date, str]) -> tuple[dict[str, dict[str, set]], dict[str, dict[str, set]], dict[str, dict[str, set]]]:
    """(guarded names, raw names, {election: {INE code: names dropped by the guard}}), each {election: {INE code: set}}, from the rows of the
    "up to 250" workbook (columns: Fecha, Código Elección, Tipo, Código Municipio, Municipio, Código Provincia, Provincia,
    Cargos, Candidatura, Siglas, Cargo electo, Votos).

    A candidate "name" that is also the Candidatura (list) of 2 or more rows of the same town is the name of a list, not of a
    person: a party row with a placeholder in the candidate column. It is dropped from the set; the names are only kept in
    memory, never written."""
    names: dict[str, dict[str, set]] = {e: defaultdict(set) for e in wanted.values()}
    seen: dict[str, dict[str, Counter]] = {e: defaultdict(Counter) for e in wanted.values()}
    for r in rows:
        if len(r) < 12 or not im._is_data_row(r):
            continue
        eid = wanted.get(im.excel_date(r[0]))
        if eid is None:
            continue
        code = im.ine_code(r[5], r[3])
        names[eid][code].add(im._norm_name(r[7]))
        seen[eid][code][im._norm_name(r[8])] += 1
    raw = {e: {c: set(v) for c, v in towns.items()} for e, towns in names.items()}
    dropped: dict[str, dict[str, set]] = {e: {} for e in wanted.values()}
    for eid in names:
        for code, cargos in list(names[eid].items()):
            lists = {n for n, k in seen[eid][code].items() if k >= 2}
            bad = cargos & lists
            if bad:
                names[eid][code] = cargos - bad
                dropped[eid][code] = bad
    return {e: dict(v) for e, v in names.items()}, raw, dropped


def process_rows(closed_rows, open_rows) -> dict:
    """The interim of 1979 from the rows of both workbooks (any iterables of lists of strings)."""
    wanted = {ELECTION_DATE: ELECTION_ID}
    closed, unknown = im.parse_closed(closed_rows, wanted)
    names, raw_names, dropped = guarded_names(open_rows, wanted)
    towns, cargos_by_town = closed[ELECTION_ID], names[ELECTION_ID]
    corpus = im.name_corpus(names)
    munis: dict[str, dict] = {}
    stats = Counter()
    for code, e in towns.items():
        cargos = cargos_by_town.get(code)
        out = im.sanitize_lists(e["lists"], cargos, corpus)
        if code in dropped[ELECTION_ID]:  # what the rule would have done WITHOUT the guard in this town
            raw_out = {x[0] for x in im.sanitize_lists(e["lists"], raw_names[ELECTION_ID][code], corpus)}
            stats["lists_replaced_without_guard"] += len({x[0] for x in out} - raw_out)
        stats["lists_in"] += len(e["lists"])
        stats["lists_out"] += len(out)
        stats["towns_with_candidate_file"] += 1 if cargos else 0
        munis[code] = {**e, "lists": out}
    stats["guard_dropped_names"] = sum(len(v) for v in dropped[ELECTION_ID].values())
    stats["guard_towns"] = len(dropped[ELECTION_ID])
    replaced_by_rule = sum(1 for m in munis.values() for n, a, v, s in m["lists"] if n == im.INDEPENDENT_NAME)
    open_towns = set(cargos_by_town)
    return {
        "election": {"id": ELECTION_ID, "date": ELECTION_DATE.isoformat()},
        "munis": munis,
        "coverage": {
            "closed_towns": len(towns), "open_towns": len(open_towns), "both": len(open_towns & set(towns)),
            "open_only": len(open_towns - set(towns)), "union": len(open_towns | set(towns)),
        },
        "person_rule": {
            "towns_with_candidate_file": stats["towns_with_candidate_file"],
            "lists_before": stats["lists_in"], "lists_after": stats["lists_out"],
            "independent_lists_made": replaced_by_rule,
            "placeholder_names_guarded": stats["guard_dropped_names"], "placeholder_towns": stats["guard_towns"],
            "lists_the_rule_would_have_replaced_without_the_guard": stats["lists_replaced_without_guard"],
        },
        "unknown_descriptions": dict(unknown.most_common(10)),
    }


class InteriorMunicipales1979(Source):
    info = SourceInfo(
        id="interior_municipales_1979",
        title="Elecciones municipales de 1979 por municipio (Resultados Electorales)",
        publisher="Ministerio del Interior",
        homepage="https://datos.gob.es/es/catalogo/e00003801-resultados-electorales",
        license="CC BY 4.0 (declarada en la distribución de datos.gob.es). Se debe citar la fuente y no desnaturalizar el "
        "sentido de la información. Origen de los datos: Ministerio del Interior.",
        description="Electores, votantes, votos válidos, en blanco y nulos, votos y concejales por candidatura en cada "
        "municipio, en las municipales del 3 de abril de 1979 (los mismos ficheros que 2019 y 2023). Sin nombres de "
        "personas: los candidatos independientes se agrupan.",
        used_for=["Resultados de las municipales de 1979 por municipio (elecciones_1979.json)"],
    )

    def fetch(self, force=False):
        ctx = im.ssl_context()
        for f in im.FILES:
            self.download(im.BASE + f, f, force=force, headers=im.HEADERS, expect_binary=True, context=ctx)
        stamp = self.raw_dir / LAST_MODIFIED_FILE
        if (force or not stamp.exists()) and not self.offline:
            files = {}
            for f in im.FILES:
                req = urllib.request.Request(im.BASE + f, method="HEAD", headers=im.HEADERS)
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
        out = process_rows(im.iter_rows(self.raw_dir / im.BIG), im.iter_rows(self.raw_dir / im.SMALL))
        if out["unknown_descriptions"]:
            print(f"    ! descriptions not understood (ignored): {out['unknown_descriptions']}")
        lms = self._last_modified_files()
        print(f"    1979: {out['coverage']}; person rule: {out['person_rule']}")
        return {
            "vintage": f"Resultados Electorales (Interior), municipales 1979, ficheros actualizados el {im.dates_text(lms)}",
            "_files": im.FILES,
            "files_last_modified": lms,
            **out,
        }

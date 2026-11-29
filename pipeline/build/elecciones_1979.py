"""elecciones_1979.json: the municipal election of 3 April 1979 in every municipality (parties, votes, seats, turnout).

Reads the interim `interior_municipales_1979` (Ministerio del Interior, "Resultados Electorales"), `gisco_lau` (today's municipalities)
and `mapspainhist_censos` (the crosswalk from historical codes to today's, the same one as `historia_poblacion.json`). Nothing is
downloaded. Separate file on purpose: `elecciones.json` (2019 and 2023) is not read or written here. The per-year entry has the same
schema, so a later UI can add this file by code and year ("1979").
Format: docs/DATA_CONTRACTS.md "elecciones_1979.json".

Parties, votes, seats and turnout only: NO names of people (the lists that were a person are one list "Candidaturas independientes" in the
interim, here the key "local"). The party key of a list comes from RULES, applied in order to the list name and the acronym as published
(both without accents, upper case); the FIRST rule that matches wins; a list no rule matches is "otros", never a guess. These rules are for
1979 (UCD, CD, PCE/PSUC...) and are not the rules of 2019/2023.

Codes: 1979 municipality -> today's INE code (see `crosswalk`): the same code; else the crosswalk of mapSpainHist (a municipality merged
since: its figures are ADDED to the municipality that absorbed it); else an exact unique name in the province. Nothing is split.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ..sources.interior_municipales import plain
from ..sources.mapspainhist_censos import DOI, RECORD_URL, VERSION
from .elecciones import PARTIES as PARTIES_2023, PERSON_LIKE, norm, short, strip_person

REQUIRES = ["interior_municipales_1979", "mapspainhist_censos", "gisco_lau", "simple.json"]
PRODUCES = ["elecciones_1979.json"]

MAX_BYTES = 4_000_000
ELECTION_ID = "1979"
MIN_SHARE = 0.95  # of the polygon points of the crosswalk (measured: every municipality merged since 1979 is at 0.956 or more)
MIN_MUNIS = 7_500  # municipalities of today with a 1979 result (measured: see the contract)
ACRONYM_MAX = 40
GAP_SHARE = 0.97  # a province whose share of municipalities with a result (of those with a figure in the 1981 census) is below this is listed

# key -> (label, colour, note). Same hex as the key of 2019/2023 when it is the same party or its direct lineage (see the contract).
PARTIES: dict[str, tuple[str, str, str | None]] = {
    "ucd": ("UCD", "#EE7C1A", "Unión de Centro Democrático, con Centristes de Catalunya (CC-UCD)."),
    "psoe": ("PSOE", "#D7263D", "PSOE y el PSC-PSOE (también PSE). El PSOE histórico no cuenta aquí."),
    "pce": ("PCE y PSUC", "#A3236E", "Partido Comunista de España y sus federaciones (PSUC, PCPV, EPK, PCG, PCIB)."),
    "cd": ("Coalición Democrática", "#1F6FB5", "Alianza Popular y sus socios (antecedente del PP)."),
    "ciu": ("CiU", "#1BA7A0", "Convergència i Unió."),
    "pnv": ("PNV", "#0B7A3E", None),
    "hb": ("Herri Batasuna", "#A8C400", "Antecedente de EH Bildu."),
    "psa": ("PSA", "#3FA34D", "Partido Socialista de Andalucía (Partido Andaluz)."),
    "erc": ("ERC", "#F2A900", "Esquerra Republicana de Catalunya (también ERC-FNC)."),
    "ee": ("Euskadiko Ezkerra", "#E0788C", None),
    "bng": ("BNPG", "#6FA8DC", "Bloque Nacional-Popular Galego, antecedente del BNG."),
    "par": ("PAR", "#7A8B2E", "Partido Aragonés Regionalista."),
    "prc": ("PRC", "#B03A6E", "Partido Regionalista de Cantabria."),
    "upn": ("UPN", "#4B5FB3", None),
    "upc": ("Unión del Pueblo Canario", "#8B5A2B", None),
    "ug": ("Unidade Galega", "#B07AA1", None),
    "ort": ("ORT", "#8E1B2D", "Organización Revolucionaria de Trabajadores."),
    "pte": ("PTE y federaciones", "#333333", "Partido del Trabajo de España y sus federaciones (PTA, PTC, PTPV...)."),
    "local": ("Candidaturas locales e independientes", "#8C8C8C", None),
    "otros": ("Otros", "#B8B8B8", None),
}
KEEP_SEPARATE = {"local", "otros"}  # lists of these keys are never added together in a merged municipality

# (key, regex on the list name or None, regex on the acronym or None, plain-language description). Both texts are normalised with
# `norm`. A rule matches when its name regex OR its acronym regex matches. Order matters. The name is matched first by the rules of
# the big parties; the acronym alone never decides for PTA, CD, IU, AI, UN or UP (they mean different things in different places).
RULES: list[tuple[str, str | None, str | None, str]] = [
    ("otros", r"OBRERO ESPANOL (HISTORICO|SECTOR HISTORIC|INDEPENDIENTE)", r"^PSOE[ -](H|INDEP)",
     "otros: the PSOE histórico and other splinters that carry the PSOE name (checked before PSOE)"),
    ("ucd", r"UNION DE CENTRO DD?EMOCRAT|CENTRISTES DE CATALUNYA", r"^(CC-)?UCD\b",
     "UCD: Unión de Centro Democrático (also the Catalan list Centristes de Catalunya-UCD and the misspellings of the file)"),
    ("psoe", r"^PARTIDO SOCI?ALISTA OBRERO ESPANOL$|^PARTIDO SOCIALISTA DE ESPANA$|^PARTIDO SOCIALISTA DE EUSKADI|"
             r"^PARTIT (DEL|DELS) SOCIALISTES DE CATALUNYA|^SOCIALISTES DE CATALUNYA|^PARTIT SOCIALISTA DE CATALUNYA",
     r"^(PSOE|PSC-PSOE|PSE-PSOE|PSE-EE)$|^PSOE - PSC",
     "PSOE: Partido Socialista Obrero Español, its Catalan name (Partit dels Socialistes de Catalunya, PSC-PSOE) and the PSE"),
    ("pce", r"^PARTIDO COMUNISTA (DE ESPANA|DE EUSKADI|DE GALICIA|GALLEGO|DE LES ILLES BALEARS|DEL PAIS VALENCIA)|"
            r"^PARTIT SOCIALISTA UNIFICAT DE CATALUNYA|^PARTIT COMUNISTA DE", r"^(PCE|PSUC|PCPV|PCIB|PCE-EPK|EPK)\b",
     "PCE and PSUC: Partido Comunista de España and its federations (Euskadi, Galicia, Balears, País Valenciano) and the PSUC; "
     "other communist parties (MC, LCR, ORT, PCT, PCOE...) are not in it"),
    ("cd", r"^COALICION DEMOCRATICA( (?!INDEPENDIENTES$)|$)", None, "CD: Coalición Democrática (Alianza Popular), by name only: the acronym CD also names local lists"),
    ("ciu", r"^CONVERGENCIA (I|Y) UNIO", r"^(CIU|CDC-UDC)\b", "CiU: Convergència i Unió"),
    ("pnv", r"PARTIDO NACIONALISTA VASCO|EUZKO ALDERDI JELTZALEA", r"^(PNV|EAJ)(\b|-)", "PNV: EAJ-PNV"),
    ("hb", r"^HERRI BATASUNA", r"^HB$", "HB: Herri Batasuna"),
    ("psa", r"^PARTIDO SOCIALISTA DE ANDALUCIA", r"^PSA\b", "PSA: Partido Socialista de Andalucía (Partido Andaluz)"),
    ("erc", r"^ESQUERRA REPUBLICANA", r"^ERC\b", "ERC: Esquerra Republicana de Catalunya, also ERC-FNC"),
    ("ee", r"^EUSKADIKO (EZKERRA|EZQUERRA|ESKERRA)", r"^EE$", "EE: Euskadiko Ezkerra"),
    ("bng", r"^BLOQUE NACIONAL POPULAR GAL|^BLOQUE NACIONALISTA", r"^BN-?PG$", "BNPG: Bloque Nacional-Popular Galego"),
    ("par", r"^PARTIDO ARAGONES", r"^PAR$", "PAR: Partido Aragonés Regionalista"),
    ("prc", r"^PARTIDO REGIONALISTA DE CANTABRIA", r"^PRC$", "PRC: Partido Regionalista de Cantabria"),
    ("upn", r"^UNION DEL PUEBLO NAVARRO", r"^UPN$", "UPN: Unión del Pueblo Navarro"),
    ("upc", r"^UNION DEL PUEBLO CANARIO", r"^UPC$", "UPC: Unión del Pueblo Canario"),
    ("ug", r"^UNIDADE GALEGA", r"^UG$", "UG: Unidade Galega"),
    ("ort", r"^ORGANIZACION REVOLUCIONARIA DE (LOS )?TRABAJADORES", r"^ORT$", "ORT: Organización Revolucionaria de Trabajadores"),
    ("pte", r"^PARTIDO DEL TRABAJO|^PARTIT DEL TREBALL", r"^PTE$",
     "PTE: Partido del Trabajo de España and its federations (PTA in Andalucía and in Aragón, PTC, PTPV, PTE of Euskadi), by name"),
    ("local", r"^CANDIDATURAS? INDEPENDIENTES?|AGRUPACI|ELECTORES|ELECTORS|INDEPEND|INDEPENT|VECIN|VEINS|PLATAFORMA|^GRUPO |"
             r"ASAMBLEA|ASOCIACION|^COORDINADORA", r"^(INDEP|INDP|INDT|IND/|AGRUP|AGR |AGR$|AE/|AE$|AE INDEP)",
     "local: the lists that say in their name they are independent, a group of voters, of neighbours, a platform, an assembly, an "
     "association, a \"grupo\" or a coordinator, the acronyms INDEP/n, AGRUP/n, AE, and the independent persons (\"Candidaturas independientes\")"),
]
_COMPILED = [(k, re.compile(n) if n else None, re.compile(a) if a else None) for k, n, a, _ in RULES]


def classify(name: str, acronym: str) -> str:
    """The 1979 party key of a list: the first of RULES that matches its name or its acronym, else "otros"."""
    n, a = norm(name), norm(acronym)
    for key, rn, ra in _COMPILED:
        if (rn and rn.search(n)) or (ra and ra.search(a)):
            return key
    return "otros"


# ---------------------------------------------------------------- codes
def town_keys(name: str) -> set[str]:
    """Comparable forms of a municipality name: no accents, upper case, "X, EL" = "EL X" = "X (EL)", each part of "A / B"."""
    out = set()
    for part in re.split(r"\s*/\s*", name):
        s = plain(part).upper().strip()
        m = re.match(r"^(.*?)(?:,\s*|\s*\()(EL|LA|LOS|LAS|L'|ELS|LES|O|A|OS|AS|SA|SES|ES)\)?$", s)
        if m:
            s = m.group(2) + " " + m.group(1)
        out.add(re.sub(r"[^A-Z0-9]", "", s))
    out.discard("")
    return out


def crosswalk(rows: dict[str, dict], current: dict[str, str], to: dict) -> tuple[dict[str, tuple[str, str]], list[dict]]:
    """({1979 code: (today's code, how)}, unmatched). `rows` = {1979 code: entry with name and province}, `current` = {today's code:
    name}, `to` = the crosswalk of mapSpainHist {historical code: {"to", "share"}}. how = "same" | "merged" | "name"."""
    out: dict[str, tuple[str, str]] = {}
    unmatched: list[dict] = []
    by_prov: dict[str, list[tuple[str, set]]] = defaultdict(list)
    for code, name in current.items():
        by_prov[code[:2]].append((code, town_keys(name)))
    for code, e in rows.items():
        if code in current:
            out[code] = (code, "same")
            continue
        t = to.get(code)
        mine = town_keys(e["name"])
        hits = [c for c, ks in by_prov[code[:2]] if ks & mine and c not in rows]
        # The name wins over the polygon crosswalk when it names ONE present-day municipality with no row of its own that is not the
        # target of the crosswalk: a historical code absorbed before 1979 (its target already has its own row) is then a reused code.
        if t and t.get("to") in current and (t.get("share") or 0) >= MIN_SHARE and not (len(hits) == 1 and hits[0] != t["to"]):
            out[code] = (t["to"], "merged")
            continue
        if len(hits) == 1:
            out[code] = (hits[0], "name")
        else:
            unmatched.append({"code": code, "name": e["name"], "province": e["province"], "electores": e.get("electores")})
    return out, unmatched


# ---------------------------------------------------------------- entries
def has_data(e: dict) -> bool:
    """A municipality with a result: some list got a vote or a seat, or valid votes are counted."""
    return any(v > 0 or s > 0 for _, _, v, s in e["lists"]) or (e.get("validos") or 0) > 0


def _sum(values: list):
    got = [v for v in values if v is not None]
    return sum(got) if got else None


def merge_entries(entries: list[dict]) -> dict:
    """One entry from the entries of the 1979 municipalities that are one municipality today. Numbers are added; with several
    components the lists of the same party key are added (the acronym of the biggest one), except `local` and `otros` (distinct local
    lists are never merged). With a single component the lists are kept exactly as published."""
    lists = [(classify(n, a), a, v, s) for e in entries for n, a, v, s in e["lists"]]
    if len(entries) > 1:
        agg: dict[str, list] = {}
        rest = []
        for key, a, v, s in sorted(lists, key=lambda x: -x[2]):
            if key in KEEP_SEPARATE:
                rest.append((key, a, v, s))
            elif key in agg:
                agg[key][2] += v
                agg[key][3] += s
            else:
                agg[key] = [key, a, v, s]
        lists = [tuple(x) for x in agg.values()] + rest
    return {
        **{k: _sum([e.get(k) for e in entries]) for k in ("electores", "votantes", "validos", "blancos", "nulos")},
        "lists": lists,
    }


def winner(lists: list) -> tuple[str | None, list[str] | None]:
    """(win key, tie keys): the key of the list with the most votes. If the top vote is shared by lists of DIFFERENT keys, win is None
    and the tie says which keys; tied lists of the same key (two independent groups) give that key. No votes: (None, None)."""
    if not lists or lists[0][2] <= 0:
        return None, None
    top = lists[0][2]
    keys = sorted({k for k, _, v, _ in lists if v == top})
    return (keys[0], None) if len(keys) == 1 else (None, keys)


def election_entry(m: dict, town: str = "") -> dict:
    lists = [(k, short(a, town), v, s) for k, a, v, s in m["lists"] if v > 0 or s > 0]
    lists.sort(key=lambda x: (-x[2], -x[3], x[1]))
    electores, votantes = m.get("electores"), m.get("votantes")
    counts = ("electores", "votantes", "validos", "blancos", "nulos")
    if lists and all(m.get(k) == 0 for k in counts):
        # The file gives literal 0s for every count while its lists have votes: the counts are missing, not zero (null, never 0).
        m = {**m, **{k: None for k in counts}}
        electores = votantes = None
    part = round(100 * votantes / electores, 1) if electores and votantes is not None and votantes <= electores else None
    win, tie = winner(lists)
    out = {
        "electores": electores, "votantes": votantes, "part": part, "validos": m.get("validos"), "blancos": m.get("blancos"),
        "nulos": m.get("nulos"), "concejales": sum(s for *_, s in lists) if lists else None, "win": win,
        "lists": [list(x) for x in lists],
    }
    if tie:
        out["tie"] = tie
    return out


def assemble(interim: dict, current: dict[str, str], to: dict, pop81: set, parents: dict, towns: dict[str, str] | None = None) -> dict:
    """Everything of the output except the meta texts: entries by today's code, the crosswalk report and the coverage."""
    towns = towns or {}
    rows = interim["munis"]
    cw, unmatched = crosswalk(rows, current, to)
    groups: dict[str, list[str]] = defaultdict(list)
    for code, (target, how) in cw.items():
        groups[target].append(code)
    entries: dict[str, dict] = {}
    absorbed: dict[str, list[str]] = {}
    incomplete: list[str] = []
    empty_rows: list[str] = []
    for target, codes in sorted(groups.items()):
        comps = [rows[c] for c in sorted(codes)]
        usable = [e for e in comps if has_data(e)]
        if not usable:
            empty_rows.append(target)
            continue
        before = sum(v for e in usable for _, _, v, _ in e["lists"])
        merged = merge_entries(usable)
        if sum(v for _, _, v, _ in merged["lists"]) != before:
            raise ValueError(f"elecciones_1979: {target}: list votes changed in the merge")
        if len(usable) > 1 and merged["validos"] != sum(e.get("validos") or 0 for e in usable):
            raise ValueError(f"elecciones_1979: {target}: valid votes are not the sum of the components")
        entries[target] = election_entry(merged, towns.get(target, ""))
        others = sorted(c for c in codes if c != target)
        if others:
            absorbed[target] = others
        if len(usable) < len(comps):
            incomplete.append(target)
    created, created_no_result, no_info, existed = {}, [], [], []
    for code in sorted(current):
        if code in entries or code in empty_rows:
            continue
        if code in pop81:
            existed.append(code)
            continue
        parent = (parents.get(code) or {}).get("1981")
        if parent and parent not in current:  # a parent that was itself merged since: the municipality it became
            t = to.get(parent) or {}
            parent = t.get("to") if (t.get("share") or 0) >= MIN_SHARE else None
        if parent in entries:
            created[code] = parent
        elif parent:
            created_no_result.append(code)
        else:
            no_info.append(code)
    return {
        "entries": entries, "how": {c: h for c, (_, h) in cw.items()}, "by_name": {c: t for c, (t, h) in cw.items() if h == "name"},
        "absorbed": absorbed, "incomplete": incomplete,
        "unmatched": unmatched, "parte_de": created,
        "breakdown": {
            "with_result": len(entries), "row_without_data": len(empty_rows), "existed_in_1981_no_row": len(existed),
            "created_later_with_parte_de": len(created), "created_later_parent_without_result": len(created_no_result),
            "no_information": len(no_info),
        },
    }


def lists_vs_valid(entries: dict[str, dict]) -> dict:
    """How the published list votes compare with validos - blancos (votes to candidatures): equal, below, above (codes of 'above')."""
    equal = below = 0
    above: list[str] = []
    for code, e in entries.items():
        if e["validos"] is None or e["blancos"] is None:
            continue
        s = sum(v for _, _, v, _ in e["lists"])
        d = s - (e["validos"] - e["blancos"])
        if d == 0:
            equal += 1
        elif d < 0:
            below += 1
        else:
            above.append(code)
    return {"equal": equal, "below": below, "above": len(above), "above_codes": sorted(above)}


def build() -> None:
    interim = load_interim("interior_municipales_1979")
    mh = load_interim("mapspainhist_censos")
    gisco = load_interim("gisco_lau")["municipalities"]
    current = {m["code"]: m["name"] for m in gisco}
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    towns = {r[0]: r[1] for r in simple["munis"]["rows"]}
    a = assemble(interim, current, mh["to"], set(mh["pop"]["1981"]), mh["parents"], towns)
    if a["unmatched"]:
        print(f"    ! {len(a['unmatched'])} municipalities of 1979 without a present-day code: {a['unmatched'][:5]}")
    entries = a["entries"]
    lms = interim.get("files_last_modified") or {}
    file_date = max(lms.values()) if lms else None
    when = f"{file_date[8:10]}-{file_date[5:7]}-{file_date[:4]}" if file_date else "fecha desconocida"
    cov = interim["coverage"]
    how = Counter(a["how"].values())
    rows_with_data = sum(1 for e in interim["munis"].values() if has_data(e))
    ties = sum(1 for e in entries.values() if e.get("tie"))
    lv = lists_vs_valid(entries)
    pop81 = set(mh["pop"]["1981"])
    existing: Counter = Counter(c[:2] for c in current if c in pop81)
    got: Counter = Counter(c[:2] for c in entries if c in pop81)
    gaps = {p: [existing[p], got[p]] for p in sorted(existing) if got[p] < GAP_SHARE * existing[p]}
    totals: dict[str, dict] = {k: {"votes": 0, "seats": 0, "won": 0} for k in PARTIES}
    for e in entries.values():
        for k, _, v, s in e["lists"]:
            totals[k]["votes"] += v
            totals[k]["seats"] += s
        if e["win"]:
            totals[e["win"]]["won"] += 1
    doc = {
        "meta": {
            "source": "Ministerio del Interior, Resultados Electorales (datos abiertos)",
            "url": "https://datos.gob.es/es/catalogo/e00003801-resultados-electorales",
            "license": "CC BY 4.0",
            "attribution": f"Origen de los datos: Ministerio del Interior. Fichero de {when}. Los municipios fusionados desde 1979 se "
                           f"emparejan con el cruce de municipios de Vall Prat, P. (2026), Historical municipal boundaries of Spain, "
                           f"1900-2001, Zenodo, doi {DOI} ({VERSION}), CC BY 4.0, a partir de los censos del INE y de las líneas límite "
                           "del IGN (SIANE, CC BY 4.0, ign.es); los votos de los municipios fusionados se suman.",
            "file_date": file_date,
            "elections": [{"id": ELECTION_ID, "date": interim["election"]["date"]}],
            "list_columns": ["party", "acronym", "votes", "seats"],
            "notes": [
                "No incluye voto CERA (residentes en el extranjero): en 1979 el fichero no lo trae.",
                "\"Lista más votada\" no es necesariamente el partido del alcalde: la alcaldía se decide en el pleno y puede haber "
                "pactos. En 1979 los pactos de izquierda y de la UCD cambiaron muchas alcaldías.",
                "Empate: si la lista con más votos la comparten listas de partidos distintos, win es null y tie dice qué partidos "
                "empatan. Dos listas independientes empatadas dan la clave local.",
                "En los municipios de hasta 250 habitantes se vota con listas abiertas: los votos por lista pueden no sumar los votos a "
                "candidaturas del fichero (votos válidos menos votos en blanco). Se publican como los da Interior.",
                "Las candidaturas de 1979 son las de entonces (UCD, Coalición Democrática, PCE, PSUC...): no son comparables una a una "
                "con las de 2019 y 2023. Las claves de partido de este fichero son propias de 1979.",
                "Los municipios que desde 1979 se fusionaron con otro suman aquí sus votos al municipio actual (sumados); los creados "
                "después no tienen resultado propio y parte_de dice de qué municipio formaban parte.",
                "Sin datos: el fichero de Interior no trae fila de 1979 para varios cientos de municipios (la mitad de Ávila, entre otros: "
                "coverage.provinces_with_gaps) ni resultado en otros "
                f"{len(interim['munis']) - rows_with_data}; no se inventa nada y no tienen clave de elección.",
                "Ocho municipios de Badajoz (06078, 06079, 06080, 06081, 06091, 06108, 06111, 06115) traen en el fichero 0 en electores, votantes, "
                "votos válidos, blancos y nulos pero con votos por lista: son datos que faltan y se publican como null, no como 0.",
                "Sin resultado: las filas sin ninguna lista con voto o escaño ni votos válidos no tienen clave de elección; en 94 de ellas "
                "el fichero trae electores (21.565 en total) con 0 votantes: esos electores no se suman a los totales.",
                "Los electores y los votantes son los del fichero, sin corregir: en unos cientos de municipios pequeños la participación sale "
                "muy baja (censos electorales sin depurar o errores del fichero; coverage.turnout_below_35) y en unos pocos hay más votantes "
                "que electores (part es null).",
                "win = la clave de partido de la lista que más votos tuvo en el municipio.",
            ],
            "party_rules": [{"key": k, "rule": d} for k, _, _, d in RULES] + [
                {"key": "otros", "rule": "otros: any list no rule above matches (never guessed)"}],
            "tie_rule": "win null + tie [keys] when the top vote is shared by lists of different party keys",
            "coverage": {
                "workbook_more_than_250_municipalities": cov["closed_towns"], "workbook_up_to_250_municipalities": cov["open_towns"],
                "in_both_workbooks": cov["both"], "only_in_up_to_250": cov["open_only"], "municipalities_1979_in_the_files": cov["union"],
                "municipalities_1979_with_data": rows_with_data, "municipalities_1979_without_data": len(interim["munis"]) - rows_with_data,
                "present_day_municipalities": len(current), "present_day_with_result": len(entries),
                "present_day_breakdown": a["breakdown"],
                "same_code": how["same"], "merged_since_1979": how["merged"], "matched_by_name": how["name"], "unmatched": len(a["unmatched"]),
                "ties": ties, "lists_vs_valid": {k: v for k, v in lv.items()},
                "provinces_with_gaps": gaps,
                "turnout_below_35": sum(1 for e in entries.values() if e["part"] is not None and e["part"] < 35),
                "votantes_above_electores": sorted(c for c, e in entries.items() if e["votantes"] is not None and e["electores"] is not None
                                                   and e["votantes"] > e["electores"]),
            },
            "totals": totals,
            "crosswalk": "Código igual si es un código actual; si no, el cruce de mapSpainHist (puntos del polígono histórico dentro del "
                         "municipio actual, al menos el 95 %); si no, el mismo nombre exacto y único en la provincia. Un municipio dividido "
                         "o sin polígono quedaría sin emparejar (unmatched) y no se reparte nunca.",
            "unmatched": a["unmatched"],
            "sumados": a["absorbed"],
            "sumados_incompletos": a["incomplete"],
            "by_name": a["by_name"],
            "crosswalk_source": {"record": RECORD_URL, "doi": DOI, "version": VERSION},
        },
        "parties": {k: {"label": lab, "color": col, **({"note": note} if note else {})} for k, (lab, col, note) in PARTIES.items()},
        "munis": {c: {ELECTION_ID: e} for c, e in sorted(entries.items())},
        "parte_de": dict(sorted(a["parte_de"].items())),
    }
    size = len(json.dumps(doc, separators=(",", ":")).encode())
    if size > MAX_BYTES:
        raise RuntimeError(f"elecciones_1979.json is {size / 1e6:.2f} MB, over the {MAX_BYTES / 1e6:.1f} MB limit")
    write_web("elecciones_1979.json", doc)
    print(f"    {len(entries)} municipalities with a 1979 result ({rows_with_data} rows with data), {len(a['parte_de'])} with parte_de, "
          f"{ties} ties, {len(a['absorbed'])} merged since 1979, {size / 1e6:.2f} MB; breakdown {a['breakdown']}")


# ---------------------------------------------------------------- check (run by `python -m pipeline check`)
LEVEL_ELECTORES = (24_000_000, 28_000_000)  # the real total is about 26.8 million
CONCEJALES = (65_000, 70_000)  # the real total is about 67,500
TURNOUT = (55.0, 70.0)  # the real turnout was 62.5 %
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
# Acronyms in Title Case that the 2019/2023 rule would take for a person: truncated forms of "Agrupación electoral", "Candidatura
# independiente", "Grupo independiente"..., checked by hand against their list names (21 acronyms of 65 list names): none is a person.
NOT_PEOPLE_1979 = {
    "Ag Elect", "Agr El Vi", "Agr Elec", "Agr Elect", "Agr Electo", "Agr Indepe", "Agr Jovene", "Agr Saigol", "Agr Sot", "Agrup Elec",
    "Agrup Inde", "Agrup San", "Agrupac Sa", "Ay In", "Can Ind", "Dem Mun", "Grup Indep", "Grupo Indep", "In Can", "In Dem", "Urrozko Elk",
}


def person_acronym(acr: str) -> bool:
    """The 2019/2023 rule unchanged (`PERSON_LIKE`: Title Case words, or UPPER CASE words that start with a given name) minus the
    reviewed abbreviations of NOT_PEOPLE_1979. Strict on purpose: a new Title Case acronym fails until someone looks at it."""
    return bool(PERSON_LIKE.match(acr)) and acr not in NOT_PEOPLE_1979


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = web_dir / "elecciones_1979.json"
    if not path.exists():
        return [("NOTE", "elecciones_1979.json not built")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    size = path.stat().st_size
    out.append(("PASS" if size < MAX_BYTES else "FAIL", f"elecciones_1979.json {size / 1e6:.2f} MB (limit {MAX_BYTES / 1e6:.1f} MB)"))
    meta, parties, munis = doc.get("meta") or {}, doc.get("parties") or {}, doc.get("munis") or {}
    ok = all(meta.get(k) for k in ("source", "license", "attribution", "file_date", "elections", "notes", "coverage", "party_rules", "tie_rule"))
    out.append(("PASS" if ok and "Ministerio del Interior" in meta.get("attribution", "") else "FAIL",
                "meta has the source, CC BY 4.0 licence, attribution to the Ministerio del Interior with the file date, elections, notes, coverage, rules"))
    entries = {c: v[ELECTION_ID] for c, v in munis.items() if ELECTION_ID in v}
    out.append(("PASS" if len(entries) >= MIN_MUNIS and len(entries) == len(munis) else "FAIL",
                f"{len(entries)} municipalities with a 1979 result (need {MIN_MUNIS}+)"))
    cov = meta.get("coverage") or {}
    bd = cov.get("present_day_breakdown") or {}
    out.append(("PASS" if cov.get("present_day_with_result") == len(entries) and sum(bd.values()) == cov.get("present_day_municipalities")
                else "FAIL", "meta.coverage: the present-day breakdown adds up to every municipality and the number with a result matches the file"))
    out.append(("PASS" if cov.get("unmatched") == 0 and not meta.get("unmatched") else "FAIL",
                f"every municipality of 1979 with data has a present-day code (unmatched {cov.get('unmatched')})"))
    bad_keys = {k for e in entries.values() for k, *_ in e["lists"] if k not in parties}
    bad_col = [k for k, p in parties.items() if not HEX.match(p.get("color", ""))]
    out.append(("PASS" if not bad_keys and not bad_col and parties.get("otros") else "FAIL",
                "every party key of the lists is declared and every colour is #rrggbb" + (f" (unknown {sorted(bad_keys)[:5]}, bad {bad_col[:5]})" if bad_keys or bad_col else "")))
    # the keys shared with elecciones.json keep its colour (2019/2023 are not touched)
    ref = web_dir / "elecciones.json"
    colours = ({k: p["color"] for k, p in json.loads(ref.read_text(encoding="utf-8"))["parties"].items()} if ref.exists()
               else {k: col for k, (_, col) in PARTIES_2023.items()})
    shared = {k: col for k, col in colours.items() if k in parties and k in PARTIES}
    diff = [k for k, col in shared.items() if parties[k]["color"].lower() != col.lower()]
    out.append(("PASS" if not diff else "FAIL", f"the {len(shared)} party keys shared with elecciones.json use its colour" + (f" (differ: {diff})" if diff else "")))
    # arithmetic of each municipality
    seats_off = [c for c, e in entries.items() if e["concejales"] != (sum(s for *_, s in e["lists"]) if e["lists"] else None)]
    neg = [c for c, e in entries.items() if any(v < 0 or s < 0 for _, _, v, s in e["lists"])]
    order = [c for c, e in entries.items() if any(e["lists"][i][2] < e["lists"][i + 1][2] for i in range(len(e["lists"]) - 1))]
    out.append(("PASS" if not (seats_off or neg or order) else "FAIL", "concejales = sum of the seats, no negative votes, lists sorted by votes"
                + (f" (e.g. {(seats_off + neg + order)[:3]})" if seats_off or neg or order else "")))
    over = [c for c, e in entries.items() if e["validos"] is not None and e["votantes"] is not None and e["validos"] > e["votantes"]]
    above = [c for c, e in entries.items() if e["votantes"] is not None and e["electores"] is not None and e["votantes"] > e["electores"]]
    out.append(("PASS" if not over and len(above) <= 25 else "FAIL",
                f"votos válidos never above votantes; {len(above)} municipalities with more votantes than electores (their part is null, max 25)"))
    zeros = [c for c, e in entries.items() if e["lists"] and all(e[k] == 0 for k in ("electores", "votantes", "validos", "blancos", "nulos"))]
    out.append(("PASS" if not zeros else "FAIL", "no municipality with list votes has all five counts at 0 (missing counts are null)"
                + (f" (e.g. {zeros[:3]})" if zeros else "")))
    # lists vs valid votes: recomputed here and compared with the numbers of the meta (never vacuous)
    lv = lists_vs_valid(entries)
    declared = cov.get("lists_vs_valid") or {}
    same = all(declared.get(k) == lv[k] for k in ("equal", "below", "above", "above_codes"))
    share_equal = lv["equal"] / max(1, len(entries))
    out.append(("PASS" if same and share_equal >= 0.70 and lv["above"] <= 120 else "FAIL",
                f"list votes vs valid votes minus blank: {lv['equal']} equal, {lv['below']} below (open lists of the towns of up to 250), "
                f"{lv['above']} above (source quirks, listed in meta); recomputed numbers match the meta"))
    # national totals
    tot_e = sum(e["electores"] or 0 for e in entries.values())
    tot_v = sum(e["votantes"] or 0 for e in entries.values())
    tot_s = sum(e["concejales"] or 0 for e in entries.values())
    rate = 100 * tot_v / tot_e if tot_e else 0
    out.append(("PASS" if LEVEL_ELECTORES[0] <= tot_e <= LEVEL_ELECTORES[1] else "FAIL", f"electores {tot_e:,} (plausible {LEVEL_ELECTORES[0]:,}-{LEVEL_ELECTORES[1]:,})"))
    out.append(("PASS" if TURNOUT[0] <= rate <= TURNOUT[1] else "FAIL", f"national turnout {rate:.1f} % (plausible {TURNOUT[0]:.0f}-{TURNOUT[1]:.0f} %)"))
    out.append(("PASS" if CONCEJALES[0] <= tot_s <= CONCEJALES[1] else "FAIL", f"concejales {tot_s:,} (plausible {CONCEJALES[0]:,}-{CONCEJALES[1]:,}, about 67,500)"))
    tot = meta.get("totals") or {}
    t_ok = (sum(t["votes"] for t in tot.values()) == sum(v for e in entries.values() for _, _, v, _ in e["lists"])
            and sum(t["seats"] for t in tot.values()) == tot_s and sum(t["won"] for t in tot.values()) == sum(1 for e in entries.values() if e["win"]))
    out.append(("PASS" if t_ok else "FAIL", "meta.totals (votes, seats, municipalities won by party) agree with the lists of the file"))
    # ties and winners
    bad_tie = []
    for c, e in entries.items():
        top = e["lists"][0][2] if e["lists"] else 0
        keys = sorted({k for k, _, v, _ in e["lists"] if v == top}) if top > 0 else []
        if e.get("tie"):
            if e["win"] is not None or e["tie"] != keys or len(keys) < 2:
                bad_tie.append(c)
        elif (e["win"] is None) != (top <= 0 or len(keys) > 1) or (e["win"] is not None and e["win"] != keys[0]):
            bad_tie.append(c)
    out.append(("PASS" if not bad_tie else "FAIL", f"win and tie agree with the votes ({sum(1 for e in entries.values() if e.get('tie'))} ties, win null)"
                + (f" (e.g. {bad_tie[:3]})" if bad_tie else "")))
    # people
    people = sorted({a for e in entries.values() for _, a, *_ in e["lists"] if person_acronym(a)})
    out.append(("PASS" if not people else "FAIL", "no list acronym looks like the name of a person (given name first, Title Case or UPPER CASE)"
                + (f" (e.g. {people[:5]})" if people else "")))
    simple_path = web_dir / "simple.json"
    towns = {r[0]: r[1] for r in json.loads(simple_path.read_text(encoding="utf-8"))["munis"]["rows"]} if simple_path.exists() else {}
    named = sorted({a for c, e in entries.items() for _, a, *_ in e["lists"] if strip_person(a.rstrip("…"), towns.get(c, "")) != a.rstrip("…")})
    out.append(("PASS" if not named else "FAIL", "no list label carries a given name and a surname"
                + (f" (e.g. {named[:5]})" if named else "")))
    from ..check import privacy_violations
    bad = privacy_violations(doc)
    out.append(("PASS" if not bad else "FAIL", "privacy structure clean (no key or value like a person, DNI or tax id)" + (f" ({bad[:3]})" if bad else "")))
    out.append(("PASS" if not [k for e in entries.values() for k in e if k not in
                ("electores", "votantes", "part", "validos", "blancos", "nulos", "concejales", "win", "lists", "tie")]
                else "FAIL", "entries hold only the documented numeric and party fields (no name field)"))
    if towns:
        unknown = [c for c in list(munis) + list(doc.get("parte_de") or {}) if c not in towns]
        out.append(("PASS" if not unknown else "FAIL", "every municipality code is in simple.json" + (f" ({len(unknown)} not, e.g. {unknown[:3]})" if unknown else "")))
    pd = doc.get("parte_de") or {}
    out.append(("PASS" if all(p in munis and c not in munis for c, p in pd.items()) else "FAIL",
                f"{len(pd)} parte_de: each parent has a 1979 result and the municipality itself has none"))
    return out

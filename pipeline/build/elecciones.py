"""elecciones.json: the municipal elections of 2023 and 2019 in every municipality (parties, votes, seats, turnout).

Reads the interim `interior_municipales` (Ministerio del Interior, "Resultados Electorales"). Nothing is downloaded.
Format: see docs/DATA_CONTRACTS.md "elecciones.json".

Parties, votes, seats and turnout only: NO names of people. The lists that were a person standing alone are already one
list "Candidaturas independientes" in the interim (see sources/interior_municipales.py); here they become the key "local".

The party key of a list comes from RULES, applied in order to the list name and the acronym as published (both without
accents, upper case): the FIRST rule that matches wins; a list no rule matches is "otros", never a guess.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ..sources.interior_municipales import plain

REQUIRES = ["interior_municipales", "simple.json"]
PRODUCES = ["elecciones.json"]

MAX_BYTES = 6_000_000
TOP = {"2023": 8, "2019": 5}  # lists kept per municipality and election
ACRONYM_MAX = 40
PARTY_NOTES = {"sumar": "Sumar, Podemos, Izquierda Unida y sus confluencias (Más Madrid, los Comuns, Alianza Verde, Equo, "
                      "Elkarrekin Podemos, Con Andalucía) cuentan como una sola familia: en cada municipio se presentan "
                      "con marcas distintas y no se pueden separar de forma fiable."}

# key -> (label, colour). Order = the order of the contract.
PARTIES: dict[str, tuple[str, str]] = {
    "pp": ("PP", "#1F6FB5"),
    "psoe": ("PSOE", "#D7263D"),
    "vox": ("Vox", "#5CA83A"),
    "sumar": ("Sumar, Podemos e IU", "#A3236E"),
    "erc": ("ERC", "#F2A900"),
    "junts": ("Junts", "#1BA7A0"),
    "pnv": ("PNV", "#0B7A3E"),
    "ehbildu": ("EH Bildu", "#A8C400"),
    "bng": ("BNG", "#6FA8DC"),
    "cc": ("Coalición Canaria", "#E8C500"),
    "upn": ("UPN", "#4B5FB3"),
    "cs": ("Ciudadanos", "#EE7C1A"),
    "compromis": ("Compromís", "#C7691B"),
    "par": ("PAR", "#7A8B2E"),
    "cha": ("CHA", "#9B4F96"),
    "prc": ("PRC", "#B03A6E"),
    "upl": ("UPL", "#6E4B8B"),
    "existe": ("Teruel y Aragón Existe", "#3E8E7E"),
    "local": ("Candidaturas locales e independientes", "#8C8C8C"),
    "otros": ("Otros", "#B8B8B8"),
}

CATALONIA = frozenset({"08", "17", "25", "43"})
VALENCIA = frozenset({"03", "12", "46"})  # Comunitat Valenciana
ARAGON, CANTABRIA, NAVARRA, CANARIAS = frozenset({"22", "44", "50"}), frozenset({"39"}), frozenset({"31"}), frozenset({"35", "38"})
CASTILLA_Y_LEON = frozenset({"05", "09", "24", "34", "37", "40", "42", "47", "49"})

# (key, regex on the list name or None, regex on the acronym or None, plain-language description, provinces or None).
# Both texts are normalised with `norm` (no accents, upper case, single spaces). A rule matches when its name regex OR its
# acronym regex matches, and only in the provinces it names (None = everywhere; the province is the first two digits of
# the INE code). The order is part of the rule set: the national brands come first (those that START with a big party's
# name, then the regional brands with their region guard), the local rule last. An acronym alone never moves a list into
# Sumar, PAR or UPL: a local list called "... - AV" or "... - UP" is not Alternativa Verde or Unidas Podemos.
RULES: list[tuple[str, str | None, str | None, str, frozenset | None]] = [
    ("pp", r"^PARTIDO POPULAR|^PARTIT POPULAR", r"^PP(\b|-)",
     "PP: Partido Popular (and its regional names), acronym PP or PP-...", None),
    ("psoe", r"^PARTIDO SOCIALISTA|^PARTIT SOCIALISTA|^PARTIT DELS SOCIALISTES|^PARTIDO DOS SOCIALISTAS|SOCIALISTA OBRERO",
     r"^(PSOE|PSE-EE|PSN|PSIB|PSDEG|PSG|PSPV)\b",
     "PSOE: Partido Socialista and its federations (PSE-EE in Euskadi, PSN, PSIB, PSdeG, PSOE-A)", None),
    ("psoe", r"PARTIT DELS SOCIALISTES|\bPSC\b|CANDIDATURA DE PROGRES", r"\bPSC\b|(^|[- ])CP$",
     "PSOE in Catalonia (provinces 08, 17, 25, 43): the PSC in any place of the name or the acronym (\"X - PSC - CP\"), "
     "\"Partit dels Socialistes de Catalunya\" and \"Candidatura de Progrés\" (CP), also behind a local brand", CATALONIA),
    ("vox", r"^VOX\b", r"^VOX\b", "Vox", None),
    ("cs", r"CIUDADANOS-PARTIDO DE LA CIUDADANIA|CIUTADANS|CIUDADANOS - PARTIDO DE LA CIUDADANIA|^CIUDADANOS-TU ARAGON|"
           r"^CIUDADANOS - CS$", r"^CS(-|$)", "Ciudadanos: Ciudadanos-Partido de la Ciudadanía, Ciutadans, Cs-Tú Aragón", None),
    ("compromis", r"COMPROMIS PER|ACORD PER GUANYAR|^MES COMPROMIS|^COMPROMIS\b|COALICIO COMPROMIS|BLOC-COMPROMIS|"
                  r"COMPROMIS MUNICIPAL", r"^COMPROMIS\b",
     "Compromís, only in the Comunitat Valenciana (provinces 03, 12, 46): \"Compromís per ...\", \"Acord per Guanyar\", "
     "\"Més Compromís\", \"Coalició Compromís\", \"Bloc-Compromís\" and the municipal brand \"Compromís Municipal\" "
     "(\"Compromiso\" is not Compromís)", VALENCIA),
    ("junts", r"\bJUNTS\b", r"^(JXCAT|JUNTS|JXC)\b", "Junts: any list with Junts in the name, only in Catalonia", CATALONIA),
    ("erc", r"ESQUERRA REPUBLICANA|\bERC\b", r"^ERC\b", "ERC: Esquerra Republicana", None),
    ("erc", r"ACORD MUNICIPAL", None, "ERC in Catalonia: the municipal brand \"Acord Municipal\" (ERC's local label)", CATALONIA),
    ("junts", r"COMPROMIS MUNICIPAL", None,
     "Junts in Catalonia: the municipal brand \"Compromís Municipal\" (in the Comunitat Valenciana it is Compromís, rule above)",
     CATALONIA),
    ("pnv", r"EUZKO ALDERDI JELTZALEA|PARTIDO NACIONALISTA VASCO", r"^(EAJ|PNV)\b", "PNV: EAJ-PNV", None),
    ("ehbildu", r"EUSKAL HERRIA BILDU|\bBILDU\b", r"^EH ?BILDU", "EH Bildu", None),
    ("bng", r"^BLOQUE NACIONALISTA GALEGO", r"^BNG\b", "BNG: Bloque Nacionalista Galego", None),
    ("cc", r"COALICION CANARIA", r"^CCA?(-PNC)?$", "Coalición Canaria (Canarias only)", CANARIAS),
    ("upn", r"UNION DEL PUEBLO NAVARRO", r"^UPN\b",
     "UPN: Unión del Pueblo Navarro, in Navarra (Navarra Suma 2019 is NOT merged: it stays in otros)", NAVARRA),
    ("sumar", r"IZQUIERDA UNIDA|ESQUERRA UNIDA|EZKER ANITZA|PODEMOS|\bPODEM\b|SUMAR|MAS MADRID|VERDES EQUO|\bEQUO\b|"
             r"ALIANZA VERDE|ALIANCA VERDA|\bEN COMU|COMUNS|ELKARREKIN|^CON ANDALUCIA|\bIU\b", None,
     "Sumar/Podemos/IU family, by the NAME of the list (never by an acronym alone): Izquierda Unida/Esquerra Unida, "
     "Podemos/Podem, Sumar, Más Madrid, Verdes Equo, Alianza Verde, En Comú/Comuns, Elkarrekin Podemos/Ezker Anitza, "
     "Con Andalucía", None),
    ("par", r"^PARTIDO ARAGONES", r"^PAR$", "PAR: Partido Aragonés (Aragón only)", ARAGON),
    ("cha", r"CHUNTA ARAGONESISTA", r"^CHA$", "CHA: Chunta Aragonesista (Aragón only)", ARAGON),
    ("prc", r"PARTIDO REGIONALISTA DE CANTABRIA", r"^P\.?R\.?C\.?$", "PRC: Partido Regionalista de Cantabria (Cantabria only)", CANTABRIA),
    ("upl", r"UNION DEL PUEBLO LEONES", r"^U\.?P\.?L\.?$", "UPL: Unión del Pueblo Leonés (Castilla y León only)", CASTILLA_Y_LEON),
    ("existe", r"^(TERUEL|ARAGON) EXISTE|COALICION EXISTE", r"^EXISTE$", "Teruel Existe, Aragón Existe, Coalición Existe (Aragón only)", ARAGON),
    ("local", r"^CANDIDATURAS INDEPENDIENTES$|AGRUPACI|ELECTORES|INDEPENDIENT|VECIN|\bVEINS\b|PLATAFORMA|^GRUPO |ASOCIACION",
     r"^INDEPENDIENTES$",
     "local: the lists that say in their name they are a group of voters, independent, of neighbours, a platform, an "
     "association or a \"grupo\", and the lists of independent persons (\"Candidaturas independientes\")", None),
]
_COMPILED = [(k, re.compile(n) if n else None, re.compile(a) if a else None, prov) for k, n, a, _, prov in RULES]


def norm(text: str) -> str:
    """Upper case, no accents, single spaces."""
    return " ".join(plain(text).upper().split())


def classify(name: str, acronym: str, province: str | None = None) -> str:
    """The party key of a list: the first of RULES that matches its name or its acronym in the province (2 digits of the
    INE code; None = unknown, so no regional rule applies), else "otros"."""
    n, a = norm(name), norm(acronym)
    for key, rn, ra, prov in _COMPILED:
        if prov is not None and province not in prov:
            continue
        if (rn and rn.search(n)) or (ra and ra.search(a)):
            return key
    return "otros"


def strip_person(label: str, town: str = "") -> str:
    """The label without a person's name inside it: from a common given name (GIVEN_NAMES) followed by another word, unless
    that given name is part of the town's name or of a place ("SAN JUAN", "DON BENITO", "PER MANUEL" where Manuel is the
    town). "MAS VILLARRASA - EQUIPO <given name> <surname>" -> "MAS VILLARRASA". A label that would be left empty becomes
    "Candidatura local"."""
    words = label.split()
    town_words = set(norm(town).split())
    for i, w in enumerate(words[:-1]):
        n = norm(w).strip(":,.-()")
        nxt = norm(words[i + 1]).strip(":,.-()")
        if n.upper() not in GIVEN_NAMES or n in town_words or not nxt.isalpha() or len(nxt) < 3:
            continue
        if i and norm(words[i - 1]).strip(":,.-()") in PLACE_PREFIX:
            continue
        while i and norm(words[i - 1]).strip(":,.-()") in GIVEN_NAMES:  # "MARI CARMEN": the whole given name goes
            i -= 1
        cut = re.sub(r"[\s:,.\-–(]*(EQUIPO|EQUIP|CON|AMB|TALDEA|GRUPO)?[\s:,.\-–(]*$", "", " ".join(words[:i]), flags=re.I).strip()
        return cut or "Candidatura local"
    return label


PLACE_PREFIX = {"SAN", "SANT", "SANTA", "SANTO", "SAO", "DON", "DONA", "VIRGEN", "VERGE", "MARE", "NUESTRA", "SENORA"}


def short(acronym: str, town: str = "") -> str:
    acronym = strip_person(" ".join((acronym or "").split()), town)
    return acronym if len(acronym) <= ACRONYM_MAX else acronym[: ACRONYM_MAX - 1].rstrip() + "…"


def election_entry(e: dict, top: int, province: str | None = None, town: str = "") -> dict:
    """The output of one municipality in one election from its interim entry."""
    lists = [(classify(n, a, province), short(a, town), v, s) for n, a, v, s in e["lists"]]
    lists.sort(key=lambda x: (-x[2], -x[3], x[1]))
    electores, votantes = e.get("electores"), e.get("votantes")
    # votantes above electores happens in a few tiny towns of the file (census quirk): no turnout then, never above 100 %
    part = round(100 * votantes / electores, 1) if electores and votantes is not None and votantes <= electores else None
    return {
        "electores": electores, "votantes": votantes, "part": part, "validos": e.get("validos"),
        "blancos": e.get("blancos"), "nulos": e.get("nulos"),
        "concejales": sum(s for *_, s in lists) if lists else None,
        "win": lists[0][0] if lists and lists[0][2] > 0 else None,
        "lists": [list(x) for x in lists[:top]],
    }


def national_totals(interior: dict, election: str) -> dict:
    """Votes and seats by party key over every municipality of an election (for the report and the checks)."""
    votes: dict[str, int] = {}
    seats: dict[str, int] = {}
    for code, e in interior["munis"][election].items():
        for n, a, v, s in e["lists"]:
            k = classify(n, a, code[:2])
            votes[k] = votes.get(k, 0) + v
            seats[k] = seats.get(k, 0) + s
    return {"votes": votes, "seats": seats}


def build() -> None:
    interior = load_interim("interior_municipales")
    lms = interior.get("files_last_modified") or {}
    file_date = max(lms.values()) if lms else None
    when = f"{file_date[8:10]}-{file_date[5:7]}-{file_date[:4]}" if file_date else "fecha desconocida"
    no_data = interior.get("no_data") or {}
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    town_name = {r[0]: r[1] for r in simple["munis"]["rows"]}
    munis: dict[str, dict] = {}
    for eid, towns in interior["munis"].items():
        for code, e in towns.items():
            munis.setdefault(code, {})[eid] = election_entry(e, TOP[eid], code[:2], town_name.get(code, ""))
    munis = dict(sorted(munis.items()))
    doc = {
        "meta": {
            "source": "Ministerio del Interior, Resultados Electorales (datos abiertos)",
            "url": "https://datos.gob.es/es/catalogo/e00003801-resultados-electorales",
            "license": "CC BY 4.0",
            "attribution": f"Origen de los datos: Ministerio del Interior. Fichero de {when}.",
            "file_date": file_date,
            "elections": [{"id": eid, "date": d} for eid, d in interior["elections"].items()],
            "list_columns": ["party", "acronym", "votes", "seats"],
            "notes": [
                "No incluye el voto CERA (residentes en el extranjero), que se cuenta por provincia y no por municipio.",
                "\"Lista más votada\" no es necesariamente el partido del alcalde: la alcaldía se decide en el pleno y puede "
                "haber pactos.",
                "En los municipios de hasta 250 habitantes se vota con listas abiertas y los votos por lista pueden no sumar "
                "los votos válidos; el fichero de Interior no da nombres y aquí se quitan los de los candidatos "
                "independientes, que se agrupan en una sola candidatura.",
                "Las candidaturas cambian entre elecciones (coaliciones, marcas locales): la comparación entre 2019 y 2023 "
                "no es exacta al cien por cien.",
                f"Sin datos en el fichero: {len(no_data.get('2023', []))} municipios en 2023 y {len(no_data.get('2019', []))} en 2019; "
                "no se inventa nada y no tienen clave de elección.",
                "En unos pocos municipios muy pequeños el fichero da más votantes que electores: su participación (part) es "
                "null.",
                "win = la lista que más votos tuvo en el municipio, su clave de partido.",
            ],
            "party_rules": [{"key": k, "rule": d, **({"provinces": sorted(p)} if p else {})} for k, _, _, d, p in RULES] + [
                {"key": "otros", "rule": "otros: any list no rule above matches (never guessed)"}],
        },
        "parties": {k: {"label": lab, "color": col, **({"note": PARTY_NOTES[k]} if k in PARTY_NOTES else {})}
                    for k, (lab, col) in PARTIES.items()},
        "munis": munis,
    }
    size = len(json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode())
    if size > MAX_BYTES:
        raise RuntimeError(f"elecciones.json is {size / 1e6:.2f} MB, over the {MAX_BYTES / 1e6:.1f} MB limit")
    write_web("elecciones.json", doc)
    print(f"    {len(munis)} municipalities, {sum('2023' in v for v in munis.values())} with 2023 data, "
          f"{sum('2019' in v for v in munis.values())} with 2019 data, {size / 1e6:.2f} MB")


# ---------------------------------------------------------------- check (run by `python -m pipeline check`)
_PERSON_TITLE = re.compile(r"^[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+( (de|del|la|los|y)?[ ]?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)+$")
_PERSON_UPPER = re.compile(r"^([A-ZÁÉÍÓÚÑ]{2,})( (?:DE|DEL|LA|LAS|LOS|Y|I|DA|DO|DOS|VAN|VON)?[ ]?[A-ZÁÉÍÓÚÑ]{2,}){1,3}$")
# The Interior file is UPPER CASE and so are nearly all published acronyms, so a 2-4 word upper-case string is a person only
# when its first word is a common given name (a list "ADELANTE ARELLANO" or "ABUELAS POR PATONES" is not).
GIVEN_NAMES = frozenset("""
JUAN JOSE ANTONIO MANUEL FRANCISCO LUIS JAVIER MIGUEL CARLOS PEDRO ANGEL DAVID JESUS RAFAEL DANIEL ALBERTO FERNANDO ALEJANDRO
SERGIO PABLO JORGE RAMON ENRIQUE ANDRES VICENTE JOAQUIN ADRIAN VICTOR DIEGO IVAN ALVARO OSCAR RUBEN SANTIAGO MARIO EDUARDO
ROBERTO JAIME RICARDO MARCOS GREGORIO AGUSTIN FELIX ALFONSO TOMAS NICOLAS GABRIEL SALVADOR JULIAN HECTOR EMILIO IGNACIO
GUILLERMO CESAR JOSEP JORDI XAVIER JOAN PERE LLUIS ALBERT MARC ORIOL IKER IKER ANDER IMANOL UNAI XABIER AITOR INAKI INIGO
MARIA CARMEN ANA ISABEL LAURA CRISTINA MARTA PILAR DOLORES TERESA ROSA LUCIA ELENA PAULA SARA PATRICIA RAQUEL BEATRIZ SILVIA
MONICA SUSANA ALICIA ANGELES CONCEPCION MERCEDES JULIA NURIA MONTSERRAT MONTSE ROSARIO INMACULADA ENCARNACION EVA IRENE
NATALIA LORENA SONIA YOLANDA AMPARO ESTHER INES VICTORIA BEGONA ARANTXA AINHOA AMAIA MAITE MARTINA NEREA ITZIAR
MARI MAYTE MAMEN CHARO LOLA PACA CONCHA MARIJO PACO PEPE MANOLO JOSEMI JUANMA CHEMA NACHO SANTI TONI QUIQUE
""".split())


class _PersonLike:
    """`PERSON_LIKE.match(acronym)`: a Title Case "Juan Ficticio", or an UPPER CASE "JUAN FICTICIO PRUEBA" (given name first)."""

    @staticmethod
    def match(text: str):
        if _PERSON_TITLE.match(text):
            return True
        m = _PERSON_UPPER.match(text)
        return True if m and norm(text).split()[0] in GIVEN_NAMES else None


PERSON_LIKE = _PersonLike()
MIN_MUNIS_2023 = 8000  # 8,132 municipalities; the file has none for the ones that held no vote (45 in 2023)
CONCEJALES_2023 = (60_000, 70_000)  # the real total is about 67,000
# Acronyms that look like a person (Title Case words) and were checked by hand: not people.
NOT_PEOPLE = {"Tria Roda"}  # "AGRUPACIÓ D'ELECTORS TRIA RODA DE BERÀ" (a list of voters of Berà)
LEGAL_SEATS = {1, 3, 5, 7, 9, 11, 13, 17, 21, 25, 27, 29, 31, 33, 35, 37, 39, 41, 43, 45, 47, 49, 51, 53, 55, 57}


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = web_dir / "elecciones.json"
    if not path.exists():
        return [("NOTE", "elecciones.json not built")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    size = path.stat().st_size
    out.append(("PASS" if size < MAX_BYTES else "FAIL", f"elecciones.json {size / 1e6:.2f} MB (limit {MAX_BYTES / 1e6:.1f} MB)"))
    munis, parties = doc.get("munis") or {}, doc.get("parties") or {}
    n23 = {c: v["2023"] for c, v in munis.items() if "2023" in v}
    n19 = {c: v["2019"] for c, v in munis.items() if "2019" in v}
    out.append(("PASS" if len(n23) >= MIN_MUNIS_2023 else "FAIL", f"{len(n23)} municipalities with 2023 data (need {MIN_MUNIS_2023}+), "
                                                                  f"{len(n19)} with 2019 data"))
    meta = doc.get("meta") or {}
    ok = all(meta.get(k) for k in ("source", "license", "attribution", "file_date", "elections", "notes"))
    out.append(("PASS" if ok and "Ministerio del Interior" in meta.get("attribution", "") else "FAIL",
                "meta has the source, CC BY 4.0 licence, attribution to the Ministerio del Interior with the file date, elections, notes"))
    # keys of the lists must be declared parties
    bad_keys = {k for v in munis.values() for e in v.values() for k, *_ in e["lists"] if k not in parties}
    out.append(("PASS" if not bad_keys and (doc.get("parties") or {}).get("otros") else "FAIL",
                "every party key of the lists is in parties" + (f" (unknown {sorted(bad_keys)[:5]})" if bad_keys else "")))
    # turnout
    parts = [e["part"] for e in n23.values() if e["part"] is not None]
    outside = [c for c, e in n23.items() if e["part"] is not None and not 30 <= e["part"] <= 100]
    above = [c for c in outside if n23[c]["part"] > 100]
    out.append(("PASS" if not above and len(outside) <= 25 else "FAIL",
                f"2023 turnout: {len(parts)} municipalities with a value, {len(outside)} outside 30-100 %, none above 100 %"
                + (f" (e.g. {sorted(outside)[:3]})" if outside else "")))
    cut = [c for c, e in n23.items() if e["part"] is None and e["electores"] and (e["votantes"] or 0) > e["electores"]]
    out.append(("NOTE", f"{len(cut)} municipalities have more votantes than electores in the file: their turnout is null"))
    nat = [e for e in n23.values() if e["electores"] and e["votantes"] is not None]
    if nat:
        rate = 100 * sum(e["votantes"] for e in nat) / sum(e["electores"] for e in nat)
        out.append(("PASS" if 50 <= rate <= 80 else "FAIL", f"2023 national turnout {rate:.1f} % (votantes over electores of the municipalities)"))
    # seats
    total = sum(e["concejales"] or 0 for e in n23.values())
    out.append(("PASS" if CONCEJALES_2023[0] <= total <= CONCEJALES_2023[1] else "FAIL",
                f"2023 concejales {total} (plausible {CONCEJALES_2023[0]}-{CONCEJALES_2023[1]}, about 67,000)"))
    odd = [c for c, e in n23.items() if e["concejales"] not in LEGAL_SEATS]
    out.append(("NOTE", f"{len(odd)} municipalities (2023) have a council size that is not a legal one: fewer candidates than seats"
                + (f", e.g. {sorted(odd)[:3]}" if odd else "")))
    # no person-like strings
    people = sorted({a for v in munis.values() for e in v.values() for _, a, *_ in e["lists"]
                     if PERSON_LIKE.match(a) and a not in NOT_PEOPLE})
    out.append(("PASS" if not people else "FAIL", "no list acronym looks like the name of a person"
                + (f" (e.g. {people[:5]})" if people else "")))
    # no given name + surname anywhere in a label (strip_person would still cut something)
    simple_path = Path(web_dir) / "simple.json"
    towns = {r[0]: r[1] for r in json.loads(simple_path.read_text(encoding="utf-8"))["munis"]["rows"]} if simple_path.exists() else {}
    named = sorted({a for c, v in munis.items() for e in v.values() for _, a, *_ in e["lists"]
                    if strip_person(a.rstrip("…"), towns.get(c, "")) != a.rstrip("…")})
    out.append(("PASS" if not named else "FAIL", "no list label carries a given name and a surname"
                + (f" (e.g. {named[:5]})" if named else "")))
    # the lists agree with the municipal row
    off = [c for c, e in n23.items() if e["validos"] is not None and e["votantes"] is not None and e["validos"] > e["votantes"]]
    out.append(("PASS" if not off else "FAIL", "votos válidos never above votantes (2023)" + (f" (e.g. {off[:3]})" if off else "")))
    # every code is a 5-digit string that simple.json knows
    simple_path = web_dir / "simple.json"
    if simple_path.exists():
        known = {r[0] for r in json.loads(simple_path.read_text(encoding="utf-8"))["munis"]["rows"]}
        unknown = [c for c in munis if c not in known]
        out.append(("PASS" if not unknown else "FAIL", "every municipality code is in simple.json"
                    + (f" ({len(unknown)} not, e.g. {unknown[:3]})" if unknown else "")))
    return out

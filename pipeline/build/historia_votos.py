"""historia_votos.json: referendums 1976, 1978, 1986 and 2005 and every general election to the Congreso (1977-2023), by province.

Reads the interim `interior_historia_votos` (Ministerio del Interior, "Resultados Electorales"; see
pipeline/sources/interior_historia_votos.py). Nothing is downloaded. Parties are organisations; no candidate names exist in it.
The build FAILS if any rule in `rules` fails (52 provinces per event, province sums = the national totals of the workbook,
350 seats, participation within 0-100...). Format: docs/DATA_CONTRACTS.md "historia_votos.json".
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.miniyaml import load as load_yaml
from ..core.paths import DATA
from ..core.store import load_interim, write_web
from ..sources import interior_historia_votos as src

REQUIRES = ["interior_historia_votos"]
PRODUCES = ["historia_votos.json"]

MAX_BYTES = 400_000
GRUPOS_YAML = DATA / "historia" / "congreso_grupos.yaml"
# Seats per group in each election, from public results: an ORACLE for the identity map of congreso_grupos.yaml (never used to alter data;
# a mismatch fails the build and the yaml/cause must be looked at). Group ids as in the yaml.
ORACLE = {
    "1977": {"ucd": 165, "psoe": 118, "pce-iu": 20, "pp": 16},
    "1979": {"ucd": 168, "psoe": 121, "pce-iu": 23, "cd": 9},
    "1982": {"psoe": 202, "pp": 107, "ucd": 11, "pce-iu": 4},
    "1986": {"psoe": 184, "pp": 105, "cds": 19, "ciu": 18},
    "1989": {"psoe": 175, "pp": 107, "ciu": 18, "pce-iu": 17, "cds": 14},
    "1993": {"psoe": 159, "pp": 141, "pce-iu": 18, "ciu": 17},
    "1996": {"pp": 156, "psoe": 141, "pce-iu": 21, "ciu": 16},
    "2000": {"pp": 183, "psoe": 125, "ciu": 15, "pce-iu": 8},
    "2004": {"psoe": 164, "pp": 148, "ciu": 10, "erc": 8},
    "2008": {"psoe": 169, "pp": 154, "ciu": 10, "pnv": 6},
    "2011": {"pp": 186, "psoe": 110, "ciu": 16, "pce-iu": 11},
    "2015": {"pp": 123, "psoe": 90, "podemos-up": 69, "cs": 40},
    "2016": {"pp": 137, "psoe": 85, "podemos-up": 71, "cs": 32},
    "2019-04": {"psoe": 123, "pp": 66, "cs": 57, "podemos-up": 42, "vox": 24},
    "2019-11": {"psoe": 120, "pp": 89, "vox": 52, "podemos-up": 35},
    "2023": {"pp": 137, "psoe": 121, "vox": 33, "sumar": 31},
}
SEATS = 350
# Interior's own rows disagree in a few provinces: valid votes minus (votes to the lists + blank) is not 0. Measured on the pinned workbook
# (sha256 in the source); any other gap fails. (election id, province) -> valid - lists - blank.
SOURCE_GAPS = {("1993", "05"): -18, ("1993", "10"): 4, ("1993", "18"): -20, ("1993", "20"): 8, ("1993", "21"): -1033,
               ("2000", "19"): 9, ("2000", "36"): 7, ("2008", "30"): -3}
OTROS, OTROS_NAME, OTROS_PCT = "otros", "Otras candidaturas (agrupadas)", 1
OTROS_RULE = ("Por elección, las candidaturas sin ningún escaño y con menos del 1 % de los votos válidos nacionales se agrupan en 'otros' (por provincia y en total); "
              "se conservan todas las que ganaron algún escaño; blancos y nulos van aparte.")
GRUPOS_RULE = ("Cada candidatura lleva un 'grupo': la misma organización, sus federaciones regionales, sus coaliciones formales encabezadas por ella y las variantes de grafía "
               "(PSC-PSOE, PSOE-A, P.S.O.E. = PSOE). Nunca bloques ideológicos. Mapa revisado a mano en data/historia/congreso_grupos.yaml. 'grupos' de cada elección suma las candidaturas "
               "antes del pliegue en 'otros'; 'gana' = grupo con más votos de la provincia (sin 'otros').")
REF_KEYS = ["censo", "votantes", "si", "no", "blanco", "nulos"]
CONG_KEYS = ["censo", "votantes", "validos", "blancos", "nulos"]
ATTRIBUTION = "Origen de los datos: Ministerio del Interior, Resultados Electorales (datos.gob.es), CC BY 4.0."
ELABORATION = ("Elaboración propia a partir de los ficheros del Ministerio del Interior; el Ministerio no participa ni respalda este mapa. "
               "Las candidaturas independientes provinciales de 1977, que comparten las siglas INDEP, se agrupan en una; las candidaturas sin escaño y con menos del 1 % de los votos válidos de cada elección se agrupan en 'otros'.")
NOTES = [
    "Provincia = circunscripción; el código es el de provincia del INE (Ceuta 51, Melilla 52).",
    "Congreso: el fichero no trae total nacional de votos (solo de escaños); el total de cada elección es la suma de las 52 provincias. Las siglas son las que imprime Interior en cada elección y no se unen entre años; las candidaturas con las mismas siglas en distintas provincias se suman.",
    "Congreso: 'grupo' agrupa por identidad (federaciones regionales, coaliciones encabezadas por el mismo partido, variantes de grafía), no por ideología; el mapa está en data/historia/congreso_grupos.yaml y los escaños por grupo se contrastan con los resultados públicos.",
    "Referendos: el total es el publicado por Interior en la columna Totales, y coincide con la suma de provincias.",
]


def load_grupos() -> dict:
    """data/historia/congreso_grupos.yaml: {'grupos': {id: {nombre, siglas_corta}}, 'elecciones': {election id: {siglas: group id}}}."""
    return load_yaml(GRUPOS_YAML)


def _sum(provs: dict, keys: list[str]) -> dict:
    return {k: sum(p[k] for p in provs.values()) for k in keys}


def _election(c: dict, gmap: dict) -> dict:
    """One Congreso election: provinces, parties by national votes, 'otros' fold (see OTROS_RULE), total = sum of the provinces.
    `gmap` = siglas -> group id of this election. Groups are added up from ALL the lists (before the fold), so a small list of a family counts."""
    unmapped = sorted(s for s in c["partidos"] if s not in gmap)
    if unmapped:
        raise ValueError(f"congreso_grupos.yaml: siglas without a group: {unmapped[:10]}")
    gvotes, gseats, gana = {}, {}, {}
    for code, p in c["provincias"].items():
        pv = {}
        for s, v in p["votos"].items():
            pv[gmap[s]] = pv.get(gmap[s], 0) + v
            gvotes[gmap[s]] = gvotes.get(gmap[s], 0) + v
        for s, v in p["escanos"].items():
            gseats[gmap[s]] = gseats.get(gmap[s], 0) + v
        ranked = sorted(((v, g) for g, v in pv.items() if g != OTROS), key=lambda t: (-t[0], t[1]))
        gana[code] = ranked[0][1] if ranked else None
    provs = {}
    for code in sorted(c["provincias"]):
        p = c["provincias"][code]
        provs[code] = {**{k: p[k] for k in CONG_KEYS}, "votos": dict(p["votos"]), "escanos": dict(p["escanos"])}
    votes, seats = {}, {}
    for p in provs.values():
        for s, v in p["votos"].items():
            votes[s] = votes.get(s, 0) + v
        for s, v in p["escanos"].items():
            seats[s] = seats.get(s, 0) + v
    valid = sum(p["validos"] for p in provs.values())
    fold = {s for s, v in votes.items() if not seats.get(s) and v * 100 < valid * OTROS_PCT}
    for p in provs.values():
        o = sum(v for s, v in p["votos"].items() if s in fold)
        p["votos"] = {s: v for s, v in p["votos"].items() if s not in fold}
        if o:
            p["votos"][OTROS] = o
        p["votos"] = dict(sorted(p["votos"].items(), key=lambda kv: (kv[0] == OTROS, -kv[1], kv[0])))
        p["escanos"] = dict(sorted(p["escanos"].items(), key=lambda kv: (-kv[1], kv[0])))
    votes = {s: v for s, v in votes.items() if s not in fold}
    if fold:
        votes[OTROS] = sum(v for p in provs.values() for s, v in p["votos"].items() if s == OTROS)
    order = sorted((s for s in c["partidos"] if s not in fold and (votes.get(s) or seats.get(s))), key=lambda s: (-votes.get(s, 0), s))
    partidos = [{"siglas": s, "nombre": c["partidos"][s]["nombre"], "grupo": gmap[s]} for s in order]
    if fold:
        partidos.append({"siglas": OTROS, "nombre": OTROS_NAME, "grupo": OTROS})
    for code, p in provs.items():
        p["gana"] = gana[code]
    grupos = [{"id": g, "votos": gvotes[g], "escanos": gseats.get(g, 0)} for g in sorted(gvotes, key=lambda g: (g == OTROS, -gvotes[g], g)) if gvotes[g] or gseats.get(g)]
    total = {**_sum(provs, CONG_KEYS), "votos": {s: votes[s] for s in order if s in votes} | ({OTROS: votes[OTROS]} if fold else {}),
             "escanos": {s: seats[s] for s in order if s in seats}}
    return {"fecha": c["fecha"], "partidos": partidos, "grupos": grupos, "provincias": provs, "total": total}


def build_doc(interim: dict, grupos: dict | None = None) -> dict:
    grupos = grupos if grupos is not None else load_grupos()
    refs = {}
    for year in sorted(src.REFERENDUMS):
        e = interim["referendums"][year]
        refs[year] = {"fecha": e["fecha"], "consulta": e["consulta"], "pregunta": e["pregunta"],
                      "provincias": {c: {k: e["provincias"][c][k] for k in REF_KEYS} for c in sorted(e["provincias"])},
                      "total": {k: e["total"][k] for k in REF_KEYS}}
    cong = {eid: _election(interim["congreso"][eid], (grupos.get("elecciones") or {}).get(eid) or {}) for eid in src.CONGRESO_DATES}
    used = {x["id"] for e in cong.values() for x in e["grupos"]}
    undefined = sorted(used - set(grupos.get("grupos") or {}))
    if undefined:
        raise ValueError(f"congreso_grupos.yaml: groups used but not defined in `grupos`: {undefined}")
    meta_grupos = {g: {"nombre": grupos["grupos"][g]["nombre"], "siglas_corta": grupos["grupos"][g]["siglas_corta"]} for g in sorted(used)}
    fuentes = []
    for f in src.FILES:
        fuentes.append({"archivo": f, "url": src.BASE + f, "last_modified": interim["last_modified"].get(f),
                        "ficha_actualizacion_distribucion": interim["ficha_distribution"].get(f), "sha256": src.PINS[f][1]})
    return {
        "meta": {"nombre": "Voto histórico por provincia: referendos 1976, 1978, 1986 y 2005 y generales al Congreso de 1977 a 2023",
                 "origen": ATTRIBUTION, "licencia": "CC BY 4.0", "elaboracion": ELABORATION, "ficha": src.FICHA_URL,
                 "ficha_conjunto_actualizacion": interim["ficha_dataset"], "fuentes": fuentes, "otros": OTROS_RULE,
                 "provincias": dict(sorted(interim["referendums"]["1976"]["names"].items())), "grupos": meta_grupos, "grupos_regla": GRUPOS_RULE, "notas": NOTES},
        "referendums": refs,
        "congreso": cong,
    }


def _congreso_rules(eid: str, c: dict, ic: dict | None, line, codes: list[str], meta_grupos: dict) -> None:
    pct = lambda d: 100 * d["votantes"] / d["censo"] if d["censo"] else -1  # noqa: E731
    ps, t = c.get("provincias") or {}, c.get("total") or {}
    tag = f"congreso {eid}"
    line(sorted(ps) == codes, f"{tag}: the 52 provinces 01..52 are present (Ceuta and Melilla included): {len(ps)}")
    if sorted(ps) != codes:
        return
    line(bool(c.get("fecha")), f"{tag}: date present")
    line(sum(t["escanos"].values()) == SEATS and sum(sum(p["escanos"].values()) for p in ps.values()) == SEATS,
         f"{tag}: seats sum to {SEATS} ({sum(t['escanos'].values())})")
    line(all(p["votantes"] == p["validos"] + p["nulos"] for p in ps.values()) and t["votantes"] == t["validos"] + t["nulos"],
         f"{tag}: voters = valid + null in every province and in total")
    line(all(p["validos"] - sum(p["votos"].values()) - p["blancos"] == SOURCE_GAPS.get((eid, code), 0) for code, p in ps.items()),
         f"{tag}: valid votes = votes to lists + blank in every province (except the {sum(1 for k in SOURCE_GAPS if k[0] == eid)} known gaps in Interior's own rows)")
    line(all(0 <= pct(p) <= 100 for p in ps.values()) and 0 <= pct(t) <= 100, f"{tag}: participation within 0-100 ({pct(t):.2f} % national)")
    line(all(v >= 0 for p in ps.values() for k, v in p.items() if isinstance(v, int)) and all(v >= 0 for p in ps.values() for k in ("votos", "escanos") for v in p[k].values()),
         f"{tag}: no negative counts")
    line(all(sum(p["escanos"].values()) >= 1 for p in ps.values()), f"{tag}: every province elects at least one deputy")
    line(all(t.get(k) == v for k, v in _sum(ps, CONG_KEYS).items()), f"{tag}: total censo, votantes, validos, blancos and nulos equal the sum of the provinces")
    pv, pe = {}, {}
    for p in ps.values():
        for s, v in p["votos"].items():
            pv[s] = pv.get(s, 0) + v
        for s, v in p["escanos"].items():
            pe[s] = pe.get(s, 0) + v
    line(t.get("votos") == pv and t.get("escanos") == pe, f"{tag}: total votes and seats per party equal the sum of the provinces")
    siglas = [x["siglas"] for x in c.get("partidos") or []]
    line(len(siglas) == len(set(siglas)) and set(t["escanos"]) <= set(siglas) and set(t["votos"]) == set(siglas),
         f"{tag}: {len(siglas)} parties, unique siglas, every seat-winning party listed")
    named = [s for s in siglas if s != OTROS]
    votes = [t["votos"][s] for s in named if s in t["votos"]]
    line(votes == sorted(votes, reverse=True) and (OTROS not in siglas or siglas[-1] == OTROS), f"{tag}: parties are in the order of national votes ('otros' last)")
    line(all(set(p["votos"]) <= set(siglas) for p in ps.values()), f"{tag}: every provincial list belongs to a listed party")
    if OTROS in siglas:
        valid = t["validos"]
        line(not t["escanos"].get(OTROS) and 0 < t["votos"][OTROS], f"{tag}: 'otros' has votes and no seat")
        line(all(t["votos"][s] * 100 >= valid * OTROS_PCT or t["escanos"].get(s) for s in named), f"{tag}: every kept party has a seat or at least {OTROS_PCT} % of the valid votes")
    gm = c.get("grupos") or []
    mg = meta_grupos
    line(all(x.get("grupo") in mg for x in c.get("partidos") or []) and all(x["id"] in mg for x in gm), f"{tag}: every party and group has a group defined in meta.grupos")
    line(sum(x["escanos"] for x in gm) == SEATS and all(x["escanos"] == sum(t["escanos"].get(q["siglas"], 0) for q in c["partidos"] if q["grupo"] == x["id"]) for x in gm if x["id"] != OTROS),
         f"{tag}: group seats sum to {SEATS} and equal the seats of the parties of each group")
    line(sum(x["votos"] for x in gm) == sum(t["votos"].values()) and [x["votos"] for x in gm if x["id"] != OTROS] == sorted((x["votos"] for x in gm if x["id"] != OTROS), reverse=True)
         and (not gm or OTROS not in [x["id"] for x in gm[:-1]]), f"{tag}: group votes add up to the party votes, in descending order ('otros' last)")
    line(all(p.get("gana") in {x["id"] for x in gm} and p["gana"] != OTROS for p in ps.values()), f"{tag}: every province has a winning group (not 'otros')")
    if ic is not None:
        nat = {s: v["nacional_escanos"] for s, v in ic["partidos"].items() if v["nacional_escanos"]}
        line(nat == t.get("escanos"), f"{tag}: seats per party equal the national column 'Total Escaños Nacional' of the workbook")
        line(all(ic["provincias"][k]["censo"] == ic["provincias"][k]["censo_cer"] + ic["provincias"][k]["censo_cera"] for k in ic["provincias"]),
             f"{tag}: Electores = Electores CER + Electores CERA (abroad, from 1986) in every province")
        line(ic["fecha"] == c.get("fecha"), f"{tag}: date equals the workbook's")


def rules(doc: dict, interim: dict | None = None) -> list[tuple[bool, str]]:
    """Every check as (ok, message). `interim` (when given) adds the cross-checks against what the workbook printed."""
    out: list[tuple[bool, str]] = []

    def line(ok: bool, msg: str):
        out.append((bool(ok), msg))

    meta = doc.get("meta") or {}
    line(all(isinstance(meta.get(k), str) and meta[k].strip() for k in ("nombre", "origen", "licencia", "elaboracion", "otros")) and meta.get("licencia") == "CC BY 4.0"
         and "Ministerio del Interior" in meta.get("origen", ""), "meta: nombre, origen (credit to Ministerio del Interior), licencia CC BY 4.0, elaboracion and the 'otros' rule present")
    line(sorted(f.get("archivo", "") for f in meta.get("fuentes") or []) == sorted(src.FILES) and all(f.get("sha256") and f.get("url") for f in meta.get("fuentes") or []),
         "meta: fuentes lists every source file with url and sha256")
    codes = src.EXPECTED_CODES
    pct = lambda d: 100 * d["votantes"] / d["censo"] if d["censo"] else -1  # noqa: E731
    for year, e in sorted((doc.get("referendums") or {}).items()):
        ps, t = e.get("provincias") or {}, e.get("total") or {}
        line(sorted(ps) == codes, f"referendum {year}: the 52 provinces 01..52 are present (Ceuta and Melilla included): {len(ps)}")
        if sorted(ps) != codes:
            continue
        s = _sum(ps, REF_KEYS)
        line(s == t, f"referendum {year}: province sums reproduce the national totals ({s['votantes']} voters)")
        line(all(p["votantes"] == p["si"] + p["no"] + p["blanco"] + p["nulos"] for p in ps.values()) and t["votantes"] == t["si"] + t["no"] + t["blanco"] + t["nulos"],
             f"referendum {year}: voters = yes + no + blank + null in every province and in total")
        line(all(0 <= pct(p) <= 100 for p in ps.values()) and 0 <= pct(t) <= 100, f"referendum {year}: participation within 0-100 ({pct(t):.2f} % national)")
        line(all(v >= 0 for p in ps.values() for v in p.values()), f"referendum {year}: no negative counts")
        line(bool(e.get("pregunta")) and bool(e.get("fecha")), f"referendum {year}: question and date present")
    line(sorted((doc.get("referendums") or {})) == sorted(src.REFERENDUMS), "referendums: exactly 1976, 1978, 1986 and 2005")
    cong = doc.get("congreso") or {}
    line(sorted(cong) == sorted(src.CONGRESO_DATES), f"congreso: exactly the {len(src.CONGRESO_DATES)} elections {', '.join(sorted(src.CONGRESO_DATES))}")
    for eid in sorted(cong):
        _congreso_rules(eid, cong[eid], (interim or {}).get("congreso", {}).get(eid) if interim is not None else None, line, codes, meta.get("grupos") or {})
    return out


def oracle_rules(doc: dict) -> list[tuple[bool, str]]:
    """The national seats per group against ORACLE (public results). Fails with the group, the seats found and the siglas that make them."""
    out = []
    for eid, want in sorted(ORACLE.items()):
        e = (doc.get("congreso") or {}).get(eid) or {}
        got = {x["id"]: x["escanos"] for x in e.get("grupos") or []}
        for g, n in want.items():
            by = {q["siglas"]: e["total"]["escanos"][q["siglas"]] for q in e.get("partidos") or [] if q["grupo"] == g and e["total"]["escanos"].get(q["siglas"])}
            out.append((got.get(g) == n, f"congreso {eid}: group {g} has {got.get(g)} seats, public results {n} ({by})"))
    return out


def build() -> None:
    interim = load_interim("interior_historia_votos")
    doc = build_doc(interim)
    bad = [m for ok, m in rules(doc, interim) + oracle_rules(doc) if not ok]
    size = len(json.dumps(doc, separators=(",", ":")))
    if size >= MAX_BYTES:
        bad.append(f"file is {size} bytes, limit {MAX_BYTES}")
    if (priv := privacy_violations(doc)):
        bad.append(f"privacy: {priv[:3]}")
    if bad:
        raise ValueError("historia_votos: " + "; ".join(bad))
    write_web("historia_votos.json", doc)


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "historia_votos.json"
    if not path.exists():
        return [("NOTE", "historia_votos.json not built")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    out = [("PASS" if ok else "FAIL", f"historia_votos.json: {m}") for ok, m in rules(doc) + oracle_rules(doc)]
    size = path.stat().st_size
    out.append(("PASS" if size < MAX_BYTES else "FAIL", f"historia_votos.json: {size / 1e3:.1f} kB (limit {MAX_BYTES // 1000} kB)"))
    priv = privacy_violations(doc)
    out.append(("PASS" if not priv else "FAIL", "historia_votos.json: no private-looking keys or ids" + (f" ({priv[:3]})" if priv else "")))
    return out

"""informe.json: the aggregates behind the Spain report page (the front page in report mode).

Only aggregates, never a municipal row or a shape: the page loads simple.json for the map (municipalities, shapes, indicators,
nation) and this file for everything else. Everything comes from files that already exist: simple.json, historia_votos.json,
terrorismo.json, hospitales.json, nucleares.json, personajes.json, historia.json (web/data) and, for the comunidad aggregation
of the indicators, the same interims simple.py reads (nothing is downloaded).

Blocks: kpis, comunidades (19, each with population, municipalities and EVERY indicator of simple.json), congreso2023, terrorismo,
servicios, personajes (counts only), historia, meta.

A comunidad value is computed with the SAME method simple.py uses for the national value of that indicator (population-weighted
mean, ratio of sums, median, weighted by households / electores / income ...), by reusing simple.py's own functions over the
municipalities of the comunidad. `meta.methods` records the method per indicator. `meta.reproduction` records that the same
computation over ALL municipalities gives simple.json `nation[k].value`; the two indicators whose national value is not such a
computation (rent_change: INE's own index; interior_balance: 0 by definition) are listed as NOTE with the reason.

No person is named: Personajes only as counts, terrorismo only as national totals (the municipal "1-4" rule of terrorismo.json is
kept; the file's own yearly totals are published as they are there), seats per party group as historia_votos.json groups them
(never ideological blocs).

Format: see docs/DATA_CONTRACTS.md "informe.json".
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.store import WEB_DATA, atomic_write_text, load_interim
from . import simple as S

REQUIRES = ["simple.json", "historia_votos.json", "terrorismo.json", "hospitales.json", "nucleares.json", "personajes.json",
            "historia.json", "counties.json", "states.json", "gisco_lau", "ine_series", "ine", "ine_balance", "ine_migration",
            "ine_employment", "ine_dirce", "interior_municipales"]
PRODUCES = ["informe.json"]

MAX_BYTES = 150_000
SEATS = 350
CONGRESO_DATE = "2023"
URL = re.compile(r"\s*:?\s*https?://[^\s)]+")

# Method per indicator (key -> id). The ids are the contract; METHOD_TEXT explains them in Spanish for the page.
METHOD_TEXT = {
    "weighted_mean": "Media ponderada por la población de los municipios con dato.",
    "density": "Habitantes entre kilómetros cuadrados de la suma de los municipios.",
    "growth": "Suma de la población de 2026 entre la suma de la de 2021, menos 1.",
    "median": "Mediana de los municipios con dato (no se pondera por población).",
    "weighted_income": "Media ponderada por la renta total del municipio (renta por persona por población).",
    "weighted_electores": "Media ponderada por los electores (votantes entre electores del conjunto).",
    "weighted_households": "Media ponderada por los hogares (personas entre tamaño medio del hogar).",
    "ratio_unemployed_active": "Parados entre activos (ocupados más parados) de los municipios con dato, nunca una media de tasas.",
    "ratio_companies_population": "Empresas entre población de los municipios con dato, por 1.000 habitantes, nunca una media de tasas.",
    "ratio_balance_population": "Suma de los saldos 2022-2024 entre suma de las poblaciones 2022-2024, por 1.000 habitantes.",
    "not_available": "El INE solo publica el índice por provincia y para España, no por comunidad: sin dato.",
}


def method_of(key: str) -> str:
    """The aggregation method id of one indicator, mirroring simple.aggregate and the overrides of simple.build."""
    if key == "rent_change":
        return "not_available"
    return {"density": "density", "growth": "growth", "census_unemployment": "ratio_unemployed_active",
            "companies": "ratio_companies_population", "interior_balance": "ratio_balance_population"}.get(key) or (
        "median" if key in S.MEDIAN_KEYS else "weighted_income" if key in S.INCOME_WEIGHTED
        else "weighted_electores" if key in S.ELECTORES_WEIGHTED else "weighted_households" if key in S.HOUSEHOLD_WEIGHTED
        else "weighted_mean")


# Indicators whose national value in simple.json is NOT the aggregation of the municipalities (reason shown as NOTE).
NATION_EXCEPTIONS = {
    "rent_change": "el valor de España es el índice del INE (tablas 59058 y 59060), no una agregación de los municipios",
    "interior_balance": "los movimientos dentro de España se cancelan: el valor de España es 0 por definición (INE, tabla 69767)",
}


# ---------------------------------------------------------------- pure functions


def group_values(rows: list[list], ctx: dict) -> dict:
    """Value of EVERY indicator for a group of municipal rows (simple.json munis layout), with the method simple.py uses for the
    province and national values. `ctx` = {area, electores, households, pop21, eterms, dterms, bterms}."""
    out = {k: S.round_value(k, S.aggregate(rows, k, ctx["area"], ctx["electores"], ctx["households"])) for k in S.KEYS}
    codes = [r[0] for r in rows]
    out["growth"] = S.round_value("growth", S.growth_pct([(r[S.POP], ctx["pop21"].get(r[0])) for r in rows]))
    out["rent_change"] = None
    out["interior_balance"] = S.balance_rate(codes, ctx["bterms"], "interior")
    out["census_unemployment"] = S.unemployment_rate(codes, ctx["eterms"])
    out["companies"] = S.companies_rate(codes, ctx["dterms"])
    return out


def ccaa_of_provinces(provinces: list[dict]) -> dict[str, str]:
    """{province code: comunidad code} from simple.json `provinces` (never typed by hand)."""
    return {p["code"]: p["ccaa"] for p in provinces}


def group_by_ccaa(rows: list[list], prov_ccaa: dict[str, str]) -> dict[str, list[list]]:
    """Municipal rows grouped by the comunidad of their province; a province missing from the map is an error."""
    out: dict[str, list[list]] = {}
    for r in rows:
        if r[2] not in prov_ccaa:
            raise ValueError(f"province {r[2]} of {r[0]} has no comunidad")
        out.setdefault(prov_ccaa[r[2]], []).append(r)
    return out


def comunidad_entry(code: str, name: str, rows: list[list], provinces: list[str], ctx: dict) -> dict:
    return {"code": code, "name": name, "provinces": sorted(provinces), "population": sum(r[S.POP] or 0 for r in rows),
            "municipalities": len(rows), "values": group_values(rows, ctx)}


def reproduction(rows: list[list], ctx: dict, nation: dict) -> dict:
    """The comunidad aggregation over ALL municipalities against simple.json nation[k].value, per indicator:
    {key: {"computed", "nation", "status": "ok" | "note", "reason"?}}."""
    got = group_values(rows, ctx)
    out = {}
    for k in S.KEYS:
        want = nation[k]["value"]
        if k in NATION_EXCEPTIONS:
            out[k] = {"computed": got[k], "nation": want, "status": "note", "reason": NATION_EXCEPTIONS[k]}
        else:
            out[k] = {"computed": got[k], "nation": want, "status": "ok" if got[k] == want else "differs"}
    return out


def congreso_doc(votos: dict) -> dict:
    """Congreso 2023 from historia_votos.json: seats and votes per group (as the file groups them), census, turnout."""
    e = votos["congreso"][CONGRESO_DATE]
    names = votos["meta"]["grupos"]
    groups = [{"id": g["id"], "label": names[g["id"]]["siglas_corta"], "name": names[g["id"]]["nombre"], "seats": g["escanos"], "votes": g["votos"]}
              for g in e["grupos"]]
    groups.sort(key=lambda g: (-g["seats"], -g["votes"], g["id"]))
    t = e["total"]
    return {"date": e["fecha"], "total_seats": SEATS, "seats": sum(g["seats"] for g in groups), "groups": groups,
            "census": t["censo"], "voters": t["votantes"], "valid": t["validos"], "blank": t["blancos"], "null": t["nulos"],
            "participation": round(t["votantes"] / t["censo"] * 100, 1),
            "source": "Ministerio del Interior, Resultados Electorales (Congreso, generales del 23 de julio de 2023)",
            "licence": votos["meta"]["licencia"],
            "note": "Los grupos reúnen las candidaturas del mismo partido y sus federaciones; no son bloques."}


def terrorismo_doc(t: dict) -> dict:
    """National totals only: no names, no per-act detail, no municipal figure (the municipal rule of the file stays there)."""
    m = t["meta"]
    return {"total": m["total"], "in_spain": m["en_espana"], "abroad": m["extranjero"],
            "per_year": {"spain": dict(t["anual"]["espana"]), "abroad": dict(t["anual"]["extranjero"])},
            "first_year": int(min(t["anual"]["espana"] | t["anual"]["extranjero"], key=int)),
            "last_year": int(max(t["anual"]["espana"] | t["anual"]["extranjero"], key=int)),
            "source": strip_urls(m["origen"]), "document_date": m["fecha_documento"],
            "licence": "Ley 37/2007 y aviso legal del Ministerio del Interior: se cita el origen y no se desvirtúa el contenido",
            "note": "Personas fallecidas del listado de indemnizados del Ministerio del Interior, todas las autorías; la fuente no identifica la autoría."}


def hospitals_doc(h: dict) -> dict:
    """Hospitals by ownership counted from the items (checked against the file's own counts)."""
    types = {t["id"]: t["name"] for t in h["types"]}
    by = {k: {"hospitals": 0, "beds": 0} for k in types}
    for it in h["items"]:
        by[it["d"]]["hospitals"] += 1
        by[it["d"]]["beds"] += it["b"] or 0
    return {"total": len(h["items"]), "beds": sum(v["beds"] for v in by.values()),
            "by_ownership": [{"id": k, "label": types[k], "hospitals": v["hospitals"], "beds": v["beds"]} for k, v in by.items()],
            "source": h["meta"]["source"], "date": h["meta"]["date"], "licence": strip_urls(h["meta"]["license"])}


def nuclear_doc(n: dict) -> dict:
    """Nuclear sites by kind and status; the store (El Cabril) is said to be a waste store, not a plant."""
    kinds = {"central": "Central nuclear", "almacen": "Almacén de residuos radiactivos"}
    counts: dict[tuple, int] = {}
    for it in n["items"]:
        counts[(it["kind"], it["estado"])] = counts.get((it["kind"], it["estado"]), 0) + 1
    stores = [it for it in n["items"] if it["kind"] == "almacen"]
    return {"total": len(n["items"]),
            "by_kind_status": [{"kind": k, "label": kinds[k], "status": s, "count": c} for (k, s), c in sorted(counts.items())],
            "plants": sum(c for (k, _), c in counts.items() if k == "central"), "stores": len(stores),
            "operating_reactors": n["meta"]["counts"]["operating_reactors"],
            "note": "El Cabril es un almacén de residuos radiactivos, no una central" if stores else None,
            "source": strip_urls(n["meta"]["attribution"]), "date": n["meta"]["date"],
            "licence": "Fichero propio revisado a mano a partir de datos públicos (MITECO, BOE, Enresa, World Nuclear Association); coordenadas contrastadas con Wikidata (CC0)"}


def strip_urls(text: str) -> str:
    """Text without URLs (the only absolute URL allowed in the repo is the site's own)."""
    return URL.sub("", text).strip()


def strings(doc, keys: bool = True):
    """Every string of a JSON document (values, and keys when `keys`)."""
    if isinstance(doc, str):
        yield doc
    elif isinstance(doc, dict):
        for k, v in doc.items():
            if keys:
                yield str(k)
            yield from strings(v, keys)
    elif isinstance(doc, list):
        for v in doc:
            yield from strings(v, keys)


def person_names(personajes: dict) -> set[str]:
    """Every name field of personajes.json (munis, provinces, ccaa, national; the name is field 1 of each entry)."""
    names = set()
    for part in ("munis", "provinces", "ccaa"):
        for entries in personajes[part].values():
            names.update(e[1] for e in entries)
    names.update(e[1] for e in personajes["national"])
    return {n for n in names if n and n.strip()}


def name_hits(doc, names: set[str]) -> list[str]:
    """The names of `names` that equal or are contained, as whole words, in any string of the document (case-insensitive; the cheap
    substring test runs first)."""
    hay = "\n".join(s.lower() for s in strings(doc))
    return sorted(n for n in names if n.lower() in hay and re.search(rf"(?<!\w){re.escape(n.lower())}(?!\w)", hay))


# ---------------------------------------------------------------- build


def load_ctx(rows: list[list]) -> dict:
    """The auxiliary terms simple.build computes for the province and national values (same loaders, same functions)."""
    series = load_interim("ine_series")
    gis = {g["code"]: g for g in load_interim("gisco_lau")["municipalities"]}
    counties = json.loads((WEB_DATA / "counties.json").read_text(encoding="utf-8"))
    ci = {k: i for i, k in enumerate(counties["columns"])}
    area, pop21 = {}, {}
    by = {r[0]: r for r in counties["rows"]}
    for r in rows:
        c = r[0]
        cr = by[c]
        area[c] = cr[ci["land_km2"]] or gis[c]["area_km2"]
        p21 = ((series["municipalities"].get(c) or {}).get("pop") or {}).get("2021")
        g = cr[ci["growth"]]
        if not p21 and g is not None and cr[ci["population"]]:
            p21 = cr[ci["population"]] / (1 + g)
        pop21[c] = p21
    ine = load_interim("ine")
    _, electores = S.turnout_by_code(load_interim("interior_municipales"))
    dterms, _ = S.dirce_terms(load_interim("ine_dirce"), series, list(gis))
    return {"area": area, "pop21": pop21, "electores": electores,
            "households": S.households_by_code(ine, {r[0]: r[S.POP] for r in rows}),
            "eterms": S.employment_terms(load_interim("ine_employment")), "dterms": dterms,
            "bterms": S.balance_terms(load_interim("ine_balance"), load_interim("ine_migration"))}


def build_doc(simple: dict, ctx: dict, votos: dict, terror: dict, hosp: dict, nuc: dict, pers: dict, hist: dict, states: list) -> dict:
    cols = simple["munis"]["cols"]
    if cols != S.COLS:
        raise RuntimeError("simple.json columns differ from simple.COLS: rebuild simple first")
    rows = simple["munis"]["rows"]
    nation = simple["nation"]
    ind = {i["key"]: i for i in simple["indicators"]}
    prov_ccaa = ccaa_of_provinces(simple["provinces"])
    ccaa_name = {s["fips"]: s["name"] for s in states}
    groups = group_by_ccaa(rows, prov_ccaa)
    comunidades = [comunidad_entry(c, ccaa_name[c], groups[c], [p for p, cc in prov_ccaa.items() if cc == c], ctx) for c in sorted(groups)]
    repro = reproduction(rows, ctx, nation)
    bad = [k for k, v in repro.items() if v["status"] == "differs"]
    if bad:
        raise RuntimeError(f"the aggregation over all municipalities does not reproduce simple.json nation for: {bad}")

    def kpi(key: str, label: str) -> dict:
        return {"key": key, "label": label, "value": nation[key]["value"], "unit": ind[key]["unit"], "year": ind[key]["year"], "source": ind[key]["source"]}

    population = sum(r[S.POP] or 0 for r in rows)
    kpis = [
        {"key": "population", "label": "Población", "value": population, "unit": "habitantes", "year": simple["meta"]["years"]["population"], "source": S.SRC_CENSUS},
        {"key": "municipalities", "label": "Municipios", "value": len(rows), "unit": "municipios", "year": simple["meta"]["years"]["population"], "source": S.SRC_CENSUS},
        kpi("income", "Renta neta media por persona"), kpi("age_mean", "Edad media"), kpi("elderly", "Personas de 65 años o más"),
        kpi("unemployment", ind["unemployment"]["label"]),
    ]
    vot_meta = votos["meta"]
    pj = pers["meta"]
    cuts = hist["cortes"]
    years = [c["year"] for c in cuts]
    hist_meta = hist["meta"]
    return {
        "kpis": kpis,
        "comunidades": comunidades,
        "congreso2023": congreso_doc(votos),
        "terrorismo": terrorismo_doc(terror),
        "servicios": {"hospitales": hospitals_doc(hosp), "nucleares": nuclear_doc(nuc)},
        "personajes": {"people": pj["counts"]["people"], "municipalities": pj["counts"]["municipalities"],
                       "municipalities_total": len(rows), "source": pj["source"], "licence": pj["license"], "date": pj["query_date"]},
        "historia": {"cuts": len(cuts), "first_year": min(years), "last_year": max(years), "attribution": hist_meta["attribution"],
                     "licence": hist_meta["licencia"], "date": hist_meta["snapshot"]},
        "meta": {
            "dates": {"indicators": simple["meta"]["built"], "congreso2023": votos["congreso"][CONGRESO_DATE]["fecha"],
                      "congreso_file": vot_meta["fuentes"][0]["last_modified"], "terrorismo": terror["meta"]["fecha_documento"],
                      "hospitales": hosp["meta"]["date"], "nucleares": nuc["meta"]["date"], "personajes": pj["query_date"],
                      "historia": hist_meta["snapshot"]},
            "sources": {"kpis": S.SOURCES.strip(), "comunidades": "Agregados propios de los municipios de simple.json; la fuente de cada indicador está en simple.json.",
                        "congreso2023": vot_meta["origen"], "terrorismo": strip_urls(terror["meta"]["origen"]),
                        "servicios": hosp["meta"]["source"] + "; " + strip_urls(nuc["meta"]["attribution"]),
                        "personajes": pj["source"], "historia": hist_meta["attribution"]},
            "licences": {"kpis": "INE: elaboración propia con datos extraídos del sitio web del INE; el INE no participa ni respalda. Límites: Eurostat GISCO, © EuroGeographics (uso no comercial).",
                         "congreso2023": vot_meta["licencia"], "terrorismo": "Ley 37/2007 y aviso legal del Ministerio del Interior",
                         "hospitales": strip_urls(hosp["meta"]["license"]), "nucleares": "Fichero propio; coordenadas contrastadas con Wikidata (CC0)",
                         "personajes": pj["license"], "historia": hist_meta["licencia"]},
            "methods": {k: method_of(k) for k in S.KEYS},
            "method_text": METHOD_TEXT,
            "reproduction": repro,
        },
    }


def build() -> None:
    read = lambda n: json.loads((WEB_DATA / n).read_text(encoding="utf-8"))
    simple = read("simple.json")
    ctx = load_ctx(simple["munis"]["rows"])
    doc = build_doc(simple, ctx, read("historia_votos.json"), read("terrorismo.json"), read("hospitales.json"), read("nucleares.json"),
                    read("personajes.json"), read("historia.json"), read("states.json"))
    text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    if len(text.encode()) > MAX_BYTES:
        raise RuntimeError(f"informe.json is {len(text.encode()) / 1e3:.0f} kB, over the {MAX_BYTES / 1e3:.0f} kB limit")
    atomic_write_text(WEB_DATA / "informe.json", text)
    print(f"    → web/data/informe.json ({len(text.encode()) / 1e3:.1f} kB, {len(doc['comunidades'])} comunidades, {len(S.KEYS)} indicators)")


# ---------------------------------------------------------------- check


def check_doc(doc: dict, size: int, simple: dict, votos: dict, terror: dict, hosp: dict, names: set[str] | None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    ok = lambda c, m: out.append(("PASS" if c else "FAIL", m))
    nation = simple["nation"]
    rows = simple["munis"]["rows"]
    com = doc.get("comunidades") or []
    repro = (doc.get("meta") or {}).get("reproduction") or {}
    # (1) the aggregation over all municipalities reproduces the national value of every indicator
    bad = [k for k in S.KEYS if (repro.get(k) or {}).get("status") != "note" and (repro.get(k) or {}).get("computed") != nation[k]["value"]]
    ok(not bad and set(repro) == set(S.KEYS), f"informe.json: the comunidad aggregation over all municipalities reproduces simple.json nation for {len(S.KEYS) - len(NATION_EXCEPTIONS)} indicators" + (f" (differs: {bad})" if bad else ""))
    for k, v in repro.items():
        if v.get("status") == "note":
            out.append(("NOTE", f"informe.json: {k} is not reproduced from the municipalities: {v.get('reason')}"))
    notes = {k for k, v in repro.items() if v.get("status") == "note"}
    ok(notes == set(NATION_EXCEPTIONS), "informe.json: the only indicators outside the reproduction are the documented exceptions")
    ok(all(set(c["values"]) == set(S.KEYS) for c in com) and set((doc.get("meta") or {}).get("methods", {})) == set(S.KEYS), "informe.json: every comunidad has every indicator and every indicator has its method")
    # (2) population and (3) 19 comunidades, every municipality assigned
    pop = sum(r[S.POP] or 0 for r in rows)
    ok(sum(c["population"] for c in com) == pop, f"informe.json: the comunidades add up to the national population ({pop})")
    prov_ccaa = {p["code"]: p["ccaa"] for p in simple["provinces"]}
    ok(len(com) == 19 and len({c["code"] for c in com}) == 19, f"informe.json: {len(com)} comunidades (17 + Ceuta + Melilla)")
    ok(sum(c["municipalities"] for c in com) == len(rows) and all(prov_ccaa.get(r[2]) for r in rows) and sorted(p for c in com for p in c["provinces"]) == sorted(prov_ccaa),
       f"informe.json: every municipality ({len(rows)}) and every province ({len(prov_ccaa)}) belongs to one comunidad")
    kp = {k["key"]: k["value"] for k in doc.get("kpis") or []}
    ok(kp.get("population") == pop and kp.get("municipalities") == len(rows), "informe.json: kpis population and municipalities match simple.json")
    # (4) Congreso seats
    cg = doc.get("congreso2023") or {}
    vg = {g["id"]: g for g in votos["congreso"][CONGRESO_DATE]["grupos"]}
    ok(cg.get("seats") == SEATS == sum(g["seats"] for g in cg.get("groups", [])) and all(vg[g["id"]]["escanos"] == g["seats"] and vg[g["id"]]["votos"] == g["votes"] for g in cg["groups"]),
       f"informe.json: Congreso 2023 seats add up to {SEATS} and match historia_votos.json per group")
    # (5) terrorismo
    tr = doc.get("terrorismo") or {}
    tm = terror["meta"]
    ok((tr.get("total"), tr.get("in_spain"), tr.get("abroad")) == (tm["total"], tm["en_espana"], tm["extranjero"])
       and sum(tr["per_year"]["spain"].values()) == tm["en_espana"] and sum(tr["per_year"]["abroad"].values()) == tm["extranjero"]
       and tr["per_year"]["spain"] == terror["anual"]["espana"] and tr["per_year"]["abroad"] == terror["anual"]["extranjero"],
       f"informe.json: terrorismo totals ({tm['total']}) and yearly counts equal terrorismo.json")
    hs = (doc.get("servicios") or {}).get("hospitales") or {}
    hc = hosp["meta"]["counts"]["by_dependency"]
    ok(hs.get("total") == hosp["meta"]["counts"]["hospitals"] and all(b["hospitals"] == hc[b["id"]]["hospitals"] and b["beds"] == hc[b["id"]]["beds"] for b in hs.get("by_ownership", [])),
       "informe.json: hospitals by ownership equal hospitales.json counts")
    nu = (doc.get("servicios") or {}).get("nucleares") or {}
    ok(nu.get("stores") == 1 and "almacén" in (nu.get("note") or "") and "no una central" in (nu.get("note") or ""), "informe.json: El Cabril is described as a waste store, not a plant")
    # (6) no person name
    if names is None:
        out.append(("WARN", "informe.json: personajes.json is missing, cannot check person names"))
    else:
        hits = name_hits(doc, names)
        ok(not hits, f"informe.json: no string equals or contains a person name of personajes.json ({len(names)} names)" + (f" (found: {hits[:3]})" if hits else ""))
    text = json.dumps(doc, ensure_ascii=False)
    ok(not re.search(r"https?://", text) and "\u2014" not in text, "informe.json: no URL and no em dash")
    ok(not [s for s in strings(doc) if re.search(r"bloque|izquierda|derecha", s, re.I) and s != doc["congreso2023"]["note"]], "informe.json: no ideological bloc")
    # (7) size
    ok(size < MAX_BYTES, f"informe.json: {size / 1e3:.1f} kB (limit {MAX_BYTES // 1000} kB)")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    d = Path(web_dir)
    path = d / "informe.json"
    if not path.exists():
        return [("NOTE", "informe.json not built")]
    try:
        load = lambda n: json.loads((d / n).read_text(encoding="utf-8"))
        doc, simple, votos, terror, hosp = load("informe.json"), load("simple.json"), load("historia_votos.json"), load("terrorismo.json"), load("hospitales.json")
    except (OSError, ValueError) as e:
        return [("FAIL", f"informe.json or one of its inputs is missing or invalid: {e}")]
    try:
        names = person_names(load("personajes.json"))
    except (OSError, ValueError, KeyError):
        names = None
    return check_doc(doc, path.stat().st_size, simple, votos, terror, hosp, names)

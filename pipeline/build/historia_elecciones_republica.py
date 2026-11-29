"""historia_elecciones_republica.json: the general elections of 1933 and 1936 by PRESENT-DAY municipality (Electoral Atlas of the Spanish Second Republic).

Data of Rodon, Vall-Prat and Martin Alvarez (2026), doi 10.34810/DATA3274 v2.1, CC BY-NC-SA 4.0: the SECOND non-commercial exception of the
repository (the first is GISCO). The file lives in web/data/ with the other data files but keeps its own licence (stated in the README "Licencia" section and in its meta), and nothing
derived from the Atlas goes in any other file of web/data (`check` fails if it does).

Reads the interim of pipeline/sources/atlas_republica.py (counts per bloc and municipality of the 1930s), the crosswalk of
pipeline/sources/mapspainhist_censos.py (historical code -> present-day code; not reimplemented) and the present-day codes of `gisco_lau`.
Measure: the Atlas's `pct_votes_sumbased`, recomputed from the counts: 100 x votes of the bloc / total votes (blank and null included).
A present-day municipality made of several municipalities of the 1930s adds the COUNTS and then divides; percentages are never averaged.
Format and rules: docs/DATA_CONTRACTS.md "historia_elecciones_republica.json". Build: uv run python -m pipeline build historia_elecciones_republica
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources.atlas_republica import BLOCS, CITATION, DOI, FILE_MD5, FILE_NAME, LICENSE_NAME, LICENSE_URL, RECORD_URL, VERSION, YEARS
from ..sources.mapspainhist_censos import DOI as MSH_DOI, VERSION as MSH_VERSION

SOURCE_ID = "atlas_elecciones_republica"
REQUIRES = [SOURCE_ID, "mapspainhist_censos", "gisco_lau"]
OUT_NAME = "historia_elecciones_republica.json"
PRODUCES = [OUT_NAME]

MAX_BYTES = 1_500_000
MIN_TOWN_HALLS = 8000
UNASSIGNED_LIMIT = 0.01  # a municipality with more than this share of its votes in no bloc is `incompleto`
ROUND_TOLERANCE = 6  # per mille: each of at most 12 integers is off by 0.5 at most
DATES = {"1933": "1933-11-19", "1936": "1936-02-16"}
ESTADOS = {"0": "sin dato", "1": "dato completo", "2": "incompleto"}
COLUMNAS = ["estado", "componentes", "con_dato", "votos", "electores", "votantes", "primera", "sin_asignar", "(después, una cifra por bloque de `categorias`, en % x 10)"]

# Atlas key -> (neutral Spanish label that translates it literally, description of the codebook (Table 4), translated)
LABELS = {
    "center_right_republican_platforms": ("Candidaturas republicanas de centroderecha",
        "Candidaturas de partidos republicanos de centro y de centroderecha que se presentan solos, y alianzas de republicanos de centroizquierda y de centroderecha."),
    "communist_and_other_lw_platforms": ("Candidaturas comunistas y otras de izquierda obrera",
        "Candidaturas del Partido Comunista (PCE) y de otros pequeños partidos obreros de izquierda."),
    "left_wing_republican_platforms": ("Candidaturas republicanas de izquierda",
        "Candidaturas de partidos o candidatos republicanos de izquierda, sin socialistas ni republicanos de centroderecha."),
    "other": ("Otras candidaturas",
        "Otras candidaturas pequeñas y candidatos independientes que no entran en las demás etiquetas (incluye a los candidatos con menos de 500 votos en la circunscripción)."),
    "right_wing_regionalist_platforms": ("Candidaturas regionalistas de derecha",
        "Candidaturas de partidos regionalistas o nacionalistas periféricos de derecha en Cataluña, País Vasco y Navarra."),
    "right_wing_platforms": ("Candidaturas de derecha",
        "Etiqueta general de las distintas coaliciones y candidaturas independientes de derecha."),
    "socialist_platforms": ("Candidaturas socialistas",
        "Candidaturas en las que el Partido Socialista (PSOE) se presenta con independencia de otros partidos republicanos."),
    "blank_and_null": ("Votos en blanco y nulos", "Papeletas en blanco y votos nulos."),
    "left_wing_republican_socialist_coalition": ("Coalición de republicanos de izquierda y socialistas",
        "Alianza de republicanos de izquierda y el Partido Socialista (PSOE)."),
    "left_wing_regionalist_platforms": ("Candidaturas regionalistas de izquierda",
        "Candidaturas de partidos regionalistas o nacionalistas periféricos de izquierda en Cataluña, País Vasco y Galicia."),
    "basque_nat_coal": ("Candidaturas de la coalición nacionalista vasca", "Candidaturas encabezadas por el Partido Nacionalista Vasco (PNV)."),
    "left_coalition": ("Coalición de izquierda", "Coalición de partidos de izquierda («Frente Popular»)."),
    "right_coalition": ("Coalición de derecha", "Coalición de partidos de derecha."),
    "centrist_platforms": ("Candidaturas de centro",
        "Candidaturas republicanas de centroizquierda y de centroderecha que se presentan al margen de las dos grandes coaliciones."),
    "republican_socialist_coalition": ("Coalición republicano-socialista",
        "Sin descripción en el libro de códigos del Atlas (el bloque tiene votos en 1933 pero no figura en su tabla 4)."),
}

MEASURE = (
    "Porcentaje de los votos emitidos: 100 x votos de los candidatos del bloque / votos totales del municipio (votos a candidatos más blancos y "
    "nulos), que es la medida `pct_votes_sumbased` del Atlas, recalculada a partir de las cifras. Son votos, no votantes: cada elector podía votar a "
    "varios candidatos (hasta `majority_seats`, cerca del 80 % de los escaños de la circunscripción), así que un bloque con más candidatos suma más "
    "votos por construcción. Se publica esta medida y no `pct_votes_meanbased` (votos medios por candidato / votantes) porque el Atlas avisa de que "
    "con bloques queda muy sesgada y puede pasar de 100, y porque necesita el número de votantes, que falta en casi la mitad de los municipios; "
    "tampoco `pct_votes_original` ni `pct_votes_combined`, que mezclan porcentajes de otras fuentes con fórmula desconocida."
)
CAMBIOS = [
    "Los municipios de los años treinta se asignan al municipio actual con el cruce de mapSpainHist (códigos históricos a códigos INE actuales).",
    "Cuando varios municipios de entonces forman uno de hoy se suman las cifras (votos por bloque, votos totales, electores y votantes) y los porcentajes se recalculan con esa suma; nunca se promedian porcentajes.",
    "Solo la primera vuelta (`elect_round` = 1), que es la única que trae el fichero.",
    "Los porcentajes se recalculan desde las cifras con la definición del Atlas (votos del bloque / votos totales) y se redondean a una cifra decimal (se guardan como enteros, % x 10).",
    "Solo se publican las cifras de cada bloque y el municipio actual: no se publican los nombres de municipio del Atlas, la fuente de cada fila ni los porcentajes originales.",
    "Si los municipios de entonces que forman uno de hoy votaron en circunscripciones distintas, se suman igualmente y el municipio queda en `meta.varias_circunscripciones`.",
    "Los votos que el Atlas no asigna a ningún bloque (sobre todo en Huesca y Teruel) se publican aparte como `sin_asignar`.",
    "El estado de cada municipio (dato completo, incompleto, sin dato) es de este proyecto.",
    "La primera lista de cada municipio se recalcula desde las cifras publicadas; no es el `first_platform` del Atlas.",
]
NOTAS = [
    "Los bloques son los `platform_summ` del Atlas: agrupaciones de candidaturas de cada circunscripción con un perfil ideológico parecido. Cambian de una elección a otra "
    "(11 con votos en 1933, 6 en 1936) y, dentro de una elección, su composición cambia según la circunscripción. Un mismo nombre no garantiza las mismas alianzas en 1933 y 1936.",
    "Las etiquetas traducen literalmente las claves del Atlas. No se agrupan en izquierda, centro y derecha ni se relacionan con partidos de hoy.",
    "dato completo = todos los municipios de entonces que forman el actual tienen recuento, ninguno tiene secciones sin datos y los votos sin bloque son el 1 % o menos. "
    "incompleto = falta al menos uno de los municipios de entonces (el Atlas retira los que no tienen ningún dato), o hay secciones sin datos (`completeness_pct` del Atlas, que mide el % de secciones CON datos), "
    "o los votos sin bloque superan el 1 %. sin dato = ningún recuento utilizable.",
    "Las filas del Atlas que vienen de tablas agregadas de otras fuentes (`platform_data`) no traen número de secciones: no se marcan como incompletas por ello y se cuentan en `agregado` de la cobertura.",
    "Un municipio actual que reúne municipios de entonces que votaron en circunscripciones distintas (por ejemplo Madrid: la capital y pueblos que votaban en la circunscripción de la provincia) "
    "suma votos de papeletas con distinto número de votos por elector y con otros bloques; la suma es la que pide la regla de fusión, pero pesa más a los votantes de la capital. "
    "Esos municipios actuales se listan en `varias_circunscripciones`.",
    "Cuatro códigos del Atlas (Teruel 44138 a 44141) llevan el nombre que mapSpainHist pone en 1930 al código siguiente (en rotación): no se asignan y salen en `unmatched` con su motivo. "
    "Es la única diferencia de identidad que no se explica por un cambio de nombre o una fusión entre los 9.193 códigos comparados por nombre; si hubiera otras con nombres parecidos no se habrían visto.",
    "Las cifras `electores`, `votantes` y `votos` son las del Atlas y no se corrigen: hay anomalías de origen (algún municipio con más votantes que electores, electores muy por encima de la población de 1930, o más votos de los que caben en votantes por escaños; los electores de la provincia de Madrid son bajos). Los porcentajes son razones internas y no les afectan; no las uses como participación sin contrastarlas.",
    "Un municipio actual puede salir incompleto sin que falte nada en el Atlas: si un municipio de 1930 fue absorbido antes de la elección no tiene fila y su absorbente queda marcado.",
    "Un municipio que no existía en 1930 sale sin dato; `parte_de` dice, solo con el código, el municipio actual cuyo recuento lo incluía.",
    "La cobertura de cada provincia y elección está en `cobertura`. Faltan por completo Málaga, Las Palmas y Pontevedra en 1933; en 1936 Pontevedra (8 filas) y Las Palmas (20) tienen muy pocas, "
    "y Cuenca tiene 33 filas frente a 290 en 1933. La página de contexto del Atlas cuenta que las elecciones de Cuenca y Granada de febrero de 1936 se anularon y se repitieron en mayo; "
    "el Atlas no dice qué hizo con esas filas. Lo que falta sale como sin dato, nunca como 0.",
    "Los municipios de Albacete (ambas elecciones) y unos pocos más solo traen en el Atlas un porcentaje impreso en otra fuente, sin cifras: salen sin dato (`filas.solo_porcentaje`).",
]
# Atlas codes that are NOT assigned: the municipality that the Atlas names with the code is another one than the 1930 municipality that mapSpainHist
# names with the same code, so matching by code would put the votes in the wrong municipality. Found by comparing the Atlas names with the 1930 names
# of mapSpainHist (9,193 codes; about 80 differ only by a renaming or a merger and are kept): in Teruel the codes 44138 to 44141 are shifted by one place
# (each Atlas code carries the name of the next code of mapSpainHist, and 44139 and 44140 are not present-day codes). They stay out as unmatched, listed in meta,
# and their present-day municipalities are sin dato (or incompleto when others of their components have data). Names are not kept in the interim, so the list is part of the code.
CODE_CONFLICTS = {c: "el municipio que el Atlas pone en este código no es el que mapSpainHist pone en el mismo código en 1930" for c in ("44138", "44139", "44140", "44141")}
ATTRIBUTION_MSH = (
    "Cruce de códigos: Vall Prat, P. (2026), Historical municipal boundaries of Spain, 1900-2001, Zenodo, "
    f"doi {MSH_DOI} ({MSH_VERSION}), CC BY 4.0, a partir de las líneas límite municipales del IGN (SIANE) y de los censos del INE; municipios actuales: Eurostat GISCO (LAU 2024)."
)


def target_of(code: str, known: set[str], to: dict) -> str | None:
    """Present-day code of a historical code: itself if it is one, else the crosswalk of mapSpainHist, else None."""
    if code in known:
        return code
    t = (to.get(code) or {}).get("to")
    if t is not None and t not in known:
        raise ValueError(f"historia_elecciones_republica: {code} maps to {t}, which is not a present-day code")
    return t


def usable(row: dict) -> bool:
    return bool(row["total"])  # None (NA) and 0 are no count


def permille(part: int, total: int) -> int:
    return (2000 * part + total) // (2 * total)  # nearest integer of 1000 x part / total


def categories_of(rows: list[dict]) -> list[str]:
    """The blocs that have a figure in some usable row, in the order of the Atlas."""
    have = {b for r in rows if usable(r) for b in r["votes"]}
    return [b for b in BLOCS if b in have]


def one_election(rows: list[dict], known: set[str], to: dict, p30_targets: dict[str, set[str]], parents: dict) -> dict:
    cats = categories_of(rows)
    sums_cols = {b: i for i, b in enumerate(cats)}
    by_target: dict[str, list[dict]] = {}
    unmatched = []
    for r in rows:
        t = None if r["cod"] in CODE_CONFLICTS else target_of(r["cod"], known, to)
        if t is None:
            unmatched.append(r)
        else:
            by_target.setdefault(t, []).append(r)
    matched = sum(len(v) for v in by_target.values())
    n_use = sum(1 for v in by_target.values() for r in v if usable(r))
    solo_pct = sum(1 for v in by_target.values() for r in v if not usable(r) and r["pct"])
    no_count = sum(1 for v in by_target.values() for r in v if not usable(r) and not r["pct"])
    filas = {"atlas": len(rows), "emparejadas": matched, "sin_emparejar": len(unmatched), "con_recuento": n_use,
             "sin_recuento": solo_pct + no_count, "solo_porcentaje": solo_pct, "sin_ningun_dato": no_count}
    if filas["atlas"] != matched + len(unmatched) or matched != n_use + solo_pct + no_count:
        raise ValueError(f"historia_elecciones_republica: row accounting fails: {filas}")
    out: dict[str, list] = {}
    votes_in = sum(r["total"] for v in by_target.values() for r in v if usable(r))
    votes_out = 0
    agregado: dict[str, int] = {}
    mixed: list[str] = []
    unassigned_max = 0.0
    for code in sorted(known):
        rs = by_target.get(code, [])
        use = [r for r in rs if usable(r)]
        comps = set(p30_targets.get(code, ())) | {r["cod"] for r in rs}
        if not use:
            out[code] = [0]
            continue
        total = sum(r["total"] for r in use)
        sums: list[int | None] = [None] * len(cats)
        for r in use:
            for b, v in r["votes"].items():
                i = sums_cols[b]
                sums[i] = (sums[i] or 0) + v
        assigned = sum(s or 0 for s in sums)
        if assigned > total:
            raise ValueError(f"historia_elecciones_republica: {code}: votes of the blocs {assigned} above the total {total}")
        unassigned = total - assigned
        unassigned_max = max(unassigned_max, unassigned / total)
        elect = sum(r["elect"] for r in use) if all(r["elect"] for r in use) else None
        votant = sum(r["votant"] for r in use) if all(r["votant"] for r in use) else None
        has_aggregate = any(r["comp"] is None for r in use)
        incomplete = (len(use) < len(comps) or any(r["comp"] is not None and r["comp"] < 100 for r in use)
                      or unassigned > UNASSIGNED_LIMIT * total)
        shares = [None if s is None else permille(s, total) for s in sums]
        sin_asignar = permille(unassigned, total)
        lead = [(s if s is not None and cats[i] != "blank_and_null" else -1, i) for i, s in enumerate(shares)]
        lead.sort(reverse=True)
        top, second = lead[0], lead[1] if len(lead) > 1 else (-1, -1)
        primera = None if top[0] < 0 or top[0] == second[0] or sin_asignar >= top[0] else top[1]
        if len({(r["circ"], r["seats"]) for r in use}) > 1:
            mixed.append(code)
        out[code] = [2 if incomplete else 1, len(comps), len(use), total, elect, votant, primera, sin_asignar] + shares
        votes_out += total
        if has_aggregate:
            agregado[code] = 1
    if votes_in != votes_out:
        raise ValueError(f"historia_elecciones_republica: votes of the usable rows {votes_in} != votes of the municipalities {votes_out}")
    parte_de = {}
    for code, row in out.items():
        if row[0] == 0 and code not in by_target and not p30_targets.get(code):
            p = (parents.get(code) or {}).get("1930")
            if p and p in out and out[p][0] in (1, 2):
                parte_de[code] = p
    return {"cats": cats, "rows": out, "parte_de": parte_de, "filas": filas, "unmatched": unmatched, "agregado": set(agregado), "by_target": by_target, "mixed": mixed,
            "unassigned_max": round(unassigned_max, 4)}


def build_doc(atlas: dict, mh: dict, current: list[str]) -> dict:
    known = set(current)
    to = mh["to"]
    p30_targets: dict[str, set[str]] = {}
    for code in mh["pop"]["1930"]:
        t = target_of(code, known, to)
        if t is not None:
            p30_targets.setdefault(t, set()).add(code)
    names = atlas["provinces"]
    elecciones, cobertura, filas, unmatched, mixtos = {}, {}, {}, {}, {}
    for y in YEARS:
        ys = str(y)
        res = one_election(atlas["rows"][ys], known, to, p30_targets, mh["parents"])
        rows = res["rows"]
        elecciones[ys] = {"fecha": DATES[ys], "categorias": res["cats"], "municipios": rows, "parte_de": res["parte_de"]}
        filas[ys] = {**res["filas"], "descartadas_segunda_vuelta": atlas["dropped"][ys]}
        mixtos[ys] = {"n": len(res["mixed"]), "codigos": res["mixed"]}
        unmatched[ys] = {"n": len(res["unmatched"]),
                         "codigos": [{"cod": r["cod"], "provincia": names.get(r["prov"], r["prov"]),
                                      "motivo": CODE_CONFLICTS.get(r["cod"], "sin código actual en el cruce de mapSpainHist")} for r in res["unmatched"]]}
        prov: dict[str, dict] = {}
        for code, row in rows.items():
            p = prov.setdefault(code[:2], {"provincia": names.get(code[:2], code[:2]), "municipios": 0, "completo": 0, "incompleto": 0, "sin_dato": 0,
                                           "agregado": 0, "filas_atlas": 0, "emparejadas": 0})
            p["municipios"] += 1
            p[("sin_dato", "completo", "incompleto")[row[0]]] += 1
            p["agregado"] += code in res["agregado"]
        for r in atlas["rows"][ys]:
            prov.setdefault(r["prov"], {"provincia": names.get(r["prov"], r["prov"]), "municipios": 0, "completo": 0, "incompleto": 0, "sin_dato": 0,
                                        "agregado": 0, "filas_atlas": 0, "emparejadas": 0})["filas_atlas"] += 1
        for rs in res["by_target"].values():
            for r in rs:
                prov[r["prov"]]["emparejadas"] += 1
        cobertura[ys] = dict(sorted(prov.items()))
        cobertura[ys]["_total"] = {k: sum(v[k] for v in prov.values()) for k in ("municipios", "completo", "incompleto", "sin_dato", "agregado", "filas_atlas", "emparejadas")}
    return {
        "meta": {
            "titulo": "Elecciones generales de 1933 y 1936 por municipio actual (Atlas Electoral de la Segunda República)",
            "licencia": LICENSE_NAME,
            "licencia_url": LICENSE_URL,
            "aviso": "Este fichero deriva del Atlas Electoral de la Segunda República y NO está bajo la licencia MIT del repositorio: es CC BY-NC-SA 4.0 (solo uso no comercial, compartir igual). Autores: Rodon, Vall-Prat y Martín Álvarez (doi 10.34810/DATA3274); la cita y los cambios hechos están en este mismo meta.",
            "cita": CITATION,
            "doi": DOI,
            "version": VERSION,
            "md5": {FILE_NAME: FILE_MD5},
            "url": RECORD_URL,
            "medida": MEASURE,
            "cambios": CAMBIOS,
            "categorias": {b: {"clave": b, "etiqueta": LABELS[b][0], "descripcion": LABELS[b][1]} for b in BLOCS},
            "columnas": COLUMNAS,
            "estados": ESTADOS,
            "cobertura": cobertura,
            "filas": filas,
            "unmatched": unmatched,
            "varias_circunscripciones": mixtos,
            "atribucion_mapspainhist": ATTRIBUTION_MSH,
            "notas": NOTAS,
            "municipios": len(current),
        },
        "elecciones": elecciones,
    }


def build() -> None:
    atlas = load_interim(SOURCE_ID)
    mh = load_interim("mapspainhist_censos")
    current = sorted(m["code"] for m in load_interim("gisco_lau")["municipalities"])
    doc = build_doc(atlas, mh, current)
    bad = privacy_violations(without_title(doc))
    if bad:
        raise AssertionError(f"{OUT_NAME}: possible personal data, not written: {bad[:5]}")
    write_web(OUT_NAME, doc)
    for y, c in doc["meta"]["cobertura"].items():
        t = c["_total"]
        print(f"    {y}: {t['completo']} completo, {t['incompleto']} incompleto, {t['sin_dato']} sin dato; rows {doc['meta']['filas'][y]['atlas']}, "
              f"unmatched {doc['meta']['unmatched'][y]['n']}")


# ---------------------------------------------------------------- check


def leak_files(web_dir: Path) -> list[str]:
    """Files of web/data other than this one that hold the Atlas-derived data: a bloc key, or the source id or DOI (only the bibliography sources.json may name those)."""
    web_dir = Path(web_dir)
    keys = [b.encode() for b in BLOCS if b != "other"]
    out = []
    for p in sorted(web_dir.rglob("*")):
        rel = p.relative_to(web_dir).as_posix()
        if not p.is_file() or rel == OUT_NAME:
            continue
        data = p.read_bytes()
        hit = [k.decode() for k in keys if k in data]
        if b"10.34810" in data and rel != "sources.json":  # the catalog is the bibliography: it names the source, its DOI and its licence
            hit.append("doi")
        if SOURCE_ID.encode() in data and rel != "sources.json":
            hit.append("source id")
        if hit:
            out.append(f"{rel}: {hit[:3]}")
    return out


def check(web_dir, today=None) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / OUT_NAME
    name = "historia_elecciones_republica.json"
    if not path.exists():
        return [("NOTE", f"{name} no construido (opcional)")]
    out: list[tuple[str, str]] = []
    size = path.stat().st_size
    d = json.loads(path.read_text(encoding="utf-8"))
    m = d.get("meta") or {}
    missing = [k for k in ("titulo", "licencia", "licencia_url", "cita", "doi", "version", "md5", "cambios", "medida", "categorias", "cobertura", "filas", "unmatched",
                           "varias_circunscripciones", "atribucion_mapspainhist") if not m.get(k)]
    out.append(("FAIL", f"{name}: meta without {missing}") if missing else ("PASS", f"{name}: meta has title, licence, citation, DOI, version, md5, changes, measure, categories, coverage"))
    ok_lic = m.get("licencia") == "CC BY-NC-SA 4.0" and "by-nc-sa/4.0" in (m.get("licencia_url") or "") and m.get("doi") == DOI and "Rodon" in (m.get("cita") or "")
    out.append(("PASS", f"{name}: licence CC BY-NC-SA 4.0 with its legalcode URL, DOI and the citation of the authors") if ok_lic
               else ("FAIL", f"{name}: the licence must be CC BY-NC-SA 4.0 with legalcode URL, the DOI {DOI} and the citation of the authors"))
    out.append(("PASS" if size < MAX_BYTES else "FAIL", f"{name}: {size / 1e6:.2f} MB (limit {MAX_BYTES / 1e6:.1f} MB)"))
    aviso = m.get("aviso") or ""
    out.append(("PASS", f"{name}: meta.aviso says it is not under the MIT licence") if "MIT" in aviso and "CC BY-NC-SA 4.0" in aviso
               else ("FAIL", f"{name}: meta.aviso must say that the file is CC BY-NC-SA 4.0 and not MIT"))
    readme = web_dir.parent.parent / "README.md"
    rt = readme.read_text(encoding="utf-8") if readme.exists() else ""
    sec = rt.split("## Licencia", 1)[1].split("\n## ", 1)[0] if "## Licencia" in rt else ""
    out.append(("PASS", "README 'Licencia' section names the file and CC BY-NC-SA 4.0") if name in sec and "CC BY-NC-SA 4.0" in sec
               else ("FAIL", f"README 'Licencia' section must name {name} and CC BY-NC-SA 4.0"))
    leaks = leak_files(web_dir)
    out.append(("FAIL", f"Atlas-derived data outside the file: {leaks[:4]}") if leaks else ("PASS", "no other file of web/data than this one holds the Atlas source id, DOI or bloc keys (only sources.json names the source)"))
    srcs = web_dir / "sources.json"
    entry = None
    if srcs.exists():
        entry = next((s for s in json.loads(srcs.read_text(encoding="utf-8")) if s.get("id") == SOURCE_ID), None)
    out.append(("PASS", "sources.json lists the Atlas with its CC BY-NC-SA 4.0 licence") if entry and "CC BY-NC-SA 4.0" in entry.get("license", "")
               else ("FAIL", f"sources.json has no {SOURCE_ID} entry with CC BY-NC-SA 4.0 (run build catalog)"))
    bad = privacy_violations(without_title(d))
    names_keys = [k for k in _all_keys(d) if k.lower() in ("nombre", "name", "alcalde", "candidato", "diputado", "mun")]
    out.append(("FAIL", f"{name}: personal data {bad[:3]} {names_keys[:3]}") if bad or names_keys else ("PASS", f"{name}: no name fields, privacy structure clean"))
    towns = m.get("municipios") or 0
    out.append(("PASS" if towns >= MIN_TOWN_HALLS else "FAIL", f"{name}: {towns} municipalities (at least {MIN_TOWN_HALLS})"))
    counties = web_dir / "counties.json"
    known = {r[0] for r in json.loads(counties.read_text(encoding="utf-8")).get("rows", [])} if counties.exists() else None
    for ys, e in (d.get("elecciones") or {}).items():
        cats = e.get("categorias") or []
        rows = e.get("municipios") or {}
        k = len(cats)
        tag = f"{name}: {ys}"
        bad_code = [c for c in rows if not (len(c) == 5 and c.isdigit()) or (known is not None and c not in known)]
        out.append(("FAIL", f"{tag}: codes that are not known INE codes {bad_code[:3]}") if bad_code or len(rows) != towns else ("PASS", f"{tag}: {len(rows)} known INE codes"))
        bad_shape, bad_sum, bad_lead = [], [], []
        n = [0, 0, 0]
        for c, r in rows.items():
            if not isinstance(r, list) or not r or r[0] not in (0, 1, 2) or (r[0] == 0 and len(r) != 1) or (r[0] != 0 and len(r) != 8 + k):
                bad_shape.append(c)
                continue
            n[r[0]] += 1
            if r[0] == 0:
                continue
            _, comp, con, votos, elec, vot, prim, sin = r[:8]
            sh = r[8:]
            if not (isinstance(votos, int) and votos > 0 and isinstance(comp, int) and 1 <= con <= comp and isinstance(sin, int) and sin >= 0
                    and all(s is None or (isinstance(s, int) and 0 <= s <= 1000) for s in sh) and (elec is None or elec > 0) and (vot is None or vot > 0)):
                bad_shape.append(c)
                continue
            total = sum(s or 0 for s in sh) + sin
            if r[0] == 1 and (abs(total - 1000) > ROUND_TOLERANCE or sin > 10 or con != comp):
                bad_sum.append((c, total))
            if r[0] == 2 and total > 1000 + ROUND_TOLERANCE:
                bad_sum.append((c, total))
            if prim is not None and not (isinstance(prim, int) and 0 <= prim < k and cats[prim] != "blank_and_null" and sh[prim] is not None):
                bad_lead.append(c)
        out.append(("FAIL", f"{tag}: rows with a bad shape {bad_shape[:3]}") if bad_shape else ("PASS", f"{tag}: every row is [0] or {8 + k} cells with whole numbers"))
        out.append(("FAIL", f"{tag}: shares + unassigned do not add to 100 % (dato completo: 100 +- 0.6; incompleto: at most 100.6) {bad_sum[:3]}") if bad_sum
                   else ("PASS", f"{tag}: shares + unassigned add to 100 % within rounding for {n[1]} completo and at most 100 % for {n[2]} incompleto"))
        out.append(("FAIL", f"{tag}: bad leading bloc {bad_lead[:3]}") if bad_lead else ("PASS", f"{tag}: leading blocs are valid indexes"))
        cov = (m.get("cobertura") or {}).get(ys, {}).get("_total") or {}
        okc = cov.get("completo") == n[1] and cov.get("incompleto") == n[2] and cov.get("sin_dato") == n[0] and n[0] + n[1] + n[2] == towns
        out.append(("PASS", f"{tag}: {n[1]} completo + {n[2]} incompleto + {n[0]} sin dato = {towns} municipalities, as in meta.cobertura") if okc
                   else ("FAIL", f"{tag}: states {n} do not match meta.cobertura or the number of municipalities {towns}"))
        f = (m.get("filas") or {}).get(ys) or {}
        un = (m.get("unmatched") or {}).get(ys) or {}
        okf = (f.get("atlas") == f.get("emparejadas", -1) + f.get("sin_emparejar", -1) and f.get("sin_emparejar") == un.get("n") == len(un.get("codigos") or [])
               and f.get("emparejadas") == f.get("con_recuento", -1) + f.get("sin_recuento", -1) and f.get("sin_recuento") == f.get("solo_porcentaje", -1) + f.get("sin_ningun_dato", -1)
               and all(isinstance(u, dict) and u.get("cod") and u.get("provincia") for u in un.get("codigos") or []))
        out.append(("PASS", f"{tag}: Atlas rows {f.get('atlas')} = matched {f.get('emparejadas')} + unmatched {f.get('sin_emparejar')}, unmatched codes listed with province") if okf
                   else ("FAIL", f"{tag}: row accounting does not hold: {f} {un}"))
        parte = e.get("parte_de") or {}
        bad_p = [(c, p) for c, p in parte.items() if c not in rows or p not in rows or rows[c] != [0] or rows[p][0] not in (1, 2) or p == c]
        out.append(("FAIL", f"{tag}: parte_de entries that do not hold {bad_p[:3]}") if bad_p else ("PASS", f"{tag}: {len(parte)} parte_de notes, all consistent"))
        mx = (m.get("varias_circunscripciones") or {}).get(ys) or {}
        bad_m = [c for c in mx.get("codigos") or [] if c not in rows or rows[c][0] == 0 or rows[c][2] < 2]
        out.append(("FAIL", f"{tag}: varias_circunscripciones entries that do not hold (a municipality with 2 or more usable components) {bad_m[:3]}") if bad_m or mx.get("n") != len(mx.get("codigos") or [])
                   else ("PASS", f"{tag}: {mx.get('n')} municipalities that merge constituencies are listed in meta.varias_circunscripciones"))
    return out


def without_title(doc: dict) -> dict:
    """The document without meta.titulo: the generic privacy check flags any key named titulo (the title of a contract), and this one is the title of the file."""
    return {**doc, "meta": {k: v for k, v in (doc.get("meta") or {}).items() if k != "titulo"}}


def _all_keys(doc) -> list[str]:
    out: list[str] = []
    if isinstance(doc, dict):
        for k, v in doc.items():
            if not (isinstance(k, str) and len(k) == 5 and k.isdigit()):
                out.append(k)
            out += _all_keys(v)
    elif isinstance(doc, list):
        for v in doc:
            out += _all_keys(v)
    return out

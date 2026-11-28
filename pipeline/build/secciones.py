"""secciones/: census sections of a city drawn in the box of the front page (web/data/secciones/<code>.json + index.json).

The sections of a municipality (INE Seccionado 2026) are projected with the SAME projection as the national map
(projection.json, then `shapes.from_world` of simple.json), so a section path lies exactly over the municipality path.
The indicators reuse the section terms of pipeline/build/city.py (`lens_specs`: renta, edad, mayores, hogar, extranjeros,
pobreza), so a value means here what it means in the hex city maps. Only aggregates per section / district / municipality;
nothing about persons. Format: docs/DATA_CONTRACTS.md "Census sections inside the front page".

Deliberate deviations from the first spec: (1) the tiling check compares the section paths with their own INE polygon area and
with population / density of simple.json, NOT with the area of shapes.munis[code]: that path is a 14-vertex integer outline
(simplified, small parts dropped, e.g. the Sevilla exclave) and is 9 % smaller than the real city, so at city zoom the front page
draws the city edge from `outline`, not from shapes.munis. (2) Density divides by the gross INE polygon area (water included),
like the municipal density of simple.json; riverside sections read 25-37 % low versus land area.

Not a REQUIRES of the interim chain: the INE section files are a library (pipeline/sources/ine_sections.py) cached in
data/interim/ine_sections/. Sections are simplified (Douglas-Peucker) ARC by ARC: an arc between two sections is simplified
once and used by both, so the sections keep tiling with no gaps; the district outline is the arcs that separate two districts.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.geo import MapProjection
from ..core.simplify import simplify
from ..core.store import WEB_DATA, atomic_write_text
from ..scopes import CITY_DISTRICTS, MADRID_DISTRICTS, fix_name
from ..sources import ine_sections
from . import city

REQUIRES = ["simple.json", "projection.json"]
PRODUCES = ["secciones/index.json", *(f"secciones/{c}.json" for c in ["41091", "28079", "08019", "46250"])]

CITIES = ["41091", "28079", "08019", "46250"]  # municipality codes drawn by section (Sevilla, Madrid, Barcelona, València)
EPS_BY_CITY: dict[str, float] = {}  # per-city Douglas-Peucker tolerance override (box units), when a file gets too big
# district names for cities missing in scopes.CITY_DISTRICTS (INE district numbers = the official district numbers)
EXTRA_DISTRICTS = {
    "28079": MADRID_DISTRICTS,
    "46250": {"01": "Ciutat Vella", "02": "l'Eixample", "03": "Extramurs", "04": "Campanar", "05": "la Saïdia", "06": "el Pla del Real",
              "07": "l'Olivereta", "08": "Patraix", "09": "Jesús", "10": "Quatre Carreres", "11": "Poblats Marítims",
              "12": "Camins al Grau", "13": "Algirós", "14": "Benimaclet", "15": "Rascanya", "16": "Benicalap", "17": "Pobles del Nord",
              "18": "Pobles de l'Oest", "19": "Pobles del Sud"},
}
EPS = 0.03  # Douglas-Peucker tolerance in box units (the box is 1000 wide)
MAX_BYTES = 600_000
AREA_TOLERANCE = 0.02
MATCH_MIN = 0.80
# wider tolerance of the "sections area = population / density of simple.json" check for one city: Barcelona's 102.2 km2 of sections
# is the real municipal area (about 102 km2); population / density of simple.json gives 98.3 km2 (the two figures are from different sources)
REF_AREA_TOLERANCE = {"08019": 0.045}
DIR_NAME = "secciones"

SOURCES = ["INE, Cartografía digitalizada de secciones censales 2026 (seccionado)",
           "INE, Atlas de distribución de renta de los hogares",
           "INE, Censo anual de población"]
# key (as in simple.json), city.py lens id, scale to the front page unit, decimals of a section value
KEY_SPECS = [
    ("income", "income", 1, 0),
    ("age_mean", "age", 1, 1),
    ("elderly", "elderly", 100, 1),
    ("household", "household", 1, 2),
    ("foreign", "foreign", 100, 1),
    ("poverty", "poverty", 100, 1),
]
DENSITY = "density"
# INE top- and bottom-codes the section values (checked on the raw tables 30824 and 30829, 2024): a section at the cap only
# says "this value or beyond". Poverty tops at 58.8 %, income is clamped to 5828..40089 EUR.
CAPS = {"income": {"min": 5828, "max": 40089}, "poverty": {"max": 58.8}}
KEY_ORDER = [k for k, *_ in KEY_SPECS] + [DENSITY]
NOTE = ("Los datos de renta, edad, mayores, hogar y pobreza son del Atlas de distribución de renta de los hogares, que es un año "
        "más antiguo que las secciones de 2026. No hay equivalencia entre los dos códigos de sección: una sección de 2026 sin "
        "fila en el Atlas queda sin dato (en gris). Los extranjeros son del Censo anual de población de 2026. La densidad usa la "
        "superficie bruta del polígono de la sección según el seccionado del INE (incluye río y canales, como la densidad de la portada). "
        "El INE acota los valores de sección: la pobreza llega como máximo a 58,8 %, y la renta se limita al intervalo de 5.828 a "
        "40.089 euros; una sección en ese límite significa ese valor o más (o menos). El valor del municipio es el de la portada "
        "(cifra municipal del Atlas), no la suma de las secciones.")


# ---------------------------------------------------------------- geometry


def _fmt(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def path_of(rings: list[list[tuple]]) -> str:
    """SVG path, 2 decimals, consecutive repeated points removed; a ring left with fewer than 3 points is dropped."""
    out = []
    for pts in rings:
        q = []
        for x, y in pts:
            p = (round(x, 2), round(y, 2))
            if not q or q[-1] != p:
                q.append(p)
        if len(q) > 1 and q[0] == q[-1]:
            q.pop()
        if len(q) < 3:
            continue
        out.append("M" + "L".join(f"{_fmt(x)} {_fmt(y)}" for x, y in q) + "Z")
    return "".join(out)


def parse_path(d: str) -> list[list[tuple]]:
    rings = []
    for sub in re.findall(r"M([^Z]*)Z", d):
        rings.append([tuple(map(float, p.split())) for p in sub.split("L")])
    return rings


def ring_area(pts) -> float:
    n = len(pts)
    return abs(sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))) / 2


def _signed(pts) -> float:
    n = len(pts)
    return sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) / 2


def path_area(d: str) -> float:
    """Area of a path in its own units: signed sum per path, so a hole subtracts (outer and holes have opposite turn)."""
    return abs(sum(_signed(r) for r in parse_path(d)))


def _open(ring) -> list[tuple]:
    pts = [tuple(p) for p in ring]
    return pts[:-1] if len(pts) > 1 and pts[0] == pts[-1] else pts


def build_arcs(rings_by_section: list[list[list[tuple]]], box_of, eps: float = EPS) -> tuple[list[list[list[tuple]]], list[list[dict]]]:
    """Cut every ring into arcs where the set of sections sharing the edge changes, and simplify each arc once.

    rings_by_section[s] = list of rings (lon/lat tuples). Returns (simplified rings per section in box units,
    arcs per section [{"pts": simplified points (directed as in the ring), "owners": frozenset of section indexes}]).
    """
    edge_owners: dict[frozenset, set] = {}
    opened = []
    for s, rings in enumerate(rings_by_section):
        rr = [_open(r) for r in rings]
        opened.append(rr)
        for r in rr:
            for a, b in zip(r, r[1:] + r[:1]):
                edge_owners.setdefault(frozenset((a, b)), set()).add(s)
    cache: dict[tuple, list] = {}

    def arc_points(vs: list[tuple], closed: bool) -> list[tuple]:
        """Simplified box points of an arc, in the direction of `vs`. Two arcs on the same line (one per neighbouring
        section, running in opposite directions) share one canonical simplification, so they never leave a gap."""
        if closed:
            i = vs.index(min(vs))
            cv = vs[i:] + vs[:i]
            flipped = len(cv) > 2 and cv[-1] < cv[1]
            if flipped:
                cv = [cv[0]] + cv[:0:-1]
        else:
            flipped = vs[::-1] < vs
            cv = vs[::-1] if flipped else vs
        key = (closed, tuple(cv))
        if key not in cache:
            pts = [box_of(v) for v in cv]
            cache[key] = simplify(pts + [pts[0]], eps)[:-1] if closed else simplify(pts, eps)
        res = cache[key]
        return res[::-1] if flipped else res

    out_rings, out_arcs = [], []
    for s, rr in enumerate(opened):
        s_rings, s_arcs = [], []
        for ring in rr:
            n = len(ring)
            if n < 3:
                continue
            keys = [frozenset(edge_owners[frozenset((ring[i], ring[(i + 1) % n]))]) for i in range(n)]
            breaks = [i for i in range(n) if keys[i - 1] != keys[i]]
            if not breaks:
                pts = arc_points(ring, True)
                s_rings.append(pts)
                s_arcs.append({"pts": pts, "owners": keys[0], "closed": True})
                continue
            rot = ring[breaks[0]:] + ring[:breaks[0]]
            rk = keys[breaks[0]:] + keys[:breaks[0]]
            cuts = [i for i in range(n) if rk[i - 1] != rk[i]] + [n]
            pts_ring = []
            for a, b in zip(cuts, cuts[1:]):
                vs = rot[a:b + 1] if b < n else rot[a:] + [rot[0]]
                pts = arc_points(vs, False)
                s_arcs.append({"pts": pts, "owners": rk[a], "closed": False})
                pts_ring += pts[:-1]
            s_rings.append(pts_ring)
        out_rings.append(s_rings)
        out_arcs.append(s_arcs)
    return out_rings, out_arcs


def chain(arcs: list[list[tuple]]) -> list[list[tuple]]:
    """Join directed arcs end to start into rings (greedy; a pinch point takes any unused arc that starts there)."""
    by_start: dict[tuple, list[int]] = {}
    for i, a in enumerate(arcs):
        by_start.setdefault(a[0], []).append(i)
    used, rings = set(), []
    for i0 in range(len(arcs)):
        if i0 in used:
            continue
        used.add(i0)
        ring = list(arcs[i0])
        while ring[-1] != ring[0]:
            nxt = next((j for j in by_start.get(ring[-1], []) if j not in used), None)
            if nxt is None:
                break
            used.add(nxt)
            ring += arcs[nxt][1:]
        if len(ring) > 1 and ring[-1] == ring[0]:
            ring.pop()
        rings.append(ring)
    return rings


# ---------------------------------------------------------------- values


def section_value(terms, st, scale: float, digits: int):
    t = terms(st)
    if t is None or not t[1]:
        return None
    v = t[0] / t[1] * scale
    return int(round(v)) if digits == 0 else round(v, digits)


def build_city(code: str, name: str, sections: list[dict], stats: dict, proj: MapProjection, from_world: dict, box: dict,
               district_names: dict, muni: dict | None = None) -> dict:
    """The document of one municipality. `sections` as ine_sections.load_sections, `stats` as load_section_stats.

    `muni` = the municipal row of simple.json as {key: value}. The `city` values come from it (the municipal ADRH figure is
    exact; the sections are censored by INE, so their weighted mean is biased); a key missing there falls back to the sections."""
    vint = stats["vintage"]
    specs = {sid: terms for sid, terms, _ in city.lens_specs(vint)}
    s_, dx, dy = from_world["s"], from_world["dx"], from_world["dy"]
    memo: dict = {}

    def box_of(v):
        if v not in memo:
            region = proj.ring_region([v])
            x, y = proj(v[0], v[1], region)
            memo[v] = (s_ * x + dx, s_ * y + dy)
        return memo[v]

    # one region for the whole city (a municipality is never split between the map and an inset)
    alb, _, alb_rings = city.project_sections(sections)
    area_km2 = [abs(sum(_signed(r) for r in rr)) for rr in alb_rings]
    simp_rings, arcs = build_arcs([s["rings"] for s in sections], box_of, EPS_BY_CITY.get(code, EPS))

    sstats = [stats["sections"].get(s["cusec"]) or {f: None for f in ine_sections.SECTION_FIELDS} for s in sections]
    pops = [st["pop"] or 0 for st in sstats]
    keys_meta = _keys_meta(vint)
    rows, num, den, matched = [], {k: 0.0 for k in KEY_ORDER}, {k: 0.0 for k in KEY_ORDER}, {k: 0.0 for k in KEY_ORDER}
    total_pop, total_area = sum(pops), sum(area_km2)
    for i, s in enumerate(sections):
        vals = []
        for key, lens, scale, digits in KEY_SPECS:
            terms = specs[lens]
            t = terms(sstats[i])
            if t is None or not t[1]:
                vals.append(None)
                continue
            vals.append(section_value(terms, sstats[i], scale, digits))
            num[key] += t[0] * scale
            den[key] += t[1]
            matched[key] += pops[i]
        vals.append(int(round(pops[i] / area_km2[i])) if area_km2[i] > 0 and pops[i] else None)
        if vals[-1] is not None:
            matched[DENSITY] += pops[i]
        rows.append({"c": s["cusec"], "d": s["cudis"], "p": path_of(simp_rings[i]), "pop": pops[i], "v": vals})
    cityv = []
    for key, _, _, digits in KEY_SPECS:
        v = num[key] / den[key] if den[key] else None
        cityv.append(None if v is None else int(round(v)) if digits == 0 else round(v, 2))
    cityv.append(int(round(total_pop / total_area)) if total_area else None)
    muni = muni or {}
    from_muni = []
    for i, key in enumerate(KEY_ORDER):
        if muni.get(key) is not None:
            cityv[i] = muni[key]
            from_muni.append(key)
    caps = {}
    for key, c in CAPS.items():
        i = KEY_ORDER.index(key)
        vs = [r["v"][i] for r in rows if r["v"][i] is not None]
        caps[key] = {**c, "n_max": sum(v == c["max"] for v in vs) if "max" in c else 0,
                     "n_min": sum(v == c["min"] for v in vs) if "min" in c else 0}

    # districts: the arcs whose edge separates two districts (or the municipality edge), chained into rings
    dist_of = [s["cudis"] for s in sections]
    districts = {}
    for d in sorted(set(dist_of)):
        boundary = []
        for i, a in enumerate(arcs):
            if dist_of[i] != d:
                continue
            for arc in a:
                if len(arc["owners"]) == 1 or {dist_of[j] for j in arc["owners"]} != {d}:
                    boundary.append(arc["pts"])
        mine = [i for i in range(len(sections)) if dist_of[i] == d]
        rings = chain(boundary) if boundary else [r for i in mine for r in simp_rings[i]]
        big = max((r for i in mine for r in simp_rings[i]), key=lambda r: ring_area(r) if len(r) > 2 else 0, default=[(0, 0)])
        districts[d[5:]] = {"name": district_names.get(d[5:]) or f"Distrito {d[5:].lstrip('0') or '0'}", "path": path_of(rings),
                            "label": [round(sum(p[0] for p in big) / len(big), 1), round(sum(p[1] for p in big) / len(big), 1)]}
    edge = [arc["pts"] for a in arcs for arc in a if len(arc["owners"]) == 1]
    outline = path_of(chain(edge)) if edge else ""
    xs = [p[0] for r in simp_rings for rr in r for p in rr]
    ys = [p[1] for r in simp_rings for rr in r for p in rr]
    match = {k: round(matched[k] / total_pop, 4) if total_pop else None for k in KEY_ORDER}
    return {
        "code": code, "name": name, "box": box,
        "bbox": [round(min(xs), 2), round(min(ys), 2), round(max(xs), 2), round(max(ys), 2)],
        "outline": outline, "districts": districts, "keys": keys_meta, "sections": rows, "city": cityv,
        "meta": {"sources": [*SOURCES[:1], f"{SOURCES[1]} {vint.get('30824') or '?'}", f"{SOURCES[2]} {vint.get('65032') or '?'}"],
                 "adrh_year": vint.get("30824"), "census_year": vint.get("65032"), "area_km2": round(total_area, 2),
                 "population": total_pop, "match": match, "city_from": from_muni, "caps": caps, "note": NOTE},
    }


def _keys_meta(vint: dict) -> list[dict]:
    from .simple import INDICATORS
    ind = {i[0]: i for i in INDICATORS}
    out = []
    for key in KEY_ORDER:
        k, label, unit, fmt, year, source, higher, icon = ind[key]
        if key == DENSITY:
            year, source = 2026, "INE, Censo anual de población 2026, y seccionado 2026 (superficie)"
        elif key == "foreign":
            year = int(vint.get("65032") or year)
        else:
            year = int(vint.get("30824") or year)
        out.append({"key": k, "label": label, "unit": unit, "format": fmt, "year": year, "source": source, "higher_is": higher, "icon": icon})
    return out


# ---------------------------------------------------------------- build


def build() -> None:
    pj = json.loads((WEB_DATA / "projection.json").read_text(encoding="utf-8"))
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    proj = MapProjection(pj["min_x"], pj["max_y"], pj["margin"])
    shapes = simple["shapes"]
    box = {"w": shapes["w"], "h": shapes["h"]}
    index = []
    for code in CITIES:
        secs = ine_sections.load_sections({code})
        stats = ine_sections.load_section_stats({code})
        name = next((r[1] for r in simple["munis"]["rows"] if r[0] == code), None) or fix_name(secs[0]["nmun"])
        cols = simple["munis"]["cols"]
        row = next((r for r in simple["munis"]["rows"] if r[0] == code), None)
        muni = {k: row[cols.index(k)] for k in KEY_ORDER if row and k in cols}
        doc = build_city(code, name, secs, stats, proj, shapes["from_world"], box, CITY_DISTRICTS.get(code) or EXTRA_DISTRICTS.get(code, {}), muni)
        text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        if len(text.encode()) > MAX_BYTES:
            raise RuntimeError(f"secciones/{code}.json is {len(text.encode()) / 1e3:.0f} kB, over the {MAX_BYTES / 1e3:.0f} kB limit")
        atomic_write_text(WEB_DATA / DIR_NAME / f"{code}.json", text)
        index.append({"code": code, "name": name, "file": f"{code}.json"})
        print(f"    → web/data/{DIR_NAME}/{code}.json ({len(text.encode()) / 1e3:.0f} kB, {len(doc['sections'])} sections)")
        print("      match: " + ", ".join(f"{k} {v:.1%}" for k, v in doc["meta"]["match"].items() if v is not None))
    atomic_write_text(WEB_DATA / DIR_NAME / "index.json", json.dumps({"cities": index}, separators=(",", ":"), ensure_ascii=False))


# ---------------------------------------------------------------- check


def _strings(doc, path="") -> list[tuple[str, str]]:
    if isinstance(doc, dict):
        return [x for k, v in doc.items() for x in _strings(v, f"{path}/{k}")]
    if isinstance(doc, list):
        return [x for i, v in enumerate(doc) for x in _strings(v, f"{path}[{i}]")]
    return [(path, doc)] if isinstance(doc, str) else []


def check_doc(doc: dict, simple: dict | None = None) -> list[tuple[str, str]]:
    """(level, message) lines for one city document; `simple` (simple.json) adds the area, bbox and value cross-checks."""
    out = []
    ok = lambda c, m: out.append(("PASS" if c else "FAIL", m))
    code = doc.get("code")
    secs, keys = doc.get("sections") or [], doc.get("keys") or []
    nk = len(keys)
    ok(bool(secs) and all(len(s["v"]) == nk for s in secs) and len(doc.get("city") or []) == nk,
       f"{code}: every section has one value per key ({nk} keys, {len(secs)} sections)")
    ok([k["key"] for k in keys] == [k for k in KEY_ORDER if k in {x["key"] for x in keys}], f"{code}: keys are in the contract order")
    ok(all(s["d"][5:] in doc["districts"] for s in secs), f"{code}: every section belongs to a listed district")
    # privacy and text: codes, names, keys and Spanish text only
    bad = [p for p, v in _strings({k: v for k, v in doc.items() if k not in ("sections", "districts")}) if re.search(r"(?<![0-9A-Za-z])\d{8}[A-Z](?![0-9A-Za-z])", v)]
    ok(not bad, f"{code}: no id-like strings")
    ok(all(re.fullmatch(r"\d{10}", s["c"]) and re.fullmatch(r"\d{7}", s["d"]) and re.fullmatch(r"[MLZ0-9. \-]+", s["p"]) for s in secs),
       f"{code}: section codes and paths hold only codes and numbers")
    # tiling: the section areas add up to the municipality area (simple.json: population / density) and match the paths
    s_ = (simple or {}).get("shapes", {}).get("from_world", {}).get("s")
    if s_:
        path_km2 = sum(path_area(s["p"]) for s in secs) / (s_ * s_)
        a = doc["meta"]["area_km2"]
        ok(abs(path_km2 - a) <= AREA_TOLERANCE * a, f"{code}: the section paths cover {path_km2:.1f} km2, the sections' area is {a:.1f} km2 (within {AREA_TOLERANCE:.0%})")
        row = next((r for r in simple["munis"]["rows"] if r[0] == code), None)
        cols = simple["munis"]["cols"]
        if row and row[cols.index("density")]:
            ref = row[cols.index("population")] / row[cols.index("density")]
            tol = REF_AREA_TOLERANCE.get(code, AREA_TOLERANCE)
            ok(abs(a - ref) <= tol * ref, f"{code}: sections' area {a:.1f} km2 equals the municipality area {ref:.1f} km2 of simple.json (within {tol:.1%})")
        mp = (simple["shapes"]["munis"] or {}).get(code)
        if mp:
            pts = [p for r in parse_path(mp) for p in r]
            px0, py0, px1, py1 = min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)
            bx0, by0, bx1, by1 = doc["bbox"]
            ok(min(bx0 - px0, by0 - py0, px1 - bx1, py1 - by1) >= -2.5 and max(abs(bx0 - px0), abs(by0 - py0), abs(px1 - bx1), abs(py1 - by1)) <= 2.5,
               f"{code}: the section bbox lies near the simplified municipality path (coarse: within 2.5 box units)")
    by_d: dict = {}
    for s in secs:
        by_d[s["d"][5:]] = by_d.get(s["d"][5:], 0) + path_area(s["p"])
    bad = [k for k, v in doc["districts"].items() if abs(path_area(v["path"]) - by_d.get(k, 0)) > 0.005 * max(by_d.get(k, 0), 1e-9)]
    ok(not bad, f"{code}: each district outline encloses the area of its sections" + (f" (off: {bad[:3]})" if bad else ""))
    # match: every key at least 80 % of the population, or a NOTE
    for k, v in (doc["meta"].get("match") or {}).items():
        if v is None:
            out.append(("FAIL", f"{code}: {k} has no match value"))
        elif v >= MATCH_MIN:
            out.append(("PASS", f"{code}: {k} has a value for {v:.1%} of the population"))
        else:
            out.append(("NOTE", f"{code}: {k} has a value for only {v:.1%} of the population (shown in the file note)"))
    ok(bool(doc["meta"].get("note")), f"{code}: meta.note explains the year gap")
    for k, c in (doc["meta"].get("caps") or {}).items():
        i = next((j for j, x in enumerate(keys) if x["key"] == k), None)
        vs = [s["v"][i] for s in secs if i is not None and i < len(s["v"]) and s["v"][i] is not None]
        ok(i is not None and all(c.get("min", float("-inf")) <= v <= c.get("max", float("inf")) for v in vs),
           f"{code}: {k} stays inside the INE censoring caps {c.get('min', '')}..{c.get('max', '')}")
    ol = doc.get("outline")
    if ol is not None:
        ok(bool(ol) and abs(path_area(ol) - sum(path_area(s["p"]) for s in secs)) <= 0.005 * sum(path_area(s["p"]) for s in secs),
           f"{code}: the outline encloses the area of the sections")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    d = Path(web_dir) / DIR_NAME
    if not d.is_dir():
        return []
    try:
        index = json.loads((d / "index.json").read_text(encoding="utf-8"))["cities"]
    except (OSError, ValueError, KeyError):
        return [("FAIL", "secciones/index.json is missing or has no cities")]
    try:
        simple = json.loads((Path(web_dir) / "simple.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        simple = None
    out = []
    for e in index:
        p = d / e["file"]
        try:
            size = p.stat().st_size
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out.append(("FAIL", f"secciones/{e.get('file')} is missing or invalid JSON"))
            continue
        out.append(("PASS" if size < MAX_BYTES else "FAIL", f"{e['code']}: {size / 1e3:.0f} kB (limit {MAX_BYTES / 1e3:.0f} kB)"))
        out += check_doc(doc, simple)
    return out

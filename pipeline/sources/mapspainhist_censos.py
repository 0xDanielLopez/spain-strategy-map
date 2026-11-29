"""mapSpainHist: population of every Spanish municipality at the censuses 1900-2011, and the crosswalk to today's municipalities.

Source: Vall-Prat, P. (2026), "Historical municipal boundaries of Spain, 1900-2001", Zenodo, doi 10.5281/zenodo.23663208, version
v1.0.0, CC BY 4.0 (built on SIANE of the IGN and on the INE censuses). Two files are pinned by md5 (the Zenodo checksums):
`censos.csv` (one row per code and census, 12 columns, aggregates only) and the TopoJSON of the municipal layers (one layer per
census year 1900-2001, absolute lon/lat, hand-drawn approximations: the author says they are for drawing, not for areas).

`pob_serie` is the population of the census ("de derecho" when the census has it, else "de hecho"). Rows with `no_munic` = 1 are
territories that are not municipalities and have no figure. The `cod_ine` of the file is one code per historical municipality
(a code that disappears in a merger keeps its past figures and has none afterwards). Two codes (35001 and 35002) are used by two
rows each in the early censuses; in 1900-2011 exactly one of the two rows has a figure, and that one is read (two figures raise).

The crosswalk to today's municipalities (GISCO LAU 2024, `gisco_lau`) has two rules:
  1. a code that is a current code stays itself;
  2. a code that is not current is first voted directly (its last polygon against the GISCO polygons, MIN_SHARE; this catches a
     municipality absorbed before 2001 and re-created later under a new code); only if that gives no clear winner, the code is a municipality that merged (or was divided). The file has no table of successors, so the
     successor is found with the polygons of the same author: sample points inside the polygon of the code in the last layer where
     it exists, and see in which polygon of the 2001 layer they fall (same author and same lines, so the match is clean); a 2001 code
     that is not current is then looked up the same way in the GISCO polygons of the same province. The successor wins only if it
     holds at least MIN_SHARE_AUTHOR of the points inside the author's lines and MIN_SHARE against GISCO. A municipality that was divided among several current ones, or one
     that has no polygon, stays UNMATCHED: its population is counted per census and is never split by a guess.
The same sampling gives, for a current municipality that did not exist in a census, the municipality it was part of ("formaba
parte de"): points of its polygon in the layer of that census; only the code of the parent is kept, never a figure for it.
Standard library only; nothing about persons.
"""

from __future__ import annotations

import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from ..core import fetch
from ..core.geo import Shape
from ..core.source import Source, SourceInfo
from ..core.store import load_interim

RECORD_URL = "https://zenodo.org/records/23663208"
DOI = "10.5281/zenodo.23663208"
VERSION = "v1.0.0"
FILES = {
    "censos.csv": ("https://zenodo.org/api/records/23663208/files/censos.csv/content", "b94c043abfd00bf6e6ff27dde89cc7f9"),
    "geometries.topojson.gz": (
        "https://zenodo.org/api/records/23663208/files/mapSpainHist_geometries_v1.0.0.topojson.gz/content",
        "7fd7f8026f15ead7224abb3bfeb6a5cd"),
}
CENSUS_YEARS = [1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991, 2001, 2011]
LAYER_YEARS = [y for y in CENSUS_YEARS if y <= 2001]  # the polygons stop in 2001
LAYER_PREFIX = "map_muni_es_hist_"
HEADER = ["cod_ine", "censo", "municipio", "prov", "cod_ccaa", "ccaa", "PJ", "hogares", "pder", "phec", "pob_serie", "no_munic"]
MIN_SHARE = 0.6  # share of the sample points that must fall in the same present-day municipality (polygons of two authors: GISCO vs mapSpainHist)
MIN_SHARE_AUTHOR = 0.8  # the same inside the mapSpainHist lines (same author, same lines: 99 % of the matches are above 0.96, a lower share is a divided municipality)
POINTS_PER_LINE = 8  # sample points on each of 8 scan lines of a polygon
SCAN_LINES = 8


def code_ok(code: str) -> bool:
    return len(code) == 5 and code.isdigit()


def parse_censos(path) -> dict[int, dict[str, int]]:
    """{census year: {code: population}} for CENSUS_YEARS. A blank (NA) figure is left out. Never negative."""
    out: dict[int, dict[str, int]] = {y: {} for y in CENSUS_YEARS}
    with open(path, encoding="utf-8", newline="") as f:
        rd = csv.reader(f)
        head = next(rd)
        if head != HEADER:
            raise ValueError(f"mapspainhist censos.csv: unexpected header {head!r}")
        i_code, i_year, i_pop, i_nm = head.index("cod_ine"), head.index("censo"), head.index("pob_serie"), head.index("no_munic")
        for r in rd:
            if len(r) != len(HEADER):
                raise ValueError(f"mapspainhist censos.csv: row with {len(r)} cells: {r[:3]}")
            if not r[i_year].isdigit() or int(r[i_year]) not in out:
                continue
            code, year = r[i_code], int(r[i_year])
            if r[i_pop] in ("NA", ""):
                continue
            if not code_ok(code):  # one 6-digit code exists (125000) and never has a figure from 1900 on
                raise ValueError(f"mapspainhist censos.csv: a figure for bad code {code!r} in {year}")
            if r[i_nm] != "0":
                raise ValueError(f"mapspainhist censos.csv: a figure for a non-municipal territory {code} in {year}")
            try:
                v = int(r[i_pop])
            except ValueError:
                raise ValueError(f"mapspainhist censos.csv: population {r[i_pop]!r} for {code} in {year}") from None
            if v < 0:
                raise ValueError(f"mapspainhist censos.csv: negative population for {code} in {year}")
            if code in out[year]:
                raise ValueError(f"mapspainhist censos.csv: two figures for {code} in {year}")
            out[year][code] = v
    return out


# ---------------------------------------------------------------- polygons


def decode_topojson(topo: dict, layer: str) -> dict[str, list[list[tuple[float, float]]]]:
    """{cod_ine: rings (even-odd)} of one object of an untransformed TopoJSON (absolute coordinates). no_munic units are left out."""
    arcs = topo["arcs"]

    def arc(i: int) -> list:
        return arcs[i] if i >= 0 else arcs[~i][::-1]

    def ring(idx: list[int]) -> list[tuple[float, float]]:
        pts: list = []
        for i in idx:
            a = arc(i)
            pts.extend(a if not pts else a[1:])
        return [(p[0], p[1]) for p in pts]

    out: dict[str, list] = {}
    for g in topo["objects"][layer]["geometries"]:
        props = g.get("properties") or {}
        if props.get("no_munic"):
            continue
        polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        rings = [ring(r) for poly in polys for r in poly]
        code = props["cod_ine"]
        out.setdefault(code, []).extend(rings)
    return out


def sample_points(shape: Shape) -> list[tuple[float, float]]:
    """Points that are inside the shape: SCAN_LINES horizontal lines across its bbox, POINTS_PER_LINE points inside each stretch."""
    x0, y0, x1, y1 = shape.bbox
    pts: list[tuple[float, float]] = []
    for k in range(1, SCAN_LINES + 1):
        y = y0 + (y1 - y0) * k / (SCAN_LINES + 1)
        xs: list[float] = []
        for r in shape.rings:
            j = len(r) - 1
            for i in range(len(r)):
                (xi, yi), (xj, yj) = r[i], r[j]
                if (yi > y) != (yj > y):
                    xs.append((xj - xi) * (y - yi) / (yj - yi) + xi)
                j = i
        xs.sort()
        for a, b in zip(xs[0::2], xs[1::2]):
            n = max(1, round(POINTS_PER_LINE * (b - a) / ((x1 - x0) or 1)))
            pts.extend((a + (b - a) * (m + 0.5) / n, y) for m in range(n))
    return pts


def by_province(targets: dict[str, Shape]) -> dict[str, list[tuple[str, Shape]]]:
    out: dict[str, list] = defaultdict(list)
    for c, s in targets.items():
        out[c[:2]].append((c, s))
    return out


def vote(points, targets: dict[str, list], province: str) -> tuple[str | None, float]:
    """(code, share) of the target that holds most of `points`; share is over the points inside any target.

    The targets of the same province (`by_province` index) are tried first. A municipality that changed province (a few did)
    has no point inside them, and only then are the targets of all the provinces tried.
    """
    for cands in (targets.get(province, []), [t for ts in targets.values() for t in ts]):
        hits: Counter = Counter()
        for x, y in points:
            for c, s in cands:
                if s.contains(x, y):
                    hits[c] += 1
                    break
        total = sum(hits.values())
        if total:
            code, n = hits.most_common(1)[0]
            return code, n / total
    return None, 0.0


def shapes(layer: dict) -> dict[str, Shape]:
    return {c: Shape(r) for c, r in layer.items()}


def crosswalk(pops: dict[int, dict[str, int]], layers: dict[int, dict], current: dict[str, Shape]) -> tuple[dict, dict]:
    """(`to`, `parents`).

    `to`: {historical code that is not current and has a figure in some census: {"to": current code or None, "share": min share of the
    steps, "why": reason when None}}.
    `parents`: {current code: {census year: current code of the municipality it was part of}} for the censuses where the code has no
    polygon and no figure (its own polygon of the nearest layer where it exists, or the GISCO one if it has none, is looked up in the layer of that census) (the parent's own figure is checked by the builder).
    """
    layer_shapes = {y: shapes(layers[y]) for y in layers}
    layer_index = {y: by_province(s) for y, s in layer_shapes.items()}
    last, last_index = layer_shapes[max(layer_shapes)], layer_index[max(layer_shapes)]
    current_index = by_province(current)
    hist_codes = sorted({c for p in pops.values() for c in p if c not in current})
    to: dict[str, dict] = {}
    cache_2001: dict[str, tuple] = {}
    for h in hist_codes:
        years = [y for y in layer_shapes if h in layer_shapes[y]]
        if not years:
            to[h] = {"to": None, "share": 0.0, "why": "sin polígono"}
            continue
        shp = layer_shapes[max(years)][h]
        pts = sample_points(shp)
        # Direct vote of the last polygon against today's GISCO polygons first: a municipality that was absorbed before 2001 and
        # re-created afterwards under a new code is not in the 2001 layer, so the 2001 chain would send it to the absorber.
        d, sd = vote(pts, current_index, h[:2])
        if d is not None and sd >= MIN_SHARE:
            to[h] = {"to": d, "share": round(sd, 3)}
            continue
        t, s1 = vote(pts, last_index, h[:2])
        if t is None or s1 < MIN_SHARE_AUTHOR:
            to[h] = {"to": None, "share": round(s1, 3), "why": "repartido entre varios municipios"}
            continue
        if t in current:
            to[h] = {"to": t, "share": round(s1, 3)}
            continue
        if t not in cache_2001:
            cache_2001[t] = vote(sample_points(last[t]), current_index, t[:2])
        c, s2 = cache_2001[t]
        if c is None or s2 < MIN_SHARE:
            to[h] = {"to": None, "share": round(min(s1, s2), 3), "why": "sin sucesor actual claro"}
        else:
            to[h] = {"to": c, "share": round(min(s1, s2), 3)}
    present = {y: set(p) for y, p in pops.items()}
    layer_present = {y: set(s) for y, s in layer_shapes.items()}
    parents: dict[str, dict[int, str]] = {}
    for c, cur_shape in current.items():
        missing = [y for y in CENSUS_YEARS if c not in present[y]]
        if not missing:
            continue
        for y in missing:
            ly = max((l for l in layer_shapes if l <= y), default=None)
            if ly is None or c in layer_present[ly]:
                continue  # it has a polygon that census (only the figure is missing): not a segregation
            near = min((l for l in layer_shapes if c in layer_shapes[l]), key=lambda l: abs(l - ly), default=None)
            src, need = (layer_shapes[near][c], MIN_SHARE_AUTHOR) if near is not None else (cur_shape, MIN_SHARE)
            p, share = vote(sample_points(src), layer_index[ly], c[:2])
            if p is None or share < need:
                continue
            tp = p if p in current else (to.get(p) or {}).get("to")
            if tp and tp != c:
                parents.setdefault(c, {})[y] = tp
    return to, parents


class MapSpainHistCensos(Source):
    info = SourceInfo(
        id="mapspainhist_censos",
        title="mapSpainHist: población de los municipios en los censos de 1900 a 2011",
        publisher="Pau Vall-Prat (Universitat de Barcelona), a partir de SIANE (IGN) y los censos del INE",
        homepage=RECORD_URL,
        license="CC BY 4.0 (depósito de Zenodo, doi 10.5281/zenodo.23663208, v1.0.0). Citar: Vall Prat, P. (2026), Historical municipal "
        "boundaries of Spain, 1900-2001, Zenodo; datos de base del Instituto Geográfico Nacional (SIANE) y del INE; indicar los cambios.",
        description="Población de cada municipio en los 12 censos de 1900 a 2011 con el código INE de su época, y los polígonos "
        "municipales históricos del mismo autor (aproximados, solo para emparejar). Se usa para asignar las cifras a los municipios de hoy.",
        used_for=["Datos: población histórica por censo de cada municipio actual"],
    )

    def fetch(self, force=False):
        for name, (url, md5) in FILES.items():
            if self.offline and (self.raw_dir / name).exists():
                continue
            fetch.download(self.id, url, name, force=force, expect_binary=True, expect_hash=("md5", md5))

    def process(self):
        csv_path, topo_path = self.raw_dir / "censos.csv", self.raw_dir / "geometries.topojson.gz"
        for p in (csv_path, topo_path):
            if not p.exists():
                raise FileNotFoundError(f"{p} missing (run fetch mapspainhist_censos)")
        pops = parse_censos(csv_path)
        with gzip.open(topo_path, "rt", encoding="utf-8") as f:
            topo = json.load(f)
        layers = {y: decode_topojson(topo, f"{LAYER_PREFIX}{y}") for y in LAYER_YEARS}
        del topo
        munis = load_interim("gisco_lau")["municipalities"]
        current = {m["code"]: Shape([[tuple(p) for p in r] for r in m["rings"]]) for m in munis}
        to, parents = crosswalk(pops, layers, current)
        return {
            "years": CENSUS_YEARS,
            "pop": {str(y): v for y, v in pops.items()},
            "to": to,
            "parents": {c: {str(y): p for y, p in d.items()} for c, d in parents.items()},
            "vintage": f"mapSpainHist {VERSION} (Vall-Prat 2026, doi {DOI})",
            "_files": list(FILES),
        }

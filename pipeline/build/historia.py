"""historia.json: "La Península en la historia", the cuts of data/historia/cortes.yaml drawn as SVG paths.

Reads the interim of pipeline/sources/ohm_historia.py (OpenHistoricalMap relations already assembled into rings, plus
the Natural Earth land) and data/historia/cortes.yaml (which relations make each cut, texts, milestones). Everything
is projected with projection.json into the box coordinates of simple.json (shapes.from_world), so the front page can
draw these paths with the same transform as the municipality paths.

How a shape is made (stdlib only, so no polygon library): every polygon is rasterised into a bitmask grid (one Python
int per row, 0.5 box units per cell), the boolean work is done on the masks and the result is traced back into
outlines and simplified.
  1. relation = union of its outer rings minus its inner rings, inside the map window;
  2. clipped to land (Natural Earth 1:50m), which drops the 3-mile maritime buffer of OHM; `sin_recorte` skips this;
  3. paint order = yaml order: each shape is carved by the shapes that come AFTER it, so shapes of a cut never overlap;
  4. `relleno`: peninsula land minus every shape of the cut, opened to remove slivers.
Coverage of a cut = share of the peninsula land that its OHM shapes cover (reported, never padded).

Own-traced polygons (`trazado` entities: the Civil War zones of tools/gc_zonas.py, GeoJSON under data/historia/gc/) go
through the same steps 2-3: rasterised on the same grid, clipped to the same land mask (no maritime buffer) and carved
in paint order. Their licence comes from the GeoJSON and must be in the same allow list. Their paths go to a separate
file, historia_zonas.json, that the front page loads only when one of those cuts is shown (historia.json stays small).

Format: docs/DATA_CONTRACTS.md "historia.json". Build: uv run python -m pipeline build historia
After editing data/historia/cortes.yaml run `process ohm_historia` and `build historia --force`.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.geo import MapProjection
from ..core.paths import DATA, INTERIM, WEB_DATA
from ..core.simplify import simplify
from ..core.store import load_interim, write_web
from ..sources.ohm_historia import CANON_ALLOWED, LINAJES, WINDOW, load_cortes, used_rel_ids

REQUIRES = ["ohm_historia", "simple.json", "projection.json"]
PRODUCES = ["historia.json", "historia_zonas.json"]
ZONAS_FILE = "historia_zonas.json"  # paths of the trazado entities (loaded by the front page on demand)
TRAZADOS_DIR = DATA / "historia"  # `trazado: gc/zonas-1936.geojson` is read from data/historia/gc/zonas-1936.geojson

CELL = 0.5  # box units per raster cell (the box is 1000 wide: 1 unit is about 1.2 km)
SIMPLIFY_EPS = 0.65  # Douglas-Peucker tolerance in box units, on the traced outlines
MIN_RING_AREA = 1.0  # box units squared; smaller outlines are dropped (Gibraltar is about 5)
OPEN_CELLS = 2  # relleno: morphological opening radius, removes slivers between neighbours
MAX_BYTES = 800_000  # target; check() fails at 1 MB
MAX_ZONAS_BYTES = 400_000  # target of historia_zonas.json; check() fails at 1 MB
TRAZADO_MAX_DIFF = 0.01  # zones of a cut vs the clipped mask of their OHM outline: share of differing cells (check FAIL above)
MIN_COVERAGE = 0.90
PARCIAL_OK = {1, 4, 10, 11}  # cuts allowed below MIN_COVERAGE (spec: 1 and 4; 10 and 11 added by the builder, pending the user's OK)

ATTRIBUTION = (
    "Fronteras históricas: OpenHistoricalMap (openhistoricalmap.org), dominio público CC0 salvo partes con licencia "
    "CC BY 4.0. Obra derivada de Líneas límite municipales (LILIM) CC-BY 4.0 ign.es (© Instituto Geográfico Nacional "
    "de España, CNIG). "
    "Simplificadas y recortadas a la costa de Natural Earth (dominio público) por este proyecto. Límites aproximados."
)
OHM_CREDIT = "Map data courtesy of the OpenHistoricalMap project, in the public domain unless otherwise noted."

LINAJE_COLORS = {
    "roma": "#8e6bb0",
    "cartago": "#5e6672",
    "suevos": "#6fb1d1",
    "visigodos": "#a07b3c",
    "bizancio": "#c46a9b",
    "al-andalus": "#2a9d8f",
    "asturias-leon-castilla": "#b5483a",
    "pamplona-navarra": "#3d5ba9",
    "aragon": "#e3c02f",
    "cataluna": "#d9822b",
    "portugal": "#7cc27d",
    "carolingios": "#8a93c9",
    "espana": "#b5483a",
    # PROVISIONAL (the owner confirms them): the two Civil War zones, neutral colours, never the colours of a party.
    "zona-republicana": "#c9a45c",
    "zona-sublevada": "#6f7f8f",
    "otros": "#9aa0a6",
}
LINAJE_NOMBRES = {
    "roma": "Roma",
    "cartago": "Cartago",
    "suevos": "Suevos",
    "visigodos": "Visigodos",
    "bizancio": "Bizancio",
    "al-andalus": "Al-Ándalus",
    "asturias-leon-castilla": "Asturias, León y Castilla",
    "pamplona-navarra": "Pamplona y Navarra",
    "aragon": "Aragón",
    "cataluna": "Cataluña",
    "portugal": "Portugal",
    "carolingios": "Carolingios",
    "espana": "España",
    # PROVISIONAL names (the owner confirms them). The only place they are written: trazado entities take their name from here.
    "zona-republicana": "Zona republicana",
    "zona-sublevada": "Zona sublevada",
    "otros": "Otros",
}
RELLENO_NOMBRE = "Zona andalusí (límite sin fuente)"


# ---------------------------------------------------------------- raster masks (one int per row, bit i = column i)


class Grid:
    """A raster grid over box coordinates: w x h cells of `cell` units, origin (x0, y0)."""

    def __init__(self, x0: float, y0: float, w: int, h: int, cell: float = CELL):
        self.x0, self.y0, self.w, self.h, self.cell = x0, y0, w, h, cell
        self.full = (1 << w) - 1

    def to_cells(self, pts):
        c = self.cell
        return [((x - self.x0) / c, (y - self.y0) / c) for x, y in pts]

    def to_box(self, pts):
        c = self.cell
        return [(self.x0 + x * c, self.y0 + y * c) for x, y in pts]

    def empty(self) -> list[int]:
        return [0] * self.h


def raster_ring(grid: Grid, cells) -> list[int]:
    """Even-odd fill of one ring given in grid coordinates (cell (i, j) has its centre at (i + .5, j + .5))."""
    w, h = grid.w, grid.h
    cross: dict[int, list[float]] = {}
    n = len(cells)
    for k in range(n):
        x1, y1 = cells[k]
        x2, y2 = cells[(k + 1) % n]
        if y1 == y2:
            continue
        if y1 > y2:
            x1, y1, x2, y2 = x2, y2, x1, y1
        j0 = max(0, math.ceil(y1 - 0.5))
        j1 = min(h - 1, math.ceil(y2 - 0.5) - 1)
        if j0 > j1:
            continue
        slope = (x2 - x1) / (y2 - y1)
        for j in range(j0, j1 + 1):
            cross.setdefault(j, []).append(x1 + (j + 0.5 - y1) * slope)
    rows = [0] * h
    for j, xs in cross.items():
        xs.sort()
        m = 0
        for a, b in zip(xs[0::2], xs[1::2]):
            i0 = max(0, math.ceil(a - 0.5))
            i1 = min(w, math.ceil(b - 0.5))
            if i1 > i0:
                m |= ((1 << (i1 - i0)) - 1) << i0
        rows[j] = m
    return rows


def m_or(a, b):
    return [x | y for x, y in zip(a, b)]


def m_and(a, b):
    return [x & y for x, y in zip(a, b)]


def m_sub(a, b):
    return [x & ~y for x, y in zip(a, b)]


def m_count(a) -> int:
    return sum(x.bit_count() for x in a)


def m_erode(grid: Grid, a):
    z = 0
    up = [z] + a[:-1]
    down = a[1:] + [z]
    return [r & (r << 1) & (r >> 1) & u & d & grid.full for r, u, d in zip(a, up, down)]


def m_dilate(grid: Grid, a):
    z = 0
    up = [z] + a[:-1]
    down = a[1:] + [z]
    return [(r | (r << 1) | (r >> 1) | u | d) & grid.full for r, u, d in zip(a, up, down)]


def m_open(grid: Grid, a, k: int):
    for _ in range(k):
        a = m_erode(grid, a)
    for _ in range(k):
        a = m_dilate(grid, a)
    return a


def _runs(m: int):
    """(start, end) of every run of set bits in `m` (end exclusive)."""
    starts = m & ~(m << 1)
    while starts:
        low = starts & -starts
        a = low.bit_length() - 1
        rest = m >> a
        n = (~rest & (rest + 1)).bit_length() - 1
        yield a, a + n
        starts ^= low


def trace(rows: list[int]) -> list[list[tuple[int, int]]]:
    """Outlines of a mask as closed vertex lists in cell-corner coordinates.

    Outer rings come out clockwise on screen (positive shoelace area with y down) and holes counter-clockwise, so
    the path fills correctly with both the nonzero and the even-odd rule. Where two cells touch only at a corner the
    outline turns right, so such cells stay separate pieces.
    """
    edges: list[tuple[tuple[int, int], tuple[int, int]]] = []
    zero = 0
    h = len(rows)
    for j in range(h + 1):
        above = rows[j - 1] if j > 0 else zero
        below = rows[j] if j < h else zero
        for a, b in _runs(below & ~above):  # top edge of filled cells: left to right
            edges.append(((a, j), (b, j)))
        for a, b in _runs(above & ~below):  # bottom edge: right to left
            edges.append(((b, j), (a, j)))
        if j < h:
            m = rows[j]
            for a, b in _runs(m):
                edges.append(((a, j + 1), (a, j)))  # left side going up
                edges.append(((b, j), (b, j + 1)))  # right side going down
    out: dict[tuple[int, int], list[int]] = {}
    for k, (s, _) in enumerate(edges):
        out.setdefault(s, []).append(k)
    used = [False] * len(edges)
    rings = []
    for k0 in range(len(edges)):
        if used[k0]:
            continue
        ring = []
        k = k0
        while True:
            used[k] = True
            s, e = edges[k]
            ring.append(s)
            din = ((e[0] > s[0]) - (e[0] < s[0]), (e[1] > s[1]) - (e[1] < s[1]))
            cands = [c for c in out.get(e, ()) if not used[c] or c == k0]
            if not cands:
                break
            if len(cands) > 1:
                def turn(c):
                    ns, ne = edges[c]
                    dout = ((ne[0] > ns[0]) - (ne[0] < ns[0]), (ne[1] > ns[1]) - (ne[1] < ns[1]))
                    return din[0] * dout[1] - din[1] * dout[0]  # > 0: turn right on screen

                cands.sort(key=turn, reverse=True)
            k = cands[0]
            if k == k0:
                break
        rings.append(ring)
    return rings


def ring_area(pts) -> float:
    """Shoelace area, positive for the clockwise-on-screen outer rings that trace() produces."""
    n = len(pts)
    return sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) / 2


def num(v: float) -> str:
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def mask_to_path(grid: Grid, rows) -> tuple[str, float]:
    """SVG path (box coordinates, one decimal) of a mask, and its area in box units squared."""
    parts, total = [], 0.0
    for ring in trace(rows):
        pts = grid.to_box(ring)
        area = ring_area(pts)
        if abs(area) < MIN_RING_AREA:
            continue
        s = simplify(pts + [pts[0]], SIMPLIFY_EPS)[:-1]
        q = [(round(x, 1), round(y, 1)) for x, y in s]
        d = [q[0]]
        for p in q[1:]:
            if p != d[-1]:
                d.append(p)
        if len(d) > 1 and d[-1] == d[0]:
            d.pop()
        if len(d) < 3:
            continue
        total += area
        parts.append("M" + " L".join(f"{num(x)} {num(y)}" for x, y in d) + " Z")
    return "".join(parts), total


# ---------------------------------------------------------------- one cut


def carve(masks: list[list[int]]) -> list[list[int]]:
    """Each mask minus the union of the masks after it (paint order: later shapes win)."""
    out = [None] * len(masks)
    later = None
    for i in range(len(masks) - 1, -1, -1):
        m = masks[i]
        out[i] = m if later is None else m_sub(m, later)
        later = m if later is None else m_or(later, m)
    return out


def ent_key(e: dict):
    """Key of an entity's mask: the OHM relation id, or "gc/zonas-1936.geojson#zona_a" for a trazado."""
    return e["rel"] if "rel" in e else f"{e['trazado']}#{e['zona']}"


def ent_name(e: dict) -> str:
    return e["nombre"] if "nombre" in e else LINAJE_NOMBRES[e["linaje"]]


def build_cut(grid: Grid, cut_ents: list[dict], masks: dict, peninsula, iberia, relleno: bool, drops: list, cid, norte=None) -> dict:
    """The entities of one cut state. cut_ents are yaml entities; masks[rel] is the (already clipped) mask of each.

    `norte` (optional mask): land north of the cut's `relleno_hasta_lat`; the fill never reaches it, because the OHM
    relations we use do not draw every Christian county (Val d'Aran, Urgell...) and those holes are not al-Andalus.

    Returns {"entidades": [...], "cobertura": share of the peninsula covered by OHM shapes, "cobertura_relleno": ...}.
    """
    full = [masks[ent_key(e)] for e in cut_ents]
    carved = carve(full)
    union = grid.empty()
    for m in full:
        union = m_or(union, m)
    pen_total = max(1, m_count(peninsula))
    cover = m_count(m_and(union, peninsula)) / pen_total
    shapes = []
    for e, m in zip(cut_ents, carved):
        d, area = mask_to_path(grid, m)
        if not d:
            drops.append({"corte": cid, "rel": e.get("rel"), "nombre": ent_name(e), "motivo": "sin geometría tras recortar a la costa" if not m_count(masks[ent_key(e)]) else "cubierta por otras entidades"})
            continue
        shapes.append((e, d))
    result = {"cobertura": round(cover, 4), "_shapes": shapes}
    if relleno:
        base = m_sub(iberia, union)
        if norte is not None:
            base = m_sub(base, norte)
        fill = m_open(grid, base, OPEN_CELLS)
        d, _ = mask_to_path(grid, fill)
        result["_relleno"] = d
        result["cobertura_relleno"] = round(m_count(m_and(m_or(union, fill), peninsula)) / pen_total, 4)
    return result


# ---------------------------------------------------------------- build


def load_box_transform() -> tuple[dict, int, int]:
    """(from_world affine, box width, box height) of simple.json: the box the municipality paths live in."""
    shapes = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))["shapes"]
    return shapes["from_world"], shapes["w"], shapes["h"]


def make_projector(tf: dict):
    pj = json.loads((WEB_DATA / "projection.json").read_text(encoding="utf-8"))
    proj = MapProjection(pj["min_x"], pj["max_y"], pj["margin"])

    def to_box(lon: float, lat: float) -> tuple[float, float]:
        x, y = proj(lon, lat, "main")  # "main": a relation as big as an empire must never fall into the Canarias inset
        return tf["s"] * x + tf["dx"], tf["s"] * y + tf["dy"]

    return to_box


def window_ring(win=WINDOW, step: float = 0.1):
    """The lon/lat window as a ring with a point every `step` degrees (the conic projection bends its edges)."""
    x0, y0, x1, y1 = win
    nx, ny = int((x1 - x0) / step) + 1, int((y1 - y0) / step) + 1
    ring = [(x0 + (x1 - x0) * i / nx, y0) for i in range(nx)]
    ring += [(x1, y0 + (y1 - y0) * j / ny) for j in range(ny)]
    ring += [(x1 - (x1 - x0) * i / nx, y1) for i in range(nx)]
    ring += [(x0, y1 - (y1 - y0) * j / ny) for j in range(ny)]
    return ring


def make_grid(to_box, cell: float = CELL) -> tuple[Grid, list[int]]:
    pts = [to_box(lon, lat) for lon, lat in window_ring()]
    x0 = math.floor(min(p[0] for p in pts)) - 1
    y0 = math.floor(min(p[1] for p in pts)) - 1
    x1 = math.ceil(max(p[0] for p in pts)) + 1
    y1 = math.ceil(max(p[1] for p in pts)) + 1
    grid = Grid(x0, y0, int((x1 - x0) / cell), int((y1 - y0) / cell), cell)
    return grid, raster_ring(grid, grid.to_cells(pts))


def raster_rings(grid: Grid, to_box, rings) -> list[int]:
    out = grid.empty()
    for ring in rings:
        out = m_or(out, raster_ring(grid, grid.to_cells([to_box(lon, lat) for lon, lat in ring])))
    return out


def relation_mask(grid: Grid, to_box, rec: dict, window) -> list[int]:
    m = raster_rings(grid, to_box, rec["outer"])
    if rec["inner"]:
        m = m_sub(m, raster_rings(grid, to_box, rec["inner"]))
    return m_and(m, window)


def polygons_mask(grid: Grid, to_box, polys, window) -> list[int]:
    """Mask of GeoJSON MultiPolygon coordinates (lon/lat): each polygon's exterior minus its holes, inside the window."""
    out = grid.empty()
    for poly in polys:
        m = raster_rings(grid, to_box, [poly[0]])
        if len(poly) > 1:
            m = m_sub(m, raster_rings(grid, to_box, poly[1:]))
        out = m_or(out, m)
    return m_and(out, window)


def lic_label(v: str) -> str:
    return {"CC-BY-4.0": "CC BY 4.0", "CC0-1.0": "CC0"}.get(v, v)


def load_trazado(rel: str) -> dict:
    """data/historia/<rel> -> {zona: feature}; every feature a MultiPolygon with an allowed licence and its source."""
    doc = json.loads((TRAZADOS_DIR / rel).read_text(encoding="utf-8"))
    out = {}
    for f in doc.get("features") or []:
        p = f.get("properties") or {}
        if f.get("geometry", {}).get("type") != "MultiPolygon" or not p.get("zona"):
            raise ValueError(f"{rel}: every feature needs a zona and a MultiPolygon")
        if p.get("licencia") not in CANON_ALLOWED:
            raise RuntimeError(f"{rel} {p['zona']}: licence {p.get('licencia')!r} not allowed (the licence filter is not relaxed)")
        if not (p.get("fuente") or {}).get("titulo") or not p.get("cambios"):
            raise ValueError(f"{rel} {p['zona']}: needs fuente.titulo and cambios (CC BY: source and changes)")
        out[p["zona"]] = f
    return out


def trazado_attribution(p: dict) -> str:
    """The credit of one traced map (source, author as given on Commons, licence, changes) as the site shows it."""
    f = p["fuente"]
    title = f["titulo"].removesuffix(".svg")
    s = (f"Zonas de la Guerra Civil: «{title}», de {f['autor']} (Atlas Abierto, {f['sitio']}), Wikimedia Commons, "
         f"{lic_label(f['licencia'])}. Cambios de este proyecto: {p['cambios']}.")
    m = p.get("provincia_1930")
    if m:
        s += (f" Límite provincial de 1930: {m['autor']}, «{m['titulo']}», {m['version']}, Zenodo doi:{m['doi']} "
              f"({lic_label(m['licencia'])}, a partir de SIANE, IGN).")
    return s + " Zonas aproximadas."


def trazado_credit(p: dict) -> str:
    """The short credit of one traced map for the attribution line (the panel shows trazado_attribution)."""
    f = p["fuente"]
    s = (f"Zonas de la Guerra Civil: «{f['titulo'].removesuffix('.svg')}», de {f['autor']} (Atlas Abierto), Wikimedia Commons, "
         f"{lic_label(f['licencia'])}, con cambios de este proyecto")
    m = p.get("provincia_1930")
    if m:
        s += f"; límite de Granada de 1930: mapSpainHist, {m['autor']}, {lic_label(m['licencia'])}"
    return s + "."


def display_name(ent: dict, rec: dict) -> str:
    return ent["nombre"] if ent.get("forzar_nombre") else (rec.get("name_es") or ent["nombre"])


def make_entity(ent: dict, rec: dict, d: str) -> dict:
    return {
        "rel": ent["rel"],
        "nombre": display_name(ent, rec),
        "linaje": ent["linaje"],
        "desde": rec["start"],
        "hasta": rec["end"],
        "aprox": bool(ent.get("sustituto")),
        "relleno": False,
        "licencia": rec["licencia"],
        "d": d,
    }


def assemble(doc: dict, interim: dict, grid: Grid, window, to_box) -> dict:
    """The historia.json document from the checked yaml, the interim and a grid."""
    rels = interim["relations"]
    land = interim["land"]
    peninsula = raster_rings(grid, to_box, land["peninsula"])
    islas = raster_rings(grid, to_box, land["islas"])
    francia = raster_rings(grid, to_box, land["francia"])
    iberia = m_and(m_or(peninsula, islas), window)
    peninsula = m_and(peninsula, window)
    land_clip = m_and(m_or(m_or(peninsula, islas), francia), window)

    # Masks per (relation, clipped?) once: a relation is reused by many cuts.
    raw_masks, clipped = {}, {}
    trazados, traced_masks, zonas_d, meta_trazados, qa = {}, {}, {}, {}, []

    def feature_of(ent):
        if ent["trazado"] not in trazados:
            trazados[ent["trazado"]] = load_trazado(ent["trazado"])
        feats = trazados[ent["trazado"]]
        if ent["zona"] not in feats:
            raise ValueError(f"{ent['trazado']} has no feature with zona {ent['zona']!r}")
        return feats[ent["zona"]]

    def mask_of(ent):
        if "trazado" in ent:
            k = ent_key(ent)
            if k not in traced_masks:
                feat = feature_of(ent)
                traced_masks[k] = m_and(polygons_mask(grid, to_box, feat["geometry"]["coordinates"], window), land_clip)
            return traced_masks[k]
        rid = ent["rel"]
        if rid not in raw_masks:
            raw_masks[rid] = relation_mask(grid, to_box, rels[str(rid)], window)
        if ent.get("sin_recorte"):
            return raw_masks[rid]
        if rid not in clipped:
            clipped[rid] = m_and(raw_masks[rid], land_clip)
        return clipped[rid]

    drops, cortes_out, dropped_cuts = [], [], []
    for c in doc["cortes"]:
        out = {k: c[k] for k in ("id", "year", "label", "titulo", "texto") if k in c}
        if c.get("fecha"):
            out["fecha"] = c["fecha"]
        if c.get("parcial"):
            out["parcial"] = c["parcial"]
        states = [("entidades", c["entidades"], c.get("relleno", False))]
        if c.get("antes"):
            states.insert(0, ("antes", c["antes"]["entidades"], False))
        norte = None
        if c.get("relleno") and c.get("relleno_hasta_lat"):
            lat = float(c["relleno_hasta_lat"])
            ring = [(-12.0 + 0.1 * i, lat) for i in range(int(18 / 0.1) + 1)] + [(6.0, 50.0), (-12.0, 50.0)]
            norte = raster_rings(grid, to_box, [ring])
        for state, ents, relleno in states:
            masks = {ent_key(e): mask_of(e) for e in ents}
            res = build_cut(grid, ents, masks, peninsula, iberia, relleno, drops, c["id"], norte)
            shapes = []
            for e, d in res["_shapes"]:
                if "trazado" not in e:
                    shapes.append(make_entity(e, rels[str(e["rel"])], d))
                    continue
                props = feature_of(e)["properties"]
                tkey = Path(e["trazado"]).stem
                ext = f"{tkey}/{e['zona']}"
                zonas_d[ext] = d
                meta_trazados.setdefault(tkey, {"titulo": props["fuente"]["titulo"].removesuffix(".svg"), "url": props["fuente"]["url"],
                                                "autor": props["fuente"]["autor"], "licencia": lic_label(props["fuente"]["licencia"]),
                                                "credito": trazado_credit(props), "atribucion": trazado_attribution(props)})
                shapes.append({"rel": None, "nombre": ent_name(e), "linaje": e["linaje"], "desde": None, "hasta": None,
                               "aprox": True, "relleno": False, "licencia": props["licencia"], "trazado": tkey, "ext": ext})
            traced = [e for e in ents if "trazado" in e]
            if traced:
                qa.append(trazado_qa(c["id"], traced, masks, feature_of, mask_of))
            for s, (e, _) in zip(shapes, res["_shapes"]):
                if e.get("sustituto"):
                    s["sustituto"] = e["sustituto"]
            if relleno and res.get("_relleno"):
                shapes.insert(0, {"rel": None, "nombre": RELLENO_NOMBRE, "linaje": "al-andalus", "desde": None, "hasta": None,
                                  "aprox": False, "relleno": True, "licencia": None, "d": res["_relleno"]})
            if state == "antes":
                out["antes"] = {"fecha": c["antes"]["fecha"], "cobertura": res["cobertura"], "entidades": shapes}
            else:
                out["cobertura"] = res["cobertura"]
                if relleno:
                    out["cobertura_relleno"] = res["cobertura_relleno"]
                out["entidades"] = shapes
        if not out["entidades"]:
            dropped_cuts.append({"corte": c["id"], "motivo": "ninguna entidad tiene geometría"})
            continue
        cortes_out.append(out)

    used = used_rel_ids(doc)
    lic = sorted({rels[str(r)]["licencia"] for r in used if str(r) in rels and rels[str(r)]["licencia"]}
                 | {e["licencia"] for c in cortes_out for e in c["entidades"] if e.get("trazado")})
    return {
        "meta": {
            "attribution": ATTRIBUTION,
            "ohm_credit": OHM_CREDIT,
            "licencia": "CC BY 4.0 y CC0" if "CC-BY-4.0" in lic else "CC0",
            "licencias_usadas": lic,
            "ign": any(rels[str(r)]["ign"] for r in used if str(r) in rels),
            "fuente": "OpenHistoricalMap",
            "origen": "ohm_historia",
            "snapshot": interim["snapshot"],
            "fetched": interim["fetched"],
            "aviso": "Límites aproximados",
            "box": {"w": 1000},
            "cell": grid.cell,
            "cortes_total": len(doc["cortes"]),
            "cortes_descartados": dropped_cuts,
            "descartes": drops,
            "linajes_nombres": LINAJE_NOMBRES,
            "trazados": meta_trazados,
            "trazados_qa": qa,
            "zonas_fichero": ZONAS_FILE,
        },
        "linajes": dict(LINAJE_COLORS),
        "cortes": cortes_out,
        "hitos": [dict(h) for h in doc.get("hitos") or []],
        "_zonas": zonas_d,
    }


def trazado_qa(cid, traced: list[dict], masks: dict, feature_of, mask_of) -> dict:
    """Zones of one cut against the clipped mask of the OHM outline they were cut from: the share of cells that differ
    (gaps or excess of the tracing) and the share where two zones overlap before carving (should both be about 0)."""
    rid = {feature_of(e)["properties"]["contorno"]["ohm_relacion"] for e in traced}
    if len(rid) != 1:
        return {"corte": cid, "contorno": sorted(rid), "diferencia": None, "solape": None}
    try:
        ref = mask_of({"rel": rid.pop()})
    except KeyError:  # the outline relation is not in the interim (no cut draws it)
        return {"corte": cid, "contorno": None, "diferencia": None, "solape": None}
    union, over = None, None
    for e in traced:
        m = masks[ent_key(e)]
        if union is None:
            union, over = m, [0] * len(m)
        else:
            over = m_or(over, m_and(union, m))
            union = m_or(union, m)
    total = max(1, m_count(ref))
    diff = m_count(m_sub(union, ref)) + m_count(m_sub(ref, union))
    return {"corte": cid, "contorno": feature_of(traced[0])["properties"]["contorno"]["ohm_relacion"],
            "diferencia": round(diff / total, 5), "solape": round(m_count(over) / total, 5)}


def build() -> None:
    doc = load_cortes()
    interim = load_interim("ohm_historia")
    missing = [r for r in used_rel_ids(doc) if str(r) not in interim["relations"]]
    if missing:
        raise RuntimeError(f"relations {missing} of cortes.yaml are not in the interim: run `process ohm_historia` (and `fetch --force` if new)")
    blocked = [(r, interim["relations"][str(r)]["bloqueadas"]) for r in used_rel_ids(doc) if interim["relations"][str(r)]["licencia"] is None]
    if blocked:
        raise RuntimeError(f"licence blocks the build (CC BY-SA, ODbL or unknown): {blocked}")
    assert set(LINAJE_COLORS) == set(LINAJES), "LINAJE_COLORS must list exactly the lineages of the source module"
    tf, box_w, box_h = load_box_transform()
    to_box = make_projector(tf)
    grid, window = make_grid(to_box)
    print(f"    grid {grid.w} x {grid.h} cells of {grid.cell} units")
    out = assemble(doc, interim, grid, window, to_box)
    out["meta"]["box"] = {"w": box_w, "h": box_h}
    zonas = out.pop("_zonas")
    write_web("historia.json", out)
    write_web(ZONAS_FILE, {"meta": {"licencia": "CC BY 4.0", "origen": "historia (trazado entities of cortes.yaml)",
                                    "atribucion": {k: v["atribucion"] for k, v in out["meta"]["trazados"].items()},
                                    "attribution": out["meta"]["attribution"]},
                           "d": zonas})
    for c in out["cortes"]:
        extra = f" (con relleno {c['cobertura_relleno']:.0%})" if "cobertura_relleno" in c else ""
        print(f"    cut {c['id']:2} {c['label']:10} {len(c['entidades']):2} shapes, peninsula covered {c['cobertura']:.0%}{extra}")
    for d in out["meta"]["descartes"]:
        print(f"    ! dropped {d}")
    for q in out["meta"]["trazados_qa"]:
        print(f"    traced zones of cut {q['corte']} vs OHM {q['contorno']}: {q['diferencia']:.2%} of cells differ, {q['solape']:.2%} overlap")


# ---------------------------------------------------------------- check (discovered by pipeline/check.py)


def check(web_dir: Path) -> list[tuple[str, str]]:
    """Checks of historia.json: cut count, entities, licences, size and coverage per cut."""
    path = Path(web_dir) / "historia.json"
    if not path.exists():
        return [("NOTE", "historia.json not built (uv run python -m pipeline build historia)")]
    raw = path.read_bytes()
    doc = json.loads(raw)
    zp = Path(web_dir) / ZONAS_FILE
    zraw = zp.read_bytes() if zp.exists() else None
    return check_doc(doc, len(raw), interim_path=INTERIM / "ohm_historia.json" if Path(web_dir).resolve() == WEB_DATA.resolve() else None,
                     zonas=json.loads(zraw) if zraw is not None else None, zonas_size=len(zraw or b""))


def check_doc(doc: dict, size: int, interim_path: Path | None = None, zonas: dict | None = None, zonas_size: int = 0) -> list[tuple[str, str]]:
    """`zonas` = historia_zonas.json (the paths of the trazado entities), None when that file does not exist."""
    res: list[tuple[str, str]] = []
    meta = doc.get("meta") or {}
    cuts = doc.get("cortes") or []
    colors = doc.get("linajes") or {}
    dropped = meta.get("cortes_descartados") or []
    total = meta.get("cortes_total")

    if total is not None and len(cuts) + len(dropped) == total:
        if dropped:
            why = "; ".join(f"cut {d.get('corte')}: {d.get('motivo')}" for d in dropped)
            res.append(("WARN", f"historia.json: {len(cuts)} cuts of {total} ({why})"))
        else:
            res.append(("PASS", f"historia.json: {len(cuts)} cuts"))
    else:
        res.append(("FAIL", f"historia.json: {len(cuts)} cuts + {len(dropped)} dropped do not add up to cortes_total {total}"))

    bad_fuente = [h.get("titulo") for h in doc.get("hitos") or [] if h.get("fuente") is not None
                  and not (isinstance(h["fuente"], str) and h["fuente"].startswith("https://"))]
    if bad_fuente:
        res.append(("FAIL", f"historia.json: hitos with a fuente that is not an https:// URL: {bad_fuente}"))

    bad_ent = []
    n_ent = n_ext = 0
    zd = (zonas or {}).get("d") or {}
    trazados = meta.get("trazados") or {}
    for c in cuts:
        states = [c.get("entidades") or []] + ([c["antes"]["entidades"]] if c.get("antes") else [])
        for ents in states:
            if not ents:
                bad_ent.append(f"cut {c.get('id')}: no entities")
            for e in ents:
                n_ent += 1
                if e.get("ext"):  # trazado: the path lives in historia_zonas.json, the credit in meta.trazados
                    n_ext += 1
                    if zonas is None:
                        bad_ent.append(f"cut {c.get('id')} {e.get('nombre')}: path in {ZONAS_FILE}, which is missing")
                    elif not (isinstance(zd.get(e["ext"]), str) and zd[e["ext"]].startswith("M")):
                        bad_ent.append(f"cut {c.get('id')} {e.get('nombre')}: no path {e['ext']!r} in {ZONAS_FILE}")
                    t = trazados.get(e.get("trazado")) or {}
                    if not (t.get("titulo") and t.get("autor") and t.get("licencia") and t.get("atribucion") and t.get("credito")):
                        bad_ent.append(f"cut {c.get('id')} {e.get('nombre')}: trazado {e.get('trazado')!r} without source, author, licence and credit")
                    if not e.get("aprox"):
                        bad_ent.append(f"cut {c.get('id')} {e.get('nombre')}: a traced zone must be marked aprox")
                elif not (isinstance(e.get("d"), str) and e["d"].startswith("M")):
                    bad_ent.append(f"cut {c.get('id')} {e.get('nombre')}: no path")
                if e.get("linaje") not in colors:
                    bad_ent.append(f"cut {c.get('id')} {e.get('nombre')}: linaje {e.get('linaje')!r} has no colour")
    res.append(("FAIL", f"historia.json: {len(bad_ent)} bad entities: {bad_ent[:4]}") if bad_ent else ("PASS", f"historia.json: {n_ent} entities, each with a path and a lineage colour"))

    lic_bad = sorted({str(e.get("licencia")) for c in cuts for e in (c.get("entidades") or []) + ((c.get("antes") or {}).get("entidades") or [])
                      if not e.get("relleno") and e.get("licencia") not in CANON_ALLOWED})
    if interim_path is not None and interim_path.exists():
        try:
            rels = json.loads(interim_path.read_text(encoding="utf-8"))["data"]["relations"]
            blocked = sorted({v for e_c in cuts for ent in (e_c.get("entidades") or []) + ((e_c.get("antes") or {}).get("entidades") or [])
                              if ent.get("rel") and str(ent["rel"]) in rels for v in rels[str(ent["rel"])]["bloqueadas"]})
            lic_bad = sorted(set(lic_bad) | set(blocked))
        except (OSError, KeyError, ValueError):
            res.append(("WARN", "historia.json: could not read the interim to re-check the licences"))
    if lic_bad:
        res.append(("FAIL", f"historia.json: licences not allowed or unknown in used ways: {lic_bad} (CC BY-SA, ODbL and unknown values are blocked)"))
    elif not meta.get("attribution"):
        res.append(("FAIL", "historia.json: no attribution text in meta"))
    else:
        res.append(("PASS", f"historia.json: licences {meta.get('licencias_usadas')} only; attribution present"))

    res.append(("FAIL" if size >= 1_000_000 else "PASS", f"historia.json: {size / 1e3:.0f} kB (limit 1000 kB, target {MAX_BYTES // 1000} kB)"))
    if size >= MAX_BYTES and size < 1_000_000:
        res.append(("WARN", f"historia.json: above the {MAX_BYTES // 1000} kB target"))
    if zonas is not None:
        res.append(("FAIL" if zonas_size >= 1_000_000 else "PASS",
                    f"{ZONAS_FILE}: {zonas_size / 1e3:.0f} kB, {len(zd)} paths for {n_ext} traced entities (limit 1000 kB, target {MAX_ZONAS_BYTES // 1000} kB)"))
        if MAX_ZONAS_BYTES <= zonas_size < 1_000_000:
            res.append(("WARN", f"{ZONAS_FILE}: above the {MAX_ZONAS_BYTES // 1000} kB target"))
    for q in meta.get("trazados_qa") or []:
        d, o = q.get("diferencia"), q.get("solape")
        if d is None or o is None:
            res.append(("WARN", f"historia.json: cut {q.get('corte')}: traced zones not compared with their outline"))
        else:
            res.append(("FAIL" if d > TRAZADO_MAX_DIFF or o > TRAZADO_MAX_DIFF else "PASS",
                        f"historia.json: cut {q.get('corte')}: traced zones vs OHM {q.get('contorno')}: {d:.2%} of cells differ, {o:.2%} overlap (limit {TRAZADO_MAX_DIFF:.0%})"))

    low = []
    for c in cuts:
        cov = c.get("cobertura_relleno", c.get("cobertura"))
        if cov is None:
            res.append(("FAIL", f"historia.json: cut {c.get('id')} has no coverage"))
            continue
        extra = f", without the fill {c['cobertura']:.1%}" if "cobertura_relleno" in c else ""
        note = f"cut {c['id']} ({c.get('label')}): covers {cov:.1%} of the peninsula land{extra}"
        if c.get("antes"):
            note += f"; the day before {c['antes'].get('cobertura', 0):.1%}"
        if cov < MIN_COVERAGE and not (c.get("parcial") and c.get("id") in PARCIAL_OK):
            low.append(note)
            res.append(("FAIL", f"historia.json: {note} (below {MIN_COVERAGE:.0%}, not marked parcial)"))
        else:
            res.append(("NOTE", f"historia.json: {note}" + (" [parcial: " + c["parcial"] + "]" if c.get("parcial") else "")))
    return res

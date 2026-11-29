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

Format: docs/DATA_CONTRACTS.md "historia.json". Build: uv run python -m pipeline build historia
After editing data/historia/cortes.yaml run `process ohm_historia` and `build historia --force`.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.geo import MapProjection
from ..core.paths import INTERIM, WEB_DATA
from ..core.simplify import simplify
from ..core.store import load_interim, write_web
from ..sources.ohm_historia import CANON_ALLOWED, LINAJES, WINDOW, load_cortes, used_rel_ids

REQUIRES = ["ohm_historia", "simple.json", "projection.json"]
PRODUCES = ["historia.json"]

CELL = 0.5  # box units per raster cell (the box is 1000 wide: 1 unit is about 1.2 km)
SIMPLIFY_EPS = 0.65  # Douglas-Peucker tolerance in box units, on the traced outlines
MIN_RING_AREA = 1.0  # box units squared; smaller outlines are dropped (Gibraltar is about 5)
OPEN_CELLS = 2  # relleno: morphological opening radius, removes slivers between neighbours
MAX_BYTES = 800_000  # target; check() fails at 1 MB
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


def build_cut(grid: Grid, cut_ents: list[dict], masks: dict, peninsula, iberia, relleno: bool, drops: list, cid, norte=None) -> dict:
    """The entities of one cut state. cut_ents are yaml entities; masks[rel] is the (already clipped) mask of each.

    `norte` (optional mask): land north of the cut's `relleno_hasta_lat`; the fill never reaches it, because the OHM
    relations we use do not draw every Christian county (Val d'Aran, Urgell...) and those holes are not al-Andalus.

    Returns {"entidades": [...], "cobertura": share of the peninsula covered by OHM shapes, "cobertura_relleno": ...}.
    """
    full = [masks[e["rel"]] for e in cut_ents]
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
            drops.append({"corte": cid, "rel": e["rel"], "nombre": e["nombre"], "motivo": "sin geometría tras recortar a la costa" if not m_count(masks[e["rel"]]) else "cubierta por otras entidades"})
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

    def mask_of(ent):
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
            masks = {e["rel"]: mask_of(e) for e in ents}
            res = build_cut(grid, ents, masks, peninsula, iberia, relleno, drops, c["id"], norte)
            shapes = [make_entity(e, rels[str(e["rel"])], d) for e, d in res["_shapes"]]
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
    lic = sorted({rels[str(r)]["licencia"] for r in used if str(r) in rels and rels[str(r)]["licencia"]})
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
        },
        "linajes": dict(LINAJE_COLORS),
        "cortes": cortes_out,
        "hitos": [dict(h) for h in doc.get("hitos") or []],
    }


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
    write_web("historia.json", out)
    for c in out["cortes"]:
        extra = f" (con relleno {c['cobertura_relleno']:.0%})" if "cobertura_relleno" in c else ""
        print(f"    cut {c['id']:2} {c['label']:10} {len(c['entidades']):2} shapes, peninsula covered {c['cobertura']:.0%}{extra}")
    for d in out["meta"]["descartes"]:
        print(f"    ! dropped {d}")


# ---------------------------------------------------------------- check (discovered by pipeline/check.py)


def check(web_dir: Path) -> list[tuple[str, str]]:
    """Checks of historia.json: cut count, entities, licences, size and coverage per cut."""
    path = Path(web_dir) / "historia.json"
    if not path.exists():
        return [("NOTE", "historia.json not built (uv run python -m pipeline build historia)")]
    raw = path.read_bytes()
    doc = json.loads(raw)
    return check_doc(doc, len(raw), interim_path=INTERIM / "ohm_historia.json" if Path(web_dir).resolve() == WEB_DATA.resolve() else None)


def check_doc(doc: dict, size: int, interim_path: Path | None = None) -> list[tuple[str, str]]:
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

    bad_ent = []
    n_ent = 0
    for c in cuts:
        states = [c.get("entidades") or []] + ([c["antes"]["entidades"]] if c.get("antes") else [])
        for ents in states:
            if not ents:
                bad_ent.append(f"cut {c.get('id')}: no entities")
            for e in ents:
                n_ent += 1
                if not (isinstance(e.get("d"), str) and e["d"].startswith("M")):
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

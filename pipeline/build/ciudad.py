"""ciudad/: the data of the city report page (web/ciudad.html#c=<code>), one file per city (web/data/ciudad/<code>.json).

Only Sevilla (INE 41091) has a page for now. The file is the companion of web/data/secciones/<code>.json and adds what that
file does not have:

* tourist housing per census section (INE experimental statistic "Viviendas turísticas", CC BY 4.0), in the SAME order as the
  sections of secciones/<code>.json (index i of `sections` is section i there; the code `c` is repeated to prove it);
* the bike lanes (ide.SEVILLA "Vías ciclistas", CC BY 4.0) as polylines and the bike stands (ide.SEVILLA "Aparcabicicletas",
  CC BY, the item says 4.0 and links 3.0) as points, both in the box coordinates of secciones/<code>.json (the SAME projection:
  `MapProjection` of projection.json, then `from_world` of simple.json), so they lie over the section paths;
* totals per district: km of lane, stands, hoops and tourist housing.

Tourist share. The INE table gives, per section, the tourist dwellings and the percentage they are of ALL dwellings of the section,
not the total. The total is implied: dwellings * 100 / percentage. A section with 0 tourist dwellings has no implied total, so every
share here (district, city) is computed as sum(tourist dwellings) / sum(implied total dwellings) over the sections that HAVE tourist
dwellings and a published percentage (`tourist.sections_used`). It is NOT a mean of percentages. It is an upper bound of the share
over the whole municipality (the dwellings of the sections without tourist housing are not in the denominator).

A district is found by the point-in-polygon test of the district paths of secciones/<code>.json (simplified paths: a segment next to a
border can land in the neighbour). Lane length is measured on the projected axes (the projection keeps areas, lengths drift by a
few tenths of a percent at this latitude). Only aggregates and public infrastructure; nothing about persons.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from ..core.geo import MapProjection
from ..core.store import WEB_DATA, atomic_write_text
from ..core.simplify import simplify
from ..sources import dera_hidrografia, ide_sevilla, ine_ipva, ine_sections
from .secciones import parse_path

REQUIRES = ["simple.json", "projection.json", "secciones/41091.json"]
PRODUCES = ["ciudad/index.json", "ciudad/41091.json"]

CITIES = ["41091"]  # cities that have a report page
BUS_CITIES = ["41091"]  # cities with bus data (ciudad_bus.py writes <code>-bus.json; the index says so, so the page asks only where it exists)
DIR_NAME = "ciudad"
STEP_KM = 0.02  # a lane segment is cut into pieces of at most 20 m, each given to the district that holds its midpoint
MAX_BYTES = 700_000
LANE_KM_RANGE = (195.0, 215.0)  # check: Sevilla's network in service is about 205 km
STANDS_RANGE = (540, 570)  # check: about 556 stands in service
WINDOWS = {"41091": (-6.12, 37.25, -5.78, 37.52)}  # lon/lat window read from DERA per city (generous; the clip is in box units)
BBOX_PAD = 0.5  # box units added around the city bbox (the page's viewBox adds 0.35) for the water clip
WATER_EPS = 0.006  # Douglas-Peucker tolerance in box units (about 5 m)
WATER_MIN_AREA = 0.0002  # box units^2 (about 15,000 m2): smaller ponds are dropped
BARRIO_EPS = 0.008  # about 7 m
N_BARRIOS = {"41091": 109}  # names in the layer (110 polygons: a barrio is in two pieces)
N_DISTRICTS = {"41091": 11}
BARRIO_SNAP = 0.06  # box units (about 55 m): a section centre that falls in no barrio takes the nearest one within this distance
# the barrio layer writes its names in capitals and without accents ("NERVION", "LEON XIII"): the page shows them with the written
# accent of each word. Word by word, whole words only; a word not in the table stays as the layer has it.
NAME_ACCENTS = {
    "ARBOL": "ÁRBOL", "ATLANTICO": "ATLÁNTICO", "BARTOLOME": "BARTOLOMÉ", "CANTABRICO": "CANTÁBRICO", "CONSOLACION": "CONSOLACIÓN",
    "GUADAIRA": "GUADAÍRA", "HELIOPOLIS": "HELIÓPOLIS", "HISPALIS": "HÍSPALIS", "JARDIN": "JARDÍN", "JERONIMO": "JERÓNIMO",
    "JOSE": "JOSÉ", "JULIAN": "JULIÁN", "LEON": "LEÓN", "LETANIAS": "LETANÍAS", "LINEA": "LÍNEA", "MARAÑON": "MARAÑÓN",
    "MARIA": "MARÍA", "MATIAS": "MATÍAS", "NICOLAS": "NICOLÁS", "ORDAS": "ORDÁS", "NERVION": "NERVIÓN", "PAJAROS": "PÁJAROS", "PIO": "PÍO", "POLICLINICO": "POLICLÍNICO",
    "POLIGONO": "POLÍGONO", "PRINCIPES": "PRÍNCIPES", "ROCIO": "ROCÍO", "ROMERIA": "ROMERÍA", "TARDON": "TARDÓN", "TORREJON": "TORREJÓN",
}


def accented(name: str) -> str:
    """The layer's capitalised name with the written accents of NAME_ACCENTS, word by word."""
    return re.sub(r"[A-ZÁÉÍÓÚÜÑ]+", lambda m: NAME_ACCENTS.get(m.group(0), m.group(0)), name)


SOURCES = [
    {"id": "ine_secciones", "data": "secciones censales y distritos", "source": "INE, Cartografía digitalizada de secciones censales 2026 (seccionado)",
     "license": "Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización."},
    {"id": "ine_viv_turisticas", "data": "viviendas turísticas y plazas por sección",
     "source": "INE, Viviendas turísticas, estadística experimental", "license": "CC BY 4.0. Fuente: INE, www.ine.es"},
    {"id": "ide_sevilla_carril_bici", "data": "carril bici", "source": "Ayuntamiento de Sevilla, ide.SEVILLA: Vías ciclistas de Sevilla (capa CarrilBici_Eje)",
     "license": "CC BY 4.0 (Reconocimiento 4.0 Internacional). Fuente: Delineación de IDE.Sevilla, Ayuntamiento de Sevilla."},
    {"id": "ide_sevilla_aparcabicis", "data": "aparcabicis", "source": "Ayuntamiento de Sevilla, ide.SEVILLA: Aparcabicicletas",
     "license": "CC BY (Reconocimiento): la ficha del Ayuntamiento dice 4.0 y enlaza la versión 3.0. Fuente: Ayuntamiento de Sevilla."},
    {"id": "dera_hidrografia", "data": "río, dársena y canales (agua)", "source": dera_hidrografia.ATTRIBUTION["source"],
     "license": dera_hidrografia.ATTRIBUTION["license"]},
    {"id": "ide_sevilla_barrios", "data": "barrios", "source": "Ayuntamiento de Sevilla, ide.SEVILLA: Barrios de Sevilla (capa Barrios_de_Sevilla)",
     "license": "CC BY 4.0 (Reconocimiento 4.0 Internacional). Fuente: Gerencia de Urbanismo, Ayuntamiento de Sevilla, ide.SEVILLA. Cambios de este proyecto: polígonos unidos por nombre y simplificados, nombres con tildes."},
    {"id": "ine_ipva", "data": "subida del alquiler por distrito", "source": "INE, Índice de Precios de Vivienda en Alquiler (IPVA), tabla 59061 por distritos",
     "license": "Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización."},
]
BARRIO_NOTE = ("El barrio de una sección es el barrio en el que cae el centro de la sección; los barrios no son una unidad de datos y ningún indicador "
               "se agrega por barrio. La capa del Ayuntamiento trae 110 polígonos para 109 nombres: un barrio viene en dos piezas y se unen por nombre.")
RENT_NOTE = ("Base 2015 = 100: cada distrito se compara con él mismo en 2015. No son euros.")
TOURIST_NOTE = ("El INE da, por sección, las viviendas turísticas y el porcentaje que suponen sobre todas las viviendas de la sección. "
                "El total de viviendas se deduce de ese porcentaje, así que solo existe en las secciones con viviendas turísticas: el peso de un "
                "distrito o de la ciudad es viviendas turísticas entre viviendas totales de esas secciones, no una media de porcentajes, y es "
                "un máximo respecto a todo el municipio. Una sección sin viviendas turísticas vale 0; una protegida por secreto estadístico "
                "o ausente de la tabla no tiene dato.")

# ---------------------------------------------------------------- pure functions


def tourist_row(stat: dict | None) -> list | None:
    """[dwellings, places, percentage, implied total dwellings] of one section, or None when the table has no row for it.

    The implied total only exists with dwellings > 0 and a percentage > 0."""
    if not stat or stat.get("tourist_dwellings") is None:
        return None
    dw, pl, pct = stat["tourist_dwellings"], stat.get("tourist_places"), stat.get("tourist_pct")
    total = int(round(dw * 100.0 / pct)) if dw and pct else None
    return [int(dw), None if pl is None else int(pl), None if pct is None else round(pct, 2), total]


def tourist_share(rows: list) -> dict:
    """Share of tourist dwellings over total dwellings for rows from `tourist_row` (None rows are skipped).

    sum(dwellings) / sum(implied total) over the rows that have an implied total; `places` and `dwellings_all` count every row."""
    used = [r for r in rows if r and r[3]]
    dw_used, total = sum(r[0] for r in used), sum(r[3] for r in used)
    return {"dwellings": sum(r[0] for r in rows if r), "places": sum(r[1] or 0 for r in rows if r), "dwellings_total_implied": total,
            "sections_used": len(used), "share_pct": round(dw_used * 100.0 / total, 2) if total else None}


def point_in_rings(x: float, y: float, rings: list) -> bool:
    """Even-odd test of (x, y) against a list of rings [(x, y), ...]."""
    inside = False
    for r in rings:
        j = len(r) - 1
        for i in range(len(r)):
            xi, yi = r[i]
            xj, yj = r[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
    return inside


class Districts:
    """District lookup by the district paths of secciones/<code>.json ({id: {"path": "M x y L ..."}})."""

    def __init__(self, districts: dict):
        self.rings = {k: parse_path(v["path"]) for k, v in districts.items()}
        self.bbox = {k: (min(p[0] for r in rs for p in r), min(p[1] for r in rs for p in r),
                         max(p[0] for r in rs for p in r), max(p[1] for r in rs for p in r)) for k, rs in self.rings.items() if rs}

    def of(self, x: float, y: float) -> str | None:
        for k, b in self.bbox.items():
            if b[0] <= x <= b[2] and b[1] <= y <= b[3] and point_in_rings(x, y, self.rings[k]):
                return k
        return None


def lane_km_by_district(lines: list, districts: Districts, s: float) -> tuple[dict, float]:
    """({district: km}, km outside every district). `lines` hold box coordinates, `s` = box units per km."""
    km = {k: 0.0 for k in districts.rings}
    outside = 0.0
    for line in lines:
        for (ax, ay), (bx, by) in zip(line, line[1:]):
            seg = math.hypot(bx - ax, by - ay) / s
            if seg <= 0:
                continue
            n = max(1, math.ceil(seg / STEP_KM))
            for i in range(n):
                t = (i + 0.5) / n
                d = districts.of(ax + (bx - ax) * t, ay + (by - ay) * t)
                if d:
                    km[d] += seg / n
                else:
                    outside += seg / n
    return km, outside


def stands_by_district(points: list, districts: Districts) -> tuple[dict, dict, int]:
    """({district: stands}, {district: hoops}, stands outside) for points [(x, y, hoops)]."""
    stands = {k: 0 for k in districts.rings}
    hoops = {k: 0 for k in districts.rings}
    outside = 0
    for x, y, h in points:
        d = districts.of(x, y)
        if d:
            stands[d] += 1
            hoops[d] += h
        else:
            outside += 1
    return stands, hoops, outside


def make_projector(pj: dict, from_world: dict):
    """lon/lat -> box coordinates, the projection of secciones.py (MapProjection, then from_world of simple.json)."""
    proj = MapProjection(pj["min_x"], pj["max_y"], pj["margin"])
    s, dx, dy = from_world["s"], from_world["dx"], from_world["dy"]

    def to_box(lon: float, lat: float) -> tuple[float, float]:
        x, y = proj(lon, lat, "main")
        return s * x + dx, s * y + dy

    return to_box


def clip_ring(ring: list, x0: float, y0: float, x1: float, y1: float) -> list:
    """Sutherland-Hodgman clip of a closed ring (no repeated end point) to the rectangle."""
    def cut(pts, inside, inter):
        out = []
        for i, b in enumerate(pts):
            a = pts[i - 1]
            if inside(b):
                if not inside(a):
                    out.append(inter(a, b))
                out.append(b)
            elif inside(a):
                out.append(inter(a, b))
        return out
    ix = lambda xv: (lambda a, b: (xv, a[1] + (b[1] - a[1]) * (xv - a[0]) / (b[0] - a[0])))
    iy = lambda yv: (lambda a, b: (a[0] + (b[0] - a[0]) * (yv - a[1]) / (b[1] - a[1]), yv))
    pts = list(ring)
    for inside, inter in ((lambda p: p[0] >= x0, ix(x0)), (lambda p: p[0] <= x1, ix(x1)), (lambda p: p[1] >= y0, iy(y0)), (lambda p: p[1] <= y1, iy(y1))):
        if not pts:
            break
        pts = cut(pts, inside, inter)
    return pts


def ring_area_signed(pts) -> float:
    return sum(pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1] for i in range(len(pts))) / 2


def ring_centroid(pts) -> tuple[float, float]:
    """Area centroid of a ring; the mean of the points when the ring is degenerate."""
    a = ring_area_signed(pts)
    if abs(a) < 1e-12:
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    cx = cy = 0.0
    for i in range(len(pts)):
        (x0, y0), (x1, y1) = pts[i - 1], pts[i]
        w = x0 * y1 - x1 * y0
        cx, cy = cx + (x0 + x1) * w, cy + (y0 + y1) * w
    return cx / (6 * a), cy / (6 * a)


def simplify_ring(ring: list, eps: float) -> list:
    """Douglas-Peucker on a closed ring (no repeated end point); [] if fewer than 3 points are left."""
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring = ring[:-1]
    if len(ring) < 3:
        return []
    out = simplify(ring + [ring[0]], eps)[:-1]
    return out if len(out) >= 3 else []


def rings_path(rings: list) -> str:
    """'M x y L x y ... Z' with coordinates rounded to 2 decimals like the lanes; one subpath per ring (fill even-odd)."""
    return "".join("M" + "L".join(f"{_r(x):g} {_r(y):g}" for x, y in r) + "Z" for r in rings)


def water_path(rings_lonlat: list, to_box, bbox: list) -> tuple[str, int]:
    """(SVG path, rings kept) of the DERA water rings projected to box units, clipped to the city bbox plus BBOX_PAD, simplified.

    Rings whose clipped area is under WATER_MIN_AREA are dropped (ponds, tanks); a hole is a ring of its own (fill even-odd)."""
    x0, y0, x1, y1 = bbox[0] - BBOX_PAD, bbox[1] - BBOX_PAD, bbox[2] + BBOX_PAD, bbox[3] + BBOX_PAD
    kept = []
    for ring in rings_lonlat:
        pts = clip_ring([to_box(lon, lat) for lon, lat in ring[:-1]], x0, y0, x1, y1)
        pts = simplify_ring(pts, WATER_EPS) if len(pts) >= 3 else []
        if pts and abs(ring_area_signed(pts)) >= WATER_MIN_AREA:
            kept.append(pts)
    return rings_path(kept), len(kept)


def barrio_paths(barrios: dict, to_box) -> dict[str, list]:
    """{name: [simplified ring in box units, ...]} from `ide_sevilla.merge_by_name`."""
    out = {}
    for name, rings in barrios.items():
        rs = [simplify_ring([to_box(lon, lat) for lon, lat in r], BARRIO_EPS) for r in rings]
        out[name] = [r for r in rs if r]
    return out


def barrio_district(rings: list, districts: "Districts") -> str | None:
    """District that holds the centroid of the biggest ring of the barrio (a barrio of two pieces is placed by its larger one)."""
    big = max(rings, key=lambda r: abs(ring_area_signed(r)))
    return districts.of(*ring_centroid(big))


class Barrios:
    """Barrio lookup by point: {name: rings} in box units, in the order of `names`."""

    def __init__(self, rings_by_name: dict):
        self.names = sorted(rings_by_name)
        self.rings = [rings_by_name[n] for n in self.names]
        self.bbox = [(min(p[0] for r in rs for p in r), min(p[1] for r in rs for p in r),
                      max(p[0] for r in rs for p in r), max(p[1] for r in rs for p in r)) for rs in self.rings]

    def of(self, x: float, y: float, snap: float = 0.0) -> tuple[int | None, bool]:
        """(barrio index, snapped). With snap > 0 a point in no barrio takes the nearest vertex-edge within `snap` box units."""
        for i, b in enumerate(self.bbox):
            if b[0] <= x <= b[2] and b[1] <= y <= b[3] and point_in_rings(x, y, self.rings[i]):
                return i, False
        if snap > 0:
            best, bi = snap, None
            for i, rs in enumerate(self.rings):
                for r in rs:
                    for k in range(len(r)):
                        d = _seg_dist(x, y, r[k - 1], r[k])
                        if d < best:
                            best, bi = d, i
            if bi is not None:
                return bi, True
        return None, False


def _seg_dist(px, py, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - a[0] - t * dx, py - a[1] - t * dy)


def section_barrios(sections: list, barrios: Barrios, snap: float = BARRIO_SNAP) -> tuple[list, int]:
    """([barrio index or None per section], sections placed by snapping). The point is the area centroid of the section's biggest ring."""
    out, snapped = [], 0
    for s in sections:
        rings = parse_path(s["p"])
        if not rings:
            out.append(None)
            continue
        big = max(rings, key=lambda r: abs(ring_area_signed(r)))
        i, sn = barrios.of(*ring_centroid(big), snap=snap)
        out.append(i)
        snapped += sn
    return out, snapped


def rent_row(district: dict | None, year: str) -> dict | None:
    """{year, index, rise, annual} of one district from `ine_ipva.parse_districts`. `rise` = how much the index of `year` is over 2015 (index - 100)."""
    idx = ((district or {}).get("index") or {}).get(year)
    if idx is None:
        return None
    return {"year": int(year), "index": idx, "rise": ine_ipva.rise_since_base(district["index"], year), "annual": (district.get("variation") or {}).get(year)}


def rent_year(rent: dict) -> str | None:
    """Latest year for which every district has an index."""
    sets = [{y for y, v in (d.get("index") or {}).items() if v is not None} for d in rent.values()]
    common = set.intersection(*sets) if sets else set()
    return max(common) if common else None


def _r(v: float) -> float:
    return round(v, 2)


def build_city(code: str, sec_doc: dict, stats: dict, to_box, s: float, lanes: dict, parking: dict,
               water: list | None = None, barrios: dict | None = None, rent: dict | None = None) -> dict:
    """The document of one city. `sec_doc` = secciones/<code>.json, `stats` = ine_sections.load_section_stats, `lanes` / `parking`
    = ide_sevilla.read_bike_lanes / read_bike_parking."""
    districts = Districts(sec_doc["districts"])
    secs = sec_doc["sections"]
    rows = [tourist_row(stats["sections"].get(x["c"])) for x in secs]
    lines = [[to_box(lon, lat) for lon, lat in line] for line in lanes["lines"]]
    points = [(*to_box(lon, lat), h) for lon, lat, h in parking["points"]]
    km, km_out = lane_km_by_district(lines, districts, s)
    stands, hoops, stands_out = stands_by_district(points, districts)
    ryear = rent_year(rent) if rent else None
    dist = {}
    for d in sorted(sec_doc["districts"]):
        mine = [r for x, r in zip(secs, rows) if x["d"][5:] == d]
        dist[d] = {"lane_km": round(km[d], 2), "stands": stands[d], "hoops": hoops[d], "tourist": tourist_share(mine)}
        if ryear:
            dist[d]["rent"] = rent_row(rent.get(code + d), ryear)
    extra, city_extra = {}, {}
    if water is not None:
        wp, wn = water_path(water, to_box, sec_doc["bbox"])
        extra["water"] = wp
        city_extra["water_rings"] = wn
    if barrios is not None:
        bp = barrio_paths(barrios["barrios"], to_box)
        bar = Barrios(bp)
        bd = [barrio_district(rs, Districts(sec_doc["districts"])) for rs in bar.rings]
        extra["barrios"] = [{"name": accented(n), "district": d, "path": rings_path(rs)} for n, d, rs in zip(bar.names, bd, bar.rings)]
        idx, snapped = section_barrios(secs, bar)
        extra["_section_barrio"] = idx
        city_extra.update({"barrios": len(bar.names), "barrio_polygons": barrios["polygons"], "sections_without_barrio": sum(i is None for i in idx),
                           "sections_barrio_snapped": snapped})
    km_total = sum(km.values())
    return {
        "code": code,
        "sections": [{"c": x["c"], "t": r, **({"b": b} if b is not None else {})} for x, r, b in zip(secs, rows, extra.pop("_section_barrio", [None] * len(secs)))],
        "lanes": [[_r(v) for p in line for v in p] for line in lines],
        "parking": [[_r(x), _r(y), h] for x, y, h in points],
        "districts": dist,
        **extra,
        "city": {
            "lane_km": round(km_total + km_out, 2), "lane_km_districts": round(km_total, 2), "lane_km_outside": round(km_out, 2), "lane_segments": len(lines),
            "stands": sum(stands.values()) + stands_out, "stands_districts": sum(stands.values()), "stands_outside": stands_out,
            "hoops": sum(h for _, _, h in points), "hoops_districts": sum(hoops.values()),
            "tourist": tourist_share(rows), "tourist_sections_with_row": sum(r is not None for r in rows),
            "tourist_sections_with_pct": sum(bool(r) and r[2] is not None for r in rows),
            **city_extra,
        },
        "meta": {
            "sources": SOURCES,
            "dates": {"tourist": stats["vintage"].get(ine_sections.TOURIST), "lanes": (lanes["layer"].get("data_last_edit_date") or "")[:10] or None,
                      "parking": (parking["layer"].get("data_last_edit_date") or "")[:10] or None,
                      **({"barrios": (barrios["layer"].get("data_last_edit_date") or "")[:10] or None} if barrios else {}),
                      **({"rent": int(ryear)} if ryear else {})},
            "tourist_note": TOURIST_NOTE,
            **({"barrio_note": BARRIO_NOTE} if barrios else {}),
            **({"rent_note": RENT_NOTE} if ryear else {}),
            "cities_with_page": [{"code": c, "name": sec_doc["name"]} for c in CITIES if c == code],
        },
    }


# ---------------------------------------------------------------- build


def build() -> None:
    pj = json.loads((WEB_DATA / "projection.json").read_text(encoding="utf-8"))
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    fw = simple["shapes"]["from_world"]
    to_box = make_projector(pj, fw)
    lanes, parking, barrios = ide_sevilla.read_bike_lanes(), ide_sevilla.read_bike_parking(), ide_sevilla.read_barrios()
    rent = ine_ipva.read_districts()
    cities = []
    for code in CITIES:
        sec_doc = json.loads((WEB_DATA / "secciones" / f"{code}.json").read_text(encoding="utf-8"))
        stats = ine_sections.load_section_stats({code})
        water = dera_hidrografia.read_water_rings(*WINDOWS[code])
        doc = build_city(code, sec_doc, stats, to_box, fw["s"], lanes, parking, water, barrios, rent)
        doc["meta"]["cities_with_page"] = [{"code": c, "name": sec_doc["name"] if c == code else c} for c in CITIES]
        text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        if len(text.encode()) > MAX_BYTES:
            raise RuntimeError(f"ciudad/{code}.json is {len(text.encode()) / 1e3:.0f} kB, over the {MAX_BYTES / 1e3:.0f} kB limit")
        atomic_write_text(WEB_DATA / DIR_NAME / f"{code}.json", text)
        c = doc["city"]
        print(f"    → web/data/{DIR_NAME}/{code}.json ({len(text.encode()) / 1e3:.0f} kB, {len(doc['sections'])} sections, "
              f"{c['lane_km']} km of lane, {c['stands']} stands, tourist share {c['tourist']['share_pct']} %)")
        cities.append({"code": code, "name": sec_doc["name"], "file": f"{code}.json", **({"bus": f"{code}-bus.json"} if code in BUS_CITIES else {})})
    atomic_write_text(WEB_DATA / DIR_NAME / "index.json", json.dumps({"cities": cities}, separators=(",", ":"), ensure_ascii=False))


# ---------------------------------------------------------------- check


def check_layers(doc: dict, sec_doc: dict | None, rent_csv: dict | None) -> list[tuple[str, str]]:
    """Checks of water, barrios and rent. `rent_csv` = ine_ipva.parse_districts of the raw table 59061 (None when it is not on disk)."""
    out = []
    ok = lambda c, m: out.append(("PASS" if c else "FAIL", m))
    code = doc.get("code")
    secs = doc.get("sections") or []
    water = doc.get("water") or ""
    wr = parse_path(water) if water else []
    bb = (sec_doc or {}).get("bbox")
    inside = bool(bb) and all(bb[0] - BBOX_PAD - 0.01 <= x <= bb[2] + BBOX_PAD + 0.01 and bb[1] - BBOX_PAD - 0.01 <= y <= bb[3] + BBOX_PAD + 0.01 for r in wr for x, y in r)
    ok(len(wr) > 0 and inside, f"ciudad/{code}: water has {len(wr)} rings, all inside the city box (plus {BBOX_PAD} units of margin)")
    bar = doc.get("barrios") or []
    names = [b.get("name") for b in bar]
    ok(len(names) == len(set(names)) == N_BARRIOS.get(code, -1), f"ciudad/{code}: {len(names)} barrio names (expected {N_BARRIOS.get(code)}), each once")
    ok(bool(bar) and all(b.get("district") in (doc.get("districts") or {}) and b.get("path") for b in bar),
       f"ciudad/{code}: the centroid of every barrio falls inside one district")
    nob = sum(1 for x in secs if "b" not in x)
    bad_b = [x["c"] for x in secs if "b" in x and not (isinstance(x["b"], int) and 0 <= x["b"] < len(bar))]
    city = doc.get("city") or {}
    ok(not bad_b and nob == city.get("sections_without_barrio") and nob <= 0.01 * max(len(secs), 1),
       f"ciudad/{code}: every section has a barrio ({nob} without one, counted as {city.get('sections_without_barrio')}; {city.get('sections_barrio_snapped')} placed by snapping)")
    dists = doc.get("districts") or {}
    rents = {d: v.get("rent") for d, v in dists.items()}
    ok(len(dists) == N_DISTRICTS.get(code, -1) and all(r and r.get("index") is not None and r.get("rise") is not None and r.get("annual") is not None for r in rents.values()),
       f"ciudad/{code}: rent (IPVA) present for the {len(dists)} districts, with index, rise and annual change")
    if rent_csv is None:
        out.append(("WARN", f"ciudad/{code}: raw INE table 59061 is not on disk, rent values not compared with it"))
    else:
        year = str((next(iter(rents.values())) or {}).get("year"))
        bad = []
        for d, r in rents.items():
            row = rent_csv.get(code + d) or {}
            if not r or (row.get("index") or {}).get(year) != r["index"] or (row.get("variation") or {}).get(year) != r["annual"] \
                    or ine_ipva.rise_since_base(row.get("index"), year) != r["rise"]:
                bad.append(d)
        ok(not bad, f"ciudad/{code}: rent of every district equals INE table 59061 for {year} (differs: {bad})")
    return out


def check_doc(doc: dict, sec_doc: dict | None, rent_csv: dict | None = None) -> list[tuple[str, str]]:
    out = []
    ok = lambda c, m: out.append(("PASS" if c else "FAIL", m))
    code = doc.get("code")
    secs = doc.get("sections") or []
    if sec_doc is not None:
        same = [x["c"] for x in secs] == [x["c"] for x in sec_doc["sections"]]
        ok(len(secs) == len(sec_doc["sections"]) and same,
           f"ciudad/{code}: {len(secs)} sections, the same codes in the same order as secciones/{code}.json ({len(sec_doc['sections'])})")
        ok(set(doc.get("districts", {})) == set(sec_doc["districts"]), f"ciudad/{code}: the same districts as secciones/{code}.json")
    c = doc.get("city") or {}
    ok(LANE_KM_RANGE[0] <= c.get("lane_km", 0) <= LANE_KM_RANGE[1], f"ciudad/{code}: {c.get('lane_km')} km of lane (expected {LANE_KM_RANGE[0]:.0f} to {LANE_KM_RANGE[1]:.0f})")
    ok(STANDS_RANGE[0] <= c.get("stands", 0) <= STANDS_RANGE[1], f"ciudad/{code}: {c.get('stands')} stands in service (expected {STANDS_RANGE[0]} to {STANDS_RANGE[1]})")
    dsum = sum(d["lane_km"] for d in doc.get("districts", {}).values())
    ok(abs(dsum - c.get("lane_km_districts", -1)) < 0.05 and abs(dsum + c.get("lane_km_outside", 0) - c.get("lane_km", -1)) < 0.05,
       f"ciudad/{code}: the km of lane of the districts ({dsum:.1f}) plus the km outside them make the city's {c.get('lane_km')}")
    ssum = sum(d["stands"] for d in doc.get("districts", {}).values())
    ok(ssum + c.get("stands_outside", 0) == c.get("stands"), f"ciudad/{code}: the stands of the districts ({ssum}) plus those outside them make the city's {c.get('stands')}")
    meta = doc.get("meta") or {}
    ok(len(meta.get("sources") or []) >= (7 if "water" in doc else 4) and all(x.get("source") and x.get("license") for x in meta["sources"]), f"ciudad/{code}: every source has a name and a licence")
    ok(bool(meta.get("cities_with_page")), f"ciudad/{code}: meta lists the cities with a page")
    bad_t = [x["c"] for x in secs if x["t"] is not None and (x["t"][0] < 0 or (x["t"][2] is not None and not 0 <= x["t"][2] <= 100))]
    ok(not bad_t, f"ciudad/{code}: tourist values in range ({len(bad_t)} outside)")
    share = (c.get("tourist") or {}).get("share_pct")
    ok(share is not None and 0 < share < 30, f"ciudad/{code}: tourist share {share} % (sum of dwellings over sum of implied total dwellings)")
    if "water" in doc or "barrios" in doc:
        out += check_layers(doc, sec_doc, rent_csv)
    return out


def check(web_dir) -> list[tuple[str, str]]:
    d = Path(web_dir) / DIR_NAME
    if not d.is_dir():
        return []
    out = []
    try:
        listed = [e["code"] for e in json.loads((d / "index.json").read_text(encoding="utf-8"))["cities"]]
    except (OSError, ValueError, KeyError):
        listed = None
    out.append(("PASS" if listed == CITIES else "FAIL", f"ciudad/index.json lists the cities with a page ({listed})"))
    for code in CITIES:
        p = d / f"{code}.json"
        try:
            size = p.stat().st_size
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out.append(("FAIL", f"ciudad/{code}.json is missing or invalid JSON"))
            continue
        try:
            sec_doc = json.loads((Path(web_dir) / "secciones" / f"{code}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            sec_doc = None
            out.append(("WARN", f"ciudad/{code}: secciones/{code}.json is missing, cannot compare sections"))
        out.append(("PASS" if size < MAX_BYTES else "FAIL", f"ciudad/{code}.json: {size / 1e3:.0f} kB (limit {MAX_BYTES / 1e3:.0f} kB)"))
        raw = ine_ipva.IneIpva().raw_dir / f"{ine_ipva.DISTRICT_TABLE}.csv"
        try:
            rent_csv = ine_ipva.read_districts(path=raw) if raw.exists() else None
        except (OSError, ValueError):
            rent_csv = None
        out += check_doc(doc, sec_doc, rent_csv)
    return out

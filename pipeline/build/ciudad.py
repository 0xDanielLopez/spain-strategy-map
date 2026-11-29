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
from pathlib import Path

from ..core.geo import MapProjection
from ..core.store import WEB_DATA, atomic_write_text
from ..sources import ide_sevilla, ine_sections
from .secciones import parse_path

REQUIRES = ["simple.json", "projection.json", "secciones/41091.json"]
PRODUCES = ["ciudad/index.json", "ciudad/41091.json"]

CITIES = ["41091"]  # cities that have a report page
DIR_NAME = "ciudad"
STEP_KM = 0.02  # a lane segment is cut into pieces of at most 20 m, each given to the district that holds its midpoint
MAX_BYTES = 700_000
LANE_KM_RANGE = (195.0, 215.0)  # check: Sevilla's network in service is about 205 km
STANDS_RANGE = (540, 570)  # check: about 556 stands in service

SOURCES = [
    {"id": "ine_secciones", "data": "secciones censales y distritos", "source": "INE, Cartografía digitalizada de secciones censales 2026 (seccionado)",
     "license": "Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización."},
    {"id": "ine_viv_turisticas", "data": "viviendas turísticas y plazas por sección",
     "source": "INE, Viviendas turísticas, estadística experimental", "license": "CC BY 4.0. Fuente: INE, www.ine.es"},
    {"id": "ide_sevilla_carril_bici", "data": "carril bici", "source": "Ayuntamiento de Sevilla, ide.SEVILLA: Vías ciclistas de Sevilla (capa CarrilBici_Eje)",
     "license": "CC BY 4.0 (Reconocimiento 4.0 Internacional). Fuente: Delineación de IDE.Sevilla, Ayuntamiento de Sevilla."},
    {"id": "ide_sevilla_aparcabicis", "data": "aparcabicis", "source": "Ayuntamiento de Sevilla, ide.SEVILLA: Aparcabicicletas",
     "license": "CC BY (Reconocimiento): la ficha del Ayuntamiento dice 4.0 y enlaza la versión 3.0. Fuente: Ayuntamiento de Sevilla."},
]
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


def _r(v: float) -> float:
    return round(v, 2)


def build_city(code: str, sec_doc: dict, stats: dict, to_box, s: float, lanes: dict, parking: dict) -> dict:
    """The document of one city. `sec_doc` = secciones/<code>.json, `stats` = ine_sections.load_section_stats, `lanes` / `parking`
    = ide_sevilla.read_bike_lanes / read_bike_parking."""
    districts = Districts(sec_doc["districts"])
    secs = sec_doc["sections"]
    rows = [tourist_row(stats["sections"].get(x["c"])) for x in secs]
    lines = [[to_box(lon, lat) for lon, lat in line] for line in lanes["lines"]]
    points = [(*to_box(lon, lat), h) for lon, lat, h in parking["points"]]
    km, km_out = lane_km_by_district(lines, districts, s)
    stands, hoops, stands_out = stands_by_district(points, districts)
    dist = {}
    for d in sorted(sec_doc["districts"]):
        mine = [r for x, r in zip(secs, rows) if x["d"][5:] == d]
        dist[d] = {"lane_km": round(km[d], 2), "stands": stands[d], "hoops": hoops[d], "tourist": tourist_share(mine)}
    km_total = sum(km.values())
    return {
        "code": code,
        "sections": [{"c": x["c"], "t": r} for x, r in zip(secs, rows)],
        "lanes": [[_r(v) for p in line for v in p] for line in lines],
        "parking": [[_r(x), _r(y), h] for x, y, h in points],
        "districts": dist,
        "city": {
            "lane_km": round(km_total + km_out, 2), "lane_km_districts": round(km_total, 2), "lane_km_outside": round(km_out, 2), "lane_segments": len(lines),
            "stands": sum(stands.values()) + stands_out, "stands_districts": sum(stands.values()), "stands_outside": stands_out,
            "hoops": sum(h for _, _, h in points), "hoops_districts": sum(hoops.values()),
            "tourist": tourist_share(rows), "tourist_sections_with_row": sum(r is not None for r in rows),
            "tourist_sections_with_pct": sum(bool(r) and r[2] is not None for r in rows),
        },
        "meta": {
            "sources": SOURCES,
            "dates": {"tourist": stats["vintage"].get(ine_sections.TOURIST), "lanes": (lanes["layer"].get("data_last_edit_date") or "")[:10] or None,
                      "parking": (parking["layer"].get("data_last_edit_date") or "")[:10] or None},
            "tourist_note": TOURIST_NOTE,
            "cities_with_page": [{"code": c, "name": sec_doc["name"]} for c in CITIES if c == code],
        },
    }


# ---------------------------------------------------------------- build


def build() -> None:
    pj = json.loads((WEB_DATA / "projection.json").read_text(encoding="utf-8"))
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    fw = simple["shapes"]["from_world"]
    to_box = make_projector(pj, fw)
    lanes, parking = ide_sevilla.read_bike_lanes(), ide_sevilla.read_bike_parking()
    cities = []
    for code in CITIES:
        sec_doc = json.loads((WEB_DATA / "secciones" / f"{code}.json").read_text(encoding="utf-8"))
        stats = ine_sections.load_section_stats({code})
        doc = build_city(code, sec_doc, stats, to_box, fw["s"], lanes, parking)
        doc["meta"]["cities_with_page"] = [{"code": c, "name": sec_doc["name"] if c == code else c} for c in CITIES]
        text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        if len(text.encode()) > MAX_BYTES:
            raise RuntimeError(f"ciudad/{code}.json is {len(text.encode()) / 1e3:.0f} kB, over the {MAX_BYTES / 1e3:.0f} kB limit")
        atomic_write_text(WEB_DATA / DIR_NAME / f"{code}.json", text)
        c = doc["city"]
        print(f"    → web/data/{DIR_NAME}/{code}.json ({len(text.encode()) / 1e3:.0f} kB, {len(doc['sections'])} sections, "
              f"{c['lane_km']} km of lane, {c['stands']} stands, tourist share {c['tourist']['share_pct']} %)")
        cities.append({"code": code, "name": sec_doc["name"], "file": f"{code}.json"})
    atomic_write_text(WEB_DATA / DIR_NAME / "index.json", json.dumps({"cities": cities}, separators=(",", ":"), ensure_ascii=False))


# ---------------------------------------------------------------- check


def check_doc(doc: dict, sec_doc: dict | None) -> list[tuple[str, str]]:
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
    ok(len(meta.get("sources") or []) >= 4 and all(x.get("source") and x.get("license") for x in meta["sources"]), f"ciudad/{code}: every source has a name and a licence")
    ok(bool(meta.get("cities_with_page")), f"ciudad/{code}: meta lists the cities with a page")
    bad_t = [x["c"] for x in secs if x["t"] is not None and (x["t"][0] < 0 or (x["t"][2] is not None and not 0 <= x["t"][2] <= 100))]
    ok(not bad_t, f"ciudad/{code}: tourist values in range ({len(bad_t)} outside)")
    share = (c.get("tourist") or {}).get("share_pct")
    ok(share is not None and 0 < share < 30, f"ciudad/{code}: tourist share {share} % (sum of dwellings over sum of implied total dwellings)")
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
        out += check_doc(doc, sec_doc)
    return out

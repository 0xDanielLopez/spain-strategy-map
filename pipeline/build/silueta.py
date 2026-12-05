"""silueta/<province>.json: the real outline of each municipality for the card (web/tarjeta.html), one file per province.

Source: GISCO LAU 2024 1:1 million (interim gisco_lau, rings in lon/lat), projected with the same Albers as the map shapes of
simple.json (MapProjection: main Albers 36/44, Canarias in its own Albers inset). Both are equal-area, so lengths are exact
to about 1 % and areas are right. The card reads only the file of its own province.
Coordinates are integers in units of 0,01 km. Each path is `M x y l dx dy ... z` (first point absolute, the rest relative),
rings drawn with the even-odd rule (holes are rings too). The area in km2 is NOT computed here: it is the official figure the
project already has (counties.json land_km2, the same one the density uses; GISCO AREA_KM2 where that is missing).
Format: see docs/DATA_CONTRACTS.md "silueta/".
"""

from __future__ import annotations

import json

from ..core.geo import MapProjection
from ..core.store import WEB_DATA, atomic_write_text, load_interim
from ..sources._spain import PROVINCE_TO_CCAA
from .simple import ring_area, simplify

REQUIRES = ["gisco_lau", "counties.json", "projection.json"]
PRODUCES = ["silueta/index.json", *(f"silueta/{p}.json" for p in sorted(PROVINCE_TO_CCAA))]

UNIT_KM = 0.01  # one coordinate unit
EPS_UNITS = 2.0  # Douglas-Peucker tolerance in units (0,02 km = 20 m, finer than a pixel of the card: 1 px is 40 m or more)
MIN_PART_KM2 = 0.005  # secondary rings smaller than this are dropped (the main ring always stays)
MAX_FILE_BYTES = 200_000  # per province, uncompressed (the biggest one is far below)
NOTICE = ("Límites municipales: Eurostat GISCO, LAU 2024 1:1 millón, © EuroGeographics (uso no comercial); "
          "fuera de la licencia MIT de este proyecto.")


def ring_path(rings: list[list[tuple[float, float]]]) -> str:
    """Path of one municipality from rings in km (map projection): biggest ring first, integers of 0,01 km, relative moves."""
    cand = []
    for pts in rings:
        pts = list(pts)
        if pts and pts[0] == pts[-1]:
            pts = pts[:-1]
        cand.append((ring_area(pts) if len(pts) > 2 else 0.0, pts))
    cand.sort(key=lambda t: -t[0])
    out = []
    for i, (area, pts) in enumerate(cand):
        if len(pts) < 3 or (i > 0 and area < MIN_PART_KM2):
            continue
        u = [(x / UNIT_KM, y / UNIT_KM) for x, y in pts]
        s = [(round(x), round(y)) for x, y in simplify(u + [u[0]], EPS_UNITS)[:-1]]
        d = [s[0]]
        for q in s[1:]:
            if q != d[-1]:
                d.append(q)
        if len(d) > 1 and d[-1] == d[0]:
            d.pop()
        if len(d) < 3:
            if i > 0:
                continue
            x, y = d[0]
            d = [(x, y), (x + 1, y), (x + 1, y + 1)]
        rel = " ".join(f"{b[0] - a[0]} {b[1] - a[1]}" for a, b in zip(d, d[1:]))
        out.append(f"M{d[0][0]} {d[0][1]}l{rel}z")
    return "".join(out)


def official_areas() -> dict[str, float]:
    counties = json.loads((WEB_DATA / "counties.json").read_text(encoding="utf-8"))
    ci = {k: i for i, k in enumerate(counties["columns"])}
    return {r[0]: r[ci["land_km2"]] for r in counties["rows"] if r[ci["land_km2"]]}


def build() -> None:
    pj = json.loads((WEB_DATA / "projection.json").read_text(encoding="utf-8"))
    proj = MapProjection(pj["min_x"], pj["max_y"], pj["margin"])
    official = official_areas()
    by_prov: dict[str, dict] = {}
    for g in load_interim("gisco_lau")["municipalities"]:
        path = ring_path([proj.project_ring(ring) for ring in g["rings"]])
        if not path:
            continue
        area = official.get(g["code"]) or g["area_km2"]
        by_prov.setdefault(g["province"], {})[g["code"]] = [round(area, 2), path]
    missing = sorted(set(PROVINCE_TO_CCAA) - set(by_prov))
    if missing:
        raise RuntimeError(f"no outlines for provinces {missing}")
    index, total = {}, 0
    for p in sorted(by_prov):
        text = json.dumps({"notice": NOTICE, "unit_km": UNIT_KM, "m": by_prov[p]}, separators=(",", ":"), ensure_ascii=False)
        if len(text.encode()) > MAX_FILE_BYTES:
            raise RuntimeError(f"silueta/{p}.json is {len(text.encode()) / 1e3:.0f} kB, over the {MAX_FILE_BYTES / 1e3:.0f} kB limit")
        atomic_write_text(WEB_DATA / "silueta" / f"{p}.json", text)
        index[p] = len(by_prov[p])
        total += len(text.encode())
    atomic_write_text(WEB_DATA / "silueta" / "index.json", json.dumps(
        {"notice": NOTICE, "unit_km": UNIT_KM, "provinces": index}, separators=(",", ":"), ensure_ascii=False))
    print(f"    {sum(index.values())} municipalities in {len(index)} files, {total / 1e6:.2f} MB")

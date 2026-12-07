"""flota_mapa.json: the outline of the countries around Spain for the map of the "Flota del Estado" page (web/flota.html).

Source: Natural Earth 1:50m admin-0 countries (public domain, interim `natural_earth` makes sure the raw file is there). Only the
polygons that touch the drawn box (BBOX) widened by 2 degrees are kept, rings simplified with Douglas-Peucker (0,02 degrees),
coordinates at 3 decimals, no ring of fewer than 4 points. The page also uses the polygons to name the country under a point
("sobre Francia"), so holes are kept. Deterministic: no clock.
Format: see docs/DATA_CONTRACTS.md "flota_mapa.json".
"""

from __future__ import annotations

import json

from ..core.paths import RAW
from ..core.store import write_web
from ..sources.natural_earth import TAG
from .simple import simplify

REQUIRES = ["natural_earth"]
PRODUCES = ["flota_mapa.json"]

BBOX = [-20.5, 25.5, 21.5, 47.5]  # lon min, lat min, lon max, lat max of the drawn map
MARGIN = 2.0  # degrees around BBOX for the polygons to keep
EPS = 0.02  # Douglas-Peucker tolerance, degrees
MAX_BYTES = 200_000
ATTRIBUTION = "Natural Earth (dominio público)"


def _ring(ring) -> list[list[float]]:
    pts = [(x, y) for x, y, *_ in ring]
    out = [[round(x, 3), round(y, 3)] for x, y in simplify(pts, EPS)]
    dedup = [out[0]]
    for p in out[1:]:
        if p != dedup[-1]:
            dedup.append(p)
    return dedup


def touches(poly) -> bool:
    xs = [p[0] for p in poly[0]]
    ys = [p[1] for p in poly[0]]
    return not (max(xs) < BBOX[0] - MARGIN or min(xs) > BBOX[2] + MARGIN or max(ys) < BBOX[1] - MARGIN or min(ys) > BBOX[3] + MARGIN)


def countries_from(features: list[dict]) -> list[dict]:
    out = []
    for f in features:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        keep = []
        for poly in polys:
            if not touches(poly):
                continue
            rings = [_ring(r) for r in poly]
            if len(rings[0]) < 4:
                continue
            keep.append([r for i, r in enumerate(rings) if i == 0 or len(r) >= 4])
        if keep:
            p = f["properties"]
            out.append({"n": p["NAME_ES"], "es": p.get("ISO_A2") == "ES", "p": keep})
    return out


def build() -> None:
    path = RAW / "natural_earth" / TAG / "ne_50m_admin_0_countries.geojson"
    feats = json.loads(path.read_text(encoding="utf-8"))["features"]
    doc = {"version": 1, "bbox": BBOX, "attribution": ATTRIBUTION, "countries": countries_from(feats)}
    if len(json.dumps(doc, separators=(",", ":"))) > MAX_BYTES:
        raise ValueError("flota_mapa.json is over its size limit")
    write_web("flota_mapa.json", doc)

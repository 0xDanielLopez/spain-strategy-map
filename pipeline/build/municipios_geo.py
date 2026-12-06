"""municipios_geo.json: the municipality outlines in plain lon/lat (WGS84), a GeoJSON FeatureCollection for the MapLibre map.

Source: GISCO LAU 2024 1:1 million (interim gisco_lau, rings in lon/lat). Nothing is projected: coordinates stay lon/lat.
One feature per municipality code of simple.json. `id` is the integer INE code (MapLibre feature-state needs a number),
`properties.c` is the 5-digit code string. Rings follow RFC 7946: outer rings counter-clockwise, holes clockwise.
The interim file does not say which ring is a hole, so holes are found by nesting (a ring inside an odd number of others).

Format: see docs/DATA_CONTRACTS.md "municipios_geo.json".
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from ..core.store import WEB_DATA, atomic_write_text, load_interim
from .simple import simplify

REQUIRES = ["gisco_lau", "simple.json"]
PRODUCES = ["municipios_geo.json"]

DECIMALS = 4  # about 10 m
# Douglas-Peucker tolerance in degrees (0 = none). Measured on 8132 municipalities, raw bytes / gzip -9 bytes / rings dropped:
# 0: 5057229 / 1195260 / 0 ; 0.0002: 4991840 / 1178956 / 0 ; 0.0005: 4739503 / 1109988 / 0 ; 0.001: 4517343 / 1049301 / 1.
# Eps 0 already fits GZIP_BUDGET, so no simplification beyond the rounding to 4 decimals.
EPS_DEG = 0.0
GZIP_BUDGET = 1_300_000  # bytes, gzip -9 of the whole file
BOUNDS = (-18.5, 4.6, 27.4, 44.0)  # lon min, lon max, lat min, lat max (Canarias to Menorca, Ceuta and Melilla included)


def signed_area(pts: list[tuple]) -> float:
    """Shoelace area of a closed ring (first == last): positive = counter-clockwise."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:])) / 2


def inside(pt: tuple, ring: list[tuple]) -> bool:
    """Ray casting: is the point inside the closed ring."""
    x, y = pt
    c = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def clean_ring(raw, eps: float) -> list[tuple] | None:
    """Raw ring -> closed ring rounded to DECIMALS, simplified, or None when fewer than 4 points are left."""
    pts = [(p[0], p[1]) for p in raw]
    if pts and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 3:
        return None
    pts = pts + [pts[0]]
    if eps > 0:
        pts = simplify(pts, eps)
    out: list[tuple] = []
    for x, y in pts:
        q = (round(x, DECIMALS), round(y, DECIMALS))
        if not out or q != out[-1]:
            out.append(q)
    if out[0] != out[-1]:
        out.append(out[0])
    return out if len(out) >= 4 and signed_area(out) != 0 else None


def geometry(rings: list, eps: float) -> tuple[dict | None, int, int]:
    """Rings of one municipality -> (GeoJSON geometry, rings kept, rings dropped). The largest ring is never dropped."""
    cand = [(abs(signed_area([(p[0], p[1]) for p in r] + [(r[0][0], r[0][1])])), r) for r in rings if len(r) >= 3]
    cand.sort(key=lambda t: -t[0])
    clean: list[list[tuple]] = []
    for i, (_, r) in enumerate(cand):
        c = clean_ring(r, eps)
        if c is None and i == 0:
            c = clean_ring(r, 0.0)  # the largest ring stays, unsimplified if need be
        if c is not None:
            clean.append(c)
    dropped = len(rings) - len(clean)
    if not clean:
        return None, 0, dropped
    clean.sort(key=lambda c: -abs(signed_area(c)))  # biggest first, so a container always comes before what it holds
    outers: list[list[list[tuple]]] = []  # [outer, *holes]
    for ring in clean:
        probe = ((ring[0][0] + ring[1][0]) / 2, (ring[0][1] + ring[1][1]) / 2)
        host = [o for o in outers if inside(probe, o[0])]
        holes_in = [o for o in outers if any(inside(probe, h) for h in o[1:])]
        if host and not holes_in:
            min(host, key=lambda o: abs(signed_area(o[0]))).append(ring)
        else:
            outers.append([ring])
    polys = []
    for o in outers:
        poly = []
        for j, ring in enumerate(o):
            ccw = signed_area(ring) > 0
            poly.append(ring if ccw == (j == 0) else ring[::-1])
        polys.append([[[x, y] for x, y in ring] for ring in poly])
    if len(polys) == 1:
        return {"type": "Polygon", "coordinates": polys[0]}, len(clean), dropped
    return {"type": "MultiPolygon", "coordinates": polys}, len(clean), dropped


def features(eps: float) -> tuple[list[dict], int, int]:
    feats, kept, dropped = [], 0, 0
    for g in sorted(load_interim("gisco_lau")["municipalities"], key=lambda g: g["code"]):
        geom, k, d = geometry(g["rings"], eps)
        kept += k
        dropped += d
        if geom is not None:
            feats.append({"type": "Feature", "id": int(g["code"]), "properties": {"c": g["code"]}, "geometry": geom})
    return feats, kept, dropped


def to_text(feats: list[dict]) -> str:
    return json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":"), ensure_ascii=False)


def measure(eps_list=(0.0, 0.0002, 0.0005, 0.001)) -> None:
    """Print raw bytes, gzip bytes and the share of rings dropped for each tolerance (used to choose EPS_DEG)."""
    for eps in eps_list:
        feats, kept, dropped = features(eps)
        raw = to_text(feats).encode()
        print(f"eps {eps}: raw {len(raw)} gzip {len(gzip.compress(raw, 9))} rings kept {kept} dropped {dropped} ({100 * dropped / (kept + dropped):.2f} %)")


def build() -> None:
    feats, kept, dropped = features(EPS_DEG)
    text = to_text(feats)
    atomic_write_text(WEB_DATA / "municipios_geo.json", text)
    gz = len(gzip.compress(text.encode(), 9))
    print(f"    municipios_geo: {len(feats)} features, {kept} rings ({dropped} dropped), {len(text.encode()) / 1e6:.2f} MB, gzip {gz / 1e6:.2f} MB")


def _rings(geom: dict):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    for poly in polys:
        yield from poly


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / "municipios_geo.json"
    if not path.exists():
        return [("NOTE", "municipios_geo.json not built")]
    try:
        raw = path.read_bytes()
        doc = json.loads(raw)
        simple = json.loads((web / "simple.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [("FAIL", f"municipios_geo.json cannot be checked: {e}")]
    return check_doc(doc, simple, len(gzip.compress(raw, 9)))


def check_doc(doc: dict, simple: dict, gz_bytes: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    feats = doc.get("features") or []
    want = {str(r[0]) for r in (simple.get("munis") or {}).get("rows") or []}
    have = {str((f.get("properties") or {}).get("c")) for f in feats}
    out.append(("PASS" if doc.get("type") == "FeatureCollection" and len(feats) == len(want) and feats else "FAIL",
                f"municipios_geo.json has {len(feats)} features, simple.json munis has {len(want)}"))
    miss, extra = sorted(want - have), sorted(have - want)
    out.append(("PASS" if not miss and not extra and len(have) == len(feats) else "FAIL",
                "same codes as simple.json" + (f" (missing {len(miss)}: {miss[:5]}; extra {len(extra)}: {extra[:5]})" if miss or extra else "")))
    bad_id = [f.get("id") for f in feats if not isinstance(f.get("id"), int) or str((f.get("properties") or {}).get("c")) != str(f["id"]).zfill(5)]
    out.append(("PASS" if not bad_id else "FAIL", "every id is an integer equal to int(properties.c)" + (f" (bad: {bad_id[:5]})" if bad_id else "")))
    open_r, out_b, short = [], [], []
    for f in feats:
        for ring in _rings(f["geometry"]):
            if len(ring) < 4:
                short.append(f["id"])
            if ring[0] != ring[-1]:
                open_r.append(f["id"])
            if any(not (BOUNDS[0] <= x <= BOUNDS[1] and BOUNDS[2] <= y <= BOUNDS[3]) for x, y in ring):
                out_b.append(f["id"])
    out.append(("PASS" if not open_r and not short else "FAIL", "every ring is closed and has 4 points or more" + (f" (bad: {(open_r + short)[:5]})" if open_r or short else "")))
    out.append(("PASS" if not out_b else "FAIL", "every coordinate is inside Spain's bounds" + (f" (outside: {out_b[:5]})" if out_b else "")))
    wind = []
    for f in feats:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            for j, ring in enumerate(poly):
                if (signed_area([tuple(p) for p in ring]) > 0) != (j == 0):
                    wind.append(f["id"])
    out.append(("PASS" if not wind else "FAIL", "outer rings counter-clockwise, holes clockwise" + (f" (bad: {wind[:5]})" if wind else "")))
    out.append(("PASS" if gz_bytes <= GZIP_BUDGET else "FAIL", f"gzip size {gz_bytes} <= {GZIP_BUDGET}"))
    return out

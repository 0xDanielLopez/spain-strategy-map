"""hospitales.json: every hospital of the Catálogo Nacional de Hospitales 2025 on the front-page map, and for EVERY
municipality the distance to the nearest hospital. Also writes the interim `_hospitales` that the lenses read.

The catalogue has no coordinates, so a hospital sits on the centroid of its municipality: `x`, `y` are the front-page box
coordinates of `simple.json` `munis_centroid` (the box of `shapes`, 1000 wide). Hospitals of one municipality share a point.

`nearest` {INE code: [km, index into items]}: the great-circle (haversine) distance between the municipality centroid
(lon/lat of the centroid of its biggest ring, the same ring `munis_centroid` uses) and the centroid of the nearest municipality
that has a GENERAL hospital (class C11) with at least 1 bed; 0 when the municipality has one itself. The index points to
its general hospital with most beds. It is a straight line: it ignores the sea (an island without a hospital is measured to the nearest
one, which can be on another island), roads and travel time. Every municipality of simple.json has an entry.

Format: see docs/DATA_CONTRACTS.md "hospitales.json". Only institutions' names, codes and numbers: `check.privacy_violations`
is asserted before the file is written.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from ..check import privacy_violations
from ..core.paths import WEB_DATA
from ..core.store import load_interim, save_interim, write_web
from ..sources import sanidad_cnh as cnh
from .simple import ring_area, ring_centroid

REQUIRES = ["gisco_lau", "sanidad_cnh", "simple.json"]
PRODUCES = ["hospitales.json", "_hospitales"]

EARTH_KM = 6371.0088
TYPES = [
    {"id": "pu", "name": "Público", "color": "#2b79a6"},
    {"id": "pr", "name": "Privado", "color": "#e8833a"},
    {"id": "ot", "name": "Otro (mutuas y ONG)", "color": "#8a8a8a"},
]
MAX_BYTES = 400_000
PHONE_OR_MAIL = [re.compile(p) for p in (r"@", r"(?<!\d)(?:\+34\s?)?[6-9]\d{2}[\s.-]?\d{3}[\s.-]?\d{3}(?!\d)")]
LICENSE = ("Reutilización permitida, también con fines comerciales, sin desnaturalizar el contenido, citando la fuente y la fecha de "
           "la última actualización (aviso legal del Ministerio de Sanidad: " + cnh.LEGAL_URL + ").")


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(a))


def muni_lonlat(lau: dict) -> dict[str, tuple[float, float]]:
    """INE code -> (lon, lat) of the centroid of the municipality's biggest ring."""
    out = {}
    for m in lau["municipalities"]:
        rings = [[tuple(p) for p in ring] for ring in m["rings"] if len(ring) > 2]
        if not rings:
            continue
        out[m["code"]] = ring_centroid(max(rings, key=ring_area))
    return out


def nearest_hospitals(places: dict[str, tuple[float, float]], items: list[dict]) -> dict[str, list]:
    """{code: [km (1 decimal), index of the hospital]} for every code in `places`, over the GENERAL hospitals with beds >= 1
    (class C11 "general"): "the nearest hospital" means one that takes any patient, not a mental-health or long-stay centre."""
    best: dict[str, int] = {}  # municipality -> index of its general hospital with most beds
    for i, h in enumerate(items):
        if h.get("f") == "general" and (h["b"] or 0) >= 1 and (h["m"] not in best or h["b"] > items[best[h["m"]]]["b"]):
            best[h["m"]] = i
    if not best:
        raise ValueError("no general hospital with beds")
    hubs = [(m, places[m], i) for m, i in sorted(best.items())]
    out = {}
    for code, (lon, lat) in places.items():
        if code in best:
            out[code] = [0, best[code]]
            continue
        d_best, i_best = min((haversine_km(lon, lat, hl, ha), i) for _, (hl, ha), i in hubs)
        out[code] = [round(d_best, 1), i_best]
    return out


LEGAL_FORMS = ("S.A.", "S.L.", "S.A.U.", "S.L.U.")
# Abbreviation ending in a single letter + full stop ("S. L.", "F.P.C."): the stop belongs to the legal form.
LEGAL_TAIL = re.compile(r"(?:^|[\s.])[A-Za-z]\.$")


def clean_name(name: str) -> str:
    """Display name: one space after a comma and none before, no trailing full stop (except legal forms such as S.A.)."""
    n = re.sub(r"\s*,\s*", ", ", name.strip())
    if n.endswith(".") and not n.endswith(LEGAL_FORMS) and not LEGAL_TAIL.search(n):
        n = n.rstrip(".").rstrip()
    return n


def dmy(iso: str | None) -> str | None:
    """2025-10-28 -> 28-10-2025 (the date format used across the site)."""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", iso or "")
    return f"{m[3]}-{m[2]}-{m[1]}" if m else iso


def build_doc(cat: dict, places: dict, centroid: dict, codes: list[str]) -> tuple[dict, dict]:
    """(hospitales.json document, interim) from the catalogue interim, municipality lon/lat, front-page centroids and the
    municipality codes of simple.json."""
    missing = sorted(set(codes) - set(places))
    if missing:
        raise ValueError(f"municipalities of simple.json without a lon/lat centroid: {missing[:5]}")
    hosp = sorted(cat["hospitals"], key=lambda h: (h["muni"], -(h["beds"] or 0), h["name"]))
    items = []
    for h in hosp:
        if h["muni"] not in centroid:
            raise ValueError(f"hospital {h['name']!r}: municipality {h['muni']} has no centroid in simple.json")
        x, y = centroid[h["muni"]]
        items.append({"n": clean_name(h["name"]), "m": h["muni"], "b": h["beds"], "f": h["cls"], "d": h["dep"], "x": x, "y": y})
    nearest = nearest_hospitals({c: places[c] for c in codes}, items)
    beds_by_muni: dict[str, int] = {}
    for h in items:
        beds_by_muni[h["m"]] = beds_by_muni.get(h["m"], 0) + (h["b"] or 0)
    by_dep = {t["id"]: {"hospitals": sum(1 for h in items if h["d"] == t["id"]), "beds": sum(h["b"] or 0 for h in items if h["d"] == t["id"])} for t in TYPES}
    doc = {
        "meta": {
            "source": f"Ministerio de Sanidad, {cat['catalogue']}",
            "date": f"Hospitales en funcionamiento a {cat['as_of_label']}; fichero actualizado el {dmy(cat.get('file_date')) or 'sin fecha'}",
            "attribution": f"Origen de los datos: Ministerio de Sanidad, {cat['catalogue']} (hospitales en funcionamiento a "
                           f"{cat['as_of_label']}; fichero actualizado el {dmy(cat.get('file_date'))}).",
            "license": LICENSE,
            "url": cnh.HOME_URL,
            "counts": {"hospitals": len(items), "beds": sum(h["b"] or 0 for h in items),
                       "with_beds": sum(1 for h in items if (h["b"] or 0) > 0),
                       "municipalities_with_hospital": len({h["m"] for h in items}),
                       "municipalities": len(codes), "by_dependency": by_dep},
            "distance": "Distancia en línea recta (círculo máximo) entre el centro del municipio y el centro del municipio del "
                        "hospital general con camas más cercano (no cuentan los de salud mental, larga estancia u otros especializados); 0 si el municipio tiene uno. No hay coordenadas de hospitales: cada "
                        "hospital está en el centro de su municipio. No cuenta el mar, las carreteras ni el tiempo de viaje.",
            "dependency": "Público: dependencias 1 a 8 del catálogo (servicios de salud, Ingesa, Defensa, diputaciones, "
                          "municipios y otros organismos públicos); privado: dependencia 20; otro: mutuas colaboradoras con "
                          "la Seguridad Social y ONG.",
            "classes": cat["classes"],
        },
        "types": TYPES,
        "items": items,
        "nearest": nearest,
    }
    return doc, {"beds": beds_by_muni, "nearest_km": {c: v[0] for c, v in nearest.items()}, "catalogue": cat["catalogue"], "as_of_label": cat["as_of_label"]}


def build() -> None:
    cat = load_interim("sanidad_cnh")
    lau = load_interim("gisco_lau")
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    codes = [row[0] for row in simple["munis"]["rows"]]
    if set(codes) != set(simple["munis_centroid"]):
        raise ValueError("simple.json: munis rows and munis_centroid differ")
    doc, interim = build_doc(cat, muni_lonlat(lau), simple["munis_centroid"], codes)
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"hospitales.json: possible personal data, not written: {bad[:5]}")
    save_interim("_hospitales", interim)
    write_web("hospitales.json", doc)
    far = max(doc["nearest"].values(), key=lambda v: v[0])
    print(f"    hospitales: {len(doc['items'])} hospitals, {doc['meta']['counts']['beds']:,} beds, "
          f"{doc['meta']['counts']['municipalities_with_hospital']} municipalities with one; farthest town {far[0]} km")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "hospitales.json"
    if not path.exists():
        return [("NOTE", "hospitales.json not built")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    simple_path = Path(web_dir) / "simple.json"
    simple = json.loads(simple_path.read_text(encoding="utf-8")) if simple_path.exists() else None
    return check_doc(doc, path.stat().st_size, simple)


def check_doc(doc: dict, size: int, simple: dict | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str, level: str = "FAIL"):
        out.append(("PASS" if ok else level, msg))

    items = doc.get("items") or []
    line(800 <= len(items) <= 900, f"{len(items)} hospitals (expected 800 to 900)")
    line(size <= MAX_BYTES, f"hospitales.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    known = set((simple or {}).get("munis_centroid") or {})
    if simple is not None:
        unknown = [h["m"] for h in items if h.get("m") not in known]
        line(not unknown, "every hospital municipality (m) is a known INE code" + (f" (unknown: {unknown[:3]})" if unknown else ""))
        missing = sorted(known - set(doc.get("nearest") or {}))
        line(not missing, f"nearest present for all {len(known)} municipalities" + (f" ({len(missing)} missing, e.g. {missing[:3]})" if missing else ""))
    else:
        line(all(re.fullmatch(r"\d{5}", str(h.get("m"))) for h in items), "every m has 5 digits (simple.json absent: codes not compared)")
    with_beds = sum(1 for h in items if isinstance(h.get("b"), int) and h["b"] > 0)
    line(bool(items) and with_beds >= 0.95 * len(items), f"beds > 0 for {with_beds} of {len(items)} hospitals (>= 95 %)")
    types = {t.get("id") for t in doc.get("types") or []}
    bad = [h.get("n") for h in items if h.get("d") not in types or not isinstance(h.get("x"), (int, float)) or not isinstance(h.get("y"), (int, float))]
    line(not bad, "every hospital has a type of `types` and x, y" + (f" (bad: {bad[:3]})" if bad else ""))
    near = doc.get("nearest") or {}
    badn = [c for c, v in near.items() if not (isinstance(v, list) and len(v) == 2 and isinstance(v[0], (int, float)) and v[0] >= 0
                                               and isinstance(v[1], int) and 0 <= v[1] < len(items) and (items[v[1]].get("b") or 0) >= 1)]
    line(not badn, "nearest: [km >= 0, index of a hospital with beds] everywhere" + (f" (bad: {badn[:3]})" if badn else ""))
    strings = [str(h.get("n")) for h in items] + [str(v) for v in (doc.get("meta") or {}).values() if isinstance(v, str)]
    leak = [s for s in strings if any(p.search(s) for p in PHONE_OR_MAIL)]
    line(not leak, "no string looks like a phone number or an e-mail" + (f" (e.g. {leak[0][:40]!r})" if leak else ""))
    bad = privacy_violations(doc)
    line(not bad, "privacy_violations: clean" + (f" ({bad[:3]})" if bad else ""))
    if near:
        out.append(("NOTE", f"farthest municipality from a hospital: {max(v[0] for v in near.values())} km"))
    return out

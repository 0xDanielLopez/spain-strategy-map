"""capas.json: how many elements each map layer of mapa.html has, for the counts of its "Capas" panel.

The numbers are counted from the layer files that already exist (simple.json, resources.json, nucleares.json, hospitales.json,
estaciones.json), with the same filter the page uses to draw each layer, so the panel never shows a number the map does not have.
The live layers (trains, planes, quakes, GDACS alerts, fire hotspots, road incidents) have no count and are marked `live`; the layers fetched from a service on the day (petrol
stations, weather, air quality) have no count either. The page prints nothing for a layer without a count.

Format: see docs/DATA_CONTRACTS.md "capas.json". Only numbers.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import WEB_DATA, write_web

REQUIRES = ["simple.json", "resources.json", "nucleares.json", "hospitales.json", "estaciones.json", "radares.json", "recarga.json", "aguas_bano.json", "depuradoras.json"]
PRODUCES = ["capas.json"]

KEYS = ["airports", "ports", "heritage", "trains", "planes", "weather", "energy", "nuclear", "hospitals", "fuel", "chargers", "stations", "radars", "quakes", "gdacs", "fires", "aire", "traffic", "bano", "edar"]
LIVE = ["trains", "planes", "quakes", "gdacs", "fires", "traffic"]
COUNTED = ["airports", "ports", "heritage", "energy", "nuclear", "hospitals", "stations", "radars", "chargers", "bano", "edar"]


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def count_layers(simple: dict, resources: dict, nucleares: dict, hospitales: dict, estaciones: dict, radares: dict | None = None, recarga: dict | None = None, bano: dict | None = None, edar: dict | None = None) -> dict:
    """Layer key -> {"count": n} or {"live": true} or {} (no count known)."""
    points = simple.get("points") or {}
    types = {t.get("id") for t in resources.get("types") or []}
    out: dict[str, dict] = {k: {} for k in KEYS}
    for k in ("airports", "ports", "heritage"):
        out[k] = {"count": len(points.get(k) or [])}
    out["energy"] = {"count": sum(1 for i in resources.get("items") or [] if _num(i.get("x")) and _num(i.get("y")) and i.get("type") in types)}
    placed = lambda items: sum(1 for i in items or [] if _num(i.get("x")) and _num(i.get("y")))  # the page draws only items with a position
    out["nuclear"] = {"count": placed(nucleares.get("items"))}
    out["hospitals"] = {"count": placed(hospitales.get("items"))}
    out["stations"] = {"count": len(estaciones.get("items") or [])}
    if radares is not None:
        out["radars"] = {"count": len(radares.get("items") or [])}
    if recarga is not None:
        out["chargers"] = {"count": len(recarga.get("items") or [])}
    if bano is not None:
        out["bano"] = {"count": len(bano.get("items") or [])}
    if edar is not None:
        out["edar"] = {"count": len(edar.get("items") or [])}
    for k in LIVE:
        out[k] = {"live": True}
    return out


def build_doc(layers: dict) -> dict:
    return {"meta": {"note": "Recuento de elementos de cada capa del mapa; las capas en directo y las del día no llevan número."}, "layers": layers}


def _load(name: str) -> dict:
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


def build() -> None:
    doc = build_doc(count_layers(_load("simple.json"), _load("resources.json"), _load("nucleares.json"), _load("hospitales.json"), _load("estaciones.json"), _load("radares.json"), _load("recarga.json"), _load("aguas_bano.json"), _load("depuradoras.json")))
    write_web("capas.json", doc)
    counts = {k: v["count"] for k, v in doc["layers"].items() if "count" in v}
    print("    capas: " + ", ".join(f"{k}={n}" for k, n in counts.items()))


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "capas.json"
    if not path.exists():
        return [("NOTE", "capas.json not built")]
    web = Path(web_dir)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        want = count_layers(*[json.loads((web / n).read_text(encoding="utf-8")) for n in REQUIRES])
    except (OSError, ValueError) as e:
        return [("FAIL", f"capas.json cannot be checked: {e}")]
    return check_doc(doc, want, path.stat().st_size)


def check_doc(doc: dict, want: dict, size: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    layers = doc.get("layers") or {}
    out.append(("PASS" if list(layers) == KEYS else "FAIL", f"capas.json lists the {len(KEYS)} layers of the page, in order"))
    bad = [k for k in KEYS if k in layers and not (set(layers[k]) <= {"count", "live"} and (not ("count" in layers[k]) or (isinstance(layers[k]["count"], int) and layers[k]["count"] > 0)))]
    out.append(("PASS" if not bad else "FAIL", "every layer is `{}`, `{live}` or `{count}` with a positive integer" + (f" (bad: {bad})" if bad else "")))
    stale = [k for k in KEYS if layers.get(k) != want.get(k)]
    out.append(("PASS" if not stale else "FAIL", "the counts equal what the layer files hold now (rebuild with `build capas`)" + (f" (differ: {stale})" if stale else "")))
    out.append(("PASS" if size <= 2_000 else "FAIL", f"capas.json {size} bytes (limit 2000)"))
    return out

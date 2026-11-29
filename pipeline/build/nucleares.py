"""nucleares.json: every Spanish nuclear power plant site (open, closed, being dismantled) and the El Cabril waste store on the
front-page map, from the hand-checked data/nucleares/centrales.yaml (see pipeline/sources/nucleares.py).

`x`, `y` are world map km (the `resources.json` frame: the front page maps them into its box with `shapes.from_world`), so one
world unit is one kilometre and the emergency rings (10 and 30 km) are circles of that radius. `near` {INE code: [km, index into
items]} lists the municipalities whose centroid is within `ring2_km` of a nuclear power plant site (any status, not the store):
great-circle kilometres, 1 decimal, 0 when the plant is inside the municipality; the nearest site wins.

Format: see docs/DATA_CONTRACTS.md "nucleares.json".
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from ..sources.nucleares import haversine_km
from .hospitales import muni_lonlat
from .resources import load_locator

REQUIRES = ["_world", "gisco_lau", "nucleares", "cities.json", "simple.json"]
PRODUCES = ["nucleares.json"]

OPERATING = "en funcionamiento"
MAX_BYTES = 40_000


def _reactor(r: dict) -> dict:
    return {"n": r["nombre"], "mw": r["mw"], "mw_bruta": r["mw_bruta"], "inicio": r["inicio"], "cese": r["cese"],
            "previsto": r["cese_previsto"], "base": r["cese_base"], "nota": r["cese_nota"], "pgrr": r["pgrr"],
            "f": {"mw": r["f_mw"], "inicio": r["f_inicio"], "cese": r["f_cese"]}}


def build_items(doc: dict, place, muni_name) -> list[dict]:
    """Sites -> items. `place(lon, lat)` returns {"x", "y"} or None; `muni_name(ine)` the municipality name."""
    items = []
    for s in doc["sitios"]:
        pos = place(s["lon"], s["lat"])
        if pos is None:
            raise ValueError(f"{s['id']}: no position on the map")
        reactors = [_reactor(r) for r in s["reactores"]]
        live = [r for r in s["reactores"] if r["cese_base"] != "real"]
        items.append({"id": s["id"], "name": s["nombre"], "kind": s["tipo"], "estado": s["estado"], "ine": s["ine"],
                      "muni": muni_name(s["ine"]), "lat": s["lat"], "lon": s["lon"], "x": pos["x"], "y": pos["y"],
                      "owners": s.get("propietarios") or [], "nota": s.get("nota"), "f_estado": s["f_estado"],
                      "reactors": reactors, "mw_live": round(sum(r["mw"] for r in live), 1) if live else None})
    return items


def nearest_sites(places: dict, items: list[dict], max_km: float) -> dict:
    """{INE: [km, item index]} for the municipalities within max_km of a nuclear power plant site (not the store).
    The nearest OPERATING plant wins when one is in range (its rings are the ones drawn); otherwise the nearest closed one."""
    out = {}
    plants = [(i, it) for i, it in enumerate(items) if it["kind"] == "central"]
    for code, (lon, lat) in places.items():
        cand = [(0.0 if code == it["ine"] else haversine_km(lon, lat, it["lon"], it["lat"]), it["estado"] != "en funcionamiento", i) for i, it in plants]
        inrange = [c for c in cand if c[0] <= max_km]
        if not inrange:
            continue
        d, _, i = min(inrange, key=lambda c: (c[1], c[0]))
        out[code] = [round(d, 1), i]
    return out


def build_doc(doc: dict, place, muni_name, places) -> dict:
    items = build_items(doc, place, muni_name)
    meta = doc["meta"]
    src = doc["fuentes"]
    return {
        "meta": {
            "date": meta["fecha"],
            "attribution": "Centrales nucleares: fichero revisado a mano a partir del MITECO, el BOE, Enresa y la World Nuclear "
                           "Association; coordenadas contrastadas con Wikidata (CC0).",
            "rings": {"ring1_km": meta["zona1_km"], "ring2_km": meta["zona2_km"], "source": meta["planificacion_fuente"],
                      "note": meta["planificacion_nota"]},
            "pgrr_note": meta["pgrr_nota"],
            "counts": {"plants": sum(1 for i in items if i["kind"] == "central"),
                       "stores": sum(1 for i in items if i["kind"] != "central"),
                       "operating_reactors": sum(1 for i in items for r in i["reactors"] if r["base"] != "real")},
        },
        "sources": src,
        "items": items,
        "near": nearest_sites(places, items, meta["zona2_km"]),
    }


def build() -> None:
    payload = load_interim_payload("nucleares")["data"]
    doc = payload["doc"]
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    names = {r[0]: r[1] for r in simple["munis"]["rows"]}
    loc = load_locator()
    places = muni_lonlat(load_interim("gisco_lau"))
    out = build_doc(doc, loc.place, lambda c: names[c], {c: places[c] for c in names if c in places})
    write_web("nucleares.json", out)
    print(f"    nucleares: {out['meta']['counts']}, {len(out['near'])} municipalities within {doc['meta']['zona2_km']} km")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "nucleares.json"
    if not path.exists():
        return [("NOTE", "nucleares.json not built")]
    simple_path = Path(web_dir) / "simple.json"
    simple = json.loads(simple_path.read_text(encoding="utf-8")) if simple_path.exists() else None
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size, simple)


def check_doc(doc: dict, size: int, simple: dict | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    items = doc.get("items") or []
    plants = [i for i in items if i.get("kind") == "central"]
    stores = [i for i in items if i.get("kind") != "central"]
    line(len(plants) == 7 and len(stores) == 1 and any(s.get("id") == "el-cabril" for s in stores),
         f"{len(plants)} nuclear plant sites + {len(stores)} waste store El Cabril (expected 7 + 1: Vandellós I and II share one site)")
    line(size <= MAX_BYTES, f"nucleares.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    live = [(i, r) for i in plants for r in i["reactors"] if r.get("base") != "real"]
    bad = [r["n"] for _, r in live if not r.get("nota") or not (r.get("previsto") is None or isinstance(r.get("previsto"), int))]
    line(len(live) == 7 and not bad, f"{len(live)} operating reactors (expected 7), each with a planned closure year or an explicit null, and a reason" + (f" (missing: {bad})" if bad else ""))
    closed = [r["n"] for i in plants for r in i["reactors"] if r.get("base") == "real" and not isinstance(r.get("cese"), int)]
    line(not closed, "every closed reactor has its shutdown year" + (f" (missing: {closed})" if closed else ""))
    if simple is not None:
        known = {r[0] for r in simple["munis"]["rows"]}
        unknown = [i["id"] for i in items if i.get("ine") not in known]
        line(not unknown, "every site INE code is a municipality of simple.json" + (f" (unknown: {unknown})" if unknown else ""))
        stray = [c for c in (doc.get("near") or {}) if c not in known]
        line(not stray, "every code of `near` is a known municipality")
    nums = all(isinstance(i.get("x"), (int, float)) and isinstance(i.get("y"), (int, float)) for i in items)
    line(nums, "every site has map coordinates")
    srcs = doc.get("sources") or {}
    keys = {k for i in plants for r in i["reactors"] for k in r["f"].values()} | {i.get("f_estado") for i in items}
    line(keys <= set(srcs) and all(str(s.get("url", "")).startswith("https://") for s in srcs.values()), "every fact points at a source with an https URL")
    rings = (doc.get("meta") or {}).get("rings") or {}
    line(rings.get("ring1_km") == 10 and rings.get("ring2_km") == 30 and rings.get("source") in srcs, "emergency rings 10 and 30 km with their source")
    nr = doc.get("near") or {}
    line(bool(nr) and all(isinstance(v[0], (int, float)) and 0 <= v[0] <= rings.get("ring2_km", 30) and 0 <= v[1] < len(items) for v in nr.values()),
         f"`near`: {len(nr)} municipalities within 30 km, valid distances and indexes")
    return out

"""web/data/satelite/<layer>.json: the six point layers of the satellite map (satelite.html) with real lon/lat.

Layers: heritage (World Heritage), airports, ports, stations (train), energy (power plants), nuclear. The world-map pages
snap every object to a hex cell; the satellite map needs the true position, so each layer re-reads the interim source
the pipeline already used and keeps its coordinates: nothing is invented. Every object is matched, in the same order, to
the object the world map shows (infrastructure.json, wonders.json, resources.json, estaciones.json, nucleares.json), so
the counts equal `capas.json` and the names are the web names. lon/lat at 5 decimals (about 1 m).

Power plants whose position cannot be trusted carry "ap": 1 (approximate): the same coordinate as a plant with another
stem name, a coordinate rounded to the minute, or reviewed by hand (HAND_WRONG). They keep the published point.

The municipality card also shows population, density and income: cifras.json carries those three numbers per INE code
(from simple.json) so the page does not download the whole simple.json for them.
Deterministic: no clock. Format: see docs/DATA_CONTRACTS.md "satelite/<layer>.json".
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from . import infrastructure as INF
from . import resources as RES
from . import wonders as WON
from .simple import short_airport_name

LAYERS = ["heritage", "airports", "ports", "stations", "energy", "nuclear"]
REQUIRES = ["_world", "gisco_lau", "ourairports", "natural_earth_infra", "wikidata_heritage", "gppd", "cities.json", "simple.json",
            "infrastructure.json", "wonders.json", "resources.json", "estaciones.json", "nucleares.json"]
PRODUCES = [f"satelite/{k}.json" for k in LAYERS] + ["satelite/cifras.json"]

HAND_WRONG = {"Seira Ii 3", "Sniace"}  # reviewed by hand: the GPPD point is 110 km (Seira) / 330 km (Sniace) from the plant
KIND = {"monument": "Cultural", "natural": "Natural", "landmark": "Mixto"}
NUCLEAR_KIND = {"central": "Central", "almacen": "Almacén de residuos"}


def r5(v) -> float:
    return round(float(v), 5)


def _web(name: str) -> dict:
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


def doc(layer: str, items: list[dict], attribution: str) -> dict:
    return {"meta": {"layer": layer, "count": len(items), "attribution": attribution}, "items": items}


def _stem(n: str) -> str:
    n = n.lower()
    n = re.sub(r"^(ctcc|ccc) ", "", n)
    n = re.sub(r"( grupo| gr)? ?\d+$", "", n)
    return re.sub(r" i+$", "", n).strip()


def _same_plant(a: str, b: str) -> bool:
    return _stem(a) in _stem(b) or _stem(b) in _stem(a) or _stem(a).split()[0] == _stem(b).split()[0]


def _on_minute(v: float) -> bool:
    return abs(v * 60 - round(v * 60)) < 2e-3


def flag_approximate(items: list[dict]) -> int:
    """Set "ap": 1 on the plants whose published position cannot be trusted (see module doc). Returns how many."""
    bycoord: dict[tuple, list[dict]] = {}
    for it in items:
        bycoord.setdefault((it["lon"], it["lat"]), []).append(it)
    n = 0
    for it in items:
        same = bycoord[(it["lon"], it["lat"])]
        if (any(not _same_plant(it["name"], o["name"]) for o in same if o is not it)
                or _on_minute(it["lon"]) or _on_minute(it["lat"]) or it["name"] in HAND_WRONG):
            it["ap"] = 1
            n += 1
    return n


def _mismatch(layer: str, got, web) -> None:
    raise ValueError(f"satelite_puntos {layer}: {got!r} does not match the web object {web!r}")


def airports(infra: dict, simple: dict, attribution: str) -> dict:
    oa = load_interim("ourairports")
    ll = {a["id"]: (a["lon"], a["lat"]) for a in oa["airports"] + oa.get("others", [])}
    items = []
    for a, b in zip(infra["airports"], simple["points"]["airports"]):
        if a["id"] not in ll:
            raise ValueError(f"satelite_puntos airports: {a['id']} {a['name']} is not in the ourairports interim")
        if short_airport_name(a["name"]) != b["name"]:
            _mismatch("airports", short_airport_name(a["name"]), b["name"])
        lon, lat = ll[a["id"]]
        items.append({"name": b["name"], "lon": r5(lon), "lat": r5(lat), "city": a.get("city"), "icao": a.get("icao"),
                      "passengers": a.get("passengers"), "year": a.get("passengers_year")})
    return doc("airports", items, attribution + " Pasajeros: Eurostat (avia_paoa), a partir de datos de Aena.")


def ports(infra: dict, simple: dict, loc, lau: dict, cities: dict, attribution: str) -> dict:
    accents = INF.accent_lookup(lau["municipalities"], cities)
    pl = []
    for p in sorted(load_interim("natural_earth_infra")["ports"],
                    key=lambda p: (p["scalerank"] if p["scalerank"] is not None else 99, p["name"] or "")):
        at = loc.place(p["lon"], p["lat"]) if p["name"] not in INF.NOT_SPAIN_PORTS else None
        if at is None:
            continue
        pl.append((accents.get(INF._fold(p["name"] or ""), p["name"]), p))
    if len(pl) != len(infra["ports"]):
        raise ValueError(f"satelite_puntos ports: {len(pl)} built, {len(infra['ports'])} on the web")
    items = []
    for (nm, p), q, b in zip(pl, infra["ports"], simple["points"]["ports"]):
        if nm != q["name"] or nm != b["name"]:
            _mismatch("ports", nm, (q["name"], b["name"]))
        items.append({"name": nm, "lon": r5(p["lon"]), "lat": r5(p["lat"]), "scalerank": p["scalerank"]})
    return doc("ports", items, attribution)


def heritage(wond: dict, attribution: str) -> dict:
    rl = RES.load_locator()
    her = WON.dedupe_heritage(load_interim_payload("wikidata_heritage")["data"]["heritage"])
    byid = {w["unesco"]: w for w in wond["wonders"] if w.get("rule") == "patrimonio_mundial"}
    items = []
    for r in her:
        if not r["point"] or rl.place(*r["point"]) is None:
            continue  # dropped by the pipeline too: no point or no land cell
        w = byid.get(r["unesco"])
        if not w:
            raise ValueError(f"satelite_puntos heritage: UNESCO {r['unesco']} is placed but missing in wonders.json")
        items.append({"name": w["name"], "lon": r5(r["point"][0]), "lat": r5(r["point"][1]), "kind": KIND[w["kind"]],
                      "unesco": w["unesco"], "serial": bool(w.get("serial"))})
    return doc("heritage", items, attribution)


def energy(resj: dict) -> dict:
    rl = RES.load_locator()
    tmp = []
    for p in load_interim_payload("gppd")["data"]["plants"]:
        got, _ = RES.build_items([p], rl.place)
        if got:
            tmp.append((got[0], p))
    tmp.sort(key=lambda t: (t[0]["type"], -(t[0]["value"] or 0), t[0]["name"]))
    if len(tmp) != len(resj["items"]):
        raise ValueError(f"satelite_puntos energy: {len(tmp)} built, {len(resj['items'])} on the web")
    tn = {t["id"]: t["name"] for t in resj["types"]}
    items = []
    for (g, p), web in zip(tmp, resj["items"]):
        if (g["name"], g["type"], g["x"], g["y"]) != (web["name"], web["type"], web["x"], web["y"]):
            _mismatch("energy", g["name"], web["name"])
        items.append({"name": web["name"], "lon": r5(p["lon"]), "lat": r5(p["lat"]), "type": tn[web["type"]],
                      "mw": web["value"], "year": p.get("year")})
    flag_approximate(items)
    a = resj["attribution"][0]
    return doc("energy", items, f"Centrales eléctricas: {a['source']} ({a['license']}), inventario de 2021.")


def nuclear(nuc: dict) -> dict:
    items = []
    for n in nuc["items"]:
        mw = sum(r["mw"] for r in n.get("reactors") or [] if r.get("mw") and not r.get("cese"))
        items.append({"name": n["name"], "lon": r5(n["lon"]), "lat": r5(n["lat"]), "estado": n["estado"],
                      "kind": NUCLEAR_KIND.get(n["kind"], n["kind"]), "mw": mw or None})
    return doc("nuclear", items, nuc["meta"]["attribution"])


def stations(est: dict) -> dict:
    names = est["nucleos"]
    items = []
    for name, lon, lat, ld, nu, *_ in est["items"]:
        items.append({"name": name, "lon": r5(lon), "lat": r5(lat), "ld": bool(ld), "nucleos": [names[i] for i in nu]})
    return doc("stations", items, est["meta"]["attribution"])


def cifras(simple: dict) -> dict:
    """{meta, m: {code: [population, density, income]}} from simple.json (null where simple.json has none)."""
    cols = simple["munis"]["cols"]
    ix = {k: cols.index(k) for k in ("code", "population", "density", "income")}
    years = simple["meta"]["years"]
    dens = next(i["year"] for i in simple["indicators"] if i["key"] == "density")
    pop_y, inc_y = years["population"], years["income"]
    m = {r[ix["code"]]: [r[ix["population"]], r[ix["density"]], r[ix["income"]]] for r in simple["munis"]["rows"]}
    return {"meta": {"pop_year": pop_y, "density_year": dens, "income_year": inc_y,
                     "sources": {"population": f"INE, Censo anual de población {pop_y} (simple.json, columna population)",
                                 "density": f"INE, Censo anual de población {dens}, y Eurostat GISCO (superficie)",
                                 "income": f"INE, Atlas de distribución de renta de los hogares, {inc_y}"}}, "m": m}


def build() -> None:
    simple, infra, wond, resj, est, nuc = (_web(n) for n in ("simple.json", "infrastructure.json", "wonders.json", "resources.json",
                                                              "estaciones.json", "nucleares.json"))
    cities = _web("cities.json")
    lau = load_interim("gisco_lau")
    world = load_interim("_world")
    proj = MapProjection(**world["projection"])
    world_i = dict(world, state_abbrs=[c["iso"] for c in sorted(lau["ccaa"], key=lambda c: c["code"])])
    loc = INF.Locator(world_i, HexGrid(**world["grid"]), proj, lau["municipalities"], cities)
    # "<airports>. <ports>. <heritage>." is the credit line of the world-map points
    a_air, a_port, a_her = [s.strip().rstrip(".") + "." for s in simple["meta"]["points_sources"].split(". ") if s.strip()][:3]
    out = {
        "heritage": heritage(wond, a_her),
        "airports": airports(infra, simple, a_air),
        "ports": ports(infra, simple, loc, lau, cities, a_port),
        "stations": stations(est),
        "energy": energy(resj),
        "nuclear": nuclear(nuc),
    }
    for layer, d in out.items():
        write_web(f"satelite/{layer}.json", d)
    cif = cifras(simple)
    write_web("satelite/cifras.json", cif)
    n_ap = sum(1 for i in out["energy"]["items"] if i.get("ap"))
    print("    satelite_puntos: " + ", ".join(f"{k} {len(d['items'])}" for k, d in out.items()) + f"; cifras {len(cif['m'])} municipalities" + f"; {n_ap} plants with approximate position")


BBOX = (-18.5, 27.5, 4.5, 44.0)  # lon min, lat min, lon max, lat max: peninsula, Baleares, Canarias, Ceuta and Melilla
MAX_AP = 40  # more approximate plants than this means the rule has gone wrong
FIELDS = {"heritage": {"kind", "unesco", "serial"}, "airports": {"city", "icao", "passengers", "year"}, "ports": {"scalerank"},
          "stations": {"ld", "nucleos"}, "energy": {"type", "mw", "year"}, "nuclear": {"estado", "kind", "mw"}}


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def check_layer(layer: str, d: dict, expected: int | None) -> list[tuple[str, str]]:
    """Rules of one layer file (shared with tests/test_satelite_puntos.py): count equals capas.json, every item named with a
    lon/lat inside Spain, its own fields, no duplicate id, attribution present, no em dash."""
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", f"satelite/{layer}.json: {msg}"))

    items = d.get("items") or []
    meta = d.get("meta") or {}
    line(meta.get("layer") == layer and meta.get("count") == len(items), f"meta says layer {meta.get('layer')!r}, count {meta.get('count')}; {len(items)} items")
    if expected is not None:
        line(len(items) == expected, f"{len(items)} items, capas.json says {expected}")
    line(all(isinstance(i.get("name"), str) and i["name"].strip() for i in items), "every item has a name")
    bad = [i.get("name") for i in items if not (isinstance(i.get("lon"), (int, float)) and isinstance(i.get("lat"), (int, float))
                                                and BBOX[0] <= i["lon"] <= BBOX[2] and BBOX[1] <= i["lat"] <= BBOX[3])]
    line(not bad, "every lon/lat is a number inside Spain incl. Canarias" + (f" (outside: {bad[:3]})" if bad else ""))
    wrong = [i["name"] for i in items if not FIELDS[layer] <= set(i)]
    line(not wrong, f"every item has {sorted(FIELDS[layer])}" + (f" (missing in: {wrong[:3]})" if wrong else ""))
    ids = [(i.get("name"), i.get("lon"), i.get("lat")) for i in items]
    line(len(ids) == len(set(ids)), "no duplicate item (name + position)")
    line(isinstance(meta.get("attribution"), str) and len(meta["attribution"]) > 10, "attribution present")
    line(not any("\u2014" in s for s in _strings(d)), "no em dash")
    if layer == "energy":
        n = sum(1 for i in items if i.get("ap"))
        line(0 < n < MAX_AP, f"{n} plants with approximate position (expected 1 to {MAX_AP - 1})")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    base = Path(web_dir) / "satelite"
    capas = Path(web_dir) / "capas.json"
    layers = json.loads(capas.read_text(encoding="utf-8"))["layers"] if capas.exists() else {}
    out: list[tuple[str, str]] = []
    for layer in LAYERS:
        path = base / f"{layer}.json"
        if not path.exists():
            out.append(("NOTE", f"satelite/{layer}.json not built"))
            continue
        out += check_layer(layer, json.loads(path.read_text(encoding="utf-8")), (layers.get(layer) or {}).get("count"))
    cpath, simple = base / "cifras.json", Path(web_dir) / "simple.json"
    if not cpath.exists():
        out.append(("NOTE", "satelite/cifras.json not built"))
    else:
        rows = len(json.loads(simple.read_text(encoding="utf-8"))["munis"]["rows"]) if simple.exists() else None
        out += check_cifras(json.loads(cpath.read_text(encoding="utf-8")), rows)
    return out


def check_cifras(d: dict, rows: int | None = None) -> list[tuple[str, str]]:
    """Rules of satelite/cifras.json (shared with the tests): the three years, a source per figure, one [population, density, income]
    triple per municipality (as many as simple.json), numbers or null, no em dash."""
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", f"satelite/cifras.json: {msg}"))

    meta, m = d.get("meta") or {}, d.get("m") or {}
    line(all(isinstance(meta.get(k), int) and 2000 < meta[k] < 2100 for k in ("pop_year", "density_year", "income_year")), "the three years are present")
    line(isinstance(meta.get("sources"), dict) and all(meta["sources"].get(k) for k in ("population", "density", "income")), "a source text per figure")
    if rows is not None:
        line(len(m) == rows, f"{len(m)} municipalities, simple.json has {rows}")
    line(bool(m) and all(re.fullmatch(r"\d{5}", k) for k in m), "every key is a 5-digit INE code")
    line(all(isinstance(v, list) and len(v) == 3 and all(x is None or (isinstance(x, (int, float)) and x >= 0) for x in v) for v in m.values()),
         "every value is [population, density, income], numbers >= 0 or null")
    line(not any("\u2014" in x for x in _strings(d)), "no em dash")
    return out

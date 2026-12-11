"""ciudad bus: the TUSSAM lines of Sevilla for the section "Líneas de autobús" of the city page (web/data/ciudad/<code>-bus.json).

From the interim `nap_tussam` (GTFS of TUSSAM, see pipeline/sources/nap_tussam.py). Stops are projected into the box coordinates of
secciones/<code>.json with the same projection as ciudad.py (`make_projector`), so a line lies over the section map. A line is the
sequence of stops of the most frequent weekday trip of each direction: the page joins them with straight segments (the feed has no
shapes.txt), so the drawn path is NOT the street layout. Counts are trips of both directions. The file keeps the stops once
(`stops[i] = [name, x, y, [lines that call there]]`) and every line points at them by index.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.store import WEB_DATA, atomic_write_text, load_interim_payload
from ..sources import nap_tussam
from .ciudad import BUS_CITIES, DIR_NAME, make_projector

REQUIRES = ["nap_tussam", "simple.json", "projection.json"]
PRODUCES = ["ciudad/41091-bus.json"]

MAX_BYTES = 200_000
LINES_RANGE = (50, 90)  # check: TUSSAM has about 70 lines with weekday service
STOPS_RANGE = (900, 1500)
BOX_PAD = 0.5  # box units around the city box inside which a stop must fall (a line runs out to the suburbs)
FAMILIES = [
    {"id": "circular", "name": "Circulares", "colour": "#c2410c"},
    {"id": "linea", "name": "Líneas", "colour": "#2563eb"},
    {"id": "especial", "name": "Especiales y nocturnas", "colour": "#7c3aed"},
    {"id": "tranvia", "name": "Tranvía", "colour": "#15803d"},
]
NOTE = ("El recorrido se dibuja uniendo con rectas las paradas del viaje más frecuente de cada sentido; no es el trazado exacto de la calle. "
        "Las salidas cuentan los dos sentidos. Primer y último autobús: hora de salida de la cabecera de lunes a jueves; "
        "los viajes que empiezan a mitad de recorrido no cuentan. Las líneas que solo circulan el fin de semana no tienen primer ni último autobús de lunes a jueves.")


def family(short: str, route_type: int) -> str:
    if route_type == 0:
        return "tranvia"
    if re.match(r"^C\d", short):
        return "circular"
    if re.match(r"^\d", short):
        return "linea"
    return "especial"


def hhmm(m: int) -> str:
    m %= 1440
    return "%02d:%02d" % (m // 60, m % 60)


def build_doc(code: str, interim: dict, to_box, built: str) -> dict:
    """The document of one city from the `data` of the interim `nap_tussam`."""
    routes = [r for r in interim["routes"] if any(r["trips"].values())]  # weekend-only lines too (wk 0, no first or last)
    index: dict[str, int] = {}
    stops: list[list] = []
    lines = []
    for r in sorted(routes, key=lambda r: (-r["trips"]["lab"], r["short"])):
        dirs = []
        for d in r["dirs"]:
            ids = []
            for sid in d:
                if sid not in interim["stops"]:
                    continue
                if sid not in index:
                    name, lon, lat = interim["stops"][sid]
                    x, y = to_box(lon, lat)
                    index[sid] = len(stops)
                    stops.append([name, round(x, 3), round(y, 3), []])
                ids.append(index[sid])
                if r["short"] not in stops[index[sid]][3]:
                    stops[index[sid]][3].append(r["short"])
            dirs.append(ids)
        if not any(dirs):
            continue
        lines.append({"id": r["id"], "short": r["short"], "long": r["long"], "family": family(r["short"], r["type"]), "type": r["type"],
                      "dirs": dirs, "wk": r["trips"]["lab"], "fri": r["trips"]["vie"], "sat": r["trips"]["sab"], "sun": r["trips"]["fes"],
                      "first": None if r["first"] is None else hhmm(r["first"]), "last": None if r["last"] is None else hhmm(r["last"])})
    for s in stops:
        s[3].sort()
    feed = interim["feed"]
    return {
        "code": code, "families": FAMILIES, "lines": lines, "stops": stops,
        "meta": {
            "source": nap_tussam.CREDIT, "license": nap_tussam.LICENSE, "license_url": nap_tussam.LICENSE_URL, "attribution": nap_tussam.CREDIT,
            "dataset_url": nap_tussam.PAGE, "processed": True, "powered": nap_tussam.POWERED, "powered_url": nap_tussam.POWERED_URL,
            "feed_start": feed.get("start"), "feed_end": feed.get("end"), "built": built, "note": NOTE,
        },
    }


def build() -> None:
    from datetime import date
    pj = json.loads((WEB_DATA / "projection.json").read_text(encoding="utf-8"))
    fw = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))["shapes"]["from_world"]
    to_box = make_projector(pj, fw)
    payload = load_interim_payload("nap_tussam")
    for code in BUS_CITIES:
        doc = build_doc(code, payload["data"], to_box, date.today().isoformat())
        text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        if len(text.encode()) > MAX_BYTES:
            raise RuntimeError(f"ciudad/{code}-bus.json is {len(text.encode()) / 1e3:.0f} kB, over the {MAX_BYTES / 1e3:.0f} kB limit")
        atomic_write_text(WEB_DATA / DIR_NAME / f"{code}-bus.json", text)
        print(f"    → web/data/{DIR_NAME}/{code}-bus.json ({len(text.encode()) / 1e3:.0f} kB, {len(doc['lines'])} lines, {len(doc['stops'])} stops)")


def check_doc(doc: dict, sec_doc: dict | None) -> list[tuple[str, str]]:
    out = []
    ok = lambda c, m: out.append(("PASS" if c else "FAIL", m))
    code = doc.get("code")
    lines, stops = doc.get("lines") or [], doc.get("stops") or []
    ok(LINES_RANGE[0] <= len(lines) <= LINES_RANGE[1], f"ciudad/{code}-bus: {len(lines)} lines (expected {LINES_RANGE[0]} to {LINES_RANGE[1]})")
    ok(STOPS_RANGE[0] <= len(stops) <= STOPS_RANGE[1], f"ciudad/{code}-bus: {len(stops)} stops (expected {STOPS_RANGE[0]} to {STOPS_RANGE[1]})")
    fams = {f["id"] for f in doc.get("families") or []}
    ok(len({l["short"] for l in lines}) == len(lines) and all(l["family"] in fams and min(l["wk"], l["fri"], l["sat"], l["sun"]) >= 0 and l["wk"] + l["fri"] + l["sat"] + l["sun"] > 0 for l in lines),
       f"ciudad/{code}-bus: line names are unique, every line has a family and trips")
    bad = [l["short"] for l in lines if not any(l["dirs"]) or any(not (isinstance(i, int) and 0 <= i < len(stops)) for d in l["dirs"] for i in d)]
    ok(not bad, f"ciudad/{code}-bus: every line has a path made of known stops ({bad[:5]})")
    ok(all((l["first"] is None and l["last"] is None) if l["wk"] == 0 else (re.fullmatch(r"\d\d:\d\d", l["first"] or "") and re.fullmatch(r"\d\d:\d\d", l["last"] or ""))
           for l in lines), f"ciudad/{code}-bus: first and last departures are HH:MM (none for weekend-only lines)")
    bb = (sec_doc or {}).get("bbox")
    if bb:
        outside = [s[0] for s in stops if not (bb[0] - BOX_PAD <= s[1] <= bb[2] + BOX_PAD and bb[1] - BOX_PAD <= s[2] <= bb[3] + BOX_PAD)]
        ok(not outside, f"ciudad/{code}-bus: all {len(stops)} stops inside the city box plus {BOX_PAD} units ({len(outside)} outside)")
    else:
        out.append(("WARN", f"ciudad/{code}-bus: no city box to compare the stops with"))
    meta = doc.get("meta") or {}
    ok(all(meta.get(k) for k in ("source", "license", "license_url", "attribution", "feed_start", "feed_end", "built")), f"ciudad/{code}-bus: meta has source, licence, attribution and dates")
    ok("\u2014" not in json.dumps(doc, ensure_ascii=False), f"ciudad/{code}-bus: no em dash in the file")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    d = Path(web_dir) / DIR_NAME
    if not d.is_dir():
        return []
    out = []
    for code in BUS_CITIES:
        p = d / f"{code}-bus.json"
        try:
            size = p.stat().st_size
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out.append(("FAIL", f"ciudad/{code}-bus.json is missing or invalid JSON"))
            continue
        try:
            sec_doc = json.loads((Path(web_dir) / "secciones" / f"{code}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            sec_doc = None
        out.append(("PASS" if size < MAX_BYTES else "FAIL", f"ciudad/{code}-bus.json: {size / 1e3:.0f} kB (limit {MAX_BYTES / 1e3:.0f} kB)"))
        out += check_doc(doc, sec_doc)
    return out

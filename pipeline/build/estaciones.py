"""estaciones.json: every station of Renfe's static GTFS (Cercanías and long and medium distance) for the front-page layer
"Estaciones de tren", from the interim `renfe_gtfs` (see pipeline/sources/renfe_gtfs.py).

The front page projects `lon`, `lat` itself (as it does for the petrol stations), so the file has no map coordinates.

Format: see docs/DATA_CONTRACTS.md "estaciones.json". Only names of stations and numbers.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim_payload, write_web
from ..sources.renfe_gtfs import in_spain

REQUIRES = ["renfe_gtfs"]
PRODUCES = ["estaciones.json"]

MAX_BYTES = 120_000
LD_LABEL = "Larga y Media Distancia"
ATTRIBUTION = "Estaciones de tren: GTFS estático de Renfe (CC BY 4.0)."


def build_doc(payload: dict) -> dict:
    stations = payload["stations"]
    return {
        "meta": {
            "date": payload["date"],
            "attribution": ATTRIBUTION,
            "license": "CC BY 4.0",
            "source": "https://data.renfe.com/",
            "ld_label": LD_LABEL,
            "counts": {"stations": len(stations), "cercanias": sum(1 for s in stations if s[4]), "ld": sum(s[3] for s in stations)},
        },
        "nucleos": payload["nucleos"],
        "items": stations,
    }


def build() -> None:
    out = build_doc(load_interim_payload("renfe_gtfs")["data"])
    write_web("estaciones.json", out)
    print(f"    estaciones: {out['meta']['counts']}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "estaciones.json"
    if not path.exists():
        return [("NOTE", "estaciones.json not built")]
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size)


def check_doc(doc: dict, size: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    items, nucleos = doc.get("items") or [], doc.get("nucleos") or []
    meta = doc.get("meta") or {}

    def ok_item(s) -> bool:
        return (isinstance(s, list) and len(s) == 5 and isinstance(s[0], str) and s[0] and isinstance(s[1], (int, float))
                and isinstance(s[2], (int, float)) and in_spain(s[1], s[2]) and s[3] in (0, 1)
                and isinstance(s[4], list) and all(isinstance(i, int) and 0 <= i < len(nucleos) for i in s[4]) and (s[3] == 1 or bool(s[4])))

    bad = [s[0] if isinstance(s, list) and s else s for s in items if not ok_item(s)]
    line(len(items) >= 1000 and not bad, f"{len(items)} stations (expected 1000 or more), each with a name, a position in Spain and a service" + (f" (bad: {bad[:5]})" if bad else ""))
    line(len(nucleos) == 15 and len(set(nucleos)) == 15, f"{len(nucleos)} Cercanías nuclei with distinct names (expected 15)")
    line(not any(s[1] < -9 and s[2] < 30 for s in items if ok_item(s)), "no station in the Canary Islands (no trains there)")
    line(size <= MAX_BYTES, f"estaciones.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    c = meta.get("counts") or {}
    line(c.get("stations") == len(items) and c.get("cercanias") == sum(1 for s in items if ok_item(s) and s[4]) and c.get("ld") == sum(s[3] for s in items if ok_item(s)),
         "`counts` match the items")
    line(meta.get("license") == "CC BY 4.0" and "Renfe" in str(meta.get("attribution")) and str(meta.get("source", "")).startswith("https://"),
         "licence CC BY 4.0, Renfe credit and an https source in `meta`")
    return out

"""radares.json: the fixed speed cameras and average-speed sections of the DGT for the front-page layer "Radares de la DGT",
from the interim `dgt_radares` (see pipeline/sources/dgt_radares.py).

The front page projects `lon`, `lat` itself (as it does for the stations), so the file has no map coordinates.

Format: see docs/DATA_CONTRACTS.md "radares.json". Only roads, kilometre points and numbers.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim_payload, write_web

REQUIRES = ["dgt_radares"]
PRODUCES = ["radares.json"]

MAX_BYTES = 90_000
KINDS = ["Radar fijo", "Radar de tramo"]
ATTRIBUTION = "Radares: DGT, Punto de Acceso Nacional (CC BY)."
NOTE = "La DGT no cubre Cataluña ni el País Vasco (tienen su propio servicio de tráfico)."


def build_doc(payload: dict) -> dict:
    items = payload["items"]
    return {
        "meta": {
            "date": payload["date"],
            "published": payload.get("published", ""),
            "attribution": ATTRIBUTION,
            "license": "CC BY",
            "source": "https://nap.dgt.es/en/dataset/radares-fijos-dgt",
            "terms": "https://www.dgt.es/contenido/aviso-legal/",
            "note": NOTE,
            "counts": {"total": len(items), "fixed": sum(1 for i in items if i[3] == 0), "section": sum(1 for i in items if i[3] == 1)},
        },
        "kinds": KINDS,
        "items": items,
    }


def build() -> None:
    out = build_doc(load_interim_payload("dgt_radares")["data"])
    write_web("radares.json", out)
    print(f"    radares: {out['meta']['counts']}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "radares.json"
    if not path.exists():
        return [("NOTE", "radares.json not built")]
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size)


def check_doc(doc: dict, size: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    items, meta = doc.get("items") or [], doc.get("meta") or {}
    is_n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)

    def ok_item(s) -> bool:
        return (isinstance(s, list) and len(s) == 7 and isinstance(s[0], str) and bool(s[0]) and is_n(s[1]) and is_n(s[2])
                and 27 < s[2] < 44.5 and -19 < s[1] < 5 and s[3] in (0, 1) and is_n(s[4]) and 0 <= s[4] < 2000
                and (s[5] is None or (s[3] == 1 and is_n(s[5]) and s[5] > s[4])) and isinstance(s[6], str))

    bad = [s[0] if isinstance(s, list) and s else s for s in items if not ok_item(s)]
    line(len(items) >= 500 and not bad, f"{len(items)} cameras (expected 500 or more), each with a road, a position in Spain, a type and a kilometre point" + (f" (bad: {bad[:5]})" if bad else ""))
    line(doc.get("kinds") == KINDS, "the two types are 'Radar fijo' and 'Radar de tramo'")
    line(meta.get("counts") == {"total": len(items), "fixed": sum(1 for s in items if ok_item(s) and s[3] == 0), "section": sum(1 for s in items if ok_item(s) and s[3] == 1)},
         "`counts` match the items")
    line(size <= MAX_BYTES, f"radares.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    line(meta.get("license") == "CC BY" and "DGT" in str(meta.get("attribution")) and str(meta.get("source", "")).startswith("https://")
         and "Cataluña" in str(meta.get("note")) and "País Vasco" in str(meta.get("note")),
         "licence CC BY, DGT credit, an https source and the coverage note (no Cataluña, no País Vasco) in `meta`")
    return out

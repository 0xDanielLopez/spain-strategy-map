"""recarga.json: the electric vehicle charging sites of the MITERD for the front-page layer "Puntos de recarga eléctrica",
from the interim `miterd_recarga` (see pipeline/sources/miterd_recarga.py).

The front page projects `lon`, `lat` itself (as it does for the radars), so the file has no map coordinates.

Format: see docs/DATA_CONTRACTS.md "recarga.json". Operators (companies and institutions), municipalities, positions and numbers only.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim_payload, write_web

REQUIRES = ["miterd_recarga"]
PRODUCES = ["recarga.json"]

MAX_BYTES = 650_000
ATTRIBUTION = "Puntos de recarga: MITERD, Punto de Acceso Nacional (CC BY 4.0)."


def build_doc(payload: dict) -> dict:
    items = payload["items"]
    return {
        "meta": {
            "date": payload["date"],
            "published": payload.get("published", ""),
            "attribution": ATTRIBUTION,
            "license": "CC BY 4.0",
            "source": "https://nap.dgt.es/en/dataset/puntos-de-recarga-electrica-para-vehiculos",
            "terms": "https://creativecommons.org/licenses/by/4.0/",
            "counts": {"sites": len(items), "points": sum(i[5] for i in items), "connectors": sum(i[6] for i in items)},
        },
        "operators": payload["operators"],
        "municipalities": payload["municipalities"],
        "items": items,
    }


def build() -> None:
    out = build_doc(load_interim_payload("miterd_recarga")["data"])
    write_web("recarga.json", out)
    print(f"    recarga: {out['meta']['counts']}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "recarga.json"
    if not path.exists():
        return [("NOTE", "recarga.json not built")]
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size)


def check_doc(doc: dict, size: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    items, meta = doc.get("items") or [], doc.get("meta") or {}
    ops, munis = doc.get("operators") or [], doc.get("municipalities") or []
    is_n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    is_i = lambda v, lo, hi: isinstance(v, int) and not isinstance(v, bool) and lo <= v < hi

    def ok_item(s) -> bool:
        return (isinstance(s, list) and len(s) == 7 and is_n(s[0]) and is_n(s[1]) and 27 < s[1] < 44.5 and -19 < s[0] < 5
                and is_i(s[2], 0, len(ops)) and is_i(s[3], 0, len(munis)) and (s[4] is None or (is_n(s[4]) and 0 < s[4] <= 1000))
                and is_i(s[5], 1, 1000) and is_i(s[6], 0, 10000))

    bad = [i for i, s in enumerate(items) if not ok_item(s)]
    line(len(items) >= 500 and not bad, f"{len(items)} sites (expected 500 or more), each with a position in Spain, an operator, a municipality, a power and counts" + (f" (bad rows: {bad[:5]})" if bad else ""))
    line(all(isinstance(n, str) and n.strip() for n in ops + munis) and len(set(ops)) == len(ops) and len(set(munis)) == len(munis), "operators and municipalities are non-empty and unique")
    good = [s for s in items if ok_item(s)]
    line(meta.get("counts") == {"sites": len(items), "points": sum(s[5] for s in good), "connectors": sum(s[6] for s in good)}, "`counts` match the items")
    line(size <= MAX_BYTES, f"recarga.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    line(meta.get("license") == "CC BY 4.0" and "MITERD" in str(meta.get("attribution")) and str(meta.get("source", "")).startswith("https://"),
         "licence CC BY 4.0, MITERD credit and an https source in `meta`")
    return out

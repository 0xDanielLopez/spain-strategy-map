"""aguas_bano.json: the bathing water zones of Spain (census 2025 of the MITECO, data of Náyade) for the front-page layer "Zonas de baño",
from the interim `miteco_aguas_bano` (see pipeline/sources/miteco_aguas_bano.py).

The front page projects `lon`, `lat` itself (as it does for the radars), so the file has no map coordinates.

Format: see docs/DATA_CONTRACTS.md "aguas_bano.json". Only names, types and positions.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim_payload, write_web

REQUIRES = ["miteco_aguas_bano"]
PRODUCES = ["aguas_bano.json"]

MAX_BYTES = 200_000
EXPECTED = 2296
TYPES = ["costa", "rio", "lago", "transicion"]
ATTRIBUTION = ("Zonas de baño: MITECO, censo de zonas de aguas de baño 2025 (datos de Náyade, Ministerio de Sanidad). "
               "Datos reutilizados según el aviso legal del MITECO (Ley 37/2007), citando la fuente; no es CC BY.")
LICENSE = "Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011)"
TERMS = "https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html"
SOURCE = "https://nayadeciudadano.sanidad.gob.es/"


def build_doc(payload: dict) -> dict:
    items = [[i[0], i[1], i[2], i[3], TYPES.index(i[4])] for i in payload["items"]]
    counts = {"total": len(items), **{t: sum(1 for i in items if i[4] == k) for k, t in enumerate(TYPES)}}
    counts.update({"source_rows": payload["dropped"]["source_rows"], "not_alive": payload["dropped"]["inactive"], "outside_spain": payload["dropped"]["outside_spain"]})
    return {
        "meta": {"date": payload["date"], "year": payload["year"], "attribution": ATTRIBUTION, "license": LICENSE, "source": SOURCE, "terms": TERMS, "counts": counts},
        "types": TYPES,
        "items": items,
    }


def build() -> None:
    out = build_doc(load_interim_payload("miteco_aguas_bano")["data"])
    write_web("aguas_bano.json", out)
    print(f"    aguas_bano: {out['meta']['counts']}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "aguas_bano.json"
    if not path.exists():
        return [("NOTE", "aguas_bano.json not built")]
    try:
        kept = len(load_interim_payload("miteco_aguas_bano")["data"]["items"])
    except (FileNotFoundError, KeyError):
        kept = None  # no interim here (a clean checkout): the other checks still run
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size, kept)


def check_doc(doc: dict, size: int, kept: int | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    items, meta = doc.get("items") or [], doc.get("meta") or {}
    is_n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)

    def ok_item(s) -> bool:
        return (isinstance(s, list) and len(s) == 5 and isinstance(s[0], str) and bool(s[0]) and isinstance(s[1], str) and bool(s[1].strip()) and "?" not in s[1]
                and is_n(s[2]) and is_n(s[3]) and -18.5 <= s[2] <= 4.5 and 27.5 <= s[3] <= 44 and isinstance(s[4], int) and not isinstance(s[4], bool) and 0 <= s[4] < len(TYPES))

    bad = [s[0] if isinstance(s, list) and s else s for s in items if not ok_item(s)]
    line(abs(len(items) - EXPECTED) <= EXPECTED * 0.05 and not bad, f"{len(items)} bathing zones (expected {EXPECTED} within 5 %), each named, with a position in Spain and a valid type" + (f" (bad: {bad[:5]})" if bad else ""))
    line(kept is None or len(items) == kept, f"the file has the {kept} rows the interim kept" if kept is not None else "interim not present: row count not compared")
    ids = [s[0] for s in items if isinstance(s, list) and s]
    line(len(ids) == len(set(ids)), "no duplicate ids")
    line(doc.get("types") == TYPES, "the four types are costa, rio, lago and transicion")
    good = [s for s in items if ok_item(s)]
    line(meta.get("counts", {}).get("total") == len(items) and all(meta.get("counts", {}).get(t) == sum(1 for s in good if s[4] == k) for k, t in enumerate(TYPES)), "`counts` match the items")
    line(size <= MAX_BYTES, f"aguas_bano.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    line("MITECO" in str(meta.get("attribution")) and "Náyade" in str(meta.get("attribution")) and "Ley 37/2007" in str(meta.get("license")) and str(meta.get("source", "")).startswith("https://"),
         "attribution (MITECO, Náyade), licence (Ley 37/2007) and an https source in `meta`")
    line("\u2014" not in json.dumps(doc, ensure_ascii=False), "no em dash in the file")
    return out

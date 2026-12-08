"""depuradoras.json: the urban waste water treatment plants of Spain (MITECO, questionnaire 2023 of Directive 91/271/EEC) for the front-page layer
"Depuradoras", from the interim `miterd_edar` (see pipeline/sources/miterd_edar.py).

The front page projects `lon`, `lat` itself (as it does for the radars), so the file has no map coordinates.

Format: see docs/DATA_CONTRACTS.md "depuradoras.json". Only names, sizes, loads and the declared performance.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim_payload, write_web
from ..sources.miterd_edar import SIZES

REQUIRES = ["miterd_edar"]
PRODUCES = ["depuradoras.json"]

MAX_BYTES = 320_000
EXPECTED = 2139  # 2,357 rows: 35 not active, 183 agglomerations without a plant
TREATMENTS = ["primario", "secundario", "mas_riguroso"]
ATTRIBUTION = ("Depuradoras: MITECO, depuradoras de aguas residuales urbanas, cuestionario 2023 de la Directiva 91/271/CEE. "
               "Datos reutilizados según el aviso legal del MITECO (Ley 37/2007), citando la fuente; no es CC BY.")
LICENSE = "Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011)"
TERMS = "https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html"
SOURCE = "https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/situacion-q2023.html"
NOTE = "El campo `bad` es el cumplimiento que declara cada depuradora en el cuestionario de 2023, no una medición propia. Las filas 'Sistemas de colectores sin depuradora' (aglomeraciones sin planta) no se dibujan: solo se cuentan en counts.sin_depuradora."


def build_doc(payload: dict) -> dict:
    items = [[i[0], i[1], i[2], i[3], i[4], i[5], SIZES.index(i[6]), None if i[7] is None else TREATMENTS.index(i[7]), i[8]] for i in payload["items"]]
    counts = {
        "total": len(items),
        "treatment": {**{t: sum(1 for i in items if i[7] == k) for k, t in enumerate(TREATMENTS)}, "none": sum(1 for i in items if i[7] is None)},
        "bad": {"true": sum(1 for i in items if i[8] is True), "false": sum(1 for i in items if i[8] is False), "null": sum(1 for i in items if i[8] is None)},
        "source_rows": payload["dropped"]["source_rows"],
        "not_active": payload["dropped"]["inactive"],
        "outside_spain": payload["dropped"]["outside_spain"],
        "sin_depuradora": payload["dropped"].get("sin_depuradora", 0),
    }
    return {
        "meta": {"date": payload["date"], "year": payload["year"], "attribution": ATTRIBUTION, "license": LICENSE, "source": SOURCE, "terms": TERMS, "note": NOTE, "counts": counts},
        "sizes": SIZES,
        "treatments": TREATMENTS,
        "items": items,
    }


def build() -> None:
    out = build_doc(load_interim_payload("miterd_edar")["data"])
    write_web("depuradoras.json", out)
    print(f"    depuradoras: {out['meta']['counts']}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "depuradoras.json"
    if not path.exists():
        return [("NOTE", "depuradoras.json not built")]
    try:
        kept = len(load_interim_payload("miterd_edar")["data"]["items"])
    except (FileNotFoundError, KeyError):
        kept = None
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size, kept)


def check_doc(doc: dict, size: int, kept: int | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    items, meta = doc.get("items") or [], doc.get("meta") or {}
    is_n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    is_i = lambda v: isinstance(v, int) and not isinstance(v, bool)

    def ok_item(s) -> bool:
        return (isinstance(s, list) and len(s) == 9 and isinstance(s[0], str) and bool(s[0]) and isinstance(s[1], str) and bool(s[1].strip())
                and is_n(s[2]) and is_n(s[3]) and -18.5 <= s[2] <= 4.5 and 27.5 <= s[3] <= 44
                and (s[4] is None or (is_i(s[4]) and s[4] >= 0)) and (s[5] is None or (is_i(s[5]) and s[5] >= 0))
                and is_i(s[6]) and 0 <= s[6] < len(SIZES) and (s[7] is None or (is_i(s[7]) and 0 <= s[7] < len(TREATMENTS))) and (s[8] is None or isinstance(s[8], bool)))

    bad = [s[0] if isinstance(s, list) and s else s for s in items if not ok_item(s)]
    line(abs(len(items) - EXPECTED) <= EXPECTED * 0.05 and not bad, f"{len(items)} plants (expected {EXPECTED} within 5 %), each named, with a position in Spain and valid size, treatment and `bad`" + (f" (bad: {bad[:5]})" if bad else ""))
    line(kept is None or len(items) == kept, f"the file has the {kept} rows the interim kept" if kept is not None else "interim not present: row count not compared")
    ids = [s[0] for s in items if isinstance(s, list) and s]
    line(len(ids) == len(set(ids)), "no duplicate codes")
    line(doc.get("sizes") == SIZES and doc.get("treatments") == TREATMENTS, "the size classes and the three treatment levels are the expected ones")
    good = [s for s in items if ok_item(s)]
    c = meta.get("counts", {})
    line(c.get("total") == len(items) and sum((c.get("treatment") or {}).values()) == len(items) and sum((c.get("bad") or {}).values()) == len(items)
         and c.get("bad") == {"true": sum(1 for s in good if s[8] is True), "false": sum(1 for s in good if s[8] is False), "null": sum(1 for s in good if s[8] is None)}, "`counts` match the items")
    line(size <= MAX_BYTES, f"depuradoras.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    line("MITECO" in str(meta.get("attribution")) and "Directiva 91/271/CEE" in str(meta.get("attribution")) and "Ley 37/2007" in str(meta.get("license")) and str(meta.get("source", "")).startswith("https://"),
         "attribution (MITECO, Directiva 91/271/CEE), licence (Ley 37/2007) and an https source in `meta`")
    line("\u2014" not in json.dumps(doc, ensure_ascii=False), "no em dash in the file")
    return out

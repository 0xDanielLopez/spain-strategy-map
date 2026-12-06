"""buscar.json: the small municipality index of the sidebar search box (loaded lazily by the browser).

A projection of simple.json and nothing new: the province names and, for every municipality, its first five columns
(code, name, province code, CCAA code, population). The search ranks by `rows[i][4]` (population), so the five columns stay.

Format: see docs/DATA_CONTRACTS.md "buscar.json".
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import WEB_DATA, write_web

REQUIRES = ["simple.json"]
PRODUCES = ["buscar.json"]

N_COLS = 5


def _pop(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def project(simple: dict) -> dict:
    """simple.json -> {"provinces": {code: name}, "rows": [[code, name, province, ccaa, population], ...]}."""
    provinces = {str(p["code"]): p["name"] for p in simple.get("provinces") or []}
    rows = []
    for r in (simple.get("munis") or {}).get("rows") or []:
        rows.append([str(r[0]), r[1], str(r[2]), str(r[3]), _pop(r[4])])
    return {"provinces": provinces, "rows": rows}


def build() -> None:
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    doc = project(simple)
    write_web("buscar.json", doc)
    print(f"    buscar: {len(doc['rows'])} municipalities, {len(doc['provinces'])} provinces")


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / "buscar.json"
    if not path.exists():
        return [("NOTE", "buscar.json not built")]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        simple = json.loads((web / "simple.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [("FAIL", f"buscar.json cannot be checked: {e}")]
    return check_doc(doc, simple)


def check_doc(doc: dict, simple: dict) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    src = (simple.get("munis") or {}).get("rows") or []
    rows = doc.get("rows") or []
    provinces = doc.get("provinces") or {}
    out.append(("PASS" if len(rows) == len(src) and rows else "FAIL", f"buscar.json has {len(rows)} rows, simple.json munis has {len(src)}"))
    out.append(("PASS" if [r[0] for r in rows] == [r[0] for r in src] else "FAIL", "same codes in the same order as simple.json"))
    bad = [r[0] for r, s in zip(rows, src) if len(r) != N_COLS or r != [s[0], s[1], s[2], s[3], _pop(s[4])]]
    out.append(("PASS" if not bad else "FAIL", f"every row equals the first {N_COLS} columns of the simple.json row" + (f" (differ: {bad[:5]})" if bad else "")))
    want = {str(p["code"]): p["name"] for p in simple.get("provinces") or []}
    orphan = sorted({r[2] for r in rows if r[2] not in provinces})
    out.append(("PASS" if not orphan and provinces == want else "FAIL", "every province code of the rows is in provinces, and provinces equal simple.json" + (f" (missing: {orphan[:5]})" if orphan else "")))
    sev = next((r for r in rows if r[0] == "41091"), None)
    ok = bool(sev) and sev[1] == "Sevilla" and isinstance(sev[4], int) and sev[4] > 600_000
    out.append(("PASS" if ok else "FAIL", f"41091 is Sevilla with population > 600000 ({sev})"))
    return out

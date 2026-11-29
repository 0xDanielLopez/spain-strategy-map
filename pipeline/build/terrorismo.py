"""terrorismo.json: deaths by terrorism per Spanish municipality of the act, and per year, from the Interior Ministry list of
compensated victims (see pipeline/sources/interior_fallecidos.py). All authorships; the source does not identify them.

Counts are persons. Only totals are published: no names, no per-act detail. A municipality with fewer than THRESHOLD victims is the
string "1-4", never the exact number. Format: see docs/DATA_CONTRACTS.md "terrorismo.json".
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim, write_web
from ..sources.interior_fallecidos import OFFICIAL_URL

REQUIRES = ["interior_fallecidos"]
PRODUCES = ["terrorismo.json"]

THRESHOLD = 5
BUCKET = "1-4"
MAX_BYTES = 60_000
FORBIDDEN_KEYS = {"name", "nombre", "age", "edad", "victima", "victimas", "victim"}


def bucket(n: int):
    """Exact count from THRESHOLD up, the string "1-4" below it (a municipality without victims is absent)."""
    if n < 1:
        raise ValueError("a municipality without victims is not listed")
    return n if n >= THRESHOLD else BUCKET


def build_doc(data: dict) -> dict:
    esp = {str(y): n for y, n in sorted(data["anual"]["espana"].items(), key=lambda kv: int(kv[0]))}
    ext = {str(y): n for y, n in sorted(data["anual"]["extranjero"].items(), key=lambda kv: int(kv[0]))}
    en_espana, extranjero = sum(esp.values()), sum(ext.values())
    if (data["total"] != data["printed_total"] or en_espana + extranjero != data["total"] or sum(data["municipios"].values()) != en_espana
            or en_espana != data["en_espana"] or extranjero != data["extranjero"]):
        raise ValueError("terrorismo: the totals do not add up (parsed, printed, Spain, abroad, municipalities)")
    return {
        "meta": {
            "titulo": "Víctimas mortales del terrorismo por municipio del acto",
            "universo": "Todas las autorías. Personas fallecidas incluidas en el listado de indemnizados del Ministerio del Interior; "
                        "la fuente no identifica la autoría.",
            "origen": "Origen de los datos: Ministerio del Interior",
            "url": OFFICIAL_URL,
            "fecha_documento": "2022-03-21",
            "fecha_enlace": "2022-08-11",
            "elaboracion": "Elaboración propia a partir del listado; el Ministerio del Interior no participa ni respalda este mapa.",
            "total": data["total"], "en_espana": en_espana, "extranjero": extranjero, "umbral": THRESHOLD,
        },
        "municipios": {c: bucket(n) for c, n in sorted(data["municipios"].items())},
        "anual": {"espana": esp, "extranjero": ext},
    }


def build() -> None:
    write_web("terrorismo.json", build_doc(load_interim("interior_fallecidos")))


def forbidden_keys(doc, path: str = "") -> list[str]:
    out: list[str] = []
    if isinstance(doc, dict):
        for k, v in doc.items():
            if isinstance(k, str) and k.lower() in FORBIDDEN_KEYS:
                out.append(f"{path}/{k}")
            out += forbidden_keys(v, f"{path}/{k}")
    elif isinstance(doc, list):
        for i, v in enumerate(doc):
            out += forbidden_keys(v, f"{path}[{i}]")
    return out


def check_doc(doc: dict, size: int, known: set[str] | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    meta, munis, anual = doc.get("meta") or {}, doc.get("municipios") or {}, doc.get("anual") or {}
    esp, ext = sum((anual.get("espana") or {}).values()), sum((anual.get("extranjero") or {}).values())
    line(esp + ext == meta.get("total"), f"terrorismo.json: yearly counts add up to meta.total ({esp} + {ext} = {esp + ext}, meta {meta.get('total')})")
    line(esp == meta.get("en_espana") and ext == meta.get("extranjero"), "terrorismo.json: meta.en_espana and meta.extranjero match the yearly counts")
    bad = [c for c, v in munis.items() if not (v == BUCKET or (isinstance(v, int) and not isinstance(v, bool) and v >= meta.get("umbral", THRESHOLD)))]
    line(not bad, "terrorismo.json: every municipal value is an integer of at least the threshold or the string \"1-4\"" + (f" (bad: {bad[:5]})" if bad else ""))
    notcode = [c for c in munis if not (len(c) == 5 and c.isdigit()) or (known is not None and c not in known)]
    line(not notcode, "terrorismo.json: every key is an INE code of the municipalities table" + (f" (unknown: {notcode[:5]})" if notcode else ""))
    stray = forbidden_keys(doc)
    line(not stray, "terrorismo.json: no personal keys (name, age, victim)" + (f" ({stray[:3]})" if stray else ""))
    line(size < MAX_BYTES, f"terrorismo.json: {size / 1e3:.1f} kB (limit {MAX_BYTES // 1000} kB)")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "terrorismo.json"
    if not path.exists():
        return [("NOTE", "terrorismo.json not built")]
    simple_path = Path(web_dir) / "simple.json"
    known = {r[0] for r in json.loads(simple_path.read_text(encoding="utf-8"))["munis"]["rows"]} if simple_path.exists() else None
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size, known)

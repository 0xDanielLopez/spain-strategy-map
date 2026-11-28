"""pmp.json: how many days the town halls, the provincial bodies and the autonomous communities take to pay their suppliers.

Hacienda's Periodo Medio de Pago, month by month from 2024-08. `months` is the ascending list of "YYYY-MM"; every series `s` /
list has one value per month (days, or null when the entity had no figure that month). The legal limit is 30 days.

* `ayuntamientos`: {INE code: {n: name, s: [...]}} for the ~106 town halls that report every month (matched to INE by name +
  province; the ones that did not match are counted in `meta.unmatched`, never guessed).
* `provinciales`: {entity name: [...]} diputaciones, consejos and cabildos, as Hacienda names them; a body renamed in the files is
  one series under its current name (explicit `PROVINCIAL_ALIASES` in the source), and a body with no figure in any month is left out
  (`meta.provinciales_without_figures`).
* `ccaa`: {community name: [...]}.

Only public bodies and numbers: no persons. The data is published about two months late.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources.hacienda_pmp import ATTRIBUTION, LEGAL_LIMIT_DAYS

REQUIRES = ["hacienda_pmp"]
PRODUCES = ["pmp.json"]

MAX_STALE_MONTHS = 4
# The spec expected 0-400 days, but real cells are higher (Jaén 690.62 days in 2024-08, Parla 432.32 in 2024-12 are the file's own
# figures), so the hard bound is 0-1000 and the values above 400 are only counted in a NOTE.
VALUE_RANGE = (0, 1000)
EXPECTED_MAX = 400
MIN_TOWN_HALLS = 100


def month_label(month: str) -> str:
    names = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    return f"{names[int(month[5:]) - 1]} de {month[:4]}"


def build_doc(p: dict) -> dict:
    info = BY_ID["hacienda_pmp"].info
    latest = p["months"][-1]
    return {
        "meta": {
            "source": f"{info.publisher}: {info.title.removeprefix('Hacienda: ')}",  # the title repeats the publisher
            "attribution": f"{ATTRIBUTION}, {month_label(latest)}",
            "license": info.license,
            "url": info.homepage,
            "latest_month": latest,
            "latest_label": month_label(latest),
            "published_through": p["published_through"],
            "legal_limit_days": LEGAL_LIMIT_DAYS,
            "unit": "días",
            "counts": {"months": len(p["months"]), "ayuntamientos": len(p["ayuntamientos"]), "provinciales": len(p["provinciales"]),
                       "ccaa": len(p["ccaa"])},
            "unmatched": len(p["unmatched"]),
            "provinciales_without_figures": p.get("provinciales_without_figures", []),
            "note": ("Periodo medio de pago a proveedores en días, mes a mes. El plazo legal es de 30 días. Los ayuntamientos son los "
                     "unos 106 que informan cada mes (los grandes); el resto solo informa cada trimestre y no está aquí. El dato local "
                     "llega unos 2 meses tarde: los meses sin cifra salen vacíos. Una entidad sin cifra un mes (no informó) es null, nunca 0. "
                     "Un ente que cambió de nombre en los ficheros (Cabildo de Lanzarote) es una sola serie; uno sin cifra en ningún mes "
                     "(Consejo Insular de Formentera) no se incluye."),
        },
        "months": p["months"],
        "ayuntamientos": {a["code"]: {"n": a["name"], "s": a["s"]} for a in sorted(p["ayuntamientos"], key=lambda a: a["code"])},
        "provinciales": {x["name"]: x["s"] for x in p["provinciales"]},
        "ccaa": {x["name"]: x["s"] for x in p["ccaa"]},
    }


def build() -> None:
    payload = load_interim("hacienda_pmp")
    doc = build_doc(payload)
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"pmp.json: possible personal data, not written: {bad[:5]}")
    write_web("pmp.json", doc)
    m = doc["meta"]
    print(f"    pmp: {m['counts']['ayuntamientos']} town halls ({m['unmatched']} unmatched), {m['counts']['provinciales']} provincial bodies, "
          f"{m['counts']['ccaa']} CCAA, {len(doc['months'])} months up to {m['latest_month']}")
    if payload["unmatched"]:
        print(f"    ! unmatched town halls: {payload['unmatched']}")


def _months_old(latest: str, today: date) -> int:
    return (today.year - int(latest[:4])) * 12 + today.month - int(latest[5:])


def check(web_dir, today: date | None = None) -> list[tuple[str, str]]:
    path = Path(web_dir) / "pmp.json"
    if not path.exists():
        return [("NOTE", "pmp.json no construido (opcional)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    months = d.get("months") or []
    series = [("ayuntamiento " + c, a.get("s")) for c, a in (d.get("ayuntamientos") or {}).items()]
    series += [("entidad " + n, s) for n, s in (d.get("provinciales") or {}).items()]
    series += [("ccaa " + n, s) for n, s in (d.get("ccaa") or {}).items()]
    if not months or months != sorted(set(months)):
        return [("FAIL", "pmp.json: months must be an ascending list without repeats")]
    bad_len = [n for n, s in series if not isinstance(s, list) or len(s) != len(months)]
    out.append(("FAIL", f"pmp.json: series with the wrong length: {bad_len[:3]}") if bad_len else ("PASS", f"pmp.json: {len(series)} series, one value per month ({len(months)})"))
    lo, hi = VALUE_RANGE
    outside = [n for n, s in series if isinstance(s, list) for v in s if v is not None and not (isinstance(v, (int, float)) and lo <= v <= hi)]
    out.append(("FAIL", f"pmp.json: values outside {lo}-{hi} days or not numbers: {outside[:3]}") if outside else ("PASS", f"pmp.json: every value is between {lo} and {hi} days"))
    high = sorted({n for n, s in series if isinstance(s, list) for v in s if isinstance(v, (int, float)) and v > EXPECTED_MAX})
    if high:
        out.append(("NOTE", f"pmp.json: {len(high)} series have a month above {EXPECTED_MAX} days (real figures of the file): {high[:4]}"))
    n_town = len(d.get("ayuntamientos") or {})
    out.append(("PASS" if n_town >= MIN_TOWN_HALLS else "FAIL", f"pmp.json: {n_town} town halls matched to an INE code (at least {MIN_TOWN_HALLS})"))
    codes = {c for c in d.get("ayuntamientos") or {}}
    badc = [c for c in codes if not (len(c) == 5 and c.isdigit())]
    counties = Path(web_dir) / "counties.json"
    if counties.exists():
        known = {r[0] for r in json.loads(counties.read_text(encoding="utf-8")).get("rows", [])}
        badc += [c for c in codes if c not in known]
    out.append(("FAIL", f"pmp.json: town-hall codes that are not known INE codes: {sorted(set(badc))[:5]}") if badc else ("PASS", "pmp.json: every town-hall code is a known INE code"))
    age = _months_old(months[-1], today or date.today())
    out.append(("PASS" if age <= MAX_STALE_MONTHS else "WARN", f"pmp.json: latest month {months[-1]} is {age} months old (limit {MAX_STALE_MONTHS})"))
    if not (d.get("meta") or {}).get("attribution") or not (d.get("meta") or {}).get("license"):
        out.append(("FAIL", "pmp.json: meta needs attribution and license"))
    bad = privacy_violations(d)
    out.append(("FAIL", f"pmp.json: possible personal data {bad[:3]}") if bad else ("PASS", "pmp.json: privacy structure clean (names of public bodies and numbers only)"))
    return out

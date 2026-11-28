"""simple_series.json: yearly series of age, over-65 share, household size and density for the front page (loaded lazily).

Reads the ine_series interim (Atlas de distribución de renta de los hogares, table 30832: `age`, `over65`, `household`,
`adrh_pop`) and simple.json (which municipalities, their province) plus counties.json / gisco_lau for the area, the same
area simple.json uses for density. Income stays in simple.json `series` (not moved).

Format: see docs/DATA_CONTRACTS.md "simple_series.json". Arrays are aligned to `years`, `null` for a gap (never 0).
Aggregates (province, nation): density = total Atlas population over the FULL area of the municipalities (a municipality
without a value that year still counts with its area); age, elderly and household = population-weighted means, chain-linked
from the last year backwards so that the Atlas coverage change of 2020 (small municipalities enter) does not show as a change
of the indicator, and the last year uses the weights of the snapshot so it equals simple.json.
"""

from __future__ import annotations

import json

from ..core.store import WEB_DATA, load_interim, load_interim_payload, write_web

REQUIRES = ["ine_series", "gisco_lau", "counties.json", "simple.json"]
PRODUCES = ["simple_series.json"]

MAX_BYTES = 2_000_000
# output key -> (ine_series field, decimals)
KEYS = {"age_mean": ("age", 2), "elderly": ("over65", 2), "household": ("household", 2), "density": (None, 0)}


def _round(x: float | None, nd: int):
    if x is None:
        return None
    return int(round(x)) if nd == 0 else round(x, nd)


def aggregate(items: list[tuple], density: bool) -> float | None:
    """items: (value, weight, area_km2) per municipality for one year. Weighted mean over the items with a value and a
    weight, or for density sum(weight) / sum(area) over ALL items (a municipality without a value that year still counts
    with its area, otherwise the density of a province is inflated when small municipalities are missing)."""
    if density:
        a = sum(i[2] for i in items)
        return sum(i[1] or 0 for i in items) / a if a else None
    num = den = 0.0
    for v, w, _ in items:
        if v is not None and w:
            num += v * w
            den += w
    return num / den if den else None


def chain(full: list, step: list) -> list:
    """Continuous series from the LAST year backwards. full[i] = aggregate over everything with a value in year i;
    step[i] = (mean of year i, mean of year i+1) over the panel with a value in BOTH years (or None). The last year keeps
    its full value (so it matches the snapshot); each earlier year = next year's value + the change on the panel. A change
    of coverage (small municipalities enter the Atlas in 2020) then does not read as a change of the indicator."""
    n = len(full)
    out: list = [None] * n
    out[-1] = full[-1]
    for i in range(n - 2, -1, -1):
        s = step[i]
        out[i] = None if out[i + 1] is None or s is None else out[i + 1] + (s[0] - s[1])
    return out


def build() -> None:
    series = load_interim("ine_series")
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    counties = json.loads((WEB_DATA / "counties.json").read_text(encoding="utf-8"))
    gis = {g["code"]: g for g in load_interim("gisco_lau")["municipalities"]}
    ci = {k: i for i, k in enumerate(counties["columns"])}
    area = {}
    for r in counties["rows"]:
        if r[0] in gis:
            area[r[0]] = r[ci["land_km2"]] or gis[r[0]]["area_km2"]

    years = [str(y) for y in range(simple["series"]["years"][0], simple["series"]["years"][-1] + 1)]
    by_code = series["municipalities"]
    prov = {row[0]: row[2] for row in simple["munis"]["rows"]}
    codes = list(prov)
    # Municipalities that existed in the Atlas but are not in simple.json (merged: 36011 and 36012 into 36902, 2015 only).
    # Their people count in the province and nation; their area is already in the successor.
    orphans = [c for c in by_code if c not in prov and c[:2] in set(prov.values())]
    allc = codes + orphans
    prov_of = {**prov, **{c: c[:2] for c in orphans}}
    simple_pop = {row[0]: row[4] for row in simple["munis"]["rows"]}
    ind = {i["key"]: i for i in simple["indicators"]}
    last = years[-1]

    out: dict = {}
    per_muni: dict = {}
    for key, (field, nd) in KEYS.items():
        dens = key == "density"
        # Last year weighted like the snapshot when it is the same year (Atlas 2024 values, simple.json population), so the
        # right end of the series equals the snapshot instead of differing by the weights.
        use_snap = not dens and str(ind[key]["year"]) == last
        # per municipality, per year: (value, weight, area)
        raw: dict[str, list[tuple]] = {}
        for c in allc:
            m = by_code.get(c) or {}
            pop = m.get("adrh_pop") or {}
            vals = m.get(field) or {} if field else {}
            row = []
            for y in years:
                w = pop.get(y)
                if use_snap and y == last and c in simple_pop:
                    w = simple_pop[c]
                v = (w / area[c] if w and area.get(c) else None) if dens else vals.get(y)
                row.append((v, w, area.get(c) or 0))
            raw[c] = row
        # Decimals: the snapshot rounds age/elderly/household to 2, so the series does too (density: integer).
        munis = {c: [_round(t[0], nd) for t in raw[c]] for c in codes}
        by_p: dict[str, list[str]] = {}
        for c in allc:
            by_p.setdefault(prov_of[c], []).append(c)

        def agg(cs: list[str]) -> list:
            if dens:
                return [_round(aggregate([raw[c][i] for c in cs], True), nd) for i in range(len(years))]
            full = [aggregate([raw[c][i] for c in cs if raw[c][i][0] is not None], False) for i in range(len(years))]
            step = []
            for i in range(len(years) - 1):
                panel = [c for c in cs if raw[c][i][0] is not None and raw[c][i + 1][0] is not None]
                a = aggregate([raw[c][i] for c in panel], False)
                b = aggregate([raw[c][i + 1] for c in panel], False)
                step.append(None if a is None or b is None else (a, b))
            return [_round(x, nd) for x in chain(full, step)]

        out[key] = {"nation": agg(allc), "provinces": {p: agg(cs) for p, cs in sorted(by_p.items())}}
        per_muni[key] = munis

    doc = {
        "meta": {
            "sources": "INE, Atlas de distribución de renta de los hogares (tabla 30832), indicadores demográficos por año. "
                       "La densidad es la población del Atlas dividida por la superficie municipal (Eurostat GISCO, © EuroGeographics). "
                       "En provincias y total, la edad media, el porcentaje de mayores y el tamaño del hogar se encadenan desde el último año "
                       "para que la entrada de los municipios pequeños en el Atlas (2020) no parezca un cambio real.",
            "snapshot": {k: {"year": ind[k]["year"], "source": ind[k]["source"]} for k in KEYS},
            "built": load_interim_payload("ine_series")["vintage"] + "."},
        "years": [int(y) for y in years],
        "indicators": out,
        # one entry per municipality: one array per indicator, in the order of `keys` (the code is stored once)
        "keys": list(KEYS),
        "munis": {c: [per_muni[k][c] for k in KEYS] for c in codes},
    }
    text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False)
    if len(text.encode()) > MAX_BYTES:
        raise RuntimeError(f"simple_series.json is {len(text.encode()) / 1e6:.2f} MB, over the {MAX_BYTES / 1e6:.1f} MB limit")
    write_web("simple_series.json", doc)

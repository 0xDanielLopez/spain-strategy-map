"""Electoral Atlas of the Spanish Second Republic (1931-1936): municipal results of the general elections of 1933 and 1936.

Source: Rodon, T., Vall-Prat, P. and Martin Alvarez, D. (2026), "Electoral Atlas of the Spanish Second Republic (1931-1936)", CORA.
Repositori de Dades de Recerca (Dataverse of the UPF), doi 10.34810/DATA3274, version 2.1, CC BY-NC-SA 4.0 (NON-COMMERCIAL, share-alike).
One file is read: `dataset_muni_vote_shares_wide.csv` (Dataverse datafile 521357, pinned by the md5 that the Dataverse API reports for version 2.1).
';' separated, decimal comma, `NA` = missing, one row per municipality of the 1930s and election (first round: `elect_round` 1).

The columns kept are counts only (votes per bloc, total votes, electors, voters), the precinct completeness and the flags that say where a row
cannot be used. The names of the municipalities and the `data_source` column are NOT kept, nor the shares of the Atlas (the builder recomputes
them from the counts with the Atlas's own definition, see docs/DATA_CONTRACTS.md "historia_elecciones_republica.json").
Everything derived from this source goes only into web/data/historia_elecciones_republica.json (its own licence), never into another file.
Standard library only.
"""

from __future__ import annotations

import csv

from ..core import fetch
from ..core.source import Source, SourceInfo

DOI = "10.34810/DATA3274"
VERSION = "2.1"
RECORD_URL = "https://doi.org/10.34810/DATA3274"
FILE_ID = 521357
FILE_NAME = "dataset_muni_vote_shares_wide.csv"
FILE_URL = f"https://dataverse.csuc.cat/api/access/datafile/{FILE_ID}"
FILE_MD5 = "e443f234240e98789ee076955ec41889"
LICENSE_NAME = "CC BY-NC-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode"
CITATION = (
    'Rodon, Toni; Vall-Prat, Pau; Martín Álvarez, Diego, 2026, "Electoral Atlas of the Spanish Second Republic (1931-1936)", '
    "https://doi.org/10.34810/DATA3274, CORA. Repositori de Dades de Recerca."
)
YEARS = (1933, 1936)
# The 15 `platform_summ` keys of the Atlas, in the column order of the file. The CSV columns are `sum_votes_<key>`.
BLOCS = [
    "center_right_republican_platforms", "communist_and_other_lw_platforms", "left_wing_republican_platforms", "other",
    "right_wing_regionalist_platforms", "right_wing_platforms", "socialist_platforms", "blank_and_null",
    "left_wing_republican_socialist_coalition", "left_wing_regionalist_platforms", "basque_nat_coal", "left_coalition",
    "right_coalition", "centrist_platforms", "republican_socialist_coalition",
]
REQUIRED = (["cod_mun", "cod_prov", "prov", "circuns", "majority_seats", "elect_round", "year", "elect", "votant", "total_votes", "total_sections", "missing_sections",
             "completeness_pct", "raw_data_origin"]
            + [f"sum_votes_{b}" for b in BLOCS] + [f"pct_original_{b}" for b in BLOCS] + [f"pct_combined_{b}" for b in BLOCS])


def num(text: str) -> float | None:
    """A number of the file (decimal comma) or None for NA / empty."""
    t = text.strip()
    if t in ("", "NA"):
        return None
    return float(t.replace(",", "."))


def count(text: str, what: str) -> int | None:
    """A whole, non-negative count or None for NA."""
    v = num(text)
    if v is None:
        return None
    if v < 0 or v != int(v):
        raise ValueError(f"atlas_republica: {what} {text!r} is not a whole number of 0 or more")
    return int(v)


def parse(path) -> dict:
    """{"provinces": {code: name}, "rows": {year: [row]}, "dropped": {year: n}}.

    A row is a dict: cod, prov (2-digit code), elect, votant, total (all None for NA), votes {bloc: int} (only blocs that are not NA),
    comp (completeness_pct or None when the Atlas has none), pct (True when a printed percentage exists for any bloc: pct_original or
    pct_combined), origin, circ (name of the electoral constituency: only to tell merged municipalities that voted in different ones) and seats
    (`majority_seats`, the votes an elector could cast). Rows of a second round are dropped and counted. Two rows with the same (year, code) raise.
    """
    rows: dict[int, list] = {y: [] for y in YEARS}
    seen: set[tuple[int, str, str]] = set()
    dropped = {y: 0 for y in YEARS}
    provinces: dict[str, str] = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f, delimiter=";")
        missing = [c for c in REQUIRED if c not in (rd.fieldnames or [])]
        if missing:
            raise ValueError(f"atlas_republica: columns missing from the file: {missing[:5]}")
        for r in rd:
            year = int(r["year"])
            if year not in rows:
                raise ValueError(f"atlas_republica: unexpected election year {year}")
            if r["elect_round"] not in ("1", "2"):
                raise ValueError(f"atlas_republica: elect_round {r['elect_round']!r}")
            if r["elect_round"] != "1":
                dropped[year] += 1
                continue
            code = r["cod_mun"]
            if (year, code, "1") in seen:
                raise ValueError(f"atlas_republica: two rows for {code} in {year}")
            seen.add((year, code, "1"))
            prov = r["cod_prov"]
            if len(prov) != 2 or not prov.isdigit():
                raise ValueError(f"atlas_republica: province code {prov!r}")
            provinces.setdefault(prov, r["prov"])
            votes = {}
            for b in BLOCS:
                v = count(r[f"sum_votes_{b}"], f"sum_votes_{b} of {code}")
                if v is not None:
                    votes[b] = v
            comp = num(r["completeness_pct"])
            if comp is not None and not 0 <= comp <= 100:
                raise ValueError(f"atlas_republica: completeness_pct {comp} of {code}")
            rows[year].append({
                "cod": code, "prov": prov, "elect": count(r["elect"], "elect"), "votant": count(r["votant"], "votant"),
                "total": count(r["total_votes"], "total_votes"), "votes": votes, "comp": comp,
                "pct": any(r[f"{k}_{b}"] not in ("NA", "") for k in ("pct_original", "pct_combined") for b in BLOCS),
                "origin": r["raw_data_origin"], "circ": r["circuns"], "seats": count(r["majority_seats"], "majority_seats"),
            })
    return {"provinces": provinces, "rows": {str(y): v for y, v in rows.items()}, "dropped": {str(y): n for y, n in dropped.items()}}


class AtlasRepublica(Source):
    info = SourceInfo(
        id="atlas_elecciones_republica",
        title="Atlas Electoral de la Segunda República: elecciones generales de 1933 y 1936 por municipio",
        publisher="Toni Rodon, Pau Vall-Prat y Diego Martín Álvarez (Universitat Pompeu Fabra)",
        homepage=RECORD_URL,
        license=f"{LICENSE_NAME} (solo uso no comercial, compartir igual; {LICENSE_URL}). Citar: {CITATION} Fichero de datos con licencia propia "
        "(web/data/historia_elecciones_republica.json).",
        description="Votos por bloque político, votos totales, electores y votantes de cada municipio de los años treinta en las elecciones generales de "
        "noviembre de 1933 y febrero de 1936 (primera vuelta), con el código INE de la época. Se asigna a los municipios de hoy con el cruce de mapSpainHist.",
        used_for=["Datos: elecciones de 1933 y 1936 por municipio actual (web/data/historia_elecciones_republica.json, con su propia licencia CC BY-NC-SA 4.0)"],
    )

    def fetch(self, force=False):
        if self.offline and (self.raw_dir / FILE_NAME).exists():
            return
        fetch.download(self.id, FILE_URL, FILE_NAME, force=force, expect_binary=True, expect_hash=("md5", FILE_MD5))

    def process(self):
        path = self.raw_dir / FILE_NAME
        if not path.exists():
            raise FileNotFoundError(f"{path} missing (run fetch {self.id})")
        out = parse(path)
        out["vintage"] = f"Atlas Electoral de la Segunda República v{VERSION} (Rodon, Vall-Prat y Martín Álvarez 2026, doi {DOI})"
        out["_files"] = [FILE_NAME]
        return out

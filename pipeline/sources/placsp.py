"""Public procurement of Spanish town halls in 2025, from the Plataforma de Contratacion del Sector Publico.

Source: PLACSP open data (Atom feeds with CODICE/UBL entries), the yearly ZIPs of the "perfiles del contratante"
(without minor contracts) and of the aggregated regional platforms (without minor contracts). Reuse with attribution.
The ZIPs hold ~24 GB of XML: they are NEVER extracted; every member is streamed with zipfile + iterparse.

AGGREGATES ONLY. Nothing about who won a contract is read, kept or written: no winner, no NIF of a winner, no tender title,
no body name, no link. Per lot only: result code, award year, offers received, awarded amount (without VAT), procedure
and contracting-system codes. Output = numbers per municipality (see `aggregate`).

Which town hall a lot belongs to (fix 2 and 3). A body belongs to the municipality with INE code X when, in this order:
  own     its own DIR3 code is a town hall: "L01" + 5-digit INE + 1 check character;
  chain   ANY body in its ParentLocatedParty chain carries such a DIR3 (districts, organismos autonomos: Madrid has
          1,424 lots under the town hall itself and about 3,600 with its organisations);
  dir3    its own DIR3 code is a unit of a town hall in the official DIR3 list (source `dir3_eell`);
  nif     its NIF is the NIF of a town hall or of one of its units in that same official list (source `dir3_eell`): this is
          the only way to place the platforms that publish WITHOUT DIR3 (Cataluna, Pais Vasco, Navarra).
No name matching, ever. Municipal companies, foundations and consortia are NOT part of "ayuntamiento y sus organismos".
The official DIR3 list files many of them under type AY/OA, so the NIF legal-form letter (the official classification of
the NIF) decides: a body whose NIF starts with a company, foundation or association letter (PRIVATE_FORM_LETTERS in
`dir3_eell`) is not placed by ANY route, and `dir3_eell` does not keep such units. Only NIF letters P, Q, S and bodies
with no valid NIF can be placed. Measured on the 2025 data, before this rule 2,095 lots (about 2.6 % of the amount) of
companies with an A or B NIF were counted as town hall.
Bodies that publish without DIR3 whose NIF starts with "P" and that no official list places are only counted in
"unmatched_p". Only the LATEST version of each entry (key = entry <id>, by <updated>) counts. A tender seen in both ZIPs
under the same (body, ContractFolderID) is kept once (the newest version).

One lot, one amount (`lot_results`). A lot is counted once even when several TenderResult rows name it. The row that
wins is the LAST one in the file, with one exception that does not depend on the order of the file: when that last row is
an awarded one (code 2, 8, 9) with no amount or an amount of 0 and an EARLIER row of the same lot is an awarded one of the
same year with an amount above 0, the lot takes the amount (and the offers count, if the last row has none) of the last
such earlier row. Without it, a lot formalised (code 9) and then re-published as awarded (code 8) with 0 would be lost
(measured: 4 lots in Madrid, 142.5 M EUR). Two rows with different non-zero amounts: the last row wins (documented, not
verified: it may be a correction or a second award). Rows of a lot with an empty id are one lot.

Award date. Only AwardDate gives the award year. The aggregated regional platforms ZIP carries no AwardDate on any of its
awarded rows (Navarra, Galicia and the Catalan and Basque feeds), so in 2025 it adds 0 lots; every lot counted comes from
the "perfiles del contratante" ZIP. Using the formalisation date (Contract/IssueDate) as a fallback would add 1,185 lots in
228 municipalities, but it is a different date and it is NOT used. Both ZIPs are still read and cited.

Code lists (official CODICE lists, listURI of the entries themselves, https://contrataciondelestado.es/codice/cl/...):
  TenderResultCode 2.09  AWARDED_RESULT_CODES = 2 (finally awarded), 8 (awarded), 9 (formalised) count as awarded.
                         1 provisional, 3 void, 4 abandoned, 5 revoked, 6/7 void, 10 best rated and 11 "encargo"
                         (in-house assignment, no competition) do NOT count; they are only tallied in stats.
  SyndicationTenderingProcessCode 2.07 (ProcedureCode):
                         1 open, 2 restricted, 3 negotiated WITHOUT publicity, 4 negotiated with publicity,
                         5 competitive dialogue, 6 minor contract, 7 derived from a framework agreement,
                         8 design contest, 9 simplified open, 10 innovation partnership, 11 derived from an innovation
                         partnership, 12 based on a dynamic purchasing system, 13 tender with negotiation,
                         100 "normas internas" (own internal rules), 999 other.
  ContractingSystemTypeCode 2.08 (TenderingProcess/ContractingSystemCode):
                         0 not applicable, 1 establishes a framework agreement, 2 establishes a dynamic purchasing
                         system, 3 contract based on a framework agreement, 4 contract based on a dynamic purchasing system.
  ContractCode 2.08      TypeCode 3 works, 2 services, 1 supplies, 21/22/31/32 concessions, rest other.

Single bid (fix 1). "One offer" is an artefact unless the lot had a real competition. COMPETITIVE lots are those whose
procedure is in COMPETITIVE_PROCEDURES (1, 2, 4, 5, 8, 9, 10, 13) AND whose ContractingSystemCode is not 3 or 4. Left out
of the single-bid denominator and numerator:
  procedure 7   derived from a framework agreement: the price and the firms were fixed when the agreement was awarded;
  procedure 11  derived from an innovation partnership: same reason;
  procedure 12  based on a dynamic purchasing system: only the firms already admitted can offer;
  system 3, 4   the same two cases seen from the system code (a lot can carry one without the other);
  procedure 3   negotiated without publicity: no call for bids; it is its own lens (negotiated share) instead;
  procedure 100 own internal rules (not a Ley de Contratos procedure);
  procedure 999 other / unknown, and any code missing from the list; 6 minor contract (not in this source anyway).
Lots whose number of offers is missing are not in the denominator either.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from ..core import fetch
from ..core.paths import INTERIM, RAW
from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text, load_interim
from .dir3_eell import is_private_form

BULK_DIR = "placsp_bulk"
ZIPS = {
    "perfiles": "licitacionesPerfilesContratanteCompleto3_2025.zip",
    "agregadas": "PlataformasAgregadasSinMenores_2025.zip",
}
URLS = {
    "perfiles": "https://contrataciondelestado.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3_2025.zip",
    "agregadas": "https://contrataciondelestado.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores_2025.zip",
}
YEAR = 2025
AWARDED_RESULT_CODES = {"2", "8", "9"}
COMPETITIVE_PROCEDURES = {"1", "2", "4", "5", "8", "9", "10", "13"}
NEGOTIATED_PROCEDURE = "3"
FRAMEWORK_OR_DPS_SYSTEMS = {"3", "4"}
VIAS = ("own", "chain", "dir3", "nif")

DIR3_RE = re.compile(r"^L01([0-9]{5})[0-9A-Z]$")
NIF_RE = re.compile(r"^[A-Z][0-9]{7}[0-9A-Z]$")


# ------------------------------------------------------------------ XML helpers

def ln(tag: str) -> str:
    return tag.rpartition("}")[2]


def kids(el, name):
    return [c for c in el if ln(c.tag) == name]


def kid(el, name):
    for c in el:
        if ln(c.tag) == name:
            return c
    return None


def path(el, *names):
    for n in names:
        if el is None:
            return None
        el = kid(el, n)
    return el


def text(el) -> str:
    return (el.text or "").strip() if el is not None else ""


def to_float(s: str):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def to_int(s: str):
    try:
        return int(s)
    except (TypeError, ValueError):
        return None


def normalize_nif(raw: str | None) -> str:
    return re.sub(r"[\s.\-]", "", raw or "").upper()


def stamp(updated: str) -> int:
    """ISO timestamp -> sortable int (local time, enough to order versions)."""
    digits = re.sub(r"\D", "", (updated or "")[:19])
    return int(digits) if digits else 0


# ------------------------------------------------------------------ body -> municipality

class Resolver:
    """Official links body -> INE code (see the module docstring). Built from the `dir3_eell` interim."""

    def __init__(self, by_code: dict | None = None, by_nif: dict | None = None):
        self.by_code = by_code or {}
        self.by_nif = by_nif or {}

    @classmethod
    def load(cls) -> "Resolver":
        d = load_interim("dir3_eell")
        return cls(d["by_code"], d["by_nif"])

    def resolve(self, dir3: str, chain_dir3: list[str], nif: str):
        """(ine, via) or None. via is one of VIAS. A body with a company/foundation NIF is never placed (module docstring)."""
        if is_private_form(nif):
            return None
        m = DIR3_RE.match(dir3)
        if m:
            return m.group(1), "own"
        for c in chain_dir3:
            m = DIR3_RE.match(c)
            if m:
                return m.group(1), "chain"
        if dir3 in self.by_code:
            return self.by_code[dir3], "dir3"
        if nif in self.by_nif:
            return self.by_nif[nif], "nif"
        return None


def party_ids(party) -> tuple[str, str]:
    """(DIR3, NIF) of a Party element, upper-cased; "" when absent."""
    dir3 = nif = plat = ""
    for pid in kids(party, "PartyIdentification"):
        idel = kid(pid, "ID")
        scheme = idel.get("schemeName", "") if idel is not None else ""
        if scheme == "DIR3" and not dir3:
            dir3 = text(idel).upper()
        elif scheme == "NIF" and not nif:
            nif = normalize_nif(text(idel))
        elif scheme == "ID_OC_PLAT" and not plat:
            plat = normalize_nif(text(idel))
    # The Navarra platform has no NIF/DIR3 but its body id (ID_OC_PLAT) IS the body's NIF (e.g. a town hall's "P31..."
    # NIF). It is only used for an exact lookup in the official DIR3 NIF table, so a platform-internal id (Basque and
    # Catalan ones look like "24446_25084_25090") never matches anything.
    if not nif and NIF_RE.match(plat):
        nif = plat
    return dir3, nif


def chain_dir3(el, depth: int = 0) -> list[str]:
    """DIR3 codes of every body in the ParentLocatedParty chain under `el` (nearest first)."""
    out: list[str] = []
    if depth > 12:
        return out
    for p in kids(el, "ParentLocatedParty"):
        for pid in kids(p, "PartyIdentification"):
            idel = kid(pid, "ID")
            if idel is not None and idel.get("schemeName", "") == "DIR3":
                out.append(text(idel).upper())
        out += chain_dir3(p, depth + 1)
    return out


# ------------------------------------------------------------------ entry parsing

def parse_entry(entry, resolver: Resolver):
    """One <entry> -> dict (or None without ContractFolderStatus). Winners are never read.

    Returns {"id", "updated", "folder", "key", "ine", "via", ...} for a body that resolves to a town hall, and
    {"id", "updated", "ine": None, "p": bool} for any other body (cheap: nothing else is parsed)."""
    cfs = kid(entry, "ContractFolderStatus")
    if cfs is None:
        return None
    eid = text(kid(entry, "id"))
    updated = stamp(text(kid(entry, "updated")))
    lcp = kid(cfs, "LocatedContractingParty")
    party = kid(lcp, "Party") if lcp is not None else None
    dir3, nif = party_ids(party) if party is not None else ("", "")
    hit = resolver.resolve(dir3, chain_dir3(lcp) if lcp is not None else [], nif)
    out = {"id": eid, "updated": updated, "ine": None, "p": nif[1:3] if not dir3 and nif.startswith("P") else None}
    if hit is None:
        return out
    out.update(ine=hit[0], via=hit[1], key=dir3 or nif, folder=text(kid(cfs, "ContractFolderID")))
    tp = kid(cfs, "TenderingProcess")
    out["procedure"] = text(kid(tp, "ProcedureCode")) if tp is not None else ""
    out["system"] = text(kid(tp, "ContractingSystemCode")) if tp is not None else ""
    rows = []
    for tr in kids(cfs, "TenderResult"):
        code = text(kid(tr, "ResultCode"))
        date = text(kid(tr, "AwardDate"))[:10]
        year = to_int(date[:4]) if date else None
        offers = to_int(text(kid(tr, "ReceivedTenderQuantity")))
        lid = text(path(tr, "AwardedTenderedProject", "ProcurementProjectLotID"))
        amount = to_float(text(path(tr, "AwardedTenderedProject", "LegalMonetaryTotal", "TaxExclusiveAmount")))
        rows.append((lid, {"code": code, "year": year, "offers": offers, "amount": amount}))
    out["results"] = lot_results(rows)
    return out


def lot_results(rows) -> list[dict]:
    """[(lot id, row)] in file order -> one row per lot (rule in the module docstring, "One lot, one amount")."""
    by_lot: dict[str, list[dict]] = {}
    for lid, row in rows:
        by_lot.setdefault(lid, []).append(row)
    out = []
    for lot_rows in by_lot.values():
        last = dict(lot_rows[-1])
        if last["code"] in AWARDED_RESULT_CODES and not last["amount"]:
            for earlier in reversed(lot_rows[:-1]):
                if earlier["code"] in AWARDED_RESULT_CODES and earlier["year"] == last["year"] and (earlier["amount"] or 0) > 0:
                    last["amount"] = earlier["amount"]
                    if last["offers"] is None:
                        last["offers"] = earlier["offers"]
                    break
        out.append(last)
    return out


# ------------------------------------------------------------------ streaming

def pick_members(names: list[str], sample: int | None) -> list[str]:
    names = [n for n in names if n.endswith(".atom")]
    if not sample or sample >= len(names):
        return names
    return [names[int(i * len(names) / sample)] for i in range(sample)]


class Collector:
    """Keeps the latest version of every entry; heavy records only for bodies that resolve to a town hall."""

    def __init__(self):
        self.seen = {}          # hash(entry id) -> updated stamp (all entries, deleted included)
        self.records = {}       # hash(entry id) -> parsed town-hall entry
        self.tomb = set()       # hash(entry id) whose latest event is a deletion
        self.p_ids = {}         # hash(entry id) -> province digits, latest versions of unplaced bodies with no DIR3 and a "P" NIF
        self.entries_read = 0
        self.deleted = 0

    def add_entry(self, parsed):
        self.entries_read += 1
        if parsed is None:
            return
        key = hash(parsed["id"])
        if self.seen.get(key, -1) > parsed["updated"]:
            return
        self.seen[key] = parsed["updated"]
        self.tomb.discard(key)
        self.records.pop(key, None)
        self.p_ids.pop(key, None)
        if parsed["ine"] is not None:
            self.records[key] = parsed
        elif parsed["p"] is not None:
            self.p_ids[key] = parsed["p"]

    def add_deleted(self, ref: str, when: str):
        self.deleted += 1
        key = hash(ref)
        w = stamp(when)
        if self.seen.get(key, -1) <= w:
            self.seen[key] = w
            self.tomb.add(key)
            self.records.pop(key, None)
            self.p_ids.pop(key, None)


def stream_zip(zpath: Path, members: list[str], coll: Collector, resolver: Resolver, label: str, t0: float):
    with zipfile.ZipFile(zpath) as z:
        for n, name in enumerate(members, start=1):
            with z.open(name) as f:
                for _, el in ET.iterparse(f, events=("end",)):
                    tag = ln(el.tag)
                    if tag == "entry":
                        coll.add_entry(parse_entry(el, resolver))
                        el.clear()
                    elif tag == "deleted-entry":
                        coll.add_deleted(el.get("ref", ""), el.get("when", ""))
                        el.clear()
            if n % 50 == 0 or n == len(members):
                print(f"    {label}: {n}/{len(members)} members, {coll.entries_read} entries, {time.time() - t0:.0f}s", flush=True)


# ------------------------------------------------------------------ aggregation

def is_competitive(procedure: str, system: str) -> bool:
    """True when a lot belongs to the single-bid denominator (see the module docstring)."""
    return procedure in COMPETITIVE_PROCEDURES and system not in FRAMEWORK_OR_DPS_SYSTEMS


def new_muni() -> dict:
    return {"tenders": 0, "lots": 0, "amount_eur": 0.0,
            "lots_with_offers": 0, "lots_single_bid_all": 0,  # unfiltered, kept only to show the artefact
            "lots_competitive": 0, "lots_single_bid": 0,
            "lots_negotiated": 0, "amount_negotiated_eur": 0.0,
            "by_via": {}}


def aggregate(records, p_by_province: dict, known_ine: set[str], coll_stats: dict) -> tuple[dict, dict]:
    """Latest town-hall records -> (municipalities, stats). Pure function (unit tested). Numbers only."""
    # one tender seen on both platforms: keep the newest version of (body, ContractFolderID)
    best = {}
    dup = 0
    for r in records:
        k = (r["key"], r["folder"]) if r["folder"] else (r["id"],)
        if k in best:
            dup += 1
            if best[k]["updated"] > r["updated"]:
                continue
        best[k] = r
    munis: dict[str, dict] = {}
    result_codes: dict[str, int] = {}
    procedure_codes: dict[str, int] = {}
    system_codes: dict[str, int] = {}
    years: dict[str, int] = {}
    ine_unknown: dict[str, int] = {}
    bodies = set()
    via_lots = {v: 0 for v in VIAS}
    town_tenders = 0
    lots_awarded = no_amount = ignored_other_year = 0
    excluded = {"procedure": 0, "system": 0, "no_offers": 0}
    for r in best.values():
        town_tenders += 1
        bodies.add(r["key"])
        known = r["ine"] in known_ine
        procedure_codes[r["procedure"]] = procedure_codes.get(r["procedure"], 0) + 1
        system_codes[r["system"]] = system_codes.get(r["system"], 0) + 1
        awarded_here = []
        for res in r["results"]:
            result_codes[res["code"]] = result_codes.get(res["code"], 0) + 1
            if res["code"] in AWARDED_RESULT_CODES:
                y = str(res["year"]) if res["year"] else "none"
                years[y] = years.get(y, 0) + 1
                if res["year"] == YEAR:
                    awarded_here.append(res)
                else:
                    ignored_other_year += 1
        if not awarded_here:
            continue
        lots_awarded += len(awarded_here)
        no_amount += sum(1 for x in awarded_here if x["amount"] is None)
        if not known:
            ine_unknown[r["ine"]] = ine_unknown.get(r["ine"], 0) + 1
            continue
        m = munis.setdefault(r["ine"], new_muni())
        m["tenders"] += 1
        bv = m["by_via"].setdefault(r["via"], {"lots": 0, "amount_eur": 0.0, "lots_competitive": 0, "lots_single_bid": 0})
        comp = is_competitive(r["procedure"], r["system"])
        for x in awarded_here:
            amt = x["amount"] or 0.0
            m["lots"] += 1
            m["amount_eur"] += amt
            bv["lots"] += 1
            bv["amount_eur"] += amt
            via_lots[r["via"]] += 1
            if x["offers"] is not None:
                m["lots_with_offers"] += 1
                if x["offers"] == 1:
                    m["lots_single_bid_all"] += 1
            if comp and x["offers"] is not None:
                m["lots_competitive"] += 1
                bv["lots_competitive"] += 1
                if x["offers"] == 1:
                    m["lots_single_bid"] += 1
                    bv["lots_single_bid"] += 1
            elif not comp:
                excluded["procedure" if r["system"] not in FRAMEWORK_OR_DPS_SYSTEMS else "system"] += 1
            else:
                excluded["no_offers"] += 1
            if r["procedure"] == NEGOTIATED_PROCEDURE:
                m["lots_negotiated"] += 1
                m["amount_negotiated_eur"] += amt
    for m in munis.values():
        m["amount_eur"] = round(m["amount_eur"], 2)
        m["amount_negotiated_eur"] = round(m["amount_negotiated_eur"], 2)
        for v in m["by_via"].values():
            v["amount_eur"] = round(v["amount_eur"], 2)
    stats = {
        **coll_stats,
        "tenders_town_halls": town_tenders,
        "cross_platform_duplicates": dup,
        "bodies_placed": len(bodies),
        "ine_unknown": sorted(ine_unknown),
        "unmatched_p": sum(p_by_province.values()),
        "unmatched_p_by_province": dict(sorted(p_by_province.items())),
        "lots_awarded_2025": lots_awarded,
        "lots_awarded_other_year_ignored": ignored_other_year,
        "lots_without_amount": no_amount,
        "lots_by_via": via_lots,
        "single_bid_excluded_lots": excluded,
        "result_codes": dict(sorted(result_codes.items())),
        "procedure_codes": dict(sorted(procedure_codes.items())),
        "system_codes": dict(sorted(system_codes.items())),
        "years": dict(sorted(years.items())),
    }
    return dict(sorted(munis.items())), stats


NOTE = (
    "Importe adjudicado en 2025 (año de la fecha de adjudicación) por ayuntamientos y sus organismos autónomos, según la "
    "Plataforma de Contratación del Sector Público (perfiles del contratante; las plataformas autonómicas agregadas se leen, "
    "pero en 2025 no aportan lotes porque publican las adjudicaciones sin fecha de adjudicación). Es el importe adjudicado, sin IVA, "
    "no el gasto del año: un contrato de varios años cuenta entero en el año en que se adjudica. Un acuerdo marco y los contratos "
    "basados en él se suman los dos, así que el importe puede contar dos veces el mismo dinero. No incluye contratos "
    "menores. Cuentan los lotes adjudicados, adjudicados definitivamente y formalizados; no cuentan las adjudicaciones "
    "provisionales, los desiertos, los desistimientos ni los encargos a medios propios. Se toma la última versión publicada de "
    "cada licitación y cada lote cuenta una vez. Cada órgano se asigna a su municipio por su código DIR3, por el DIR3 de "
    "sus órganos superiores o por su NIF en el directorio oficial DIR3; no se asigna por el nombre. No cuentan las empresas "
    "municipales, fundaciones ni consorcios: se descartan los órganos cuyo NIF es de sociedad, fundación o asociación. Los ayuntamientos que contratan fuera de estas plataformas no aparecen. "
    "No se guarda ni se publica quién ganó cada contrato."
)


def known_municipalities() -> set[str]:
    d = json.loads((INTERIM / "gisco_lau.json").read_text())["data"]
    return {m["code"] for m in d["municipalities"]}


def cite_zips() -> list[str]:
    """Write the manifest (url, sha256, bytes, retrieved) of the local ZIPs so the catalog can cite them.

    The ZIPs live in data/raw/placsp_bulk and are fetched by hand (2.2 GB), so they never went through fetch.download:
    their hash is computed here, once per file (the entry is reused while size and modification time do not change)."""
    mpath = fetch.manifest_path("placsp")
    manifest = fetch.read_manifest("placsp")
    for key, name in ZIPS.items():
        p = RAW / BULK_DIR / name
        st = p.stat()
        mtime = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds")
        old = manifest.get(name)
        if old and old.get("bytes") == st.st_size and old.get("retrieved") == mtime:
            continue
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while chunk := f.read(1 << 22):
                h.update(chunk)
        manifest[name] = {"url": URLS[key], "sha256": h.hexdigest(), "bytes": st.st_size, "retrieved": mtime}
    atomic_write_text(mpath, json.dumps(manifest, indent=2, sort_keys=True))
    return sorted(ZIPS.values())


class Placsp(Source):
    info = SourceInfo(
        id="placsp",
        title="Plataforma de Contratación del Sector Público: adjudicaciones de ayuntamientos 2025",
        publisher="Ministerio de Hacienda, Plataforma de Contratación del Sector Público (PLACSP)",
        homepage="https://contrataciondelestado.es/wps/portal/DatosAbiertos",
        license="Datos abiertos del sector público; reutilización con cita de la fuente (Ley 37/2007).",
        description="Contratos adjudicados por ayuntamientos y sus organismos autónomos en 2025, sin contratos menores: importe adjudicado, "
        "lotes con una sola oferta (solo en procedimientos con competencia) y lotes por procedimiento negociado sin publicidad, por municipio. "
        "Solo agregados: no se guarda ni se publica quién ganó.",
        used_for=["Lentes de contratación pública municipal: importe adjudicado por habitante, lotes con una sola oferta y negociado sin publicidad"],
    )

    @property
    def raw_dir(self) -> Path:
        return RAW / BULK_DIR

    def fetch(self, force: bool = False):
        import urllib.request
        for key, name in ZIPS.items():
            dest = self.raw_dir / name
            if dest.exists() and not force:
                continue
            if self.offline:
                raise FileNotFoundError(f"{dest} missing (--offline)")
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".part")
            req = urllib.request.Request(URLS[key], headers={"User-Agent": "spain-strategy-map/1.0 (open-source map project)"})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as out:
                while chunk := r.read(1 << 20):
                    out.write(chunk)
            os.replace(tmp, dest)
        cite_zips()

    def process(self) -> dict:
        sample = int(os.environ.get("PLACSP_SAMPLE", "0") or 0) or None
        t0 = time.time()
        resolver = Resolver.load()
        coll = Collector()
        downloaded = ""
        for key, name in ZIPS.items():
            zpath = self.raw_dir / name
            if not zpath.exists():
                raise FileNotFoundError(f"{zpath} missing - run: uv run python -m pipeline fetch placsp")
            downloaded = max(downloaded, datetime.fromtimestamp(zpath.stat().st_mtime, timezone.utc).date().isoformat())
            with zipfile.ZipFile(zpath) as z:
                members = pick_members(z.namelist(), sample)
            print(f"    {key}: {len(members)} members{' (SAMPLE)' if sample else ''}", flush=True)
            stream_zip(zpath, members, coll, resolver, key, t0)
        munis, stats = aggregate(
            coll.records.values(), dict(Counter(coll.p_ids.values())), known_municipalities(),
            {"entries_read": coll.entries_read, "deleted_entries": coll.deleted,
             "tenders_latest": len(coll.seen) - len(coll.tomb),
             "members_sampled": sample or "all"},
        )
        print(f"    parse+aggregate {time.time() - t0:.0f}s, {len(munis)} municipalities", file=sys.stderr)
        return {"vintage": str(YEAR), "downloaded": downloaded, "municipalities": munis, "stats": stats, "note": NOTE,
                "_files": cite_zips()}

"""Periodo Medio de Pago a proveedores (PMP) of the public administrations, Ministerio de Hacienda (Central de Información).

One xlsx per month, https://www.hacienda.gob.es/cdi/pmp/publicacion-pmp-YYYY-MM.xlsx (from 2024-08 the name is stable). Sheets read:

* "Tabla 4.1": the 17 autonomous communities, column "PERIODO MEDIO DE PAGO" (days), one row per community (code 01-17).
* "Tabla 5.2": every local corporation ("entidad principal", one row with empty "entidad dependiente" cells) with its PMP in days.
  Two kinds of file exist: the plain monthly one lists only the ~106 town halls that report every month (the big ones, "Cesión") and
  the provincial / insular entities (diputaciones, consejos, cabildos); the quarterly one (March, June, September, December) lists
  all ~8,100 town halls. This source keeps the ~106 monthly town halls and the provincial entities only; the quarterly files give
  their value for the quarter months too.

The data is published about two months late: the file of the newest month exists but its cells are empty ("2026-10" in November).
A cell that is empty or says "Sin datos" is None, never 0. In "Tabla 5.2" the columns "Tipo de Entidad Principal" and "ENTIDAD
PRINCIPAL" are swapped in some files, so each row is read by which of the two cells is a known entity type. Nothing about people.

INE code of a town hall: the file has no INE code, so each name is matched by normalised name + province to the municipalities
of gisco_lau (see `ispa.match_names`, and `local_name` for the Hacienda way of writing articles: "Ejido (El)"). Rows that do not
match are listed in `unmatched` and left out, never guessed. Standard library only.
"""

from __future__ import annotations

import re
import urllib.error
from datetime import date

from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from . import ispa
from .ine_sections import _xlsx_rows

BASE = "https://www.hacienda.gob.es/cdi/pmp/publicacion-pmp-{month}.xlsx"
PAGE_URL = "https://www.hacienda.gob.es/es-ES/CDI/Paginas/PeriodoMedioPago/InformacionAAPPs/PMPdelasAAPP.aspx"
LEGAL_URL = "https://www.hacienda.gob.es/es-ES/Paginas/Avisolegal.aspx"
ATTRIBUTION = "Origen de los datos: Ministerio de Hacienda"
FIRST_MONTH = "2024-08"
MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
SHEET_CCAA, SHEET_LOCAL = "Tabla 4.1", "Tabla 5.2"
LEGAL_LIMIT_DAYS = 30
REFRESH_MONTHS = 3  # Hacienda fills the newest files in place, so the last months are downloaded again on every fetch
MONTHLY_MAX_TOWN_HALLS = 500  # a file with fewer town halls is a plain monthly one (about 106); a quarterly one has about 8,100

T_TOWN, T_PROVINCIAL = "Ayuntamiento", "Diputación/Consejo/Cabildo"
LOCAL_TYPES = {T_TOWN, T_PROVINCIAL}
NO_DATA = {"", "sin datos", "n/d", "-"}

# Hacienda code (01-17 of "Tabla 4.1") -> name. Hacienda's order is not the INE's.
CCAA_NAMES = {
    "01": "Andalucía", "02": "Aragón", "03": "Asturias", "04": "Illes Balears", "05": "Canarias", "06": "Cantabria",
    "07": "Castilla y León", "08": "Castilla-La Mancha", "09": "Cataluña", "10": "Extremadura", "11": "Galicia",
    "12": "Madrid", "13": "Región de Murcia", "14": "Navarra", "15": "País Vasco", "16": "La Rioja",
    "17": "Comunitat Valenciana",
}
# The province column of "Tabla 5.2" is written in a short form for two provinces (and "Palma" lacks the INE long name).
PROVINCE_ALIASES = {"ibalears": "07", "sctenerife": "38"}
# Hacienda town halls whose name the generic join cannot resolve, as (province code, written name) -> INE code, each checked
# by hand against the gisco_lau list (the Hacienda row carries the INE province and municipality numbers in "Tabla 5.1").
ALIASES: dict[tuple[str, str], str] = {
    ("07", "Palma"): "07040",  # Palma de Mallorca (INE name "Palma")
}
# Provincial / insular bodies that Hacienda renamed between monthly files, as (province code, name as written) -> current name.
# Explicit and hand-checked (same island, months complementary: the old name never shares a month with the new one), never fuzzy.
# Lanzarote: "Cabildo Insular de Lanzarote" in 2024-08..2026-06, "... de Lanzarote y La Graciosa" from 2026-07.
PROVINCIAL_ALIASES: dict[tuple[str, str], str] = {
    ("35", "Cabildo Insular de Lanzarote"): "Cabildo Insular de Lanzarote y La Graciosa",
}
_TRAILING_ARTICLE = re.compile(r"^(.*?)\s*\((el|la|los|las|l'|els|les|a|o|os|as)\)$", re.I)


def local_name(text: str) -> str:
    """Hacienda writes the article last in brackets: "Ejido (El)" -> "El Ejido", "Hospitalet de Llobregat (L')" -> "L'Hospitalet de Llobregat"."""
    t = (text or "").replace("\xa0", " ").strip()
    m = _TRAILING_ARTICLE.match(t)
    if not m:
        return t
    art = m.group(2)
    return f"{art}{m.group(1)}" if art.endswith("'") else f"{art} {m.group(1)}"


def province_of(label: str) -> str | None:
    """INE province code of the province text of "Tabla 5.2" ("Coruña, a", "S.c.tenerife", ...), or None."""
    key = ispa.side_key(label)
    return PROVINCE_ALIASES.get(key) or ispa.province_code(label)


def parse_days(text) -> float | None:
    """A PMP cell -> days rounded to 2 decimals; blank / "Sin datos" -> None. Anything else that is not a number is an error."""
    t = ("" if text is None else str(text)).strip()
    if t.lower() in NO_DATA:
        return None
    if re.fullmatch(r"-?\d+,\d+(E[+-]?\d+)?", t, re.I):  # a few files carry text cells with a decimal comma
        t = t.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        raise ValueError(f"unexpected PMP cell {text!r}") from None
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError(f"unexpected PMP cell {text!r}")
    return round(v, 2)


def parse_ccaa(rows) -> dict[str, float | None]:
    """{community name: days} from the rows of "Tabla 4.1" (header "Código" in column A, then code | name | ... | PMP in G)."""
    out: dict[str, float | None] = {}
    started = False
    for r in rows:
        a = (r.get("A") or "").strip()
        if not started:
            started = a == "Código"
            continue
        m = re.match(r"^(\d\d)-00-000-B-B-000$", a)
        if not m or m.group(1) not in CCAA_NAMES:
            continue
        out[CCAA_NAMES[m.group(1)]] = parse_days(r.get("G"))
    return out


def parse_local(rows) -> list[dict]:
    """Principal local entities of "Tabla 5.2": [{type, name, province, days}] (town halls and provincial/insular bodies only).

    The principal row is the one with empty dependent-entity cells (F, G). Columns D and E hold the type and the name, in either order.
    """
    out = []
    started = False
    for r in rows:
        if not started:
            started = (r.get("B") or "").strip() == "Comunidad Autónoma" and "PERIODO MEDIO DE PAGO" in (r.get("J") or "")
            continue
        if (r.get("F") or "").strip() or (r.get("G") or "").strip() or not r.get("B"):
            continue
        d, e = (r.get("D") or "").strip(), (r.get("E") or "").strip()
        if d in LOCAL_TYPES:
            kind, name = d, e
        elif e in LOCAL_TYPES:
            kind, name = e, d
        else:
            continue
        out.append({"type": kind, "name": name, "province": (r.get("C") or "").strip(), "days": parse_days(r.get("J"))})
    return out


def parse_workbook(path) -> dict:
    return {"ccaa": parse_ccaa(_xlsx_rows(path, SHEET_CCAA)), "local": parse_local(_xlsx_rows(path, SHEET_LOCAL))}


def entity_key(x: dict) -> tuple[str, str]:
    """Same entity in every month: the files differ in case ("ALBACETE" in 2026-04) and the article spelling, so the key is the
    province code (or the lower-case text) and the normalised name."""
    return (province_of(x["province"]) or x["province"].lower(), ispa.name_keys(local_name(x["name"]))[0])


def canonical_provincial(x: dict) -> dict:
    """The provincial row under its current name (PROVINCIAL_ALIASES), so a renamed body is one series."""
    name = PROVINCIAL_ALIASES.get((province_of(x["province"]), x["name"].strip()))
    return {**x, "name": name} if name else x


def monthly_town_halls(files: dict[str, dict]) -> set[tuple[str, str]]:
    """Keys of the town halls listed by the plain monthly files (the ones that have fewer than MONTHLY_MAX town halls)."""
    keep: set[tuple[str, str]] = set()
    for f in files.values():
        towns = [x for x in f["local"] if x["type"] == T_TOWN]
        if 0 < len(towns) <= MONTHLY_MAX_TOWN_HALLS:
            keep |= {entity_key(x) for x in towns}
    return keep


def assemble(files: dict[str, dict], municipalities: list[dict]) -> dict:
    """{month: parsed workbook} -> the interim payload. Months run from the first to the newest month that has any figure."""
    if not files:
        raise ValueError("hacienda_pmp: no month files")
    months_all = sorted(files)

    def has_data(f):
        return any(v is not None for v in f["ccaa"].values()) or any(x["days"] is not None for x in f["local"])

    with_data = [m for m in months_all if has_data(files[m])]
    if not with_data:
        raise ValueError("hacienda_pmp: no figures in any month")
    months = [m for m in months_all if m <= with_data[-1]]
    keep = monthly_town_halls({m: files[m] for m in months})
    idx = {m: i for i, m in enumerate(months)}

    towns: dict[tuple[str, str], dict] = {}
    provincial: dict[tuple[str, str], dict] = {}
    for m in months:  # the spelling kept is the one of the newest month
        for x in files[m]["local"]:
            if x["type"] == T_PROVINCIAL:
                x = canonical_provincial(x)
            k = entity_key(x)
            if x["type"] == T_TOWN and k in keep:
                e = towns.setdefault(k, {"s": [None] * len(months)})
            elif x["type"] == T_PROVINCIAL:
                e = provincial.setdefault(k, {"s": [None] * len(months)})
            else:
                continue
            e.update(name=x["name"], province=x["province"])
            if e["s"][idx[m]] is not None and x["days"] is not None:
                raise ValueError(f"hacienda_pmp: {x['name']!r} twice in {m}")
            e["s"][idx[m]] = x["days"]

    rows = [{"name": local_name(e["name"]), "province": e["province"], "province_code": province_of(e["province"]), "raw": e["name"], "s": e["s"]}
            for _, e in sorted(towns.items())]
    # the hand-checked aliases are keyed by the Hacienda spelling after `local_name`
    ispa.match_names(rows, municipalities)
    for r in rows:
        if r["code"] is None:
            r["code"] = ALIASES.get((r["province_code"], r["name"]))
    by_code = {m["code"]: m["name"] for m in municipalities}
    matched, unmatched, seen = [], [], {}
    for r in rows:
        if r["code"] is None or r["code"] not in by_code:
            unmatched.append({"name": r["raw"], "province": r["province"]})
        elif r["code"] in seen:
            raise ValueError(f"hacienda_pmp: {r['raw']!r} and {seen[r['code']]!r} both match INE {r['code']}")
        else:
            seen[r["code"]] = r["raw"]
            matched.append({"code": r["code"], "name": by_code[r["code"]], "s": r["s"]})
    ccaa: dict[str, list] = {}
    for m in months:
        for name, v in files[m]["ccaa"].items():
            ccaa.setdefault(name, [None] * len(months))[idx[m]] = v
    return {
        "months": months,
        "published_through": months_all[-1],
        "ayuntamientos": matched,
        "unmatched": unmatched,
        # a body with no figure in any month is dropped (nothing to draw); the builder says so in meta
        "provinciales": [{"name": e["name"], "province": e["province"], "s": e["s"]} for _, e in sorted(provincial.items())
                         if any(v is not None for v in e["s"])],
        "provinciales_without_figures": sorted(e["name"] for e in provincial.values() if all(v is None for v in e["s"])),
        "ccaa": [{"name": n, "s": s} for n, s in sorted(ccaa.items())],
    }


def months_to_fetch(offline: bool, cached: list[str], today: date | None = None) -> list[str]:
    """Every month from FIRST_MONTH to the current one (online) or the cached ones (offline)."""
    if offline:
        if not cached:
            raise FileNotFoundError("no Hacienda PMP file cached")
        return sorted(cached)
    t = today or date.today()
    out, y, mo = [], int(FIRST_MONTH[:4]), int(FIRST_MONTH[5:])
    while (y, mo) <= (t.year, t.month):
        out.append(f"{y}-{mo:02d}")
        y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    return out


class HaciendaPmp(Source):
    info = SourceInfo(
        id="hacienda_pmp",
        title="Hacienda: Periodo Medio de Pago a proveedores",
        publisher="Ministerio de Hacienda (Central de Información)",
        homepage=PAGE_URL,
        license="Reutilización permitida, también con fines comerciales (aviso legal del Ministerio de Hacienda, Real Decreto "
        "1495/2011). Condiciones: no desnaturalizar el sentido de la información; citar la fuente (\"Origen de los datos: "
        "Ministerio de Hacienda\"); mencionar la fecha de la última actualización; no sugerir que el Ministerio participa, "
        "patrocina o apoya la reutilización. " + LEGAL_URL,
        description="Días que tardan en pagar a sus proveedores los ayuntamientos que informan cada mes (unos 106), las "
        "diputaciones, consejos y cabildos, y las 17 comunidades autónomas, mes a mes desde agosto de 2024. El plazo legal "
        "es de 30 días. El dato local llega unos 2 meses tarde. Sin datos personales.",
        used_for=["Datos: periodo medio de pago de ayuntamientos, entidades provinciales y comunidades"],
    )

    def _cached_months(self) -> list[str]:
        return sorted(p.stem.removeprefix("pmp_") for p in self.raw_dir.glob("pmp_*.xlsx"))

    def fetch(self, force=False):
        months = months_to_fetch(self.offline, self._cached_months())
        recent = set() if self.offline else set(months[-(REFRESH_MONTHS + 1):])  # +1: the current month, usually a 404
        for m in months:
            try:
                self.download(BASE.format(month=m), f"pmp_{m}.xlsx", force=force or m in recent, expect_binary=True)
            except urllib.error.HTTPError as exc:
                exc.close()
                if exc.code != 404 or m == FIRST_MONTH:
                    raise
                print(f"    {m}: not published yet (404), stopping")
                break

    def process(self):
        months = [m for m in self._cached_months() if MONTH_RE.match(m) and m >= FIRST_MONTH]
        if not months:
            raise FileNotFoundError("no Hacienda PMP file in data/raw/hacienda_pmp (run fetch)")
        files = {m: parse_workbook(self.raw_dir / f"pmp_{m}.xlsx") for m in months}
        payload = assemble(files, load_interim("gisco_lau")["municipalities"])
        latest = payload["months"][-1]
        payload["latest"] = latest
        payload["vintage"] = f"Hacienda: PMP de {latest}"
        payload["_files"] = [f"pmp_{m}.xlsx" for m in months]
        return payload

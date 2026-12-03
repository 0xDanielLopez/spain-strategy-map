"""CONPREL: gasto por programas (functional classification) of the town halls, 2015-2025, Ministerio de Hacienda.

Same portal and same zips as `hacienda_conprel` (one zip per year, ONE Access file inside: `.accdb` 2022-2025, `.mdb` 2015-2021; access-parser reads both),
but here the programme tables are read. Zips live in `data/raw/hacienda_conprel_programas/liquidaciones_<year>.zip`; `fetch` links the ones already
downloaded to `data/raw/conprel/Liquidaciones<year>.zip` (os.link, else copy) and downloads the rest.

Tables used:

* `tb_inventario`: as in `hacienda_conprel` (`town_halls`: principal ayuntamientos, id == idente, INE code = `codbdgel[:5]`).
* `tb_funcional_cons`: the CONSOLIDATED expense of each entity by programme: `id`, `cdcta` (economic chapter 1-9, ONE character), `cdfgr`
  (programme code of 1 to 4 digits: area / política / grupo / programa) and `importe` (obligaciones reconocidas netas, euros, '24130.00').
  EVERY LEVEL ADDS UP TO THE SAME TOTAL, so levels are never added together: the política of an entity is the rows with a 2-digit `cdfgr`.
  Per entity the levels 1, 2 and 3 are checked against each other (1 cent); entities that do not match are listed in `meta` (`mismatch`), not an error.
* `tb_funcional`: NOT consolidated; read only for Sevilla (idente == id: the Ayuntamiento alone) by chapter (level 1), to tie out with the Intervención General.
* `tb_cuentasProgramas`: `cdfgr`, `nombre`: official names (latest processed year).

Amounts are kept as integer CENTS (exact; the file has 2 decimals). 2025 is an AVANCE (not final); 2015-2024 are definitive.
Nothing about people: public bodies and amounts only.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

from datetime import datetime, timezone

from ..core import fetch as core_fetch
from ..core.paths import RAW
from ..core.source import Source, SourceInfo
from .hacienda_conprel import CHAPTERS, HOME, LEGAL_URL, MAX_MEMBER_BYTES, _s, parse_id, stream_rows, town_halls

YEARS = tuple(range(2015, 2026))
AVANCE_YEARS = frozenset({2025})
SEVILLA = "41091"
ENV_YEARS = "CONPREL_YEARS"
TOLERANCE_CENTS = 1


def zip_name(year: int) -> str:
    return f"liquidaciones_{year}.zip"


def url_for(year: int) -> str:
    return f"{HOME}/Consulta/DescargaFichero?CCAA=&TipoDato=Liquidaciones&Ejercicio={year}&TipoPublicacion=Access"


def legacy_zip(year: int) -> Path:
    return RAW / "conprel" / f"Liquidaciones{year}.zip"


def selected_years(env: str | None = None) -> list[int]:
    """Years to process: `CONPREL_YEARS=2024,2025` or all of them."""
    env = os.environ.get(ENV_YEARS) if env is None else env
    if not env or not env.strip():
        return list(YEARS)
    out = sorted({int(x) for x in env.split(",") if x.strip()})
    bad = [y for y in out if y not in YEARS]
    if bad:
        raise ValueError(f"{ENV_YEARS}: years outside {YEARS[0]}-{YEARS[-1]}: {bad}")
    return out


def parse_cents(v) -> int | None:
    """'24130.00' -> 2413000 (exact, no float). Blank -> None. Negative allowed. Anything else is an error."""
    t = _s(v)
    if t == "":
        return None
    try:
        d = Decimal(t)
    except InvalidOperation:
        raise ValueError(f"unexpected amount cell {v!r}") from None
    if not d.is_finite():
        raise ValueError(f"unexpected amount cell {v!r}")
    return int((d * 100).to_integral_value())


def level_of(code: str) -> int | None:
    """Level of a programme code: 1 area, 2 política, 3 grupo, 4 programa (= its length); None when it is not 1-4 digits."""
    return len(code) if re.fullmatch(r"\d{1,4}", code) else None


class Programas:
    """Programme figures of the principal town halls, filled one `tb_funcional_cons` row at a time.

    `pol`: {INE: {política (2 digits): {chapter: cents}}}; `levels`: {INE: [sum level 1, 2, 3, 4]} (cents, all chapters);
    `tree`: Sevilla only, {code 1-4 digits: {chapter: cents}}."""

    def __init__(self, ids: dict[int, str]):
        self.ids = ids
        self.pol: dict[str, dict[str, dict[str, int]]] = {}
        self.levels: dict[str, list[int]] = {}
        self.tree: dict[str, dict[str, int]] = {}
        self.rows = 0
        self.dups: list[str] = []  # 'INE code chapter' rows seen twice: added up and listed (an odd row must not drop the whole year)

    def add(self, row: dict) -> None:
        self.rows += 1
        cap = _s(row.get("cdcta"))
        code = _s(row.get("cdfgr"))
        lvl = level_of(code)
        if len(cap) != 1 or cap not in CHAPTERS or lvl is None:
            return
        i = parse_id(row.get("id"))
        ine = self.ids.get(i) if i is not None else None
        if ine is None:
            return
        cents = parse_cents(row.get("importe"))
        if cents is None:
            return
        self.levels.setdefault(ine, [0, 0, 0, 0])[lvl - 1] += cents
        if lvl == 2:
            slot = self.pol.setdefault(ine, {}).setdefault(code, {})
            if cap in slot:
                self.dups.append(f"{ine} {code} {cap}")
            slot[cap] = slot.get(cap, 0) + cents
        if ine == SEVILLA:
            slot = self.tree.setdefault(code, {})
            if cap in slot and lvl != 2:
                self.dups.append(f"{ine} {code} {cap}")
            slot[cap] = slot.get(cap, 0) + cents

    def mismatch(self) -> list[str]:
        """INE codes whose level 1, 2 and 3 sums are not equal (1 cent tolerance)."""
        out = []
        for ine, (a, b, c, _d) in sorted(self.levels.items()):
            if max(a, b, c) - min(a, b, c) > TOLERANCE_CENTS:
                out.append(ine)
        return out


class Cuadre:
    """Sevilla's Ayuntamiento alone (`tb_funcional`, idente == id) by chapter, level 1 only (the other levels repeat it)."""

    def __init__(self, sevilla_id: int | None):
        self.sevilla_id = sevilla_id
        self.cap: dict[str, int] = {}

    def add(self, row: dict) -> None:
        if self.sevilla_id is None:
            return
        i, ie = parse_id(row.get("id")), parse_id(row.get("idente"))
        if i != self.sevilla_id or ie != self.sevilla_id:
            return
        cap, code = _s(row.get("cdcta")), _s(row.get("cdfgr"))
        if len(cap) != 1 or cap not in CHAPTERS or level_of(code) != 1:
            return
        cents = parse_cents(row.get("importe"))
        if cents is not None:
            self.cap[cap] = self.cap.get(cap, 0) + cents


class Names:
    def __init__(self):
        self.names: dict[str, str] = {}

    def add(self, row: dict) -> None:
        code, name = _s(row.get("cdfgr")), " ".join(_s(row.get("nombre")).split())
        if level_of(code) is not None and name:
            self.names[code] = name


def read_db(path, names: bool = False) -> dict:
    """Read one Access file: the interim block of the year (+ the programme names if `names`). Needs `access-parser` (uv group `conprel`)."""
    try:
        from access_parser import AccessParser
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("hacienda_conprel_programas needs access-parser (uv group 'conprel'; run it with `uv run`)") from exc
    db = AccessParser(str(path))
    inv = db.parse_table("tb_inventario")
    n = len(next(iter(inv.values()), []))
    ids = town_halls({k: v[r] for k, v in inv.items()} for r in range(n))
    del inv
    prog = Programas(ids)
    stream_rows(db.get_table("tb_funcional_cons"), prog.add)
    sev = next((i for i, c in ids.items() if c == SEVILLA), None)
    cuadre = Cuadre(sev)
    stream_rows(db.get_table("tb_funcional"), cuadre.add)
    nm = Names()
    if names:
        stream_rows(db.get_table("tb_cuentasProgramas"), nm.add)
    return {"ids": ids, "prog": prog, "cuadre": cuadre.cap, "names": nm.names}


def year_block(year: int, got: dict, file_date: str | None) -> dict:
    """Interim block of one year from `read_db`'s result."""
    prog: Programas = got["prog"]
    codes = sorted(set(got["ids"].values()))
    return {
        "estado": "avance" if year in AVANCE_YEARS else "definitiva",
        "file_date": file_date,
        "n_in_file": len(codes),
        "rows_read": prog.rows,
        "con_programas": sorted(prog.pol),
        "mismatch": prog.mismatch(),
        "duplicados": prog.dups,
        "pol": prog.pol,
        "sevilla": {"tree": prog.tree, "cuadre": got["cuadre"]},
    }


def member_of(z: zipfile.ZipFile) -> zipfile.ZipInfo:
    ms = [i for i in z.infolist() if i.filename.lower().endswith((".accdb", ".mdb")) and "/" not in i.filename.strip("/")]
    if len(ms) != 1:
        raise ValueError(f"expected ONE Access file in the zip, found {[m.filename for m in ms]}")
    return ms[0]


class HaciendaConprelProgramas(Source):
    info = SourceInfo(
        id="hacienda_conprel_programas",
        title="Hacienda: CONPREL, liquidación del presupuesto por programas (ayuntamientos, 2015-2025)",
        publisher="Ministerio de Hacienda (Secretaría General de Financiación Autonómica y Local)",
        homepage=HOME,
        license="Reutilización permitida, también con fines comerciales (aviso legal del Ministerio de Hacienda, Real Decreto "
        "1495/2011). Condiciones: no desnaturalizar el sentido de la información; citar la fuente (\"Origen de los datos: "
        "Ministerio de Hacienda\"); mencionar la fecha de la última actualización; no sugerir que el Ministerio participa, "
        "patrocina o apoya la reutilización. " + LEGAL_URL,
        description="Gasto liquidado (obligaciones reconocidas netas, euros) de cada ayuntamiento por política de gasto y capítulo económico, "
        "cuentas consolidadas con sus organismos autónomos, de 2015 a 2025 (2025 es un avance); árbol completo de programas para Sevilla. "
        "Clasificación por programas de la Orden EHA/3565/2008. Solo organismos públicos, sin datos personales.",
        used_for=["Datos: en qué gasta cada ayuntamiento (políticas de gasto), empezando por Sevilla"],
    )

    def fetch(self, force=False):
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        for y in selected_years():
            dest = self.raw_dir / zip_name(y)
            if dest.exists() and not force:
                if zip_name(y) not in core_fetch.read_manifest(self.id):
                    self.record(y, dest)
                continue
            old = legacy_zip(y)
            if old.exists():
                if dest.exists():
                    dest.unlink()
                try:
                    os.link(old, dest)
                except OSError:
                    shutil.copy2(old, dest)
                self.record(y, dest)
                continue
            if self.offline:
                raise FileNotFoundError(f"no CONPREL liquidaciones zip cached for {y}")
            self.download(url_for(y), zip_name(y), force=force, expect_binary=True)

    def record(self, year: int, dest: Path) -> None:
        """Manifest entry for a zip that was linked from the older download (same url and bytes as a fresh download)."""
        manifest = core_fetch.read_manifest(self.id)
        manifest[zip_name(year)] = {"url": url_for(year), "sha256": core_fetch.file_digest(dest, "sha256"), "bytes": dest.stat().st_size,
                                    "retrieved": datetime.fromtimestamp(dest.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")}
        core_fetch.atomic_write_text(core_fetch.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True))

    def process(self):
        years = selected_years()
        latest = max(years)
        out_years: dict[str, dict] = {}
        names: dict[str, str] = {}
        for y in years:
            path = self.raw_dir / zip_name(y)
            if not path.exists():
                raise FileNotFoundError(f"no CONPREL zip for {y} in data/raw/hacienda_conprel_programas (run fetch)")
            tmp = Path(tempfile.mkdtemp(prefix="conprel-prog-"))
            try:
                with zipfile.ZipFile(path) as z:
                    info = member_of(z)  # only this member, by name: nothing else is ever extracted
                    if info.file_size > MAX_MEMBER_BYTES:
                        raise ValueError(f"{info.filename}: {info.file_size} bytes inside the zip, more than {MAX_MEMBER_BYTES}")
                    yy, mm, dd = info.date_time[:3]
                    file_date = f"{yy:04d}-{mm:02d}-{dd:02d}"
                    ext = Path(info.filename).suffix.lower()
                    with z.open(info) as src, open(tmp / f"liq{ext}", "wb") as dst:
                        shutil.copyfileobj(src, dst, 1 << 20)
                got = read_db(tmp / f"liq{ext}", names=(y == latest))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            if y == latest:
                names = got["names"]
            out_years[str(y)] = year_block(y, got, file_date)
            print(f"    hacienda_conprel_programas {y}: {len(got['ids'])} town halls, {got['prog'].rows} rows, "
                  f"{len(out_years[str(y)]['mismatch'])} not adding up", flush=True)
        return {
            "years": [str(y) for y in years],
            "latest": latest,
            "avance_years": sorted(y for y in years if y in AVANCE_YEARS),
            "nombres": names,
            "por_ano": out_years,
            "vintage": f"Hacienda CONPREL: liquidaciones por programas {years[0]}-{latest} ({latest} avance)" if latest in AVANCE_YEARS
            else f"Hacienda CONPREL: liquidaciones por programas {years[0]}-{latest}",
            "_files": [zip_name(y) for y in years],
        }

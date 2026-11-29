"""CONPREL: liquidación (budget outturn) of the town halls, Ministerio de Hacienda (SGFAL, "Presupuestos y liquidaciones de las entidades locales").

One zip per year with ONE Microsoft Access file (`Liquidaciones2024.accdb`, 445 MB, ACCDB not MDB; zip 52 MB). The portal offers
lighter files, but only this one has data per entity. Only the latest definitive year is read: 2024.

Tables used (the rest are left unread, including the programme tables):

* `tb_inventario`: id, codbdgel (10 chars: INE province (2) + INE municipality (3) + type suffix), idente. The suffix `AA000` is an
  ayuntamiento (`ZZ000` is Ceuta and Melilla, also principal entities with their own consolidated accounts); a row with `id == idente` is the principal entity (the other `AA000` rows are its dependent bodies, which share the
  code). INE code = `codbdgel[:5]`, with no cross table.
* `tb_economica_cons`: the CONSOLIDATED accounts of the principal entity (the town hall plus its dependent bodies) by economic
  classification: `tipreig` G (gastos) / I (ingresos), `cdcta` (the chapter 1-9 is the 1-character code; articles and concepts have
  longer codes in the SAME column, so only `len == 1` rows are read or the totals double count), `imported` (créditos / previsiones
  definitivos) and `importer` (obligaciones / derechos reconocidos netos). `importel` and `importec` (payments and pending) are not read:
  their exact meaning is not in the data.

All values come back from the reader as strings ('12059.' for an integer id, '24130.00' for an amount, text padded with spaces). The reader
is pure Python and slow, so `process` streams the 1.1 million rows of `tb_economica_cons` into per-entity totals and never keeps the table
(the reader's own row parser is wrapped, one row at a time). Amounts are euros (not thousands). Nothing about people: public bodies and amounts only.
The licence asks for the date of the last update: the portal gives none, so it is the date of the file inside the zip.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from ..core.source import Source, SourceInfo
from ..core.store import load_interim

YEAR = 2024
HOME = "https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL"
URL = f"{HOME}/Consulta/DescargaFichero?CCAA=&TipoDato=Liquidaciones&Ejercicio={YEAR}&TipoPublicacion=Access"
LEGAL_URL = "https://www.hacienda.gob.es/es-ES/Paginas/Avisolegal.aspx"
ATTRIBUTION = "Origen de los datos: Ministerio de Hacienda"
ZIP_NAME = f"liquidaciones_{YEAR}.zip"
MEMBER = f"Liquidaciones{YEAR}.accdb"
MAX_MEMBER_BYTES = 800_000_000  # the real file is 445 MB: refuse a zip bomb, not a bigger year
CHAPTERS = "123456789"
TOWN_HALL_SUFFIXES = ("AA000", "ZZ000")  # AA000 ayuntamientos; ZZ000 = the two ciudades autónomas (Ceuta 51001, Melilla 52001)


def date_dmy(iso: str | None) -> str:
    """'2025-12-16' -> '16-12-2025'; None -> 'fecha desconocida'."""
    return f"{iso[8:10]}-{iso[5:7]}-{iso[:4]}" if iso else "fecha desconocida"


def _s(v) -> str:
    return str(v if v is not None else "").strip()


def parse_id(v) -> int | None:
    """'12059.' -> 12059. Blank -> None. Anything else that is not an integer is an error."""
    t = _s(v)
    if t == "":
        return None
    m = re.fullmatch(r"(\d+)(?:\.0*)?", t)
    if not m:
        raise ValueError(f"unexpected id cell {v!r}")
    return int(m.group(1))


def parse_euros(v) -> int | None:
    """'4634.88' -> 4635 (whole euros). Blank -> None (no figure). 0 stays 0. A text that is not a finite number is an error.
    Negative amounts are allowed (a net liquidation can be below 0)."""
    t = _s(v)
    if t == "":
        return None
    try:
        x = float(t)
    except ValueError:
        raise ValueError(f"unexpected amount cell {v!r}") from None
    if x != x or x in (float("inf"), float("-inf")):
        raise ValueError(f"unexpected amount cell {v!r}")
    return round(x)


def town_halls(rows) -> dict[int, str]:
    """{entity id: INE code} of the principal ayuntamientos from the `tb_inventario` rows (dicts of strings).
    Dependent bodies (id != idente), mancomunidades, diputaciones and the rest are skipped. Two principals for one code is an error."""
    out: dict[int, str] = {}
    seen: dict[str, int] = {}
    for r in rows:
        cod = _s(r.get("codbdgel"))
        if not cod.endswith(TOWN_HALL_SUFFIXES):
            continue
        i, ie = parse_id(r.get("id")), parse_id(r.get("idente"))
        if i is None or i != ie:
            continue
        code = cod[:5]
        if not re.fullmatch(r"\d{5}", code):
            raise ValueError(f"unexpected entity code {cod!r}")
        if code in seen and seen[code] != i:
            raise ValueError(f"hacienda_conprel: two principal town halls for {code}: {seen[code]} and {i}")
        seen[code] = i
        out[i] = code
    return out


class Totals:
    """Chapter totals of the principal town halls, filled one `tb_economica_cons` row at a time."""

    def __init__(self, ids: dict[int, str]):
        self.ids = ids
        self.data: dict[str, dict[str, dict[str, list[int | None]]]] = {}
        self.rows = 0

    def add(self, row: dict) -> None:
        self.rows += 1
        cd = _s(row.get("cdcta"))
        tip = _s(row.get("tipreig"))
        if len(cd) != 1 or cd not in CHAPTERS or tip not in ("G", "I"):
            return
        i = parse_id(row.get("id"))
        code = self.ids.get(i) if i is not None else None
        if code is None:
            return
        slot = self.data.setdefault(code, {"G": {}, "I": {}})[tip]
        if cd in slot:
            raise ValueError(f"hacienda_conprel: {code} {tip} chapter {cd} twice")
        slot[cd] = [parse_euros(row.get("imported")), parse_euros(row.get("importer"))]


def stream_rows(table, on_row) -> None:
    """Parse `table` (an access_parser AccessTable) calling `on_row({column: value})` for each row and keeping none of them: the
    reader appends one value per column to lists, so its row parser is wrapped to take the row out of the lists at once."""
    parse_row = table._parse_row

    def one_row(record):
        parse_row(record)
        row = {c: (lst[-1] if lst else None) for c, lst in table.parsed_table.items()}
        for lst in table.parsed_table.values():
            lst.clear()
        if row:
            on_row(row)

    table._parse_row = one_row
    table.parse()


def read_accdb(path) -> tuple[dict[int, str], Totals]:
    """(entity id -> INE code, chapter totals) of the .accdb at `path`. Needs `access-parser` (uv group `conprel`)."""
    try:
        from access_parser import AccessParser
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("hacienda_conprel needs access-parser (uv group 'conprel'; run it with `uv run`)") from exc
    db = AccessParser(str(path))
    inv = db.parse_table("tb_inventario")
    n = len(next(iter(inv.values()), []))
    ids = town_halls({k: v[r] for k, v in inv.items()} for r in range(n))
    del inv
    totals = Totals(ids)
    stream_rows(db.get_table("tb_economica_cons"), totals.add)
    return ids, totals


def assemble(ids: dict[int, str], totals: Totals, municipalities: list[dict], population: dict[str, dict]) -> dict:
    """Interim payload. `population`: {code: {year(str): inhabitants}} (INE). A town hall of the file that is not in `municipalities` is
    listed as unmatched and left out."""
    known = {m["code"] for m in municipalities}
    codes = sorted(set(ids.values()))
    unmatched = [c for c in codes if c not in known]
    out = []
    for c in sorted(set(codes) & known):
        pop = (population.get(c) or {}).get(str(YEAR))
        t = totals.data.get(c)
        out.append({"code": c, "pop": pop if isinstance(pop, int) and pop > 0 else None,
                    "G": t["G"] if t else {}, "I": t["I"] if t else {}})
    return {"year": YEAR, "ayuntamientos": out, "unmatched_codes": unmatched, "rows_read": totals.rows, "n_in_file": len(codes)}


class HaciendaConprel(Source):
    info = SourceInfo(
        id="hacienda_conprel",
        title="Hacienda: CONPREL, liquidación del presupuesto de las entidades locales (ayuntamientos)",
        publisher="Ministerio de Hacienda (Secretaría General de Financiación Autonómica y Local)",
        homepage=HOME,
        license="Reutilización permitida, también con fines comerciales (aviso legal del Ministerio de Hacienda, Real Decreto "
        "1495/2011). Condiciones: no desnaturalizar el sentido de la información; citar la fuente (\"Origen de los datos: "
        "Ministerio de Hacienda\"); mencionar la fecha de la última actualización; no sugerir que el Ministerio participa, "
        "patrocina o apoya la reutilización. " + LEGAL_URL,
        description=f"Liquidación definitiva de {YEAR} de cada ayuntamiento (cuentas consolidadas con sus entes dependientes): gastos e ingresos "
        "por capítulo, créditos definitivos y obligaciones o derechos reconocidos netos, en euros. Con la población INE del mismo año "
        "salen los euros por habitante. Solo organismos públicos, sin datos personales.",
        used_for=["Datos: gasto liquidado de los ayuntamientos por habitante y porcentaje ejecutado"],
    )

    def fetch(self, force=False):
        if self.offline:
            if not (self.raw_dir / ZIP_NAME).exists():
                raise FileNotFoundError("no CONPREL liquidaciones zip cached")
            return
        self.download(URL, ZIP_NAME, force=force, expect_binary=True)

    def file_date(self) -> str | None:
        """ISO date of the file inside the zip (the portal states no update date)."""
        with zipfile.ZipFile(self.raw_dir / ZIP_NAME) as z:
            y, m, d = z.getinfo(MEMBER).date_time[:3]
        return f"{y:04d}-{m:02d}-{d:02d}"

    def process(self):
        path = self.raw_dir / ZIP_NAME
        if not path.exists():
            raise FileNotFoundError("no CONPREL zip in data/raw/hacienda_conprel (run fetch)")
        tmp = Path(tempfile.mkdtemp(prefix="conprel-"))
        try:
            with zipfile.ZipFile(path) as z:
                info = z.getinfo(MEMBER)  # only this member, by name: nothing else is ever extracted
                if info.file_size > MAX_MEMBER_BYTES:
                    raise ValueError(f"{MEMBER}: {info.file_size} bytes inside the zip, more than {MAX_MEMBER_BYTES}")
                with z.open(info) as src, open(tmp / "liq.accdb", "wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
            ids, totals = read_accdb(tmp / "liq.accdb")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        ine = load_interim("ine_series")["municipalities"]
        population = {c: v.get("pop") or {} for c, v in ine.items()}
        payload = assemble(ids, totals, load_interim("gisco_lau")["municipalities"], population)
        fd = self.file_date()
        payload["file_date"] = fd
        payload["vintage"] = f"Hacienda CONPREL: liquidación definitiva de {YEAR}, fichero del {date_dmy(fd)}"
        payload["_files"] = [ZIP_NAME]
        return payload

"""DIR3 (Directorio Comun de Unidades Organicas y Oficinas), list of local-government units: which body belongs to which town hall.

Source: Agencia Estatal de Administracion Digital (Ministerio para la Transformacion Digital y de la Funcion Publica),
"Listado Unidades EELL" (xlsx, sheet "Unidades EELL"). Reuse under Ley 37/2007 with attribution (see `license`).

Used for ONE thing: the official link  NIF -> town hall (INE code)  and  DIR3 unit code -> town hall, so the procurement
source can place bodies that publish without a DIR3 code (Cataluna, Pais Vasco, Navarra) and the organisations that hang
from a town hall, WITHOUT matching names. Only these rows are kept:
  * the unit's root unit (C_ID_DEP_UD_PRINCIPAL) is a town hall: DIR3 "L01" + 5-digit INE code + 1 check character, and
  * its entity type (C_ID_TIPO_ENT_PUBLICA) is AY (ayuntamiento and its internal units, districts included) or OA
    (organismo autonomo).
Municipal companies, foundations, consortia and "entidades locales menores" are NOT kept: they are other legal persons.
The official table files many companies and foundations under type AY or OA, so the entity type alone is not enough: a
unit whose NIF starts with a legal-form letter of a company, foundation or association (A, B, C, D, E, F, G, H, J, N, R,
U, V, W) is dropped too. Only P (local corporation), Q (autonomous body), S (public body) and units without a valid NIF are
kept (the legal-form letter is the official classification of the NIF, not a name).
Everything else in the file (names, contacts, dates) is dropped at read time and never stored. A NIF that points to more
than one municipality is dropped (ambiguous: never guessed).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from ..core.paths import INTERIM
from ..core.source import Source, SourceInfo
from .ine_sections import _xlsx_rows

URL = "https://administracionelectronica.gob.es/ctt/resources/Soluciones/238/Descargas/Listado%20Unidades%20EELL.xlsx"
FILE = "Listado_Unidades_EELL.xlsx"
SHEET = "Unidades EELL"
HEADER = {"B": "C_ID_UD_ORGANICA", "E": "C_ID_TIPO_ENT_PUBLICA", "K": "C_ID_DEP_UD_PRINCIPAL", "R": "NIF_CIF"}
KEEP_TYPES = {"AY", "OA"}
PRIVATE_FORM_LETTERS = frozenset("ABCDEFGHJNRUVW")  # NIF legal forms: companies, foundations, associations, communities...


def is_private_form(nif: str) -> bool:
    """True when a normalised NIF starts with the legal-form letter of a company, foundation or association."""
    return bool(NIF_RE.match(nif)) and nif[0] in PRIVATE_FORM_LETTERS

ROOT_RE = re.compile(r"^L01([0-9]{5})[0-9A-Z]$")
NIF_RE = re.compile(r"^[A-Z][0-9]{7}[0-9A-Z]$")


def parse_units(rows, known_ine: set[str]) -> dict:
    """Rows ({column letter: text}) -> {"by_code": {dir3: ine}, "by_nif": {nif: ine}, "stats": {...}}. Pure function."""
    by_code: dict[str, str] = {}
    nifs: dict[str, set[str]] = {}
    kept = skipped_type = skipped_private = unknown_ine = header_rows = 0
    for r in rows:
        if r.get("B") == "C_ID_UD_ORGANICA":
            if {k: r.get(k, "").strip() for k in HEADER} != HEADER:
                raise ValueError(f"DIR3 EELL: unexpected header {r}")
            header_rows += 1
            continue
        m = ROOT_RE.match(r.get("K", "").strip().upper())
        if not m:
            continue
        if r.get("E", "").strip().upper() not in KEEP_TYPES:
            skipped_type += 1
            continue
        ine = m.group(1)
        if ine not in known_ine:
            unknown_ine += 1
            continue
        nif = re.sub(r"[\s.\-]", "", r.get("R", "")).upper()
        if is_private_form(nif):
            skipped_private += 1
            continue
        kept += 1
        code = r.get("B", "").strip().upper()
        if code:
            by_code[code] = ine
        if NIF_RE.match(nif):
            nifs.setdefault(nif, set()).add(ine)
    if not header_rows:
        raise ValueError("DIR3 EELL: header row not found")
    by_nif = {n: next(iter(s)) for n, s in nifs.items() if len(s) == 1}
    return {
        "by_code": dict(sorted(by_code.items())),
        "by_nif": dict(sorted(by_nif.items())),
        "stats": {"units_kept": kept, "units_other_type_skipped": skipped_type, "units_private_form_skipped": skipped_private,
                  "units_unknown_ine": unknown_ine,
                  "nifs": len(nifs), "nifs_ambiguous_dropped": len(nifs) - len(by_nif),
                  "municipalities_with_nif": len(set(by_nif.values()))},
    }


class Dir3Eell(Source):
    info = SourceInfo(
        id="dir3_eell",
        title="DIR3: unidades de las entidades locales (NIF y código de cada unidad)",
        publisher="Agencia Estatal de Administración Digital, Ministerio para la Transformación Digital y de la Función Pública",
        homepage="https://administracionelectronica.gob.es/ctt/dir3/descargas",
        license="Reutilización con cita de la fuente, sin desnaturalizar el sentido de la información (Ley 37/2007; aviso legal de "
        "administracionelectronica.gob.es). Origen de los datos: Agencia Estatal de Administración Digital del Ministerio para la "
        "Transformación Digital y de la Función Pública.",
        description="Directorio común de unidades orgánicas de las entidades locales. Solo se usa el NIF y el código de las "
        "unidades de cada ayuntamiento y de sus organismos autónomos, para asignar cada contrato a su municipio.",
        used_for=["Asignar la contratación pública (PLACSP) al municipio del ayuntamiento y de sus organismos"],
    )

    def fetch(self, force: bool = False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        path =self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{path} missing - run: uv run python -m pipeline fetch dir3_eell")
        known = {m["code"] for m in json.loads((INTERIM / "gisco_lau.json").read_text())["data"]["municipalities"]}
        out = parse_units(_xlsx_rows(path, SHEET), known)
        s = out["stats"]
        if s["units_kept"] < 15000 or s["municipalities_with_nif"] < 7000:
            raise ValueError(f"DIR3 EELL: too few rows kept ({s}); the file layout may have changed")
        print(f"    {s}")
        downloaded = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date().isoformat()
        return {"vintage": f"DIR3 EELL (descarga {downloaded})", "_files": [FILE], **out}

"""Catálogo Nacional de Hospitales 2025 (Ministerio de Sanidad): every hospital with beds, its municipality and its owner.

One xlsx (sheet "DIRECTORIO DE HOSPITALES", one row per hospital). Only what a public map needs is kept: the name of the
institution, the INE code of its municipality (the catalogue writes 6 digits, the INE code of 5 plus a check digit, so the
first 5), the beds ("CAMAS"), the class of centre and the functional dependency. Everything else in the sheet is dropped
before anything is stored: street address, postal code, telephone, e-mail, the national centre code and the complex ids.

Dependency -> `d` (the catalogue's "Cód. Dep. Funcional", sheet "DEPENDENCIA FUNCIONAL"):

* "pu" (público): 1 Ingesa, 2 servicios de salud de las CCAA, 3 y 4 otros centros públicos estatales y autonómicos, 5 diputación
  o cabildo, 6 municipio, 7 Ministerio de Defensa, 8 otras entidades u organismos públicos;
* "pr" (privado): 20 privados;
* "ot" (otro): 21 mutuas colaboradoras con la Seguridad Social, 22 ONG, and any code the mapping does not know (counted in
  `stats["dependency_unknown"]`, never guessed as public or private).

Class of centre -> `f`, a short word: C11 general, C12 especializado, C13 larga estancia (media y larga estancia), C14 salud
mental (salud mental y toxicomanías), C190 otros (otros centros con internamiento).

The catalogue lists the hospitals running on 31 December 2024 (the page says "Año 2025, actualizado a 31 de diciembre 2024");
the file was last saved on 2025-10-28 (docProps of the xlsx). Hospitals have no coordinates in the file: the map puts each one
on the centroid of its municipality.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
import zipfile

from ..core.paths import INTERIM
from ..core.source import Source, SourceInfo
from .ine_sections import _xlsx_rows

URL = "https://www.sanidad.gob.es/estadEstudios/estadisticas/sisInfSanSNS/ofertaRecursos/hospitales/docs/CNH_2025.xlsx"
HOME_URL = "https://www.sanidad.gob.es/estadEstudios/estadisticas/sisInfSanSNS/ofertaRecursos/hospitales/home.htm"
LEGAL_URL = "https://www.sanidad.gob.es/avisoLegal/home.htm"
FILE = "CNH_2025.xlsx"
SHEET = "DIRECTORIO DE HOSPITALES"
CATALOGUE = "Catálogo Nacional de Hospitales 2025"
AS_OF = "2024-12-31"
AS_OF_LABEL = "31 de diciembre de 2024"
EXPECTED = {"B": "CODCNH", "C": "Nombre Centro", "F": "Cód. Municipio", "M": "CAMAS", "N": "Cód. Clase de Centro", "P": "Cód. Dep. Funcional"}
MIN_HOSPITALS, MAX_HOSPITALS = 800, 900

PUBLIC = {"1", "2", "3", "4", "5", "6", "7", "8"}
PRIVATE = {"20"}
CLASS_SHORT = {"C11": "general", "C12": "especializado", "C13": "larga estancia", "C14": "salud mental", "C190": "otros"}
CLASS_NAME = {
    "general": "Hospitales generales",
    "especializado": "Hospitales especializados",
    "larga estancia": "Hospitales de media y larga estancia",
    "salud mental": "Hospitales de salud mental y tratamiento de toxicomanías",
    "otros": "Otros centros con internamiento",
}
CODE_RE = re.compile(r"^\d{6}$")


def dependency(code: str) -> str | None:
    """Catalogue dependency code -> "pu" | "pr" | "ot"; None for a blank code (the caller counts it)."""
    c = (code or "").strip()
    if not c:
        return None
    return "pu" if c in PUBLIC else "pr" if c in PRIVATE else "ot"


def file_date(path) -> str | None:
    """Date (YYYY-MM-DD) the xlsx was last saved, from its docProps; None if the file has none."""
    try:
        with zipfile.ZipFile(path) as zf:
            root = ET.fromstring(zf.read("docProps/core.xml"))
    except (KeyError, OSError, ET.ParseError, zipfile.BadZipFile):
        return None
    for el in root.iter():
        if el.tag.endswith("}modified") and el.text:
            return el.text[:10]
    return None


def parse_hospitals(rows, known_ine: set[str]) -> dict:
    """Rows of the directory sheet (dicts by column letter, the header first) -> {"hospitals": [...], "stats": {...}}.

    A hospital is {"name", "muni" (INE 5), "beds" (int or None), "cls" (short word), "dep" ("pu"|"pr"|"ot")}. A row whose
    municipality is not in `known_ine` is left out and counted (`municipality_unknown`): a code is never guessed.
    """
    stats = {"rows": 0, "municipality_unknown": 0, "beds_missing": 0, "class_unknown": 0, "dependency_unknown": 0, "duplicate_code": 0}
    out, seen = [], set()
    header_ok = False
    for r in rows:
        if not header_ok:
            got = {k: (r.get(k) or "").strip() for k in EXPECTED}
            if got != EXPECTED:
                raise ValueError(f"CNH: unexpected header {got!r}, expected {EXPECTED!r}")
            header_ok = True
            continue
        name = " ".join((r.get("C") or "").split())
        if not name:
            continue
        stats["rows"] += 1
        code = (r.get("F") or "").strip()
        muni = code[:5] if CODE_RE.match(code) else ""
        if muni not in known_ine:
            stats["municipality_unknown"] += 1
            continue
        key = (r.get("B") or "").strip()
        if key and key in seen:
            stats["duplicate_code"] += 1
            continue
        seen.add(key)
        beds_text = (r.get("M") or "").strip()
        beds = int(beds_text) if beds_text.isdigit() else None
        stats["beds_missing"] += beds is None
        cls = CLASS_SHORT.get((r.get("N") or "").strip())
        if cls is None:
            stats["class_unknown"] += 1
            cls = "otros"
        dep_code = (r.get("P") or "").strip()
        dep = dependency(dep_code)
        if dep is None or (dep == "ot" and dep_code not in {"21", "22"}):
            stats["dependency_unknown"] += 1
            dep = "ot"
        out.append({"name": name, "muni": muni, "beds": beds, "cls": cls, "dep": dep})
    if not header_ok:
        raise ValueError("CNH: empty sheet")
    return {"hospitals": out, "stats": stats}


class SanidadCnh(Source):
    info = SourceInfo(
        id="sanidad_cnh",
        title="Catálogo Nacional de Hospitales 2025",
        publisher="Ministerio de Sanidad",
        homepage=HOME_URL,
        license="Reutilización permitida, también con fines comerciales (aviso legal del Ministerio de Sanidad). Condiciones: no "
        "desnaturalizar el contenido de la información; citar la fuente; mencionar la fecha de la última actualización. Origen "
        "de los datos: Ministerio de Sanidad, Catálogo Nacional de Hospitales 2025 (hospitales en funcionamiento a 31 de "
        "diciembre de 2024; fichero actualizado el 28 de octubre de 2025). " + LEGAL_URL,
        description="Hospitales de España con su municipio, camas, tipo de centro y dependencia (pública, privada u otra). "
        "Solo se guardan el nombre del centro, el municipio, las camas, el tipo y la dependencia: sin direcciones, teléfonos "
        "ni correos. Sin coordenadas: el mapa sitúa cada hospital en el centro de su municipio.",
        used_for=["Capa de hospitales", "Mapa: lentes de camas por 1.000 habitantes y distancia al hospital más cercano"],
    )

    def fetch(self, force: bool = False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError(f"{path} missing - run: uv run python -m pipeline fetch sanidad_cnh")
        known = {m["code"] for m in json.loads((INTERIM / "gisco_lau.json").read_text(encoding="utf-8"))["data"]["municipalities"]}
        out = parse_hospitals(_xlsx_rows(path, SHEET), known)
        n = len(out["hospitals"])
        if not MIN_HOSPITALS <= n <= MAX_HOSPITALS:
            raise ValueError(f"CNH: {n} hospitals kept ({out['stats']}); expected {MIN_HOSPITALS}-{MAX_HOSPITALS}, the layout may have changed")
        print(f"    {n} hospitals, {sum(h['beds'] or 0 for h in out['hospitals']):,} beds; {out['stats']}")
        saved = file_date(path)
        return {
            "vintage": f"{CATALOGUE} (a {AS_OF_LABEL})",
            "_files": [FILE],
            "catalogue": CATALOGUE, "as_of": AS_OF, "as_of_label": AS_OF_LABEL, "file_date": saved,
            "classes": CLASS_NAME,
            **out,
        }

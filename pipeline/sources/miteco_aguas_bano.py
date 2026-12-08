"""Bathing waters of Spain (MITECO, census of bathing water zones 2025, data of Náyade of the Ministerio de Sanidad): beaches, river, lake and transitional bathing zones.

The raw file is the zip `censoaguasbano_2025.zip` of the MITECO download centre (shapefile `ProtectedAreaPoint`, INSPIRE "protected sites" schema, WGS84).
The DBF already has `lon` and `lat`, so the .shp is not read. `process` keeps the zones that are alive (`endLife` empty and `wEvolution` not `deletion`) and
inside the box of Spain with Canarias. The name is `nameText`, except when it holds a `?` (a character the source lost): then `nameTxtInt`. The source text is kept as it is
(upper case, with the sampling point suffix `PM1`). The file has no quality classification: only the census of zones.
"""

from __future__ import annotations

import zipfile

from ..core import fetch
from ..core.shapefile import read_dbf_all
from ..core.source import Source, SourceInfo

RAW_FILE = "censoaguasbano_2025.zip"
MEMBER = "ProtectedAreaPoint/ProtectedAreaPoint.dbf"
PAGE = "https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/censo-aguas-bano.html"
TYPES = {"coastalBathingWater": "costa", "riverBathingWater": "rio", "lakeBathingWater": "lago", "transitionalBathingWater": "transicion"}
BOX = (-18.5, 4.5, 27.5, 44.0)  # lon0, lon1, lat0, lat1: Spain with Canarias


def parse(rows: list) -> tuple[list, dict]:
    """Items [id, name, lon, lat, type] sorted by id, and the counts of what was left out."""
    items, drop = [], {"source_rows": len(rows), "inactive": 0, "outside_spain": 0}
    for r in rows:
        if r["endLife"] or r["wEvolution"] == "deletion":
            drop["inactive"] += 1
            continue
        kind = TYPES.get(r["spZoneType"])
        if kind is None:
            raise ValueError(f"unknown zone type {r['spZoneType']!r}")
        name = r["nameText"] if r["nameText"] and "?" not in r["nameText"] else r["nameTxtInt"]
        lon, lat = round(float(r["lon"]), 5), round(float(r["lat"]), 5)
        if not (BOX[0] <= lon <= BOX[1] and BOX[2] <= lat <= BOX[3]):
            drop["outside_spain"] += 1
            continue
        items.append([r["thematicId"], name, lon, lat, kind])
    items.sort(key=lambda i: i[0])
    return items, drop


class MitecoAguasBano(Source):
    info = SourceInfo(
        id="miteco_aguas_bano",
        title="MITECO: censo de zonas de aguas de baño 2025 (datos de Náyade)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO); Ministerio de Sanidad (Náyade)",
        homepage=PAGE,
        license="Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011): reutilización citando la fuente, sin sugerir respaldo y manteniendo la fecha de los datos; no es CC BY",
        description="Censo de zonas de aguas de baño de España de 2025 (Directiva 2006/7/CE): nombre, tipo (costa, río, lago, aguas de transición) y posición de cada zona.",
        used_for=["Capa de zonas de baño"],
    )

    def fetch(self, force=False):
        if not (self.raw_dir / RAW_FILE).exists():
            raise FileNotFoundError(f"{self.raw_dir / RAW_FILE} is missing: download the census zip from {PAGE} and place it there")

    def process(self):
        path = self.raw_dir / RAW_FILE
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing (see fetch)")
        fetch.register_local(self.id, RAW_FILE, PAGE)
        with zipfile.ZipFile(path) as z:
            rows = read_dbf_all(z.open(MEMBER))
        items, drop = parse([r for r in rows if r is not None])
        by_type = {k: sum(1 for i in items if i[4] == k) for k in TYPES.values()}
        date = fetch.read_manifest(self.id)[RAW_FILE]["retrieved"][:10]
        print(f"    {len(items)} bathing zones kept of {drop['source_rows']} ({drop['inactive']} not alive, {drop['outside_spain']} outside Spain): {by_type}")
        return {"vintage": "Censo de zonas de aguas de baño 2025 (MITECO), archivo recibido el " + date, "_files": [RAW_FILE], "date": date, "year": 2025, "dropped": drop, "items": items}


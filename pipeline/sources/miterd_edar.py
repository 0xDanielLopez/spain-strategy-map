"""Urban waste water treatment plants of Spain (MITECO, questionnaire 2023 of Directive 91/271/EEC).

The raw file is the zip `depuradorasq2023.zip` of the MITECO download centre (shapefile `Depuradoras_Aguas_Residuales_Urbanas_Q2023`, WGS84, points).
The DBF has no coordinates: the position comes from the Point geometry of the .shp, which has the same order of records as the DBF.
`process` keeps the rows with `uwwState` 1 (active) inside the box of Spain with Canarias. NB: 183 of the active rows are placeholders of an agglomeration
"without a treatment plant" (`Leyenda` "Sistemas de colectores sin depuradora", name "SIN EDAR ..."): they are not plants, so they are left out
and only counted (`sin_depuradora`). The treatment is the best level the plant declares; `bad` is the plant's own performance declaration in the questionnaire.
"""

from __future__ import annotations

import zipfile

from ..core import fetch
from ..core.shapefile import read_dbf_all, read_points
from ..core.source import Source, SourceInfo

RAW_FILE = "depuradorasq2023.zip"
BASE = "Depuradoras_Aguas_Residuales_Urbanas_Q2023"
PAGE = "https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/situacion-q2023.html"
BOX = (-18.5, 4.5, 27.5, 44.0)  # lon0, lon1, lat0, lat1: Spain with Canarias
SIZES = ["< 2.000 h.e.", "2.000-10.000 h.e.", "10.000-150.000 h.e.", "> 150.000 h.e.", "Sistemas de colectores sin depuradora", "Carga desconocida"]
NO_PLANT = "Sistemas de colectores sin depuradora"


def _int(s: str):
    return int(float(s)) if s.strip() else None


def treatment(r: dict):
    if "true" in (r["uwwOtherT"], r["uwwNRemov"], r["uwwPRemov"]):
        return "mas_riguroso"
    if r["uwwSeconT"] == "true":
        return "secundario"
    if r["uwwPrimaT"] == "true":
        return "primario"
    return None


def parse(rows: list, points: list) -> tuple[list, dict]:
    """Items [code, name, lon, lat, load, capacity, size, treatment, bad] sorted by code, and the counts of what was left out."""
    if len(rows) != len(points):
        raise ValueError(f"dbf has {len(rows)} rows but shp has {len(points)} points")
    items, drop = [], {"source_rows": len(rows), "state": {}, "inactive": 0, "outside_spain": 0, "sin_depuradora": 0}
    for r, pt in zip(rows, points):
        drop["state"][r["uwwState"]] = drop["state"].get(r["uwwState"], 0) + 1
        if r["uwwState"] != "1":
            drop["inactive"] += 1
            continue
        if pt is None or not (BOX[0] <= pt[0] <= BOX[1] and BOX[2] <= pt[1] <= BOX[3]):
            drop["outside_spain"] += 1
            continue
        if r["Leyenda"] not in SIZES:
            raise ValueError(f"unknown size class {r['Leyenda']!r}")
        if r["Leyenda"] == NO_PLANT:  # an agglomeration without a treatment plant: not a plant, not drawn
            drop["sin_depuradora"] += 1
            continue
        bad = {"true": True, "false": False}.get(r["uwwBadPf"])
        items.append([r["uwwCode"], r["uwwName"], round(pt[0], 5), round(pt[1], 5), _int(r["uwwLoadEn"]), _int(r["uwwCapaci"]), r["Leyenda"], treatment(r), bad])
    items.sort(key=lambda i: i[0])
    return items, drop


class MiterdEdar(Source):
    info = SourceInfo(
        id="miterd_edar",
        title="MITECO: depuradoras de aguas residuales urbanas, cuestionario 2023 (Directiva 91/271/CEE)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO)",
        homepage=PAGE,
        license="Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011): reutilización citando la fuente, sin sugerir respaldo y manteniendo la fecha de los datos; no es CC BY",
        description="Depuradoras de aguas residuales urbanas de España según el cuestionario de 2023 de la Directiva 91/271/CEE: posición, carga entrante, capacidad, "
        "tramo de tamaño, nivel de tratamiento y cumplimiento declarado.",
        used_for=["Capa de depuradoras"],
    )

    def fetch(self, force=False):
        if not (self.raw_dir / RAW_FILE).exists():
            raise FileNotFoundError(f"{self.raw_dir / RAW_FILE} is missing: download the Q2023 treatment plants zip from {PAGE} and place it there")

    def process(self):
        path = self.raw_dir / RAW_FILE
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing (see fetch)")
        fetch.register_local(self.id, RAW_FILE, PAGE)
        with zipfile.ZipFile(path) as z:
            rows = read_dbf_all(z.open(BASE + ".dbf"))
            points = read_points(z.open(BASE + ".shp"))
        if any(r is None for r in rows):
            raise ValueError("deleted dbf records: the positions would not match")
        items, drop = parse(rows, points)
        date = fetch.read_manifest(self.id)[RAW_FILE]["retrieved"][:10]
        print(f"    {len(items)} plants kept of {drop['source_rows']}: uwwState {drop['state']}, {drop['sin_depuradora']} without a plant, {drop['outside_spain']} outside Spain")
        return {"vintage": "Cuestionario 2023 de la Directiva 91/271/CEE (MITECO), archivo recibido el " + date, "_files": [RAW_FILE], "date": date, "year": 2023, "dropped": drop, "items": items}

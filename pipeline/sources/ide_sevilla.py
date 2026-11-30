"""ide.SEVILLA open data (Ayuntamiento de Sevilla, Gerencia de Urbanismo): bike lanes and bike parking for the Sevilla city map.

A library for the Sevilla city scope (not part of the national build, not auto-registered: the registry only discovers
classes that carry `info` at class level; the layers are read through core.arcgis.read_layer):

    read_bike_lanes()   -> {"lines": [[(lon, lat), ...], ...], "pages", "layer"}   layer 2 "CarrilBici_Eje" (polylines)
    read_bike_parking() -> {"points": [(lon, lat, hoops), ...], "pages", "layer"}  layer 0 "Aparcabicicletas" (points)
    read_barrios()       -> {"barrios": {name: [rings...]}, "polygons", "pages", "layer"}  layer 0 "Barrios_de_Sevilla" (polygons, merged by name)
    metres_per_cell(lines, to_km, cell_at)   metres of line inside each grid cell
    hoops_per_cell(points, to_km, cell_at)   bike hoops ("aros") and stands inside each grid cell

Licences, read on each item's ArcGIS page (2026-11-29), the Ayuntamiento's own wording:
* Vias_Ciclistas_Sevilla (item 07194227d220444a95b18f1bdd4cbb43): "Reconocimiento 4.0 Internacional (CC BY 4.0)", credit
  "Delineación de IDE.Sevilla".
* Aparcabicicletas (item 213158e256994ad8813846f032358058): the label says "Reconocimiento 4.0 Internacional (CC BY 4.0)" but its
  link points to the CC BY 3.0 deed (creativecommons.org/licenses/by/3.0/deed.es_ES), credit "Ayuntamiento de Sevilla". Both are
  CC BY, attribution only; the text we publish says "CC BY" with the label and the link as found.
* Barrios_de_Sevilla (item 38827fc3eac142149801c2efa2a0bdf9, layer 0): licence shown by the item, "Reconocimiento 4.0 Internacional
  (CC BY 4.0)", source line "Fuente: Gerencia de Urbanismo" (checked on the item 2026-11-30). The layer has 110 polygons for 109 names (a barrio comes in
  two polygons), so they are merged by name; the layer has no barrio code.
Both are open with attribution, so the layers are used; the attribution is "Ayuntamiento de Sevilla, ide.SEVILLA".
"""

from __future__ import annotations

import math

from ..core import arcgis
from ..core.geo import geojson_lines
from ..core.source import Source, SourceInfo

SERVICES = "https://services1.arcgis.com/hcmP7kr0Cx3AcTJk/arcgis/rest/services"
LANES_SERVICE = f"{SERVICES}/Vias_Ciclistas_Sevilla/FeatureServer"
LANES_LAYER = 2
PARKING_SERVICE = f"{SERVICES}/Aparcabicicletas/FeatureServer"
PARKING_LAYER = 0
BARRIOS_SERVICE = f"{SERVICES}/Barrios_de_Sevilla/FeatureServer"
BARRIOS_LAYER = 0
BARRIO_NAME_FIELD = "Barrio"
CITY_CODE = "41091"  # INE municipality code of Sevilla: the only scope these layers apply to
STEP_M = 2.0  # a line is cut into pieces of at most this length, each given to the cell that holds its midpoint
CREDIT = "Ayuntamiento de Sevilla, ide.SEVILLA"

LANES_INFO = SourceInfo(
    id="ide_sevilla_carril_bici",
    title="Vías ciclistas de Sevilla (ide.SEVILLA, Ayuntamiento de Sevilla)",
    publisher="Ayuntamiento de Sevilla, Gerencia de Urbanismo y Medio Ambiente (ide.SEVILLA)",
    homepage="https://www.arcgis.com/home/item.html?id=07194227d220444a95b18f1bdd4cbb43",
    license="CC BY 4.0 (Reconocimiento 4.0 Internacional). Fuente: Ayuntamiento de Sevilla, ide.SEVILLA",
    description="Ejes de la red de carril bici de Sevilla (capa CarrilBici_Eje): un tramo por línea, con tipo, ubicación y sentido. Se mide la longitud dentro de cada hexágono.",
    used_for=["Lente de carril bici del mapa de ciudad de Sevilla"],
)
PARKING_INFO = SourceInfo(
    id="ide_sevilla_aparcabicis",
    title="Aparcabicicletas de Sevilla (ide.SEVILLA, Ayuntamiento de Sevilla)",
    publisher="Ayuntamiento de Sevilla, Gerencia de Urbanismo (ide.SEVILLA)",
    homepage="https://www.arcgis.com/home/item.html?id=213158e256994ad8813846f032358058",
    license="CC BY (Reconocimiento). La ficha dice 4.0 pero enlaza la versión 3.0. Fuente: Ayuntamiento de Sevilla, ide.SEVILLA",
    description="Puntos de aparcabicicletas instalados en la vía pública de Sevilla, con su número de aros. Dato de 2014, actualización anual según la ficha.",
    used_for=["Lente de aparcabicicletas del mapa de ciudad de Sevilla"],
)
BARRIOS_INFO = SourceInfo(
    id="ide_sevilla_barrios",
    title="Barrios de Sevilla (ide.SEVILLA, Ayuntamiento de Sevilla)",
    publisher="Ayuntamiento de Sevilla, Gerencia de Urbanismo y Medio Ambiente (ide.SEVILLA)",
    homepage="https://www.arcgis.com/home/item.html?id=38827fc3eac142149801c2efa2a0bdf9",
    license="CC BY 4.0 (Reconocimiento 4.0 Internacional). Fuente: Gerencia de Urbanismo, Ayuntamiento de Sevilla, ide.SEVILLA",
    description="Polígonos de los barrios de Sevilla (capa Barrios_de_Sevilla): 110 polígonos para 109 nombres. Solo se dibujan y se nombran; no son unidad de datos.",
    used_for=["Mapa de secciones de la página de la ciudad de Sevilla: contorno y nombre del barrio"],
)
ATTRIBUTION = [
    {"data": "carril bici de Sevilla",
     "source": "Ayuntamiento de Sevilla, ide.SEVILLA: Vías ciclistas de Sevilla (capa CarrilBici_Eje)",
     "license": f"CC BY 4.0 (Reconocimiento 4.0 Internacional). Fuente: {CREDIT}."},
    {"data": "aparcabicicletas de Sevilla",
     "source": "Ayuntamiento de Sevilla, ide.SEVILLA: Aparcabicicletas",
     "license": f"CC BY (Reconocimiento): la ficha del Ayuntamiento dice 4.0 y enlaza la versión 3.0. Fuente: {CREDIT}."},
    {"data": "barrios de Sevilla",
     "source": "Ayuntamiento de Sevilla, ide.SEVILLA: Barrios de Sevilla (capa Barrios_de_Sevilla)",
     "license": "CC BY 4.0 (Reconocimiento 4.0 Internacional). Fuente: Gerencia de Urbanismo, Ayuntamiento de Sevilla, ide.SEVILLA."},
]


def applies(codes: list[str]) -> bool:
    return list(codes) == [CITY_CODE]


class _Layer(Source):
    def __init__(self, info):
        self.info = info


def read_bike_lanes() -> dict:
    """Active lane axes (a segment with a 'baja' date, C_F_BAJA, is no longer in service and is skipped)."""
    r = arcgis.read_layer(_Layer(LANES_INFO), LANES_SERVICE, LANES_LAYER, "carril_bici")
    lines, retired = [], 0
    for f in r["features"]:
        if (f.get("properties") or {}).get("C_F_BAJA") is not None or not f.get("geometry"):
            retired += 1
            continue
        lines.extend(geojson_lines(f["geometry"]))
    return {"lines": lines, "features": len(r["features"]), "retired": retired, "pages": r["pages"], "layer": r["layer"]}


def read_bike_parking() -> dict:
    """Stands in service (INSTALADO = 'SI'); `hoops` is the layer's AROS (a hoop holds two bikes), 1 if it is empty."""
    r = arcgis.read_layer(_Layer(PARKING_INFO), PARKING_SERVICE, PARKING_LAYER, "aparcabicis")
    points, not_installed = [], 0
    for f in r["features"]:
        p, g = f.get("properties") or {}, f.get("geometry")
        if not g or g.get("type") != "Point" or str(p.get("INSTALADO") or "").strip().upper() == "NO":
            not_installed += 1
            continue
        hoops = p.get("AROS")
        points.append((g["coordinates"][0], g["coordinates"][1], int(hoops) if isinstance(hoops, (int, float)) and hoops > 0 else 1))
    return {"points": points, "features": len(r["features"]), "not_installed": not_installed, "pages": r["pages"], "layer": r["layer"]}


def merge_by_name(features: list, field: str = BARRIO_NAME_FIELD) -> dict[str, list]:
    """{name: [ring, ...]} with the rings of every polygon of the same (stripped) name together, in layer order.

    A ring is [(lon, lat), ...]; the holes of a polygon are kept as rings of their own (the drawing uses even-odd fill)."""
    out: dict[str, list] = {}
    for f in features:
        name = str((f.get("properties") or {}).get(field) or "").strip()
        g = f.get("geometry")
        if not name or not g:
            continue
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]] if g["type"] == "Polygon" else []
        for poly in polys:
            out.setdefault(name, []).extend([(x, y) for x, y, *_ in ring] for ring in poly)
    return out


def read_barrios() -> dict:
    """Barrio polygons merged by name (see `merge_by_name`)."""
    r = arcgis.read_layer(_Layer(BARRIOS_INFO), BARRIOS_SERVICE, BARRIOS_LAYER, "barrios")
    return {"barrios": merge_by_name(r["features"]), "polygons": len(r["features"]), "pages": r["pages"], "layer": r["layer"]}


def metres_per_cell(lines, to_km, cell_at) -> dict[int, float]:
    """Metres of line inside each cell. `to_km(lon, lat)` -> (x, y) in the grid's km; `cell_at(x, y)` -> cell index or -1.
    Real length of each segment (flat approximation at its latitude), cut into pieces of at most STEP_M."""
    out: dict[int, float] = {}
    for line in lines:
        for (x0, y0), (x1, y1) in zip(line, line[1:]):
            m = math.hypot((x1 - x0) * 111195 * math.cos(math.radians((y0 + y1) / 2)), (y1 - y0) * 111195)
            if m <= 0:
                continue
            k = max(1, math.ceil(m / STEP_M))
            for i in range(k):
                t = (i + 0.5) / k
                c = cell_at(*to_km(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
                if c >= 0:
                    out[c] = out.get(c, 0.0) + m / k
    return out


def hoops_per_cell(points, to_km, cell_at) -> dict[int, int]:
    """Hoops (aros) of the stands inside each cell."""
    out: dict[int, int] = {}
    for lon, lat, hoops in points:
        c = cell_at(*to_km(lon, lat))
        if c >= 0:
            out[c] = out.get(c, 0) + hoops
    return out

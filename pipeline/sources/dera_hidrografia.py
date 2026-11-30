"""Junta de Andalucia DERA "Hidrografia": water surfaces (layer 03_02_MasaAgua) for the city-scale maps.

A library for the city scopes of Andalusia (not part of the national build, not auto-registered: the registry only
discovers classes that carry `info` at class level; set `info = INFO` on the class to register it):

    is_andalusian(scope)               -> True when every municipality of the scope is in Andalusia (INE province 04, 11, 14...)
    WaterMask(lon_min, lat_min, lon_max, lat_max).contains(lon, lat)  -> point inside a DERA water polygon
    overlay(cover, bbox)               -> WorldCover window whose water pixels are completed with the DERA polygons

WorldCover (10 m, read as an overview of 37-80 m) loses narrow water such as the Dársena del Guadalquivir in Sevilla; the DERA
polygons (BTN25 cartography, scale 1:25.000) keep it. Only used to mark water cells; nothing else of the layer is read.

Licence: Reconocimiento 4.0 Internacional (CC BY 4.0), "Datos Espaciales de Referencia de Andalucía (DERA)", Instituto de Estadística y
Cartografía de Andalucía (IECA), Junta de Andalucía. Shapefile ETRS89 / UTM 30N inside the zip, read straight from it.
"""

from __future__ import annotations

import zipfile

from ..core import fetch
from ..core.geo import Shape, ShapeIndex
from ..core.paths import RAW
from ..core.shapefile import iter_polygons
from ..core.source import Source, SourceInfo
from ..core.utm import lonlat_to_utm, utm_to_lonlat

ZIP_URL = "https://www.juntadeandalucia.es/institutodeestadisticaycartografia/dega/sites/default/files/datos/094-dera-3-hidrografia.zip"
ZIP_PATH = "094-dera-3-hidrografia.zip"
LAYER = "03_02_MasaAgua.shp"
WATER_CLASS = 80  # WorldCover "permanent water bodies"
ANDALUSIA_PROVINCES = {"04", "11", "14", "18", "21", "23", "29", "41"}  # Almería, Cádiz, Córdoba, Granada, Huelva, Jaén, Málaga, Sevilla
ATTRIBUTION = {
    "data": "superficies de agua (dársenas, cauces, canales, embalses y lagos) de los mapas de ciudad de Andalucía",
    "source": "Junta de Andalucía, Instituto de Estadística y Cartografía de Andalucía (IECA): Datos Espaciales de Referencia de Andalucía (DERA), Hidrografía",
    "license": "CC BY 4.0. Fuente: Instituto de Estadística y Cartografía de Andalucía, Junta de Andalucía (DERA, Hidrografía).",
}

INFO = SourceInfo(
    id="dera_hidrografia",
    title="DERA Hidrografía, superficies de agua (Junta de Andalucía)",
    publisher="Instituto de Estadística y Cartografía de Andalucía (IECA), Junta de Andalucía",
    homepage="https://www.juntadeandalucia.es/institutodeestadisticaycartografia/dega/datos-espaciales-de-referencia-de-andalucia-dera",
    license="CC BY 4.0 (Reconocimiento 4.0 Internacional)",
    description="Polígonos de masas de agua (capa 03_02_MasaAgua, BTN25 1:25.000): dársenas, cauces, canales, embalses y lagos. Solo se usan en los mapas de ciudad de Andalucía.",
    used_for=["Mapas de ciudad de Andalucía: marcar como agua las celdas de agua estrecha que WorldCover no ve"],
)


class DeraHidrografia(Source):
    def __init__(self):
        self.info = INFO

    def fetch(self, force: bool = False) -> None:
        self.download(ZIP_URL, ZIP_PATH, force=force, expect_binary=True)

    def process(self) -> dict:
        return {"vintage": "DERA Hidrografía (BTN25)"}


def read_water_rings(lon_min, lat_min, lon_max, lat_max, zip_path=None) -> list[list[tuple[float, float]]]:
    """Rings (lon, lat) of the DERA water polygons that touch the window, for drawing (a hole is a ring of its own: fill even-odd)."""
    path = zip_path or RAW / INFO.id / ZIP_PATH
    if not path.exists():
        if fetch.OFFLINE:
            raise fetch.OfflineError(f"missing {path}")
        DeraHidrografia().fetch()
    corners = [lonlat_to_utm(x, y) for x in (lon_min, lon_max) for y in (lat_min, lat_max)]
    x0, x1 = min(c[0] for c in corners), max(c[0] for c in corners)
    y0, y1 = min(c[1] for c in corners), max(c[1] for c in corners)
    out = []
    with zipfile.ZipFile(path) as zf, zf.open(LAYER) as f:
        for _, rings in iter_polygons(f):
            pts = [p for r in rings for p in r]
            if pts and min(p[0] for p in pts) <= x1 and max(p[0] for p in pts) >= x0 and min(p[1] for p in pts) <= y1 and max(p[1] for p in pts) >= y0:
                out.extend([utm_to_lonlat(x, y) for x, y in r] for r in rings)
    return out


def is_andalusian(scope: dict, codes: list[str]) -> bool:
    """True when every municipality of the scope (INE codes) is in an Andalusian province."""
    return bool(codes) and all(c[:2] in ANDALUSIA_PROVINCES for c in codes)


class WaterMask:
    """DERA water polygons that touch a lon/lat window; contains(lon, lat) is a point-in-polygon test in UTM metres."""

    def __init__(self, shapes: list[Shape]):
        self.index = ShapeIndex(shapes, cell_km=1000.0)  # coordinates are metres, so "km" here is 1000 m of UTM

    @classmethod
    def read(cls, lon_min, lat_min, lon_max, lat_max, zip_path=None) -> "WaterMask":
        path = zip_path or RAW / INFO.id / ZIP_PATH
        if not path.exists():
            if fetch.OFFLINE:
                raise fetch.OfflineError(f"missing {path}")
            DeraHidrografia().fetch()
        corners = [lonlat_to_utm(x, y) for x in (lon_min, lon_max) for y in (lat_min, lat_max)]
        x0, x1 = min(c[0] for c in corners), max(c[0] for c in corners)
        y0, y1 = min(c[1] for c in corners), max(c[1] for c in corners)
        shapes = []
        with zipfile.ZipFile(path) as zf, zf.open(LAYER) as f:
            for _, rings in iter_polygons(f):
                pts = [p for r in rings for p in r]
                if pts and min(p[0] for p in pts) <= x1 and max(p[0] for p in pts) >= x0 and min(p[1] for p in pts) <= y1 and max(p[1] for p in pts) >= y0:
                    shapes.append(Shape(rings))
        return cls(shapes)

    def contains(self, lon: float, lat: float) -> bool:
        return self.index.locate(*lonlat_to_utm(lon, lat)) >= 0


class WaterOverlay:
    """A WorldCover window where the points inside a DERA water polygon read as water (class 80)."""

    def __init__(self, cover, mask):
        self.cover, self.mask = cover, mask

    def at(self, lon: float, lat: float) -> int:
        return WATER_CLASS if self.mask.contains(lon, lat) else self.cover.at(lon, lat)

    def __getattr__(self, name):  # anything else the window offers (pixel_m, tiles...)
        return getattr(self.cover, name)


def overlay(cover, bbox) -> WaterOverlay:
    return WaterOverlay(cover, WaterMask.read(*bbox))

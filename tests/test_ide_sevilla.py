"""ArcGIS reader and the Sevilla bike layers, with invented data (no network)."""

from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core import arcgis, fetch
from pipeline.core.hexgrid import HexGrid
from pipeline.sources import ide_sevilla as ide


def feature(i, geom, **props):
    return {"type": "Feature", "id": i, "geometry": geom, "properties": {"OBJECTID": i, **props}}


class FakeServer:
    """Serves a layer of `features` in pages of `size` and records every URL asked for."""

    def __init__(self, features, size=2, count=None, edit=1792051675277):
        self.features, self.size, self.count, self.edit, self.urls = features, size, count, edit, []

    def download(self, source_id, url, rel_path, **kw):
        self.urls.append(url)
        dest = Path(self.root) / source_id / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if "returnCountOnly" in url:
            doc = {"count": len(self.features) if self.count is None else self.count}
        elif "/query?" in url:
            off = int(url.split("resultOffset=")[1].split("&")[0])
            assert "orderByFields=OBJECTID" in url and "outSR=4326" in url and "f=geojson" in url
            doc = {"type": "FeatureCollection", "features": self.features[off:off + self.size]}
            if off + self.size < len(self.features):
                doc["exceededTransferLimit"] = True
        else:
            doc = {"name": "L", "geometryType": "esriGeometryPolyline", "maxRecordCount": self.size, "objectIdField": "OBJECTID",
                   "editingInfo": {"lastEditDate": self.edit, "dataLastEditDate": self.edit}}
        dest.write_text(json.dumps(doc), encoding="utf-8")
        return dest


class Src:
    id = "t_src"


class ReaderTest(unittest.TestCase):
    def run_read(self, server):
        with tempfile.TemporaryDirectory() as d:
            server.root = d
            man = {}

            class S(Src):
                def download(self, url, rel, **kw):
                    p = server.download(self.id, url, rel)
                    man[rel] = {"url": url, "sha256": "x" + rel}
                    return p

            with mock.patch.object(fetch, "RAW", Path(d)), mock.patch.object(fetch, "read_manifest", lambda sid: man), \
                    mock.patch.object(fetch, "annotate", lambda sid, rel, **kw: man[rel].update(kw)), mock.patch.object(arcgis.time, "sleep"):
                out = arcgis.read_layer(S(), "https://x/y/FeatureServer", 2, "lay")
            return out, man

    def test_pages_are_read_in_order_and_provenance_kept(self):
        feats = [feature(i, {"type": "LineString", "coordinates": [[0, 0], [1, 1]]}) for i in range(1, 6)]
        server = FakeServer(feats, size=2)
        out, man = self.run_read(server)
        self.assertEqual([f["id"] for f in out["features"]], [1, 2, 3, 4, 5])
        self.assertEqual([(p["offset"], p["features"]) for p in out["pages"]], [(0, 2), (2, 2), (4, 1)])
        self.assertTrue(all(p["sha256"] for p in out["pages"]))
        self.assertEqual(out["layer"]["last_edit_date"], "2026-10-15T08:07:55Z")
        self.assertEqual(man["lay/layer.json"]["layer_data_last_edit_date"], "2026-10-15T08:07:55Z")
        self.assertEqual(out["layer"]["max_record_count"], 2)

    def test_count_mismatch_fails(self):
        feats = [feature(i, {"type": "Point", "coordinates": [0, 0]}) for i in range(1, 4)]
        with self.assertRaises(RuntimeError):
            self.run_read(FakeServer(feats, size=2, count=9))

    def test_exact_multiple_of_page_size_stops(self):
        feats = [feature(i, {"type": "Point", "coordinates": [0, 0]}) for i in range(1, 5)]
        out, _ = self.run_read(FakeServer(feats, size=2))
        self.assertEqual(len(out["features"]), 4)


class Geometry(unittest.TestCase):
    grid = HexGrid.covering(3.0, 3.0, 0.15)
    # fake projection: 1 degree of longitude = 1 km east, 1 degree of latitude = 1 km north (y grows down in the grid)
    to_km = staticmethod(lambda lon, lat: (lon, 3.0 - lat))

    def test_line_length_is_split_between_cells_and_conserved(self):
        # 0.01 deg of lon at lat 37.4 = 0.884 km of real length; the cell lookup follows the fake projection
        line = [(1.0, 1.0), (1.01, 1.0)]
        out = ide.metres_per_cell([line], self.to_km, self.grid.cell_at)
        real = 0.01 * 111195 * math.cos(math.radians(1.0))
        self.assertAlmostEqual(sum(out.values()), real, places=3)
        self.assertGreaterEqual(len(out), 1)
        self.assertTrue(all(c >= 0 for c in out))

    def test_line_across_cells_splits(self):
        line = [(0.5, 1.0), (1.5, 1.0)]  # about 1 km: 3 or more cells of 0.26 km across
        out = ide.metres_per_cell([line], self.to_km, self.grid.cell_at)
        self.assertGreaterEqual(len(out), 3)
        self.assertAlmostEqual(sum(out.values()), 1.0 * 111195 * 0.99985, delta=1)

    def test_outside_grid_is_dropped(self):
        out = ide.metres_per_cell([[(50.0, 1.0), (50.01, 1.0)]], self.to_km, self.grid.cell_at)
        self.assertEqual(out, {})

    def test_hoops_per_cell(self):
        pts = [(1.0, 1.0, 5), (1.0, 1.0, 3), (2.0, 2.0, 1), (99.0, 1.0, 7)]
        out = ide.hoops_per_cell(pts, self.to_km, self.grid.cell_at)
        self.assertEqual(sorted(out.values()), [1, 8])

    def test_applies_only_to_sevilla(self):
        self.assertTrue(ide.applies(["41091"]))
        self.assertFalse(ide.applies(["41091", "41038"]))
        self.assertFalse(ide.applies(["28079"]))


class Readers(unittest.TestCase):
    def test_lanes_skip_retired_and_parking_skips_not_installed(self):
        lanes = [feature(1, {"type": "LineString", "coordinates": [[0, 0], [1, 1]]}, C_F_BAJA=None),
                 feature(2, {"type": "MultiLineString", "coordinates": [[[0, 0], [1, 1]], [[2, 2], [3, 3]]]}, C_F_BAJA=None),
                 feature(3, {"type": "LineString", "coordinates": [[0, 0], [1, 1]]}, C_F_BAJA=1700000000000)]
        park = [feature(1, {"type": "Point", "coordinates": [-5.9, 37.3]}, INSTALADO="SI", AROS=4),
                feature(2, {"type": "Point", "coordinates": [-5.9, 37.3]}, INSTALADO="NO", AROS=4),
                feature(3, {"type": "Point", "coordinates": [-5.9, 37.3]}, INSTALADO="SI", AROS=None)]
        layer = {"last_edit_date": None}
        with mock.patch.object(arcgis, "read_layer", return_value={"features": lanes, "pages": [], "layer": layer}):
            r = ide.read_bike_lanes()
        self.assertEqual((len(r["lines"]), r["retired"]), (3, 1))
        with mock.patch.object(arcgis, "read_layer", return_value={"features": park, "pages": [], "layer": layer}):
            r = ide.read_bike_parking()
        self.assertEqual([p[2] for p in r["points"]], [4, 1])
        self.assertEqual(r["not_installed"], 1)


if __name__ == "__main__":
    unittest.main()

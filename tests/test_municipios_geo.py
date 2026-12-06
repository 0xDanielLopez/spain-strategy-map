"""municipios_geo.json: GeoJSON format, id/code agreement, RFC 7946 winding and a known bounding box."""
import json
import unittest
from pathlib import Path

from pipeline.build import municipios_geo as mg

PATH = Path(__file__).resolve().parent.parent / "web" / "data" / "municipios_geo.json"


def first_outer(feat):
    g = feat["geometry"]
    return g["coordinates"][0][0] if g["type"] == "MultiPolygon" else g["coordinates"][0]


@unittest.skipUnless(PATH.exists(), "municipios_geo.json not built")
class MunicipiosGeo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(PATH.read_text(encoding="utf-8"))
        cls.by_id = {f["id"]: f for f in cls.doc["features"]}

    def test_format(self):
        self.assertEqual(self.doc["type"], "FeatureCollection")
        self.assertGreater(len(self.doc["features"]), 8000)
        for f in self.doc["features"]:
            self.assertEqual(f["type"], "Feature")
            self.assertIn(f["geometry"]["type"], ("Polygon", "MultiPolygon"))

    def test_id_matches_code(self):
        for f in self.doc["features"]:
            self.assertIsInstance(f["id"], int)
            self.assertEqual(len(f["properties"]["c"]), 5)
            self.assertEqual(f["id"], int(f["properties"]["c"]))

    def test_outer_ring_counter_clockwise(self):
        for code in (41091, 28079, 38038):
            ring = first_outer(self.by_id[code])
            self.assertEqual(ring[0], ring[-1])
            self.assertGreater(mg.signed_area([tuple(p) for p in ring]), 0, code)

    def test_sevilla_bbox(self):
        xs, ys = zip(*(p for ring in mg._rings(self.by_id[41091]["geometry"]) for p in ring))
        self.assertTrue(min(xs) <= -5.99 <= max(xs) and min(ys) <= 37.39 <= max(ys))

    def test_check_passes_on_the_built_file(self):
        simple = json.loads((PATH.parent / "simple.json").read_text(encoding="utf-8"))
        bad = [m for lvl, m in mg.check_doc(self.doc, simple, len(__import__("gzip").compress(PATH.read_bytes(), 9))) if lvl != "PASS"]
        self.assertEqual(bad, [])


class Geometry(unittest.TestCase):
    def test_hole_is_clockwise_and_outer_ccw(self):
        outer = [[0, 0], [0, 1], [1, 1], [1, 0], [0, 0]]  # clockwise on input
        hole = [[0.2, 0.2], [0.4, 0.2], [0.4, 0.4], [0.2, 0.4], [0.2, 0.2]]  # counter-clockwise on input
        g, kept, dropped = mg.geometry([hole, outer], 0.0)
        self.assertEqual(g["type"], "Polygon")
        self.assertEqual((kept, dropped), (2, 0))
        o, h = g["coordinates"]
        self.assertGreater(mg.signed_area([tuple(p) for p in o]), 0)
        self.assertLess(mg.signed_area([tuple(p) for p in h]), 0)


if __name__ == "__main__":
    unittest.main()

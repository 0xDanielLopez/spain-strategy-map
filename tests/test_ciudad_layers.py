"""ciudad builder: water, barrios and rent. Fixtures are verbatim slices of the real responses (ide.SEVILLA Barrios_de_Sevilla layer 0 as
GeoJSON: the two polygons of VILLEGAS and three more features; INE table 59061: its header and some rows as downloaded)."""

import json
import unittest
from pathlib import Path

from pipeline.build import ciudad
from pipeline.sources import ide_sevilla, ine_ipva

FIX = Path(__file__).parent / "fixtures"
BARRIOS = json.loads((FIX / "ide_sevilla_barrios_sample.geojson").read_text(encoding="utf-8"))["features"]
SQ = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


class MergeByNameTest(unittest.TestCase):
    def test_two_polygons_of_one_name_are_merged(self):
        m = ide_sevilla.merge_by_name(BARRIOS)
        self.assertEqual(len(BARRIOS), 5)
        self.assertEqual(sorted(m), ["LA CORZA", "LOS CARTEROS", "MACARENA TRES HUERTAS-MACARENA CINCO", "VILLEGAS"])
        self.assertEqual(len(m["VILLEGAS"]), 2)
        self.assertEqual(len(m["LA CORZA"]), 1)
        self.assertTrue(all(isinstance(x, float) for p in m["VILLEGAS"][0] for x in p))

    def test_blank_name_and_missing_geometry_are_skipped(self):
        f = {"properties": {"Barrio": " "}, "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1]]]}}
        g = {"properties": {"Barrio": "X"}, "geometry": None}
        self.assertEqual(ide_sevilla.merge_by_name([f, g]), {})


class BarrioPlacementTest(unittest.TestCase):
    def test_centroid_assignment_to_district(self):
        d = ciudad.Districts({"01": {"path": ciudad.rings_path([SQ(0, 0, 10, 10)])}, "02": {"path": ciudad.rings_path([SQ(10, 0, 20, 10)])}})
        self.assertEqual(ciudad.barrio_district([SQ(11, 1, 19, 9), SQ(0, 0, 1, 1)], d), "02")  # the biggest piece decides
        self.assertIsNone(ciudad.barrio_district([SQ(30, 30, 31, 31)], d))

    def test_section_takes_the_barrio_that_holds_its_centre(self):
        bar = ciudad.Barrios({"A": [SQ(0, 0, 10, 10)], "B": [SQ(10, 0, 20, 10)]})
        secs = [{"p": ciudad.rings_path([SQ(1, 1, 3, 3)])}, {"p": ciudad.rings_path([SQ(12, 2, 14, 4)])},
                {"p": ciudad.rings_path([SQ(8, 4, 14, 6)])}, {"p": ciudad.rings_path([SQ(50, 50, 51, 51)])}]
        idx, snapped = ciudad.section_barrios(secs, bar, snap=0.0)
        self.assertEqual([bar.names[i] if i is not None else None for i in idx], ["A", "B", "B", None])  # centre x = 11 is in B
        self.assertEqual(snapped, 0)

    def test_snapping_takes_the_nearest_barrio_within_the_distance(self):
        bar = ciudad.Barrios({"A": [SQ(0, 0, 10, 10)]})
        self.assertEqual(bar.of(10.05, 5, snap=0.1), (0, True))
        self.assertEqual(bar.of(10.5, 5, snap=0.1), (None, False))

    def test_real_barrio_features_project_and_simplify(self):
        m = ide_sevilla.merge_by_name(BARRIOS)
        box = ciudad.barrio_paths(m, lambda lon, lat: ((lon + 6.0) * 100, (lat - 37.0) * 100))
        self.assertEqual(sorted(box), sorted(m))
        self.assertTrue(all(len(r) >= 3 for rs in box.values() for r in rs))
        self.assertLess(sum(len(r) for rs in box.values() for r in rs), sum(len(r) for rs in m.values() for r in rs))


class WaterTest(unittest.TestCase):
    def test_clip_to_box(self):
        r = ciudad.clip_ring(SQ(-5, -5, 5, 5), 0, 0, 10, 10)
        self.assertEqual(sorted(set(r)), sorted(SQ(0, 0, 5, 5)))

    def test_water_path_clips_simplifies_and_drops_ponds(self):
        river = [(-1.0, 0.0), (-1.0, 3.0), (9.0, 3.0), (9.0, 0.0), (-1.0, 0.0)]  # lon/lat = box units here
        pond = [(1.0, 1.0), (1.001, 1.0), (1.001, 1.001), (1.0, 1.0)]
        path, n = ciudad.water_path([river, pond], lambda lon, lat: (lon, lat), [0, 0, 8, 8])
        self.assertEqual(n, 1)
        xs = [x for r in ciudad.parse_path(path) for x, _ in r]
        self.assertGreaterEqual(min(xs), -ciudad.BBOX_PAD)  # clipped at the padded box, not at -1


class RentTest(unittest.TestCase):
    def rows(self):
        return list(ine_ipva.read_rows(FIX / "ine_ipva_59061_sample.csv", ine_ipva.DISTRICT_HEADER, "59061"))

    def test_districts_of_cities_with_a_page_only(self):
        d = ine_ipva.parse_districts(self.rows())
        self.assertEqual(sorted(d), ["4109101", "4109106"])  # Madrid and the national row are not kept
        self.assertEqual(d["4109106"]["name"], "Sevilla distrito 06")
        self.assertEqual(d["4109106"]["index"]["2024"], 121.661)
        self.assertEqual(d["4109106"]["variation"]["2015"], -0.1)
        self.assertEqual(sorted(ine_ipva.parse_districts(self.rows(), {"28079"})), ["2807901"])

    def test_header_is_validated(self):
        with self.assertRaises(ValueError):
            list(ine_ipva.read_rows(FIX / "ine_ipva_59061_sample.csv", ["Total Nacional", "Municipio", "Tipo de dato", "Periodo", "Total"], "59061"))

    def test_index_to_rise(self):
        d = ine_ipva.parse_districts(self.rows())
        self.assertEqual(ine_ipva.rise_since_base(d["4109101"]["index"], "2024"), 21.4)  # 121,391 -> +21,4 %
        self.assertEqual(ine_ipva.rise_since_base(d["4109106"]["index"], "2024"), 21.7)
        self.assertIsNone(ine_ipva.rise_since_base({"2024": 121.0}, "2024"))  # no 2015 index

    def test_rent_row(self):
        d = ine_ipva.parse_districts(self.rows())
        self.assertEqual(ciudad.rent_row(d["4109101"], "2024"), {"year": 2024, "index": 121.391, "rise": 21.4, "annual": 3.5})
        self.assertIsNone(ciudad.rent_row(d["4109101"], "2019"))
        self.assertEqual(ciudad.rent_year({"a": {"index": {"2024": 1.0, "2023": 1.0}}, "b": {"index": {"2023": 1.0, "2024": None}}}), "2023")


if __name__ == "__main__":
    unittest.main()


class BarrioAccentTest(unittest.TestCase):
    def test_words_get_their_accent(self):
        from pipeline.build.ciudad import accented
        self.assertEqual(accented("LEON XIII-LOS NARANJOS"), "LEÓN XIII-LOS NARANJOS")
        self.assertEqual(accented("CISNEO ALTO-SANTA MARIA DE GRACIA"), "CISNEO ALTO-SANTA MARÍA DE GRACIA")
        self.assertEqual(accented("PIO XII"), "PÍO XII")

    def test_whole_words_only_and_unknown_words_stay(self):
        from pipeline.build.ciudad import accented
        self.assertEqual(accented("LEONES"), "LEONES")
        self.assertEqual(accented("ENCARNACIÓN-REGINA"), "ENCARNACIÓN-REGINA")
        self.assertEqual(accented("VILLEGAS"), "VILLEGAS")


class CiudadDarkThemeTest(unittest.TestCase):
    """The page paints from the theme variables and repaints on themechange; no light-only literal in the paint code."""

    JS = (Path(__file__).resolve().parents[1] / "web" / "ciudad" / "ciudad.js").read_text(encoding="utf-8")

    def test_listens_to_themechange_and_reads_variables(self):
        self.assertIn("addEventListener('themechange'", self.JS)
        for v in ("--seq-", "--a'", "--nodata"):
            self.assertIn(v, self.JS)

    def test_no_literal_palette_outside_the_fallbacks(self):
        body = self.JS.replace(self.JS[self.JS.index("function readTheme"):self.JS.index("readTheme();")], "")
        self.assertNotIn("'#e6f2ef'", body)
        self.assertNotIn("NODATA = '#", body)

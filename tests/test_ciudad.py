"""ciudad builder: the pure functions (tourist share, district lookup, lane and stand totals) and the document checks."""

import unittest
from pathlib import Path

from pipeline.build import ciudad

SQ = lambda x0, y0, x1, y1: f"M{x0} {y0}L{x1} {y0}L{x1} {y1}L{x0} {y1}Z"
DISTRICTS = {"01": {"path": SQ(0, 0, 10, 10)}, "02": {"path": SQ(10, 0, 20, 10)}}


class TouristTest(unittest.TestCase):
    def test_row_implied_total(self):
        self.assertEqual(ciudad.tourist_row({"tourist_dwellings": 5.0, "tourist_places": 22.0, "tourist_pct": 2.5}), [5, 22, 2.5, 200])

    def test_row_zero_and_secret_and_absent(self):
        self.assertEqual(ciudad.tourist_row({"tourist_dwellings": 0.0, "tourist_places": 0.0, "tourist_pct": 0.0}), [0, 0, 0.0, None])
        self.assertEqual(ciudad.tourist_row({"tourist_dwellings": 3.0, "tourist_places": 9.0, "tourist_pct": None}), [3, 9, None, None])
        self.assertIsNone(ciudad.tourist_row({"tourist_dwellings": None, "tourist_places": None, "tourist_pct": None}))
        self.assertIsNone(ciudad.tourist_row(None))

    def test_share_is_a_ratio_of_sums_not_a_mean_of_percentages(self):
        rows = [[10, 40, 10.0, 100], [10, 30, 1.0, 1000], [0, 0, 0.0, None], None, [4, 8, None, None]]
        r = ciudad.tourist_share(rows)
        self.assertEqual(r["share_pct"], round(20 * 100 / 1100, 2))  # 1.82, not the mean of 10 and 1 (5.5)
        self.assertEqual((r["dwellings"], r["places"], r["dwellings_total_implied"], r["sections_used"]), (24, 78, 1100, 2))

    def test_share_without_data(self):
        self.assertIsNone(ciudad.tourist_share([None, [0, 0, 0.0, None]])["share_pct"])


class GeometryTest(unittest.TestCase):
    def test_point_in_rings(self):
        rings = [[(0, 0), (4, 0), (4, 4), (0, 4)]]
        self.assertTrue(ciudad.point_in_rings(2, 2, rings))
        self.assertFalse(ciudad.point_in_rings(5, 2, rings))

    def test_district_lookup(self):
        d = ciudad.Districts(DISTRICTS)
        self.assertEqual(d.of(5, 5), "01")
        self.assertEqual(d.of(15, 5), "02")
        self.assertIsNone(d.of(25, 5))

    def test_lane_km_by_district(self):
        d = ciudad.Districts(DISTRICTS)
        # 2 box units per km: a line of 30 units is 15 km, 5 km in each district and 5 km outside
        km, out = ciudad.lane_km_by_district([[(0, 5), (30, 5)]], d, 2.0)
        self.assertAlmostEqual(km["01"], 5.0, places=1)
        self.assertAlmostEqual(km["02"], 5.0, places=1)
        self.assertAlmostEqual(out, 5.0, places=1)

    def test_stands_by_district(self):
        d = ciudad.Districts(DISTRICTS)
        stands, hoops, out = ciudad.stands_by_district([(1, 1, 3), (2, 2, 1), (12, 1, 4), (40, 1, 9)], d)
        self.assertEqual((stands["01"], hoops["01"], stands["02"], hoops["02"], out), (2, 4, 1, 4, 1))


class BuildCityTest(unittest.TestCase):
    def test_document_follows_the_sections_order_and_passes_its_checks(self):
        sec_doc = {"name": "Prueba", "districts": DISTRICTS,
                   "sections": [{"c": "9999901001", "d": "9999901"}, {"c": "9999902001", "d": "9999902"}]}
        stats = {"vintage": {"tourist": "2026M05"}, "sections": {
            "9999901001": {"tourist_dwellings": 2.0, "tourist_places": 8.0, "tourist_pct": 1.0},
            "9999902001": {"tourist_dwellings": 0.0, "tourist_places": 0.0, "tourist_pct": 0.0}}}
        lanes = {"lines": [[(0.0, 5.0), (15.0, 5.0)]], "layer": {"data_last_edit_date": "2026-10-15T08:07:55Z"}}
        parking = {"points": [(1.0, 1.0, 2), (12.0, 1.0, 1)], "layer": {"data_last_edit_date": "2015-06-25T12:30:15Z"}}
        doc = ciudad.build_city("99999", sec_doc, stats, lambda lon, lat: (lon, lat), 1.0, lanes, parking)
        self.assertEqual([x["c"] for x in doc["sections"]], ["9999901001", "9999902001"])
        self.assertEqual(doc["sections"][0]["t"], [2, 8, 1.0, 200])
        self.assertAlmostEqual(doc["city"]["lane_km"], 15.0, places=1)
        self.assertEqual((doc["city"]["stands"], doc["city"]["hoops"]), (2, 3))
        self.assertEqual(doc["meta"]["dates"], {"tourist": "2026M05", "lanes": "2026-10-15", "parking": "2015-06-25"})
        self.assertEqual(doc["districts"]["01"]["tourist"]["share_pct"], 1.0)
        # the synthetic city is outside the real ranges, so only the structural checks must pass
        res = {m: lv for lv, m in ciudad.check_doc(doc, sec_doc)}
        self.assertTrue(any("same codes in the same order" in m and lv == "PASS" for m, lv in res.items()))
        self.assertTrue(any("lane of the districts" in m and lv == "PASS" for m, lv in res.items()))
        self.assertTrue(any("stands of the districts" in m and lv == "PASS" for m, lv in res.items()))


if __name__ == "__main__":
    unittest.main()


class TouristTopLabelSourceTest(unittest.TestCase):
    JS = (Path(__file__).resolve().parent.parent / "web" / "ciudad" / "ciudad.js").read_text(encoding="utf-8")

    def test_top10_uses_section_and_barrio_label_with_raw_code_second(self):
        self.assertIn("const secLabel = (s) => 'Sección ' + s.c.slice(-3)", self.JS)
        self.assertIn("barrioOf(s) ? ' · ' + barrioOf(s)", self.JS)
        self.assertIn("${esc(secLabel(r.s))}<small>${esc(r.s.c)}</small>", self.JS)
        self.assertNotIn("<span>${esc(r.s.c)}<small>", self.JS)

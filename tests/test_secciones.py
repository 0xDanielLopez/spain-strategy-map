"""secciones builder on synthetic sections (no INE files): shared arcs, district dissolve, values, check."""

import tempfile
import unittest

from pipeline.build import city, secciones
from pipeline.core.geo import MapProjection
from pipeline.sources import ine_sections

FW = {"s": 1.0, "dx": 0.0, "dy": 0.0}


def square(lon, lat, d=0.01):
    r = lambda v: round(v, 6)  # the INE cache rounds to 6 decimals: shared corners are identical
    return [[(r(lon), r(lat)), (r(lon), r(lat + d)), (r(lon + d), r(lat + d)), (r(lon + d), r(lat)), (r(lon), r(lat))]]


def sec(cusec, lon, lat):
    return {"cusec": cusec, "cudis": cusec[:7], "cumun": cusec[:5], "nmun": "Prueba", "rings": square(lon, lat)}


def st(pop, income, foreign=0):
    s = {f: None for f in ine_sections.SECTION_FIELDS}
    s.update(pop=pop, income=income, adrh_pop=pop, age=40.0, under18_pct=15.0, over65_pct=20.0, household_size=2.5,
             single_households_pct=25.0, poverty60_pct=10.0, foreign=foreign)
    return s


def doc():
    sections = [sec("9999901001", -3.70, 40.40), sec("9999901002", -3.69, 40.40), sec("9999902001", -3.70, 40.41)]
    stats = {"vintage": {"30824": "2024", "65032": "2026"},
             "sections": {"9999901001": st(1000, 10000, 100), "9999901002": st(3000, 30000, 300),
                          "9999902001": {**st(500, 20000, 50), "income": None}}}
    proj = MapProjection(-800.0, 4400.0, 10.0)
    return secciones.build_city("99999", "Prueba", sections, stats, proj, FW, {"w": 1000, "h": 900}, {"01": "Uno"})


def by_code(d):
    return {x["c"]: x for x in d["sections"]}


class Values(unittest.TestCase):
    def setUp(self):
        self.d = doc()

    def test_keys_in_order_and_one_value_each(self):
        self.assertEqual([k["key"] for k in self.d["keys"]], ["income", "age_mean", "elderly", "household", "foreign", "poverty", "density"])
        self.assertTrue(all(len(s["v"]) == 7 for s in self.d["sections"]))
        self.assertEqual(len(self.d["city"]), 7)

    def test_units_match_the_front_page(self):
        v = by_code(self.d)["9999901001"]["v"]
        self.assertEqual(v[0], 10000)  # income in euros
        self.assertEqual(v[2], 20.0)  # elderly in percent
        self.assertEqual(v[4], 10.0)  # foreign in percent (100 of 1000)
        self.assertEqual(v[5], 10.0)  # poverty in percent

    def test_city_value_is_population_weighted_and_skips_missing(self):
        self.assertEqual(self.d["city"][0], 25000)  # (1000*10000 + 3000*30000) / 4000; the section without income is left out
        self.assertAlmostEqual(self.d["meta"]["match"]["income"], 4000 / 4500, places=3)

    def test_city_value_comes_from_the_municipal_row_and_caps_are_counted(self):
        sections = [sec("9999901001", -3.70, 40.40), sec("9999901002", -3.69, 40.40)]
        stats = {"vintage": {"30824": "2024", "65032": "2026"},
                 "sections": {"9999901001": {**st(1000, 5828), "poverty60_pct": 58.8 / 100 * 100},
                              "9999901002": st(3000, 30000)}}
        proj = MapProjection(-800.0, 4400.0, 10.0)
        d = secciones.build_city("99999", "Prueba", sections, stats, proj, FW, {"w": 1000, "h": 900}, {}, {"income": 15925, "poverty": 22.9})
        self.assertEqual(d["city"][0], 15925)
        self.assertEqual(d["city"][5], 22.9)
        self.assertEqual(d["meta"]["city_from"], ["income", "poverty"])
        self.assertEqual(d["meta"]["caps"]["income"]["n_min"], 1)
        self.assertEqual(d["meta"]["caps"]["poverty"]["max"], 58.8)
        self.assertTrue(d["outline"].startswith("M"))

    def test_missing_value_is_null_not_zero(self):
        self.assertIsNone(by_code(self.d)["9999902001"]["v"][0])

    def test_density_uses_section_area(self):
        km2 = (0.01 * 111.195) ** 2 * 0.7627  # 0.01 degree square at 40.4 N
        self.assertAlmostEqual(by_code(self.d)["9999901001"]["v"][6], 1000 / km2, delta=0.03 * 1000 / km2)

    def test_districts_and_names(self):
        self.assertEqual(set(self.d["districts"]), {"01", "02"})
        self.assertEqual(self.d["districts"]["01"]["name"], "Uno")
        self.assertEqual(self.d["districts"]["02"]["name"], "Distrito 2")


class Geometry(unittest.TestCase):
    def test_neighbours_share_the_same_points(self):
        d = by_code(doc())
        pa = {p for r in secciones.parse_path(d["9999901001"]["p"]) for p in r}
        pb = {p for r in secciones.parse_path(d["9999901002"]["p"]) for p in r}
        self.assertGreaterEqual(len(pa & pb), 2)  # the shared edge is simplified once and drawn with the same points on both sides

    def test_district_outline_drops_inner_edges(self):
        d = doc()
        self.assertEqual(len(secciones.parse_path(d["districts"]["01"]["path"])), 1)
        self.assertAlmostEqual(secciones.path_area(d["districts"]["01"]["path"]),
                               sum(secciones.path_area(s["p"]) for s in d["sections"] if s["d"].endswith("01")), delta=1e-3)

    def test_path_format(self):
        self.assertEqual(secciones.path_of([[(0, 0), (1.234, 0), (1.234, 5)]]), "M0 0L1.23 0L1.23 5Z")
        self.assertEqual(secciones.path_of([[(0, 0), (0.001, 0)]]), "")
        self.assertEqual(secciones.parse_path("M0 0L1 0L1 1Z"), [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]])


class Check(unittest.TestCase):
    def test_check_passes_on_a_good_doc_and_flags_a_bad_one(self):
        d = doc()
        lines = secciones.check_doc(d)
        self.assertFalse([m for lv, m in lines if lv == "FAIL"], lines)
        d["sections"][0]["v"] = d["sections"][0]["v"][:3]
        self.assertTrue([m for lv, m in secciones.check_doc(d) if lv == "FAIL"])

    def test_low_match_is_a_note_not_a_failure(self):
        d = doc()
        d["meta"]["match"]["income"] = 0.5
        lines = secciones.check_doc(d)
        self.assertIn("NOTE", [lv for lv, m in lines if "income" in m])
        self.assertFalse([m for lv, m in lines if lv == "FAIL"])

    def test_no_directory_no_lines(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(secciones.check(t), [])

    def test_every_city_has_names(self):
        self.assertEqual(secciones.CITIES, ["41091", "28079", "08019", "46250"])
        for code in ("28079", "46250"):
            self.assertIn(code, secciones.EXTRA_DISTRICTS)
        self.assertEqual(secciones.EXTRA_DISTRICTS["28079"]["01"], "Centro")
        self.assertTrue(set(secciones.EPS_BY_CITY) <= set(secciones.CITIES))

    def test_reuses_city_terms(self):
        ids = [i for i, _, _ in city.lens_specs({"30824": "2024", "65032": "2026"})]
        for lens in (k[1] for k in secciones.KEY_SPECS):
            self.assertIn(lens, ids)


if __name__ == "__main__":
    unittest.main()

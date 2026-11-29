"""Nuclear plants: the committed yaml is valid, the Wikidata cross-check, the build on a fake map and the check lines."""

import copy
import unittest

from pipeline.build import nucleares as build
from pipeline.sources import nucleares as src

# A recorded Wikidata answer (VALUES of the site items): one site agrees, one has coordinates 100 km away, El Cabril answers a province code.
BINDINGS = [
    {"s": {"value": "http://www.wikidata.org/entity/Q1431041"}, "coord": {"value": "Point(-5.69694444 39.80805556)"}, "ine": {"value": "10019"}},
    {"s": {"value": "http://www.wikidata.org/entity/Q1640098"}, "coord": {"value": "Point(1.7 41.2)"}, "ine": {"value": "43019"}},
    {"s": {"value": "http://www.wikidata.org/entity/Q1323907"}, "coord": {"value": "Point(-5.41861111 38.08194444)"}, "ine": {"value": "14"}},
]


def doc():
    return src.load_doc()


def place(lon, lat):
    return {"x": round(lon * 10, 1), "y": round(-lat * 10, 1)}


class YamlTest(unittest.TestCase):
    def test_committed_file_is_valid_and_complete(self):
        d = doc()
        sites = {s["id"]: s for s in d["sitios"]}
        self.assertEqual(sorted(sites), ["almaraz", "asco", "cofrentes", "el-cabril", "garona", "jose-cabrera", "trillo", "vandellos"])
        self.assertEqual(sites["el-cabril"]["tipo"], "almacen")
        self.assertEqual(sites["el-cabril"]["reactores"], [])
        live = [r["nombre"] for s in d["sitios"] for r in s["reactores"] if r["cese_base"] != "real"]
        self.assertEqual(len(live), 7)
        # the 7th PGRR calendar (mes/año), as typed from its table
        pgrr = {r["nombre"]: r["pgrr"] for s in d["sitios"] for r in s["reactores"] if r["pgrr"]}
        self.assertEqual(pgrr, {"Almaraz I": "2027-11", "Almaraz II": "2028-10", "Ascó I": "2030-10", "Cofrentes": "2030-11",
                                "Ascó II": "2032-09", "Vandellós II": "2035-02", "Trillo": "2035-05"})

    def test_almaraz_follows_the_newer_authorisation(self):
        r = {x["nombre"]: x for x in next(s for s in doc()["sitios"] if s["id"] == "almaraz")["reactores"]}
        self.assertEqual((r["Almaraz I"]["cese_previsto"], r["Almaraz I"]["cese_base"]), (2030, "autorizacion"))
        self.assertEqual(r["Almaraz II"]["f_cese"], "orden_almaraz")

    def test_unverified_closure_can_be_null_with_a_reason(self):
        d = copy.deepcopy(doc())
        d["sitios"][0]["reactores"][0].update(cese_previsto=None, cese_nota="Sin fecha oficial verificada.")
        src.validate(d)

    def test_validation_rejects_bad_input(self):
        for mutate in (
            lambda d: d["sitios"][0].update(estado="cerrada"),
            lambda d: d["sitios"][0].update(ine="1019"),
            lambda d: d["sitios"][0]["reactores"][0].update(f_mw="nadie"),
            lambda d: d["sitios"][0]["reactores"][0].update(cese_previsto=None, cese_nota=""),
            lambda d: d["sitios"][0]["reactores"][0].update(cese_previsto="2030"),
            lambda d: d["sitios"][0]["reactores"][0].update(mw=0),
            lambda d: d["sitios"][0]["reactores"][0].update(extra=1),
            lambda d: d["sitios"][-1].update(reactores=[d["sitios"][0]["reactores"][0]]),
            lambda d: d["sitios"].append(copy.deepcopy(d["sitios"][0])),
        ):
            d = copy.deepcopy(doc())
            mutate(d)
            with self.assertRaises(ValueError):
                src.validate(d)


class CrosscheckTest(unittest.TestCase):
    def test_reports_far_coordinates_and_ignores_province_codes(self):
        diffs = src.crosscheck(doc()["sitios"], src.parse_wikidata(BINDINGS))
        text = " | ".join(diffs)
        self.assertIn("asco: coordinates", text)
        self.assertNotIn("almaraz", text)
        self.assertNotIn("el-cabril", text)  # "14" is a province, not a municipality
        self.assertIn("trillo: no Wikidata answer", text)


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.d = doc()
        self.items = build.build_items(self.d, place, lambda c: "Muni " + c)

    def test_items(self):
        by = {i["id"]: i for i in self.items}
        self.assertEqual(by["almaraz"]["mw_live"], 2017)
        self.assertIsNone(by["garona"]["mw_live"])
        self.assertEqual(by["vandellos"]["mw_live"], 1047)  # Vandellós I is closed: only unit II counts
        self.assertEqual(by["asco"]["reactors"][1]["previsto"], 2032)
        self.assertEqual(by["garona"]["reactors"][0]["cese"], 2012)

    def test_unplaced_site_is_an_error(self):
        with self.assertRaises(ValueError):
            build.build_items(self.d, lambda lon, lat: None, str)

    def test_near_uses_great_circle_and_skips_the_store(self):
        i_alm = next(k for k, i in enumerate(self.items) if i["id"] == "almaraz")
        places = {"10019": (-5.70, 39.81), "10026": (-5.60, 39.80), "28079": (-3.70, 40.42), "14036": (-5.4186, 38.0819)}
        near = build.nearest_sites(places, self.items, 30)
        self.assertEqual(near["10019"], [0.0, i_alm])
        self.assertLess(near["10026"][0], 10)
        self.assertNotIn("28079", near)
        self.assertNotIn("14036", near)  # El Cabril is a store, no plant within 30 km of it

    def test_near_prefers_the_operating_plant_in_range(self):
        by = {i["id"]: k for k, i in enumerate(self.items)}
        near = build.nearest_sites({"19999": (-2.75, 40.50), "19998": (-2.88, 40.40)}, self.items, 30)
        self.assertEqual(near["19999"][1], by["trillo"])  # closer to the closed Zorita, but Trillo is operating and in range
        self.assertEqual(near["19998"][1], by["jose-cabrera"])  # out of Trillo's 30 km: the closed plant is named

    def test_doc_and_check_pass(self):
        out = build.build_doc(self.d, place, lambda c: "Muni " + c, {"10026": (-5.6, 39.8)})
        self.assertEqual(out["meta"]["rings"]["ring1_km"], 10)
        lines = build.check_doc(out, 14_000)
        self.assertTrue(all(level == "PASS" for level, _ in lines), lines)

    def test_check_fails_on_missing_closure_and_unknown_source(self):
        out = build.build_doc(self.d, place, lambda c: "Muni " + c, {"10026": (-5.6, 39.8)})
        out["items"][0]["reactors"][0]["previsto"] = None
        out["items"][0]["reactors"][0]["nota"] = ""
        out["sources"].pop("wna")
        fails = [m for level, m in build.check_doc(out, 14_000) if level == "FAIL"]
        self.assertEqual(len(fails), 2, fails)


if __name__ == "__main__":
    unittest.main()

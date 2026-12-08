"""Satellite map point layers (web/data/satelite/<layer>.json): counts equal capas.json, lon/lat inside Spain, names, attribution,
no duplicates, no em dash, the approximate-position rule for power plants, and the same rules run on hostile fixtures."""
import json
import unittest
from pathlib import Path

from pipeline.build import satelite_puntos as SP

WEB = Path(__file__).resolve().parent.parent / "web" / "data"
CAPAS = json.loads((WEB / "capas.json").read_text(encoding="utf-8"))["layers"]


def load(layer: str) -> dict:
    return json.loads((WEB / "satelite" / f"{layer}.json").read_text(encoding="utf-8"))


class LayerFilesTest(unittest.TestCase):
    def test_every_layer_passes_the_check_rules(self):
        for layer in SP.LAYERS:
            with self.subTest(layer=layer):
                res = SP.check_layer(layer, load(layer), CAPAS[layer]["count"])
                self.assertEqual([m for lv, m in res if lv != "PASS"], [])

    def test_counts_equal_capas_json(self):
        for layer in SP.LAYERS:
            with self.subTest(layer=layer):
                d = load(layer)
                self.assertEqual(len(d["items"]), CAPAS[layer]["count"])
                self.assertEqual(d["meta"]["count"], len(d["items"]))

    def test_lon_lat_inside_spain_and_5_decimals(self):
        for layer in SP.LAYERS:
            for i in load(layer)["items"]:
                self.assertTrue(SP.BBOX[0] <= i["lon"] <= SP.BBOX[2] and SP.BBOX[1] <= i["lat"] <= SP.BBOX[3], (layer, i["name"]))
                self.assertEqual(i["lon"], round(i["lon"], 5))
                self.assertEqual(i["lat"], round(i["lat"], 5))

    def test_names_attribution_no_duplicates_no_em_dash(self):
        for layer in SP.LAYERS:
            with self.subTest(layer=layer):
                path = WEB / "satelite" / f"{layer}.json"
                d = load(layer)
                self.assertNotIn("\u2014", "".join(SP._strings(d)))
                self.assertTrue(all(i["name"].strip() for i in d["items"]))
                self.assertTrue(d["meta"]["attribution"].strip())
                ids = [(i["name"], i["lon"], i["lat"]) for i in d["items"]]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertLess(path.stat().st_size, 200_000)

    def test_nuclear_attribution_is_the_one_of_nucleares_json(self):
        nuc = json.loads((WEB / "nucleares.json").read_text(encoding="utf-8"))
        self.assertEqual(load("nuclear")["meta"]["attribution"], nuc["meta"]["attribution"])

    def test_energy_approximate_positions(self):
        items = load("energy")["items"]
        ap = [i for i in items if i.get("ap")]
        self.assertTrue(ap)
        self.assertLess(len(ap), 40)
        self.assertTrue(all(i["ap"] == 1 for i in ap))
        names = {i["name"] for i in ap}
        self.assertLessEqual({"Seira Ii 3", "Sniace"}, names)

    def test_energy_names_are_unique(self):
        names = [i["name"] for i in load("energy")["items"]]
        self.assertEqual(len(names), len(set(names)))


class CifrasTest(unittest.TestCase):
    """satelite/cifras.json: the three figures of the municipality card."""
    simple = json.loads((WEB / "simple.json").read_text(encoding="utf-8"))
    cif = json.loads((WEB / "satelite" / "cifras.json").read_text(encoding="utf-8"))

    def test_passes_the_check_rules(self):
        res = SP.check_cifras(self.cif, len(self.simple["munis"]["rows"]))
        self.assertEqual([m for lv, m in res if lv != "PASS"], [])

    def test_one_row_per_municipality(self):
        self.assertEqual(len(self.cif["m"]), 8132)
        self.assertEqual(set(self.cif["m"]), {r[0] for r in self.simple["munis"]["rows"]})

    def test_years_come_from_simple_json(self):
        meta, years = self.cif["meta"], self.simple["meta"]["years"]
        self.assertEqual(meta["pop_year"], years["population"])
        self.assertEqual(meta["income_year"], years["income"])
        self.assertEqual(meta["density_year"], next(i["year"] for i in self.simple["indicators"] if i["key"] == "density"))
        self.assertTrue(all(meta["sources"][k] for k in ("population", "density", "income")))

    def test_values_match_simple_json_and_nulls_are_kept(self):
        cols = self.simple["munis"]["cols"]
        ip, idn, ii = cols.index("population"), cols.index("density"), cols.index("income")
        for r in self.simple["munis"]["rows"]:
            self.assertEqual(self.cif["m"][r[0]], [r[ip], r[idn], r[ii]], r[0])
        self.assertTrue(any(v[2] is None for v in self.cif["m"].values()))  # some municipalities have no income: null, never 0
        self.assertEqual(self.cif["m"]["41091"][0], next(r[ip] for r in self.simple["munis"]["rows"] if r[0] == "41091"))

    def test_size_and_produces(self):
        self.assertLess((WEB / "satelite" / "cifras.json").stat().st_size, 250_000)
        self.assertIn("satelite/cifras.json", SP.PRODUCES)

    def test_check_rules_fail_on_hostile_data(self):
        ok = {"meta": self.cif["meta"], "m": {"01001": [10, 2, None]}}
        self.assertEqual([m for lv, m in SP.check_cifras(ok, 1) if lv == "FAIL"], [])
        self.assertTrue([1 for lv, _ in SP.check_cifras(ok, 2) if lv == "FAIL"])  # a municipality missing
        self.assertTrue([1 for lv, _ in SP.check_cifras(dict(ok, m={"1": [1, 1, 1]}), None) if lv == "FAIL"])
        self.assertTrue([1 for lv, _ in SP.check_cifras(dict(ok, m={"01001": [1, "x", 1]}), None) if lv == "FAIL"])
        self.assertTrue([1 for lv, _ in SP.check_cifras(dict(ok, m={"01001": [1, -1, 1]}), None) if lv == "FAIL"])
        self.assertTrue([1 for lv, _ in SP.check_cifras({"meta": {}, "m": ok["m"]}, None) if lv == "FAIL"])


class RulesOnHostileDataTest(unittest.TestCase):
    def doc(self, items, layer="ports", attribution="Puertos: Natural Earth (dominio publico)."):
        return {"meta": {"layer": layer, "count": len(items), "attribution": attribution}, "items": items}

    def fails(self, d, expected=None):
        return [m for lv, m in SP.check_layer("ports", d, expected) if lv == "FAIL"]

    def test_clean_doc_passes(self):
        self.assertEqual(self.fails(self.doc([{"name": "Vigo", "lon": -8.7, "lat": 42.2, "scalerank": 3}]), 1), [])

    def test_each_rule_fails(self):
        ok = {"name": "Vigo", "lon": -8.7, "lat": 42.2, "scalerank": 3}
        self.assertTrue(self.fails(self.doc([ok]), 2))  # count differs from capas.json
        self.assertTrue(self.fails(self.doc([dict(ok, lon=2.5, lat=48.8)])))  # Paris
        self.assertTrue(self.fails(self.doc([dict(ok, lon="x")])))
        self.assertTrue(self.fails(self.doc([dict(ok, name=" ")])))
        self.assertTrue(self.fails(self.doc([ok, dict(ok)])))  # duplicate
        self.assertTrue(self.fails(self.doc([dict(ok, name="a \u2014 b")])))
        self.assertTrue(self.fails(self.doc([ok], attribution="")))
        self.assertEqual(self.fails(self.doc([dict(ok, lon=-17.9, lat=28.5)])), [])  # Canarias is inside

    def test_approximate_rule(self):
        items = [{"name": "Alpha Grupo 1", "lon": 1.5123, "lat": 40.123}, {"name": "Beta", "lon": 1.5123, "lat": 40.123},
                 {"name": "Gamma 1", "lon": 2.1234, "lat": 41.1234}, {"name": "Gamma 2", "lon": 2.1234, "lat": 41.1234},
                 {"name": "Sniace", "lon": 3.1234, "lat": 42.1234}, {"name": "Delta", "lon": 3.1234, "lat": 43.1234}]
        SP.flag_approximate(items)
        self.assertEqual([bool(i.get("ap")) for i in items], [True, True, False, False, True, False])


if __name__ == "__main__":
    unittest.main()

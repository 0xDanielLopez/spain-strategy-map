"""simple.json builder: names, weighted means, quantiles, simplification, null rule and findings, on synthetic data."""

import unittest

from pipeline.build import simple, simple_series


def row(code, pop, **v):
    vals = {k: None for k in simple.KEYS}
    vals.update(v)
    return [code, "x", code[:2], "01", pop] + [vals[k] for k in simple.KEYS]


class Names(unittest.TestCase):
    def test_article_goes_first(self):
        self.assertEqual(simple.fix_name("Palmas de Gran Canaria, Las"), "Las Palmas de Gran Canaria")
        self.assertEqual(simple.fix_name("Hospitalet de Llobregat, L'"), "L'Hospitalet de Llobregat")
        self.assertEqual(simple.fix_name("Coruña, A"), "A Coruña")
        self.assertEqual(simple.fix_name("Sevilla"), "Sevilla")

    def test_each_side_of_a_bilingual_name(self):
        self.assertEqual(simple.fix_name("Rioja, La/Rioja, Errioxa"), "La Rioja/Rioja, Errioxa")
        self.assertEqual(simple.fix_name("Pobla, La / Poble, El"), "La Pobla / El Poble")
        self.assertEqual(simple.fix_name("Alicante/Alacant"), "Alicante/Alacant")


class Numbers(unittest.TestCase):
    def test_weighted_mean_skips_missing_and_zero_population(self):
        rows = [row("01001", 100, income=10), row("01002", 300, income=20), row("01003", 50, income=None),
                row("01004", None, income=999)]
        self.assertAlmostEqual(simple.weighted_mean(rows, "income"), 17.5)
        self.assertIsNone(simple.weighted_mean([row("01003", 50)], "income"))

    def test_single_households_weighted_by_households_not_people(self):
        # 100 people at 4 per home = 25 homes with 10 % single; 100 people at 1.0 per home = 100 homes with 50 % single
        rows = [row("01001", 100, single_households=10.0), row("01002", 100, single_households=50.0), row("01003", 100)]
        hh = {"01001": 25.0, "01002": 100.0, "01003": 40.0}
        self.assertAlmostEqual(simple.aggregate(rows, "single_households", {}, None, hh), (25 * 10 + 100 * 50) / 125)  # 42, not the mean 30
        self.assertIsNone(simple.aggregate([rows[2]], "single_households", {}, None, hh))  # no value: sin dato, not 0

    def test_atlas_extras_scale_and_skip_missing(self):
        ine = {"municipalities": {"01001": {"single_hh": 0.263, "pct18": 0.1449, "above200": None, "below40": 0.045},
                                  "01002": {"single_hh": None, "pct18": None}}}
        single, u18, rich, severe = simple.atlas_extras(ine)
        self.assertEqual((single, u18, rich, severe), ({"01001": 26.3}, {"01001": 14.5}, {}, {"01001": 4.5}))

    def test_households_need_population_and_size(self):
        ine = {"municipalities": {"01001": {"hh_size": 2.5}, "01002": {"hh_size": None}, "01003": {"hh_size": 2.0}}}
        self.assertEqual(simple.households_by_code(ine, {"01001": 100, "01002": 50, "01003": None}), {"01001": 40.0})

    def test_poverty_more_is_weighted_and_keeps_gaps(self):
        rows = [row("01001", 100), row("01002", 300), row("02001", 50)]
        out = simple.poverty_more(rows, {"01001": 10.0, "01002": 20.0}, {"01001": 2.0})
        self.assertEqual(out["rich"], [10.0, 20.0, None])
        self.assertEqual(out["severe"], [2.0, None, None])
        self.assertEqual(out["provinces"]["01"], [17.5, 2.0])
        self.assertEqual(out["provinces"]["02"], [None, None])
        self.assertEqual(out["nation"], [17.5, 2.0])

    def test_density_uses_area(self):
        rows = [row("01001", 100), row("01002", 300)]
        self.assertEqual(simple.aggregate(rows, "density", {"01001": 1, "01002": 3}), 100)

    def test_quantiles(self):
        xs = [1, 2, 3, 4, 5]
        self.assertEqual(simple.quantile(xs, 0.5), 3)
        self.assertEqual(simple.quantile(xs, 0.25), 2)
        self.assertAlmostEqual(simple.quantile(xs, 0.1), 1.4)

    def test_null_is_not_zero(self):
        self.assertIsNone(simple.to_value("income", None))
        self.assertIsNone(simple.round_value("growth", None))
        self.assertEqual(simple.to_value("income", 0.0), 0)
        self.assertEqual(simple.to_value("elderly", 0.209), 20.9)
        self.assertEqual(simple.to_value("age_mean", 43.9), 43.9)


class GrowthAndNewIndicators(unittest.TestCase):
    def test_growth_is_a_ratio_of_sums_not_a_mean_of_rates(self):
        # 100 -> 110 (+10 %) and 1000 -> 1000 (0 %): ratio of sums is +9.09 %, not 5 %; no 2021 or no 2026 = left out
        g = simple.growth_pct([(110, 100), (1000, 1000), (50, None), (None, 40), (0, 30)])
        self.assertAlmostEqual(g, (1110 / 1100 - 1) * 100)
        self.assertIsNone(simple.growth_pct([(5, None)]))

    def test_new_indicators_keep_nulls_and_scale(self):
        self.assertEqual(simple.KEYS[9:], ["non_primary", "tourist", "born_abroad", "immigration", "crime_rate", "unemployment", "turnout_2023", "rent_change", "single_households", "under18", "interior_balance", "census_unemployment", "gini", "pensions_income", "companies", "mayor_pay"])
        self.assertEqual(simple.to_value("tourist", 0.0123), 1.23)
        self.assertEqual(simple.to_value("crime_rate", 45.6), 45.6)
        self.assertIsNone(simple.to_value("crime_rate", None))
        rows = [row("01001", 100, crime_rate=40), row("01002", 300, crime_rate=None), row("01003", 100, crime_rate=60)]
        self.assertAlmostEqual(simple.weighted_mean(rows, "crime_rate"), 50)  # the null municipality is not a zero
        self.assertIsNone(simple.round_value("crime_rate", simple.weighted_mean([rows[1]], "crime_rate")))


class Shapes(unittest.TestCase):
    def test_simplify_keeps_triangle_and_drops_collinear(self):
        tri = [(0, 0), (50, 0), (0, 50)]
        self.assertEqual(simple.simplify(tri + [tri[0]], 0.6)[:-1], tri)
        line = [(0, 0), (10, 0.1), (20, 0), (30, 0.1), (40, 0)]
        self.assertEqual(simple.simplify(line, 0.6), [(0, 0), (40, 0)])

    def test_path_drops_degenerate_ring_and_small_parts(self):
        big = [(0, 0), (40, 0), (40, 40), (0, 40)]
        dot = [(100, 100), (100.2, 100), (100.1, 100.2)]
        d = simple.path_data([dot, big])
        self.assertEqual(d.count("M"), 1)
        self.assertTrue(d.startswith("M0 0"))
        self.assertEqual(simple.path_data([dot]).count("M"), 1)  # the main ring stays as a tiny triangle


class Findings(unittest.TestCase):
    def test_sentences(self):
        provs = [{"name": "Norte", "values": {"income": 20000}}, {"name": "Sur", "values": {"income": 10000}},
                 {"name": "Sin dato", "values": {"income": None}}]
        munis = [("20", 43.0, 18000)] * 3 + [("20", 43.2, 9000)] * 2 + [("41", 37.0, 9000)] * 3 + [("41", 37.1, 16000)] \
            + [("35", 28.0, 20000)]
        out = simple.income_findings(provs, 15000, munis, 40.4)
        self.assertEqual(out[0], "Al norte de la latitud de Madrid, el 60,0 % de los municipios tiene una renta por persona "
                                 "mayor que la media de España (15.000 €). Al sur, el 40,0 %.")  # north 3/5; south 2/5 (Canarias count as south)
        self.assertEqual(out[1], "Norte tiene la renta más alta: 20.000 €.")
        self.assertEqual(out[2], "Sur, la más baja: 10.000 €. Norte la multiplica por 2,0.")




class Points(unittest.TestCase):
    def test_world_to_box(self):
        tf = {"s": 0.5, "dx": -10.0, "dy": 4.0}
        self.assertEqual(simple.world_to_box(100, 20, tf), (40.0, 14.0))

    def test_airport_names_are_shortened(self):
        self.assertEqual(simple.short_airport_name("Aeropuerto Adolfo Suárez Madrid-Barajas"), "Adolfo Suárez Madrid-Barajas")
        self.assertEqual(simple.short_airport_name("Aeropuerto de Málaga-Costa del Sol"), "Málaga-Costa del Sol")
        self.assertEqual(simple.short_airport_name("Aeropuerto de La Palma"), "La Palma")
        self.assertEqual(simple.short_airport_name("Reus"), "Reus")


class SimpleSeries(unittest.TestCase):
    def test_weighted_mean_skips_gaps(self):
        items = [(40.0, 100, 1.0), (50.0, 300, 3.0), (None, 500, 5.0), (60.0, 0, 1.0)]
        self.assertAlmostEqual(simple_series.aggregate(items, False), 47.5)
        self.assertIsNone(simple_series.aggregate([(None, 5, 1.0)], False))

    def test_density_is_population_over_area(self):
        self.assertEqual(simple_series.aggregate([(None, 100, 1.0), (None, 300, 3.0)], True), 100)
        self.assertIsNone(simple_series.aggregate([], True))

    def test_density_keeps_area_of_municipalities_without_a_value(self):
        # 100 people on 1 km2 plus a municipality with no population on 3 km2: 25, not 100
        self.assertEqual(simple_series.aggregate([(None, 100, 1.0), (None, None, 3.0)], True), 25)

    def test_chain_is_continuous_over_a_coverage_change(self):
        # last year keeps its full value; the earlier ones move by the panel change only (full means jump, panel +0.2/year)
        out = simple_series.chain([40.0, 41.0, 41.2], [(40.0, 40.2), (41.0, 41.2)])
        self.assertAlmostEqual(out[2], 41.2)
        self.assertAlmostEqual(out[1], 41.0)
        self.assertAlmostEqual(out[0], 40.8)
        self.assertEqual(simple_series.chain([1.0, 2.0], [None]), [None, 2.0])

    def test_rounding(self):
        self.assertEqual(simple_series._round(5400.6, 0), 5401)
        self.assertEqual(simple_series._round(2.456, 2), 2.46)
        self.assertIsNone(simple_series._round(None, 1))


if __name__ == "__main__":
    unittest.main()

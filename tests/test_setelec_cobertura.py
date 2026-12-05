"""SETELECO broadband coverage: parsing of the workbook rows, the clamp, the national check and the simple_more.json block."""

import unittest

from pipeline.build import simple
from pipeline.sources import setelec_cobertura as S

HEAD_MUN = {"C": "CMUN", "D": "Municipio", "E": "Habitantes", "F": "Hogares", "N": "FTTH  (junio 2025)",
            "X": "Cob. 100Mbps condiciones máxima demanda (junio 2025)", "AH": "5G (junio 2025)"}
HEAD_PROV = {"B": "Provincia", "D": "Hogares", "L": "FTTH  (junio 2025)",
             "V": "Cob. 100Mbps condiciones máxima demanda (junio 2025)", "AF": "5G (junio 2025)"}
HEAD_NAT = {"C": "Hogares calculados", "K": "FTTH  (junio 2025)",
            "U": "Cob. 100Mbps condiciones máxima demanda\r\n(junio 2025)", "AE": "5G (junio 2025)"}


def mun(code, hh, fiber, m100, g5, prov="Araba/Álava", pop=None):
    return {"B": prov, "C": code, "D": "x", "E": str(pop or int(hh) * 3), "F": str(hh), "N": str(fiber), "X": str(m100), "AH": str(g5)}


MUNS = [HEAD_MUN, mun("01001", "1000", "0.5", "0.75", "1.0000000196"), mun("01002", "3000", "0.9", "0.95", "0.5"),
        {"B": "Araba/Álava", "C": "01003", "D": "sin cifra", "F": "10", "N": "0.1"}, {"A": "pie de hoja"}]


class Parse(unittest.TestCase):
    def test_percent_is_clamped_and_a_blank_is_none_never_zero(self):
        self.assertEqual(S.pct("1.0000000196"), 100.0)  # rounding noise above 1
        self.assertEqual(S.pct("0.98196078"), 98.2)
        self.assertEqual(S.pct("0"), 0.0)  # a real zero stays a zero
        self.assertIsNone(S.pct(None))
        self.assertIsNone(S.pct(""))
        self.assertIsNone(S.pct("-0.2"))

    def test_municipal_rows(self):
        m, prov = S.parse_municipalities(MUNS)
        self.assertEqual(m["01001"], {"population": 3000, "households": 1000, "fiber": 50.0, "mbps100": 75.0, "g5": 100.0})
        self.assertEqual(m["01003"]["fiber"], 10.0)
        self.assertIsNone(m["01003"]["population"])  # a missing cell is None, never 0
        self.assertIsNone(m["01003"]["mbps100"])  # missing cell: sin dato
        self.assertIsNone(m["01003"]["g5"])
        self.assertEqual(sorted(m), ["01001", "01002", "01003"])  # the footer row has no code
        self.assertEqual(prov, {"Araba/Álava": "01"})

    def test_header_is_validated(self):
        bad = dict(HEAD_MUN, N="HFC (junio 2025)")
        with self.assertRaises(ValueError):
            S.parse_municipalities([bad])
        with self.assertRaises(ValueError):
            S.parse_nation([dict(HEAD_NAT, K="FTTH (junio 2024)")])

    def test_province_names_come_from_the_municipal_sheet(self):
        row = {"B": "Araba/Álava", "D": "4000", "L": "0.8", "V": "0.9", "AF": "0.6"}
        self.assertEqual(S.parse_provinces([HEAD_PROV, row], {"Araba/Álava": "01"}),
                         {"01": {"households": 4000, "fiber": 80.0, "mbps100": 90.0, "g5": 60.0}})
        with self.assertRaises(ValueError):
            S.parse_provinces([HEAD_PROV, dict(row, B="Otra")], {"Araba/Álava": "01"})

    def test_nation_row(self):
        n = S.parse_nation([HEAD_NAT, {"A": "España", "C": "18509280", "K": "0.959", "U": "0.979", "AE": "0.993"}])
        self.assertEqual(n, {"households": 18509280, "fiber": 95.9, "mbps100": 97.9, "g5": 99.3})

    def test_weighted_mean_uses_households_not_a_mean_of_rates(self):
        m, _ = S.parse_municipalities(MUNS)
        self.assertEqual(S.weighted(m, "fiber", {"01001", "01002"}), 80.0)  # (50*1000 + 90*3000) / 4000, a mean of rates is 70
        self.assertEqual(S.weighted(m, "mbps100"), 90.0)  # 01003 has no value: left out, not a 0

    def test_5g_is_weighted_by_population_not_households(self):
        self.assertEqual(S.DENOMINATOR, {"fiber": "households", "mbps100": "households", "g5": "population"})
        m = {"a": {"population": 100, "households": 10, "fiber": 100.0, "g5": 100.0},
             "b": {"population": 100, "households": 90, "fiber": 0.0, "g5": 0.0}}
        self.assertEqual(S.weighted(m, "fiber"), 10.0)  # households 10 : 90
        self.assertEqual(S.weighted(m, "g5"), 50.0)  # people 100 : 100


def row_(code):
    return [code, "x", code[:2], "01", 100] + [None] * len(simple.KEYS)


COV = {"year": 2025, "month": "junio", "denominator": S.DENOMINATOR, "nation": {"fiber": 95.9, "mbps100": 97.9, "g5": 99.27},
       "municipalities": {"01001": {"households": 1000, "fiber": 50.0, "mbps100": 75.0, "g5": 100.0},
                          "01003": {"households": 10, "fiber": 10.0, "mbps100": None, "g5": None}}}


class Block(unittest.TestCase):
    def test_one_value_per_row_in_row_order_and_a_missing_one_is_null(self):
        b = simple.broadband_more([row_("01001"), row_("01002"), row_("01003")], COV)
        self.assertEqual(b["keys"], ["fiber", "mbps100", "g5"])
        self.assertEqual(b["rate"]["fiber"], [50.0, None, 10.0])  # 01002 is not in the file: null, never 0
        self.assertEqual(b["rate"]["mbps100"], [75.0, None, None])
        self.assertEqual(b["nation"], {"fiber": 95.9, "mbps100": 97.9, "g5": 99.3})
        self.assertEqual((b["year"], b["month"]), (2025, "junio"))
        self.assertEqual(b["denominator"]["g5"], "population")  # the 5G line is a % of people, the other two of households

    def test_the_credit_names_the_origin_and_the_month(self):
        c = simple.broadband_credit(COV)
        self.assertIn("Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública", c)
        self.assertIn("junio de 2025", c)

    def test_the_source_is_registered_and_required(self):
        from pipeline.sources import BY_ID
        self.assertIn("setelec_cobertura", BY_ID)
        self.assertIn("setelec_cobertura", simple.REQUIRES)

    def test_the_card_draws_the_block_under_the_density(self):
        from pathlib import Path
        web = Path(__file__).resolve().parent.parent / "web"
        js = (web / "simple" / "simple.js").read_text(encoding="utf-8")
        self.assertIn("density: broadbandMore", js)
        self.assertIn("MORE.broadband_more", js)
        self.assertIn("% de la población", js)  # 5G is a % of people, not households
        self.assertNotIn("\u2014", js)


if __name__ == "__main__":
    unittest.main()

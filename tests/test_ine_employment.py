"""INE census activity (tables 67078 and 67080): parsing of the CSV rows and the census unemployment of the simple.json builder."""

import csv
import pathlib
import tempfile
import unittest

from pipeline.build import simple
from pipeline.sources import ine_employment as E

BIG = [
    ["28079 Madrid", "Total", "16 y más años", "Total", "2024", "100"],
    ["28079 Madrid", "Total", "16 y más años", "Ocupado/a", "2024", "50"],
    ["28079 Madrid", "Total", "16 y más años", "Parado/a", "2024", "10"],
    ["28079 Madrid", "Total", "16 y más años", "Inactivo/a", "2024", "40"],
    ["28079 Madrid", "Total", "16 y más años", "Parado/a", "2023", "99"],  # other year
    ["28079 Madrid", "Hombres", "16 y más años", "Parado/a", "2024", "7"],  # other sex
    ["28079 Madrid", "Total", "De 20 a 24 años", "Parado/a", "2024", "3"],  # other age
    ["01001 Pueblo", "Total", "16 y más años", "Parado/a", "2024", "."],  # secret
    ["01001 Pueblo", "Total", "16 y más años", "Ocupado/a", "2024", "1.200"],
    ["01001 Pueblo", "Total", "16 y más años", "Raro", "2024", "5"],
]
SMALL = [
    ["01006 Armiñón", "Total", "Total", "2024", "212"],
    ["01006 Armiñón", "Total", "Ocupado/a", "2024", "123"],
    ["01006 Armiñón", "Total", "Parado/a", "2024", "11"],
    ["01006 Armiñón", "Total", "Inactivo/a", "2024", "78"],
    ["01006 Armiñón", "Mujeres", "Parado/a", "2024", "4"],
]


class Parse(unittest.TestCase):
    def test_big_table_keeps_sex_total_age_16_and_the_year(self):
        m = E.parse_activity(BIG, E.BIG_TABLE)
        self.assertEqual(m["28079"], {"total": 100, "employed": 50, "unemployed": 10, "inactive": 40})
        self.assertIsNone(m["01001"]["unemployed"])  # secret: None, never 0
        self.assertEqual(m["01001"]["employed"], 1200)

    def test_small_table_has_no_age_column(self):
        m = E.parse_activity(SMALL, E.SMALL_TABLE)
        self.assertEqual(m["01006"], {"total": 212, "employed": 123, "unemployed": 11, "inactive": 78})

    def test_mismatches(self):
        m = E.parse_activity(BIG + SMALL, E.BIG_TABLE) | E.parse_activity(SMALL, E.SMALL_TABLE)
        self.assertEqual(E.mismatches(m), [])
        m["28079"]["inactive"] = 41
        self.assertEqual(E.mismatches(m), ["28079"])

    def test_header_is_validated(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "t.csv"
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f, delimiter=";").writerow(E.HEADERS[E.BIG_TABLE][:-1] + ["Otro"])
            with self.assertRaises(ValueError):
                list(E.read_rows(p, E.BIG_TABLE))
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(E.HEADERS[E.SMALL_TABLE])
                w.writerow(SMALL[0])
            self.assertEqual(len(list(E.read_rows(p, E.SMALL_TABLE))), 1)


EMP = {"year": 2024, "municipalities": {
    "01001": {"total": 1000, "employed": 500, "unemployed": 100, "inactive": 400},
    "01002": {"total": 100, "employed": 40, "unemployed": 10, "inactive": 50},
    "01003": {"total": 100, "employed": 40, "unemployed": None, "inactive": 50},  # secret
    "01004": {"total": 100, "employed": 0, "unemployed": 0, "inactive": 100},  # nobody active
}}


class Rates(unittest.TestCase):
    def test_secret_leaves_the_municipality_out(self):
        t = simple.employment_terms(EMP)
        self.assertEqual(sorted(t), ["01001", "01002", "01004"])
        self.assertIsNone(simple.unemployment_rate(["01003"], t))  # null, not 0
        self.assertIsNone(simple.unemployment_rate(["01004"], t))  # no active people: no rate

    def test_province_is_sum_over_sum_not_a_mean_of_rates(self):
        t = simple.employment_terms(EMP)
        # 100 / 600 = 16.7 % and 10 / 50 = 20 %: sum over sum = 110 / 650 = 16.9 % (a mean of rates would be 18.3 %)
        self.assertEqual(simple.unemployment_rate(["01001", "01002"], t), 16.9)
        self.assertEqual(simple.unemployment_rate(["01002"], t), 20.0)

    def test_employment_rate_is_over_the_population_16_plus(self):
        t = simple.employment_terms(EMP)
        rows = [row_("01001"), row_("01003"), row_("01004")]
        m = simple.employment_more(rows, EMP, t)
        self.assertEqual(m["rate"], [50.0, None, 0.0])  # a real 0 employed of 100 people is 0 %; the secret is null
        self.assertEqual(m["nation"], 45.5)  # 500 / 1100: the secret one is out
        self.assertEqual(m["year"], 2024)

    def test_indicator_is_registered(self):
        self.assertIn("census_unemployment", simple.KEYS)
        self.assertIn("census_unemployment", simple.EXTERNAL)
        self.assertIn("census_unemployment", simple.ONE_DECIMAL)
        label = [i[1] for i in simple.INDICATORS if i[0] == "census_unemployment"][0]
        self.assertIn("no es el paro registrado", label)


def row_(code):
    return [code, "x", code[:2], "01", 100] + [None] * len(simple.KEYS)


if __name__ == "__main__":
    unittest.main()

"""INE migration balance (table 69767): parsing of the CSV rows and the per-1,000 rates of the simple.json builder."""

import csv
import pathlib
import tempfile
import unittest

from pipeline.build import simple
from pipeline.sources import ine_balance as B

HEADER = B.HEADER
ROWS = [
    ["Total Nacional", "", "", "Ambos sexos", "Saldo total", "2024", "626.268"],
    ["Total Nacional", "", "", "Ambos sexos", "Saldo interior", "2024", "0"],
    ["Total Nacional", "", "", "Hombres", "Saldo total", "2024", "330.179"],
    ["Total Nacional", "28 Madrid", "", "Ambos sexos", "Saldo total", "2024", "50.000"],
    ["Total Nacional", "28 Madrid", "28079 Madrid", "Ambos sexos", "Saldo total", "2024", "-1.500"],
    ["Total Nacional", "28 Madrid", "28079 Madrid", "Ambos sexos", "Saldo exterior", "2024", "2.000"],
    ["Total Nacional", "28 Madrid", "28079 Madrid", "Ambos sexos", "Saldo interior", "2024", "-3.500"],
    ["Total Nacional", "28 Madrid", "28079 Madrid", "Hombres", "Saldo interior", "2024", "7"],
    ["Total Nacional", "99 Otra", "99001 Pueblo", "Ambos sexos", "Saldo interior", "2024", "."],
    ["Total Nacional", "99 Otra", "99001 Pueblo", "Ambos sexos", "Saldo raro", "2024", "5"],
]


class Parse(unittest.TestCase):
    def test_both_sexes_municipal_and_national(self):
        munis, nat = B.parse_balance(ROWS)
        self.assertEqual(sorted(munis), ["28079", "99001"])
        self.assertEqual(munis["28079"], {"total": {"2024": -1500}, "foreign": {"2024": 2000}, "interior": {"2024": -3500}})
        self.assertIsNone(munis["99001"]["interior"]["2024"])  # secret: None, never 0
        self.assertEqual(nat["total"]["2024"], 626268)
        self.assertEqual(nat["interior"]["2024"], 0)

    def test_header_is_validated(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "t.csv"
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f, delimiter=";").writerow(HEADER[:-1] + ["Otro"])
            with self.assertRaises(ValueError):
                list(B.read_rows(p))
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(HEADER)
                w.writerow(ROWS[4])
            self.assertEqual(len(list(B.read_rows(p))), 1)


def per(vals):
    return {y: v for y, v in zip(("2022", "2023", "2024"), vals)}


BAL = {"municipalities": {
    "01001": {"total": per((10, 20, 30)), "foreign": per((20, 20, 20)), "interior": per((-10, 0, 10))},
    "01002": {"total": per((-5, -5, -5)), "foreign": per((0, 0, 0)), "interior": per((-5, -5, -5))},
    "01003": {"total": per((1, None, 1)), "foreign": per((1, 1, 1)), "interior": per((0, None, 0))},  # a secret year
    "01004": {"total": per((1, 1, 1)), "foreign": per((1, 1, 1)), "interior": per((0, 0, 0))},  # no population
}, "national": {"total": {"2022": 300, "2023": 300, "2024": 300}}}
MIG = {"municipalities": {
    "01001": {"total": per((1000, 1000, 1000))}, "01002": {"total": per((3000, 3000, 3000))},
    "01003": {"total": per((10, 10, 10))}, "01004": {"total": per((None, 5, 5))}},
    "national": {"total": {"2022": 10000, "2023": 10000, "2024": 10000}}}


class Rates(unittest.TestCase):
    def test_secret_year_or_missing_population_leaves_the_kind_out(self):
        t = simple.balance_terms(BAL, MIG)
        self.assertEqual(sorted(t), ["01001", "01002", "01003"])
        self.assertNotIn("interior", t["01003"])  # null, not 0
        self.assertIn("foreign", t["01003"])
        self.assertEqual(t["01001"]["interior"], (0, 3000))
        self.assertIsNone(simple.balance_rate(["01003", "01004"], t, "interior"))

    def test_province_is_sum_over_sum_not_a_mean_of_rates(self):
        t = simple.balance_terms(BAL, MIG)
        # 0 / 3000 and -15 / 9000: sum over sum = -15 / 12000 = -1.25 per 1,000 (a mean of the rates would be -2.5)
        self.assertEqual(simple.balance_rate(["01001", "01002"], t, "interior"), -1.2)
        self.assertEqual(simple.balance_rate(["01002"], t, "interior"), -1.7)
        self.assertEqual(simple.balance_rate(["01001"], t, "interior"), 0.0)

    def test_no_negative_zero(self):
        t = {"01001": {"interior": (-1, 100000)}}
        self.assertEqual(str(simple.balance_rate(["01001"], t, "interior")), "0.0")

    def test_nation_shows_only_the_total_balance(self):
        t = simple.balance_terms(BAL, MIG)
        rows = [row_("01001"), row_("01003")]
        m = simple.balance_more(rows, t, BAL, MIG)
        self.assertEqual(m["nation"], 30.0)  # 900 / 30000 x 1000
        self.assertEqual(m["interior"], [0.0, None])
        self.assertEqual(m["total"][0], 20.0)
        self.assertEqual(m["foreign"], [20.0, 100.0])  # 3 / 30 x 1000

    def test_indicator_is_registered(self):
        self.assertIn("interior_balance", simple.KEYS)
        self.assertIn("interior_balance", simple.EXTERNAL)
        self.assertIn("interior_balance", simple.ONE_DECIMAL)


def row_(code):
    return [code, "x", code[:2], "01", 100] + [None] * len(simple.KEYS)


if __name__ == "__main__":
    unittest.main()

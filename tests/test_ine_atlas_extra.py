"""INE Atlas tables 37677 (Gini, P80/P20) and 30825 (sources of income): parsing and the gini / pensions_income indicators."""

import csv
import pathlib
import tempfile
import unittest

from pipeline.build import simple
from pipeline.sources import ine_atlas_extra as A

GINI = [
    ["01001 Alegría", "", "", "Índice de Gini", "2024", "27,2"],
    ["01001 Alegría", "", "", "Distribución de la renta P80/P20", "2024", "2,3"],
    ["01001 Alegría", "", "", "Índice de Gini", "2023", "27,4"],  # other year
    ["01001 Alegría", "01", "", "Índice de Gini", "2024", "30,0"],  # district row
    ["01001 Alegría", "01", "01", "Índice de Gini", "2024", "31,0"],  # section row
    ["01002 Pueblo", "", "", "Índice de Gini", "2024", '""'],  # blank
    ["01002 Pueblo", "", "", "Distribución de la renta P80/P20", "2024", "."],
    ["01003 Raro", "", "", "Otro indicador", "2024", "5"],
    ["Total", "", "", "Índice de Gini", "2024", "33,0"],  # not a municipality
]
MIX = [
    ["01001 Alegría", "", "", "Fuente de ingreso: salario", "2024", "69,5"],
    ["01001 Alegría", "", "", "Fuente de ingreso: pensiones", "2024", "20,0"],
    ["01001 Alegría", "", "", "Fuente de ingreso: prestaciones por desempleo", "2024", "3,0"],
    ["01001 Alegría", "", "", "Fuente de ingreso: otras prestaciones", "2024", "2,1"],
    ["01001 Alegría", "", "", "Fuente de ingreso: otros ingresos", "2024", "5,4"],
    ["01002 Pueblo", "", "", "Fuente de ingreso: salario", "2024", "56,2"],
    ["01002 Pueblo", "", "", "Fuente de ingreso: pensiones", "2024", '""'],
]


class Parse(unittest.TestCase):
    def test_gini_keeps_municipal_rows_of_the_year(self):
        m = A.parse_atlas(GINI, A.GINI_TABLE)
        self.assertEqual(m["01001"], {"gini": 27.2, "p80p20": 2.3})
        self.assertEqual(sorted(m), ["01001", "01002"])
        self.assertEqual(m["01002"], {"gini": None, "p80p20": None})  # blank or secret: None, never 0

    def test_income_sources(self):
        m = A.parse_atlas(MIX, A.MIX_TABLE)
        self.assertEqual(m["01001"], {"salary": 69.5, "pensions": 20.0, "unemployment": 3.0, "benefits": 2.1, "other": 5.4})
        self.assertEqual(m["01002"], {"salary": 56.2, "pensions": None})

    def test_header_is_validated(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "t.csv"
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f, delimiter=";").writerow(A.HEADERS[A.GINI_TABLE][:-1] + ["Otro"])
            with self.assertRaises(ValueError):
                list(A.read_rows(p, A.GINI_TABLE))
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(A.HEADERS[A.MIX_TABLE])
                w.writerow(MIX[0])
            self.assertEqual(len(list(A.read_rows(p, A.MIX_TABLE))), 1)


def row_(code, pop, income, **vals):
    r = [code, "x", code[:2], "01", pop] + [None] * len(simple.KEYS)
    r[simple.K["income"]] = income
    for k, v in vals.items():
        r[simple.K[k]] = v
    return r


class Indicators(unittest.TestCase):
    def test_registered(self):
        for k in ("gini", "pensions_income"):
            self.assertIn(k, simple.KEYS)
            self.assertIn(k, simple.EXTERNAL)
            self.assertIn(k, simple.ONE_DECIMAL)
        self.assertIn("gini", simple.MEDIAN_KEYS)
        self.assertIn("pensions_income", simple.INCOME_WEIGHTED)
        src = {i[0]: i[5] for i in simple.INDICATORS}
        self.assertIn("tabla 37677", src["gini"])
        self.assertIn("tabla 30825", src["pensions_income"])

    def test_gini_aggregate_is_the_median_of_the_municipalities_with_a_value(self):
        rows = [row_("01001", 10, 10000, gini=20.0), row_("01002", 100000, 10000, gini=30.0),
                row_("01003", 5, 10000, gini=40.0), row_("01004", 50, 10000)]
        self.assertEqual(simple.aggregate(rows, "gini", {}), 30.0)  # not weighted by population, the null is out
        self.assertIsNone(simple.aggregate([rows[3]], "gini", {}))

    def test_pensions_aggregate_is_weighted_by_total_income(self):
        # weights 100 * 1000 = 100,000 and 10 * 5,000 = 50,000: (30 * 100 + 60 * 50) / 150 = 40 (a mean of rates would be 45)
        rows = [row_("01001", 100, 1000, pensions_income=30.0), row_("01002", 10, 5000, pensions_income=60.0),
                row_("01003", 500, 2000)]
        self.assertAlmostEqual(simple.aggregate(rows, "pensions_income", {}), 40.0)
        self.assertIsNone(simple.aggregate([rows[2]], "pensions_income", {}))

    def test_gini_more_keeps_null_and_uses_the_median_for_spain(self):
        rows = [row_("01001", 1, 1), row_("01002", 1, 1), row_("01003", 1, 1)]
        m = simple.gini_more(rows, {"01001": 2.0, "01003": 3.0}, 2024)
        self.assertEqual(m["p80p20"], [2.0, None, 3.0])
        self.assertEqual(m["nation"], 2.5)

    def test_income_mix_more(self):
        rows = [row_("01001", 100, 1000), row_("01002", 10, 5000), row_("01003", 50, 1000)]
        mix = {"municipalities": {"01001": {"salary": 70.0, "pensions": 30.0}, "01002": {"salary": 40.0, "pensions": 60.0}}}
        m = simple.income_mix_more(rows, mix, 2024)
        self.assertEqual(m["rate"]["pensions"], [30.0, 60.0, None])  # missing municipality: null, never 0
        self.assertEqual(m["rate"]["other"], [None, None, None])
        self.assertEqual(m["nation"]["pensions"], 40.0)
        self.assertIsNone(m["nation"]["other"])
        self.assertEqual(m["keys"], list(A_KEYS))


A_KEYS = simple.MIX_KEYS

if __name__ == "__main__":
    unittest.main()

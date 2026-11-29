"""INE IPVA: parsing of the municipal and provincial tables and the change since 2015, on small synthetic rows."""

import pathlib
import tempfile
import unittest

from pipeline.build import simple
from pipeline.sources import ine_ipva as I

MUNI = [
    ["Total Nacional", "Índice", "2024", "122,92"], ["Total Nacional", "Índice", "2015", "100"],
    ["28079 Madrid", "Índice", "2024", "130,5"], ["28079 Madrid", "Índice", "2015", "100"],
    ["28079 Madrid", "Variación anual", "2024", "3,1"],
    ["99001 Pueblo", "Índice", "2024", ".."], ["99001 Pueblo", "Índice", "2015", "100"],
    ["99002 Otro", "Índice", "2024", "95"], ["99002 Otro", "Índice", "2015", "100"],
    ["bad", "Tipo raro", "2024", "1"],
]
PROV = [
    ["Total Nacional", "28 Madrid", "Total", "Índice", "2024", "122,246"],
    ["Total Nacional", "28 Madrid", "Total", "Índice", "2015", "100"],
    ["Total Nacional", "28 Madrid", "Vivienda unifamiliar", "Índice", "2024", "999"],
    ["Total Nacional", "", "Total", "Índice", "2024", "122,92"],
]


class Parse(unittest.TestCase):
    def test_municipal(self):
        munis, nat = I.parse_municipal(MUNI)
        self.assertEqual(sorted(munis), ["28079", "99001", "99002"])
        self.assertEqual(munis["28079"]["index"]["2024"], 130.5)
        self.assertEqual(munis["28079"]["variation"]["2024"], 3.1)
        self.assertIsNone(munis["99001"]["index"]["2024"])
        self.assertEqual(nat["index"]["2024"], 122.92)

    def test_provincial_keeps_total_only(self):
        provs = I.parse_provincial(PROV)
        self.assertEqual(list(provs), ["28"])
        self.assertEqual(provs["28"]["index"]["2024"], 122.246)

    def test_change_since_base(self):
        self.assertAlmostEqual(I.change_since_base({"2024": 130.5, "2015": 100}, "2024"), 30.5)
        self.assertAlmostEqual(I.change_since_base({"2024": 95, "2015": 100}, "2024"), -5)
        self.assertIsNone(I.change_since_base({"2024": None, "2015": 100}, "2024"))
        self.assertIsNone(I.change_since_base({"2024": 120}, "2024"))
        self.assertIsNone(I.change_since_base({"2024": 120, "2015": 0}, "2024"))

    def test_header_is_validated(self):
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "x.csv"
            f.write_text("a;b\n1;2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                list(I.read_rows(f, I.MUNI_HEADER, "59060"))


class SimpleIndicator(unittest.TestCase):
    def test_rent_change_values(self):
        munis, nat = I.parse_municipal(MUNI)
        ipva = {"latest": "2024", "base_year": "2015", "municipalities": munis, "provinces": I.parse_provincial(PROV), "national": nat}
        m, p, n = simple.rent_change_values(ipva)
        self.assertEqual(m, {"28079": 30.5, "99002": -5.0})  # the secret value is left out, never 0
        self.assertEqual(p, {"28": 22.2})
        self.assertEqual(n, 22.9)

    def test_indicator_sits_before_mayor_pay(self):
        self.assertEqual(simple.KEYS[-9:], ["rent_change", "single_households", "under18", "interior_balance", "census_unemployment", "gini", "pensions_income", "companies", "mayor_pay"])


if __name__ == "__main__":
    unittest.main()

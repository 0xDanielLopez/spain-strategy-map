"""INE DIRCE (table 4721): parsing of the CSV rows and the companies per 1,000 of the simple.json builder."""

import csv
import pathlib
import tempfile
import unittest

from pipeline.build import simple
from pipeline.sources import ine_dirce as D

ROWS = [
    ["Total Nacional", "", "", "Total", "2025", "3.310.824"],
    ["Total Nacional", "", "", "Industria", "2025", "172.765"],
    ["Total Nacional", "01 Araba/Álava", "", "Total", "2025", "17.557"],
    ["Total Nacional", "01 Araba/Álava", "01001 Alegría-Dulantzi", "Total", "2025", "147"],
    ["Total Nacional", "01 Araba/Álava", "01001 Alegría-Dulantzi", "Industria", "2025", "18"],
    ["Total Nacional", "01 Araba/Álava", "01001 Alegría-Dulantzi", "F Construcción", "2025", "29"],
    ["Total Nacional", "01 Araba/Álava", "01001 Alegría-Dulantzi", "Comercio, transporte y hostelería", "2025", "47"],
    ["Total Nacional", "01 Araba/Álava", "01001 Alegría-Dulantzi", "J Información y comunicaciones", "2025", '""'],  # other group
    ["Total Nacional", "01 Araba/Álava", "01001 Alegría-Dulantzi", "Total", "2024", "140"],  # other year
    ["Total Nacional", "01 Araba/Álava", "01002 Pueblo", "Total", "2025", ""],  # hidden
    ["Total Nacional", "01 Araba/Álava", "01002 Pueblo", "Industria", "2025", "."],
    ["Total Nacional", "15 Coruña, A", "15026 Cesuras", "Total", "2025", '""'],  # old merged code
    ["Total Nacional", "15 Coruña, A", "Sin municipio", "Total", "2025", "5"],  # not a code
]


class Parse(unittest.TestCase):
    def test_municipal_rows_year_and_groups(self):
        m, off, odd = D.parse_companies(ROWS)
        self.assertEqual(m["01001"], {"total": 147, "industry": 18, "construction": 29, "commerce": 47})
        self.assertIsNone(m["01002"]["total"])  # hidden: None, never 0
        self.assertIsNone(m["01002"]["industry"])
        self.assertEqual(odd, ["Sin municipio"])
        self.assertEqual(off, {"national": 3310824, "provinces": {"01": 17557}})

    def test_header_is_validated(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "t.csv"
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f, delimiter=";").writerow(D.HEADER[:-1] + ["Otro"])
            with self.assertRaises(ValueError):
                list(D.read_rows(p))
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(D.HEADER)
                w.writerow(ROWS[3])
            self.assertEqual(len(list(D.read_rows(p))), 1)


DIRCE = {"year": 2025, "municipalities": {
    "01001": {"total": 100, "industry": 10, "construction": 20, "commerce": 40},
    "01002": {"total": 10, "industry": None, "construction": 2, "commerce": 5},
    "01003": {"total": None, "industry": None, "construction": None, "commerce": None},  # hidden
    "01004": {"total": 50, "industry": 5, "construction": 5, "commerce": 20},  # no population
    "15026": {"total": None, "industry": None, "construction": None, "commerce": None},  # not in the map
}}
SERIES = {"municipalities": {c: {"pop": {"2025": p}} for c, p in
                             {"01001": 1000, "01002": 100, "01003": 50, "15026": 30}.items()}}


def row_(code):
    return [code, "x", code[:2], "01", 100] + [None] * len(simple.KEYS)


class Rates(unittest.TestCase):
    def test_hidden_total_or_no_population_is_sin_dato_and_extra_codes_are_dropped(self):
        t, outside = simple.dirce_terms(DIRCE, SERIES, ["01001", "01002", "01003", "01004"])
        self.assertEqual(sorted(t), ["01001", "01002"])
        self.assertEqual(outside, ["15026"])
        self.assertIsNone(simple.companies_rate(["01003"], t))  # null, not 0
        self.assertIsNone(simple.companies_rate(["01004"], t))

    def test_province_is_sum_over_sum_not_a_mean_of_rates(self):
        t, _ = simple.dirce_terms(DIRCE, SERIES, ["01001", "01002"])
        # 100 / 1000 = 100 per 1,000 and 10 / 100 = 100: use unequal ones to tell sum over sum from a mean
        t["01002"] = (30, 100)  # 300 per 1,000
        self.assertEqual(simple.companies_rate(["01001"], t), 100.0)
        self.assertEqual(simple.companies_rate(["01001", "01002"], t), 118.2)  # 130 / 1100, a mean of rates would be 200

    def test_group_shares_leave_hidden_groups_out(self):
        t, outside = simple.dirce_terms(DIRCE, SERIES, ["01001", "01002", "01003", "01004"])
        rows = [row_("01001"), row_("01002"), row_("01003")]
        m = simple.companies_more(rows, DIRCE, t, outside)
        self.assertEqual(m["count"], [100, 10, None])
        self.assertEqual(m["rate"]["industry"], [10.0, None, None])  # hidden group: null, never 0 %
        self.assertEqual(m["rate"]["commerce"], [40.0, 50.0, None])
        self.assertEqual(m["nation"]["commerce"], 40.9)  # 45 / 110
        self.assertEqual(m["nation"]["industry"], 10.0)  # only 01001 has the group: 10 / 100
        self.assertEqual(m["outside_map"], 1)

    def test_indicator_is_registered(self):
        self.assertIn("companies", simple.KEYS)
        self.assertIn("companies", simple.EXTERNAL)
        self.assertIn("companies", simple.ONE_DECIMAL)
        src = [i[5] for i in simple.INDICATORS if i[0] == "companies"][0]
        self.assertIn("tabla 4721", src)


if __name__ == "__main__":
    unittest.main()

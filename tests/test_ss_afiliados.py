"""Seguridad Social affiliates by municipality: cell and total parsing, the checks, the code mapping and the simple_more.json block."""

import unittest
from pathlib import Path

from pipeline.build import simple
from pipeline.sources import ss_afiliados as S

HEAD = {"A": "PROVINCIA", "B": "MUNICIPIO", "C": "TRAB", "D": "Reg. General(1)", "E": "R. G.- S.E.Agrario", "F": "R. G.- S.E.Hogar",
        "G": "R. E. MAR ", "H": "R. E. T. Autónomos", "I": "R. E. M. Carbón", "J": "TOTAL"}


def row(prov, name, d, e, f, g, h, i, j):
    return {"A": prov, "B": name, "C": "TRAB.", "D": d, "E": e, "F": f, "G": g, "H": h, "I": i, "J": j}


ROWS = [{"A": "FECHA DE DATOS: OCTUBRE DE 2026"}, HEAD,
        row("01 ARABA/ÁLAVA", "01001 ALEGRIA-DULANTZI", "589", "6", "13", "0", "197", "0", "805"),
        row("01 ARABA/ÁLAVA", "01003 ARAMAIO", "175", " <5", "9", "0", "50", "0", ">=235"),
        row("01 ARABA/ÁLAVA", "NO DISTRIBUIDOS (*)", "10", "0", "0", "0", "0", "0", "10"),
        row("01 ARABA/ÁLAVA", "PROVINCIAL", "1000", "6", "22", "0", "247", "0", "1052"),
        {"A": "NACIONAL", "B": "", "C": "TRAB.", "D": "1000", "E": "6", "F": "22", "G": "0", "H": "247", "I": "0", "J": "1052"},
        {"A": "(*) NO DISTRIBUIDOS: Incluye Cuidadores no Profesionales"}]


class Parse(unittest.TestCase):
    def test_a_hidden_cell_is_none_and_a_real_zero_stays_zero(self):
        self.assertIsNone(S.parse_cell(" <5"))
        self.assertIsNone(S.parse_cell(""))
        self.assertEqual(S.parse_cell("0"), 0)
        self.assertEqual(S.parse_cell("589"), 589)
        with self.assertRaises(ValueError):
            S.parse_cell("12,5")

    def test_a_total_with_greater_equal_is_a_lower_bound_and_the_dot_is_thousands(self):
        self.assertEqual(S.parse_total("4088"), (4088, True))
        self.assertEqual(S.parse_total(">=235"), (235, False))
        self.assertEqual(S.parse_total(">=1.014"), (1014, False))
        self.assertEqual(S.parse_total(">=18.337"), (18337, False))

    def test_rows_are_split_into_municipalities_undistributed_provincial_and_nation(self):
        d = S.parse_rows(ROWS)
        self.assertEqual(d["period"], ("octubre", 2026))
        self.assertEqual(sorted(d["municipalities"]), ["01001", "01003"])
        self.assertEqual(d["municipalities"]["01003"]["agrarian"], None)  # hidden, not 0
        self.assertEqual(d["municipalities"]["01003"]["exact"], False)
        self.assertEqual(d["undistributed"]["01"]["total"], 10)
        self.assertEqual(d["provincial"]["01"]["total"], 1052)
        self.assertEqual(d["nation"]["self"], 247)
        S.verify(d)  # 805 + 235 + 10 = 1050; the province says 1052: within 3 per hidden cell (1 hidden)

    def test_a_changed_header_is_an_error(self):
        bad = dict(HEAD, J="OTRO")
        with self.assertRaises(ValueError):
            S.parse_rows([ROWS[0], bad] + ROWS[2:])


class Verify(unittest.TestCase):
    def test_an_exact_total_that_is_not_the_sum_fails(self):
        rows = [ROWS[0], HEAD, row("01 X", "01001 A", "10", "0", "0", "0", "5", "0", "99"),
                row("01 X", "PROVINCIAL", "10", "0", "0", "0", "5", "0", "99"),
                {"A": "NACIONAL", "B": "", "C": "TRAB.", "D": "10", "E": "0", "F": "0", "G": "0", "H": "5", "I": "0", "J": "99"}]
        with self.assertRaises(ValueError):
            S.verify(S.parse_rows(rows))

    def test_a_lower_bound_is_the_figures_plus_one_per_hidden_cell(self):
        rows = [ROWS[0], HEAD, row("01 X", "01001 A", "10", " <5", " <5", "0", "5", "0", ">=17"),
                row("01 X", "PROVINCIAL", "10", "0", "0", "0", "5", "0", "20"),
                {"A": "NACIONAL", "B": "", "C": "TRAB.", "D": "10", "E": "0", "F": "0", "G": "0", "H": "5", "I": "0", "J": "20"}]
        S.verify(S.parse_rows(rows))  # 10 + 5 + 2 hidden = 17: ok, and the province 20 is within 17 + 3 * 2
        rows[2]["J"] = ">=16"
        with self.assertRaises(ValueError):
            S.verify(S.parse_rows(rows))

    def test_the_provinces_must_add_up_to_the_nation(self):
        d = S.parse_rows(ROWS)
        d["nation"]["total"] = 1
        with self.assertRaises(ValueError):
            S.verify(d)


class Codes(unittest.TestCase):
    def test_merged_and_renamed_codes_become_the_ine_codes(self):
        def r(total, exact, **cells):
            base = {"name": "x", "total": total, "exact": exact, "general": total, "agrarian": 0, "household": 0, "sea": 0, "self": 0, "coal": 0}
            return {**base, **cells}
        m = {"15026": r(227, True), "15063": r(751, False, agrarian=None), "13099": r(111, False), "36062": r(1334, True), "01001": r(5, True)}
        out = S.to_ine_codes(m)
        self.assertEqual(sorted(out), ["01001", "13903", "15902", "36901"])
        self.assertEqual(out["15902"]["total"], 978)
        self.assertFalse(out["15902"]["exact"])  # one part is a lower bound
        self.assertIsNone(out["15902"]["agrarian"])  # one part hides it
        self.assertEqual(out["13903"]["total"], 111)


def row_(code):
    return [code, "x", code[:2], "01", 100] + [None] * len(simple.KEYS)


AFF = {"year": 2026, "month": "octubre", "file_date": "2026-11-10",
       "municipalities": {"01001": {"total": 805, "exact": True, "general": 589, "self": 197},
                          "01003": {"total": 235, "exact": False, "general": 175, "self": 50},
                          "01009": {"total": 0, "exact": True, "general": 0, "self": 0},
                          "99999": {"total": 1, "exact": False, "general": None, "self": None}},
       "undistributed": {"01": {"total": 10}, "02": {"total": 5}},
       "nation": {"total": 1280, "general": 1000, "self": 247}}


class Block(unittest.TestCase):
    def setUp(self):
        self.b = simple.affiliates_more([row_("01001"), row_("01002"), row_("01003"), row_("01009")], AFF)

    def test_one_value_per_row_in_row_order_and_a_missing_one_is_null(self):
        self.assertEqual(self.b["count"]["total"], [805, None, 235, 0])  # 01002 is not in the file: null, never 0; a real 0 stays 0
        self.assertEqual(self.b["count"]["self"], [197, None, 50, 0])
        self.assertEqual(self.b["exact"], [1, None, 0, 1])

    def test_the_share_exists_only_where_the_total_is_exact_and_not_zero(self):
        self.assertEqual(self.b["self_share"], [24.5, None, None, None])  # 197 / 805; 01003 is a lower bound; 01009 has no total to divide by

    def test_nation_is_a_count_with_the_undistributed_and_the_outside_codes(self):
        self.assertEqual(self.b["nation"], {"total": 1280, "general": 1000, "self": 247, "self_share": 19.3})
        self.assertEqual(self.b["undistributed"], 15)
        self.assertEqual(self.b["outside_map"], 1)
        self.assertNotIn("rate", self.b)  # no rate: the file does not say workplace or home

    def test_the_credit_names_the_origin_the_month_and_the_save_date(self):
        c = simple.affiliates_credit(AFF)
        self.assertIn("Origen de los datos: Seguridad Social", c)
        self.assertIn("octubre de 2026", c)
        self.assertIn("10-11-2026", c)

    def test_the_source_is_registered_and_required(self):
        from pipeline.sources import BY_ID
        self.assertIn("ss_afiliados", BY_ID)
        self.assertIn("ss_afiliados", simple.REQUIRES)

    def test_the_card_draws_the_block_under_the_unemployment_and_never_divides_by_inhabitants(self):
        web = Path(__file__).resolve().parent.parent / "web"
        js = (web / "simple" / "simple.js").read_text(encoding="utf-8")
        self.assertIn("unemployment: affiliatesMore", js)
        self.assertIn("MORE.affiliates_more", js)
        self.assertIn("no se divide entre los habitantes", js)
        self.assertIn("al menos ", js)
        self.assertNotIn("—", js)


if __name__ == "__main__":
    unittest.main()

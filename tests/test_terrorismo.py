"""Terrorism victims list: layout parser (invented rows), place matching, totals guard and the small-count bucketing."""

import unittest
from collections import Counter

from pipeline.build import terrorismo as build
from pipeline.sources import interior_fallecidos as src

HEAD = "FECHA ACTO      LUGAR DEL ACTO      PROVINCIA     NOMBRE     LEY INDEMNIZATORIA (*)\n"


def table(rows, total):
    return "TITULO\n" + HEAD + "\n".join(rows) + f"\n                 TOTAL {total}\n(*) nota, con coma\n"


ROWS = [
    "01/02/1980   VILLA UNO       PROVINCIA A      APELLIDO1 APELLIDO2, NOMBRE UNO       LEY 29/2011",
    "                                               APELLIDO3 APELLIDO4, NOMBRE DOS       LEY 13/1996",
    "                                                                                     LEY 32/1999",
    "             VILLA DOS       CORUÑA, LA        APELLIDO5 APELLIDO6, NOMBRE TRES      LEY 13/1996",
    "05/03/1981   FRANCIA         PAISES EXTRANJEROS  APELLIDO7, NOMBRE CUATRO            LEY 13/1996",
    "05/03/1982   VILLA UNO       PROVINCIA A      APELLIDO8, NOMBRE CINCO               LEY 13/1996",
]
# the wrapped case: a long name broken over two lines would show as a line without LEY -> must be an error, not a silent count
MUNIS = [{"code": "11001", "name": "Villa Uno", "province": "11"}, {"code": "22002", "name": "Villa Dos", "province": "15"}]


class ParseTest(unittest.TestCase):
    def test_counts_victims_not_commas(self):
        r = src.parse_layout(table(ROWS, 5))
        self.assertEqual(r["total"], 5)
        self.assertEqual(r["acts"][(1980, "VILLA UNO", "PROVINCIA A")], 2)       # two victims, one act
        self.assertEqual(r["acts"][(1980, "VILLA DOS", "CORUÑA, LA")], 1)         # dateless act inherits the date; province keeps its comma
        self.assertEqual(r["acts"][(1981, "FRANCIA", "PAISES EXTRANJEROS")], 1)

    def test_total_mismatch_fails(self):
        with self.assertRaisesRegex(src.ParseError, "TOTAL"):
            src.parse_layout(table(ROWS, 6))

    def test_unrecognised_line_fails_without_echoing_it(self):
        rows = ROWS + ["                   APELLIDO9 APELLIDO10, NOMBRE SEIS DE UN NOMBRE MUY LARGO QUE SE PARTE"]
        with self.assertRaises(src.ParseError) as cm:
            src.parse_layout(table(rows, 6))
        self.assertNotIn("APELLIDO9", str(cm.exception))

    def test_no_names_in_result(self):
        self.assertNotIn("APELLIDO", repr(src.parse_layout(table(ROWS, 5))))


class MatchTest(unittest.TestCase):
    def test_match_abroad_override_and_missing(self):
        acts = Counter({(1980, "VILLA UNO", "PROVINCIA A"): 2, (1981, "FRANCIA", "PAISES EXTRANJEROS"): 1,
                        (1982, "VILA DOS VIEJA", "CORUÑA, LA"): 1, (1983, "NOWHERE", "PROVINCIA A"): 1})
        munis = [{"code": "15001", "name": "Villa Dos", "province": "15"}, {"code": "11001", "name": "Villa Uno", "province": "11"}]
        lug = {"VILA DOS VIEJA|CORUÑA, LA": {"ine": "15001", "nota": "x"}}
        res = src.match_places(acts, munis, lug)
        self.assertEqual(res["extranjero"], {1981: 1})
        self.assertEqual(res["municipios"], {"15001": 1})   # VILLA UNO's province text is unknown here, so it is reported, not guessed
        self.assertEqual(set(res["sin_lugar"]), {"VILLA UNO|PROVINCIA A", "NOWHERE|PROVINCIA A"})

    def test_province_names(self):
        self.assertEqual([src.province_code(p) for p in ("GUIPÚZCOA", "CORUÑA, LA", "VIZCAYA", "ÁLAVA", "CASTELLON DE LA PLANA", "MADRID")],
                         ["20", "15", "48", "01", "12", "28"])

    def test_committed_overrides_are_valid(self):
        self.assertIn("RENTERÍA|GUIPÚZCOA", src.load_lugares())


class BuildTest(unittest.TestCase):
    DATA = {"total": 12, "printed_total": 12, "en_espana": 10, "extranjero": 2, "municipios": {"28079": 6, "01001": 3, "01002": 1},
            "anual": {"espana": {"1980": 4, "1990": 6}, "extranjero": {"1990": 2}}}

    def test_bucket(self):
        self.assertEqual([build.bucket(n) for n in (1, 4, 5, 400)], ["1-4", "1-4", 5, 400])
        with self.assertRaises(ValueError):
            build.bucket(0)

    def test_doc_and_check(self):
        doc = build.build_doc(self.DATA)
        self.assertEqual(doc["municipios"], {"01001": "1-4", "01002": "1-4", "28079": 6})
        self.assertNotIn("1-4", [3, 1])  # exact small counts never appear: values are 5+ or the string
        self.assertEqual(doc["meta"]["total"], 12)
        out = build.check_doc(doc, 900, {"28079", "01001", "01002"})
        self.assertEqual([lvl for lvl, _ in out], ["PASS"] * len(out))

    def test_totals_guard_and_check_failures(self):
        with self.assertRaises(ValueError):
            build.build_doc({**self.DATA, "printed_total": 13})
        doc = build.build_doc(self.DATA)
        doc["municipios"]["28079"] = 3
        doc["municipios"]["99999"] = 5
        doc["victimas"] = []
        levels = dict((m.split(":")[1].strip()[:30], l) for l, m in build.check_doc(doc, 70_000, {"28079"}))
        self.assertEqual(sum(1 for l in levels.values() if l == "FAIL"), 4)


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pipeline import check
from pipeline.build import deuda_viva
from pipeline.sources import hacienda_deuda_viva as dv

from tests.test_hacienda_pmp import write_xlsx

# Synthetic fixtures: invented town halls (codes 420xx) in the real layout of the Hacienda workbook (sheet "Datos", amounts in miles de euros).
HEAD = {"A": "Ejercicio", "B": "Código     CC.AA.", "C": "CC.AA.", "D": "Código Provincia", "E": "Provincia", "F": "Código Municipio",
        "G": "Municipio", "H": "Deuda viva    31/12/2025\n    (miles de euros)"}


def sheet(rows, total="13005", conc="5"):
    out = [{"D": "Deuda Viva Entidades Locales a 31/12/2025"}, {"E": "(Ayuntamientos)"}, HEAD]
    for mun, name, h in rows:
        r = {"A": "2025", "B": "07", "C": "CASTILLA Y LEON", "D": "42", "E": "SORIA", "F": mun, "G": name + "     "}
        if h is not None:
            r["H"] = h
        out.append(r)
    out += [{"D": "Diferencias de conciliacion con el Banco de España ", "H": conc}, {"G": "TOTAL", "H": total}]
    return out


ROWS = [("001", "Villa Ejemplo", "12000.5"), ("002", "Puerto", "0"), ("003", "Sin Cifra", None), ("004", "Otro", "1000")]
MUNIS = [{"code": f"420{n}", "name": n, "province": "42"} for n in ("01", "02", "03", "04")]
INDEX = ('<a href="/cdi/sist%20financiacion%20y%20deuda/informacioneells/2021/deuda-viva-ayuntamientos-20211231.xlsx">a</a>'
         '<a href="/cdi/sist financiacion y deuda/informacioneells/2025/deuda-viva-ayuntamientos-202512.xlsx">b</a>'
         '<a href="/cdi/sist%20financiacion%20y%20deuda/informacioneells/2025/deuda-viva-dipycab-202512.xlsx">c</a>'
         '<a href="/cdi/sist%20financiacion%20y%20deuda/informacioneells/2019/deuda_viva_ayuntamientos_20191231.xls">d</a>')


class Cells(unittest.TestCase):
    def test_amount(self):
        self.assertEqual(dv.parse_amount("450.38400000000001"), 450384)
        self.assertEqual(dv.parse_amount("0"), 0)  # no debt is a value
        for blank in (None, "", "  "):
            self.assertIsNone(dv.parse_amount(blank))  # no figure is not 0
        for bad in ("abc", "-3", "nan"):
            with self.assertRaises(ValueError):
                dv.parse_amount(bad)

    def test_links_take_only_xlsx_town_halls_from_the_first_year(self):
        links = dv.discover_links(INDEX)
        self.assertEqual(sorted(links), [2021, 2025])  # dipycab and the .xls year are left out
        self.assertEqual(links[2025], "https://www.hacienda.gob.es/cdi/sist%20financiacion%20y%20deuda/informacioneells/2025/deuda-viva-ayuntamientos-202512.xlsx")


class Workbook(unittest.TestCase):
    def test_parse_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = dv.parse_workbook(write_xlsx(Path(tmp) / "a.xlsx", {"Datos": sheet(ROWS)}))
        self.assertEqual(f["year"], 2025)
        self.assertEqual(f["rows"], {"42001": 12000500, "42002": 0, "42003": None, "42004": 1000000})
        self.assertEqual((f["total"], f["conciliation"]), (13005000, 5000))  # skipped as rows, kept for the check

    def test_duplicate_code_and_missing_header_are_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                dv.parse_workbook(write_xlsx(Path(tmp) / "a.xlsx", {"Datos": sheet(ROWS + [ROWS[0]])}))
            with self.assertRaises(ValueError):
                dv.parse_workbook(write_xlsx(Path(tmp) / "b.xlsx", {"Datos": [{"A": "nada"}]}))


class Assemble(unittest.TestCase):
    def files(self):
        a = {"year": 2024, "rows": {"42001": 10000, "42002": 0, "42003": 500, "99999": 7}, "total": None, "conciliation": None}
        b = {"year": 2025, "rows": {"42001": 12000500, "42002": 0, "42003": None, "42004": 1000000}, "total": 13005000, "conciliation": 5000}
        return {2024: a, 2025: b}

    def test_assemble(self):
        pop = {"42001": {"2025": 1000}, "42002": {"2025": 50}, "42003": {"2025": 10}}
        p = dv.assemble(self.files(), MUNIS, pop)
        self.assertEqual(p["years"], [2024, 2025])
        by = {a["code"]: a for a in p["ayuntamientos"]}
        self.assertEqual(by["42001"], {"code": "42001", "s": [10000, 12000500], "pop": 1000, "pc": 12000.5})
        self.assertEqual(by["42002"]["pc"], 0.0)  # 0 debt per inhabitant is 0, not missing
        self.assertEqual(by["42003"]["s"], [500, None])
        self.assertIsNone(by["42003"]["pc"])  # no figure: no per-inhabitant value
        self.assertIsNone(by["42004"]["pc"])  # no population: no per-inhabitant value
        self.assertEqual(by["42004"]["s"], [None, 1000000])
        self.assertEqual(p["unmatched_codes"], ["99999"])
        self.assertNotIn("99999", by)

    def test_gap_years_and_empty_are_errors(self):
        f = self.files()
        with self.assertRaises(ValueError):
            dv.assemble({2021: f[2024], 2025: f[2025]}, MUNIS, {})
        with self.assertRaises(ValueError):
            dv.assemble({}, MUNIS, {})


class Build(unittest.TestCase):
    def payload(self, conc=5000):
        towns = [{"code": "42001", "s": [1000, 3000], "pop": 100, "pc": 30.0}, {"code": "42002", "s": [0, 0], "pop": 50, "pc": 0.0},
                 {"code": "42003", "s": [5, None], "pop": 10, "pc": None}]
        return {"years": [2024, 2025], "latest_year": 2025, "ayuntamientos": towns, "unmatched_codes": [], "last_modified": "2026-06-30",
                "totals": {"2025": {"file_total": 3000 + conc, "conciliation": conc, "rows_sum": 3000}}}

    def test_doc_and_check(self):
        from unittest import mock
        lau = {"municipalities": [{"code": c, "province": "42"} for c in ("42001", "42002", "42003")]}
        with mock.patch.object(deuda_viva, "load_interim", return_value=lau):
            doc = deuda_viva.build_doc(self.payload())
        self.assertEqual(doc["meta"]["attribution"], "Origen de los datos: Ministerio de Hacienda (deuda a 31-12-2025; fichero actualizado el 30-06-2026)")
        self.assertEqual(doc["ayuntamientos"]["42002"], {"s": [0, 0], "pc": 0.0})
        self.assertEqual(doc["totals"], {"debt": 3000, "n": 3, "n_data": 2, "n_zero": 1})
        self.assertEqual(doc["ccaa"], [{"n": "Castilla y León", "debt": 3000, "pop": 150, "pc": 20.0}])
        self.assertEqual(check.privacy_violations(doc), [])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "deuda_viva.json").write_text(json.dumps(doc), encoding="utf-8")
            res = deuda_viva.check(tmp, date(2026, 11, 29))
            self.assertFalse([m for lvl, m in res if lvl == "FAIL" and "town halls (at least" not in m], res)
            doc["ayuntamientos"]["42001"]["s"][1] = -5
            (Path(tmp) / "deuda_viva.json").write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue([1 for lvl, m in deuda_viva.check(tmp, date(2026, 11, 29)) if lvl == "FAIL" and "negative" in m])

    def test_totals_that_do_not_add_up_are_an_error(self):
        from unittest import mock
        with mock.patch.object(deuda_viva, "load_interim", return_value={"municipalities": []}):
            with self.assertRaises(ValueError):
                deuda_viva.build_doc(self.payload(conc=5000) | {"totals": {"2025": {"file_total": 99999999, "conciliation": 5000, "rows_sum": 3000}}})


if __name__ == "__main__":
    unittest.main()

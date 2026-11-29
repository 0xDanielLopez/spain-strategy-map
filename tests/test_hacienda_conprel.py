import json
import tempfile
import unittest
from collections import defaultdict
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline import check
from pipeline.build import conprel
from pipeline.sources import hacienda_conprel as hc

# Synthetic fixtures: invented entities in the real layout of the CONPREL Access tables (every value a string, ids like '12059.', text padded).
INV = [
    {"id": "10.", "codbdgel": "42001AA000", "idente": "10.", "nombreppal": "Villa Ejemplo   "},
    {"id": "11.", "codbdgel": "42001AA000", "idente": "10.", "nombreppal": "Villa Ejemplo   "},  # dependent body of 10, same code
    {"id": "20.", "codbdgel": "42002AA000", "idente": "20.", "nombreppal": "Puerto"},
    {"id": "30.", "codbdgel": "42001MM000", "idente": "30.", "nombreppal": "Mancomunidad"},  # not a town hall
    {"id": "40.", "codbdgel": "99999AA000", "idente": "40.", "nombreppal": "No INE"},
    {"id": "50.", "codbdgel": "51001ZZ000", "idente": "50.", "nombreppal": "Ciudad autonoma"},  # Ceuta / Melilla suffix
    {"id": "60.", "codbdgel": "40001GG000", "idente": "60.", "nombreppal": "Comunidad de villa y tierra"},  # not a town hall
]


def erow(i, tip, cd, d, r):
    return {"id": f"{i}.", "tipreig": tip, "cdcta": cd.ljust(6), "imported": d, "importer": r, "importel": "1.00", "importec": "0.00"}


class Cells(unittest.TestCase):
    def test_id_and_euros(self):
        self.assertEqual(hc.parse_id("12059."), 12059)
        self.assertEqual(hc.parse_id(" 7 "), 7)
        self.assertIsNone(hc.parse_id("  "))
        self.assertEqual(hc.parse_euros("4634.88"), 4635)
        self.assertEqual(hc.parse_euros("0.00"), 0)  # 0 is a value
        self.assertEqual(hc.parse_euros("-12.4"), -12)  # a net liquidation can be negative
        self.assertIsNone(hc.parse_euros(""))  # no figure is not 0
        for bad in ("abc", "nan", "inf"):
            with self.assertRaises(ValueError):
                hc.parse_euros(bad)
        with self.assertRaises(ValueError):
            hc.parse_id("12x")

    def test_town_halls_take_only_principal_ayuntamientos(self):
        self.assertEqual(hc.town_halls(INV), {10: "42001", 20: "42002", 40: "99999", 50: "51001"})  # dependent 11, the mancomunidad and the GG000 are left out
        with self.assertRaises(ValueError):
            hc.town_halls(INV + [{"id": "12.", "codbdgel": "42001AA000", "idente": "12."}])  # two principals for one code


class Totals(unittest.TestCase):
    def totals(self, rows):
        t = hc.Totals({10: "42001", 20: "42002"})
        for r in rows:
            t.add(r)
        return t

    def test_only_chapters_of_principal_entities(self):
        t = self.totals([erow(10, "G", "1", "100.00", "90.40"), erow(10, "G", "1.2", "50", "50"), erow(10, "G", "220.00", "5", "5"),
                         erow(10, "I", "3", "70.5", "60"), erow(11, "G", "1", "999", "999"), erow(10, "X", "1", "1", "1"), erow(10, "G", "0", "1", "1")])
        self.assertEqual(t.data, {"42001": {"G": {"1": [100, 90]}, "I": {"3": [70, 60]}}})  # articles, concepts, dependent bodies and bad codes skipped
        self.assertEqual(t.rows, 7)

    def test_missing_figure_stays_none_and_duplicates_fail(self):
        t = self.totals([erow(20, "G", "2", "", "7")])
        self.assertEqual(t.data["42002"]["G"]["2"], [None, 7])
        with self.assertRaises(ValueError):
            self.totals([erow(10, "G", "1", "1", "1"), erow(10, "G", "1", "2", "2")])


class FakeTable:
    """The bits of access_parser.AccessTable that stream_rows touches."""
    def __init__(self, rows):
        self.rows, self.parsed_table = rows, defaultdict(list)

    def _parse_row(self, record):
        for k, v in record.items():
            self.parsed_table[k].append(v)

    def parse(self):
        for r in self.rows:
            self._parse_row(r)
        return self.parsed_table


class Stream(unittest.TestCase):
    def test_rows_are_taken_out_one_by_one(self):
        seen = []
        tb = FakeTable([{"a": "1", "b": "x"}, {"a": "2", "b": None}])
        hc.stream_rows(tb, seen.append)
        self.assertEqual(seen, [{"a": "1", "b": "x"}, {"a": "2", "b": None}])
        self.assertEqual(sum(len(v) for v in tb.parsed_table.values()), 0)  # nothing kept


def totals_for(rows):
    t = hc.Totals({10: "42001", 20: "42002", 30: "42003"})
    for r in rows:
        t.add(r)
    return t


def full_year(i, g, gd, inc):
    """Nine chapters of gasto (definitive credits gd, recognised g) and ingresos for entity i; all in euros."""
    rows = []
    for c in "123456789":
        rows.append(erow(i, "G", c, str(gd), str(g)))
        rows.append(erow(i, "I", c, "0", str(inc)))
    return rows


class Assemble(unittest.TestCase):
    MUNIS = [{"code": f"420{n}", "name": n, "province": "42"} for n in ("01", "02", "03", "04")]

    def test_assemble(self):
        ids = {10: "42001", 20: "42002", 30: "42003", 40: "99999"}
        t = hc.Totals(ids)
        for r in full_year(10, 100, 120, 50) + [erow(20, "G", "1", "10", "9")]:
            t.add(r)
        pop = {"42001": {"2024": 10}, "42002": {"2024": 0}, "42003": {"2023": 5}}
        p = hc.assemble(ids, t, self.MUNIS, pop)
        by = {a["code"]: a for a in p["ayuntamientos"]}
        self.assertEqual(sorted(by), ["42001", "42002", "42003"])  # 42004 is not in the file; 99999 is not a known municipality
        self.assertEqual(p["unmatched_codes"], ["99999"])
        self.assertEqual(p["n_in_file"], 4)
        self.assertEqual(by["42001"]["pop"], 10)
        self.assertIsNone(by["42002"]["pop"])  # zero population is no population
        self.assertIsNone(by["42003"]["pop"])  # no population for the year
        self.assertEqual(by["42003"]["G"], {})


class Build(unittest.TestCase):
    def payload(self):
        ids = {10: "42001", 20: "42002", 30: "42003"}
        t = hc.Totals(ids)
        for r in full_year(10, 100, 120, 50) + [erow(20, "G", "1", "10", "9"), erow(20, "G", "2", "10", ""), erow(30, "G", "1", "0", "0")]:
            t.add(r)
        p = hc.assemble(ids, t, Assemble.MUNIS, {"42001": {"2024": 10}, "42002": {"2024": 3}, "42003": {"2024": 5}})
        p["file_date"] = "2025-12-16"
        return p

    def test_doc_and_check(self):
        lau = {"municipalities": [{"code": f"420{n}", "province": "42"} for n in ("01", "02", "03", "04")]}
        with mock.patch.object(conprel, "load_interim", return_value=lau):
            doc = conprel.build_doc(self.payload())
        self.assertEqual(doc["meta"]["attribution"], "Origen de los datos: Ministerio de Hacienda (liquidación de 2024; fichero actualizado el 16-12-2025)")
        a = doc["ayuntamientos"]
        self.assertEqual(a["42001"], {"g": 900, "i": 450, "cd": 1080, "gp": 90.0, "ip": 45.0, "ex": 83.3, "ch": [10.0] * 9})
        self.assertEqual(a["42002"]["g"], None)  # chapter 2 has no figure: the total is not made up from the rest
        self.assertEqual(a["42002"]["ch"][0], 3.0)  # the chapter that has a figure is kept
        self.assertEqual(a["42003"]["ex"], None)  # 0 credits: no percentage
        self.assertEqual(a["42003"]["g"], 0)  # but 0 spent is a value
        self.assertEqual(a["42004"], {"g": None, "i": None, "cd": None, "gp": None, "ip": None, "ex": None, "ch": [None] * 9})  # not in the file: no data, never 0
        self.assertEqual(doc["ccaa"], [{"n": "Castilla y León", "g": 900, "cd": 1080, "pop": 15, "pc": 60.0, "ex": 83.3}])
        self.assertEqual(doc["totals"], {"g": 900, "i": 450, "cd": 1080, "ex": 83.3, "n": 4, "n_data": 2, "pop_data": 15})
        self.assertEqual(doc["meta"]["counts"], {"ayuntamientos": 4, "con_dato": 2, "sin_dato": 2})
        self.assertEqual(check.privacy_violations(doc), [])
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "conprel.json"
            f.write_text(json.dumps(doc), encoding="utf-8")
            res = conprel.check(tmp, date(2026, 11, 29))
            self.assertFalse([m for lvl, m in res if lvl == "FAIL" and "(at least" not in m], res)
            doc["ayuntamientos"]["42004"]["gp"] = 0
            f.write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue([1 for lvl, m in conprel.check(tmp, date(2026, 11, 29)) if lvl == "FAIL" and "total gasto" in m])
            doc["ayuntamientos"]["42004"]["gp"] = None
            doc["ayuntamientos"]["42001"]["g"] = -1
            f.write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue([1 for lvl, m in conprel.check(tmp, date(2026, 11, 29)) if lvl == "FAIL" and "negative" in m])


if __name__ == "__main__":
    unittest.main()

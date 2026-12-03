import os
import unittest
from collections import defaultdict
from unittest import mock

from pipeline.sources import hacienda_conprel_programas as hp

# Synthetic rows in the real layout of tb_funcional_cons / tb_funcional (every value a string, ids like '10.', codes padded).
IDS = {10: "41091", 20: "42002"}


def frow(i, cap, code, amount):
    return {"id": f"{i}.", "cdcta": cap.ljust(6), "cdfgr": code.ljust(6), "importe": amount}


def prog(rows, ids=IDS):
    p = hp.Programas(ids)
    for r in rows:
        p.add(r)
    return p


class Cells(unittest.TestCase):
    def test_cents_are_exact(self):
        self.assertEqual(hp.parse_cents("24130.00"), 2413000)
        self.assertEqual(hp.parse_cents("0.10"), 10)
        self.assertEqual(hp.parse_cents("-12.34"), -1234)
        self.assertEqual(hp.parse_cents("959132941.53"), 95913294153)
        self.assertIsNone(hp.parse_cents("  "))
        for bad in ("abc", "nan", "inf"):
            with self.assertRaises(ValueError):
                hp.parse_cents(bad)

    def test_level_and_years(self):
        self.assertEqual([hp.level_of(c) for c in ("1", "92", "920", "9200", "", "12345", "9a")], [1, 2, 3, 4, None, None, None])
        self.assertEqual(hp.selected_years(""), list(range(2015, 2026)))
        self.assertEqual(hp.selected_years("2025, 2024"), [2024, 2025])
        with self.assertRaises(ValueError):
            hp.selected_years("2014")
        with mock.patch.dict(os.environ, {"CONPREL_YEARS": "2024"}):
            self.assertEqual(hp.selected_years(), [2024])


class Levels(unittest.TestCase):
    ROWS = [frow(10, "1", "1", "100.00"), frow(10, "1", "13", "100.00"), frow(10, "1", "132", "60.00"), frow(10, "1", "1320", "60.00"),
            frow(10, "1", "134", "40.00"), frow(10, "2", "9", "50.00"), frow(10, "2", "92", "50.00"), frow(10, "8", "9", "7.00"), frow(10, "8", "93", "7.00"),
            frow(20, "1", "3", "5.00"), frow(20, "1", "33", "5.00"), frow(99, "1", "3", "999.00")]

    def test_only_level_two_in_politicas_and_levels_not_mixed(self):
        p = prog(self.ROWS)
        self.assertEqual(p.pol["41091"], {"13": {"1": 10000}, "92": {"2": 5000}, "93": {"8": 700}})
        self.assertEqual(p.pol["42002"], {"33": {"1": 500}})
        self.assertEqual(p.levels["41091"][:2], [15700, 15700])  # level 1 and level 2 give the same total; they are never added together
        self.assertNotIn("99", p.pol)  # entities that are not principal town halls are skipped

    def test_bad_rows_skipped_and_duplicates_added_and_listed(self):
        p = prog([frow(10, "12", "92", "1"), frow(10, "0", "92", "1"), frow(10, "1", "92x", "1"), frow(10, "1", "92", ""), frow(10, "1", "12345", "5")])
        self.assertEqual(p.pol, {})
        self.assertEqual(p.rows, 5)
        d = prog([frow(10, "1", "92", "1"), frow(10, "1", "92", "2"), frow(20, "1", "33", "1"), frow(20, "1", "33", "1")])
        self.assertEqual(d.pol["41091"]["92"]["1"], 300)
        self.assertEqual(d.pol["42002"]["33"]["1"], 200)
        self.assertEqual(d.dups, ["41091 92 1", "42002 33 1"])  # listed once per repeated row, Sevilla's tree does not list it twice

    def test_sevilla_tree_has_all_levels_by_chapter(self):
        p = prog(self.ROWS)
        self.assertEqual(sorted(p.tree), ["1", "13", "132", "1320", "134", "9", "92", "93"])
        self.assertEqual(p.tree["13"], {"1": 10000})
        self.assertNotIn("42002", p.tree)  # tree only for 41091
        self.assertEqual(p.tree["9"], {"2": 5000, "8": 700})

    def test_mismatch_listed_not_raised(self):
        ok = prog(self.ROWS)
        self.assertEqual(ok.mismatch(), ["41091", "42002"])  # these rows have no complete level 3: a level that does not add up is listed
        bad = prog([frow(10, "1", "1", "10.00"), frow(10, "1", "13", "10.00"), frow(10, "1", "131", "9.98"),
                    frow(20, "1", "1", "10.00"), frow(20, "1", "13", "10.00"), frow(20, "1", "131", "9.99")])
        self.assertEqual(bad.mismatch(), ["41091"])  # 2 cents off fails, 1 cent is tolerated


class Cuadre(unittest.TestCase):
    def test_only_sevilla_alone_level_one(self):
        c = hp.Cuadre(10)
        for r in [{"id": "10.", "idente": "10.", "cdcta": "1", "cdfgr": "1", "importe": "5.50"},
                  {"id": "10.", "idente": "10.", "cdcta": "1", "cdfgr": "2", "importe": "4.50"},
                  {"id": "10.", "idente": "10.", "cdcta": "1", "cdfgr": "13", "importe": "999"},  # level 2 repeats level 1
                  {"id": "11.", "idente": "10.", "cdcta": "1", "cdfgr": "1", "importe": "999"},  # dependent body
                  {"id": "10.", "idente": "10.", "cdcta": "9", "cdfgr": "0", "importe": "3.00"}]:
            c.add(r)
        self.assertEqual(c.cap, {"1": 1000, "9": 300})
        hp.Cuadre(None).add({"id": "10."})  # no Sevilla in the file: nothing happens


class FakeTable:
    def __init__(self, rows):
        self.rows, self.parsed_table = rows, defaultdict(list)

    def _parse_row(self, record):
        for k, v in record.items():
            self.parsed_table[k].append(v)

    def parse(self):
        for r in self.rows:
            self._parse_row(r)


class Names(unittest.TestCase):
    def test_names_strip_padding(self):
        n = hp.Names()
        hp.stream_rows(FakeTable([{"cdfgr": "011   ", "nombre": "Deuda  Pública   "}, {"cdfgr": "x", "nombre": "no"}, {"cdfgr": "2", "nombre": " "}]), n.add)
        self.assertEqual(n.names, {"011": "Deuda Pública"})


class Block(unittest.TestCase):
    def test_estado(self):
        got = {"ids": IDS, "prog": prog(Levels.ROWS), "cuadre": {"1": 1}, "names": {}}
        self.assertEqual(hp.year_block(2024, got, "2025-12-16")["estado"], "definitiva")
        b = hp.year_block(2025, got, "2026-11-30")
        self.assertEqual(b["estado"], "avance")
        self.assertEqual(b["n_in_file"], 2)
        self.assertEqual(b["sevilla"]["cuadre"], {"1": 1})


if __name__ == "__main__":
    unittest.main()

"""Bathing waters (MITECO census 2025): parsing rules on synthetic rows, aguas_bano.json checks, the committed file and the real zip when present."""

import json
import unittest
import zipfile
from pathlib import Path

from pipeline.build import aguas_bano as build
from pipeline.core.shapefile import read_dbf_all
from pipeline.sources import miteco_aguas_bano as src

ROOT = Path(__file__).resolve().parent.parent
ZIP = ROOT / "data" / "raw" / "miteco_aguas_bano" / src.RAW_FILE


def row(i, name, typ="coastalBathingWater", lon="-3.5", lat="40.2", end="", evo="noChange", intl=""):
    return {"thematicId": i, "nameText": name, "nameTxtInt": intl or name, "spZoneType": typ, "lon": lon, "lat": lat, "endLife": end, "wEvolution": evo}


ROWS = [row("B", "PLAYA B PM1"), row("A", "RIO A PM2", "riverBathingWater"), row("C", "PLAYA DE CAVAI? PM1", intl="PLAYA DE CAVAIO PM1"),
        row("D", "LAGO D PM1", "lakeBathingWater"), row("E", "RIA E PM1", "transitionalBathingWater"), row("X", "OLD", end="2020-01-01"), row("Y", "GONE", evo="deletion"),
        row("Z", "FAR AWAY", lon="30.0"), row("N", "CANARIAS PM1", lon="-15.43212345678", lat="28.1")]


class ParseTest(unittest.TestCase):
    def test_keeps_alive_rows_in_spain_sorted_by_id(self):
        items, drop = src.parse(ROWS)
        self.assertEqual([i[0] for i in items], ["A", "B", "C", "D", "E", "N"])
        self.assertEqual(drop, {"source_rows": 9, "inactive": 2, "outside_spain": 1})

    def test_name_falls_back_when_the_source_lost_a_character(self):
        items = {i[0]: i for i in src.parse(ROWS)[0]}
        self.assertEqual(items["C"][1], "PLAYA DE CAVAIO PM1")
        self.assertEqual(items["B"][1], "PLAYA B PM1")  # text kept as given, suffix included

    def test_types_and_rounding(self):
        items = {i[0]: i for i in src.parse(ROWS)[0]}
        self.assertEqual([items[k][4] for k in "BADE"], ["costa", "rio", "lago", "transicion"])
        self.assertEqual((items["N"][2], items["N"][3]), (-15.43212, 28.1))

    def test_unknown_type_is_an_error(self):
        with self.assertRaises(ValueError):
            src.parse([row("Q", "X", "otherWater")])


class CheckTest(unittest.TestCase):
    def doc(self):
        d = build.build_doc({"date": "2026-12-08", "year": 2025, "dropped": {"source_rows": 9, "inactive": 2, "outside_spain": 1}, "items": src.parse(ROWS)[0]})
        return d

    def test_meta_and_format(self):
        d = self.doc()
        self.assertEqual(d["meta"]["counts"]["total"], 6)
        self.assertEqual(d["items"][0], ["A", "RIO A PM2", -3.5, 40.2, 1])
        self.assertIn("Ley 37/2007", d["meta"]["license"])
        self.assertIn("Náyade", d["meta"]["attribution"])
        self.assertNotIn("\u2014", json.dumps(d, ensure_ascii=False))

    def test_small_file_fails_only_the_count(self):
        out = build.check_doc(self.doc(), 5_000, 6)
        self.assertEqual([m.split()[0] for lv, m in out if lv == "FAIL"], ["6"])

    def test_bad_items_and_mismatches_fail(self):
        d = self.doc()
        d["items"] += [["A", "DUP", -3.0, 40.0, 0], ["Q", "", -3.0, 40.0, 0], ["R", "OUT", 20.0, 40.0, 0], ["S", "T", -3.0, 40.0, 9]]
        fails = [m for lv, m in build.check_doc(d, 999_999, 6) if lv == "FAIL"]
        self.assertTrue(any("bad:" in m for m in fails))
        self.assertTrue(any("duplicate" in m for m in fails))
        self.assertTrue(any("interim kept" in m for m in fails))
        self.assertTrue(any("kB" in m for m in fails))


class RealDataTest(unittest.TestCase):
    @unittest.skipUnless(ZIP.exists(), "raw zip not present")
    def test_real_zip(self):
        with zipfile.ZipFile(ZIP) as z:
            rows = read_dbf_all(z.open(src.MEMBER))
        items, drop = src.parse(rows)
        self.assertEqual(drop["source_rows"], 2304)
        self.assertEqual(len(items), 2296)
        self.assertEqual(drop["outside_spain"], 0)
        self.assertEqual(len({i[0] for i in items}), 2296)
        self.assertFalse(any("?" in i[1] for i in items))


class CommittedFileTest(unittest.TestCase):
    def test_committed_file_passes_its_own_check(self):
        p = ROOT / "web" / "data" / "aguas_bano.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual([m for lv, m in build.check_doc(d, p.stat().st_size) if lv != "PASS"], [])
        self.assertEqual(d["meta"]["counts"]["total"], len(d["items"]))
        self.assertEqual({i[4] for i in d["items"]}, {0, 1, 2, 3})


if __name__ == "__main__":
    unittest.main()

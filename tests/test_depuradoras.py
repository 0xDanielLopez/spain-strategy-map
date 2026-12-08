"""Treatment plants (MITECO questionnaire 2023): .shp point parsing, parse rules, depuradoras.json checks, the committed file and the real zip when present."""

import io
import json
import struct
import unittest
import zipfile
from pathlib import Path

from pipeline.build import depuradoras as build
from pipeline.core.shapefile import read_dbf_all, read_points
from pipeline.sources import miterd_edar as src

ROOT = Path(__file__).resolve().parent.parent
ZIP = ROOT / "data" / "raw" / "miterd_edar" / src.RAW_FILE


def shp(points):
    body = b""
    for n, p in enumerate(points, 1):
        content = struct.pack("<i", 0) if p is None else struct.pack("<idd", 1, *p)
        body += struct.pack(">ii", n, len(content) // 2) + content
    head = struct.pack(">i", 9994) + b"\0" * 20 + struct.pack(">i", (100 + len(body)) // 2) + struct.pack("<ii", 1000, 1) + b"\0" * 64
    return head + body


def row(code, name="PLANTA", state="1", load="1000", capa="2000", prim="true", sec="false", oth="false", nr="false", pr="false", bad="false", size="2.000-10.000 h.e."):
    return {"uwwState": state, "uwwCode": code, "uwwName": name, "uwwLoadEn": load, "uwwCapaci": capa, "uwwPrimaT": prim, "uwwSeconT": sec, "uwwOtherT": oth,
            "uwwNRemov": nr, "uwwPRemov": pr, "uwwBadPf": bad, "Leyenda": size}


ROWS = [row("C"), row("A", sec="true", bad="true"), row("B", sec="true", pr="true", bad=""), row("D", prim="false", capa=""), row("E", state="0"), row("F"), row("G", oth="true")]
PTS = [(-3.5, 40.2), (-8.1, 42.0), (-15.4, 28.1), (0.5, 39.0), (-3.0, 40.0), (30.0, 40.0), (2.0, 41.0)]


class ShpTest(unittest.TestCase):
    def test_read_points_in_order_with_null_shapes(self):
        self.assertEqual(read_points(io.BytesIO(shp([(1.5, 2.5), None, (-3.25, 40.0)]))), [(1.5, 2.5), None, (-3.25, 40.0)])

    def test_not_a_point_shapefile(self):
        with self.assertRaises(ValueError):
            read_points(io.BytesIO(b"\0" * 120))


class ParseTest(unittest.TestCase):
    def test_rules(self):
        items, drop = src.parse(ROWS, PTS)
        self.assertEqual([i[0] for i in items], ["A", "B", "C", "D", "G"])
        self.assertEqual(drop["source_rows"], 7)
        self.assertEqual((drop["inactive"], drop["outside_spain"], drop["state"]), (1, 1, {"1": 6, "0": 1}))
        m = {i[0]: i for i in items}
        self.assertEqual([m[k][7] for k in "ABCDG"], ["secundario", "mas_riguroso", "primario", None, "mas_riguroso"])
        self.assertEqual([m[k][8] for k in "ABC"], [True, None, False])
        self.assertEqual((m["D"][4], m["D"][5]), (1000, None))
        self.assertEqual(m["A"][:4], ["A", "PLANTA", -8.1, 42.0])

    def test_mismatched_counts_and_unknown_size_fail(self):
        with self.assertRaises(ValueError):
            src.parse(ROWS, PTS[:-1])
        with self.assertRaises(ValueError):
            src.parse([row("Q", size="otra")], [(-3.0, 40.0)])


class CheckTest(unittest.TestCase):
    def doc(self):
        return build.build_doc({"date": "2026-12-08", "year": 2023, "dropped": {"source_rows": 7, "inactive": 1, "outside_spain": 1}, "items": src.parse(ROWS, PTS)[0]})

    def test_meta_and_format(self):
        d = self.doc()
        c = d["meta"]["counts"]
        self.assertEqual((c["total"], c["bad"], c["treatment"]["none"]), (5, {"true": 1, "false": 3, "null": 1}, 1))
        self.assertEqual(d["items"][0], ["A", "PLANTA", -8.1, 42.0, 1000, 2000, 1, 1, True])
        self.assertIn("Directiva 91/271/CEE", d["meta"]["attribution"])
        self.assertNotIn("\u2014", json.dumps(d, ensure_ascii=False))

    def test_small_file_fails_only_the_count(self):
        out = build.check_doc(self.doc(), 5_000, 5)
        self.assertEqual([m.split()[0] for lv, m in out if lv == "FAIL"], ["5"])

    def test_bad_items_and_mismatches_fail(self):
        d = self.doc()
        d["items"] += [["A", "DUP", -3.0, 40.0, 1, 1, 0, 0, None], ["Q", "", -3.0, 40.0, 1, 1, 0, 0, None], ["R", "OUT", 20.0, 40.0, 1, 1, 0, 0, None],
                       ["S", "T", -3.0, 40.0, 1, 1, 9, 0, None], ["U", "T", -3.0, 40.0, 1, 1, 0, 7, None], ["V", "T", -3.0, 40.0, 1, 1, 0, 0, "true"]]
        fails = [m for lv, m in build.check_doc(d, 999_999, 5) if lv == "FAIL"]
        self.assertTrue(any("bad:" in m for m in fails))
        self.assertTrue(any("duplicate" in m for m in fails))
        self.assertTrue(any("interim kept" in m for m in fails))
        self.assertTrue(any("kB" in m for m in fails))


class RealDataTest(unittest.TestCase):
    @unittest.skipUnless(ZIP.exists(), "raw zip not present")
    def test_real_zip(self):
        with zipfile.ZipFile(ZIP) as z:
            rows = read_dbf_all(z.open(src.BASE + ".dbf"))
            pts = read_points(z.open(src.BASE + ".shp"))
        self.assertEqual((len(rows), len(pts)), (2357, 2357))
        self.assertTrue(all(p and -18.5 < p[0] < 4.5 and 27.5 < p[1] < 44 for p in pts))
        self.assertEqual(pts[0], (-0.635839, 38.425654))  # AGOST, the first row of the DBF
        items, drop = src.parse(rows, pts)
        self.assertEqual((len(items), drop["state"], drop["outside_spain"], drop["sin_depuradora"]), (2139, {"1": 2322, "0": 35}, 0, 183))
        self.assertEqual(len({i[0] for i in items}), 2139)
        self.assertFalse(any(i[6] == "Sistemas de colectores sin depuradora" for i in items))


class CommittedFileTest(unittest.TestCase):
    def test_committed_file_passes_its_own_check(self):
        p = ROOT / "web" / "data" / "depuradoras.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual([m for lv, m in build.check_doc(d, p.stat().st_size) if lv != "PASS"], [])
        self.assertEqual(d["meta"]["counts"]["total"], len(d["items"]))
        self.assertEqual({i[7] for i in d["items"]}, {0, 1, 2})  # the rows without a treatment were the agglomerations without a plant


if __name__ == "__main__":
    unittest.main()

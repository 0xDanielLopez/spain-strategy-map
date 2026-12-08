"""capas.json: the counts of the layers of the "Capas" panel, counted with the filter the page uses, and the committed file."""
import json
import unittest
from pathlib import Path

from pipeline.build import capas

WEB = Path(__file__).resolve().parent.parent / "web"
SIMPLE = {"points": {"airports": [1, 2], "ports": [1], "heritage": [1, 2, 3]}}
RES = {"types": [{"id": "gas"}], "items": [{"type": "gas", "x": 1, "y": 2}, {"type": "gas", "x": None, "y": 2}, {"type": "other", "x": 1, "y": 2}]}
NUC = {"items": [{"x": 1, "y": 1}, {"x": 2}]}
HOS = {"items": [{"x": 1, "y": 1}, {"x": 2, "y": 2}, {"x": 3, "y": 3}]}
EST = {"items": [["a", 1, 2, 1, []]] * 4}


class CountTest(unittest.TestCase):
    def test_counts_use_the_filter_of_the_page(self):
        c = capas.count_layers(SIMPLE, RES, NUC, HOS, EST)
        self.assertEqual([c[k]["count"] for k in ("airports", "ports", "heritage", "energy", "nuclear", "hospitals", "stations")], [2, 1, 3, 1, 1, 3, 4])

    def test_live_and_daily_layers_have_no_number(self):
        c = capas.count_layers(SIMPLE, RES, NUC, HOS, EST)
        self.assertEqual(c["trains"], {"live": True})
        self.assertEqual(c["planes"], {"live": True})
        self.assertEqual(c["quakes"], {"live": True})
        self.assertEqual(c["gdacs"], {"live": True})
        self.assertEqual(c["fires"], {"live": True})
        self.assertEqual(c["traffic"], {"live": True})
        self.assertEqual(c["fuel"], {})
        self.assertNotIn("count", c["chargers"])  # no recarga.json given: no number
        self.assertEqual(c["weather"], {})
        self.assertEqual(c["aire"], {})

    def test_chargers_and_radars_count_their_items(self):
        c = capas.count_layers(SIMPLE, RES, NUC, HOS, EST, {"items": [1, 2]}, {"items": [1, 2, 3]})
        self.assertEqual((c["radars"], c["chargers"]), ({"count": 2}, {"count": 3}))
        self.assertEqual(len(capas.KEYS), 20)

    def test_check_flags_a_stale_or_invented_count(self):
        want = capas.count_layers(SIMPLE, RES, NUC, HOS, EST)
        doc = capas.build_doc(json.loads(json.dumps(want)))
        self.assertTrue(all(lv == "PASS" for lv, _ in capas.check_doc(doc, want, 400)))
        doc["layers"]["hospitals"]["count"] = 99
        self.assertIn("FAIL", [lv for lv, _ in capas.check_doc(doc, want, 400)])
        doc["layers"]["hospitals"]["count"] = 0
        self.assertIn("FAIL", [lv for lv, _ in capas.check_doc(doc, want, 400)])


class FileTest(unittest.TestCase):
    def test_committed_file_matches_the_layer_files(self):
        load = lambda n: json.loads((WEB / "data" / n).read_text(encoding="utf-8"))
        doc = load("capas.json")
        self.assertEqual(doc["layers"], capas.count_layers(*[load(n) for n in capas.REQUIRES]))

    def test_the_page_lists_the_same_layers(self):
        js = (WEB / "home" / "home.js").read_text(encoding="utf-8")
        line = next(l for l in js.splitlines() if l.startswith("const LAYER_KEYS = ["))
        keys = [k.strip(" '") for k in line.split("[", 1)[1].split("]", 1)[0].split(",")]
        self.assertEqual(sorted(keys), sorted(capas.KEYS))


if __name__ == "__main__":
    unittest.main()

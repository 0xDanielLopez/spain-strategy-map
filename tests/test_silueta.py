"""silueta/<province>.json: the path format, the area of a ring, the official area, files per province, notice and the card that reads them."""
import json
import re
import unittest
from pathlib import Path

from pipeline.build import silueta

WEB = Path(__file__).resolve().parent.parent / "web"
RING = re.compile(r"M(-?\d+) (-?\d+)l([^z]*)z")


def rings_of(path):
    out = []
    for m in RING.finditer(path):
        x, y = int(m[1]), int(m[2])
        pts, n = [(x, y)], list(map(int, m[3].split(" ")))
        for i in range(0, len(n) - 1, 2):
            x, y = x + n[i], y + n[i + 1]
            pts.append((x, y))
        out.append(pts)
    return out


def area_km2(path):
    return abs(sum(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1])) / 2 for r in rings_of(path))) / 1e4


class RingPath(unittest.TestCase):
    def test_square_of_two_km_is_four_km2_in_units_of_a_hundredth_km(self):
        sq = [(10.0, 20.0), (12.0, 20.0), (12.0, 22.0), (10.0, 22.0), (10.0, 20.0)]
        p = silueta.ring_path([sq])
        self.assertEqual(p, "M1000 2000l200 0 0 200 -200 0z")
        self.assertAlmostEqual(area_km2(p), 4.0)

    def test_biggest_ring_first_tiny_parts_dropped_and_hole_subtracts(self):
        big = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        hole = [(4.0, 4.0), (6.0, 4.0), (6.0, 6.0), (4.0, 6.0)]
        speck = [(20.0, 20.0), (20.01, 20.0), (20.01, 20.01), (20.0, 20.01)]
        island = [(30.0, 0.0), (31.0, 0.0), (31.0, 1.0), (30.0, 1.0)]
        p = silueta.ring_path([island, speck, hole, big])
        rs = rings_of(p)
        self.assertEqual(len(rs), 3)  # the speck is gone
        self.assertEqual(rs[0][0], (0, 0))  # the biggest first
        # the rings are not re-oriented: the hole keeps its own sign only if the source says so, the browser fills them with the even-odd rule
        self.assertAlmostEqual(sum(abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1])) / 2) for r in rs) / 1e4, 100 + 4 + 1)

    def test_collapsed_main_ring_stays_visible(self):
        p = silueta.ring_path([[(5.0, 5.0), (5.001, 5.0), (5.0, 5.001)]])
        self.assertTrue(RING.match(p))
        self.assertEqual(len(rings_of(p)[0]), 3)

    def test_simplification_keeps_corners_and_drops_collinear_points(self):
        line = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0), (3.0, 3.0), (0.0, 3.0)]
        rs = rings_of(silueta.ring_path([line]))[0]
        self.assertNotIn((100, 0), rs)
        self.assertNotIn((200, 0), rs)
        self.assertIn((300, 0), rs)


class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = WEB / "data" / "silueta"
        cls.counties = json.loads((WEB / "data" / "counties.json").read_text(encoding="utf-8"))

    def test_one_file_per_province_and_an_index(self):
        files = sorted(p.stem for p in self.dir.glob("[0-9][0-9].json"))
        self.assertEqual(len(files), 52)
        idx = json.loads((self.dir / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(idx["provinces"]), files)
        self.assertIn("EuroGeographics", idx["notice"])

    def test_every_municipality_in_the_file_of_its_province_with_official_area(self):
        ci = {k: i for i, k in enumerate(self.counties["columns"])}
        land = {r[0]: r[ci["land_km2"]] for r in self.counties["rows"]}
        seen = set()
        for f in sorted(self.dir.glob("[0-9][0-9].json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            self.assertEqual(d["unit_km"], 0.01)
            self.assertIn("EuroGeographics", d["notice"])
            self.assertLess(f.stat().st_size, 200_000)
            for code, (km2, path) in d["m"].items():
                self.assertEqual(code[:2], f.stem)
                self.assertTrue(RING.match(path), code)
                if land.get(code):
                    self.assertAlmostEqual(km2, land[code], delta=0.01)  # the GISCO figure, 1 decimal
                seen.add(code)
        self.assertEqual(seen, set(land))

    def test_outline_area_close_to_the_official_one_for_real_municipalities(self):
        for code, tol in (("41091", 0.02), ("28079", 0.02), ("15030", 0.05), ("22084", 0.03), ("35016", 0.03), ("38038", 0.03)):
            d = json.loads((self.dir / f"{code[:2]}.json").read_text(encoding="utf-8"))
            km2, path = d["m"][code]
            self.assertAlmostEqual(area_km2(path) / km2, 1.0, delta=tol, msg=code)

    def test_no_long_dash_in_the_files(self):
        for f in self.dir.glob("*.json"):
            self.assertNotIn("\u2014", f.read_text(encoding="utf-8"))


class CardReadsThem(unittest.TestCase):
    JS = (WEB / "tarjeta" / "tarjeta.js").read_text(encoding="utf-8")
    HTML = (WEB / "tarjeta.html").read_text(encoding="utf-8")

    def test_card_fetches_only_its_province_with_its_own_version(self):
        self.assertIn("'../data/silueta/' + p + '.json?v=' + SIL_V", self.JS)
        self.assertIn("c.slice(0, 2)", self.JS)
        self.assertRegex(self.JS, r"const SIL_V = '\d+'")
        self.assertTrue((WEB / "data" / "silueta" / "41.json").is_file())

    def test_scale_bar_area_and_notice_are_drawn_and_png_waits_for_the_outline(self):
        self.assertIn("'Superficie ' + dec(R.km2, R.km2 < 0.1 ? 2 : 1)", self.JS)
        self.assertIn("' km'", self.JS)
        self.assertIn("EuroGeographics", self.JS)
        self.assertGreaterEqual(self.JS.count("await silReady(code)"), 2)  # download and share

    def test_script_version_bumped(self):
        self.assertIn("tarjeta/tarjeta.js?v=6&d=", self.HTML)


if __name__ == "__main__":
    unittest.main()

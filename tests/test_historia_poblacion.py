"""historia_poblacion: census parsing, TopoJSON decoding, the crosswalk to present-day codes and the output, on synthetic data."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import historia_poblacion as HP
from pipeline.core.geo import Shape
from pipeline.sources import mapspainhist_censos as M

HEAD = '"cod_ine","censo","municipio","prov","cod_ccaa","ccaa","PJ","hogares","pder","phec","pob_serie","no_munic"\n'


def row(code, year, pop, nm=0):
    return f'"{code}",{year},"Invented {code}","P","99","C",NA,10,{pop},NA,{pop},{nm}\n'


def write_csv(tmp, rows):
    p = Path(tmp) / "censos.csv"
    p.write_text(HEAD + "".join(rows), encoding="utf-8")
    return p


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


class Parse(unittest.TestCase):
    def test_figures_na_and_years(self):
        with tempfile.TemporaryDirectory() as t:
            p = write_csv(t, [row("42001", 1842, 5), row("42001", 1900, 100), row("42001", 1910, "NA"), row("42001", 2011, 7),
                              row("125000", 1900, "NA"), row("42002", 1900, 3)])
            out = M.parse_censos(p)
        self.assertEqual(sorted(out), M.CENSUS_YEARS)
        self.assertEqual(out[1900], {"42001": 100, "42002": 3})
        self.assertEqual(out[1910], {})  # NA is no figure
        self.assertEqual(out[2011], {"42001": 7})  # 1842 is not read and the 6-digit code with NA is fine

    def test_two_rows_one_figure_is_read_and_two_figures_raise(self):
        with tempfile.TemporaryDirectory() as t:
            p = write_csv(t, [row("35001", 1900, 50), row("35001", 1900, "NA")])
            self.assertEqual(M.parse_censos(p)[1900], {"35001": 50})
            p = write_csv(t, [row("35001", 1900, 50), row("35001", 1900, 60)])
            with self.assertRaises(ValueError):
                M.parse_censos(p)

    def test_bad_rows_raise(self):
        with tempfile.TemporaryDirectory() as t:
            for rows in ([row("125000", 1900, 5)], [row("42001", 1900, 5, nm=1)], [row("42001", 1900, -5)]):
                with self.assertRaises(ValueError):
                    M.parse_censos(write_csv(t, rows))
            (Path(t) / "bad.csv").write_text('"a","b"\n1,2\n')
            with self.assertRaises(ValueError):
                M.parse_censos(Path(t) / "bad.csv")


class Geometry(unittest.TestCase):
    def test_topojson_shared_and_reversed_arcs_and_no_munic(self):
        topo = {"arcs": [[[0, 0], [1, 0], [1, 1]], [[1, 1], [0, 1], [0, 0]], [[1, 0], [2, 0], [2, 1], [1, 1]]],
                "objects": {"map_muni_es_hist_1900": {"type": "GeometryCollection", "geometries": [
                    {"type": "Polygon", "arcs": [[0, 1]], "properties": {"cod_ine": "42001", "no_munic": 0}},
                    {"type": "MultiPolygon", "arcs": [[[2, -1 - 0 + 0]]], "properties": {"cod_ine": "42002", "no_munic": 0}},
                    {"type": "Polygon", "arcs": [[0, 1]], "properties": {"cod_ine": "53000", "no_munic": 1}}]}}}
        out = M.decode_topojson(topo, "map_muni_es_hist_1900")
        self.assertEqual(sorted(out), ["42001", "42002"])  # the non-municipal territory is left out
        self.assertEqual(out["42001"][0], [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)])
        self.assertEqual(out["42002"][0][:4], [(1, 0), (2, 0), (2, 1), (1, 1)])

    def test_sample_points_are_inside_even_with_a_hole_and_a_u_shape(self):
        ring_hole = Shape([box(0, 0, 10, 10), box(3, 3, 7, 7)])
        pts = M.sample_points(ring_hole)
        self.assertTrue(pts)
        self.assertTrue(all(ring_hole.contains(x, y) for x, y in pts))
        u = Shape([[(0, 0), (6, 0), (6, 6), (4, 6), (4, 2), (2, 2), (2, 6), (0, 6), (0, 0)]])
        pts = M.sample_points(u)
        self.assertTrue(pts and all(u.contains(x, y) for x, y in pts))

    def test_vote_same_province_first_then_any(self):
        tg = {"42001": Shape([box(0, 0, 2, 2)]), "09001": Shape([box(5, 0, 7, 2)])}
        idx = M.by_province(tg)
        self.assertEqual(M.vote([(1, 1), (1.5, 1.5), (6, 1)], idx, "42"), ("42001", 1.0))  # the point of the other province is not counted
        self.assertEqual(M.vote([(6, 1)], idx, "42"), ("09001", 1.0))  # a municipality that changed province
        self.assertEqual(M.vote([(50, 50)], idx, "42"), (None, 0.0))


def layer(**units):
    return {c: [box(*b)] for c, b in units.items()}


class Crosswalk(unittest.TestCase):
    def setUp(self):
        # present day: 42001 (A, top half), 42005 (C, bottom half: segregated from A), 42002 (B, right), 42007 (D, far away)
        self.current = {"42001": Shape([box(0, 1, 2, 2)]), "42005": Shape([box(0, 0, 2, 1)]), "42002": Shape([box(2, 0, 4, 2)]),
                        "42007": Shape([box(10, 0, 12, 2)])}
        l1900 = layer(**{"42001": (0, 0, 2, 2), "42003": (2, 0, 3, 2), "42004": (3, 0, 4, 2), "42006": (10, 0, 11, 1), "42008": (11, 0, 12, 1)})
        # 42003 and 42004 merged into 42002; 42006 and 42008 into 42007
        l2001 = layer(**{"42001": (0, 1, 2, 2), "42005": (0, 0, 2, 1), "42002": (2, 0, 4, 2), "42007": (10, 0, 12, 2)})
        self.layers = {1900: l1900, 2001: l2001}

    def pops(self, extra=None):
        p = {y: {} for y in M.CENSUS_YEARS}
        p[1900] = {"42001": 100, "42003": 10, "42004": 20, "42006": 5, "42008": 6}
        p[1910] = {"42001": 110, "42003": 11, "42004": 21}
        p[2001] = {"42001": 50, "42005": 60, "42002": 70, "42007": 9}
        p[2011] = dict(p[2001])
        for y, d in (extra or {}).items():
            p[y].update(d)
        return p

    def test_merged_codes_go_to_their_successor_and_divided_ones_stay_unmatched(self):
        to, parents = M.crosswalk(self.pops(), self.layers, self.current)
        self.assertEqual(to["42003"]["to"], "42002")
        self.assertEqual(to["42004"]["to"], "42002")
        self.assertEqual(to["42006"]["to"], "42007")  # 42006 and 42008 both lie inside 42007 of 2001
        self.assertEqual(sorted(to), ["42003", "42004", "42006", "42008"])
        # a code with no polygon at all
        to, _ = M.crosswalk(self.pops({1900: {"42099": 4}}), self.layers, self.current)
        self.assertEqual(to["42099"]["to"], None)
        self.assertIn("polígono", to["42099"]["why"])

    def test_divided_municipality_is_unmatched(self):
        layers = {1900: layer(**{"42010": (0.5, 0, 3.5, 2)}), 2001: self.layers[2001]}
        # 42010 lies half in 42001 and 42005 (x 0.5-2) and a third in 42002 (x 2-3.5): no 60 % winner
        to, _ = M.crosswalk(self.pops({1900: {"42010": 9}}), layers, self.current)
        self.assertIsNone(to["42010"]["to"])
        self.assertIn("varios", to["42010"]["why"])

    def test_two_step_successor_when_the_2001_code_is_not_present_day(self):
        # 42003 -> 42020 in the 2001 lines, and 42020 is not a present-day code: it lies inside the present-day 42002 (GISCO lines)
        layers = {1900: layer(**{"42003": (2, 0, 3, 2)}), 2001: layer(**{"42020": (2, 0, 4, 2), "42001": (0, 1, 2, 2)})}
        to, _ = M.crosswalk(self.pops({1900: {"42003": 5}}), layers, self.current)
        self.assertEqual(to["42003"], {"to": "42002", "share": 1.0})
        # 42020 split in two halves among present-day municipalities: no 60 % winner, unmatched
        cur = dict(self.current, **{"42030": Shape([box(2, 0, 3, 2)]), "42002": Shape([box(3, 0, 4, 2)])})
        layers = {1900: layer(**{"42003": (2, 0, 4, 2)}), 2001: layers[2001]}  # the same extent as 42020, so the direct vote splits too
        to, _ = M.crosswalk(self.pops({1900: {"42003": 5}}), layers, cur)
        self.assertIsNone(to["42003"]["to"])
        self.assertIn("sucesor", to["42003"]["why"])

    def test_a_municipality_recreated_after_2001_under_a_new_code_is_not_added_to_its_absorber(self):
        # 42040 was absorbed into 42001 in the 2001 lines, but today it is its own municipality 42041 (GISCO): it goes to 42041
        cur = dict(self.current, **{"42001": Shape([box(0, 1.5, 2, 2)]), "42041": Shape([box(0, 1, 2, 1.5)])})
        layers = {1900: layer(**{"42040": (0, 1, 2, 1.5)}), 2001: self.layers[2001]}
        to, parents = M.crosswalk(self.pops({1900: {"42040": 7}}), layers, cur)
        self.assertEqual(to["42040"]["to"], "42041")
        self.assertNotIn(1900, parents.get("42041", {}))  # its own figure exists: no "formaba parte de"

    def test_author_lines_need_a_stricter_share_than_gisco(self):
        # 42010 lies 70 % in 42002 and 30 % in 42001 of the 2001 lines: a divided municipality, not assigned to the bigger half
        layers = {1900: layer(**{"42010": (1.4, 0.5, 2.0, 1.5), "42001": (0, 1.5, 1, 2)}),
                  2001: layer(**{"42001": (0, 1, 2, 2), "42005": (0, 0, 2, 1), "42002": (2, 0, 4, 2), "42007": (10, 0, 12, 2)})}
        layers[1900]["42010"] = [box(1.4, 0.2, 2.6, 0.8), box(1.4, 1.2, 2.0, 1.8)]
        to, _ = M.crosswalk(self.pops({1900: {"42010": 9}}), layers, self.current)
        self.assertIsNone(to["42010"]["to"])

    def test_parent_of_a_municipality_absorbed_for_a_while(self):
        # 42002 has a polygon in 1900 and 2001 but none in 1960 (inside 42001 then), and no figure that census
        l1960 = layer(**{"42001": (0, 0, 4, 2)})
        layers = {1900: self.layers[1900], 1960: l1960, 2001: self.layers[2001]}
        pops = self.pops({1960: {"42001": 5}})
        _, parents = M.crosswalk(pops, layers, self.current)
        self.assertEqual(parents["42002"][1960], "42001")

    def test_parent_of_a_segregated_municipality(self):
        _, parents = M.crosswalk(self.pops(), self.layers, self.current)
        self.assertEqual(parents["42005"][1900], "42001")
        self.assertEqual(parents["42005"][1960], "42001")  # layer 1900 serves every census up to 2001
        self.assertNotIn(2001, parents["42005"])
        self.assertNotIn("42001", parents)  # it has a figure in 1900 and 1910; 1920-1991 have a polygon (the gap is only the figure)


def interim(pop=None, to=None, parents=None):
    p = {str(y): {} for y in M.CENSUS_YEARS}
    p["1900"] = {"42001": 100, "42003": 10, "42004": 20, "42099": 7}
    p["1930"] = {"42001": 120, "42003": 12}
    p["2011"] = {"42001": 50, "42005": 60, "42002": 70}
    p.update(pop or {})
    return {
        "years": M.CENSUS_YEARS, "pop": p,
        "to": to or {"42003": {"to": "42002", "share": 1.0}, "42004": {"to": "42002", "share": 1.0}, "42099": {"to": None, "share": 0.0, "why": "x"}},
        "parents": parents or {"42005": {"1900": "42001", "1930": "42001", "2011": "42001"}, "42002": {"1900": "42001"}},
    }


CURRENT = ["42001", "42002", "42005"]


class Assemble(unittest.TestCase):
    def test_sums_merged_keeps_null_and_counts_unmatched(self):
        a = HP.assemble(interim(), CURRENT)
        i1900, i1930 = 0, 3
        self.assertEqual(a["series"]["42002"][i1900], 30)  # 10 + 20 merged into it
        self.assertEqual(a["series"]["42002"][i1930], 12)
        self.assertEqual(a["series"]["42002"][11], 70)
        self.assertEqual(a["sumados"]["42002"][i1900], 2)
        self.assertNotIn("42001", a["sumados"])
        self.assertIsNone(a["series"]["42005"][i1900])  # not existing is null, never 0
        self.assertEqual(a["unmatched_pop"][i1900], 7)
        self.assertEqual(a["unmatched_codes"], ["42099"])
        self.assertEqual(a["source_total"][i1900], 137)
        self.assertEqual(a["assigned_total"][i1900] + a["unmatched_pop"][i1900], a["source_total"][i1900])

    def test_parent_notes_only_when_null_and_parent_has_a_figure(self):
        a = HP.assemble(interim(), CURRENT)
        self.assertEqual(a["parte_de"], {"42005": {"1900": "42001", "1930": "42001"}})  # 2011: has its own figure; 42002 in 1900: has figure

    def test_a_crosswalk_to_an_unknown_code_raises_and_so_do_other_years(self):
        with self.assertRaises(ValueError):
            HP.assemble(interim(to={"42003": {"to": "99999"}}), CURRENT)
        bad = interim()
        bad["years"] = M.CENSUS_YEARS[:-1]
        with self.assertRaises(ValueError):
            HP.assemble(bad, CURRENT)


def big_doc():
    codes = [f"{p:02d}{n:03d}" for p in range(1, 10) for n in range(1, 1000)]
    pop = {str(y): {c: 100 + i for c in codes} for i, y in enumerate(M.CENSUS_YEARS)}
    pop["1900"]["42099"] = 3
    it = {"years": M.CENSUS_YEARS, "pop": pop, "to": {"42099": {"to": None, "why": "x"}}, "parents": {}}
    return HP.build_doc(it, sorted(codes))


class CheckRules(unittest.TestCase):
    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "historia_poblacion.json").write_text(json.dumps(doc), encoding="utf-8")
            return HP.check(t)

    def fails(self, doc):
        return [m for lvl, m in self.run_check(doc) if lvl == "FAIL"]

    def test_clean_document_passes_and_meta_is_complete(self):
        doc = big_doc()
        self.assertEqual(self.fails(doc), [])
        m = doc["meta"]
        self.assertEqual(len(m["unmatched"]["share"]), 12)
        for word in ("Vall Prat", "10.5281/zenodo.23663208", "IGN", "INE", "Cambios"):
            self.assertIn(word, m["attribution"])
        self.assertIn("CC BY 4.0", m["license"])

    def test_rules_fail_on_bad_data(self):
        doc = big_doc()
        d = json.loads(json.dumps(doc))
        d["years"] = d["years"][:-1]
        self.assertTrue(self.fails(d))
        d = json.loads(json.dumps(doc))
        d["municipios"]["01001"] = d["municipios"]["01001"][:5]
        self.assertTrue(self.fails(d))
        d = json.loads(json.dumps(doc))
        d["municipios"]["01001"][2] = -4
        self.assertTrue(self.fails(d))
        d = json.loads(json.dumps(doc))
        for c in list(d["municipios"])[:900]:
            d["municipios"][c][3] = None  # coverage of 1930 falls under 94 % (and the totals no longer add up)
        self.assertTrue(any("1930" in m for m in self.fails(d)))
        d = json.loads(json.dumps(doc))
        d["meta"]["unmatched"]["share"][4] = 0.02
        self.assertTrue(any("unmatched" in m for m in self.fails(d)))
        d = json.loads(json.dumps(doc))
        d["municipios"]["01001"][0] += 1  # the series stop adding up to the totals
        self.assertTrue(any("add up" in m for m in self.fails(d)))
        d = json.loads(json.dumps(doc))
        d["parte_de"] = {"01001": {"1900": "01002"}}  # the municipality has a figure: not a valid note
        self.assertTrue(any("parte_de" in m for m in self.fails(d)))
        d = json.loads(json.dumps(doc))
        d["meta"]["attribution"] = "Origen: sin autor"
        self.assertTrue(any("attribution" in m or "author" in m for m in self.fails(d)))

    def test_missing_file_is_a_note(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(HP.check(t)[0][0], "NOTE")


if __name__ == "__main__":
    unittest.main()

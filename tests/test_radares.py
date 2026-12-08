"""DGT radars: DATEX II parsing (a synthetic file), radares.json checks, the committed file and the front-page wiring of the layer."""

import json
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from pipeline.build import radares as build
from pipeline.sources import dgt_radares as src

ROOT = Path(__file__).resolve().parent.parent

NS = 'xmlns="http://datex2.eu/schema/1_0/1_0" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'


def ref(rid, road, dist, direction=""):
    d = f"<directionNamed>{direction}</directionNamed>" if direction else ""
    return (f"<referencePoint><referencePointIdentifier>{rid}</referencePointIdentifier><roadNumber>{road}</roadNumber>"
            f"<directionRelative>positive</directionRelative><referencePointDistance>{dist}</referencePointDistance>"
            f"<referencePointExtension><ExtendedReferencePoint>{d}</ExtendedReferencePoint></referencePointExtension></referencePoint>")


def coords(lat, lon):
    return f"<pointCoordinates><latitude>{lat}</latitude><longitude>{lon}</longitude></pointCoordinates>"


def cabin(i, road, dist, lat, lon, direction=""):
    return (f'<predefinedLocation id="GUID_CABINACINEMOMETRO_{i}"><predefinedLocation xsi:type="Point"><tpegpointLocation>'
            f"<point>{coords(lat, lon)}</point></tpegpointLocation>{ref(i, road, dist, direction)}</predefinedLocation></predefinedLocation>")


def section(i, road, d1, d2, a, b, direction=""):
    return (f'<predefinedLocation id="GUID_CVM_{i}"><predefinedLocation xsi:type="Linear"><tpeglinearLocation>'
            f"<to>{coords(*a)}</to><from>{coords(*b)}</from></tpeglinearLocation><referencePointLinear>"
            f"<referencePointPrimaryLocation>{ref(i + '_ini', road, d1, direction)}</referencePointPrimaryLocation>"
            f"<referencePointSecondaryLocation>{ref(i + '_fin', road, d2, direction)}</referencePointSecondaryLocation>"
            f"</referencePointLinear></predefinedLocation></predefinedLocation>")


def doc_xml(cabins, sections):
    return ET.fromstring(f'<d2LogicalModel {NS}><payloadPublication><publicationTime>2025-12-18T09:56:52+01:00</publicationTime>'
                         f'<predefinedLocationSet id="GUID_Inventario_CinemometrosVelocidadMedia">{sections}</predefinedLocationSet>'
                         f'<predefinedLocationSet id="GUID_Inventario_CabinasCinemometro">{cabins}</predefinedLocationSet>'
                         "</payloadPublication></d2LogicalModel>")


XML = doc_xml(
    cabin("2", "A-2", "202330.0", 41.30326, -1.94488, "ZARAGOZA") + cabin("1", "A-1", "14560.0", 40.5248, -3.649)
    + cabin("3", "A-8", "5000.0", 43.4, -5.7, "A CORUÑA") + cabin("4", "A-9", "-1.0", 43.4, -5.7),
    section("7", "Z-40", "29700.0", "26600.0", (41.6192, -0.9496), (41.6088, -0.9157), "MADRID"))


class ParseTest(unittest.TestCase):
    def test_items_kinds_km_and_order(self):
        items = src.parse(XML)
        self.assertEqual([i[0] for i in items], ["A-1", "A-2", "A-8", "Z-40"])  # sorted by road; the cabin with no kilometre point is dropped
        self.assertEqual(items[0], ["A-1", -3.649, 40.5248, 0, 14.56, None, ""])
        self.assertEqual(items[1], ["A-2", -1.9449, 41.3033, 0, 202.33, None, "Zaragoza"])
        self.assertEqual(items[2][6], "A Coruña")
        z = items[3]
        self.assertEqual((z[3], z[4], z[5], z[6]), (1, 26.6, 29.7, "Madrid"))  # the two kilometre points in order
        self.assertAlmostEqual(z[1], -0.9327, places=3)  # the middle of the two ends
        self.assertAlmostEqual(z[2], 41.614, places=3)

    def test_provinces_of_the_coverage_note(self):
        xml = doc_xml(cabin("1", "A-1", "1000.0", 40.5, -3.6).replace("<ExtendedReferencePoint>", "<ExtendedReferencePoint><provinceINEIdentifier>08</provinceINEIdentifier>"), "")
        self.assertEqual(src.provinces(xml) & src.NOT_COVERED, {"8"})
        self.assertEqual(src.provinces(XML) & src.NOT_COVERED, set())

    def test_unknown_set_is_an_error(self):
        bad = ET.fromstring(f'<d2LogicalModel {NS}><predefinedLocationSet id="GUID_Otro"/></d2LogicalModel>')
        with self.assertRaises(ValueError):
            src.parse(bad)

    def test_title_case(self):
        self.assertEqual(src.title_case("ALCALÁ DE HENARES"), "Alcalá de Henares")
        self.assertEqual(src.title_case("A CORUÑA"), "A Coruña")
        self.assertEqual(src.title_case("Ya en minúsculas"), "Ya en minúsculas")
        self.assertEqual(src.title_case("VITORIA-GASTEIZ"), "Vitoria-Gasteiz")
        self.assertEqual(src.title_case("L'ALCÚDIA"), "L'Alcúdia")
        self.assertEqual(src.title_case(""), "")


class CheckTest(unittest.TestCase):
    def doc(self):
        return build.build_doc({"date": "2026-12-05", "published": "2025-12-18", "items": src.parse(XML)})

    def test_meta_counts_and_note(self):
        d = self.doc()
        self.assertEqual(d["meta"]["counts"], {"total": 4, "fixed": 3, "section": 1})
        self.assertIn("Cataluña", d["meta"]["note"])
        self.assertIn("País Vasco", d["meta"]["note"])

    def test_small_synthetic_file_fails_only_the_catalogue_size(self):
        out = build.check_doc(self.doc(), 5_000)
        self.assertEqual([m for lv, m in out if lv == "FAIL"][0][:2], "4 ")
        self.assertEqual([lv for lv, _ in out].count("FAIL"), 1)

    def test_bad_items_fail(self):
        d = self.doc()
        d["items"] += [["", -3.0, 40.0, 0, 1.0, None, ""], ["A-1", 20.0, 40.0, 0, 1.0, None, ""], ["A-1", -3.0, 40.0, 1, 5.0, 4.0, ""],
                       ["A-1", -3.0, 40.0, 0, 1.0, 2.0, ""]]
        out = build.check_doc(d, 5_000)
        self.assertTrue(any(lv == "FAIL" and "bad:" in m for lv, m in out))
        self.assertIn("FAIL", [lv for lv, m in build.check_doc(self.doc(), 999_999) if "kB" in m])


class CommittedFileTest(unittest.TestCase):
    def test_committed_file_passes_its_own_check(self):
        p = ROOT / "web" / "data" / "radares.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        out = build.check_doc(d, p.stat().st_size)
        self.assertEqual([m for lv, m in out if lv != "PASS"], [])
        self.assertGreater(len(d["items"]), 500)  # the canvas path of the layer
        self.assertTrue(any(i[3] == 1 for i in d["items"]) and any(i[3] == 0 for i in d["items"]))

    def test_few_cameras_in_the_boxes_of_cataluna_and_the_basque_country(self):
        # the DGT file has none there (process stops on their INE codes); the boxes also hold some Huesca, Navarra and Cantabria roads, so a few are expected
        d = json.loads((ROOT / "web" / "data" / "radares.json").read_text(encoding="utf-8"))
        boxes = [(0.5, 3.4, 40.5, 42.9), (-3.2, -1.7, 42.6, 43.5)]  # lon0, lon1, lat0, lat1
        inside = [i for i in d["items"] if any(b[0] < i[1] < b[1] and b[2] < i[2] < b[3] for b in boxes)]
        self.assertLess(len(inside), 15, "the coverage note says there are none: check the file before keeping it")


class FrontPageTest(unittest.TestCase):
    def test_layer_is_wired_in_home_js_and_the_version_moved(self):
        js = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
        for needle in ("radars: false", "'radars', 'bano', 'edar', 'quakes', 'gdacs', 'fires', 'aire', 'traffic'];", "radars: ['📸', 'Radares de la DGT', '']", "function setRadars", "function drawRadars",
                       "data/radares.json", "setRadars(on)", "radarsAttr()", "drawRadars();"):
            self.assertIn(needle, js)
        self.assertNotIn("\u2014", js)
        html = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
        self.assertRegex(html, r"home/home\.js\?v=(\d+)")
        self.assertGreaterEqual(int(re.search(r"home/home\.js\?v=(\d+)", html).group(1)), 80)


if __name__ == "__main__":
    unittest.main()

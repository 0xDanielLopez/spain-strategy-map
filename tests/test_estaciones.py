"""Renfe stations: GTFS parsing (a synthetic zip), the merge of the two feeds, estaciones.json checks, the committed file
and the front-page wiring of the layer."""

import importlib.util
import io
import json
import re
import unittest
import zipfile
from pathlib import Path

from pipeline.build import estaciones as build
from pipeline.sources import renfe_gtfs as src

ROOT = Path(__file__).resolve().parent.parent


def zip_of(files: dict) -> zipfile.ZipFile:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return zipfile.ZipFile(io.BytesIO(buf.getvalue()))


CER = zip_of({
    "stops.txt": "stop_id,stop_name,stop_lat,stop_lon,wheelchair_boarding\n10001,Aravaca,40.4484,-3.7889,1\n"
                 "17000,Madrid Chamartín,40.4711,-3.6829,1\n41001,Murcia,37.9847,-1.1288,1\n99999,Sin trenes,40.0,-3.0,1\n",
    "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n1038S1,10:00:00,10:00:00,10001,1\n"
                      "1038S1,10:10:00,10:10:00,17000,2\n4138S2,10:00:00,10:00:00,41001,1\n5138S3,10:00:00,10:00:00,17000,1\n",
})
LD = zip_of({
    "stops.txt": "stop_id,stop_code,stop_name,stop_desc,stop_lat,stop_lon\n17000,,Madrid Chamartín,,40.4711,-3.6829\n"
                 "60000,,Bilbao-Abando,,43.2610,-2.9266\n65000,,Marseille St Charles,,43.3034,5.3822\n",
    "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\nA1,9:10:00,9:10:00,17000,01\n"
                      "A1,9:23:00,9:31:00,60000,02\nA1,12:00:00,12:00:00,65000,03\n",
})


class ParseTest(unittest.TestCase):
    def test_stops_and_calls(self):
        stops = src.read_stops(CER)
        self.assertEqual(stops["10001"], ("Aravaca", -3.7889, 40.4484))
        calls = src.stop_calls(CER, True)
        self.assertEqual(calls["17000"], {"10", "51"})
        self.assertNotIn("99999", calls)  # a stop no train calls at is not a station
        self.assertEqual(src.stop_calls(LD, False)["60000"], set())

    def build(self):
        return src.build_stations(src.read_stops(CER), src.read_stops(LD), src.stop_calls(CER, True), src.stop_calls(LD, False))

    def test_merge_services_and_foreign_stop(self):
        nucleos, items = self.build()
        by = {s[0]: s for s in items}
        self.assertEqual(sorted(by), ["Aravaca", "Bilbao-Abando", "Madrid Chamartín", "Murcia"])  # Marseille is dropped, 99999 never called
        self.assertEqual(by["Aravaca"][3:], [0, [nucleos.index("Madrid")]])
        self.assertEqual(by["Bilbao-Abando"][3:], [1, []])
        cham = by["Madrid Chamartín"]
        self.assertEqual(cham[3], 1)
        self.assertEqual(cham[4], sorted([nucleos.index("Madrid"), nucleos.index("Barcelona")]))
        self.assertEqual(by["Murcia"][4], [nucleos.index("Murcia/Alicante")])

    def test_unknown_nucleus_is_an_error(self):
        with self.assertRaises(ValueError):
            src.build_stations({"1": ("A", -3.0, 40.0)}, {}, {"1": {"99"}}, {})

    def test_nucleos_equal_the_relay_tool(self):
        spec = importlib.util.spec_from_file_location("renfe_routes_tool", ROOT / "tools" / "renfe_routes.py")
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        self.assertEqual(src.NUCLEOS, tool.NUCLEOS)


class CheckTest(unittest.TestCase):
    def doc(self):
        nucleos, items = ParseTest.build(ParseTest())
        return build.build_doc({"date": "2026-12-05", "nucleos": nucleos, "stations": items})

    def levels(self, doc, size=50_000):
        return [lv for lv, _ in build.check_doc(doc, size)]

    def test_meta_counts(self):
        d = self.doc()
        self.assertEqual(d["meta"]["counts"], {"stations": 4, "cercanias": 3, "ld": 2})
        self.assertEqual(d["meta"]["license"], "CC BY 4.0")

    def test_small_synthetic_file_fails_the_size_of_the_catalogue_only(self):
        lv = self.levels(self.doc())
        self.assertEqual(lv.count("FAIL"), 1)  # fewer than 1000 stations

    def test_bad_items_fail(self):
        d = self.doc()
        d["items"].append(["Canarias", -15.4, 28.1, 1, []])
        d["items"].append(["Sin servicio", -3.0, 40.0, 0, []])
        d["items"].append(["Indice malo", -3.0, 40.0, 0, [99]])
        out = build.check_doc(d, 50_000)
        self.assertTrue(any(lv == "FAIL" and "bad:" in m for lv, m in out))
        self.assertIn("FAIL", [lv for lv, m in build.check_doc(self.doc(), 999_999) if "kB" in m])


class FrontierTest(unittest.TestCase):
    FOREIGN = [("Avignon TGV", 4.785813, 43.921938), ("Nimes", 4.365845, 43.832291), ("Montpellier Saint-Roch", 3.880491, 43.604852),
               ("Narbonne", 3.005716, 43.190253), ("Perpignan", 2.880381, 42.696421), ("Cerbere", 3.16314935, 42.441664),
               ("La Tor de Querol-Enveig", 1.90438312, 42.4590288), ("Porto Campanha", -8.58544, 41.1489), ("Barcelos", -8.60907, 41.53673),
               ("Nine", -8.54513, 41.45534), ("Viana do Castelo", -8.83134, 41.69517), ("Valenca do Minho", -8.639745, 42.024734)]
    SPANISH = [("Irun", -1.7916, 43.3385), ("Portbou", 3.1527, 42.4288), ("Puigcerda", 1.92458355, 42.4296256), ("Tui", -8.6476, 42.0489),
               ("Caldelas", -8.566343, 42.055813), ("Arbo", -8.300247, 42.107058), ("Girona", 2.8161, 41.9793), ("Vigo-Guixar", -8.7146089, 42.2392656),
               ("Badajoz", -6.981753, 38.890696), ("Madrid-Atocha", -3.6894391, 40.4066191)]

    def test_foreign_stations_are_out(self):
        for name, lon, lat in self.FOREIGN:
            self.assertFalse(src.in_spain(lon, lat), name)

    def test_border_stations_of_spain_stay(self):
        for name, lon, lat in self.SPANISH:
            self.assertTrue(src.in_spain(lon, lat), name)

    def test_build_drops_foreign_stops(self):
        stops = {"87814": ("Avignon TGV", 4.785813, 43.921938), "94346": ("Porto Campanha", -8.58544, 41.1489), "17000": ("Madrid Chamartín", -3.6829, 40.4711)}
        _, items = src.build_stations({}, stops, {}, {k: set() for k in stops})
        self.assertEqual([i[0] for i in items], ["Madrid Chamartín"])

    def test_check_fails_for_a_foreign_station(self):
        d = CheckTest().doc()
        d["items"].append(["Avignon TGV", 4.7858, 43.9219, 1, []])
        d["items"].append(["Valença do Minho", -8.6397, 42.0247, 1, []])
        out = build.check_doc(d, 50_000)
        self.assertTrue(any(lv == "FAIL" and "Avignon TGV" in m and "Valença do Minho" in m for lv, m in out))

    def test_committed_file_has_no_foreign_station(self):
        d = json.loads((ROOT / "web" / "data" / "estaciones.json").read_text(encoding="utf-8"))
        names = {s[0] for s in d["items"]}
        for n in ("Avignon TGV", "Perpignan", "Nimes", "Narbonne", "Montpellier Saint-Roch", "La Tor de Querol-Enveig", "Cerbère", "Barcelos", "Nine"):
            self.assertNotIn(n, names)
        self.assertEqual(d["meta"]["counts"]["stations"], len(d["items"]))


class CommittedFileTest(unittest.TestCase):
    def test_committed_file_passes_its_own_check(self):
        p = ROOT / "web" / "data" / "estaciones.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        out = build.check_doc(d, p.stat().st_size)
        self.assertEqual([m for lv, m in out if lv != "PASS"], [])
        names = {s[0] for s in d["items"]}
        for n in ("Zaragoza Delicias", "Madrid-Atocha Cercanías"):
            self.assertIn(n, names)
        self.assertGreater(len(d["items"]), 500)  # the canvas path of the layer


class FrontPageTest(unittest.TestCase):
    def test_layer_is_wired_in_home_js_and_the_version_moved(self):
        js = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
        for needle in ("stations: false", "'stations', 'radars', 'bano', 'edar', 'quakes', 'gdacs', 'fires', 'aire', 'traffic'];", "stations: ['🚉', 'Estaciones de tren', '']", "function setStations", "function drawStations",
                       "data/estaciones.json", "setStations(on)", "stationsAttr()"):
            self.assertIn(needle, js)
        self.assertNotIn("—", js)
        html = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
        self.assertRegex(html, r"home/home\.js\?v=(\d+)")
        self.assertGreaterEqual(int(re.search(r"home/home\.js\?v=(\d+)", html).group(1)), 79)


if __name__ == "__main__":
    unittest.main()

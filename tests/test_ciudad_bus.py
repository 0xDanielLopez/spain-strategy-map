"""TUSSAM bus section of the city page: parsing with rows copied verbatim from the real GTFS (tests/fixtures/nap_tussam), builder shape,
page wiring and the API key rules. Public repo: no em dash and no forbidden word written literally."""

import csv
import inspect
import json
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from pipeline.build import ciudad, ciudad_bus
from pipeline.sources import nap_tussam

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "nap_tussam"
WEB = ROOT / "web"


def table(name):
    with open(FIX / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def interim():
    return nap_tussam.parse(table("routes.txt"), table("trips.txt"), table("stops.txt"), table("calendar.txt"), table("stop_times.txt"), table("feed_info.txt"))


class DayKindTest(unittest.TestCase):
    def test_real_calendar_rows(self):
        kinds = {r["service_id"]: nap_tussam.day_kind(r) for r in table("calendar.txt")}
        self.assertEqual(kinds, {"INVFES40": "fes", "INVLAB40": "lab", "INVSAB40": "sab", "INVVIE40": "vie"})

    def test_unknown_pattern_is_none(self):
        self.assertIsNone(nap_tussam.day_kind({"monday": "1", "sunday": "1"}))


class ParseTest(unittest.TestCase):
    def test_routes_trips_and_feed(self):
        d = interim()
        self.assertEqual([r["short"] for r in d["routes"]], ["01", "T1", "C1", "EA"])
        r = d["routes"][0]
        self.assertEqual((r["long"], r["type"]), ("Plg. Norte H. Virgen del Rocio", 3))
        self.assertEqual(sum(r["trips"].values()), sum(1 for t in table("trips.txt") if t["route_id"] == "1"))
        self.assertEqual(d["routes"][1]["type"], 0)  # the tram
        self.assertEqual(d["feed"], {"start": "20260928", "end": "20270117", "publisher": "Transportes Urbanos de Sevilla S.A.M."})

    def test_first_departure_and_path(self):
        d = interim()
        r = d["routes"][0]
        lab = [t["trip_id"] for t in table("trips.txt") if t["route_id"] == "1" and t["service_id"] == "INVLAB40"]
        starts = [min((s for s in table("stop_times.txt") if s["trip_id"] == i), key=lambda s: int(s["stop_sequence"]))["departure_time"] for i in lab]
        m = min(int(t[:2]) * 60 + int(t[3:5]) for t in starts)
        self.assertEqual(r["first"], m)
        self.assertTrue(all(2 <= len(p) <= 4 for p in r["dirs"]))  # the fixture keeps at most 4 stops per trip
        self.assertTrue(all(s in d["stops"] for p in r["dirs"] for s in p))
        self.assertEqual(len(d["stops"]["59"]), 3)  # name, lon, lat

    def test_zip_reader_matches_tables(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "TUSSAM.zip"
            with zipfile.ZipFile(p, "w") as z:
                for f in FIX.glob("*.txt"):
                    z.write(f, f.name)
            self.assertEqual(nap_tussam.parse_zip(p), interim())
            with zipfile.ZipFile(p, "w") as z:
                z.write(FIX / "routes.txt", "routes.txt")
            with self.assertRaises(ValueError):
                nap_tussam.parse_zip(p)


class BuilderTest(unittest.TestCase):
    def doc(self):
        return ciudad_bus.build_doc("41091", interim(), lambda lon, lat: ((lon + 6.0) * 10, (lat - 37.0) * 10), "2026-12-10")

    def test_shape(self):
        d = self.doc()
        self.assertEqual([l["short"] for l in d["lines"]], sorted((l["short"] for l in d["lines"]), key=lambda s: -next(x["wk"] for x in d["lines"] if x["short"] == s)))
        self.assertEqual({l["family"] for l in d["lines"]}, {"linea", "tranvia", "circular", "especial"})
        for l in d["lines"]:
            self.assertRegex(l["first"], r"^\d\d:\d\d$")
            self.assertTrue(all(0 <= i < len(d["stops"]) for p in l["dirs"] for i in p))
            self.assertTrue(all(l["short"] in d["stops"][i][3] for p in l["dirs"] for i in p))
        self.assertEqual(d["meta"]["attribution"], "TUSSAM, vía Punto de Acceso Nacional de Transporte Multimodal")
        # the LDA licence of the NAP asks for MITRAMS as the source, "datos explotados" and "Powered by MITRAMS" with a link
        self.assertEqual(d["meta"]["license_url"], "https://nap.transportes.gob.es/licencia-datos")
        self.assertEqual((d["meta"]["powered"], d["meta"]["powered_url"]), ("Powered by MITRAMS", "https://www.transportes.gob.es/"))
        js = (WEB / "ciudad" / "ciudad.js").read_text(encoding="utf-8")
        self.assertIn("datos explotados", js)
        self.assertIn("M.powered_url", js)
        self.assertEqual((d["meta"]["feed_start"], d["meta"]["feed_end"]), ("20260928", "20270117"))

    def test_family_rules(self):
        self.assertEqual([ciudad_bus.family("C3", 3), ciudad_bus.family("27", 3), ciudad_bus.family("EA", 3), ciudad_bus.family("T1", 0)],
                         ["circular", "linea", "especial", "tranvia"])
        self.assertEqual(ciudad_bus.hhmm(25 * 60 + 5), "01:05")

    def test_check_flags_a_stop_outside_the_box_and_an_em_dash(self):
        d = self.doc()
        res = dict((m.split(":")[1], lv) for lv, m in ciudad_bus.check_doc(d, {"bbox": [0, 0, 1, 1]}))
        self.assertIn("FAIL", [lv for lv, m in ciudad_bus.check_doc(d, {"bbox": [90, 90, 91, 91]}) if "inside the city box" in m])
        d["lines"][0]["long"] += "\u2014"
        self.assertIn("FAIL", [lv for lv, m in ciudad_bus.check_doc(d, None) if "em dash" in m])
        self.assertTrue(res)

    def test_index_points_at_the_bus_file(self):
        self.assertEqual(ciudad.BUS_CITIES, ["41091"])
        ix = json.loads((WEB / "data" / "ciudad" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(ix["cities"][0]["bus"], "41091-bus.json")

    def test_built_file_if_present(self):
        p = WEB / "data" / "ciudad" / "41091-bus.json"
        if p.exists():
            res = ciudad_bus.check(WEB / "data")
            self.assertFalse([m for lv, m in res if lv == "FAIL"])


class KeyTest(unittest.TestCase):
    SRC = inspect.getsource(nap_tussam)

    def test_key_comes_from_the_environment_only(self):
        self.assertIn('os.environ.get(ENV_KEY', self.SRC)
        self.assertEqual(nap_tussam.ENV_KEY, "NAP_API_KEY")
        self.assertNotRegex(self.SRC, r"[A-Za-z0-9]{32,}")  # no key-like literal
        self.assertNotIn("print(", self.SRC)
        self.assertNotRegex(self.SRC, r"(?i)logging|logger")

    def test_missing_key_is_a_clear_error(self):
        import os
        old = os.environ.pop("NAP_API_KEY", None)
        try:
            with self.assertRaisesRegex(RuntimeError, "NAP_API_KEY is not set"):
                nap_tussam.api_get("/conjunto-dato/1369")
        finally:
            if old is not None:
                os.environ["NAP_API_KEY"] = old

    def test_download_link_and_file_choice(self):
        self.assertEqual(nap_tussam.download_link({"data": "{'enlaceDescarga': 'https://example.org/x.zip'}"}), "https://example.org/x.zip")
        self.assertEqual(nap_tussam.download_link({"data": {"enlaceDescarga": "https://example.org/y.zip"}}), "https://example.org/y.zip")
        self.assertEqual(nap_tussam.gtfs_file_id({"ficheros": [{"id": 9, "nombre": "TUSSAM GTFS"}]}), 9)
        self.assertEqual(nap_tussam.gtfs_file_id({}), nap_tussam.FALLBACK_FILE_ID)

    def test_the_raw_folder_is_ignored_and_the_source_is_registered(self):
        from pipeline.sources import BY_ID
        self.assertIn("nap_tussam", BY_ID)
        self.assertIn("data/raw", (ROOT / ".gitignore").read_text(encoding="utf-8"))


class PageTest(unittest.TestCase):
    HTML = (WEB / "ciudad.html").read_text(encoding="utf-8")
    JS = (WEB / "ciudad" / "ciudad.js").read_text(encoding="utf-8")
    CSS = (WEB / "ciudad" / "ciudad.css").read_text(encoding="utf-8")

    def test_section_and_nav(self):
        self.assertRegex(self.HTML, r'<section class="blk alt" id="autobus"[^>]*\bhidden>')
        self.assertIn('<a href="#autobus" id="tnav-bus" hidden>Autobús</a>', self.HTML)
        order = [self.HTML.index(f'id="{i}"') for i in ("movilidad", "autobus", "turismo")]
        self.assertEqual(order, sorted(order))
        self.assertIn("5 &middot; Vivienda turística", self.HTML)
        self.assertIn("4 &middot; Líneas de autobús", self.HTML)
        for i in ("bus-list", "map4", "legend4", "card-bus", "src-bus", "note-bus"):
            self.assertIn(f'id="{i}"', self.HTML)

    def test_hidden_without_data_and_no_request(self):
        self.assertIn("const bf = ix.cities.find((c) => c.code === CODE).bus;", self.JS)
        self.assertIn("if (bf) {", self.JS)
        self.assertIn("if (!BUS || !BUS.lines.length)", self.JS)
        self.assertIn("'4 &middot; Vivienda turística'", self.JS)
        self.assertIn("$('autobus').hidden = false", self.JS)

    def test_default_line_and_versions(self):
        self.assertIn("l.wk > a.wk", self.JS)
        self.assertRegex(self.HTML, r"ciudad/ciudad\.css\?v=7")
        self.assertRegex(self.HTML, r"ciudad/ciudad\.js\?v=11&d=61")

    def test_no_horizontal_overflow_rules(self):
        self.assertIn(".bl-i{display:grid;grid-template-columns:52px minmax(0,1fr) auto", self.CSS)
        self.assertIn(".bus-c{display:grid;grid-template-columns:minmax(0,380px) minmax(0,1fr)", self.CSS)
        self.assertIn("@media (max-width:1100px){.bus-c{grid-template-columns:minmax(0,1fr)}", self.CSS)

    def test_public_repo_rules(self):
        forbidden = "C" + "iv"
        for p in (ROOT / "pipeline/sources/nap_tussam.py", ROOT / "pipeline/build/ciudad_bus.py", ROOT / "web/ciudad.html", ROOT / "web/ciudad/ciudad.js",
                  ROOT / "web/ciudad/ciudad.css", Path(__file__)):
            t = p.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", t, p.name)
            self.assertIsNone(re.search(r"\b" + forbidden + r"\b", t), p.name)


if __name__ == "__main__":
    unittest.main()

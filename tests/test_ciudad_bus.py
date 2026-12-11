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
        lab = [t for t in table("trips.txt") if t["route_id"] == "1" and t["service_id"] == "INVLAB40"]
        heads = {d: p[0] for d, p in zip(("0", "1"), r["dirs"]) if p}
        st = lambda i: min((s for s in table("stop_times.txt") if s["trip_id"] == i), key=lambda s: int(s["stop_sequence"]))
        starts = [st(t["trip_id"]) for t in lab]
        at_head = [s["departure_time"] for t, s in zip(lab, starts) if heads.get(t["direction_id"] or "0") == s["stop_id"]]
        m = min(int(t[:2]) * 60 + int(t[3:5]) for t in (at_head or [s["departure_time"] for s in starts]))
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



def synth(extra_calendar=()):
    """A tiny GTFS (stops A..F get the numeric ids 1..6, as TUSSAM's): line X (weekday, a full trip from stop A at 06:10 twice, a pull-out from mid-route C at 05:40, a Friday trip)
    and line W (weekend only). Returns the arguments of nap_tussam.parse."""
    days = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    cal = lambda sid, on: dict({d: "1" if d in on else "0" for d in days}, service_id=sid)
    calendar = [cal("L", days[:4]), cal("V", ("friday",)), cal("S", ("saturday",)), cal("F", ("sunday",)), *extra_calendar]
    routes = [{"route_id": "X", "route_short_name": "X", "route_long_name": "Equis", "route_type": "3"},
              {"route_id": "W", "route_short_name": "W", "route_long_name": "Fin de semana", "route_type": "3"}]
    trips, stop_times = [], []
    def trip(tid, route, sid, stops, start):
        trips.append({"trip_id": tid, "route_id": route, "service_id": sid, "direction_id": "0"})
        for n, s in enumerate(stops):
            m = start + 2 * n
            stop_times.append({"trip_id": tid, "stop_sequence": str(n + 1), "stop_id": str(ord(s) - 64), "departure_time": "%02d:%02d:00" % (m // 60, m % 60)})
    trip("x1", "X", "L", "ABCD", 6 * 60 + 10)
    trip("x2", "X", "L", "ABCD", 22 * 60)
    trip("x3", "X", "L", "CD", 5 * 60 + 40)  # pull-out: starts mid-route (stop C), earlier than the first bus from the head
    trip("x4", "X", "V", "ABCD", 25 * 60)  # Friday night
    trip("w1", "W", "S", "EF", 9 * 60)
    trip("w2", "W", "F", "EF", 10 * 60)
    stops = [{"stop_id": str(ord(s) - 64), "stop_name": "Parada " + s, "stop_lon": "-5.9", "stop_lat": "37.3"} for s in "ABCDEF"]
    return routes, trips, stops, calendar, stop_times, []


class FixesTest(unittest.TestCase):
    def test_first_bus_leaves_from_the_head_and_weekend_lines_stay(self):
        d = nap_tussam.parse(*synth())
        x = next(r for r in d["routes"] if r["id"] == "X")
        self.assertEqual((x["first"], x["last"]), (6 * 60 + 10, 22 * 60))  # not 05:40 from the pull-out at C
        self.assertEqual(x["trips"], {"lab": 3, "vie": 1, "sab": 0, "fes": 0})
        w = next(r for r in d["routes"] if r["id"] == "W")
        self.assertEqual((w["first"], w["last"], w["dirs"][0]), (None, None, ["5", "6"]))
        doc = ciudad_bus.build_doc("41091", d, lambda lon, lat: (lon, lat), "2026-12-11")
        lw = next(l for l in doc["lines"] if l["short"] == "W")
        self.assertEqual((lw["wk"], lw["fri"], lw["sat"], lw["sun"], lw["first"], lw["last"]), (0, 0, 1, 1, None, None))
        lx = next(l for l in doc["lines"] if l["short"] == "X")
        self.assertEqual((lx["fri"], lx["first"]), (1, "06:10"))
        self.assertEqual([l["short"] for l in doc["lines"]], ["X", "W"])

    def test_two_services_of_one_kind_stop_the_parse(self):
        days = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        other = dict({d: "1" if d in days[:4] else "0" for d in days}, service_id="L2")
        with self.assertRaises(ValueError):
            nap_tussam.parse(*synth((other,)))

    def test_download_link_never_echoed(self):
        url = "https://bucket.s3.amazonaws.com/f.zip?X-Amz-Signature=secret"
        self.assertEqual(nap_tussam.download_link({"data": url}), url)
        self.assertEqual(nap_tussam.download_link({"data": repr({"enlaceDescarga": url})}), url)
        for bad in ({"data": "bucket.s3.amazonaws.com/f.zip?X-Amz-Signature=secret"}, {"data": {"otro": url}}):
            with self.assertRaises(RuntimeError) as e:
                nap_tussam.download_link(bad)
            self.assertNotIn("secret", str(e.exception))

    def test_key_not_forwarded_to_another_host(self):
        import urllib.request
        h = nap_tussam._KeepKeyOnHost()
        req = urllib.request.Request(nap_tussam.API + "/x", headers={"ApiKey": "k", "Accept": "application/json"})
        same = h.redirect_request(req, None, 302, "Found", {}, nap_tussam.API + "/y")
        other = h.redirect_request(req, None, 302, "Found", {}, "https://elsewhere.example.org/y")
        self.assertIn("k", [v for k, v in same.header_items() if k.lower() == "apikey"])
        self.assertNotIn("apikey", [k.lower() for k, v in other.header_items()])


class BuilderTest(unittest.TestCase):
    def doc(self):
        return ciudad_bus.build_doc("41091", interim(), lambda lon, lat: ((lon + 6.0) * 10, (lat - 37.0) * 10), "2026-12-10")

    def test_shape(self):
        d = self.doc()
        self.assertEqual([l["short"] for l in d["lines"]], sorted((l["short"] for l in d["lines"]), key=lambda s: -next(x["wk"] for x in d["lines"] if x["short"] == s)))
        self.assertEqual({l["family"] for l in d["lines"]}, {"linea", "tranvia", "circular", "especial"})
        for l in d["lines"]:
            self.assertIn("fri", l)
            if l["wk"]:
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
        self.assertRegex(self.HTML, r"ciudad/ciudad\.js\?v=12&d=62")

    def test_no_horizontal_overflow_rules(self):
        self.assertIn(".bl-i{display:grid;grid-template-columns:52px minmax(0,1fr) auto", self.CSS)
        self.assertIn(".bus-c{display:grid;grid-template-columns:minmax(0,380px) minmax(0,1fr)", self.CSS)
        self.assertIn("@media (max-width:1100px){.bus-c{grid-template-columns:minmax(0,1fr)}", self.CSS)

    def test_review_fixes_in_the_page(self):
        self.assertIn("viewBtn($('map4').parentNode, 'm4', svg)", self.JS)  # C6A/C6B termini lie outside the urban view
        self.assertIn("m4: false", self.JS)
        self.assertIn("'pointer-events': 'all' }, gSel)", self.JS)  # stop names in the circle titles reach the pointer
        self.assertIn("requestAnimationFrame(() => { const lst = $('bus-list')", self.JS)  # scroll once #report is shown
        for t in ("Primer autobús (lunes a jueves)", "Salidas en viernes", "Salidas en domingo o festivo", "fin de semana"):
            self.assertIn(t, self.JS)

    def test_public_repo_rules(self):
        forbidden = "C" + "iv"
        for p in (ROOT / "pipeline/sources/nap_tussam.py", ROOT / "pipeline/build/ciudad_bus.py", ROOT / "web/ciudad.html", ROOT / "web/ciudad/ciudad.js",
                  ROOT / "web/ciudad/ciudad.css", Path(__file__)):
            t = p.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", t, p.name)
            self.assertIsNone(re.search(r"\b" + forbidden + r"\b", t), p.name)


if __name__ == "__main__":
    unittest.main()

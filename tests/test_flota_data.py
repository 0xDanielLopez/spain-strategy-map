"""Flota del Estado, data and logic: the flota_mapa.json builder, and the node run of web/flota/episodes.js on the relay
fixture (tests/fixtures/flota_relay_2026-12-07.json, verbatim copy of the mock-up's data) against the figures of the mock-up
builder (7 episodes, 342 min, 4.110 km, 2 loose positions), plus the open-flight and out-of-the-map cases."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from pipeline.build import flota_mapa

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
FIX = ROOT / "tests" / "fixtures"
MAPA = WEB / "data" / "flota_mapa.json"
NOW = "2026-12-07T13:41:50.995Z"
NOW_OPEN_MS = 1796650740000  # 3 min after the last sample of the open-flight case

NODE = r"""
import fs from 'fs';
import {analyse} from %(mod)s;
const [relay, mapa, now] = process.argv.slice(1);
const a = analyse(JSON.parse(fs.readFileSync(relay, 'utf8')), JSON.parse(fs.readFileSync(mapa, 'utf8')), /^\d+$/.test(now) ? +now : now);
process.stdout.write(JSON.stringify(a));
"""


def run_node(relay: Path, now: str) -> dict:
    src = NODE % {"mod": json.dumps((WEB / "flota" / "episodes.js").as_uri())}
    out = subprocess.run(["node", "--input-type=module", "-e", src, str(relay), str(MAPA), now], capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class FlotaMapaBuilderTest(unittest.TestCase):
    def test_file_is_valid_with_spain_and_no_em_dash(self):
        text = MAPA.read_text(encoding="utf-8")
        self.assertNotIn("\u2014", text)
        doc = json.loads(text)
        self.assertEqual(doc["version"], 1)
        self.assertEqual(doc["bbox"], [-20.5, 25.5, 21.5, 47.5])
        self.assertEqual(doc["attribution"], "Natural Earth (dominio público)")
        self.assertEqual([c["n"] for c in doc["countries"] if c["es"]], ["España"])
        self.assertLess(len(text.encode("utf-8")), 200_000)
        for c in doc["countries"]:
            for poly in c["p"]:
                for ring in poly:
                    self.assertGreaterEqual(len(ring), 4)
                    for lon, lat in ring:
                        self.assertEqual(lon, round(lon, 3))

    def test_countries_from_keeps_only_polygons_touching_the_widened_box(self):
        ring = lambda x0, y0, x1, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
        feats = [
            {"properties": {"NAME_ES": "Cerca", "ISO_A2": "ES"}, "geometry": {"type": "MultiPolygon", "coordinates": [
                [ring(0, 40, 1, 41)], [ring(60, 40, 61, 41)]]}},
            {"properties": {"NAME_ES": "Lejos", "ISO_A2": "XX"}, "geometry": {"type": "Polygon", "coordinates": [ring(60, 0, 61, 1)]}},
            {"properties": {"NAME_ES": "Borde", "ISO_A2": "YY"}, "geometry": {"type": "Polygon", "coordinates": [ring(23.4, 30, 24.5, 31)]}},
        ]
        got = flota_mapa.countries_from(feats)
        self.assertEqual([c["n"] for c in got], ["Cerca", "Borde"])
        self.assertTrue(got[0]["es"])
        self.assertEqual(len(got[0]["p"]), 1)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class EpisodesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = run_node(FIX / "flota_relay_2026-12-07.json", NOW)

    def test_totals(self):
        t = self.a["total"]
        self.assertEqual((t["aeronaves"], t["episodios"], t["min"], t["km"], t["sueltas"], t["dias"]), (4, 7, 342, 4110, 2, 4))
        self.assertEqual((t["dur"], t["kmTxt"]), ("5 h 42 min", "4.110 km"))

    def test_the_seven_episodes(self):
        reg = {x["h"]: x["r"] for x in self.a["aeronaves"]}
        got = [(reg[e["h"]], e["dia"], e["desde"], e["hasta"], e["inicio"], e["lugar0"], e["fin"], e["lugar1"], e["min"], e["km"], e["muestras"])
               for e in self.a["episodios"]]
        self.assertEqual(got, [
            ("T.18-2", "2026-12-04", "17:12", "17:42", "entra en cobertura", "sobre España", "sale de cobertura", "sobre el mar", 30, 363, 6),
            ("T.18-2", "2026-12-04", "20:30", "21:11", "entra en cobertura", "sobre Francia", "aterrizaje observado", "en tierra en Torrejón (Madrid)", 42, 457, 8),
            ("T.22-2", "2026-12-05", "13:54", "15:00", "despegue observado", "en tierra en Torrejón (Madrid)", "sale de cobertura", "sobre el mar", 66, 930, 11),
            ("T.24-02", "2026-12-06", "17:18", "17:48", "entra en cobertura", "sobre el mar", "sale de cobertura", "sobre España", 30, 373, 5),
            ("T.24-02", "2026-12-06", "19:42", "20:30", "entra en cobertura", "sobre España", "aterrizaje observado", "en tierra en Torrejón (Madrid)", 48, 428, 9),
            ("T.22-2", "2026-12-06", "20:36", "21:36", "entra en cobertura", "sobre el mar", "aterrizaje observado", "en tierra en Torrejón (Madrid)", 60, 750, 11),
            ("T.18-3", "2026-12-07", "09:00", "10:06", "entra en cobertura", "sobre España", "sale de cobertura", "sobre el mar", 66, 809, 12),
        ])
        for e in self.a["episodios"]:
            self.assertEqual(len(e["ll"]), e["muestras"])
            self.assertNotIn("pts", e)

    def test_loose_positions(self):
        got = [(p["dia"], p["hora"], p["lugar"], p["coord"], p["alt"], p["fuera"]) for p in self.a["sueltas"]]
        self.assertEqual(got, [
            ("2026-12-06", "19:00", "sobre el mar", "37,05° N; 19,74° E", 36000, False),
            ("2026-12-07", "11:00", "sobre el mar", "40,67° N; 13,95° E", 3500, False),
        ])

    def test_aircraft_and_groups(self):
        self.assertEqual(len(self.a["aeronaves"]), 4)
        self.assertEqual(sorted(x["r"] for x in self.a["aeronaves"]), ["T.18-2", "T.18-3", "T.22-2", "T.24-02"])
        self.assertEqual([g["grupo"] for g in self.a["grupos"]], ["Falcon 900", "A310", "A330"])
        self.assertEqual(sum(g["episodios"] for g in self.a["grupos"]), 7)

    def test_days_and_their_states(self):
        got = [(d["dia"], d["estado"], d["episodios"], d["min"], d["km"], d["sueltas"]) for d in self.a["dias"]]
        self.assertEqual(got, [
            ("2026-12-04", "parcial: la recogida empezó por la tarde", 2, 72, 820, 0),
            ("2026-12-05", "completo", 1, 66, 930, 0),
            ("2026-12-06", "completo", 3, 138, 1551, 1),
            ("2026-12-07", "en curso", 1, 66, 809, 1),
        ])
        self.assertEqual(self.a["dias"][0]["etiqueta"], "viernes 4 de diciembre")

    def test_meta_and_window(self):
        m = self.a["meta"]
        self.assertEqual((m["actualizado"], m["actualizadoHora"], m["desde"]), ("07-12-2026 14:41", "14:41", "viernes 4 de diciembre"))
        self.assertEqual(m["recogida"], "Recogida desde el viernes 4 de diciembre")
        self.assertNotIn("\u2014", json.dumps(self.a, ensure_ascii=False))

    def test_window_is_seven_days_and_the_collection_note_goes_away(self):
        b = run_node(FIX / "flota_relay_2026-12-07.json", "2026-12-12T10:00:00Z")
        self.assertEqual([d["dia"] for d in b["dias"]][0], "2026-12-06")
        self.assertEqual(len(b["dias"]), 7)
        self.assertEqual(b["dias"][-1]["dia"], "2026-12-12")
        self.assertEqual(b["dias"][-1]["estado"], "en curso")
        self.assertTrue(all(d["estado"] != "parcial: la recogida empezó por la tarde" for d in b["dias"]))
        self.assertIsNone(b["meta"]["recogida"])
        c = run_node(FIX / "flota_relay_2026-12-07.json", "2026-12-20T10:00:00Z")
        self.assertEqual(len(c["dias"]), 7)
        self.assertEqual(c["dias"][0]["dia"], "2026-12-14")

    def test_a_day_without_anything_has_zero_episodes(self):
        b = run_node(FIX / "flota_relay_2026-12-07.json", "2026-12-08T10:00:00Z")
        self.assertEqual(b["dias"][-1]["dia"], "2026-12-08")
        self.assertEqual((b["dias"][-1]["episodios"], b["dias"][-1]["sueltas"]), (0, 0))
        self.assertEqual(b["dias"][-1]["estado"], "en curso")
        self.assertEqual(b["dias"][-2]["estado"], "completo")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OpenFlightAndOutsideTest(unittest.TestCase):
    """Synthetic relay: a fresh airborne pair (open flight) and a sample at lon 50 (outside the drawn box)."""

    @classmethod
    def setUpClass(cls):
        cls.a = run_node(FIX / "flota_relay_open_2026-12-07.json", str(NOW_OPEN_MS))

    def test_open_flight(self):
        e = self.a["episodios"][-1]
        reg = {x["h"]: x["r"] for x in self.a["aeronaves"]}
        self.assertEqual((reg[e["h"]], e["desde"], e["hasta"], e["inicio"], e["lugar0"], e["fin"], e["lugar1"], e["min"], e["km"]),
                         ("T.18-3", "14:30", "14:36", "entra en cobertura", "sobre España", "en vuelo", "sobre el mar", 6, 76))
        self.assertEqual([x["fin"] for x in self.a["episodios"]].count("en vuelo"), 1)
        t = self.a["total"]
        self.assertEqual((t["episodios"], t["min"], t["km"], t["sueltas"]), (8, 348, 4186, 3))
        self.assertEqual(self.a["dias"][-1]["estado"], "en curso")
        self.assertEqual((self.a["dias"][-1]["episodios"], self.a["dias"][-1]["min"], self.a["dias"][-1]["km"], self.a["dias"][-1]["sueltas"]), (2, 72, 885, 2))

    def test_the_same_flight_is_closed_when_it_is_old(self):
        b = run_node(FIX / "flota_relay_open_2026-12-07.json", str(NOW_OPEN_MS + 30 * 60 * 1000))
        self.assertNotIn("en vuelo", [x["fin"] for x in b["episodios"]])
        self.assertEqual(b["episodios"][-1]["fin"], "sale de cobertura")

    def test_position_outside_the_box_is_listed_flagged_and_not_drawn(self):
        out = [p for p in self.a["sueltas"] if p["fuera"]]
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["lugar"], out[0]["coord"], out[0]["hora"]), ("fuera del mapa", "29,00° N; 50,00° E", "12:36"))
        self.assertTrue(all(not p["fuera"] for p in self.a["sueltas"] if p is not out[0]))

    def test_a_fresh_lone_airborne_sample_is_an_open_episode_of_zero(self):
        relay = json.loads((FIX / "flota_relay_2026-12-07.json").read_text(encoding="utf-8"))
        s = dict(relay["days"]["2026-12-07"]["samples"][0])
        s.update({"ts": 1796650000000, "gnd": False, "la": 41.0, "lo": 2.0})
        relay["days"]["2026-12-07"]["samples"].append(s)
        tmp = ROOT / "tests" / "fixtures" / ".flota_lone_tmp.json"
        try:
            tmp.write_text(json.dumps(relay), encoding="utf-8")
            b = run_node(tmp, "1796650300000")
        finally:
            tmp.unlink(missing_ok=True)
        e = b["episodios"][-1]
        self.assertEqual((e["fin"], e["min"], e["km"], e["muestras"]), ("en vuelo", 0, 0, 1))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class HostileTextTest(unittest.TestCase):
    """The relay only checks prefixes of `r` and `h`: the pure module passes them through as plain strings, never as markup."""

    def test_hostile_registration_and_hex_stay_strings(self):
        relay = json.loads((FIX / "flota_relay_2026-12-07.json").read_text(encoding="utf-8"))
        for day in relay["days"].values():
            for s in day["samples"]:
                if s["r"] == "T.18-3":
                    s["r"] = 'T.1"><img src=x onerror=alert(1)>'
                    s["h"] = '34"><b>x</b>'
        tmp = ROOT / "tests" / "fixtures" / ".flota_hostile_tmp.json"
        try:
            tmp.write_text(json.dumps(relay), encoding="utf-8")
            a = run_node(tmp, NOW)
        finally:
            tmp.unlink(missing_ok=True)
        self.assertEqual(a["total"]["episodios"], 7)
        hostile = [x for x in a["aeronaves"] if x["r"] == 'T.1"><img src=x onerror=alert(1)>']
        self.assertEqual(len(hostile), 1)
        self.assertEqual(hostile[0]["h"], '34"><b>x</b>')
        self.assertTrue(any(e["h"] == '34"><b>x</b>' for e in a["episodios"]))


class SourceTest(unittest.TestCase):
    def test_episodes_module_is_pure(self):
        src = (WEB / "flota" / "episodes.js").read_text(encoding="utf-8")
        for bad in ("document.", "window.", "fetch(", "XMLHttpRequest", "innerHTML", "localStorage", "\u2014"):
            self.assertNotIn(bad, src)
        self.assertIn("Europe/Madrid", src)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_node_check(self):
        subprocess.run(["node", "--check", str(WEB / "flota" / "episodes.js")], check=True)


if __name__ == "__main__":
    unittest.main()

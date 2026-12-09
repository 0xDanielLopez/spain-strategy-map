"""TV and radio channels (TDTChannels): parsing, the drop of the International country, stream selection, numbering, regional classification,
canales.json checks, and the committed file when present.

The two fixtures `tests/fixtures/tdtchannels_tv_sample.json` and `tdtchannels_radio_sample.json` are small subsets of the real lists
(https://www.tdtchannels.com/lists/tv.json and radio.json, updated 1796597839 = 2026-12-06), captured on 2026-12-08: the channels are
copied unchanged (same keys and values, same structure); only whole channels and ambits were left out.
"""

import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import canales as build
from pipeline.sources import tdtchannels as src

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
TV = json.loads((FIX / "tdtchannels_tv_sample.json").read_text(encoding="utf-8"))
RADIO = json.loads((FIX / "tdtchannels_radio_sample.json").read_text(encoding="utf-8"))
PAYLOAD = {"fetched": "2026-12-08", "list_date": "2026-12-06", "tv": src.parse_spain(TV), "radio": src.parse_spain(RADIO)}
DOC = build.build_doc(PAYLOAD)
TVNAMES = [r[1] for r in DOC["tv"]]
RADIONAMES = [r[1] for r in DOC["radio"]]


def tv_row(name):
    return next(r for r in DOC["tv"] if r[1] == name)


def radio_row(name):
    return next(r for r in DOC["radio"] if r[1] == name)


class ParseTest(unittest.TestCase):
    def test_fixture_has_the_real_structure(self):
        self.assertEqual([c["name"] for c in TV["countries"]], ["Spain", "International"])
        self.assertEqual(set(TV["countries"][0]["ambits"][0]["channels"][0]), {"name", "web", "logo", "epg_id", "options", "extra_info"})

    def test_international_country_is_dropped(self):
        intl = [c["name"] for c in TV["countries"][1]["ambits"][0]["channels"]] + [c["name"] for c in RADIO["countries"][1]["ambits"][0]["channels"]]
        self.assertTrue(intl)
        for n in intl:
            self.assertNotIn(n, TVNAMES + RADIONAMES)
        self.assertEqual({a["name"] for a in src.parse_spain(TV)["ambits"]}, {a["name"] for a in TV["countries"][0]["ambits"]})

    def test_logos_and_web_pages_are_dropped(self):
        self.assertNotIn("logo", json.dumps(src.parse_spain(TV)))
        self.assertEqual(set(src.parse_spain(TV)["ambits"][0]["channels"][0]), {"name", "options"})

    def test_needs_exactly_one_spain(self):
        with self.assertRaises(RuntimeError):
            src.parse_spain({"countries": [{"name": "International", "ambits": []}]})


class SelectionTest(unittest.TestCase):
    def test_tv_keeps_only_channels_with_an_https_m3u8(self):
        self.assertIn("La 1", TVNAMES)
        self.assertNotIn("Cuatro", TVNAMES)  # real channel without a direct https .m3u8
        self.assertNotIn("La 7", TVNAMES)
        self.assertEqual(tv_row("La 1")[5], "https://rtvelivestream.rtve.es/rtvesec/la1/la1_main_dvr.m3u8")

    def test_tv_skips_placeholder_urls(self):
        self.assertNotIn("EsTuTele", TVNAMES)  # its only .m3u8 has [placeholders]
        la1 = next(c for a in TV["countries"][0]["ambits"] for c in a["channels"] if c["name"] == "La 1")
        self.assertTrue(any("[" in o["url"] for o in la1["options"]))  # real case: a placeholder option next to the good one
        self.assertTrue(all("[" not in r[5] for r in DOC["tv"]))

    def test_first_usable_option_wins_synthetic(self):
        opts = [{"format": "m3u8", "url": "http://x.example/a.m3u8"}, {"format": "m3u8", "url": "https://x.example/p.m3u8?id=[ID]"},
                {"format": "youtube", "url": "https://www.youtube.com/watch?v=1"}, {"format": "m3u8", "url": "https://x.example/b.m3u8?t=1", "geo2": "ES"},
                {"format": "m3u8", "url": "https://x.example/c.m3u8"}]
        self.assertEqual(build.pick_tv(opts)["url"], "https://x.example/b.m3u8?t=1")
        self.assertIsNone(build.pick_tv(opts[:3]))
        self.assertIsNone(build.pick_tv(None))
        self.assertEqual(build.pick_radio([{"format": "stream", "url": "http://a.example/s"}, {"format": "mp3", "url": "https://a.example/s"}])["url"], "https://a.example/s")
        self.assertIsNone(build.pick_radio([{"format": "youtube", "url": "https://www.youtube.com/watch?v=1"}]))

    def test_radio_takes_first_https_stream_in_any_audio_format(self):
        self.assertEqual({r[1] for r in DOC["radio"]}, {"Cadena SER", "Catalunya Ràdio", "LOS40", "Canal Sur Radio Sevilla", "Radio Nacional Andalucía", "SER Sevilla", "SER Huesca"})
        self.assertNotIn("Radio Sevillanas", RADIONAMES)  # real channel without an https audio stream
        self.assertTrue(radio_row("Catalunya Ràdio")[5].endswith(".m3u8") or "m3u8" in radio_row("Catalunya Ràdio")[5])
        self.assertTrue(all(r[5].startswith("https://") for r in DOC["radio"]))

    def test_geo_is_kept_or_null(self):
        self.assertTrue(all(len(r) == 7 for r in DOC["tv"]))
        self.assertTrue(all(len(r) == 6 for r in DOC["radio"]))
        self.assertTrue(all(r[6] is None or isinstance(r[6], str) for r in DOC["tv"]))


class NumberingTest(unittest.TestCase):
    def test_numbers_are_contiguous_in_kept_order(self):
        for kind in ("tv", "radio"):
            self.assertEqual([r[0] for r in DOC[kind]], list(range(1, len(DOC[kind]) + 1)))
        self.assertEqual(TVNAMES[0], "La 1")

    def test_group_and_community(self):
        g = DOC["groups"]
        self.assertEqual(g[tv_row("La 1")[2]], "Generalistas")
        self.assertIsNone(tv_row("La 1")[4])
        self.assertEqual(g[tv_row("TV3")[2]], "Cataluña")
        self.assertEqual(tv_row("TV3")[4], "09")
        self.assertEqual(radio_row("SER Huesca")[4], "02")

    def test_counts_match(self):
        c = DOC["meta"]["counts"]
        self.assertEqual((c["tv"], c["radio"]), (len(DOC["tv"]), len(DOC["radio"])))
        self.assertGreater(c["tv_listed"], c["tv"])
        self.assertEqual(sum(c["tv_by_ambit"].values()), c["tv"])
        self.assertEqual(sum(c["radio_by_ambit"].values()), c["radio"])

    def test_unknown_group_stops_the_build(self):
        p = copy.deepcopy(PAYLOAD)
        p["tv"]["ambits"][0]["name"] = "Marte"
        with self.assertRaises(RuntimeError):
            build.build_doc(p)


class AmbitTest(unittest.TestCase):
    def ambit(self, row):
        return DOC["ambits"][row[3]]

    def test_national_regional_local_thematic(self):
        self.assertEqual(self.ambit(tv_row("La 1")), "Nacional")
        self.assertEqual(self.ambit(tv_row("24h")), "Temática")
        self.assertEqual(self.ambit(tv_row("Canal Sur Andalucía")), "Autonómica")
        self.assertEqual(self.ambit(tv_row("TV3")), "Autonómica")
        self.assertEqual(self.ambit(tv_row("Toros (Canal Extremadura)")), "Autonómica")
        self.assertEqual(self.ambit(tv_row("7TV Andalucía")), "Local")
        self.assertEqual(self.ambit(radio_row("Cadena SER")), "Nacional")
        self.assertEqual(self.ambit(radio_row("LOS40")), "Temática")
        self.assertEqual(self.ambit(radio_row("Canal Sur Radio Sevilla")), "Autonómica")
        self.assertEqual(self.ambit(radio_row("SER Sevilla")), "Local")

    def test_regional_broadcaster_inside_a_national_group(self):
        self.assertEqual(self.ambit(radio_row("Catalunya Ràdio")), "Autonómica")  # listed under "Populares"

    def test_territorial_centres_of_the_national_broadcaster(self):
        self.assertEqual(self.ambit(tv_row("La 1 Catalunya")), "Autonómica")
        self.assertEqual(self.ambit(radio_row("Radio Nacional Andalucía")), "Autonómica")
        self.assertEqual(build.classify("Generalistas", "La 1"), build.NACIONAL)  # not inside a community: stays national

    def test_prefixes_match_whole_words_only(self):
        for name in ("TVGirona", "ETBX Local", "Canal Surf TV", "IB30 Radio", "33TV", "La 7 Colores", "Telemadridx Norte TV"):
            self.assertEqual(build.classify("Cataluña", name), build.LOCAL, name)
        self.assertEqual(build.classify("R. de Murcia", "La 7"), build.AUTONOMICA)
        self.assertEqual(build.classify("R. de Murcia", "La 7+"), build.AUTONOMICA)
        self.assertEqual(build.classify("Galicia", "tvg 2"), build.AUTONOMICA)
        self.assertEqual(build.classify("País Vasco", "ETB 2"), build.AUTONOMICA)
        self.assertEqual(build.classify("País Vasco", "Euskadi Meteo (ETB On)"), build.AUTONOMICA)

    def test_every_prefix_is_a_public_regional_broadcaster_name_without_logos_or_links(self):
        self.assertEqual(len(set(build.REGIONAL_PREFIXES)), len(build.REGIONAL_PREFIXES))
        self.assertFalse([p for p in build.REGIONAL_PREFIXES if not p.strip() or p != p.strip()])


class NoSignalTest(unittest.TestCase):
    def test_address_in_the_set_is_dropped_and_numbering_stays_contiguous(self):
        victim = DOC["tv"][1]
        doc = build.build_doc(PAYLOAD, frozenset({victim[5]}), "2026-12-09T20:06Z")
        self.assertEqual(len(doc["tv"]), len(DOC["tv"]) - 1)
        self.assertNotIn(victim[5], [r[5] for r in doc["tv"]])
        self.assertEqual([r[0] for r in doc["tv"]], list(range(1, len(doc["tv"]) + 1)))
        self.assertEqual(doc["meta"]["counts"]["tv_no_signal"], 1)
        self.assertEqual(doc["meta"]["counts"]["tv_listed"], DOC["meta"]["counts"]["tv_listed"])
        self.assertEqual(doc["meta"]["no_signal_probed"], "2026-12-09T20:06Z")
        self.assertEqual(sum(doc["meta"]["counts"]["tv_by_ambit"].values()), len(doc["tv"]))
        self.assertEqual([(r[0], r[1], r[5]) for r in doc["radio"]], [(r[0], r[1], r[5]) for r in DOC["radio"]])  # group indexes may shift
        self.assertEqual(DOC["meta"]["counts"]["tv_no_signal"], 0)

    def test_same_name_with_another_address_stays(self):
        victim = DOC["tv"][0]
        doc = build.build_doc(PAYLOAD, frozenset({victim[5] + "?old"}))
        self.assertIn(victim[1], [r[1] for r in doc["tv"]])
        self.assertEqual(doc["meta"]["counts"]["tv_no_signal"], 0)
        self.assertEqual(doc["tv"], DOC["tv"])

    def test_candidates_are_the_rows_before_the_exclusion(self):
        self.assertEqual([c[2] for c in build.tv_candidates(PAYLOAD)], [r[5] for r in DOC["tv"]])

    def test_check_flags_an_address_of_the_list_and_the_count_rule(self):
        with tempfile.TemporaryDirectory() as d:
            lst = Path(d) / "sin_senal.json"
            lst.write_text(json.dumps({"hls": [DOC["tv"][0][5]]}), encoding="utf-8")
            fails = [m for lv, m in build.check_doc(DOC, 100_000, lst) if lv == "FAIL"]
            self.assertTrue(any("no-signal list" in m for m in fails))
        bad = copy.deepcopy(DOC)
        bad["meta"]["counts"]["tv_no_signal"] = 10_000
        self.assertTrue(any("tv_no_signal" in m for lv, m in build.check_doc(bad, 100_000) if lv == "FAIL"))


class ProbeListTest(unittest.TestCase):
    def test_from_writes_sorted_unique_dead_addresses_only(self):
        spec = importlib.util.spec_from_file_location("probe_canales", ROOT / "tools" / "probe_canales.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        result = {"probed": "2026-12-09T20:06Z", "origin": "https://o.example", "channels": [
            {"n": 1, "name": "A", "hls": "https://z.example/b.m3u8", "state": "dead"},
            {"n": 2, "name": "B", "hls": "https://a.example/a.m3u8", "state": "dead"},
            {"n": 3, "name": "C", "hls": "https://z.example/b.m3u8", "state": "dead"},
            {"n": 4, "name": "D", "hls": "https://m.example/n.m3u8", "state": "nocors"},
            {"n": 5, "name": "E", "hls": "https://m.example/o.m3u8", "state": "ok"}]}
        with tempfile.TemporaryDirectory() as d:
            src_path, out_path = Path(d) / "probe.json", Path(d) / "sub" / "sin_senal.json"
            src_path.write_text(json.dumps(result), encoding="utf-8")
            mod.main(["--from", str(src_path), "--list-path", str(out_path)])
            doc = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertEqual(doc["hls"], ["https://a.example/a.m3u8", "https://z.example/b.m3u8"])
        self.assertEqual((doc["probed"], doc["origin"]), ("2026-12-09T20:06Z", "https://o.example"))
        self.assertNotIn("\u2014", json.dumps(doc, ensure_ascii=False))


class CheckTest(unittest.TestCase):
    def fails(self, doc):
        return [m for lv, m in build.check_doc(doc, 100_000) if lv == "FAIL"]

    def good(self):
        d = copy.deepcopy(DOC)
        d["meta"]["counts"]["tv"] = len(d["tv"])
        return d

    def test_fixture_is_only_wrong_on_the_size_band(self):
        self.assertTrue(all("expected about" in m for m in self.fails(self.good())))

    def test_catches_gap_http_placeholder_em_dash(self):
        for mutate, word in (
            (lambda d: d["tv"].pop(0), "without gaps"),
            (lambda d: d["tv"][0].__setitem__(5, "http://a.example/x.m3u8"), "https"),
            (lambda d: d["radio"][0].__setitem__(5, "https://a.example/[X]"), "https"),
            (lambda d: d["tv"][0].__setitem__(1, "La 1 \u2014 HD"), "em dash"),
            (lambda d: d["tv"][0].__setitem__(5, "https://a.example/x.mp3"), ".m3u8"),
        ):
            d = self.good()
            mutate(d)
            self.assertTrue(any(word in m for m in self.fails(d)), word)

    def test_no_em_dash_or_non_https_in_the_fixture_build(self):
        text = json.dumps(DOC, ensure_ascii=False)
        self.assertNotIn("\u2014", text)
        self.assertTrue(all(r[5].startswith("https://") for r in DOC["tv"] + DOC["radio"]))

    def test_meta_credits_the_source(self):
        m = DOC["meta"]
        self.assertEqual((m["source"], m["licence"]), ("TDTChannels (Apache 2.0)", "Apache-2.0"))
        self.assertTrue(m["source_url"].startswith("https://github.com/LaQuay/TDTChannels"))
        self.assertIn("no aloja ni retransmite nada", m["note"])


class CommittedFileTest(unittest.TestCase):
    def test_web_file_passes_the_checks(self):
        path = ROOT / "web" / "data" / "canales.json"
        if not path.exists():
            self.skipTest("canales.json not built")
        bad = [m for lv, m in build.check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size) if lv == "FAIL"]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()

"""The TV and radio page (web/tv.html + web/tv/): data and player files, the credit and takedown notice, the row indices the script reads
(docs/DATA_CONTRACTS.md, canales.json), the shared shell entry, the sitemap, and the rules of the public repo."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HTML = (WEB / "tv.html").read_text(encoding="utf-8")
JS = (WEB / "tv" / "tv.js").read_text(encoding="utf-8")
CSS = (WEB / "tv" / "tv.css").read_text(encoding="utf-8")
DATA = json.loads((WEB / "data" / "canales.json").read_text(encoding="utf-8"))
ISSUES = "https://github.com/0xDanielLopez/spain-strategy-map/issues"


class TvFilesTest(unittest.TestCase):
    def test_page_files_exist(self):
        for f in ("tv.html", "tv/tv.js", "tv/tv.css", "data/canales.json"):
            self.assertTrue((WEB / f).is_file(), f)

    def test_hls_is_self_hosted_with_its_licence(self):
        self.assertTrue((WEB / "vendor" / "hls" / "hls.min.js").stat().st_size > 100_000)
        lic = (WEB / "vendor" / "hls" / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("Apache License", lic)
        self.assertIn('<script src="vendor/hls/hls.min.js"></script>', HTML)
        self.assertNotRegex(HTML, r'<script[^>]+src="https?:')
        self.assertNotRegex(HTML, r'<link rel="(?:stylesheet|preload)"[^>]+href="https?:')

    def test_page_loads_its_assets_and_the_data(self):
        self.assertRegex(HTML, r'href="tv/tv\.css(\?[^"]*)?"')
        self.assertRegex(HTML, r'src="tv/tv\.js(\?[^"]*)?"')
        self.assertIn("fetch('data/canales.json' + DATA_Q)", JS)

    def test_notice_and_takedown_link(self):
        self.assertIn("https://github.com/LaQuay/TDTChannels", HTML)
        self.assertIn("TDTChannels", HTML)
        self.assertIn("Apache 2.0", HTML)
        self.assertIn("esta web no aloja ni retransmite nada", HTML)
        self.assertIn('href="%s"' % ISSUES, HTML)

    def test_player_states_and_controls(self):
        for text in ("Este canal no responde ahora", "Siguiente canal", "Activar sonido", "Canal anterior", "Canal siguiente", "Guía de canales"):
            self.assertIn(text, JS)
        self.assertIn("application/vnd.apple.mpegurl", JS)  # native HLS (Safari)
        self.assertIn("Hls.isSupported()", JS)
        self.assertIn("muted: true", JS)
        self.assertIn("h('audio'", JS)

    def test_default_channel_is_la_1_and_the_url_keeps_no_state(self):
        self.assertIn("c.n === 1", JS)
        self.assertEqual(DATA["tv"][0][0], 1)
        self.assertEqual(DATA["tv"][0][1], "La 1")
        for bad in ("location.hash", "history.", "pushState", "location.search"):
            self.assertNotIn(bad, JS)

    def test_no_horizontal_overflow_guards(self):
        self.assertIn("minmax(0,1fr)", CSS)
        self.assertIn(".a-pl{min-width:0}", CSS)
        self.assertRegex(CSS, r"\.gl \.nm\{[^}]*text-overflow:ellipsis")
        for w in re.findall(r"(?<![-\w])width:(\d+)px", CSS):
            self.assertLessEqual(int(w), 390)
        self.assertIn('name="viewport"', HTML)
        # a capped-height multicol box spills its extra items sideways instead of scrolling down
        for rule in re.findall(r"[^{}]+\{[^}]*\}", CSS):
            self.assertFalse("max-height" in rule and "columns:" in rule, rule)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_tv_js_parses(self):
        subprocess.run(["node", "--check", str(WEB / "tv" / "tv.js")], check=True)

    def test_player_guards(self):
        self.assertIn("hls.destroy()", JS)
        self.assertIn("my !== tok", JS)
        self.assertIn("canPlayType('application/vnd.apple.mpegurl')", JS)  # native HLS fallback when hls.js fails (CORS)
        self.assertNotIn("closest('.gl')) ||", JS)  # a clicked row keeps the remote keys alive
        self.assertIn("'data/canales.json' + DATA_Q", JS)
        self.assertRegex(HTML, r'tv/tv\.js\?v=\d+&d=\d+')

    def test_buttons_have_text_or_label(self):
        for text in ("'Silenciar'", "'Pausa'", "'Parar'", "'Siguiente canal'", "'Activar sonido'"):
            self.assertIn(text, JS)
        self.assertIn('aria-live="polite"', HTML)
        self.assertIn("removeAttribute('aria-live')", JS)  # the loading status must not stay a live region over the lists


class TvDataContractTest(unittest.TestCase):
    """The script maps rows by position: tv [n, name, group, ambit, community, hls, geo], radio [n, name, group, ambit, community, url]."""

    def test_script_reads_the_documented_indices(self):
        m = re.search(r"return \{ n: r\[0\], name: r\[1\], group: d\.groups\[r\[2\]\], ambit: d\.ambits\[r\[3\]\], community: r\[4\], url: r\[5\], hls: r\[5\], geo: r\[6\] \|\| null \}", JS)
        self.assertIsNotNone(m, "tv.js row mapping changed: check it against DATA_CONTRACTS.md")
        self.assertIn("d.tv", JS)
        self.assertIn("d.radio", JS)

    def test_rows_have_the_fields_at_those_positions(self):
        ng, na = len(DATA["groups"]), len(DATA["ambits"])
        self.assertGreater(len(DATA["tv"]), 100)
        self.assertGreater(len(DATA["radio"]), 500)
        for kind, size in (("tv", 7), ("radio", 6)):
            for i, r in enumerate(DATA[kind]):
                self.assertEqual(len(r), size, (kind, r))
                self.assertEqual(r[0], i + 1)
                self.assertIsInstance(r[1], str)
                self.assertTrue(0 <= r[2] < ng)
                self.assertTrue(0 <= r[3] < na)
                self.assertTrue(r[4] is None or re.fullmatch(r"\d\d", r[4]))
                self.assertTrue(r[5].startswith("https://"), (kind, r))
        for r in DATA["tv"]:
            self.assertRegex(r[5].split("?")[0], r"\.m3u8$")
            self.assertTrue(r[6] is None or isinstance(r[6], str))

    def test_filter_ambits_are_the_ones_of_the_data(self):
        for a in DATA["ambits"]:
            self.assertIn("'%s'" % a, JS)
        for label in ("Nacionales", "Autonómicas", "Locales", "Temáticas"):
            self.assertIn(label, JS)


class TvSiteTest(unittest.TestCase):
    def test_nav_entry_in_the_shell(self):
        side = HTML[HTML.index("<!-- shell:side:start -->"):HTML.index("<!-- shell:side:end -->")]
        self.assertRegex(side, r'<a class="sh-a" href="tv\.html" aria-current="page">[^\n]*?TV y radio</a>')
        directo = (WEB / "directo.html").read_text(encoding="utf-8")
        self.assertIn('href="tv.html"', directo)
        mapa = (WEB / "mapa.html").read_text(encoding="utf-8")
        self.assertIn('<a href="tv.html" id="m-tv">', mapa)

    def test_sitemap_lists_the_page(self):
        sm = (WEB / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("<loc>https://0xdaniellopez.github.io/spain-strategy-map/tv.html</loc>", sm)

    def test_readme_lists_the_page_and_hls(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("web/tv.html", readme)
        self.assertIn("web/vendor/hls/", readme)

    def test_no_em_dash_no_forbidden_word_no_adsb(self):
        for name, text in (("tv.html", HTML), ("tv.js", JS), ("tv.css", CSS)):
            self.assertNotIn("\u2014", text, name)
            self.assertNotRegex(text, r"\bC" + "iv", name)
            self.assertNotIn("adsb.lol", text, name)
        self.assertNotIn("logo", JS.lower())


if __name__ == "__main__":
    unittest.main()

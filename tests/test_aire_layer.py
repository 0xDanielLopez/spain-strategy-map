"""Air quality layer of mapa.html: wiring in home.js, the credit text, the ICA categories (run in node), the sprite icon, the theme variable and the versions of the page."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "home" / "home.css").read_text(encoding="utf-8")
SPRITE = (ROOT / "web" / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")


class AireLayerTest(unittest.TestCase):
    def test_layer_is_wired(self):
        for needle in ("aire: false", "'gdacs', 'fires', 'aire', 'traffic'];", "aire: ['🌬️', 'Calidad del aire (MITECO)', '']", "function setAire", "function drawAire",
                       "setAire(on)", "aireAttr()", "drawAire();", "layerFailed('aire')", "['Tiempo', ['weather', 'aire']]", "aire: ['wind', '#38a2ce']", "Europe/Madrid"):
            self.assertIn(needle, JS)
        self.assertNotIn("\u2014", JS)

    def test_call_sites(self):
        # exact call sites, so a needle cannot be satisfied by the definition alone
        for needle in ("const ai = aireAt(px, py); if (ai) return aireTip(ai);", "else if (k === 'aire') setAire(on);", "if (on !== st.layers.aire) setAire(on);",
                       "k === 'aire' || k === 'traffic' ? hasTrains()", "st.layers.aire ? aireAttr() : ''", "<b>${esc(s.name || s.id)}</b>"):
            self.assertIn(needle, JS)
        self.assertGreaterEqual(JS.count("aireLegend();"), 3)  # renderLegend, renderAttr, setAire

    def test_legend_and_tooltip_follow_the_election_views(self):
        # drawTop() returns before drawAire() in the province and 'g' election views: the legend and the hit test must not show stations there
        self.assertIn("const aiElHidden = () => EL.on && elReady() && (elProvMode() || EL.kind === 'g');", JS)
        self.assertIn("!aiElHidden() && !AI.err", JS)
        self.assertIn("|| aiElHidden()) return null;", JS)

    def test_reading_time_carries_the_full_date_on_another_day(self):
        self.assertIn("`del ${d} a las ${hm}`", JS)
        self.assertIn("'1 estación'", JS)

    def test_it_is_fetched_only_on_turn_on_and_not_by_show_all(self):
        self.assertIn("const LAYER_LIVE = ['trains', 'planes'];", JS)
        self.assertIn("const AIRE_TTL = 30 * 60 * 1000", JS)
        self.assertIn("Date.now() - AI.at > AIRE_TTL", JS)
        self.assertEqual(JS.count("${liveUrl()}/aire`"), 1)
        self.assertNotIn("setInterval(aire", JS)
        self.assertNotRegex(JS, r"setTimeout\(aireLoad")

    def test_only_stations_inside_the_map_are_drawn(self):
        self.assertIn("proj.hidden(e.lon, e.lat)", JS)
        self.assertIn("!inMapBox(x, y)", JS)

    def test_credit_and_legend_text(self):
        self.assertIn("Aire: MITECO, datos provisionales de las redes autonómicas y locales.", JS)
        self.assertIn("Calidad del aire: NO₂ de la última hora", JS)
        self.assertIn("NO₂ de la última hora; categorías del índice oficial (ICA).", JS)
        self.assertIn("No mide NO₂", JS)
        self.assertIn(" · fuera de rango, se ignora", JS)
        for name in ("Buena", "Razonablemente buena", "Regular", "Desfavorable", "Muy desfavorable", "Extremadamente desfavorable"):
            self.assertIn(f"'{name}'", JS)
        for rgb in ("56,162,206", "50,161,94", "241,229,73", "200,52,65", "110,22,29", "162,91,164"):
            self.assertIn(f"'rgb({rgb})'", JS)

    def test_only_the_no2_colouring_is_shipped(self):
        block = JS.split("/* aire layer")[1].split("/* traffic layer")[0]
        for bad in ("AIRE_VAR", "AI.pol", "AI_NEUTRAL", "aiQuint", "CC BY"):  # one colouring, by the hourly NO2; MITECO data is not CC BY
            self.assertNotIn(bad, block)
        self.assertNotIn("\u2014", CSS)

    def test_nodata_colour_comes_from_a_css_variable_of_both_themes(self):
        self.assertEqual(len(re.findall(r"--al-nodata:", CSS)), 2)
        self.assertIn("css('--al-nodata'", JS)

    def test_icon_and_versions(self):
        self.assertIn('<symbol id="i-wind"', SPRITE)
        v = re.search(r"lucide-sprite\.svg\?v=(\d+)", HTML).group(1)
        self.assertEqual(v, "9")
        self.assertIn(f"const ICONS = 'icons/lucide-sprite.svg?v={v}#i-'", JS)
        self.assertRegex(HTML, r"home/home\.js\?v=(9[1-9]|\d{3})")


class AiCatTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_categories_at_the_band_edges(self):
        bands = re.search(r"^const AI_BANDS = .*?;$", JS, re.M).group(0)
        cat = re.search(r"^const aiCat = .*?\n};$", JS, re.M | re.S).group(0)
        cases = [("NO2", v, e) for v, e in ((0, 0), (40, 0), (40.4, 0), (40.5, 1), (41, 1), (90, 1), (91, 2), (120, 2), (121, 3), (230, 3), (231, 4), (340, 4),
                                            (341, 5), (1000, 5), (1000.4, 5), (1001, None), (-1, None), ("NaN", None), (None, None))]
        cases += [("SO2", 100, 0), ("SO2", 101, 1), ("PM25", 25, 2), ("PM25", 26, 3), ("PM10", 1200, 5), ("PM10", 1201, None), ("O3", 240, 3), ("O3", 241, 4)]
        src = re.search(r"^const isNum = .*$", JS, re.M).group(0) + "\n" + bands + "\n" + cat + "\n" + \
              "const cases = " + json.dumps(cases) + ";\n" + \
              "console.log(JSON.stringify(cases.map(([p, v, e]) => aiCat(p, v === 'NaN' ? NaN : v === null ? undefined : v))));\n"
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.js"
            f.write_text(src, encoding="utf-8")
            out = subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [e for _, _, e in cases])


if __name__ == "__main__":
    unittest.main()

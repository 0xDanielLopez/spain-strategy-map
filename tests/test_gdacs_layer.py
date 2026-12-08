"""GDACS alerts layer of mapa.html: wiring in home.js, the credit text, the sprite icon, the hash key, the theme hook and the versions of the page."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "home" / "home.css").read_text(encoding="utf-8")


class GdacsLayerTest(unittest.TestCase):
    def test_layer_is_wired(self):
        for needle in ("gdacs: false", "'quakes', 'gdacs', 'fires', 'aire', 'traffic'];", "gdacs: ['⚠️', 'Alertas GDACS (30 días)', '']", "function setGdacs", "function drawGdacs", "`${liveUrl()}/gdacs`",
                       "setGdacs(on)", "gdacsAttr()", "drawGdacs();", "layerFailed('gdacs')", "['Riesgos', ['quakes', 'gdacs', 'fires']]", "gdacs: ['triangle-alert', '#f28c28']", "Europe/Madrid"):
            self.assertIn(needle, JS)
        self.assertNotIn("\u2014", JS)

    def test_it_is_fetched_only_on_turn_on_and_not_by_show_all(self):
        self.assertIn("const LAYER_LIVE = ['trains', 'planes'];", JS)
        self.assertIn("Date.now() - GD.at > GDACS_TTL", JS)
        self.assertEqual(JS.count("/gdacs`"), 1)
        self.assertNotIn("setInterval(gdacs", JS)
        self.assertNotRegex(JS, r"setTimeout\(gdacsLoad")

    def test_tooltip_names_the_place_in_spanish(self):
        # GDACS writes "Flood in Portugal"; the tooltip must not show that English text
        self.assertIn("function gdTitle(it)", JS)
        self.assertIn("Spain: 'España'", JS)
        self.assertIn("Portugal: 'Portugal'", JS)
        self.assertIn("<b>${esc(gdTitle(it))}</b>", JS)
        self.assertNotIn("${esc(it.name || 'sin nombre')}", JS)

    def test_only_events_inside_the_map_are_drawn(self):
        self.assertIn("proj.hidden(e.lon, e.lat)", JS)
        self.assertIn("!inMapBox(x, y)", JS)

    def test_credit_text(self):
        self.assertIn("Alertas: GDACS (Comisión Europea JRC y ONU OCHA), solo indicativas", JS)

    def test_spanish_type_names_and_levels(self):
        for t in ("EQ: 'Terremoto'", "TC: 'Ciclón tropical'", "FL: 'Inundación'", "VO: 'Volcán'", "DR: 'Sequía'", "WF: 'Incendio forestal'"):
            self.assertIn(t, JS)
        for c in ("green: '#3fae5a'", "orange: '#f28c28'", "red: '#d7263d'", "green: 'verde'", "orange: 'naranja'", "red: 'roja'"):
            self.assertIn(c, JS)

    def test_outline_comes_from_a_css_variable_of_both_themes(self):
        self.assertEqual(len(re.findall(r"--gd-edge:", CSS)), 2)
        self.assertIn("gdEdge: css('--gd-edge'", JS)
        self.assertIn("gT.strokeStyle = TH.gdEdge", JS)  # read at paint time; applyTheme() calls readTheme() and redraws

    def test_icon_and_versions(self):
        sprite = (ROOT / "web" / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")
        self.assertIn('<symbol id="i-triangle-alert"', sprite)
        v = re.search(r"lucide-sprite\.svg\?v=(\d+)", HTML).group(1)
        self.assertEqual(v, "9")
        self.assertIn(f"const ICONS = 'icons/lucide-sprite.svg?v={v}#i-'", JS)
        self.assertRegex(HTML, r"home/home\.js\?v=(8[8-9]|9\d)")


if __name__ == "__main__":
    unittest.main()

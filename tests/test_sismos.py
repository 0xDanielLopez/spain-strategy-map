"""Earthquakes layer of mapa.html: wiring in home.js, the credit text, the sprite icon, the hash key and the versions of the page."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "home" / "home.css").read_text(encoding="utf-8")


class QuakesLayerTest(unittest.TestCase):
    def test_layer_is_wired(self):
        for needle in ("quakes: false", "'radars', 'bano', 'edar', 'quakes', 'gdacs', 'fires', 'aire', 'traffic'];", "quakes: ['〰️', 'Terremotos (10 días)', '']", "function setQuakes", "function drawQuakes",
                       "`${liveUrl()}/quakes`", "setQuakes(on)", "quakesAttr()", "drawQuakes();", "layerFailed('quakes')", "['Riesgos', ['quakes', 'gdacs', 'fires']]",
                       "quakes: ['activity', '#e8743b']", "hora peninsular", "Europe/Madrid", "Datos de hace un rato"):
            self.assertIn(needle, JS)
        self.assertNotIn("—", JS)

    def test_it_is_fetched_only_on_turn_on_and_not_by_show_all(self):
        self.assertIn("const LAYER_LIVE = ['trains', 'planes'];", JS)  # "Mostrar todo" may turn quakes on: one small request
        self.assertIn("Date.now() - QK.at > QUAKE_TTL", JS)
        self.assertIn("QUAKE_TTL = 5 * 60 * 1000", JS)
        self.assertNotIn("setInterval(quakes", JS)
        self.assertNotRegex(JS, r"setTimeout\(quakesLoad")

    def test_credit_text(self):
        self.assertIn("Terremotos: Instituto Geográfico Nacional (IGN), licencia compatible con CC BY 4.0", JS)

    def test_colours_come_from_css_variables_of_both_themes(self):
        for v in ("--quake-1", "--quake-2", "--quake-3"):
            self.assertEqual(len(re.findall(re.escape(v) + ":", CSS)), 2, v)

    def test_icon_and_versions(self):
        sprite = (ROOT / "web" / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")
        self.assertIn('<symbol id="i-activity"', sprite)
        v = re.search(r"lucide-sprite\.svg\?v=(\d+)", HTML).group(1)
        self.assertGreaterEqual(int(v), 4)
        self.assertIn(f"const ICONS = 'icons/lucide-sprite.svg?v={v}#i-'", JS)


if __name__ == "__main__":
    unittest.main()

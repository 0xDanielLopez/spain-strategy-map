"""Road incidents layer of mapa.html (DGT, relay /traffic): wiring in home.js, the credit text, the legend, the sprite icon, the hash key, the theme hook and the versions of the page."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "home" / "home.css").read_text(encoding="utf-8")


class TrafficLayerTest(unittest.TestCase):
    def test_layer_is_wired(self):
        for needle in ("traffic: false", "'gdacs', 'fires', 'aire', 'traffic'];", "traffic: ['🚧', 'Incidencias de tráfico (DGT)', '']", "function setTraffic", "function drawTraffic", "`${liveUrl()}/traffic`",
                       "setTraffic(on)", "trafficAttr()", "drawTraffic();", "layerFailed('traffic')", "['Tráfico', ['radars', 'traffic']]", "traffic: ['traffic-cone', '#f2a516']", "Europe/Madrid",
                       "trafficAt(px, py)", "trafficTip(tf)"):
            self.assertIn(needle, JS)
        self.assertNotIn("\u2014", JS)

    def test_it_is_fetched_only_on_turn_on_and_not_by_show_all(self):
        self.assertIn("const LAYER_LIVE = ['trains', 'planes'];", JS)
        self.assertIn("Date.now() - DGI.at > TRAFFIC_TTL", JS)
        self.assertIn("TRAFFIC_TTL = 2 * 60 * 1000", JS)
        self.assertEqual(JS.count("/traffic`"), 1)
        self.assertNotIn("setInterval(traffic", JS)
        self.assertNotRegex(JS, r"setTimeout\(trafficLoad")

    def test_only_incidents_inside_the_map_are_drawn(self):
        self.assertIn("proj.hidden(e.lon, e.lat)", JS)
        self.assertIn("!inMapBox(x, y)", JS)

    def test_colours_order_and_names(self):
        for c in ("cierre: '#d7263d'", "accidente: '#9b1d64'", "obras: '#f2a516'", "retencion: '#f28c28'", "meteo: '#3b82c4'", "otro: '#8a949b'"):
            self.assertIn(c, JS)
        self.assertIn("['otro', 'obras', 'meteo', 'retencion', 'accidente', 'cierre']", JS)
        for n in ("cierre: 'Corte'", "accidente: 'Accidente'", "obras: 'Obras'", "retencion: 'Retención'", "meteo: 'Tiempo'", "otro: 'Otras'"):
            self.assertIn(n, JS)
        self.assertIn("view.k >= 4 ? 4 : 2.5", JS)

    def test_credit_legend_and_count_text(self):
        self.assertIn("Tráfico: DGT (CC BY).", JS)
        self.assertIn("class=\"tleg\"", JS)
        self.assertIn("'ninguna ahora'", JS)
        self.assertIn("incidencias`", JS)
        self.assertIn("function trafficLegend", JS)
        self.assertIn(".tdot{", CSS)

    def test_outline_comes_from_a_css_variable_of_both_themes(self):
        self.assertEqual(len(re.findall(r"--tr-edge:", CSS)), 2)
        self.assertIn("trEdge: css('--tr-edge'", JS)
        self.assertIn("gT.strokeStyle = TH.trEdge", JS)  # read at paint time; applyTheme() calls readTheme() and redraws

    def test_icon_and_versions(self):
        sprite = (ROOT / "web" / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")
        self.assertIn('<symbol id="i-traffic-cone"', sprite)
        v = re.search(r"lucide-sprite\.svg\?v=(\d+)", HTML).group(1)
        self.assertEqual(v, "9")
        self.assertIn(f"const ICONS = 'icons/lucide-sprite.svg?v={v}#i-'", JS)
        self.assertRegex(HTML, r"home/home\.js\?v=(89|9\d)")
        self.assertRegex(HTML, r"home/home\.css\?v=(5[8-9]|[6-9]\d)")


if __name__ == "__main__":
    unittest.main()

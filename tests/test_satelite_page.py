"""satelite.html: the IGN orthophoto with the municipality outlines (MapLibre GL JS, self-hosted). Library from the repo, never a CDN;
the outlines from data/municipios_geo.json; credits for the IGN and GISCO; the theme hook; the entry in the navigation of mapa.html;
the privacy note about the requests to ign.es."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HTML = (WEB / "satelite.html").read_text(encoding="utf-8")
JS = (WEB / "satelite" / "satelite.js").read_text(encoding="utf-8")
CSS = (WEB / "satelite" / "satelite.css").read_text(encoding="utf-8")
VENDOR = WEB / "vendor" / "maplibre-6.21.0"


class SatelitePageTest(unittest.TestCase):
    def test_library_is_self_hosted(self):
        self.assertIn('href="vendor/maplibre-6.21.0/maplibre-gl.css"', HTML)
        self.assertIn("from '../vendor/maplibre-6.21.0/maplibre-gl.mjs'", JS)
        for name in ("maplibre-gl.mjs", "maplibre-gl-worker.mjs", "maplibre-gl.css", "LICENSE.txt", "README.md"):
            self.assertTrue((VENDOR / name).is_file(), name)
        for text in (HTML, JS, CSS):
            self.assertNotRegex(text, r"unpkg\.com|jsdelivr|cdnjs|api\.maptiler|mapbox\.com")

    def test_vendor_keeps_the_repo_rules(self):
        for p in VENDOR.iterdir():
            self.assertNotIn("\u2014", p.read_text(encoding="utf-8"), p.name)
        self.assertIn("BSD", (VENDOR / "LICENSE.txt").read_text(encoding="utf-8"))

    def test_data_and_shared_search_index(self):
        self.assertRegex(JS, r"\.\./data/municipios_geo\.json\?v=\d+")
        self.assertIn("'../data/buscar.json?v=1'", JS)  # the same URL as the sidebar search, so one download
        self.assertIn("../data/buscar.json?v=1", (WEB / "shell" / "shell.js").read_text(encoding="utf-8"))

    def test_credits_are_on_the_map(self):
        self.assertIn("PNOA", JS)
        self.assertIn("CC BY 4.0 scne.es", JS)
        self.assertIn("© EuroGeographics para los límites administrativos", JS)

    def test_credits_visible_without_the_attribution_control(self):
        # Below 1100 px MapLibre folds its attribution behind a button, so the card note carries both notices.
        note = re.search(r'<p class="sat-note">(.*?)</p>', HTML, re.S).group(1)
        self.assertIn("© EuroGeographics", note)
        self.assertIn("Ortofoto: PNOA, IGN", note)
        self.assertIn("Límites aproximados (escala 1:1 millón)", HTML)

    def test_theme_hook_and_shell_wiring(self):
        self.assertIn("addEventListener('themechange', repaint)", JS)
        self.assertIn("shell.onPick(", JS)
        self.assertIn("shell.setMunicipality(", JS)
        self.assertIn("hash: false", JS)  # MapLibre never writes its camera into the page hash, which holds #m=
        self.assertRegex(HTML, r'<body class="sh sat">')
        self.assertIn('html[data-theme="dark"] .sat .maplibregl-ctrl-icon', CSS)

    def test_states_for_failures(self):
        self.assertIn("WebGL2", JS)
        self.assertIn("No se pudieron cargar los límites", JS)
        self.assertIn("La ortofoto del IGN no responde", JS)
        self.assertIn("<noscript>", HTML)

    def test_in_the_navigation_the_sitemap_and_the_privacy_note(self):
        mapa = (WEB / "mapa.html").read_text(encoding="utf-8")
        self.assertRegex(mapa, r'<a href="satelite\.html" id="m-sat">.*?#i-satellite"/></svg>Satélite</a>')
        self.assertIn("satelite.html", (WEB / "sitemap.xml").read_text(encoding="utf-8"))
        privacy = (ROOT / "PRIVACY.md").read_text(encoding="utf-8")
        self.assertIn("satelite.html", privacy)
        self.assertIn("www.ign.es", privacy)

    def test_no_em_dash(self):
        for text in (HTML, JS, CSS):
            self.assertNotIn("\u2014", text)


if __name__ == "__main__":
    unittest.main()

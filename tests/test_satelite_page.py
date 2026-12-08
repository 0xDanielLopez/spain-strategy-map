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
        self.assertIn("©&nbsp;EuroGeographics", note)  # the sign never wraps away from the name
        self.assertIn("Ortofoto: PNOA, IGN", note)
        self.assertIn("callejero: IGN Base", note)
        self.assertIn("CC BY 4.0", note)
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

    def test_three_views_photo_first(self):
        # owner's choice 06-12 (variant C): Foto / Foto con calles / Callejero, the clean photo on entry
        self.assertIn("const VIEWS = [['foto', 'Foto'], ['calles', 'Foto con calles'], ['gris', 'Callejero']];", JS)
        self.assertEqual(JS.count("Foto con calles"), 1)
        self.assertIn("setBase('foto')", JS)
        self.assertIn('<div class="sat-base" id="sat-base" role="group" aria-label="Vista" hidden></div>', HTML)
        self.assertNotIn("'Mapa'", JS)  # "Mapa" is the link to mapa.html; the view is "Callejero"

    def test_ign_base_layers(self):
        self.assertIn("https://www.ign.es/wmts/ign-base?", JS)
        self.assertIn("IGNB('IGNBaseOrto')", JS)
        self.assertIn("IGNB('IGNBase-gris', 'jpeg')", JS)
        self.assertIn("Callejero: <a href=\"https://www.ign.es/\" rel=\"noopener\">IGN Base</a> (CC BY 4.0 scne.es)", JS)
        # draw order: photo, grey map, hit area, limits, streets above the thin limits, then hover and selection
        order = [JS.index("{ id: '" + i + "'") for i in ("orto", "gris", "m-hit", "m-case", "m-line", "calles", "m-hover", "m-sel-case", "m-sel")]
        self.assertEqual(order, sorted(order))
        self.assertIn("ev.sourceId === 'calles') return", JS)  # a missing street tile over the photo is not a page error
        self.assertIn("El callejero del IGN no responde", JS)  # the grey map alone: say so, like the photo
        self.assertIn("bounds: [-18.99, 27.01, 4.99, 43.99]", JS)  # IGNBaseOrto answers 400 outside its tile limits

    def test_view_stays_out_of_the_url(self):
        for bad in ("URLSearchParams", "location.search", "window.__sat", "VARIANT", "jumpTo"):
            self.assertNotIn(bad, JS)
        self.assertNotIn(".sat-base.sw", CSS)
        self.assertNotRegex(JS, r"location\.hash\s*=[^=][^;]*base")
        self.assertEqual(len(re.findall(r"location\.hash\s*=[^=]", JS)), 1)  # only #m= for the municipality

    def test_repaint_survives_loading_tiles(self):
        # isStyleLoaded() is false while any tile loads: a view or theme change made mid-pan must still repaint
        body = JS[JS.index("function repaint()"):JS.index("function setTerr")]
        self.assertNotIn("isStyleLoaded()) return", body)
        self.assertIn("!S.ready) return", body)

    def test_css_reset_and_asset_versions(self):
        self.assertIn("*,*::before,*::after{box-sizing:border-box}", CSS)
        self.assertIn("body.sat{margin:0;overflow:hidden}", CSS)
        self.assertIn('href="satelite/satelite.css?v=3"', HTML)
        self.assertIn('src="satelite/satelite.js?v=3"', HTML)

    def test_no_em_dash(self):
        for text in (HTML, JS, CSS):
            self.assertNotIn("\u2014", text)


if __name__ == "__main__":
    unittest.main()

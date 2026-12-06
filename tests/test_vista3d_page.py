"""The Vista 3D page (web/vista3d.html + web/vista3d/vista3d.js + vista3d.css): files, links, data version, hash state, wording guards."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "vista3d.html").read_text(encoding="utf-8")
JS = (WEB / "vista3d" / "vista3d.js").read_text(encoding="utf-8")
CSS = (WEB / "vista3d" / "vista3d.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class Vista3dPageTest(unittest.TestCase):
    def test_links_and_assets_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', HTML)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"vista3d.html points to a missing file: {r}")
        for css in ("ciudad/ciudad.css", "informe/informe.css", "vista3d/vista3d.css"):
            self.assertIn(css, HTML)
        self.assertIn('<a class="back" href="./">Volver a España</a>', JS)
        self.assertIn('href="./"', HTML)

    def test_js_links_resolve(self):
        links = set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS)) | set(
            re.findall(r"""getJSON\('([^']+)'\)""", JS))
        self.assertIn("../data/world.json", links)
        self.assertIn("../data/city/sevilla/world.json", links)
        for l in links:
            self.assertTrue((WEB / "vista3d" / l).resolve().is_file(), f"vista3d.js points to a missing file: {l}")

    def test_same_data_version_as_the_map(self):
        d = _d(MAPA, "home/home.js")
        self.assertIsNotNone(_d(HTML, "vista3d/vista3d.js"))
        self.assertEqual(d, _d(HTML, "vista3d/vista3d.js"))
        self.assertIn("searchParams.set('v', DATA_V)", JS)
        self.assertIn('role="alert"', JS)
        self.assertIn("Cargando", HTML)

    def test_hash_state_and_lazy_city(self):
        self.assertIn(".get('t') === 'sevilla'", JS)
        self.assertIn("t=sevilla", JS)
        self.assertIn("hashchange", JS)
        self.assertIn("popstate", JS)
        # Sevilla is fetched only by its loader (run when its tab opens), never at start
        self.assertEqual(JS.count("getJSON('../data/city/sevilla/world.json')"), 1)
        self.assertIn("if (!p.built)", JS)

    def test_touch_and_accessibility(self):
        self.assertIn("touch-action:pan-y", CSS)
        self.assertIn('aria-pressed', JS)
        self.assertIn('aria-label="Orientación"', JS)
        self.assertIn('aria-label="Acercar"', JS)
        self.assertIn("focus-visible", (WEB / "ciudad" / "ciudad.css").read_text(encoding="utf-8"))

    def test_honest_labels_and_sources(self):
        self.assertIn("cada hexágono es la altitud media de su celda", JS)
        self.assertIn("No son edificios: cada hexágono de 150 m sube según su población estimada", JS)
        self.assertIn("exagerada × ", JS)
        self.assertIn("NOAA ETOPO1", JS)
        self.assertIn("1.000 hab. = ", JS)

    def test_no_maqueta_strip_no_game_words_no_long_dash(self):
        self.assertNotIn("Maqueta vista", JS + HTML)
        self.assertNotIn(".mq{", CSS)
        text = HTML + JS + CSS
        for pat in (r"\bCiv\b", r"lente", r"consejer", r"ganador", r"marcador", r"duelo", r"\bpartida\b"):
            self.assertIsNone(re.search(pat, text), pat)
        self.assertNotIn("\u2014", text)

    def test_data_has_what_the_page_reads(self):
        w = json.loads((WEB / "data" / "world.json").read_text(encoding="utf-8"))
        for k in ("grid", "width", "height", "insets", "elev", "elev_max", "water", "cover", "owner", "states", "tables", "attribution", "relief"):
            self.assertIn(k, w)
        c = json.loads((WEB / "data" / "city" / "sevilla" / "world.json").read_text(encoding="utf-8"))
        for k in ("grid", "water", "cover", "owner", "pop", "pct", "states", "scope", "tables", "attribution"):
            self.assertIn(k, c)
        self.assertIn("developed", c["pct"])
        for k in ("hex_population", "sections", "census_year", "note"):
            self.assertIn(k, c["scope"])

    def test_no_raw_cell_numbers_or_grid_size(self):
        self.assertIsNone(re.search(r"celda (?:'\s*\+|\$\{)", JS), "a cell is named by its raw number")
        self.assertNotIn("kpi('Malla'", JS)
        self.assertNotIn("['Malla', E.grid.cols + ' × ' + E.grid.rows + ' = '", JS)
        self.assertIn("zona sin municipio", JS)
        self.assertIn("kpi('Altitud media de la celda más alta'", JS)
        self.assertIn("kpi('Punto más alto'", JS)
        w = json.loads((WEB / "data" / "world.json").read_text(encoding="utf-8"))
        for k in ("county", "counties"):
            self.assertIn(k, w)

    def test_morocco_under_canarias_inset_is_flat(self):
        self.assertIn("underInset", JS)
        self.assertRegex(JS, r"E\.owner\[i\] === -2 && G\.X\[i\] >= insB\.x0")
        self.assertRegex(JS, r"const hgt = \(i\) => \(E\.water\[i\] === 0 && !underInset\(i\)")

    def test_dark_theme_hook(self):
        self.assertIn("addEventListener('themechange'", JS)
        self.assertIn("function readTheme()", JS)
        self.assertIn('html[data-theme="dark"]{--v3-ground', CSS)
        self.assertIn('class="sh"', HTML.replace("<body class=\"sh\"", 'class="sh"'))
        # no light-only literal left in the paint code (the colour values live in readTheme and the data ramps)
        paint = JS.split("readTheme();", 1)[1]
        for lit in ("rgba(255,255,255", "rgba(22,33,31", "'#16211f'", "'#4c5b57'", "'#6b7773'", "'#7d8a86'", "MUTED", "[169, 199, 217]", "[236, 234, 228]"):
            self.assertNotIn(lit, paint, lit)



if __name__ == "__main__":
    unittest.main()

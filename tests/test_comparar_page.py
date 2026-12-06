"""The Comparar page (web/comparar.html + web/comparar/comparar.js + comparar.css): files, links, data version, hash state, no game words, no long dashes."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "comparar.html").read_text(encoding="utf-8")
JS = (WEB / "comparar" / "comparar.js").read_text(encoding="utf-8")
CSS = (WEB / "comparar" / "comparar.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class CompararPageTest(unittest.TestCase):
    def test_links_and_assets_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', HTML)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"comparar.html points to a missing file: {r}")
        for css in ("ciudad/ciudad.css", "informe/informe.css", "comparar/comparar.css"):
            self.assertIn(css, HTML)
        self.assertIn('<a class="back" href="./">Volver a España</a>', JS)
        self.assertTrue((WEB / "municipio.html").is_file())
        self.assertIn('href="municipio.html#m=', JS)

    def test_js_links_resolve(self):
        for l in set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS)):
            self.assertTrue((WEB / "comparar" / l).resolve().is_file(), f"comparar.js points to a missing file: {l}")

    def test_same_data_version_as_the_map(self):
        d = _d(MAPA, "home/home.js")
        self.assertIsNotNone(_d(HTML, "comparar/comparar.js"))
        self.assertEqual(d, _d(HTML, "comparar/comparar.js"))
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, HTML)
        self.assertIn("searchParams.set('v', DATA_V)", JS)

    def test_hash_state_uses_the_map_keys(self):
        self.assertIn("p.get('m')", JS)
        self.assertIn("p.get('c')", JS)
        self.assertIn("'#m=' + a + '&c=' + b", JS)
        self.assertIn("popstate", JS)
        self.assertIn("hashchange", JS)
        self.assertIn("DEF_A = '41091'", JS)
        self.assertIn("DEF_B = '50297'", JS)

    def test_internal_anchors_do_not_reset_the_pair(self):
        m = re.search(r"function onNav\(\)[^\n]*", JS).group(0)
        self.assertIn("has('m')", m)
        self.assertIn("has('c')", m)
        self.assertLess(m.index("has('m')"), m.index("pairFromHash()"))

    def test_same_municipality_is_a_notice(self):
        self.assertIn("el mismo municipio dos veces", JS)

    def test_mobile_touch_and_alerts(self):
        self.assertIn("touch-action:pan-y", CSS)
        self.assertIn('role="alert"', JS)
        self.assertIn("Cargando", HTML)

    def test_no_game_words_no_similarity_no_long_dash(self):
        text = HTML + JS + CSS
        self.assertNotIn("Maqueta", text)
        self.assertNotIn(".mq{", CSS)
        self.assertIsNone(re.search(r"\bCiv\b|lente|consejer|ganador|marcador|duelo|partida|puntos|carta\b", HTML + JS))
        self.assertNotIn("\u2014", text)
        self.assertIsNone(re.search(r"parecido|gemelo", (HTML + JS).lower()))

    def test_dark_theme_hook(self):
        self.assertIn("addEventListener('themechange'", JS)
        self.assertIn("import { shell } from '../shell/shell.js?v=1'", JS)
        self.assertIn("shell.setRows(", JS)
        self.assertIn("shell.onPick(", JS)
        self.assertIn("shell.setMunicipality(", JS)
        self.assertIn('<body class="sh">', HTML)
        # no light-only colour literal left in the paint code (fallbacks live in readTheme only)
        paint = JS.split("function mapView", 1)[1].split("// ---- state in the hash", 1)[0]
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,6}\b", paint))
        self.assertIn('html[data-theme="dark"]', CSS)
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,6}\b", re.sub(r"--cmp-[a-z-]+:#[0-9a-fA-F]+", "", CSS)))

    def test_data_has_what_the_page_reads(self):
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        cols = simple["munis"]["cols"]
        for k in ("income", "age_mean", "unemployment", "density", "foreign", "higher_education", "single_households", "under18", "growth", "elderly", "poverty", "population"):
            self.assertIn(k, cols)
            self.assertIn(k, {i["key"] for i in simple["indicators"]} | {"population"})
        for code in ("41091", "50297", "51001", "52001"):
            self.assertIn(code, simple["shapes"]["munis"])
            self.assertIn(code, simple["munis_centroid"])
        for k in ("sources", "shapes_note"):
            self.assertIn(k, simple["meta"])


if __name__ == "__main__":
    unittest.main()

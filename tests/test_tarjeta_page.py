"""The Tarjeta page (web/tarjeta.html + web/tarjeta/tarjeta.js + tarjeta.css): files, links, data version, hash state, no game words, no long dashes."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "tarjeta.html").read_text(encoding="utf-8")
JS = (WEB / "tarjeta" / "tarjeta.js").read_text(encoding="utf-8")
CSS = (WEB / "tarjeta" / "tarjeta.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")
GAME = [r"\bCiv\b", r"lente", r"consejer", r"ganador", r"marcador", r"duelo"]


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class TarjetaPageTest(unittest.TestCase):
    def test_links_and_assets_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', HTML)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"tarjeta.html points to a missing file: {r}")
        for css in ("ciudad/ciudad.css", "informe/informe.css", "tarjeta/tarjeta.css"):
            self.assertIn(css, HTML)
        self.assertIn('<a class="back" href="./">', JS)
        self.assertIn('href="./"', HTML)

    def test_js_links_resolve(self):
        links = set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS))
        self.assertTrue(links)
        for l in links:
            self.assertTrue((WEB / "tarjeta" / l).resolve().is_file(), f"tarjeta.js points to a missing file: {l}")

    def test_same_data_version_as_the_map(self):
        d = _d(MAPA, "home/home.js")
        self.assertIsNotNone(_d(HTML, "tarjeta/tarjeta.js"))
        self.assertEqual(d, _d(HTML, "tarjeta/tarjeta.js"))
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, HTML)

    def test_data_loaded_with_version_and_error_message(self):
        self.assertIn("searchParams.set('v', DATA_V)", JS)
        self.assertIn("Cargando", HTML)
        self.assertIn('role="alert"', JS)

    def test_hash_state_and_title(self):
        self.assertIn(".get('m')", JS)
        self.assertIn("'#m=' + c", JS)
        self.assertIn("popstate", JS)
        self.assertIn("hashchange", JS)
        self.assertIn("'Tarjeta de ' + i.name + ' | España, municipio a municipio'", JS)
        self.assertIn("const DEFAULT = '41091'", JS)

    def test_card_link_download_and_share(self):
        self.assertIn("0xdaniellopez.github.io/spain-strategy-map", JS)
        self.assertIn("/municipio.html#m=", JS)
        self.assertIn("toBlob", JS)
        self.assertIn("navigator.canShare", JS)
        self.assertIn("clipboard.writeText", JS)
        self.assertIn("'tarjeta-' + slug(", JS)
        self.assertIn("pan-y", CSS)

    def test_accessibility(self):
        self.assertIn('<canvas id="cv"', JS)
        self.assertIn('role="img"', JS)
        self.assertIn("aria-label", JS)
        self.assertIn("focus-visible", (WEB / "ciudad" / "ciudad.css").read_text(encoding="utf-8"))

    def test_no_maqueta_strip_no_game_words_no_long_dash(self):
        text = HTML + JS + CSS
        self.assertNotIn("Maqueta", text)
        self.assertNotIn(".mq{", CSS)
        for pat in GAME:
            self.assertIsNone(re.search(pat, HTML + JS, re.I if pat != r"\bCiv\b" else 0), pat)
        self.assertNotIn("\u2014", text)

    def test_dark_theme_and_shell(self):
        self.assertIn('<body class="sh">', HTML)
        self.assertIn("import { shell } from '../shell/shell.js?v=1'", JS)
        self.assertIn("shell.setRows(ROWS", JS)
        self.assertIn("shell.onPick(", JS)
        self.assertIn("shell.setMunicipality(code)", JS)
        # the card (canvas and its preview) keeps its light design in both themes, on purpose and said in the code
        self.assertIn("keeps its light design in both themes", JS)
        self.assertIn("keeps its light design in both themes", CSS)
        self.assertIn("background:#fff", CSS)
        # everything around the card follows the theme: no light-only literal in the page CSS apart from the card background
        rest = CSS.replace("background:#fff}", "")
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,6}\b", re.sub(r"/\*.*?\*/", "", rest, flags=re.S)))
        self.assertIn("var(--on-accent)", CSS)
        self.assertIn("html[data-theme=\"dark\"]", CSS)

    def test_plain_anchors_keep_selection(self):
        self.assertIn("has('m')", JS)

    def test_no_web_js_import(self):
        self.assertIsNone(re.search(r"""import\s*(?:\(|[^'"]*from)\s*['"][^'"]*js/""", JS))

    def test_data_has_what_the_page_reads(self):
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        cols = simple["munis"]["cols"]
        for c in ("code", "name", "province", "ccaa", "population", "income", "age_mean", "unemployment", "density", "elderly"):
            self.assertIn(c, cols)
        keys = {i["key"]: i for i in simple["indicators"]}
        for k in ("income", "age_mean", "unemployment", "density", "elderly"):
            self.assertIn(k, keys)
            self.assertIn("higher_is", keys[k])
            self.assertIn(k, simple["nation"])
        for code in ("41091", "35016", "51001", "52001", "07040"):
            self.assertIn(code, simple["shapes"]["munis"])
            self.assertIn(code, simple["munis_centroid"])
        for k in ("sources", "shapes_note"):
            self.assertIn(k, simple["meta"])

    def test_density_shows_its_unit_without_doubling_other_units(self):
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        keys = {i["key"]: i for i in simple["indicators"]}
        self.assertEqual(keys["density"]["unit"], "hab./km\u00b2")
        self.assertEqual(keys["density"]["format"], "int")
        # only the plain-number format takes the unit from simple.json; eur, pct and years already print theirs
        self.assertIn("grp(v) + (f === 'int' && IND[k].unit ? ' ' + IND[k].unit : '')", JS)
        for f in ("eur", "pct", "years"):
            self.assertIn("f === '%s'" % f, JS)
        self.assertNotIn("unit: 'habitantes'", JS)

    def test_mapa_has_a_skip_link_to_the_map(self):
        body = MAPA.split("<body>", 1)[1].lstrip()
        self.assertTrue(body.startswith('<a class="skip" href="#map">Saltar al mapa</a>'))
        self.assertRegex(MAPA, r'<main class="map" id="map" tabindex="-1">')
        css = (WEB / "home" / "home.css").read_text(encoding="utf-8")
        self.assertIn(".skip{position:absolute;left:-999px", css)
        self.assertIn(".skip:focus{left:0}", css)
        self.assertNotRegex(css, r"\.skip[^{}]*:hover\{[^}]*underline")


if __name__ == "__main__":
    unittest.main()

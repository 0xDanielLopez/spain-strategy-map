"""The Terrorismo page (web/terrorismo.html + web/terrorismo/terrorismo.js + terrorismo.css): files, links, data version, hash state, guards (no victim names, threshold 5)."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "terrorismo.html").read_text(encoding="utf-8")
JS = (WEB / "terrorismo" / "terrorismo.js").read_text(encoding="utf-8")
CSS = (WEB / "terrorismo" / "terrorismo.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class TerrorismoPageTest(unittest.TestCase):
    def test_links_and_assets_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', HTML)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"terrorismo.html points to a missing file: {r}")
        for css in ("ciudad/ciudad.css", "informe/informe.css", "terrorismo/terrorismo.css"):
            self.assertIn(css, HTML)
        self.assertIn('<a class="back" href="./">', JS)
        self.assertIn('href="./"', HTML)

    def test_js_links_resolve(self):
        links = set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS))
        self.assertEqual({"../data/simple.json", "../data/terrorismo.json", "../data/informe.json"}, links)
        for l in links:
            self.assertTrue((WEB / "terrorismo" / l).resolve().is_file(), f"terrorismo.js points to a missing file: {l}")

    def test_same_data_version_as_the_map(self):
        d = _d(MAPA, "home/home.js")
        self.assertIsNotNone(_d(HTML, "terrorismo/terrorismo.js"))
        self.assertEqual(d, _d(HTML, "terrorismo/terrorismo.js"))
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, HTML)

    def test_data_loaded_with_version_and_error_message(self):
        self.assertIn("searchParams.set('v', DATA_V)", JS)
        self.assertIn("Cargando", HTML)
        self.assertIn('role="alert"', JS)

    def test_hash_state_is_the_municipality(self):
        self.assertIn(".get('m')", JS)
        self.assertIn("'#m=' + c", JS)
        self.assertIn("popstate", JS)

    def test_community_table_becomes_cards_on_narrow(self):
        t = JS[JS.index("function tablaCcaa"):]
        t = t[:t.index("\n}")]
        for lab in ("Comunidad", "Municipios con víctimas", "Personas fallecidas"):
            self.assertIn('data-l="%s"' % lab, t)
        self.assertIn('<th class="rep">Reparto</th>', t)
        self.assertIn("1-4", t)
        narrow = CSS[CSS.index("@media (max-width:760px){\n.rk-h{display:none}"):]
        narrow = narrow[:narrow.index("\n}")]
        self.assertIn(".mtab thead,.mtab .rep{display:none}", narrow)
        self.assertIn("content:attr(data-l)", narrow)

    def test_accessibility(self):
        self.assertIn('<canvas role="img" aria-label=', JS)
        self.assertIn("focus-visible", (WEB / "ciudad" / "ciudad.css").read_text(encoding="utf-8"))
        self.assertIn('tabindex="0"', JS)

    def test_no_maqueta_strip_and_no_game_words(self):
        self.assertNotIn("Maqueta", JS + HTML)
        self.assertNotIn(".mq{", CSS)
        self.assertIsNone(re.search(r"\b(?:civ|juego|jugador)\b", (HTML + JS).lower()))

    def test_no_victim_names_no_attack_detail(self):
        # the page never ships the names of the people in the Interior list nor the word Hipercor (a single attack)
        self.assertNotIn("hipercor", (HTML + JS + CSS).lower())
        data = json.loads((WEB / "data" / "personajes.json").read_text(encoding="utf-8"))
        names = {n for rows in data["munis"].values() for r in rows for n in [r[1]] if len(n.split()) >= 2}
        self.assertGreater(len(names), 1000)
        text = HTML + "\n" + JS
        self.assertEqual([n for n in names if re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text)], [])
        self.assertNotIn("hitos", JS.lower())  # the ETA milestones are not on this page (they mention single events)
        self.assertIn("no atentados", JS)
        self.assertIn("no se publican", JS)

    def test_threshold_five_applied(self):
        t = json.loads((WEB / "data" / "terrorismo.json").read_text(encoding="utf-8"))
        self.assertEqual(5, t["meta"]["umbral"])
        self.assertIn("UMBRAL = TT.meta.umbral", JS)
        self.assertIn("n < UMBRAL ? LO", JS)  # yearly counts under the threshold are the string "1-4"
        self.assertIn("(UMBRAL - 1) * nlo", JS)  # upper end of a range
        self.assertIn("'Entre 1 y 4 personas fallecidas'", JS)
        self.assertIn("rango", JS)
        self.assertIn("class=\"b-es${isLo(a.e) ? ' lo' : ''}", JS)  # a 1-4 year is a fixed-height bar, never exact
        self.assertIn("LOH = 4", JS)

    def test_data_has_what_the_page_reads(self):
        t = json.loads((WEB / "data" / "terrorismo.json").read_text(encoding="utf-8"))
        for k in ("total", "en_espana", "extranjero", "umbral", "origen", "url", "fecha_documento", "universo", "elaboracion"):
            self.assertIn(k, t["meta"])
        self.assertTrue(set(t["municipios"].values()) - {"1-4"})
        self.assertTrue(all(v == "1-4" or v >= t["meta"]["umbral"] for v in t["municipios"].values()))
        self.assertEqual(t["meta"]["en_espana"], sum(t["anual"]["espana"].values()))
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        for code in t["municipios"]:
            self.assertIn(code, simple["shapes"]["munis"])
            self.assertIn(code, simple["munis_centroid"])
        for code in ("51001", "52001"):
            self.assertIn(code, simple["shapes"]["munis"])
        inf = json.loads((WEB / "data" / "informe.json").read_text(encoding="utf-8"))
        for k in ("first_year", "last_year"):
            self.assertIn(k, inf["terrorismo"])
        self.assertIn("terrorismo", inf["meta"]["licences"])

    def test_dark_theme_hook(self):
        self.assertIn("addEventListener('themechange'", JS)
        self.assertIn("shell/shell.js?v=1", JS)
        self.assertIn("shell.onPick(", JS)
        self.assertIn("shell.setRows(", JS)
        paint = JS[JS.index("function mapView"):JS.index("// ---- page")]
        self.assertIsNone(re.search(r"(?:fillStyle|strokeStyle)\s*=\s*'", paint), "a canvas colour is a literal, not read from the theme")
        self.assertIn('html[data-theme="dark"]{--t-es', CSS)
        self.assertNotIn('fill="#', JS)


if __name__ == "__main__":
    unittest.main()

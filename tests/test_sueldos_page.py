"""The Sueldos page (web/sueldos.html + web/sueldos/sueldos.js + sueldos.css): files, links, data version, hash state, no person names."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "sueldos.html").read_text(encoding="utf-8")
JS = (WEB / "sueldos" / "sueldos.js").read_text(encoding="utf-8")
CSS = (WEB / "sueldos" / "sueldos.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class SueldosPageTest(unittest.TestCase):
    def test_links_and_assets_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', HTML)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"sueldos.html points to a missing file: {r}")
        for css in ("ciudad/ciudad.css", "informe/informe.css", "sueldos/sueldos.css"):
            self.assertIn(css, HTML)
        self.assertIn('<a class="back"', JS)
        self.assertIn('href="./"', HTML)

    def test_js_links_resolve(self):
        for l in set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS)):
            self.assertTrue((WEB / "sueldos" / l).resolve().is_file(), f"sueldos.js points to a missing file: {l}")

    def test_same_data_version_as_the_map(self):
        d = _d(MAPA, "home/home.js")
        self.assertIsNotNone(_d(HTML, "sueldos/sueldos.js"))
        self.assertEqual(d, _d(HTML, "sueldos/sueldos.js"))
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, HTML)

    def test_data_loaded_with_version_and_error_message(self):
        self.assertIn("searchParams.set('v', DATA_V)", JS)
        self.assertIn("Cargando", HTML)
        self.assertIn('role="alert"', JS)

    def test_hash_state_is_the_municipality(self):
        self.assertIn(".get('m')", JS)
        self.assertIn("'#m=' + c", JS)
        self.assertIn("popstate", JS)

    def test_accessibility(self):
        self.assertIn('<canvas id="cv" role="img" aria-label=', JS)
        self.assertIn("focus-visible", (WEB / "ciudad" / "ciudad.css").read_text(encoding="utf-8"))
        self.assertIn('<button class="chip"', JS)

    def test_no_maqueta_strip_and_no_game_words(self):
        self.assertNotIn("Maqueta", JS + HTML)
        self.assertNotIn(".mq{", CSS)
        self.assertIsNone(re.search(r"\b(?:civ|juego|jugador)\b", (HTML + JS).lower()))

    def test_no_person_names(self):
        data = json.loads((WEB / "data" / "personajes.json").read_text(encoding="utf-8"))
        names = {r[1] for rows in data["munis"].values() for r in rows}
        names = {n for n in names if len(n.split()) >= 2}
        self.assertGreater(len(names), 1000)
        text = HTML + "\n" + JS
        hits = [n for n in names if re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text)]
        self.assertEqual(hits, [])
        self.assertIn("ISPA no publica nombres", JS)

    def test_data_has_what_the_page_reads(self):
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        cols = simple["munis"]["cols"]
        self.assertIn("mayor_pay", cols)
        self.assertEqual(len(simple["munis"]["mayor_ded"]), len(simple["munis"]["rows"]))
        for code in ("51001", "52001"):
            self.assertIn(code, simple["shapes"]["munis"])
        s = json.loads((WEB / "data" / "sueldos.json").read_text(encoding="utf-8"))
        for k in ("mediana", "maximo", "tope_por_tramo", "por_dedicacion", "n_con_dato", "n_sin_remitir", "nota", "tope_nota"):
            self.assertIn(k, s["alcaldes"])
        for k in ("grupos", "notas", "documentos", "omitidas", "meta"):
            self.assertIn(k, s)


    def test_police_note_does_not_imply_guardia_civil_and_policia_nacional_are_shown(self):
        # Only Mossos are listed; the other two bodies are mentioned only in the "Lo que no está" footer.
        self.assertIn("f.cuerpo.startsWith('Mossos')", JS)
        self.assertNotIn("Guardia Civil y Policía Nacional: ${", JS)
        self.assertIn("split(' Guardia Civil y Policía Nacional: ')[0]", JS)
        foot = JS.split("Lo que no está en los datos")[1]
        self.assertIn("<b>Guardia Civil y Policía Nacional.</b>", foot)

    def test_dark_theme_hooks(self):
        # The canvas colours come from CSS variables and are repainted when the shell toggles the theme.
        self.assertIn("addEventListener('themechange'", JS)
        self.assertIn("readTheme()", JS)
        draw = JS.split("function draw()")[1].split("let pick")[0]
        self.assertNotRegex(draw, r"#[0-9a-fA-F]{3,6}\b|rgba?\(")
        self.assertNotRegex(JS.split("function readTheme")[0].split("const cssVar")[0], r"const PAL = \[")
        self.assertNotIn("background:#", JS.split("function page()")[1].split("// ---- canvas map")[0])
        self.assertIn('html[data-theme="dark"]', CSS)
        self.assertNotIn("#fff", CSS)

    def test_search_of_the_shell_selects_on_the_map(self):
        self.assertIn("shell.onPick(", JS)
        self.assertIn("shell.setRows(", JS)
        self.assertIn("shell.setMunicipality(", JS)
        self.assertIn("../shell/shell.js?v=1", JS)

if __name__ == "__main__":
    unittest.main()

"""The Personajes page (web/personajes.html + web/personajes/personajes.js + personajes.css): files, links, data version, hash state, guards (only what the file already holds, no names written in the page code)."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "personajes.html").read_text(encoding="utf-8")
JS = (WEB / "personajes" / "personajes.js").read_text(encoding="utf-8")
CSS = (WEB / "personajes" / "personajes.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class PersonajesPageTest(unittest.TestCase):
    def test_dark_theme_hook(self):
        self.assertIn("addEventListener('themechange'", JS)
        self.assertIn("../shell/shell.js?v=1", JS)
        self.assertIn("shell.onPick(", JS)
        self.assertIn("shell.setRows(", JS)
        self.assertIn('html[data-theme="dark"]', CSS)
        paint = JS.split("// ---- canvas map", 1)[1].split("function buildPick", 1)[0]
        for lit in ("'#aeb8b4'", "'#6b7773'", "'#16211f'", "'rgba(255,255,255,.55)'", "'#f2f0ea'", "Segoe UI"):
            self.assertNotIn(lit, paint)
        self.assertNotIn(chr(0x2014), JS + CSS + HTML)

    def test_links_and_assets_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', HTML)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"personajes.html points to a missing file: {r}")
        for css in ("ciudad/ciudad.css", "informe/informe.css", "personajes/personajes.css"):
            self.assertIn(css, HTML)
        self.assertIn('<a class="back"', JS)
        self.assertIn('href="./"', HTML)

    def test_narrow_comunidad_table_fits(self):
        m = re.search(r"@media \(max-width:760px\)\{(.*?)\n\}", CSS, re.S)
        self.assertTrue(m)
        narrow = m.group(1)
        self.assertIn("table-layout:fixed", narrow)
        self.assertIn(".mtab th.num{white-space:normal}", narrow)

    def test_js_links_resolve(self):
        links = set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS))
        self.assertEqual({"../data/simple.json", "../data/personajes.json"}, links)
        for l in links:
            self.assertTrue((WEB / "personajes" / l).resolve().is_file(), f"personajes.js points to a missing file: {l}")

    def test_same_data_version_as_the_map(self):
        d = _d(MAPA, "home/home.js")
        self.assertIsNotNone(_d(HTML, "personajes/personajes.js"))
        self.assertEqual(d, _d(HTML, "personajes/personajes.js"))
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, HTML)

    def test_data_loaded_with_version_and_error_message(self):
        self.assertIn("searchParams.set('v', DATA_V)", JS)
        self.assertIn("Cargando", HTML)
        self.assertIn('role="alert"', JS)

    def test_hash_state_is_the_municipality(self):
        self.assertIn(".get('m')", JS)
        self.assertIn("'#m=' + c", JS)
        self.assertIn("popstate", JS)
        self.assertIn("hashchange", JS)

    def test_ccaa_bar_is_share_of_municipios_and_sortable(self):
        self.assertIn("% de municipios con personajes", JS)
        self.assertNotIn("maxP", JS)  # the bar no longer scales the per-municipality cap of 10
        self.assertIn("tot[k]", JS)
        self.assertIn('data-k="pct"', JS)
        self.assertIn("ccaaRows('name')", JS)  # alphabetical stays the default
        self.assertIn("b.pct - a.pct", JS)
        m = re.search(r"const ccaaRows = .*", JS)
        self.assertIsNotNone(m)
        self.assertNotIn("name:", m.group(0))
        self.assertNotRegex(m.group(0), r"P\.(munis|ccaa|national)")  # no person names in that table

    def test_accessibility(self):
        self.assertIn('<canvas id="cv" role="img" aria-label=', JS)
        self.assertIn("focus-visible", (WEB / "ciudad" / "ciudad.css").read_text(encoding="utf-8"))
        self.assertIn('<button class="chip"', JS)

    def test_no_maqueta_strip_and_no_game_words(self):
        self.assertNotIn("Maqueta", JS + HTML)
        self.assertNotIn(".mq{", CSS)
        self.assertIsNone(re.search(r"\b(?:civ|juego|jugador|consejeros?)\b", (HTML + JS).lower()))

    def test_guards_fame_label_no_photos_no_new_person_data(self):
        self.assertIn("Fama = número de Wikipedias con artículo", JS)
        self.assertNotIn("<img", JS + HTML)
        self.assertNotIn("Commons", re.sub(r"no se cuentan Commons", "", JS))
        self.assertIn("Fotos, direcciones y cualquier dato nuevo de personas", JS)
        self.assertIn("hasta 10", JS)

    def test_no_person_names_in_page_code(self):
        data = json.loads((WEB / "data" / "personajes.json").read_text(encoding="utf-8"))
        names = {r[1] for rows in data["munis"].values() for r in rows}
        names = {n for n in names if len(n.split()) >= 2}
        self.assertGreater(len(names), 1000)
        text = HTML + "\n" + JS
        hits = [n for n in names if re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text)]
        self.assertEqual(hits, [])

    def test_data_has_what_the_page_reads(self):
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        for c in ("code", "name", "province", "ccaa", "population"):
            self.assertIn(c, simple["munis"]["cols"])
        for code in ("51001", "52001"):
            self.assertIn(code, simple["shapes"]["munis"])
        p = json.loads((WEB / "data" / "personajes.json").read_text(encoding="utf-8"))
        for k in ("meta", "munis", "ccaa", "national"):
            self.assertIn(k, p)
        for k in ("counts", "thresholds", "note", "fame", "query_date", "license", "url", "via_p131"):
            self.assertIn(k, p["meta"])
        for k in ("people", "municipalities", "living", "listed_in_municipalities", "unknown_code", "several_places"):
            self.assertIn(k, p["meta"]["counts"])
        self.assertTrue(all(len(v) <= 10 for v in p["munis"].values()))
        self.assertEqual(p["meta"]["counts"]["listed_in_municipalities"], sum(len(v) for v in p["munis"].values()))
        self.assertGreaterEqual(len(p["national"]), 20)
        codes = {r[0] for r in simple["munis"]["rows"]}
        self.assertTrue(set(p["munis"]) <= codes)
        ccaa = {pr["ccaa"] for pr in simple["provinces"]}
        self.assertTrue(set(p["ccaa"]) <= ccaa)


if __name__ == "__main__":
    unittest.main()


class NarrowPercentColumnTest(unittest.TestCase):
    def test_percent_column_stays_visible_on_narrow_screens(self):
        css = (Path(__file__).resolve().parent.parent / "web" / "personajes" / "personajes.css").read_text(encoding="utf-8")
        narrow = css[css.index("@media (max-width:760px){"):]
        self.assertNotIn("th.bar{display:none}", narrow)  # the % of municipios is the comunidad metric: shown as a number
        self.assertIn(".mtab td.bar .track{display:none}", narrow)


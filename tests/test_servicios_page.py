"""The Servicios page (web/servicios.html + web/servicios/servicios.js + servicios.css): files, links, data version, hash state, guards, data it reads."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "servicios.html").read_text(encoding="utf-8")
JS = (WEB / "servicios" / "servicios.js").read_text(encoding="utf-8")
CSS = (WEB / "servicios" / "servicios.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class ServiciosPageTest(unittest.TestCase):
    def test_links_and_assets_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', HTML)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"servicios.html points to a missing file: {r}")
        for css in ("ciudad/ciudad.css", "informe/informe.css", "servicios/servicios.css"):
            self.assertIn(css, HTML)
        self.assertIn('<a class="back"', JS)
        self.assertIn('href="./"', HTML)
        for a in re.findall(r'class="tnav".*?</nav>', HTML, flags=re.S)[0].split('href="#')[1:]:
            anchor = a.split('"')[0]
            self.assertIn(f'id="{anchor}"', JS + HTML, f"nav anchor #{anchor} has no target")

    def test_card_respects_function_filter(self):
        self.assertIn("const fits = (h) => !ST.fun || h.f === ST.fun;", JS)
        self.assertIn("HOSP.filter(fits)", JS)
        self.assertIn("ids.map((i) => HOSP[i]).filter(fits)", JS)
        self.assertIn("Con la función:", JS)

    def test_js_links_resolve(self):
        links = set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS))
        self.assertEqual(len(links), 3)
        for l in links:
            self.assertTrue((WEB / "servicios" / l).resolve().is_file(), f"servicios.js points to a missing file: {l}")

    def test_same_data_version_as_the_map(self):
        d = _d(MAPA, "home/home.js")
        self.assertIsNotNone(_d(HTML, "servicios/servicios.js"))
        self.assertEqual(d, _d(HTML, "servicios/servicios.js"))
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, HTML)

    def test_data_loaded_with_version_and_error_message(self):
        self.assertIn("searchParams.set('v', DATA_V)", JS)
        self.assertIn("Cargando", HTML)
        self.assertIn('role="alert"', JS)

    def test_hash_state_is_the_municipality_or_the_site(self):
        self.assertIn(".get('m')", JS)
        self.assertIn(".get('n')", JS)
        self.assertIn("'#m=' + s.sel", JS)
        self.assertIn("'#n=' + NUC[s.nuc].id", JS)
        self.assertIn("popstate", JS)

    def test_accessibility(self):
        self.assertIn('<canvas id="cv" role="img" aria-label=', JS)
        self.assertIn("focus-visible", (WEB / "ciudad" / "ciudad.css").read_text(encoding="utf-8"))
        self.assertIn('<button class="chip"', JS)
        self.assertIn('aria-label="Filtrar hospitales por función"', JS)

    def test_nuclear_table_block(self):
        self.assertIn('id="nucleares"', JS)
        self.assertIn('href="#nucleares"', HTML)
        self.assertIn("zona1.pop", JS)
        self.assertIn("zona2.pop", JS)
        self.assertIn('class="stab nq-tab"', JS)
        self.assertIn("data-l=", JS)
        self.assertIn(".nq-tab", CSS)
        self.assertIn("max-width:760px", CSS)
        self.assertIn("la central en funcionamiento más cercana", JS)

    def test_no_maqueta_strip_and_no_game_words(self):
        self.assertNotIn("Maqueta", JS + HTML)
        self.assertNotIn(".mq{", CSS)
        self.assertIsNone(re.search(r"\b(?:civ|juego|jugador)\b", (HTML + JS).lower()))

    def test_map_and_card_have_fixed_height_on_desktop(self):
        self.assertIn("#mapbox{height:min(76vh,780px)}", CSS)
        self.assertIn("overflow-y:auto", CSS)

    def test_guards(self):
        # only bodies: no person names; live power only; distance definition cited; El Cabril is a store without zones
        data = json.loads((WEB / "data" / "personajes.json").read_text(encoding="utf-8"))
        names = {r[1] for rows in data["munis"].values() for r in rows if len(r[1].split()) >= 2}
        self.assertGreater(len(names), 1000)
        text = HTML + "\n" + JS
        self.assertEqual([n for n in names if re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text)], [])
        self.assertIn("mw_live", JS)
        self.assertNotIn("mw_total", JS)
        self.assertIn("HO.meta.distance", JS)
        self.assertIn("almacen", JS)
        self.assertIn("Nada de personas", JS)

    def test_data_has_what_the_page_reads(self):
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        for c in ("code", "name", "province", "ccaa", "population"):
            self.assertIn(c, simple["munis"]["cols"])
        for k in ("w", "h", "munis", "from_world"):
            self.assertIn(k, simple["shapes"])
        self.assertIn("munis_centroid", simple)
        h = json.loads((WEB / "data" / "hospitales.json").read_text(encoding="utf-8"))
        for k in ("meta", "types", "items", "nearest"):
            self.assertIn(k, h)
        for k in ("distance", "classes", "counts", "source", "date", "license", "url"):
            self.assertIn(k, h["meta"])
        self.assertEqual(len(h["items"]), h["meta"]["counts"]["hospitals"])
        self.assertEqual(set(h["meta"]["classes"]), {"general", "especializado", "larga estancia", "salud mental", "otros"})
        n = json.loads((WEB / "data" / "nucleares.json").read_text(encoding="utf-8"))
        for k in ("meta", "sources", "items", "near"):
            self.assertIn(k, n)
        for k in ("id", "name", "kind", "estado", "muni", "x", "y", "reactors"):
            self.assertIn(k, n["items"][0])
        self.assertEqual(n["meta"]["rings"]["ring1_km"], 10)
        alm = {i for i, it in enumerate(n["items"]) if it["kind"] == "almacen"}
        self.assertTrue(alm)
        self.assertEqual([m for m, v in n["near"].items() if v[1] in alm], [])
        self.assertEqual(n["meta"]["rings"]["ring2_km"], 30)

    def test_totals_match_the_report(self):
        inf = json.loads((WEB / "data" / "informe.json").read_text(encoding="utf-8"))["servicios"]["hospitales"]
        h = json.loads((WEB / "data" / "hospitales.json").read_text(encoding="utf-8"))
        self.assertEqual(inf["total"], len(h["items"]))
        self.assertEqual(inf["beds"], sum(i["b"] for i in h["items"]))


    def test_dark_theme_hook(self):
        self.assertIn("addEventListener('themechange'", JS)
        self.assertIn("import { shell } from '../shell/shell.js", JS)
        self.assertIn("shell.setRows(", JS)
        self.assertIn("shell.onPick(", JS)
        paint = JS[JS.index("function draw()"):JS.index("let pick = null;")]
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,6}\b|rgba?\(", paint), "draw() has a literal colour: read it from the theme")
        self.assertIn('html[data-theme="dark"]', CSS)


if __name__ == "__main__":
    unittest.main()

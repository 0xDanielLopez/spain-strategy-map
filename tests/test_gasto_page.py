"""The Gasto page (web/gasto.html + web/gasto/gasto.js + gasto.css): files, links, data version, guards, data it reads."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "gasto.html").read_text(encoding="utf-8")
JS = (WEB / "gasto" / "gasto.js").read_text(encoding="utf-8")
CSS = (WEB / "gasto" / "gasto.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")
CIUDAD = (WEB / "ciudad.html").read_text(encoding="utf-8")


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class GastoPageTest(unittest.TestCase):
    def test_links_and_assets_resolve(self):
        for r in re.findall(r'\b(?:href|src)="([^"]+)"', HTML):
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"gasto.html points to a missing file: {r}")
        for css in ("ciudad/ciudad.css", "informe/informe.css", "gasto/gasto.css"):
            self.assertIn(css, HTML)
        self.assertIn('<a class="back" href="ciudad.html#c=41091"', JS)
        self.assertTrue((WEB / "ciudad.html").is_file())
        self.assertIn('href="./"', HTML)

    def test_nav_anchors_have_a_target(self):
        nav = re.findall(r'class="tnav".*?</nav>', HTML, flags=re.S)[0]
        anchors = re.findall(r'href="#([^"]+)"', nav)
        self.assertEqual(anchors, ["cada100", "proyectos", "fuentes"])
        for a in anchors:
            self.assertIn(f'id="{a}"', JS + HTML, f"nav anchor #{a} has no target")

    def test_reads_only_gasto_json(self):
        links = set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS))
        self.assertEqual(links, {"../data/gasto.json"})
        self.assertIn("searchParams.set('v', DATA_V)", JS)
        self.assertIn("Cargando", HTML)
        self.assertIn('role="alert"', JS)

    def test_same_data_version_as_the_map(self):
        d = _d(MAPA, "home/home.js")
        self.assertIsNotNone(_d(HTML, "gasto/gasto.js"))
        self.assertEqual(d, _d(HTML, "gasto/gasto.js"))
        self.assertIn('<link rel="preload" href="data/gasto.json?v=%s" as="fetch" crossorigin>' % d, HTML)

    def test_entry_links(self):
        self.assertIn('href="gasto.html"', CIUDAD)
        self.assertIn("web/gasto.html", (WEB.parent / "README.md").read_text(encoding="utf-8"))

    def test_no_em_dash_no_maqueta_no_banned_words(self):
        for name, t in (("html", HTML), ("js", JS), ("css", CSS)):
            self.assertNotIn("—", t, f"em dash in gasto {name}")
        self.assertNotIn("Maqueta", JS + HTML)
        self.assertNotIn(".mq{", CSS)
        low = (HTML + JS).lower()
        self.assertIsNone(re.search(r"despilfarro|sobrecoste|de tus impuestos|dinero pagado", low))
        self.assertIsNone(re.search(r"\b(?:civ|juego|jugador)\b", low))

    def test_attribution_and_estimates(self):
        self.assertIn("Origen de los datos: Ministerio de Hacienda", JS)
        self.assertIn("avance", JS)
        self.assertIn("al redondear a un decimal", JS)

    def test_no_centenario_while_it_is_off(self):
        self.assertIn("const CENTENARIO = false;", JS)
        self.assertNotIn("centenario", (HTML + CSS).lower())
        self.assertEqual(len(re.findall("centenario", JS, flags=re.I)), 2)  # only the constant and its comment
        p = WEB / "data" / "gasto.json"
        if p.exists():
            self.assertNotIn("centenario", p.read_text(encoding="utf-8").lower())

    def test_data_has_what_the_page_reads(self):
        p = WEB / "data" / "gasto.json"
        if not p.exists():
            self.skipTest("gasto.json not built")
        d = json.loads(p.read_text(encoding="utf-8"))
        for k in ("meta", "nombres", "sevilla"):
            self.assertIn(k, d)
        for k in ("attribution", "files", "perimetro", "magnitud", "base", "clasificacion", "url", "avance"):
            self.assertIn(k, d["meta"])
        sv = d["sevilla"]
        y = str(sv["arbol"]["year"])
        Y = sv["por_ano"][y]
        for k in ("total", "nofin", "cap9", "pop"):
            self.assertIn(k, Y)
        self.assertIn(y, d["meta"]["files"])
        self.assertIn("total", sv["cuadre"])
        pols = [p_ for a in sv["arbol"]["areas"] for p_ in a["pol"]]
        self.assertEqual(len(pols), 19)
        self.assertAlmostEqual(sum(p_["nofin"] for p_ in pols), Y["nofin"], delta=0.05)
        for p_ in pols:
            self.assertIn(p_["c"], d["nombres"])
        items = (d.get("proyectos") or {}).get("items")
        if items is not None:
            self.assertEqual(len(items), 2)
            for it in items:
                for k in ("n", "adm", "importe", "tipo", "iva", "fecha", "estado", "fuente", "url"):
                    self.assertIn(k, it)


if __name__ == "__main__":
    unittest.main()

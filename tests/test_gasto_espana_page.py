"""The Gasto de España page (web/gasto-espana.html + web/gasto-espana/gasto-espana.js + .css): files, links, data version, guards, entry links, pure parts run in node."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HTML = (WEB / "gasto-espana.html").read_text(encoding="utf-8")
JS_PATH = WEB / "gasto-espana" / "gasto-espana.js"
JS = JS_PATH.read_text(encoding="utf-8")
CSS = (WEB / "gasto-espana" / "gasto-espana.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")
DATA = WEB / "data" / "gasto_municipios.json"
URL = "https://0xdaniellopez.github.io/spain-strategy-map/gasto-espana.html"


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class GastoEspanaPageTest(unittest.TestCase):
    def test_links_and_assets_resolve(self):
        for r in re.findall(r'\b(?:href|src)="([^"]+)"', HTML):
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"gasto-espana.html points to a missing file: {r}")
        for css in ("ciudad/ciudad.css", "informe/informe.css", "gasto-espana/gasto-espana.css"):
            self.assertIn(css, HTML)
        self.assertIn('<a class="back" href="./"', JS)
        self.assertIn('href="./"', HTML)
        self.assertIn('href="gasto.html"', JS)  # Sevilla panel -> the Sevilla page
        self.assertTrue((WEB / "gasto.html").is_file())
        nav = re.findall(r'class="tnav".*?</nav>', HTML, flags=re.S)[0]
        for a in re.findall(r'href="#([^"]+)"', nav):
            self.assertIn(f'id="{a}"', JS + HTML, f"nav anchor #{a} has no target")

    def test_head_metas(self):
        self.assertIn(f'<link rel="canonical" href="{URL}">', HTML)
        self.assertIn(f'<meta property="og:url" content="{URL}">', HTML)
        self.assertIn('<meta property="og:image" content="https://0xdaniellopez.github.io/spain-strategy-map/og.png">', HTML)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', HTML)
        self.assertIn('<meta name="twitter:image"', HTML)

    def test_reads_only_simple_and_gasto_municipios(self):
        links = set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS))
        self.assertEqual(links, {"../data/simple.json", "../data/gasto_municipios.json"})
        self.assertIn("searchParams.set('v', DATA_V)", JS)
        self.assertIn("Cargando", HTML)
        self.assertIn('role="alert"', JS)

    def test_same_data_version_as_the_map(self):
        d = _d(MAPA, "home/home.js")
        self.assertIsNotNone(_d(HTML, "gasto-espana/gasto-espana.js"))
        self.assertEqual(d, _d(HTML, "gasto-espana/gasto-espana.js"))
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, HTML)

    def test_hash_state(self):
        self.assertIn(".get('m')", JS)
        self.assertIn(".get('p')", JS)
        self.assertIn("'#m=' + sel", JS)
        self.assertIn("'&p=' + curPol", JS)
        self.assertIn("popstate", JS)
        self.assertIn("hashchange", JS)

    def test_entry_links_and_listings(self):
        self.assertIn('href="gasto-espana.html">El gasto de todos los ayuntamientos', (WEB / "gasto" / "gasto.js").read_text(encoding="utf-8"))
        self.assertIn('href="gasto-espana.html"', (WEB / "informe" / "informe.js").read_text(encoding="utf-8"))
        self.assertIn("web/gasto-espana.html", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn(f"<loc>{URL}</loc>", (WEB / "sitemap.xml").read_text(encoding="utf-8"))

    def test_no_em_dash_no_maqueta_no_banned_words(self):
        for name, t in (("html", HTML), ("js", JS), ("css", CSS)):
            self.assertNotIn("—", t, f"em dash in gasto-espana {name}")
        self.assertNotIn("Maqueta", JS + HTML)
        self.assertNotIn(".mq{", CSS)
        low = (HTML + JS).lower()
        self.assertIsNone(re.search(r"despilfarro|sobrecoste|de tus impuestos|dinero pagado", low))
        self.assertIsNone(re.search(r"\b(?:civ|juego|jugador)\b", low))
        self.assertNotIn("text-decoration:underline", CSS.replace(" ", ""))
        self.assertIn("a:hover,a:focus-visible{text-decoration:none}", CSS)

    def test_guard_bullets_and_attribution(self):
        for t in ("Ayuntamiento y organismos autónomos; sin las cuentas completas de las sociedades municipales",
                  "Sin gasto en una política no significa que falte el servicio",
                  "no mide calidad, eficiencia ni necesidades",
                  "en municipios pequeños una sola obra o una subvención mueve mucho el reparto",
                  "Gris = sin datos en la descarga de 2024, no gasto cero",
                  "Por estos ajustes, las barras suman algo más de 100",
                  "Ajuste negativo en"):
            self.assertIn(t, JS)
        self.assertIn("M.attribution", JS)
        self.assertIn("Ver el detalle de Sevilla: programas, capítulos y años", JS)

    def test_no_ranking_of_municipios_by_amount(self):
        # the search lists by name; the colours group by quantile, nothing sorts municipios by a spending figure
        self.assertIn("x.n.localeCompare(y.n, 'es')", JS)
        for m in re.finditer(r"\.sort\(([^)]*(?:\([^)]*\)[^)]*)*)\)", JS):
            body = m.group(1)
            self.assertNotRegex(body, r"nofin|\.pc\b|\.pop\b|MUNIS\[", body)
        self.assertNotRegex(JS, r"(?i)ranking|los más (?:caros|ricos)|clasificaci")

    def test_shell_and_dark_theme(self):
        self.assertIn('<body class="sh">', HTML)
        self.assertIn("shell/shell.css", HTML)
        self.assertIn("import('../shell/shell.js?v=1')", JS)
        self.assertIn("SH.onPick((code) => choose(code, true))", JS)
        self.assertIn("SH.setRows(SI.munis.rows, PROV)", JS)
        self.assertIn("addEventListener('themechange'", JS)
        self.assertIn('html[data-theme="dark"]', CSS)
        # no light-only literal left in the paint code: the canvas reads the theme variables
        paint = JS[JS.index("function draw()"):JS.index("function hit(")]
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,6}\b|rgba?\(", paint), "light-only colour literal in draw()")
        legend = JS[JS.index("function legend()"):JS.index("function size()")]
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,6}\b|rgba?\(", legend))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_node_check(self):
        subprocess.run(["node", "--check", str(JS_PATH)], check=True)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_pure_parts_in_node(self):
        with tempfile.TemporaryDirectory() as td:
            mod = Path(td) / "ge.mjs"
            mod.write_text(JS, encoding="utf-8")
            script = f"""
import {{ de100, classify, splitPols }} from {json.dumps(mod.as_uri())};
const out = {{}};
out.de100 = de100(25, 200);
// 10 municipios with data: politica 'X' weighs 0..9 of 100
const munis = {{}};
for (let i = 0; i < 10; i++) munis['m' + i] = {{ nofin: 100, pol: i === 0 ? {{}} : {{ X: i }} }};
const r = classify(munis, 'X');
out.vals = Object.keys(munis).map((c) => r.vals[c]);
out.breaks = r.breaks;
out.bins = r.bins;
out.total = r.bins.reduce((a, b) => a + b, 0);
out.cls = Object.keys(munis).map((c) => r.cls[c]);
const s = splitPols({{ '16': 60, '23': 50, '31': -10, '92': 0 }}, 100);
out.pos = s.pos.map((x) => [x.k, x.p]);
out.neg = s.neg.map((x) => [x.k, x.v]);
console.log(JSON.stringify(out));
"""
            res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
        o = json.loads(res.stdout.strip().splitlines()[-1])
        self.assertEqual(o["de100"], 12.5)
        self.assertEqual(o["vals"], [0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
        self.assertEqual(o["breaks"], [1, 3, 5, 7])  # 5 quantile groups of 2 municipios each
        self.assertEqual(o["bins"], [2, 2, 2, 2, 2])
        self.assertEqual(o["total"], 10)
        self.assertEqual(o["cls"], [0, 0, 1, 1, 2, 2, 3, 3, 4, 4])
        self.assertEqual(o["pos"], [["16", 60], ["23", 50]])  # largest first, zero dropped
        self.assertEqual(o["neg"], [["31", -10]])  # negatives apart, never in the bars

    @unittest.skipUnless(DATA.is_file(), "data/gasto_municipios.json not present yet")
    def test_data_has_what_the_page_reads(self):
        g = json.loads(DATA.read_text(encoding="utf-8"))
        for k in ("source", "attribution", "license", "url", "file_date", "perimetro", "magnitud", "base", "year", "counts"):
            self.assertIn(k, g["meta"])
        self.assertIn("Origen de los datos: Ministerio de Hacienda", g["meta"]["attribution"])
        self.assertEqual(len(g["municipios"]), g["meta"]["counts"]["municipios"])
        self.assertTrue(all(1 <= len(k) <= 2 for k in g["nombres"]))
        sev = g["municipios"]["41091"]
        for k in ("nofin", "pol", "pop", "pc"):
            self.assertIn(k, sev)
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        for c in ("code", "name", "province", "population"):
            self.assertIn(c, simple["munis"]["cols"])
        for k in ("w", "h", "munis"):
            self.assertIn(k, simple["shapes"])
        self.assertTrue(set(g["municipios"]) <= set(simple["shapes"]["munis"]))
        self.assertTrue(any(v < 0 for m in g["municipios"].values() for v in m["pol"].values()), "no negative política in the data to exercise the apart list")


if __name__ == "__main__":
    unittest.main()

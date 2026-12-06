"""The report page (web/index.html + web/informe/informe.js): redirect block, links, map hash keys, no person names, canonical URL."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
INDEX = (WEB / "index.html").read_text(encoding="utf-8")
JS = (WEB / "informe" / "informe.js").read_text(encoding="utf-8")
SITE = "https://0xdaniellopez.github.io/spain-strategy-map/"
BLOCK = re.compile(r"<!-- app-redirect:start -->.*?<!-- app-redirect:end -->", re.S)


def _redirect_keys() -> set:
    m = re.search(r"var KEYS = \[([^\]]*)\]", BLOCK.search(INDEX).group(0))
    return set(re.findall(r'"([^"]+)"', m.group(1)))


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class InformePageTest(unittest.TestCase):
    def test_redirect_block_first_in_head(self):
        head = INDEX.split("<head>", 1)[1]
        self.assertTrue(re.match(r'\s*<meta charset="utf-8">\s*<!-- app-redirect:start -->', head), "redirect block must open the head")
        self.assertEqual(len(BLOCK.findall(INDEX)), 1)
        self.assertLess(INDEX.index("app-redirect:end"), INDEX.index("<title>"))

    def test_html_links_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', INDEX)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"index.html points to a missing file: {r}")

    def test_js_links_resolve(self):
        links = set(re.findall(r"""['"`]((?:\./)?[A-Za-z0-9_/.-]+\.(?:html|json|css|js|png|svg))(?:[?#][^'"`]*)?['"`]""", JS))
        links |= set(re.findall(r"(?<![\w/.])((?:mapa|ciudad|municipio)\.html)", JS))
        self.assertTrue(links)
        for l in links:
            self.assertTrue((WEB / l).is_file() or (WEB / "informe" / l).is_file(), f"informe.js points to a missing file: {l}")

    def test_map_hash_keys_are_redirect_keys(self):
        keys = _redirect_keys()
        found = re.findall(r"mapa\.html#([^'\"`\s>]*)", JS)
        self.assertTrue(found)
        for frag in found:
            frag = re.sub(r"\$\{[^}]*\}", "x", frag)
            for pair in frag.split("&"):
                self.assertIn(pair.split("=")[0], keys, f"mapa.html#{frag}: key not understood by the map")

    def test_no_hash_state_in_the_report(self):
        self.assertIsNone(re.search(r"location\.hash\s*=", JS))
        self.assertIsNone(re.search(r"location\.(?:replace|assign)\(", JS))
        self.assertIsNone(re.search(r"history\.(?:pushState|replaceState)\(", JS))
        self.assertIsNone(re.search(r"""['"`]#\w+=""", JS))

    def test_no_person_names(self):
        data = json.loads((WEB / "data" / "personajes.json").read_text(encoding="utf-8"))
        names = set()
        for rows in data["munis"].values():
            names.update(r[1] for r in rows)
        names = {n for n in names if len(n.split()) >= 2}
        self.assertGreater(len(names), 1000)
        text = INDEX + "\n" + JS
        hits = [n for n in names if re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text)]
        self.assertEqual(hits, [])

    def test_report_does_not_wait_for_simple_json(self):
        self.assertNotIn("Promise.all", JS)
        self.assertIn("Cargando mapa", INDEX)
        self.assertIn('id="map-loading"', INDEX)
        self.assertIn("No se ha podido cargar el mapa", JS)
        self.assertRegex(INDEX, r'<noscript>.*href="mapa\.html".*</noscript>')
        self.assertIn('rel="preload" href="data/simple.json', INDEX)

    def test_map_block_holds_its_room_and_reports_failures(self):
        css = (WEB / "informe" / "informe.css").read_text(encoding="utf-8")
        self.assertRegex(INDEX, r'id="mapa" data-wait')
        for sel in ("#mapa[data-wait] #chips", "#mapa[data-wait] #card:empty", "#mapa[data-fail] #card"):
            self.assertIn(sel, css)
        self.assertRegex(css, r"#map-loading\{position:absolute")
        self.assertIn("delete $('mapa').dataset.wait", JS)
        self.assertIn("try { initMap(s); } catch (e) { mapFail(e); throw e; }", JS)

    def test_phones_show_whole_kpi_subtitles_on_portada_and_sueldos(self):
        css = (WEB / "informe" / "informe.css").read_text(encoding="utf-8")
        self.assertIn("@media (max-width:760px){.kfull .kpis:not(.small) .k-s{display:block", css)
        for page in (INDEX, (WEB / "sueldos.html").read_text(encoding="utf-8")):
            self.assertRegex(page, r"<body class=\"kfull( sh)?\">")

    def test_canonical_and_og_url(self):
        self.assertIn(f'<link rel="canonical" href="{SITE}">', INDEX)
        self.assertIn(f'<meta property="og:url" content="{SITE}">', INDEX)


if __name__ == "__main__":
    unittest.main()

"""The Historia page (web/historia.html + web/historia/historia.js + historia.css): links resolve, data version shared with the map page,
hash state (#h=), the sections of the mockup, no names of people, no game vocabulary."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "historia.html").read_text(encoding="utf-8")
JS = (WEB / "historia" / "historia.js").read_text(encoding="utf-8")
CSS = (WEB / "historia" / "historia.css").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class HistoriaPageTest(unittest.TestCase):
    def test_page_files_exist(self):
        for p in ("historia.html", "historia/historia.js", "historia/historia.css"):
            self.assertTrue((WEB / p).is_file(), p)

    def test_head_like_the_report_pages(self):
        for needle in ('<meta charset="utf-8">', 'name="viewport"', "<title>", 'name="description"', 'property="og:title"', 'name="twitter:card"', 'rel="icon"', 'name="color-scheme"'):
            self.assertIn(needle, HTML)
        for css in ("ciudad/ciudad.css", "informe/informe.css", "historia/historia.css"):
            self.assertRegex(HTML, r'<link rel="stylesheet" href="%s\?v=\d+">' % re.escape(css))

    def test_html_links_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', HTML)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"historia.html points to a missing file: {r}")

    def test_js_data_files_exist(self):
        files = set(re.findall(r"getJSON\('\.\./(data/[A-Za-z0-9_./-]+\.json)'\)", JS))
        self.assertEqual(files, {"data/historia.json", "data/historia_zonas.json", "data/simple.json"})
        for f in files:
            self.assertTrue((WEB / f).is_file(), f)

    def test_shares_the_data_version_with_the_map_page(self):
        d = re.search(r'src="home/home\.js\?[^"]*?\bd=(\d+)', MAPA).group(1)
        m = re.search(r'src="historia/historia\.js\?[^"]*?\bd=(\d+)', HTML)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), d)
        self.assertIn('<script type="module" src="historia/historia.js?', HTML)
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, HTML)
        self.assertIn("searchParams.set('v', DATA_V)", JS)

    def test_back_link_brand_and_loading(self):
        self.assertRegex(HTML, r'<a class="word" href="\./">España, municipio a municipio</a>')
        self.assertRegex(HTML, r'<a class="back" href="\./">&larr; Volver a España</a>')
        self.assertIn('id="loading"', HTML)
        self.assertIn("No se han podido cargar los datos", JS)

    def test_mockup_sections_in_order(self):
        ids = re.findall(r'<section class="(?:band|blk)[^"]*"(?: id="([^"]+)")?', HTML)
        self.assertEqual([i for i in ids if i], ["mapa", "linajes", "hitos"])
        for needle in ('id="kpis"', 'id="eras"', 'id="rng"', 'id="play"', 'id="card"', 'id="lin"', 'id="hit"', 'id="credits"', 'id="fuentes"'):
            self.assertIn(needle, HTML)
        self.assertNotIn("Maqueta", HTML)
        self.assertNotIn('class="strip"', HTML + CSS)
        for t in ("La península, corte a corte", "Quién aparece en cada corte", "Las fechas clave", "Fuentes y licencias"):
            self.assertIn(t, HTML)
        for t in ("Qué cambió", "Hitos de este corte", "Entidades en este corte", "Fuente y licencia de este mapa"):
            self.assertIn(t, JS)

    def test_every_dom_id_the_script_reads_exists(self):
        ids = set(re.findall(r'\bid="([^"]+)"', HTML))
        used = set(re.findall(r"\$\('([A-Za-z0-9_-]+)'\)", JS))
        self.assertEqual(sorted(used - ids), [])

    def test_hash_state_is_h_and_listens_to_back_forward(self):
        self.assertIn("get('h')", JS)
        self.assertIn("'#h=' + H.cortes[cur].year", JS)
        self.assertIn("addEventListener('hashchange'", JS)

    def test_accessibility(self):
        self.assertIn('class="skip" href="#main"', HTML)
        self.assertIn("role=\"img\" aria-label=\"Mapa histórico", JS)
        self.assertIn('aria-label="Corte histórico"', HTML)
        self.assertIn('aria-live="polite"', HTML)
        self.assertNotIn("outline:none", CSS.replace(" ", ""))
        self.assertNotIn("outline:0", CSS.replace(" ", ""))
        self.assertRegex(HTML, r'<button class="ibtn" id="prev" type="button"')

    def test_mobile_rules(self):
        self.assertIn("@media (max-width:760px)", CSS)
        self.assertIn("overflow-x:hidden", CSS.replace(" ", ""))

    def test_no_person_names(self):
        data = json.loads((WEB / "data" / "personajes.json").read_text(encoding="utf-8"))
        names = set()
        for rows in data["munis"].values():
            names.update(r[1] for r in rows)
        names = {n for n in names if len(n.split()) >= 2}
        self.assertGreater(len(names), 1000)
        text = HTML + "\n" + JS
        hits = [n for n in names if n in text]
        self.assertEqual(hits, [])

    def test_no_game_vocabulary(self):
        text = (HTML + JS + CSS).lower()
        for w in ("civ ", "civilization", "gameplay", "jugador", "puntos de victoria"):
            self.assertNotIn(w, text)


class HistoriaLineageTapTargetTest(unittest.TestCase):
    def test_cells_min_14px_and_scroll_inside_box_on_narrow_screens(self):
        m = re.search(r"@media \(max-width:760px\)\{\.scrub\{flex-wrap:wrap\}(.*?)\n\.hit\{", CSS, re.S)
        self.assertIsNotNone(m)
        rule = re.search(r"\.lin \.cells\{([^}]*)\}", m.group(1))
        self.assertIsNotNone(rule)
        self.assertIn("repeat(35,minmax(14px,1fr))", rule.group(1))
        self.assertIn("overflow-x:auto", rule.group(1))
        self.assertIn("min-width:0", rule.group(1))
        self.assertIn("historia/historia.css?v=3", HTML)

    def test_dark_theme_has_no_light_only_literal_in_paint_code(self):
        js = (WEB / "historia" / "historia.js").read_text(encoding="utf-8")
        for lit in ("#fff", "#e8e4d8", "#aeb8b4", "#16211f"):
            self.assertNotIn(lit, js)
        self.assertIn('html[data-theme="dark"]{--hi-ink', CSS)
        self.assertIn("historia/historia.js?v=3", HTML)


class HistoriaDataTest(unittest.TestCase):
    """What the script assumes about the data it reads."""

    def test_cuts_milestones_and_zone_keys(self):
        h = json.loads((WEB / "data" / "historia.json").read_text(encoding="utf-8"))
        z = json.loads((WEB / "data" / "historia_zonas.json").read_text(encoding="utf-8"))
        n = len(h["cortes"])
        self.assertEqual(n, 35)
        self.assertIn('max="34"', HTML)  # the slider of the markup matches the cuts (the script resets it from the data anyway)
        for k in ("linajes_nombres", "trazados", "attribution", "ohm_credit", "licencia", "snapshot", "aviso"):
            self.assertIn(k, h["meta"])
        self.assertTrue(all(1 <= x["corte"] <= n for x in h["hitos"]))
        for c in h["cortes"]:
            for e in c["entidades"]:
                self.assertTrue(e.get("d") or e.get("ext") in z["d"], (c["id"], e["nombre"]))
                self.assertIn(e["linaje"], h["linajes"])

    def test_land_and_insets_come_from_the_municipal_shapes(self):
        s = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        cols = s["munis"]["cols"]
        for c in ("province", "name", "population"):
            self.assertIn(c, cols)
        by = {r[0]: r for r in s["munis"]["rows"]}
        for code, name in (("51001", "Ceuta"), ("52001", "Melilla")):
            self.assertEqual(by[code][cols.index("name")], name)
            self.assertIn(code, s["shapes"]["munis"])
            self.assertGreater(by[code][cols.index("population")], 50000)
        self.assertIn("population", s["meta"]["years"])
        self.assertEqual((s["shapes"]["w"], s["shapes"]["h"]), (1000, 919))
        self.assertEqual((json.loads((WEB / "data" / "historia.json").read_text(encoding="utf-8"))["meta"]["box"]), {"w": 1000, "h": 919})


if __name__ == "__main__":
    unittest.main()

"""index.html (the report), mapa.html (the map app, with the simple.json preload), municipio.html and ciudad.html must share the data version (d=) so both pages hit the same cached JSON; the preload matches it."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


def _d(html, script):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


class DataVersionTest(unittest.TestCase):
    def test_same_data_version(self):
        idx = (WEB / "mapa.html").read_text(encoding="utf-8")
        mun = (WEB / "municipio.html").read_text(encoding="utf-8")
        a, b = _d(idx, "home/home.js"), _d(mun, "simple/simple.js")
        self.assertIsNotNone(a)
        self.assertEqual(a, b)

    def test_city_page_shares_the_data_version(self):
        idx = (WEB / "mapa.html").read_text(encoding="utf-8")
        city = (WEB / "ciudad.html").read_text(encoding="utf-8")
        self.assertEqual(_d(idx, "home/home.js"), _d(city, "ciudad/ciudad.js"))

    def test_new_view_pages_share_the_data_version(self):
        idx = (WEB / "mapa.html").read_text(encoding="utf-8")
        d = _d(idx, "home/home.js")
        for page, script in (("sueldos.html", "sueldos/sueldos.js"), ("historia.html", "historia/historia.js"),
                             ("personajes.html", "personajes/personajes.js"), ("terrorismo.html", "terrorismo/terrorismo.js"),
                             ("servicios.html", "servicios/servicios.js"), ("tarjeta.html", "tarjeta/tarjeta.js"),
                             ("vista3d.html", "vista3d/vista3d.js"), ("comparar.html", "comparar/comparar.js")):
            with self.subTest(page=page):
                self.assertEqual(d, _d((WEB / page).read_text(encoding="utf-8"), script))

    def test_report_page_shares_the_data_version(self):
        idx = (WEB / "mapa.html").read_text(encoding="utf-8")
        rep = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIsNotNone(_d(rep, "informe/informe.js"))
        self.assertEqual(_d(idx, "home/home.js"), _d(rep, "informe/informe.js"))
        d = _d(idx, "home/home.js")
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, rep)

    def test_preload_matches_data_version(self):
        idx = (WEB / "mapa.html").read_text(encoding="utf-8")
        d = _d(idx, "home/home.js")
        m = re.search(r'<link rel="preload" href="data/simple\.json\?v=(\d+)" as="fetch" crossorigin>', idx)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), d)
        self.assertNotIn('rel="preload" href="data/', (WEB / "municipio.html").read_text(encoding="utf-8"))  # no data preload (the shell font preload is fine)


if __name__ == "__main__":
    unittest.main()


class EveryPreloadTest(unittest.TestCase):
    def test_every_data_preload_uses_the_page_data_version(self):
        # a preload with another version than the script's d= downloads the JSON twice
        for page in sorted(WEB.glob("*.html")):
            html = page.read_text(encoding="utf-8")
            ds = set(re.findall(r'src="[^"]+\.js\?[^"]*?\bd=(\d+)', html))
            for v in re.findall(r'<link rel="preload" href="data/[^"?]+\?v=(\d+)"', html):
                self.assertEqual({v}, ds, page.name)

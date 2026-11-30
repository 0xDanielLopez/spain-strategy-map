"""mapa.html (the map app, with the simple.json preload), municipio.html and ciudad.html must share the data version (d=) so both pages hit the same cached JSON; the preload matches it."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


# TODO(report step): the report page web/index.html is added to these comparisons by the step that builds it.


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

    def test_preload_matches_data_version(self):
        idx = (WEB / "mapa.html").read_text(encoding="utf-8")
        d = _d(idx, "home/home.js")
        m = re.search(r'<link rel="preload" href="data/simple\.json\?v=(\d+)" as="fetch" crossorigin>', idx)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), d)
        self.assertNotIn("preload", (WEB / "municipio.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

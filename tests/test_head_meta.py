"""Every public page has canonical, og:url, og:image and twitter:image; mapa.html has its own title and one h1."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
BASE = "https://0xdaniellopez.github.io/spain-strategy-map/"
EXCLUDED = {"estrategia.html", "municipio.html"}  # the game; a redirect page
PAGES = sorted(p for p in WEB.glob("*.html") if p.name not in EXCLUDED)


class HeadMetaTest(unittest.TestCase):
    def test_every_public_page_has_share_meta(self):
        self.assertGreaterEqual(len(PAGES), 13)
        for p in PAGES:
            html = p.read_text(encoding="utf-8")
            url = BASE if p.name == "index.html" else BASE + p.name
            with self.subTest(page=p.name):
                self.assertIn('<link rel="canonical" href="%s">' % url, html)
                self.assertIn('<meta property="og:url" content="%s">' % url, html)
                self.assertIn('<meta property="og:image" content="%sog.png">' % BASE, html)
                self.assertIn('<meta name="twitter:image" content="%sog.png">' % BASE, html)
                self.assertIn('<meta name="twitter:card" content="summary_large_image">', html)

    def test_og_image_exists(self):
        self.assertTrue((WEB / "og.png").is_file())

    def test_mapa_has_own_title_and_one_h1(self):
        html = (WEB / "mapa.html").read_text(encoding="utf-8")
        title = re.search(r"<title>(.*?)</title>", html).group(1)
        self.assertEqual(title, "Mapa de municipios | España, municipio a municipio")
        index_title = re.search(r"<title>(.*?)</title>", (WEB / "index.html").read_text(encoding="utf-8")).group(1)
        self.assertNotEqual(title, index_title)
        self.assertEqual(len(re.findall(r"<h1[ >]", html)), 1)
        self.assertIn('<h1 class="sr-only">Mapa de España por municipios</h1>', html)

    def test_no_em_dash(self):
        for p in PAGES:
            self.assertNotIn("—", p.read_text(encoding="utf-8"), p.name)


if __name__ == "__main__":
    unittest.main()

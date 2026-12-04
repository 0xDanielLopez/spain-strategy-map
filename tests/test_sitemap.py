"""web/sitemap.xml lists every public page (not the game nor the redirect) and every <loc> maps to a real file."""
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
BASE = "https://0xdaniellopez.github.io/spain-strategy-map/"
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
EXCLUDED = {"estrategia.html", "municipio.html"}


def _locs():
    root = ET.parse(WEB / "sitemap.xml").getroot()
    return [e.text.strip() for e in root.iter(NS + "loc")]


class SitemapTest(unittest.TestCase):
    def test_locs_map_to_files(self):
        locs = _locs()
        self.assertTrue(locs)
        self.assertEqual(len(locs), len(set(locs)))
        for loc in locs:
            self.assertTrue(loc.startswith(BASE), loc)
            rel = loc[len(BASE):] or "index.html"
            self.assertTrue((WEB / rel).is_file(), loc)
            self.assertNotIn(rel, EXCLUDED)

    def test_every_public_page_listed(self):
        files = {(loc[len(BASE):] or "index.html") for loc in _locs()}
        pages = {p.name for p in WEB.glob("*.html")} - EXCLUDED
        self.assertEqual(files, pages)

    def test_no_lastmod_no_emdash(self):
        text = (WEB / "sitemap.xml").read_text(encoding="utf-8")
        self.assertNotIn("lastmod", text)
        self.assertNotIn("—", text)


if __name__ == "__main__":
    unittest.main()

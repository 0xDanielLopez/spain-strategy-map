"""The front page links to every city that has a report page, and only to those."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


class CityLinksTest(unittest.TestCase):
    def test_city_pages_match_the_index(self):
        index = json.loads((WEB / "data" / "ciudad" / "index.json").read_text(encoding="utf-8"))
        codes = sorted(c["code"] for c in index["cities"])
        js = (WEB / "home" / "home.js").read_text(encoding="utf-8")
        m = re.search(r"const CITY_PAGES = \[([^\]]*)\];", js)
        self.assertIsNotNone(m, "CITY_PAGES not found in home.js")
        listed = sorted(re.findall(r"'(\d{5})'", m.group(1)))
        self.assertEqual(listed, codes)

    def test_more_menu_links_each_city_page(self):
        index = json.loads((WEB / "data" / "ciudad" / "index.json").read_text(encoding="utf-8"))
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for c in index["cities"]:
            self.assertIn(f'href="ciudad.html#c={c["code"]}"', html)


if __name__ == "__main__":
    unittest.main()

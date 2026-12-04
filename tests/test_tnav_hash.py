"""The .tnav anchors of sueldos/personajes/terrorismo must not rewrite location.hash (it holds #m=<code>)."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
PAGES = ("sueldos", "personajes", "terrorismo")


class TnavKeepsHashTest(unittest.TestCase):
    def test_tnav_click_scrolls_without_hash(self):
        for p in PAGES:
            js = (WEB / p / f"{p}.js").read_text(encoding="utf-8")
            m = re.search(r"querySelector\('\.tnav'\).*?\n\}\);\n", js, re.S)
            self.assertTrue(m, f"{p}.js has no .tnav click handler")
            h = m.group(0)
            for needle in ("preventDefault()", "scrollIntoView", "prefers-reduced-motion", ".focus("):
                self.assertIn(needle, h, f"{p}.js .tnav handler lacks {needle}")
            self.assertNotRegex(h, r"location\.hash\s*=|pushState|replaceState|location\.assign")

    def test_html_keeps_hrefs_for_no_js(self):
        for p in PAGES:
            html = (WEB / f"{p}.html").read_text(encoding="utf-8")
            nav = re.search(r'<nav class="tnav".*?</nav>', html, re.S).group(0)
            self.assertIn('href="#fuentes"', nav)


if __name__ == "__main__":
    unittest.main()

"""municipio.html on the shared shell: one search box (in the sidebar), dark-theme hooks in the page JS and CSS."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "simple" / "simple.js").read_text(encoding="utf-8")
CSS = (WEB / "simple" / "simple.css").read_text(encoding="utf-8")
HTML = (WEB / "municipio.html").read_text(encoding="utf-8")


class MunicipioShellTest(unittest.TestCase):
    def test_single_search_box_in_sidebar(self):
        self.assertEqual(HTML.count('id="q"'), 1)
        self.assertEqual(HTML.count('id="q-list"'), 1)
        self.assertNotIn('class="search"', HTML)
        self.assertRegex(HTML, r'<body class="sh"')

    def test_search_wiring_follows_the_sidebar(self):
        self.assertIn("e.target.closest('.sh-search')", JS)
        self.assertNotIn("closest('.search')", JS)
        self.assertNotRegex(JS, r"key === '/'|key === 'k'")  # the shell owns the "/" and Ctrl K shortcuts
        self.assertIn("import { shell } from '../shell/shell.js?v=1'", JS)
        self.assertIn("shell.setMunicipality(", JS)

    def test_canvas_repaints_on_theme_change(self):
        self.assertIn("addEventListener('themechange', paintMap)", JS)
        self.assertIn("removeEventListener('themechange', paintMap)", JS)

    def test_no_light_only_literal_in_paint_code(self):
        paint = JS[JS.index("function drawBase"):JS.index("function redraw")]
        self.assertEqual(re.findall(r"(?<!--halo', )'#fff'", paint), [])  # only as the fallback of css('--halo', ...)
        self.assertNotIn("strokeStyle = '#fff'", paint)
        self.assertEqual(re.findall(r"(?<!--mp-edge', )'rgba\(255,255,255", paint), [])
        self.assertIn("--halo", paint)
        self.assertIn('html[data-theme="dark"]{--mp-edge', CSS)

    def test_old_header_rules_gone(self):
        self.assertNotIn(".top-in", CSS)
        self.assertNotIn("#q{", CSS)


if __name__ == "__main__":
    unittest.main()

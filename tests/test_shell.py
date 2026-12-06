"""The shared shell of the document pages (tools/shell.py, web/shell/): blocks in step with the generator, the same navigation as mapa.html,
no duplicate ids, links to pages that exist, dark tokens, the theme script before the stylesheets and one shell.js URL for every page."""
import html as html_mod
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
spec = importlib.util.spec_from_file_location("shell_tool", ROOT / "tools" / "shell.py")
shell = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shell)
CSS = (WEB / "shell" / "shell.css").read_text(encoding="utf-8")
JS = (WEB / "shell" / "shell.js").read_text(encoding="utf-8")


def nav_of(html: str, start: str, end: str) -> list[tuple[str, str]]:
    """(label, target) of every link of a navigation block; a hash-only target of mapa.html is read as mapa.html#..."""
    i = html.index(start)
    block = html[i:html.index(end, i)]
    out = []
    for href, label in re.findall(r'<a (?:[^>]*? )?href="([^"]*)"[^>]*>(?:<svg.*?</svg>)?([^<]+)</a>', block):
        out.append((html_mod.unescape(label.strip()), html_mod.unescape(href)))
    return out


class ShellTest(unittest.TestCase):
    def test_pages_are_in_step_with_the_generator(self):
        self.assertIn("index.html", shell.migrated())
        for page in shell.migrated():
            html = (WEB / page).read_text(encoding="utf-8")
            with self.subTest(page=page):
                self.assertEqual(shell.render(page, html), html, "run python tools/shell.py")
                for name in ("theme", "head", "side", "bar"):
                    self.assertEqual(html.count(shell.MARK % (name, "start")), 1)
                    self.assertEqual(html.count(shell.MARK % (name, "end")), 1)
                self.assertRegex(html, r'<body[^>]*class="[^"]*\bsh\b')

    def test_no_duplicate_ids(self):
        for page in shell.migrated():
            ids = re.findall(r'\bid="([^"]+)"', (WEB / page).read_text(encoding="utf-8"))
            self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [], page)

    def test_navigation_is_the_one_of_mapa(self):
        mapa = (WEB / "mapa.html").read_text(encoding="utf-8")
        want = [(lab, ("mapa.html" + h) if h.startswith("#") else h) for lab, h in nav_of(mapa, '<nav class="snav"', "</nav>")]
        self.assertGreaterEqual(len(want), 17)
        for page in shell.migrated():
            html = (WEB / page).read_text(encoding="utf-8")
            got = nav_of(html, '<nav class="sh-nav"', "</nav>")
            self.assertEqual(got, want, page)

    def test_links_point_to_pages_that_exist(self):
        for page in shell.migrated():
            html = (WEB / page).read_text(encoding="utf-8")
            side = html[html.index("<!-- shell:side:start -->"):html.index("<!-- shell:side:end -->")]
            for h in re.findall(r'<a [^>]*href="([^"#?]*)', side):
                if h.startswith("http") or h in ("", "./"):
                    continue
                self.assertTrue((WEB / h).is_file(), (page, h))
            for h in re.findall(r'data-mhref="([^"#]*)', side):
                self.assertTrue((WEB / h).is_file(), (page, h))

    def test_index_never_puts_key_value_state_in_its_own_hash(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        side = html[html.index("<!-- shell:side:start -->"):html.index("<!-- shell:side:end -->")]
        self.assertIn("data-nohash", side)
        self.assertNotIn("data-mhref", side)
        self.assertNotRegex(side, r'href="#[a-z]+=')

    def test_icons_are_in_the_sprite(self):
        sprite = (WEB / "icons/lucide-sprite.svg").read_text(encoding="utf-8")
        for page in shell.migrated():
            for i in set(re.findall(r"lucide-sprite\.svg\?v=\d+#(i-[a-z0-9-]+)", (WEB / page).read_text(encoding="utf-8"))):
                self.assertIn('id="%s"' % i, sprite, page)

    def test_theme_script_runs_before_the_page_paints_and_shell_css_comes_last(self):
        for page in shell.migrated():
            html = (WEB / page).read_text(encoding="utf-8")
            with self.subTest(page=page):
                self.assertLess(html.index('localStorage.getItem("theme")'), html.index('rel="stylesheet"'))
                css_links = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)
                self.assertEqual(css_links[-1], "shell/shell.css?v=%d" % shell.CSS_V)
                self.assertEqual(html.count('name="color-scheme"'), 1)
                self.assertEqual(html.count('name="theme-color"'), 1)

    def test_dark_tokens_and_prefixed_selectors(self):
        self.assertIn('html[data-theme="dark"]{', CSS)
        for tok in ("--bg:#101214", "--surface:#181b1e", "--accent:#2cc4b0", "--nodata:#3a3f44", "--seq-1:#163a36", "--seq-5:#8fe0d2"):
            self.assertIn(tok, CSS)
        # the shell's own rules only use sh- classes and ids (page classes appear only under the dark fixes or body.sh .top)
        own = CSS.split("/* Dark fixes", 1)[0]
        for sel in re.findall(r"(?:^|})\s*([^{}@/]+)\{", own):
            for part in sel.split(","):
                part = part.strip()
                if not part or part.startswith((":root", "html[data-theme", "html.sh-js", "html:not(.sh-js)", "body.sh", "#sh-", ".sh-", "from", "to")):
                    continue
                self.fail("shell.css rule without the sh- prefix: " + part)

    def test_pages_import_the_same_shell_url(self):
        for p in WEB.glob("*/*.js"):
            for v in re.findall(r"shell/shell\.js\?v=(\d+)", p.read_text(encoding="utf-8")):
                self.assertEqual(int(v), shell.JS_V, p.name)

    def test_search_uses_the_small_index_and_five_columns(self):
        self.assertIn("../data/buscar.json?v=", JS)
        self.assertIn("from '../simple/search.js?v=1'", JS)

    def test_no_em_dash(self):
        for t in (CSS, JS, (ROOT / "tools" / "shell.py").read_text(encoding="utf-8")):
            self.assertNotIn("\u2014", t)


if __name__ == "__main__":
    unittest.main()

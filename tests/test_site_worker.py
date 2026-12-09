"""site/wrangler.jsonc (Cloudflare Workers static assets): pages answer at their .html address, the home at /.

With the default html_handling ("auto-trailing-slash") Cloudflare sent mapa.html to /mapa with a 307 on every
internal link; "none" serves each file at its own path, like GitHub Pages, and web/_redirects rewrites / to
index.html (200, same URL), the only path "none" leaves without a file. Checked on workers.dev on 09-12-2026.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


def _config() -> dict:
    text = (ROOT / "site" / "wrangler.jsonc").read_text(encoding="utf-8")
    return json.loads("\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//")))


def _rules() -> list:
    lines = (WEB / "_redirects").read_text(encoding="utf-8").splitlines()
    return [line.split() for line in lines if line.strip() and not line.lstrip().startswith("#")]


class SiteWorkerTest(unittest.TestCase):
    def test_assets_serve_web_as_is(self):
        assets = _config()["assets"]
        self.assertEqual(assets["directory"], "../web")
        self.assertEqual(assets["html_handling"], "none")

    def test_home_is_a_rewrite_not_a_redirect(self):
        self.assertIn(["/", "/index.html", "200"], _rules())

    def test_redirects_never_move_a_page(self):
        # every rule is a 200 rewrite to an existing file: no 3xx, so canonical .html addresses stay put
        for source, target, status in _rules():
            self.assertEqual(status, "200", source)
            self.assertTrue((WEB / target.lstrip("/")).is_file(), target)

    def test_internal_page_links_use_html_addresses(self):
        # under "none", /mapa (no .html) is a 404 on the Worker: no page may link to a page without .html
        pages = {p.stem for p in WEB.glob("*.html")}
        for page in WEB.glob("*.html"):
            for href in re.findall(r'href="([^"#?:]+)', page.read_text(encoding="utf-8")):
                self.assertNotIn(href.strip("./"), pages, f"{page.name}: {href}")


if __name__ == "__main__":
    unittest.main()

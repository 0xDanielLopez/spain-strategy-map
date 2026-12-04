"""The Pages deploy minifies only the page assets, with pinned tools and no install scripts, never the game or the data."""
import unittest
from pathlib import Path

WF = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")


class PagesMinifyTest(unittest.TestCase):
    def test_pinned_tools_without_install_scripts(self):
        self.assertIn("--ignore-scripts", WF)
        self.assertIn("npm ci --prefix tools/minify --ignore-scripts", WF)
        lock = (Path(__file__).resolve().parent.parent / "tools" / "minify" / "package-lock.json").read_text(encoding="utf-8")
        self.assertIn('"integrity"', lock)  # every transitive package pinned by hash

    def test_game_and_data_are_skipped(self):
        self.assertIn("web/js/*|web/css/*|web/data/*) continue", WF)

    def test_each_file_is_checked_and_failure_does_not_block_the_deploy(self):
        self.assertIn('node --check "$f.min.js" && mv "$f.min.js" "$f"', WF)
        step = WF[WF.index("- name: Minify page assets"):WF.index("- uses: actions/upload-pages-artifact")]
        self.assertIn("continue-on-error: true", step)

    def test_minifiers_never_run_with_the_deploy_token(self):
        build = WF[WF.index("  build:"):WF.index("  deploy:")]
        self.assertIn("Minify page assets", build)
        self.assertNotIn("id-token", build)
        self.assertNotIn("pages: write", build)
        self.assertNotIn("npm", WF[WF.index("  deploy:"):])


if __name__ == "__main__":
    unittest.main()

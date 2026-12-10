"""Every public page links the repo, the MIT licence and PRIVACY.md (one fixed line in the footer, or the mapa menu)."""
import pathlib
import unittest

WEB = pathlib.Path(__file__).resolve().parent.parent / "web"
REPO = "https://github.com/0xDanielLopez/spain-strategy-map"
LINKS = [REPO, REPO + "/blob/main/LICENSE", REPO + "/blob/main/PRIVACY.md"]
PAGES = ["index", "mapa", "municipio", "ciudad", "comparar", "directo", "gasto", "historia", "personajes",
         "servicios", "sueldos", "tarjeta", "terrorismo", "vista3d", "gasto-espana", "tv"]


class RepoLinksTest(unittest.TestCase):
    def test_pages_link_repo_licence_privacy(self):
        for p in PAGES:
            s = (WEB / f"{p}.html").read_text(encoding="utf-8")
            self.assertIn("Código abierto", s, p)
            self.assertIn("licencia MIT", s, p)
            self.assertIn("Privacidad", s, p)
            for l in LINKS:
                self.assertIn(f'href="{l}"', s, f"{p}: missing {l}")
            self.assertEqual(s.count('class="foot-code"'), 1, p)

    def test_no_em_dash(self):
        for p in PAGES:
            self.assertNotIn("—", (WEB / f"{p}.html").read_text(encoding="utf-8"), p)


if __name__ == "__main__":
    unittest.main()

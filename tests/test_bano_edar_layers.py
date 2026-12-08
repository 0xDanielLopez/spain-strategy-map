"""Front-page wiring of the bathing-water ("bano") and wastewater-plant ("edar") layers: needles at the call sites, menu, icons, sprite v8, credits."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
SPRITE = (ROOT / "web" / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")


class WiringTest(unittest.TestCase):
    def test_state_keys_defs_and_dispatch(self):
        for needle in ("bano: false", "edar: false", "'radars', 'bano', 'edar', 'quakes', 'gdacs'",
                       "bano: ['🏖️', 'Zonas de baño', '']", "edar: ['💧', 'Depuradoras', '']",
                       "k === 'radars' || k === 'bano' || k === 'edar' || k === 'quakes'",
                       "else if (k === 'bano') { if (on !== st.layers.bano) setBano(on); }",
                       "else if (k === 'edar') { if (on !== st.layers.edar) setEdar(on); }",
                       "else if (k === 'bano') setBano(on); else if (k === 'edar') setEdar(on);",
                       "drawBano();", "drawEdar();", "banoAttr(), edarAttr()",
                       "st.layers.bano ? banoAttr() : ''", "st.layers.edar ? edarAttr() : ''",
                       "const ed = edarAt(px, py); if (ed) return edarTip(ed); const bn = banoAt(px, py); if (bn) return banoTip(bn);",
                       "areaLoad(BA, 'aguas_bano.json'", "areaLoad(ED, 'depuradoras.json'",
                       "layerFailed('bano')", "layerFailed('edar')"):
            self.assertIn(needle, JS)
        self.assertNotIn("\u2014", JS)

    def test_loaded_only_when_turned_on_and_hidden_like_radars(self):
        self.assertEqual(JS.count("banoLoad()"), 1)
        self.assertEqual(JS.count("edarLoad()"), 1)
        self.assertIn("if (HS.on || !st.layers[key] || !S.items.length) return;", JS)
        self.assertIn("if (HS.on || !st.layers[key] || !S.items.length) return null;", JS)
        self.assertIn("proj.hidden(lon, lat)", JS)
        self.assertIn("phone() ? 100 : 49", JS)

    def test_credit_only_while_on_and_from_the_file(self):
        for k in ("bano", "edar"):
            m = re.search(r"function %sAttr\(\) \{\n  if \(!st\.layers\.%s \|\| SC\.on\) return '';" % (k, k), JS)
            self.assertIsNotNone(m, k)
        for f in ("aguas_bano", "depuradoras"):
            d = json.loads((ROOT / "web" / "data" / f"{f}.json").read_text(encoding="utf-8"))
            self.assertTrue(d["meta"]["attribution"])

    def test_menu_group_icons_and_counts(self):
        self.assertIn("['Servicios', ['hospitals']], ['Agua', ['bano', 'edar']],", JS)
        self.assertIn("bano: ['waves', '#1aa7b5']", JS)
        self.assertIn("edar: ['droplets', '#6f8f3a']", JS)
        # the count reads like every other counted layer (a bare number from capas.json), no noun
        self.assertNotIn("} zonas`", JS)
        self.assertNotIn("} depuradoras`", JS)

    def test_tooltip_strings(self):
        for needle in ("Zona de baño costera", "Zona de baño de río", "Zona de baño de lago", "Zona de baño de transición (estuario)",
                       "Censo de 2025 (MITECO)", "Tamaño: ", "Carga que recibe: ", " · capacidad: ", "Tratamiento: ",
                       "más riguroso (elimina nitrógeno o fósforo)", "Rendimiento declarado (cuestionario 2023): ",
                       "'insuficiente'", "'correcto'", "'sin dato'"):
            self.assertIn(needle, JS)

    def test_four_digit_numbers_get_the_dot(self):
        self.assertIn("useGrouping: 'always'", re.search(r"const NF0 = .*", JS).group(0))
        self.assertIn("NF0.format(v) + ' h.e.'", JS)

    def test_sprite_v8_with_both_symbols(self):
        self.assertIn('<symbol id="i-waves"', SPRITE)
        self.assertIn('<symbol id="i-droplets"', SPRITE)
        self.assertIn("const ICONS = 'icons/lucide-sprite.svg?v=8#i-'", JS)
        self.assertIn("lucide-sprite.svg?v=8#", HTML)
        for p in list((ROOT / "web").glob("*.html")) + [ROOT / "web" / "satelite" / "satelite.js", ROOT / "tools" / "shell.py"]:
            t = p.read_text(encoding="utf-8")
            self.assertNotIn("lucide-sprite.svg?v=7", t, p.name)
        self.assertIn("ICONS_V = 8", (ROOT / "tools" / "shell.py").read_text(encoding="utf-8"))
        self.assertGreaterEqual(int(re.search(r"home/home\.js\?v=(\d+)", HTML).group(1)), 92)


if __name__ == "__main__":
    unittest.main()

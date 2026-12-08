"""satelite.html, phase 2: six point layers behind a 'Capas' button (popover; bottom sheet on phones), a point card and the credits of
the layers that are on. Needle tests on the shipped HTML, JS and CSS; the data files are tested in test_satelite_puntos.py."""
import json
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "satelite.html").read_text(encoding="utf-8")
JS = (WEB / "satelite" / "satelite.js").read_text(encoding="utf-8")
CSS = (WEB / "satelite" / "satelite.css").read_text(encoding="utf-8")
LAYERS = ["heritage", "airports", "ports", "stations", "energy", "nuclear"]
CAPAS = json.loads((WEB / "data" / "capas.json").read_text(encoding="utf-8"))["layers"]


class SateliteCapasTest(unittest.TestCase):
    def test_six_layers_and_their_data_paths(self):
        for k in LAYERS:
            with self.subTest(layer=k):
                self.assertIn(f"['{k}', ", JS)
                self.assertTrue((WEB / "data" / "satelite" / f"{k}.json").is_file())
        self.assertIn("'../data/' + f + '?v=1'", JS)
        self.assertIn("SAT = (f) => DATA('satelite/' + f)", JS)
        self.assertIn("SAT(k + '.json')", JS)
        self.assertIn("SAT('cifras.json')", JS)
        self.assertEqual(len(re.findall(r"^const DRAW = \[(.*?)\];", JS, re.M | re.S)[0].split(",")), 6)
        self.assertNotIn("'points_' +", JS)  # the mock-up file names are gone

    def test_layers_are_created_hidden_and_fetched_on_first_turn_on(self):
        self.assertIn("layout: { visibility: 'none' } }", JS)
        self.assertIn("S.load[k] ||= fetch(", JS)  # one fetch per layer, the promise is reused
        self.assertIn("if (S.filled.has(k)) return;", JS)  # data set once, then only visibility toggles
        self.assertIn("setLayoutProperty(l, 'visibility', on ? 'visible' : 'none')", JS)
        self.assertIn("const DRAW = ['stations', 'energy', 'ports', 'airports', 'heritage', 'nuclear'];", JS)  # fixed drawing order

    def test_energy_hides_the_nuclear_plants_while_the_nuclear_layer_is_on(self):
        self.assertIn("['!=', ['get', 't'], 'Central nuclear']", JS)
        self.assertIn("S.on.has('nuclear')", JS)

    def test_counts_come_from_capas_json(self):
        self.assertIn("fetch(DATA('capas.json'))", JS)
        self.assertIn("layers[k].count", JS)
        self.assertLess((WEB / "data" / "capas.json").stat().st_size, 20_000)
        for k in LAYERS:  # no number is hard-coded in the layer list
            self.assertRegex(JS, r"\['%s', '[^']*', '[^']*', '[^']*', '#[0-9a-f]{6}', null," % k)
            self.assertGreater(CAPAS[k]["count"], 0)

    def test_capas_button_and_popover(self):
        self.assertIn("'<span>Capas</span>", JS)
        self.assertIn("btn.setAttribute('aria-expanded', 'false')", JS)
        self.assertIn("setAttribute('aria-controls', 'ly-pop')", JS)
        self.assertIn("pop.setAttribute('aria-label', 'Capas del mapa')", JS)
        self.assertIn("<span>Cerrar</span>", JS)
        self.assertIn("r1.append($('sat-base'))", JS)  # the button joins the view buttons
        self.assertIn("(narrow.matches ? top : r1).append(btn)", JS)  # on phones it sits in the Peninsula / Canarias row
        self.assertIn("type=\"checkbox\" data-l=", JS)
        self.assertIn("'ninguna encendida'", JS)

    def test_popover_closes_on_escape_and_outside_pointerdown(self):
        self.assertIn("e.key === 'Escape' && !pop.hidden", JS)
        self.assertIn("document.addEventListener('pointerdown', (e) => { if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) open(false); })", JS)
        self.assertIn("$('sat-map').addEventListener('pointerdown', () => open(false))", JS)  # a tap on the map (map.on handlers do not see it first)
        self.assertIn("S.sheetClose = () => open(false)", JS)
        self.assertIn("if (S.sheetClose) S.sheetClose();", JS)  # opening a point closes it too
        # Escape closes the popover first, the point card only when no popover is open
        self.assertIn("e.key === 'Escape' && S.pt && ($('ly-pop') || { hidden: true }).hidden", JS)

    def test_phone_sheet_css(self):
        sheet = CSS[CSS.index("@media (max-width:1099px){\n  .ly-toprow"):]
        self.assertIn(".ly-pop{position:fixed;left:0;right:0;bottom:0", sheet)
        self.assertIn(".ly-pop .ly-lp-x{display:flex", sheet)  # the Cerrar button only shows on phones
        self.assertIn(".ly-lp-x{display:none}", CSS)
        self.assertIn(".ly-btn,.ly-back{min-height:44px}", sheet)
        self.assertIn(".ly-lr{min-height:44px}", sheet)
        self.assertIn(".ly-x{width:44px;height:44px}", sheet)

    def test_credits_only_for_layers_on_in_a_fixed_order(self):
        self.assertIn("LAYER_LIST.map((l) => l[0]).filter((k) => S.on.has(k)).map((k) => ATTR[k])", JS)
        self.assertIn("S.attr = new maplibregl.AttributionControl(", JS)
        self.assertIn("m.removeControl(S.attr)", JS)  # rebuilt on every change
        self.assertIn("if (S.base) setCredits();", JS)
        for k in LAYERS:
            self.assertRegex(JS, r"\n  %s: '" % k)
        for needle in ("OurAirports", "Natural Earth", "Wikidata (CC0)", "GTFS", "Global Power Plant Database v1.3", "World Nuclear Association"):
            self.assertIn(needle, JS)

    def test_new_credits_are_in_the_sources_files(self):
        src = (WEB / "data" / "sources.json").read_text(encoding="utf-8")
        for needle in ("OurAirports", "Natural Earth", "Wikidata", "GTFS", "Global Power Plant Database", "Enresa"):
            self.assertIn(needle, src)

    def test_point_card(self):
        self.assertIn("'Volver a ' + r[1]", JS)
        self.assertIn("' en este punto'", JS)  # grouped points: "2 centrales en este punto"
        self.assertIn("hit.group.length - 1) + ' más'", JS)  # the tooltip of a group
        self.assertIn("Math.hypot(x.px.x - n.px.x, x.px.y - n.px.y) < 1", JS)  # same spot = within 1 px
        self.assertIn("out.push(['Posición', 'aproximada'])", JS)
        self.assertIn("if (it.ap)", JS)
        self.assertIn("S.map.getCanvas().style.cursor = 'pointer'", JS)
        self.assertIn("coarse.matches ? 14 : 6", JS)  # a bigger hit box for fingers
        for noun in ("centrales", "aeropuertos", "puertos", "estaciones", "bienes", "instalaciones"):
            self.assertIn(noun + "'", JS)

    def test_municipality_figures(self):
        self.assertIn("function figures(c)", JS)
        for needle in ("'Población'", "'Densidad'", "'Renta neta media por persona'", "sin dato"):
            self.assertIn(needle, JS)

    def test_layers_are_not_in_the_url(self):
        self.assertEqual(len(re.findall(r"location\.hash\s*=[^=]", JS)), 1)  # only #m= for the municipality
        self.assertNotRegex(JS, r"(history\.(push|replace)State|location\.(search|replace|assign))")
        self.assertNotIn("URLSearchParams", JS)

    def test_html_has_no_mockup_leftovers_and_new_versions(self):
        self.assertNotIn("data-mq", HTML)
        self.assertNotIn('class="mq"', HTML)
        self.assertNotIn("mq/", HTML)
        self.assertIn('href="satelite/satelite.css?v=4"', HTML)
        self.assertIn('src="satelite/satelite.js?v=4"', HTML)
        self.assertRegex(HTML, r'<html lang="es">')

    def test_no_leftovers_and_no_em_dash(self):
        for text in (HTML, JS, CSS):
            for needle in ("data-mq", "__mq", "mq-chips", "MOCK-UP", "Maqueta", "MQ ==", "markReady"):
                self.assertNotIn(needle, text)
            self.assertNotIn("\u2014", text)
            self.assertNotRegex(text, r"\bCiv")

    def test_icons_used_are_in_the_sprite(self):
        sprite = (WEB / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")
        for icon in ("layers", "x", "castle", "plane", "anchor", "train-front", "zap", "atom"):
            self.assertIn(f'id="i-{icon}"', sprite)


if __name__ == "__main__":
    unittest.main()

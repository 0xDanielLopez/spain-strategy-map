"""satelite.html: the three official thematic raster maps chosen inside the Capas popover (usos del suelo, zonas inundables, altitud).
Sources and layers, on-demand source, radio group in the popover, official legends, credits, bounded retry, no URL state, repo rules."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HTML = (WEB / "satelite.html").read_text(encoding="utf-8")
JS = (WEB / "satelite" / "satelite.js").read_text(encoding="utf-8")
CSS = (WEB / "satelite" / "satelite.css").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
LEGENDS = WEB / "satelite" / "legends"


class SateliteTematicosTest(unittest.TestCase):
    def test_three_official_sources_and_layers(self):
        self.assertIn("const IDEE = 'https://servicios.idee.es'", JS)
        self.assertIn("'/wms-inspire/ocupacion-suelo', 'LU.ExistingLandUse'", JS)
        self.assertIn("'/wms-inspire/riesgos-naturales/inundaciones', 'NZ.Flood.Fluvial' + sc", JS)
        self.assertIn("SCEN = { T10: '10 años', T100: '100 años', T500: '500 años' }", JS)
        self.assertIn("thmSc: 'T100'", JS)
        self.assertIn("'/wmts/mdt?request=GetTile", JS)
        self.assertIn("Layer=EL.ElevationGridCoverage", JS)
        self.assertEqual(JS.count("maxzoom: 18,"), 3)
        self.assertIn("bounds: [-19.2, 26.9, 5.2, 44.1]", JS)
        self.assertIn("EPSG:3857&BBOX={bbox-epsg-3857}", JS)

    def test_source_added_on_demand_below_the_limits(self):
        init = JS[JS.index("const S = {"):JS.index("\n", JS.index("const S = {"))]
        self.assertIn("thm: null", init)
        self.assertNotIn("servicios.idee.es", HTML)
        # the style at load holds no thematic source: addSource only inside thmAdd, which only setMap/onSc/Reintentar call
        self.assertEqual(JS.count("m.addSource(src, { type: 'raster'"), 1)
        self.assertEqual(len(re.findall(r"\bthmAdd\(\)", JS)), 4)  # the definition's call sites: setMap, retry button, scenario, plus `function thmAdd()`
        self.assertIn("}, 'm-case'); // above the photo, below the limits and the points", JS)
        self.assertIn("'raster-fade-duration': 0", JS)

    def test_radio_group_inside_the_capas_popover(self):
        self.assertIn("<p class=\"tm-h\">Puntos de interés</p>", JS)
        self.assertIn("<p class=\"tm-h\">Mapas temáticos</p><div class=\"tm-rg\" role=\"radiogroup\"", JS)
        self.assertIn('<input type="radio" name="thm" value="" checked><span class="tm-tn">Ninguno</span>', JS)
        for name in ("Usos del suelo", "Zonas inundables (ríos)", "Altitud"):
            self.assertIn(f"name: '{name}'", JS)
        self.assertIn("Escenario · periodo de retorno", JS)
        self.assertIn("pop.innerHTML = `<div class=\"ly-lp-h ly-hd\">${headHTML()}</div><p class=\"tm-h\">Puntos de interés</p><div class=\"ly-lp-list\">${rowsHTML()}</div>${radiosHTML()}", JS)
        self.assertRegex(CSS, r"\.ly-pop\{max-height:calc\(100vh - 190px\);overflow-y:auto\}")
        self.assertRegex(CSS, r"@media \(max-width:1099px\)\{[^@]*\.ly-pop\{max-height:78%\}")

    def test_legends_exist_and_are_referenced(self):
        for k in ("usos", "inund", "alt"):
            f = LEGENDS / f"{k}.png"
            self.assertTrue(f.is_file(), k)
            self.assertEqual(f.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            self.assertLess(f.stat().st_size, 60_000, k)
            self.assertIn(f"legend: 'satelite/legends/{k}.png'", JS)
        for url in ("ocupacion-suelo/leyendas/lu.existinglanduse.default.png",
                    "inundaciones/leyendas/riesgos-naturales-fluvial.png", "wmts/mdt/leyendas/Elevaciones.png"):
            self.assertIn(url, JS)
        self.assertIn("background:#fff;border:1px solid var(--line);border-radius:8px;padding:8px", CSS)  # the white plate, both themes
        for text in ("Leyenda y datos: ", "Leyenda completa", "CORINE Land Cover 2018", "SIOSE 2014", "SIOSE de Alta Resolución 2017",
                     "Escenarios de probabilidad, no avisos de inundación",
                     "Sin sombreado no significa ausencia de peligro: solo se estudian los tramos con riesgo potencial"):
            self.assertIn(text, JS)

    def test_credits_only_while_the_map_is_visible(self):
        self.assertIn("credit: 'Usos del suelo: IGN, Sistema Cartográfico Nacional (CC BY 4.0 scne.es)'", JS)
        self.assertIn("credit: 'Zonas inundables: Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), autor y propietario de la información'", JS)
        self.assertIn("credit: 'Altitud: IGN, Modelo Digital del Terreno (CC BY 4.0 scne.es)'", JS)
        self.assertIn("...(S.thm && !S.thmHidden ? [THM[S.thm].credit] : [])", JS)

    def test_card_pane_states(self):
        for text in ("Ver foto", "Volver al mapa", "Quitar mapa", "La foto queda debajo", "Reintentar", "Opacidad",
                     "'Mapa: ' + T.name", "no responde ahora. La foto sigue aquí.", "Cargando el mapa de "):
            self.assertIn(text, JS)
        self.assertIn("S.thmOp < 1", JS)  # 'La foto queda debajo' shown at 100 %
        self.assertIn("S.thmT.err > 0 && S.thmT.ok === 0 ? 'fail' : 'ok'", JS)  # failed = refused and none loaded once settled

    def test_bounded_retry(self):
        self.assertIn("const RETRY_MAX = 2, RETRY_MS = 3000;", JS)
        self.assertIn("st === 'ok' && S.thmT.err > 0 && S.thmT.ok > 0 && S.thmRetry < RETRY_MAX && !S.thmRT", JS)
        self.assertIn("setTimeout(thmRetry, RETRY_MS, S.thmSrc)", JS)
        self.assertIn("+ '&_r=' + S.thmRetry", JS)
        self.assertIn("S.thmRetry = 0;", JS[JS.index("function thmAdd()"):JS.index("function thmErr")])  # reset only when a new source is made
        self.assertEqual(JS.count("S.thmRetry++"), 1)
        self.assertIn("clearTimeout(S.thmRT)", JS)
        self.assertIn("if (src !== S.thmSrc || !S.thm || S.thmHidden) return;", JS)

    def test_choice_is_not_in_the_url(self):
        tail = JS[JS.index("// ---------------------------------------------------------------- mapas temáticos"):]
        self.assertNotRegex(tail, r"location\.hash|history\.(push|replace)State|URLSearchParams|setHash")
        self.assertIn("never written to the URL", JS)

    def test_no_mockup_leftovers_and_repo_rules(self):
        for text in (HTML, JS, CSS):
            for w in ("data-mq", "__mq3", "Maqueta", "MAQUETA", "tm-sat3", "sat3.css", "\u2014"):
                self.assertNotIn(w, text, w)
            self.assertNotIn("Civ", text)
        self.assertNotIn("window.__", JS)
        self.assertNotIn("servicios.idee.es", HTML)

    def test_readme_lists_the_three_services(self):
        self.assertIn("ocupacion-suelo", README)
        self.assertIn("riesgos-naturales/inundaciones", README)
        self.assertIn("https://servicios.idee.es/wmts/mdt", README)
        self.assertIn("autor y propietario de la información", README)
        self.assertNotIn("\u2014", README[README.index("Usos del suelo (WMS"):][:2500])


if __name__ == "__main__":
    unittest.main()

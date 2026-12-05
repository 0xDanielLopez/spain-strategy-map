"""MITERD charging sites: DATEX II 3 parsing (a synthetic file), recarga.json checks, the committed file and the front-page wiring of the layer."""

import json
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from pipeline.build import recarga as build
from pipeline.sources import miterd_recarga as src

ROOT = Path(__file__).resolve().parent.parent

NS = ('xmlns:d2="http://datex2.eu/schema/3/d2Payload" xmlns:com="http://datex2.eu/schema/3/common" xmlns:egi="http://datex2.eu/schema/3/energyInfrastructure" '
      'xmlns:fac="http://datex2.eu/schema/3/facilities" xmlns:loc="http://datex2.eu/schema/3/locationReferencing" xmlns:locx="http://datex2.eu/schema/3/locationExtension"')


def point(w):
    return f"<egi:refillPoint><egi:connector><egi:maxPowerAtSocket>{w}</egi:maxPowerAtSocket></egi:connector></egi:refillPoint>"


def site(op, muni, lat, lon, powers, name="Sitio privado"):
    pts = "".join(point(w) for w in powers)
    return (f"<egi:energyInfrastructureSite><fac:name><com:values><com:value>{name}</com:value></com:values></fac:name><fac:locationReference>"
            f"<loc:_locationReferenceExtension><loc:facilityLocation><locx:address>"
            f"<locx:addressLine><locx:text><com:values><com:value>Dirección: Calle Falsa 1</com:value></com:values></locx:text></locx:addressLine>"
            f"<locx:addressLine><locx:text><com:values><com:value>Municipio: {muni}</com:value></com:values></locx:text></locx:addressLine>"
            f"</locx:address></loc:facilityLocation></loc:_locationReferenceExtension><loc:coordinatesForDisplay><loc:latitude>{lat}</loc:latitude>"
            f"<loc:longitude>{lon}</loc:longitude></loc:coordinatesForDisplay></fac:locationReference>"
            f"<fac:operator><fac:name><com:values><com:value>{op}</com:value></com:values></fac:name></fac:operator>"
            f"<egi:energyInfrastructureStation>{pts}</egi:energyInfrastructureStation></egi:energyInfrastructureSite>")


def doc_xml(*sites):
    return ET.fromstring(f"<d2:payload {NS}><com:publicationTime>2026-12-05T10:16:37+01:00</com:publicationTime>"
                         f"<egi:energyInfrastructureTable>{''.join(sites)}</egi:energyInfrastructureTable></d2:payload>")


XML = doc_xml(
    site("ENDESA X WAY, S.L.", "Palma", 39.5948, 2.63586, ["350000.0", "22000.0"]),
    site("Ayuntamiento de Vedra", "Acebeda, La", 40.8, -3.6, ["7400.0"]),
    site("Tesla Spain SLU", "Palma", 39.6, 2.6, ["bad"]),
    site("Fuera SL", "Paris", 48.85, 2.35, ["22000.0"]),  # outside Spain: dropped
    site("Sin Puntos SL", "Palma", 39.6, 2.6, []),  # no charging point: dropped
)


class ParseTest(unittest.TestCase):
    def test_items_names_and_numbers(self):
        got = src.parse(XML)
        self.assertEqual(got["dropped"], 2)
        self.assertEqual(got["operators"], ["Ayuntamiento de Vedra", "Endesa X Way, S.L.", "Tesla Spain SLU"])
        self.assertEqual(got["municipalities"], ["La Acebeda", "Palma"])
        self.assertEqual(got["items"][0], [2.6359, 39.5948, 1, 1, 350, 2, 2])  # sorted by latitude; the highest power of its connectors, in kW
        self.assertEqual(got["items"][1], [2.6, 39.6, 2, 1, None, 1, 1])  # no valid power: null
        self.assertEqual(got["items"][2], [-3.6, 40.8, 0, 0, 7.4, 1, 1])

    def test_no_site_name_and_no_street_in_the_output(self):
        text = json.dumps(src.parse(XML), ensure_ascii=False)
        self.assertNotIn("Sitio privado", text)
        self.assertNotIn("Calle Falsa", text)

    def test_muni_name(self):
        self.assertEqual(src.muni_name("Acebeda, La"), "La Acebeda")
        self.assertEqual(src.muni_name("Alcora, l'"), "L'Alcora")
        self.assertEqual(src.muni_name("Arnoia, A"), "A Arnoia")
        self.assertEqual(src.muni_name("Palma"), "Palma")
        self.assertEqual(src.muni_name("Pinós, el/Pinoso"), "Pinós, el/Pinoso")


class CheckTest(unittest.TestCase):
    def doc(self):
        return build.build_doc({"date": "2026-12-05", "published": "2026-12-05", **src.parse(XML)})

    def test_meta_counts(self):
        self.assertEqual(self.doc()["meta"]["counts"], {"sites": 3, "points": 4, "connectors": 4})

    def test_small_synthetic_file_fails_only_the_catalogue_size(self):
        out = build.check_doc(self.doc(), 5_000)
        self.assertEqual([m for lv, m in out if lv == "FAIL"][0][:8], "3 sites ")
        self.assertEqual([lv for lv, _ in out].count("FAIL"), 1)

    def test_bad_items_fail(self):
        d = self.doc()
        d["items"] += [[20.0, 40.0, 0, 0, 7, 1, 1], [-3.0, 40.0, 9, 0, 7, 1, 1], [-3.0, 40.0, 0, 0, 7, 0, 1]]
        self.assertTrue(any(lv == "FAIL" and "bad rows:" in m for lv, m in build.check_doc(d, 5_000)))
        self.assertIn("FAIL", [lv for lv, m in build.check_doc(self.doc(), 999_999) if "kB" in m])


class CommittedFileTest(unittest.TestCase):
    def test_committed_file_passes_its_own_check(self):
        p = ROOT / "web" / "data" / "recarga.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        out = build.check_doc(d, p.stat().st_size)
        self.assertEqual([m for lv, m in out if lv != "PASS"], [])
        self.assertGreater(len(d["items"]), 500)  # the canvas path of the layer


class FrontPageTest(unittest.TestCase):
    def test_layer_is_wired_in_home_js_and_the_versions_moved(self):
        js = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
        for needle in ("chargers: false", "'fuel', 'chargers', 'stations'", "chargers: ['🔌', 'Puntos de recarga eléctrica', '']", "function setChargers", "function drawChargers",
                       "data/recarga.json", "setChargers(on)", "chargersAttr()", "drawChargers();", "['Energía', ['energy', 'nuclear', 'fuel', 'chargers']]",
                       "chargers: ['ev-charger', '#2f9e6e']", "layerFailed('chargers')"):
            self.assertIn(needle, js)
        self.assertNotIn("\u2014", js)
        html = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
        self.assertGreaterEqual(int(re.search(r"home/home\.js\?v=(\d+)", html).group(1)), 85)
        self.assertGreaterEqual(int(re.search(r"home/home\.css\?v=(\d+)", html).group(1)), 56)
        self.assertIn("lucide-sprite.svg?v=5#", html)
        sprite = (ROOT / "web" / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")
        self.assertIn('<symbol id="i-ev-charger"', sprite)


if __name__ == "__main__":
    unittest.main()

"""historia: ring stitching, licence rule, yaml loading, masks and output shape, on synthetic data."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from pipeline.build import historia as H
from pipeline.core import miniyaml
from pipeline.sources import ohm_historia as O


class Stitch(unittest.TestCase):
    def test_shuffled_and_reversed_ways_close_into_one_ring(self):
        a, b, c, d = (0, 0), (4, 0), (4, 4), (0, 4)
        ways = [[c, d], [b, a], [b, c], [d, a]]  # b->a reversed, others scrambled
        rings, forced = O.stitch_rings(ways)
        self.assertEqual(forced, 0)
        self.assertEqual(len(rings), 1)
        self.assertEqual(rings[0][0], rings[0][-1])
        self.assertEqual(len(set(rings[0])), 4)

    def test_closed_way_is_a_ring_and_open_chain_is_forced(self):
        sq = [(0, 0), (1, 0), (1, 1), (0, 0)]
        rings, forced = O.stitch_rings([sq, [(5, 5), (6, 5), (6, 6)]])
        self.assertEqual(len(rings), 2)
        self.assertEqual(forced, 1)
        self.assertEqual(rings[1][0], rings[1][-1])


class Licence(unittest.TestCase):
    def test_most_restrictive(self):
        self.assertEqual(O.most_restrictive([None, ""]), "CC0-1.0")
        self.assertEqual(O.most_restrictive([None, "CC-BY-4.0", "CC0-1.0"]), "CC-BY-4.0")

    def test_blocked_values_raise(self):
        for bad in ("CC-BY-SA-4.0", "ODbL-1.0", "whatever"):
            with self.assertRaises(O.LicenceError):
                O.most_restrictive([None, bad])

    def test_parse_relations_flags_blocked_way(self):
        raw = {"elements": [
            {"type": "relation", "id": 1, "tags": {"name": "x", "start_date": "0722"}, "members": [
                {"type": "way", "ref": 10, "role": "outer", "geometry": [{"lat": 0, "lon": 0}, {"lat": 0, "lon": 1}, {"lat": 1, "lon": 1}, {"lat": 0, "lon": 0}]}]},
            {"type": "way", "id": 10, "tags": {"license": "CC-BY-SA-4.0"}}]}
        rec = O.parse_relations(raw, [1])[1]
        self.assertIsNone(rec["licencia"])
        self.assertEqual(rec["start"], "722")


class Yaml(unittest.TestCase):
    def test_subset(self):
        d = miniyaml.loads('a: 1\nb: [1, "x, y"]\nc:\n  - {k: "v: w", n: null}  # c\n  - z: true\n    q: 2.5\n')
        self.assertEqual(d, {"a": 1, "b": [1, "x, y"], "c": [{"k": "v: w", "n": None}, {"z": True, "q": 2.5}]})

    def test_strict(self):
        for bad in ("a: &x 1", "a:\n\tb: 1", "a: 1\na: 2", "a: [1,\n2]"):
            with self.assertRaises(miniyaml.YamlError):
                miniyaml.loads(bad)

    def test_real_cortes_file(self):
        doc = O.load_cortes()
        self.assertEqual(len(doc["cortes"]), 35)
        ids = O.used_rel_ids(doc)
        self.assertTrue(set(ids).isdisjoint({2974349, 2974173}))  # CC BY-SA relations
        for c in doc["cortes"]:
            self.assertGreaterEqual(len(c["texto"].split(". ")), 2)
            self.assertNotIn("\u2014", c["texto"])
        self.assertEqual(set(H.LINAJE_COLORS), set(O.LINAJES))


    def _load(self, text):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "c.yaml"
            f.write_text(text, encoding="utf-8")
            return O.load_cortes(f)

    def test_trazado_entities_and_decimal_years(self):
        base = ('cortes:\n  - {id: 1, year: 1936.5, label: "a", titulo: "t", texto: "x. y.", entidades: [%s]}\n'
                '  - {id: 2, year: %s, label: "b", titulo: "t", texto: "x. y.", entidades: [{rel: 1, nombre: "A", linaje: espana}]}\n')
        ok = "{trazado: gc/zonas-1936.geojson, zona: zona_a, linaje: zona-republicana}"
        doc = self._load(base % (ok, "1936.9"))
        self.assertEqual(O.used_rel_ids(doc), [1])
        for ent, year in ((ok, "1936.5"),  # years must grow
                          ("{trazado: gc/zonas-1936.geojson, zona: zona_a, linaje: zona-republicana, nombre: \"X\"}", "1937"),  # name only from the lineage
                          ("{trazado: ../x.geojson, zona: zona_a, linaje: zona-republicana}", "1937"),
                          ("{trazado: gc/zonas-1936.geojson, linaje: zona-republicana}", "1937"),
                          ("{trazado: gc/zonas-1936.geojson, zona: zona_a, linaje: rojo}", "1937")):
            with self.assertRaises(ValueError, msg=ent):
                self._load(base % (ent, year))

    def test_hito_fuente(self):
        base = ('cortes:\n  - {id: 1, year: 1900, label: "a", titulo: "t", texto: "x. y.", entidades: [{rel: 1, nombre: "A", linaje: espana}]}\n'
                'hitos:\n  - {year: 1900, label: "1900", titulo: "t", texto: "x", corte: 1%s}\n')
        doc = self._load(base % ', fuente: "https://example.org/a.pdf"')
        self.assertEqual(doc["hitos"][0]["fuente"], "https://example.org/a.pdf")
        self._load(base % "")  # optional
        for bad in ', fuente: "http://example.org"', ', fuente: "ftp://x"', ', fuente: ""', ', fuente: "https://a b"', ", fuente: 5":
            with self.assertRaises(ValueError, msg=bad):
                self._load(base % bad)
        res = H.check_doc({"meta": {}, "linajes": {}, "cortes": [], "hitos": [{"titulo": "t", "fuente": "http://x"}]}, 100)
        self.assertTrue(any(r[0] == "FAIL" and "fuente" in r[1] for r in res))

    def test_real_hitos_fuente(self):
        doc = O.load_cortes()
        eta = [h for h in doc["hitos"] if h.get("fuente")]
        self.assertEqual(len(eta), 9)
        self.assertTrue(all(h["fuente"].startswith("https://") for h in eta))

    def test_real_civil_war_cuts(self):
        doc = O.load_cortes()
        gc = [c for c in doc["cortes"] if any("trazado" in e for e in c["entidades"])]
        self.assertEqual([c["label"] for c in gc], ["julio de 1936", "final de 1936", "final de 1937", "verano-otoño de 1938"])
        self.assertEqual([c["id"] for c in gc], [28, 29, 30, 31])
        lin = {"zona_a": "zona-republicana", "zona_b": "zona-sublevada"}
        for c in gc:
            traced = [e for e in c["entidades"] if "trazado" in e]
            self.assertEqual({(e["zona"], e["linaje"]) for e in traced}, set(lin.items()))
            self.assertTrue((H.TRAZADOS_DIR / traced[0]["trazado"]).exists())
            if c["id"] == 31:  # the 1938 map is the Ebro front, not the end of a period
                self.assertIn("Zonas aproximadas, durante la batalla del Ebro; el frente real era más irregular y cambiaba cada semana", c["texto"])
            else:
                self.assertIn("Zonas aproximadas a final de cada periodo, según el Atlas Abierto (CC BY 4.0); el frente real era más irregular y cambiaba cada semana", c["texto"])
            self.assertEqual("Teruel" in c["texto"] and "zona republicana; estuvo en la zona sublevada hasta enero de 1938" in c["texto"], c["id"] in (28, 29))
            self.assertIn("Canarias", c["texto"])
        self.assertIn("entre finales de julio y mediados de noviembre de 1938, sin un día exacto", gc[3]["texto"])
        self.assertIn("Oviedo", gc[0]["texto"])
        self.assertIn("Oviedo", gc[1]["texto"])
        self.assertEqual(H.LINAJE_NOMBRES["zona-republicana"], "Zona republicana")
        self.assertEqual(H.LINAJE_NOMBRES["zona-sublevada"], "Zona sublevada")

    def test_zone_files_provenance_and_no_gisco(self):
        files = sorted(H.TRAZADOS_DIR.glob("gc/zonas-*.geojson"))
        self.assertEqual([f.stem for f in files], ["zonas-1936-07", "zonas-1936", "zonas-1937", "zonas-1938"])
        for f in files:
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("gisco", text.lower())
            feats = H.load_trazado(f"gc/{f.name}")  # also checks licence, source and changes
            self.assertEqual(set(feats), {"zona_a", "zona_b"})
            for feat in feats.values():
                p = feat["properties"]
                self.assertEqual(p["licencia"], "CC-BY-4.0")
                self.assertEqual(p["fuente"]["autor"], "Atlasabierto")
                self.assertRegex(p["fuente"]["sha1"], r"^[0-9a-f]{40}$")
                self.assertEqual(p["contorno"]["ohm_relacion"], 2860484)
                if p["provincia_1930"]:
                    self.assertEqual(p["provincia_1930"]["doi"], "10.5281/zenodo.23663208")
                self.assertTrue(all(len(re.sub(r"\d", "", str(x))) <= 2 for x in feat["geometry"]["coordinates"][0][0][0]))


class Masks(unittest.TestCase):
    def setUp(self):
        self.g = H.Grid(0, 0, 40, 40, 1.0)

    def test_square_trace_and_path(self):
        m = H.raster_ring(self.g, [(5, 5), (15, 5), (15, 15), (5, 15)])
        self.assertEqual(H.m_count(m), 100)
        d, area = H.mask_to_path(self.g, m)
        self.assertTrue(d.startswith("M") and d.endswith("Z"))
        self.assertAlmostEqual(area, 100)

    def test_hole_has_opposite_orientation_and_carve(self):
        outer = H.raster_ring(self.g, [(2, 2), (30, 2), (30, 30), (2, 30)])
        inner = H.raster_ring(self.g, [(10, 10), (20, 10), (20, 20), (10, 20)])
        ring = H.m_sub(outer, inner)
        areas = sorted(H.ring_area(r) for r in H.trace(ring))
        self.assertEqual(len(areas), 2)
        self.assertLess(areas[0], 0)
        self.assertGreater(areas[1], 0)
        a, b = H.carve([outer, inner])
        self.assertEqual(H.m_count(a), 28 * 28 - 100)
        self.assertEqual(b, inner)

    def test_diagonal_cells_stay_separate(self):
        rows = [0] * 40
        rows[5], rows[6] = 0b01, 0b10
        self.assertEqual(len(H.trace(rows)), 2)

    def test_build_cut_coverage_and_relleno(self):
        g = self.g
        pen = H.raster_ring(g, [(0, 0), (20, 0), (20, 20), (0, 20)])
        ent = {"rel": 1, "nombre": "A", "linaje": "roma"}
        left = H.raster_ring(g, [(0, 0), (10, 0), (10, 20), (0, 20)])
        drops = []
        res = H.build_cut(g, [ent], {1: left}, pen, pen, True, drops, 1)
        self.assertAlmostEqual(res["cobertura"], 0.5)
        self.assertGreater(res["cobertura_relleno"], 0.9)
        self.assertTrue(res["_relleno"].startswith("M"))
        self.assertEqual(drops, [])

    def test_relleno_respects_norte_mask(self):
        g = self.g
        pen = H.raster_ring(g, [(0, 0), (20, 0), (20, 20), (0, 20)])
        ent = {"rel": 1, "nombre": "A", "linaje": "roma"}
        left = H.raster_ring(g, [(0, 0), (10, 0), (10, 20), (0, 20)])
        norte = H.raster_ring(g, [(0, 0), (20, 0), (20, 8), (0, 8)])  # rows 0..7 are "north"
        res = H.build_cut(g, [ent], {1: left}, pen, pen, True, [], 1, norte)
        want = H.mask_to_path(g, H.m_open(g, H.m_sub(H.m_sub(pen, left), norte), H.OPEN_CELLS))[0]
        self.assertEqual(res["_relleno"], want)
        free = H.build_cut(g, [ent], {1: left}, pen, pen, True, [], 1)
        self.assertNotEqual(free["_relleno"], res["_relleno"])

    def test_paint_order_keeps_contained_entities(self):
        outer = H.raster_ring(self.g, [(2, 2), (30, 2), (30, 30), (2, 30)])
        inner = H.raster_ring(self.g, [(10, 10), (20, 10), (20, 20), (10, 20)])
        a, b = H.carve([inner, outer])  # umbrella last erases what it contains
        self.assertEqual(H.m_count(a), 0)

    def test_real_cortes_order_and_fill_limits(self):
        doc = O.load_cortes()
        for c in doc["cortes"]:
            rels = [e.get("rel") for e in c["entidades"]]
            if 2740167 in rels and c["id"] in (12, 13, 14):  # Portugalia sits inside Leon: paint it after Leon/Castilla
                leon = [i for i, e in enumerate(c["entidades"]) if e["linaje"] == "asturias-leon-castilla"]
                self.assertGreater(rels.index(2740167), max(leon))
            if c.get("relleno") and c["id"] in (13, 14, 15, 16):
                self.assertIn("relleno_hasta_lat", c)

    def test_source_zip_includes_historia(self):
        import pipeline.package as P
        self.assertIn("data/historia", P.SOURCE_ITEMS)


class Output(unittest.TestCase):
    def test_check_doc_flags_licence_coverage_and_size(self):
        ent = {"rel": 1, "nombre": "A", "linaje": "roma", "d": "M0 0 L1 1 L1 0 Z", "licencia": "CC0-1.0", "relleno": False}
        doc = {"meta": {"cortes_total": 1, "cortes_descartados": [], "attribution": "x", "licencias_usadas": ["CC0-1.0"]},
               "linajes": {"roma": "#000000"}, "cortes": [{"id": 1, "cobertura": 0.95, "label": "1", "entidades": [ent]}]}
        lv = lambda d, s=1000: [x[0] for x in H.check_doc(d, s)]  # noqa: E731
        self.assertNotIn("FAIL", lv(doc))
        bad = json.loads(json.dumps(doc))
        bad["cortes"][0]["entidades"][0]["licencia"] = "CC-BY-SA-4.0"
        self.assertIn("FAIL", lv(bad))
        low = json.loads(json.dumps(doc))
        low["cortes"][0]["cobertura"] = 0.5
        self.assertIn("FAIL", lv(low))
        low["cortes"][0]["parcial"] = "motivo"
        self.assertNotIn("FAIL", lv(low))
        self.assertIn("FAIL", lv(doc, 1_000_000))

    def test_check_doc_traced_entities(self):
        ent = {"rel": None, "nombre": "Zona republicana", "linaje": "zona-republicana", "aprox": True, "relleno": False,
               "licencia": "CC-BY-4.0", "trazado": "zonas-x", "ext": "zonas-x/zona_a"}
        meta = {"cortes_total": 1, "cortes_descartados": [], "attribution": "x", "licencias_usadas": ["CC-BY-4.0"],
                "trazados": {"zonas-x": {"titulo": "t", "autor": "a", "licencia": "CC BY 4.0", "credito": "c", "atribucion": "c"}},
                "trazados_qa": [{"corte": 1, "contorno": 1, "diferencia": 0.0, "solape": 0.0}]}
        doc = {"meta": meta, "linajes": {"zona-republicana": "#c9a45c"}, "cortes": [{"id": 1, "cobertura": 0.95, "label": "1", "entidades": [ent]}]}
        zonas = {"d": {"zonas-x/zona_a": "M0 0 L1 1 L1 0 Z"}}
        lv = lambda d, z: [x[0] for x in H.check_doc(d, 1000, zonas=z, zonas_size=100)]  # noqa: E731
        self.assertNotIn("FAIL", lv(doc, zonas))
        self.assertIn("FAIL", lv(doc, None))  # the zone file is missing
        self.assertIn("FAIL", lv(doc, {"d": {}}))  # no path for the entity
        for change in (("aprox", False), ("licencia", "CC-BY-SA-4.0"), ("trazado", "otro")):
            bad = json.loads(json.dumps(doc))
            bad["cortes"][0]["entidades"][0][change[0]] = change[1]
            self.assertIn("FAIL", lv(bad, zonas), change)
        bad = json.loads(json.dumps(doc))
        bad["meta"]["trazados_qa"][0]["diferencia"] = 0.05
        self.assertIn("FAIL", lv(bad, zonas))

    def test_traced_polygon_mask_is_clipped_like_relations(self):
        g = H.Grid(0, 0, 40, 40, 1.0)
        win = H.raster_ring(g, [(0, 0), (40, 0), (40, 40), (0, 40)])
        ident = lambda x, y: (x, y)  # noqa: E731
        polys = [[[[2, 2], [30, 2], [30, 30], [2, 30], [2, 2]], [[10, 10], [20, 10], [20, 20], [10, 20], [10, 10]]], [[[32, 32], [36, 32], [36, 36], [32, 36], [32, 32]]]]
        m = H.polygons_mask(g, ident, polys, win)
        self.assertEqual(H.m_count(m), 28 * 28 - 100 + 16)
        land = H.raster_ring(g, [(0, 0), (20, 0), (20, 40), (0, 40)])
        self.assertEqual(H.m_count(H.m_and(m, land)), 18 * 28 - 100)

    def test_built_file_shape_if_present(self):
        p = H.WEB_DATA / "historia.json"
        if not p.exists():
            self.skipTest("historia.json not built")
        doc = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(set(doc), {"meta", "linajes", "cortes", "hitos"})
        self.assertTrue(all({"year", "label", "titulo", "texto", "entidades"} <= set(c) for c in doc["cortes"]))
        self.assertEqual([x[0] for x in H.check(H.WEB_DATA) if x[0] == "FAIL"], [])


if __name__ == "__main__":
    unittest.main()

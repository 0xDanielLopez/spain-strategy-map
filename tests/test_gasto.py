import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import check
from pipeline.build import gasto

LAU = {"municipalities": [{"code": c, "province": c[:2]} for c in ("41091", "42001", "42002", "42003")]}
INE = {"municipalities": {"41091": {"pop": {"2024": 100, "2025": 100}}, "42001": {"pop": {"2024": 10}}, "42002": {"pop": {"2023": 5}}}}


def block(estado, fecha, pol, tree=None, cuadre=None, mismatch=()):
    return {"estado": estado, "file_date": fecha, "mismatch": list(mismatch), "pol": pol,
            "sevilla": {"tree": tree or {}, "cuadre": cuadre or {}}}


# Sevilla (41091): politica 92 (area 9) 150.00 of chapter 1 + 20.00 of chapter 8; politica 13 (area 1) 50.00 of chapter 2; chapter 9 on politica 01 (area 0)
SEV = {"92": {"1": 15000, "8": 2000}, "13": {"2": 5000}, "01": {"9": 700}}
TREE = {"0": {"9": 700}, "01": {"9": 700}, "011": {"9": 700}, "0110": {"9": 700},
        "1": {"2": 5000}, "13": {"2": 5000}, "132": {"2": 3000}, "134": {"2": 2000}, "1320": {"2": 3000},
        "9": {"1": 15000, "8": 2000}, "92": {"1": 15000, "8": 2000}, "920": {"1": 15000, "8": 2000}}
POL = {"41091": SEV, "42001": {"33": {"1": 600, "4": 400, "8": 99}}, "42002": {"33": {"1": 10}}, "42003": {"34": {"8": 5}}}
PAYLOAD = {
    "years": ["2024", "2025"], "latest": 2025, "avance_years": [2025],
    "nombres": {"0": "Deuda", "01": "Deuda pública", "011": "Deuda pública", "0110": "Amortización", "1": "Servicios", "13": "Seguridad", "132": "Policía",
                "134": "Tráfico", "1320": "Policía local", "9": "Actuaciones generales", "92": "Servicios generales", "920": "Admin general", "33": "Cultura", "99": "No usado"},
    "por_ano": {"2024": block("definitiva", "2025-12-16", POL, TREE, {"1": 15000, "2": 5000, "8": 2000, "9": 700}),
                "2025": block("avance", "2026-11-30", {"41091": {"92": {"1": 1000}}})},
}


class Build(unittest.TestCase):
    def doc(self, payload=PAYLOAD):
        def li(name):
            return {"gisco_lau": LAU, "ine_series": INE}[name]
        with mock.patch.object(gasto, "load_interim", side_effect=li):
            return gasto.build_doc(payload)

    def test_chapters_8_and_9_are_out_of_nofin(self):
        s = self.doc()["sevilla"]["por_ano"]["2024"]
        self.assertEqual(s["total"], 227.0)
        self.assertEqual(s["nofin"], 200.0)  # 150 + 50; 20 (cap 8) and 7 (cap 9) apart
        self.assertEqual((s["cap8"], s["cap9"]), (20.0, 7.0))
        self.assertEqual(s["pol"], {"13": 50.0, "92": 150.0})  # 01 has only chapter 9: no nofin, not listed
        self.assertEqual(s["pc"], 2.0)

    def test_municipios_use_politicas_only_and_null_without_population(self):
        m = gasto.split(self.doc())[1]["municipios"]
        self.assertEqual(m["42001"], {"nofin": 10.0, "pol": {"33": 10.0}, "pop": 10, "pc": 1.0})
        self.assertEqual(m["42002"]["pc"], None)  # no population for 2024
        self.assertEqual(m["42002"]["pop"], None)
        self.assertEqual(m["42003"]["nofin"], 0.0)  # only chapter 8: 0 nofin, but it is a town hall with data
        self.assertNotIn("42004", m)
        self.assertEqual(self.doc()["meta"]["counts"]["sin_dato"], 0)  # the 4 towns of the map all have data

    def test_split_moves_municipios_to_their_own_file(self):
        g, mu = gasto.split(self.doc())
        self.assertNotIn("municipios", g)
        self.assertEqual(sorted(g), ["centenario", "meta", "nombres", "proyectos", "sevilla"])
        self.assertEqual(sorted(mu), ["meta", "municipios", "nombres"])
        self.assertEqual(sorted(mu["meta"]), sorted(["source", "attribution", "license", "url", "file_date", "perimetro", "magnitud", "base", "poblacion", "year", "counts"]))
        self.assertEqual((mu["meta"]["year"], mu["meta"]["file_date"]), (2024, "2025-12-16"))
        self.assertEqual(mu["meta"]["attribution"], "Origen de los datos: Ministerio de Hacienda (liquidación de 2024; fichero actualizado el 16-12-2025)")
        self.assertEqual(mu["meta"]["counts"], {"municipios": len(mu["municipios"]), "sin_dato": 0})
        self.assertTrue(all(len(k) <= 2 for k in mu["nombres"]))
        self.assertEqual(check.privacy_violations(mu), [])

    def test_sevilla_tree(self):
        areas = self.doc()["sevilla"]["arbol"]["areas"]
        self.assertEqual([a["c"] for a in areas], ["0", "1", "9"])
        a1 = areas[1]
        self.assertEqual(a1["nofin"], 50.0)
        q = a1["pol"][0]
        self.assertEqual((q["c"], q["nofin"], q["cap"]), ("13", 50.0, {"2": 50.0}))
        self.assertEqual([(g["c"], g["nofin"]) for g in q["grupos"]], [("132", 30.0), ("134", 20.0)])
        self.assertEqual(q["grupos"][0]["programas"], [{"c": "1320", "nofin": 30.0}])
        self.assertEqual(areas[2]["pol"][0]["cap"], {"1": 150.0, "8": 20.0})  # the split by chapter keeps the financial ones
        self.assertEqual(areas[2]["nofin"], 150.0)

    def test_avance_and_meta(self):
        m = self.doc()["meta"]
        self.assertEqual(m["estado"], {"2024": "definitiva", "2025": "avance"})
        self.assertEqual(m["avance"], ["2025"])
        self.assertIn("Origen de los datos: Ministerio de Hacienda (liquidaciones 2024-2025", m["attribution"])
        self.assertIn("16-12-2025 (2024)", m["attribution"])
        self.assertEqual(m["files"]["2025"], "2026-11-30")
        d = self.doc()
        self.assertEqual(sorted(d["nombres"]), ["0", "01", "011", "0110", "1", "13", "132", "1320", "134", "33", "9", "92", "920"])  # "99" is not used
        self.assertEqual(check.privacy_violations(d), [])

    def test_missing_year_fails(self):
        p = dict(PAYLOAD, por_ano={"2025": PAYLOAD["por_ano"]["2025"]}, years=["2025"])
        with self.assertRaises(ValueError):
            self.doc(p)


class Check(unittest.TestCase):
    def test_check_catches_a_bad_sevilla(self):
        doc = Build().doc()
        with tempfile.TemporaryDirectory() as tmp:
            doc, muni = gasto.split(doc)
            (Path(tmp) / "gasto_municipios.json").write_text(json.dumps(muni), encoding="utf-8")
            f = Path(tmp) / "gasto.json"
            f.write_text(json.dumps(doc), encoding="utf-8")
            res = gasto.check(tmp)
            fails = [m for lvl, m in res if lvl == "FAIL"]
            self.assertTrue([m for m in fails if "Intervención General" in m])  # synthetic numbers are not the real ones
            self.assertFalse([m for m in fails if "avance" in m or "árbol" in m or "por_ano" in m or "municipios" in m], fails)
            (Path(tmp) / "gasto_municipios.json").unlink()
            self.assertTrue([1 for lvl, m in gasto.check(tmp) if lvl == "FAIL" and "gasto_municipios.json" in m])
            (Path(tmp) / "gasto_municipios.json").write_text(json.dumps(muni), encoding="utf-8")
            doc["meta"]["estado"]["2025"] = "definitiva"
            f.write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue([1 for lvl, m in gasto.check(tmp) if lvl == "FAIL" and "avance" in m])
            doc["meta"]["estado"]["2025"] = "avance"
            doc["sevilla"]["arbol"]["areas"][1]["pol"][0]["nofin"] = 49.0
            f.write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue([1 for lvl, m in gasto.check(tmp) if lvl == "FAIL" and "árbol" in m])
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(gasto.check(tmp)[0][0], "NOTE")


if __name__ == "__main__":
    unittest.main()

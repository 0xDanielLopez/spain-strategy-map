"""Catálogo Nacional de Hospitales: source parsing, nearest-hospital distances, hospitales.json checks and the two lenses.

Synthetic rows only (invented hospitals, phone numbers and e-mails that must never reach the output)."""

import tempfile
import unittest
import zipfile
from pathlib import Path

from pipeline.build import hospitales, lenses
from pipeline.sources import sanidad_cnh as cnh

HEADER = {"B": "CODCNH", "C": "Nombre Centro", "F": "Cód. Municipio", "M": "CAMAS", "N": "Cód. Clase de Centro", "P": "Cód. Dep. Funcional"}
KNOWN = {"28079", "08019", "31201", "99001", "99002"}


def row(code, name, muni6, beds, cls="C11", dep="2"):
    return {"B": code, "C": name, "D": "Calle Falsa 123 -", "E": "600123456", "F": muni6, "M": beds, "N": cls, "P": dep, "V": "gerencia@ejemplo.org"}


class ParseHospitalsTest(unittest.TestCase):
    def parse(self, rows):
        return cnh.parse_hospitals([HEADER, *rows], KNOWN)

    def test_keeps_five_fields_and_drops_contact_data(self):
        out = self.parse([row("1", "Hospital Uno", "280796", "250"), row("2", "Clínica Dos", "080193", "40", "C12", "20")])
        self.assertEqual(out["hospitals"][0], {"name": "Hospital Uno", "muni": "28079", "beds": 250, "cls": "general", "dep": "pu"})
        self.assertEqual(out["hospitals"][1]["dep"], "pr")
        self.assertEqual(out["hospitals"][1]["cls"], "especializado")
        flat = repr(out)
        for leaked in ("600123456", "gerencia@", "Calle Falsa"):
            self.assertNotIn(leaked, flat)

    def test_dependency_mapping(self):
        self.assertEqual([cnh.dependency(c) for c in ("1", "2", "5", "7", "8", "20", "21", "22")], ["pu", "pu", "pu", "pu", "pu", "pr", "ot", "ot"])
        self.assertIsNone(cnh.dependency(""))

    def test_unknown_dependency_is_other_and_counted_never_guessed(self):
        out = self.parse([row("1", "Hospital Uno", "280796", "10", dep="99"), row("2", "Hospital Dos", "280796", "10", dep="")])
        self.assertEqual([h["dep"] for h in out["hospitals"]], ["ot", "ot"])
        self.assertEqual(out["stats"]["dependency_unknown"], 2)

    def test_unknown_municipality_is_left_out_and_counted(self):
        out = self.parse([row("1", "Hospital Uno", "123456", "10"), row("2", "Hospital Dos", "28079", "10"), row("3", "Hospital Tres", "280796", "10")])
        self.assertEqual([h["name"] for h in out["hospitals"]], ["Hospital Tres"])  # 6 digits only; the 5-digit code is not a catalogue code
        self.assertEqual(out["stats"]["municipality_unknown"], 2)

    def test_missing_beds_stay_none(self):
        out = self.parse([row("1", "Hospital Uno", "280796", ""), row("2", "Hospital Dos", "280796", "abc")])
        self.assertEqual([h["beds"] for h in out["hospitals"]], [None, None])
        self.assertEqual(out["stats"]["beds_missing"], 2)

    def test_duplicate_catalogue_code_counts_once(self):
        out = self.parse([row("1", "Hospital Uno", "280796", "10"), row("1", "Hospital Uno", "280796", "10")])
        self.assertEqual(len(out["hospitals"]), 1)

    def test_header_change_is_an_error(self):
        with self.assertRaises(ValueError):
            cnh.parse_hospitals([{**HEADER, "M": "PLAZAS"}], KNOWN)

    def test_file_date_from_docprops(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.xlsx"
            with zipfile.ZipFile(p, "w") as zf:
                zf.writestr("docProps/core.xml", '<cp:coreProperties xmlns:cp="a" xmlns:dcterms="b"><dcterms:modified>2025-10-28T09:02:23Z</dcterms:modified></cp:coreProperties>')
            self.assertEqual(cnh.file_date(p), "2025-10-28")
            q = Path(d) / "y.xlsx"
            with zipfile.ZipFile(q, "w") as zf:
                zf.writestr("other", "x")
            self.assertIsNone(cnh.file_date(q))


# Four municipalities on a meridian: A (28079) and C (31201) have a hospital, B and D do not.
PLACES = {"28079": (0.0, 40.0), "08019": (0.0, 41.0), "31201": (0.0, 42.0), "99001": (0.0, 45.0)}
CAT = {
    "catalogue": "Catálogo Nacional de Hospitales 2025", "as_of_label": "31 de diciembre de 2024", "file_date": "2025-10-28",
    "classes": cnh.CLASS_NAME,
    "hospitals": [
        {"name": "Hospital Pequeño", "muni": "28079", "beds": 20, "cls": "general", "dep": "pu"},
        {"name": "Hospital Grande", "muni": "28079", "beds": 500, "cls": "general", "dep": "pr"},
        {"name": "Hospital Norte", "muni": "31201", "beds": 90, "cls": "general", "dep": "ot"},
        {"name": "Hospital Sin Camas", "muni": "99001", "beds": 0, "cls": "otros", "dep": "pu"},
    ],
}
CENTROID = {"28079": [400, 300], "08019": [600, 100], "31201": [450, 50], "99001": [10, 20]}


class CleanNameTest(unittest.TestCase):
    def test_space_before_comma_and_trailing_full_stop(self):
        self.assertEqual(hospitales.clean_name("Hospital Santa Barbara ,Complejo Asistencial de Soria."), "Hospital Santa Barbara, Complejo Asistencial de Soria")
        self.assertEqual(hospitales.clean_name("Hospital Arnau de Vilanova de Lleida."), "Hospital Arnau de Vilanova de Lleida")

    def test_legal_forms_keep_their_full_stop(self):
        for n in ("Clinica Uno S.A.", "Clinica Dos S.L.", "Clinica Tres S.A.U.", "Clinica Cuatro S.L.U.", "Sanatorio Cinco, S. L.", "Centre Sis, F.P.C."):
            self.assertEqual(hospitales.clean_name(n), n)

    def test_dates_are_dd_mm_yyyy_in_the_credit(self):
        self.assertEqual(hospitales.dmy("2025-10-28"), "28-10-2025")
        doc, _ = hospitales.build_doc(CAT, PLACES, CENTROID, list(PLACES))
        self.assertIn("fichero actualizado el 28-10-2025", doc["meta"]["attribution"])


class NearestTest(unittest.TestCase):
    def test_haversine_one_degree_of_latitude(self):
        self.assertAlmostEqual(hospitales.haversine_km(0, 40, 0, 41), 111.2, delta=0.2)
        self.assertEqual(hospitales.haversine_km(3, 40, 3, 40), 0)

    def doc(self):
        return hospitales.build_doc(CAT, PLACES, CENTROID, list(PLACES))

    def test_only_general_hospitals_count_as_the_nearest(self):
        cat = dict(CAT, hospitals=CAT["hospitals"] + [{"name": "Centro de Larga Estancia", "muni": "99001", "beds": 300, "cls": "larga estancia", "dep": "pu"},
                                                      {"name": "Hospital de Salud Mental", "muni": "08019", "beds": 80, "cls": "salud mental", "dep": "pu"}])
        doc, _ = hospitales.build_doc(cat, PLACES, CENTROID, list(PLACES))
        self.assertGreater(doc["nearest"]["99001"][0], 0)
        self.assertGreater(doc["nearest"]["08019"][0], 0)
        self.assertEqual(doc["items"][doc["nearest"]["99001"][1]]["f"], "general")

    def test_zero_when_the_municipality_has_one_and_index_of_the_biggest(self):
        doc, _ = self.doc()
        self.assertEqual(doc["nearest"]["28079"][0], 0)
        self.assertEqual(doc["items"][doc["nearest"]["28079"][1]]["n"], "Hospital Grande")

    def test_nearest_municipality_with_beds_ignores_hospitals_without_beds(self):
        doc, _ = self.doc()
        d, i = doc["nearest"]["08019"]  # 1 degree from A and from C: A is 40, C 42
        self.assertAlmostEqual(d, 111.2, delta=0.2)
        self.assertIn(doc["items"][i]["n"], ("Hospital Grande", "Hospital Norte"))
        d, i = doc["nearest"]["99001"]  # has a hospital, but with 0 beds: the nearest with beds is C, 3 degrees away
        self.assertAlmostEqual(d, 333.6, delta=0.5)
        self.assertEqual(doc["items"][i]["n"], "Hospital Norte")

    def test_every_municipality_present_and_items_carry_box_coordinates(self):
        doc, interim = self.doc()
        self.assertEqual(set(doc["nearest"]), set(PLACES))
        big = next(h for h in doc["items"] if h["n"] == "Hospital Grande")
        self.assertEqual((big["x"], big["y"], big["m"], big["b"], big["f"], big["d"]), (400, 300, "28079", 500, "general", "pr"))
        self.assertEqual(interim["beds"], {"28079": 520, "31201": 90, "99001": 0})
        self.assertEqual(doc["meta"]["counts"]["by_dependency"]["pr"], {"hospitals": 1, "beds": 500})

    def test_missing_centroid_is_an_error_never_a_guess(self):
        with self.assertRaises(ValueError):
            hospitales.build_doc(CAT, PLACES, {"28079": [1, 1]}, list(PLACES))
        with self.assertRaises(ValueError):
            hospitales.build_doc(CAT, {"28079": (0, 40)}, CENTROID, list(PLACES))


class CheckDocTest(unittest.TestCase):
    def big_doc(self, n=850):
        items = [{"n": f"Hospital {i}", "m": "28079", "b": 10, "f": "general", "d": "pu", "x": 1, "y": 2} for i in range(n)]
        return {"meta": {"source": "Ministerio de Sanidad"}, "types": hospitales.TYPES, "items": items, "nearest": {"28079": [0, 0], "08019": [12.5, 3]}}

    SIMPLE = {"munis_centroid": {"28079": [1, 1], "08019": [2, 2]}}

    def failed(self, doc, simple=SIMPLE):
        return [m for lvl, m in hospitales.check_doc(doc, 200_000, simple) if lvl == "FAIL"]

    def test_good_doc_passes(self):
        self.assertEqual(self.failed(self.big_doc()), [])

    def test_count_range_and_unknown_municipality(self):
        self.assertTrue(self.failed(self.big_doc(10)))
        d = self.big_doc()
        d["items"][0]["m"] = "00000"
        self.assertTrue(any("known INE" in m for m in self.failed(d)))

    def test_missing_nearest_and_bad_index(self):
        d = self.big_doc()
        del d["nearest"]["08019"]
        self.assertTrue(any("nearest present" in m for m in self.failed(d)))
        d = self.big_doc()
        d["nearest"]["08019"] = [5, 99999]
        self.assertTrue(any("nearest:" in m for m in self.failed(d)))

    def test_beds_coverage_and_phone_or_email(self):
        d = self.big_doc()
        for h in d["items"][:100]:
            h["b"] = 0
        self.assertTrue(any("beds > 0" in m for m in self.failed(d)))
        d = self.big_doc()
        d["items"][0]["n"] = "Hospital 600 123 456"
        self.assertTrue(any("phone" in m for m in self.failed(d)))
        d = self.big_doc()
        d["items"][0]["n"] = "info@hospital.example"
        self.assertTrue(any("phone" in m for m in self.failed(d)))


class LensTermsTest(unittest.TestCase):
    INE = {"99001": {"pop": 1000}, "99002": {"pop": 3000}, "99003": {"pop": None}}
    EMPTY = {"municipalities": {}}

    def recs(self):
        hosp = {"beds": {"99001": 300}, "nearest_km": {"99001": 0, "99002": 20.0, "99003": 5.0}}
        return lenses.merge_records(["99001", "99002", "99003"], self.INE, self.EMPTY, self.EMPTY, self.EMPTY, hospitals=hosp)

    def test_beds_per_1000_and_a_municipality_without_hospital_is_a_real_zero(self):
        a, b, c = self.recs()
        self.assertEqual(lenses._terms_hospital_beds(a), (300000.0, 1000))  # 300 per 1,000
        self.assertEqual(lenses._terms_hospital_beds(b), (0.0, 3000))
        self.assertIsNone(lenses._terms_hospital_beds(c))  # no population: no value

    def test_distance_is_the_population_weighted_mean(self):
        a, b, _ = self.recs()
        terms = lenses.HOSPITAL_LENSES["hospital_distance"][0]
        self.assertEqual(terms(a), (0, 1000))
        self.assertEqual(terms(b), (60000.0, 3000))
        parts = [(0, 1.0), (1, 1.0)]
        recs = self.recs()
        self.assertAlmostEqual(lenses.hex_ratio(parts, recs, terms), 15.0)  # (0*1000 + 20*3000) / 4000
        self.assertAlmostEqual(lenses.hex_ratio(parts, recs, lenses._terms_hospital_beds), 75.0)  # 300 beds / 4000 people

    def test_without_hospital_interim_fields_are_absent(self):
        recs = lenses.merge_records(["99001"], self.INE, self.EMPTY, self.EMPTY, self.EMPTY)
        self.assertNotIn("hosp_beds", recs[0])

    def test_lens_metadata(self):
        for lid in ("hospital_beds", "hospital_distance"):
            meta = lenses.HOSPITAL_LENSES[lid][1]
            self.assertEqual(meta["group"], "people")
            self.assertIn("{catalogue}", meta["description"])
            self.assertIn("coordenadas de hospitales", meta["description"])
        self.assertIn("sanidad_cnh", lenses.INE_SOURCES)


if __name__ == "__main__":
    unittest.main()

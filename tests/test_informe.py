"""informe builder: the pure functions (each aggregation method on a tiny fixture, province -> comunidad) and the document checks."""

import copy
import unittest

from pipeline.build import informe
from pipeline.build import simple as S


def row(code, prov, pop, **vals):
    r = [None] * len(S.COLS)
    r[0], r[1], r[2], r[3], r[S.POP] = code, f"m{code}", prov, "01", pop
    for k, v in vals.items():
        r[S.K[k]] = v
    return r


def ctx(**kw):
    base = {"area": {}, "electores": {}, "households": {}, "pop21": {}, "eterms": {}, "dterms": {}, "bterms": {}}
    base.update(kw)
    return base


ROWS = [
    row("a", "01", 100, income=10000, age_mean=40.0, gini=20.0, mayor_pay=0, turnout_2023=50.0, single_households=10.0, pensions_income=10.0),
    row("b", "01", 300, income=20000, age_mean=50.0, gini=30.0, mayor_pay=1000, turnout_2023=70.0, single_households=30.0, pensions_income=30.0),
    row("c", "02", 600, income=None, age_mean=None, gini=40.0, mayor_pay=None, turnout_2023=None, single_households=None, pensions_income=None),
]
CTX = ctx(area={"a": 1.0, "b": 1.0, "c": 8.0}, electores={"a": 100, "b": 100}, households={"a": 100, "b": 100},
          pop21={"a": 100, "b": 200, "c": 600},
          eterms={"a": (1, 10, 20), "b": (9, 30, 40)}, dterms={"a": (5, 100), "b": (3, 300)},
          bterms={"a": {"interior": (10, 100)}, "b": {"interior": (-10, 300)}})


class MethodTest(unittest.TestCase):
    def setUp(self):
        self.v = informe.group_values(ROWS, CTX)

    def test_population_weighted_mean(self):
        self.assertEqual(self.v["income"], round((10000 * 100 + 20000 * 300) / 400))  # 17500: c has no value, left out
        self.assertEqual(self.v["age_mean"], round((40 * 100 + 50 * 300) / 400, 2))

    def test_density_is_people_over_area(self):
        self.assertEqual(self.v["density"], 100)  # 1000 people / 10 km2, not a mean of the densities

    def test_growth_is_ratio_of_sums(self):
        self.assertEqual(self.v["growth"], round((1000 / 900 - 1) * 100, 2))

    def test_medians(self):
        self.assertEqual(self.v["gini"], 30.0)
        self.assertEqual(self.v["mayor_pay"], 500)  # a real 0 counts: median of 0 and 1000

    def test_weighted_by_electores_households_and_income(self):
        self.assertEqual(self.v["turnout_2023"], 60.0)
        self.assertEqual(self.v["single_households"], 20.0)
        w = (10000 * 100, 20000 * 300)
        self.assertEqual(self.v["pensions_income"], round((10.0 * w[0] + 30.0 * w[1]) / sum(w), 1))

    def test_ratios_of_sums_never_means_of_rates(self):
        self.assertEqual(self.v["census_unemployment"], round(10 / 40 * 100, 1))  # 25.0, not the mean of 10 % and 30 %
        self.assertEqual(self.v["companies"], round(8 / 400 * 1000, 1))
        self.assertEqual(self.v["interior_balance"], 0.0)

    def test_rent_change_has_no_comunidad_value(self):
        self.assertIsNone(self.v["rent_change"])

    def test_every_indicator_present_and_method_known(self):
        self.assertEqual(set(self.v), set(S.KEYS))
        self.assertTrue(all(informe.method_of(k) in informe.METHOD_TEXT for k in S.KEYS))
        self.assertEqual(informe.method_of("density"), "density")
        self.assertEqual(informe.method_of("gini"), "median")
        self.assertEqual(informe.method_of("income"), "weighted_mean")

    def test_empty_group_gives_none(self):
        v = informe.group_values([row("z", "01", None)], ctx(area={"z": 1.0}))
        self.assertIsNone(v["income"])


class GroupingTest(unittest.TestCase):
    PROVS = [{"code": "01", "ccaa": "16"}, {"code": "02", "ccaa": "08"}, {"code": "03", "ccaa": "16"}]

    def test_province_to_ccaa_from_data(self):
        self.assertEqual(informe.ccaa_of_provinces(self.PROVS), {"01": "16", "02": "08", "03": "16"})

    def test_grouping(self):
        g = informe.group_by_ccaa(ROWS, informe.ccaa_of_provinces(self.PROVS))
        self.assertEqual({k: [r[0] for r in v] for k, v in g.items()}, {"16": ["a", "b"], "08": ["c"]})

    def test_unknown_province_is_an_error(self):
        with self.assertRaises(ValueError):
            informe.group_by_ccaa(ROWS, {"01": "16"})

    def test_entry(self):
        e = informe.comunidad_entry("16", "País Vasco", ROWS[:2], ["03", "01"], CTX)
        self.assertEqual((e["population"], e["municipalities"], e["provinces"]), (400, 2, ["01", "03"]))


class ReproductionTest(unittest.TestCase):
    def test_reproduces_and_flags_exceptions(self):
        nation = {k: {"value": v} for k, v in informe.group_values(ROWS, CTX).items()}
        nation["rent_change"] = {"value": 12.3}
        nation["interior_balance"] = {"value": 0.0}
        r = informe.reproduction(ROWS, CTX, nation)
        self.assertEqual({k for k, v in r.items() if v["status"] == "note"}, set(informe.NATION_EXCEPTIONS))
        self.assertEqual({v["status"] for k, v in r.items() if k not in informe.NATION_EXCEPTIONS}, {"ok"})
        nation["income"]["value"] += 1
        self.assertEqual(informe.reproduction(ROWS, CTX, nation)["income"]["status"], "differs")


class HelpersTest(unittest.TestCase):
    def test_strip_urls(self):
        self.assertEqual(informe.strip_urls("aviso legal (Sanidad: https://x.es/a.htm)."), "aviso legal (Sanidad).")
        self.assertNotIn("http", informe.strip_urls("Fuente: https://x.es/a y más"))

    def test_name_hits_whole_words_only(self):
        doc = {"a": "Canarias", "b": ["Ana Pérez ganó"], "arias": "x"}
        self.assertEqual(informe.name_hits(doc, {"Arias", "Ana Pérez"}), ["Ana Pérez", "Arias"])  # key "arias" is a whole word
        self.assertEqual(informe.name_hits({"a": "Canarias"}, {"Arias"}), [])

    def test_person_names_reads_every_part(self):
        p = {"munis": {"01001": [["Q1", "A", 1, None, "x", 2, None]]}, "provinces": {"01": [["Q2", "B", 1, None, "x", 2, None, "01001"]]},
             "ccaa": {"16": [["Q3", "C", 1, None, "x", 2, None, "01001"]]}, "national": [["Q4", "D", 1, None, "x", 2, None, "01001"]]}
        self.assertEqual(informe.person_names(p), {"A", "B", "C", "D"})


def fixtures():
    votos = {"meta": {"licencia": "CC BY 4.0", "grupos": {"pp": {"nombre": "Partido", "siglas_corta": "PP"}, "x": {"nombre": "Otro", "siglas_corta": "X"}}},
             "congreso": {"2023": {"fecha": "2023-07-23", "grupos": [{"id": "pp", "votos": 10, "escanos": 200}, {"id": "x", "votos": 5, "escanos": 150}],
                                   "total": {"censo": 100, "votantes": 70, "validos": 60, "blancos": 5, "nulos": 5}}}}
    terror = {"meta": {"total": 10, "en_espana": 8, "extranjero": 2, "origen": "Origen de los datos: Ministerio", "fecha_documento": "2022-03-21"},
              "anual": {"espana": {"1980": 5, "1981": 3}, "extranjero": {"1980": 2}}}
    hosp = {"types": [{"id": "pu", "name": "Público"}, {"id": "pr", "name": "Privado"}],
            "items": [{"d": "pu", "b": 10}, {"d": "pu", "b": 5}, {"d": "pr", "b": 1}],
            "meta": {"source": "S", "date": "d", "license": "L", "counts": {"hospitals": 3, "by_dependency": {"pu": {"hospitals": 2, "beds": 15}, "pr": {"hospitals": 1, "beds": 1}}}}}
    nuc = {"items": [{"kind": "central", "estado": "en funcionamiento"}, {"kind": "almacen", "estado": "en funcionamiento"}],
           "meta": {"counts": {"operating_reactors": 1}, "attribution": "A", "date": "2026-11-28"}}
    return votos, terror, hosp, nuc


class DocTest(unittest.TestCase):
    def test_congreso(self):
        votos, *_ = fixtures()
        c = informe.congreso_doc(votos)
        self.assertEqual((c["seats"], c["participation"], c["groups"][0]["label"]), (350, 70.0, "PP"))

    def test_terrorismo_totals_only(self):
        _, terror, *_ = fixtures()
        t = informe.terrorismo_doc(terror)
        self.assertEqual((t["total"], t["in_spain"], t["abroad"], t["first_year"], t["last_year"]), (10, 8, 2, 1980, 1981))
        self.assertNotIn("municipios", t)

    def test_hospitals_and_nuclear(self):
        _, _, hosp, nuc = fixtures()
        h = informe.hospitals_doc(hosp)
        self.assertEqual((h["total"], h["beds"], h["by_ownership"][0]["hospitals"]), (3, 16, 2))
        n = informe.nuclear_doc(nuc)
        self.assertEqual((n["plants"], n["stores"]), (1, 1))
        self.assertIn("no una central", n["note"])


class CheckTest(unittest.TestCase):
    """check_doc on a consistent mini document, then each FAIL broken one by one."""

    def make(self):
        votos, terror, hosp, nuc = fixtures()
        simple = {"nation": {k: {"value": v} for k, v in informe.group_values(ROWS, CTX).items()}, "munis": {"rows": ROWS},
                  "provinces": [{"code": "01", "ccaa": "16"}, {"code": "02", "ccaa": "08"}]}
        simple["nation"]["rent_change"] = {"value": 1.0}
        simple["nation"]["interior_balance"] = {"value": 0.0}
        groups = informe.group_by_ccaa(ROWS, {"01": "16", "02": "08"})
        com = [informe.comunidad_entry(c, c, groups[c], [p for p in ("01", "02") if {"01": "16", "02": "08"}[p] == c], CTX) for c in groups]
        com += [{"code": f"x{i}", "name": "x", "provinces": [], "population": 0, "municipalities": 0, "values": {k: None for k in S.KEYS}} for i in range(17)]
        doc = {"kpis": [{"key": "population", "value": 1000}, {"key": "municipalities", "value": 3}], "comunidades": com,
               "congreso2023": informe.congreso_doc(votos), "terrorismo": informe.terrorismo_doc(terror),
               "servicios": {"hospitales": informe.hospitals_doc(hosp), "nucleares": informe.nuclear_doc(nuc)},
               "meta": {"methods": {k: informe.method_of(k) for k in S.KEYS}, "reproduction": informe.reproduction(ROWS, CTX, simple["nation"])}}
        return doc, simple, votos, terror, hosp

    def run_check(self, doc, simple, votos, terror, hosp, names=frozenset({"Zoe Nadie"}), size=1000):
        return informe.check_doc(doc, size, simple, votos, terror, hosp, set(names))

    def fails(self, *a, **k):
        return [m for lv, m in self.run_check(*a, **k) if lv == "FAIL"]

    def test_consistent_document_passes(self):
        self.assertEqual(self.fails(*self.make()), [])

    def test_population_broken(self):
        doc, *rest = self.make()
        doc["comunidades"][0]["population"] += 1
        self.assertTrue(any("national population" in m for m in self.fails(doc, *rest)))

    def test_not_19_comunidades(self):
        doc, *rest = self.make()
        doc["comunidades"].pop()
        self.assertTrue(any("comunidades (17" in m for m in self.fails(doc, *rest)))

    def test_seats_broken(self):
        doc, *rest = self.make()
        doc["congreso2023"]["groups"][0]["seats"] -= 1
        doc["congreso2023"]["seats"] -= 1
        self.assertTrue(any("seats" in m for m in self.fails(doc, *rest)))

    def test_terrorismo_broken(self):
        doc, *rest = self.make()
        doc["terrorismo"]["total"] += 1
        self.assertTrue(any("terrorismo" in m for m in self.fails(doc, *rest)))

    def test_person_name_found(self):
        doc, *rest = self.make()
        doc["historia"] = {"attribution": "Obra de Zoe Nadie"}
        self.assertTrue(any("person name" in m for m in self.fails(doc, *rest)))

    def test_size_and_url(self):
        doc, *rest = self.make()
        self.assertTrue(any("kB" in m for m in self.fails(doc, *rest, size=200_000)))
        doc["terrorismo"]["source"] = "http://x.es"
        self.assertTrue(any("no URL" in m for m in self.fails(doc, *rest)))

    def test_reproduction_differs(self):
        doc, *rest = self.make()
        doc["meta"]["reproduction"]["income"]["computed"] += 1
        self.assertTrue(any("reproduces" in m for m in self.fails(doc, *rest)))


if __name__ == "__main__":
    unittest.main()

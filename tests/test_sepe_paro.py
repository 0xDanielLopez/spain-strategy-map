import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline import check
from pipeline.build import explorer, lenses, simple
from pipeline.sources import ine_age, sepe_paro as sp

# Synthetic fixtures: invented municipalities (codes 99xxx) and figures, never real rows.
TITLE = ";;;;PARO REGISTRADO POR MUNICIPIOS DESGLOSADO POR SEXO, TRAMOS DE EDAD Y SECTOR DE LA ACTIVIDAD ECONÓMICA;;;;;;;;;;;;;;;"
HEADER = ";".join(sp.HEADER)


def line(month, label, code, name, *cells):
    return ";".join([month, label, "1", "Comunidad Ejemplo", "99", "Provincia Ejemplo", code, name, *cells])


ROWS = [
    # total, men (<25, 25-45, >=45), women (<25, 25-45, >=45), agri, industry, construction, services, no previous job
    line("202509", "Septiembre de 2025", "99001", "Villa Ejemplo", "1000", "10", "100", "200", "20", "250", "420", "10", "100", "90", "700", "100"),
    line("202509", "Septiembre de 2025", "99002", "Aldea", "20", "0", "0", "5", "0", "0", "<5", "0", "0", "0", "15", "5"),
    line("202510", "Octubre de 2025", "99001", "Villa Ejemplo", "950", "10", "90", "190", "20", "240", "400", "10", "90", "90", "670", "90"),
    line("202510", "Octubre de 2025", "99002", "Aldea", "<5", "0", "0", "<5", "0", "0", "0", "0", "0", "0", "<5", "0"),
    line("202510", "Octubre de 2025", "99003", "Pueblo Cero", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0"),
    line("202510", "Octubre de 2025", "ABCDE", "Fila rara", "7", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0"),
]


def write_csv(dirname, name, rows=ROWS, header=HEADER):
    path = Path(dirname) / name
    path.write_bytes(("\r\n".join([TITLE, header, *rows]) + "\r\n").encode(sp.ENCODING))
    return path


class ParseCount(unittest.TestCase):
    def test_secret_is_none_never_zero(self):
        self.assertIsNone(sp.parse_count("<5"))
        self.assertIsNone(sp.parse_count(" "))
        self.assertEqual(sp.parse_count("0"), 0)
        self.assertEqual(sp.parse_count("1387"), 1387)

    def test_unknown_cell_is_an_error(self):
        with self.assertRaises(ValueError):
            sp.parse_count("1.387")
        with self.assertRaises(ValueError):
            sp.parse_count("n/d")


class ParseFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def parsed(self):
        return sp.parse(sp.read_rows(write_csv(self.tmp.name, "p.csv")))

    def test_header_is_validated(self):
        path = write_csv(self.tmp.name, "bad.csv", header=HEADER.replace("total Paro Registrado", "otro"))
        with self.assertRaises(ValueError):
            list(sp.read_rows(path))

    def test_latin1_accents_survive(self):
        path = write_csv(self.tmp.name, "acc.csv", [line("202510", "Octubre de 2025", "99001", "Peñíscola Ñu", *["1"] * 12)])
        self.assertEqual(next(sp.read_rows(path))[7], "Peñíscola Ñu")

    def test_totals_and_secrecy(self):
        totals, _, labels = self.parsed()
        self.assertEqual(totals["99001"], {"202509": 1000, "202510": 950})
        self.assertIsNone(totals["99002"]["202510"])  # "<5": no figure
        self.assertEqual(totals["99003"]["202510"], 0)  # "0": a real zero
        self.assertNotIn("ABCDE", totals)  # not a 5-digit municipality code
        self.assertEqual(labels["202510"], "Octubre de 2025")

    def test_sex_and_sector_split_is_none_when_a_cell_is_secret(self):
        _, details, _ = self.parsed()
        d = details["99001"]["202510"]
        self.assertEqual((d["men"], d["women"]), (290, 660))
        self.assertEqual(d["sectors"]["services"], 670)
        self.assertIsNone(details["99002"]["202509"]["women"])
        self.assertIsNone(details["99002"]["202510"]["men"])
        self.assertEqual(details["99002"]["202510"]["sectors"]["agriculture"], 0)
        self.assertIsNone(details["99002"]["202510"]["sectors"]["services"])

    def test_bad_month_or_width_is_an_error(self):
        with self.assertRaises(ValueError):
            sp.parse([["20251", "x", "1", "c", "1", "p", "99001", "n"] + ["1"] * 12])
        with self.assertRaises(ValueError):
            sp.parse([["202510", "x", "1", "c", "1", "p", "99001", "n", "1"]])

    def test_payload(self):
        out = sp.build_payload(*self.parsed())
        self.assertEqual(out["latest"], "202510")
        self.assertEqual(out["year_ago"], None)  # 202410 is not in the file
        self.assertEqual(out["months"], ["202509", "202510"])
        self.assertEqual(out["municipalities"]["99001"]["months"]["202510"], 950)
        self.assertIsNone(out["municipalities"]["99002"]["months"]["202510"])
        self.assertIsNone(out["municipalities"]["99003"]["months"]["202509"])  # not in September: absent, not 0
        self.assertEqual(out["national"]["202510"], {"sum": 950, "municipalities": 3, "secret": 1})
        self.assertEqual(out["national"]["202509"]["sum"], 1020)

    def test_year_ago_is_found_when_present(self):
        totals = {"99001": {"202410": 1, "202510": 2}}
        details = {"99001": {"202410": {}, "202510": {"men": 1, "women": 1, "sectors": {}}}}
        out = sp.build_payload(totals, details, {"202410": "Octubre de 2024", "202510": "Octubre de 2025"})
        self.assertEqual(out["year_ago"], "202410")


class MergedMunicipalities(unittest.TestCase):
    def d(self, men, women, services):
        return {"men": men, "women": women, "sectors": {k: (services if k == "services" else 0) for k in sp.SECTORS}}

    def data(self):
        totals = {"99010": {"202510": 50}, "99011": {"202510": 105, "202509": None}, "99012": {"202510": 0, "202509": 0},
                  "99020": {"202510": 7}}
        details = {"99010": {"202510": self.d(30, 20, 33)}, "99011": {"202510": self.d(None, 60, 80), "202509": self.d(1, 1, 1)},
                   "99012": {"202510": self.d(0, 0, 0), "202509": self.d(0, 0, 0)}, "99020": {"202510": self.d(4, 3, 7)}}
        return totals, details

    def test_the_old_codes_add_up_and_the_false_zero_is_replaced(self):
        totals, details = self.data()
        sp.merge_municipalities(totals, details, {"99012": ("99010", "99011")})
        self.assertEqual(totals["99012"]["202510"], 155)  # not the 0 the SEPE published under the merged code
        self.assertEqual(details["99012"]["202510"]["women"], 80)
        self.assertIsNone(details["99012"]["202510"]["men"])  # one part is secret: no partial sum
        self.assertEqual(details["99012"]["202510"]["sectors"]["services"], 113)
        self.assertEqual(sorted(totals), ["99012", "99020"])  # old codes dropped, others untouched
        self.assertEqual(totals["99020"], {"202510": 7})

    def test_a_secret_part_makes_the_month_none(self):
        totals, details = self.data()
        sp.merge_municipalities(totals, details, {"99012": ("99010", "99011")})
        self.assertNotIn("202509", totals["99012"])  # 99010 has no September row at all

    def test_a_merged_code_whose_parts_are_absent_is_left_alone(self):
        totals, details = self.data()
        sp.merge_municipalities(totals, details, {"99012": ("99010", "99999")})
        self.assertEqual(totals["99012"], {"202510": 0, "202509": 0})
        self.assertIn("99010", totals)

    def test_the_two_real_mergers_are_listed(self):
        self.assertEqual(sp.MERGED["36902"], ("36011", "36012"))  # Cerdedo + Cotobade
        self.assertEqual(sp.MERGED["15902"], ("15026", "15063"))  # Cesuras + Oza dos Ríos


class YearsToFetch(unittest.TestCase):
    def test_online_picks_this_year_when_served(self):
        with mock.patch.object(sp, "year_served", return_value=True):
            self.assertEqual(sp.years_to_fetch(False, [], date(2026, 11, 28)), [2025, 2026])

    def test_online_falls_back_to_last_year(self):
        with mock.patch.object(sp, "year_served", return_value=False):
            self.assertEqual(sp.years_to_fetch(False, [], date(2027, 1, 3)), [2025, 2026])

    def test_html_answer_is_missing(self):
        class R:
            status = 206
            headers = {"Content-Type": "text/html;charset=UTF-8"}
            def __enter__(self): return self
            def __exit__(self, *a): return False
        with mock.patch.object(sp.fetch, "url_exists", return_value=True), \
                mock.patch.object(sp.urllib.request, "urlopen", return_value=R()):
            self.assertFalse(sp.year_served("https://x/y.csv"))
        R.headers = {"Content-Type": "text/csv"}
        with mock.patch.object(sp.fetch, "url_exists", return_value=True), \
                mock.patch.object(sp.urllib.request, "urlopen", return_value=R()):
            self.assertTrue(sp.year_served("https://x/y.csv"))

    def test_offline_uses_the_cache(self):
        self.assertEqual(sp.years_to_fetch(True, [2024, 2026, 2025]), [2025, 2026])
        self.assertEqual(sp.years_to_fetch(True, [2026]), [2025, 2026])
        with self.assertRaises(FileNotFoundError):
            sp.years_to_fetch(True, [])


AGE_HEADER = "Total Nacional;Provincias;Municipios;Sexo;Edad;Nacionalidad;Periodo;Total"


def age_rows(code, name, period, groups, total, sex="Total", nat="Total"):
    out = [f";;{code} {name};{sex};Todas las edades;{nat};{period};{total}"]
    out += [f";;{code} {name};{sex};{g};{nat};{period};{v}" for g, v in groups.items()]
    return out


class AgeSource(unittest.TestCase):
    GROUPS = {g: "10" for g in ine_age.WORKING_AGE}

    def rows(self):
        lines = [AGE_HEADER]
        lines += age_rows("99001", "Villa Ejemplo", "2025", self.GROUPS, "200")
        lines += age_rows("99001", "Villa Ejemplo", "2026", {**self.GROUPS, "De 20 a 24 años": "1.010"}, "1.500")
        lines += age_rows("99001", "Villa Ejemplo", "2026", {g: "9" for g in self.GROUPS}, "99", nat="Extranjera")  # ignored
        lines += age_rows("99001", "Villa Ejemplo", "2026", {g: "9" for g in self.GROUPS}, "99", sex="Mujeres")  # ignored
        lines += age_rows("99002", "Aldea", "2026", {**self.GROUPS, "De 60 a 64 años": "."}, "120")
        lines += ["Total Nacional;;;Total;Todas las edades;Total;2026;49.618.622", ";28 Madrid;;Total;De 15 a 19 años;Total;2026;5"]
        lines += [f";;99001 Villa Ejemplo;Total;{a};Total;2026;3" for a in ("De 0 a 4 años", "De 65 a 69 años")]  # outside 15-64
        return [r.split(";") for r in lines[1:]]

    def test_working_age_is_the_ten_groups_from_15_to_64(self):
        self.assertEqual(ine_age.WORKING_AGE[0], "De 15 a 19 años")
        self.assertEqual(ine_age.WORKING_AGE[-1], "De 60 a 64 años")
        self.assertEqual(len(ine_age.WORKING_AGE), 10)

    def test_latest_period_totals_only(self):
        out = ine_age.build_payload(ine_age.parse(self.rows()))
        self.assertEqual(out["period"], "2026")
        self.assertEqual(out["municipalities"]["99001"], {"pop": 1500, "pop_15_64": 1100})  # 9 x 10 + 1,010

    def test_a_missing_group_gives_none_not_a_partial_sum(self):
        out = ine_age.build_payload(ine_age.parse(self.rows()))
        self.assertEqual(out["municipalities"]["99002"], {"pop": 120, "pop_15_64": None})

    def test_only_municipal_rows(self):
        self.assertEqual(sorted(ine_age.parse(self.rows())), ["99001", "99002"])


class LensAndColumn(unittest.TestCase):
    PARO = {"latest": "202510", "year_ago": "202410", "latest_label": "Octubre de 2025",
            "municipalities": {"99001": {"months": {"202510": 950, "202410": 900}}, "99002": {"months": {"202510": None}},
                               "99003": {"months": {"202510": 0}}}}
    AGE = {"period": "2026", "municipalities": {"99001": {"pop_15_64": 6000}, "99002": {"pop_15_64": 40}, "99003": {"pop_15_64": 50}}}

    def recs(self):
        ine = {c: {"pop": 100} for c in ("99001", "99002", "99003")}
        empty = {"municipalities": {}}
        return lenses.merge_records(["99001", "99002", "99003", "99004"], ine, empty, empty, empty, paro=self.PARO, age=self.AGE)

    def test_merge_keeps_secret_as_none_and_zero_as_zero(self):
        a, b, c, d = self.recs()
        self.assertEqual((a["paro"], a["paro_year_ago"], a["pop_15_64"]), (950, 900, 6000))
        self.assertIsNone(b["paro"])
        self.assertEqual(c["paro"], 0)
        self.assertEqual((d["paro"], d["pop_15_64"]), (None, None))

    def test_merge_without_the_new_interims_still_works(self):
        empty = {"municipalities": {}}
        r = lenses.merge_records(["99001"], {"99001": {"pop": 5}}, empty, empty, empty)[0]
        self.assertIsNone(r["paro"])
        self.assertIsNone(r["pop_15_64"])

    def test_lens_terms(self):
        a, b, c, d = self.recs()
        self.assertEqual(lenses._terms_unemployment(a), (950, 6000))
        self.assertIsNone(lenses._terms_unemployment(b))  # secret: no data, not a 0 % town
        self.assertEqual(lenses._terms_unemployment(c), (0, 50))  # a real 0
        self.assertIsNone(lenses._terms_unemployment(d))

    def test_lens_is_defined_for_the_map(self):
        terms, meta = lenses.NEW_LENSES["unemployment"]
        self.assertEqual((meta["group"], meta["higher_is"], meta["format"], meta["source"]), ("prosperity", "bad", "pct", "sepe_paro"))
        self.assertIn("{month}", meta["description"])
        self.assertIn("Origen de los datos: Servicio Público de Empleo Estatal", meta["description"])
        self.assertIn("15 a 64", meta["description"])

    def test_hex_ratio_is_population_weighted_and_needs_coverage(self):
        recs = [{"pop": 6000, "paro": 600, "pop_15_64": 3000}, {"pop": 1000, "paro": None, "pop_15_64": 500},
                {"pop": 100, "paro": 10, "pop_15_64": 50}]
        v = lenses.hex_ratio([(0, 1.0), (2, 1.0)], recs, lenses._terms_unemployment)
        self.assertAlmostEqual(v, 610 / 3050)
        self.assertIsNone(lenses.hex_ratio([(0, 1.0), (1, 1.0)], recs, lenses._terms_unemployment))  # secret town holds > 10 %

    def test_county_row_ends_with_the_rate_as_a_fraction(self):
        muni = {"code": "99001", "name": "Villa", "province": "99", "area_km2": 10.0}
        a, b, _, _ = self.recs()
        self.assertEqual(explorer.county_row(muni, a, "XX", None, -1)[-1], round(950 / 6000, 4))
        self.assertIsNone(explorer.county_row(muni, b, "XX", None, -1)[-1])
        self.assertEqual(explorer.COLUMNS[-1], "unemployment")
        self.assertEqual(len(explorer.county_row(muni, None, "XX", None, -1)), len(explorer.COLUMNS))


class FrontPage(unittest.TestCase):
    def test_indicator_is_before_mayor_pay_one_decimal_and_bad_when_high(self):
        ind = next(i for i in simple.INDICATORS if i[0] == "unemployment")
        self.assertEqual(simple.KEYS[-11:], ["unemployment", "turnout_2023", "rent_change", "single_households", "under18", "interior_balance", "census_unemployment", "gini", "pensions_income", "companies", "mayor_pay"])
        self.assertEqual((ind[0], ind[6]), ("unemployment", "bad"))
        self.assertEqual(simple.to_value("unemployment", 0.12345), 12.3)
        self.assertIsNone(simple.to_value("unemployment", None))
        self.assertEqual(simple.round_value("unemployment", 8.349), 8.3)

    def test_month_goes_in_year_label_and_source(self):
        paro = {"latest": "202610", "latest_label": "Octubre de 2026"}
        key, label, unit, fmt, year, source, higher, icon = simple.paro_indicator(next(i for i in simple.INDICATORS if i[0] == "unemployment"), paro)
        self.assertEqual((key, year, higher), ("unemployment", 2026, "bad"))
        self.assertIn("octubre de 2026", label)
        self.assertIn("octubre de 2026", source)
        self.assertIn("Servicio Público de Empleo Estatal", source)


class CheckLines(unittest.TestCase):
    def run_check(self, rows, paro_total=600, pop=6000, lens_desc="SEPE Servicio Público de Empleo Estatal, tabla 68535"):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "sepe_paro.json").write_text(json.dumps({"data": {"latest": "202510", "municipalities": {"99001": {"months": {"202510": paro_total}}}}}))
            (tmp / "ine_age.json").write_text(json.dumps({"data": {"municipalities": {"99001": {"pop_15_64": pop}}}}))
            counties = {"columns": ["geoid", "unemployment"], "rows": rows}
            lens = {"lenses": [{"id": "unemployment", "description": lens_desc}]}
            r = check.Report(quiet=True)
            check.check_unemployment(r, lens, counties, tmp)
            return r

    def test_plausible_data_passes(self):
        r = self.run_check([["99001", 0.1], ["99002", 0.05], ["99003", None]])
        self.assertEqual(r.count("FAIL"), 0)
        self.assertEqual(r.count("PASS"), 3)

    def test_national_rate_out_of_range_fails(self):
        self.assertEqual(self.run_check([["99001", 0.1]], paro_total=60).count("FAIL"), 1)  # 1 %
        self.assertEqual(self.run_check([["99001", 0.1]], paro_total=3000).count("FAIL"), 1)  # 50 %

    def test_a_municipality_above_60_percent_fails(self):
        self.assertEqual(self.run_check([["99001", 0.61]]).count("FAIL"), 1)

    def test_low_coverage_warns_and_lens_must_cite_sources(self):
        self.assertEqual(self.run_check([["99001", 0.1]] + [[f"9900{i}", None] for i in range(2, 9)]).count("WARN"), 1)
        self.assertEqual(self.run_check([["99001", 0.1]], lens_desc="sin fuentes").count("FAIL"), 1)

    def test_missing_interims_are_skipped(self):
        r = check.Report(quiet=True)
        check.check_unemployment(r, None, {"columns": ["unemployment"], "rows": []}, Path("/nonexistent"))
        self.assertEqual((r.count("FAIL"), r.count("PASS")), (0, 0))


if __name__ == "__main__":
    unittest.main()

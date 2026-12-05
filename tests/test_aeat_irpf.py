"""AEAT IRPF statistics by municipality: annex parsing, the secrecy and duplicate-code rules, the means, the checks and the simple_more.json block."""

import unittest
from pathlib import Path

from pipeline.build import simple
from pipeline.sources import aeat_irpf as A

WEB = Path(__file__).resolve().parent.parent / "web"

# one annex sheet in the layout of the files: a province-level section (no code), then the municipal section with "Código Municipio"
HEAD_PROV = {"E": "Distribución Geográfica", "G": "Número total\ndeclaraciones"}
HEAD_MUNI = {"E": "Distribución Geográfica", "H": "Código\nMunicipio", "I": "Número total\ndeclaraciones"}


def muni_row(name, code, decl):
    return {"G": name, "H": code, "I": decl}


DECL_ROWS = [
    HEAD_PROV, {"E": "Castilla-La Mancha", "G": "100"}, {"E": "Castilla-La Mancha", "F": "Guadalajara", "G": "100"},
    HEAD_MUNI, {"E": "Castilla-La Mancha", "F": "Guadalajara", "I": "100"},
    muni_row("Guadalajara", "19130", "60.0"), muni_row("IRIEPAL", "19130", "10.0"),   # a merged municipality sits under the surviving code
    muni_row("Tondos", "19999", "S.E."), muni_row("Albacete", "02003", "30.0"),
]
AMOUNT_HEAD = {"E": "Distribución Geográfica", "H": "Código\nMunicipio", "I": "RENTAS DEL\nTRABAJO", "J": "RENTAS DEL\nCAPITAL\nMOBILIARIO",
               "K": "RENTAS DE BIENES\nINMUEBLES NO AFECTOS A\nACTIV. ECONÓMICAS", "L": "RENTAS DE\nACTIVIDADES\nECONÓMICAS", "M": "OTRAS RENTAS",
               "N": "GANANCIAS\nPATRIMONIALES\nNETAS", "O": "RENTAS\nEXENTAS", "P": "Trabajo\npersonal", "Q": "RENTA BRUTA", "R": "Renta bruta\nsujeta",
               "S": "Renta bruta\nexenta", "T": "RENTA\nDISPONIBLE"}


def amount_row(name, code, parts, gross, net):
    r = {"G": name, "H": code, "Q": gross, "T": net}
    for col, v in zip("IJKLMNO", parts):
        r[col] = v
    return r


class Cells(unittest.TestCase):
    def test_secrecy_is_none_and_never_zero(self):
        self.assertIsNone(A.num("S.E."))
        self.assertIsNone(A.num(""))
        self.assertIsNone(A.num(None))
        self.assertEqual(A.num("0.0"), 0.0)
        self.assertEqual(A.num("1.2962992631607E11"), 129629926316.07)
        with self.assertRaises(ValueError):
            A.num("12,5")

    def test_the_mean_is_the_amount_per_declaration_to_the_euro_round_half_up(self):
        self.assertEqual(A.mean(95877939740.44, 2038778), 47027)  # Madrid: the AEAT prints 47.027
        self.assertEqual(A.mean(100, 8), 13)  # 12.5 -> 13
        self.assertIsNone(A.mean(None, 10))
        self.assertIsNone(A.mean(10, 0))


class Reader(unittest.TestCase):
    def test_a_workbook_with_inline_strings_and_no_shared_strings_is_read(self):
        import tempfile
        import zipfile
        from pipeline.sources.ine_sections import _xlsx_rows
        main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        with tempfile.TemporaryDirectory() as d:
            z = zipfile.ZipFile(Path(d) / "a.xlsx", "w")
            z.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets><sheet name="1.1" sheetId="1" r:id="rId1"/></sheets></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{main}"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Madrid</t></is></c><c r="B1"><v>5.0</v></c><c r="C1"></c></row></sheetData></worksheet>')
            z.close()
            self.assertEqual(list(_xlsx_rows(Path(d) / "a.xlsx", "1.1")), [{"A": "Madrid", "B": "5.0"}])


class Sheet(unittest.TestCase):
    def test_only_the_section_with_a_code_is_read_and_a_code_keeps_every_row(self):
        muni, prov = A.parse_sheet(DECL_ROWS, [A.H_DECL])
        self.assertEqual(sorted(muni), ["02003", "19130", "19999"])
        self.assertEqual([r[A.H_DECL] for r in muni["19130"]], [60.0, 10.0])
        self.assertIsNone(muni["19999"][0][A.H_DECL])  # hidden, not 0
        self.assertEqual(prov, {"Guadalajara": {A.H_DECL: 100.0}})

    def test_a_missing_code_column_means_no_municipal_rows(self):
        self.assertEqual(A.parse_sheet([HEAD_PROV, {"G": "Algo", "H": "19130", "I": "1"}], [A.H_DECL])[0], {})


class Annex(unittest.TestCase):
    def combine(self, amounts):
        # the same combination parse_annex does, on in-memory rows
        d_m, d_p = A.parse_sheet(DECL_ROWS, [A.H_DECL])
        a_m, a_p = A.parse_sheet([AMOUNT_HEAD] + amounts, [A.H_GROSS, A.H_NET, *A.H_PARTS])
        return d_m, a_m

    def test_the_rows_of_a_code_are_added_and_a_hidden_row_makes_the_total_unknown(self):
        amounts = [amount_row("Guadalajara", "19130", ["50", "10", "0", "0", "0", "0", "0"], "60", "40"),
                   amount_row("IRIEPAL", "19130", ["8", "2", "0", "0", "0", "0", "0"], "10", "7"),
                   amount_row("Tondos", "19999", ["S.E."] * 7, "S.E.", "S.E."),
                   amount_row("Albacete", "02003", ["20", "5", "0", "0", "0", "0", "5"], "30", "20")]
        d_m, a_m = self.combine(amounts)
        self.assertEqual({c: len(v) for c, v in d_m.items()}, {c: len(v) for c, v in a_m.items()})
        self.assertEqual(A._add([r[A.H_GROSS] for r in a_m["19130"]]), 70.0)
        self.assertIsNone(A._add([r[A.H_GROSS] for r in a_m["19999"]]))  # secrecy: unknown, never 0
        self.assertIsNone(A._add([]))


def entry(declarations, gross, net, hidden=0, known=None):
    k = declarations if known is None else known
    return {"name": "x", "declarations": declarations, "gross": gross, "net": net, "hidden": hidden,
            "decl_known": k, "gross_known": gross or 0, "net_known": net or 0, "parts_gap": 0.0}


class Provinces(unittest.TestCase):
    def test_the_province_row_must_be_the_sum_of_one_province(self):
        muni = {"19001": entry(60, 600.0, 400.0), "19002": entry(40, 400.0, 300.0), "02001": entry(7, 70.0, 50.0)}
        A.check_provinces(muni, {"Guadalajara": {"declarations": 100.0, "gross": 1000.0, "net": 700.0}})
        with self.assertRaises(ValueError):
            A.check_provinces(muni, {"Guadalajara": {"declarations": 101.0, "gross": 1000.0, "net": 700.0}})  # exact when nothing is hidden
        with self.assertRaises(ValueError):
            A.check_provinces(muni, {"Guadalajara": {"declarations": 100.0, "gross": 1005.0, "net": 700.0}})

    def test_with_a_hidden_row_the_province_may_be_a_little_above_the_rows_with_a_figure(self):
        muni = {"19001": entry(60, 600.0, 400.0), "19002": entry(None, None, None, hidden=1, known=0)}
        A.check_provinces(muni, {"Guadalajara": {"declarations": 63.0, "gross": 600.0, "net": 400.0}})
        with self.assertRaises(ValueError):
            A.check_provinces(muni, {"Guadalajara": {"declarations": 500.0, "gross": 600.0, "net": 400.0}})


def page(rows):
    body = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
    return f'<html><head><meta name="date" content="9/10/26 13:36"></head><body><table>{body}</table></body></html>'


class Pages(unittest.TestCase):
    def test_municipal_page_reads_the_printed_figures(self):
        t = page([("NÚMERO DE DECLARACIONES", "377.664"), ("NÚMERO DE TITULARES DE LA DECLARACIÓN", "414.988"),
                  ("RENTA BRUTA MEDIA", "34.032"), ("RENTA DISPONIBLE MEDIA", "27.064")])
        self.assertEqual(A.municipal_page(t), {"declarations": 377664, "gross": 34032, "net": 27064})
        with self.assertRaises(ValueError):
            A.municipal_page(page([("RENTA BRUTA MEDIA", "1")]))

    def test_the_national_page_has_the_total_and_the_count_of_municipalities(self):
        t = page([("Esquina Total NÚMERO DE DECLARACIONES", "24.628.279"), ("NÚMERO DE MUNICIPIOS", "7.604"), ("RENTA BRUTA MEDIA", "33.239"),
                  ("RENTA DISPONIBLE MEDIA", "26.616"), ("RENTA BRUTA", "818.614.532.677")])
        self.assertEqual(A.national_page(t), {"declarations": 24628279, "municipalities": 7604, "gross_mean": 33239, "net_mean": 26616, "gross": 818614532677})

    def test_the_date_of_a_page_and_the_list_of_municipalities(self):
        self.assertEqual(A.page_date(page([])), "2026-10-09")
        menu = ('<a href="jrubikaaa.html" role="menuitem">Jaén-23050</a><a href="jrubikbbb.html" role="menuitem">Jonquera, La-17086</a>'
                '<a href="jrubikccc.html" role="menuitem">J</a>')
        self.assertEqual(A.published_pages(menu), {"23050": "jrubikaaa", "17086": "jrubikbbb"})
        self.assertEqual(A.letters(menu), [("jrubikccc", "J")])


IRPF = {"year": 2024, "file_date": "2026-09-17", "page_date": "2026-10-09",
        "municipalities": {"41091": {"name": "Sevilla", "declarations": 377664, "gross": 34032, "net": 27064},
                           "28079": {"name": "Madrid", "declarations": 2038778, "gross": 47027, "net": 36303},
                           "99999": {"name": "Fuera", "declarations": 5000, "gross": 20000, "net": 17000}},
        "nation": {"declarations": 24628279, "gross": 33239, "net": 26616, "municipalities": 7604}}


def row_(code):
    return [code, "x", code[:2], "01", 100] + [None] * len(simple.KEYS)


class Block(unittest.TestCase):
    def setUp(self):
        self.b = simple.irpf_more([row_("41091"), row_("28079"), row_("04001")], IRPF)

    def test_keyed_by_code_and_only_the_municipalities_in_the_list(self):
        self.assertEqual(self.b["keys"], ["declarations", "gross", "net"])
        self.assertEqual(self.b["by_code"], {"28079": [2038778, 47027, 36303], "41091": [377664, 34032, 27064]})
        self.assertNotIn("04001", self.b["by_code"])  # no entry: the card says "sin dato en esta estadística", never 0
        self.assertEqual(self.b["outside_map"], 1)
        self.assertEqual(self.b["nation"], {"declarations": 24628279, "gross": 33239, "net": 26616})

    def test_the_credit_cites_the_source_and_both_dates(self):
        c = simple.irpf_credit(IRPF)
        self.assertIn("Origen de los datos: Agencia Tributaria (AEAT)", c)
        self.assertIn("ejercicio 2024", c)
        self.assertIn("17-09-2026", c)
        self.assertIn("09-10-2026", c)

    def test_the_source_is_registered_and_required(self):
        from pipeline.sources import BY_ID
        self.assertIn("aeat_irpf", BY_ID)
        self.assertIn("aeat_irpf", simple.REQUIRES)

    def test_the_published_block_has_the_figures_of_sevilla_and_madrid(self):
        import json
        m = json.loads((WEB / "data" / "simple_more.json").read_text(encoding="utf-8"))["irpf_more"]
        self.assertEqual(m["by_code"]["41091"], [377664, 34032, 27064])
        self.assertEqual(m["by_code"]["28079"], [2038778, 47027, 36303])
        self.assertNotIn("48020", m["by_code"])  # Bilbao: País Vasco is not in this statistic


class Card(unittest.TestCase):
    def test_the_text_says_what_the_source_measures(self):
        js = (WEB / "simple" / "simple.js").read_text(encoding="utf-8")
        self.assertIn("income: irpfMore", js)
        self.assertIn("MORE.irpf_more", js)
        self.assertIn("cifras por declaración, no por persona ni por hogar", js)
        self.assertIn("sin dato en esta estadística", js)
        self.assertIn("más de 1.000 habitantes", js)
        self.assertIn("Navarra ni del País Vasco", js)
        self.assertNotIn("—", js)
        self.assertNotIn("—", (WEB / "simple" / "cambios.js").read_text(encoding="utf-8"))

    def test_the_strip_lists_the_exercise_only_for_municipalities_with_data(self):
        js = (WEB / "simple" / "cambios.js").read_text(encoding="utf-8")
        self.assertIn("AEAT, IRPF por municipios", js)
        self.assertIn("more: 'irpf_more'", js)
        self.assertIn("'ejercicio ' + m.year", js)
        self.assertIn("hasRow", js)


if __name__ == "__main__":
    unittest.main()

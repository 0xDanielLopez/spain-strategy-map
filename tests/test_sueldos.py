"""Public-sector pay: the ISPA source (XLSX parsing, name join), tablas.yaml, the sueldos.json builder and the mayor_pay
indicator of simple.json. SYNTHETIC fixtures (invented town halls and amounts) except the checks of the committed
data/sueldos/tablas.yaml, which read the real file."""

import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from pipeline import check
from pipeline.build import simple, sueldos
from pipeline.core.paths import RAW
from pipeline.sources import BY_ID, ispa
from pipeline.sources.auf import read_sheet

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def make_xlsx(path: Path, rows: list[list[tuple[str, str] | None]], sheet="Hoja1") -> None:
    """A tiny XLSX with shared strings. `rows[i]` = cells from column B ("text" or "num"), None = no cell written.
    The first rows (1-4) are left empty like the ISPA files (the table starts at row 6)."""
    strings: list[str] = []
    xml_rows = []
    for n, cells in enumerate(rows, start=6):
        out = []
        for j, cell in enumerate(cells):
            if cell is None:
                continue
            ref = f"{chr(ord('B') + j)}{n}"
            kind, text = cell
            if kind == "text":
                strings.append(text)
                out.append(f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>')
            elif kind == "empty":
                out.append(f'<c r="{ref}" s="3"/>')  # a styled cell with no value, like Barakaldo's extra one
            else:
                out.append(f'<c r="{ref}"><v>{text}</v></c>')
        xml_rows.append(f'<row r="{n}">{"".join(out)}</row>')
    sst = "".join(f"<si><t>{s}</t></si>" for s in strings)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {NS} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   f'<sheets><sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", f"<sst {NS}>{sst}</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {NS}><sheetData>{''.join(xml_rows)}</sheetData></worksheet>")


def t(x):
    return ("text", x)


def n(x):
    return ("num", str(x))


MAYOR_HEADER = [t("AYUNTAMIENTO"), t("PROVINCIA"), t("CCAA"), t("RÉGIMEN DEDICACIÓN"), t("TOTAL PERCIBIDO")]


class XlsxParsing(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_total_is_read_by_position_even_with_an_extra_empty_cell(self):
        rows = [MAYOR_HEADER,
                [t("Agost Ficticio"), t("Alacant/Alicante"), t("Comunitat Valenciana"), t("Exclusiva"), n(45924)],
                # the Barakaldo case: a 6th cell, empty, after the total
                [t("Barakaldo Ficticio"), t("Bizkaia"), t("País Vasco"), t("Exclusiva"), n("76908.160000000003"), ("empty", "")],
                [t("Pueblo Ficticio"), t("Soria"), t("Castilla y León"), t("Sin dedicación"), n(0)],
                [t("(**) nota a pie")]]
        make_xlsx(self.dir / "a.xlsx", rows)
        got = ispa.parse_alcaldes(read_sheet(self.dir / "a.xlsx", "Hoja1"))
        self.assertEqual([g["name"] for g in got], ["Agost Ficticio", "Barakaldo Ficticio", "Pueblo Ficticio"])
        self.assertEqual([g["total"] for g in got], [45924.0, 76908.16, 0.0])
        self.assertEqual([g["dedicacion"] for g in got], ["exclusiva", "exclusiva", "sin dedicación"])
        self.assertNotIn("nombre", got[0])  # no personal data exists in the files and none is added

    def test_columns_are_found_by_header_not_by_fixed_index(self):
        # the same table shifted one column to the right still parses
        rows = [[None] + MAYOR_HEADER, [None, t("Villa Ficticia"), t("Soria"), t("Castilla y León"), t("Parcial"), n(1234.5)]]
        make_xlsx(self.dir / "b.xlsx", rows)
        got = ispa.parse_alcaldes(read_sheet(self.dir / "b.xlsx", "Hoja1"))
        self.assertEqual(got[0]["total"], 1234.5)
        self.assertEqual(got[0]["dedicacion"], "parcial")

    def test_a_missing_header_is_an_error(self):
        make_xlsx(self.dir / "c.xlsx", [[t("otra cosa")]])
        with self.assertRaises(ValueError):
            ispa.parse_alcaldes(read_sheet(self.dir / "c.xlsx", "Hoja1"))

    def test_sin_remitir_and_ccaa_tables(self):
        make_xlsx(self.dir / "d.xlsx", [[t("AYUNTAMIENTO"), t("PROVINCIA"), t("CCAA"), t("Nº HABITANTES")],
                                        [t("Pueblo (**)"), t("Soria"), t("Castilla y León"), n(60)],
                                        [t("(**)  Incorpora información dudosa")]])
        got = ispa.parse_sin_remitir(read_sheet(self.dir / "d.xlsx", "Hoja1"))
        self.assertEqual(got, [{"name": "Pueblo", "province": "Soria", "ccaa": "Castilla y León", "habitantes": 60}])
        make_xlsx(self.dir / "e.xlsx", [[t("COMUNIDAD AUTÓNOMA"), t("CARGO"), t("Nº efectivos"), t("RETRIBUCIÓN (POR PERSONA)")],
                                        [t("VALENCIANA, COMUNITAT"), t("CONSEJERO /A"), n(8), n("68297.399999999994")],
                                        [t("MADRID, COMUNIDAD DE"), t("PRESIDENTE/A"), n(1), n(100)],
                                        [t("Nota: País Vasco no ha remitido datos")]])
        got = ispa.parse_ccaa(read_sheet(self.dir / "e.xlsx", "Hoja1"))
        self.assertEqual([(g["cargo"], g["n"], g["retribucion"]) for g in got], [("consejero", 8, 68297.4), ("presidente", 1, 100.0)])


MUNIS = [
    {"code": "03014", "name": "Alicante / Alacant", "province": "03"},
    {"code": "15030", "name": "Coruña, A", "province": "15"},
    {"code": "35016", "name": "Palmas de Gran Canaria, Las", "province": "35"},
    {"code": "46250", "name": "València", "province": "46"},
    {"code": "03070", "name": "Alfàs del Pi, l'", "province": "03"},
    {"code": "33037", "name": "Mieres", "province": "33"},
    {"code": "17105", "name": "Mieres", "province": "17"},
    {"code": "31001", "name": "Abáigar", "province": "31"},
    {"code": "31002", "name": "Abárzuza/Abartzuza", "province": "31"},
    {"code": "99001", "name": "Villa Norte", "province": "99"},
    {"code": "99002", "name": "Villa Norte/Iparra", "province": "99"},
]


class NameJoin(unittest.TestCase):
    def test_keys_ignore_accents_articles_and_punctuation(self):
        self.assertEqual(ispa.side_key("Coruña, A"), ispa.side_key("A Coruña"))
        self.assertEqual(ispa.side_key("Palmas, Las"), "laspalmas")
        self.assertEqual(ispa.side_key("l'Alfàs del Pi"), ispa.side_key("Alfàs del Pi, l'"))
        self.assertEqual(ispa.side_key("Pueblo (**)"), "pueblo")
        self.assertEqual(ispa.name_keys("Alacant/Alicante")[1], ["alacant", "alicante"])

    def test_province_names_of_ispa(self):
        for text, code in [("Alacant/Alicante", "03"), ("València/Valencia", "46"), ("Castelló/Castellón", "12"), ("Rioja, La", "26"),
                           ("Coruña, A", "15"), ("Palmas, Las", "35"), ("Araba/Alava", "01"), ("Illes Balears", "07"), ("Asturias", "33")]:
            self.assertEqual(ispa.province_code(text), code, text)
        self.assertIsNone(ispa.province_code("Atlántida"))

    def rows(self, *pairs):
        rows = [{"name": n, "province_code": p} for n, p in pairs]
        ispa.match_names(rows, MUNIS)
        return [r["code"] for r in rows]

    def test_co_official_names_either_order_and_articles(self):
        got = self.rows(("Alacant/Alicante", "03"), ("Alicante", "03"), ("A Coruña", "15"),
                        ("Palmas de Gran Canaria, Las", "35"), ("Valencia/València", "46"), ("l'Alfàs del Pi", "03"))
        self.assertEqual(got, ["03014", "03014", "15030", "35016", "46250", "03070"])

    def test_one_side_of_a_bilingual_name_is_enough(self):
        self.assertEqual(self.rows(("Abárzuza", "31"), ("Abartzuza", "31"), ("Abáigar", "31")), ["31002", "31002", "31001"])

    def test_same_name_in_two_provinces_is_told_apart_by_province(self):
        self.assertEqual(self.rows(("Mieres", "33"), ("Mieres", "17")), ["33037", "17105"])

    def test_ambiguous_or_unknown_rows_stay_unmatched(self):
        # "Villa Norte" is a whole-name match of 99001 and a side of 99002: the whole name wins; "Iparra" is only a side of one
        self.assertEqual(self.rows(("Villa Norte", "99"), ("Iparra", "99")), ["99001", "99002"])
        self.assertEqual(self.rows(("Mieres", None), ("Inexistente", "33")), [None, None])

    def test_the_leftover_alfarp_is_alfarb(self):
        self.assertEqual(ispa.ALIASES[("46", "Alfarp")], "46026")

    def test_aliases_resolve_reviewed_exceptions(self):
        rows = [{"name": "Maó-Mahón", "province_code": "07"}]
        ispa.match_names(rows, [{"code": "07032", "name": "Maó", "province": "07"}])
        self.assertEqual(rows[0]["code"], "07032")


FILE_DATES = {"retribuciones_alcaldes.xlsx": "2026-11-13", "ayuntamientos_sin_remitir.xlsx": "2026-05-19",
              "presidentes_consejeros_ccaa.xlsx": "2025-09-25", "funcionarios_ccaa.pdf": "2025-09-25"}


def ispa_data():
    alcaldes = [{"name": f"P{i}", "province": "x", "ccaa": "y", "dedicacion": d, "total": tot, "code": f"{i:05d}"}
                for i, (d, tot) in enumerate([("exclusiva", 40000.0), ("parcial", 10000.0), ("sin dedicación", 0.0), ("sin dedicación", 100.5)], 1)]
    return {"ano": 2024, "last_modified": "2026-11-13", "files_last_modified": FILE_DATES, "alcaldes": alcaldes + [{**alcaldes[0], "code": None, "name": "Q"}],
            "sin_remitir": [{"name": "R", "province": "x", "ccaa": "y", "habitantes": 10, "code": "00009"}]}


class MayorPayIndicator(unittest.TestCase):
    def test_pay_and_dedication_by_code_skip_unmatched_rows(self):
        pay, ded = simple.mayor_pay_by_code(ispa_data())
        self.assertEqual(pay, {"00001": 40000, "00002": 10000, "00003": 0, "00004": 100})  # whole euros; 0 is a real zero
        self.assertEqual(ded["00003"], "s")
        self.assertEqual(ded["00001"], "e")

    def test_province_and_national_values_are_medians_not_weighted_means(self):
        k = simple.K["mayor_pay"]

        def row(code, pop, v):
            r = [code, "x", code[:2], "01", pop] + [None] * len(simple.KEYS)
            r[k] = v
            return r

        rows = [row("01001", 1_000_000, 100), row("01002", 10, 10), row("01003", 10, 20), row("01004", 10, None)]
        self.assertEqual(simple.aggregate(rows, "mayor_pay", {}), 20)  # median of 100, 10, 20 (a weighted mean would be ~100)
        self.assertIsNone(simple.aggregate([row("01004", 10, None)], "mayor_pay", {}))
        self.assertEqual(simple.round_value("mayor_pay", 5738.49), 5738)

    def test_indicator_is_registered_last_and_outside_counties(self):
        self.assertEqual(simple.KEYS[-1], "mayor_pay")
        self.assertIn("mayor_pay", simple.EXTERNAL)
        label = next(i for i in simple.INDICATORS if i[0] == "mayor_pay")
        self.assertEqual((label[1], label[2], label[3], label[4]), ("Sueldo del alcalde", "€", "eur", 2024))

    def test_mayor_pay_is_flagged_as_median_in_indicators(self):
        self.assertIn("mayor_pay", simple.MEDIAN_KEYS)
        import pathlib
        doc = json.loads((pathlib.Path(__file__).resolve().parent.parent / "web/data/simple.json").read_text())
        ind = {i["key"]: i for i in doc["indicators"]}
        self.assertEqual(ind["mayor_pay"].get("aggregate"), "median")
        self.assertNotIn("aggregate", ind["income"])

    def test_each_ispa_file_keeps_its_own_date_in_the_credit(self):
        text = ispa.dates_text(FILE_DATES)
        self.assertIn("13-11-2026 (alcaldes)", text)
        self.assertIn("25-09-2025 (cargos autonómicos, funcionariado autonómico)", text)
        self.assertIn("19-05-2026 (ayuntamientos sin remitir)", text)
        credit = sueldos.build_doc([], [], ispa_data(), [])["meta"]["creditos"][0]
        self.assertIn("25-09-2025", credit)
        self.assertIn("13-11-2026", credit)

    def test_credit_names_the_ministry_and_the_date(self):
        text = simple.ispa_credit(ispa_data())
        self.assertIn("Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública", text)
        self.assertIn("13-11-2026", text)
        self.assertNotIn("patrocin", text)


ROW = {"grupo": "Funcionarios", "cuerpo": "C", "cargo": "A1", "importe_anual": 1000.0, "ano": 2026, "fuente": "hacienda_sepg",
       "url": "https://example.org/a.pdf", "comprobado": "texto literal", "nota": "n1"}


def yaml_of(*rows):
    out = []
    for r in rows:
        first = True
        for k, v in r.items():
            out.append(("- " if first else "  ") + f"{k}: {json.dumps(v, ensure_ascii=False)}")
            first = False
    return "\n".join(out) + "\n"


class TablasFormat(unittest.TestCase):
    def test_parse_rows_comments_and_omitidas(self):
        text = "# comment\n\n" + yaml_of(ROW, {"omitida": "País Vasco", "motivo": "no remitió"})
        rows, omitidas = sueldos.parse_tablas(text)
        self.assertEqual(rows, [ROW])
        self.assertEqual(omitidas, [{"que": "País Vasco", "motivo": "no remitió"}])

    def test_malformed_files_are_errors(self):
        for bad in ("cargo: 1\n", "- grupo: sin comillas\n", yaml_of(ROW) + "  grupo: \"otra vez\"\n",
                    yaml_of({k: v for k, v in ROW.items() if k != "comprobado"}), yaml_of({**ROW, "inventado": 1}), "texto suelto\n"):
            with self.assertRaises(ValueError, msg=bad):
                sueldos.parse_tablas(bad)


class BuilderShape(unittest.TestCase):
    def doc(self):
        rows = [ROW, {**ROW, "cargo": "A2", "importe_anual": 900.0},
                {**ROW, "grupo": "Policía", "cargo": "Mosso", "fuente": "gencat_mossos", "url": "https://example.org/m.json",
                 "componentes": {"base": 1, "destino": 2, "especifico": 3}, "nota": "otra"},
                {**ROW, "grupo": sueldos.TOPE_GROUP, "cargo": "Más de 500.000 habitantes", "importe_anual": 116160.05, "ano": 2023,
                 "poblacion_min": 500001, "fuente": "boe_sueldos", "url": "https://example.org/l.html"}]
        sources = [{"id": "ispa", "title": "T", "publisher": "P", "license": "L", "vintage": "V"}]
        return sueldos.build_doc(rows, [{"que": "x", "motivo": "y"}], ispa_data(), sources)

    def test_top_level_shape_and_group_order(self):
        doc = self.doc()
        self.assertEqual(list(doc), ["meta", "grupos", "notas", "documentos", "alcaldes", "omitidas"])
        self.assertEqual([g["id"] for g in doc["grupos"]],
                         ["gobierno", "policia", "justicia", "funcionarios", "cargos_autonomicos", "salario_sector"])
        self.assertEqual(doc["meta"]["updated"], "2026-11-13")
        self.assertEqual([s["id"] for s in doc["meta"]["sources"]], ["ispa"])
        self.assertIn("Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública", doc["meta"]["creditos"][0])
        self.assertIn("13-11-2026", doc["meta"]["creditos"][0])
        self.assertIn("Origen de los datos: Ministerio de Hacienda.", doc["meta"]["creditos"])
        self.assertEqual(doc["omitidas"], [{"que": "x", "motivo": "y"}])

    def test_rows_link_to_documents_and_notes_by_index(self):
        doc = self.doc()
        funcionarios = next(g for g in doc["grupos"] if g["id"] == "funcionarios")["filas"]
        self.assertEqual([f["importe"] for f in funcionarios], [1000.0, 900.0])
        self.assertEqual(funcionarios[0]["nota"], funcionarios[1]["nota"])  # one copy of a repeated note
        self.assertEqual(doc["notas"][funcionarios[0]["nota"]], "n1")
        self.assertEqual(doc["documentos"][funcionarios[0]["doc"]]["url"], "https://example.org/a.pdf")
        for g in doc["grupos"]:
            for f in g["filas"]:
                self.assertTrue(f["fuente"] and f["comprobado"])

    def test_alcaldes_block_and_cap_table(self):
        alc = self.doc()["alcaldes"]
        self.assertEqual((alc["ano"], alc["n_con_dato"], alc["n_sin_remitir"]), (2024, 5, 1))
        self.assertEqual(alc["maximo"], 40000.0)
        self.assertEqual(alc["mediana"], 10000.0)  # 0, 100.5, 10000, 40000, 40000
        self.assertEqual(alc["por_dedicacion"], {"exclusiva": 2, "parcial": 1, "sin dedicación": 2})
        self.assertEqual(alc["tope_por_tramo"], [{"tramo": "Más de 500.000 habitantes", "tope": 116160.05, "ano": 2023,
                                                  "desde": 500001, "fuente": "boe_sueldos"}])
        self.assertNotIn("Más de 500.000", json.dumps(self.doc()["grupos"]))  # the cap is not a pay row

    def test_an_unknown_group_is_an_error(self):
        with self.assertRaises(ValueError):
            sueldos.build_doc([{**ROW, "grupo": "Otro"}], [], ispa_data(), [])


class CommittedTables(unittest.TestCase):
    """The real data/sueldos/tablas.yaml."""

    @classmethod
    def setUpClass(cls):
        cls.rows, cls.omitidas = sueldos.parse_tablas(sueldos.TABLAS.read_text(encoding="utf-8"))
        cls.pay = [r for r in cls.rows if r["grupo"] != sueldos.TOPE_GROUP]

    def test_every_row_has_a_registered_source_and_a_literal_line(self):
        for r in self.rows:
            self.assertIn(r["fuente"], BY_ID, r["cargo"])
            self.assertTrue(r["comprobado"].strip() and r["url"].startswith("https://"), r["cargo"])
            self.assertGreater(r["importe_anual"], 5_000, r["cargo"])
            self.assertLess(r["importe_anual"], 200_000, r["cargo"])
        self.assertEqual({r["grupo"] for r in self.pay}, {g[0] for g in sueldos.GROUPS})

    def test_components_add_up_to_the_amount(self):
        n = 0
        for r in self.pay:
            if "componentes" in r:
                n += 1
                self.assertAlmostEqual(sum(r["componentes"].values()), r["importe_anual"], places=2, msg=r["cargo"])
        self.assertGreaterEqual(n, 70)

    def test_numbers_of_the_plan(self):
        by = {(r["cuerpo"], r["cargo"]): r["importe_anual"] for r in self.pay}
        self.assertEqual(by[("Sueldo base y 2 pagas extra (AGE)", "Subgrupo A1")], 18358.98)
        self.assertEqual(by[("Complemento de destino (AGE)", "Nivel 30")], 16964.78)
        self.assertEqual(by[("Gobierno de España", "Presidente del Gobierno")], 96921.84)
        # art. 21.Dos: sueldo and destino for 12 months, 2 extra pays with the monthly destino and 820,37 of sueldo, specific annual
        se = next(r for r in self.pay if r["cargo"] == "Secretario de Estado")
        self.assertEqual(se["componentes"], {"base": 17890.06, "destino": 30814.42, "especifico": 41212.94})
        self.assertEqual(se["importe_anual"], 89917.42)
        self.assertEqual(by[("Mossos d'Esquadra", "Mosso/a 1, nivel 14")], 42580.32)
        for (cuerpo, cargo), want in [(("Guardia Civil", "Guardia Civil"), 25525), (("Policía Nacional", "Policía"), 25525),
                                      (("Guardia Civil", "Cabo"), 27255), (("Guardia Civil", "Sargento"), 30016),
                                      (("Policía Nacional", "Subinspector"), 31450), (("Guardia Civil", "Teniente"), 37631),
                                      (("Policía Nacional", "Inspector"), 37631), (("Guardia Civil", "Coronel"), 45222),
                                      (("Policía Nacional", "Comisario Principal"), 46824)]:
            self.assertEqual(round(by[(cuerpo, cargo)]), want, cargo)  # plan row 4, with A2 for Sargento..Alférez and Subinspector

    def test_state_police_rows_say_they_are_a_floor_and_mossos_have_no_second_activity(self):
        for r in self.pay:
            if r["cuerpo"] in ("Guardia Civil", "Policía Nacional"):
                self.assertTrue(r["nota"].startswith("Suelo calculado"), r["cargo"])
            if r["cuerpo"] == "Mossos d'Esquadra":
                self.assertNotIn("segona activitat", r["cargo"])
        self.assertTrue(any(r["cargo"].endswith("(a extingir)") for r in self.pay))

    def test_cap_table_is_the_twelve_bands_of_2023(self):
        topes = [r for r in self.rows if r["grupo"] == sueldos.TOPE_GROUP]
        self.assertEqual(len(topes), 12)
        self.assertEqual({r["ano"] for r in topes}, {2023})
        by = {r["cargo"]: r["importe_anual"] for r in topes}
        self.assertEqual(by["Más de 500.000 habitantes"], 116160.05)
        self.assertEqual(by["De 1.000 a 5.000 habitantes"], 46464.02)
        self.assertEqual(by["Menos de 1.000 habitantes, dedicación parcial al 25 %"], 17424.64)

    def test_omitidas_are_listed_with_a_reason(self):
        self.assertGreaterEqual(len(self.omitidas), 1)
        for o in self.omitidas:
            self.assertTrue(o["que"] and o["motivo"])

    @unittest.skipUnless((RAW / "ispa").exists() and (RAW / "hacienda_sepg").exists() and shutil.which("pdftotext"),
                         "the primary documents are not cached (fetch ispa hacienda_sepg gencat_mossos boe_sueldos ine_salarios)")
    def test_every_literal_line_is_in_the_cached_document(self):
        checked, problems = sueldos.verify_comprobado(self.rows)
        self.assertEqual(problems, [])
        self.assertGreater(checked, 200)


class CheckSueldos(unittest.TestCase):
    def run_check(self, doc, simple_doc=None):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        (d / "sueldos.json").write_text(json.dumps(doc), encoding="utf-8")
        if simple_doc is not None:
            (d / "simple.json").write_text(json.dumps(simple_doc), encoding="utf-8")
        rep = check.Report(quiet=True)
        check.check_sueldos(rep, d, {"ispa", "hacienda_sepg", "boe_sueldos", "gencat_mossos", "ine_salarios"})
        return rep

    def good(self):
        rows = [{**ROW, "importe_anual": 9000.0}] + [{**ROW, "importe_anual": 9000.0, "cargo": f"x{i}"} for i in range(3)]
        topes = [{**ROW, "grupo": sueldos.TOPE_GROUP, "cargo": f"b{i}", "importe_anual": 100000.0 - i * 1000, "ano": 2023,
                  "poblacion_min": 1000 + i, "fuente": "boe_sueldos"} for i in range(12)]
        return sueldos.build_doc(rows + topes, [], {**ispa_data(), "alcaldes": [dict(ispa_data()["alcaldes"][0], total=5.0)] * 6800},
                                 [{"id": "ispa", "title": "T", "publisher": "P", "license": "L"}])

    def test_a_good_document_passes(self):
        rep = self.run_check(self.good())
        self.assertEqual(rep.count("FAIL"), 0, rep.lines)

    def test_missing_literal_line_and_out_of_range_amounts_fail(self):
        doc = self.good()
        doc["grupos"][3]["filas"][0]["comprobado"] = ""
        doc["grupos"][3]["filas"][1]["importe"] = 400
        doc["grupos"][3]["filas"][2]["fuente"] = "inventada"
        text = " ".join(m for lv, m in self.run_check(doc).lines if lv == "FAIL")
        self.assertIn("fuente and comprobado", text)
        self.assertIn("between 5,000 and 200,000", text)
        self.assertIn("is a source of sources.json", text)

    def test_mayor_pay_coverage_and_maximum(self):
        cols = ["code", "name", "province", "ccaa", "population", "mayor_pay"]
        rows = [["28079", "Madrid", "28", "13", 1, 110688]] + [[f"{i:05d}", "x", "01", "16", 1, 5000] for i in range(1, 6900)]
        rep = self.run_check(self.good(), {"munis": {"cols": cols, "rows": rows}})
        self.assertEqual(rep.count("FAIL"), 0, rep.lines)
        thin = [["28079", "Madrid", "28", "13", 1, 110688]] + [[f"{i:05d}", "x", "01", "16", 1, None] for i in range(1, 6900)]
        text = " ".join(m for lv, m in self.run_check(self.good(), {"munis": {"cols": cols, "rows": thin}}).lines if lv == "FAIL")
        self.assertIn("at least 6,700", text)


if __name__ == "__main__":
    unittest.main()

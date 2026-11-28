import json
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from pipeline import check
from pipeline.build import pmp
from pipeline.sources import hacienda_pmp as hp

# Synthetic fixtures: invented town halls (codes 429xx / 449xx) and figures in the real layout of the Hacienda workbook (Tabla 4.1 and Tabla 5.2).
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
COLS = "ABCDEFGHIJ"


def write_xlsx(path, sheets: dict[str, list[dict]]) -> Path:
    """Minimal .xlsx: one worksheet per name, rows as {column letter: text}; every cell is a shared string."""
    strings: list[str] = []

    def sid(text):
        if text not in strings:
            strings.append(text)
        return strings.index(text)

    sheet_xml = []
    for rows in sheets.values():
        body = []
        for n, row in enumerate(rows, start=1):
            cells = "".join(f'<c r="{c}{n}" t="s"><v>{sid(v)}</v></c>' for c, v in sorted(row.items()))
            body.append(f'<row r="{n}">{cells}</row>')
        sheet_xml.append(f'<worksheet xmlns="{NS}"><sheetData>{"".join(body)}</sheetData></worksheet>')
    rel_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    wb = "".join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(sheets, start=1))
    rels = "".join(f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{NS}" xmlns:r="{rel_ns}"><sheets>{wb}</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", f"<Relationships>{rels}</Relationships>")
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{NS}">{"".join(f"<si><t>{escape(s)}</t></si>" for s in strings)}</sst>')
        for i, x in enumerate(sheet_xml, start=1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", x)
    return Path(path)


def ccaa_sheet(values: dict[str, str]):
    rows = [{}, {"A": "Código", "B": "COMUNIDAD AUTÓNOMA", "G": "PERIODO MEDIO DE PAGO"},
            {"A": "00-00-000-A-R-000", "B": "ADMINISTRACIÓN REGIONAL", "G": "25"}]
    for code, v in values.items():
        row = {"A": f"{code}-00-000-B-B-000", "B": hp.CCAA_NAMES[code].upper()}
        if v is not None:
            row["G"] = v
        rows.append(row)
    return rows


LOCAL_HEADER = {"B": "Comunidad Autónoma", "C": "Provincia", "D": "Tipo de Entidad Principal", "E": "ENTIDAD PRINCIPAL",
                "F": "Tipo de Entidad Dependiente", "G": "ENTIDAD DEPENDIENTE", "H": "RATIO", "I": "RATIO PEND", "J": "PERIODO MEDIO DE PAGO"}


def local_sheet(entries, swap=False):
    """entries: (province, type, name, days or None, [dependent days]). `swap` writes name before type like some real files."""
    rows = [{}, {}, {}, {}, LOCAL_HEADER]
    for prov, kind, name, days, deps in entries:
        d, e = (name, kind) if swap else (kind, name)
        base = {"B": "Comunidad Ejemplo", "C": prov, "D": d, "E": e}
        rows.append({**base, "F": "", "G": "", **({"J": days} if days is not None else {})})
        for i, dd in enumerate(deps):
            rows.append({**base, "F": "Consorcio", "G": f"Consorcio {i}", "J": dd})
    return rows


TOWNS = [("Soria", "Ayuntamiento", "Villa Ejemplo", "12,5", ["99"]),
         ("Soria", "Ayuntamiento", "Puerto (El)", "35.5", []),
         ("Soria", "Diputación/Consejo/Cabildo", "Diputación Prov. de Uno", "20", ["5"]),
         ("Teruel", "Ayuntamiento", "Villa Ejemplo", "Sin Datos", [])]
MUNIS = [{"code": "42901", "name": "Villa Ejemplo", "province": "42"}, {"code": "42902", "name": "Puerto, El", "province": "42"},
         {"code": "44901", "name": "Villa Ejemplo", "province": "44"}]


class Cells(unittest.TestCase):
    def test_parse_days(self):
        self.assertEqual(hp.parse_days("12.345"), 12.35)
        self.assertEqual(hp.parse_days("19,32"), 19.32)
        self.assertEqual(hp.parse_days("7,0000000000000007E-2"), 0.07)
        self.assertEqual(hp.parse_days("0"), 0.0)
        for blank in ("", None, " ", "Sin Datos", "Sin datos"):
            self.assertIsNone(hp.parse_days(blank))
        with self.assertRaises(ValueError):
            hp.parse_days("abc")

    def test_local_name_puts_the_article_first(self):
        self.assertEqual(hp.local_name("Ejido (El)"), "El Ejido")
        self.assertEqual(hp.local_name("Hospitalet de Llobregat (L')"), "L'Hospitalet de Llobregat")
        self.assertEqual(hp.local_name("Madrid"), "Madrid")

    def test_province_short_forms(self):
        self.assertEqual(hp.province_of("I. balears"), "07")
        self.assertEqual(hp.province_of("S.c.tenerife"), "38")
        self.assertEqual(hp.province_of("Palmas, las"), "35")
        self.assertEqual(hp.province_of("Coruña, a"), "15")


class Workbook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def book(self, name, ccaa, local, swap=False):
        return write_xlsx(Path(self.tmp.name) / name, {"Tabla 4.1": ccaa_sheet(ccaa), "Tabla 5.2": local_sheet(local, swap)})

    def test_parse_workbook(self):
        f = hp.parse_workbook(self.book("a.xlsx", {"01": "22,08", "13": None}, TOWNS))
        self.assertEqual(f["ccaa"], {"Andalucía": 22.08, "Región de Murcia": None})  # the total row 00 is not a community
        got = [(x["type"], x["name"], x["days"]) for x in f["local"]]
        self.assertEqual(got, [("Ayuntamiento", "Villa Ejemplo", 12.5), ("Ayuntamiento", "Puerto (El)", 35.5),
                               ("Diputación/Consejo/Cabildo", "Diputación Prov. de Uno", 20.0), ("Ayuntamiento", "Villa Ejemplo", None)])

    def test_dependent_rows_are_not_entities_and_swapped_columns_work(self):
        a = hp.parse_workbook(self.book("a.xlsx", {"01": "1"}, TOWNS))
        b = hp.parse_workbook(self.book("b.xlsx", {"01": "1"}, TOWNS, swap=True))
        self.assertEqual(a["local"], b["local"])
        self.assertEqual(len(a["local"]), 4)  # the consortia (99, 5) are dependents of a principal entity


class Assemble(unittest.TestCase):
    def files(self):
        def f(towns, ccaa):
            return {"ccaa": {"Andalucía": ccaa}, "local": towns}

        def t(prov, name, days, kind="Ayuntamiento"):
            return {"type": kind, "name": name, "province": prov, "days": days}
        monthly = [t("Soria", "Villa Ejemplo", 10.0), t("Soria", "Puerto (El)", 40.0), t("Teruel", "Villa Ejemplo", 5.0),
                   t("Soria", "Diputación Prov. de Uno", 20.0, "Diputación/Consejo/Cabildo")]
        # the quarterly file has an extra town hall that is not a monthly one, and writes the province in capitals
        quarterly = [t("SORIA", "Villa Ejemplo", 11.0), t("Soria", "Puerto (El)", None), t("Teruel", "Villa Ejemplo", 6.0),
                     t("Soria", "Aldea Extra", 80.0), t("Soria", "Diputación Prov. de Uno", 21.0, "Diputación/Consejo/Cabildo")]
        quarterly += [t("Soria", f"Pueblo {i}", 1.0) for i in range(600)]
        empty = [t("Soria", "Villa Ejemplo", None), t("Soria", "Puerto (El)", None)]
        return {"2026-07": f(monthly, 20.0), "2026-08": f(monthly, 21.0), "2026-09": f(quarterly, 22.0), "2026-10": f(empty, None)}

    def test_assemble(self):
        p = hp.assemble(self.files(), MUNIS)
        self.assertEqual(p["months"], ["2026-07", "2026-08", "2026-09"])  # 2026-10 has no figure at all: left out
        self.assertEqual(p["published_through"], "2026-10")
        by = {a["code"]: a for a in p["ayuntamientos"]}
        self.assertEqual(sorted(by), ["42901", "42902", "44901"])  # "Aldea Extra" and the 600 quarterly ones are not monthly
        self.assertEqual(by["42901"]["s"], [10.0, 10.0, 11.0])
        self.assertEqual(by["42902"]["name"], "Puerto, El")  # the INE name, not the Hacienda spelling
        self.assertEqual(by["42902"]["s"], [40.0, 40.0, None])  # no figure is None, never 0
        self.assertEqual(by["44901"]["s"], [5.0, 5.0, 6.0])
        self.assertEqual(p["unmatched"], [])
        self.assertEqual(p["provinciales"][0]["s"], [20.0, 20.0, 21.0])
        self.assertEqual(p["ccaa"], [{"name": "Andalucía", "s": [20.0, 21.0, 22.0]}])

    def test_renamed_provincial_body_is_one_series_and_all_null_is_dropped(self):
        def f(rows):
            return {"ccaa": {"Andalucía": 1.0}, "local": rows}

        def t(name, days, prov="Palmas, las"):
            return {"type": "Diputación/Consejo/Cabildo", "name": name, "province": prov, "days": days}
        old, new = "Cabildo Insular de Lanzarote", "Cabildo Insular de Lanzarote y La Graciosa"
        files = {
            "2026-06": f([t(old, 29.0), t("Cabildo Insular de Fuerteventura", 10.0), t("Consejo Insular de Formentera", None, "Illes Balears")]),
            "2026-07": f([t(new, 38.0), t("Cabildo Insular de Fuerteventura", 11.0), t("Consejo Insular de Formentera", None, "Illes Balears")]),
        }
        out = hp.assemble(files, [])
        by = {x["name"]: x["s"] for x in out["provinciales"]}
        self.assertEqual(by, {new: [29.0, 38.0], "Cabildo Insular de Fuerteventura": [10.0, 11.0]})
        self.assertEqual(out["provinciales_without_figures"], ["Consejo Insular de Formentera"])

    def test_alias_needs_the_exact_name_and_province(self):
        x = {"type": "Diputación/Consejo/Cabildo", "name": "Cabildo Insular de Lanzarote", "province": "Palmas, las", "days": 1.0}
        self.assertEqual(hp.canonical_provincial(x)["name"], "Cabildo Insular de Lanzarote y La Graciosa")
        self.assertEqual(hp.canonical_provincial({**x, "province": "Santa Cruz de Tenerife"}), {**x, "province": "Santa Cruz de Tenerife"})
        self.assertEqual(hp.canonical_provincial({**x, "name": "Cabildo Insular de Lanzarote2"})["name"], "Cabildo Insular de Lanzarote2")

    def test_unmatched_is_reported_not_guessed(self):
        files = {"2026-07": {"ccaa": {}, "local": [{"type": "Ayuntamiento", "name": "Nombre Raro", "province": "Soria", "days": 3.0}]}}
        p = hp.assemble(files, MUNIS)
        self.assertEqual(p["ayuntamientos"], [])
        self.assertEqual(p["unmatched"], [{"name": "Nombre Raro", "province": "Soria"}])

    def test_no_figures_is_an_error(self):
        with self.assertRaises(ValueError):
            hp.assemble({"2026-10": {"ccaa": {"Andalucía": None}, "local": []}}, MUNIS)

    def test_months_to_fetch(self):
        self.assertEqual(hp.months_to_fetch(False, [], date(2024, 10, 5)), ["2024-08", "2024-09", "2024-10"])
        self.assertEqual(hp.months_to_fetch(False, [], date(2025, 2, 1))[-2:], ["2025-01", "2025-02"])
        self.assertEqual(hp.months_to_fetch(True, ["2025-01", "2024-08"]), ["2024-08", "2025-01"])
        with self.assertRaises(FileNotFoundError):
            hp.months_to_fetch(True, [])


class Refresh(unittest.TestCase):
    def test_recent_months_are_downloaded_again(self):
        calls = []
        src = hp.HaciendaPmp.__new__(hp.HaciendaPmp)
        src.download = lambda url, name, force=False, **kw: calls.append((name, force))
        src.__class__ = type("T", (hp.HaciendaPmp,), {"offline": False, "_cached_months": lambda self: []})
        orig = hp.months_to_fetch
        hp.months_to_fetch = lambda offline, cached, today=None: ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09"]
        try:
            src.fetch()
        finally:
            hp.months_to_fetch = orig
        self.assertEqual([n for n, f in calls if f], ["pmp_2026-06.xlsx", "pmp_2026-07.xlsx", "pmp_2026-08.xlsx", "pmp_2026-09.xlsx"])
        self.assertFalse(dict(calls)["pmp_2026-05.xlsx"])


class Builder(unittest.TestCase):
    PAYLOAD = {
        "months": ["2026-08", "2026-09"], "published_through": "2026-10", "unmatched": [],
        "ayuntamientos": [{"code": "28079", "name": "Madrid", "s": [10.0, 11.0]}, {"code": "41091", "name": "Sevilla", "s": [30.0, None]}],
        "provinciales": [{"name": "Diputación Prov. de Almería", "province": "Almería", "s": [18.0, 19.0]}],
        "ccaa": [{"name": "Andalucía", "s": [22.0, 22.5]}],
    }

    def doc(self):
        return pmp.build_doc(self.PAYLOAD)

    def test_doc_shape(self):
        d = self.doc()
        self.assertEqual(d["months"], ["2026-08", "2026-09"])
        self.assertEqual(d["ayuntamientos"]["41091"], {"n": "Sevilla", "s": [30.0, None]})
        self.assertEqual(d["provinciales"], {"Diputación Prov. de Almería": [18.0, 19.0]})
        self.assertEqual(d["ccaa"], {"Andalucía": [22.0, 22.5]})
        m = d["meta"]
        self.assertEqual((m["latest_month"], m["legal_limit_days"], m["published_through"]), ("2026-09", 30, "2026-10"))
        self.assertEqual(m["provinciales_without_figures"], [])
        self.assertEqual(m["source"].count("Hacienda:"), 0)
        self.assertIn("Origen de los datos: Ministerio de Hacienda", m["attribution"])
        self.assertIn("septiembre de 2026", m["attribution"])
        self.assertEqual(check.privacy_violations(d), [])

    def run_check(self, doc, today=date(2026, 11, 28), counties=None):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "pmp.json").write_text(json.dumps(doc), encoding="utf-8")
            if counties is not None:
                (Path(t) / "counties.json").write_text(json.dumps({"rows": [[c] for c in counties]}), encoding="utf-8")
            return pmp.check(t, today)

    def levels(self, lines):
        return {lvl for lvl, _ in lines}

    def test_check_small_fixture_fails_on_coverage_only(self):
        lines = self.run_check(self.doc(), counties=["28079", "41091"])
        self.assertEqual([m for lvl, m in lines if lvl == "FAIL"], [f"pmp.json: 2 town halls matched to an INE code (at least {pmp.MIN_TOWN_HALLS})"])

    def full(self, **change):
        d = self.doc()
        d["ayuntamientos"] = {f"{28000 + i:05d}": {"n": f"Villa {i}", "s": [10.0, 12.0]} for i in range(pmp.MIN_TOWN_HALLS)}
        d.update(change)
        return d

    def test_check_good_file(self):
        d = self.full()
        lines = self.run_check(d, counties=list(d["ayuntamientos"]))
        self.assertNotIn("FAIL", self.levels(lines))
        self.assertNotIn("WARN", self.levels(lines))

    def test_check_stale_unknown_code_range_and_length(self):
        d = self.full()
        self.assertIn("WARN", self.levels(self.run_check(d, today=date(2027, 3, 1), counties=list(d["ayuntamientos"]))))
        self.assertIn("FAIL", self.levels(self.run_check(d, counties=["28000"])))  # codes not in counties.json
        d["ayuntamientos"]["28000"]["s"] = [1.0, 2000.0]
        self.assertIn("FAIL", self.levels(self.run_check(d)))  # outside the sane range
        d["ayuntamientos"]["28000"]["s"] = [1.0]
        self.assertIn("FAIL", self.levels(self.run_check(d)))  # not one value per month

    def test_check_real_high_values_are_a_note(self):
        d = self.full()
        d["ayuntamientos"]["28000"]["s"] = [690.62, 12.0]
        lines = self.run_check(d)
        self.assertNotIn("FAIL", self.levels(lines))
        self.assertIn("NOTE", self.levels(lines))


if __name__ == "__main__":
    unittest.main()

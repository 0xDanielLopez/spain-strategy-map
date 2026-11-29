"""historia_elecciones_republica: parsing of the Atlas file, the crosswalk, merging of counts, states, accounting and checks, on invented data."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import historia_elecciones_republica as H
from pipeline.sources import atlas_republica as A

HEAD = A.REQUIRED + ["ccaa"]


def csv_text(rows):
    lines = [";".join(f'"{h}"' for h in HEAD)]
    for r in rows:
        lines.append(";".join(str(r.get(h, "NA")) for h in HEAD))
    return "﻿" + "\n".join(lines) + "\n"


def arow(code, year=1933, total="100", votes=None, comp="100,00", elect="NA", votant="NA", rnd="1", prov="99", origin="candidate_data", pct="NA"):
    r = {"cod_mun": code, "cod_prov": prov, "prov": "Invented", "elect_round": rnd, "year": year, "elect": elect, "votant": votant, "total_votes": total,
         "completeness_pct": comp, "total_sections": "1", "missing_sections": "0", "raw_data_origin": origin}
    for b in A.BLOCS:
        r[f"sum_votes_{b}"] = "NA"
    for b, v in (votes or {}).items():
        r[f"sum_votes_{b}"] = v
    if pct != "NA":
        r[f"pct_combined_{A.BLOCS[0]}"] = pct
    return r


def parse(rows):
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "x.csv"
        p.write_text(csv_text(rows), encoding="utf-8")
        return A.parse(p)


class Parse(unittest.TestCase):
    def test_numbers_na_rounds_and_provinces(self):
        out = parse([arow("99001", votes={"socialist_platforms": 30, "right_wing_platforms": 70}, comp="87,5", elect="200", votant="150"),
                     arow("99002", rnd="2"), arow("99003", year=1936, total="NA")])
        r = out["rows"]["1933"]
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["total"], r[0]["comp"], r[0]["elect"], r[0]["votant"]), (100, 87.5, 200, 150))
        self.assertEqual(r[0]["votes"], {"socialist_platforms": 30, "right_wing_platforms": 70})  # NA blocs are not in the dict
        self.assertEqual(out["dropped"], {"1933": 1, "1936": 0})
        self.assertIsNone(out["rows"]["1936"][0]["total"])
        self.assertEqual(out["provinces"], {"99": "Invented"})

    def test_bad_input_raises(self):
        for rows in ([arow("99001"), arow("99001")], [arow("99001", total="-5")], [arow("99001", total="10,5")], [arow("99001", year=1931)],
                     [arow("99001", rnd="3")], [arow("99001", comp="101,00")], [arow("99001", prov="9")]):
            with self.assertRaises(ValueError):
                parse(rows)
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "bad.csv"
            p.write_text('"a";"b"\n1;2\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                A.parse(p)


def r(cod, total, votes, comp=100.0, elect=None, votant=None, pct=False, prov="99", circ="C", seats=1):
    return {"cod": cod, "prov": prov, "elect": elect, "votant": votant, "total": total, "votes": votes, "comp": comp, "pct": pct, "origin": "x",
            "circ": circ, "seats": seats}


KNOWN = {"99001", "99002", "99003", "99004", "99005", "99006"}
TO = {"99901": {"to": "99001"}, "99902": {"to": "99001"}, "99903": {"to": None}}
P30 = {"99001": {"99001", "99901", "99902"}, "99002": {"99002"}, "99003": {"99003"}, "99004": {"99004"}}
PARENTS = {"99005": {"1930": "99002"}, "99006": {"1930": "99006"}}


class Election(unittest.TestCase):
    def run_election(self, rows):
        return H.one_election(rows, KNOWN, TO, P30, PARENTS)

    def test_merge_adds_counts_and_recomputes_shares(self):
        # 99001 is its own code plus two historical codes: 60/100 + 10/50 would average to 40 %, the right share is 70/150 = 46.7 %.
        res = self.run_election([r("99001", 100, {"socialist_platforms": 60, "right_wing_platforms": 40}, elect=200, votant=90),
                                 r("99901", 50, {"socialist_platforms": 10, "right_wing_platforms": 40}, elect=80, votant=45),
                                 r("99902", 50, {"socialist_platforms": 0, "right_wing_platforms": 50}, elect=90, votant=50)])
        row = res["rows"]["99001"]
        cats = res["cats"]
        self.assertEqual(cats, ["right_wing_platforms", "socialist_platforms"])
        self.assertEqual(row[:8], [1, 3, 3, 200, 370, 185, 0, 0])
        self.assertEqual(row[8:], [permille(130, 200), permille(70, 200)])
        self.assertEqual(row[8:], [650, 350])

    def test_merge_across_constituencies_is_listed(self):
        res = self.run_election([r("99001", 100, {"other": 100}, circ="Capital", seats=15), r("99901", 50, {"other": 50}, circ="Province", seats=12),
                                 r("99902", 50, {"other": 50}, circ="Province", seats=12), r("99002", 10, {"other": 10})])
        self.assertEqual(res["mixed"], ["99001"])  # 99002 has one component

    def test_states(self):
        res = self.run_election([
            r("99001", 100, {"socialist_platforms": 100}),  # 99001 has 2 historical components with no row: incompleto
            r("99002", 100, {"socialist_platforms": 100}, comp=None),  # aggregate table: unknown completeness, not downgraded
            r("99003", 100, {"socialist_platforms": 100}, comp=99.0),  # a precinct without data
            r("99004", 100, {"socialist_platforms": 95}),  # 5 % in no bloc
        ])
        st = {c: v[0] for c, v in res["rows"].items()}
        self.assertEqual(st, {"99001": 2, "99002": 1, "99003": 2, "99004": 2, "99005": 0, "99006": 0})
        self.assertEqual(res["rows"]["99004"][7], 50)  # sin_asignar, per mille
        self.assertEqual(res["rows"]["99004"][6], 0)  # leader (950) is above the unassigned (50)
        self.assertEqual(res["agregado"], {"99002"})

    def test_leader_rules(self):
        res = self.run_election([r("99002", 100, {"socialist_platforms": 40, "right_wing_platforms": 40, "blank_and_null": 20}),
                                 r("99003", 100, {"socialist_platforms": 30, "right_wing_platforms": 20, "blank_and_null": 50}),
                                 r("99004", 100, {"socialist_platforms": 20, "right_wing_platforms": 20})])
        cats = res["cats"]
        self.assertIsNone(res["rows"]["99002"][6])  # tie
        self.assertEqual(cats[res["rows"]["99003"][6]], "socialist_platforms")  # blank and null never leads
        self.assertIsNone(res["rows"]["99004"][6])  # unassigned 60 % at least the leader (20 %)

    def test_no_count_percent_only_and_unmatched(self):
        res = self.run_election([r("99001", None, {}, pct=True), r("99002", 0, {}), r("99003", None, {"other": 0}), r("99999", 10, {"other": 10}),
                                 r("99004", 10, {"other": 10})])
        f = res["filas"]
        self.assertEqual((f["atlas"], f["emparejadas"], f["sin_emparejar"], f["con_recuento"], f["sin_recuento"], f["solo_porcentaje"], f["sin_ningun_dato"]),
                         (5, 4, 1, 1, 3, 1, 2))
        self.assertEqual([x["cod"] for x in res["unmatched"]], ["99999"])
        self.assertEqual([c for c, v in res["rows"].items() if v[0]], ["99004"])

    def test_parte_de_only_for_a_new_municipality_with_a_parent_that_has_data(self):
        res = self.run_election([r("99002", 10, {"other": 10})])
        self.assertEqual(res["parte_de"], {"99005": "99002"})  # 99006 points to itself with no data: never

    def test_unassigned_above_total_raises(self):
        with self.assertRaises(ValueError):
            self.run_election([r("99002", 10, {"other": 11})])

    def test_code_conflicts_are_unmatched_with_a_reason(self):
        res = self.run_election([r("44138", 10, {"other": 10}), r("99002", 10, {"other": 10})])
        self.assertEqual([x["cod"] for x in res["unmatched"]], ["44138"])
        self.assertIn("44138", H.CODE_CONFLICTS)
        self.assertNotIn("37093", H.CODE_CONFLICTS)  # a merger into 37185, kept

    def test_target(self):
        self.assertEqual(H.target_of("99002", KNOWN, TO), "99002")
        self.assertEqual(H.target_of("99901", KNOWN, TO), "99001")
        self.assertIsNone(H.target_of("99903", KNOWN, TO))
        self.assertIsNone(H.target_of("055012", KNOWN, TO))
        with self.assertRaises(ValueError):
            H.target_of("99904", KNOWN, {"99904": {"to": "11111"}})


def permille(part, total):
    return H.permille(part, total)


class Doc(unittest.TestCase):
    def atlas(self):
        rows = {"1933": [r("99001", 100, {"socialist_platforms": 50, "right_wing_platforms": 50}), r("055012", 5, {"other": 5})],
                "1936": [r("99002", 10, {"left_coalition": 6, "right_coalition": 4})]}
        return {"provinces": {"99": "Invented"}, "rows": rows, "dropped": {"1933": 0, "1936": 0}}

    def doc(self):
        mh = {"to": TO, "pop": {"1930": {c: 1 for c in P30["99001"] | {"99002", "99003", "99004"}}}, "parents": PARENTS}
        return H.build_doc(self.atlas(), mh, sorted(KNOWN))

    def test_doc_accounting_and_meta(self):
        d = self.doc()
        m = d["meta"]
        self.assertEqual(m["filas"]["1933"]["atlas"], 2)
        self.assertEqual(m["unmatched"]["1933"], {"n": 1, "codigos": [{"cod": "055012", "provincia": "Invented",
                                                                          "motivo": "sin código actual en el cruce de mapSpainHist"}]})
        self.assertEqual(m["cobertura"]["1936"]["_total"]["completo"], 1)
        self.assertEqual(set(d["elecciones"]), {"1933", "1936"})
        self.assertEqual(len(d["elecciones"]["1933"]["municipios"]), len(KNOWN))
        self.assertEqual(m["licencia"], "CC BY-NC-SA 4.0")
        self.assertIn("Rodon", m["cita"])
        self.assertEqual(m["varias_circunscripciones"]["1933"], {"n": 0, "codigos": []})
        self.assertEqual([c for c in d["elecciones"]["1936"]["categorias"]], ["left_coalition", "right_coalition"])

    def test_check_and_leak_guard(self):
        d = self.doc()
        with tempfile.TemporaryDirectory() as t:
            web = Path(t) / "web" / "data"
            web.mkdir(parents=True)
            (web / H.OUT_NAME).write_text(json.dumps(d), encoding="utf-8")
            (web.parent.parent / "README.md").write_text("# x\n\n## Licencia\n\n- historia_elecciones_republica.json: CC BY-NC-SA 4.0\n\n## Otro\n", encoding="utf-8")
            (web / "sources.json").write_text(json.dumps([{"id": H.SOURCE_ID, "license": "CC BY-NC-SA 4.0 ..."}]), encoding="utf-8")
            (web / "other.json").write_text('{"a": 1}', encoding="utf-8")
            res = H.check(web)
            fails = [m for lv, m in res if lv == "FAIL"]
            # 8,000 municipalities is a real-file limit; the invented file has 6, and nothing else may fail
            self.assertEqual([m for m in fails if "municipalities (at least" not in m and "known INE codes" not in m], [])
            (web / "other.json").write_text('{"x": "left_coalition"}', encoding="utf-8")
            self.assertTrue(any("outside the file" in m for lv, m in H.check(web) if lv == "FAIL"))
            (web / "other.json").write_text('{"x": 1}', encoding="utf-8")
            (web.parent.parent / "README.md").write_text("# x\n\n## Licencia\n\n- MIT\n", encoding="utf-8")
            self.assertTrue(any("README 'Licencia'" in m for lv, m in H.check(web) if lv == "FAIL"))


if __name__ == "__main__":
    unittest.main()

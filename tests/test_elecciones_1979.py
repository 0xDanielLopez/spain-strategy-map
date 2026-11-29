"""Municipal election of 1979: the source (only the rows of 3-4-1979, the placeholder guard for the person rule), the crosswalk to
today's codes, merging, ties, the party rules, and the checks of the builder. Synthetic fixtures only: invented towns and invented
candidate names, never real rows."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pipeline.build import elecciones_1979 as e79
from pipeline.sources import interior_municipales as im
from pipeline.sources import interior_municipales_1979 as src


def serial(d: date) -> str:
    return str((d - date(1899, 12, 30)).days)


D79, D83 = serial(date(1979, 4, 3)), serial(date(1983, 5, 8))


def closed(d, prov, muni, name, desc, value, seats=""):
    return [d, "4", "Municipales", desc, muni, name, prov, "Provincia Ejemplo", str(value), str(seats)]


def opened(d, prov, muni, name, person, candidatura, siglas, electo, votes):
    return [d, "4", "Municipales", muni, name, prov, "Provincia Ejemplo", person, candidatura, siglas, electo, str(votes)]


def town(prov, muni, name, electores, votantes, lists, blancos=0, nulos=0, d=D79):
    valid = sum(v for _, v, _ in lists) + blancos
    rows = [closed(d, prov, muni, name, "Electores", electores), closed(d, prov, muni, name, "Votantes", votantes),
            closed(d, prov, muni, name, "Votos Válidos", valid), closed(d, prov, muni, name, "Votos a candidaturas", valid - blancos),
            closed(d, prov, muni, name, "Votos en blanco", blancos), closed(d, prov, muni, name, "Votos nulos", nulos)]
    rows += [closed(d, prov, muni, name, f"Votos ({n})", v, s) for n, v, s in lists]
    return rows


UCD = "UNIÓN DE CENTRO DEMOCRÁTICO - UCD"
PSOE = "PARTIDO SOCIALISTA OBRERO ESPAÑOL - PSOE"
PCE = "PARTIDO COMUNISTA DE ESPAÑA - PCE"


class Source(unittest.TestCase):
    def rows(self):
        big = (town("7", "19", "ESCORCA", 200, 150, [(UCD, 90, 5), ("CANDIDATURA INDEPENDIENTE DE ESCORCA - Indp", 50, 2)])
               + town("1", "5", "VILLA UNO", 1000, 700, [(UCD, 300, 4), (PSOE, 250, 3)])
               + town("1", "5", "VILLA UNO", 999, 1, [], d=D83))  # another election: dropped
        small = [opened(D79, "7", "19", "ESCORCA", "ANA INVENTADA UNO", UCD.split(" - ")[0], "UCD", "SI", 50),
                 # the placeholder: the "name" of the candidate is the party and the party has 2 candidates
                 opened(D79, "7", "19", "ESCORCA", "UNIÓN DE CENTRO DEMOCRÁTICO", "UNIÓN DE CENTRO DEMOCRÁTICO", "UCD", "SI", 40),
                 opened(D79, "7", "19", "ESCORCA", "LUIS FICTICIO PRUEBA", "CANDIDATURA INDEPENDIENTE DE ESCORCA", "Indp", "SI", 30),
                 opened(D83, "9", "9", "OTRO", "PEDRO INVENTADO", "PEDRO INVENTADO", "PI", "SI", 5)]
        return big, small

    def test_only_the_rows_of_1979_are_kept(self):
        big, small = self.rows()
        out = src.process_rows(big, small)
        self.assertEqual(set(out["munis"]), {"07019", "01005"})
        self.assertEqual(out["election"], {"id": "1979", "date": "1979-04-03"})
        self.assertEqual(out["coverage"]["closed_towns"], 2)
        self.assertEqual(out["coverage"]["open_towns"], 1)

    def test_a_party_with_a_placeholder_candidate_is_not_taken_for_a_person(self):
        big, small = self.rows()
        out = src.process_rows(big, small)
        names = [x[0] for x in out["munis"]["07019"]["lists"]]
        self.assertIn("UNIÓN DE CENTRO DEMOCRÁTICO", names)
        self.assertEqual(out["person_rule"]["placeholder_names_guarded"], 1)
        self.assertEqual(out["person_rule"]["lists_the_rule_would_have_replaced_without_the_guard"], 1)
        # without the guard the party list becomes "independents" (the rule of the other years)
        names_raw = {"1979": {"07019": {im._norm_name("UNIÓN DE CENTRO DEMOCRÁTICO"), im._norm_name("ANA INVENTADA UNO")}}}
        self.assertEqual({x[0] for x in im.sanitize_lists([["UNIÓN DE CENTRO DEMOCRÁTICO", "UCD", 90, 5]], names_raw["1979"]["07019"])},
                         {im.INDEPENDENT_NAME})

    def test_a_real_person_standing_as_a_list_is_still_replaced(self):
        big = town("7", "19", "ESCORCA", 200, 150, [(UCD, 90, 5), ("LUIS FICTICIO PRUEBA - LFP", 30, 1)])
        small = [opened(D79, "7", "19", "ESCORCA", "LUIS FICTICIO PRUEBA", "LUIS FICTICIO PRUEBA", "LFP", "SI", 30),
                 opened(D79, "7", "19", "ESCORCA", "ANA INVENTADA", UCD.split(" - ")[0], "UCD", "SI", 90),
                 opened(D79, "7", "19", "ESCORCA", "PABLO INVENTADO", UCD.split(" - ")[0], "UCD", "NO", 80)]
        out = src.process_rows(big, small)
        lists = out["munis"]["07019"]["lists"]
        self.assertIn([im.INDEPENDENT_NAME, im.INDEPENDENT_ACRONYM, 30, 1], lists)
        self.assertFalse(any("FICTICIO" in str(x) for x in lists))

    def test_no_name_of_a_candidate_is_in_the_interim(self):
        big, small = self.rows()
        text = json.dumps(src.process_rows(big, small), ensure_ascii=False)
        for person in ("INVENTADA", "FICTICIO", "PRUEBA"):
            self.assertNotIn(person, text)


def entry(lists, electores=100, votantes=80, validos=None, blancos=0, name="X", province="Provincia"):
    return {"name": name, "province": province, "electores": electores, "votantes": votantes,
            "validos": sum(v for _, _, v, _ in lists) + blancos if validos is None else validos, "blancos": blancos, "nulos": 0,
            "lists": [list(x) for x in lists]}


class Crosswalk(unittest.TestCase):
    current = {"28126": "Robregordo", "37185": "Castellanos de Villiquera", "01001": "Alegría-Dulantzi", "02003": "Albacete"}

    def test_same_code_then_crosswalk_then_unique_name(self):
        rows = {"01001": entry([], name="ALEGRIA-DULANTZI"), "37084": entry([], name="CARBAJOSA"), "28913": entry([], name="ROBREGORDO"),
                "02999": entry([], name="NOMBRE INVENTADO"), "37999": entry([], name="DIVIDIDO")}
        to = {"37084": {"to": "37185", "share": 0.97}, "37999": {"to": "37185", "share": 0.6}}
        cw, unmatched = e79.crosswalk(rows, self.current, to)
        self.assertEqual(cw["01001"], ("01001", "same"))
        self.assertEqual(cw["37084"], ("37185", "merged"))
        self.assertEqual(cw["28913"], ("28126", "name"))
        self.assertEqual({u["code"] for u in unmatched}, {"02999", "37999"})  # a weak match is never accepted

    def test_a_reused_historical_code_goes_by_name_not_to_the_polygon_target(self):
        # the historical code was absorbed before 1979 into 02003 (which has its own row); the row is another, small town
        current = {"02003": "Albacete", "02089": "Villa Pequena", "02222": "Otra Villa"}
        rows = {"02003": entry([], name="ALBACETE"), "02106": entry([], name="VILLA PEQUENA"), "02229": entry([], name="OTRA VILLA"),
                "02500": entry([], name="ABSORBIDO")}
        to = {"02106": {"to": "02003", "share": 0.98}, "02229": {"to": "02003", "share": 0.97}, "02500": {"to": "02003", "share": 0.99}}
        cw, unmatched = e79.crosswalk(rows, current, to)
        self.assertEqual(cw["02106"], ("02089", "name"))
        self.assertEqual(cw["02229"], ("02222", "name"))
        self.assertEqual(cw["02500"], ("02003", "merged"))  # no name that points elsewhere: the polygon crosswalk holds
        self.assertEqual(unmatched, [])

    def test_a_name_that_two_municipalities_share_is_not_guessed(self):
        current = {"01001": "Villa Nueva", "01002": "Villa Nueva"}
        cw, unmatched = e79.crosswalk({"01999": entry([], name="VILLA NUEVA")}, current, {})
        self.assertEqual(cw, {})
        self.assertEqual(len(unmatched), 1)

    def test_town_names_with_the_article_in_any_place(self):
        self.assertTrue(e79.town_keys("Poal, El") & e79.town_keys("POAL (EL)") & e79.town_keys("EL POAL"))
        self.assertTrue(e79.town_keys("Agurain / Salvatierra") & e79.town_keys("SALVATIERRA"))


class Merging(unittest.TestCase):
    def interim(self):
        return {"munis": {
            "37185": entry([("UNION DE CENTRO DEMOCRATICO", "UCD", 40, 3), ("AGRUPACION DE ELECTORES", "AE", 30, 2)], 100, 80, blancos=2),
            "37093": entry([("UNION DE CENTRO DEMOCRATICO", "UCD", 60, 4), ("PARTIDO SOCIALISTA OBRERO ESPANOL", "PSOE", 50, 3),
                            ("AGRUPACION DE ELECTORES", "AE", 5, 0)], 200, 130, blancos=3),
            "37220": entry([], 0, 0, validos=0),  # a component with no data
            "01001": entry([("PARTIDO COMUNISTA DE ESPANA", "PCE", 10, 1), ("PARTIDO SOCIALISTA OBRERO ESPANOL", "PSOE", 10, 1)], 30, 25),
            "01002": entry([("PARTIDO COMUNISTA DE ESPANA", "PCE", 0, 0)], 30, 0, validos=0),
        }}

    def assemble(self):
        current = {"37185": "Castellanos de Villiquera", "01001": "Uno", "01002": "Dos", "01003": "Tres", "01004": "Cuatro", "01005": "Cinco"}
        to = {"37093": {"to": "37185", "share": 1.0}, "37220": {"to": "37185", "share": 1.0}}
        parents = {"01003": {"1981": "01001"}, "01004": {"1981": "01002"}}
        return e79.assemble(self.interim(), current, to, pop81={"01005"}, parents=parents)

    def test_merged_numbers_are_the_sum_and_turnout_is_recomputed(self):
        a = self.assemble()
        m = a["entries"]["37185"]
        self.assertEqual((m["electores"], m["votantes"], m["validos"], m["blancos"]), (300, 210, 190, 5))
        self.assertEqual(m["part"], 70.0)
        self.assertEqual(m["concejales"], 12)
        self.assertEqual(sum(v for _, _, v, _ in m["lists"]), 185)  # = the sum of the lists of the components
        self.assertEqual(a["absorbed"], {"37185": ["37093", "37220"]})
        self.assertEqual(a["incomplete"], ["37185"])  # one component had no data

    def test_lists_of_the_same_party_are_added_but_local_lists_are_not(self):
        m = self.assemble()["entries"]["37185"]
        by = {}
        for k, a, v, s in m["lists"]:
            by.setdefault(k, []).append((v, s))
        self.assertEqual(by["ucd"], [(100, 7)])
        self.assertEqual(sorted(by["local"]), [(5, 0), (30, 2)])  # two distinct local lists stay two

    def test_an_unmerged_town_keeps_its_lists_exactly(self):
        m = self.assemble()["entries"]["01001"]
        self.assertEqual([x[0] for x in m["lists"]], ["pce", "psoe"])

    def test_a_row_without_data_has_no_entry_and_created_later_has_parte_de(self):
        a = self.assemble()
        self.assertNotIn("01002", a["entries"])
        self.assertEqual(a["parte_de"], {"01003": "01001"})  # the parent of 01004 has no result: no parte_de
        self.assertEqual(a["breakdown"], {"with_result": 2, "row_without_data": 1, "existed_in_1981_no_row": 1,
                                          "created_later_with_parte_de": 1, "created_later_parent_without_result": 1, "no_information": 0})
        self.assertEqual(sum(a["breakdown"].values()), 6)

    def test_every_vote_is_counted_once(self):
        a = self.assemble()
        total = sum(v for e in a["entries"].values() for _, _, v, _ in e["lists"])
        self.assertEqual(total, 40 + 30 + 60 + 50 + 5 + 10 + 10)


class Winner(unittest.TestCase):
    def test_a_clear_winner(self):
        self.assertEqual(e79.winner([("ucd", "UCD", 10, 3), ("psoe", "PSOE", 9, 2)]), ("ucd", None))

    def test_a_tie_between_parties_has_no_winner_and_names_them(self):
        self.assertEqual(e79.winner([("ucd", "UCD", 10, 3), ("psoe", "PSOE", 10, 3), ("pce", "PCE", 2, 0)]), (None, ["psoe", "ucd"]))

    def test_a_tie_between_two_independent_lists_is_the_local_key(self):
        self.assertEqual(e79.winner([("local", "I1", 10, 3), ("local", "I2", 10, 3), ("ucd", "UCD", 5, 0)]), ("local", None))

    def test_no_votes_no_winner(self):
        self.assertEqual(e79.winner([]), (None, None))
        self.assertEqual(e79.winner([("ucd", "UCD", 0, 1)]), (None, None))

    def test_the_entry_carries_the_tie(self):
        m = {"electores": 10, "votantes": 8, "validos": 8, "blancos": 0, "nulos": 0,
             "lists": [("ucd", "UCD", 4, 3), ("psoe", "PSOE", 4, 2)]}
        e = e79.election_entry(m)
        self.assertIsNone(e["win"])
        self.assertEqual(e["tie"], ["psoe", "ucd"])
        self.assertNotIn("tie", e79.election_entry({**m, "lists": [("ucd", "UCD", 5, 3)]}))

    def test_all_counts_at_zero_with_list_votes_are_null_not_zero(self):
        e = e79.election_entry({"electores": 0, "votantes": 0, "validos": 0, "blancos": 0, "nulos": 0, "lists": [("ucd", "UCD", 368, 7)]})
        for k in ("electores", "votantes", "validos", "blancos", "nulos", "part"):
            self.assertIsNone(e[k], k)
        self.assertEqual(e["concejales"], 7)
        e = e79.election_entry({"electores": 0, "votantes": 0, "validos": 0, "blancos": 0, "nulos": 0, "lists": []})
        self.assertEqual(e["electores"], 0)  # no list votes: nothing is invented

    def test_turnout_is_null_when_votantes_are_above_electores(self):
        e = e79.election_entry({"electores": 10, "votantes": 12, "validos": 11, "blancos": 0, "nulos": 1, "lists": [("ucd", "UCD", 11, 3)]})
        self.assertIsNone(e["part"])


class Parties(unittest.TestCase):
    def test_the_main_parties_of_1979(self):
        cases = {("UNIÓN DE CENTRO DEMOCRÁTICO", "UCD"): "ucd", ("CENTRISTES DE CATALUNYA-UCD", "CC-UCD"): "ucd",
                 ("UNIÓN DE CENTRO DDEMOCRÁTICO", "UCD"): "ucd", ("PARTIDO SOCILISTA OBRERO ESPAÑOL", "PSOE"): "psoe",
                 ("PARTIT DELS SOCIALISTES DE CATALUNYA", "PSOE - PSC-PSOE"): "psoe", ("PARTIDO COMUNISTA DE ESPAÑA", "PCE"): "pce",
                 ("PARTIT SOCIALISTA UNIFICAT DE CATALUNYA", "PSUC"): "pce", ("COALICIÓN DEMOCRÁTICA", "CD"): "cd",
                 ("CONVERGÈNCIA I UNIÓ", "CIU"): "ciu", ("PARTIDO NACIONALISTA VASCO", "PNV"): "pnv", ("HERRI BATASUNA", "HB"): "hb",
                 ("PARTIDO SOCIALISTA DE ANDALUCÍA - PARTIDO ANDALUZ", "PSA"): "psa", ("INDEPENDIENTES - INDEP/1", "INDEP/1"): "local",
                 ("AGRUP/1", "AGRUP/1"): "local", (im.INDEPENDENT_NAME, im.INDEPENDENT_ACRONYM): "local",
                 ("PARTIDO DEL TRABAJO DE ANDALUCÍA", "PTA"): "pte", ("PARTIDO DEL TRABAJO DE ARAGÓN", "PTA"): "pte"}
        for (name, acr), key in cases.items():
            self.assertEqual(e79.classify(name, acr), key, name)

    def test_lookalikes_are_not_the_big_parties(self):
        self.assertEqual(e79.classify("PARTIDO SOCIALISTA OBRERO ESPAÑOL HISTÓRICO", "PSOE H"), "otros")
        self.assertEqual(e79.classify("CENTRO DEMOCRÁTICO", "CD"), "otros")  # the acronym CD alone never means Coalición Democrática
        self.assertEqual(e79.classify("MOVIMIENTO COMUNISTA DE ASTURIAS", "MCA-OIC"), "otros")
        self.assertEqual(e79.classify("LIGA COMUNISTA REVOLUCIONARIA", "LCR"), "otros")
        self.assertEqual(e79.classify("FUERZA NUEVA", "FN"), "otros")

    def test_independent_lists_that_carry_a_party_name(self):
        self.assertEqual(e79.classify("COALICIÓN DEMOCRÁTICA INDEPENDIENTES", "Indp/1"), "local")
        self.assertEqual(e79.classify("UNIÓN DE CENTRO DEMOCRÁTICO INDEPENDIENTE", "UCD Indep"), "ucd")  # counted as UCD by Interior
        self.assertEqual(e79.classify("AE INDEP", "AE Indep"), "local")
        self.assertEqual(e79.classify("COALICIÓN DEMOCRÁTICA", "CD"), "cd")

    def test_every_key_of_the_rules_is_a_declared_party_and_every_rule_is_described(self):
        self.assertLessEqual({k for k, *_ in e79.RULES}, set(e79.PARTIES))
        self.assertTrue(all(d for *_, d in e79.RULES))

    def test_colours_reuse_the_2023_palette_for_the_same_party_and_are_hex(self):
        for k, (_, col, _) in e79.PARTIES.items():
            self.assertRegex(col, r"^#[0-9A-Fa-f]{6}$", k)
        for k in set(e79.PARTIES) & set(e79.PARTIES_2023):
            self.assertEqual(e79.PARTIES[k][1].lower(), e79.PARTIES_2023[k][1].lower(), k)


class Check(unittest.TestCase):
    def doc(self, acronym="UCD", n=1):
        e = {"electores": 1000, "votantes": 700, "part": 70.0, "validos": 680, "blancos": 20, "nulos": 20, "concejales": 7,
             "win": "ucd", "lists": [["ucd", acronym, 660, 7]]}
        return {"meta": {"source": "x", "license": "CC BY 4.0", "attribution": "Origen de los datos: Ministerio del Interior. Fichero de 26-06-2026.",
                         "file_date": "2026-06-26", "elections": [{"id": "1979", "date": "1979-04-03"}], "notes": ["n"], "party_rules": [{}],
                         "tie_rule": "t", "coverage": {"present_day_municipalities": 1, "present_day_with_result": 1,
                                                       "present_day_breakdown": {"with_result": 1}, "unmatched": 0,
                                                       "lists_vs_valid": {"equal": 1, "below": 0, "above": 0, "above_codes": []}}, "unmatched": []},
                "parties": {"ucd": {"label": "UCD", "color": "#EE7C1A"}, "otros": {"label": "Otros", "color": "#bbbbbb"}},
                "munis": {"01019": {"1979": e}}, "parte_de": {}}

    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "elecciones_1979.json").write_text(json.dumps(doc), encoding="utf-8")
            return e79.check(Path(d))

    def test_a_person_like_acronym_fails_and_the_reviewed_abbreviations_pass(self):
        msg = "no list acronym looks like the name of a person (given name first, Title Case or UPPER CASE)"
        self.assertTrue(any(l == "FAIL" and m.startswith(msg) for l, m in self.run_check(self.doc("Juan Ficticio"))))
        self.assertTrue(any(l == "FAIL" and m.startswith(msg) for l, m in self.run_check(self.doc("JUAN FICTICIO PRUEBA"))))
        self.assertIn(("PASS", msg), self.run_check(self.doc("Agr Elec")))
        self.assertIn(("PASS", msg), self.run_check(self.doc()))

    def test_a_wrong_tie_or_winner_fails(self):
        d = self.doc()
        d["munis"]["01019"]["1979"]["win"] = "otros"
        self.assertTrue(any(l == "FAIL" and "win and tie" in m for l, m in self.run_check(d)))
        d = self.doc()
        d["munis"]["01019"]["1979"]["lists"] = [["ucd", "UCD", 100, 4], ["otros", "X", 100, 3]]
        d["munis"]["01019"]["1979"]["concejales"] = 7
        d["munis"]["01019"]["1979"]["win"] = None
        d["munis"]["01019"]["1979"]["tie"] = ["otros", "ucd"]
        self.assertTrue(any(l == "PASS" and "win and tie" in m for l, m in self.run_check(d)))

    def test_a_name_field_fails(self):
        d = self.doc()
        d["munis"]["01019"]["1979"]["alcalde"] = "x"
        self.assertTrue(any(l == "FAIL" and "no name field" in m for l, m in self.run_check(d)))

    def test_the_meta_numbers_must_match_the_file(self):
        d = self.doc()
        d["meta"]["coverage"]["lists_vs_valid"]["equal"] = 5
        self.assertTrue(any(l == "FAIL" and "list votes vs valid" in m for l, m in self.run_check(d)))

    def test_unknown_party_key_and_missing_file(self):
        d = self.doc()
        d["munis"]["01019"]["1979"]["lists"][0][0] = "inventado"
        self.assertTrue(any(l == "FAIL" and "party key" in m for l, m in self.run_check(d)))
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(e79.check(Path(t))[0][0], "NOTE")


if __name__ == "__main__":
    unittest.main()

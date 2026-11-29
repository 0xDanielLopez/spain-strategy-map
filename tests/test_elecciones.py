"""Municipal elections: the Interior source (long-format rows, code mapping, people never kept), the party grouping, the
elecciones.json builder and its checks, and the turnout indicator of simple.json. Synthetic fixtures only: invented towns
and invented candidate names, never real rows."""

import hashlib
import json
import ssl
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pipeline.build import elecciones, simple
from pipeline.sources import interior_municipales as im

WANTED = {date(2023, 5, 28): "2023", date(2019, 5, 26): "2019"}


def serial(d: date) -> str:
    return str((d - date(1899, 12, 30)).days)


D23, D19, D15 = serial(date(2023, 5, 28)), serial(date(2019, 5, 26)), serial(date(2015, 5, 24))


def closed(d, prov, muni, name, desc, value, seats=""):
    """A row of the workbook "more than 250": Fecha, Código Elección, Tipo, Descripción, Código Municipio, Municipio,
    Código Provincia, Provincia, Resultados, Concejales."""
    return [d, "4", "Municipales", desc, muni, name, prov, "Provincia Ejemplo", str(value), str(seats)]


def opened(d, prov, muni, name, person, candidatura, siglas, electo, votes):
    """A row of the workbook "up to 250": Fecha, Código Elección, Tipo, Código Municipio, Municipio, Código Provincia,
    Provincia, Cargos (a PERSON), Candidatura, Siglas Candidatura, Cargo Electo, Votos."""
    return [d, "4", "Municipales", muni, name, prov, "Provincia Ejemplo", person, candidatura, siglas, electo, str(votes)]


ROWS_CLOSED = [
    ["Elecciones a Municipios de más de 250 hab"],
    ["Fecha", "Código Elección", "Tipo Elección", "Descripción"],  # title block and header: skipped
    closed(D23, "1", "19", "VILLA UNO", "Electores", 1000),
    closed(D23, "1", "19", "VILLA UNO", "Votantes", 700),
    closed(D23, "1", "19", "VILLA UNO", "Votos Válidos", 680),
    closed(D23, "1", "19", "VILLA UNO", "Votos a candidaturas", 660),
    closed(D23, "1", "19", "VILLA UNO", "Votos en blanco", 20),
    closed(D23, "1", "19", "VILLA UNO", "Votos nulos", 20),
    closed(D23, "1", "19", "VILLA UNO", "Votos (PARTIDO POPULAR - PP)", 300, 4),
    closed(D23, "1", "19", "VILLA UNO", "Votos (PARTIDO SOCIALISTA OBRERO ESPAÑOL - PSOE)", 250, 3),
    closed(D23, "1", "19", "VILLA UNO", "Votos (ANA INVENTADA UNO - AIU)", 60, 0),
    closed(D23, "1", "19", "VILLA UNO", "Votos (VOX - VOX)", 50, 0),
    closed(D23, "1", "19", "VILLA UNO", "Votos CERA (PARTIDO POPULAR - PP)", 9),  # abroad: never in a municipality
    closed(D15, "1", "19", "VILLA UNO", "Electores", 999),  # another election: dropped
    closed(D19, "28", "79", "CIUDAD DOS", "Electores", 5000),
    closed(D19, "28", "79", "CIUDAD DOS", "Votantes", 3000),
    closed(D19, "28", "79", "CIUDAD DOS", "Votos (VOX - VOX)", 100, 1),
    closed(D23, "28", "79", "CIUDAD DOS", "Algo nuevo que no entendemos", 5),
]


class CodesAndDescriptions(unittest.TestCase):
    def test_ine_code_pads_province_and_municipality(self):
        self.assertEqual(im.ine_code("1", "19"), "01019")
        self.assertEqual(im.ine_code("28", "79"), "28079")
        self.assertEqual(im.ine_code("8", "902.0"), "08902")

    def test_excel_serial_dates(self):
        self.assertEqual(im.excel_date(D23), date(2023, 5, 28))
        self.assertEqual(im.excel_date(D19), date(2019, 5, 26))

    def test_acronym_and_name_of_a_list_row(self):
        self.assertEqual(im.acronym_of("Votos (PARTIDO POPULAR - PP)"), "PP")
        self.assertEqual(im.list_name("Votos (PARTIDO POPULAR - PP)"), "PARTIDO POPULAR")
        self.assertEqual(im.acronym_of("Votos (ESQUERRA REPUBLICANA DE CATALUNYA - ACORD MUNICIPAL - ERC - AM)"), "ERC - AM")
        self.assertEqual(im.acronym_of("Votos (VOX - VOX)"), "VOX")
        self.assertEqual(im.acronym_of("Votos (FORO ASTURIAS - FORO ASTURIAS)"), "FORO ASTURIAS")
        self.assertEqual(im.acronym_of("Votos (IZQUIERDA UNIDA - IU)"), "IU")


class LongFormat(unittest.TestCase):
    def test_closed_workbook_rows_become_one_entry_per_town_and_election(self):
        out, unknown = im.parse_closed(iter(ROWS_CLOSED), WANTED)
        t = out["2023"]["01019"]
        self.assertEqual((t["electores"], t["votantes"], t["validos"], t["blancos"], t["nulos"]), (1000, 700, 680, 20, 20))
        self.assertEqual(t["lists"][0], ["PARTIDO POPULAR", "PP", 300, 4])
        self.assertEqual(sum(s for *_, s in t["lists"]), 7)
        self.assertEqual(len(t["lists"]), 4)  # the CERA row is not a list of the town
        self.assertEqual(out["2019"]["28079"]["electores"], 5000)
        self.assertEqual(set(out), {"2023", "2019"})  # the 2015 row left no trace
        self.assertEqual(list(unknown), ["Algo nuevo que no entendemos"])  # reported, never guessed

    def test_a_metric_missing_stays_none_never_zero(self):
        out, _ = im.parse_closed(iter(ROWS_CLOSED), WANTED)
        t = out["2019"]["28079"]
        self.assertIsNone(t["validos"])
        self.assertIsNone(t["blancos"])

    def test_every_code_maps_to_five_digits(self):
        out, _ = im.parse_closed(iter(ROWS_CLOSED), WANTED)
        for eid in out:
            for code in out[eid]:
                self.assertRegex(code, r"^\d{5}$")


class PeopleNeverKept(unittest.TestCase):
    PERSON = "ANTONIO FICTICIO PRUEBA"
    ROWS = [
        opened(D23, "1", "5", "ALDEA UNO", PERSON, PERSON, "AFP", "SI", 41),
        opened(D23, "1", "5", "ALDEA UNO", "MARIA NOMBRE PRUEBA", "PARTIDO POPULAR", "PP", "SI", 35),
        opened(D23, "1", "5", "ALDEA UNO", "JOSE OTRO PRUEBA", "PARTIDO POPULAR", "PP", "SI", 30),
        opened(D23, "1", "5", "ALDEA UNO", "LUIS TERCERO PRUEBA", "PARTIDO SOCIALISTA OBRERO ESPAÑOL", "PSOE", "NO", 12),
        opened(D15, "1", "5", "ALDEA UNO", "SOLO ANTIGUO", "PARTIDO POPULAR", "PP", "SI", 9),
    ]

    def test_open_list_rows_are_added_up_per_list_and_the_person_is_one_independent_list(self):
        out, names = im.parse_open(iter(self.ROWS), WANTED)
        lists = {l[0]: l for l in out["2023"]["01005"]["lists"]}
        self.assertEqual(lists["PARTIDO POPULAR"], ["PARTIDO POPULAR", "PP", 65, 2])
        self.assertEqual(lists["PARTIDO SOCIALISTA OBRERO ESPAÑOL"][2:], [12, 0])
        self.assertEqual(lists[im.INDEPENDENT_NAME], [im.INDEPENDENT_NAME, im.INDEPENDENT_ACRONYM, 41, 1])
        self.assertEqual(len(lists), 3)
        self.assertNotIn("2015", out)

    def test_no_string_of_the_result_holds_a_person_or_their_initials(self):
        out, _ = im.parse_open(iter(self.ROWS), WANTED)
        blob = json.dumps(out, ensure_ascii=False)
        for part in ("FICTICIO", "ANTONIO", "AFP", "NOMBRE PRUEBA", "OTRO PRUEBA", "TERCERO"):
            self.assertNotIn(part, blob)
        self.assertEqual(set(out["2023"]["01005"]), {"electores", "votantes", "validos", "blancos", "nulos", "lists", "name", "province"})

    def test_a_person_standing_as_a_list_in_the_other_workbook_is_replaced_too(self):
        # In the "more than 250" workbook the same independent candidate is a list named after the person.
        _, names = im.parse_open(iter(self.ROWS), WANTED)
        lists = [["PARTIDO POPULAR", "PP", 50, 4], [self.PERSON, "AFP", 41, 1], ["PARTIDO SOCIALISTA OBRERO ESPAÑOL", "PSOE", 20, 0]]
        clean = im.sanitize_lists(lists, names["2023"]["01005"])
        self.assertEqual([l[0] for l in clean], ["PARTIDO POPULAR", "PARTIDO SOCIALISTA OBRERO ESPAÑOL", im.INDEPENDENT_NAME])
        self.assertEqual(clean[-1][2:], [41, 1])
        self.assertNotIn("AFP", json.dumps(clean))

    def test_name_shape_rule_catches_a_person_only_in_a_town_with_candidate_names(self):
        town = {"ana ficticia prueba", "luis inventado dos"}
        self.assertTrue(im.looks_like_person("ANA FICTICIA PRUEBA", "AFP", town))
        self.assertTrue(im.looks_like_person("LUIS INVENTADO", "LI", town))
        self.assertFalse(im.looks_like_person("ANA FICTICIA PRUEBA", "AFP", {"otra gente distinta"}))  # not on the candidate file
        lists = [["ANA FICTICIA PRUEBA", "AFP", 32, 0], ["PARTIDO POPULAR", "PP", 37, 3]]
        self.assertEqual(im.sanitize_lists(lists, {"ana ficticia prueba"}),
                         [["PARTIDO POPULAR", "PP", 37, 3], [im.INDEPENDENT_NAME, im.INDEPENDENT_ACRONYM, 32, 0]])
        # no candidate file for the town: the list stays as published
        self.assertEqual(im.sanitize_lists(lists, None), lists)

    def test_groups_and_parties_are_not_taken_for_people(self):
        for name, acr in [("JAÉN MERECE MÁS", "JM+"), ("TERRA GALEGA", "TEGA"), ("AGRUPACION DE ELECTORES OLULA", "AEO"),
                          ("ZAMORA SÍ", "ZSI"), ("MÉS PER MALLORCA", "MÉS"), ("PARTIDO NUESTRA TIERRA", "PNT"),
                          ("UNIDAS SÍ PODEMOS", "USP"), ("DEMOCRACIA OURENSANA", "DO"), ("DRAGO VERDES CANARIAS", "DVC"),
                          ("ESQUERDA UNIDA", "EU"), ("VÍA BURGALESA", "VB"), ("CENDEA AURRERA", "CA"), ("HACIENDO CENDEA", "HC")]:
            self.assertFalse(im.looks_like_person(name, acr, {"ana ficticia prueba"}), name)

    def test_parties_are_kept_as_published_and_distinct_lists_are_never_merged(self):
        lists = [["CENDEA AURRERA", "CA", 449, 3], ["HACIENDO CENDEA", "HC", 1045, 6], ["UNIDAS SÍ PODEMOS", "USP", 100, 0]]
        for cargos in (None, {"otra persona prueba"}):
            self.assertEqual(im.sanitize_lists(lists, cargos), lists)

    def test_a_big_list_with_many_votes_is_never_judged_by_name_shape(self):
        lists = [["ANA FICTICIA CALLE", "AFC", im.PERSON_MAX_VOTES + 1, 5]]
        self.assertEqual(im.sanitize_lists(lists, {"nadie"})[0][0], "ANA FICTICIA CALLE")


class Merge(unittest.TestCase):
    def test_the_big_workbook_is_the_base_and_the_small_one_only_fills_missing_towns(self):
        closed_out, _ = im.parse_closed(iter(ROWS_CLOSED), WANTED)
        open_rows = [opened(D23, "1", "5", "ALDEA UNO", "UNA PERSONA PRUEBA", "PARTIDO POPULAR", "PP", "SI", 20),
                     opened(D23, "1", "19", "VILLA UNO", "OTRA PERSONA PRUEBA", "PARTIDO POPULAR", "PP", "SI", 999)]
        open_out, names = im.parse_open(iter(open_rows), WANTED)
        merged, how = im.merge_elections(closed_out, open_out, names)
        self.assertEqual(merged["2023"]["01019"]["lists"][0][:3], ["PARTIDO POPULAR", "PP", 300])  # not the 999 of the small file
        self.assertEqual(merged["2023"]["01005"]["lists"], [["PARTIDO POPULAR", "PP", 20, 1]])  # filled from the small one
        self.assertEqual((how["2023"]["both"], how["2023"]["open_only"]), (1, 1))


class PartyGrouping(unittest.TestCase):
    CASES = [
        ("PARTIDO POPULAR DE MADRID", "PP", "pp"),
        ("PARTIDO SOCIALISTA OBRERO ESPAÑOL DE ANDALUCÍA", "PSOE-A", "psoe"),
        ("PARTIT DELS SOCIALISTES DE CATALUNYA - CANDIDATURA DE PROGRÉS", "PSC-CP", "psoe", "08"),
        ("PARTIDO DOS SOCIALISTAS DE GALICIA-PSOE", "PSDEG-PSOE", "psoe"),
        ("PARTIT DELS SOCIALISTES DE CATALUNYA - COMPROMÍS X LLEIDA", "PSC - CxLL -CP", "psoe", "25"),  # PSC before "Compromís"
        ("VOX", "VOX", "vox"),
        ("MÁS MADRID-VERDES EQUO", "MM-VQ", "sumar"),
        ("BARCELONA EN COMÚ - CONFLUÈNCIA", "C", "sumar"),
        ("IZQUIERDA UNIDA", "IU", "sumar"),
        ("PODEMOS-IZQUIERDA UNIDA-ALIANZA VERDE", "PODEMOS-IU-AV", "sumar"),
        ("ELKARREKIN PODEMOS-EZKER ANITZA/IU-ALIANZA VERDE", "EP-EA", "sumar"),
        ("ESQUERRA REPUBLICANA DE CATALUNYA - ACORD MUNICIPAL", "ERC - AM", "erc", "08"),
        ("FEM BESALÚ - ACORD MUNICIPAL", "AM", "erc", "17"),
        ("JUNTS PER SANT CUGAT - COMPROMÍS MUNICIPAL", "CM", "junts", "08"),
        ("TRIAS PER BARCELONA-COMPROMÍS MUNICIPAL", "TRIASXBCN-CM", "junts", "08"),
        ("COMPROMÍS PER VALÈNCIA: COMPROMÍS MUNICIPAL", "COMPROMÍS PER VALÈNC", "compromis", "46"),  # Valencian, not Junts
        ("COMPROMÍS PER ALACANT: ACORD PER GUANYAR", "ACORD PER GUANYAR", "compromis", "03"),
        ("EUZKO ALDERDI JELTZALEA- PARTIDO NACIONALISTA VASCO", "EAJ-PNV", "pnv"),
        ("EUSKAL HERRIA BILDU", "EH BILDU", "ehbildu"),
        ("BLOQUE NACIONALISTA GALEGO", "BNG", "bng"),
        ("COALICION CANARIA", "CCA", "cc", "35"),
        ("UNION DEL PUEBLO NAVARRO", "UPN", "upn", "31"),
        ("CIUDADANOS-PARTIDO DE LA CIUDADANIA", "CS", "cs"),
        ("CIUDADANOS - Cs", "CIUDADANOS - Cs", "cs"),
        ("CIUDADANOS PARA EL CAMBIO CANARIO", "CIUCA", "otros"),  # not Ciudadanos
        ("NAVARRA SUMA - NA+", "NAVARRA SUMA - NA+", "otros"),  # coalition of three parties: not guessed
        ("AGRUPACION DE ELECTORES OLULA DE CASTRO", "AEOC", "local"),
        ("INDEPENDIENTES POR ALBURQUERQUE", "IPAL", "local"),
        (im.INDEPENDENT_NAME, im.INDEPENDENT_ACRONYM, "local"),
        ("PELAHUSTAN EXISTE", "AEPE", "otros"),  # a local list, not Teruel Existe
        ("TERUEL EXISTE-COALICIÓN EXISTE", "EXISTE", "existe", "44"),
        ("LISTA QUE NADIE CONOCE", "LQNC", "otros"),
        # --- regression cases of the review (name | acronym | province | expected key)
        ("COMPROMISO MANILVA", "COMPROMISO MANILVA", "otros", "29"),
        ("COMPROMISO CON EL SAUCEJO", "CES", "otros", "41"),
        ("COMPROMISO X HARÍA", "CXH", "otros", "35"),
        ("COMPROMÍS X LA SEU- CANDIDATURA DE PROGRÉS", "CXLS - CP", "psoe", "25"),
        ("COMPROMÍS X TREMP - CANDIDATURA DE PROGRES", "CXT - CP", "psoe", "25"),
        ("ESQUERRA REPUBLICANA DE CATALUNYA- COMPROMÍS PER VALLS-ACORD MUNICIPAL", "ERC - CxV - AM", "erc", "43"),
        ("COMPROMÍS AMB TEIÀ - ESQUERRA REPUBLICANA DE CATALUNYA - ACORD MUNICIPAL", "CaT - ERC - AM", "erc", "08"),
        ("COMPROMIS AMB LA BISBAL - CaLB-JxCAT-Junts", "CaLB-JxCAT-Junts", "junts", "17"),
        ("COMPROMÍS PEL PLA DE SANTA MARIA-COMPROMÍS MUNICIPAL", "CPSM-CM", "junts", "43"),
        ("APM - COMPROMÍS MUNICIPAL", "APM - CM", "compromis", "46"),
        ("GENT DE CASTELLO I D´ESQUERRA: COMPROMIS MUNICIPAL", "GCE-CM", "compromis", "46"),
        ("ESQUERRA UNIDA PER CASTALLA: COMPROMIS MUNICIPAL", "EUPC-CM", "compromis", "03"),
        ("MÉS L'ALCORA: COMPROMÍS MUNICIPAL", "ML-CM", "compromis", "12"),
        ("MÉS NULES: COMPROMIS MUNICIPAL", "MN-CM", "compromis", "12"),
        ("PODEM PER MONÒVER+COMPROMÍS - COMPROMÍS MUNICIPAL", "PM+C-CM", "compromis", "03"),
        ("JUNTS PER LÔ - JXL", "JXL", "otros", "07"),  # Mallorca, not Junts
        ("ALTERNATIVA DOS VECIÑOS", "AV", "local", "15"),
        ("UNION PORTUENSE", "UP", "otros", "11"),
        ("AGRUPACIÓN DE VECINOS DE SANTA LUCÍA DE TIRAJANA", "AV-SLT", "local", "35"),
        ("AGRUPACION VECINOS GRANADILLA DE ABONA", "AV-GDA", "local", "38"),
        ("ALTERNATIVA VECIÑAL", "AV", "local", "15"),
        ("UNIDAS SÍ PODEMOS", "USP", "sumar", "28"),
        ("POR ARJONILLA", "PAR", "otros", "23"),
        ("UNIDOS POR LECRIN", "UPL", "otros", "18"),
        ("UNION DEL PUEBLO LEONES", "UPL", "upl", "24"),
        ("SOM DE CASTELLAR - PARTIT DELS SOCIALISTES DE CATALUNYA - CANDIDATURA DE PROGRÉS", "SOM - PSC - CP", "psoe", "08"),
        ("SOM-HI - PSC - IO - CP", "SOM-HI - PSC - IO - CP", "psoe", "08"),
        ("MT-PSC-CP", "MT-PSC-CP", "psoe", "43"),
        ("SUMEM PER SALOU - PARTIT DELS SOCIALISTES DE CATALUNYA", "SUMEM", "psoe", "43"),
        ("CANDIDATURA DE PROGRÉS", "CP", "psoe", "17"),
        ("CANDIDATURA DE PROGRÉS", "CP", "otros", "29"),  # CP outside Catalonia is nothing
    ]

    def test_each_list_goes_to_its_key(self):
        for case in self.CASES:
            name, acr, key = case[:3]
            prov = case[3] if len(case) > 3 else None
            self.assertEqual(elecciones.classify(name, acr, prov), key, f"{name} | {acr} | {prov}")

    def test_all_keys_used_by_the_rules_are_declared_parties(self):
        for key, *_ in elecciones.RULES:
            self.assertIn(key, elecciones.PARTIES)
        for key, (label, color) in elecciones.PARTIES.items():
            self.assertRegex(color, r"^#[0-9A-Fa-f]{6}$")
        self.assertIn("otros", elecciones.PARTIES)

    def test_every_rule_is_described_for_the_meta(self):
        self.assertTrue(all(len(r[3]) >= 3 for r in elecciones.RULES))


def interim():
    closed_out, _ = im.parse_closed(iter(ROWS_CLOSED), WANTED)
    for eid in closed_out:
        for e in closed_out[eid].values():
            e.pop("name"), e.pop("province")
    return {"elections": {"2023": "2023-05-28", "2019": "2019-05-26"}, "files_last_modified": {"a.xlsx": "2026-06-26"},
            "munis": {e: closed_out[e] for e in ("2023", "2019")}}


class Entry(unittest.TestCase):
    def test_turnout_winner_seats_and_top_lists(self):
        e = elecciones.election_entry(interim()["munis"]["2023"]["01019"], 2)
        self.assertEqual(e["part"], 70.0)
        self.assertEqual(e["concejales"], 7)
        self.assertEqual(e["win"], "pp")
        self.assertEqual(e["lists"], [["pp", "PP", 300, 4], ["psoe", "PSOE", 250, 3]])
        self.assertEqual((e["electores"], e["votantes"], e["validos"], e["blancos"], e["nulos"]), (1000, 700, 680, 20, 20))

    def test_a_town_with_no_electores_has_null_turnout_not_zero(self):
        e = elecciones.election_entry({"electores": None, "votantes": None, "validos": None, "blancos": None, "nulos": None, "lists": []}, 5)
        self.assertIsNone(e["part"])
        self.assertIsNone(e["win"])
        self.assertIsNone(e["concejales"])

    def test_more_votantes_than_electores_gives_null_turnout(self):
        e = elecciones.election_entry({"electores": 205, "votantes": 596, "validos": 595, "blancos": 1, "nulos": 0,
                                       "lists": [["PARTIDO POPULAR", "PP", 131, 5]]}, 5)
        self.assertIsNone(e["part"])
        self.assertEqual(e["votantes"], 596)  # the figures of the file are kept as they are
        _, electores = simple.turnout_by_code({"munis": {"2023": {"40022": {"electores": 205, "votantes": 596, "lists": []}}}})
        self.assertEqual(electores, {})

    def test_the_person_acronym_check_does_not_fire_on_party_acronyms(self):
        for a in ("PP", "EH Bildu", "PSdeG-PSOE", "ACORD PER GUANYAR", im.INDEPENDENT_ACRONYM):
            self.assertIsNone(elecciones.PERSON_LIKE.match(a), a)
        self.assertIsNotNone(elecciones.PERSON_LIKE.match("Juan Ficticio"))

    def test_the_person_check_also_catches_upper_case_names(self):
        for a in ("JUAN FICTICIO PRUEBA", "MARIA DE LA INVENTADA", "JOSE FICTICIO", "Maria Ficticia Prueba"):
            self.assertIsNotNone(elecciones.PERSON_LIKE.match(a), a)
        for a in ("ADELANTE ARELLANO", "ABUELAS POR PATONES", "AGRUPACION CANET", "PSOE", "JUAN", "UNIDAS SI PODEMOS"):
            self.assertIsNone(elecciones.PERSON_LIKE.match(a), a)

    def test_national_totals_add_votes_and_seats_by_key(self):
        t = elecciones.national_totals(interim(), "2023")
        self.assertEqual((t["votes"]["pp"], t["seats"]["pp"]), (300, 4))
        self.assertEqual(t["votes"]["otros"], 60)


class Check(unittest.TestCase):
    def doc(self, acronym="PP"):
        e = {"electores": 1000, "votantes": 700, "part": 70.0, "validos": 680, "blancos": 20, "nulos": 20, "concejales": 7,
             "win": "pp", "lists": [["pp", acronym, 300, 7]]}
        return {"meta": {"source": "x", "license": "CC BY 4.0", "attribution": "Origen de los datos: Ministerio del Interior. Fichero de 26-06-2026.",
                         "file_date": "2026-06-26", "elections": [{"id": "2023", "date": "2023-05-28"}], "notes": ["n"]},
                "parties": {"pp": {"label": "PP", "color": "#000000"}, "otros": {"label": "Otros", "color": "#bbbbbb"}},
                "munis": {"01019": {"2023": e}}}

    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "elecciones.json").write_text(json.dumps(doc), encoding="utf-8")
            return elecciones.check(Path(d))

    def test_a_person_like_acronym_fails(self):
        lines = self.run_check(self.doc("Juan Ficticio"))
        self.assertIn(("FAIL", "no list acronym looks like the name of a person (e.g. ['Juan Ficticio'])"), lines)
        self.assertIn(("PASS", "no list acronym looks like the name of a person"), self.run_check(self.doc()))
        lines = self.run_check(self.doc("JUAN FICTICIO PRUEBA"))
        self.assertTrue(any(l == "FAIL" and "looks like the name of a person" in m for l, m in lines))

    def test_too_few_municipalities_and_unknown_party_keys_fail(self):
        lines = self.run_check(self.doc())
        self.assertTrue(any(l == "FAIL" and "municipalities with 2023 data" in m for l, m in lines))
        d = self.doc()
        d["munis"]["01019"]["2023"]["lists"][0][0] = "inventado"
        self.assertTrue(any(l == "FAIL" and "party key" in m for l, m in self.run_check(d)))

    def test_missing_file_is_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(elecciones.check(Path(d))[0][0], "NOTE")


class TurnoutIndicator(unittest.TestCase):
    def test_indicator_before_mayor_pay_one_decimal_neutral(self):
        self.assertEqual(simple.KEYS[-10:], ["turnout_2023", "rent_change", "single_households", "under18", "interior_balance", "census_unemployment", "gini", "pensions_income", "companies", "mayor_pay"])
        ind = next(i for i in simple.INDICATORS if i[0] == "turnout_2023")
        self.assertEqual((ind[3], ind[4], ind[6]), ("pct", 2023, "neutral"))
        self.assertIn("turnout_2023", simple.EXTERNAL)
        self.assertEqual(simple.round_value("turnout_2023", 63.949), 63.9)

    def test_turnout_by_code_keeps_nulls_and_province_value_is_weighted_by_electores(self):
        interior = {"munis": {"2023": {
            "01001": {"electores": 1000, "votantes": 800, "lists": []},
            "01002": {"electores": 100, "votantes": 20, "lists": []},
            "01003": {"electores": 0, "votantes": 0, "lists": []},
            "01004": {"electores": None, "votantes": None, "lists": []}}}}
        turnout, electores = simple.turnout_by_code(interior)
        self.assertEqual(turnout, {"01001": 80.0, "01002": 20.0})
        self.assertEqual(electores, {"01001": 1000, "01002": 100})

        def row(code, pop, v):
            vals = {k: None for k in simple.KEYS}
            vals["turnout_2023"] = v
            return [code, "x", code[:2], "01", pop] + [vals[k] for k in simple.KEYS]

        rows = [row("01001", 10, 80.0), row("01002", 10, 20.0), row("01003", 10, None)]
        # (800 + 20) / (1000 + 100) = 74.5 %, not the plain mean 50 %; the town with no value does not count
        self.assertAlmostEqual(simple.aggregate(rows, "turnout_2023", {}, electores), 74.5, places=0)
        self.assertIsNone(simple.aggregate([rows[2]], "turnout_2023", {}, electores))


class Tls(unittest.TestCase):
    def test_context_verifies_certificates_and_names(self):
        ctx = im.ssl_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

    def test_the_stored_intermediate_is_the_documented_one(self):
        pem = im.CERT.read_text(encoding="utf-8")
        body = pem[pem.index("-----BEGIN CERTIFICATE-----"):]
        fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(body)).hexdigest().upper()
        documented = next(l for l in pem.splitlines() if "SHA-256 fingerprint" in l).split(": ", 1)[1].replace(":", "")
        self.assertEqual(fingerprint, documented)
        self.assertIn("http://www.cert.fnmt.es/certs/ACCOMP.crt", pem)  # where it came from


if __name__ == "__main__":
    unittest.main()


class PersonShapedTest(unittest.TestCase):
    """Towns without a candidate file: a list is a person only by the national corpus of candidate names."""
    CORPUS = (frozenset({"ana", "juan", "pedro"}), frozenset({"ana", "ficticia", "calle", "juan", "ficticio", "prueba", "pedro", "bernardo", "tres", "cantos", "g"}))

    def test_a_list_named_like_an_invented_person_is_anonymous(self):
        from pipeline.sources import interior_municipales as im
        self.assertTrue(im.person_shaped("ANA FICTICIA CALLE", "AFC", self.CORPUS))
        out = im.sanitize_lists([["ANA FICTICIA CALLE", "AFC", 40, 1], ["PARTIDO POPULAR", "PP", 900, 6]], None, self.CORPUS)
        self.assertEqual(sorted(x[1] for x in out), sorted([im.INDEPENDENT_ACRONYM, "PP"]))
        self.assertNotIn("ANA FICTICIA CALLE", str(out))

    def test_places_and_platforms_stay_as_published(self):
        from pipeline.sources import interior_municipales as im
        self.assertFalse(im.person_shaped("PEDRO BERNARDO VIVO", "PBV", self.CORPUS))  # a town's name + "vivo"
        self.assertFalse(im.person_shaped("G TRES CANTOS", "G3C", self.CORPUS))
        self.assertFalse(im.person_shaped("JUAN FICTICIO PRUEBA", "JFP", None))  # no corpus, nothing judged
        lists = [["G TRES CANTOS", "G3C", 3643, 3]]
        self.assertEqual(im.sanitize_lists(lists, None, self.CORPUS), lists)


class StripPersonTest(unittest.TestCase):
    """A list label never carries a person's name (invented names only)."""

    def test_given_name_and_surname_are_cut(self):
        from pipeline.build import elecciones as el
        self.assertEqual(el.strip_person("UNIDOS POR VILLAFICTICIA - EQUIPO MARI CARMEN INVENTADA", "Villaficticia"), "UNIDOS POR VILLAFICTICIA")
        self.assertEqual(el.strip_person("CON JUAN FICTICIO", "Otro"), "Candidatura local")

    def test_places_keep_their_saint_or_town_name(self):
        from pipeline.build import elecciones as el
        self.assertEqual(el.strip_person("POR SAN JUAN - PSJA", "San Juan de Aznalfarache"), "POR SAN JUAN - PSJA")
        self.assertEqual(el.strip_person("COMPROMIS PER MANUEL: ACORD", "Manuel"), "COMPROMIS PER MANUEL: ACORD")
        self.assertEqual(el.strip_person("UNIDAS POR DON BENITO - PODEMOS", "Don Benito"), "UNIDAS POR DON BENITO - PODEMOS")

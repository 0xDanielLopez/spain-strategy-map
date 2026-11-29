"""Wikidata personajes: row parsing, the living/deceased/minor rules, the occupation choice, the ranking and the checks.

Synthetic rows only (invented people, QIDs and codes)."""

import unittest

from pipeline.build import personajes
from pipeline.sources import wikidata_personajes as wp

THIS_YEAR = 2026
SIMPLE_ROWS = [["28079", "Madrid", "28", "13"], ["28005", "Alcalá de Henares", "28", "13"], ["41091", "Sevilla", "41", "01"],
               ["99001", "Pueblo", "99", "01"]]


def b(qid, label, muni, sl, occ=None, occ_label=None, occ_lang="es"):
    """One SPARQL result row (`sl` = ALL sitelinks, only a pre-filter now)."""
    r = {"p": {"value": f"http://www.wikidata.org/entity/{qid}"}, "pLabel": {"value": label}, "muni": {"value": muni},
         "sl": {"value": str(sl)}}
    if occ:
        r["occ"] = {"value": f"http://www.wikidata.org/entity/{occ}"}
        r["occLabel"] = {"value": occ_label, "xml:lang": occ_lang}
    return r


def claim(year, prec=11, rank="normal"):
    return {"rank": rank, "mainsnak": {"snaktype": "value", "datavalue": {"value": {"time": f"{'-' if year < 0 else '+'}{abs(year):04d}-01-01T00:00:00Z", "precision": prec}}}}


def entity(wp=5, born=None, died=None, dead=None, eswiki=None, extra_sites=0, occ=()):
    """A `wbgetentities` entity: `wp` Wikipedias, `extra_sites` non-Wikipedia sitelinks (Commons, Wikisource, ...)."""
    sl = {f"l{i}wiki": {"site": f"l{i}wiki", "title": "x"} for i in range(wp)}
    sl.update({"commonswiki": {}, "specieswiki": {}, "eswikisource": {}})
    sl.update({f"x{i}wikisource": {} for i in range(extra_sites)})
    if eswiki:
        sl["eswiki"] = {"site": "eswiki", "title": eswiki}
    claims = {}
    if born is not None:
        claims["P569"] = [born if isinstance(born, dict) else claim(born)]
    if died is not None:
        claims["P570"] = [died if isinstance(died, dict) else claim(died)]
    elif dead:
        claims["P570"] = [{"rank": "normal", "mainsnak": {"snaktype": "somevalue"}}]
    if occ:
        claims["P106"] = [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"id": o}}}} for o in occ]
    return {"claims": claims, "sitelinks": sl}


# (SPARQL rows, API entity) per person
PEOPLE = {
    "Q1": (b("Q1", "Viva Veintinueve", "28079", 35, occ="Q10", occ_label="cantante"), entity(wp=29, born=1970)),  # 35 sitelinks, 29 Wikipedias: dropped
    "Q2": (b("Q2", "Viva Treinta y cinco", "28079", 35, occ="Q10", occ_label="cantante"), entity(wp=35, born=1970, eswiki="Viva Treinta y cinco")),
    "Q3": (b("Q3", "Fallecido Seis", "41091", 6, occ="Q11", occ_label="pintor"), entity(wp=6, born=1800, died=1870)),
    "Q4": (b("Q4", "Fallecido Uno", "41091", 3), entity(wp=1, born=1800, died=1870, extra_sites=5)),                 # 8 sitelinks, 1 Wikipedia: dropped
    "Q5": (b("Q5", "Viva Menor", "28079", 80), entity(wp=80, born=2015)),                                         # living minor: dropped
    "Q6": (b("Q6", "Viva Sin Anio", "28079", 80), entity(wp=80)),                                                 # living, no birth year: dropped
    "Q7": (b("Q7", "Q7", "28079", 90), entity(wp=90, born=1900, died=1950)),                                      # no label at all: dropped
    "Q8": (b("Q8", "Muerto Sin Anio", "28079", 40), entity(wp=40, born=1500, dead=True)),                         # deceased, unknown year of death, born long ago
    "Q9": (b("Q9", "Muerto Doble", "28005", 50, occ="Q10", occ_label="cantante"), entity(wp=50, born=1500, died=1560)),
    "Q13": (b("Q13", "Fuera De Lista", "99999", 60), entity(wp=60, born=1900, died=1980)),                        # unknown INE code
    "Q14": (b("Q14", "Siglo", "28079", 60), entity(wp=60, born=claim(1100, 7), died=claim(1200, 7))),             # century precision: no years
    "Q15": (b("Q15", "Decada", "28079", 60), entity(wp=60, born=claim(1850, 8), died=claim(1910, 9))),            # decade birth: no year, year of death kept
    "Q16": (b("Q16", "Vivo Fecha Vaga", "28079", 60), entity(wp=60, born=claim(1900, 7))),                        # living, century precision of birth: dropped
}
ROWS = [r for r, _ in PEOPLE.values()]
APIREC = {q: wp.api_record(e) for q, (_, e) in PEOPLE.items()}


def people_of(rows_via=((ROWS, False),), api=None):
    api = APIREC if api is None else api
    recs = []
    for rows, via in rows_via:
        recs += wp.parse_rows(rows, via)
    out = wp.merge(recs)
    for p in out:
        wp.enrich(p, api[p["qid"]])
    return out


class ParseTest(unittest.TestCase):
    def test_one_record_per_person_and_municipality_with_occupations_collected(self):
        rows = [b("Q9", "Muerto Doble", "28005", 50, occ="Q10", occ_label="cantante"), b("Q9", "Muerto Doble", "28005", 50, occ="Q12", occ_label="writer", occ_lang="en")]
        recs = wp.parse_rows(rows, via=False)
        self.assertEqual(len(recs), 1)
        self.assertEqual(set(recs[0]["occ"]), {"Q10", "Q12"})
        self.assertEqual(wp._wiki_title("https://es.wikipedia.org/wiki/Ra%C3%BAl_(pintor)"), "Raúl_(pintor)")
        self.assertIsNone(wp._wiki_title("https://en.wikipedia.org/wiki/X"))

    def test_wikipedias_count_leaves_out_commons_and_other_projects(self):
        sl = {"eswiki": {}, "enwiki": {}, "be_x_oldwiki": {}, "commonswiki": {}, "specieswiki": {}, "wikidatawiki": {}, "eswikisource": {}, "enwikiquote": {}}
        self.assertEqual(wp.wikipedias(sl), 3)

    def test_rules(self):
        kept = {p["qid"] for p in people_of() if wp.keep_person(p, THIS_YEAR)}
        self.assertEqual(kept, {"Q2", "Q3", "Q8", "Q9", "Q13", "Q15"})
        for gone in ("Q1", "Q4", "Q5", "Q6", "Q7", "Q14", "Q16"):  # Q14: dead, no year at all: shown as living, no birth year
            self.assertNotIn(gone, kept)

    def test_living_threshold_counts_wikipedias_not_all_sitelinks(self):
        p = {p["qid"]: p for p in people_of()}["Q1"]
        self.assertEqual((p["sl_all"], p["sl"]), (35, 29))
        self.assertFalse(wp.keep_person(p, THIS_YEAR))

    def test_years_only_with_year_precision(self):
        by = {p["qid"]: p for p in people_of()}
        self.assertEqual((by["Q14"]["born"], by["Q14"]["died"]), (None, None))
        self.assertEqual((by["Q15"]["born"], by["Q15"]["died"]), (None, 1910))
        self.assertEqual((by["Q3"]["born"], by["Q3"]["died"]), (1800, 1870))
        self.assertTrue(by["Q14"]["dead"])  # a date of death exists, however vague

    def test_inconsistent_years_are_dropped(self):
        a = wp.api_record(entity(wp=5, born=1600, died=1595))
        p = {"born": None, "died": None}
        wp.enrich(p, a)
        self.assertEqual((p["born"], p["died"]), (None, None))
        wp.enrich(p, wp.api_record(entity(wp=5, born=1400, died=1600)))  # 200 years
        self.assertEqual((p["born"], p["died"]), (None, None))

    def test_claim_rank_preferred_and_deprecated(self):
        e = entity(wp=5)
        e["claims"]["P569"] = [claim(1700, rank="deprecated"), claim(1800), claim(1801, rank="preferred")]
        self.assertEqual(wp.api_record(e)["b"], (1801, 11))
        e["claims"]["P569"] = [claim(1700, rank="deprecated")]
        self.assertIsNone(wp.api_record(e)["b"])

    def test_eswiki_title_from_the_api(self):
        self.assertEqual(wp.api_record(entity(wp=3, eswiki="Raúl (pintor)"))["es"], "Raúl_(pintor)")
        self.assertIsNone(wp.api_record(entity(wp=3))["es"])

    def test_direct_birthplace_wins_over_p131_in_the_same_municipality(self):
        r = b("Q2", "Viva Treinta y cinco", "28079", 35)
        via = wp.parse_rows([r], via=True)
        direct = wp.parse_rows([r], via=False)
        self.assertEqual(wp.merge(via + direct)[0]["places"], {"28079": None})
        self.assertEqual(wp.merge(direct + via)[0]["places"], {"28079": None})
        self.assertEqual(wp.merge(via)[0]["via"], "p131")
        self.assertEqual(wp.merge(wp.parse_rows([r], via="p131_2"))[0]["via"], "p131_2")

    def test_most_common_occupation_wins_with_spanish_label_first(self):
        rows = [b(f"Q{100 + i}", f"P{i}", "28079", 9, occ="Q10", occ_label="cantante") for i in range(3)]
        rows += [b("Q99", "Doble", "28079", 9, occ="Q10", occ_label="cantante"),
                 b("Q99", "Doble", "28079", 9, occ="Q12", occ_label="writer", occ_lang="en"),
                 b("Q98", "Solo En", "28079", 9, occ="Q12", occ_label="writer", occ_lang="en"),
                 b("Q97", "Nada", "28079", 9)]
        people = wp.merge(wp.parse_rows(rows, via=False))
        wp.pick_occupations(people)
        occ = {p["qid"]: p["occupation"] for p in people}
        self.assertEqual((occ["Q99"], occ["Q98"], occ["Q97"]), ("cantante", None, None))


class DescriptionOccupationTest(unittest.TestCase):
    def test_description_wins_and_is_trimmed(self):
        self.assertEqual(wp.choose_occupation("pedagogo", "  maestra y pedagoga española "), "maestra y pedagoga española")
        self.assertEqual(wp.choose_occupation(None, "pintor barroco español"), "pintor barroco español")

    def test_useless_descriptions_fall_back_to_the_label(self):
        for d in (None, "", "   ", "persona", "Ser humano", "HUMANO", "humana", "Página de desambiguación", "Wikimedia template"):
            self.assertEqual(wp.choose_occupation("pintor", d), "pintor", d)
        self.assertIsNone(wp.choose_occupation(None, "persona"))

    def test_long_description_is_cut_at_a_separator_with_ellipsis(self):
        d = "escritor, poeta, dramaturgo, periodista y crítico literario español de la generación de posguerra y miembro de la Academia"
        out = wp.choose_occupation(None, d)
        self.assertTrue(out.endswith("…") and len(out) <= wp.DESC_MAX + 1, out)
        self.assertTrue(d.startswith(out[:-1]))
        self.assertNotIn(" de la Acad", out)
        self.assertEqual(wp.clean_description("x" * 120), "x" * wp.DESC_MAX + "…")  # no separator: hard cut

    def test_dates_birthplace_and_wordless_descriptions_fall_back_to_the_label(self):
        for d in ("14.VIII.1824 - 19.VI.1899", "1940 - 2004", "s. XVI", "futbolista nacido en 1990",
                  "San Vicente de Alcántara (Badajoz), 17.II.1905 – Madrid, 2.X.1982. Pintor", "escritora nacida en Toledo"):
            self.assertEqual(wp.choose_occupation("pintor", d), "pintor", d)

    def test_cut_prefers_a_separator_and_never_ends_on_a_stop_word(self):
        out = wp.clean_description("político español redactor del Decreto de Nueva Planta que abolía los fueros aragoneses y valencianos en el siglo")
        self.assertTrue(out.endswith("…"), out)
        for w in ("y", "de", "del", "la", "en", "los"):
            self.assertFalse(out[:-1].endswith(" " + w), out)
        self.assertEqual(wp.clean_description("a" * 80 + " y " + "b" * 18), "a" * 80 + "…")

    def test_description_tripping_privacy_falls_back_to_label(self):
        from pipeline.check import privacy_violations
        private = lambda t: bool(privacy_violations({"o": t}))
        self.assertEqual(wp.choose_occupation("pintor", "pintor 12345678Z", private), "pintor")
        self.assertEqual(wp.choose_occupation("pintor", "pintor barroco", private), "pintor barroco")


class CodesAndOrderTest(unittest.TestCase):
    def test_muni_code(self):
        self.assertEqual([wp.muni_code(c) for c in ("28079", "02034000301", "38", "280", "2803400030")], ["28079", "02034", None, None, None])

    def test_entity_code_goes_to_its_municipality_and_loses_to_a_direct_one(self):
        recs = wp.parse_rows([b("Q30", "Con Entidad", "02034000301", 12), b("Q31", "Provincial", "38", 12),
                              b("Q32", "Doble", "02034000301", 12), b("Q32", "Doble", "02034", 12)], via=False)
        by = {(r["qid"], r["muni"]): r["via"] for r in wp.merge(recs)}
        self.assertEqual(by, {("Q30", "02034"): "entity", ("Q32", "02034"): None})

    def test_person_with_several_municipalities_keeps_all_and_a_primary(self):
        recs = wp.parse_rows([b("Q40", "Dos Lugares", "28079", 50), b("Q40", "Dos Lugares", "28006", 50)], via=False)
        recs += wp.parse_rows([b("Q41", "Via Y Directo", "28079", 50)], via=True)
        recs += wp.parse_rows([b("Q41", "Via Y Directo", "28006", 50)], via=False)
        by = {r["qid"]: r for r in wp.merge(recs)}
        self.assertEqual(by["Q40"]["places"], {"28079": None, "28006": None})
        self.assertEqual(by["Q40"]["muni"], "28006")  # the primary: lowest code
        self.assertEqual(by["Q41"]["places"], {"28079": "p131", "28006": None})
        self.assertEqual((by["Q41"]["muni"], by["Q41"]["via"]), ("28006", None))

    def test_first_statement_with_a_spanish_label_wins_over_frequency(self):
        rows = [b(f"Q{200 + i}", f"P{i}", "28079", 9, occ="Q36180", occ_label="escritor") for i in range(5)]
        rows += [b("Q300", "Picasso", "28079", 9, occ="Q36180", occ_label="escritor"),
                 b("Q300", "Picasso", "28079", 9, occ="Q1028181", occ_label="pintor"),
                 b("Q300", "Picasso", "28079", 9, occ="Q999", occ_label="painter", occ_lang="en")]
        people = wp.merge(wp.parse_rows(rows, via=False))
        wp.pick_occupations(people, {"Q300": ["Q999", "Q1028181", "Q36180"]})
        self.assertEqual({p["qid"]: p["occupation"] for p in people}["Q300"], "pintor")  # Q999 has no Spanish label: skipped


def interim_of(people, **kw):
    return dict({"query_date": "2026-11-28", "min_wikipedias_dead": wp.MIN_WIKIPEDIAS_DEAD, "min_wikipedias_living": wp.MIN_WIKIPEDIAS_LIVING,
                 "people": [{"qid": p["qid"], "muni": p["muni"], "name": p["name"], "born": p["born"], "died": p["died"], "dead": p["dead"],
                             "occupation": p.get("occupation"), "sl": p["sl"], "es": p["es"], "via": p["via"], "places": p["places"]} for p in people]}, **kw)


def dead_person(qid, muni, sl, **kw):
    return dict({"qid": qid, "muni": muni, "name": f"N{qid}", "born": 1800, "died": 1850, "dead": True, "occupation": None, "sl": sl, "es": None,
                 "via": None, "places": {muni: None}}, **kw)


class BuildTest(unittest.TestCase):
    def doc(self):
        extra = b("Q20", "Via Barrio", "28005", 7)
        extra_api = dict(APIREC, Q20=wp.api_record(entity(wp=7, born=1700, died=1760)))
        people = people_of([(ROWS, False), ([extra], True)], extra_api)
        people = [p for p in people if wp.keep_person(p, THIS_YEAR)]
        wp.pick_occupations(people)
        return personajes.build_doc(interim_of(people), SIMPLE_ROWS, this_year=THIS_YEAR)

    def test_document(self):
        doc = self.doc()
        self.assertEqual(set(doc), {"meta", "munis", "provinces", "ccaa", "national"})
        # Q8: deceased with an unknown year of death but born in 1500: certainly dead, kept with no death year
        self.assertEqual(doc["munis"]["28079"][1], ["Q8", "Muerto Sin Anio", 1500, None, None, 40, None])
        self.assertEqual(doc["munis"]["28079"][0], ["Q15", "Decada", None, 1910, None, 60, None])
        self.assertEqual([r[0] for r in doc["munis"]["28079"]], ["Q15", "Q8", "Q2"])
        self.assertEqual([r[0] for r in doc["munis"]["41091"]], ["Q3"])

    def test_counts_and_unknown_code(self):
        c = self.doc()["meta"]["counts"]
        self.assertEqual(c["unknown_code"], 1)
        self.assertEqual(c["via_p131"], 1)
        self.assertEqual(c["living"], 1)
        self.assertEqual(c["municipalities"], 3)

    def test_aggregates_sorted_with_ine_code(self):
        doc = self.doc()
        self.assertEqual([r[0] for r in doc["national"]], ["Q15", "Q9", "Q8", "Q2", "Q20", "Q3"])
        self.assertTrue(all(len(r) == 8 and r[7] in {"28079", "28005", "41091"} for r in doc["national"]))
        self.assertEqual([r[0] for r in doc["provinces"]["28"]], ["Q15", "Q9", "Q8", "Q2", "Q20"])
        self.assertEqual([r[0] for r in doc["ccaa"]["13"]], ["Q15", "Q9", "Q8", "Q2", "Q20"])

    def test_person_born_in_two_municipalities_is_listed_in_both_and_once_in_the_aggregates(self):
        p = dead_person("Q50", "28005", 90, places={"28005": None, "28079": None})
        doc = personajes.build_doc(interim_of([p, dead_person("Q51", "28079", 10)]), SIMPLE_ROWS, this_year=THIS_YEAR)
        self.assertEqual([r[0] for r in doc["munis"]["28005"]], ["Q50"])
        self.assertEqual([r[0] for r in doc["munis"]["28079"]], ["Q50", "Q51"])
        self.assertEqual([(r[0], r[7]) for r in doc["provinces"]["28"]], [("Q50", "28005"), ("Q51", "28079")])
        self.assertEqual([(r[0], r[7]) for r in doc["national"]], [("Q50", "28005"), ("Q51", "28079")])
        self.assertEqual(doc["meta"]["counts"]["people"], 2)
        self.assertEqual(doc["meta"]["counts"]["several_places"], 1)

    def test_rules_are_applied_again_with_the_constants_of_the_source(self):
        living = dead_person("Q60", "28079", 29, born=1970, died=None, dead=False)
        doc = personajes.build_doc(interim_of([living], min_wikipedias_living=1, min_wikipedias_dead=1), SIMPLE_ROWS, this_year=THIS_YEAR)
        self.assertEqual(doc["munis"], {})
        self.assertEqual(doc["meta"]["thresholds"]["living_min_wikipedias"], 30)

    def test_eight_digit_qid_is_not_a_nif(self):
        doc = personajes.build_doc(interim_of([dead_person("Q12345678", "28079", 9)]), SIMPLE_ROWS, this_year=THIS_YEAR)
        self.assertEqual(personajes.privacy_scan(doc), [])

    def test_caps(self):
        many = [dead_person(f"Q{1000 + i}", "28079", 10 + i) for i in range(80)]
        doc = personajes.build_doc(interim_of(many), SIMPLE_ROWS, this_year=THIS_YEAR)
        self.assertEqual((len(doc["munis"]["28079"]), len(doc["provinces"]["28"]), len(doc["ccaa"]["13"]), len(doc["national"])), (10, 15, 15, 50))
        self.assertEqual(doc["munis"]["28079"][0][5], 89)


class CheckTest(unittest.TestCase):
    def good(self):
        return {"meta": {"source": "Wikidata", "license": "CC0 1.0", "note": personajes.NOTE, "counts": {}, "thresholds": dict(personajes.THRESHOLDS)},
                "munis": {f"{i:05d}": [["Q1", "A", 1900, 1950, "x", 9, None]] for i in range(3000)},
                "provinces": {"28": [["Q1", "A", 1900, 1950, "x", 9, None, "28079"]]}, "ccaa": {}, "national": []}

    def run_check(self, doc):
        return personajes.check_doc(doc, 1000, None, THIS_YEAR)

    def fails(self, doc):
        return [m for lvl, m in self.run_check(doc) if lvl == "FAIL"]

    def test_good_passes(self):
        self.assertEqual(self.fails(self.good()), [])

    def test_too_few_municipalities(self):
        d = self.good()
        d["munis"] = dict(list(d["munis"].items())[:100])
        self.assertTrue(any("municipalities with at least one person" in m for m in self.fails(d)))

    def test_living_under_threshold_fails(self):
        d = self.good()
        d["munis"]["00001"] = [["Q2", "Vivo", 1970, None, "x", 29, None]]
        self.assertTrue(any("no living person (no death year) under 30" in m for m in self.fails(d)))

    def test_lowered_thresholds_in_meta_do_not_hide_it(self):
        d = self.good()
        d["meta"]["thresholds"] = {"deceased_min_wikipedias": 1, "living_min_wikipedias": 1, "living_min_age": 18}
        d["munis"]["00001"] = [["Q2", "Vivo", 1970, None, "x", 5, None]]
        f = self.fails(d)
        self.assertTrue(any("no living person (no death year) under 30" in m for m in f))
        self.assertTrue(any("meta.thresholds" in m for m in f))

    def test_certainly_dead_without_death_year_is_not_a_living_one(self):
        d = self.good()
        d["munis"]["00001"] = [["Q2", "Antiguo", 1500, None, "x", 5, None]]
        self.assertEqual(self.fails(d), [])

    def test_living_minor_fails(self):
        d = self.good()
        d["munis"]["00001"] = [["Q2", "Menor", 2015, None, "x", 99, None]]
        self.assertTrue(any("under 18" in m for m in self.fails(d)))

    def test_death_before_birth_fails(self):
        d = self.good()
        d["munis"]["00001"] = [["Q2", "Raro", 1600, 1595, "x", 9, None]]
        self.assertTrue(any("death year before the birth year" in m for m in self.fails(d)))

    def test_extra_field_fails(self):
        d = self.good()
        d["munis"]["00001"] = [["Q2", "A", 1900, 1950, "x", 9, None, "foto.jpg"]]
        self.assertTrue(any("exactly the allowed fields" in m for m in self.fails(d)))

    def test_bad_order_fails(self):
        d = self.good()
        d["munis"]["00001"] = [["Q2", "A", 1900, 1950, "x", 9, None], ["Q3", "B", 1900, 1950, "x", 20, None]]
        self.assertTrue(any("sorted" in m for m in self.fails(d)))


if __name__ == "__main__":
    unittest.main()

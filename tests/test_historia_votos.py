"""Historical votes by province (referendums 1976-2005, Congreso 1977-2023): parsers and checks on INVENTED workbooks."""

import copy
import unittest
from unittest import mock
from datetime import date

from pipeline.build import historia_votos as build
from pipeline.sources import interior_historia_votos as src


def serial(d: date) -> str:
    return str((d - date(1899, 12, 30)).days)


PROV = [f"{i} - Provincia {i}" for i in range(1, 53)]


def ref_rows(votes=(10, 3, 2, 1)):
    head = ["Fecha", "Código Elección", "Tipo Elección", "Descripción", "Consulta", "Pregunta", *PROV, "Totales"]
    rows = [["Referéndum"], ["nota"], head]
    for y, d in src.REFERENDUMS.items():
        si, no, bl, nu = votes
        per = {"Electores": 20, "Votantes": si + no + bl + nu, "Votos a favor": si, "Votos en contra": no, "Votos en blanco": bl, "Votos nulos": nu}
        for desc, v in per.items():
            rows.append([serial(d), "1", "Referéndum", desc, f"Consulta {y}", f"¿Pregunta {y}?", *[str(v)] * 52, str(v * 52)])
    return rows


def cong_rows(only=None):
    """INVENTED Congreso workbook with all 16 elections (same numbers in each). 1986 on carries CERA rows (a breakdown that must be skipped)."""
    head = ["Fecha", "Código Elección", "Tipo Elección", "Descripción", *PROV, "Total Escaños Nacional"]
    tot = [7 if i < 38 else 6 for i in range(52)]  # 38 x 7 + 14 x 6 = 350
    per = {"UNO": [t - 2 for t in tot], "DOS": [2] * 52, "INDEP": [0] * 52, "TINY": [0] * 52}
    rows = [["Elecciones Congreso"], ["nota"], head]
    for eid, dt in src.CONGRESO_DATES.items():
        if only and eid not in only:
            continue
        d = serial(dt)
        # province 01 (index 0): UNO 39 + TINY 1, so TINY has one vote in all Spain (< 1 %) and no seat
        base = [("Electores", 100), ("Electores CER", 98 if dt.year >= 1986 else 100), ("Votantes", 80), ("Votos válidos", 70), ("Votos nulos", 10),
                ("Votos en blanco", 5), ("Votos a candidaturas", 65)]
        for desc, v in base:
            rows.append([d, "2", "Congreso", desc, *[str(v)] * 52, ""])
        if dt.year >= 1986:
            for desc in ("Electores CERA", "Votantes CERA", "Votos válidos CERA"):
                rows.append([d, "2", "Congreso", desc, *["2" if desc == "Electores CERA" else "1"] * 52, ""])
        lists = [("PARTIDO UNO", "UNO", 40), ("PARTIDO DOS - UNION (DOS)", "DOS", 20), ("CANDIDATURA UNO", "INDEP", 3), ("CANDIDATURA DOS", "INDEP", 2), ("PARTIDO MINI", "TINY", 0)]
        for nombre, sig, votos in lists:
            vec = per[sig] if nombre != "CANDIDATURA DOS" else [0] * 52
            vots = [str(votos)] * 52
            if sig == "UNO":
                vots[0] = "39"
            if sig == "TINY":
                vots[0] = "1"
            rows.append([d, "2", "Congreso", f"Votos ({nombre} - {sig})", *vots, ""])
            rows.append([d, "2", "Congreso", f"Escaños ({nombre} - {sig})", *[str(v) for v in vec], str(sum(vec))])
            if dt.year >= 1986 and sig == "UNO":
                rows.append([d, "2", "Congreso", f"Votos CERA ({nombre} - {sig})", *["1"] * 52, ""])
        rows.append([d, "2", "Congreso", "Escaños", *[str(t) for t in tot], ""])
    return rows


class ParserTest(unittest.TestCase):
    def test_referendum_reads_52_provinces_and_totals(self):
        r = src.parse_referendum(ref_rows())
        self.assertEqual(sorted(r), ["1976", "1978", "1986", "2005"])
        self.assertEqual(len(r["1978"]["provincias"]), 52)
        self.assertEqual(r["1978"]["total"]["si"], 10 * 52)
        self.assertEqual(r["2005"]["provincias"]["52"]["nulos"], 1)

    def test_missing_province_fails(self):
        rows = ref_rows()
        rows[2] = [h for h in rows[2] if not h.startswith("52 - ")]
        with self.assertRaisesRegex(src.ParseError, "52 provinces"):
            src.parse_referendum(rows)

    def test_missing_event_fails(self):
        rows = [r for r in ref_rows() if not (len(r) > 4 and r[0] == serial(date(1986, 3, 12)))]
        with self.assertRaisesRegex(src.ParseError, "1986"):
            src.parse_referendum(rows)

    def test_congreso_reads_the_16_elections(self):
        c = src.parse_congreso(cong_rows())
        self.assertEqual(sorted(c), sorted(src.CONGRESO_DATES))
        self.assertEqual(len(c), 16)
        self.assertIn("2019-04", c)
        self.assertEqual(c["2019-11"]["fecha"], "2019-11-10")

    def test_congreso_groups_indep_and_pairs_seats(self):
        c = src.parse_congreso(cong_rows())["1977"]
        self.assertEqual(c["provincias"]["01"]["votos"], {"UNO": 39, "DOS": 20, "INDEP": 5, "TINY": 1})
        self.assertEqual(c["provincias"]["52"]["escanos"], {"UNO": 4, "DOS": 2})
        self.assertEqual(c["partidos"]["UNO"]["nacional_escanos"], 246)
        self.assertEqual(c["partidos"]["INDEP"]["nombre"], src.INDEP_NAME)

    def test_siglas_are_what_follows_the_last_separator_and_cera_rows_are_skipped(self):
        c = src.parse_congreso(cong_rows())["1993"]
        self.assertEqual(c["partidos"]["DOS"]["nombre"], "PARTIDO DOS - UNION (DOS)")
        self.assertEqual(c["provincias"]["01"]["votos"]["UNO"], 39)  # the "Votos CERA" row is not added
        self.assertEqual(c["provincias"]["01"]["censo_cera"], 2)
        self.assertEqual(src.parse_congreso(cong_rows())["1979"]["provincias"]["01"]["censo_cera"], 0)

    def test_missing_election_fails(self):
        with self.assertRaisesRegex(src.ParseError, "Congreso elections"):
            src.parse_congreso(cong_rows(only=["1977", "1979"]))

    def test_votes_row_without_seats_row_fails(self):
        rows = [r for r in cong_rows() if len(r) < 4 or r[3] != "Escaños (PARTIDO DOS - UNION (DOS) - DOS)"]
        with self.assertRaises(src.ParseError):
            src.parse_congreso(rows)


def interim():
    return {"referendums": {y: {**e} for y, e in src.parse_referendum(ref_rows()).items()}, "congreso": src.parse_congreso(cong_rows()),
            "last_modified": {}, "ficha_distribution": src.FICHA_DISTRIBUTION, "ficha_dataset": src.FICHA_DATASET}


FAKE_GRUPOS = {"grupos": {g: {"nombre": g.upper(), "siglas_corta": g.upper()} for g in ("uno", "dos", "indep", "otros")},
               "elecciones": {eid: {"UNO": "uno", "DOS": "dos", "INDEP": "indep", "TINY": "otros"} for eid in src.CONGRESO_DATES}}


class BuildTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(build, "load_grupos", lambda: copy.deepcopy(FAKE_GRUPOS))
        p.start()
        self.addCleanup(p.stop)
        # the invented data has no gaps: the real workbook's known gaps would be flagged as a difference
        p = mock.patch.dict(build.SOURCE_GAPS, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def test_valid_doc_passes_every_rule(self):
        im = interim()
        doc = build.build_doc(im)
        self.assertEqual([m for ok, m in build.rules(doc, im) if not ok], [])
        self.assertEqual(sorted(doc["congreso"]), sorted(src.CONGRESO_DATES))
        e = doc["congreso"]["2019-04"]
        self.assertEqual([p["siglas"] for p in e["partidos"]], ["UNO", "DOS", "INDEP", "otros"])  # TINY (no seat, < 1 %) folded into otros, last
        self.assertEqual(e["provincias"]["01"]["votos"], {"UNO": 39, "DOS": 20, "INDEP": 5, "otros": 1})
        self.assertEqual(e["total"]["votos"]["otros"], 1)
        self.assertNotIn("TINY", e["total"]["votos"])
        self.assertEqual(e["total"]["escanos"], {"UNO": 246, "DOS": 104})

    def failing(self, mutate):
        im = interim()
        doc = build.build_doc(im)
        mutate(doc)
        return [m for ok, m in build.rules(doc, im) if not ok]

    def test_missing_province_is_flagged(self):
        self.assertTrue(any("52 provinces" in m for m in self.failing(lambda d: d["referendums"]["1976"]["provincias"].pop("51"))))

    def test_province_sum_not_matching_total_is_flagged(self):
        self.assertTrue(any("national totals" in m for m in self.failing(lambda d: d["referendums"]["1978"]["total"].update(si=1))))

    def test_seats_not_350_is_flagged(self):
        def drop(d):
            d["congreso"]["1996"]["provincias"]["01"]["escanos"]["UNO"] = 3
        self.assertTrue(any("seats sum" in m or "national column" in m for m in self.failing(drop)))

    def test_congreso_total_not_matching_provinces_is_flagged(self):
        self.assertTrue(any("total censo" in m for m in self.failing(lambda d: d["congreso"]["1996"]["total"].update(censo=d["congreso"]["1996"]["total"]["censo"] + 1000))))
        self.assertTrue(any("total votes and seats" in m for m in self.failing(lambda d: d["congreso"]["1996"]["total"]["votos"].update(UNO=d["congreso"]["1996"]["total"]["votos"]["UNO"] * 2))))

    def test_every_election_is_checked(self):
        self.assertTrue(any("congreso 2023: seats sum" in m for m in self.failing(lambda d: d["congreso"]["2023"]["provincias"]["01"]["escanos"].update(UNO=3))))
        self.assertTrue(any("congreso 1979: the 52 provinces" in m for m in self.failing(lambda d: d["congreso"]["1979"]["provincias"].pop("52"))))
        self.assertTrue(any("congreso: exactly" in m for m in self.failing(lambda d: d["congreso"].pop("2019-11"))))

    def test_voters_must_equal_valid_plus_null(self):
        self.assertTrue(any("voters = valid + null" in m for m in self.failing(lambda d: d["congreso"]["2004"]["provincias"]["03"].update(nulos=11))))

    def test_party_order_by_votes_and_otros_last(self):
        def swap(d):
            p = d["congreso"]["2008"]["partidos"]
            p[0], p[1] = p[1], p[0]
        self.assertTrue(any("order of national votes" in m for m in self.failing(swap)))

    def test_valid_votes_gap_is_flagged_unless_known(self):
        gap = lambda d: d["congreso"]["2011"]["provincias"]["03"].update(validos=71, votantes=81)  # noqa: E731
        self.assertTrue(any("valid votes = votes" in m for m in self.failing(gap)))
        with mock.patch.dict(build.SOURCE_GAPS, {("2011", "03"): 1}):
            self.assertFalse(any("valid votes = votes" in m for m in self.failing(gap)))

    def test_otros_with_a_seat_is_flagged(self):
        def seat(d):
            d["congreso"]["2015"]["total"]["escanos"]["otros"] = 1
        self.assertTrue(self.failing(seat))

    def test_meta_licence_and_origin_are_required(self):
        self.assertTrue(any(m.startswith("meta:") for m in self.failing(lambda d: d["meta"].pop("licencia"))))
        self.assertTrue(any(m.startswith("meta:") for m in self.failing(lambda d: d["meta"].update(origen=" "))))

    def test_participation_over_100_is_flagged(self):
        def over(d):
            d["referendums"]["2005"]["provincias"]["01"]["censo"] = 1
        self.assertTrue(any("participation" in m for m in self.failing(over)))

    def test_no_person_like_keys(self):
        doc = build.build_doc(interim())
        self.assertEqual(build.privacy_violations(doc), [])


if __name__ == "__main__":
    unittest.main()


class GruposTest(unittest.TestCase):
    """The identity map data/historia/congreso_grupos.yaml against the real interim workbook and the public seat totals (oracle)."""

    def setUp(self):
        p = mock.patch.dict(build.SOURCE_GAPS, clear=False)
        p.start()
        self.addCleanup(p.stop)

    def test_unmapped_siglas_fail_the_build(self):
        g = copy.deepcopy(FAKE_GRUPOS)
        del g["elecciones"]["1996"]["DOS"]
        with self.assertRaisesRegex(ValueError, "without a group"):
            build.build_doc(interim(), g)

    def test_undefined_group_fails_the_build(self):
        g = copy.deepcopy(FAKE_GRUPOS)
        del g["grupos"]["dos"]
        with self.assertRaisesRegex(ValueError, "not defined"):
            build.build_doc(interim(), g)

    def test_groups_votes_seats_and_winner(self):
        with mock.patch.dict(build.SOURCE_GAPS, clear=True):
            doc = build.build_doc(interim(), FAKE_GRUPOS)
        e = doc["congreso"]["2019-04"]
        self.assertEqual([x["id"] for x in e["grupos"]], ["uno", "dos", "indep", "otros"])
        self.assertTrue(all(p["gana"] == "uno" for p in e["provincias"].values()))
        self.assertEqual({q["siglas"]: q["grupo"] for q in e["partidos"]}, {"UNO": "uno", "DOS": "dos", "INDEP": "indep", "otros": "otros"})

    def test_a_family_list_that_is_folded_still_counts_for_its_group(self):
        g = copy.deepcopy(FAKE_GRUPOS)
        g["elecciones"]["2000"]["TINY"] = "dos"
        with mock.patch.dict(build.SOURCE_GAPS, clear=True):
            doc = build.build_doc(interim(), g)
        e = doc["congreso"]["2000"]
        self.assertEqual(sum(x["votos"] for x in e["grupos"]), sum(e["total"]["votos"].values()))
        self.assertEqual(next(x["votos"] for x in e["grupos"] if x["id"] == "dos"), e["total"]["votos"]["DOS"] + 1)

    def test_real_map_covers_every_siglas_and_matches_the_public_seats(self):
        from pipeline.core.paths import INTERIM
        if not (INTERIM / "interior_historia_votos.json").exists():
            self.skipTest("interim interior_historia_votos not built")
        im = build.load_interim("interior_historia_votos")
        doc = build.build_doc(im)
        self.assertEqual([m for ok, m in build.rules(doc, im) + build.oracle_rules(doc) if not ok], [])
        self.assertEqual(sorted(build.ORACLE), sorted(src.CONGRESO_DATES))
        # no ideological bloc: the groups of one election never hold two organisations listed as separate groups in the oracle
        self.assertTrue(all(sum(x["escanos"] for x in e["grupos"]) == 350 for e in doc["congreso"].values()))

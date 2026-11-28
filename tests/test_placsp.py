"""PLACSP source: scope, single-bid filter, negotiated lots and "aggregates only", on SYNTHETIC entries (invented names, ids)."""

import io
import json
from pathlib import Path
import unittest
from collections import Counter
import xml.etree.ElementTree as ET

from pipeline.sources import placsp

TOWN = "L01280796"  # a town hall: L01 + INE 28079 + check character
NS = ('xmlns="http://www.w3.org/2005/Atom" xmlns:cbc="urn:cbc" xmlns:cac="urn:cac" '
      'xmlns:cac-place-ext="urn:place"')
WINNER_NAME = "Empresa Ganadora Inventada Unica SL"
WINNER_ID = "B99999999"
TITLE = "Titulo de obra inventado unico"

RESOLVER = placsp.Resolver(by_code={"LA0099999": "28079"}, by_nif={"P0801900X": "08019"})


def entry_xml(eid, updated, dir3=TOWN, nif_body="P2807900B", folder="F1", results=(), proc="1", system="0", chain=(),
              ptype="3"):
    """results: (code, date, offers, lot, amount). chain: DIR3 codes ("" = a chain body without id), nearest first."""
    res = ""
    for code, date, offers, lot, amount in results:
        res += (f"<cac:TenderResult><cbc:ResultCode>{code}</cbc:ResultCode><cbc:AwardDate>{date}</cbc:AwardDate>"
                f"<cbc:ReceivedTenderQuantity>{offers}</cbc:ReceivedTenderQuantity><cac:WinningParty>"
                f'<cac:PartyIdentification><cbc:ID schemeName="NIF">{WINNER_ID}</cbc:ID></cac:PartyIdentification>'
                f"<cac:PartyName><cbc:Name>{WINNER_NAME}</cbc:Name></cac:PartyName></cac:WinningParty>"
                f"<cac:AwardedTenderedProject><cbc:ProcurementProjectLotID>{lot}</cbc:ProcurementProjectLotID>"
                f"<cac:LegalMonetaryTotal><cbc:TaxExclusiveAmount>{amount}</cbc:TaxExclusiveAmount></cac:LegalMonetaryTotal>"
                f"</cac:AwardedTenderedProject></cac:TenderResult>")
    ids = (f'<cac:PartyIdentification><cbc:ID schemeName="DIR3">{dir3}</cbc:ID></cac:PartyIdentification>' if dir3 else "")
    ids += f'<cac:PartyIdentification><cbc:ID schemeName="NIF">{nif_body}</cbc:ID></cac:PartyIdentification>'
    parents = ""
    for c in reversed(chain):
        pid = f'<cac:PartyIdentification><cbc:ID schemeName="DIR3">{c}</cbc:ID></cac:PartyIdentification>' if c else ""
        parents = f"<cac-place-ext:ParentLocatedParty>{pid}<cac:PartyName><cbc:Name>Cuerpo</cbc:Name></cac:PartyName>{parents}</cac-place-ext:ParentLocatedParty>"
    return (f'<entry {NS}><id>{eid}</id><updated>{updated}</updated><link href="https://example.org/{eid}"/>'
            f"<cac-place-ext:ContractFolderStatus><cbc:ContractFolderID>{folder}</cbc:ContractFolderID>"
            f"<cac-place-ext:LocatedContractingParty><cac:Party>{ids}<cac:PartyName><cbc:Name>Ayuntamiento de Prueba"
            f"</cbc:Name></cac:PartyName></cac:Party>{parents}</cac-place-ext:LocatedContractingParty>"
            f"<cac:ProcurementProject><cbc:Name>{TITLE}</cbc:Name><cbc:TypeCode>{ptype}</cbc:TypeCode>"
            f"</cac:ProcurementProject>{res}"
            f"<cac:TenderingProcess><cbc:ProcedureCode>{proc}</cbc:ProcedureCode>"
            f"<cbc:ContractingSystemCode>{system}</cbc:ContractingSystemCode></cac:TenderingProcess>"
            f"</cac-place-ext:ContractFolderStatus></entry>")


def parse(xml, resolver=RESOLVER):
    return placsp.parse_entry(ET.parse(io.StringIO(xml)).getroot(), resolver)


def lot(offers=1, amount=100, lot_id="1", date="2025-04-01", code="9"):
    return (code, date, offers, lot_id, amount)


class ResolverTest(unittest.TestCase):
    def test_own_dir3(self):
        self.assertEqual(RESOLVER.resolve(TOWN, [], ""), ("28079", "own"))

    def test_chain_any_level(self):
        for chain in (["L01010014"], ["LA0000001", "L01010014"], ["", "LA0000001", "L01010014", "LA0000002"]):
            self.assertEqual(RESOLVER.resolve("", chain, "Q0000000J"), ("01001", "chain"), chain)

    def test_official_tables(self):
        self.assertEqual(RESOLVER.resolve("LA0099999", [], ""), ("28079", "dir3"))
        self.assertEqual(RESOLVER.resolve("", [], "P0801900X"), ("08019", "nif"))

    def test_own_beats_chain_beats_tables(self):
        self.assertEqual(RESOLVER.resolve(TOWN, ["L01010014"], "P0801900X")[1], "own")
        self.assertEqual(RESOLVER.resolve("LA0099999", ["L01010014"], "P0801900X")[1], "chain")
        self.assertEqual(RESOLVER.resolve("LA0099999", [], "P0801900X")[1], "dir3")

    def test_no_guessing(self):
        # a company chain without any DIR3, a NIF that is not in the table, a non town-hall DIR3
        self.assertIsNone(RESOLVER.resolve("LA0000007", ["", ""], "A99000001"))
        self.assertIsNone(RESOLVER.resolve("L02000012", [], "P1200000F"))
        self.assertIsNone(RESOLVER.resolve("", [], ""))

    def test_parse_entry_uses_chain_and_nif(self):
        org = parse(entry_xml("o", "2025-05-01T10:00:00+02:00", dir3="", nif_body="P7807907F", chain=["", "L01280796"],
                              results=[lot()]))
        self.assertEqual((org["ine"], org["via"]), ("28079", "chain"))
        cat = parse(entry_xml("c", "2025-05-01T10:00:00+02:00", dir3="", nif_body="P0801900X", results=[lot()]))
        self.assertEqual((cat["ine"], cat["via"]), ("08019", "nif"))
        company = parse(entry_xml("m", "2025-05-01T10:00:00+02:00", dir3="LA0000007", nif_body="A99000001", chain=["", ""],
                                  results=[lot()]))
        self.assertIsNone(company["ine"])


class PlatformIdTest(unittest.TestCase):
    def party(self, scheme, value):
        xml = (f'<cac:Party {NS}><cac:PartyIdentification><cbc:ID schemeName="{scheme}">{value}</cbc:ID></cac:PartyIdentification></cac:Party>')
        return placsp.party_ids(ET.parse(io.StringIO(xml)).getroot())

    def test_navarra_style_id_is_a_nif_basque_style_is_not(self):
        self.assertEqual(self.party("ID_OC_PLAT", "P0801900X"), ("", "P0801900X"))
        self.assertEqual(self.party("ID_OC_PLAT", "24446_25084_25090"), ("", ""))
        self.assertEqual(self.party("ID_OC_PLAT", "282799"), ("", ""))


class AggregateTest(unittest.TestCase):
    def run_all(self, xmls, known=("28079", "08019")):
        coll = placsp.Collector()
        for x in xmls:
            coll.add_entry(parse(x))
        return coll, placsp.aggregate(coll.records.values(), dict(Counter(coll.p_ids.values())),
                                      set(known), {"entries_read": coll.entries_read})

    def test_totals_and_other_year(self):
        e = entry_xml("e1", "2025-05-01T10:00:00+02:00", results=[
            lot(1, 1000, "1"), lot(3, 500, "2", code="8"), lot(2, 9999, "3", date="2024-12-31"), lot(0, 7, "4", code="3")])
        _, (munis, stats) = self.run_all([e])
        m = munis["28079"]
        self.assertEqual((m["tenders"], m["lots"], m["amount_eur"]), (1, 2, 1500.0))
        self.assertEqual((m["lots_with_offers"], m["lots_single_bid_all"], m["lots_competitive"], m["lots_single_bid"]), (2, 1, 2, 1))
        self.assertEqual(stats["lots_awarded_other_year_ignored"], 1)
        self.assertEqual(stats["result_codes"], {"3": 1, "8": 1, "9": 2})

    def test_single_bid_denominator_excludes_framework_dps_and_others(self):
        """Fix 1: procedures 7, 11, 12, 3, 999, 100 and contracting systems 3 and 4 are not in the single-bid denominator."""
        def e(i, proc, system="0"):
            return entry_xml(f"e{i}", "2025-05-01T10:00:00+02:00", folder=f"F{i}", proc=proc, system=system,
                             results=[lot(1, 10, "1")])
        competitive = [e(i, p) for i, p in enumerate(("1", "2", "4", "5", "8", "9", "10", "13"))]
        excluded = [e(20 + i, p) for i, p in enumerate(("7", "11", "12", "3", "999", "100", "", "6"))]
        excluded += [e(40, "1", "3"), e(41, "9", "4")]
        _, (munis, stats) = self.run_all(competitive + excluded)
        m = munis["28079"]
        self.assertEqual((m["lots"], m["lots_competitive"], m["lots_single_bid"]), (18, 8, 8))
        self.assertEqual(m["lots_single_bid_all"], 18)  # the unfiltered count is what the artefact looked like
        self.assertEqual(stats["single_bid_excluded_lots"], {"procedure": 8, "system": 2, "no_offers": 0})
        self.assertTrue(placsp.is_competitive("1", "1") and placsp.is_competitive("9", "2"))
        self.assertFalse(placsp.is_competitive("1", "3") or placsp.is_competitive("12", "0"))

    def test_lots_without_offer_count_are_not_in_the_denominator(self):
        e = entry_xml("e1", "2025-05-01T10:00:00+02:00", results=[lot("", 10, "1"), lot(1, 10, "2"), lot(4, 10, "3")])
        _, (munis, stats) = self.run_all([e])
        m = munis["28079"]
        self.assertEqual((m["lots"], m["lots_competitive"], m["lots_single_bid"]), (3, 2, 1))
        self.assertEqual(stats["single_bid_excluded_lots"]["no_offers"], 1)

    def test_negotiated_is_its_own_count(self):
        a = entry_xml("a", "2025-05-01T10:00:00+02:00", folder="A", proc="3", results=[lot(1, 40, "1"), lot(1, 60, "2")])
        b = entry_xml("b", "2025-05-01T10:00:00+02:00", folder="B", proc="1", results=[lot(2, 900, "1")])
        _, (munis, _) = self.run_all([a, b])
        m = munis["28079"]
        self.assertEqual((m["lots"], m["lots_negotiated"], m["amount_negotiated_eur"], m["lots_competitive"]), (3, 2, 100.0, 1))

    def test_lot_counted_once(self):
        # the same lot named by two awards (two firms): one lot, the last amount; a lot-less pair is one lot too
        e = entry_xml("e1", "2025-05-01T10:00:00+02:00", results=[lot(2, 100, "1"), lot(2, 300, "1"), lot(1, 5, ""), lot(1, 7, "")])
        _, (munis, _) = self.run_all([e])
        self.assertEqual((munis["28079"]["lots"], munis["28079"]["amount_eur"]), (2, 307.0))

    def test_company_or_foundation_nif_is_never_a_town_hall_on_any_route(self):
        r = placsp.Resolver(by_code={"LA0099999": "28079"}, by_nif={"A2800001B": "28079"})
        self.assertIsNone(r.resolve(TOWN, [], "A2800001B"))            # own DIR3 but a company NIF
        self.assertIsNone(r.resolve("", [TOWN], "B2800002C"))          # chain
        self.assertIsNone(r.resolve("LA0099999", [], "G2800003D"))     # dir3 code
        self.assertEqual(r.resolve(TOWN, [], "P2807900B"), ("28079", "own"))
        self.assertEqual(r.resolve(TOWN, [], ""), ("28079", "own"))

    def test_last_row_wins_but_an_awarded_zero_row_keeps_the_earlier_awarded_amount(self):
        rows = [("1", {"code": "9", "year": 2025, "offers": 3, "amount": 500.0}),
                ("1", {"code": "8", "year": 2025, "offers": None, "amount": 0.0}),
                ("2", {"code": "9", "year": 2025, "offers": 1, "amount": 10.0}),
                ("2", {"code": "8", "year": 2025, "offers": 1, "amount": 30.0}),   # two non-zero: the last
                ("3", {"code": "9", "year": 2024, "offers": 1, "amount": 70.0}),
                ("3", {"code": "8", "year": 2025, "offers": 1, "amount": 0.0}),    # other year: no donor
                ("4", {"code": "9", "year": 2025, "offers": 1, "amount": 80.0}),
                ("4", {"code": "3", "year": 2025, "offers": 1, "amount": 0.0})]    # last row not awarded: stays
        out = placsp.lot_results(rows)
        self.assertEqual([(x["code"], x["amount"], x["offers"]) for x in out],
                         [("8", 500.0, 3), ("8", 30.0, 1), ("8", 0.0, 1), ("3", 0.0, 1)])

    def test_lot_with_formalised_then_awarded_zero_row_keeps_its_amount(self):
        e = entry_xml("e1", "2025-05-01T10:00:00+02:00", results=[lot(2, 47200000, "5", code="9"), lot(2, 0, "5", code="8")])
        self.assertEqual([x["amount"] for x in parse(e)["results"]], [47200000.0])

    def test_scope_tiers_in_by_via(self):
        own = entry_xml("o", "2025-05-01T10:00:00+02:00", folder="1", results=[lot(1, 10)])
        dist = entry_xml("d", "2025-05-01T10:00:00+02:00", folder="1", dir3="", nif_body="P7807907F", chain=["", TOWN], results=[lot(1, 20)])
        cat = entry_xml("c", "2025-05-01T10:00:00+02:00", folder="1", dir3="", nif_body="P0801900X", results=[lot(1, 40)])
        _, (munis, stats) = self.run_all([own, dist, cat])
        self.assertEqual(set(munis["28079"]["by_via"]), {"own", "chain"})
        self.assertEqual(munis["28079"]["lots"], 2)  # same ContractFolderID "1" but different bodies: NOT merged
        self.assertEqual(munis["08019"]["by_via"]["nif"]["lots"], 1)
        self.assertEqual(stats["lots_by_via"], {"own": 1, "chain": 1, "dir3": 0, "nif": 1})
        self.assertEqual(stats["cross_platform_duplicates"], 0)

    def test_latest_version_wins(self):
        old = entry_xml("e1", "2025-05-01T10:00:00+02:00", results=[lot(1, 100)])
        new = entry_xml("e1", "2025-06-01T10:00:00+02:00", results=[lot(2, 200)])
        for order in ((old, new), (new, old)):
            _, (munis, _) = self.run_all(order)
            self.assertEqual(munis["28079"]["amount_eur"], 200.0)

    def test_deleted_entry(self):
        coll = placsp.Collector()
        coll.add_entry(parse(entry_xml("e1", "2025-05-01T10:00:00+02:00", results=[lot()])))
        coll.add_deleted("e1", "2025-06-01T00:00:00+02:00")
        self.assertEqual(len(coll.records), 0)
        self.assertEqual(len(coll.seen) - len(coll.tomb), 0)

    def test_unmatched_p_and_unknown_ine_and_foreign_bodies(self):
        p = entry_xml("p1", "2025-05-01T10:00:00+02:00", dir3="", nif_body="P0800000A")
        other = entry_xml("o1", "2025-05-01T10:00:00+02:00", dir3="E05024001")
        unk = entry_xml("u1", "2025-05-01T10:00:00+02:00", dir3="L01999990", results=[lot(1, 10)])
        coll, (munis, stats) = self.run_all([p, other, unk])
        self.assertEqual((stats["unmatched_p"], stats["unmatched_p_by_province"]), (1, {"08": 1}))
        self.assertEqual(stats["ine_unknown"], ["99999"])
        self.assertEqual(munis, {})
        self.assertEqual(stats["bodies_placed"], 1)
        self.assertEqual(stats["lots_awarded_2025"], 1)

    def test_cross_platform_duplicate(self):
        a = entry_xml("a", "2025-05-01T10:00:00+02:00", folder="F9", results=[lot(1, 100)])
        b = entry_xml("b", "2025-06-01T10:00:00+02:00", folder="F9", results=[lot(1, 300)])
        _, (munis, stats) = self.run_all([a, b])
        self.assertEqual(stats["cross_platform_duplicates"], 1)
        self.assertEqual(munis["28079"]["amount_eur"], 300.0)

    def test_pick_members_spread(self):
        names = [f"{i}.atom" for i in range(100)]
        self.assertEqual(len(placsp.pick_members(names, 10)), 10)
        self.assertEqual(placsp.pick_members(names, 10)[:3], ["0.atom", "10.atom", "20.atom"])
        self.assertEqual(len(placsp.pick_members(names, None)), 100)


class AggregatesOnlyTest(unittest.TestCase):
    """Fix 5: nothing about winners, titles, bodies or links is read, kept or written."""

    def test_parsed_entry_has_no_winner_title_or_link(self):
        r = parse(entry_xml("e1", "2025-05-01T10:00:00+02:00", results=[lot()]))
        blob = repr(r)
        for secret in (WINNER_NAME, WINNER_ID, TITLE, "example.org", "Ayuntamiento de Prueba", "P2807900B"):
            self.assertNotIn(secret, blob)
        self.assertEqual(set(r["results"][0]), {"code", "year", "offers", "amount"})

    def test_interim_output_is_numbers_and_municipality_codes_only(self):
        coll = placsp.Collector()
        coll.add_entry(parse(entry_xml("e1", "2025-05-01T10:00:00+02:00", results=[lot(1, 1000, "1"), lot(3, 500, "2")])))
        munis, stats = placsp.aggregate(coll.records.values(), {}, {"28079"}, {"entries_read": 1})
        blob = json.dumps([munis, stats])
        for secret in (WINNER_NAME, WINNER_ID, TITLE, "example.org", "Ayuntamiento de Prueba", "P2807900B"):
            self.assertNotIn(secret, blob)

        def strings(o, path=""):
            if isinstance(o, dict):
                for k, v in o.items():
                    yield f"{path}/{k}", k  # keys are strings too
                    yield from strings(v, f"{path}/{k}")
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    yield from strings(v, f"{path}[{i}]")
            elif isinstance(o, str):
                yield path, o

        allowed_keys = {"tenders", "lots", "amount_eur", "lots_with_offers", "lots_single_bid_all", "lots_competitive",
                        "lots_single_bid", "lots_negotiated", "amount_negotiated_eur", "by_via", *placsp.VIAS}
        for code, m in munis.items():
            self.assertRegex(code, r"^\d{5}$")
            self.assertLessEqual(set(m), allowed_keys)
            for k, v in m.items():
                if k != "by_via":
                    self.assertIsInstance(v, (int, float))
                else:
                    for via in v.values():
                        self.assertEqual(set(via), {"lots", "amount_eur", "lots_competitive", "lots_single_bid"})
        self.assertEqual([p for p, s in strings(munis) if not p.split("/")[-1] in allowed_keys and not s.isdigit()], [])

    def test_no_winner_code_left_in_the_source(self):
        src = Path(placsp.__file__).read_text(encoding="utf8")
        for word in ("WinningParty", "publishable_winner", "winner_nif", "safe_title", "\"top\""):
            self.assertNotIn(word, src, word)


if __name__ == "__main__":
    unittest.main()

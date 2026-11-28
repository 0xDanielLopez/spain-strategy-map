"""DIR3 local units: only the official NIF/code -> town hall link is kept (synthetic rows, invented NIFs)."""

import unittest

from pipeline.sources import dir3_eell

HEADER = {"B": "C_ID_UD_ORGANICA", "E": "C_ID_TIPO_ENT_PUBLICA", "K": "C_ID_DEP_UD_PRINCIPAL", "R": "NIF_CIF"}
KNOWN = {"28079", "08019", "01001"}


def row(code, typ, root, nif, contact="alguien@example.org", name="Unidad Inventada"):
    return {"B": code, "C": name, "E": typ, "K": root, "R": nif, "S": contact}


class ParseUnitsTest(unittest.TestCase):
    def parse(self, rows, known=KNOWN):
        return dir3_eell.parse_units([HEADER, *rows], known)

    def test_town_hall_and_its_units_and_organismos(self):
        out = self.parse([
            row("L01280796", "AY", "L01280796", "P2807900B"),
            row("LA0000001", "AY", "L01280796", "P2807900B"),                # internal unit, same NIF
            row("LA0000002", "OA", "L01280796", "Q2800000A"),                # organismo autonomo, own NIF
            row("L01080193", "AY", "L01080193", "P0801900X"),
        ])
        self.assertEqual(out["by_nif"], {"P2807900B": "28079", "Q2800000A": "28079", "P0801900X": "08019"})
        self.assertEqual(out["by_code"]["LA0000002"], "28079")
        self.assertEqual(out["stats"]["municipalities_with_nif"], 2)

    def test_companies_consortia_and_minor_entities_are_not_kept(self):
        out = self.parse([row("LA0000003", "SM", "L01280796", "A28000000X"), row("LA0000004", "CS", "L01280796", "P2800000X"),
                          row("LA0000005", "EM", "L01280796", "P2800001X")])
        self.assertEqual((out["by_nif"], out["by_code"]), ({}, {}))
        self.assertEqual(out["stats"]["units_other_type_skipped"], 3)

    def test_companies_and_foundations_filed_as_ay_or_oa_are_dropped_by_nif_letter(self):
        out = self.parse([
            row("LA0000020", "AY", "L01280796", "A2800001B"),   # sociedad anonima filed as AY
            row("LA0000021", "OA", "L01280796", "B2800002C"),   # sociedad limitada filed as OA
            row("LA0000022", "AY", "L01280796", "G2800003D"),   # foundation
            row("LA0000023", "OA", "L01280796", "Q2800005A"),    # real organismo autonomo
            row("LA0000024", "AY", "L01280796", ""),             # unit without NIF: kept by code
        ])
        self.assertEqual(out["by_nif"], {"Q2800005A": "28079"})
        self.assertEqual(sorted(out["by_code"]), ["LA0000023", "LA0000024"])
        self.assertEqual(out["stats"]["units_private_form_skipped"], 3)

    def test_units_of_other_levels_are_ignored(self):
        out = self.parse([row("L02000012", "DP", "L02000012", "P1200000F"), row("LA0000006", "AY", "L04120012", "P1200001F")])
        self.assertEqual((out["by_nif"], out["by_code"]), ({}, {}))

    def test_ambiguous_nif_is_dropped_never_guessed(self):
        out = self.parse([row("LA0000007", "OA", "L01280796", "Q2800002A"), row("LA0000008", "OA", "L01080193", "Q2800002A")])
        self.assertEqual(out["by_nif"], {})
        self.assertEqual(out["stats"]["nifs_ambiguous_dropped"], 1)

    def test_unknown_ine_and_malformed_nif(self):
        out = self.parse([row("LA0000009", "OA", "L01999990", "Q2800003A"), row("LA0000010", "OA", "L01280796", "sin nif")])
        self.assertEqual(out["by_nif"], {})
        self.assertEqual(out["stats"]["units_unknown_ine"], 1)

    def test_no_contacts_or_names_in_output(self):
        out = self.parse([row("LA0000011", "OA", "L01280796", "Q2800004A", contact="persona@example.org", name="Nombre Unico Inventado")])
        blob = repr(out)
        self.assertNotIn("example.org", blob)
        self.assertNotIn("Nombre Unico", blob)

    def test_header_must_be_the_expected_one(self):
        with self.assertRaises(ValueError):
            dir3_eell.parse_units([{**HEADER, "R": "OTRA_COSA"}], KNOWN)
        with self.assertRaises(ValueError):
            dir3_eell.parse_units([row("L01280796", "AY", "L01280796", "P2807900B")], KNOWN)  # no header row at all


if __name__ == "__main__":
    unittest.main()

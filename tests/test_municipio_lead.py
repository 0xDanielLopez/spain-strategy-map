"""municipio.html with a valid #i=<indicator> shows that indicator first in the ficha and moves focus to it (source-level)."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "simple" / "simple.js").read_text(encoding="utf-8")
HTML = (WEB / "municipio.html").read_text(encoding="utf-8")


class MunicipioLeadTest(unittest.TestCase):
    def test_lead_key_only_from_valid_indicator(self):
        self.assertIn("leadKey = h.i && IND_BY[h.i] ? h.i : null", JS)

    def test_lead_goes_first_and_not_duplicated(self):
        self.assertIn("SHOWN = leadKey ? [leadKey, ...MEASURES.filter((k) => k !== leadKey)] : MEASURES", JS)
        self.assertIn("IND.filter((i) => !SHOWN.includes(i.key))", JS)
        self.assertNotIn("!MEASURES.includes(i.key)", JS)

    def test_lead_is_focusable_and_focused(self):
        self.assertIn('id="lead-measure" tabindex="-1"', JS)
        self.assertIn("$('lead-measure')", JS)
        self.assertRegex(JS, r"el\.focus\(\)")

    def test_script_version_bumped(self):
        self.assertIn("simple/simple.js?v=29&", HTML)


if __name__ == "__main__":
    unittest.main()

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

    def test_more_and_facts_load_lazily(self):
        self.assertIn("const moreP = fetch(dataURL('../data/simple_more.json'))", JS)
        self.assertIn("current.fillMore()", JS)
        self.assertIn("leadWaitsMore", JS)
        self.assertIn("new IntersectionObserver", JS)
        self.assertIn("rootMargin: '800px 0px'", JS)
        self.assertIn("FACT_LEAD", JS)
        # #facts carries `hidden` (display:none) and never intersects: the observer must watch another element
        self.assertIn('id="facts" aria-labelledby="fh" hidden', JS)
        self.assertNotIn("io.observe($('facts'))", JS)
        self.assertIn("io.observe(root.querySelector('.lower'))", JS)

    def test_script_version_bumped(self):
        self.assertIn("simple/simple.js?v=32&", HTML)


if __name__ == "__main__":
    unittest.main()

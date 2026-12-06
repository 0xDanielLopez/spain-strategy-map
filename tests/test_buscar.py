"""buscar.json: the projection of simple.json, the committed file in sync with it, and the ranking of web/simple/search.js."""
import json
import re
import unicodedata
import unittest
from pathlib import Path

from pipeline.build import buscar

WEB = Path(__file__).resolve().parent.parent / "web"
FIXTURE = {
    "provinces": [{"code": "41", "name": "Sevilla", "x": 1}, {"code": "28", "name": "Madrid"}],
    "munis": {"cols": ["code", "name", "province", "ccaa", "population", "income"],
              "rows": [["41091", "Sevilla", "41", "01", 700002, 15925], ["28079", "Madrid", "28", "13", None, 1]]},
}
ART_RE = re.compile(r"^(?:a|o|os|as|el|la|los|las|l'|les|es|sa)(?: |(?<=l')(?=.))")


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()


def rank(name, nq):
    n = norm(name)
    alt = ""
    m = re.match(r"^(.*) \((.+)\)$", name)
    if m:
        alt = norm(m.group(2) + " " + m.group(1))
    if n == nq:
        return 0
    for part in n.split(" / "):
        if part == nq or ART_RE.sub("", part, count=1) == nq:
            return 0
    if alt and alt == nq:
        return 0
    if alt and alt.startswith(nq):
        return 1
    if n.startswith(nq) or " " + nq in n or "-" + nq in n or "/" + nq in n:
        return 1
    return 2 if nq in n or (alt and nq in alt) else 9


def search(rows, q):
    nq = norm(q.strip())
    hits = [(rank(r[1], nq), -(r[4] or 0), i) for i, r in enumerate(rows)]
    hits = sorted(h for h in hits if h[0] < 9)
    return [rows[h[2]][0] for h in hits[:8]]


class ProjectTest(unittest.TestCase):
    def test_projection_keeps_five_columns(self):
        doc = buscar.project(FIXTURE)
        self.assertEqual(doc["provinces"], {"41": "Sevilla", "28": "Madrid"})
        self.assertEqual(doc["rows"], [["41091", "Sevilla", "41", "01", 700002], ["28079", "Madrid", "28", "13", None]])

    def test_check_flags_a_changed_row(self):
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        doc = buscar.project(simple)
        self.assertTrue(all(lv == "PASS" for lv, _ in buscar.check_doc(doc, simple)))
        doc["rows"][5][4] += 1
        self.assertIn("FAIL", [lv for lv, _ in buscar.check_doc(doc, simple)])


class CommittedFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB / "data" / "buscar.json").read_text(encoding="utf-8"))
        cls.simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))

    def test_in_sync_with_simple(self):
        self.assertEqual(self.doc, buscar.project(self.simple))

    def test_search_ranking(self):
        self.assertEqual(search(self.doc["rows"], "sevilla")[0], "41091")
        self.assertEqual(search(self.doc["rows"], "madrid")[0], "28079")


if __name__ == "__main__":
    unittest.main()

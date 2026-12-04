"""The municipality search of comparar and tarjeta (web/simple/search.js): accent-insensitive, exact > prefix > contains, larger population first."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
SEARCH = WEB / "simple" / "search.js"
SCRIPT = """
import fs from 'node:fs';
import { buildSearchIndex, search, bestMatch } from %s;
const si = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
const ix = Object.fromEntries(si.munis.cols.map((c, i) => [c, i]));
const rows = si.munis.rows.map((r) => [r[ix.code], r[ix.name], r[ix.province], r[ix.ccaa], r[ix.population]]);
const idx = buildSearchIndex(rows);
const out = {};
for (const q of JSON.parse(process.argv[2])) out[q] = search(rows, idx, q).map((i) => rows[i][1]);
out.__best = rows.find((r) => r[0] === bestMatch(rows, idx, 'malaga'))[1];
console.log(JSON.stringify(out));
""" % json.dumps(SEARCH.as_uri())


class MunicipioSearchTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_ranking(self):
        qs = ["malaga", "Málaga", "coruna", "coruña", "  SEVILLA "]
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT, str(WEB / "data" / "simple.json"), json.dumps(qs)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["malaga"][0], "Málaga")
        self.assertEqual(out["Málaga"][0], "Málaga")
        self.assertEqual(out["__best"], "Málaga")
        self.assertEqual(out["coruna"][0], "A Coruña")
        self.assertEqual(out["coruña"][0], "A Coruña")
        self.assertEqual(out["  SEVILLA "][0], "Sevilla")

    def test_pages_use_it(self):
        for js in ("comparar/comparar.js", "tarjeta/tarjeta.js"):
            src = (WEB / js).read_text(encoding="utf-8")
            self.assertIn("../simple/search.js", src)
            self.assertNotIn(".startsWith(v)", src)
        self.assertNotIn("—", SEARCH.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

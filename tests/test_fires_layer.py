"""Fire hotspots layer of mapa.html (relay /firms): wiring in home.js, the municipality filter, the TTL, the tooltip and credit strings, the time helpers (run in node) and the sprite."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
SPRITE = (ROOT / "web" / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")
BLOCK = JS.split("/* fires layer")[1].split("/* gdacs layer")[0]


class FiresLayerTest(unittest.TestCase):
    def test_layer_is_wired(self):
        for needle in ("fires: false", "'quakes', 'gdacs', 'fires', 'aire', 'traffic'];", "fires: ['🔥', 'Incendios (focos de calor)', '']", "function setFires", "function drawFires",
                       "setFires(on)", "firesAttr()", "drawFires();", "layerFailed('fires')", "['Riesgos', ['quakes', 'gdacs', 'fires']]", "fires: ['flame', '#e8590c']", "Europe/Madrid"):
            self.assertIn(needle, JS)
        self.assertNotIn("\u2014", JS)

    def test_call_sites(self):
        for needle in ("const fi = fireAt(px, py); if (fi) return fireTip(fi);", "else if (k === 'fires') setFires(on);", "if (on !== st.layers.fires) setFires(on);",
                       "k === 'gdacs' || k === 'fires' || k === 'aire'", "st.layers.fires ? firesAttr() : ''", "gdacsAttr(), firesAttr(), aireAttr()",
                       "row.dataset.k === 'fires' && FR.at && FR.items"):
            self.assertIn(needle, JS)

    def test_only_points_inside_a_municipality_are_kept(self):
        self.assertIn("probe.isPointInPath(PATHS[i], x, y)", BLOCK)
        self.assertIn("proj.hidden(lon, lat)", BLOCK)
        self.assertNotIn("CENT", BLOCK)  # no nearest-centroid fallback: a point in Morocco must not snap to a Spanish town
        self.assertNotIn("bd = 144", BLOCK)
        self.assertIn("if (FR.items || !PATHS) return;", BLOCK)  # paths not ready: filtered later, at draw time
        self.assertGreaterEqual(BLOCK.count("firesKeep();"), 3)  # load, draw, hit test
        self.assertIn("if (!FR.items || !FR.items.length) return;", BLOCK)  # nothing unfiltered is ever drawn

    def test_fetched_only_on_turn_on_without_timers(self):
        self.assertIn("const FIRE_TTL = 30 * 60 * 1000", JS)
        self.assertIn("Date.now() - FR.at > FIRE_TTL", JS)
        self.assertEqual(JS.count("${liveUrl()}/firms`"), 1)
        self.assertNotIn("setInterval(fires", JS)
        self.assertNotRegex(JS, r"setTimeout\(firesLoad")
        self.assertIn("const LAYER_LIVE = ['trains', 'planes'];", JS)

    def test_drawing_and_guards(self):
        draw = BLOCK.split("function drawFires")[1].split("function fireAt")[0]
        self.assertIn("if (HS.on || !st.layers.fires)", draw)
        self.assertIn("gT.fillStyle = '#e8590c'", draw)
        self.assertIn("gT.strokeStyle = '#fff'", draw)
        self.assertIn("gT.lineWidth = 1;", draw)
        self.assertIn("Math.min(3,", BLOCK)  # radius capped
        self.assertIn("FIRE_RANK[a.c] - FIRE_RANK[b.c]", BLOCK)  # high confidence on top

    def test_tooltip_credit_and_rows(self):
        for s in ("Foco de calor detectado por satélite", "Confianza: ${FIRE_CONF[it.c]}", "baja", "nominal", "alta", "Potencia radiativa: ${esc(NF1.format(it.frp))} MW",
                  "No todos los focos son incendios (también industria o quemas).", "(hora peninsular)", "hoy a las ${hm}", "el ${d} a las ${hm}", "gdDay(t)"):
            self.assertIn(s, BLOCK)
        self.assertIn("Incendios: los datos no llegan ahora.", BLOCK)
        self.assertIn("m.attribution", BLOCK)
        self.assertIn("if (!st.layers.fires || SC.on) return '';", BLOCK)
        self.assertIn("'1 foco'", JS)
        self.assertIn("`${NF0.format(FR.items.length)} focos`", JS)
        self.assertIn("'ninguno ahora'", JS)

    def test_icon_and_versions(self):
        self.assertIn('<symbol id="i-flame"', SPRITE)
        self.assertIn("M12 3q1 4 4 6.5t3 5.5a1 1 0 0 1-14 0 5 5 0 0 1 1-3 1 1 0 0 0 5 0c0-2-1.5-3-1.5-5q0-2 2.5-4", SPRITE)
        v = re.search(r"lucide-sprite\.svg\?v=(\d+)", HTML).group(1)
        self.assertEqual(v, "9")
        self.assertIn(f"const ICONS = 'icons/lucide-sprite.svg?v={v}#i-'", JS)
        self.assertRegex(HTML, r"home/home\.js\?v=(9[3-9]|\d{3})")


def run_node(snippet: str):
    helpers = "\n".join([re.search(p, JS, re.M).group(0) for p in (r"^const isNum = .*$", r"^const gdDay = .*$", r"^const aiMadrid = .*$", r"^const fireWhen = .*$")]
                        + [re.search(r"^const fireStamp = .*?\n};$", JS, re.M | re.S).group(0)])
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "t.js"
        f.write_text(helpers + "\n" + snippet, encoding="utf-8")
        return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class FireTimeTest(unittest.TestCase):
    def test_hhmm_parsing(self):
        cases = [("2026-12-08", "0028"), ("2026-12-08", "2359"), ("2026-12-08", "2400"), ("2026-12-08", "28"), ("2026-12-08", "0060"), ("2026-02-30", "1200"), ("bad", "1200"), (None, "1200")]
        got = run_node("console.log(JSON.stringify(%s.map(([d, h]) => fireStamp(d, h))));" % json.dumps(cases))
        self.assertEqual(got[2:], [None] * 6)
        self.assertEqual(got[1] - got[0], (23 * 60 + 59 - 28) * 60000)

    def test_utc_to_madrid_across_the_dst_boundaries(self):
        # winter UTC+1, summer UTC+2; the clocks moved on 2026-03-29 (01:00 UTC) and 2026-10-25 (01:00 UTC)
        cases = [("2026-03-28", "2330", "2026-03-29", "0030"), ("2026-03-29", "0030", "2026-03-29", "0130"), ("2026-03-29", "0100", "2026-03-29", "0300"),
                 ("2026-10-24", "2330", "2026-10-25", "0130"), ("2026-10-25", "0030", "2026-10-25", "0230"), ("2026-10-25", "0100", "2026-10-25", "0200"),
                 ("2026-12-08", "2330", "2026-12-09", "0030")]
        snippet = ("const c = %s; console.log(JSON.stringify(c.map(([d, h]) => { const t = fireStamp(d, h); "
                   "return [gdDay(t), aiMadrid(t, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })]; })));") % json.dumps(cases)
        got = run_node(snippet)
        for (d, h, ed, eh), (gd, gh) in zip(cases, got):
            y, m, dd = ed.split("-")
            self.assertEqual(gd, f"{dd}-{m}-{y}", (d, h))
            self.assertEqual(gh, f"{eh[:2]}:{eh[2:]}", (d, h))

    def test_today_and_other_day_wording(self):
        snippet = ("const now = Date.UTC(2026, 11, 8, 12, 0); console.log(JSON.stringify([fireWhen(fireStamp('2026-12-08', '0628'), now), fireWhen(fireStamp('2026-12-06', '2330'), now), "
                   "fireWhen(fireStamp('2026-12-08', '2330'), Date.UTC(2026, 11, 8, 23, 10))]));")
        got = run_node(snippet)
        self.assertEqual(got[0], "hoy a las 07:28 (hora peninsular)")
        self.assertEqual(got[1], "el 07-12-2026 a las 00:30 (hora peninsular)")  # 23:30 UTC is already the next day in Madrid
        self.assertEqual(got[2], "hoy a las 00:30 (hora peninsular)")  # 23:30 UTC of the 8th is 00:30 of the 9th there, and it is the 9th there now
        self.assertNotIn("\u2014", "".join(got))


if __name__ == "__main__":
    unittest.main()

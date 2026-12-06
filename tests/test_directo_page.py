"""The live page (web/directo.html + web/directo/): links, data version, the relay helper copied from the map, shared reference tables,
attributions, no foreign fetches, and a node run of the parsing code on a small relay-shaped fixture."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "directo.html").read_text(encoding="utf-8")
JS_PATH = WEB / "directo" / "directo.js"
JS = JS_PATH.read_text(encoding="utf-8")
CSS = (WEB / "directo" / "directo.css").read_text(encoding="utf-8")
HOME = (WEB / "home" / "home.js").read_text(encoding="utf-8")
CONFIG = (WEB / "js" / "ext" / "live" / "config.js").read_text(encoding="utf-8")
RELAY = "https://spain-strategy-map-live.daniel-l-pez.workers.dev"


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


def _d(html: str, script: str):
    m = re.search(r'src="%s\?[^"]*?\bd=(\d+)' % re.escape(script), html)
    return m.group(1) if m else None


def _live_block(src: str) -> str:
    """The relay comment + LIVE_URL, and liveUrl(), with `export` removed, so the copy can be compared with js/ext/live/config.js."""
    a = src.index("// Relay for the live layers")
    head = src[a:src.index("\n\n", a)]
    f = src.index("function liveUrl()")
    body = src[f:src.index("  return LIVE_URL;\n}", f) + len("  return LIVE_URL;\n}")]
    return (head + "\n\n" + body).replace("export ", "")


def _const(src: str, name: str) -> str:
    m = re.search(r"^const %s = .*?;$" % name, src, re.S | re.M)
    assert m, name
    return m.group(0)


class DirectoThemeTest(unittest.TestCase):
    """Dark theme (shell/shell.css): the radar paints from CSS variables and repaints, with its cached layers, on themechange."""

    def test_listens_to_themechange_and_drops_the_caches(self):
        m = re.search(r"addEventListener\('themechange',(.*?)\);\n", JS, re.S)
        self.assertIsNotNone(m, "directo.js must listen to themechange")
        body = m.group(1)
        for part in ("readTheme()", "base = null", "SPR.m.clear()", "draw()"):
            self.assertIn(part, body)

    def test_no_light_only_literal_in_the_paint_code(self):
        a = JS.index("function init()")
        paint = JS[a:]
        for lit in ("'#fff'", "'#16211f'", "'#dde3df'", "'#aeb8b4'", "'#6b7773'", "rgba(255,255,255", 'fill="#16211f"', 'stroke="#fff"'):
            self.assertNotIn(lit, paint, f"light-only colour left in the paint code: {lit}")
        for lit in ('"#16211f"', "background:#16211f", 'stroke="#fff"'):
            self.assertNotIn(lit, JS)

    def test_category_colours_have_a_dark_value(self):
        dark = CSS[CSS.index('html[data-theme="dark"]'):]
        for v in [f"--dc{i}" for i in range(5)] + [f"--pl{i}" for i in range(5)] + ["--rd-land", "--rd-line", "--rd-frame", "--rd-label", "--warn-bg"]:
            self.assertIn(v + ":", CSS.split('html[data-theme="dark"]')[0], v + " light value")
            self.assertIn(v + ":", dark, v + " dark value")
        self.assertNotIn("#fff4e5", CSS.split("}", 3)[-1], "the warning box colours go through variables")


class DirectoPageTest(unittest.TestCase):
    def test_files_exist_and_links_resolve(self):
        for r in re.findall(r'\b(?:href|src)="([^"]+)"', HTML):
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./"):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"directo.html points to a missing file: {r}")
        self.assertIn('href="directo/directo.css', HTML)
        self.assertIn('src="directo/directo.js', HTML)
        self.assertIn('href="ciudad/ciudad.css', HTML)
        self.assertIn('href="informe/informe.css', HTML)

    def test_module_imports_resolve(self):
        for imp in re.findall(r"""import\s+[^'"]*['"]([^'"]+)['"]""", JS):
            self.assertTrue((JS_PATH.parent / _strip(imp)).resolve().is_file(), f"directo.js imports a missing file: {imp}")

    def test_same_data_version_as_the_map(self):
        mapa = (WEB / "mapa.html").read_text(encoding="utf-8")
        d = _d(mapa, "home/home.js")
        self.assertIsNotNone(d)
        self.assertEqual(_d(HTML, "directo/directo.js"), d)
        self.assertIn('<link rel="preload" href="data/simple.json?v=%s" as="fetch" crossorigin>' % d, HTML)

    def test_head_and_header_like_the_city_page(self):
        city = (WEB / "ciudad.html").read_text(encoding="utf-8")
        for tag in ('<meta charset="utf-8">', '<meta name="viewport" content="width=device-width, initial-scale=1">'):
            self.assertIn(tag, city)
            self.assertIn(tag, HTML)
        # the shell (tools/shell.py) owns the colour scheme and the theme colour of this page
        for tag in ('<meta name="color-scheme" content="dark light">', '<meta name="theme-color" content="#101214" id="sh-tcolor">', '<body class="ciu sh">'):
            self.assertIn(tag, HTML)
        self.assertIn('<header class="top">', HTML)
        self.assertRegex(HTML, r'<a class="word" href="\./">')
        self.assertRegex(HTML, r'<a class="back" href="\./">&larr; Volver a España</a>')
        self.assertIn('<footer class="foot" id="fuentes">', HTML)
        self.assertEqual(len(re.findall(r"<h1[ >]", HTML)), 1)

    def test_live_url_is_the_map_one(self):
        self.assertEqual(_live_block(JS), _live_block(CONFIG))
        self.assertIn(RELAY, JS)

    def test_polling_like_the_map(self):
        self.assertEqual(re.search(r"const TRAIN_EVERY = (\d+)", JS).group(1), re.search(r"const TRAIN_EVERY = (\d+)", HOME).group(1))
        self.assertEqual(re.search(r"PLANE_EVERY = (\d+)", JS).group(1), re.search(r"PLANE_EVERY = (\d+)", HOME).group(1))
        self.assertEqual(re.search(r"PL_MAX_EXTRAP = (\d+)", JS).group(1), re.search(r"PL_MAX_EXTRAP = (\d+)", HOME).group(1))
        self.assertIn("TRAIN_EVERY = 30000", JS)
        self.assertIn("PLANE_EVERY = 60000", JS)
        self.assertIn("`${liveUrl()}/${path}`", JS)
        self.assertIn("getRelay('trains'", JS)
        self.assertIn("getRelay('flights'", JS)
        self.assertIn("cache: 'no-store'", JS)
        self.assertIn("new AbortController()", JS)
        self.assertIn("document.hidden", JS)
        self.assertIn("visibilitychange", JS)
        self.assertEqual(len(re.findall(r"requestAnimationFrame\(loop\)", JS)), 2, "one animation loop only")
        self.assertIn("'trainsFixture'", JS)
        self.assertIn("'flightsFixture'", JS)

    def test_reference_tables_are_the_map_ones(self):
        for name in ("AIRLINES", "BIZJET", "PL_LEG", "TRAIN_STATUS", "KT"):
            pat = r"^(?:const )?%s = .*$" % name if name != "KT" else r"KT = [\d.]+"
            a, b = re.search(pat, JS, re.M), re.search(pat, HOME, re.M)
            self.assertTrue(a and b, name)
            if name == "KT":
                self.assertEqual(a.group(0), b.group(0))
            else:
                self.assertEqual(a.group(0).replace("const ", ""), b.group(0).replace("const ", ""), name)
        d = re.search(r"const PLANE = new Path2D\('([^']+)'\)", HOME).group(1)
        self.assertIn(f"const PLANE_D = '{d}'", JS)

    def test_attributions_and_failure_text(self):
        for text in ("Trenes: Renfe (CC BY 4.0).", "Aviones: adsb.lol (ODbL 1.0), datos de la comunidad ADS-B; sin aviones militares ni matrículas privadas."):
            self.assertIn(text, HTML)
            self.assertIn(text, JS)
        self.assertIn("Límites municipales", JS)
        self.assertIn("sin datos ahora", JS)
        self.assertIn("Actualizado a las", JS)
        self.assertIn("trenes de las", JS)
        self.assertIn("aviones de las", JS)
        self.assertIn("trenes cada 30 s, aviones cada minuto", JS)
        self.assertNotIn("Captura de las", HTML + JS)
        self.assertRegex(JS, r"No llegan los datos de trenes ahora")

    def test_no_fetch_outside_the_relay_and_data(self):
        calls = re.findall(r"\bfetch\((.{0,24})", JS)
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0].startswith("`${liveUrl()}/${path}`"), f"unexpected fetch: {calls[0]}")
        self.assertTrue(calls[1].startswith("u)"), f"unexpected fetch: {calls[1]}")
        self.assertRegex(JS, r"const getJSON = async \(u\) => \{ const r = await fetch\(u\)")
        self.assertEqual(re.findall(r"getJSON\(dataURL\('([^']+)'\)\)", JS), ["../data/simple.json", "../data/projection.json"])
        urls = set(re.findall(r"https?://[A-Za-z0-9./_-]+", JS))
        self.assertEqual(urls, {RELAY}, "directo.js may name only the relay")
        # what the page LOADS (scripts, styles, images): a plain <a href> to the repo is navigation, not a load
        for u in re.findall(r"""(?:src=|<link[^>]*\bhref=)["'](https?://[^"']+)""", HTML):
            self.assertTrue(u.startswith("https://0xdaniellopez.github.io/"), f"directo.html loads from outside the site: {u}")
        self.assertNotIn("@import", CSS)
        self.assertNotRegex(CSS, r"url\(\s*['\"]?https?:")

    def test_no_internal_game_name(self):
        self.assertNotRegex(JS, r"\bCiv\b")
        self.assertNotRegex(HTML, r"\bCiv\b")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_node_check_and_parse(self):
        subprocess.run(["node", "--check", str(JS_PATH)], check=True)
        trains = {"updated": "2026-12-01T10:00:00.000Z", "trains": [
            {"id": "cercanias:1", "net": "cercanias", "lat": 40.40, "lon": -3.70, "trip": "A", "label": "C5-12345-PLATF.(1)", "delay": 400, "status": "STOPPED_AT"},
            {"id": "ld:2", "net": "ld", "lat": 37.38, "lon": -5.98, "trip": "B", "label": "AVE 100", "delay": 0, "status": "IN_TRANSIT_TO"},
            {"id": "ld:3", "net": "ld", "lat": 41.38, "lon": 2.17, "trip": "C", "label": "AVE 101", "delay": 90000, "status": "IN_TRANSIT_TO"},
            {"id": "bad", "net": "ld", "lat": None, "lon": 1, "trip": "D", "label": "x", "delay": 0},
        ], "cancelled": {"cercanias": 2, "ld": 3, "partial": False}, "alerts": [{"text": "a"}], "alerts_total": 5}
        flights = {"updated": "2026-12-01T10:00:00.000Z", "stale": False, "flights": [
            {"id": "IBE123", "type": "A320", "lat": 40.5, "lon": -3.6, "alt_ft": 34000, "gs_kt": 450, "track": 90},
            {"id": "RYR9X", "type": "B738", "lat": 28.1, "lon": -15.4, "alt_ft": None, "gs_kt": 10, "track": 10},
            {"id": "NJE1", "type": "E55P", "lat": 40.6, "lon": -3.5, "alt_ft": 30000, "gs_kt": 400, "track": 10},
            {"id": "FAR1", "type": "A333", "lat": 45.0, "lon": 30.0, "alt_ft": 35000, "gs_kt": 450, "track": 90},
        ]}
        script = """
import fs from 'node:fs';
const m = await import(process.argv[1]);
const simple = JSON.parse(fs.readFileSync(process.argv[2])), pd = JSON.parse(fs.readFileSync(process.argv[3]));
const geo = m.makeGeo(simple, pd);
const T = m.parseTrains(JSON.parse(process.argv[4]), geo, new Map(), 0), P = m.parsePlanes(JSON.parse(process.argv[5]), geo, new Map(), 0, Date.parse('2026-12-01T10:00:30Z'));
const ts = m.trainStats(T), ps = m.planeStats(P);
console.log(JSON.stringify({ trains: T.items.length, ld: ts.ld, d5: ts.d5, dud: ts.dud, cancelled: T.cancelled, alerts: T.alertsTotal, planes: P.items.length, off: P.off, ground: ps.byBand[0], vx: P.items[0].vx > 0, top: m.delayedTop(T.items, 3).length }));
let threw = 0; for (const bad of [null, {}, { trains: 'x' }]) { try { m.parseTrains(bad, geo, new Map(), 0); } catch (e) { threw++; } }
console.log(threw);
"""
        r = subprocess.run(["node", "--input-type=module", "-e", script, str(JS_PATH), str(WEB / "data" / "simple.json"), str(WEB / "data" / "projection.json"), json.dumps(trains), json.dumps(flights)],
                           capture_output=True, text=True, check=True)
        out = json.loads(r.stdout.splitlines()[0])
        self.assertEqual(out["trains"], 3)
        self.assertEqual(out["ld"], 2)
        self.assertEqual(out["d5"], 1)
        self.assertEqual(out["dud"], 1)
        self.assertEqual(out["cancelled"], {"cercanias": 2, "ld": 3, "partial": False})
        self.assertEqual(out["alerts"], 5)
        self.assertEqual(out["planes"], 2)  # the business jet and the one over the Black Sea are out
        self.assertEqual(out["off"], 1)
        self.assertEqual(out["ground"], 1)
        self.assertTrue(out["vx"])
        self.assertEqual(out["top"], 1)
        self.assertEqual(r.stdout.splitlines()[1], "3")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_node_train_heading(self):
        # Renfe sends no heading: the arrow comes from two snapshots of the relay (variant C, chosen 03-12)
        def snap(t, pos):
            return {"updated": t, "trains": [
                {"id": k, "net": "ld" if k.startswith("ld") else "cercanias", "lat": la, "lon": lo, "trip": tr, "label": "x", "delay": 0, "status": "IN_TRANSIT_TO"}
                for k, (la, lo, tr) in pos.items()]}
        s1 = snap("2026-12-04T10:00:00Z", {"ld:n": (40.40, -3.70, "A"), "c:still": (40.40, -3.60, "B"), "c:jit": (40.40, -3.50, "C"),
                                           "c:jump": (40.40, -3.40, "D"), "c:trip": (40.40, -3.30, "E"), "c:slow": (40.40, -3.20, "F")})
        s2 = snap("2026-12-04T10:00:30Z", {"ld:n": (40.41, -3.70, "A"), "c:still": (40.40, -3.60, "B"), "c:jit": (40.4003, -3.50, "C"),
                                           "c:jump": (40.60, -3.40, "D"), "c:trip": (40.41, -3.30, "E2"), "c:slow": (40.4004, -3.20, "F")})
        s3 = snap("2026-12-04T10:01:00Z", {"ld:n": (40.41, -3.70, "A"), "c:slow": (40.4008, -3.20, "F")})  # ld:n stops; c:slow has moved ~90 m since s1
        s4 = snap("2026-12-04T10:05:00Z", {"ld:n": (40.40, -3.70, "A")})  # 4 min later (hidden tab): no heading from that gap
        script = """
import fs from 'node:fs';
const m = await import(process.argv[1]);
const simple = JSON.parse(fs.readFileSync(process.argv[2])), pd = JSON.parse(fs.readFileSync(process.argv[3]));
const geo = m.makeGeo(simple, pd), S = process.argv.slice(4).map((x) => JSON.parse(x));
let map = new Map(); const out = [];
for (const s of S) { const r = m.parseTrains(s, geo, map, 0); map = r.map;
  out.push(Object.fromEntries(r.items.map((it) => [it.key.split('|')[0], it.hasB ? Math.round(((it.rot * 180 / Math.PI) + 360) % 360) : null]))); }
console.log(JSON.stringify(out));
"""
        r = subprocess.run(["node", "--input-type=module", "-e", script, str(JS_PATH), str(WEB / "data" / "simple.json"), str(WEB / "data" / "projection.json")]
                           + [json.dumps(s) for s in (s1, s2, s3, s4)], capture_output=True, text=True, check=True)
        o1, o2, o3, o4 = json.loads(r.stdout)
        self.assertTrue(all(v is None for v in o1.values()))  # first snapshot: dots only
        self.assertIsNotNone(o2["ld:n"])
        self.assertTrue(o2["ld:n"] <= 20 or o2["ld:n"] >= 340, o2["ld:n"])  # moved north ~1.1 km: arrow points up
        self.assertIsNone(o2["c:still"])  # did not move
        self.assertIsNone(o2["c:jit"])  # 33 m: GPS jitter, below 60 m
        self.assertIsNone(o2["c:jump"])  # 22 km between two snapshots: a bad fix (over 20 km)
        self.assertIsNone(o2["c:trip"])  # new trip = new train
        self.assertIsNone(o2["c:slow"])  # 44 m so far
        self.assertEqual(o3["ld:n"], o2["ld:n"])  # stopped: keeps its last heading
        self.assertIsNotNone(o3["c:slow"])  # 89 m from where it was first seen
        self.assertEqual(o4["ld:n"], o3["ld:n"])  # after the gap the old point is dropped, the last heading stays


if __name__ == "__main__":
    unittest.main()

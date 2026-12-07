"""The Flota del Estado page (web/flota.html + web/flota/): skeleton, navigation, sitemap, privacy note, attributions, only the relay as a
foreign host, and the text rules of the repo. The node tests (syntax check, hostile fixture) are added by the page stage."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HTML = (WEB / "flota.html").read_text(encoding="utf-8")
FILES = {p.name: p.read_text(encoding="utf-8") for p in (WEB / "flota").iterdir() if p.suffix in (".js", ".css")}
RELAY = "https://spain-strategy-map-live.daniel-l-pez.workers.dev"
BAN = re.compile(r"\bdestino\b|\bva a\b|\bvuela a\b|\bCiv\b|pasajeros ", re.I)


class FlotaShellTest(unittest.TestCase):
    def test_skeleton(self):
        self.assertIn("<title>Flota del Estado | España, municipio a municipio</title>", HTML)
        self.assertIn('<main id="app">', HTML)
        self.assertIn('id="foot"', HTML)
        self.assertIn('<script type="module" src="flota/flota.js?v=1"></script>', HTML)
        self.assertIn('href="flota/flota.css?v=1"', HTML)
        self.assertIn('href="ciudad/ciudad.css?v=', HTML)
        self.assertIn('href="informe/informe.css?v=', HTML)
        self.assertIn("<noscript>", HTML)
        self.assertIn('<link rel="canonical" href="https://0xdaniellopez.github.io/spain-strategy-map/flota.html">', HTML)
        self.assertIn('property="og:url" content="https://0xdaniellopez.github.io/spain-strategy-map/flota.html"', HTML)
        self.assertIn("twitter:image", HTML)

    def test_navigation(self):
        self.assertRegex(HTML, r'<a class="sh-a" href="flota\.html" aria-current="page">.*?#i-plane"/></svg>Flota del Estado</a>')
        self.assertIn('<span class="sh-here">', HTML)
        for other in ("sueldos.html", "gasto-espana.html", "directo.html"):
            self.assertIn('href="%s"' % other, HTML)
        # the sprite has the icon
        self.assertIn('id="i-plane"', (WEB / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8"))

    def test_other_pages_and_mapa_link_to_it(self):
        for name in ("sueldos.html", "directo.html", "satelite.html", "index.html", "municipio.html"):
            self.assertIn('href="flota.html"', (WEB / name).read_text(encoding="utf-8"), name)
        mapa = (WEB / "mapa.html").read_text(encoding="utf-8")
        self.assertRegex(mapa, r'<a href="flota\.html" id="m-flota">.*?#i-plane"/></svg>Flota del Estado</a>')

    def test_sitemap_privacy_readme(self):
        self.assertIn("/flota.html</loc>", (WEB / "sitemap.xml").read_text(encoding="utf-8"))
        privacy = (ROOT / "PRIVACY.md").read_text(encoding="utf-8")
        self.assertIn("flota.html", privacy)
        self.assertIn("/flota", privacy)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Flota del Estado (relé `/flota`, página flota.html)", readme)
        self.assertIn("contorno del mapa de la Flota", readme)
        m = re.search(r"No muestro matrículas[^\n]*", readme).group(0)
        self.assertIn("en la capa de vuelos del mapa", m)
        self.assertIn("Ala 45", m)
        self.assertIn("sin el identificador del transpondedor", m)

    def test_no_em_dash_no_forbidden_words(self):
        texts = dict(FILES, **{"flota.html": HTML})
        for name, t in texts.items():
            self.assertNotIn("\u2014", t, name)
            hits = [m.group(0) for m in BAN.finditer(t.replace("ni pasajeros ni nombres", ""))]
            self.assertEqual(hits, [], name)
        self.assertNotIn("\u2014", (ROOT / "web" / "data" / "flota_mapa.json").read_text(encoding="utf-8"))

    def test_only_the_relay_and_own_files(self):
        for name, t in FILES.items():
            if name.endswith(".js"):
                hosts = set(re.findall(r"https?://[^/'\"`\s)]+", t))
                allowed = {RELAY, "https://adsb.lol", "https://www.adsb.lol", "https://www.naturalearthdata.com", "https://opendatacommons.org", "https://www.defensa.gob.es", "https://ejercitodelaire.defensa.gob.es"}
                for h in hosts:
                    self.assertTrue(h in allowed or h.startswith("https://www.w3.org"), (name, h))
            self.assertNotRegex(t, r"unpkg\.com|jsdelivr|cdnjs|googleapis|fonts\.g")
        self.assertNotRegex(HTML, r'(src|href)="https?://(?!github\.com|0xdaniellopez)')

    def test_attributions_when_the_page_is_built(self):
        if "flota.js" not in FILES:
            self.skipTest("flota.js not written yet")
        js = FILES["flota.js"] + FILES["view.js"]
        for s in ("adsb.lol", "ODbL", "Natural Earth"):
            self.assertIn(s, js)


VIEW_RUN = """
import { readFileSync } from 'node:fs';
import { analyse } from %(ep)s;
import * as V from %(view)s;
const [relayP, mapaP, now, hostile] = process.argv.slice(1);
const relay = JSON.parse(readFileSync(relayP, 'utf8')), mapa = JSON.parse(readFileSync(mapaP, 'utf8'));
if (hostile === '1') {
  for (const d of Object.values(relay.days)) for (const s of d.samples) if (s.r === 'T.18-3') { s.r = 'T.1"><img src=x onerror=alert(1)>'; s.h = '34"><b>x</b>'; }
}
const F = analyse(relay, mapa, /^\\d+$/.test(now) ? Number(now) : now);
const st = { day: 'all', gs: new Set(F.grupos.map((g) => g.grupo)), sel: null };
const hit = hostile === '1' ? F.episodios.find((e) => e.h === '34"><b>x</b>') : F.episodios[0];
if (hit) st.sel = { h: hit.h, ts0: hit.ts0 };
const { eps: E, loose: L } = V.filtered(F, st);
const parts = [V.page(F, st), V.mapSvg(F, { eps: E, loose: L, lands: V.landPaths(mapa), on: st.sel && st.sel.h + '|' + st.sel.ts0 }), V.cardHtml(F, st, E, L), V.listHtml(F, st, E, L), V.legend(F), V.footer(F)];
st.sel = null;
parts.push(V.cardHtml(F, st, E, L));
console.log(JSON.stringify({ html: parts.join('\\n'), n: E.length, l: L.length, picked: !!hit, regs: F.aeronaves.map((a) => a.r), hs: F.aeronaves.map((a) => a.h) }));
"""


def view_run(relay: Path, now: str, hostile=False) -> dict:
    src = VIEW_RUN % {"ep": json.dumps((WEB / "flota" / "episodes.js").as_uri()), "view": json.dumps((WEB / "flota" / "view.js").as_uri())}
    r = subprocess.run(["node", "--input-type=module", "-e", src, str(relay), str(WEB / "data" / "flota_mapa.json"), now, "1" if hostile else "0"], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


FIX = ROOT / "tests" / "fixtures"
NOW = "2026-12-07T13:41:50.995Z"


@unittest.skipUnless(shutil.which("node"), "node not installed")
class FlotaViewNodeTest(unittest.TestCase):
    def test_node_check(self):
        for n in ("flota.js", "view.js"):
            subprocess.run(["node", "--check", str(WEB / "flota" / n)], check=True)

    def test_plain_render_has_the_page_texts(self):
        o = view_run(FIX / "flota_relay_2026-12-07.json", NOW)
        h = o["html"]
        self.assertEqual((o["n"], o["l"]), (7, 2))
        self.assertIn('id="mapa"', h)
        self.assertIn('id="reglas"', h)
        self.assertIn("Actualizado a las 14:41", h)
        self.assertIn("Recogida desde el viernes 4 de diciembre", h)
        self.assertIn("en los últimos 7 días", h)
        self.assertNotIn("desde el 4 de diciembre", h.replace("Recogida desde el viernes 4 de diciembre", ""))
        self.assertIn("El punto marca la última posición vista", h)
        self.assertNotIn("no una posición actual", h)
        self.assertIn('aria-pressed="true"', h)
        for hx in o["hs"]:
            self.assertNotIn(hx, h, "the transponder id must not be shown")
        self.assertNotIn("\u2014", h)

    def test_last_seen_row_only_on_todays_episodes(self):
        src = """
import { readFileSync } from 'node:fs';
import { analyse } from %(ep)s;
import * as V from %(view)s;
const relay = JSON.parse(readFileSync(process.argv[1], 'utf8')), mapa = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const F = analyse(relay, mapa, process.argv[3]);
const st = { day: 'all', gs: new Set(F.grupos.map((g) => g.grupo)), sel: null };
const { eps: E, loose: L } = V.filtered(F, st);
const last = F.dias[F.dias.length - 1].dia;
console.log(JSON.stringify(F.episodios.map((e) => { st.sel = { h: e.h, ts0: e.ts0 }; return { today: e.dia === last, open: e.fin === 'en vuelo', has: V.cardHtml(F, st, E, L).includes('Visto por \u00faltima vez') }; })));
""" % {"ep": json.dumps((WEB / "flota" / "episodes.js").as_uri()), "view": json.dumps((WEB / "flota" / "view.js").as_uri())}
        r = subprocess.run(["node", "--input-type=module", "-e", src, str(FIX / "flota_relay_2026-12-07.json"), str(WEB / "data" / "flota_mapa.json"), NOW], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = json.loads(r.stdout)
        self.assertTrue(any(x["today"] for x in rows) and any(not x["today"] for x in rows))
        for x in rows:
            self.assertEqual(x["has"], x["today"] and not x["open"], x)

    def test_recogida_disappears_when_the_first_day_is_gone(self):
        o = view_run(FIX / "flota_relay_2026-12-07.json", "2026-12-12T10:00:00Z")
        self.assertNotIn("Recogida desde", o["html"])

    def test_hostile_strings_are_text_not_elements(self):
        o = view_run(FIX / "flota_relay_2026-12-07.json", NOW, hostile=True)
        h = o["html"]
        self.assertTrue(o["picked"])
        self.assertIn('T.1"><img src=x onerror=alert(1)>', o["regs"])  # analyse leaves the data alone
        self.assertNotIn("<img", h)
        self.assertNotIn("<b>x</b>", h)
        self.assertNotIn("onerror=alert(1)>", h.replace("onerror=alert(1)&gt;", ""))
        self.assertIn("T.1&quot;&gt;&lt;img src=x onerror=alert(1)&gt;", h)
        self.assertNotIn('34"', h)
        self.assertNotIn("34&quot;", h)

    def test_open_flight_and_outside_the_map(self):
        o = view_run(FIX / "flota_relay_open_2026-12-07.json", str(1796650740000 + 3 * 60 * 1000))
        h = o["html"]
        self.assertIn("En vuelo, visto por última vez a las", h)
        self.assertIn("fuera del mapa", h)
        self.assertIn("No se dibuja", h)


if __name__ == "__main__":
    unittest.main()

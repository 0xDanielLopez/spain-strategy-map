"""The strip "Lo que ha cambiado" of municipio.html (web/simple/cambios.js): figures come from simple.json and simple_series.json, no invented "before"."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
MOD = WEB / "simple" / "cambios.js"
JS = (WEB / "simple" / "simple.js").read_text(encoding="utf-8")
HTML = (WEB / "municipio.html").read_text(encoding="utf-8")
SCRIPT = """
import fs from 'node:fs';
import { changesHTML, changesInner, seriesOf, delta, sourceDate } from %s;
const D = JSON.parse(fs.readFileSync(process.argv[1], 'utf8')), SERF = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const NF0 = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0, useGrouping: 'always' });
const NF1 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1, useGrouping: 'always' });
const COL = {}; D.munis.cols.forEach((c, i) => (COL[c] = i));
const IND_BY = {}; D.indicators.forEach((i) => (IND_BY[i.key] = i));
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmt = (v, k) => (v == null ? 'sin dato' : NF1.format(v));
const row = (code) => D.munis.rows.find((r) => r[0] === code);
const MORE = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const ctx = (SER, M = MORE) => ({ D, IND_BY, COL, SER, MORE: M, fmt, NF0, NF1, esc });
const out = {};
const sev = row('41091');
out.sevilla = changesHTML(ctx(SERF), '41091', sev, sev[1]);
out.nomore = changesHTML(ctx(SERF, {}), '41091', sev, sev[1]);
out.loading = changesHTML(ctx(undefined), '41091', sev, sev[1]);
out.failed = changesHTML(ctx(null), '41091', sev, sev[1]);
out.keys = Object.keys(seriesOf(ctx(SERF), '41091'));
out.flat = delta('household', { v: [2.5, 2.5, 2.504], years: [2020, 2021, 2022] });
out.tiny = delta('age_mean', { v: [null, 40, 41.5], years: [2020, 2021, 2022] });
out.noserie = changesHTML(ctx({ keys: [], years: [], munis: {} }), 'ZZZZZ', sev, 'Pueblo');
out.famorca = Object.keys(seriesOf(ctx(SERF), '03068'));
console.log(JSON.stringify(out));
""" % json.dumps(MOD.as_uri())


class MunicipioChangesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("node not installed")
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT, str(WEB / "data" / "simple.json"), str(WEB / "data" / "simple_series.json"), str(WEB / "data" / "simple_more.json")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        cls.out = json.loads(r.stdout)

    def test_all_five_series_and_dates(self):
        h = self.out["sevilla"]
        self.assertEqual(self.out["keys"], ["income", "age_mean", "elderly", "household", "density"])
        for lab in ("Renta neta media por persona", "Edad media", "Personas de 65 años o más", "Tamaño medio del hogar", "Densidad de población"):
            self.assertIn(lab, h)
        self.assertEqual(len(re.findall(r'<li><b>[^<]+</b>: de ', h)), 5)
        self.assertIn("2015", h)
        self.assertIn("2024", h)
        self.assertIn("INE, Atlas de renta", h)
        self.assertIn("octubre de 2026", h)  # SEPE month, read from simple.json meta
        self.assertIn("1 de enero de 2025", h)  # DIRCE date, read from the indicator source
        self.assertIn("sin quitar la inflación", h)

    def test_dates_of_setelec_and_social_security_and_one_decimal_household(self):
        h = self.out["sevilla"]
        self.assertIn("<span>Transformación Digital, SETELECO (banda ancha)</span><b>junio de 2025</b>", h)
        self.assertIn("<span>Seguridad Social, afiliados</span><b>octubre de 2026</b>", h)
        self.assertIn("<span>AEAT, IRPF por municipios</span><b>ejercicio 2024</b>", h)
        self.assertNotIn("AEAT", self.out["nomore"])
        self.assertNotIn("SETELECO", self.out["nomore"])  # simple_more.json not loaded yet: no date is invented
        self.assertRegex(h, r"de \d,\d personas en 2015 a \d,\d personas en 2024")
        self.assertNotRegex(h, r"\d,\d\d personas")

    def test_loading_and_failed_states_say_so(self):
        self.assertIn('aria-busy="true"', self.out["loading"])
        self.assertIn("Cargando", self.out["loading"])
        self.assertIn("Renta neta media por persona", self.out["loading"])  # income comes with simple.json: never waits
        self.assertNotIn("aria-busy", self.out["failed"])
        self.assertIn("No se han podido cargar las series", self.out["failed"])

    def test_no_series_is_stated_not_invented(self):
        h = self.out["noserie"]
        self.assertIn("Pueblo no tiene serie por año", h)
        self.assertNotIn('<ul class="ch-list">', h)
        self.assertIn("ch-dates", h)  # the dates still show
        self.assertIn("age_mean", self.out["famorca"])  # a small municipality has the series of simple_series.json

    def test_delta_rounds_to_shown_decimals(self):
        self.assertEqual(self.out["flat"]["dir"], 0)
        self.assertEqual(self.out["tiny"]["y0"], 2021)  # first year WITH a value
        self.assertEqual(self.out["tiny"]["dir"], 1)

    def test_no_em_dash_and_wiring(self):
        self.assertNotIn("—", MOD.read_text(encoding="utf-8"))
        self.assertIn("import { changesHTML, changesInner } from './cambios.js?v=3'", JS)
        # series start after simple.json is parsed (never compete with it) and fill the strip in place
        self.assertLess(JS.index("prepare(await res.json());"), JS.index("fetch(dataURL('../data/simple_series.json'))"))
        self.assertIn("current.fillSeries()", JS)
        self.assertIn("const fillSeries", JS)
        self.assertIn("simple/simple.js?v=36&", HTML)
        self.assertIn("simple/simple.css?v=10", HTML)


if __name__ == "__main__":
    unittest.main()

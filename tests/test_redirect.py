"""web/index.html redirects links made for the map app (hash keys, ?scope=) to mapa.html; plain anchors stay on the report page."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
INDEX = (WEB / "index.html").read_text(encoding="utf-8")
MAPA = (WEB / "mapa.html").read_text(encoding="utf-8")


def _redirect_script() -> str:
    m = re.search(r"<!-- app-redirect:start -->\s*<script>(.*?)</script>\s*<!-- app-redirect:end -->", INDEX, re.S)
    assert m, "redirect block not found in web/index.html"
    return m.group(1)


def _redirect_keys() -> set:
    m = re.search(r"var KEYS = \[([^\]]*)\]", _redirect_script())
    assert m, "KEYS not found in the redirect script"
    return set(re.findall(r'"([^"]+)"', m.group(1)))


def _app_keys() -> set:
    keys = set()
    for line in (WEB / "home" / "home.js").read_text(encoding="utf-8").splitlines():
        if "import.meta" in line:  # the script's own ?d= / ?v= query, not a hash key
            continue
        keys.update(re.findall(r"\.(?:get|has)\('([A-Za-z_]+)'\)", line))
    return keys


def _translator_keys() -> set:
    m = re.search(r"<script>(.*?)</script>", MAPA, re.S)
    js = m.group(1)
    keys = set(re.findall(r'\b(?:q|h)\.(?:get|has)\("([A-Za-z_]+)"\)', js))
    m2 = re.search(r"\[((?:\"[a-z]+\",?\s*)+)\]\.some", js)
    keys.update(re.findall(r'"([a-z]+)"', m2.group(1)))
    return keys


class RedirectKeysTest(unittest.TestCase):
    def test_app_keys_found(self):
        self.assertTrue({"m", "i", "y", "ly", "v", "h", "c", "sec", "ey", "ep", "pc", "pob", "lay"} <= _app_keys())
        self.assertTrue({"lens", "advisor", "city", "state", "county", "at", "layers", "view", "band", "res", "a", "b", "scope"} <= _translator_keys())

    def test_every_key_is_redirected(self):
        # scope is a query key, handled apart from KEYS
        missing = (_app_keys() | _translator_keys()) - {"scope"} - _redirect_keys()
        self.assertEqual(missing, set(), "keys the map reads but index.html does not redirect")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class RedirectBehaviourTest(unittest.TestCase):
    def run_case(self, search: str, hash_: str):
        js = """
const vm = require('vm');
const calls = [];
const location = {search: %s, hash: %s, replace: (u) => calls.push(u)};
vm.runInNewContext(%s, {location, URLSearchParams});
console.log(JSON.stringify(calls));
""" % (json.dumps(search), json.dumps(hash_), json.dumps(_redirect_script()))
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def test_redirects(self):
        cases = [("", h) for h in [
            "#m=41091", "#m=41091&sec=1", "#m=41091&c=28079", "#i=income&y=2020", "#ly=trains",
            "#v=elecciones&ey=c2023&ep=41", "#v=terrorismo", "#h=1492", "#h=1936&pob=1",
            "#lens=income", "#advisor=compare&a=41091&b=28079"]]
        cases.append(("?scope=sevilla", ""))
        for search, h in cases:
            with self.subTest(search=search, hash=h):
                self.assertEqual(self.run_case(search, h), ["mapa.html" + search + h])

    def test_stays(self):
        for h in ["", "#", "#mapa", "#comunidades", "#vistas", "#fuentes", "#top", "#foo=1"]:
            with self.subTest(hash=h):
                self.assertEqual(self.run_case("", h), [])


def _view_forward_script() -> str:
    m = re.search(r"<script>\s*// Old links to the Sueldos, Historia, Personajes and Terrorismo views(.*?)</script>", MAPA, re.S)
    assert m, "view forward script not found in web/mapa.html"
    return "// Old links to the Sueldos, Historia, Personajes and Terrorismo views" + m.group(1)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class MapaViewForwardTest(unittest.TestCase):
    def run_case(self, hash_: str):
        js = """
const vm = require('vm');
const calls = [];
const location = {search: '', hash: %s, replace: (u) => calls.push(u)};
vm.runInNewContext(%s, {location, URLSearchParams});
console.log(JSON.stringify(calls));
""" % (json.dumps(hash_), json.dumps(_view_forward_script()))
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)

    def test_forwards(self):
        self.assertEqual(self.run_case("#v=sueldos"), ["sueldos.html"])
        self.assertEqual(self.run_case("#v=personajes"), ["personajes.html"])
        self.assertEqual(self.run_case("#v=terrorismo"), ["terrorismo.html"])
        self.assertEqual(self.run_case("#h=1983"), ["historia.html#h=1983"])
        self.assertEqual(self.run_case("#h=1937.9"), ["historia.html#h=1937.9"])
        self.assertEqual(self.run_case("#h=-218"), ["historia.html#h=-218"])

    def test_stays(self):
        for h in ["", "#m=41091", "#v=sueldos&m=41091", "#v=personajes&m=41091", "#v=terrorismo&m=28079", "#ly=hospitals,nuclear", "#h=1936&pob=1", "#h=1936&pc=1950", "#v=elecciones", "#i=income", "#h=1936&m=41091"]:
            with self.subTest(hash=h):
                self.assertEqual(self.run_case(h), [])


if __name__ == "__main__":
    unittest.main()

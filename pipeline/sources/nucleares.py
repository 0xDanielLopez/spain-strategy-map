"""Spanish nuclear power plant sites: the hand-checked file data/nucleares/centrales.yaml, cross-checked with Wikidata (CC0).

The yaml is the source of truth (each fact has a source URL, see its header). `fetch` asks Wikidata for the coordinates
(P625) and municipality code (P772) of every site's item; `process` loads and validates the yaml and, when that answer is
cached, records where it disagrees (more than CHECK_KM apart, or another INE code). A disagreement is reported, never
silently applied: the yaml wins.
"""

from __future__ import annotations

import json
import math
import re
import time
import urllib.error
import urllib.parse

from ..core.miniyaml import load as load_yaml
from ..core.paths import DATA
from ..core.source import Source, SourceInfo

YAML = DATA / "nucleares" / "centrales.yaml"
ENDPOINT = "https://query.wikidata.org/sparql"
USER_AGENT = "spain-strategy-map/1.0 (open data pipeline; https://github.com/0xDanielLopez/spain-strategy-map)"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/sparql-results+json"}
RAW_FILE = "wikidata.json"
CHECK_KM = 3.0
ESTADOS = ("en funcionamiento", "parada definitiva", "en desmantelamiento", "desmantelada")
TIPOS = ("central", "almacen")
BASES = ("pgrr", "autorizacion", "real")
SITE_REQUIRED = {"id", "nombre", "tipo", "ine", "lat", "lon", "estado", "f_estado", "reactores"}
SITE_KEYS = SITE_REQUIRED | {"wikidata", "propietarios", "nota"}
REACTOR_KEYS = {"nombre", "mw", "mw_bruta", "f_mw", "inicio", "f_inicio", "cese", "cese_previsto", "cese_base", "cese_nota",
                "pgrr", "f_cese"}


def haversine_km(lon1, lat1, lon2, lat2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def validate(doc: dict) -> dict:
    """Checks the parsed yaml: unknown keys, missing sources, a status that does not exist, a closure without its basis."""
    fuentes = doc.get("fuentes") or {}
    for k, f in fuentes.items():
        if not (f.get("titulo") and str(f.get("url", "")).startswith("https://")):
            raise ValueError(f"fuente {k!r}: needs titulo and an https url")
    meta = doc.get("meta") or {}
    if meta.get("planificacion_fuente") not in fuentes or not (isinstance(meta.get("zona1_km"), int) and isinstance(meta.get("zona2_km"), int)):
        raise ValueError("meta: zona1_km, zona2_km and planificacion_fuente are required")
    sites, seen = doc.get("sitios") or [], set()
    if not sites:
        raise ValueError("no sitios")

    def src(where, key):
        if key not in fuentes:
            raise ValueError(f"{where}: unknown source {key!r}")

    for s in sites:
        w = f"sitio {s.get('id')!r}"
        if set(s) - SITE_KEYS or SITE_REQUIRED - set(s):
            raise ValueError(f"{w}: wrong keys {sorted(set(s) ^ SITE_KEYS)}")
        if s["id"] in seen:
            raise ValueError(f"{w}: duplicated")
        seen.add(s["id"])
        if s["tipo"] not in TIPOS or s["estado"] not in ESTADOS or not re.fullmatch(r"\d{5}", str(s["ine"])):
            raise ValueError(f"{w}: bad tipo, estado or ine")
        if not (35 < s["lat"] < 44.5 and -10 < s["lon"] < 5):
            raise ValueError(f"{w}: coordinates outside Spain")
        src(w, s["f_estado"])
        if (s["tipo"] == "central") != bool(s["reactores"]):
            raise ValueError(f"{w}: a central needs reactors and a store has none")
        for r in s["reactores"]:
            rw = f"{w} reactor {r.get('nombre')!r}"
            if set(r) != REACTOR_KEYS:
                raise ValueError(f"{rw}: wrong keys {sorted(set(r) ^ REACTOR_KEYS)}")
            if not (isinstance(r["mw"], (int, float)) and r["mw"] > 0):
                raise ValueError(f"{rw}: mw must be positive")
            if not isinstance(r["inicio"], int):
                raise ValueError(f"{rw}: inicio must be a year")
            src(rw, r["f_mw"])
            src(rw, r["f_inicio"])
            src(rw, r["f_cese"])
            if r["cese_base"] not in BASES or not r["cese_nota"]:
                raise ValueError(f"{rw}: cese_base and cese_nota are required")
            if r["cese_base"] == "real" and not (isinstance(r["cese"], int) and r["cese_previsto"] is None):
                raise ValueError(f"{rw}: a closed reactor needs cese (year) and no cese_previsto")
            if r["cese_base"] != "real" and not (r["cese"] is None and (r["cese_previsto"] is None or isinstance(r["cese_previsto"], int))):
                raise ValueError(f"{rw}: an operating reactor needs cese_previsto (year, or null with the reason in cese_nota) and no cese")
    return doc


def load_doc(path=YAML) -> dict:
    return validate(load_yaml(path))


def parse_wikidata(bindings: list[dict]) -> dict:
    """{QID: {"lon", "lat", "ine"}} from SPARQL rows."""
    out = {}
    for b in bindings:
        q = b["s"]["value"].rsplit("/", 1)[-1]
        m = re.match(r"\s*Point\(\s*(-?[\d.eE+-]+)\s+(-?[\d.eE+-]+)\s*\)", b.get("coord", {}).get("value", ""))
        if m:
            out.setdefault(q, {})["lon"], out[q]["lat"] = float(m.group(1)), float(m.group(2))
        if "ine" in b:
            out.setdefault(q, {})["ine"] = b["ine"]["value"]
    return out


def crosscheck(sites: list[dict], wd: dict) -> list[str]:
    """Differences between the yaml and Wikidata (empty = they agree)."""
    out = []
    for s in sites:
        w = wd.get(s.get("wikidata") or "")
        if not w:
            out.append(f"{s['id']}: no Wikidata answer for {s.get('wikidata')}")
            continue
        if "lat" in w:
            d = haversine_km(s["lon"], s["lat"], w["lon"], w["lat"])
            if d > CHECK_KM:
                out.append(f"{s['id']}: coordinates {d:.1f} km from Wikidata")
        if re.fullmatch(r"\d{5}", w.get("ine") or "") and w["ine"] != s["ine"]:  # a 2-digit code is a province, not a municipality
            out.append(f"{s['id']}: INE {s['ine']} but Wikidata {w['ine']}")
    return out


class Nucleares(Source):
    info = SourceInfo(
        id="nucleares",
        title="Centrales nucleares de España: fichero revisado a mano y Wikidata",
        publisher="Revisado a mano (fuentes oficiales: MITECO, BOE, Enresa) y Wikidata",
        homepage="https://www.miteco.gob.es/es/energia/nuclear/centrales/espana.html",
        license="Hechos con fuente en data/nucleares/centrales.yaml; Wikidata es CC0 (dominio público)",
        description="Todas las centrales nucleares españolas que han generado electricidad, en funcionamiento o cerradas, y el "
        "almacén de El Cabril: reactores, potencia neta, año de puesta en servicio, estado y cierre (real o previsto en el 7º Plan "
        "General de Residuos Radiactivos y en la Orden TED/864/2026). Coordenadas y código INE contrastados con Wikidata.",
        used_for=["Capa de centrales nucleares"],
    )

    def _query(self) -> str:
        qids = " ".join(f"wd:{s['wikidata']}" for s in load_doc()["sitios"] if s.get("wikidata"))
        return ("SELECT ?s ?coord ?ine WHERE { VALUES ?s { " + qids + " } OPTIONAL { ?s wdt:P625 ?coord } "
                "OPTIONAL { ?s wdt:P131 ?m . ?m wdt:P772 ?ine } }")

    def fetch(self, force=False):
        url = ENDPOINT + "?format=json&query=" + urllib.parse.quote(self._query())
        for attempt in range(3):
            try:
                self.download(url, RAW_FILE, force=force, headers=HEADERS)
                return
            except urllib.error.HTTPError as e:  # the Wikidata check is optional: the yaml stands on its own
                if e.code != 429 or attempt == 2:
                    print(f"    ! Wikidata check skipped: {e}")
                    return
                time.sleep(65)

    def process(self):
        doc = load_doc()
        path = self.raw_dir / RAW_FILE
        files, diffs = [], None
        if path.exists():
            wd = parse_wikidata(json.loads(path.read_text(encoding="utf-8"))["results"]["bindings"])
            diffs, files = crosscheck(doc["sitios"], wd), [RAW_FILE]
            for d in diffs:
                print(f"    ! Wikidata: {d}")
        else:
            print("    Wikidata check not run (no cached answer)")
        return {"vintage": "fichero revisado el " + doc["meta"]["fecha"], "_files": files, "doc": doc, "wikidata_diffs": diffs}

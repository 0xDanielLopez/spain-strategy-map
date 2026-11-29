"""OpenHistoricalMap (OHM): the historical borders of the peninsula for "La Península en la historia".

One Overpass request fetches exactly the relations listed in data/historia/cortes.yaml (cuts and `reserva`), with the
geometry of their member ways and the tags (license, source) of every way. The answer is frozen in data/raw under a
pinned snapshot date: OHM changes every day and the map must not change by itself. The browser never calls OHM.

process() assembles each relation's outer and inner rings from its way chains and reads the licence of every way, and
reads the land (Spain, Portugal, Andorra, Gibraltar, France inside the window) from the Natural Earth countries file
the pipeline already has. Clipping the 3-mile maritime buffer of OHM to that land, simplifying and drawing the cuts is
the job of pipeline/build/historia.py.

Licence rule: OHM is CC0 except features that carry `license=*`. The 79 relations read for the plan have only
CC BY 4.0 ways (IGN boundary lines) and untagged (CC0) ways; CC BY-SA and ODbL ways are NOT allowed (most_restrictive()
raises) and neither is a license value this module does not know.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path

from ..core import fetch
from ..core.geo import geojson_rings
from ..core.miniyaml import load as load_yaml
from ..core.paths import DATA
from ..core.simplify import simplify
from ..core.source import Source, SourceInfo
from .natural_earth import NaturalEarth

ENDPOINT = "https://overpass-api.openhistoricalmap.org/api/interpreter"
USER_AGENT = "spain-strategy-map/1.0 (open-source map project)"
SNAPSHOT = "2026-11-29"  # pinned like natural_earth's TAG: a path built from today's date would re-download a changed database
RAW_FILE = f"{SNAPSHOT}/ohm_relations.json"
CORTES = DATA / "historia" / "cortes.yaml"

# Window of the map (lon/lat): the peninsula, the Balearics and the French side of the Pyrenees. Africa is out.
WINDOW = (-10.0, 35.95, 4.7, 44.0)
LAND_COUNTRIES = {"ESP": "iberia", "PRT": "iberia", "AND": "iberia", "GIB": "iberia", "GBR": "iberia", "FRA": "francia"}
BALEARIC_CENTRE = (1.0, 38.0, 4.8, 40.4)  # a ring whose bbox centre is here is an island, not the peninsula

LINAJES = ("roma", "cartago", "suevos", "visigodos", "bizancio", "al-andalus", "asturias-leon-castilla",
           "pamplona-navarra", "aragon", "cataluna", "portugal", "carolingios", "espana", "zona-republicana",
           "zona-sublevada", "otros")
# Own-traced polygons (cortes.yaml entities with `trazado`): a GeoJSON under data/historia/, one feature per `zona`.
TRAZADO_RE = re.compile(r"^gc/[a-z0-9._-]+\.geojson$")

# licence value (lower case, normalised) -> (canonical name, rank). Higher rank = more restrictive. No tag = CC0.
ALLOWED_LICENCES = {"cc0-1.0": ("CC0-1.0", 0), "cc0": ("CC0-1.0", 0), "cc-by-4.0": ("CC-BY-4.0", 1), "cc by 4.0": ("CC-BY-4.0", 1)}
CANON_ALLOWED = ("CC0-1.0", "CC-BY-4.0")
SIMPLIFY_DEG = 0.0015  # about 150 m: far below the 0.6 km cell of the builder, it only thins the 1.7 million raw points
IGN_MARKERS = ("cnig", "lilim")  # the CC BY 4.0 ways are IGN boundary lines (source=centrodedescargas.cnig.es ... LILIM)


class LicenceError(ValueError):
    """A way carries a licence this project must not redistribute (CC BY-SA, ODbL) or one it does not know."""


def most_restrictive(values) -> str:
    """The most restrictive licence of `values` (None or "" = untagged = CC0-1.0).

    Raises LicenceError for CC BY-SA, ODbL or anything not in ALLOWED_LICENCES: a derived file would have to carry
    that licence, and an unknown value cannot be judged.
    """
    best = ("CC0-1.0", 0)
    for v in values:
        key = (v or "").strip().lower()
        if not key:
            continue
        if key not in ALLOWED_LICENCES:
            raise LicenceError(f"licence {v!r} is not allowed (CC BY-SA, ODbL and unknown values block the build)")
        if ALLOWED_LICENCES[key][1] > best[1]:
            best = ALLOWED_LICENCES[key]
    return best[0]


# ---------------------------------------------------------------- cortes.yaml


def load_cortes(path: Path = CORTES) -> dict:
    """data/historia/cortes.yaml, checked: ids 1..N, fields, lineages, entities with a relation id."""
    doc = load_yaml(path)
    if not isinstance(doc, dict) or not isinstance(doc.get("cortes"), list) or not doc["cortes"]:
        raise ValueError(f"{path}: expected a mapping with a non-empty 'cortes' list")

    def entities(where: str, lst) -> None:
        if not isinstance(lst, list) or not lst:
            raise ValueError(f"{where}: 'entidades' must be a non-empty list")
        for e in lst:
            if isinstance(e, dict) and "trazado" in e:  # own-traced polygon: its name is the lineage's (one place)
                if not (isinstance(e["trazado"], str) and TRAZADO_RE.match(e["trazado"]) and isinstance(e.get("zona"), str)):
                    raise ValueError(f"{where}: a trazado entity needs a path gc/<name>.geojson and a zona, got {e!r}")
                key = f"{e['trazado']}#{e['zona']}"
                extra = set(e) - {"trazado", "zona", "linaje"}
            else:
                if not isinstance(e, dict) or not isinstance(e.get("rel"), int) or not e.get("nombre"):
                    raise ValueError(f"{where}: every entity needs an integer rel and a nombre, got {e!r}")
                key = f"rel {e['rel']}"
                extra = set(e) - {"rel", "nombre", "linaje", "sustituto", "forzar_nombre", "sin_recorte"}
            if e.get("linaje") not in LINAJES:
                raise ValueError(f"{where}: {key} has unknown linaje {e.get('linaje')!r}")
            if extra:
                raise ValueError(f"{where}: {key} has unknown keys {sorted(extra)}")

    last = None
    for i, c in enumerate(doc["cortes"], 1):
        where = f"cut {c.get('id')!r}"
        if c.get("id") != i:
            raise ValueError(f"{where}: ids must be 1..N in order (expected {i})")
        for k in ("year", "label", "titulo", "texto"):
            if c.get(k) in (None, ""):
                raise ValueError(f"{where}: missing {k}")
        # year: the drawn time, also the link (#h=) and the place on the timeline. A decimal (1936.9) places cuts of the
        # same year apart; it must grow from cut to cut so every cut has its own link.
        if isinstance(c["year"], bool) or not isinstance(c["year"], (int, float)):
            raise ValueError(f"{where}: year must be a number")
        if last is not None and c["year"] <= last:
            raise ValueError(f"{where}: year {c['year']} must be greater than the previous cut's {last}")
        last = c["year"]
        entities(where, c.get("entidades"))
        if c.get("antes") is not None:
            if not isinstance(c["antes"], dict) or not c["antes"].get("fecha"):
                raise ValueError(f"{where}: 'antes' needs fecha and entidades")
            entities(where + " antes", c["antes"].get("entidades"))
    ids = {c["id"] for c in doc["cortes"]}
    for h in doc.get("hitos") or []:
        if not isinstance(h, dict) or h.get("corte") not in ids or not h.get("titulo") or not isinstance(h.get("year"), int):
            raise ValueError(f"hito {h!r}: needs year, titulo and a corte that exists")
        if h.get("fuente") is not None and not (isinstance(h["fuente"], str) and h["fuente"].startswith("https://") and " " not in h["fuente"]):
            raise ValueError(f"hito {h!r}: fuente must be one https:// URL")
    if not all(isinstance(x, int) for x in doc.get("reserva") or []):
        raise ValueError("reserva must be a list of relation ids")
    return doc


def used_rel_ids(doc: dict) -> list[int]:
    """Relation ids drawn by some cut (including the 'antes' states), sorted."""
    out = set()
    for c in doc["cortes"]:
        out.update(e["rel"] for e in c["entidades"] if "rel" in e)
        out.update(e["rel"] for e in (c.get("antes") or {}).get("entidades", []) if "rel" in e)
    return sorted(out)


def all_rel_ids(doc: dict) -> list[int]:
    return sorted(set(used_rel_ids(doc)) | set(doc.get("reserva") or []))


def build_query(ids) -> str:
    """The one Overpass query: relations with member geometry, then their member ways with tags (licence, source)."""
    union = "".join(f"rel({i});" for i in ids)
    return f"[out:json][timeout:300];({union})->.r;.r out geom;way(r.r);out tags;"


# ---------------------------------------------------------------- dates


def fmt_date(s: str | None) -> str | None:
    """OHM date text without the zero padding of the year: "0722" -> "722", "-0218-03" -> "-218-03", "0756-05-15" -> "756-05-15"."""
    if not s:
        return None
    m = re.match(r"^(-?)(\d{1,4})((?:-\d{2}){0,2})$", s.strip())
    if not m:
        return s.strip()
    return f"{m.group(1)}{int(m.group(2))}{m.group(3)}"


# ---------------------------------------------------------------- rings


def stitch_rings(ways, snap: int = 5) -> tuple[list[list[tuple[float, float]]], int]:
    """Join way geometries (lists of (lon, lat)) into closed rings.

    Ways may come in any order and direction; chains are joined at identical end points (rounded to `snap`
    decimals). A closed way is a ring on its own. A chain that never closes is closed with a straight segment and
    counted. Returns (rings with first point == last point, number of chains closed by force).
    """
    key = lambda p: (round(p[0], snap), round(p[1], snap))  # noqa: E731
    chains = [list(w) for w in ways if len(w) >= 2]
    rings, forced = [], 0
    by_end: dict = {}
    for i, w in enumerate(chains):
        for end in (key(w[0]), key(w[-1])):
            by_end.setdefault(end, []).append(i)
    used = [False] * len(chains)
    for i in range(len(chains)):
        if used[i]:
            continue
        used[i] = True
        ring = list(chains[i])
        while key(ring[0]) != key(ring[-1]):
            tail = key(ring[-1])
            nxt = next((j for j in by_end.get(tail, []) if not used[j]), None)
            if nxt is None:
                break
            used[nxt] = True
            seg = chains[nxt]
            ring += seg[1:] if key(seg[0]) == tail else seg[-2::-1]
        if key(ring[0]) != key(ring[-1]):
            forced += 1
        ring = ring + [ring[0]] if key(ring[0]) != key(ring[-1]) else ring
        if len(ring) >= 4:
            rings.append(ring)
    return rings, forced


def thin(ring) -> list[list[float]]:
    """A ring thinned to SIMPLIFY_DEG, as [lon, lat] pairs with 5 decimals (still closed)."""
    return [[round(x, 5), round(y, 5)] for x, y in simplify([tuple(p) for p in ring], SIMPLIFY_DEG)]


def parse_relations(raw: dict, wanted) -> dict:
    """Overpass JSON -> {rel id: record}. Record keys: id, name, name_es, start, end, level, licencias (value -> ways),
    licencia (most restrictive, None when blocked), bloqueadas, ign, outer, inner, forced_open, missing_ways,
    sub_relations, n_ways. Rings are lists of [lon, lat]."""
    if raw.get("remark"):
        raise ValueError(f"Overpass answered with a remark (partial result?): {raw['remark']}")
    way_tags = {e["id"]: e.get("tags", {}) for e in raw["elements"] if e["type"] == "way"}
    rels = {e["id"]: e for e in raw["elements"] if e["type"] == "relation"}
    out = {}
    for rid in wanted:
        el = rels.get(rid)
        if el is None:
            continue
        tags = el.get("tags", {})
        outer, inner, missing, subs, n_ways = [], [], 0, 0, 0
        licences: dict[str, int] = {}
        ign = False

        def note(tagset: dict, weight: int = 1):
            nonlocal ign
            lic = (tagset.get("license") or "").strip() or "(sin etiqueta)"
            licences[lic] = licences.get(lic, 0) + weight
            src = (tagset.get("source") or "").lower()
            ign = ign or any(m in src for m in IGN_MARKERS)

        if tags.get("license"):
            note({"license": tags["license"]}, 0)
        for m in el.get("members", []):
            if m["type"] == "relation":
                subs += 1
                continue
            if m["type"] != "way":
                continue
            n_ways += 1
            geom = m.get("geometry")
            if not geom or any(p is None for p in geom):
                missing += 1
                continue
            note(way_tags.get(m["ref"], {}))
            pts = [(p["lon"], p["lat"]) for p in geom]
            role = m.get("role", "")
            (inner if role == "inner" else outer).append(pts)
        rings_o, forced_o = stitch_rings(outer)
        rings_i, forced_i = stitch_rings(inner)
        raw_values = [None if k == "(sin etiqueta)" else k for k in licences]
        blocked = [v for v in raw_values if v and (v.strip().lower() not in ALLOWED_LICENCES)]
        try:
            lic = most_restrictive(raw_values)
        except LicenceError:
            lic = None
        out[rid] = {
            "id": rid,
            "name": tags.get("name"),
            "name_es": tags.get("name:es"),
            "start": fmt_date(tags.get("start_date")),
            "end": fmt_date(tags.get("end_date")),
            "level": tags.get("admin_level"),
            "licencias": licences,
            "licencia": lic,
            "bloqueadas": blocked,
            "ign": ign,
            "outer": [thin(r) for r in rings_o],
            "inner": [thin(r) for r in rings_i],
            "forced_open": forced_o + forced_i,
            "missing_ways": missing,
            "sub_relations": subs,
            "n_ways": n_ways,
        }
    return out


def window_hit(ring, win=WINDOW) -> bool:
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return max(xs) >= win[0] and min(xs) <= win[2] and max(ys) >= win[1] and min(ys) <= win[3]


def classify_land(features) -> dict:
    """Natural Earth country features -> {"peninsula": rings, "islas": rings, "francia": rings} inside WINDOW.

    A Spanish ring whose bbox centre falls outside the window (Canarias, Ceuta, Melilla, the Alborán island) is left out.
    """
    out = {"peninsula": [], "islas": [], "francia": []}
    x0, y0, x1, y1 = WINDOW
    for f in features:
        p = f["properties"]
        group = LAND_COUNTRIES.get(p.get("ADM0_A3")) or LAND_COUNTRIES.get(p.get("SOV_A3"))
        if not group:
            continue
        for ring in geojson_rings(f["geometry"]):
            if not window_hit(ring):
                continue
            cx = (min(q[0] for q in ring) + max(q[0] for q in ring)) / 2
            cy = (min(q[1] for q in ring) + max(q[1] for q in ring)) / 2
            if group == "iberia":
                if not (x0 <= cx <= x1 and y0 <= cy <= y1):
                    continue
                bx0, by0, bx1, by1 = BALEARIC_CENTRE
                key = "islas" if (bx0 <= cx <= bx1 and by0 <= cy <= by1) else "peninsula"
            else:
                key = "francia"
            out[key].append([[round(x, 4), round(y, 4)] for x, y in ring])
    return out


# ---------------------------------------------------------------- the source


class OhmHistoria(Source):
    info = SourceInfo(
        id="ohm_historia",
        title="OpenHistoricalMap (fronteras históricas de la península)",
        publisher="OpenHistoricalMap contributors",
        homepage="https://www.openhistoricalmap.org/",
        license="Dominio público (CC0), salvo partes con licencia CC BY 4.0. Obra derivada de Líneas límite municipales (LILIM) CC-BY 4.0 ign.es (© Instituto Geográfico Nacional de España, CNIG)",
        description="Las relaciones de OpenHistoricalMap que dibujan los cortes del mapa histórico, descargadas una sola vez por Overpass "
        f"(instantánea del {SNAPSHOT}) y congeladas. Se recortan a la costa de Natural Earth y se simplifican; los límites son aproximados.",
        used_for=["La Península en la historia (cortes por años)"],
    )

    def fetch(self, force: bool = False) -> None:
        NaturalEarth().fetch()  # the land the borders are clipped to (cached, normally a no-op)
        dest = self.raw_dir / RAW_FILE
        if dest.exists() and not force:
            return
        ids = all_rel_ids(load_cortes())
        url = f"{ENDPOINT}?data={urllib.parse.quote(build_query(ids), safe="()[];:,.>-")}"
        old = fetch.RETRIES
        fetch.RETRIES = 1  # the public Overpass allows very few requests: never retry on our own
        try:
            self.download(url, RAW_FILE, force=force, headers={"User-Agent": USER_AGENT})
        finally:
            fetch.RETRIES = old
        try:
            raw = json.loads(dest.read_text(encoding="utf-8"))
            if raw.get("remark"):
                raise ValueError(f"Overpass remark: {raw['remark']}")
            got = {e["id"] for e in raw["elements"] if e["type"] == "relation"}
        except (ValueError, KeyError) as exc:
            self.discard(RAW_FILE)
            raise RuntimeError(f"the Overpass answer is not usable ({exc}); discarded, nothing retried") from exc
        print(f"    {len(got)} of {len(ids)} relations returned; missing: {sorted(set(ids) - got) or 'none'}")

    def process(self) -> dict:
        doc = load_cortes()
        wanted = all_rel_ids(doc)
        raw = json.loads((self.raw_dir / RAW_FILE).read_text(encoding="utf-8"))
        rels = parse_relations(raw, wanted)
        used = set(used_rel_ids(doc))
        missing = [i for i in wanted if i not in rels]
        for rid in sorted(used & set(rels)):
            if rels[rid]["licencia"] is None:
                print(f"    ! relation {rid} ({rels[rid]['name']}) has blocked licences {rels[rid]['bloqueadas']}")
        land = classify_land(NaturalEarth()._features("ne_50m_admin_0_countries"))
        print(f"    land rings: " + ", ".join(f"{k} {len(v)}" for k, v in land.items()) + f"; relations {len(rels)} of {len(wanted)}")
        retrieved = (fetch.read_manifest(self.id).get(RAW_FILE) or {}).get("retrieved", SNAPSHOT)[:10]
        return {
            "vintage": f"OpenHistoricalMap, instantánea del {SNAPSHOT}",
            "_files": [RAW_FILE],
            "snapshot": SNAPSHOT,
            "fetched": retrieved,
            "relations": {str(k): v for k, v in rels.items()},
            "missing": missing,
            "land": land,
            "window": list(WINDOW),
        }

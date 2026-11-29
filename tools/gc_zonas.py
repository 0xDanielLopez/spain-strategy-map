#!/usr/bin/env python3
"""Civil War zones (July 1936, end of 1936, end of 1937, summer-autumn 1938) traced from the Atlas Abierto maps.

Build tool, run by hand when a pin changes (it is not part of `pipeline all`). It writes the committed GeoJSON files that
pipeline/build/historia.py reads (cortes.yaml entities with `trazado`): data/historia/gc/zonas-<key>.geojson, key 1936-07,
1936, 1937 and 1938. Run it under the same memory guard as the pipeline:

    uv run python tools/gc_zonas.py [--out DIR] [--qa DIR]

Inputs. Each one is downloaded once into data/raw/gc_zonas/ with core.fetch and pinned by its checksum; a file with
another checksum is never cached and the tool stops.
- Zones: the 4 SVG maps "Atlas Abierto - La Guerra Civil española" on Wikimedia Commons (author as given on Commons:
  Atlasabierto, https://atlasabierto.org; CC BY 4.0), pinned by the sha1 and the upload time of the file revision
  (imageinfo). If the file URL serves a newer revision, the archived revision with the pinned sha1 is looked up in the
  Commons API; if there is none, the tool stops.
- Granada in 1930: the province border of 1930 (layer prov_hist_1930, cod_unit 18) of mapSpainHist: Vall-Prat, P. (2026),
  "Historical municipal boundaries of Spain, 1900-2001", v1.0.0, Zenodo doi:10.5281/zenodo.23663208, CC BY 4.0 (made from
  SIANE, IGN). File mapSpainHist_geometries_v1.0.0.topojson.gz, pinned by the md5 that Zenodo lists.
- Outline: OpenHistoricalMap relation 2860484 (España 1931-1939) of the pinned ohm_historia snapshot (run
  `fetch ohm_historia` first). Its licence must pass the allow list of the history map (CC0, CC BY 4.0): a CC BY-SA, ODbL
  or unknown way stops the tool. GISCO and Natural Earth lines of the SVG are never used: no coast, border or province
  line is copied, only the clip polygons (`clipPath` pcN) that paint each zone, and only inside the OHM outline.

Georeferencing (the 4 SVGs share frame and graticule; the tool checks that the graticule is identical)
- Control points: the intersections of the SVG's own graticule (white path, opacity 0.18): 10 meridians (subpaths 1-10,
  west to east) = MERIDIANOS and 10 parallels (subpaths 11-20, south to north) = PARALELOS.
- Model: degree 3 polynomial each way (px -> lon/lat and lon/lat -> px), least squares.
- Check (not used in the fit): the city markers of the SVG against CIUDADES; the first 5 of CONTROL_CIUDADES present in
  each map are the independent control points. More than 25 km stops the tool.

Zones
- Each `<use href="#pK" fill=... clip-path=url(#pcN)>` paints one colour over the land pK, in document order (the last
  one wins). Peninsula (p2): zona_a = OHM outline inside the union of the zona_a clips; zona_b = the rest
  (Greiner-Hormann clipping, stdlib, in lon/lat).
- Islands and plazas: each OHM ring goes whole to the zone the SVG paints on most of its vertices, with the clips of ITS
  land (p4 Balearics, p1 North Africa). Canarias is not in the atlas: zona_b by rule (in the rebel zone from 18-07-1936).
  Sahara, Ifni and Guinea (in the 1931-39 relation, outside the atlas) are dropped.
- 1937: the hatch `url(#hnor)` is the republican north taken during 1937; the map shows the end of the period, so it
  counts as zona_b.
- p3 = Granada province painted over the peninsula (the 1936 pocket): drawn with the 1930 border of mapSpainHist, never
  with the SVG path; the tool checks that p3 matches that border (median distance <= 3 px).
- zona_a = fill #C7523F of the atlas (its legend: "Zona republicana"), zona_b = fill #3F6FB0 ("Zona sublevada
  (nacional)"). The names and colours the map shows are NOT here: they are the lineages of pipeline/build/historia.py.

Output: one FeatureCollection per map with two MultiPolygon features (zona_a, zona_b) and their provenance in the
properties (licencia, fuente, contorno, provincia_1930, cambios, QA numbers). Coordinates rounded to 4 decimals (about
10 m). The OHM outline keeps its 3-mile maritime buffer: the history builder clips the zones to its Natural Earth land
mask, as it does with every OHM relation. `--qa DIR` writes one HTML per map (original SVG + reprojected zones).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import json
import math
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.core import fetch  # noqa: E402
from pipeline.core.paths import RAW  # noqa: E402
from pipeline.sources.ohm_historia import CANON_ALLOWED, SNAPSHOT as OHM_SNAPSHOT, RAW_FILE as OHM_RAW_FILE  # noqa: E402
from pipeline.sources.ohm_historia import most_restrictive, parse_relations  # noqa: E402

RAW_ID = "gc_zonas"  # data/raw/gc_zonas/ (manifest.json there records url, sha256, pin and retrieval time)
COMMONS = "https://upload.wikimedia.org/wikipedia/commons/"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIKI = "https://commons.wikimedia.org/wiki/File:"
AUTOR = "Atlasabierto"  # the Artist of the 4 files on Commons ("Own work; https://atlasabierto.org")
SITIO = "https://atlasabierto.org"
LICENCIA_ATLAS = "CC-BY-4.0"
# key: (title on Commons, path under COMMONS, sha1 of the pinned revision, upload time of that revision)
MAPS = {
    "1936-07": ("Atlas Abierto - La Guerra Civil española - Julio de 1936 - El golpe de Estado y la división de España.svg",
                "a/ad/Atlas_Abierto_-_La_Guerra_Civil_espa%C3%B1ola_-_Julio_de_1936_-_El_golpe_de_Estado_y_la_divisi%C3%B3n_de_Espa%C3%B1a.svg",
                "ab2d9fc0e244be58336f5a7fa2d8ba4fc842415d", "2026-11-05T09:46:08Z"),
    "1936": ("Atlas Abierto - La Guerra Civil española - 1936 - La guerra se extiende.svg",
             "a/a3/Atlas_Abierto_-_La_Guerra_Civil_espa%C3%B1ola_-_1936_-_La_guerra_se_extiende.svg",
             "e0a66df321b50b8ec5b74d4de4569d704fdb4cbe", "2026-11-05T09:39:13Z"),
    "1937": ("Atlas Abierto - La Guerra Civil española - 1937 - La guerra en el norte.svg",
             "f/fe/Atlas_Abierto_-_La_Guerra_Civil_espa%C3%B1ola_-_1937_-_La_guerra_en_el_norte.svg",
             "958a95699fd23b3881fddc5c533493c062ec3f13", "2026-11-05T09:58:35Z"),
    "1938": ("Atlas Abierto - La Guerra Civil española - 1938 - La República partida en dos.svg",
             "c/c5/Atlas_Abierto_-_La_Guerra_Civil_espa%C3%B1ola_-_1938_-_La_Rep%C3%BAblica_partida_en_dos.svg",
             "b41dedc1388cbb7a125c46f7fcecb92d27fb1902", "2026-11-05T09:34:30Z"),
}
MSH = {
    "titulo": "Historical municipal boundaries of Spain, 1900-2001 (mapSpainHist)", "autor": "Vall-Prat, P. (2026)",
    "doi": "10.5281/zenodo.23663208", "version": "v1.0.0", "licencia": "CC-BY-4.0", "capa": "prov_hist_1930",
    "fichero": "mapSpainHist_geometries_v1.0.0.topojson.gz", "md5": "7fd7f8026f15ead7224abb3bfeb6a5cd",
}
MSH_URL = f"https://zenodo.org/records/23663208/files/{MSH['fichero']}?download=1"
OHM_REL = 2860484  # España 1931-1939
FILL = {"#C7523F": "a", "#3F6FB0": "b"}
LEYENDA = {"a": "Zona republicana", "b": "Zona sublevada (nacional)"}  # the atlas legend, checked; provenance only
RAYADO = {"url(#hnor)": "b"}  # 1937: north taken during 1937 -> at the end of the period, zona_b
# SVG lands painted OVER the peninsula: p3 = Granada province (the 1936 pocket), drawn with the 1930 border of
# mapSpainHist (cod_unit = INE province code), never with the SVG path.
PROVINCIA_OVERLAY = {"p3": "18"}
GRATICULE_MD5_PREFIX = "be3a7183"
MERIDIANOS = list(range(-12, 7, 2))  # degrees of longitude, subpaths 1-10
PARALELOS = list(range(36, 46))  # degrees of latitude, subpaths 11-20
# Centro urbano (lon, lat), redondeado a ~100 m. Solo para COMPROBAR la georreferenciacion, nunca para ajustarla.
CIUDADES = {
    "Madrid": (-3.7038, 40.4168), "Barcelona": (2.1734, 41.3851), "Sevilla": (-5.9845, 37.3891),
    "Bilbao": (-2.9350, 43.2630), "Valencia": (-0.3763, 39.4699), "Zaragoza": (-0.8891, 41.6488),
    "Málaga": (-4.4214, 36.7213), "Burgos": (-3.6966, 42.3439), "Salamanca": (-5.6635, 40.9701),
    "Cartagena": (-0.9857, 37.6057), "Teruel": (-1.1065, 40.3456), "Vinaroz": (0.4747, 40.4705),
    "Lérida": (0.6200, 41.6176), "Castellón": (-0.0513, 39.9864), "Oviedo": (-5.8448, 43.3603),
    "Gijón": (-5.6615, 43.5322), "Santander": (-3.8044, 43.4623), "San Sebastián": (-1.9812, 43.3183),
    "Pamplona": (-1.6440, 42.8125), "Badajoz": (-6.9707, 38.8794), "Toledo": (-4.0273, 39.8628),
    "Guadalajara": (-3.1661, 40.6326), "Guernica": (-2.6769, 43.3171), "Brunete": (-3.9983, 40.4035),
    "Belchite": (-0.7539, 41.3058), "Granada": (-3.5986, 37.1773), "Córdoba": (-4.7794, 37.8882),
    "Cádiz": (-6.2886, 36.5271), "Huesca": (-0.4087, 42.1401), "Almería": (-2.4637, 36.8381),
    "Valladolid": (-4.7245, 41.6523), "La Coruña": (-8.4115, 43.3623), "Melilla": (-2.9381, 35.2923),
    "Ceuta": (-5.3213, 35.8894), "Irún": (-1.7894, 43.3390), "Mérida": (-6.3443, 38.9161),
    "Alicante": (-0.4810, 38.3452), "Murcia": (-1.1307, 37.9922), "Albacete": (-1.8585, 38.9943),
    "Jaén": (-3.7849, 37.7796), "Tarragona": (1.2445, 41.1189), "Gerona": (2.8214, 41.9794),
    "Tortosa": (0.5216, 40.8125), "Gandesa": (0.4370, 41.0526), "Tetuán": (-5.3684, 35.5785),
    "Brihuega": (-2.8697, 40.7607), "Alcañiz": (-0.1333, 41.0511), "León": (-5.5671, 42.5987),
    "Vitoria": (-2.6727, 42.8467), "Talavera de la Reina": (-4.8306, 39.9635), "Cáceres": (-6.3724, 39.4753),
    "Huelva": (-6.9447, 37.2614), "Palma": (2.6502, 39.5696), "Mahón": (4.2652, 39.8885),
}
CONTROL_CIUDADES = ["Madrid", "Barcelona", "Sevilla", "Bilbao", "Valencia", "Zaragoza", "Málaga", "Burgos",
                    "Salamanca", "Cartagena"]
R_KM = 6371.0




# ---------------------------------------------------------------- utilidades geometricas
def hav_km(a, b) -> float:
    la1, la2 = math.radians(a[1]), math.radians(b[1])
    dl, dp = math.radians(b[0] - a[0]), la2 - la1
    h = math.sin(dp / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dl / 2) ** 2
    return 2 * R_KM * math.asin(math.sqrt(h))


def pip(pt, poly) -> bool:
    x, y = pt
    inside, j = False, len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def pip_multi(pt, rings) -> bool:
    return sum(pip(pt, r) for r in rings) % 2 == 1


def signed_area(r) -> float:
    return sum(r[i][0] * r[(i + 1) % len(r)][1] - r[(i + 1) % len(r)][0] * r[i][1] for i in range(len(r))) / 2


def area_km2(r) -> float:
    """Area esferica aproximada de un anillo lon/lat (valor absoluto)."""
    s = 0.0
    for i in range(len(r)):
        (x1, y1), (x2, y2) = r[i], r[(i + 1) % len(r)]
        s += math.radians(x2 - x1) * (2 + math.sin(math.radians(y1)) + math.sin(math.radians(y2)))
    return abs(s) * R_KM * R_KM / 2


def open_ring(r):
    r = [tuple(p) for p in r]
    return r[:-1] if len(r) > 1 and r[0] == r[-1] else r


def densify(r, step):
    out = []
    for i in range(len(r)):
        a, b = r[i], r[(i + 1) % len(r)]
        n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / step))
        out.extend((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n))
    return out


def seg_x(p1, p2, q1, q2):
    rx, ry = p2[0] - p1[0], p2[1] - p1[1]
    sx, sy = q2[0] - q1[0], q2[1] - q1[1]
    d = rx * sy - ry * sx
    if d == 0:
        return None
    qx, qy = q1[0] - p1[0], q1[1] - p1[1]
    t, u = (qx * sy - qy * sx) / d, (qx * ry - qy * rx) / d
    return (t, u) if 0 < t < 1 and 0 < u < 1 else None


def edge_grid(P, cell):
    g: dict = {}
    for j in range(len(P)):
        a, b = P[j], P[(j + 1) % len(P)]
        for cx in range(math.floor(min(a[0], b[0]) / cell), math.floor(max(a[0], b[0]) / cell) + 1):
            for cy in range(math.floor(min(a[1], b[1]) / cell), math.floor(max(a[1], b[1]) / cell) + 1):
                g.setdefault((cx, cy), []).append(j)
    return g


# ---------------------------------------------------------------- Greiner-Hormann (poligonos simples)
class _N:
    __slots__ = ("x", "y", "nx", "pv", "inter", "entry", "nb", "vis")

    def __init__(self, x, y, inter=False):
        self.x, self.y, self.inter = x, y, inter
        self.nx = self.pv = self.nb = None
        self.entry = self.vis = False


def gh(S, C, mode):
    """S op C para anillos simples abiertos. mode: 'and', 'sub' (S - C) u 'or'. Devuelve lista de anillos,
    o None si los bordes no se cruzan (el llamante resuelve la inclusion)."""
    cell = max(max(p[0] for p in C) - min(p[0] for p in C), max(p[1] for p in C) - min(p[1] for p in C)) / 64 or 1.0
    g = edge_grid(C, cell)
    pts, hs, hc = [], {}, {}
    for i in range(len(S)):
        a, b = S[i], S[(i + 1) % len(S)]
        cand = set()
        for cx in range(math.floor(min(a[0], b[0]) / cell), math.floor(max(a[0], b[0]) / cell) + 1):
            for cy in range(math.floor(min(a[1], b[1]) / cell), math.floor(max(a[1], b[1]) / cell) + 1):
                cand.update(g.get((cx, cy), ()))
        for j in cand:
            r = seg_x(a, b, C[j], C[(j + 1) % len(C)])
            if r:
                k = len(pts)
                pts.append((a[0] + r[0] * (b[0] - a[0]), a[1] + r[0] * (b[1] - a[1])))
                hs.setdefault(i, []).append((r[0], k))
                hc.setdefault(j, []).append((r[1], k))
    if not pts:
        return None

    def build(P, hits):
        nodes, by_k = [], {}
        for i, p in enumerate(P):
            nodes.append(_N(p[0], p[1]))
            for _, k in sorted(hits.get(i, [])):
                n = _N(pts[k][0], pts[k][1], True)
                nodes.append(n)
                by_k[k] = n
        for i, n in enumerate(nodes):
            n.nx, n.pv = nodes[(i + 1) % len(nodes)], nodes[i - 1]
        return nodes, by_k

    ns, ks = build(S, hs)
    nc, kc = build(C, hc)
    for k in ks:
        ks[k].nb, kc[k].nb = kc[k], ks[k]

    def mark(nodes, other, invert):
        status = (not pip((nodes[0].x, nodes[0].y), other)) != invert
        for n in nodes:
            if n.inter:
                n.entry, status = status, not status

    mark(ns, C, mode in ("or", "sub"))
    mark(nc, S, mode == "or")
    out = []
    for n0 in ns:
        if not n0.inter or n0.vis:
            continue
        ring, cur = [(n0.x, n0.y)], n0
        while True:
            cur.vis = cur.nb.vis = True
            fwd = cur.entry
            while True:
                cur = cur.nx if fwd else cur.pv
                ring.append((cur.x, cur.y))
                if cur.inter:
                    break
            cur = cur.nb
            if cur.vis:
                break
        out.append(open_ring(ring))
    return [r for r in out if len(r) >= 3 and abs(signed_area(r)) > 1e-12]


def p_and(S, C):
    r = gh(S, C, "and")
    if r is not None:
        return r
    return [S] if pip(S[0], C) else [C] if pip(C[0], S) else []


def p_sub(S, C):
    """Devuelve poligonos [exterior, *huecos]."""
    r = gh(S, C, "sub")
    if r is not None:
        return [[x] for x in r]
    return [] if pip(S[0], C) else [[S, C]] if pip(C[0], S) else [[S]]


def p_union_all(rings):
    out = []
    for r in rings:
        merged = True
        while merged:
            merged = False
            for i, u in enumerate(out):
                res = gh(u, r, "or")
                if res is None:
                    if pip(r[0], u):
                        r = u
                    elif not pip(u[0], r):
                        continue
                else:
                    res.sort(key=lambda x: -abs(signed_area(x)))
                    if len(res) > 1:
                        print(f"  aviso: la union de recortes deja {len(res) - 1} hueco(s); se ignoran", file=sys.stderr)
                    r = res[0]
                out.pop(i)
                merged = True
                break
        out.append(r)
    return out


# ---------------------------------------------------------------- ajuste polinomico
def _terms(u, v):
    return [1.0, u, v, u * u, u * v, v * v, u ** 3, u * u * v, u * v * v, v ** 3]


def _solve(A, b):
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                M[r] = [M[r][k] - f * M[c][k] for k in range(n + 1)]
    return [M[i][n] / M[i][i] for i in range(n)]


class Poly2:
    """(a, b) -> (c, d) con polinomio de grado 3 sobre entradas normalizadas."""

    def __init__(self, src, dst):
        self.m = [sum(p[k] for p in src) / len(src) for k in (0, 1)]
        self.s = [max(abs(p[k] - self.m[k]) for p in src) or 1.0 for k in (0, 1)]
        rows = [_terms(*self._n(p)) for p in src]
        self.coef = []
        for k in (0, 1):
            AtA = [[sum(r[i] * r[j] for r in rows) for j in range(10)] for i in range(10)]
            Atb = [sum(r[i] * d[k] for r, d in zip(rows, dst)) for i in range(10)]
            self.coef.append(_solve(AtA, Atb))

    def _n(self, p):
        return ((p[0] - self.m[0]) / self.s[0], (p[1] - self.m[1]) / self.s[1])

    def __call__(self, p):
        t = _terms(*self._n(p))
        return (sum(c * x for c, x in zip(self.coef[0], t)), sum(c * x for c, x in zip(self.coef[1], t)))


# ---------------------------------------------------------------- SVG
def parse_d(d):
    rings, cur, nums = [], None, []
    for tok in re.findall(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d):
        if tok.isalpha():
            if tok not in "MLZ":
                raise ValueError(f"comando de path no soportado: {tok}")
            if tok == "M":
                cur = []
                rings.append(cur)
            continue
        nums.append(float(tok))
        if len(nums) == 2:
            cur.append(tuple(nums))
            nums = []
    return [r for r in rings if r]


# ---------------------------------------------------------------- pinned inputs
def archived_url(title: str, sha1: str) -> str:
    """URL of the Commons revision of `title` whose sha1 is `sha1` (for a file that got a newer revision)."""
    q = urllib.parse.urlencode({"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "sha1|url|timestamp",
                                "iilimit": "50", "titles": "File:" + title})
    req = urllib.request.Request(f"{COMMONS_API}?{q}", headers={"User-Agent": fetch.USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        doc = json.load(r)
    for page in doc.get("query", {}).get("pages", {}).values():
        for ii in page.get("imageinfo", []):
            if ii.get("sha1") == sha1:
                return ii["url"].split("?")[0]
    raise SystemExit(f"Commons has no revision of {title!r} with sha1 {sha1}: review the pin in MAPS")


def fetch_svg(key) -> tuple[str, Path]:
    title, path, sha1, _ = MAPS[key]
    rel = f"commons/{sha1}.svg"
    try:
        dest = fetch.download(RAW_ID, COMMONS + path, rel, expect_binary=True, expect_hash=("sha1", sha1))
    except fetch.ChecksumError as exc:
        if (RAW / RAW_ID / rel).exists():
            raise SystemExit(str(exc)) from exc
        print(f"  {key}: the file URL serves another revision; looking up the pinned one")
        dest = fetch.download(RAW_ID, archived_url(title, sha1), rel, expect_binary=True, expect_hash=("sha1", sha1))
    return dest.read_text(encoding="utf-8"), dest


def load_outline():
    """OHM relation OHM_REL of the pinned ohm_historia snapshot: (record, path). Stops on a blocked licence."""
    f = RAW / "ohm_historia" / OHM_RAW_FILE
    if not f.exists():
        raise SystemExit(f"{f} is missing: run `python -m pipeline fetch ohm_historia` first")
    rec = parse_relations(json.loads(f.read_text(encoding="utf-8")), [OHM_REL]).get(OHM_REL)
    if rec is None:
        raise SystemExit(f"relation {OHM_REL} is not in {f}: add it to cortes.yaml and re-fetch ohm_historia")
    if rec["licencia"] not in CANON_ALLOWED:
        raise SystemExit(f"relation {OHM_REL} has blocked licences {rec['bloqueadas']}: the licence filter is never relaxed")
    if rec["inner"]:
        raise NotImplementedError(f"relation {OHM_REL} has {len(rec['inner'])} inner rings")
    return rec, f


_PROV: dict = {}


def province_ring_1930(code: str):
    """Exterior ring (lon/lat) of the 1930 province `code` (INE) in mapSpainHist, and its properties."""
    if code not in _PROV:
        f = fetch.download(RAW_ID, MSH_URL, f"mapspainhist-{MSH['version']}/{MSH['fichero']}", expect_binary=True,
                           expect_hash=("md5", MSH["md5"]))
        topo = json.loads(gzip.decompress(f.read_bytes()))
        if topo.get("type") != "Topology" or "transform" in topo:
            raise ValueError("mapSpainHist: expected an unquantised TopoJSON Topology")
        geoms = [g for g in topo["objects"][MSH["capa"]]["geometries"] if g["properties"].get("cod_unit") == code]
        if len(geoms) != 1:
            raise ValueError(f"mapSpainHist {MSH['capa']}: {len(geoms)} geometries with cod_unit {code}")
        g = geoms[0]
        _PROV[code] = (topo_exterior(topo["arcs"], g), g["properties"])
        print(f"  provincia {code} ({g['properties'].get('nom')}) de 1930: {len(_PROV[code][0])} vertices (mapSpainHist)")
    return _PROV[code]


def topo_exterior(arcs, g):
    """Largest exterior ring of a TopoJSON Polygon / MultiPolygon with absolute coordinates (arc ~i = arc i reversed)."""
    def ring(idx):
        pts = []
        for i in idx:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.extend(a if not pts else a[1:])
        return open_ring(pts)

    polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"] if g["type"] == "MultiPolygon" else None
    if polys is None:
        raise ValueError(f"unexpected TopoJSON geometry {g['type']}")
    return max((ring(p[0]) for p in polys), key=lambda r: abs(signed_area(r)))


def msh_source(code, props) -> dict:
    return {"titulo": MSH["titulo"], "autor": MSH["autor"], "doi": MSH["doi"], "version": MSH["version"],
            "licencia": MSH["licencia"], "capa": MSH["capa"], "cod_unit": code, "nombre": props.get("nom"),
            "fichero": MSH["fichero"], "md5": MSH["md5"]}


def parse_svg(s: str) -> dict:
    defs = {m.group(1): parse_d(m.group(2)) for m in re.finditer(r'<path id="(\w+)" d="([^"]*)"', s)}
    clips, spans = {}, []
    for m in re.finditer(r'<clipPath id="(\w+)"[^>]*>(.*?)</clipPath>', s, re.S):
        spans.append(m.span())
        d = re.search(r' d="([^"]*)"', m.group(2))
        if d:
            rr = parse_d(d.group(1))
            if len(rr) != 1 and m.group(1).startswith("pc"):
                raise ValueError(f"{m.group(1)}: {len(rr)} anillos (se espera 1)")
            clips[m.group(1)] = rr
    uses = []
    for m in re.finditer(r"<use ([^>]*)>", s):
        if any(a <= m.start() < b for a, b in spans):
            continue
        a = m.group(1)
        href = re.search(r'href="#(\w+)"', a)
        fill = re.search(r' fill="([^"]*)"', a)
        clip = re.search(r'clip-path="url\(#(\w+)\)"', a)
        if not href or not fill or href.group(1) not in ("p1", "p2", "p3", "p4"):
            continue
        f = fill.group(1)
        cls = FILL.get(f) or RAYADO.get(f)
        if cls is None:
            raise ValueError(f"relleno desconocido {f}")
        uses.append({"base": href.group(1), "fill": f, "cls": cls, "clip": clip.group(1) if clip else None})
    grat = re.search(r'<path d="([^"]*)" style="fill:none;[^"]*stroke:rgb\(255, 255, 255\);stroke-width:0\.72px;stroke-opacity:0\.18', s).group(1)
    prov = re.search(r'<path d="([^"]*)" fill="none" stroke="#10213a"', s).group(1)
    legend_at = s.find('id="lgsvg"')
    for col, label in (("#C7523F", LEYENDA["a"]), ("#3F6FB0", LEYENDA["b"])):
        if not re.search(re.escape(col) + r'".{0,3000}?>' + re.escape(label) + "<", s[legend_at:], re.S):
            raise ValueError(f"la leyenda ya no asocia {col} a '{label}'")
    markers = []
    for m in re.finditer(r'<circle cx="([\d.]+)" cy="([\d.]+)"|<path d="M0,0 l2\.4,5[^"]*" transform="translate\(([\d.]+),([\d.]+)\)([^"]*)"([^>]*)>', s):
        if legend_at != -1 and m.start() > legend_at:
            continue
        t = re.search(r"<text[^>]*>(.*?)</text>", s[m.end():m.end() + 3000], re.S)
        label = html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else ""
        if m.group(1):
            kind, x, y = "capital", float(m.group(1)), float(m.group(2))
        else:
            kind = "ciudad" if "scale" in m.group(5) else "evento"
            x, y = float(m.group(3)), float(m.group(4))
        markers.append({"label": label, "name": label.split(" (")[0].strip(), "kind": kind, "px": (x, y)})
    return {"defs": defs, "clips": clips, "uses": uses, "grat": grat, "prov": parse_d(prov), "markers": markers}


def georef(grat_d: str):
    subs = parse_d(grat_d)
    if len(subs) != len(MERIDIANOS) + len(PARALELOS):
        raise ValueError(f"reticula con {len(subs)} lineas")
    mer, par = subs[:len(MERIDIANOS)], subs[len(MERIDIANOS):]
    gcp = []
    for i, m in enumerate(mer):
        for j, p in enumerate(par):
            for a in range(len(m) - 1):
                hit = None
                for b in range(len(p) - 1):
                    r = seg_x(m[a], m[a + 1], p[b], p[b + 1])
                    if r:
                        hit = (m[a][0] + r[0] * (m[a + 1][0] - m[a][0]), m[a][1] + r[0] * (m[a + 1][1] - m[a][1]))
                        break
                if hit:
                    gcp.append((hit, (float(MERIDIANOS[i]), float(PARALELOS[j]))))
                    break
    px, ll = [g[0] for g in gcp], [g[1] for g in gcp]
    inv, fwd = Poly2(px, ll), Poly2(ll, px)
    res = [hav_km(inv(p), q) for p, q in gcp]
    resf = [math.hypot(fwd(q)[0] - p[0], fwd(q)[1] - p[1]) for p, q in gcp]
    km_px = hav_km(inv((600, 400)), inv((601, 400)))
    return inv, fwd, {"n_gcp": len(gcp), "rms_km": math.sqrt(sum(r * r for r in res) / len(res)), "max_km": max(res),
                      "fwd_rms_px": math.sqrt(sum(r * r for r in resf) / len(resf)), "km_por_px": km_px}


def ring_region(r):
    xs, ys = [p[0] for p in r], [p[1] for p in r]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    if max(xs) < -13.0 and min(ys) > 27.4 and max(ys) < 29.5:
        return "canarias"
    if 34.0 < cy < 36.0 and -6.5 < cx < -2.0:
        return "africa"  # Ceuta, Melilla, penones y el Protectorado (la relacion OHM de 1931-39 lo incluye)
    if -10.0 <= cx <= 4.6 and 35.8 <= cy <= 44.0:
        return "iberia"
    return None  # Sahara, Ifni y Guinea: fuera del atlas y de la ventana del mapa


# ---------------------------------------------------------------- zones
def paint(svg, base, pt):
    cls = None
    for u in svg["uses"]:
        if u["base"] == base and (u["clip"] is None or pip(pt, svg["clips"][u["clip"]][0])):
            cls = u["cls"]
    return cls


def build_map(key, svg, inv, fwd, rings, gstats):
    notes, a_polys, b_polys, ring_log = [], [], [], []
    main = max(rings, key=area_km2)
    # 1) peninsula: recorte poligonal
    uses2 = [u for u in svg["uses"] if u["base"] == "p2"]
    if not uses2 or uses2[0]["clip"] is not None or uses2[0]["cls"] != "b":
        raise ValueError("p2 no empieza con un relleno zona_b sin recorte")
    seen_a = False
    for u in uses2[1:]:
        if u["cls"] == "a":
            seen_a = True
        elif seen_a:
            raise NotImplementedError("recorte zona_b pintado despues de uno zona_a en p2")
        if u["fill"] in RAYADO:
            notes.append(f"recorte {u['clip']} rayado en el atlas (conquistado durante el periodo) -> zona_b")
    red = []
    for k, u in enumerate(u for u in uses2 if u["cls"] == "a"):
        ll = [inv(p) for p in densify(svg["clips"][u["clip"]][0], 2.0)]
        red.append([(x + (k + 1) * 1.1e-7, y + (k + 1) * 1.3e-7) for x, y in ll])
    union = p_union_all(red)
    pieces_b = [[main]]
    for U in union:
        a_polys += [[r] for r in p_and(main, U)]
        nxt = []
        for poly in pieces_b:
            if len(poly) > 1:
                raise NotImplementedError("pieza zona_b con huecos")
            nxt += p_sub(poly[0], U)
        pieces_b = nxt
    b_polys += pieces_b
    for u in svg["uses"]:
        if u["base"] not in PROVINCIA_OVERLAY:
            continue
        code = PROVINCIA_OVERLAY[u["base"]]
        G, gprops = province_ring_1930(code)
        gpx = [fwd(p) for p in G]
        dev = sorted(min(math.hypot(q[0] - g[0], q[1] - g[1]) for g in gpx) for q in svg["defs"][u["base"]][0])
        med = dev[len(dev) // 2]
        if med > 3.0:
            raise SystemExit(f"{u['base']} does not match the 1930 province {code} of mapSpainHist (median {med:.1f} px)")
        parts = p_and(G, [inv(p) for p in densify(svg["clips"][u["clip"]][0], 2.0)]) if u["clip"] else [G]
        parts = [m for P in parts for m in p_and(main, P)]
        for P in parts:
            for lst in (a_polys, b_polys):
                if any(len(poly) > 1 for poly in lst):
                    raise NotImplementedError("pieza con huecos antes de una superposicion")
                lst[:] = [x for poly in lst for x in p_sub(poly[0], P)]
            (a_polys if u["cls"] == "a" else b_polys).append([P])
        notes.append(f"{u['base']}+{u['clip']} pintado {u['cls']}: provincia {code} con el limite de 1930 de mapSpainHist "
                     f"(mediana a {u['base']} {med:.1f} px), no el path del SVG")
        svg["_provincia"] = msh_source(code, gprops)
    # 2) resto de anillos, enteros
    base_rings = {b: svg["defs"][b] for b in ("p1", "p2", "p3", "p4") if b in svg["defs"]}
    for r in rings:
        if r is main:
            continue
        reg = ring_region(r)
        sample = r[:: max(1, len(r) // 60)]
        pxs = [fwd(p) for p in sample]
        votes = {b: sum(pip_multi(q, rr) for q in pxs) for b, rr in base_rings.items()}
        base = max(votes, key=votes.get)
        if votes[base] == 0:
            base = {"iberia": "p4" if r[0][0] > 1.0 and r[0][1] < 40.3 else "p2", "africa": "p1"}.get(reg)
        if reg == "canarias":
            cls, why = "b", "regla: Canarias no aparece en el atlas; sublevada desde el 18-07-1936"
        elif base is None:
            ring_log.append({"descartado": True, "bbox": _bbox(r)})
            continue
        else:
            cl = [paint(svg, base, q) for q in pxs]
            na = sum(c == "a" for c in cl)
            nb = sum(c == "b" for c in cl)
            cls = "a" if na > nb else "b"
            why = f"{base} votos a={na} b={nb} sin_pintar={len(cl) - na - nb}"
        (a_polys if cls == "a" else b_polys).append([r])
        ring_log.append({"region": reg, "cls": cls, "por": why, "km2": round(area_km2(r), 1), "bbox": _bbox(r)})
    return a_polys, b_polys, notes, ring_log




def _bbox(r):
    return [round(min(p[0] for p in r), 2), round(min(p[1] for p in r), 2), round(max(p[0] for p in r), 2), round(max(p[1] for p in r), 2)]


def front_stats(a_polys, ohm_pts, fwd, prov, km_px):
    """Frente = vertices de zona_a que no son del contorno OHM. Mide su longitud y que parte cae a <= 1 px de la
    linea de provincias del SVG (comparacion; esos vertices NO se usan)."""
    segs = [(r[i], r[i + 1]) for r in prov for i in range(len(r) - 1)]
    cell, g = 4.0, {}
    for k, (a, b) in enumerate(segs):
        for cx in range(math.floor(min(a[0], b[0]) / cell), math.floor(max(a[0], b[0]) / cell) + 1):
            for cy in range(math.floor(min(a[1], b[1]) / cell), math.floor(max(a[1], b[1]) / cell) + 1):
                g.setdefault((cx, cy), []).append(k)

    def dist(p):
        best = 9e9
        cx, cy = math.floor(p[0] / cell), math.floor(p[1] / cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for k in g.get((cx + dx, cy + dy), ()):
                    (ax, ay), (bx, by) = segs[k]
                    vx, vy = bx - ax, by - ay
                    L = vx * vx + vy * vy
                    t = 0 if L == 0 else max(0, min(1, ((p[0] - ax) * vx + (p[1] - ay) * vy) / L))
                    best = min(best, math.hypot(p[0] - ax - t * vx, p[1] - ay - t * vy))
        return best

    total = near = 0.0
    for poly in a_polys:
        r = poly[0]
        for i in range(len(r)):
            p, q = r[i], r[(i + 1) % len(r)]
            if (round(p[0], 5), round(p[1], 5)) in ohm_pts or (round(q[0], 5), round(q[1], 5)) in ohm_pts:
                continue
            L = hav_km(p, q)
            total += L
            mid = fwd(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2))
            if dist(mid) <= 1.0:
                near += L
    return {"frente_km": round(total), "frente_sobre_provincias_svg_pct": round(100 * near / total, 1) if total else None,
            "tolerancia_km": round(km_px, 2)}


def to_geojson_polys(polys):
    out = []
    for poly in polys:
        rings = []
        for i, r in enumerate(poly):
            r = list(r)
            if (signed_area(r) > 0) != (i == 0):
                r.reverse()
            rr = [[round(x, 4), round(y, 4)] for x, y in r]
            rr = [p for k, p in enumerate(rr) if k == 0 or p != rr[k - 1]]
            rr.append(rr[0])
            rings.append(rr)
        out.append(rings)
    return out


def qa_html(key, svg_name, a_polys, b_polys, fwd, markers):
    def path(polys):
        return " ".join("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in (fwd(p) for p in r[:: max(1, len(r) // 4000)])) + "Z"
                        for poly in polys for r in poly)
    cross = "".join(f'<path d="M{x - 5:.1f},{y:.1f}h10M{x:.1f},{y - 5:.1f}v10" stroke="#f0f" stroke-width="1.5"/>'
                    for m in markers if m["name"] in CIUDADES for x, y in [fwd(CIUDADES[m["name"]])])
    return f"""<!doctype html><meta charset="utf-8"><title>gc qa {key}</title>
<body style="margin:0;background:#fff"><div style="position:relative;width:1200px;height:942px">
<img src="{svg_name}" style="position:absolute;left:0;top:0;width:1200px;height:941.6px">
<svg viewBox="0 0 1200 941.6" width="1200" height="941.6" style="position:absolute;left:0;top:0">
<path d="{path(b_polys)}" fill="none" stroke="#000" stroke-width="1" stroke-dasharray="3 2" fill-rule="evenodd"/>
<path d="{path(a_polys)}" fill="#ffd400" fill-opacity=".35" stroke="#ffd400" stroke-width="1.8" fill-rule="evenodd"/>
{cross}<text x="10" y="20" font-size="14" font-family="sans-serif" fill="#000" stroke="#fff" stroke-width="3" paint-order="stroke">QA {key}: zona_a = amarillo, zona_b = borde negro discontinuo, + magenta = ciudad real reproyectada</text>
</svg></div></body>"""




def cambios_text(key, notes, provincia) -> str:
    """What this project changed in the atlas map (CC BY 4.0 asks for it), in the words the site shows."""
    out = ["georreferenciado con la retícula del propio mapa",
           f"zonas recortadas sobre el contorno de OpenHistoricalMap (relación {OHM_REL}), sin copiar costas, fronteras ni "
           "límites provinciales del mapa",
           "Canarias en la zona sublevada por regla (el mapa no la dibuja)"]
    if any("rayado" in n for n in notes):
        out.append("el norte rayado (ocupado a lo largo de 1937) se cuenta en la zona sublevada")
    if provincia:
        out.append("la bolsa de Granada sigue el límite provincial de 1930 de mapSpainHist")
    out.append("coordenadas redondeadas a unos 10 m; el mapa del sitio las recorta a la costa y las simplifica")
    return "; ".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "historia" / "gc")
    ap.add_argument("--qa", type=Path, default=None, help="folder for one QA HTML per map")
    args = ap.parse_args(argv)
    rec, snap = load_outline()
    rings_all = [open_ring(r) for r in rec["outer"]]
    print(f"OHM outline {OHM_REL} {rec['name']} {rec['start']}..{rec['end']} ({len(rings_all)} outer rings, licence "
          f"{rec['licencia']}) from data/raw/ohm_historia/{OHM_RAW_FILE}")
    rings, dropped = [], []
    for r in rings_all:
        (rings if ring_region(r) else dropped).append(r)
    for r in dropped:
        print(f"  dropped (outside the atlas: Sahara, Ifni or Guinea): bbox {_bbox(r)}")
    outline_notes = [
        "Canarias no aparece en el atlas: zona_b por regla (sublevada desde el 18-07-1936)",
        f"Protectorado de Marruecos, Ceuta y Melilla: zona_b segun el atlas; se conservan porque la relacion {OHM_REL} los incluye",
        f"descartados {len(dropped)} anillos de la relacion fuera del atlas (Sahara, Ifni, Guinea)",
        "el contorno OHM incluye mar territorial: el builder de historia lo recorta a su mascara de tierra; area_km2 no es solo tierra",
    ]
    ohm_pts = {(round(p[0], 5), round(p[1], 5)) for r in rings for p in r}
    svgs, paths, summary = {}, {}, {}
    for key in MAPS:
        text, paths[key] = fetch_svg(key)
        svgs[key] = parse_svg(text)
    gm = {hashlib.md5(v["grat"].encode()).hexdigest() for v in svgs.values()}
    if len(gm) != 1 or not next(iter(gm)).startswith(GRATICULE_MD5_PREFIX):
        raise SystemExit(f"the graticule differs between maps or from the pinned one: {gm}")
    inv, fwd, gstats = georef(next(iter(svgs.values()))["grat"])
    print("georeferencing (graticule):", json.dumps({k: round(v, 3) for k, v in gstats.items()}))
    licencia = most_restrictive([rec["licencia"], LICENCIA_ATLAS, MSH["licencia"]])
    if licencia not in CANON_ALLOWED:
        raise SystemExit(f"licence {licencia} is not allowed")
    args.out.mkdir(parents=True, exist_ok=True)
    for key, svg in svgs.items():
        title, path, sha1, up = MAPS[key]
        checks = []
        for m in svg["markers"]:
            base = next((b for b in ("p4", "p1", "p2") if b in svg["defs"] and pip_multi(m["px"], svg["defs"][b])), "p2")
            m["zona"] = paint(svg, base, m["px"])
            if m["name"] in CIUDADES and m["kind"] != "evento":
                checks.append((m["name"], round(hav_km(inv(m["px"]), CIUDADES[m["name"]]), 1)))
        ctrl = sorted((c for c in checks if c[0] in CONTROL_CIUDADES), key=lambda c: CONTROL_CIUDADES.index(c[0]))[:5]
        if ctrl and max(c[1] for c in ctrl) > 25:
            raise SystemExit(f"{key}: control error too high {ctrl}: review MERIDIANOS/PARALELOS")
        a_polys, b_polys, notes, ring_log = build_map(key, svg, inv, fwd, rings, gstats)
        fs = front_stats(a_polys, ohm_pts, fwd, svg["prov"], gstats["km_por_px"])
        area_a = sum(area_km2(p[0]) - sum(area_km2(h) for h in p[1:]) for p in a_polys)
        area_b = sum(area_km2(p[0]) - sum(area_km2(h) for h in p[1:]) for p in b_polys)
        provincia = svg.get("_provincia")
        common = {
            "corte": key, "aproximado": True, "licencia": licencia,
            "fuente": {"titulo": title, "url": WIKI + title.replace(" ", "_"), "fichero": COMMONS + path, "autor": AUTOR,
                       "sitio": SITIO, "licencia": LICENCIA_ATLAS, "sha1": sha1, "revision": up},
            "contorno": {"fuente": "OpenHistoricalMap", "ohm_relacion": OHM_REL, "nombre": rec["name"], "inicio": rec["start"],
                         "fin": rec["end"], "licencia": rec["licencia"], "ign": rec["ign"], "instantanea": OHM_SNAPSHOT},
            "provincia_1930": provincia,
            "cambios": cambios_text(key, notes, provincia),
            "metodo": "reticula del SVG -> polinomio de grado 3; contorno OHM cortado por los recortes de zona del atlas",
            "georref_rms_km": round(gstats["rms_km"], 2),
            "control_km": dict(ctrl),
            "notas": outline_notes + notes,
        }
        feats = []
        for z, polys, fill, area in (("zona_a", a_polys, "#C7523F", area_a), ("zona_b", b_polys, "#3F6FB0", area_b)):
            props = {"zona": z, "atlas_fill": fill, "atlas_leyenda": LEYENDA[z[-1]], "area_km2": round(area), **common}
            feats.append({"type": "Feature", "properties": props,
                          "geometry": {"type": "MultiPolygon", "coordinates": to_geojson_polys(polys)}})
        out = args.out / f"zonas-{key}.geojson"
        out.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":")) + "\n",
                       encoding="utf-8")
        summary[key] = {"zona_a_km2": round(area_a), "zona_b_km2": round(area_b),
                        "zona_a_pct": round(100 * area_a / (area_a + area_b), 1), "piezas_a": len(a_polys),
                        "piezas_b": len(b_polys), "control_km": ctrl, "resto_ciudades_km": [c for c in checks if c not in ctrl],
                        "marcadores": [(m["label"], m["kind"], m["zona"]) for m in svg["markers"]], **fs,
                        "anillos": ring_log, "notas": notes, "fichero": str(out.relative_to(ROOT)) if out.is_relative_to(ROOT) else str(out),
                        "bytes": out.stat().st_size}
        if args.qa:
            args.qa.mkdir(parents=True, exist_ok=True)
            (args.qa / f"{key}.svg").write_bytes(paths[key].read_bytes())
            (args.qa / f"gc-qa-{key}.html").write_text(qa_html(key, f"{key}.svg", a_polys, b_polys, fwd, svg["markers"]))
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

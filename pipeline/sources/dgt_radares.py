"""Fixed speed cameras of the DGT (National Access Point, DATEX II 1.0 XML, CC BY): the inventory of fixed cabins and of average-speed sections.

The file `PredefinedLocationsPublication/radares` has two sets: `CabinasCinemometro` (a point each) and
`CinemometrosVelocidadMedia` (a segment each: the section between two points). `process` keeps, for each one: the road,
the kilometre point (`referencePointDistance`, in metres), the type, and the direction of travel when the file names it
(`directionNamed`, set for 4 of 10). A section has the middle of its two ends as its position and the kilometre points of both.
The DGT has no cameras in Cataluña or the Basque Country (they have their own traffic services): the layer says so.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET

from ..core.source import Source, SourceInfo

UA = "spain-strategy-map/1.0 (open-source map project)"
URL = "https://nap.dgt.es/datex2/dgt/PredefinedLocationsPublication/radares/content.xml"
RAW_FILE = "radares.xml"
NS = {"d": "http://datex2.eu/schema/1_0/1_0"}
SMALL = {"de", "del", "la", "las", "el", "los", "y", "e", "i", "o"}
FIXES = {"Acoruña": "A Coruña"}  # a typo of the file (the same place is "A Coruña" elsewhere in it)
# INE codes of Araba, Barcelona, Girona, Gipuzkoa, Lleida, Tarragona and Bizkaia: no camera of the DGT there (the layer note says so)
NOT_COVERED = {"1", "8", "17", "20", "25", "43", "48"}
SETS = {"GUID_Inventario_CabinasCinemometro": 0, "GUID_Inventario_CinemometrosVelocidadMedia": 1}


def _t(el, path) -> str:
    n = el.find(path, NS)
    return (n.text or "").strip() if n is not None else ""


def title_case(s: str) -> str:
    """'A CORUÑA' -> 'A Coruña', 'ALCALÁ DE HENARES' -> 'Alcalá de Henares', 'VITORIA-GASTEIZ' -> 'Vitoria-Gasteiz', "L'ALCÚDIA" -> "L'Alcúdia".

    Every run of letters gets a capital, except the small words of a name (not the first). A text already in lower case or with digits is kept."""
    s = re.sub(r"\s+", " ", s.strip())
    if not s or any(c.isdigit() for c in s) or not s.isupper():
        return s
    first = True

    def word(m):
        nonlocal first
        w, lead = m.group(0).lower(), first
        first = False
        return w if w in SMALL and not lead else w.capitalize()

    return re.sub(r"[^\W\d_]+", word, s)


def _km(ref) -> float | None:
    try:
        m = float(_t(ref, "d:referencePointDistance"))
    except ValueError:
        return None
    return round(m / 1000, 3) if m >= 0 else None


def provinces(root: ET.Element) -> set:
    """INE province codes (no leading zero, as the file writes them) of every reference point."""
    return {(n.text or "").strip().lstrip("0") for n in root.iter("{%s}provinceINEIdentifier" % NS["d"])}


def parse(root: ET.Element) -> list:
    """Items [road, lon, lat, kind (0 fixed, 1 section), km, km_end or None, direction], sorted by road then kilometre."""
    out = []
    for pset in root.iterfind(".//d:predefinedLocationSet", NS):
        kind = SETS.get(pset.get("id"))
        if kind is None:
            raise ValueError(f"unknown set {pset.get('id')!r}")
        for pl in pset.findall("d:predefinedLocation", NS):
            pts = [(float(c.find("d:longitude", NS).text), float(c.find("d:latitude", NS).text)) for c in pl.iter("{%s}pointCoordinates" % NS["d"])]
            refs = list(pl.iter("{%s}referencePoint" % NS["d"]))
            if not pts or not refs or (kind == 1) != (len(refs) == 2):
                continue
            lon, lat = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            road = _t(refs[0], "d:roadNumber") or _t(refs[0], "d:roadName/d:value")
            ks = [_km(r) for r in refs]
            if not road or ks[0] is None:
                continue
            sentido = title_case(_t(refs[0], "d:referencePointExtension/d:ExtendedReferencePoint/d:directionNamed"))
            sentido = FIXES.get(sentido, sentido)
            end = None
            if kind == 1 and ks[1] is not None and ks[1] != ks[0]:
                ks = sorted(ks)
                end = ks[1]
            out.append([road, round(lon, 4), round(lat, 4), kind, ks[0], end, sentido])
    out.sort(key=lambda r: (r[0], r[4], r[3], r[1], r[2]))
    return out


class DgtRadares(Source):
    info = SourceInfo(
        id="dgt_radares",
        title="DGT: radares fijos y de tramo (Punto de Acceso Nacional)",
        publisher="Dirección General de Tráfico (DGT)",
        homepage="https://nap.dgt.es/en/dataset/radares-fijos-dgt",
        license="Creative Commons Reconocimiento (CC BY); condiciones de uso en https://www.dgt.es/contenido/aviso-legal/",
        description="Inventario DATEX II de las cabinas de radar fijo y de los tramos de velocidad media de las carreteras de la DGT: "
        "carretera, punto kilométrico, tipo y, si lo dice, sentido. No incluye Cataluña ni el País Vasco.",
        used_for=["Capa de radares de la DGT"],
    )

    def fetch(self, force=False):
        self.download(URL, RAW_FILE, force=force, headers={"User-Agent": UA, "Accept": "application/xml"}, expect_binary=True)

    def process(self):
        root = ET.fromstring((self.raw_dir / RAW_FILE).read_bytes())
        items = parse(root)
        extra = provinces(root) & NOT_COVERED
        if extra:
            raise ValueError(f"the DGT file now has cameras in provinces {sorted(extra)}: the layer note says it has none in Cataluña or the País Vasco; update the note")
        manifest = json.loads((self.raw_dir / "manifest.json").read_text(encoding="utf-8"))
        date = manifest[RAW_FILE]["retrieved"][:10]
        pub = _t(root, ".//d:publicationTime")[:10]
        print(f"    {len(items)} cameras ({sum(1 for i in items if i[3] == 0)} fixed, {sum(1 for i in items if i[3] == 1)} sections), file published {pub}")
        return {"vintage": "Inventario de radares de la DGT descargado el " + date, "_files": [RAW_FILE], "date": date, "published": pub, "items": items}

"""Electric vehicle charging sites of the MITERD (National Access Point of the DGT, DATEX II 3 XML, CC BY 4.0).

The file `miterd/EnergyInfrastructureTablePublication/electrolineras.xml` lists one `energyInfrastructureSite` per place: the operator (a company or an
institution), the address with the municipality, a point on the map and, inside, the charging points (`refillPoint`) with their connectors and
`maxPowerAtSocket` (watts). `process` keeps for each site: position, operator, municipality, the highest power of its connectors (kW), the number of
charging points and the number of connectors. It keeps no site name, no street and no opening hours: the operator is the name the page shows.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET

from ..core.source import Source, SourceInfo
from .dgt_radares import title_case

UA = "spain-strategy-map/1.0 (open-source map project)"
URL = "https://nap.dgt.es/datex2/v3/miterd/EnergyInfrastructureTablePublication/electrolineras.xml"
RAW_FILE = "electrolineras.xml"
NS = {
    "e": "http://datex2.eu/schema/3/energyInfrastructure", "f": "http://datex2.eu/schema/3/facilities", "c": "http://datex2.eu/schema/3/common",
    "l": "http://datex2.eu/schema/3/locationReferencing", "x": "http://datex2.eu/schema/3/locationExtension",
}
LAT, LON = (27.0, 44.5), (-19.0, 5.0)  # Spain with the Canary Islands: a point outside is a wrong coordinate in the file


ARTICLE = re.compile(r"^(.+), (La|Las|El|Los|Les|Els|L'|A|O|As|Os|Es|Sa|Ses|Na)$", re.I)


def muni_name(s: str) -> str:
    """'Acebeda, La' -> 'La Acebeda', "Alcora, l'" -> "L'Alcora" (the file writes the article of a name after a comma, as the INE does)."""
    m = ARTICLE.match(s.strip())
    if not m:
        return s.strip()
    art = m.group(2)
    art = art[0].upper() + art[1:].lower()
    return art + ("" if art.endswith("'") else " ") + m.group(1)


def _line(site, label: str) -> str:
    """The text of the address line that starts with `label:` ('Municipio: Palma' -> 'Palma')."""
    for t in site.iterfind(".//x:addressLine/x:text/c:values/c:value", NS):
        s = (t.text or "").strip()
        if s.startswith(label + ":"):
            return " ".join(s[len(label) + 1:].split())
    return ""


def parse(root: ET.Element) -> dict:
    """{"operators": [...], "municipalities": [...], "items": [[lon, lat, op, muni, kw, points, connectors]], "dropped": n}; items sorted by position."""
    rows, ops, munis, dropped = [], set(), set(), 0
    for s in root.iterfind(".//e:energyInfrastructureSite", NS):
        c = s.find(".//l:coordinatesForDisplay", NS)
        try:
            lat, lon = float(c.find("l:latitude", NS).text), float(c.find("l:longitude", NS).text)
        except (AttributeError, TypeError, ValueError):
            dropped += 1
            continue
        op = title_case(" ".join((s.findtext("f:operator/f:name/c:values/c:value", default="", namespaces=NS) or "").split()))
        muni = muni_name(title_case(_line(s, "Municipio")))
        points = s.findall(".//e:refillPoint", NS)
        conns = [k for p in points for k in p.iterfind("e:connector", NS)]
        if not (LAT[0] < lat < LAT[1] and LON[0] < lon < LON[1]) or not op or not muni or not points:
            dropped += 1
            continue
        w = []
        for k in conns:
            try:
                w.append(float(k.findtext("e:maxPowerAtSocket", default="", namespaces=NS)))
            except ValueError:
                pass
        kw = round(max(w) / 1000, 1) if w and max(w) > 0 else None
        if kw is not None and kw == int(kw):
            kw = int(kw)
        rows.append((round(lon, 4), round(lat, 4), op, muni, kw, len(points), len(conns)))
        ops.add(op)
        munis.add(muni)
    operators, municipalities = sorted(ops), sorted(munis)
    oi, mi = {n: i for i, n in enumerate(operators)}, {n: i for i, n in enumerate(municipalities)}
    items = [[r[0], r[1], oi[r[2]], mi[r[3]], r[4], r[5], r[6]] for r in rows]
    items.sort(key=lambda r: (r[1], r[0], r[2], r[3], -1 if r[4] is None else r[4], r[5], r[6]))
    return {"operators": operators, "municipalities": municipalities, "items": items, "dropped": dropped}


class MiterdRecarga(Source):
    info = SourceInfo(
        id="miterd_recarga",
        title="MITERD: puntos de recarga de vehículos eléctricos (Punto de Acceso Nacional)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITERD), publicado por la DGT en el Punto de Acceso Nacional",
        homepage="https://nap.dgt.es/en/dataset/puntos-de-recarga-electrica-para-vehiculos",
        license="Creative Commons Reconocimiento 4.0 (CC BY 4.0): la ficha del conjunto en el Punto de Acceso Nacional dice \"Creative Commons Attribution\" y el registro "
        "del MITERD en el catálogo CODSI de la IDEE dice \"MITERD CC BY 4.0\", sin condiciones de acceso ni de uso; condiciones de uso del NAP en https://www.dgt.es/contenido/aviso-legal/",
        description="Inventario DATEX II 3 de los emplazamientos de recarga eléctrica de España: operador (empresa o institución), municipio, posición, "
        "puntos de recarga, conectores y potencia máxima de cada conector.",
        used_for=["Capa de puntos de recarga eléctrica"],
    )

    def fetch(self, force=False):
        self.download(URL, RAW_FILE, force=force, headers={"User-Agent": UA, "Accept": "application/xml"}, expect_binary=True)

    def process(self):
        root = ET.parse(self.raw_dir / RAW_FILE).getroot()
        got = parse(root)
        manifest = json.loads((self.raw_dir / "manifest.json").read_text(encoding="utf-8"))
        date = manifest[RAW_FILE]["retrieved"][:10]
        pub = (root.findtext("c:publicationTime", default="", namespaces=NS) or "")[:10]
        print(f"    {len(got['items'])} sites ({sum(i[5] for i in got['items'])} charging points), {got['dropped']} dropped, file published {pub}")
        return {"vintage": "Inventario de puntos de recarga del MITERD descargado el " + date, "_files": [RAW_FILE], "date": date, "published": pub, **got}

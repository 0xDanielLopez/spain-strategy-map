"""Renfe's static GTFS (CC BY 4.0): the stops of the Cercanías feed and of the long and medium distance feed.

`process` makes one list of stations. The two feeds share their stop ids (653 of them, with the same name and position), so a
station is one stop id. Services come from stop_times.txt, never from stops.txt (which lists stops that no train calls at):
the Cercanías nucleus of a stop is the first 2 digits of the trip_id of the trips that call there (the rule
live/worker/src/transform.js uses for the live trains), and a stop that the long and medium distance feed calls at has the
second service. Stops outside Spain (the French stations of the TGV trains, the Portuguese stations of the Galicia-Porto line) are dropped:
`in_spain` is a box minus two polygons of foreign land along the frontier.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile

from ..core.source import Source, SourceInfo

UA = "spain-strategy-map/1.0 (open-source map project)"
CER_URL = "https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip"
LD_URL = "https://ssl.renfe.com/gtransit/Fichero_AV_LD/google_transit.zip"
CER_FILE = "cercanias.zip"
LD_FILE = "larga_distancia.zip"

# Cercanías nucleus code (first 2 digits of the trip_id) -> network name. Same table as tools/renfe_routes.py (a test keeps them equal).
NUCLEOS = {
    "10": "Madrid", "20": "Asturias", "30": "Sevilla", "31": "Cádiz", "32": "Málaga",
    "40": "Valencia", "41": "Murcia/Alicante", "45": "Cartagena", "46": "Ferrol",
    "47": "León", "51": "Barcelona", "60": "Bilbao", "61": "San Sebastián",
    "62": "Santander", "70": "Zaragoza",
}


# Foreign land inside the box below, as (lon, lat) polygons. Each runs along the frontier (the Bidasoa, the Pyrenees, the Minho)
# with a margin of some hundred metres to the stations next to it (Irun, Puigcerdà, Portbou, Tui are Spanish; La Tor de
# Querol-Enveig, Cerbère, Valença are not). Not a survey: it only has to put each Renfe stop on its side.
FRANCE = [(-1.80, 43.40), (-1.789, 43.393), (-1.763, 43.361), (-1.7525, 43.3445), (-1.73, 43.31), (-1.62, 43.28), (-1.50, 43.28),
          (-1.38, 43.05), (-1.28, 43.02), (-1.10, 43.00), (-0.73, 42.96), (-0.52, 42.78), (-0.30, 42.84), (0.15, 42.80),
          (0.40, 42.72), (0.66, 42.69), (0.72, 42.86), (1.00, 42.79), (1.43, 42.60), (1.45, 42.43), (1.73, 42.50),
          (1.80, 42.50), (1.90, 42.445), (1.93, 42.440), (2.05, 42.35), (2.50, 42.35), (2.80, 42.34), (3.00, 42.42),
          (3.15, 42.433), (3.18, 42.435), (3.40, 42.43), (5.0, 42.43), (5.0, 44.5), (-1.80, 44.5)]
PORTUGAL = [(-9.0, 41.85), (-8.865, 41.87), (-8.80, 41.92), (-8.72, 41.97), (-8.64, 42.032), (-8.57, 42.043), (-8.45, 42.062),
            (-8.30, 42.09), (-8.20, 42.04), (-8.20, 41.95), (-7.60, 41.75), (-7.60, 40.9), (-9.0, 40.9)]
BOX = (35.0, 44.5, -10.0, 5.0)  # lat min, lat max, lon min, lon max


def _inside(poly: list, lon: float, lat: float) -> bool:
    inside, j = False, len(poly) - 1
    for i, (xi, yi) in enumerate(poly):
        xj, yj = poly[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def in_spain(lon: float, lat: float) -> bool:
    """Inside the box of Spain (peninsula, islands, Ceuta and Melilla) and in neither the French nor the Portuguese polygon."""
    return (BOX[0] < lat < BOX[1] and BOX[2] < lon < BOX[3]
            and not _inside(FRANCE, lon, lat) and not _inside(PORTUGAL, lon, lat))


def _csv(zf: zipfile.ZipFile, name: str):
    with zf.open(name) as raw:
        yield from csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig"))


def read_stops(zf: zipfile.ZipFile) -> dict:
    """{stop_id: (name, lon, lat)} of stops.txt."""
    rows = _csv(zf, "stops.txt")
    head = [h.strip() for h in next(rows)]
    ix = {h: head.index(h) for h in ("stop_id", "stop_name", "stop_lat", "stop_lon")}
    out = {}
    for r in rows:
        try:
            out[r[ix["stop_id"]].strip()] = (r[ix["stop_name"]].strip(), float(r[ix["stop_lon"]]), float(r[ix["stop_lat"]]))
        except (IndexError, ValueError):
            continue
    return out


def stop_calls(zf: zipfile.ZipFile, trip_prefix: bool) -> dict:
    """{stop_id: set of 2-digit trip prefixes} (Cercanías) or {stop_id: set()} (a stop with any call), from stop_times.txt."""
    rows = _csv(zf, "stop_times.txt")
    head = [h.strip() for h in next(rows)]
    it, isp = head.index("trip_id"), head.index("stop_id")
    out: dict[str, set] = {}
    for r in rows:
        s = out.setdefault(r[isp].strip(), set())
        if trip_prefix:
            s.add(r[it][:2])
    return out


def build_stations(cer_stops: dict, ld_stops: dict, cer_calls: dict, ld_calls: dict) -> tuple[list, list]:
    """(nucleos, stations): stations are [name, lon, lat, ld 0|1, [indexes into nucleos]], sorted by name."""
    unknown = {p for v in cer_calls.values() for p in v} - set(NUCLEOS)
    if unknown:
        raise ValueError(f"Cercanías nucleus codes without a name: {sorted(unknown)}")
    nucleos = sorted(NUCLEOS.values())
    stops = {**ld_stops, **cer_stops}
    out = []
    for sid in sorted(set(cer_calls) | set(ld_calls)):
        if sid not in stops:
            continue
        name, lon, lat = stops[sid]
        if not in_spain(lon, lat):
            continue
        nu = sorted(nucleos.index(NUCLEOS[p]) for p in cer_calls.get(sid, ()))
        out.append([name, round(lon, 4), round(lat, 4), 1 if sid in ld_calls else 0, nu])
    out.sort(key=lambda s: (s[0].lower(), s[1], s[2]))
    return nucleos, out


class RenfeGtfs(Source):
    info = SourceInfo(
        id="renfe_gtfs",
        title="Renfe: GTFS estático de Cercanías y de Larga y Media Distancia",
        publisher="Renfe Operadora (datos abiertos)",
        homepage="https://data.renfe.com/",
        license="CC BY 4.0",
        description="Horarios de Renfe en formato GTFS. Se usan sus paradas: nombre y posición de cada estación y el servicio "
        "que para en ella (Cercanías de un núcleo, Larga y Media Distancia).",
        used_for=["Capa de estaciones de tren"],
    )

    def fetch(self, force=False):
        self.download(CER_URL, CER_FILE, force=force, headers={"User-Agent": UA}, expect_binary=True)
        self.download(LD_URL, LD_FILE, force=force, headers={"User-Agent": UA}, expect_binary=True)

    def process(self):
        with zipfile.ZipFile(self.raw_dir / CER_FILE) as zf:
            cer_stops, cer_calls = read_stops(zf), stop_calls(zf, True)
        with zipfile.ZipFile(self.raw_dir / LD_FILE) as zf:
            ld_stops, ld_calls = read_stops(zf), stop_calls(zf, False)
        nucleos, stations = build_stations(cer_stops, ld_stops, cer_calls, ld_calls)
        manifest = json.loads((self.raw_dir / "manifest.json").read_text(encoding="utf-8"))
        date = manifest[CER_FILE]["retrieved"][:10]
        print(f"    {len(stations)} stations, {sum(1 for s in stations if s[4])} with Cercanías, {sum(s[3] for s in stations)} with long and medium distance")
        return {"vintage": "GTFS de Renfe descargado el " + date, "_files": [CER_FILE, LD_FILE], "date": date,
                "nucleos": nucleos, "stations": stations}

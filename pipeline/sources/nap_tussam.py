"""TUSSAM bus and tram timetable (GTFS) of Sevilla, from the Punto de Acceso Nacional de Transporte Multimodal (NAP).

The NAP (Ministerio de Transportes y Movilidad Sostenible) publishes the GTFS of TUSSAM, the municipal bus operator of Sevilla (bus
lines, circulars, night lines and the MetroCentro tram T1), as dataset 1369. The API (v2, https://nap.transportes.gob.es/api/index.html)
needs a key: it is read ONLY from the environment variable NAP_API_KEY. It is sent in the
`ApiKey` header of two requests and is never written to a file, a log line, an error message or the manifest. Without it `fetch` stops
with a clear message, unless the zip is already in data/raw/nap_tussam/ (then no request is made).

    GET /api/v2/conjunto-dato/1369          -> the dataset and its files (the GTFS zip is the one named GTFS; id 1567 on 2026-12-10)
    GET /api/v2/fichero/<id>/descarga       -> JSON {"data": "{'enlaceDescarga': '<presigned S3 url>'}"} (a Python-literal string)

`process` reads the zip and keeps what the page needs, with no geometry: per route, the trips per kind of day and the most frequent stop
sequence of each direction; the stops used by them; the validity of the feed. A GTFS "kind of day" is read from calendar.txt, not from
the service ids: weekday = a service that runs Monday to Thursday; Friday = a service that runs on Friday and not on Monday;
Saturday = only Saturday; Sunday and holiday = only Sunday. Counts are trips, so both directions of a route count. The route's drawn
path joins the stops of the trip with straight segments (the feed has no shapes.txt).
"""

from __future__ import annotations

import ast
import csv
import io
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict

from ..core import fetch
from ..core.source import Source, SourceInfo

ENV_KEY = "NAP_API_KEY"
API = "https://nap.transportes.gob.es/api/v2"
DATASET = 1369
FALLBACK_FILE_ID = 1567  # the GTFS zip of the dataset on 2026-12-10
RAW_FILE = "TUSSAM.zip"
CITY_CODE = "41091"
PAGE = "https://nap.transportes.gob.es/Files/Detail/1369"
LICENSE = "Licencia de datos abiertos del Ministerio de Transportes y Movilidad Sostenible (LDA)"
LICENSE_URL = "https://nap.transportes.gob.es/licencia-datos"
# The LDA asks web pages to cite MITRAMS as the source, say whether the data are raw or processed ("explotados"), and show
# "Powered by MITRAMS" with a link to the ministry's site.
POWERED = "Powered by MITRAMS"
POWERED_URL = "https://www.transportes.gob.es/"
CREDIT = "TUSSAM, vía Punto de Acceso Nacional de Transporte Multimodal"
TIMEOUT = 120
KINDS = ("lab", "vie", "sab", "fes")  # weekday (Mon-Thu), Friday, Saturday, Sunday and holiday


def applies(codes: list[str]) -> bool:
    return list(codes) == [CITY_CODE]


def day_kind(row: dict) -> str | None:
    """The kind of day of one calendar.txt row, or None when it fits none of the four."""
    on = {d for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday") if row.get(d) == "1"}
    if {"monday", "tuesday", "wednesday", "thursday"} <= on:
        return "lab"
    if on == {"friday"}:
        return "vie"
    if on == {"saturday"}:
        return "sab"
    if on == {"sunday"}:
        return "fes"
    return None


def _minutes(t: str) -> int:
    return int(t[:2]) * 60 + int(t[3:5])


def parse(routes, trips, stops, calendar, stop_times, feed_info) -> dict:
    """Reduce the GTFS tables (iterables of dict rows) to the interim. `stop_times` is streamed once."""
    kind = {r["service_id"]: day_kind(r) for r in calendar}
    per_kind = Counter(k for k in kind.values() if k)
    mixed = sorted(k for k, n in per_kind.items() if n > 1)
    if mixed:  # start_date, end_date and calendar_dates.txt are not read: two services of one kind would add up two timetables
        raise ValueError(f"calendar.txt has more than one service for {', '.join(mixed)}: the counts would mix two periods; review the feed")
    trip = {t["trip_id"]: t for t in trips}
    first_stop: dict[str, tuple[int, str, str]] = {}  # trip -> (stop_sequence, departure time, stop_id) of its first stop
    seq: dict[str, list] = defaultdict(list)  # trip -> [(stop_sequence, stop_id)]
    for r in stop_times:
        t = trip.get(r["trip_id"])
        if t is None or kind.get(t["service_id"]) is None:
            continue
        n = int(r["stop_sequence"])
        if r["trip_id"] not in first_stop or n < first_stop[r["trip_id"]][0]:
            first_stop[r["trip_id"]] = (n, r["departure_time"], r["stop_id"])
        seq[r["trip_id"]].append((n, r["stop_id"]))
    info = {r["route_id"]: {"short": r["route_short_name"], "long": r["route_long_name"], "type": int(r["route_type"]),
                            "count": {k: 0 for k in KINDS}, "starts": [],
                            "pat": {g: {"0": Counter(), "1": Counter()} for g in ("wk", "we")}} for r in routes}
    for tid, t in trip.items():
        L, k = info.get(t["route_id"]), kind.get(t["service_id"])
        if L is None or k is None or tid not in first_stop:
            continue
        L["count"][k] += 1
        d = t["direction_id"] or "0"
        if k == "lab":
            L["starts"].append((d, first_stop[tid][2], _minutes(first_stop[tid][1])))
        if tid in seq:  # weekday trips give the drawn path; weekend trips only for lines with no weekday service
            L["pat"]["wk" if k in ("lab", "vie") else "we"][d][tuple(x[1] for x in sorted(seq[tid]))] += 1
    out_routes, used = [], set()
    for rid, L in info.items():
        src = L["pat"]["wk"] if any(L["pat"]["wk"].values()) else L["pat"]["we"]
        pats = [list(src[d].most_common(1)[0][0]) if src[d] else [] for d in ("0", "1")]
        if not any(pats):
            continue
        used.update(s for p in pats for s in p)
        # first and last bus = departures from the head (first stop) of the drawn path of each direction: trips that
        # start mid-route (pull-outs from the depot) are left out; all weekday trips only if none starts at a head
        heads = {d: p[0] for d, p in zip(("0", "1"), pats) if p}
        times = [m for d, s, m in L["starts"] if heads.get(d) == s] or [m for _, _, m in L["starts"]]
        out_routes.append({"id": rid, "short": L["short"], "long": L["long"], "type": L["type"], "trips": L["count"],
                           "first": min(times) if times else None, "last": max(times) if times else None, "dirs": pats})
    stop = {s["stop_id"]: s for s in stops}
    fi = next(iter(feed_info), {})
    return {
        "routes": out_routes,
        "stops": {i: [stop[i]["stop_name"], float(stop[i]["stop_lon"]), float(stop[i]["stop_lat"])] for i in sorted(used, key=int) if i in stop},
        "feed": {"start": fi.get("feed_start_date"), "end": fi.get("feed_end_date"), "publisher": fi.get("feed_publisher_name")},
    }


def _table(z: zipfile.ZipFile, name: str):
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))


def parse_zip(path) -> dict:
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for n in ("routes.txt", "trips.txt", "stops.txt", "calendar.txt", "stop_times.txt"):
            if n not in names:
                raise ValueError(f"{path}: {n} is missing from the GTFS zip")
        feed = list(_table(z, "feed_info.txt")) if "feed_info.txt" in names else []
        return parse(list(_table(z, "routes.txt")), list(_table(z, "trips.txt")), list(_table(z, "stops.txt")), list(_table(z, "calendar.txt")),
                     _table(z, "stop_times.txt"), feed)


class _KeepKeyOnHost(urllib.request.HTTPRedirectHandler):
    """Follow redirects, but send the ApiKey header only to the API's own host over https."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            u = urllib.parse.urlsplit(newurl)
            if u.scheme != "https" or u.netloc != urllib.parse.urlsplit(API).netloc:
                new.headers = {k: v for k, v in new.headers.items() if k.lower() != "apikey"}
                new.unredirected_hdrs = {k: v for k, v in new.unredirected_hdrs.items() if k.lower() != "apikey"}
        return new


def api_get(path: str) -> dict:
    """GET an API v2 path with the key from the environment. The key is not logged and an error never repeats it."""
    key = os.environ.get(ENV_KEY, "").strip()
    if not key:
        raise RuntimeError(f"{ENV_KEY} is not set: the NAP API needs a key")
    req = urllib.request.Request(API + path, headers={"ApiKey": key, "Accept": "application/json", "User-Agent": "spain-strategy-map"})
    try:
        with urllib.request.build_opener(_KeepKeyOnHost).open(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"NAP API {path}: HTTP {e.code}") from None


def gtfs_file_id(dataset: dict) -> int:
    """Id of the GTFS zip among the files of the dataset (the one whose type or name says GTFS), else FALLBACK_FILE_ID."""
    files = dataset.get("ficheros") or dataset.get("ficherosDto") or []
    for f in files:
        label = json.dumps(f, ensure_ascii=False).lower()
        if "gtfs" in label and "rt" not in re.findall(r"[a-z]+", str(f.get("nombre", "")).lower()) and f.get("id"):
            return int(f["id"])
    return FALLBACK_FILE_ID


def download_link(payload: dict) -> str:
    """The presigned URL of a /fichero/<id>/descarga answer; `data` may be a Python-literal string."""
    data = payload.get("data", payload)
    if isinstance(data, str) and data.startswith("https://"):
        return data
    try:
        if isinstance(data, str):
            data = ast.literal_eval(data)
        return data["enlaceDescarga"]
    except Exception:
        raise RuntimeError("NAP descarga answer has no download link in the expected form") from None  # the link is not repeated


class NapTussam(Source):
    info = SourceInfo(
        id="nap_tussam",
        title="TUSSAM: horarios de autobús y tranvía de Sevilla (GTFS), Punto de Acceso Nacional de Transporte Multimodal",
        publisher="TUSSAM, vía el Punto de Acceso Nacional de Transporte Multimodal (Ministerio de Transportes y Movilidad Sostenible)",
        homepage=PAGE,
        license=LICENSE + " (" + LICENSE_URL + "). Fuente: " + CREDIT + "; datos explotados. " + POWERED,
        description="Líneas, paradas y viajes de TUSSAM (autobuses y tranvía T1) con calendario de laborable, sábado y festivo. No trae el trazado de la calle (sin shapes.txt).",
        used_for=["Sección Líneas de autobús de la página de Sevilla"],
    )

    def fetch(self, force=False):
        dest = self.raw_dir / RAW_FILE
        if dest.exists() and not force:
            return
        if self.offline:
            raise FileNotFoundError(f"{dest} is missing and --offline is set")
        ds = api_get(f"/conjunto-dato/{DATASET}")
        ds = ds.get("data", ds) if isinstance(ds.get("data"), dict) else ds  # the API wraps the dataset in {"success", "data", ...}
        link = download_link(api_get(f"/fichero/{gtfs_file_id(ds)}/descarga"))
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        try:
            with urllib.request.urlopen(link, timeout=TIMEOUT) as r, open(tmp, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            if not zipfile.is_zipfile(tmp):
                raise RuntimeError("the NAP download is not a zip file")
            os.replace(tmp, dest)
        except (OSError, ValueError) as e:  # ValueError: a link urlopen cannot parse (its message would repeat the link)
            raise RuntimeError(f"NAP download failed: {type(e).__name__}") from None  # the presigned link is not repeated
        finally:
            tmp.unlink(missing_ok=True)

    def process(self):
        path = self.raw_dir / RAW_FILE
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing (see fetch)")
        fetch.register_local(self.id, RAW_FILE, PAGE)
        data = parse_zip(path)
        return {**data, "vintage": data["feed"]["start"], "_files": [RAW_FILE]}

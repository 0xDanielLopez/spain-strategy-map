"""sources.json – the Almanac's bibliography, generated from the registry + manifests.

Each source cites only the raw files its latest process() used (interim "files"),
or every manifest entry if it did not say.
"""

from ..core.fetch import read_manifest
from ..core.store import load_interim_payload, write_web
from ..sources import SOURCES, ide_sevilla

REQUIRES: list[str] = []
PRODUCES = ["sources.json"]
RUN_LAST = True
# libraries (not in the source registry: read by a builder, not by `pipeline fetch`) whose raw files a web data file cites
LIBRARIES = [ide_sevilla.LANES_INFO, ide_sevilla.PARKING_INFO]  # web/data/ciudad/<code>.json


def build() -> None:
    out = []
    for info in [s.info for s in SOURCES] + LIBRARIES:
        try:
            payload = load_interim_payload(info.id)
        except FileNotFoundError:
            payload = {}
        manifest = read_manifest(info.id)
        used = payload.get("files")  # raw files the latest process() said it used, else cite them all
        names = sorted(manifest) if used is None else [f for f in sorted(used) if f in manifest]
        if used is not None and len(names) < len(used):
            print(f"    ! {info.id}: {len(used) - len(names)} used file(s) missing from manifest")
        files = [
            {"file": name, "url": m["url"], "retrieved": m["retrieved"], "sha256": m["sha256"], "bytes": m["bytes"]}
            for name in names
            for m in [manifest[name]]
        ]
        vintage = payload.get("vintage")
        out.append({**info.to_dict(), "vintage": vintage, "files": files})
    write_web("sources.json", out)

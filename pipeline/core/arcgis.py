"""Reader for an ArcGIS REST FeatureServer layer (the open-data hubs of many city councils run on it).

    layer = read_layer(source, "https://services1.arcgis.com/<org>/arcgis/rest/services/<Service>/FeatureServer", 2, "carril_bici")
    layer["features"]   GeoJSON features in EPSG:4326, in OBJECTID order
    layer["pages"]      [{"file", "offset", "features", "sha256"}] one entry per fetched page
    layer["layer"]      {"name", "geometry_type", "max_record_count", "last_edit_date", "data_last_edit_date", "expected_count"}

Pages are requested one after the other (`resultOffset` steps of the server's `maxRecordCount`, ordered by the layer's object id field so the
pages never overlap), 0.5 s apart when the network is used. Each page, the layer description and the feature count are
cached under data/raw/<source id>/<name>/ and recorded in that source's manifest with their sha256; the layer's
`editingInfo` dates (epoch milliseconds, when the publisher provides them) are added to the manifest entry of the layer file.
The count of features read must equal the layer's own count, otherwise the read fails (no silent truncation).
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

from . import fetch
from .source import Source

PAUSE_S = 0.5
MAX_PAGES = 500


def _iso(ms) -> str | None:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if isinstance(ms, (int, float)) else None


def _json(path) -> dict:
    doc = json.loads(path.read_text(encoding="utf-8"))
    if "error" in doc:
        raise RuntimeError(f"{path.name}: ArcGIS error {doc['error']}")
    return doc


def read_layer(source: Source, service_url: str, layer_id: int, name: str, *, where: str = "1=1") -> dict:
    base = f"{service_url.rstrip('/')}/{layer_id}"
    meta_path = source.download(f"{base}?f=json", f"{name}/layer.json", expect_binary=True)
    meta = _json(meta_path)
    edit = meta.get("editingInfo") or {}
    last_edit, data_edit = _iso(edit.get("lastEditDate")), _iso(edit.get("dataLastEditDate"))
    fetch.annotate(source.id, f"{name}/layer.json", layer_last_edit_date=last_edit, layer_data_last_edit_date=data_edit)
    oid = meta.get("objectIdField") or next((f["name"] for f in meta.get("fields", []) if f.get("type") == "esriFieldTypeOID"), "OBJECTID")
    page_size = int(meta.get("maxRecordCount") or 1000)
    count_path = source.download(f"{base}/query?{urlencode({'where': where, 'returnCountOnly': 'true', 'f': 'json'})}", f"{name}/count.json", expect_binary=True)
    expected = _json(count_path)["count"]
    manifest = fetch.read_manifest(source.id)
    features, pages, offset = [], [], 0
    for k in range(MAX_PAGES):
        rel = f"{name}/page_{k:03d}.geojson"
        cached = (fetch.RAW / source.id / rel).exists()
        q = urlencode({"where": where, "outFields": "*", "f": "geojson", "outSR": 4326, "orderByFields": oid,
                       "resultOffset": offset, "resultRecordCount": page_size})
        path = source.download(f"{base}/query?{q}", rel, expect_binary=True)
        doc = _json(path)
        got = doc.get("features") or []
        manifest = fetch.read_manifest(source.id)
        pages.append({"file": rel, "offset": offset, "features": len(got), "sha256": (manifest.get(rel) or {}).get("sha256")})
        features.extend(got)
        offset += len(got)
        if not got or (len(got) < page_size and not doc.get("exceededTransferLimit")):
            break
        if not cached:
            time.sleep(PAUSE_S)
    else:
        raise RuntimeError(f"{base}: more than {MAX_PAGES} pages")
    if len(features) != expected:
        raise RuntimeError(f"{base}: read {len(features)} features but the layer reports {expected}")
    return {"features": features, "pages": pages,
            "layer": {"name": meta.get("name"), "geometry_type": meta.get("geometryType"), "max_record_count": page_size,
                      "last_edit_date": last_edit, "data_last_edit_date": data_edit, "expected_count": expected}}

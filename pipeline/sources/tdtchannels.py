"""TDTChannels: the public lists of Spanish TV and radio channels with their direct streams (github.com/LaQuay/TDTChannels, Apache-2.0).

Two JSON files, `tv.json` and `radio.json`. Each has `countries` (`Spain` and `International`), each country has `ambits`
(a group of channels: "Generalistas", a community such as "Cataluña"...), each ambit has `channels` with `name`, `logo`, `web`,
`epg_id` and `options` (`format`, `url`, `geo2`, `res`, `lang`). The `International` country is dropped here; logos, web pages
and EPG ids are dropped too (the site shows names only). Choosing the stream and classifying is the job of pipeline/build/canales.py.
"""

import json
from datetime import datetime, timezone

from ..core.fetch import read_manifest
from ..core.source import Source, SourceInfo

BASE = "https://www.tdtchannels.com/lists/"
KINDS = ("tv", "radio")
USER_AGENT = "spain-strategy-map/1.0 (open-source map project)"


def parse_spain(doc: dict) -> dict:
    """The Spanish ambits of one list, reduced to what the builder reads: {"updated", "ambits": [{"name", "channels": [{"name", "options": [...]}]}]}."""
    spain = [c for c in doc.get("countries", []) if c.get("name") == "Spain"]
    if len(spain) != 1:
        raise RuntimeError("tdtchannels: the list must have exactly one `Spain` country")
    ambits = []
    for a in spain[0]["ambits"]:
        channels = []
        for c in a["channels"]:
            opts = [{"format": o.get("format"), "url": o.get("url"), "geo2": o.get("geo2")} for o in c.get("options") or []]
            channels.append({"name": c["name"], "options": opts})
        ambits.append({"name": a["name"], "channels": channels})
    return {"updated": doc.get("updated"), "ambits": ambits}


class TdtChannels(Source):
    info = SourceInfo(
        id="tdtchannels",
        title="TDTChannels (listas de canales de TV y radio de España)",
        publisher="TDTChannels (LaQuay y colaboradores)",
        homepage="https://github.com/LaQuay/TDTChannels",
        license="Apache-2.0 (listas de canales; las señales son de cada cadena)",
        description="Listas públicas de canales de televisión y radio de España con la dirección de su señal directa. "
        "Solo se usan los nombres y las direcciones de las señales; esta web no aloja ni retransmite nada.",
        used_for=["TV y radio en directo (lista de canales)"],
    )

    def fetch(self, force=False):
        for k in KINDS:
            self.download(f"{BASE}{k}.json", f"{k}.json", force=force, headers={"User-Agent": USER_AGENT})

    def process(self):
        out: dict = {}
        for k in KINDS:
            out[k] = parse_spain(json.loads((self.raw_dir / f"{k}.json").read_text(encoding="utf-8")))
        retrieved = max(m["retrieved"] for m in read_manifest(self.id).values())
        updated = out["tv"]["updated"]
        listed = datetime.fromtimestamp(updated, timezone.utc).strftime("%Y-%m-%d") if isinstance(updated, (int, float)) else None
        for k in KINDS:
            print(f"    {k}: {sum(len(a['channels']) for a in out[k]['ambits'])} Spanish channels in {len(out[k]['ambits'])} groups")
        return {"vintage": f"TDTChannels, lista del {listed}", "fetched": str(retrieved)[:10], "list_date": listed,
                "_files": [f"{k}.json" for k in KINDS], **out}

"""canales.json: the Spanish TV and radio channels with a direct stream, for the future page "TV y radio en directo",
from the interim `tdtchannels` (see pipeline/sources/tdtchannels.py). No logos, no EPG: names and stream addresses only.

Format: see docs/DATA_CONTRACTS.md "canales.json".
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.paths import DATA
from ..core.store import load_interim_payload, write_web

REQUIRES = ["tdtchannels"]
PRODUCES = ["canales.json"]

AMBITS = ["Nacional", "Autonómica", "Local", "Temática"]
NACIONAL, AUTONOMICA, LOCAL, TEMATICA = range(4)
NOTE = "Las señales se reproducen desde el servidor de cada cadena; esta web no aloja ni retransmite nada."
NO_SIGNAL_FILE = DATA / "canales" / "sin_senal.json"  # written by `tools/probe_canales.py --list`
SOURCE_URL = "https://github.com/LaQuay/TDTChannels"
LICENCE = "Apache-2.0"

# Groups that are not a community. The rest of the groups of the list are the 19 communities and autonomous cities.
NATIONAL_GROUPS = {"Generalistas": NACIONAL, "Populares": NACIONAL}  # every other national group is thematic
NATIONAL_GROUP_NAMES = {"Generalistas", "Informativos", "Deportivos", "Infantiles", "Eventuales", "Streaming", "Populares", "Musicales", "Deportivas"}

# INE code of each community group of the list (the codes of the municipal map).
COMMUNITY_CODES = {
    "Andalucía": "01", "Aragón": "02", "P. de Asturias": "03", "Illes Balears": "04", "Canarias": "05", "Cantabria": "06",
    "Castilla y León": "07", "Castilla-La Mancha": "08", "Cataluña": "09", "C. Valenciana": "10", "Extremadura": "11", "Galicia": "12",
    "C. de Madrid": "13", "R. de Murcia": "14", "C. Foral de Navarra": "15", "País Vasco": "16", "La Rioja": "17", "Ceuta": "18", "Melilla": "19",
}

# The source does not separate regional from local channels. "Autonómica" = the channels of the public regional broadcasters, by the
# start of the name (case-insensitive, whole words). Private regional networks (La 8, Cantabria TV, TV Rioja, 7 TeleValencia...), the municipal
# and local channels and the institutional channels of the parliaments and governments stay "Local" (the label means "the rest of the community").
# Navarra Televisión and Ceuta TV are not listed: their public ownership was not checked.
REGIONAL_PREFIXES = (
    "Canal Sur", "Radio Andalucía", "Flamenco Radio",  # Andalucía (RTVA)
    "Aragón TV", "Aragón Radio", "Aragón Noticias", "El Tiempo en Aragón",  # Aragón (CARTV)
    "TV Canaria", "Televisión Canaria", "Canarias Radio",  # Canarias (RTVC)
    "Castilla-La Mancha Media", "CMM",  # Castilla-La Mancha
    "TV3", "3Cat", "33", "Super3", "Esport3", "3/24", "324", "Bon Dia TV", "Catalunya Ràdio", "Catalunya Música", "iCat",  # Cataluña (CCMA, 3Cat)
    "Telemadrid", "LaOtra", "Onda Madrid",  # Comunidad de Madrid
    "À Punt",  # Comunitat Valenciana
    "Canal Extremadura", "EXN24",  # Extremadura (CEXMA)
    "TVG", "Radio Galega", "Son Galicia",  # Galicia (CRTVG)
    "IB3",  # Illes Balears
    "TPA", "RPA",  # Principado de Asturias
    "ETB", "EITB", "Euskadi Irratia", "Radio Euskadi", "Radio Vitoria", "Gaztea",  # País Vasco (EITB)
    "RTVCE",  # Ceuta (public radio and television of the city)
)
REGIONAL_EXACT = ("La 7", "La 7+")  # 7RM (Región de Murcia); other channels called La 7 do not exist in the Spanish groups
REGIONAL_OWNER_SUFFIXES = ("(ETB On)", "(Canal Extremadura)", "(RTVC)", "(CMM)")  # "Toros (Canal Extremadura)", "El Conquistador (ETB On)"
# Territorial centres of the national public broadcaster, only inside a community group: "La 1 Catalunya", "Radio Nacional Murcia", "Ràdio 4".
TERRITORIAL_PREFIXES = ("La 1 ", "La 2", "24h ", "Ràdio 4", "Radio Nacional ", "Radio 5 ")

_regional_re = re.compile(r"^(?:" + "|".join(re.escape(p) for p in REGIONAL_PREFIXES) + r")(?![\wÀ-ÿ])", re.IGNORECASE)
_territorial_re = re.compile(r"^(?:" + "|".join(re.escape(p) for p in TERRITORIAL_PREFIXES) + r")", re.IGNORECASE)


def is_regional(name: str, community: bool) -> bool:
    n = name.strip()
    if n in REGIONAL_EXACT or n.endswith(REGIONAL_OWNER_SUFFIXES) or _regional_re.search(n):
        return True
    return community and bool(_territorial_re.search(n))


def classify(group: str, name: str) -> int:
    community = group not in NATIONAL_GROUP_NAMES
    if is_regional(name, community):
        return AUTONOMICA
    if community:
        return LOCAL
    return NACIONAL if group in NATIONAL_GROUPS else TEMATICA


def ok_url(u) -> bool:
    return isinstance(u, str) and u.startswith("https://") and "[" not in u and "]" not in u and " " not in u


def pick_tv(options) -> dict | None:
    """The first option that is a direct https .m3u8 without [placeholders]."""
    for o in options or []:
        u = o.get("url")
        if ok_url(u) and u.split("?")[0].lower().endswith(".m3u8"):
            return o
    return None


def pick_radio(options) -> dict | None:
    """The first https stream in mp3, aac, m3u8 or icecast (`stream`) format, without [placeholders]."""
    for o in options or []:
        u = o.get("url")
        if ok_url(u) and (o.get("format") in ("mp3", "aac", "m3u8", "stream") or u.split("?")[0].lower().endswith((".mp3", ".aac", ".m3u8"))):
            return o
    return None


def tv_candidates(payload: dict) -> list[tuple[str, dict, str, dict]]:
    """Every TV channel with a usable stream, BEFORE the no-signal exclusion: (group, channel, hls, option), in list order."""
    out = []
    for a in payload["tv"]["ambits"]:
        if COMMUNITY_CODES.get(a["name"]) is None and a["name"] not in NATIONAL_GROUP_NAMES:
            raise RuntimeError(f"canales: unknown group {a['name']!r} (neither national nor a known community)")
        for c in a["channels"]:
            o = pick_tv(c.get("options"))
            if o:
                out.append((a["name"], c, o["url"], o))
    return out


def load_no_signal(path: Path = NO_SIGNAL_FILE) -> dict:
    """The curated list of TV addresses that did not play in the last probe; an empty one when the file is missing."""
    if not path.exists():
        return {"hls": [], "probed": None}
    d = json.loads(path.read_text(encoding="utf-8"))
    return {"hls": list(d.get("hls") or []), "probed": d.get("probed")}


def build_doc(payload: dict, no_signal: frozenset | set = frozenset(), no_signal_probed: str | None = None) -> dict:
    groups: list[str] = []
    out: dict[str, list] = {"tv": [], "radio": []}
    listed = {"tv": 0, "radio": 0}
    dropped = 0
    for kind, pick in (("tv", pick_tv), ("radio", pick_radio)):
        for a in payload[kind]["ambits"]:
            code = COMMUNITY_CODES.get(a["name"])
            if code is None and a["name"] not in NATIONAL_GROUP_NAMES:
                raise RuntimeError(f"canales: unknown group {a['name']!r} (neither national nor a known community)")
            for c in a["channels"]:
                listed[kind] += 1
                o = pick(c.get("options"))
                if not o:
                    continue
                if kind == "tv" and o["url"] in no_signal:
                    dropped += 1
                    continue
                if a["name"] not in groups:
                    groups.append(a["name"])
                row = [len(out[kind]) + 1, c["name"].strip(), groups.index(a["name"]), classify(a["name"], c["name"]), code, o["url"]]
                if kind == "tv":
                    row.append(o.get("geo2") or None)
                out[kind].append(row)
    counts = {"tv": len(out["tv"]), "radio": len(out["radio"]), "tv_listed": listed["tv"], "radio_listed": listed["radio"], "tv_no_signal": dropped}
    for kind in ("tv", "radio"):
        counts[f"{kind}_by_ambit"] = {AMBITS[i]: sum(1 for r in out[kind] if r[3] == i) for i in range(len(AMBITS))}
        counts[f"{kind}_by_group"] = {g: sum(1 for r in out[kind] if r[2] == i) for i, g in enumerate(groups) if any(r[2] == i for r in out[kind])}
    return {
        "meta": {"source": "TDTChannels (Apache 2.0)", "source_url": SOURCE_URL, "licence": LICENCE, "fetched": payload["fetched"],
                 "list_date": payload["list_date"], "no_signal_probed": no_signal_probed, "counts": counts, "note": NOTE},
        "groups": groups, "tv": out["tv"], "radio": out["radio"], "ambits": AMBITS,
    }


def build() -> None:
    ns = load_no_signal()
    out = build_doc(load_interim_payload("tdtchannels")["data"], frozenset(ns["hls"]), ns["probed"])
    write_web("canales.json", out)
    c = out["meta"]["counts"]
    print(f"    canales: tv {c['tv']}/{c['tv_listed']} ({c['tv_no_signal']} without signal left out), radio {c['radio']}/{c['radio_listed']}")


EXPECTED = {"tv": 219, "radio": 899}  # about what the list gave in December 2026 (tv: after leaving out the no-signal channels); the band is wide because the list changes weekly
MAX_BYTES = 450_000


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "canales.json"
    if not path.exists():
        return [("NOTE", "canales.json not built")]
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size, NO_SIGNAL_FILE)


def check_doc(doc: dict, size: int, no_signal_path: Path | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    meta, groups, ambits = doc.get("meta") or {}, doc.get("groups") or [], doc.get("ambits")
    tv, radio = doc.get("tv") or [], doc.get("radio") or []
    for kind, rows, width in (("tv", tv, 7), ("radio", radio, 6)):
        exp = EXPECTED[kind]
        line(abs(len(rows) - exp) <= exp * 0.3, f"{len(rows)} {kind} channels (expected about {exp}, within 30 %)")

        def ok_row(r) -> bool:
            return (isinstance(r, list) and len(r) == width and isinstance(r[1], str) and bool(r[1].strip()) and isinstance(r[2], int) and 0 <= r[2] < len(groups)
                    and isinstance(r[3], int) and 0 <= r[3] < len(AMBITS) and (r[4] is None or isinstance(r[4], str)) and isinstance(r[5], str))

        bad = [r[1] if isinstance(r, list) and len(r) > 1 else r for r in rows if not ok_row(r)]
        line(not bad, f"every {kind} row has {width} fields, a name, a valid group and ambit" + (f" (bad: {bad[:3]})" if bad else ""))
        line([r[0] for r in rows if isinstance(r, list) and r] == list(range(1, len(rows) + 1)), f"{kind} numbers are 1..{len(rows)} without gaps")
        line(all(isinstance(r, list) and ok_url(r[5]) for r in rows), f"every {kind} address is https without placeholders")
        if kind == "tv":
            line(all(isinstance(r, list) and r[5].split("?")[0].lower().endswith(".m3u8") for r in rows), "every tv address is an .m3u8")
        line(any(isinstance(r, list) and len(r) > 3 and r[3] == AUTONOMICA for r in rows), f"the {kind} list has regional public channels")
    counts = meta.get("counts", {})
    line(isinstance(counts.get("tv_no_signal"), int) and counts["tv_no_signal"] >= 0 and counts.get("tv", 0) + counts["tv_no_signal"] <= counts.get("tv_listed", 0),
         "tv + tv_no_signal <= tv_listed")
    listed_off = set(load_no_signal(no_signal_path)["hls"]) if no_signal_path is not None else set()
    line(not [r for r in tv if isinstance(r, list) and len(r) > 5 and r[5] in listed_off], "no tv address of the no-signal list is in `tv`")
    line(ambits == AMBITS, "the four ambits are Nacional, Autonómica, Local and Temática")
    line(meta.get("counts", {}).get("tv") == len(tv) and meta.get("counts", {}).get("radio") == len(radio), "`counts` match the rows")
    line("Apache" in str(meta.get("source")) and meta.get("licence") == LICENCE and str(meta.get("source_url", "")).startswith("https://") and bool(meta.get("note")),
         "source (TDTChannels, Apache 2.0), licence, https source URL and note in `meta`")
    line(size <= MAX_BYTES, f"canales.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    line("\u2014" not in json.dumps(doc, ensure_ascii=False), "no em dash in the file")
    return out

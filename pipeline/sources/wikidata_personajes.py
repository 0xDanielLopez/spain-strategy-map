"""Wikidata (CC0): famous people (Wikipedia articles) born in each Spanish municipality.

Query (one per province, split further when the SPARQL service times out):
people (instance of human) whose place of birth (P19) is an item with an INE municipality code (P772), or, one or two levels up
(P131), an item without that code (a parish, a neighbourhood, a district, a building) that is located in one that has it. The
SPARQL `wikibase:sitelinks` (ALL Wikimedia sites) is used only as a coarse pre-filter. The fame and the privacy rule use the
number of WIKIPEDIA articles of each person, counted from the sitelinks that the Wikidata API (`wbgetentities`) returns for the
candidates (the `*wiki` sites minus Commons, Wikispecies, Wikidata, Meta and the like): deceased people (P570) need
`MIN_WIKIPEDIAS_DEAD` of them; living people need `MIN_WIKIPEDIAS_LIVING`, and never those under 18. The same API call gives the
statements P569 / P570 with their precision (a year is kept only when the date has day, month or year precision, never a
century or a decade) and P106 in statement order (the P106 label is only the fallback of the occupation). A second API call
(`props=descriptions`, language es, cached in people_desc.json) gives the Spanish DESCRIPTION of each candidate, which is what the
output shows as the occupation ("pintor barroco español"): see `choose_occupation`.

Only these fields are read: QID, label, year of birth, year of death, Spanish description (the occupation shown; fallback: the
P106 label), number of Wikipedias, Spanish Wikipedia article. No photos, no exact dates, no birthplace text.
"""

import gzip
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from urllib.parse import unquote

from ..core.fetch import read_manifest
from ..core.store import atomic_write_text
from ..core.source import Source, SourceInfo

ENDPOINT = "https://query.wikidata.org/sparql"
USER_AGENT = "spain-strategy-map/1.0 (open data pipeline; https://github.com/0xDanielLopez/spain-strategy-map)"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/sparql-results+json"}
MIN_WIKIPEDIAS_DEAD = 2
MIN_WIKIPEDIAS_LIVING = 30
PRE_FILTER_DEAD = 2  # SPARQL pre-filter on ALL sitelinks (>= the Wikipedia count): must not exceed MIN_WIKIPEDIAS_DEAD
ADULT_AGE = 18
MAX_AGE = 110  # a person born more than this many years ago is dead, whatever the data say
NOT_WIKIPEDIA = {"commonswiki", "specieswiki", "metawiki", "mediawikiwiki", "wikidatawiki", "incubatorwiki", "outreachwiki",
                 "foundationwiki", "wikimaniawiki", "testwiki", "test2wiki", "testwikidatawiki", "sourceswiki", "strategywiki",
                 "usabilitywiki", "labswiki", "betawikiversity", "nostalgiawiki", "wikidata"}
PROVINCES = [f"{i:02d}" for i in range(1, 53)]
PAUSE_S = 3  # between queries; the service allows about 60 s of query time per minute and client
RETRY_PAUSE_S = 30
ES_WIKI = "https://es.wikipedia.org/wiki/"
VIA_RANK = {None: 0, "entity": 1, "p131": 2, "p131_2": 3}
API = "https://www.wikidata.org/w/api.php"
API_FILE = "people_api.json"
DESC_FILE = "people_desc.json"
DESC_MAX = 90
USELESS_DESC = {"persona", "ser humano", "humano", "humana"}
USELESS_DESC_START = ("página de desambiguación", "wikimedia")
STOP_WORDS = {"y", "e", "o", "u", "de", "del", "la", "el", "los", "las", "en", "a", "al", "con", "por", "para", "que", "su", "sus"}
API_WORKERS = 4

BODY = """  ?p wdt:P19 ?place ; wdt:P31 wd:Q5 ; wikibase:sitelinks ?sl .
  OPTIONAL { ?p wdt:P570 ?died0 }
  FILTER( (BOUND(?died0) && ?sl >= %d) || (!BOUND(?died0) && ?sl >= %d) )
  OPTIONAL { ?p wdt:P569 ?b0 }
  BIND(YEAR(?b0) AS ?born) BIND(YEAR(?died0) AS ?died) BIND(BOUND(?died0) AS ?dead)
  OPTIONAL { ?p wdt:P106 ?occ }
  OPTIONAL { ?art schema:about ?p ; schema:isPartOf <https://es.wikipedia.org/> }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en,mul,ca,gl,eu,fr". }
}""" % (PRE_FILTER_DEAD, MIN_WIKIPEDIAS_LIVING)

HEAD = "SELECT ?p ?pLabel ?muni ?born ?died ?dead ?occ ?occLabel ?sl ?art WHERE {\n"
DIRECT = HEAD + '  ?place wdt:P772 ?muni . FILTER(STRSTARTS(?muni,"%s"))\n' + BODY
VIA = (HEAD + '  ?place wdt:P131 ?m . ?m wdt:P772 ?muni . FILTER(STRSTARTS(?muni,"%s"))\n'
       "  FILTER NOT EXISTS { ?place wdt:P772 [] }\n" + BODY)
# two levels: the place of birth (a barrio) is located in an item without code (a district) that is located in the municipality
VIA2 = (HEAD + '  ?place wdt:P131 ?mid . ?mid wdt:P131 ?m . ?m wdt:P772 ?muni . FILTER(STRSTARTS(?muni,"%s"))\n'
        "  FILTER NOT EXISTS { ?place wdt:P772 [] } FILTER NOT EXISTS { ?mid wdt:P772 [] }\n" + BODY)
KINDS = {"d": DIRECT, "v": VIA, "w": VIA2}


def _qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _val(b: dict, k: str):
    return b[k]["value"] if k in b else None


def _is_label(b: dict, k: str):
    """The label service answers the bare QID when an item has no label at all: that is no label."""
    v = _val(b, k)
    return None if v is None or re.fullmatch(r"Q\d+", v) else v


def _wiki_title(url: str | None):
    if not url or not url.startswith(ES_WIKI):
        return None
    return unquote(url[len(ES_WIKI):]) or None


def muni_code(code: str) -> str | None:
    """INE code of the municipality for a P772 value: 5 digits as they are; 11 digits (an "entidad de población", a sub-municipal
    unit) -> its first 5 digits; anything else (a province code, a comarca) is not a municipality: None."""
    if re.fullmatch(r"\d{5}", code):
        return code
    if re.fullmatch(r"\d{11}", code):
        return code[:5]
    return None


def parse_rows(bindings: list[dict], via=False) -> list[dict]:
    """Raw SPARQL rows (one per person x occupation) -> one record per (person, municipality), occupations collected.
    `via` says how the municipality was reached: False = the place of birth has the code; True = through P131 (one level);
    "p131_2" = through two P131 levels. A code of 11 digits (an "entidad de población") counts as "entity"."""
    out: dict[tuple[str, str], dict] = {}
    for b in bindings:
        q, raw = _qid(b["p"]["value"]), b["muni"]["value"]
        muni = muni_code(raw)
        if muni is None:
            continue
        how = (via if isinstance(via, str) else "p131") if via else ("entity" if len(raw) == 11 else None)
        r = out.setdefault((q, muni), {"qid": q, "muni": muni, "name": _is_label(b, "pLabel"), "sl_all": int(b["sl"]["value"]),
                                      "via": how, "occ": {}})
        if VIA_RANK[how] < VIA_RANK[r["via"]]:
            r["via"] = how
        if "occ" in b:
            lang = b["occLabel"].get("xml:lang") if "occLabel" in b else None
            label = _is_label(b, "occLabel")
            if label:
                r["occ"][_qid(b["occ"]["value"])] = (label, lang == "es")
    return list(out.values())


def wikipedias(sitelinks: dict) -> int:
    """Number of Wikipedia editions among the sitelinks of an item (`{site: {...}}` of the API)."""
    return sum(1 for k in sitelinks if k.endswith("wiki") and k not in NOT_WIKIPEDIA)


def _claim_year(claims: list[dict]):
    """(year, precision) of the first usable statement (preferred rank first, deprecated never), or None."""
    usable = [c for c in claims if c.get("rank") != "deprecated" and c["mainsnak"].get("datavalue")]
    usable.sort(key=lambda c: c.get("rank") != "preferred")
    for c in usable:
        v = c["mainsnak"]["datavalue"]["value"]
        m = re.match(r"([+-])(\d+)-", v.get("time", ""))
        if m:
            return int(m.group(2)) * (-1 if m.group(1) == "-" else 1), int(v.get("precision", 0))
    return None


def api_record(entity: dict) -> dict:
    """What is kept of one `wbgetentities` entity (claims + sitelinks): Wikipedia count, Spanish article title, birth and death
    year with their precision, whether a date of death exists at all, P106 values in statement order."""
    claims = entity.get("claims", {})
    sl = entity.get("sitelinks", {})
    live = lambda k: [c for c in claims.get(k, []) if c.get("rank") != "deprecated"]
    es = (sl.get("eswiki") or {}).get("title")
    return {"wp": wikipedias(sl), "es": es.replace(" ", "_") if es else None,
            "b": _claim_year(claims.get("P569", [])), "d": _claim_year(claims.get("P570", [])), "dead": bool(live("P570")),
            "occ": [c["mainsnak"]["datavalue"]["value"]["id"] for c in live("P106") if c["mainsnak"].get("datavalue")]}


def exact_year(v):
    """A year read from a date is shown only when the date has at least year precision (9); century (7) and decade (8) dates
    are not years."""
    return v[0] if v and v[1] >= 9 else None


def enrich(p: dict, a: dict) -> None:
    """Sets the fields of the output on a merged person from its API record: sl (= number of Wikipedias), es, born, died, dead."""
    p["sl"], p["es"], p["dead"] = a["wp"], a["es"], bool(a["dead"])
    p["born"], p["died"] = exact_year(a["b"]), exact_year(a["d"])
    if p["born"] is not None and p["died"] is not None and (p["died"] < p["born"] or p["died"] - p["born"] > MAX_AGE):
        p["born"] = p["died"] = None  # an inconsistent pair is no fact: show neither


def looks_living(p: dict, this_year: int) -> bool:
    """No year of death and not so old that the person is certainly dead: it is shown like a living one and gets the living rules."""
    return p.get("died") is None and not (p.get("born") is not None and this_year - p["born"] > MAX_AGE)


def keep_person(p: dict, today_year: int) -> bool:
    """The owner's rule on the number of WIKIPEDIAS (`sl`): deceased with >= MIN_WIKIPEDIAS_DEAD; living only with
    >= MIN_WIKIPEDIAS_LIVING and an adult year of birth. A deceased with no known (precise) year of death that is not certainly
    dead by age shows like a living one, so it needs the living rules too."""
    if not p.get("name"):
        return False
    if not looks_living(p, today_year):
        return p["sl"] >= MIN_WIKIPEDIAS_DEAD
    if p["sl"] < MIN_WIKIPEDIAS_LIVING or p.get("born") is None:
        return False
    return today_year - p["born"] >= ADULT_AGE + 1  # born in year Y turns 18 in Y + 18 at the latest: be strict by a year


def pick_occupations(people: list[dict], order: dict[str, list[str]] | None = None) -> None:
    """Sets p["occupation"], a Spanish label or None. `order` {QID: occupation QIDs in the order of the item's statements}
    comes from the Wikidata API: the first of them that has a Spanish label (and is a current value) is the person's main one
    ("pintor" for Picasso). Without it (a person whose order was not fetched), the occupation with a Spanish label that the most
    people of the whole set have; ties by QID. Only a Spanish label counts: none is better than an English word."""
    order = order or {}
    freq: dict[str, int] = {}
    for p in people:
        for q in p["occ"]:
            freq[q] = freq.get(q, 0) + 1
    for p in people:
        have = {q: lab for q, (lab, es) in p["occ"].items() if es}
        first = next((q for q in order.get(p["qid"], []) if q in have), None)
        if first is None and have:
            first = sorted(have, key=lambda q: (-freq[q], int(q[1:])))[0]
        p["occupation"] = have[first] if first else None


def clean_description(desc) -> str | None:
    """The Spanish Wikidata description as shown, or None when it is useless or not an occupation: empty, "persona", "ser
    humano", "humano", "humana", a disambiguation or Wikimedia page, any digit (dates: "14.VIII.1824 - 19.VI.1899", "1940 -
    2004"; the contract allows no exact dates), birthplace text ("nacido en ..."), or no word of 4+ letters ("s. XVI").
    Trimmed; over DESC_MAX characters it is cut at the last ", " or " y " past half of DESC_MAX (else the last space), without
    a trailing stop word ("del", "y"...), and gets an ellipsis."""
    d = " ".join(desc.split()) if isinstance(desc, str) else ""
    low = d.lower()
    if not d or low in USELESS_DESC or low.startswith(USELESS_DESC_START):
        return None
    if re.search(r"\d", d) or re.search(r"\bnacid[oa]s?\b", low) or not re.search(r"[^\W\d_]{4,}", d):
        return None
    if len(d) > DESC_MAX:
        head = d[:DESC_MAX]
        cut = max(head.rfind(", "), head.rfind(" y "))
        if cut < DESC_MAX // 2:
            cut = head.rfind(" ")
        words = (head[:cut] if cut > 0 else head).rstrip(" ,;").split(" ")
        while len(words) > 1 and words[-1].lower() in STOP_WORDS:
            words.pop()
        d = " ".join(words).rstrip(" ,;") + "…"
    return d


def choose_occupation(label: str | None, desc, private=None) -> str | None:
    """The occupation shown: the cleaned Spanish description; else the P106 label `label`. `private(text) -> bool` (the privacy
    check of the builder) sends a description that trips it to the label."""
    d = clean_description(desc)
    if d and private is not None and private(d):
        d = None
    return d or label


def merge(records: list[dict]) -> list[dict]:
    """One record per person with ALL its candidate municipalities in `places` {INE: via} (a person with two places of birth is
    listed in both; the best `via` per municipality: direct, then 11-digit code, then P131 one level, then two levels). `muni` and
    `via` are the primary place (best via, then lowest INE code): the one used where a person must appear once (Spain)."""
    best: dict[str, dict] = {}
    for r in records:
        k = r["qid"]
        if k not in best:
            best[k] = dict(r, places={}, occ=dict(r["occ"]))
        b = best[k]
        if VIA_RANK[r["via"]] < VIA_RANK[b["places"].get(r["muni"], "p131_2")] or r["muni"] not in b["places"]:
            b["places"][r["muni"]] = r["via"]
        b["occ"].update(r["occ"])
        b["name"] = b["name"] or r["name"]
    for b in best.values():
        b["muni"], b["via"] = min(b["places"].items(), key=lambda kv: (VIA_RANK[kv[1]], kv[0]))
    return sorted(best.values(), key=lambda r: (r["muni"], -r["sl_all"], r["qid"]))


class WikidataPersonajes(Source):
    info = SourceInfo(
        id="wikidata_personajes",
        title="Wikidata: personajes nacidos en cada municipio",
        publisher="Wikidata",
        homepage="https://www.wikidata.org/",
        license="CC0 1.0",
        description="Personas con artículo en Wikipedia nacidas en cada municipio español (fallecidas, y vivas solo si son muy "
        "conocidas), con año de nacimiento, año de muerte y una ocupación (la descripción en español de Wikidata), consultadas al servicio SPARQL de Wikidata.",
        used_for=["Personajes famosos de cada municipio, provincia y comunidad"],
    )

    def _url(self, query: str) -> str:
        return ENDPOINT + "?format=json&query=" + urllib.parse.quote(query)

    def _rel(self, kind: str, prefix: str) -> str:
        return f"{kind}_{prefix}.json"

    def _get(self, kind: str, prefix: str, force: bool) -> None:
        """One query; on a timeout it is split by the next digit of the INE code (down to 5 digits)."""
        rel = self._rel(kind, prefix)
        if (self.raw_dir / f"{kind}_{prefix}.split").exists() and not force:
            for d in "0123456789":
                self._get(kind, prefix + d, force)
            return
        if (self.raw_dir / rel).exists() and not force:
            return
        for attempt in range(4):
            try:
                self.download(self._url(KINDS[kind] % prefix), rel, force=force, headers=HEADERS)
                time.sleep(PAUSE_S)
                try:
                    json.loads((self.raw_dir / rel).read_text(encoding="utf-8"))["results"]["bindings"]
                except (ValueError, KeyError):  # a 200 with a body cut by the 60 s limit
                    self.discard(rel)
                    break
                return
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(int(e.headers.get("Retry-After") or RETRY_PAUSE_S) + 1)
                    continue
                if e.code not in (500, 502, 503, 504):
                    raise
                break  # the 60 s limit answers 500 (TimeoutException): split below
            except (TimeoutError, urllib.error.URLError, ConnectionError):
                time.sleep(RETRY_PAUSE_S)
        if len(prefix) >= 5:
            raise RuntimeError(f"wikidata_personajes: {kind} {prefix} keeps failing")
        # a split query: mark the parent as done by a small index file listing the children
        for d in "0123456789":
            self._get(kind, prefix + d, force)
        (self.raw_dir / f"{kind}_{prefix}.split").write_text(prefix, encoding="utf-8")

    def fetch(self, force=False):
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        for prov in PROVINCES:
            for kind in KINDS:
                self._get(kind, prov, force)
        qids = sorted({p["qid"] for p in self._merged()[1]}, key=lambda q: int(q[1:]))
        self._fetch_api(qids)
        self._fetch_desc(qids)

    def _merged(self):
        files = [(kind, f) for prov in PROVINCES for kind in KINDS for f in self._files(kind, prov)]
        records = []
        for kind, rel in files:
            bindings = json.loads((self.raw_dir / rel).read_text(encoding="utf-8"))["results"]["bindings"]
            records += parse_rows(bindings, {"d": False, "v": True, "w": "p131_2"}[kind])
        return files, merge(records)

    def _api(self, ids: list[str], props: str = "claims|sitelinks") -> dict:
        params = {"action": "wbgetentities", "ids": "|".join(ids), "props": props, "format": "json", "formatversion": 2}
        if props == "descriptions":
            params["languages"] = "es"
        req = urllib.request.Request(
            API + "?" + urllib.parse.urlencode(params),
            headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
        return json.loads(body)

    def _fetch_api(self, qids: list[str]) -> None:
        """For each candidate: `api_record` (Wikipedia count, eswiki title, birth and death year with precision, P106 in statement
        order), cached in data/raw/wikidata_personajes/people_api.json: {QID: record}."""
        path = self.raw_dir / API_FILE
        have = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        todo = [q for q in qids if q not in have]
        batches = [todo[i:i + 50] for i in range(0, len(todo), 50)]

        def get(batch: list[str]) -> dict:
            for attempt in range(4):
                try:
                    return self._api(batch)["entities"]
                except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
                    time.sleep(RETRY_PAUSE_S)
            raise RuntimeError("wikidata_personajes: the Wikidata API keeps failing")

        with ThreadPoolExecutor(API_WORKERS) as pool:  # a few requests at a time
            for n, (batch, ents) in enumerate(zip(batches, pool.map(get, batches))):
                for q in batch:
                    have[q] = api_record(ents.get(q) or {})
                if n % 10 == 9 or n + 1 == len(batches):
                    atomic_write_text(path, json.dumps(have, separators=(",", ":")))

    def _fetch_desc(self, qids: list[str]) -> None:
        """Spanish description of each candidate (null when it has none), cached in data/raw/wikidata_personajes/people_desc.json:
        {QID: description | null}. Only the QIDs missing from the cache are fetched."""
        path = self.raw_dir / DESC_FILE
        have = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        todo = [q for q in qids if q not in have]
        batches = [todo[i:i + 50] for i in range(0, len(todo), 50)]

        def get(batch: list[str]) -> dict:
            for attempt in range(4):
                try:
                    return self._api(batch, "descriptions")["entities"]
                except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
                    time.sleep(RETRY_PAUSE_S)
            raise RuntimeError("wikidata_personajes: the Wikidata API keeps failing")

        with ThreadPoolExecutor(API_WORKERS) as pool:
            for n, (batch, ents) in enumerate(zip(batches, pool.map(get, batches))):
                for q in batch:
                    have[q] = (((ents.get(q) or {}).get("descriptions") or {}).get("es") or {}).get("value") or None
                if n % 10 == 9 or n + 1 == len(batches):
                    atomic_write_text(path, json.dumps(have, separators=(",", ":"), ensure_ascii=False))

    def _files(self, kind: str, prefix: str) -> list[str]:
        if (self.raw_dir / f"{kind}_{prefix}.split").exists():
            return [f for d in "0123456789" for f in self._files(kind, prefix + d)]
        return [self._rel(kind, prefix)]

    def process(self):
        files, merged = self._merged()
        path = self.raw_dir / API_FILE
        api = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        people, no_api = [], 0
        for p in merged:
            if p["qid"] not in api:
                no_api += 1
                continue
            enrich(p, api[p["qid"]])
            if keep_person(p, date.today().year):
                people.append(p)
        pick_occupations(people, {q: a["occ"] for q, a in api.items()})
        dpath = self.raw_dir / DESC_FILE
        desc = json.loads(dpath.read_text(encoding="utf-8")) if dpath.exists() else {}
        from ..check import privacy_violations  # the builder's privacy check: a description that trips it falls back to the label
        private = lambda text: bool(privacy_violations({"occupation": text}))
        for p in people:
            p["occupation"] = choose_occupation(p["occupation"], desc.get(p["qid"]), private)
        manifest = read_manifest(self.id)
        qdate = max((manifest[f]["retrieved"][:10] for _, f in files if f in manifest), default=date.today().isoformat())
        return {
            "vintage": f"Wikidata (consulta SPARQL y API, {qdate})",
            "_files": [f for _, f in files],
            "query_date": qdate,
            "min_wikipedias_dead": MIN_WIKIPEDIAS_DEAD,
            "min_wikipedias_living": MIN_WIKIPEDIAS_LIVING,
            "no_api_record": no_api,
            "people": [{"qid": p["qid"], "muni": p["muni"], "name": p["name"], "born": p["born"], "died": p["died"],
                        "dead": p["dead"], "occupation": p["occupation"], "sl": p["sl"], "es": p["es"], "via": p["via"],
                        "places": p["places"]} for p in people],
        }

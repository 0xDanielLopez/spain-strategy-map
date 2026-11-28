"""ISPA 2025 (pay of 2024): what the mayors of the town halls and the presidents and councillors of the autonomous
communities were paid. Ministerio para la Transformación Digital y de la Función Pública (digital.gob.es).

Files (one folder, retrib_2024/):
* retribuciones_alcaldes.xlsx: one row per town hall, AYUNTAMIENTO | PROVINCIA | CCAA | RÉGIMEN DEDICACIÓN | TOTAL PERCIBIDO.
* ayuntamientos_sin_remitir.xlsx: the town halls that sent nothing, with their inhabitants.
* presidentes_consejeros_ccaa.xlsx: one row per autonomous community and office, with the number of people and the pay per person.
* funcionarios_ccaa.pdf: kept for the provenance of the hand-typed table of civil-servant averages (not parsed here).

NO personal names exist in these files and none are added here. The files carry no INE code either: each town hall is
joined to its INE code by normalised name + province against the municipalities of gisco_lau (see `match_names`).
The total is read by COLUMN POSITION (the Barakaldo row has an extra empty cell after the total).
Standard library only.
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
from email.utils import parsedate_to_datetime

from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text, load_interim
from .auf import read_sheet

BASE = "https://digital.gob.es/content/dam/portal-mtdfp/funcion-publica/dgfp/ispa/ispa2025/retrib_2024/"
ALCALDES, SIN_REMITIR, CCAA, FUNC_CCAA = (
    "retribuciones_alcaldes.xlsx", "ayuntamientos_sin_remitir.xlsx", "presidentes_consejeros_ccaa.xlsx", "funcionarios_ccaa.pdf")
FILES = [ALCALDES, SIN_REMITIR, CCAA, FUNC_CCAA]
FILE_LABEL = {ALCALDES: "alcaldes", SIN_REMITIR: "ayuntamientos sin remitir", CCAA: "cargos autonómicos",
              FUNC_CCAA: "funcionariado autonómico"}
HEADERS = {"User-Agent": "spain-strategy-map/1.0 (open-source map project)"}
LAST_MODIFIED_FILE = "last_modified.json"
SHEET = "Hoja1"
YEAR = 2024  # year of the pay (ISPA 2025 edition)

# Province code -> the name as the INE writes it, for the join of the ISPA province column ("Alacant/Alicante", "Rioja, La").
PROVINCE_NAMES = {
    "01": "Araba/Álava", "02": "Albacete", "03": "Alicante/Alacant", "04": "Almería", "05": "Ávila", "06": "Badajoz",
    "07": "Illes Balears", "08": "Barcelona", "09": "Burgos", "10": "Cáceres", "11": "Cádiz", "12": "Castellón/Castelló",
    "13": "Ciudad Real", "14": "Córdoba", "15": "A Coruña", "16": "Cuenca", "17": "Girona", "18": "Granada",
    "19": "Guadalajara", "20": "Gipuzkoa", "21": "Huelva", "22": "Huesca", "23": "Jaén", "24": "León", "25": "Lleida",
    "26": "La Rioja", "27": "Lugo", "28": "Madrid", "29": "Málaga", "30": "Murcia", "31": "Navarra", "32": "Ourense",
    "33": "Asturias", "34": "Palencia", "35": "Las Palmas", "36": "Pontevedra", "37": "Salamanca",
    "38": "Santa Cruz de Tenerife", "39": "Cantabria", "40": "Segovia", "41": "Sevilla", "42": "Soria", "43": "Tarragona",
    "44": "Teruel", "45": "Toledo", "46": "Valencia/València", "47": "Valladolid", "48": "Bizkaia", "49": "Zamora",
    "50": "Zaragoza", "51": "Ceuta", "52": "Melilla",
}
DEDICACION = {"exclusiva": "exclusiva", "parcial": "parcial", "sin dedicacion": "sin dedicación"}
CARGO = {"presidente/a": "presidente", "vicepresidente/a": "vicepresidente", "consejero/a": "consejero"}
# Rows the name join cannot resolve (the ISPA text differs from the INE nomenclator, or the INE name of the municipality
# changed), as (province code, ISPA name) -> INE code. Each was checked by hand against the gisco_lau list.
# "Alfarp" is the one València row left over: gisco_lau has no Alfarp, and its only València municipality without an ISPA row
# is 46026 Alfarb, so both are taken as the same town hall (the join is by name, not by code, and this pair is the unique rest).
ALIASES: dict[tuple[str, str], str] = {
    ("01", "Erriberabeitia"): "01047",  # Ribera Baja
    ("33", "Mieres (Asturias)"): "33037",
    ("17", "Mieres (Girona)"): "17105",
    ("08", "Bigues I Riells"): "08023",  # Bigues i Riells del Fai
    ("09", "Santa María Rivarredonda"): "09353",  # Santa María Ribarredonda
    ("17", "Calonge"): "17034",  # Calonge i Sant Antoni
    ("17", "Masarac I Vilarnadal"): "17100",
    ("07", "Maó-Mahón"): "07032",
    ("25", "Pont de Suert"): "25173",  # El Pont de Suert
    ("17", "Brunyola"): "17028",  # Brunyola i Sant Martí Sapresa
    ("43", "la Bisbal de Montsant"): "43027",  # Bisbal de Falset, La
    ("31", "Valle de Elorz / Elortzibar"): "31088",  # Noáin (Valle de Elorz) / Noain (Elortzibar)
    ("46", "Alfarp"): "46026",  # Alfarb: see above
}

_ARTICLE_LAST = re.compile(r"^(.*?),\s*(el|la|los|las|l'|els|les|o|a|os|as|lo|es|sa|ses|na)$", re.I)


def plain(text: str) -> str:
    """Lower case without accents or diacritics."""
    return "".join(c for c in unicodedata.normalize("NFD", text or "") if not unicodedata.combining(c)).lower()


def side_key(side: str) -> str:
    """One language side of a name as a join key: "Coruña, A" and "A Coruña" -> "acoruna"; "l'Alfàs del Pi" -> "lalfasdelpi".
    Only letters and digits stay (spaces, hyphens, apostrophes and the middle dot of "l·l" go)."""
    side = re.sub(r"\(\*+\)", "", side or "").strip()
    m = _ARTICLE_LAST.match(side)
    if m:
        side = f"{m.group(2)} {m.group(1)}"
    return re.sub(r"[^a-z0-9]", "", plain(side))


def name_keys(name: str) -> tuple[str, list[str]]:
    """(key of the whole name, keys of each side of "A/B" or "A / B")."""
    parts = [p for p in re.split(r"\s*/\s*", (name or "").strip()) if p]
    sides = [side_key(p) for p in parts]
    return "".join(sides), [s for s in sides if s]


def province_code(name: str) -> str | None:
    """INE province code from the ISPA province text, or None."""
    sides = set(name_keys(name)[1])
    for code, ine in PROVINCE_NAMES.items():
        if sides & set(name_keys(ine)[1]):
            return code
    return None


def match_names(rows: list[dict], municipalities: list[dict]) -> None:
    """Add "code" (INE code or None) to every row {name, province_code}, in place.

    A row matches a municipality of its own province when the whole normalised name is equal, or when exactly one
    municipality shares one of the language sides. Ambiguity (two municipalities share a side) leaves the row unmatched.
    """
    aliases = {(p, name_keys(n)[0]): c for (p, n), c in ALIASES.items()}
    whole: dict[tuple[str, str], set[str]] = {}
    sides: dict[tuple[str, str], set[str]] = {}
    for m in municipalities:
        full, parts = name_keys(m["name"])
        whole.setdefault((m["province"], full), set()).add(m["code"])
        for s in parts:
            sides.setdefault((m["province"], s), set()).add(m["code"])
    for r in rows:
        prov = r.get("province_code")
        full, parts = name_keys(r["name"])
        code = aliases.get((prov, full))
        if code is None:
            hit = whole.get((prov, full), set())
            if len(hit) != 1:
                cands = set()
                for s in parts:
                    cands |= sides.get((prov, s), set())
                hit = cands if len(cands) == 1 else hit
            code = next(iter(hit)) if len(hit) == 1 else None
        r["code"] = code


def to_float(text: str) -> float | None:
    try:
        return round(float(text), 2)
    except (TypeError, ValueError):
        return None


def _data_rows(rows: list[list[str]], header_first: str) -> tuple[dict[str, int], list[list[str]]]:
    """Column positions (by header text) and the rows under the header row (the first with `header_first`)."""
    for i, r in enumerate(rows):
        cells = [plain(c).replace("º", "").strip() for c in r]  # "Nº HABITANTES" -> "n habitantes"
        if header_first in cells:
            return {c: j for j, c in enumerate(cells) if c}, rows[i + 1:]
    raise ValueError(f"header row with {header_first!r} not found")


def _cell(r: list[str], i: int) -> str:
    return r[i].strip() if i < len(r) else ""


def parse_alcaldes(rows: list[list[str]]) -> list[dict]:
    """Mayors' rows: {name, province, ccaa, dedicacion, total}. Columns are read by the position of their header."""
    idx, body = _data_rows(rows, "ayuntamiento")
    out = []
    for r in body:
        name = _cell(r, idx["ayuntamiento"])
        total = to_float(_cell(r, idx["total percibido"]))
        if not name or total is None:  # footnotes and blank rows
            continue
        ded = DEDICACION.get(plain(_cell(r, idx["regimen dedicacion"])))
        out.append({"name": name, "province": _cell(r, idx["provincia"]), "ccaa": _cell(r, idx["ccaa"]),
                    "dedicacion": ded, "total": total})
    return out


def parse_sin_remitir(rows: list[list[str]]) -> list[dict]:
    idx, body = _data_rows(rows, "ayuntamiento")
    out = []
    for r in body:
        name = _cell(r, idx["ayuntamiento"])
        hab = to_float(_cell(r, idx["n habitantes"]))
        if not name or hab is None:
            continue
        out.append({"name": re.sub(r"\s*\(\*+\)\s*$", "", name), "province": _cell(r, idx["provincia"]),
                    "ccaa": _cell(r, idx["ccaa"]), "habitantes": int(hab)})
    return out


def parse_ccaa(rows: list[list[str]]) -> list[dict]:
    """Presidents, vice-presidents and councillors of the autonomous communities: {ccaa, cargo, n, retribucion}."""
    idx, body = _data_rows(rows, "comunidad autonoma")
    out = []
    for r in body:
        ccaa = _cell(r, idx["comunidad autonoma"])
        cargo = CARGO.get(plain(_cell(r, idx["cargo"])).replace(" /", "/"))
        pay = to_float(_cell(r, idx["retribucion (por persona)"]))
        n = to_float(_cell(r, idx["n efectivos"]))
        if ccaa and cargo and pay is not None and n is not None:
            out.append({"ccaa": ccaa, "cargo": cargo, "n": int(n), "retribucion": pay})
    return out


def _with_codes(rows: list[dict], municipalities: list[dict]) -> list[dict]:
    for r in rows:
        r["province_code"] = province_code(r["province"])
    match_names(rows, municipalities)
    return rows


def dates_text(lms: dict[str, str]) -> str:
    """'alcaldes 13-11-2026, ...' : one date per file, grouped by date, so no figure is credited with another file's date."""
    if not lms:
        return "fecha desconocida"
    by_date: dict[str, list[str]] = {}
    for f in FILES:
        if f in lms:
            by_date.setdefault(lms[f], []).append(FILE_LABEL[f])
    fmt = lambda d: f"{d[8:10]}-{d[5:7]}-{d[:4]}"
    return "; ".join(f"{fmt(d)} ({', '.join(names)})" for d, names in sorted(by_date.items(), reverse=True))


class Ispa(Source):
    info = SourceInfo(
        id="ispa",
        title="ISPA 2025: retribuciones de alcaldes y de presidentes y consejeros autonómicos (pago de 2024)",
        publisher="Ministerio para la Transformación Digital y de la Función Pública",
        homepage="https://digital.gob.es/funcion-publica/dgfp/espacio-ispa/estadisticas/informac_estad_2024",
        license="Reutilización permitida, también comercial, citando el origen y la fecha de la última actualización "
        "(condiciones generales de https://digital.gob.es/nota-legal). Origen de los datos: Ministerio para la "
        "Transformación Digital y de la Función Pública. El Ministerio no participa, patrocina ni apoya esta reutilización.",
        description="Lo que cobró en 2024 el alcalde de cada ayuntamiento y su régimen de dedicación, los ayuntamientos "
        "que no enviaron datos, y lo que cobraron los presidentes y consejeros de cada comunidad autónoma. Los ficheros "
        "no llevan nombres de personas.",
        used_for=["Sueldo del alcalde por municipio", "Panel de sueldos públicos"],
    )

    def fetch(self, force=False):
        for f in FILES:
            self.download(BASE + f, f, force=force, headers=HEADERS, expect_binary=True)
        stamp = self.raw_dir / LAST_MODIFIED_FILE
        old_format = stamp.exists() and "files" not in json.loads(stamp.read_text())
        if (force or old_format or not stamp.exists()) and not self.offline:
            files = {}
            for f in FILES:  # each file has its own date: the terms ask for the date of the last update of what is reused
                with urllib.request.urlopen(urllib.request.Request(BASE + f, method="HEAD", headers=HEADERS), timeout=60) as resp:
                    lm = resp.headers.get("Last-Modified")
                if lm:
                    files[f] = lm
            if files:
                atomic_write_text(stamp, json.dumps({"files": files}))

    def _last_modified_files(self) -> dict[str, str]:
        """ISO date of the last update of each ISPA file, by file name (empty when unknown)."""
        stamp = self.raw_dir / LAST_MODIFIED_FILE
        if not stamp.exists():
            return {}
        data = json.loads(stamp.read_text())
        return {f: parsedate_to_datetime(lm).date().isoformat() for f, lm in data.get("files", {}).items()}

    def process(self):
        municipalities = load_interim("gisco_lau")["municipalities"]
        alcaldes = _with_codes(parse_alcaldes(read_sheet(self.raw_dir / ALCALDES, SHEET)), municipalities)
        sin_remitir = _with_codes(parse_sin_remitir(read_sheet(self.raw_dir / SIN_REMITIR, SHEET)), municipalities)
        cargos = parse_ccaa(read_sheet(self.raw_dir / CCAA, SHEET))
        for r in alcaldes + sin_remitir:
            del r["province_code"]
        matched = sum(r["code"] is not None for r in alcaldes)
        codes = [r["code"] for r in alcaldes if r["code"]]
        if len(codes) != len(set(codes)):
            raise ValueError("two ISPA rows matched the same INE code")
        unmatched = [r for r in alcaldes + sin_remitir if r["code"] is None]
        rate = matched / len(alcaldes)
        print(f"    mayors matched to an INE code: {matched} of {len(alcaldes)} ({rate:.2%}); "
              f"sin remitir matched {sum(r['code'] is not None for r in sin_remitir)} of {len(sin_remitir)}")
        lms = self._last_modified_files()
        return {
            "vintage": f"ISPA 2025 (retribuciones de {YEAR}), ficheros actualizados el {dates_text(lms)}",
            "_files": FILES,
            "ano": YEAR,
            "last_modified": lms.get(ALCALDES),  # the mayors file (what the map's indicator uses)
            "files_last_modified": lms,
            "alcaldes": alcaldes,
            "sin_remitir": sin_remitir,
            "ccaa_cargos": cargos,
            "match": {"alcaldes": len(alcaldes), "matched": matched, "rate": round(rate, 4)},
            "unmatched": unmatched,
        }

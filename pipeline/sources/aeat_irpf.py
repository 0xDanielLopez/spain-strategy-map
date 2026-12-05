"""AEAT, Estadística de los declarantes del IRPF por municipios, ejercicio 2024 (published in September 2026).

What the Agencia Tributaria publishes, and what we read:
  - 17 official XLSX annexes ("Datos estadísticos base", one per autonomous community of the common tax territory: no País Vasco,
    no Navarra), with a row per municipality and its INE code. Sheet "1.1" has the "Número total declaraciones" and sheet "1.4" the
    amounts in euros of "RENTA BRUTA" and "RENTA DISPONIBLE". The AEAT does not publish the means in a file: only in its web pages.
  - The two means are the AEAT's own definition: the amount divided by the number of DECLARATIONS (not by people: a joint return
    counts once and covers two taxpayers, so it is not an income per person nor per household). We divide and round to the euro, and
    `process` proves it is the same figure the AEAT prints: the national mean and the number of declarations of its "Total" page
    match the sum of the annexes, and the seven components add up to the gross income of every municipality.
  - The AEAT publishes the municipal means only for the municipalities of more than 1,000 inhabitants (its web list, "Detalle de los
    municipios con más de 1.000 habitantes"). The annexes also hold the smaller ones; we do NOT show them: those say "sin dato en esta
    estadística". The list is read from the 24 letter pages (name-INE code).
  - Statistical secrecy: a cell with "S.E." is None, never 0.
Aggregates per municipality only; nothing about people. The fiscal year is 2024 (income earned in 2024, declared in 2025).
"""

from __future__ import annotations

import html
import re
import zipfile
import xml.etree.ElementTree as ET

from ..core.source import Source, SourceInfo
from .ine_sections import _xlsx_rows

YEAR = 2024
SITES = "https://sede.agenciatributaria.gob.es/AEAT/Contenidos_Comunes/La_Agencia_Tributaria/Estadisticas/Publicaciones/sites"
ANNEX_URL = SITES + "/irpfmunicipios_ccaa/2024/docs/irpf_municipios_ccaa/2024/irpf_municipios_ccaa-2024_{name}.xlsx"
ANNEXES = ["Andalucia", "Aragon", "Baleares", "Canarias", "Cantabria", "Castilla-LaMancha", "CastillayLeon", "Catalunia", "Ceuta",
           "ComunidaddeMadrid", "ComunidadValenciana", "Extremadura", "Galicia", "LaRioja", "Melilla", "Murcia", "PrincipadodeAsturias"]
PAGE_URL = SITES + "/irpfmunicipios/2024/{page}.html"
TOTAL_PAGE = "jrubik28b31410534a65101f6d0deb7e75a87859f3915f"  # "Datos municipales ... Total": national figures and the menu of letters
LETTER_PAGE = "jrubik186476361ff49274bb5fb79b0c5500c1fd9d079b"  # the page of the letter J (every letter page lists all the letters)
HOME_URL = "https://sede.agenciatributaria.gob.es/Sede/estadisticas/estadisticas-impuesto/estadistica-declarantes-irpf-municipios.html"
CATALOGUE_URL = "https://sede.agenciatributaria.gob.es/Sede/datosabiertos/catalogo/hacienda/Estadistica_de_los_declarantes_del_IRPF_por_municipios.shtml"
LEGAL_URL = "https://sede.agenciatributaria.gob.es/Sede/condiciones-uso-sede-electronica/aviso-legal/utilizacion-informacion-contenida-web-aeat.html"
SHEET_DECL, SHEET_AMOUNT = "1.1", "1.4"
H_CODE, H_DECL = "Código Municipio", "Número total declaraciones"
H_GROSS, H_NET = "RENTA BRUTA", "RENTA DISPONIBLE"
H_PARTS = ["RENTAS DEL TRABAJO", "RENTAS DEL CAPITAL MOBILIARIO", "RENTAS DE BIENES INMUEBLES NO AFECTOS A ACTIV. ECONÓMICAS",
           "RENTAS DE ACTIVIDADES ECONÓMICAS", "OTRAS RENTAS", "GANANCIAS PATRIMONIALES NETAS", "RENTAS EXENTAS"]
CODE_RE = re.compile(r"^\d{5}$")
ITEM_RE = re.compile(r'href="(jrubik[0-9a-f]+)\.html" role="menuitem">([^<]+?)-(\d{5})</a>')
LETTER_RE = re.compile(r'href="(jrubik[0-9a-f]+)\.html" role="menuitem">([A-Z])</a>')
MIN_MUNICIPALITIES = 7500   # the AEAT's "Total" page counts 7,604 municipalities of the common territory
MIN_PUBLISHED = 2800        # municipalities of more than 1,000 inhabitants in the AEAT list (about 2,900 in 2024)
NATION_GAP = 1.0            # euros: the sum of the annexes against the AEAT's national total (the amounts have cents)
MUNI_GAP = 2               # municipalities: the AEAT's "Total" page counts 7,604 and the annexes have 7,603 codes (it does not say which one is missing)
ALIASES = {"55001": "51001", "56001": "52001"}  # Ceuta and Melilla: the annexes use the AEAT's own codes, the web list and the map the INE ones
PARTS_GAP = 1.0             # euros: the seven components against the gross income of a municipality


def _norm(text) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\xa0", " ")).strip()


def num(text) -> float | None:
    """A cell: number -> float; "S.E." (statistical secrecy) and blanks -> None, never 0. Anything else is an error."""
    t = _norm(text)
    if t in ("", "S.E."):
        return None
    try:
        return float(t)
    except ValueError:
        raise ValueError(f"unexpected IRPF cell {text!r}") from None


def mean(total, declarations) -> int | None:
    """The AEAT's mean: the amount divided by the number of declarations, to the euro (round half up). None when either is missing."""
    if total is None or not declarations:
        return None
    return int(total / declarations + 0.5)


def _columns(row: dict, wanted) -> dict:
    """Column letter of each wanted header in a header row (the headers have line breaks and runs of blanks)."""
    heads = {_norm(v): k for k, v in row.items()}
    return {h: heads[h] for h in wanted if h in heads}


def parse_sheet(rows, wanted) -> tuple[dict, dict]:
    """(municipalities, provinces) of one sheet of an annex.
    municipalities = {INE code: [{header: float | None, "name"}, ...]}: a list because the annexes put the municipalities that were
    merged into another long ago (names in capitals, e.g. IRIEPAL under Guadalajara) under the code of the surviving one, in separate
    rows, and the AEAT's own figures of that municipality add them up. provinces = {name: {header: float | None}} (the province's own
    total row). A header row is the one whose column E says "Distribución Geográfica"; the sections without a "Código Municipio" are the
    community and province totals, which we skip."""
    cols: dict = {}
    muni: dict = {}
    prov: dict = {}
    for r in rows:
        if _norm(r.get("E")) == "Distribución Geográfica":
            cols = _columns(r, [H_CODE, *wanted])
            continue
        if H_CODE not in cols:
            continue
        code = _norm(r.get(cols[H_CODE]))
        if CODE_RE.match(code):
            muni.setdefault(code, []).append({**{h: num(r.get(cols[h])) for h in wanted if h in cols}, "name": _norm(r.get("G"))})
        elif r.get("F") and not r.get("G") and not r.get(cols[H_CODE]):
            prov[_norm(r["F"])] = {h: num(r.get(cols[h])) for h in wanted if h in cols}
    return muni, prov


def _add(values: list):
    """Sum of the cells; None as soon as one is hidden."""
    return None if not values or None in values else sum(values)


def parse_annex(path) -> tuple[dict, dict]:
    """(municipalities, provinces) of one annex. municipalities = {code: {"name", "rows", "hidden", "declarations", "gross", "net",
    "decl_known", "gross_known", "net_known", "parts_gap"}}: the totals over the rows of the code (None when a row is under secrecy),
    `hidden` = rows under secrecy, `*_known` = the sum of the rows that have a figure. `parts_gap` = |sum of the seven components -
    gross income| over the rows that have all of them."""
    d_m, d_p = parse_sheet(_xlsx_rows(path, SHEET_DECL), [H_DECL])
    a_m, a_p = parse_sheet(_xlsx_rows(path, SHEET_AMOUNT), [H_GROSS, H_NET, *H_PARTS])
    if not d_m or {c: len(v) for c, v in d_m.items()} != {c: len(v) for c, v in a_m.items()}:
        raise ValueError(f"{path}: the municipalities of sheets {SHEET_DECL} and {SHEET_AMOUNT} are not the same ({len(d_m)} against {len(a_m)})")
    out = {}
    for c, drows in d_m.items():
        arows = a_m[c]
        decl = [r.get(H_DECL) for r in drows]
        gross = [r.get(H_GROSS) for r in arows]
        net = [r.get(H_NET) for r in arows]
        gaps = [abs(sum(r[h] for h in H_PARTS) - r[H_GROSS]) for r in arows if r.get(H_GROSS) is not None and all(r.get(h) is not None for h in H_PARTS)]
        out[c] = {"name": next((r["name"] for r in drows if r["name"] != r["name"].upper()), drows[0]["name"]), "rows": len(drows), "hidden": sum(1 for d, g, n in zip(decl, gross, net) if None in (d, g, n)),
                  "declarations": _add(decl), "gross": _add(gross), "net": _add(net),
                  "decl_known": sum(v for v in decl if v is not None), "gross_known": sum(v for v in gross if v is not None),
                  "net_known": sum(v for v in net if v is not None), "parts_gap": max(gaps) if gaps else None}
    prov = {n: {"declarations": d_p[n].get(H_DECL), "gross": a_p.get(n, {}).get(H_GROSS), "net": a_p.get(n, {}).get(H_NET)} for n in d_p}
    return out, prov


def check_provinces(muni: dict, prov: dict) -> None:
    """Every province total row of the annex is the sum of the municipalities of one province. Exact when no row of the province is
    under secrecy; otherwise the rows with a figure add up to a little less (hidden rows are tiny: at most 50 declarations and
    1 million euros each). The province is the one with the closest sum: the rows carry the name, the municipalities the code."""
    by: dict[str, list] = {}
    for c, m in muni.items():
        by.setdefault(c[:2], []).append(m)
    for name, p in prov.items():
        if p.get("declarations") is None:
            continue
        diff = {c: p["declarations"] - sum(m["decl_known"] for m in ms) for c, ms in by.items()}
        c = min(diff, key=lambda k: abs(diff[k]))
        hidden = sum(m["hidden"] for m in by[c])
        if not 0 <= diff[c] <= 50 * hidden or (hidden == 0 and diff[c] != 0):
            raise ValueError(f"province {name}: its {p['declarations']} declarations are not the sum of the municipalities of province {c} (gap {diff[c]}, {hidden} hidden rows)")
        for key in ("gross", "net"):
            gap = (p.get(key) or 0) - sum(m[key + "_known"] for m in by[c])
            if p.get(key) is not None and not (-PARTS_GAP <= gap <= 1e6 * hidden + PARTS_GAP):
                raise ValueError(f"province {name}: the {key} total {p[key]} is not the sum of its municipalities (gap {gap:.0f}, {hidden} hidden rows)")


def national_page(text: str) -> dict:
    """{"declarations", "gross_mean", "net_mean", "gross"} of the AEAT's "Total" page (Spain without País Vasco and Navarra)."""
    want = {"NÚMERO DE DECLARACIONES": "declarations", "RENTA BRUTA MEDIA": "gross_mean", "RENTA DISPONIBLE MEDIA": "net_mean",
            "RENTA BRUTA": "gross", "NÚMERO DE MUNICIPIOS": "municipalities"}
    out = {}
    for th, td in re.findall(r"<th[^>]*>(.*?)</th><td[^>]*>(.*?)</td>", text, flags=re.S):
        k = _norm(html.unescape(re.sub(r"<[^>]+>", "", th)))
        k = k.removeprefix("Esquina Total ")
        if k in want and want[k] not in out:
            out[want[k]] = int(_norm(html.unescape(re.sub(r"<[^>]+>", "", td))).replace(".", ""))
    if set(out) != set(want.values()):
        raise ValueError(f"IRPF total page: missing {sorted(set(want.values()) - set(out))}")
    return out


def page_date(text: str) -> str | None:
    """YYYY-MM-DD of the page's <meta name="date" content="9/10/26 13:36"> (day/month/2-digit year)."""
    m = re.search(r'<meta name="date" content="(\d{1,2})/(\d{1,2})/(\d{2})', text)
    return f"20{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None


def letters(text: str) -> list[tuple[str, str]]:
    """(page, letter) of the alphabetical menu of any letter page."""
    return sorted({(h, L) for h, L in LETTER_RE.findall(text)}, key=lambda x: x[1])


def published_pages(text: str) -> dict[str, str]:
    """{INE code: page name} of the municipalities listed in one letter page (the menu items "Name-12345")."""
    return {m.group(3): m.group(1) for m in ITEM_RE.finditer(text)}


def municipal_page(text: str) -> dict:
    """{"declarations", "gross", "net"} the AEAT prints on the page of one municipality (the means are whole euros)."""
    want = {"NÚMERO DE DECLARACIONES": "declarations", "RENTA BRUTA MEDIA": "gross", "RENTA DISPONIBLE MEDIA": "net"}
    out = {}
    for th, td in re.findall(r"<th[^>]*>(.*?)</th><td[^>]*>(.*?)</td>", text, flags=re.S):
        k = _norm(html.unescape(re.sub(r"<[^>]+>", "", th))).removeprefix("Esquina Total ")
        if k in want and want[k] not in out:
            out[want[k]] = int(_norm(html.unescape(re.sub(r"<[^>]+>", "", td))).replace(".", ""))
    if set(out) != set(want.values()):
        raise ValueError(f"IRPF municipal page: missing {sorted(set(want.values()) - set(out))}")
    return out


def created(path) -> str | None:
    """Date (YYYY-MM-DD) the annex was created, from its docProps; None if the file has none."""
    try:
        with zipfile.ZipFile(path) as zf:
            root = ET.fromstring(zf.read("docProps/core.xml"))
    except (KeyError, OSError, ET.ParseError, zipfile.BadZipFile):
        return None
    for el in root.iter():
        if el.tag.endswith("}created") and el.text:
            return el.text[:10]
    return None


class AeatIrpf(Source):
    info = SourceInfo(
        id="aeat_irpf",
        title="Estadística de los declarantes del IRPF por municipios, ejercicio 2024: renta bruta y renta disponible por declaración",
        publisher="Agencia Estatal de Administración Tributaria (AEAT)",
        homepage=HOME_URL,
        license="Reutilización permitida, también comercial, con tres condiciones (aviso legal de la sede de la AEAT): citar la fuente, "
        "mencionar la fecha de la última actualización y no desnaturalizar el contenido de la información.",
        description="Número de declaraciones del IRPF del ejercicio 2024 y renta bruta y renta disponible medias por declaración de cada "
        "municipio de más de 1.000 habitantes del territorio fiscal común (no incluye País Vasco ni Navarra). Es por declaración, no por "
        "persona ni por hogar: una declaración conjunta cuenta una vez y cubre a dos titulares. Las medias son el importe entre el "
        "número de declaraciones (la definición de la AEAT).",
        used_for=["Ficha del municipio: declaraciones del IRPF y renta bruta y disponible media por declaración (bajo la renta)"],
    )

    def _letter_files(self):
        return sorted(self.raw_dir.glob("letra_*.html"))

    def _annexes(self):
        return [self.raw_dir / f"irpf_municipios_ccaa-2024_{n}.xlsx" for n in ANNEXES]

    def _published(self) -> dict[str, str]:
        pages: dict[str, str] = {}
        for f in self._letter_files():
            pages.update(published_pages(f.read_text(encoding="utf-8", errors="replace")))
        return pages

    def _read_annexes(self) -> dict:
        muni: dict = {}
        for f in self._annexes():
            m, p = parse_annex(f)
            check_provinces(m, p)
            m = {ALIASES.get(c, c): v for c, v in m.items()}
            if set(m) & set(muni):
                raise ValueError(f"{f.name}: municipalities already read from another annex")
            muni.update(m)
        return muni

    def fetch(self, force: bool = False):
        for name in ANNEXES:
            self.download(ANNEX_URL.format(name=name), f"irpf_municipios_ccaa-2024_{name}.xlsx", force=force, expect_binary=True)
        self.download(PAGE_URL.format(page=TOTAL_PAGE), "total.html", force=force)
        self.download(PAGE_URL.format(page=LETTER_PAGE), "letra_J.html", force=force)
        first = (self.raw_dir / "letra_J.html").read_text(encoding="utf-8", errors="replace")
        for page, letter in letters(first):
            if letter != "J":
                self.download(PAGE_URL.format(page=page), f"letra_{letter}.html", force=force)
        # a municipality with rows under secrecy cannot be rebuilt from the annexes: its own page of the AEAT has the figures
        if not self.offline:
            muni, pages = self._read_annexes(), self._published()
            for c in sorted(self.needs_page(muni, pages)):
                self.download(PAGE_URL.format(page=pages[c]), f"municipio_{c}.html", force=force)

    @staticmethod
    def needs_page(muni: dict, pages: dict) -> set[str]:
        return {c for c in pages if c in muni and (muni[c]["hidden"] or muni[c]["declarations"] is None)}

    def process(self) -> dict:
        files = self._annexes()
        missing = [f.name for f in files if not f.exists()]
        if missing or not (self.raw_dir / "total.html").exists() or not self._letter_files():
            raise FileNotFoundError(f"IRPF files missing in {self.raw_dir} ({missing}) - run: uv run python -m pipeline fetch aeat_irpf")
        muni = self._read_annexes()
        if len(muni) < MIN_MUNICIPALITIES:
            raise ValueError(f"only {len(muni)} municipalities in the IRPF annexes (expected about 7,604)")
        bad = [c for c, m in muni.items() if m["parts_gap"] is not None and m["parts_gap"] > PARTS_GAP]
        if bad:
            raise ValueError(f"the seven components do not add up to the gross income in {len(bad)} municipalities, e.g. {bad[:5]}")
        text = (self.raw_dir / "total.html").read_text(encoding="utf-8", errors="replace")
        nat = national_page(text)
        hidden = sum(m["hidden"] for m in muni.values())
        decl = sum(m["decl_known"] for m in muni.values())
        gross = sum(m["gross_known"] for m in muni.values())
        net = sum(m["net_known"] for m in muni.values())
        if abs(len(muni) - nat["municipalities"]) > MUNI_GAP or not 0 <= nat["declarations"] - decl <= 50 * hidden or not -NATION_GAP <= nat["gross"] - gross <= 1e6 * hidden + NATION_GAP:
            raise ValueError(f"the annexes add up to {decl} declarations, {gross:.0f} euros and {len(muni)} municipalities with {hidden} rows hidden; the AEAT total page says {nat}")
        if abs(mean(gross, decl) - nat["gross_mean"]) > 1 or abs(mean(net, decl) - nat["net_mean"]) > 1:
            raise ValueError(f"national means {mean(gross, decl)} / {mean(net, decl)} against the AEAT's {nat['gross_mean']} / {nat['net_mean']}")
        pages = self._published()
        if len(pages) < MIN_PUBLISHED:
            raise ValueError(f"only {len(pages)} municipalities of more than 1,000 inhabitants in the AEAT list (expected about 2,900)")
        unknown = sorted(set(pages) - set(muni))
        if unknown:
            raise ValueError(f"{len(unknown)} municipalities of the AEAT list are not in the annexes, e.g. {unknown[:5]}")
        out, from_page = {}, []
        for c in sorted(pages):
            m = muni[c]
            if c in self.needs_page(muni, pages):
                own = self.raw_dir / f"municipio_{c}.html"
                if not own.exists():
                    raise FileNotFoundError(f"{own} missing (rows under secrecy) - run: uv run python -m pipeline fetch aeat_irpf")
                p = municipal_page(own.read_text(encoding="utf-8", errors="replace"))
                if not 0 <= p["declarations"] - m["decl_known"] <= 50 * m["hidden"]:
                    raise ValueError(f"{c}: the page says {p['declarations']} declarations, the annex rows with a figure add up to {m['decl_known']}")
                out[c] = {"name": m["name"], **p}
                from_page.append(c)
            else:
                out[c] = {"name": m["name"], "declarations": int(m["declarations"]), "gross": mean(m["gross"], m["declarations"]),
                          "net": mean(m["net"], m["declarations"])}
        dates = [d for d in (created(f) for f in files) if d]
        print(f"    {len(muni)} municipalities in the annexes, {len(out)} of more than 1,000 inhabitants ({len(from_page)} read from the AEAT page), national mean {nat['gross_mean']} / {nat['net_mean']} euros per declaration")
        return {
            "vintage": f"AEAT: estadística de los declarantes del IRPF por municipios, ejercicio {YEAR}",
            "_files": [f.name for f in files] + ["total.html"],
            "year": YEAR, "file_date": max(dates) if dates else None, "page_date": page_date(text),
            "municipalities": out,
            "nation": {"declarations": nat["declarations"], "gross": nat["gross_mean"], "net": nat["net_mean"], "municipalities": nat["municipalities"]},
            "coverage": {"annex_municipalities": len(muni), "published": len(out), "from_page": sorted(from_page)},
        }

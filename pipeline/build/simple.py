"""simple.json: the data of the simple interface (web/simple/): a map of municipal boundaries, one card per municipality.

Everything comes from files that already exist: counties.json (the municipal rows of the explorer), the interims
ine_series (income by year), gisco_lau (boundaries), ispa (what the mayors were paid) and interior_municipales (turnout of the
2023 municipal elections), states.json and projection.json.
Nothing is downloaded.

Format: see docs/DATA_CONTRACTS.md "simple.json". Percentages are 0-100, income is an integer in euros, a missing
value is null (never 0; mayor_pay 0 is a real zero: a mayor who is paid nothing). Province and national values are population-weighted
means (density = people / km2; growth = sum of 2026 population over sum of 2021 population; crime_rate and tourist are
population-weighted means of municipal rates), except mayor_pay: the MEDIAN of the municipalities with a value (an average
weighted by population would only show the big cities), single_households: weighted by households (people over the mean
household size, not by people), rent_change: INE's own provincial and national rent indices
(IPVA, tables 59058 and 59060), not a mean of the municipal values, and interior_balance: sum of the 2022-2024 balances over sum of
the 2022-2024 populations (per 1,000, never a mean of rates; 0 for Spain by definition), and census_unemployment: sum of the
unemployed over sum of the active (employed + unemployed) of the municipalities with a value (never a mean of rates);
gini: the MEDIAN of the municipalities with a value (no Gini of the pooled population exists here), and pensions_income:
weighted by the total income of the municipality (net income per person times population), not by people, and
companies: sum of the 2025 companies over sum of the 2025 population of the municipalities with a value, per 1,000
(never a mean of rates).
"""

from __future__ import annotations

import json
import math
import re
import statistics

from ..core.geo import MapProjection
from ..core.store import WEB_DATA, load_interim, load_interim_payload, write_web
from ..sources.ine_ipva import change_since_base
from ..sources.ispa import ALCALDES

REQUIRES = ["gisco_lau", "ine_series", "ispa", "sepe_paro", "interior_municipales", "ine_ipva", "ine", "ine_balance", "ine_migration", "ine_employment", "ine_dirce", "ine_gini", "ine_income_sources", "setelec_cobertura", "ss_afiliados", "aeat_irpf", "counties.json", "projection.json", "states.json", "infrastructure.json",
            "wonders.json"]
PRODUCES = ["simple.json", "simple_more.json"]

MAX_BYTES = 3_000_000
MORE_MAX_BYTES = 1_000_000  # simple_more.json: panel-only detail blocks, loaded the first time a panel needs them
MADRID = "28079"
YEARS = [str(y) for y in range(2015, 2025)]
MAP_W = 1000
SIMPLIFY_EPS = 0.6  # Douglas-Peucker tolerance in map units (the map is 1000 wide)
MIN_PART_AREA = 1.5  # secondary rings smaller than this (map units squared) are dropped
# Provinces of the south by definition, whatever their latitude (islands and the African cities).
SOUTH_PROVINCES = {"35", "38", "51", "52"}

SOURCES = ("INE (Atlas de distribución de renta de los hogares 2015-2024, Censo anual de población 2021 y 2026 y relación con la actividad 2024, "
           "Censo de Población y Viviendas 2021, estadística experimental de viviendas turísticas 2026, Estadística de "
           "Migraciones y Cambios de Residencia 2022-2024, Índice de Precios de Vivienda en Alquiler 2015-2024, Directorio Central de Empresas 2025); Ministerio del Interior (Balance de Criminalidad 2025). "
           "Paro registrado. Origen de los datos: Servicio Público de Empleo Estatal (SEPE). ")
LIMITS_CREDIT = "Límites municipales: Eurostat GISCO, © EuroGeographics (uso no comercial)."

PROVINCES = """01 Araba/Álava|02 Albacete|03 Alicante/Alacant|04 Almería|05 Ávila|06 Badajoz|07 Illes Balears|08 Barcelona|09 Burgos|10 Cáceres|11 Cádiz|12 Castellón/Castelló|13 Ciudad Real|14 Córdoba|15 A Coruña|16 Cuenca|17 Girona|18 Granada|19 Guadalajara|20 Gipuzkoa|21 Huelva|22 Huesca|23 Jaén|24 León|25 Lleida|26 La Rioja|27 Lugo|28 Madrid|29 Málaga|30 Murcia|31 Navarra|32 Ourense|33 Asturias|34 Palencia|35 Las Palmas|36 Pontevedra|37 Salamanca|38 Santa Cruz de Tenerife|39 Cantabria|40 Segovia|41 Sevilla|42 Soria|43 Tarragona|44 Teruel|45 Toledo|46 Valencia/València|47 Valladolid|48 Bizkaia|49 Zamora|50 Zaragoza|51 Ceuta|52 Melilla""".split("|")
PROVINCE_NAME = {p[:2]: p[3:] for p in PROVINCES}

SRC_ISPA = "ISPA (Ministerio para la Transformación Digital y de la Función Pública)"
SRC_INTERIOR_ELECTIONS = "Ministerio del Interior, Resultados Electorales, municipales de 2023 (voto CERA no incluido)"
SRC_IPVA = "INE, Índice de Precios de Vivienda en Alquiler (IPVA, base 2015 = 100), 2024"
SRC_ATLAS = "INE, Atlas de distribución de renta de los hogares, 2024"
SRC_ATLAS_HOUSEHOLDS = "INE, Atlas de distribución de renta de los hogares, tabla 30832, 2024"
SRC_CENSUS = "INE, Censo anual de población, 2026"
SRC_EMPLOYMENT = "INE, Censo anual de población, tablas 67078 y 67080 (población de 16 años o más, 2024)"
SRC_GINI = "INE, Atlas de distribución de renta de los hogares, tabla 37677, 2024"
SRC_INCOME_MIX = "INE, Atlas de distribución de renta de los hogares, tabla 30825, 2024"
SRC_DIRCE = "INE, Directorio Central de Empresas (DIRCE), tabla 4721, empresas a 1 de enero de 2025 (cuentan en el municipio de su sede)"
SRC_BALANCE = "INE, Estadística de Migraciones y Cambios de Residencia, tabla 69767 (media anual 2022-2024)"
# key, label, unit, format, year, source, higher_is, icon (the order is part of the contract)
INDICATORS = [
    ("income", "Renta neta media por persona", "€", "eur", 2024, SRC_ATLAS, "better", "💶"),
    ("age_mean", "Edad media", "años", "years", 2024, SRC_ATLAS, "neutral", "🎂"),
    ("growth", "Crecimiento de la población 2021-2026", "%", "pct", 2026, "INE, Censo anual de población, 2021 y 2026", "better", "📈"),
    ("density", "Densidad de población", "hab./km²", "int", 2026, "INE, Censo anual de población 2026, y Eurostat GISCO (superficie)", "neutral", "🏙️"),
    ("elderly", "Personas de 65 años o más", "% de la población", "pct", 2024, SRC_ATLAS, "neutral", "🧓"),
    ("foreign", "Población con nacionalidad extranjera", "% de la población", "pct", 2026, SRC_CENSUS, "neutral", "🌍"),
    ("household", "Tamaño medio del hogar", "personas", "dec1", 2024, SRC_ATLAS, "neutral", "🏠"),
    ("poverty", "Población bajo el umbral de pobreza", "% de la población", "pct", 2024, SRC_ATLAS, "neutral", "⚠️"),
    ("higher_education", "Con estudios superiores", "% de la población de 15 años o más", "pct", 2024, SRC_ATLAS, "better", "🎓"),
    ("non_primary", "Viviendas no principales", "% de las viviendas", "pct", 2021, "INE, Censo de Población y Viviendas 2021", "neutral", "🏚️"),
    ("tourist", "Viviendas turísticas", "% de las viviendas", "pct", 2026, "INE, estadística experimental de viviendas turísticas (mayo de 2026), y Censo de Población y Viviendas 2021", "neutral", "🧳"),
    ("born_abroad", "Nacidos en el extranjero", "% de la población", "pct", 2026, "INE, Censo anual de población 2026 (tabla 65031)", "neutral", "🌍"),
    ("immigration", "Llegadas desde el extranjero", "por 1.000 hab. al año", "dec1", 2024, "INE, Estadística de Migraciones y Cambios de Residencia (media anual 2022-2024)", "neutral", "✈️"),
    ("crime_rate", "Infracciones penales", "por 1.000 hab.", "dec1", 2025, "Ministerio del Interior, Balance de Criminalidad 2025", "neutral", "🚨"),
    # The year, the label and the source name the month of the SEPE file: build() rewrites them from the interim.
    ("unemployment", "Paro registrado", "% de la población de 15 a 64 años", "pct", 2026, "SEPE, paro registrado", "bad", "💼"),
    ("turnout_2023", "Participación en las municipales de 2023", "% de los electores", "pct", 2023, SRC_INTERIOR_ELECTIONS, "neutral", "🗳️"),
    ("rent_change", "Subida del alquiler desde 2015", "%", "pct", 2024, SRC_IPVA, "neutral", "🔑"),
    ("single_households", "Hogares de una sola persona", "% de los hogares", "pct", 2024, SRC_ATLAS_HOUSEHOLDS, "neutral", "🧍"),
    ("under18", "Menores de 18 años", "% de la población", "pct", 2024, SRC_ATLAS_HOUSEHOLDS, "neutral", "🧒"),
    ("interior_balance", "Saldo migratorio con el resto de España", "por 1.000 hab. al año", "dec1", 2024, SRC_BALANCE, "neutral", "🧳"),
    ("census_unemployment", "Tasa de paro del Censo (no es el paro registrado)", "% de la población activa", "pct", 2024, SRC_EMPLOYMENT, "bad", "👷"),
    ("gini", "Desigualdad de la renta (índice de Gini)", "índice de 0 a 100", "dec1", 2024, SRC_GINI, "bad", "⚖️"),
    ("pensions_income", "Ingresos que vienen de pensiones", "% de la renta", "pct", 2024, SRC_INCOME_MIX, "neutral", "👵"),
    ("companies", "Empresas por cada 1.000 habitantes", "por 1.000 hab.", "dec1", 2025, SRC_DIRCE, "neutral", "🏢"),
    ("mayor_pay", "Sueldo del alcalde", "€", "eur", 2024, SRC_ISPA, "neutral", "🏛️"),
]
EXTERNAL = {"mayor_pay", "turnout_2023", "rent_change", "single_households", "under18", "interior_balance", "census_unemployment", "gini", "pensions_income", "companies"}  # not in counties.json: read from the ispa / interior_municipales interims, by INE code
HOUSEHOLD_WEIGHTED = {"single_households"}  # province and national values weighted by households
ELECTORES_WEIGHTED = {"turnout_2023"}  # province and national values weighted by electores (= votantes over electores)
INCOME_WEIGHTED = {"pensions_income"}  # province and national values weighted by total income (income per person times population)
MEDIAN_KEYS = {"mayor_pay", "gini"}  # province and national values are medians, not population-weighted means
DED_CODE = {"exclusiva": "e", "parcial": "p", "sin dedicación": "s"}  # munis.mayor_ded: one character per municipal row
KEYS = [i[0] for i in INDICATORS]
FRACTIONS = {"growth", "elderly", "foreign", "poverty", "higher_education", "non_primary", "tourist", "born_abroad",
             "unemployment"}  # 0..1 in counties.json, 0-100 here
ONE_DECIMAL = {"unemployment", "turnout_2023", "rent_change", "single_households", "under18", "interior_balance", "census_unemployment", "gini", "pensions_income", "companies"}  # 1 decimal everywhere (municipal values, provinces, nation)
COLS = ["code", "name", "province", "ccaa", "population"] + KEYS
K = {k: 5 + i for i, k in enumerate(KEYS)}
POP = 4

_ARTICLE = re.compile(r"^(.*), (El|La|Los|Las|L'|Els|Les|O|A|Os|As|el|la|los|las|l'|els|les)$")


def fix_name(name: str) -> str:
    """INE puts the article last: "Palmas de Gran Canaria, Las" -> "Las Palmas de Gran Canaria", "Hospitalet de
    Llobregat, L'" -> "L'Hospitalet de Llobregat". Each side of a bilingual "A/B" or "A / B" name is fixed alone."""
    def one(part: str) -> str:
        part = part.strip()
        m = _ARTICLE.match(part)
        if not m:
            return part
        art = m.group(2)
        art = art[0].upper() + art[1:]
        return f"{art}{m.group(1)}" if art.endswith("'") else f"{art} {m.group(1)}"
    sides = re.split(r"(\s*/\s*)", name.strip())
    return "".join(one(s) if i % 2 == 0 else s for i, s in enumerate(sides))


def weighted_mean(rows: list[list], key: str) -> float | None:
    """Population-weighted mean of `key` over the rows that have a value and a population; None if none."""
    num = den = 0.0
    for r in rows:
        x = r[K[key]]
        if x is not None and r[POP]:
            num += x * r[POP]
            den += r[POP]
    return num / den if den else None


def growth_pct(pairs: list[tuple]) -> float | None:
    """Growth 2021-2026 in %: sum of 2026 population over sum of 2021 population, minus 1, over the (pop2026, pop2021)
    pairs that have both (a missing or zero value on either side leaves the municipality out)."""
    a = b = 0.0
    for p26, p21 in pairs:
        if p26 and p21:
            a += p26
            b += p21
    return (a / b - 1) * 100 if b else None


def aggregate(rows: list[list], key: str, area: dict[str, float], electores: dict[str, int] | None = None,
              households: dict[str, float] | None = None) -> float | None:
    if key == "density":
        a = sum(area[r[0]] for r in rows)
        return sum(r[POP] or 0 for r in rows) / a if a else None
    if key in MEDIAN_KEYS:
        xs = [r[K[key]] for r in rows if r[K[key]] is not None]
        return statistics.median(xs) if xs else None
    if key in INCOME_WEIGHTED:  # share of the income from a source: weight = total income of the municipality
        num = den = 0.0
        for r in rows:
            w = (r[K["income"]] or 0) * (r[POP] or 0)
            if r[K[key]] is not None and w:
                num += r[K[key]] * w
                den += w
        return num / den if den else None
    if key in ELECTORES_WEIGHTED or key in HOUSEHOLD_WEIGHTED:  # turnout = votantes over electores; single households = over households
        weights = (electores if key in ELECTORES_WEIGHTED else households) or {}
        num = den = 0.0
        for r in rows:
            w = weights.get(r[0])
            if r[K[key]] is not None and w:
                num += r[K[key]] * w
                den += w
        return num / den if den else None
    return weighted_mean(rows, key)


def round_value(key: str, x: float | None):
    if x is None:
        return None
    if key in ONE_DECIMAL:
        return round(x, 1)
    return round(x) if key in ("income", "density", "mayor_pay") else round(x, 2)


def quantile(values: list[float], q: float) -> float:
    """Linear-interpolated quantile (q in 0..1) of a non-empty list."""
    a = sorted(values)
    i = (len(a) - 1) * q
    lo = int(i)
    hi = min(lo + 1, len(a) - 1)
    return a[lo] + (a[hi] - a[lo]) * (i - lo)


def to_value(key: str, x):
    """Counties.json value -> display value: fractions become 0-100, income an integer, null stays null."""
    if x is None:
        return None
    if key == "income":
        return int(x)
    if key in ONE_DECIMAL:
        return round(x * 100, 1)
    return round(x * 100, 2) if key in FRACTIONS else x


def simplify(pts: list[tuple], eps: float) -> list[tuple]:
    """Douglas-Peucker on an open polyline (iterative). Fewer than 4 points come back unchanged."""
    if len(pts) < 4:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    todo = [(0, len(pts) - 1)]
    while todo:
        a, b = todo.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        far, far_i = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / length if length else math.hypot(px - ax, py - ay)
            if d > far:
                far, far_i = d, i
        if far > eps:
            keep[far_i] = True
            todo += [(a, far_i), (far_i, b)]
    return [p for p, k in zip(pts, keep) if k]


def ring_area(pts: list[tuple]) -> float:
    n = len(pts)
    return abs(sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))) / 2


def ring_centroid(pts: list[tuple]) -> tuple[float, float]:
    """Area-weighted centroid of a ring; the first point when the ring has no area."""
    a = cx = cy = 0.0
    n = len(pts)
    for i in range(n):
        xa, ya = pts[i]
        xb, yb = pts[(i + 1) % n]
        cr = xa * yb - xb * ya
        a += cr
        cx += (xa + xb) * cr
        cy += (ya + yb) * cr
    if abs(a) < 1e-9:
        return pts[0]
    return cx / (3 * a), cy / (3 * a)


def path_data(rings: list[list[tuple]]) -> str:
    """SVG path of a municipality from rings already in map units: biggest ring first, small extra parts dropped,
    integer coordinates, repeated points removed. A ring that collapses to under 3 points is dropped (the main ring
    becomes a 1-unit triangle so the municipality stays visible)."""
    cand = []
    for pts in rings:
        pts = list(pts)
        if pts and pts[0] == pts[-1]:
            pts = pts[:-1]
        cand.append((ring_area(pts) if len(pts) > 2 else 0.0, pts))
    cand.sort(key=lambda t: -t[0])
    paths = []
    for i, (area, pts) in enumerate(cand):
        if not pts or (i > 0 and area < MIN_PART_AREA):
            continue
        s = simplify(pts + [pts[0]], SIMPLIFY_EPS)[:-1]
        s = [(round(x), round(y)) for x, y in s]
        d = [s[0]]
        for q in s[1:]:
            if q != d[-1]:
                d.append(q)
        if len(d) < 3:
            if i > 0:
                continue
            x, y = d[0]
            d = [(x, y), (x + 1, y), (x + 1, y + 1)]
        paths.append("M" + " L".join(f"{x} {y}" for x, y in d) + " Z")
    return "".join(paths)


def month_label(paro: dict) -> str:
    """"octubre de 2026" from the SEPE interim."""
    return paro["latest_label"].lower()


def paro_indicator(ind: tuple, paro: dict) -> tuple:
    """The unemployment indicator with the month of the SEPE file in its year, label and source."""
    key, _, unit, fmt, _, _, higher, icon = ind
    month = month_label(paro)
    return (key, f"Paro registrado ({month})", unit, fmt, int(paro["latest"][:4]),
            f"SEPE, paro registrado de {month} (Origen de los datos: Servicio Público de Empleo Estatal), y población de 15 a 64 años del Censo anual de población, INE",
            higher, icon)


def spanish_int(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


def spanish_dec1(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def income_findings(provinces: list[dict], nation_income: float, munis: list[tuple], madrid_lat: float) -> list[str]:
    """Three true sentences about income. `munis` = (province code, latitude, income) per municipality with income;
    `madrid_lat` (the latitude of Madrid city) splits north from south; the islands and the African cities are south."""
    north = [v > nation_income for p, lat, v in munis if lat > madrid_lat and p not in SOUTH_PROVINCES]
    south = [v > nation_income for p, lat, v in munis if lat <= madrid_lat or p in SOUTH_PROVINCES]
    n = spanish_dec1(100 * sum(north) / len(north))
    m = spanish_dec1(100 * sum(south) / len(south))
    ranked = sorted((p for p in provinces if p["values"]["income"] is not None), key=lambda p: -p["values"]["income"])
    hi, lo = ranked[0], ranked[-1]
    ratio = spanish_dec1(hi["values"]["income"] / lo["values"]["income"])
    return [
        f"Al norte de la latitud de Madrid, el {n} % de los municipios tiene una renta por persona mayor que la media "
        f"de España ({spanish_int(nation_income)} €). Al sur, el {m} %.",
        f"{hi['name']} tiene la renta más alta: {spanish_int(hi['values']['income'])} €.",
        f"{lo['name']}, la más baja: {spanish_int(lo['values']['income'])} €. {hi['name']} la multiplica por {ratio}.",
    ]


def world_to_box(x: float, y: float, tf: dict) -> tuple[float, float]:
    """Map world coordinates (the x, y used across web/data) into the municipal box: X = s*x + dx, Y = s*y + dy."""
    return tf["s"] * x + tf["dx"], tf["s"] * y + tf["dy"]


def short_airport_name(name: str) -> str:
    """Airport name without the leading "Aeropuerto de/del/de la" (or plain "Aeropuerto")."""
    return re.sub(r"^Aeropuerto\s+(?:del\s+|de\s+)?", "", name.strip(), flags=re.I).strip() or name.strip()


def build_points(tf: dict) -> dict:
    """Airports, ports and World Heritage items as {name, x, y} in box coordinates (one decimal)."""
    infra = json.loads((WEB_DATA / "infrastructure.json").read_text(encoding="utf-8"))
    wonders = json.loads((WEB_DATA / "wonders.json").read_text(encoding="utf-8"))

    def at(o: dict) -> dict:
        x, y = world_to_box(o["x"], o["y"], tf)
        return {"x": round(x, 1), "y": round(y, 1)}

    airports = [{"name": short_airport_name(a["name"]), "city": a.get("city")} | at(a) for a in infra["airports"]]
    ports = [{"name": q["name"]} | at(q) for q in infra["ports"]]
    heritage = [{"name": w["name"]} | at(w) for w in wonders["wonders"] if w.get("rule") == "patrimonio_mundial"]
    return {"airports": airports, "ports": ports, "heritage": heritage}


def rent_change_values(ipva: dict) -> tuple[dict[str, float], dict[str, float], float | None]:
    """(municipal, province, national) rent increase since the base year (2015) to the latest year, in %, 1 decimal:
    (index of the latest year / index of 2015 - 1) x 100. Municipal = municipalities over 10,000 inhabitants (INE table
    59060); province and national = INE's own indices (tables 59058 and 59060), NOT a mean of the municipal values. A
    missing index leaves the entry out (null, never 0)."""
    year = ipva["latest"]

    def one(series) -> float | None:
        x = change_since_base((series or {}).get("index"), year, ipva["base_year"])
        return None if x is None else round(x, 1)

    muni = {c: v for c, m in ipva["municipalities"].items() if (v := one(m)) is not None}
    prov = {c: v for c, m in ipva["provinces"].items() if (v := one(m)) is not None}
    return muni, prov, one(ipva["national"])


def atlas_extras(ine: dict) -> tuple[dict[str, float], dict[str, float], dict[str, float], dict[str, float]]:
    """(single-person households %, under-18 %, high-income %, severe-poverty %) by INE code, from the `ine` interim (Atlas de
    renta, tables 30832 and 30829; fractions there, 0-100 here, 1 decimal). A missing value leaves the entry out (null)."""
    out: tuple[dict, dict, dict, dict] = ({}, {}, {}, {})
    for c, m in ine["municipalities"].items():
        for d, f in zip(out, ("single_hh", "pct18", "above200", "below40")):
            if m.get(f) is not None:
                d[c] = round(m[f] * 100, 1)
    return out


def poverty_more(rows: list[list], rich: dict[str, float], severe: dict[str, float]) -> dict:
    """Two panel lines next to `poverty` (Atlas de renta, table 30829, sex Total, 2024): the share of people with income per
    consumption unit above 200 % of the median (`rich`) and below 40 % (`severe`). Per municipal row, in row order (null =
    sin dato, never 0); province and Spain = population-weighted mean over the municipalities that have a value."""
    def wmean(rs, vals):
        num = den = 0.0
        for r in rs:
            v = vals.get(r[0])
            if v is not None and r[POP]:
                num += v * r[POP]
                den += r[POP]
        return round(num / den, 1) if den else None

    by_prov: dict[str, list] = {}
    for r in rows:
        by_prov.setdefault(r[2], []).append(r)
    return {"year": 2024, "rich": [rich.get(r[0]) for r in rows], "severe": [severe.get(r[0]) for r in rows],
            "nation": [wmean(rows, rich), wmean(rows, severe)],
            "provinces": {p: [wmean(rs, rich), wmean(rs, severe)] for p, rs in sorted(by_prov.items())}}


def households_by_code(ine: dict, pop: dict[str, int | None]) -> dict[str, float]:
    """Households per municipality = people over the mean household size (Atlas, table 30832); the weight of the
    single-person share for provinces and Spain. Needs both a population and a size."""
    out = {}
    for c, m in ine["municipalities"].items():
        size = m.get("hh_size")
        if size and pop.get(c):
            out[c] = pop[c] / size
    return out


def employment_terms(emp: dict) -> dict[str, tuple[int, int, int]]:
    """{code: (unemployed, active, population 16+)} from the `ine_employment` interim (census 2024, tables 67078 and 67080), for
    the municipalities with employed, unemployed and total all present. Active = employed + unemployed. A secret leaves the
    municipality out (null, never 0); a municipality without active people has no rate."""
    out = {}
    for code, m in emp["municipalities"].items():
        e, u, t = m.get("employed"), m.get("unemployed"), m.get("total")
        if e is not None and u is not None and t is not None:
            out[code] = (u, e + u, t)
    return out


def unemployment_rate(codes, terms: dict) -> float | None:
    """Unemployed over active (employed + unemployed) in %, summed over the codes that have a value (never a mean of rates)."""
    num = den = 0
    for c in codes:
        t = terms.get(c)
        if t and t[1] > 0:
            num += t[0]
            den += t[1]
    return round(num / den * 100, 1) if den else None


def employment_rate(codes, terms: dict, employed: dict) -> float | None:
    """Employed over the population aged 16 or more in %, summed over the codes that have a value (never a mean of rates)."""
    num = den = 0
    for c in codes:
        t = terms.get(c)
        if t and t[2] > 0 and c in employed:
            num += employed[c]
            den += t[2]
    return round(num / den * 100, 1) if den else None


def employment_more(rows: list[list], emp: dict, terms: dict) -> dict:
    """Panel line next to `census_unemployment`, not an indicator: the employment rate (employed over the population aged 16 or
    more, census 2024) per municipal row in row order (null = sin dato, never 0), and the national value (sum over sum)."""
    employed = {c: emp["municipalities"][c]["employed"] for c in terms}
    return {"year": int(emp["year"]), "rate": [employment_rate([r[0]], terms, employed) for r in rows],
            "nation": employment_rate([r[0] for r in rows], terms, employed)}


DIRCE_GROUPS = ("commerce", "industry", "construction")  # panel shares: comercio, transporte y hostelería, industria, construcción
DIRCE_YEAR = "2025"


def dirce_terms(dirce: dict, series: dict, codes) -> tuple[dict[str, tuple[int, int]], list[str]]:
    """({code: (companies, population)}, codes outside the map) from the `ine_dirce` interim (table 4721, 2025) and the 2025 census
    population of `ine_series`. A municipality is left out (sin dato, never 0) when INE hides its total or it has no population.
    The DIRCE codes that are not one of the map's municipalities (old codes of merged ones) are dropped and returned."""
    codes = set(codes)
    ms = dirce["municipalities"]
    outside = sorted(c for c in ms if c not in codes)
    out = {}
    for c in codes:
        n = (ms.get(c) or {}).get("total")
        pop = (((series["municipalities"].get(c) or {}).get("pop")) or {}).get(DIRCE_YEAR)
        if n is not None and pop:
            out[c] = (n, pop)
    return out, outside


def companies_rate(codes, terms: dict) -> float | None:
    """Companies per 1,000 inhabitants: sum of companies over sum of population of the codes with a value (never a mean of rates)."""
    num = den = 0
    for c in codes:
        t = terms.get(c)
        if t:
            num += t[0]
            den += t[1]
    return round(num / den * 1000, 1) if den else None


def companies_more(rows: list[list], dirce: dict, terms: dict, outside: list[str]) -> dict:
    """Panel lines next to `companies`, not an indicator: the number of companies and the share of each group (commerce and
    hospitality, industry, construction) in the total, per municipal row in row order (null = sin dato, never 0: INE gives no
    breakdown below about 1,000 inhabitants and hides some cells). Spain: sum of the group over sum of the total of the municipalities that have both."""
    ms = dirce["municipalities"]
    count = [ms[r[0]]["total"] if r[0] in terms else None for r in rows]
    rate, nation = {}, {}
    for k in DIRCE_GROUPS:
        vals, num, den = [], 0, 0
        for r in rows:
            m = ms.get(r[0]) or {}
            g, t = m.get(k), m.get("total")
            if r[0] in terms and g is not None and t:
                vals.append(round(g / t * 100, 1))
                num += g
                den += t
            else:
                vals.append(None)
        rate[k] = vals
        nation[k] = round(num / den * 100, 1) if den else None
    return {"year": int(dirce["year"]), "keys": list(DIRCE_GROUPS), "count": count, "rate": rate, "nation": nation,
            "outside_map": len(outside)}


BROADBAND_KEYS = ("fiber", "mbps100", "g5")  # panel lines: fibre to the home, 100 Mbps or more, 5G (% of households with coverage)


def broadband_more(rows: list[list], cov: dict) -> dict:
    """Panel lines under `density`, not an indicator: the share of the households of each municipality that have coverage of
    fibre to the home and of a fixed network of 100 Mbps or more, and the share of the population that has 5G coverage
    (SETELECO, June 2025; households of the INE 2021 census layer, population of INE 2024: the ministry measures mobile
    coverage on people, and `denominator` says which is which). Per municipal row in row order, % with 1 decimal, null = sin dato, never 0. Spain: the ministry's
    own national figure (household-weighted, checked against the municipalities by the source)."""
    ms = cov["municipalities"]
    rate = {k: [(ms.get(r[0]) or {}).get(k) for r in rows] for k in BROADBAND_KEYS}
    return {"year": int(cov["year"]), "month": cov["month"], "keys": list(BROADBAND_KEYS), "denominator": dict(cov["denominator"]), "rate": rate,
            "nation": {k: round(cov["nation"][k], 1) for k in BROADBAND_KEYS}}


AFFILIATES_KEYS = ("total", "general", "self")  # panel lines under `unemployment`: all affiliates, Régimen General, autónomos


def affiliates_more(rows: list[list], aff: dict) -> dict:
    """Panel lines under `unemployment`, not an indicator: workers affiliated to the Seguridad Social ("en alta") on the last day of
    the latest month published, by municipality. It counts affiliations; the file does not say whether a municipality is the
    workplace or the residence, so there is NO rate per inhabitant and `nation` is a count. Per municipal row in row order:
    `count[key]` = number (null = sin dato: the municipality is not in the file, or the figure is hidden by secrecy, 1 to 4 workers;
    never 0). `exact[i]` = 1 when the total is exact, 0 when it is a lower bound (the hidden cells count 1 each), null without total.
    `self_share` = autónomos as a % of the total with 1 decimal, only where the total is exact. `general` is the Régimen General
    without the Agrario and Hogar special systems. `undistributed` = affiliates the file does not place in any municipality (it
    includes non-professional carers): in `nation`, in no municipality. `outside_map` = codes of the file the map does not have."""
    ms = aff["municipalities"]
    count = {k: [(ms.get(r[0]) or {}).get(k) for r in rows] for k in AFFILIATES_KEYS}
    exact = [None if (ms.get(r[0]) or {}).get("total") is None else int(bool(ms[r[0]]["exact"])) for r in rows]
    share = []
    for i, r in enumerate(rows):
        tot, own = count["total"][i], count["self"][i]
        share.append(round(own / tot * 100, 1) if exact[i] == 1 and tot and own is not None else None)
    nat = aff["nation"]
    codes = {r[0] for r in rows}
    return {"year": int(aff["year"]), "month": aff["month"], "keys": list(AFFILIATES_KEYS), "count": count, "exact": exact, "self_share": share,
            "nation": {"total": nat["total"], "general": nat["general"], "self": nat["self"], "self_share": round(nat["self"] / nat["total"] * 100, 1)},
            "undistributed": sum(r["total"] for r in aff["undistributed"].values()),
            "outside_map": sum(1 for c in ms if c not in codes)}


IRPF_KEYS = ("declarations", "gross", "net")  # panel lines under `income`: returns, gross income and disposable income per return


def irpf_more(rows: list[list], irpf: dict) -> dict:
    """Panel lines under `income`, not an indicator: the AEAT's IRPF statistics by municipality (fiscal year 2024), only for the
    municipalities of more than 1,000 inhabitants of the common tax territory (no País Vasco, no Navarra): the others have no entry
    and say "sin dato en esta estadística". `by_code[code]` = [declarations, gross, net]: the number of returns and the mean gross
    and disposable income PER RETURN in euros (a joint return counts once and covers two taxpayers: not per person, not per household).
    Keyed by INE code and not one value per row: only 2,900 municipalities have it and `simple_more.json` is capped at 1 MB.
    `nation` = the AEAT's own total. `outside_map` = codes of the AEAT list the map does not have."""
    ms = irpf["municipalities"]
    codes = {r[0] for r in rows}
    by_code = {c: [m[k] for k in IRPF_KEYS] for c, m in sorted(ms.items()) if c in codes}
    nat = irpf["nation"]
    return {"year": int(irpf["year"]), "keys": list(IRPF_KEYS), "by_code": by_code,
            "nation": {k: nat[k] for k in IRPF_KEYS}, "outside_map": sum(1 for c in ms if c not in codes)}


MIX_KEYS = ("salary", "pensions", "unemployment", "benefits", "other")  # the five sources of income, ine_income_sources


def atlas_gini(gini: dict) -> tuple[dict, dict]:
    """({code: Gini index 0-100}, {code: P80/P20}) from the `ine_gini` interim (table 37677, 2024); a blank is left out (never 0)."""
    ms = gini["municipalities"]
    return ({c: m["gini"] for c, m in ms.items() if m.get("gini") is not None},
            {c: m["p80p20"] for c, m in ms.items() if m.get("p80p20") is not None})


def gini_more(rows: list[list], p80p20: dict, year: int) -> dict:
    """Panel line next to `gini`, not an indicator: P80/P20 (how many times the richest 20 % earn what the poorest 20 % earn) per
    municipal row in row order (null = sin dato, never 0), and the median of the municipalities with a value for Spain."""
    vals = [p80p20.get(r[0]) for r in rows]
    xs = [v for v in vals if v is not None]
    return {"year": year, "p80p20": [None if v is None else round(v, 2) for v in vals],
            "nation": round(statistics.median(xs), 2) if xs else None}


def income_mix_more(rows: list[list], mix: dict, year: int) -> dict:
    """Panel lines next to `pensions_income`: the share of the income from each of the five sources per municipal row (row order,
    null = sin dato, never 0). Spain: weighted by total income (income per person times population) of the municipalities
    that have the source."""
    ms = mix["municipalities"]
    rate = {k: [(ms.get(r[0]) or {}).get(k) for r in rows] for k in MIX_KEYS}
    nation = {}
    for k in MIX_KEYS:
        num = den = 0.0
        for r, x in zip(rows, rate[k]):
            w = (r[K["income"]] or 0) * (r[POP] or 0)
            if x is not None and w:
                num += x * w
                den += w
        nation[k] = round(num / den, 1) if den else None
    return {"year": year, "keys": list(MIX_KEYS), "rate": rate, "nation": nation}


BALANCE_YEARS = ("2022", "2023", "2024")
BALANCE_KINDS = ("total", "foreign", "interior")


def balance_terms(balance: dict, migration: dict) -> dict[str, dict[str, tuple[int, int]]]:
    """{code: {kind: (balance 2022-2024 summed, population 2022-2024 summed)}} for the municipalities that have the three yearly
    balances of that kind and the three yearly populations (INE table 69767 and the census population of ine_migration).
    A secret or missing year leaves the kind out (null, never 0)."""
    out: dict[str, dict] = {}
    for code, m in balance["municipalities"].items():
        pop = (migration["municipalities"].get(code) or {}).get("total") or {}
        if any(pop.get(y) is None for y in BALANCE_YEARS):
            continue
        den = sum(pop[y] for y in BALANCE_YEARS)
        for kind in BALANCE_KINDS:
            per = m.get(kind) or {}
            if den > 0 and all(per.get(y) is not None for y in BALANCE_YEARS):
                out.setdefault(code, {})[kind] = (sum(per[y] for y in BALANCE_YEARS), den)
    return out


def balance_rate(codes, terms: dict, kind: str) -> float | None:
    """Per 1,000 inhabitants a year: sum of balances over sum of populations of the codes that have a value (never a mean of
    rates), 1 decimal; None when none has. `+ 0.0` turns a rounded -0.0 into 0.0."""
    num = den = 0
    for c in codes:
        t = (terms.get(c) or {}).get(kind)
        if t:
            num += t[0]
            den += t[1]
    return round(num / den * 1000, 1) + 0.0 if den else None


def balance_more(rows: list[list], terms: dict, balance: dict, migration: dict) -> dict:
    """Panel line of `interior_balance`, not an indicator: the total balance and its two parts (with abroad and with the rest
    of Spain) per 1,000 inhabitants a year, mean 2022-2024, one value per `munis.rows` row in row order (null = sin dato, never 0).
    `nation` is the total balance of the national table over the national population (the interior part is 0 by definition,
    so only the total is shown for Spain)."""
    pop = migration["national"]["total"]
    nat = balance["national"]["total"]
    nation_total = round(sum(nat[y] for y in BALANCE_YEARS) / sum(pop[y] for y in BALANCE_YEARS) * 1000, 1)
    out = {"years": [int(BALANCE_YEARS[0]), int(BALANCE_YEARS[-1])], "nation": nation_total}
    for kind in BALANCE_KINDS:
        out[kind] = [balance_rate([r[0]], terms, kind) for r in rows]
    return out


def mayor_pay_by_code(ispa: dict) -> tuple[dict[str, int], dict[str, str]]:
    """({INE code: total paid to the mayor in 2024, whole euros}, {INE code: dedication character}) of the ISPA rows that
    were joined to an INE code. A town hall that sent no data has no entry (null on the map, never 0)."""
    pay, ded = {}, {}
    for a in ispa["alcaldes"]:
        if a["code"]:
            pay[a["code"]] = int(round(a["total"]))
            ded[a["code"]] = DED_CODE.get(a["dedicacion"], "-")
    return pay, ded


def turnout_by_code(interior: dict) -> tuple[dict[str, float], dict[str, int]]:
    """({INE code: turnout of the 2023 municipal elections, % of electores, 1 decimal}, {INE code: electores}). A municipality
    with no electores or no votantes in the file (no election held), or with more votantes than electores (a census quirk of
    a few tiny towns), has no entry: null on the map, never 0 and never above 100."""
    turnout, electores = {}, {}
    for code, e in interior["munis"]["2023"].items():
        if e.get("electores") and e.get("votantes") is not None and e["votantes"] <= e["electores"]:
            turnout[code] = round(100 * e["votantes"] / e["electores"], 1)
            electores[code] = e["electores"]
    return turnout, electores


def interior_credit(interior: dict) -> str:
    """The attribution the Ministry asks for: the origin and the date of the file."""
    lms = interior.get("files_last_modified") or {}
    when = max(lms.values()) if lms else None
    when = f"{when[8:10]}-{when[5:7]}-{when[:4]}" if when else "fecha desconocida"
    return (f"Participación: municipales de 2023, Resultados Electorales. Origen de los datos: Ministerio del Interior. "
            f"Fichero de {when}.")


def ispa_credit(ispa: dict) -> str:
    """The attribution the Ministry asks for: the origin and the date of the last update of the file."""
    lm = (ispa.get("files_last_modified") or {}).get(ALCALDES) or ispa.get("last_modified")  # the mayors file only
    when = f"{lm[8:10]}-{lm[5:7]}-{lm[:4]}" if lm else "fecha desconocida"
    return (f"Sueldo del alcalde: ISPA 2025, retribuciones de {ispa['ano']}. Origen de los datos: Ministerio para la "
            f"Transformación Digital y de la Función Pública. Última actualización del fichero: {when}.")


def broadband_credit(cov: dict) -> str:
    """Origin of the coverage file (the Ministry asks for the origin); the data are those of the month named."""
    return (f"Cobertura de banda ancha y 5G: {cov['month']} de {cov['year']}. Origen de los datos: Ministerio para la "
            f"Transformación Digital y de la Función Pública.")


def affiliates_credit(aff: dict) -> str:
    """Origin of the affiliates file (the Seguridad Social asks to cite the source and the date of the last update)."""
    when = aff.get("file_date")
    tail = f" Última actualización del fichero: {when[8:10]}-{when[5:7]}-{when[:4]}." if when else ""
    return (f"Afiliados a la Seguridad Social: último día de {aff['month']} de {aff['year']}. Origen de los datos: Seguridad Social.{tail}")


def irpf_credit(irpf: dict) -> str:
    """Origin of the IRPF files (the AEAT asks to cite the source and the date of the last update, and not to distort the content)."""
    def dmy(d):
        return f"{d[8:10]}-{d[5:7]}-{d[:4]}"
    dates = " y ".join(f"{what} del {dmy(d)}" for what, d in (("ficheros", irpf.get("file_date")), ("páginas", irpf.get("page_date"))) if d)
    return f"Estadística de los declarantes del IRPF por municipios, ejercicio {irpf['year']}. Origen de los datos: Agencia Tributaria (AEAT)." + (f" Última actualización: {dates}." if dates else "")


def build() -> None:
    ispa = load_interim("ispa")
    aff = load_interim("ss_afiliados")
    irpf = load_interim("aeat_irpf")
    cov = load_interim("setelec_cobertura")
    paro = load_interim("sepe_paro")
    interior = load_interim("interior_municipales")
    turnout, electores = turnout_by_code(interior)
    indicators = [paro_indicator(i, paro) if i[0] == "unemployment" else i for i in INDICATORS]
    mayor_pay, mayor_ded = mayor_pay_by_code(ispa)
    ipva = load_interim("ine_ipva")
    rent, rent_prov, rent_nation = rent_change_values(ipva)
    ine = load_interim("ine")
    single, under18, rich, severe = atlas_extras(ine)
    balance, migration = load_interim("ine_balance"), load_interim("ine_migration")
    bterms = balance_terms(balance, migration)
    interior_bal = {c: balance_rate([c], bterms, "interior") for c in bterms if "interior" in bterms[c]}
    series = load_interim("ine_series")
    gis = load_interim("gisco_lau")["municipalities"]
    dirce = load_interim("ine_dirce")
    dterms, dirce_outside = dirce_terms(dirce, series, [g["code"] for g in gis])
    print(f"[simple] DIRCE: {len(dirce_outside)} codes outside the {len(gis)} municipalities dropped ({', '.join(dirce_outside)}); "
          f"{len(dterms)} municipalities with companies")
    dirce_rate = {c: companies_rate([c], dterms) for c in dterms}
    emp = load_interim("ine_employment")
    eterms = employment_terms(emp)
    census_unemp = {c: unemployment_rate([c], eterms) for c in eterms if eterms[c][1] > 0}
    gini_doc, mix_doc = load_interim("ine_gini"), load_interim("ine_income_sources")
    gini_idx, p80p20 = atlas_gini(gini_doc)
    pensions = {c: m["pensions"] for c, m in mix_doc["municipalities"].items() if m.get("pensions") is not None}
    external = {"gini": gini_idx, "pensions_income": pensions, "mayor_pay": mayor_pay, "turnout_2023": turnout, "rent_change": rent, "single_households": single, "under18": under18,
                "interior_balance": interior_bal, "census_unemployment": census_unemp, "companies": dirce_rate}
    counties = json.loads((WEB_DATA / "counties.json").read_text(encoding="utf-8"))
    ci = {k: i for i, k in enumerate(counties["columns"])}
    states = json.loads((WEB_DATA / "states.json").read_text(encoding="utf-8"))
    ccaa_name = {s["fips"]: s["name"] for s in states}
    gm = {g["code"]: g for g in gis}

    rows, area, renamed, pop21 = [], {}, 0, {}
    for r in counties["rows"]:
        code = r[0]
        if code not in gm:
            continue
        name = fix_name(r[1])
        renamed += name != r[1].strip()
        area[code] = r[ci["land_km2"]] or gm[code]["area_km2"]
        p21 = ((series["municipalities"].get(code) or {}).get("pop") or {}).get("2021")
        g = r[ci["growth"]]
        if not p21 and g is not None and r[ci["population"]]:
            p21 = r[ci["population"]] / (1 + g)  # counties.json growth is a fraction
        pop21[code] = p21
        rows.append([code, name, r[ci["province"]], gm[code]["ccaa"], r[ci["population"]]] + [
            external[k].get(code) if k in EXTERNAL else to_value(k, r[ci[k]]) for k in KEYS])

    households = households_by_code(ine, {r[0]: r[POP] for r in rows})
    by_prov: dict[str, list] = {}
    for r in rows:
        by_prov.setdefault(r[2], []).append(r)
    provinces = []
    for p in sorted(by_prov):
        rs = by_prov[p]
        ccaas = [r[3] for r in rs]
        cc = max(set(ccaas), key=ccaas.count)
        provinces.append({"code": p, "name": PROVINCE_NAME[p], "ccaa": cc, "ccaa_name": ccaa_name.get(cc),
                          "population": sum(r[POP] or 0 for r in rs),
                          "values": {k: round_value(k, aggregate(rs, k, area, electores, households)) for k in KEYS} | {
                              "growth": round_value("growth", growth_pct([(r[POP], pop21[r[0]]) for r in rs])),
                              "rent_change": rent_prov.get(p),
                              "interior_balance": balance_rate([r[0] for r in rs], bterms, "interior"),
                              "census_unemployment": unemployment_rate([r[0] for r in rs], eterms),
                              "companies": companies_rate([r[0] for r in rs], dterms)}})

    nation = {}
    for k in KEYS:
        xs = [r[K[k]] for r in rows if r[K[k]] is not None]
        value = growth_pct([(r[POP], pop21[r[0]]) for r in rows]) if k == "growth" else aggregate(rows, k, area, electores, households)
        if k == "rent_change":
            value = rent_nation  # INE's own national index, not a mean of the ~765 municipalities
        if k == "interior_balance":
            value = 0.0  # moves inside Spain cancel out: the national interior balance is 0 by definition (INE table 69767)
        if k == "census_unemployment":
            value = unemployment_rate([r[0] for r in rows], eterms)  # sum of unemployed over sum of active, not a mean of rates
        if k == "companies":
            value = companies_rate([r[0] for r in rows], dterms)  # sum of companies over sum of population, not a mean of rates
        nation[k] = {"value": round_value(k, value), "median": round_value(k, statistics.median(xs)),
                     "q": [round_value(k, quantile(xs, q)) for q in (.05, .25, .5, .75, .95)]}

    by_code = series["municipalities"]

    def muni_series(code: str) -> list:
        d = (by_code.get(code) or {}).get("income") or {}
        return [None if d.get(y) is None else int(round(d[y])) for y in YEARS]

    def weighted_series(codes: list[str]) -> list:
        out = []
        for i in range(len(YEARS)):
            num = den = 0
            for c in codes:
                x = ms[c][i]
                if x is not None:
                    num += x * pop[c]
                    den += pop[c]
            out.append(round(num / den) if den else None)
        return out

    ms = {r[0]: muni_series(r[0]) for r in rows}
    pop = {r[0]: r[POP] or 0 for r in rows}
    ser = {"years": [int(y) for y in YEARS], "nation": weighted_series(list(ms)),
           "provinces": {p: weighted_series([r[0] for r in by_prov[p]]) for p in by_prov}, "munis": ms}

    # Shapes: project once, scale the whole map (insets included) to a box MAP_W wide.
    pj = json.loads((WEB_DATA / "projection.json").read_text(encoding="utf-8"))
    proj = MapProjection(pj["min_x"], pj["max_y"], pj["margin"])
    projected = {g["code"]: [proj.project_ring(ring) for ring in g["rings"]] for g in gis}
    pts_all = [p for rr in projected.values() for ring in rr for p in ring]
    x0, x1 = min(p[0] for p in pts_all), max(p[0] for p in pts_all)
    y0, y1 = min(p[1] for p in pts_all), max(p[1] for p in pts_all)
    for ins in proj.frames():
        x0, x1 = min(x0, ins["x0"]), max(x1, ins["x1"])
        y0, y1 = min(y0, ins["y0"]), max(y1, ins["y1"])
    scale = MAP_W / (x1 - x0)
    height = math.ceil((y1 - y0) * scale)
    shapes, centroid = {}, {}
    for code, rr in projected.items():
        scaled = []
        for ring in rr:
            pts = [((x - x0) * scale, (y - y0) * scale) for x, y in ring]
            if pts and pts[0] == pts[-1]:
                pts = pts[:-1]
            if pts:
                scaled.append(pts)
        if not scaled:
            continue
        shapes[code] = path_data(scaled)
        biggest = max(scaled, key=lambda p: ring_area(p) if len(p) > 2 else 0)
        cx, cy = ring_centroid(biggest) if len(biggest) > 2 else biggest[0]
        centroid[code] = [round(cx), round(cy)]
    bbox = {}
    for p, rs in by_prov.items():
        xs, ys = [], []
        for r in rs:
            nums = list(map(int, re.findall(r"-?\d+", shapes[r[0]])))
            xs += nums[0::2]
            ys += nums[1::2]
        bbox[p] = [min(xs), min(ys), max(xs), max(ys)]

    # One affine for every municipality (Canarias included: the inset is already part of the world coordinates).
    from_world = {"s": round(scale, 9), "dx": round(-x0 * scale, 6), "dy": round(-y0 * scale, 6)}
    points = build_points(from_world)

    # Findings: latitude of each municipality = centroid of its biggest ring in lon/lat.
    lat = {}
    for g in gis:
        ring = max(g["rings"], key=lambda q: ring_area(q) if len(q) > 2 else 0)
        lat[g["code"]] = ring_centroid(ring)[1] if len(ring) > 2 else ring[0][1]
    inc = [(r[2], lat[r[0]], r[K["income"]]) for r in rows if r[K["income"]] is not None and r[0] in lat]
    findings = {"income": income_findings(provinces, nation["income"]["value"], inc, lat[MADRID])}

    vintage = load_interim_payload("ine_series")["vintage"]
    doc = {
        "meta": {"sources": SOURCES + ispa_credit(ispa) + " " + interior_credit(interior) + " " + broadband_credit(cov) + " " + affiliates_credit(aff) + " " + irpf_credit(irpf) + " " + LIMITS_CREDIT,
                 "points_sources": "Aeropuertos: OurAirports (dominio público). Puertos: Natural Earth (dominio público). "
                                   "Patrimonio Mundial: Wikidata (CC0).",
                 "years": {"income": 2024, "population": 2026, "series": [2015, 2024], "mayor_pay": ispa["ano"], "turnout_2023": 2023, "rent_change": int(ipva["latest"]), "interior_balance": 2024, "census_unemployment": int(emp["year"]), "companies": int(dirce["year"]), "gini": int(gini_doc["year"]), "pensions_income": int(mix_doc["year"]),
                           "unemployment": int(paro["latest"][:4])},
                 "unemployment_month": f"{paro['latest'][:4]}-{paro['latest'][4:]}",
                 "shapes_note": "Mapa de España con Canarias en un recuadro.",
                 "built": f"Renta de 2024, población de 2026, paro registrado de {month_label(paro)}. " + vintage + "."},
        "indicators": [dict(key=a, label=b, unit=u, format=f, year=y, source=s, higher_is=h, icon=e,
                            **({"aggregate": "median"} if a in MEDIAN_KEYS else {}))
                       for a, b, u, f, y, s, h, e in indicators],
        "munis": {"cols": COLS, "rows": rows, "mayor_ded": "".join(mayor_ded.get(r[0], "-") for r in rows)}, "provinces": provinces, "nation": nation, "series": ser,
        "shapes": {"w": MAP_W, "h": height, "munis": shapes, "from_world": from_world}, "points": points, "provinces_bbox": bbox, "munis_centroid": centroid,
        "findings": findings,
    }
    more = {
        "poverty_more": poverty_more(rows, rich, severe),
        "balance_more": balance_more(rows, bterms, balance, migration),
        "employment_more": employment_more(rows, emp, eterms),
        "companies_more": companies_more(rows, dirce, dterms, dirce_outside),
        "gini_more": gini_more(rows, p80p20, int(gini_doc["year"])),
        "income_mix_more": income_mix_more(rows, mix_doc, int(mix_doc["year"])),
        "broadband_more": broadband_more(rows, cov),
        "affiliates_more": affiliates_more(rows, aff),
        "irpf_more": irpf_more(rows, irpf),
    }
    for name, d, limit in (("simple.json", doc, MAX_BYTES), ("simple_more.json", more, MORE_MAX_BYTES)):
        size = len(json.dumps(d, separators=(",", ":"), ensure_ascii=False).encode())
        if size > limit:
            raise RuntimeError(f"{name} is {size / 1e6:.2f} MB, over the {limit / 1e6:.1f} MB limit")
    write_web("simple.json", doc)
    write_web("simple_more.json", more)
    print(f"    {len(rows)} municipalities, {renamed} names fixed, map {MAP_W}x{height}")
    for s in findings["income"]:
        print("    " + s)

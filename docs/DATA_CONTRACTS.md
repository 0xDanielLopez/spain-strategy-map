# Data contracts (v2)

> **Phase F0 note.** The Spain Strategy Map currently produces only `world.json` (the base map), `cities.json` (`[]`),
> `nation.json` (minimal: a "Spain" nation with null statistics) and `sources.json`. The other files described below
> (states, lenses, resources, counties, city views and so on) are inherited from the original US map and are not built
> yet. In the contracts below, "state" means an autonomous community (CCAA) and "county" a municipality.

The pipeline (Python) and the browser (web/js) agree on these files in `web/data/`. Change a contract here first, then on
both sides. All coordinates are **map km**: Albers equal-area, origin top-left, y **down** (see `pipeline/core/geo.py`).
Per-cell arrays have length `grid.cols * grid.rows`, with index `row * cols + col` (pointy-top, odd-r layout, see
`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`). `null` always means "no data". Never write `0` as a stand-in for "unknown".

## Pipeline conventions

* **Sources** (`pipeline/sources/*.py`) are discovered automatically: any `Source` subclass with `info = SourceInfo(...)`.
  `process()` returns a dict. It may include `"vintage"` (str) and `"_files"` (list of raw-file paths relative to
  `data/raw/<id>/` that this processing actually used; the Almanac cites only those).
* **Builders** (`pipeline/build/*.py`) are discovered automatically: a module with `REQUIRES`, `PRODUCES` and `build()`.
  They run in dependency order. Interims made by builders start with `_`. Helpers without `build()` (e.g. `yields.py`) are fine.
* The **`_world` interim** (made by `world`) holds: `grid`, `projection` (`MapProjection` kwargs), `owner`, `county`,
  `county_samples` (7 county indices per US cell, `[]` for other cells; sample 0 = centre), `states` (fips list, same order as
  world.json states), `counties` (geoid list), `water`, `cover`, `pct` (same as world.json). Builders that need to know whether a
  cell is land must use `owner[cell] >= 0`.
* Python is **standard library only**. Downloads go through `Source.download()` (or `Source.download_prefix()` for the
  leading block of a big sorted file), which cache them and record provenance in `data/raw/<id>/manifest.json`;
  `Source.discard(rel_path)` forgets a cached file that turned out to be bad. All three wrap `core.fetch`.
* Under `--offline` (`core.fetch.OFFLINE`, `Source.offline`) sources skip discovery requests and use the newest complete
  cached data; a download of a file that is not cached raises `OfflineError`.
* **Builder checks.** Any module in `pipeline/build/` may define `check(web_dir: Path) -> list[(level, message)]`, level one
  of `PASS`, `NOTE`, `WARN`, `FAIL`. `pipeline check` discovers and runs them after its own checks (section "builder
  checks", each line prefixed with the module name), so a new builder never edits `pipeline/check.py`. Rules: read only
  `web_dir` (tests point it at a tiny synthetic dataset); report a **missing output as a NOTE** (never WARN/FAIL: the unit
  tests run every discovered check against a dataset without your files); a check that raises is reported as a FAIL.
  Validate your file's shape against this document (keys, types, null rules, cell ranges against world.json) and add a
  short data-quality summary (counts, coverage) as PASS/NOTE lines.
* **ACS interims.** `acs_1yr` keeps every estimate line (`<TABLE>_<line>`, e.g. `C24010_007`) of its tables for the nation
  (`geos["0100000US"]`), the states (`geos["0400000USss"]`) and every CBSA (`cbsa["<5-digit code>"]`): `b01003 c24030 b19025
  b19013 b25064 b25077 b23025` plus, for citizens, `c24010` (occupation; male lines 002-037, female = male + 36), `b01001`
  (age; male 003-025, female = male + 24), `b01002` (median age), `c08301` (commute), `c15003` (education 25+) and `b05002`
  (place of birth). Sexes are **not** summed in the interim: builders add male + female lines. Census leaves some small
  CBSAs out of a table entirely (C24010 has 520 of 536 CBSAs, C08301 525, B05002 535): the CBSA's record then simply lacks
  those keys (treat as null). `acs_5yr` (`geos["0500000USsscc"]`, counties) adds `b21001` (veterans: `B21001_001` civilian
  population 18+, `_002` veterans) and `b23025` (`B23025_001` population 16+, `_006` in the armed forces, by residence).

## world.json

```jsonc
{
  "version": 2,
  "country": "Spain",
  "grid": {"radius": 10, "cols": 99, "rows": 79},
  "width": 1600.0, "height": 1200.0, "margin": 80,
  "insets": [{"name": "Canarias", "x0": 160.0, "y0": 940.0, "x1": 670.0, "y1": 1170.0}],   // map km, y down
  "owner":  [int],   // -1 water, -2 foreign land (Portugal, France, Andorra, Morocco, ...), >=0 index into states (CCAA)
  "county": [int],   // index into counties (municipality), -1 if none
  "elev":   [int],   // metres. Land: mean of land samples only. Water: mean of the hex's ETOPO samples below sea
                     // level (its depth, <= 0); lakes: min(mean, 0); -4000 where ETOPO has no samples
  "elev_max": [int], // optional: metres, the highest land sample in the hex (0 for water); the art uses it for snow
  "water":  [int],   // 0 land, 1 ocean, 2 coast (next to land or shallower than 200 m), 3 lake
  "relief": [int],   // 0 flat, 1 hills, 2 mountains, 3 peaks (alpine). 0 for water. A hex whose lower 60% of land
                     // samples is flat lowland (spread < 60 m, under 400 m) is eased one class (valley floors)
  "cover":  [int],   // land-cover id (see tables.cover). 0 = none (water, foreign land, no WorldCover land points)
  "pct": {           // share of the cell's valid WorldCover points, 0..100 ints (Spanish cells; 0 elsewhere)
    "forest": [int], "crop": [int], "grass": [int], "shrub": [int], "wetland": [int], "developed": [int]
  },                 // no "pasture": pastures are inside grass
  "tables": {
    "water":  [{"id": 0, "name": "Land"}, {"id": 1, "name": "Ocean", "color": "#1b4266", "rule": "..."}, ...],
    "relief": [{"id": 0, "name": "Flat", "rule": "..."}, ...],
    "cover":  [{"id": 3, "key": "forest_mixed", "name": "Tree cover", "color": "#43703f", "worldcover": [10], "rule": "..."}, ...]
  },
  "states":   [{"fips": "01", "abbr": "AN", "name": "Andalucía"}],   // the 19 CCAA in INE code order; owner = index
  "counties": [{"geoid": "01001", "name": "Alegría-Dulantzi", "province": "01"}],   // all LAU municipalities, code order
  "forced":   [{"cell": 1234, "name": "Ceuta", "reason": "Ceuta (19 km2) is smaller than one hex"}],
  "rivers":   [{"name": "Tajo", "rank": 1, "pts": [x0, y0, x1, y1, ...]}]   // clipped to the map; no lake centerlines
}
```

* **`states`**: 17 autonomous communities plus Ceuta and Melilla, 19 entries. `fips` is the INE community code, `abbr` the
  ISO 3166-2 suffix. **`counties`** are the GISCO LAU 2024 municipalities (`geoid` = INE municipality code, `province` =
  INE province code).
* **Ownership**: each hex samples 7 points (centre plus 6 at 60% of the way to the corners). A hex is land when more than
  half are land and it is not a tidal bay. `owner` is the CCAA with the most Spanish samples (one vote per sample; ties go
  to the centre's CCAA, else the lowest index). `county` is the centre's municipality if it lies in the owner CCAA, else
  the most common municipality among the samples in that CCAA (ties: lowest index).
* **`insets`**: the Canary Islands are drawn in a frame in the Atlantic (map km rectangles). Hexes inside a frame own only
  Spanish municipalities or sea. The projection is Albers equal-area (standard parallels 36 and 44, origin 40N 3W) for the
  mainland and a second Albers per inset.
* **`forced`**: cartographic exceptions. Ceuta, Melilla and each island get a land hex even if sampling would not give one.
  Lists only the hexes that were actually changed.

Cover ids used (fixed ids): 0 none · 3 forest_mixed (tree cover) · 4 scrub (shrubland) · 5 grassland · 7 cropland ·
8 wetland · 9 urban (built-up) · 10 barren (bare / sparse) · 11 ice (snow & ice). Ids 1, 2 and 6 are not used.
Dominant cover per cell = the largest group among its valid WorldCover points (water and no-data are ignored). A cell is
**urban** if WorldCover class 50 (built-up) is ≥ 20% of valid points. Cover comes from the last overview of ESA WorldCover 2021
(~600 m pixels) sampled every 1 km.

## cities.json

Written by `pipeline/build/economy.py` (phase F2). Empty list (`[]`) only in F0. The 68 cities are the INE functional
urban areas (AUF), sorted by population, descending:

```jsonc
{
  "id": "ES001F",                 // INE AUF code
  "name": "Madrid", "full": "Área urbana funcional de Madrid",   // name = most populous member municipality
  "states": ["MD", "CM"],         // CCAA abbreviations of the members, ordered by member population
  "metro": true, "capital": true, // capital: the AUF that contains Madrid (municipality 28079)
  "core": "28079",                // INE code of the most populous member
  "x": 532.9, "y": 459.8,         // centroid of the core's largest ring (map km, inset-aware)
  "cell": 2310,                   // land cell (owner >= 0), unique per city; banners anchor here
  "population": 6700000,          // sum of the members' Censo 2026 population
  "employed": 3100000,            // sum of the members' occupied residents (ine_jobs); absent members count 0
  "employed_members": [40, 41],   // [members present in ine_jobs, members of the AUF]
  "jobs_coverage": 0.998,         // share of employed that comes from members with CNAE sections (0..1)
  "yields": {"food": 1, "production": 2, "gold": 3.1e11, "science": 4, "culture": 5},
  "jobs": {"a": 123, "...": 0, "u": 0},   // CNAE section a..u; only members with sections (not the 4-sector ones)
  "income_per_person": 17500, "median_income": null,   // ADRH 2024, population-weighted over members with a value
  "home_value": null, "median_rent": null, "rent_burden": null, "unemployment": null,
  "gdp": 3.1e11, "gdp_year": 2023, "gdp_estimated": true, "gdp_by_industry": null,
  "growth": 0.0412, "growth_years": [2021, 2026],
  "pop_series": null,
  "counties": ["28079", "28005", "..."],   // member municipality codes (INE, 5 digits), sorted
  "footprint": [2310, 2311, "..."],        // land cells of the city, sorted (see below)
  "ranks": {"population": 1, "gdp": 1, "gdp_per_capita": null, "growth": 7,
            "food": 1, "production": 1, "gold": 1, "science": 1, "culture": 1},
  "peers": ["ES002F", "..."]               // ids of the 5 cities closest in population
}
```

* **Yields**: workers where they live (Censo anual de población 2024, INE), by CNAE section: `food` = A,
  `production` = B+C+D+E+F (includes energy, water and waste), `science` = J+M, `culture` = R, `gold` = imputed GDP.
  Members of 50-500 inhabitants only have a 4-sector split: they add `agricultura` to food and
  `industria` + `construccion` to production, and nothing to science or culture (so those two are a floor).
* **`gdp` is imputed** (`gdp_estimated: true`): INE publishes GDP for provinces, not municipalities. The GDP of each
  province is split among ALL its municipalities by occupied residents (`E_m`; for a municipality absent from
  ine_jobs, `pop_m` times the province's known employed/population ratio), and a city adds up its members. Per
  province the parts add up to the published figure (1e-6); `check` verifies it from the `_economy_stats` interim.
  Because the split follows employment, imputed GDP per head is almost a provincial constant, so
  `ranks.gdp_per_capita` is `null` for every city.
* **`footprint`**: land cell `h` belongs to a city when `sum(pop_m * f_mh over its members) / sum(pop_m * f_mh over
  all municipalities) >= 0.5`, with `f_mh` from the `_world` interim `muni_weights` (each municipality's fractions
  sum to 1). The city's own `cell` is always included, so it is never empty.
* **`growth`**: sum of Censo 2026 population / sum of 2021 population - 1 over the members that have both, over
  `growth_years = [2021, 2026]` (the end equals nation.json `year`).
* **`ranks`**: 1 = highest among all cities, `null` where the value is null; non-null ranks are a permutation of
  1..N, ties broken by population. **`peers`**: the 5 other cities closest in population by ratio
  (|log(p / q)|), nearest first.
* Null by design: `median_income`, `home_value`, `median_rent`, `rent_burden`, `unemployment`, `gdp_by_industry`,
  `pop_series`.

* **`land`** (cities.json, states.json and nation.json): `{"forest", "crop", "developed"}` shares 0..1 of the land
  (ESA WorldCover 2021, same groupings as world.json `pct`), summed over the member municipalities' own lattice points
  (not over whole hexes). The points come from world.json's allocation loop (`_world` `muni_cover` = per municipality
  `[forest, crop, developed, sampled land]` point counts). `null` when no member has a sampled point.

## states.json

A list in the order of world.json `states` (the 19 autonomous communities, CCAA):

```jsonc
{
  "fips": "13", "abbr": "MD", "name": "Comunidad de Madrid",   // INE CCAA code, ISO 3166-2 suffix
  "population": 7000000,                // sum of its municipalities (each counted in its own CCAA, not by hexes)
  "employed": 3300000, "jobs": {"a": 1, "...": 2},   // official INE totals by section (ine_jobs.regions.ccaa)
  "jobs_source": "official",            // "municipal_sum" when the CCAA is missing there (member sums, undercount)
  "yields": {"food": 1, "production": 2, "gold": 3.1e11, "science": 4, "culture": 5},
  "income_per_person": 18000, "median_income": null,
  "home_value": null, "median_rent": null, "rent_burden": null, "unemployment": null,
  "gdp": 3.1e11, "gdp_year": 2023, "gdp_estimated": false, "gdp_by_industry": null,   // published (ine_gdp.ccaa), not summed
  "growth": 0.03, "growth_years": [2021, 2026],
  "ranks": {"population": 1, "gdp": 1, "gdp_per_capita": 3, "growth": 5, "food": 1, "production": 1, "gold": 1, "science": 1, "culture": 1},  // 1..19
  "label": null                         // optional anchor {x, y, angle, size}; null here, the frontend computes its own
}
```

## nation.json

```jsonc
{
  "vintage": "INE: Censo anual de población 2026 y 2024 (ocupados), Contabilidad Regional 2023", "year": 2026,
  "gdp_vintage": "INE, Contabilidad Regional de España",
  "nation": {"name": "España", "population": 49000000, "employed": 21000000, "jobs": {"a": 1, "...": 2},
             "yields": {"food": 1, "production": 2, "gold": 1.5e12, "science": 4, "culture": 5},
             "income_per_person": 15000, "median_income": null,
             "gdp": 1.5e12, "gdp_year": 2023, "growth": 0.04, "growth_years": [2021, 2026]},
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Comida", "color": "#7fbf3f",
              "unit": "workers|usd", "industries": ["a"], "description": "..."}],   // unit "usd" = money (shown in euros)
  "industries": {"a": "Agricultura, ganadería, silvicultura y pesca", "...": "...", "u": "..."},   // CNAE A..U, keys "a".."u"
  "attribution": [{"data": "...", "source": "...", "license": "..."}]
}
```

`jobs`, `employed` and `gdp` of the nation are the published INE totals. In F0 (no statistics) `year` is `null`,
`yields` and `industries` are empty and `cities.json` is `[]`. `check` requires, once `year` is set: `growth_years`
ending at `year`, population, gdp and growth present, and `industries` keys equal to `nation.jobs` keys.

## lenses.json

**Spain (F1, current).** Produced by `pipeline/build/lenses.py` (REQUIRES `_world`, `ine`, `gisco_lau`; also writes the
interim `_lens_stats` with the population totals that `check` uses for the conservation test). Top level:
`{"vintage", "attribution": [{data, source, license}], "groups", "lenses"}`; all texts are Spanish. Groups: `people`
(Población), `prosperity` (Prosperidad), `knowledge` (Conocimiento), `land` (Territorio). Lens `format` is one of
`int|eur|pct|float|minutes|years|category`; `eur` = euros (es-ES). `pct` values are 0..1 fractions (`growth` may be
negative). Lens ids: `density` (hab./km², log), `growth` (2021-2026), `age`, `elderly`, `foreign`, `household`,
`income` (eur), `poverty` (higher_is bad), `higher_education`, and the land lenses `forest`, `farmland`, `developed`
(world.json `pct`). There is no Gini lens: a mean of Ginis is not a Gini. (The `gini` indicator of `simple.json` is a different thing: the INE Gini index per municipality, from table 37677, never aggregated to hexagons and never summed; see "Atlas de renta: Gini and sources of income".) `values[i]` is null on non-Spanish cells.

*Allocation by area.* world.py samples every Spanish land hex on the 1 km lattice used for land cover and locates each
point in a municipality (points under an inset frame only see the municipalities drawn in an inset). Interim `_world`
gets `muni_weights` (per cell: `[[municipality index, fraction]]`, fraction = its points in the cell / its points in all
Spanish land hexes, so each municipality sums to 1), `muni_fallback` (municipalities with no lattice point in a land hex:
all of it goes to the nearest land hex to an interior point) and `land_km2` (per cell, lattice points on Spanish
municipalities x 1 km2; fallback municipalities add no area). world.json gets `muni_cell` (aligned with `counties`: the
hex whose `county` is the municipality, else the hex holding most of it, never -1) for the search box.

*Hex values.* `hex_pop = sum f*P` (P = Censo anual 2026). `density = hex_pop / land_km2`. The other INE lenses are a
ratio of weighted sums over the municipalities with a value: `age`, `elderly`, `foreign` (1 - Spanish share), `income`,
`poverty` weighted by people; `household` by households (people / size); `higher_education` = higher_ed / pop15; `growth`
= sum f*P2026 / sum f*P2021 - 1 over municipalities with both. A hex is null unless those municipalities hold at least
`COVERAGE_MIN` = 90 % of its `hex_pop`. `domain` = [p2, p98] of the non-null hex values.

*Inherited from the US map* (kept below for reference; the sections that name US data do not apply to Spain).


```jsonc
{
  "vintage": "ACS 2024 5-year",
  "groups": [{"id": "people", "name": "People"}, {"id": "prosperity", "name": "Prosperity"}, {"id": "knowledge", "name": "Knowledge"},
             {"id": "life", "name": "Daily life"}, {"id": "land", "name": "Land"}],
  "lenses": [{
    "id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
    "unit": "people / km²", "format": "int|usd|pct|float|minutes|years",   // pct values are 0..1 fractions
    "scale": "log|linear", "domain": [1, 2000],   // 2nd-98th percentile of the hex values, computed at build time "ramp": ["#..", "..."], "higher_is": "good|bad|neutral",
    "source": "acs_5yr", "description": "...",
    "values": [number|null],       // per cell; null on non-US cells
    "note": "..."                  // optional: a short caveat the legend always shows (e.g. what a count does not measure)
  }]
}
```

**Categorical lenses** (`"format": "category"`): each value is an integer index into `categories` (or null);
`"categories": [{"id": "catholic", "name": "Catholic", "color": "#…", "description"?: "…"}]` (≥ 2), `ramp` = the
categories' colours in the same order, `"scale": "linear"`, `"domain": [0, n - 1]` (so the ramp stops land exactly on the
colours). The legend shows swatches (click one to show only it) and tooltips show the category name. `check` enforces all
of this.

**County lenses from the Religion Census, CDC PLACES, FEMA and ACS veterans** (ids are a contract with the frontend, which may link to them):

| id | group | format | values | note (legend caveat) |
|---|---|---|---|---|
| `faith` | `faith` (group "Faith") | `float`, unit `adherents per 100 residents`, domain clamped to `[0, 100]` | 2020 U.S. Religion Census adherents ÷ 2020 population × 100 (compute it; do not trust the RATE columns), per county spread to hexes like the other county lenses. Can exceed 100 (adherents are counted where the congregation is) | required: counts congregations' adherents where they worship, not residents' beliefs; about half of Americans are counted; some traditions (notably historically Black churches) are under-reported; 2020 data |
| `faith_tradition` | `faith` | `category`: `evangelical`, `mainline`, `black_protestant`, `catholic`, `orthodox`, `lds`, `other` (Latter-day Saints split out of ARDA's "Other") | the county's largest tradition by adherents; null where no adherents were reported | same caveat |
| `amenities` | `life` | `float`, unit `index`, `higher_is: good` | 100 − 10 × mean z-score of the CDC PLACES age-adjusted shares of frequent mental distress, depression, fair/poor health and no leisure-time activity (state the exact recipe in `description`); null where PLACES has no BRFSS core data (all of KY and PA in the 2025 release): never imputed | required: model-based estimates, not a happiness survey |
| `disasters` | `hazards` (group "Hazards") | `int`, unit `declarations` | distinct FEMA major-disaster (DR) declarations naming the county since 2000 (Biological/COVID excluded; deduplicated by disaster number) | required: a declaration is an administrative act, not a measure of damage |
| `veterans` | `people` | `pct` (0..1) | ACS 5-year `B21001_002 / B21001_001` (veterans among civilian adults 18+) | |

Connecticut: the map's counties are the 2022 planning regions (`09110`…`09190`). Sources on the 8 legacy counties (USRC,
FEMA) need an overlap crosswalk, or CT stays null and the lens `note`/`description` says so.

**As built** (`pipeline/build/lenses.py` `community_lenses`, appended after the land lenses so the
existing lenses keep their array positions; every county value is spread to hexes with the same population weights as
the other county lenses, and the county formulas are shared with counties.json):

* `faith` (source `usrc_2020`): county `adherents / POP2020 × 100` (1 decimal); hex = population-weighted mean;
  `domain` fixed `[0, 100]` (no percentile note); counties can exceed 100 (max ≈ 450). **CT is null** (USRC's 8 old
  counties are not apportioned: no town-level adherent counts exist), as are the two counties with a blank total.
* `faith_tradition` (`usrc_2020`): categories in this order `evangelical, mainline, black_protestant, catholic, orthodox,
  lds, other` (each `{id, name, color, description}`; `other` = ARDA "Other" minus Latter-day Saints). Hex value = the
  tradition with the most adherents after summing each county's adherents × the share of the county in the hex; null
  where none were reported. Icon `l-faith-tradition`, name "Largest tradition".
* `amenities` (`cdc_places`), **named "Wellbeing"** (the id stays `amenities` for URLs and icons; the description says
  it stands in for the strategy-game Amenities): `100 − 10 × mean(z)` over `mhlth, depression, ghlth, lpa` (`_adjprev`), z against the
  unweighted mean ± SD of all mapped counties that have all four (the values are printed in `description`); unit
  `index (100 = average county)`, 1 decimal. Null for KY, PA (and Loving County, TX). PLACES already uses CT planning
  regions.
* `disasters` (`fema_declarations`): hex = population-weighted mean of the county counts **rounded to a whole number**
  (`format: int`); no nulls (0 = no declaration, a real zero). CT regions count a disaster declared for any old county
  they overlap (Census town crosswalk `ct_cou_to_cousub_crosswalk.xlsx`).
* `veterans` (`acs_5yr`): pct, 4 decimals; no `note`.
* Icons (fall back to the emoji until `web/js/icons.js` has them): `l-faith` 🕍, `l-faith-tradition` ⛪, `l-amenities` 🎭,
  `l-disasters` 🌪️, `l-veterans` 🎖️. Groups `faith` and `hazards` sit between `life` and `land`.
* `lenses.py` defines `check(web_dir)` (presence, required notes, faith domain, a short coverage summary).

### lens_series.json

Year series of five lenses for the year slider of the national map. Produced by `pipeline/build/lens_series.py`
(REQUIRES `_world`, `ine_series`); `ine_series` is the interim made by `pipeline/sources/ine_series.py` (run
`uv run python -m pipeline.sources.ine_series`; it is not a registered source, so `sources.json` does not list it).
Top level: `{"vintage", "note", "hexes", "lenses"}` plus an optional `"index"`. `note` is Spanish: income is in euros of
each year, not adjusted for inflation, and each municipality is spread over its hexagons by area.

- `lenses[]`: `{"id", "years", "values", "domain"}`. `id` is the id of the lens in `lenses.json` that it extends:
  `income` (2015-2024), `age`, `elderly`, `household` (same years) and `density` (2021-2026, census). `years` are ascending
  integers. `values` has one row per year; each row has one value per hex, in the order of `lenses.json`, `null` for no
  data (sea, other land, or municipalities with a value holding under 90 % of the hex population). Same units, digits and
  fractions as the lens (`elderly` is a 0..1 fraction). `domain` is one `[lo, hi]` for all the years (2nd to 98th percentile
  of the values of every year), so colours are comparable between years; `density` is log scale like its lens.
- Method: the one of `lenses.py` (ratio of weighted sums over `muni_weights`). Atlas lenses are weighted by the Atlas
  population of the same year (`adrh_pop`), households by that population over the household size; density uses the
  census population of the year over land km2. The latest year therefore differs a little from `lenses.json` (income
  weighted by the 2026 census there): `check` compares them.
- `hexes`: number of hexes of `lenses.json`. Dense format (default): each row has `hexes` values. If the file would pass
  1.5 MB, `index` (ascending hex indices that have a value in some lens and year) is present and each row has one value per
  entry of `index`: `values[y][j]` is the hex `index[j]`; every hex outside `index` is null. A reader must handle both.
- Interim `ine_series`: `{"years": {field: [years]}, "municipalities": {ine: {field: {year: value}}}}` with fields
  `income`, `adrh_pop`, `age`, `over65`, `under18`, `household`, `single_households` (percentages as INE gives them,
  0-100) and `pop` (census). A missing value is absent, never 0.

### simple.json

Data of the simple interface (`web/simple/`): a map of municipal boundaries and a card per municipality. Produced by
`pipeline/build/simple.py` (REQUIRES `gisco_lau`, `ine_series`, `ispa`, `sepe_paro`, `interior_municipales`, `ine_ipva`, `ine`, `ine_balance`, `ine_migration`, `ine_employment`, `ine_dirce`, `ine_gini`, `ine_income_sources`, `counties.json`, `projection.json`, `states.json`, `infrastructure.json`, `wonders.json`); run
`uv run python -m pipeline build simple`. Under 3.0 MB (`check` fails above; the panel-only `*_more` blocks live in `simple_more.json`). Percentages are 0-100, income is an integer in
euros, `null` is "sin dato" and is never 0. Codes: municipality = 5-digit INE string, province = 2 digits, ccaa = 2 digits.

- `meta`: `{"sources", "years", "shapes_note", "built"}`. `sources` is Spanish (INE, Ministerio del Interior, the ISPA credit "Origen de los datos:
  Ministerio para la Transformación Digital y de la Función Pública" with the date of the last update of the file; ends with "Límites municipales:
  Eurostat GISCO, © EuroGeographics (uso no comercial)."); `built` is the data vintage text, no clock time.
- `indicators[]`: 25 entries in this order: income, age_mean, growth, density, elderly, foreign, household, poverty,
  higher_education, non_primary (% of dwellings, Census 2021), tourist (% of dwellings, tourist dwellings May 2026),
  born_abroad (% of population, 2026), immigration (arrivals from abroad per 1,000 inhabitants a year, mean 2022-2024),
  crime_rate (criminal offences per 1,000 inhabitants, 2025; only municipalities above 20,000 inhabitants, so most
  are `null`), unemployment ("Paro registrado (<month>)", `pct`, 1 decimal, `bad`: SEPE registered unemployed over residents
  15-64, see "Registered unemployment"; `null` where the SEPE hides the figure), turnout_2023 ("Participación en las
  municipales de 2023", `pct`, 1 decimal, 2023, `neutral`: votantes over electores in the municipal elections of 28 May 2023,
  from the interim `interior_municipales`; CERA vote not included; 8,084 municipalities have a value, the rest are `null`: 45
  held no vote in the file and 3 tiny towns show more votantes than electores; province and nation values are weighted by
  electores, i.e. votantes over electores, 63.9 % for Spain; see "elecciones.json"), rent_change ("Subida del alquiler desde 2015", `pct`, 1 decimal,
  2024, `neutral`: (IPVA index 2024 / IPVA index 2015 - 1) x 100, from the interim `ine_ipva`; the INE Índice de Precios de Vivienda en
  Alquiler is built from tax data, base 2015 = 100, an INDEX and not euros; only the municipalities over 10,000 inhabitants have a value
  (INE table 59060, about 765), the rest are `null`; province values and `nation.value` are INE's own indices (table 59058, and the
  national row of 59060: +22.9 % for Spain), NOT a mean of the municipal values; see "Rent index (IPVA)"), single_households ("Hogares de una sola persona", `pct`, 1 decimal, 2024, `neutral`: INE Atlas de renta, table
  30832, "Porcentaje de hogares unipersonales", from the `ine` interim field `single_hh`; province and nation values are weighted by
  HOUSEHOLDS (population over the mean household size), never by people and never a mean of rates), under18 ("Menores de 18 años", `pct`,
  1 decimal, 2024, `neutral`: INE table 30832, "Porcentaje de población menor de 18 años", `pct18`; province and nation values are
  population-weighted means), interior_balance ("Saldo migratorio con el resto de España", `dec1`, per 1,000 inhabitants a year, mean
  2022-2024, 2024, `neutral`: arrivals minus departures with the rest of Spain, INE table 69767 "Saldo interior", both sexes, from the
  interim `ine_balance`; rate = sum of the 2022-2024 balances over sum of the 2022-2024 census populations (interim `ine_migration`), a
  municipality with a secret or missing year, or without population, is `null`: 8,131 of 8,132 have a value; it can be negative; province
  values are sum over sum of their municipalities with a value (never a mean of rates); `nation.value` is `0.0`: moves inside Spain
  cancel out by definition, INE national row 0; see "Migration balance (EMCR)"), census_unemployment ("Tasa de paro del Censo (no es el paro registrado)", `pct`, 1 decimal,
  2024, `bad`: unemployed over active (employed + unemployed), population aged 16 or more, both sexes, INE Censo anual tables 67078
  (municipalities of 500 inhabitants or more) and 67080 (50 to 500) from the interim `ine_employment`; 7,563 of 8,132 have a value, the
  rest (about 570 under 50 inhabitants, never published) are `null` = "sin dato", never 0; province and nation values are sum of the
  unemployed over sum of the active of the municipalities with a value (never a mean of rates); NOT the SEPE `unemployment`, which is
  registered unemployment over the 15-64 population; see "Census activity"), gini ("Desigualdad de la renta (índice de Gini)", `dec1`, 2024, `bad`: INE Atlas de renta table 37677 from the interim `ine_gini`, index 0-100, 6,724 of 8,132 have a value, the rest `null` = "sin dato"; province and `nation.value` are the MEDIAN of the municipalities with a value, labelled "mediana de los municipios con dato" in the interface, like mayor_pay: there is no Gini of the pooled population here; see "Atlas de renta: Gini and sources of income"), pensions_income ("Ingresos que vienen de pensiones", `pct`, 1 decimal, 2024, `neutral`: share of the income that comes from pensions, INE table 30825 from the interim `ine_income_sources`, 6,461 of 8,132 have a value, the rest `null`; province and nation values are weighted by the total income of each municipality (`income` times population), not by people, over the municipalities with a value), companies ("Empresas por cada 1.000 habitantes", `dec1`, 2025, `neutral`: companies active on 1 January 2025 over the 2025 census population (interim `ine_series`), times 1,000, INE DIRCE table 4721 from the interim `ine_dirce`; 6,925 of 8,132 have a value, the rest (1,207: INE hides the total of the very small ones, and Viacamp y Litera is not in the table) are `null` = "sin dato", never 0; province and nation values are sum of the companies over sum of the population of the municipalities with a value (never a mean of rates); see "Companies (DIRCE)"), mayor_pay ("Sueldo del alcalde", `eur`, 2024, `neutral`: the total the mayor received in 2024 from the town
  hall, ISPA 2025; 6,934 of the 8,132 municipalities have a value, the other 1,198 are `null`: 1,195 town halls sent nothing
  and ISPA does not list Ceuta, Melilla and Formentera; a `0` is real: a mayor paid nothing, 2,291 of them). The five from non_primary to crime_rate are `neutral` with `pct` / `dec1` formats. Each: `{"key", "label", "unit", "format", "year", "source", "higher_is", "icon"}`. `format` is
  `eur`, `years`, `pct`, `int` or `dec1`; `higher_is` is `better`, `neutral` or `bad`.
- `munis`: `{"cols", "rows", "mayor_ded"}`; columns `code, name, province, ccaa, population` plus the 25 indicator keys (cols 5..29).
  `mayor_ded` is a string with ONE CHARACTER PER ROW, in row order: the mayor's dedication regime, `e` exclusiva, `p` parcial,
  `s` sin dedicación, `-` no data. It is a parallel string (8 kB) and not a column because the rows are numbers only and a
  per-code object in sueldos.json would go over its 60 kB limit.
  Names are natural: the article that the INE puts last goes first ("Las Palmas de Gran Canaria"), each side of a
  bilingual "A/B" name alone. `growth` is the change 2021-2026 in %.
- `provinces[]`: `{"code", "name", "ccaa", "ccaa_name", "population", "values"}`; `values` is the population-weighted mean
  of each indicator (density = people / km2; `growth` = sum of 2026 population over sum of 2021 population minus 1,
  over the municipalities with both, 2021 from the census series; `crime_rate` and `tourist` are means of municipal
  rates weighted by population, over the municipalities with a value). EXCEPTION: `mayor_pay` is the MEDIAN of the
  municipalities with a value (a mean weighted by population would only show the big cities), also in `nation[key].value`.
- `nation[key]`: `{"value", "median", "q"}`; `value` as in `provinces[].values` (so `growth` is the ratio of sums), `median` and `q` (p5, p25, p50, p75, p95) over
  municipalities with a value.
- `series`: income per person by year: `{"years" (2015-2024), "nation", "provinces", "munis"}`, 10 values each, `null` for a gap.
- `shapes`: `{"w": 1000, "h", "munis": {code: svg path}}` (equal-area map, Canarias in a lower-right inset, integer
  coordinates, Douglas-Peucker 0.6, secondary parts under 1.5 units2 dropped). Top level `provinces_bbox` (`[x0,y0,x1,y1]`
  per province) and `munis_centroid` (`[x,y]`) use the same box.
- `findings.income`: three Spanish sentences computed by the builder: the share of municipalities above the national
  income north and south of Madrid city (islands and the African cities count as south), the richest province and the
  poorest with the ratio.
- Sources: counties.json (rows), `ine_series` (income series), `gisco_lau` (boundaries, ccaa), `states.json` (ccaa names).

## resources.json

```jsonc
{
  "types": [{"id": "nuclear", "name": "Nuclear plant", "category": "energy|mineral|agri",
             "emoji": "☢️", "icon": "r-nuclear", "color": "#e8d44d",
             "unit": "MW", "description": "...", "source": "eia_860m"}],
  "items": [{"type": "nuclear", "name": "Palo Verde", "x": 1234.5, "y": 2345.6, "cell": 4321,
             "value": 3937, "detail": "3 units, Arizona Public Service"}]
}
```

Each item also has `"state": "AZ"` (the state the source files the site under, e.g. EIA's plant state; for oil/gas
play hexes, or when that state is not on the map, the state owning its `cell`; a border site such as Vogtle, GA, can sit
in a hex another state owns) and `"cbsa": "38060"` (the id of the
cities.json city whose member counties contain the county at the cell's centre, `world.county[cell]`, or `null`).

Items are the meaningful sites only (thresholds are documented in each type's `description`). The frontend draws at most
one icon per cell at low zoom (the highest-ranked type wins) and may show more when zoomed in.

```jsonc
"summary": {
  "note": "Totals of the mapped sites only (each type's threshold applies) ...",
  "national": {"nuclear": {"count": 54, "value": 96952, "unit": "MW"}, "oil": {"count": 120, "value": null, "unit": "km² play area"}},
  "states":   {"AZ": {"nuclear": {"count": 1, "value": 3937, "unit": "MW"}, "...": {}}}   // only types present
}
```

`summary.national` has every type in `types`; `summary.states` has, per state abbr with at least one item, the types
present there. `value` is the sum of the items' `value` (nulls skipped), or `null` for a type whose values are not
additive: oil and gas items each carry their whole play's area, so summing them is meaningless.

## counties.json

The municipality explorer: one row per municipality (8,132; world.json `counties` order), **column-oriented**, built by
`pipeline/build/explorer.py`. Municipal values come from the INE interim, never from hex lenses; `null` = no data, never 0.

```jsonc
{
  "vintage": "INE: Censo anual de población 2026, renta y demografía 2024",
  "attribution": [{"data": "...", "source": "INE ...", "license": "..."}, {"data": "...", "source": "Eurostat GISCO ...", "license": "..."}],
  "fields": [{"key": "population", "label": "Población", "format": "int", "unit": "personas", "higher_is": "neutral",
              "source": "ine", "description": "..."}],           // one per column, same order; texts in Spanish
  "columns": ["geoid", "name", "state", "province", "population", "land_km2", "density", "growth", "age_mean",
              "elderly", "foreign", "household", "income", "poverty", "higher_education", "auf", "cell"],
  "rows": [["01001", "Alegría-Dulantzi", "PV", "01", 2981, 19.9, 149, 0.0195, 41.0, 0.135, 0.098, 2.5, 17698, 0.117, 0.4295, "ES012F", 1024]]
}
```

`format` is `text`, `int`, `float`, `pct` (**0..1 fractions**) or `eur`. `geoid` is the 5-digit INE code (string), `state`
the CCAA abbreviation, `province` 2 digits. `population` = Censo anual de población 2026; `land_km2` = GISCO area;
`density` = population / land_km2; `growth` = 2026 / 2021 - 1; `age_mean` is the **mean** age (not the median);
`elderly` = share aged 65 or more; `foreign` = share with **foreign nationality** (not foreign birth); `income` = mean
income per person (ADRH, not the median); `poverty` = share under 60 % of the median income (null where INE publishes
none); `higher_education` = residents 15+ with higher education over residents 15+ (INE publishes it for about half
of the municipalities, the larger ones; the rest are `null`); `auf` = cities.json id of the functional urban area, or
`null`; `cell` = world.json `muni_cell` (representative hex).

## Optional map-layer files

Every file below is **optional**: the app and `check` work without it, and each owning builder validates its own file with
a `check(web_dir)` (see Pipeline conventions). Shared rules:

* Top level always has `"version": 1`, `"vintage"` (a human string, or `{part: string}`), and `"sources": [source ids]`
  (sources.json ids, so the Almanac can cite them).
* `cell` = a world.json cell index (pointy-top odd-r, `row * cols + col`); a site's `cell` is a US land cell (`owner >= 0`)
  unless stated. `x`, `y` = map km. `county` = 5-digit GEOID from world.json `counties` (or null), `cbsa` = a cities.json
  `id` (or null), `state` = postal abbr.
* Money is **US dollars** (not thousands or millions) unless the key says otherwise (`_musd`); shares are 0..1 fractions;
  `null` = unknown, never `0`. A value that is a **lower bound** (suppressed parts left out) says so (`lower_bound: true`
  or a `suppressed` count).
* Rules that pick things (districts, wonders, routes) are published inside the file as text (`rule` / `rules`) so the UI
  and the Almanac can quote them.
* **Loading** (browser): `infrastructure`, `military`, `wonders`, `trade` load eagerly right after the first frame (keep
  each **under ~300 kB**); `citizens`, `districts`, `disasters` load on demand with `app.loadData(name)`.
- `shapes.from_world`: `{"s", "dx", "dy"}`; `X = s*x + dx`, `Y = s*y + dy` turns the world coordinates used across `web/data` into the
  box of `shapes.munis`. One affine covers every municipality, Canarias included (the inset is part of the world
  coordinates), so there is no `from_world_canarias`. `check` verifies six municipalities land within 3 units of `munis_centroid`.
- `points`: `{"airports": [{"name", "city", "x", "y"}], "ports": [{"name", "x", "y"}], "heritage": [{"name", "x", "y"}]}`, `x`, `y`
  already in box coordinates (one decimal). Airports (42) lose the word "Aeropuerto de"; ports (30); heritage = the 48 Patrimonio
  Mundial items of `wonders.json` (national parks excluded).
- `meta.points_sources`: Spanish attribution for the three point sets (OurAirports, Natural Earth, Wikidata).


### simple_more.json

Panel-only detail blocks of `simple.json`, moved out of it so the front page does not download them at start (simple.json went from 3.46 to
under 3.0 MB). Produced by the same builder (`pipeline/build/simple.py`, `PRODUCES` lists both files), under 1 MB (`check` fails above, and fails
if one of the nine keys is missing or still inside `simple.json`). Keys: `poverty_more`, `balance_more`, `employment_more`, `companies_more`,
`gini_more`, `income_mix_more`, `broadband_more`, `affiliates_more`, `irpf_more`. Every per-municipality array lines up with `simple.json` `munis.rows` (`irpf_more` is the exception: it is keyed by INE code, see below), so the two files are published together.
`web/home/home.js` fetches it the first time a municipality panel needs one of the blocks (the panel is drawn without those lines first and
again when the file arrives; on error the lines are left out) and `web/simple/simple.js` (municipio.html) loads it right after `simple.json`.

- `poverty_more`: two panel lines next to `poverty`, not indicators: `{"year": 2024, "rich", "severe", "nation", "provinces"}`. `rich` and
  `severe` are arrays with one value per `munis.rows` row, in row order: % of people with income per consumption unit above 200 % /
  below 40 % of the median (INE Atlas de renta, table 30829, sex Total; ~6,500 municipalities have a value, the rest are `null` =
  "sin dato", never 0). `nation` = `[rich, severe]` and `provinces` = `{code: [rich, severe]}` are population-weighted means over the
  municipalities with a value. Shown under "Población bajo el umbral de pobreza" in the panel and the card.
- `balance_more`: panel line next to `interior_balance`, not an indicator: `{"years": [2022, 2024], "total", "foreign", "interior", "nation"}`.
  `total`, `foreign` (INE "Saldo exterior") and `interior` are arrays with one value per `munis.rows` row, in row order: balance per 1,000
  inhabitants a year, mean 2022-2024 (INE table 69767), `null` = "sin dato", never 0; `interior` equals the `interior_balance` column.
  `nation` is the national total balance per 1,000 inhabitants (about 13.8): for Spain only the total is shown, because the interior
  balance is 0 by definition. Shown under "Saldo migratorio con el resto de España" in the panel and the card.
- `employment_more`: panel line next to `census_unemployment`, not an indicator: `{"year": 2024, "rate", "nation"}`. `rate` has one value
  per `munis.rows` row, in row order: employment rate = employed over the population aged 16 or more, in % with 1 decimal (INE tables
  67078 and 67080), `null` = "sin dato" for exactly the municipalities that have no `census_unemployment`; `nation` is sum over sum (about
  49 %). Shown under "Tasa de paro del Censo" in the panel and the card.
- `companies_more`: panel lines next to `companies`, not indicators: `{"year": 2025, "keys", "count", "rate", "nation", "outside_map"}`. `keys` = `["commerce", "industry", "construction"]` (INE groups "Comercio, transporte y hostelería", "Industria", "F Construcción"). `count` has one value per `munis.rows` row: the number of companies (`null` where `companies` is `null`). `rate[key]` has one value per row: the share of the group in the municipality's total in % with 1 decimal, `null` = "sin dato", never 0: INE gives no breakdown for municipalities under about 1,000 inhabitants (blank `""` cells: 3,777 of the 6,925 with a total have all three shares `null`; 3,142 have a commerce share, 2,966 industry, 2,991 construction), and `.` is statistical secrecy, or the total is missing; `nation[key]` is the sum of the group over the sum of the total of the municipalities that have both. `outside_map` is the number of DIRCE codes dropped because they are not one of the 8,132 municipalities (5, see below).
- `gini_more`: panel line next to `gini`, not an indicator: `{"year": 2024, "p80p20", "nation"}`. `p80p20` has one value per `munis.rows` row, in row order: the ratio of the income at the 80th percentile to the income at the 20th percentile (a percentile ratio, NOT a quintile-share ratio S80/S20, which would be about 1.75x larger; INE table 37677, 2 decimals), `null` = "sin dato" for exactly the municipalities that have no `gini`; `nation` is the median of the municipalities with a value (about 2.3). Shown as "La renta que abre el 20 % más rico es X veces la que cierra el 20 % más pobre".
- `income_mix_more`: panel lines next to `pensions_income`, not indicators: `{"year": 2024, "keys", "rate", "nation"}`. `keys` = `[salary, pensions, unemployment, benefits, other]` (salarios, pensiones, prestaciones por desempleo, otras prestaciones, otros ingresos); `rate[key]` has one value per `munis.rows` row (% of the income, 1 decimal, `null` = "sin dato", never 0; `rate.pensions` equals the `pensions_income` column); `nation[key]` is weighted by total income over the municipalities with a value.
- `broadband_more`: panel lines under `density`, not indicators: `{"year": 2025, "month": "junio", "keys", "denominator", "rate", "nation"}`. `keys` = `["fiber", "mbps100", "g5"]` (fibre to the home; a fixed network of 100 Mbps or more at peak demand; 5G). `rate[key]` has one value per `munis.rows` row, in row order: % that have coverage (the service can be contracted; it does not say it is), 1 decimal, `null` = "sin dato", never 0 (a real 0 % stays 0). **The denominator is not the same for all three** and `denominator` says it: `{"fiber": "households", "mbps100": "households", "g5": "population"}`. Fibre and 100 Mbps are a % of **households** (the INE 2021 census layer, the "% sobre hogares" sheets of the ministry's file), not of dwellings; 5G is a % of the **population** (the ministry measures mobile coverage on people, INE 2024). `nation[key]` is the ministry's own national figure, 1 decimal (95.9 / 97.9 / 99.3). Source `setelec_cobertura`, see "Broadband coverage (SETELECO)". Shown under "Densidad de población" in the card (`municipio.html`); the front-page panel and the map (`web/home/`) do not draw it yet: adding it there needs changes in `web/home/`.
- `affiliates_more`: panel lines under `unemployment` (registered unemployment), not indicators: `{"year": 2026, "month": "octubre", "keys", "count", "exact", "self_share", "nation", "undistributed", "outside_map"}`. `keys` = `["total", "general", "self"]` (all affiliates; Régimen General, which excludes the Agrario and Hogar special systems; autónomos, R. E. de Trabajadores Autónomos). It is a **count of workers affiliated to the Seguridad Social ("en alta") on the last day of the month**, not a rate: the file does NOT say whether a municipality is the workplace or the home of the worker, so it is never divided by the population and never called "employment in the municipality" or "employed residents". `count[key]` has one value per `munis.rows` row, in row order: an integer, `null` = "sin dato" (the municipality is not in the file, or the figure is hidden by statistical secrecy: the source writes `<5` for 1 to 4 workers), never 0 (a real 0 stays 0: 3 municipalities have a total of 0). `exact[i]` = 1 when the total is exact, 0 when the source wrote it as `>=N` (a lower bound: the cells with a figure plus 1 per hidden cell; about 5,100 municipalities), `null` where there is no total. `self_share[i]` = autónomos as a % of the total, 1 decimal, only where `exact[i]` is 1, else `null`. `nation` = `{"total", "general", "self", "self_share"}`: the file's own national row (22.6 million), which includes `undistributed` workers (the "NO DISTRIBUIDOS" rows, at least 350,498: 24 of them are `>=N` lower bounds, mostly non-professional carers) that are in no municipality, so the municipalities add up to less. `outside_map` = codes of the file the map does not have (3). Code mapping in the source: Oza-Cesuras (15902) and Cerdedo-Cotobade (36902) are the sum of their two pre-merger codes (a sum is exact only if both parts are), and the file's 13099 and 36062 are the INE 13903 (Arenales de San Gregorio) and 36901 (A Illa de Arousa); 12 map municipalities are not in the file (`null`). Source `ss_afiliados`, see "Affiliates (Seguridad Social)". Shown under "Paro registrado" in the card (`municipio.html`); the front-page panel and the map (`web/home/`) do not draw it: adding it there needs changes in `web/home/`.

### silueta/ (outline of each municipality, for the card)

One file per province, `web/data/silueta/<pp>.json` (`pp` = the two digits of the INE province, 52 files) plus `web/data/silueta/index.json`
(`{"notice", "unit_km", "provinces": {pp: number of municipalities}}`). Produced by `pipeline/build/silueta.py` (REQUIRES `gisco_lau`,
`counties.json`, `projection.json`; PRODUCES the 53 files); `uv run python -m pipeline build silueta`. Only `web/tarjeta/tarjeta.js` reads it: the card
fetches the file of its own province the first time (`data/silueta/<pp>.json?v=1`, its own version, apart from the `d=` of `simple.json`) and keeps it;
until it arrives, or if it fails, the card draws the coarse shape of `simple.json` without scale bar or area.

- File: `{"notice": "<GISCO credit>", "unit_km": 0.01, "m": {ine: [km2, path]}}`. `m` has every municipality of the province (8,132 in all, the same
  as `counties.json`). Biggest file (Burgos) 78,312 B, 31,559 B gzip -9; all 52 files together 1.9 MB, about 778 kB gzip -9 (measured per file, 05-12); at most 200 kB per file
  (`check` fails above).
- `path`: `M x y l dx dy dx dy ... z` per ring, first point absolute and the rest relative, integers in units of 0,01 km, y down, rings drawn with the
  even-odd rule (holes are rings). Several rings = islands or separate parts. Drawn with `new Path2D(path)`; the first ring is the biggest.
- Projection: the same as the map shapes of `simple.json` (`MapProjection`: main Albers 36/44 and Canarias in its own Albers inset, from
  `projection.json`), but in km and without the scale to 1000 units. Both are equal-area, so lengths are exact to about 1 % and the scale bar of the card
  is in real km. Source rings: GISCO LAU 2024 at 1:1 million. Simplified with Douglas-Peucker at 2 units (20 m), which removes about 1.5 % of the
  points: the source is already generalised, so the outline keeps its detail. Secondary rings under 0,005 km2 are dropped.
- `km2`: the area of the municipality, not computed from the outline: `land_km2` of `counties.json` (the figure the density uses; it is the GISCO
  `AREA_KM2` rounded to 1 decimal, not an official IGN or INE area), and the GISCO `AREA_KM2` for the 2 municipalities without it. The card prints it with
  1 decimal (the source has no more; two decimals would be false precision), and 2 decimals below 0.1 km2 (46117 Emperador 0.04, 46152 Llocnou de la Corona 0.02: no land_km2, GISCO AREA_KM2 with 2 decimals), so no card says 0,0. The area of the outline (equal-area projection, whole geometry) is within 10 %
  of it for all municipalities of 5 km2 or more but one; for the very small ones the 1:1 million outline is too coarse, which is why the card prints the
  GISCO figure.
- `notice`: "Límites municipales: Eurostat GISCO, LAU 2024 1:1 millón, © EuroGeographics (uso no comercial); fuera de la licencia MIT de este proyecto." The files
  derive from GISCO: non-commercial use, with that notice visible (the card prints it in its footer line and the page in "Fuentes y licencias"), outside the MIT licence.
- `check` (`check_silueta`): valid JSON, notice and `unit_km`, under 200 kB, one entry for every municipality of `counties.json` in the file of its
  province, path format, and the outline area within 10 % of the official one for the municipalities of 5 km2 or more.
- `irpf_more`: panel lines under `income` (the INE income per person), not indicators: `{"year": 2024, "keys", "by_code", "nation", "outside_map"}`. Statistics of the **IRPF returns** of the fiscal year 2024 (Agencia Tributaria). `keys` = `["declarations", "gross", "net"]`; `by_code["<INE code>"]` = `[declarations, gross, net]`, whole numbers: the number of returns and the **mean gross income and mean disposable income PER RETURN**, in euros. It is per return, not per person and not per household: a joint return counts once and covers up to two taxpayers (the AEAT prints the number of taxpayers apart and says the mean "can not be read as individual income nor as household income"). Gross income is every income before reductions, allowances and deductible expenses, exempt income included; disposable income is the gross one minus the tax and the worker's social contributions. **Only the 2,911 municipalities of more than 1,000 inhabitants of the common tax territory have an entry** (the AEAT's own list): the others have none and the card says "sin dato en esta estadística", never 0; País Vasco and Navarra (own tax authority) are not in the statistic at all, and the card says so for them. Keyed by code and not one value per `munis.rows` row because only about 2,900 of 8,132 municipalities have it and the file is capped at 1 MB. `nation` = `{"declarations", "gross", "net"}`: the AEAT's own "Total" (24.6 million returns, 33,239 and 26,616 euros), the common territory without País Vasco and Navarra. `outside_map` = codes of the AEAT list the map does not have (0). Source `aeat_irpf`, see "IRPF by municipality (AEAT)". Shown under the income card in `municipio.html` and, with the date of the exercise, in the strip "Lo que ha cambiado" (only for municipalities with an entry); the front-page panel and the map (`web/home/`) do not draw it.

### elecciones.json

Municipal elections of 28 May 2023 and 26 May 2019 in every municipality: parties, votes, seats and turnout only. Produced by
`pipeline/build/elecciones.py` (REQUIRES the interim `interior_municipales`, from `pipeline/sources/interior_municipales.py`); run
`uv run python -m pipeline build elecciones`. About 3.3 MB (`check` fails above 6.0 MB). Source: Ministerio del Interior,
"Resultados Electorales" (datos abiertos, datos.gob.es), CC BY 4.0; attribution "Origen de los datos: Ministerio del Interior" with
the date of the file. NEVER names of candidates or persons (see "People" below).

- `meta`: `{"source", "url", "license", "attribution", "file_date", "elections", "list_columns", "notes", "party_rules"}`.
  `file_date` is the `Last-Modified` date of the two workbooks (`"2026-06-26"`); `attribution` carries it
  (`"Origen de los datos: Ministerio del Interior. Fichero de 26-06-2026."`); `elections` is `[{"id": "2023", "date": "2023-05-28"},
  {"id": "2019", "date": "2019-05-26"}]`; `list_columns` is `["party", "acronym", "votes", "seats"]`; `notes` (Spanish, for the
  UI): the CERA vote (residents abroad, counted by province) is NOT included; "lista más votada" is not necessarily the mayor's
  party; in towns of up to 250 inhabitants (open lists) the votes by list may not add up to the valid votes; candidatures change
  between elections, so 2019 and 2023 are not exactly comparable; municipalities with no vote have no data; a few tiny towns show
  more votantes than electores (their `part` is `null`). `party_rules` is `[{"key", "rule", "provinces"?}]`, one entry per grouping rule in the
  order they are applied (`provinces` = the 2-digit INE province codes where the rule applies; absent = everywhere), then `otros`.
  The regional rules are guarded by province: `compromis` (03, 12, 46, also the brand "Compromís Municipal"; never "Compromiso"),
  `junts` and the "Acord Municipal" of `erc` (08, 17, 25, 43), the PSC / "Candidatura de Progrés" of `psoe` (08, 17, 25, 43), `cc`, `upn`,
  `par`, `cha`, `prc`, `upl`, `existe`. `sumar` is by the name of the list, never by an acronym alone.
- `parties`: `{key: {"label", "color", "note"?}}` in a fixed order: `pp`, `psoe` (PSOE and its federations: PSC, PSE-EE, PSN, PSIB, PSdeG,
  PSOE-A), `vox`, `sumar` (the Sumar / Podemos / Izquierda Unida family and their confluences: Más Madrid, Comuns, Alianza Verde,
  Equo, Elkarrekin Podemos, Con Andalucía; has a `note`: one key because the brands change by town and cannot be separated reliably),
  `erc` (also the local brand "Acord Municipal"), `junts` (also the local brand "Compromís Municipal"), `pnv`, `ehbildu`, `bng`, `cc`,
  `upn`, `cs`, `compromis`, `par`, `cha`, `prc`, `upl`, `existe` (Teruel/Aragón Existe), `local` (lists that say they are a group of
  voters, independent, of neighbours, a platform, an association, and the independent persons), `otros` (anything else, grey).
  `color` is `#rrggbb`. A list that no rule matches is `otros`, never guessed (Navarra Suma 2019 stays there).
- `munis`: `{INE code: {"2023": entry, "2019": entry}}`, 5-digit INE code strings that all exist in `simple.json` (the same
  codes: Interior's province and municipality codes padded to 2 + 3 digits; every municipality of the workbooks matched,
  none merged or renamed). An election key is absent for a municipality without data in the file (45 in 2023: 38 in Navarra,
  4 in Burgos and one each in Segovia, Teruel and Bizkaia; 11 in 2019: 10 in Navarra and one in Bizkaia). The file does not say
  why (towns that held no vote, such as "concejo abierto"); the pipeline does not guess. Entry:
  `{"electores", "votantes", "part", "validos", "blancos", "nulos", "concejales", "win", "lists"}`. `part` = votantes over electores in %
  with 1 decimal (`null` when electores is 0 or votantes is above electores); `concejales` = sum of the seats of all the lists;
  `win` = party key of the list with the most votes (`null` if no list got a vote; not necessarily the mayor's party);
  `lists` = `[[party key, acronym as published (cut at 40 characters), votes, seats], ...]`, the top 8 by votes in 2023 and the top 5 in
  2019. All counts are integers and a missing number is `null`, never 0.
- Source workbooks: both are long format (a row per metric). "Elecciones-a-municipios-de-mas-de-250-hab.xlsx" in fact holds EVERY
  municipality (8,087 in 2023, with `Electores`, `Votantes`, `Votos Válidos`, `Votos en blanco`, `Votos nulos` and a row per list
  with `Resultados` and `Concejales`), so it is the base. "...-hasta-250-hab.xlsx" has a row per CANDIDATE (open lists) and only
  fills a municipality that the first one lacks (none in 2023 or 2019); the pipeline never uses its votes per candidate.
- People: independent candidates appear as a "list" named after the person (in both workbooks). Those lists are replaced by one list
  "Candidaturas independientes" with the votes and seats added (key `local`, acronym "Independientes"): recognised by the name of
  the candidates of the same town (small-town workbook): a list is a person only when its name equals or sits inside a candidate
  name of that town, or when (in such a town) its name is exactly 2 to 4 letter-only words with no party or group word and an
  acronym that is the initials of the words (up to 1,500 votes). Towns without candidate names keep every list as published; a
  party, a group of voters or a platform is never relabelled and distinct lists are never merged. `check` fails if an acronym
  looks like a person: Title Case words, or UPPER CASE words that start with a common given name ("JUAN FICTICIO PRUEBA").
- Interim `interior_municipales`: `{"elections", "files_last_modified", "munis": {"2023" | "2019": {INE: {"electores", "votantes", "validos",
  "blancos", "nulos", "lists": [[name, acronym, votes, seats]]}}}, "unmatched", "no_data", "filled_from"}`. `unmatched` lists the Interior
  codes that are not in `gisco_lau` (empty). TLS: `descargas.interior.gob.es` sends an incomplete chain; the download keeps full
  verification and adds `pipeline/certs/fnmt_ac_componentes.pem` (the FNMT "AC Componentes Informáticos" intermediate, fetched from the
  AIA "CA Issuers" URL of the leaf certificate, SHA-256 F0:38:42:1F:07:F2:0D:63:A2:0D:36:91:E5:A1:78:AB:84:59:EB:E5:70:C1:64:7B:76:90:55:4E:F2:38:76:AB)
  to the system CAs for that host only.
- `check` (builder check): size, at least 8,000 municipalities with 2023 data, `meta` present, every party key declared, 2023 turnout
  between 30 and 100 % (none above 100), national turnout 50 to 80 %, 2023 concejales between 60,000 and 70,000, no person-like
  acronym, `validos` never above `votantes`, every code in `simple.json`.

### elecciones_1979.json

Municipal election of 3 April 1979 in every municipality: parties, votes, seats and turnout only. A SEPARATE file from
`elecciones.json` (2019 and 2023, which it never reads or writes) with the same per-year entry, so a UI can add it by code and year
(`"1979"`). Produced by `pipeline/build/elecciones_1979.py` (REQUIRES the interims `interior_municipales_1979`, `mapspainhist_censos`,
`gisco_lau` and `simple.json`); run `uv run python -m pipeline build elecciones_1979`. About 1.5 MB (`check` fails above 4.0 MB). Source:
the same two Interior workbooks as 2019/2023 ("Resultados Electorales", CC BY 4.0, "Origen de los datos: Ministerio del Interior" with the
date of the file); the crosswalk of merged municipalities is Vall Prat (2026), mapSpainHist, CC BY 4.0 (credit in `meta.attribution`).
NEVER names of candidates or persons.

- `meta`: `{"source", "url", "license", "attribution", "file_date", "elections": [{"id": "1979", "date": "1979-04-03"}], "list_columns":
  ["party", "acronym", "votes", "seats"], "notes", "party_rules", "tie_rule", "coverage", "crosswalk", "unmatched", "sumados",
  "sumados_incompletos", "by_name", "totals", "crosswalk_source"}`. `party_rules` is `[{"key", "rule"}]` in the order applied, then
  `otros`. `totals` = `{key: {"votes", "seats", "won"}}` over the file (`won` = municipalities where the key is `win`).
  `coverage` = `{"workbook_more_than_250_municipalities": 7870, "workbook_up_to_250_municipalities": 1716, "in_both_workbooks": 1716,
  "only_in_up_to_250": 0, "municipalities_1979_in_the_files": 7870, "municipalities_1979_with_data", "municipalities_1979_without_data",
  "present_day_municipalities": 8132, "present_day_with_result", "present_day_breakdown", "same_code", "merged_since_1979",
  "matched_by_name", "unmatched", "ties", "lists_vs_valid", "provinces_with_gaps"}`. `present_day_breakdown` adds up to 8,132:
  `with_result`; `row_without_data` (the file has a row, with no list vote or seat and no valid votes; 94 of the 178 have electores above 0, 21,565 in all, with 0 votantes, and are not published); `existed_in_1981_no_row` (the file has no row:
  116 of the 178 are in Ávila, which has a row for only about half of its municipalities; the file does not say why);
  `created_later_with_parte_de`; `created_later_parent_without_result`; `no_information`. `provinces_with_gaps` = `{province: [municipalities
  with a figure in the 1981 census, of them with a 1979 result]}` for the provinces under 97 %.
- `parties`: `{key: {"label", "color", "note"?}}`: `ucd` (with Centristes de Catalunya), `psoe` (also PSC-PSOE; the PSOE histórico is `otros`),
  `pce` (PCE, PSUC and the federations PCPV, EPK, PCG, PCIB), `cd` (Coalición Democrática, Alianza Popular), `ciu`, `pnv`, `hb`, `psa`, `erc`,
  `ee`, `bng` (BNPG), `par`, `prc`, `upn`, `upc`, `ug`, `ort`, `pte` (PTE and its federations), `local` (independent groups, groups of voters,
  platforms and the independent persons), `otros` (anything else, never guessed). The keys are the 1979 ones, NOT those of `elecciones.json`.
  `color` is `#rrggbb`: a key that is the same party or the direct lineage of a key of `elecciones.json` has ITS colour (`psoe`, `pnv`, `erc`,
  `bng`, `par`, `prc`, `upn`, `local`, `otros`; lineage: `cd` = `pp`, `pce` = `sumar`, `hb` = `ehbildu`, `ciu` = `junts`, `ucd` = `cs`); the
  others (`psa`, `ee`, `upc`, `ug`, `ort`, `pte`) are new. The colours of `elecciones.json` are not changed.
- `munis`: `{INE code: {"1979": entry}}`, 5-digit codes of TODAY's municipalities (all in `simple.json`). Entry: `{"electores", "votantes",
  "part", "validos", "blancos", "nulos", "concejales", "win", "lists", "tie"?}`, as in `elecciones.json`, with two differences: `lists` holds
  ALL the lists with a vote or a seat (sorted by votes, seats, acronym), and `tie` exists only when needed. `win` = party key of the list with
  the most votes: "la lista más votada", NOT the mayor. Tie rule: if the top vote is shared by lists of different party keys, `win` is `null`
  and `tie` is the sorted keys; tied lists of the same key give that key; no vote, `null`. `part` = votantes over electores in % (1 decimal),
  `null` when electores is 0 or votantes is above electores (11 municipalities). Counts are integers; a missing number is `null`, never 0: the 8 Badajoz municipalities whose five counts (electores, votantes, validos, blancos, nulos) are all 0 in the file while their lists have votes (06078, 06079, 06080, 06081, 06091, 06108, 06111, 06115) have those five counts `null`.
- `parte_de`: `{code: parent code}` for the present-day municipalities created after 1979: the municipality they were part of in the census
  of 1981 (`mapspainhist_censos` `parents`), only when that municipality has a 1979 result and the code has none of its own. Nothing is split.
- Codes: Interior's code (province + municipality, padded) is INE's. (1) A current code is the same municipality (7,831). (2) A code that is not
  current and is in the crosswalk of mapSpainHist with at least 95 % of the polygon points (38 codes, e.g. 09364 Valle de Sedano -> 09905, the
  merged Oza-Cesuras 15902): its figures are ADDED to the present-day municipality (`meta.sumados` = `{code: [absorbed codes]}`; numbers added,
  lists of the same party key added, `local` and `otros` lists kept apart, `part` and `win` recomputed; the build checks that the votes of the lists
  and the valid votes are the sum of the components; `sumados_incompletos` = the sums where a component had no data: 09463, 37131). (3) A code that
  is not in the crosswalk (Robregordo, Interior 28913, INE 28126): the same exact name, unique in the province (`meta.by_name`). (4) Else
  `meta.unmatched` (0). Interior's names of the municipalities are not published; 75 differ from today's after ignoring accents, articles and bilingual forms, by spelling or a later rename
  (e.g. 24036 Candín, today Valle de Ancares): the code decides. One name of the file is wrong (19163, "Luzaga" twice; the code is Luzón).
- Electores and votantes are the file's, uncorrected. Compared with the population of the census of 1981 the electores of the same code are at a median of 0.82 and the outliers are source quirks or growth: 20080 Zumarraga has 82 electores and 8,452 votantes (its `part` is null), 24111 Pedrosa del Rey (merged into Riaño 24130) has 2,911 electores for 195 votantes, which pulls the turnout of Riaño down. `meta.coverage.turnout_below_35` counts the municipalities under 35 % (small towns with old electoral rolls) and `votantes_above_electores` lists the 11 with `part` null. Rows 19162 and 19163 are both named "Luzaga" in the file but are two municipalities (different figures, not a duplicate); 19163 is Luzón.
- Votes by list vs valid votes: `validos - blancos` is the votes to candidatures. The lists add up to it in 5,949 municipalities; in 1,615 they add
  up to less (open lists of the towns of up to 250 inhabitants) and in 97 to more (the source is inconsistent; the codes are in
  `meta.coverage.lists_vs_valid.above_codes`). They are published as Interior gives them. The CERA vote does not exist in the 1979 rows.
- Source interim `interior_municipales_1979`: `{"election", "files_last_modified", "munis": {code: {"name", "province", "electores", "votantes",
  "validos", "blancos", "nulos", "lists": [[name, acronym, votes, seats]]}}, "coverage", "person_rule", "unknown_descriptions"}`. It is the same
  two workbooks as `interior_municipales` (same sha256), only the rows of 1979-04-03; `pipeline/sources/interior_municipales_1979.py` reuses its
  parsers and its TLS handling. Interior publishes no checksum, so nothing is pinned by hash (the manifest has the sha256).
- People: the rule of 2019/2023 (a list is a person if its name sits inside a candidate name of the same town, or has the shape of one) was
  re-measured on 1979: of 19,358 lists it replaces none (0 in the 1,716 towns with a candidate file, 0 by shape in the other 6,154) and it has
  ONE false positive, the placeholder: in Escorca (07019) a candidate row has the party name "UNIÓN DE CENTRO DEMOCRÁTICO" as its "name", which
  would turn the UCD list into "independents". The 1979 source drops a candidate "name" that is also the list of 2 or more rows of the town
  (`person_rule` in the interim has the counts). Only the acronym field of a list is published, never its name, but Interior's acronym of a short list name can be "NAME - ACRONYM" (96 distinct labels have a " - ", e.g. "PSOE - PSC-PSOE", "FUERZA NUEVA - FN", "INDEPENDIENTES - INDEP/1", "SAN MARC - IND/1"): all 96 were read; they are parties, groups of voters, places and place names, none is a person. `check` reads the labels with the rule above.
- `check` (builder check): size, `meta` present and its coverage adds up to 8,132, no unmatched code, party keys and `#rrggbb` colours, the keys
  shared with `elecciones.json` have its colours, concejales = sum of the seats, lists sorted, votos válidos never above votantes, the lists vs valid
  votes numbers recomputed and equal to the meta (at least 70 % equal, at most 120 above), 24-28 million electores, turnout 55-70 %, 65,000-70,000
  concejales, `meta.totals` agree with the lists, `win` and `tie` agree with the votes, no person-like acronym (the rule of `elecciones.json`
  minus 21 reviewed Title Case abbreviations such as "Agr Elec"), no given name and surname in a label, privacy structure, no field other than the
  documented ones, every code in `simple.json`, every `parte_de` parent has a result.

### Rent index (IPVA)

Source `ine_ipva` (`pipeline/sources/ine_ipva.py`): INE Índice de Precios de Vivienda en Alquiler, annual, from tax data. Tables
59060 ("Índices por municipio", municipalities over 10,000 inhabitants, about 765, with the national row) and 59058 ("Índices
provinciales", building type Total only), bulk CSVs from `https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/<id>.csv`. Base 2015 = 100
(the index of 2015 is 100 in every national and provincial row), years 2011-2024; `Variación anual` is INE's annual change in %.
Interim `ine_ipva`: `{"base_year": "2015", "latest": "2024", "years", "national": {"index": {year: n}, "variation": {...}},
"provinces": {"28": {"index", "variation"}}, "municipalities": {ine: {"index": {year: n|null}, "variation": {...}}}, "coverage"}`;
a secret or missing value is `null`. `process` fails below 700 municipalities. Licence: INE reuse allowed, also commercial, citing
the source ("Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta
reutilización."). `check` verifies 700-800 municipalities with `rent_change`, all between -30 and +150 %, and a national value of
10-40 %. The year slider (`simple_series.json`) does not carry `rent_change` yet.

### Migration balance (EMCR)

Source `ine_balance` (`pipeline/sources/ine_balance.py`): INE Estadística de Migraciones y Cambios de Residencia, table 69767 ("Saldo
migratorio por municipios": Saldo total, Saldo exterior = with abroad, Saldo interior = with the rest of Spain), bulk CSV (about 23 MB) from
`https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/69767.csv`, read line by line, both sexes only, years 2021-2024. Interim `ine_balance`:
`{"years", "tables", "national": {kind: {year: n}}, "municipalities": {ine: {"total"|"foreign"|"interior": {year: n|null}}}, "coverage"}`;
a secret or missing value is `null`. `process` fails below 8,000 municipalities. National interior balance is 0 in every year. Licence: INE
reuse allowed, also commercial, citing the source. `check` verifies at least 8,000 municipalities with `interior_balance`, values between
-1,000 and 1,000, a national value of 0, province values that cancel out, and a national total balance of 5 to 25 per 1,000. The year
slider (`simple_series.json`) does not carry `interior_balance`.

### Census activity

Source `ine_employment` (`pipeline/sources/ine_employment.py`): INE Censo anual de población, relación con la actividad, tables 67078
(municipalities of 500 inhabitants or more, all ages: only sex Total and "16 y más años" are kept, about 158 MB) and 67080 (50 to 500
inhabitants, 16 or more, about 7.5 MB), bulk CSVs from `https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/<table>.csv`, read line by line,
year 2024. Interim `ine_employment`: `{"year", "tables", "municipalities": {ine: {"total", "employed", "unemployed", "inactive"}},
"coverage"}`; a secret or blank value is `null`. `process` fails below 7,000 municipalities. Municipalities under 50 inhabitants are not in
the tables (no data). Licence: INE reuse allowed, also commercial, citing the source. `check` verifies at least 7,000 municipalities with
`census_unemployment`, values between 0 and 100, a national value of 5 to 20 %, and an employment rate of 35 to 65 % on the same
municipalities. The year slider (`simple_series.json`) does not carry `census_unemployment`.

### Atlas de renta: Gini and sources of income

Sources `ine_gini` and `ine_income_sources` (`pipeline/sources/ine_atlas_extra.py`): INE Atlas de distribución de renta de los hogares, table
37677 (indicators "Índice de Gini" and "Distribución de la renta P80/P20", about 120 MB) and table 30825 ("Distribución por fuente de ingresos":
salario, pensiones, prestaciones por desempleo, otras prestaciones, otros ingresos, about 326 MB), bulk CSVs from
`https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/<table>.csv`, read line by line; only municipal rows (no district or section) of 2024. Interims:
`{"year", "tables", "municipalities": {ine: {"gini", "p80p20"} | {"salary", "pensions", "unemployment", "benefits", "other"}}, "coverage"}`;
a secret or blank value is `null`. In 2024 6,724 municipalities have a Gini and a P80/P20, 6,461 have all five sources (6,713 have salary and
other only). `process` fails below 6,000 municipalities. This Gini is the INE's own per-municipality figure: it is NOT a hexagon Gini lens
(see "lenses.json": a mean of Ginis is not a Gini), so province and nation values of `gini` are medians of the municipalities and say so.
Licence: INE reuse allowed, also commercial, citing the source. `check` verifies at least 6,000 municipalities for each indicator, plausible
ranges, that `gini_more` and `income_mix_more` (in `simple_more.json`) line up with the columns, and that the five sources add up to 100 %. The year slider
(`simple_series.json`) carries neither.

### Broadband coverage (SETELECO)

Source `setelec_cobertura` (`pipeline/sources/setelec_cobertura.py`): Ministerio para la Transformación Digital y de la Función Pública (Secretaría de Estado de Telecomunicaciones e Infraestructuras Digitales), "Cobertura de banda ancha fija y móvil 2021-2025" (workbook of about 6.5 MB, `Cobertura_BA_Espa%C3%B1a_2021-2025_MUN_PROV_CCAA_Nacional_datosgob_DEF.xlsx` on digital.gob.es; the older 2013-2020 file is listed in datos.gob.es, `e05251701`). Latest year with a municipal detail: June 2025. Read with the stdlib xlsx reader of `ine_sections`. Sheets used: `Municipio_%hogar` (8,132 municipalities, the same codes as the map), `Provincia_%hogar` (52) and `Nacional_%hogar`; the "%viviendas" sheets (dwellings of the Catastro of January 2024) are NOT used. Columns kept for June 2025: `FTTH` and `Cob. 100Mbps condiciones máxima demanda` (a % of households) and `5G` (a % of the population: the 4G and 5G cells are identical in the households and dwellings sheets, and the ministry's national 5G figure is reproduced to nine digits only when the municipalities are weighted by `Habitantes`); the headers are validated and `process` fails if one changes. A value a hair above 1 (up to 1.00000002) is clamped to 100 %; a blank is `null`. Interim `setelec_cobertura`: `{"year", "month", "denominator": {key: "households" | "population"}, "file_date" (date the workbook was saved), "municipalities": {ine: {"population", "households", "fiber", "mbps100", "g5"}}, "provinces": {code: {...}}, "nation": {...}, "coverage"}`; percentages 0-100, 1 decimal. `process` also fails when the ministry's national figure is more than 0.1 points away from the mean of the municipalities weighted by the key's own denominator (measured: 0.06 at most, the values being rounded to 1 decimal). Licence: reuse allowed, also commercial, citing the origin ("Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública"); `simple.json` `meta.sources` carries it. Coverage is what the operators declare they can serve (parcel layer), not how many households have a contract. `check` verifies at least 8,000 municipalities for each key, values between 0 and 100 %, and a national value between 80 and 100 %.

### Affiliates (Seguridad Social)

Source `ss_afiliados` (`pipeline/sources/ss_afiliados.py`): Seguridad Social (Ministerio de Inclusión, Seguridad Social y Migraciones), statistics "Afiliaciones en alta laboral", "Afiliación último día del mes", "Información desagregada a nivel Municipal", "Total Afiliados por Régimen" (one XLSX of about 0.5 MB a month, published about 10 days after the month ends; page on seg-social.es, file at `/descarga/es/Muni<MMYY>`). The source reads the newest row of the page's table (latest month: October 2026, published 13-11-2026) and caches `data/raw/ss_afiliados/afiliados_municipios_<YYYYMM>.xlsx`. Sheet `ParaExportar`: a row per municipality (INE code + name; 8,125) with the workers in six regimes (Reg. General, R. G.-S.E. Agrario, R. G.-S.E. Hogar, R. E. del Mar, R. E. de Trabajadores Autónomos, R. E. de la Minería del Carbón) and the total; per province a `NO DISTRIBUIDOS` row (includes the non-professional carers) and a `PROVINCIAL` row; a `NACIONAL` row. The header and the `FECHA DE DATOS` line are validated. Rules: a cell `<5` is "no figure" (`None`), never 0; a total `>=1.014` is a lower bound (the dot is the thousands separator) and counts each hidden cell as 1; any other total is exact. `process` fails unless every municipal total is the cells with a figure plus 1 per hidden cell, the provincial rows add up to the national one, and each province's municipalities plus its undistributed row are not above the provincial row nor below it by more than 3 per hidden cell. The file gives no statement on whether the municipality is the workplace or the residence: the contract above never assumes either. Licence: reuse allowed, also commercial, if the source is cited, the date of the last update is given and the content is not altered (aviso legal of seg-social.es); the credit with the file's save date goes into `simple.json` `meta.sources`. Interim `ss_afiliados`: `{"year", "month", "file_date", "municipalities": {ine: {"name", "total", "exact", "general", "agrarian", "household", "sea", "self", "coal"}}, "undistributed": {province: {...}}, "provincial": {province: {...}}, "nation", "coverage"}`.

### IRPF by municipality (AEAT)

Source `aeat_irpf` (`pipeline/sources/aeat_irpf.py`): Agencia Tributaria, "Estadística de los declarantes del IRPF por municipios", fiscal year 2024 (published in September 2026; next: September 2027, data of 2025). **There is no single file with the municipal means**: the AEAT prints them only in web pages (about 2,900 hashed URLs). What it does publish as official XLSX (and we read) are the 17 annexes "Datos estadísticos base" (`irpfmunicipios_ccaa/2024/docs/irpf_municipios_ccaa/2024/irpf_municipios_ccaa-2024_<CCAA>.xlsx`, about 0.8 to 3.4 MB each, one per community of the common tax territory), with every municipality and its code: sheet `1.1` has "Número total declaraciones" and sheet `1.4` the amounts of "RENTA BRUTA" and "RENTA DISPONIBLE" and of the seven components. The mean is the AEAT's own definition, the amount divided by the number of **returns**, to the euro; the figure is the same as the one the AEAT prints: 60 municipalities taken at random plus Sevilla, Madrid, Barcelona, Albacete, Ceuta and Bilbao (65 pages, Bilbao has none) were compared once, by hand, with their AEAT pages (0 differences; `process` does not repeat that comparison), and `process` itself proves that the seven components add up to the gross income in every municipality, that every province row is the sum of its municipalities, and that the sum of the annexes against the "Total" page (24,628,279 returns, 7,604 municipalities, means 33,239 / 26,616) gives the same national means. The annexes are read with the stdlib xlsx reader of `ine_sections`, which now also reads inline strings (these files have no `sharedStrings.xml`).

The list of the municipalities of more than 1,000 inhabitants (the only ones the AEAT publishes) comes from its 24 letter pages ("Detalle de los municipios con más de 1.000 habitantes", menu items "Name-INE code"), cached as `data/raw/aeat_irpf/letra_<L>.html` with the "Total" page (`total.html`). The annexes also hold the small municipalities; we do not show them. Rules found in the files: statistical secrecy is `S.E.` (None, never 0); the municipalities merged long ago sit under the code of the surviving one in separate rows with names in capitals (`IRIEPAL` under Guadalajara) and the AEAT's figure of the survivor adds them up; when one of those rows is `S.E.` the total cannot be rebuilt, so for the 10 such municipalities of more than 1,000 inhabitants (Cuenca, Sigüenza, Molina de Aragón, Brihuega and others) the source reads the AEAT page of the municipality (`municipio_<code>.html`, only those); Ceuta and Melilla are `55001` and `56001` in the annexes and `51001` and `52001` in the web list and the map. The "Total" page counts 7,604 municipalities and the annexes have 7,603 codes (the AEAT does not say which). Licence: reuse allowed, commercial too, if the source is cited, the date of the last update is given and the content is not distorted ("Utilización de la información contenida en la web de la Agencia Tributaria", aviso legal of the sede); the credit in `simple.json` `meta.sources` has the dates (annexes 17-09-2026, pages 09-10-2026). Only aggregates of a municipality; nothing about people.

### Companies (DIRCE)

Source `ine_dirce` (`pipeline/sources/ine_dirce.py`): INE Directorio Central de Empresas, table 4721 (companies by municipality and CNAE
group, about 104 MB), bulk CSV from `https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/4721.csv`, read line by line, year 2025 (stock on 1 January).
Only the rows Total, Industria, F Construcción and Comercio, transporte y hostelería are kept. Interim `ine_dirce`: `{"year", "tables",
"municipalities": {ine: {"total", "industry", "construction", "commerce"}}, "official": {"national", "provinces"}, "extra_codes", "coverage"}`;
a blank, `""` or `.` cell is `null` (sin dato), never 0. `.` is INE statistical secrecy; `""` in a group row mostly means no breakdown is offered (INE methodology: "para municipios menores de 1.000 habitantes, se ofrece solamente el número total de empresas activas"). `process` fails below 6,000 municipalities with a total.
Where a company is counted (INE DIRCE methodology, t3730200, 3.6.3): by the postal address of its head office (sede social), not by where its
local units are, so a company with shops or plants in several towns counts once, in the town of its head office. The Total covers all
activities except agriculture and fishing, the administrative services of the Administration, owners' associations and domestic service.
The file has 8,136 codes: 5 are old codes of merged municipalities (15026 Cesuras, 15063 Oza dos Ríos, 17122 Palmerola, 36011 Cerdedo,
36012 Cotobade), all empty and not in the map, so the build drops them and prints the count; 22247 Viacamp y Litera is in the map but not in
the file. 6,925 municipalities have a total (the INE publishes none below 4 companies); their sum is 3,308,949 of the national 3,310,824.
Licence: INE reuse allowed, also commercial, citing the source. `check` verifies at least 6,000 municipalities with `companies`, a national
value of 40 to 100 per 1,000, shares between 0 and 100 that line up with the rows, and the 5 dropped codes. The year slider
(`simple_series.json`) does not carry `companies`.

### simple_series.json (lazy)

Yearly series for the front page year slider, from `pipeline/build/simple_series.py` (REQUIRES `ine_series`, `gisco_lau`,
`counties.json`, `simple.json`); run `uv run python -m pipeline build simple_series`. About 1.5 MB (`check` fails above 2.0 MB);
loaded lazily. Income stays in `simple.json` `series`. Source: INE Atlas de distribución de renta de los hogares (table 30832),
so the years are the Atlas years (2015-2024).

- `years`: ascending integers (`[2015, ..., 2024]`).
- `keys`: `["age_mean", "elderly", "household", "density"]`, the same keys as the `simple.json` indicators.
- `munis`: `{code: [series per key, in the order of keys]}`, one entry per municipality of `simple.json`; each series has one value
  per year, `null` for a gap (never 0). `age_mean` = Atlas "Edad media" (years), `elderly` = "Porcentaje de población de 65 y más
  años" (0-100), `household` = "Tamaño medio del hogar" (persons), `density` = Atlas population of that year / municipal area in
  km2 (the area simple.json uses: `land_km2` of counties.json, else GISCO), integer. 
- `indicators`: `{key: {"nation": [...], "provinces": {code: [...]}}}`, same length as `years`. Density = total Atlas population
  over the FULL area of all the municipalities of the province or nation, also in years where small municipalities have no Atlas
  value (2015-2019 lack about 1,400 of them; dropping their area would inflate density by ~7 % and make a false step at 2020).
  The two municipalities merged into 36902 (36011, 36012, 2015 only, not in `simple.json`) add their people to Pontevedra and
  the nation. Age, elderly and household = population-weighted means, CHAIN-LINKED from the last year backwards: the last year
  is the full mean, each earlier year = the next year's value + the change of the mean over the municipalities that have a
  value in both years. So the 2020 coverage change (small, old municipalities enter) does not read as ageing. Weights of the
  last year = `simple.json` population when the snapshot has the same year (age, elderly, household: Atlas 2024), so the right
  end equals the `simple.json` province and nation values (`check` verifies it); earlier years use the Atlas population.
  age, elderly and household are rounded to 2 decimals like the snapshot, density to an integer. Municipality series are the raw
  Atlas values (no chaining).
- `meta`: `{"sources", "snapshot", "built"}`. `snapshot[key]` = `{"year", "source"}` of the LATEST value in `simple.json` for that
  indicator. IMPORTANT: it can come from another source or year than the last year of the series (the snapshot of age is the
  Atlas 2024 today, but a Census value of 2026 may replace it), so the UI shows the series years and, at the right end, the
  snapshot with its own source, and names the source per year in the caption.

### citizens.json (lazy)

Per city (and nation), three **separate** distributions of residents, built by `pipeline/build/explorer.py` from the INE
municipal data summed over the member municipalities. Each has its own base: `age` and `nationality` over all residents,
`education` over residents aged 15 or more. Members without data are left out of that distribution and the number of
municipalities used is in `coverage` (education exists for about half of the municipalities: the larger ones). No
occupations.

```jsonc
{
  "version": 1, "vintage": "INE, Censo anual de población 2024", "year": 2024, "sources": ["ine"],
  "figures": {"age": 10, "education": 10, "nationality": 10},        // icons per distribution (largest remainder)
  "rows": {"age": "Habitantes por edad", "education": "...", "nationality": "..."},
  "bases": {"age": "Habitantes", "education": "Habitantes de 15 años o más", "nationality": "Habitantes"},
  "groups": {"age": [{"key": "under65", "label": "Menores de 65 años", "icon": "c-midlife"}, {"key": "elder", ...}],
             "education": [{"key": "other"}, {"key": "higher"}], "nationality": [{"key": "spanish"}, {"key": "foreign"}]},
  "rule": {"text": "..."}, "attribution": [...],
  "national": { /* a row */ },
  "cities": {"ES001F": { /* a row */ }}
}
// a row: each distribution is null when no member has data
{"age": {"base": "Habitantes", "total": 3500000, "counts": {"under65": 2800000, "elder": 700000},
         "shares": {"under65": 0.8, "elder": 0.2}, "figures": {"under65": 8, "elder": 2},
         "coverage": [240, 240], "mean": 43.9},      // coverage = [municipalities with data, members]; mean = mean age weighted by population
 "education": {...}, "nationality": {...}, "specialists": [], "reliable": true}
```

`counts` add up to `total` and `shares` to 1 exactly (the second share is 1 minus the first). `age.under65` / `elder` come
from the 65+ share times population; `nationality` from the Spanish-nationality share times population (foreign
nationality, not foreign birth); `education.higher` from residents 15+ with higher education. `specialists` is always empty.

### districts.json (lazy)

Sector specialisations of each city, as strategy-game districts named by CNAE section (no game's district names), built
by `pipeline/build/explorer.py`. The jobs are **residents' jobs by place of residence** (Censo anual de población 2024),
not where the firms are. Location quotient LQ = (city jobs in the section / city jobs in all sections) / (the same
for Spain).

```jsonc
{
  "version": 1, "vintage": "INE, Censo anual de población 2024", "year": 2024, "sources": ["ine_jobs", "auf"],
  "note": "Especialización de la población ocupada según dónde vive (...): cociente de localización frente a España. No mide dónde están las empresas.",
  "rule": {"min_lq": 1.25, "min_jobs": 1000, "min_share": 0.01, "max_per_city": 5, "excluded": ["T", "U"], "text": "..."},
  "catalog": [{"id": "a", "name": "Agricultura, ganadería y pesca", "icon": "i-agriculture", "color": "#7fbf3f",
               "sections": ["A"], "sub": {}, "badge": {"id": "a", "label": "Ciudad agraria", "labels": {}},
               "description": "...", "caveat": null}],        // one entry per section id "a".."s" (not t, u); icon = "i-" + web/js/industry.js iconKey
  "industries": {"a": {"title": "Agricultura, ganadería y pesca", "us_emp": null, "emp": 829713}},
  "national": {"emp": 21000000, "avg_pay": null},
  "cities": {"ES001F": {"emp": 3387488,                       // city jobs over all sections
                        "districts": [{"id": "j", "lq": 2.08, "emp": 242273, "share": 0.0715, "strength": 125000,
                                       "via": "broad", "sub": null, "lower_bound": false, "suppressed": 0}],
                        "badge": {"id": "j", "label": "Ciudad digital", "district": "j", "basis": "census", "text": "..."} | null}},
  "attribution": [...]
}
```

* **Rule**: a section (not T or U) appears when LQ >= 1.25 and it has at least 1,000 jobs or 1 % of the city's jobs;
  `strength` = jobs - jobs / LQ; sorted by strength, up to 5; an empty `districts` list is allowed.
* **Badge** = the top specialisation (its id is also `district`), or `null` when the city has none. `basis` is always
  `census`. `sub`, `lower_bound` and `suppressed` are kept for the web code but are always `null` / `false` / `0`.

### infrastructure.json (eager)

Tile improvements: roads and rail rasterised onto hex links (no polylines), plus ports and airports as sites. Built by
`pipeline/build/infrastructure.py` from `natural_earth_roads` (NE 1:10m roads + railroads, pinned v5.1.2), `usace_ports`
and `faa_airports` (both in `pipeline/sources/transport_hubs.py`). About 200 kB.

```jsonc
{
  "version": 1,
  "vintage": {"roads": "Natural Earth v5.1.2 (1:10m)", "rail": "…", "ports": "USACE principal ports, CY2023 tonnage",
              "airports": "FAA CY2025 enplanements, CY2025 all-cargo"},
  "sources": ["natural_earth_roads", "usace_ports", "faa_airports"],
  "rules": {"roads": "…", "rail": "…", "ports": "…", "airports": "…"},   // selection rules, quotable in the UI
  "road_classes": [{"id": "interstate", "name": "Interstate"}, {"id": "major", "name": "Major highway"}],
  "rail_tiers": [{"id": "main", "name": "Main line"}, {"id": "secondary", "name": "Secondary line"}],
  "hubs": {"L": "Large hub", "M": "Medium hub", "S": "Small hub", "N": "Nonhub primary"},
  "roads": [[3721, 3722, 0, "I-95"]],   // [cell a, cell b, class index, route name or null]; a < b, neighbours, unique pair
  "rail": [[3721, 3845, 0]],            // [a, b, tier index]; a < b, neighbours, unique pair
  "ports": [{"id": "2031", "name": "Houston Port Authority", "type": "coastal|great_lakes|inland", "rank": 1,
             "tons": 309531236, "domestic": …, "foreign": …, "imports": …, "exports": …, "year": 2023,   // short tons
             "x": …, "y": …, "cell": 9123, "county": "48201", "cbsa": "26420", "state": "TX"}],     // sorted by rank
  "airports": [{"id": "ATL", "name": "Hartsfield/Jackson Atlanta International", "city": "Atlanta", "hub": "L|M|S|N|null",
                "enplanements": 51459786, "enplanements_prev": 52511402, "cargo_lbs": 2864017498 | null, "year": 2025,
                "x": …, "y": …, "cell": …, "county": …, "cbsa": …, "state": "GA"}]   // sorted by enplanements, desc
}
```

* **Links** join **neighbouring** cells, at least one end on US land (`owner >= 0`) and neither end foreign land
  (`owner == -2`). Each line is sampled every 4 km, gaps are filled by a hex line walk, and a cell the line only clips
  at a corner is dropped (so a road along a row boundary does not zigzag). A pair appears once, with its best class
  (an Interstate link is never also a major link). Rail samples inside Canada or Mexico are dropped.
* **Road classes**: 0 = every NE road with `level == "Interstate"`; 1 = other roads at NE scale rank ≤ 6 plus
  expressways typed "Major Highway"/"Beltway". Route names: `I-95`, `US 101`, or the NE name for state roads; where
  several routes share a link the lowest number wins. **Rail tiers**: 0 = NE scale rank ≤ 5, 1 = 6–7.
  Natural Earth road and rail work is map art, not statistics (older alignment, about half the real rail network).
* **Ports**: USACE principal ports in the lower 48 (port-area centroid; long river ports are approximate). **Airports**:
  every primary airport (`hub` L/M/S/N) plus every airport in FAA's all-cargo table (`hub` null if not primary),
  placed by FAA id with the NASR airport master. `enplanements` null when the airport is only in the cargo table;
  `cargo_lbs` (all-cargo landed weight) null when it is not in the cargo table (not zero cargo).
* A site's `cell` is the US land cell at its point, else the nearest within 2 hexes; `x`/`y` stay the true position (a
  port's may be on water). `county`/`cbsa` come from that cell's centre county (OMB delineation, cities.json ids only).
  Tons and pounds are as published (short tons, landed lbs).

### trade.json (eager)

Freight "trade routes" between FAF5 zones (`faf5`), domestic flows only (`trade_type` 1), newest FAF year. Built by
`pipeline/build/trade.py` (after infrastructure, whose road links the drawn paths follow). About 70 kB.

```jsonc
{
  "version": 1, "vintage": "FAF5.7.1, 2024", "year": 2024, "sources": ["faf5"],
  "rule": "The 40 largest domestic freight flows by value between FAF zones in different states …",   // quote in the UI
  "path_note": "FAF gives a shipment's start and end zones, not its route: …",                          // quote in the UI
  "units": {"value_musd": "million current US dollars", "tons_k": "thousand short tons", "tmiles_m": "million ton-miles"},
  "modes": [{"id": "truck", "name": "Truck"}, {"id": "rail", …}, {"id": "water"}, {"id": "air"}, {"id": "multiple"},
            {"id": "pipeline"}, {"id": "other"}],                  // FAF dms_mode 1..7, in this order
  "commodities": {"43": "Mixed freight"},                          // SCTG2 code → FAF's short name (codes used below)
  "national_musd": {"domestic": 19788731.6, "import": 3134841.1, "export": 2045950.5},   // all zones incl. AK and HI
  "zones": [{"id": "092", "faf": ["092", "341", "363", "423"], "name": "New York-Newark, NY-NJ-CT-PA", "short": "New York",
             "kind": "metro|rest_of_state", "states": ["CT", "NJ", "NY", "PA"], "cities": ["35620", "…"],   // population order
             "counties": 30,                                          // member counties on the map
             "anchor": {"cell": 3845, "x": …, "y": …, "city": "35620" | null} | null,
             "partners": [["251", 61923.5, "truck"]],                // top 5 partner zones, any state: [zone, value_musd, top mode]
             "totals_musd": {"within": …, "other_zones": …, "import": …, "export": …}}],   // sorted by id
  "routes": [{"a": "092", "b": "251", "rank": 1, "value_musd": 61923.5, "tons_k": 15089.1, "tmiles_m": 3471.2,
              "modes": {"truck": 0.7268, "rail": 0.01, "...": 0}, "top_mode": "truck", "top_commodity": "43",
              "dist_km": 306, "path": [3845, 3846, "…"]}]           // rank order (value, desc)
}
```

* **Zones**: Alaska and Hawaii are dropped (115 zones remain). The parts of one CFS area split by a state line
  (same CSA/CBSA code) are **merged** into one zone: `id` = its lowest FAF code, `faf` lists the parts. Member counties
  come from the 2023 OMB delineation (CSA or CBSA code within the part's state; Knoxville's 2017 CSA 314 is today's 315);
  a rest-of-state zone holds the state's other counties. Each cities.json city joins the zone holding most of its
  member counties. `anchor` = the biggest city's banner cell, or (no city) the land cell nearest the middle of the
  zone's cells; `null` only if neither exists.
* **Routes**: only flows between FAF parts in **different states** count, the two zones may share no state, and their
  anchors must be ≥ 250 km apart; both directions are summed; the 40 largest by value are kept. `modes` are value
  shares (sum to 1). `top_commodity` is the largest SCTG2 by value among each part pair's top 5. `path` is a chain of
  neighbouring cells from `a`'s anchor to `b`'s along the cheapest road links (Interstate < major < rail < cross-country
  < water steps): a drawing aid, not data (FAF assigns no route).
* Values are FAF model estimates in **million current dollars** (`value_musd`) and **thousand short tons** (`tons_k`), as
  FAF publishes them; say so in the UI. Pipeline-dominated routes (crude, gas) are real and should get their own style.

### military.json (eager)

Built by `pipeline/build/military.py` from `mirta` (`sources/mirta.py`), `dmdc_personnel` (`sources/dmdc.py`),
`oldcc_spending` (`sources/oldcc.py`) and `acs_5yr`. About 280 kB (mostly installations).

```jsonc
{
  "version": 1,
  "vintage": {"installations": "DoD MIRTA FY2025 (layer edited …)", "personnel": "DMDC, as of September 30, 2026",
              "spending": "OLDCC FY2024", "acs": "ACS 2024 5-year"},
  "sources": ["mirta", "dmdc_personnel", "oldcc_spending", "acs_5yr"],
  "rule": "A metro gets an Encampment when …",           // the Encampment rule, quotable as is
  "rules": {"tier": "…", "ranges": "…", "encampment": "…", "installations": "…",   // every selection rule as text
            "names": "…"},                       // the 2025 Army renames applied to MIRTA names, with the source URL
  "flagships": ["Naval Station Norfolk", …],             // the curated flagship list (names as in MIRTA)
  "caveats": "…",                                         // show where installation/personnel numbers appear
  "components": [{"id": "army", "name": "Army", "codes": ["usa"]}, {"id": "navy"}, {"id": "air_force"}, {"id": "marines"},
                 {"id": "army_reserve"}, {"id": "navy_reserve"}, {"id": "air_force_reserve"}, {"id": "marine_reserve"},
                 {"id": "army_guard"}, {"id": "air_guard"}, {"id": "other"}],   // Space Force sites are filed as air_force
  "installations": [{"id": "fort-bragg-usa", "name": "Fort Bragg", "component": "army", "joint": false,
                     "name_mirta": "Fort Cavazos",          // optional: only when `name` differs (see rules.names);
                                                           // ids keep the MIRTA spelling (fort-cavazos-usa = Fort Hood)
                     "status": "act|semi|care",           // closed (clsd) and excess (excs) sites are left out
                     "tier": "major|base|site",            // rules.tier: by boundary area / component, never headcount
                     "curated": false,                     // true: a flagship base made 'major' by the published list
                     "area_km2": 628.4 | null,             // null: MIRTA has no boundary for the site (incl. folded parts)
                     "parts": ["NNSY St Helena", …],       // optional: small parcels folded into this installation
                     "components": ["air_force", "marines"],   // optional: when the folded parts span components
                     "cells": [..] | null,                 // hexes whose centre the boundary covers (boundaries >= 200 km²)
                     "x": …, "y": …, "cell": …, "county": "37051" | null, "cbsa": "22180" | null,
                     "state": "NC",                        // where the point lies (county, else hex owner)
                     "state_filed": "NC"}],                // the state MIRTA files it under (UTTR: NV)
                                                           // sorted major → base → site, then by area
  "ranges": [{"id": "nevada-test-and-training-range-usaf", "name": "Nevada Test and Training Range",
              "component": "air_force", "area_km2": 11702.8, "cells": [..],   // never empty (see rules.ranges)
              "state": "NV",                  // its installation's point state when mapped (Fort Bliss: TX), else hex_state
              "hex_state": "NV",              // the state holding most of its hexes (Fort Bliss: NM)
              "installation": "…" | null, "name_mirta": "…",   // name_mirta optional, as for installations
              "components": ["air_force", "marines"]}],   // optional; the 30 largest boundaries: restricted ground
  "states": {"NC": {                                       // postal abbr; 50 states, DC and PR (no data → null)
    "personnel": {"active": {"army": …, "navy": …, "marines": …, "air_force": …, "space_force": …, "coast_guard": …, "total": …},
                  "guard_reserve": {"army_guard": …, "army_reserve": …, "navy_reserve": …, "marine_reserve": …,
                                    "air_guard": …, "air_force_reserve": …, "coast_guard_reserve": …, "total": …},
                  "civilian": {"army": …, "navy": …, "marines": …, "air_force": …, "defense_wide": …, "total": …},
                  "total": …} | null,                     // DMDC, by duty state
    "spending": {"total": 1.2e10, "contracts": …, "grants": …, "payroll": …,          // OLDCC, US dollars
                 "payroll_parts": {"civilian": …, "active_duty": …, "guard_reserve": …},
                 "pct_gdp": 0.021, "per_resident": 1150, "personnel": …,              // OLDCC's own personnel count
                 "top_counties": [{"name": "Onslow", "county": "37133" | null, "contracts": …}],   // top 10, OLDCC names
                 "top_vendors": [{"name": "Austal", "contracts": …}]} | null}},       // top 5 contractors
  "national": {"personnel": {…same shape…}, "personnel_scope": "50 states, DC and US territories …",
               "spending": {"total": …, "contracts": …, "grants": …, "payroll": …, "pct_gdp": …, "per_resident": …,
                            "scope": "50 states and DC"},
               "veterans": 16900000, "armed_forces_resident": 1100000, "acs_scope": "…"},   // ACS 5-year, 50 states + DC
  "cities": {"22180": {"tier": "garrison|fortress", "armed_forces": 36721, "share": 0.1212, "naval": false,
                       "installations": ["fort-bragg-usa"],   // up to 8 ids, largest first
                       "installation_count": 1}}             // only cities that pass the Encampment rule
}
```

* Tiers: `major` = active-duty (or other DoD) boundary ≥ 100 km², or one of the curated `flagships` (large bases on
  small land: Naval Station Norfolk, Naval Base San Diego, Wright-Patterson …; `curated: true`). Guard and Reserve
  sites are never `major` (`base` from 10 km², else `site`). Other active-duty sites are `base` from 1 km², else `site`.
  Parcels under 1 km² sharing a hex and component with a larger installation are folded into the nearest one
  (`parts`); the two Barry M. Goldwater Range halves (Air Force, Marine Corps) are one installation and one range.
* Encampment (cities): (a) an active non-Guard installation of tier `major` or `base` in one of the metro's member
  counties, or a range covering one of its hexes, **and** (b) ACS armed forces (`B23025_006`, by residence, summed over
  member counties) ≥ 1% of the 16+ population, or ≥ 2,000 **and** ≥ 0.3%: `fortress` at ≥ 3%, else `garrison`.
  `naval` when the qualifying Navy and Marine installations outweigh the Army and Air Force ones, a `major` counting 4
  and a `base` 1 (so a cluster of small Navy parcels does not make Washington naval). New York and Detroit do not
  qualify; the smallest qualifying shares are about 0.3% (Tampa, Kansas City, Providence).
* Installation-level headcounts are not published; never invent them. Veterans and armed forces by county live in
  counties.json (`veterans`, `armed_forces`), not here.
* `top_counties[].county` is null where OLDCC's county name does not match one on the map (Connecticut: OLDCC uses the
  old counties, the map the 2022 planning regions; Alaska and Hawaii are not on the map). Contract dollars are by place
  of performance, not where bases are.
* Not on the map: sites outside the lower 48 and a few island sites with no US land hex within two rings (Key West,
  San Clemente and San Nicolas Islands).

### wonders.json (eager)

Built by `pipeline/build/wonders.py` from `nps_boundaries` (`sources/nps.py`), `nps_visits`, `ipeds`, `herd`
(`sources/nsf_herd.py`) and `nhl_landmarks` (`sources/nrhp_nhl.py`). About 20 kB, 52 wonders.

```jsonc
{
  "version": 1,
  "vintage": {"parks": "NPS recreation visits 2025", "boundaries": "…", "universities": "NSF HERD FY2025; IPEDS …",
              "landmarks": "NPS National Register GIS (NHL subset)"},
  "sources": ["nps_boundaries", "nps_visits", "ipeds", "herd", "nhl_landmarks"],
  "rules": [{"id": "national_park", "kind": "natural", "kinds": ["natural", "recreation", "coastal", "monument"],
             "year": 2025, "text": "The 15 lower-48 National Parks …"},
            {"id": "park_unit", "kind": "natural", "kinds": […same…], "year": 2025, "text": "The 5 most-visited other …"},
            {"id": "research_university", "kind": "university", "year": 2025, "text": "The 20 universities …"},
            {"id": "landmark", "kind": "landmark", "curated": true, "text": "Hand-picked by this project …"}],
  "national": {"park_visits": 323014305, "park_visits_year": 2025, "r1_universities": 187},
  "wonders": [{"id": "nps-GRSM", "name": "Great Smoky Mountains National Park", "short": "Great Smoky Mountains",
               "kind": "natural|recreation|coastal|monument|university|landmark",   // must be in its rule's `kinds`
               "rule": "national_park", "rank": 1,   // rank within its rule
               "metrics": {…},                    // see below; unknown values are null
               "x": …, "y": …, "cell": …, "cells": [..] | null,   // cells: hexes a big park covers (protected land)
               "county": "37173" | null, "cbsa": "…" | null, "state": "NC", "curated": false,
               "listed_as": "…",                  // landmarks only: the name in the NPS layer
               "state_note": "…"}]                // optional: why state/county differ from the publisher's (Statue of Liberty → NY)
}
```

* `metrics` by rule. Parks: `{visits, year, area_km2, unit_type}`; the merged National Mall (`nps-MALL`) adds
  `visits_of` (the memorial its `visits` come from), `memorials` ({code: visits}) and a `note`: never add the memorial
  counts together. Universities: `{rd_usd, federal_usd, year, enrollment, enrollment_year, r1, med_school,
  reported_as?}` (dollars; `enrollment` is IPEDS 12-month unduplicated headcount, which includes online students;
  `reported_as` names a combined HERD report matched to its lead campus, e.g. Texas A&M with its Health Science Center).
  Landmarks: NPS sites `{visits, year, unit_type}`, NHLs `{designated, nhl_ref, note?}` (`note` when a value the
  NHL layer leaves blank was filled in by hand: Wrigley Field's 2020 designation).
* Park `kind` follows the NPS unit type: National Recreation Areas → `recreation` (Golden Gate, Gateway, Lake Mead),
  seashores and lakeshores → `coastal` (Gulf Islands), memorials, historic sites and battlefields → `monument`, plus
  overrides for the National Mall and the Gateway Arch (a National Park, but a monument); everything else `natural`.
  `rule.kind` stays "natural" for old readers; `rule.kinds` lists what the rule allows. Parks of any of these kinds
  have `metrics.visits` and may have `cells` (protected land): readers should key on `rule` (national_park,
  park_unit), not `kind`, for visits and protected land.
* `rank` is 1-based within the wonder's rule; curated landmarks are ranked alphabetically (not by importance).
  Recreation visits are counted differently by unit type, so parks are ranked only within their rule (the rule text
  says so). Wonders are in rule order: national_park, park_unit, research_university, landmark.
* `state`/`county`: the publisher's filed state wins when the point lands across a border river on the 1:20M county
  outlines (Gateway Arch → St. Louis city). The curated landmarks never repeat a site a park rule already holds
  (Hoover Dam was dropped for Golden Spike because Lake Mead NRA is a park-unit wonder). Statue of Liberty: NPS files it under NJ,
  but Liberty Island is part of New York County, so `state` "NY", `county` "36061" with a `state_note`.

### disasters.json (lazy)

Built by `pipeline/build/disasters.py` from the sources `fema_declarations` (`pipeline/sources/openfema.py`) and
`noaa_billions` (`pipeline/sources/noaa_billion.py`). About 160 kB.

```jsonc
{
  "version": 1, "sources": ["fema_declarations", "noaa_billions"],
  "vintage": {"fema": "OpenFEMA declarations as of 2026-11-25", "noaa": "NOAA NCEI billion-dollar disasters 1980–2024 (final release)"},
  "fema": {
    "window": ["2000-01-01", "2026-11-25"], "as_of": "2026-11-25",     // as_of = the day the declarations were fetched
    "rule": "Distinct major-disaster (DR) declarations naming the county …",   // full text, quote it in the UI
    "types": [{"id": "hurricane", "name": "Hurricanes & tropical storms", "incident_types": ["Hurricane", "Tropical Storm", "Tropical Depression", "Typhoon"]},
              {"id": "flood", …}, {"id": "fire", …}, {"id": "severe_storm", …}, {"id": "winter", …},
              {"id": "other", "incident_types": []}],          // other = every FEMA incidentType not listed above
    "counties": {"columns": ["geoid", "total", "hurricane", "flood", "fire", "severe_storm", "winter", "other", "last_date"],
                 "rows": [["01001", 14, 3, 2, 0, 8, 1, 0, "2025-04-02"]]},   // world.json counties order; 0 = none declared; last_date null if none
    "states": {"TX": {"total": 120, "statewide": 3, "by_type": {"hurricane": 30, "...": 0}}},   // every DR disaster in the state (incl. AK, HI, territories)
    "recent_days": 365,
    "recent": [{"disaster": 4870, "type": "hurricane", "incident_type": "Hurricane", "title": "Severe Storms And Flooding",
                "date": "2026-10-02", "state": "FL", "counties": ["12086"], "statewide": false, "areas": 1}]
                // declared within recent_days of as_of, newest first; counties = map GEOIDs only (CT mapped to regions),
                // areas = FEMA's designated-county count (also counts areas off the map, e.g. Alaska or Puerto Rico)
  },
  "noaa": {
    "years": [1980, 2024], "final": true, "unit": "USD, CPI-adjusted", "rule": "…",
    "types": [{"id": "drought", "name": "Drought"}, {"id": "flooding"}, {"id": "freeze"}, {"id": "severe_storm"},
              {"id": "tropical_cyclone"}, {"id": "wildfire"}, {"id": "winter_storm"}],
    "states": {"TX": {"count": {"drought": 20, "...": 0}, "cost_usd": {"drought": 4.4e10, "...": 0}}},   // incl. AK, HI, PR, VI, GU
    "national": {"events": 403, "cost_usd": 2.92e12, "deaths": 16000,
                 "by_year": [{"year": 1980, "events": 3, "cost_usd": …}],      // from the national event list
                 "costliest": [{"name": "Hurricane Katrina (August 2005)", "type": "Tropical Cyclone", "begin": "2005-08-25",
                                "cost_usd": 2.0e11, "deaths": 1833}]}          // top 10 by CPI-adjusted cost
  }
}
```

NOAA events span many states: never add state costs together into a national figure (use `national`). The shared
helper `disasters.county_declarations(fema_interim, geoids)` gives the per-county counts used by the `disasters` lens,
the counties.json column and this file, so the three always agree.

## sources.json

A list of `{id, title, publisher, homepage, license, description, used_for, vintage, files: [{file, url, retrieved, sha256, bytes}]}`.
`files` lists only files the latest `process()` used (`_files`), or every manifest entry if the source didn't say. A file
saved by `download_prefix()` has a `partial` note in the manifest, and its `sha256`/`bytes` describe the saved part.

## Browser module boundaries (web/js)

* `world.js`: `prepareWorld(world, cities, extras) → w` with `w.grid`, `w.raw`, `w.stateColor[]`, `w.cityByCell: Map<cell, city>`;
  `applyLens(w, lens, band = null)` sets `w.colors`/`w.rgb`; exports `WATER = -1`, `FOREIGN = -2`.
* `camera.js`: `Camera` with `fit()`, `toScreen()`, `toWorld()`, `zoomAt()`, `panBy()`, `centerOn()`, `flyTo(x, y, scale, ms)`,
  `step(dt) → bool stillMoving`, `view()`.
* `render/*`: map drawing and banners. `main.js` owns input, state and wiring. `ui/*` owns DOM panels.
* The `state` object (owned by `main.js`, read by `render/*`): `cities`, `lens` (a lenses.json lens or null = terrain),
  `band` (`[t0, t1]` in normalised lens units 0..1, or null: cells outside are dimmed, see `applyLens`), `hoverCell`,
  `selectedCity` (a city object or null), `selectedState` (a state index, abbr, fips or `{index|abbr|fips}`, or null;
  resolved with `world.js` `stateIndex(w, ref)`), `showResources`.
* `render/snapshot.js`: `renderToCanvas(target, cam, w, state, nation, opts) → {cam, hits}` draws a full frame off-screen
  (share images, OG cards) without touching the on-screen cache. `target` is a canvas, OffscreenCanvas or 2D context;
  `opts`: `banners = true`, `overlay = true`, `dpr = 1`, `fit = "contain"|"cover"|"same"`, or an explicit `scale`, `x`, `y`.

## Browser extension API (window.__app; main.js "extension API", app/api.js)

Extensions live in `web/js/ext/<name>/index.js` and export `install(app)`; `ext/index.js` loads `cityView`, `advisors` and
`layers` (roads, rail, forts, ports, airports, wonders and trade routes). The API:

**Data.**
* `app.data.<name>`: the core files (`world`, `cities`, `states`, `nation`, `lenses`, `resources`, `sources`) are loaded
  before anything runs. Optional files: `undefined` until loaded, `null` when missing (404) or invalid.
* `app.loadData(name) → Promise<data | null>`: loads `data/<name>.json` once (cached promise; later calls return the same
  promise) and sets `app.data[name]`. Emits `"data"` `{name, data}` when it arrives. `infrastructure`, `military`,
  `wonders`, `trade` are requested automatically right after the first frame; `citizens`, `districts`, `disasters` (and
  `counties`) only when something calls `loadData`. `app.loadCounties()` = `app.loadData("counties")`.

**Static map layers** (art that belongs in the cached map, drawn once per cache render):

```js
const off = app.registerStaticLayer({
  id: "roads",                 // unique; registering the same id again replaces the layer
  z: 55,                       // where it draws among the built-in steps (app.layerZ / render/map.js Z)
  draw(ctx, vp, w, o) {},      // required. ctx starts in world km (saved/restored around the call)
  visible() { return on; },    // optional; false = not drawn, not hit-tested (part of the cache key)
  sig() { return "v1"; },      // optional; any string that changes when the art must re-render (cache key)
  minRpx: 6, maxRpx: Infinity, // optional zoom range in hex radius css px (drawn when minRpx <= Rpx < maxRpx)
  hit(xKm, yKm, Rpx) { return item | null; },   // optional hover / click test, pointer in world km
  tooltip(item) { return "<b>html</b>" | {text: "plain"} | null; },  // optional; a string is HTML: escape data yourself
  click(item, ev) { return true; },             // optional; true consumes the click (see below)
  warm(ctx, vp, w, o) {},      // optional; paint sprites for vp's zoom in idle time (stamps may land anywhere)
  snapshot: true,              // default true: drawn into share images too
});
off();   // or app.unregisterStaticLayer("roads" | layer)
```

* `o` = `{Rpx, s, dpr, lod, lens, selectedCity, showResources, snapshot, app, cells, range: {r0, r1, c0, c1},
  world(), screen(), toScreen(x, y) → [css px]}`. `cells` are the visible cell indices; `o.screen()` switches ctx to
  screen css px of the cache canvas (use `o.toScreen`), `o.world()` back. Use sprites (`render/art/sprites.js`
  getSprite/drawSprite) for anything richer than a few paths.
* Built-in z steps: `WATER 10`, `LAND 20` (land tiles), `GRID 30`, `GLYPHS 40` (terrain), `RIVERS_BORDERS 50`, `CITIES 60`
  (city tiles), `FOG 70` (edge mist), `RESOURCES 80` (screen-space icons), `LABELS 90` (state names). A layer with z
  between two steps draws after the lower one; equal to a step = right after it. Suggested slots: 45 terrain
  improvements, **55 roads and rail**, 58 restricted ground / protected land hatching, **65 sites** (ports, airports,
  forts, wonders, plaques), **85 trade routes** (above resources, under state names).
* The cache key includes every layer's id, `visible()` and `sig()`, so toggling or restyling re-renders the cache and
  nothing else does. Errors in `draw`/`hit`/`sig`/... are logged once per layer and the layer is skipped.
* **Performance**: nothing may animate continuously (an idle map draws no frames); keep each layer under ~3 ms per cache
  render at typical zooms (time it with `drawStatic(..., {layers: app.staticLayers(), timings: T})`: it reports
  `layer:<id>`); precompute geometry once (not per draw); cull to `vp`.
* `app.staticLayers()` lists the registered layers; `app.hitLayer(mx, my)` (screen css px) → `{layer: id, item} | null`.

**Hover and click.** The hover tooltip asks the layers (highest z first, only those drawn at the current zoom) after the
city banners: the first non-null `hit()` wins and its `tooltip(item)` is shown (the cell tooltip otherwise). The
`"hover"` event payload is `{cell, city, resource, x, y, layer, item}` (`layer` = id or null). A click builds
`ev = {cell, city, resource, state, x, y, pointerType, layer, item}`; outside a mode the layer's `click(item, ev)` goes
first (true consumes it), then the `"mapclick"` handlers, then the default (select city/state). While a mode is active
(City View, advisors) the `"mapclick"` handlers go first and the layer's `click` only after them.

**Map toggles.** `app.ui.addMapToggle({id, label, icon, get() → bool, set(on), title?, default?}) → remove()`: a switch
in the "Map" menu next to the Resources toggle in the lens dock (one button + a small menu, so it fits phones). `set` is
yours (flip the state your layer's `visible()` reads); main redraws. The hash key `layers` lists the switches that are on
(`#layers=roads,rail,military`, `layers=none`) and is written only while some switch differs from its default; switches
added after load are set from it, and ids whose extension has not loaded yet stay in the URL. `app.ui.mapToggles()` →
`[{id, label, on}]`. `app.ui.setMapToggle(id, on) → bool` switches one from code exactly as the menu would (redraw,
hash), e.g. an advisor's "show roads, rail and forts" button; false if no toggle has that id (yet).

**URL.** Core keys: `lens`, `city` (CBSA id), `state`, `at`, plus extension keys (`advisor`, `layers`, ...).
* `#state=` accepts a FIPS code (`48`, `6`), a postal code (`TX`, `tx`) or a state name; a link keeps the form it
  was opened with.
* `at=x,y,z`: `x`, `y` = the map-km point at the centre of the screen (rounded), and `z` = **log2(camera scale ÷
  home-fit scale)**, the zoom relative to the "whole country fits" view: `0` = home framing, `1` = twice as close,
  negative = zoomed out past it. It is relative so a link frames the same area on any screen size; it is *not* the
  absolute scale (css px per km) that `app.flyTo(x, y, scale)` and `camera.scale` use. Convert with
  `scale = fitScale × 2^z`. `at` is written only once the user (or an extension) has moved the camera.
* When the hash is written: during a fly-to the link names the **destination** right away (within one 350 ms debounce
  of the flight starting); after a pan or wheel zoom it catches up 350 ms after the camera settles; `app.setMode`
  writes it on the next task. Lens, selection and mode changes push a history entry (Back undoes them); camera moves
  replace the current one. `app.hash.flush()` writes immediately (Share calls it before copying).

**Optional state and debug handles** (not data contracts; don't rely on them from other extensions without asking):
* `state.cityBadges`: an optional `Map<city id, {label, color: "#rrggbb"}>` that `render/banners.js` reads to draw a
  city-type tab on banners that show their yield row. Filled by `ext/cityView` from districts.json; absent = no tabs.
* `app.cityView.model`: read-only getter on the City View's current model (debugging).
* `app.mapArt = {model, on, layers}`: added by `ext/layers` for debugging. `model` holds `installations`, `ports`,
  `airports`, `wonders`, each item `{data (the json row), cell, x, y}`. The layers' hit items have the shape
  `{kind: "fort"|"range"|"port"|"airport"|"wonder"|"route", data}` (route items: `data.route` with `a`/`b`); the
  advisors rely on that shape for map-to-dashboard links, so keep it.

**Who reads which fields.** The advisors read every counties.json column after `cell`, military.json `states`, districts.json
`cities` and `counties`, and citizens.json `cities`; the City View reads citizens.json, districts.json, military.json
`cities`, trade.json zones and infrastructure.json `cbsa`. Update `web/js/ext/advisors` and `web/js/ext/cityView`
when renaming a field in those files.

**Lenses.** Legend ticks print numbers only (plus short units: %, $, min, /km²); a longer `unit` is printed once under
the ticks, so keep `unit` a plain phrase ("adherents per 100 residents"), not part of the number. `lens.note` is shown in the legend; `format: "category"` lenses get a swatch legend (see lenses.json).


## Spain: infrastructure.json, resources.json, wonders.json (F3)

Same shapes as the US sections above, with these changes (built by `pipeline/build/infrastructure.py`,
`resources.py`, `wonders.py`; checked by `check.py` `check_map_layers`):

* **infrastructure.json**: roads and rail from Natural Earth 1:10m v5.1.2 rasterised to hex links (class 0 = NE
  `expressway == 1`, 1 = other major or secondary highways at scalerank <= 7; rail tier 0 = scalerank <= 5, 1 = 6-7);
  links have no route name. Ports = Natural Earth ports in Spain (`scalerank`, `rank` by scalerank, `tons: null`).
  Airports = OurAirports large and medium airports with scheduled service, plus any Eurostat airport with passengers
  (`id` IATA, `icao`, `type`, `hub: null`, `passengers` = int > 0 or null, `passengers_year` set whenever `passengers`
  is; names in Spanish, `city` = the municipality that contains the point). Sorted by passengers descending, nulls
  last. Passengers = Eurostat `avia_paoa` (`PAS_CRD`, schedule and coverage TOTAL, from Aena data), arrivals plus
  departures, latest year with values for most airports (source `eurostat_airports`, `vintage.passengers`). Ports
  have no tonnage: it comes from Puertos del Estado, which this project does not use (`note`).
* **resources.json**: WRI Global Power Plant Database v1.3 (2021 edition), Spain, only `nuclear`, `hydro`, `gas`
  (every plant, no capacity cutoff; `value` = MW). Coal and oil are left out (most have closed since), wind and solar
  too (the 2021 inventory is very incomplete). Summaries are of the plants shown, not Spain's capacity.
* **wonders.json** (shown as "Patrimonio y parques"): Wikidata (CC0). Rule `patrimonio_mundial`: one entry per UNESCO
  id (`unesco`, `qid`, `serial` for serial sites drawn at one representative point); rule `parque_nacional`: the 16
  national parks. `metrics` is empty (no open visitor figures). Sites with no Spanish land cell within 2 hexes are left
  out and counted in the build log.
* Every file has `attribution` [{data, source, license}].

## Live layers (trains and flights)

Two optional map layers ("Trenes en directo", "Vuelos en directo", off by default; `web/js/ext/live/`). The feeds have
no CORS headers, so a Cloudflare Worker relays them. The relay URL is `LIVE_URL` in `web/js/ext/live/config.js`;
`localStorage["live_url"]` overrides it (tests). The page polls `/trains` every 20 s and `/flights` every 30 s only
while the layer is on and the tab is visible, one request at a time, and keeps the last data on error.

* `GET /trains` -> `{"updated": ISO string, "source": "Renfe (CC BY 4.0)", "stale": bool, "trains": [{"id": string,
  "net": "cercanias"|"ld", "lat": number, "lon": number, "trip": string|null, "label": string|null,
  "delay": seconds int|null, "status": string|null, "hd"?: int 0-359}]}` (hd = bearing in degrees, 0 = north, clockwise, from the train to its next stop; absent when unknown or under 50 m). Delay colour: <= 60 s green, 1-5 min amber, > 5 min red,
  `null` grey (never shown as 0).
* `GET /flights` -> `{"updated": ISO string, "source": "adsb.lol (ODbL 1.0)", "stale": bool, "flights": [{"id": callsign,
  "type": ICAO type|null, "lat": number, "lon": number, "alt_ft": int|null (null on the ground), "gs_kt": number|null,
  "track": degrees|null}]}`. Only airline callsigns (3 letters + digits); the page drops anything else and does not
  draw aircraft on the ground.
* Visible attribution: "Trenes: Renfe (CC BY 4.0) · Vuelos: adsb.lol (ODbL)".

### Weather (AEMET)

Optional layer "Tiempo hoy (AEMET)" (`web/js/ext/weather/`, off by default, `layers=weather` in the hash). The page
reads the same relay as the live layers (`liveUrl()`), polls `/weather` every 30 min and on enable (only while the layer is
on and the tab is visible, one request at a time) and keeps the last data on error ("sin datos de AEMET ahora").

* `GET /weather` -> `{"updated": ISO, "source": "AEMET", "stale": bool, "cities": {"<city id>": {"ine": "28079",
  "name": string, "elaborado": ISO|null, "days": [{"date": "YYYY-MM-DD", "sky": "11"|null, "sky_text": string|null,
  "tmax": int|null, "tmin": int|null, "rain_prob": int|null, "wind_dir": "NE"|null, "wind_kmh": int|null}]}},
  "warnings": [{"title": string, "level": "amarillo"|"naranja"|"rojo"|null, "area": string|null, "link": string|null}],
  "warnings_total": int}`. `days` holds today and tomorrow and may be empty; every field may be `null` and is never shown
  as 0. Warnings: at most 60.
* Sky codes -> icon: 11 sol, 12 poco nuboso, 13 intervalos nubosos, 14-17 nuboso/cubierto, 23-26 and 43-46 lluvia, 51-64
  tormenta, 33-36 and 71-74 nieve, 81-83 niebla/bruma/calima; a trailing `n` (night) is stripped; unknown -> text only.
* Chip under each city: icon + "tmax° / tmin°", de-cluttered by population, drawn under the banners. Hover shows the
  forecast for today and tomorrow plus "Predicción de AEMET elaborada el ..." (the `elaborado` time).
* Visible credit: "Tiempo: © AEMET" (links to the AEMET legal note) and "N avisos activos" (click opens the list; warning
  links open in a new tab with `rel=noopener`). The forecast text is shown as AEMET issued it.

### Earthquakes (IGN): `GET /quakes`

Relay route read by the front-page layer "Terremotos (10 días)" (`ly=quakes`, see below). Source: the "Últimos terremotos" page of the
Instituto Geográfico Nacional (`ign.es/web/ign/portal/ultimos-terremotos`, table of the last 10 days, magnitude 1.5 or more
or felt, UTC time and depth, no key). The GeoRSS feed `ign.es/ign/RssTools/sismologia.xml` is not used: it has no depth, no
timezone and only the larger events. Licence: the IGN legal notice (`https://www.ign.es/ign/layoutIn/avisolegal.do`) says its
geographic data and derivatives are used under a licence "compatible con CC-BY 4.0" (credit the IGN as origin); the field
`licence` carries that wording, never a plain "CC BY 4.0".

* `GET /quakes` -> `{"source": string, "licence": string, "updated": ISO string (when the relay read the IGN, not when the IGN changed anything: its edge cache was seen serving a copy 56 min old), "stale": bool,
  "quakes": [[lon, lat, mag, depth_km, time_iso, place]]}`. One tuple per event, newest first: `lon`/`lat` degrees as
  published (4 decimals), `mag` number (IGN `Magnitud`, one decimal; the type, e.g. mbLg, is not kept), `depth_km` number
  (0 is a value the IGN publishes for shallow or fixed-depth solutions; `null` only if the page prints none), `time_iso` UTC
  `YYYY-MM-DDTHH:MM:SSZ` (the page's "Hora UTC" column, never the local one), `place` the IGN location string verbatim
  (`ATLÁNTICO-CANARIAS`, `NE VILLAR DEL HUMO.CU`), `null` if empty.
* Filter (`live/worker/src/quakes.js`): magnitude >= 1.5 and inside one of two boxes `[south, north, west, east]`:
  peninsula, Baleares, Ceuta, Melilla and the near sea `[35.0, 44.5, -10.0, 5.0]`; Canary Islands and their sea
  `[27.0, 29.8, -18.6, -13.0]`. Events named after a neighbour country's land (`.POR`, `.FRA`, `.MAC`, `.ARG`: the codes seen in the 10-day capture; any other country code would pass the filter) or
  its sea region (`ATLÁNTICO-PORTUGAL`, `ATLÁNTICO-MADEIRA`) are dropped even inside a box. Madeira and the Azores fall outside.
* Cache: the Cache API of the Worker, 5 min fresh and 6 h last good copy (the same layers as the other routes; no KV). If the
  IGN fails, times out (8 s) or answers a page whose table does not parse (columns are found by header text; no table, missing
  columns or no rows is an error, never an empty list), the last good copy is served with `"stale": true` and the header
  `X-Live-Stale: 1`; with no copy the answer is `502 {"error": "upstream unavailable", "detail": ...}`. Rows that do not parse
  are skipped one by one.
* Requests to the IGN with the cache (measured 05-12-2026: 170 events in the 10 days, 136 after the filter, 9 kB of JSON).
  The relay is served from `workers.dev` (`LIVE_URL`), where the Cache API does nothing, so the 5 min cache and the stale copy
  live in each isolate's memory: at most 288 reads a day per isolate (24 h x 12), 0 while no page or cron calls `/quakes`
  (today none). With a custom domain on the Worker the same bound would hold per data centre.
* The IGN revises events ("sujeta a modificaciones"): ids are not exposed; a client replaces the whole list on each read.
* Front page: layer "Terremotos (10 días)" (`ly=quakes`, group "Riesgos" of the Capas panel, `{"live": true}` in `capas.json`): the page asks `/quakes` only
  when the layer is turned on, and again when it is turned on after 5 min (no timer, no polling); "Mostrar todo" may turn it on (one request of about 9 kB),
  so it is not in `LAYER_LIVE`. A failed read (network, non-200, no `quakes` array) calls `layerFailed('quakes')`. One circle per event on the top canvas, projected
  with `projection.json` like radars and stations (the Canary Islands in their box): radius `2.4 + 2.2 * sqrt(mag - 1.5)` px, colour by age from the CSS variables
  `--quake-1/2/3` (under 24 h strong, up to 4 days, older; each theme has its own). Tooltip = place, magnitude (1 decimal), depth in km and date and time in
  Europe/Madrid with the words "hora peninsular"; with `stale: true` it adds "Datos de hace un rato". Sources line: "Terremotos: Instituto Geográfico Nacional (IGN),
  licencia compatible con CC BY 4.0." (not "CC BY 4.0" alone, as above).
* Tests: `live/worker/test/quakes.test.mjs` and `quakes_fail.test.mjs` with `live/worker/test/fixtures/quakes_ign_10dias.html`
  (the real table header and 16 rows of 05-12-2026, byte for byte).

### Disaster alerts (GDACS): `GET /gdacs`

Relay route read by the front-page layer "Alertas GDACS (30 días)" (`ly=gdacs`, group "Riesgos" of the Capas panel, `{"live": true}` in `capas.json`). Source: the official GDACS API (Global Disaster Alert and
Coordination System, European Commission JRC + UN OCHA), endpoint
`https://www.gdacs.org/gdacsapi/api/Events/geteventlist/eventsbyarea?days=30&geometryArea=<WKT polygon>` (documented in the
API's Swagger, `gdacs.org/gdacsapi/swagger`; GeoJSON, no key). The polygon is the box lon -19..5, lat 26.5..45, so the
server already returns only events whose geometry meets it. The `MAP` list is not used: it needs one event type per call
and returned nothing for `WF` on the day of the capture; `events4app` is capped at 100 events, almost all fires elsewhere.
Terms: GDACS's own page (`gdacs.org/About/termofuse.aspx`) is a disclaimer ("as is", indicative only, not a substitute for
official alerts) and gives no reuse sentence; its footer points to the European Commission legal notice
(`commission.europa.eu/legal-notice_en`), which licenses EU-owned content under CC BY 4.0 ("reuse is allowed, provided
appropriate credit is given and changes are indicated"). The layer must credit GDACS and show the disclaimer's point:
indicative information, not an official alert.

* `GET /gdacs` -> `{"source": "GDACS", "updated": ISO string (when the relay read GDACS), "stale": bool, "events": [{"id", "type", "level", "name", "from", "to", "lat", "lon", "url"}]}`.
  `id` = `<type>-<eventid>` (`FL-1104287`), `type` one of `EQ TC FL VO DR WF`, `level` `green`/`orange`/`red` (the
  event's `alertlevel`, lower case), `name` the GDACS event name (whitespace collapsed, cut at 120 characters with `...`;
  multi-country droughts carry a long list), `from`/`to` UTC `YYYY-MM-DDTHH:MM:SSZ` (GDACS prints UTC without a zone; `to`
  is `null` if empty), `lat`/`lon` 3 decimals (the Point; the centre of the bbox if the geometry is not a point), `url`
  the GDACS report page. No other GDACS text is passed through.
* Filter (`live/worker/src/gdacs.js`): the point is inside lon -19..5, lat 26.5..45 (peninsula, Baleares, Canarias, Ceuta,
  Melilla and the near sea; it also holds Portugal and part of Morocco), OR the event's `country` list or
  `affectedcountries` names Spain (a multi-country drought is kept although its point is in Austria). Events with an
  unknown type or level, no valid start date, no point or no report URL are skipped one by one; a body that is not a
  GeoJSON FeatureCollection is an error, an empty collection is a valid answer.
* Window: the source returns events of the last 30 days, ended ones included; a client that shows only current alerts
  compares `to` with now.
* Cache: the Cache API of the Worker, 10 min fresh and 6 h last good copy (no KV). If GDACS fails, times out (8 s) or
  answers something that is not a FeatureCollection, the last good copy is served with `"stale": true` and the header
  `X-Live-Stale: 1`; with no copy the answer is `502 {"error": "upstream unavailable", "detail": ...}`.
* Front page: layer "Alertas GDACS (30 días)" (`ly=gdacs`): the page asks `/gdacs` only when the layer is turned on, and again when it is turned on after 5 min (no timer);
  "Mostrar todo" may turn it on, so it is not in `LAYER_LIVE`. A failed read (network, non-200, no `events` array) calls `layerFailed('gdacs')`. One triangle per event
  whose point `projection.json` shows in the drawn map (a drought with its point in Austria is not drawn), filled with the GDACS colour of the level (data colours, the same in
  both themes) and an outline from `--gd-edge`; an event whose `to` is in the past is hollow. Tooltip = type in Spanish, level, dates dd-mm-aaaa (Europe/Madrid) and the GDACS name.
  The row shows the number of events drawn. Sources line: "Alertas: GDACS (Comisión Europea JRC y ONU OCHA), solo indicativas."
* Tests: `live/worker/test/gdacs.test.mjs` and `gdacs_fail.test.mjs` with
  `live/worker/test/fixtures/gdacs_eventsbyarea_30d.json` (the real answer of 06-12-2026, byte for byte, 5 events).

### Air quality (MITECO): `GET /aire`

Relay route read by the front-page layer "Calidad del aire (MITECO)" (`ly=aire`, group "Tiempo" of the Capas panel, `{}` in `capas.json`). Source: the GeoServer WFS of the Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), the one behind its official air-quality viewer: five layers of hourly readings,
`https://gis.miteco.gob.es/geoserver/evaluacionambiental/ows?service=WFS&version=1.1.0&request=GetFeature&outputFormat=application/json&typeName=evaluacionambiental:ca_vestacion_lecturas_horarias_{NO2,O3,PM10,PM25,SO2}&CQL_FILTER=<one filter per layer, joined by ;>&propertyName=<7 fields>`
(GeoJSON, no key; WFS 1.1.0 with `typeName`: 2.0.0 with `typeNames` answered 500 on 07-12). Not used: the private backend of the ICA app (`backend.ica.miteco.es`) or any other source.
Terms: MITECO legal notice (`https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html`, Ley 37/2007 and RD 1495/2011): reuse is allowed citing the source, without suggesting endorsement and keeping the date of the data. It is NOT
CC BY; never write CC BY for this data. Citation: "MITECO, datos provisionales de las redes autonómicas y locales". The data is provisional, not validated, and comes from regional and local networks of uneven quality: a client must say so.

* `GET /aire` -> `{"source": "MITECO, datos provisionales de las redes autonómicas y locales", "licence_note": text, "provisional": true, "updated": ISO string (when the relay read MITECO), "stale": bool, "stations": [{"id", "code", "name", "lat", "lon", "t", "v", "ti"}]}`,
  `stations` sorted by `id`. `id` = `cod_estacion_dem` (EU code, `ES1441A`), `code` = `cod_nacional` as a string, `name` trimmed and cut at 80 characters with `...`, `lat`/`lon` 4 decimals (EPSG:4258, the same as WGS84 at this scale),
  `t` = UTC hour `YYYY-MM-DDTHH:00:00Z` of the newest value of the station, `v` = `{"NO2", "O3", "PM10", "PM25", "SO2"}` in ug/m3 (only the pollutants the station measures; a missing key means no valid reading), `ti` = the hour of a pollutant
  only when it differs from `t` (a station whose PM10 is at 13Z and NO2 at 12Z has `ti: {"NO2": "...T12:00:00Z"}`).
* Pollutant: taken from the layer name in the feature id (`ca_vestacion_lecturas_horarias_PM25.fid-...`). `magnitud` is a text in the real data (`NO2`, `O3`, `SO2`, `PM10`, `PM2.5` with a dot) and is not used. `fecha` is a local-looking string
  (`2026/12/07 11:00:00`); the parser reads `fecha_date`, the ISO UTC instant. The source marks a missing reading with `-9999`, and small negatives (`-0.97`) occur: a value must be a finite number >= 0, otherwise that feature is skipped.
* Filter (`live/worker/src/aire.js`): window = from 3 whole hours before the current hour (hour-aligned: at 13:57Z the filter is `fecha_date>='2026-12-07T10:00:00Z'`), because the newest hour arrives partially (07-12-2026: 13Z 1 station, 12Z 327, 11Z 490)
  and the parser keeps, per station and pollutant, the newest value inside the window. The time filter is mandatory: without it each layer returns about 417,000 rows. Stations outside lon -19..5, lat 26.5..45 are dropped (peninsula, Baleares,
  Canarias, Ceuta, Melilla; the box also holds part of Morocco and Algeria, as in `/gdacs`). A damaged feature is skipped on its own; a body that is not a GeoJSON FeatureCollection is an error, an empty collection is a valid answer.
* Size and CPU (measured 07-12-2026 in node 22.22.1 on the dev VM, median of 60 runs of `parseAire`, which includes `JSON.parse`): the whole answer with all properties and a 4 h window was 3.87 MB, 6,202 features, 494 stations, about 50 ms.
  `propertyName` (GeoServer honours it: geometry comes back `null`, the 7 fields `cod_nacional, cod_estacion_dem, latitud_g, longitud_g, nombre, dato, fecha_date` stay) cuts it to 2.09 MB (4 h, 38 ms). The window chosen is 3 h:
  1.51 MB, 4,491 features, 492 stations, about 30 ms. A 2 h window would be 0.93 MB and about 19 ms but leaves stations out when the newest hours are still partial. Not under 15 ms: the route is cached 30 min, so it parses at most 48 times a day.
* Cache: the Cache API of the Worker, 30 min fresh and 6 h last good copy (no KV); at most 48 upstream requests a day. If MITECO fails, times out (8 s) or answers something that is not a FeatureCollection, the last good copy is served
  with `"stale": true` and the header `X-Live-Stale: 1`; with no copy the answer is `502 {"error": "upstream unavailable", "detail": ...}`.
* Front page: layer "Calidad del aire (MITECO)" (`ly=aire`): the page asks `/aire` only when the layer is turned on, and again when it is turned on after 30 min (no timer);
  "Mostrar todo" may turn it on, so it is not in `LAYER_LIVE` (hourly provisional data is not "en directo": its entry in `capas.json` is `{}`, like `weather`). A failed read (network, non-200, no `stations` array)
  calls `layerFailed('aire')`. One dot per station whose point `projection.json` shows in the drawn map, coloured by the official ICA category (Orden TEC/351/2019 as amended, BOE-A-2020-10426; MITECO viewer
  colours, data colours, the same in both themes) of its hourly NO2: bands in ug/m3, the value rounded to an integer first, a value above the maximum of the table (1000) ignored. A station with no NO2, or
  with an ignored one, is a hollow grey dot (`--al-nodata`). Tooltip = name, reading time (hora peninsular, Europe/Madrid) and every measured pollutant in ug/m3; only NO2 carries its category (or "fuera de rango, se ignora");
  "No mide NO2" when it has none. The row shows the number of stations drawn. Sources line: "Aire: MITECO, datos provisionales de las redes autonómicas y locales."
* Tests: `live/worker/test/aire.test.mjs` and `aire_fail.test.mjs` with `live/worker/test/fixtures/miteco_wfs_aire_excerpt.json` (40 features of the real answer of 07-12-2026, unedited, in the original envelope).

### Fire hotspots (NASA FIRMS): `GET /firms`

Relay route with the active fire hotspots of the last 24 h over Spain (peninsula, Baleares, Canarias, Ceuta, Melilla). Read by the front-page layer "Incendios (focos de calor)" (`ly=fires`, group "Riesgos", `{"live": true}` in `capas.json`): fetched only when the layer is turned on and again after 30 min, points outside every municipality path dropped in the page. Needs a FIRMS MAP_KEY stored as the Worker secret `FIRMS_MAP_KEY` (`wrangler secret put FIRMS_MAP_KEY`), read the same way as `ADSB_LOL_KEY`; the key is never in the repo, tests, logs or any response.
Upstream: `https://firms.modaps.eosdis.nasa.gov/api/area/csv/<MAP_KEY>/VIIRS_NOAA21_NRT/-18.5,27.5,4.5,44/1` (CSV, VIIRS NOAA-21 near real time (VIIRS S-NPP NRT is not used: FIRMS data_availability shows it stopped on 2026-11-02), 375 m, last 1 day, box west,south,east,north). The key appears only in that URL; error text is scrubbed of it.
* Without the secret: `503 {"error": "not configured"}` (`Cache-Control: no-store`, CORS as usual) and upstream is never called.
* `GET /firms` -> `{"meta": {"source": "NASA FIRMS, VIIRS NOAA-21 NRT (375 m)", "fetched": ISO string (when the relay read FIRMS), "window_h": 24, "count": n, "area": "caja de España con Canarias; incluye países vecinos: la capa filtra por municipio", "attribution": "Incendios: NASA FIRMS (VIIRS 375 m, casi en tiempo real), sistema ESDIS de la NASA. Son focos de calor detectados por satélite: no todos son incendios."}, "items": [[lon, lat, "YYYY-MM-DD", "HHMM", "l|n|h", frp, "D|N"], ...]}`:
  lon and lat rounded to 4 decimals, date and time are the acquisition instant in UTC, confidence `l`/`n`/`h` (low, nominal, high), `frp` = fire radiative power in MW (number, or `null` when empty), `D`/`N` = day or night pass. Sorted by date and time, newest first. `acq_time` comes unpadded from FIRMS (`28` = 00:28, `206` = 02:06) and is padded to 4 digits.
  **The box is rectangular and also covers Morocco, Algeria, Portugal and southern France (most rows of a real answer are outside Spain): consumers MUST drop points outside Spanish territory (the map layer will do it by municipality).**
* Parsing (`live/worker/src/firms.js`): by header name; a row with too few columns, a non-numeric coordinate, a bad date or time, an unknown confidence, or outside the box is skipped; a body without the FIRMS header (empty, or the plain-text error FIRMS sends for a bad key) is an upstream failure.
* Cache: Cache API only (never KV); fresh copy 30 min, "good" copy 6 h. Upstream failure with a good copy -> `200` with `"stale": true` added at the top level and `X-Live-Stale: 1`; without one -> `502 {"error": "upstream unavailable", "detail": ...}`, `no-store`, never cached.
* Licence: NASA FIRMS data are free to use with acknowledgement of NASA FIRMS / ESDIS (cite as in `attribution`).
* Tests: `live/worker/test/firms.test.mjs` with `live/worker/test/fixtures/firms_viirs_noaa21_nrt.csv`, 9 verbatim rows of a real answer captured 2026-12-08 (product VIIRS_NOAA21_NRT, box -18.5,27.5,4.5,44.0, 1 day) plus 4 hand-made rows (high and low confidence, outside the box, malformed).

### Road incidents (DGT): `GET /traffic`

Relay route read by the front-page layer "Incidencias de tráfico (DGT)" (`ly=traffic`, group "Tráfico" of the Capas panel, `{"live": true}` in `capas.json`). Source: the active road incidents of the DGT (Dirección General
de Tráfico) on its National Access Point, `https://nap.dgt.es/datex2/v3/dgt/SituationPublication/datex2_v37.xml`: DATEX II
v3.7, DGT Spanish profile, no key, gzip (about 108 KB, 3.2 MB raw), refreshed every minute. The state network except
Catalunya and Euskadi (the NAP describes the publication so), plus some regional sources the DGT relays (`JCYL`, ...).
The v36 URL redirects and the infocar URL answered 502 on the day of the capture.
Terms: the NAP page of the dataset (`nap.dgt.es/dataset/incidencias-dgt-datex2-v3-7`) says "Licencia: Creative Commons
Attribution" (CC BY) and "Tipo de Licencia: Licence and Free of charge", and its "Términos de Uso" field links to
`www.dgt.es/contenido/aviso-legal/`. That legal notice has no reuse clause for open data; it only says that "La reproducción,
distribución, comercialización o transformación no autorizadas de dichas obras, a no ser que sea para uso personal y privado,
constituye una infracción de los derechos de propiedad intelectual de la Dirección General de Tráfico". The layer credits
"Fuente: DGT" (attribution, CC BY) and does not suggest that the DGT endorses the project. The two texts do not match
exactly: the CC BY label on the NAP is the only grant, and an owner confirmation (`nap@dgt.es`) is still open.

* `GET /traffic` -> `{"source": "DGT", "updated": ISO string (when the relay read the DGT), "stale": bool, "incidents": [{"id", "kind", "what", "road", "km", "dir", "level", "from", "to", "lat", "lon"}]}`.
  One item per `situationRecord`. `id` the record id (unique; a second record with the same id is dropped), `kind` one of
  `obras accidente retencion meteo cierre otro`, `what` a short Spanish label from a fixed table (never free text),
  `road` the road code (`A-4`, `LR-115`; `null` if absent or not a plain code), `km` the kilometre point of the first
  point, 1 decimal (`null` if absent), `dir` Spanish compass word (`norte`, `noreste`, ... from `tpegDirection`) or
  `"ambos sentidos"` when the direction is unknown and the road direction is `both`, else `null`, `level` the DATEX
  severity (`overallSeverity`, else `severity`: `lowest low medium high highest`) or `null`, `from`/`to` UTC
  `YYYY-MM-DDTHH:MM:SSZ` (`overallStartTime`/`overallEndTime`; `to` is `null` when the DGT gives no end), `lat`/`lon` 4
  decimals.
* Point: for a segment (`SingleRoadLinearLocation`) the `from` end, with the km of that end; for a point location the point.
  Only points inside lon -19..5, lat 26.5..45 are kept (Canarias and Baleares included).
* Kind table (`live/worker/src/traffic.js`), first match wins:
  1. management type `roadClosed`, `carriagewayClosures` or `intermittentShortTermClosures` -> `cierre`
  2. record type `AbnormalTraffic` (congestion, queues, slow traffic) -> `retencion`
  3. cause `accident` -> `accidente`
  4. cause `roadMaintenance` (road works) -> `obras`
  5. record type `PoorEnvironmentConditions` or cause `poorEnvironment` -> `meteo`
  6. the rest (stuck vehicles, objects on the road, rockfalls, damaged surface, speed limits, ...) -> `otro`
  A lane closure alone (`laneClosures`) is not a `cierre`: it is `obras` if the cause is road works, else `otro`, with the
  label "Carril cerrado". `what` examples: "Obras", "Carril cerrado", "Circulación alterna", "Carretera cortada",
  "Calzada cortada", "Accidente", "Retención", "Tráfico lento", "Niebla", "Nieve", "Hielo", "Vehículo detenido",
  "Desprendimientos", "Objeto en la calzada", "Firme dañado", "Incidencia" (unknown).
* Several records of one situation at the same point are all kept; the client decides what to draw.
* No personal data and no free text: comments, `roadDestination`, municipality and the like are not passed through.
* Parser: linear, one regex per record, no DOM. A body that is not a complete DATEX II payload (no `<d2:payload>` or no
  closing tag), or that has records in another namespace, is an error; a damaged record (no valid point or start time) is
  skipped on its own; a payload without records is a valid answer.
* Cache: the Cache API of the Worker, 2 min fresh and 6 h last good copy (no KV). If the DGT fails, times out (8 s) or
  answers something that is not a DATEX II payload, the last good copy is served with `"stale": true` and the header
  `X-Live-Stale: 1`; with no copy the answer is `502 {"error": "upstream unavailable", "detail": ...}`.
* Size: the full file of 06-12-2026 (762 records, all kept) gives about 143 KB of JSON.
* Tests: `live/worker/test/traffic.test.mjs` and `traffic_fail.test.mjs` with
  `live/worker/test/fixtures/dgt_datex2_v37_excerpt.xml` (a verbatim excerpt of the real answer of 06-12-2026: the real
  header, 30 whole situations, 45 records, the real closing tag).

### projection.json

Built by `pipeline/build/projection.py` (REQUIRES `_world`). Every constant `web/js/geo/projection.js` needs to
reproduce `MapProjection` (lon/lat -> map km, Canarias inset): `r_earth_km`, `min_x`, `max_y`, `margin` (the `_world`
projection), `main_albers` `[lat1, lat2, lat0, lon0]`, and `insets` `[{name, box [lon0, lat0, lon1, lat1],
albers [lat1, lat2, lat0, lon0], frame [x0, y0, x1, y1] (main-Albers km, y up), tx, ty}]`. JS: `createProjection(doc)`
returns `{project(lon, lat) -> [x, y], hidden(lon, lat) -> bool}`; `hidden` is true for a mainland point that falls under
an inset frame and for an inset-region point outside its frame. `tests/test_projection_js.py` compares both sides
(max error 0.01 km).

## Spain: housing, migration and safety lenses; transparency files

**New lens ids** (`lenses.json`, groups `housing` (Vivienda), `people`, `safety` (Seguridad); built by `lenses.py`; each
lens is a ratio of weighted municipal sums per hex, null below COVERAGE_MIN = 0.9 of the hex population, never 0):
`non_primary_homes` (% of dwellings, Censo 2021), `tourist_homes` (% of dwellings, INE experimental, latest period
`tourist_period`), `tourist_beds` (per 100 inhabitants), `housing_density` (dwellings/km2), `immigration` (arrivals from
abroad per 1,000 inhabitants a year), `foreign_change` (foreign nationality 2021-2026), `born_abroad` (% of population),
`crime` (infracciones penales per 1,000, latest Balance closing) and `burglary` (burglaries in dwellings per 1,000). The
`foreign` lens now reads INE 65032. Crime and burglary only exist for the 427 municipalities Interior publishes, so only
hexes where those towns hold at least 90 % of the population have a value (137 of 1,949).
`counties.json` adds the columns `dwellings_total`, `non_primary`, `tourist`, `born_abroad`, `immigration`, `crime_rate`
(null = no data).

### Registered unemployment (SEPE): lens `unemployment`, counties column, front-page indicator

Sources `sepe_paro` (`pipeline/sources/sepe_paro.py`) and `ine_age` (`pipeline/sources/ine_age.py`); the lens is built by
`lenses.py`, the column by `explorer.py`, the indicator by `simple.py`.

- `sepe_paro`: the SEPE open-data CSV "Paro registrado por municipios", one file per year
  (`https://sede.sepe.gob.es/es/portaltrabaja/resources/sede/datos_abiertos/datos/Paro_por_municipios_<year>_csv.csv`,
  ISO-8859-1, `;`, a title line above the header, one row per municipality and month, INE 5-digit code). The latest published
  year and the one before it are fetched (a 12-month comparison). Months of the current year grow: `fetch --force` refreshes.
  Licence: the SEPE open-data legal notice (reuse allowed, commercial or not, RD 1495/2011) with these conditions: do not
  distort the meaning; cite "Origen de los datos: Servicio Público de Empleo Estatal"; give the date of the last update; do
  not suggest that the SEPE takes part, sponsors or supports the reuse. The wording is in the source's `SourceInfo.license`.
  Interim `sepe_paro`: `{"latest": "202610", "latest_label", "year_ago": "202510" | null, "months": [...], "labels",
  "municipalities": {ine: {"months": {YYYYMM: total | null}, "latest": {"men", "women", "sectors": {agriculture, industry,
  construction, services, no_previous_job}} | null}}, "national": {YYYYMM: {"sum", "municipalities", "secret"}}}`. Only counts,
  no personal data. **Secrecy**: the SEPE writes `<5` for 1 to 4 people. That is `null`, never 0 (a `0` in the file is a real
  0). The sex and sector splits are `null` as soon as one of their cells is `<5`. `national[*].sum` adds only the municipalities
  with a figure, so it is a little below the true total.
  **Merged municipalities**: the SEPE still publishes Cesuras (15026) + Oza dos Ríos (15063) and Cerdedo (36011) + Cotobade
  (36012) under their old codes, and gives the merged code Oza-Cesuras (15902) a false row of zeros and omits Cerdedo-Cotobade
  (36902). `sepe_paro.MERGED` adds the old codes into the merged INE code (a secret part makes the sum `null`) and drops the old
  codes.
- `ine_age`: INE table 68535 (Censo anual de población, municipality x sex x five-year age group x nationality, about 1 GB),
  streamed; only sex Total and nationality Total are kept. Interim `ine_age`: `{"period": "2026", "municipalities": {ine:
  {"pop", "pop_15_64"}}}` for the latest period. The current table has five-year groups (INE publishes single-year ages by municipality only up to 2022, table
  33859), so **16-64 cannot be built for the current year: the denominator is residents aged 15 to 64** (a third option
  beside the spec's 16-64 or total population; understates rates by about 1.7 % relative) (ten groups, 15-19 to 60-64; `null` if any group is missing). Population is on
  1 January of the period, unemployment is of the SEPE month: two dates, as in the tourist lenses.
- Lens `unemployment` ("Paro registrado", group `prosperity`, icon `l-income`, `pct`, `higher_is: bad`, source `sepe_paro`): hex value =
  sum(f x unemployed) / sum(f x residents 15-64) over the municipalities of the hex with both numbers, null below
  COVERAGE_MIN = 0.9 of the hex population (so hexes made of small towns under secrecy have no value). Fraction 0..1.
  The description carries the SEPE month and the population year; `lenses.json` attribution adds the SEPE credit.
- `counties.json`: last column `unemployment` (fraction 0..1, 4 decimals; `null` = secret `<5` or no 15-64 population).
- `simple.json`: indicator 15 (`mayor_pay` stays last), `unemployment` (`pct`, 1 decimal everywhere, `higher_is: "bad"`, icon 💼): `year` is
  the year of the SEPE month, `label` and `source` name the month ("Paro registrado (octubre de 2026)"); `meta.years.unemployment`
  is the year and `meta.unemployment_month` is `"2026-10"`. Province and nation values are population-weighted means of the
  municipal rates (as for `crime_rate`); `null` municipalities are left out.
- `check`: the national registered rate (sum of unemployed over residents 15-64, municipalities with both) must be 5 to 15 %
  (FAIL), no municipality above 60 % (FAIL), municipalities with a value at least 60 % (WARN), and the lens must cite the SEPE
  and table 68535.

### hospitales.json (Catálogo Nacional de Hospitales 2025)

Source `sanidad_cnh` (`pipeline/sources/sanidad_cnh.py`, `CNH_2025.xlsx`, sheet "DIRECTORIO DE HOSPITALES"); builder
`pipeline/build/hospitales.py` (needs `simple.json`); it also writes the interim `_hospitales` that `lenses.py` reads.
Licence: aviso legal of the Ministerio de Sanidad (reuse, commercial or not; do not distort the content; cite the source; give
the date of the last update). Attribution: "Origen de los datos: Ministerio de Sanidad, Catálogo Nacional de Hospitales 2025
(hospitales en funcionamiento a 31 de diciembre de 2024; fichero actualizado el 2025-10-28)". Only the name of the institution,
the municipality, the beds, the class of centre and the dependency are kept: addresses, phones, e-mails, postal codes and
centre ids are dropped when the xlsx is read.

- `meta`: `source`, `date`, `attribution`, `license`, `url`, `counts` (`hospitals`, `beds`, `with_beds`,
  `municipalities_with_hospital`, `municipalities`, `by_dependency` {pu, pr, ot: {hospitals, beds}}), `distance` (how `nearest`
  is measured), `dependency` (the mapping), `classes` ({short word: catalogue name}).
- `types`: `[{"id": "pu"|"pr"|"ot", "name", "color"}]`. Dependency codes 1 to 8 of the catalogue = público, 20 = privado,
  21 (mutuas) and 22 (ONG) = otro; a code the mapping does not know is "otro" and is counted, never guessed.
- `items[]`: `{"n" name, "m" INE code (first 5 of the catalogue's 6 digits), "b" beds, "f" class ("general", "especializado",
  "larga estancia", "salud mental", "otros"), "d" "pu"|"pr"|"ot", "x", "y"}`, sorted by municipality and beds (descending).
  `x`, `y` are the `simple.json` `munis_centroid` of the municipality (the box of `shapes`): the catalogue has no coordinates.
- `nearest`: `{INE: [km, index into items]}` for every municipality of `simple.json`: great-circle (haversine) kilometres, 1
  decimal, between the centroid (lon/lat, biggest ring) of the municipality and the centroid of the nearest municipality with a
  GENERAL hospital (class "general", C11) of at least 1 bed; `[0, i]` when it has one (`i` = its general hospital with most beds).
  Mental-health, long-stay and other specialised centres are not "the nearest hospital". A straight line: no sea, roads or
  travel time.
- Lenses (`lenses.json`, group `people`, source `sanidad_cnh`): `hospital_beds` ("Camas de hospital por 1.000 habitantes",
  `float`, `higher_is: good`; beds of the municipalities' hospitals over population, area-weighted like the other municipal sums,
  a municipality without hospital is a real 0) and `hospital_distance` ("Distancia al hospital más cercano", km,
  `higher_is: bad`; population-weighted mean of `nearest` km). Both cover every hex; both count all hospitals, private and
  long-stay included.
- `check`: 800 to 900 hospitals, file under 400 kB, every `m` known, `nearest` for all municipalities, beds > 0 for 95 % or
  more, no string that looks like a phone or an e-mail, `privacy_violations` clean.


### personajes.json (famous people born in each municipality)

Source `wikidata_personajes` (`pipeline/sources/wikidata_personajes.py`, SPARQL service and API of Wikidata, CC0 1.0, one query per
province and kind, split by the next digit of the INE code when a query times out); builder `pipeline/build/personajes.py` (needs
`simple.json`). People (instance of human). **Fame = number of WIKIPEDIA articles** of the person: the `*wiki` sitelinks that the
Wikidata API returns (`wbgetentities`, 50 items per call) minus Commons, Wikispecies, Wikidata, Meta and the like; Wikisource, Wikiquote
and the rest do not count. The SPARQL `wikibase:sitelinks` (all Wikimedia sites, always >= the Wikipedia count) is only a pre-filter
of the candidates (2 for the deceased, 30 for the living). Rule: deceased people (they have a date of death, P570) with **2 or more
Wikipedias** (5 gave 1,786 municipalities with a person and 3 gave 2,665: 2 is the highest threshold that keeps the check of 3,000
municipalities; at 1 the pre-filter would cut the people with a single link); living people only with
**30 or more Wikipedias**, and never under 18 (a living person with no known year of birth is dropped). A person with no year of
death who is not certainly dead by age (born less than 110 years ago, or with no birth year) shows like a living one, so it needs the
living rules too. Place of birth (P19) is an item with an INE code (P772) of 5 digits, or of 11 digits (an "entidad de población": first
5 digits = municipality; other lengths, e.g. a province code, are dropped), or, one or two levels up (P131), an item without any code
(parish, neighbourhood, district, building) located in one that has it (three query kinds: `d` direct, `v` one level, `w` two levels).
A person with several places of birth in different municipalities is listed in EACH of them (once per province, community and in the
Spanish list). The occupation shown is the item's Spanish Wikidata DESCRIPTION (API `props=descriptions`, cached in `data/raw/wikidata_personajes/people_desc.json`; empty, "persona", "ser humano", "humano", "humana", disambiguation and Wikimedia descriptions are useless, and so is any description with a digit (dates), with birthplace text ("nacido en") or without a word of 4+ letters; over 90 characters it is cut at the last ", " or " y " past the middle (else the last space), never on a trailing stop word, and gets "…"); fallback: the first P106 statement (order of the item) that has a Spanish label, also when the description trips the privacy check. A year of birth or
death is read from P569 / P570 only when the date has year precision or better (day, month, year); century and decade dates give
`null` (and `dead` stays true); a pair with death before birth or a life over 110 years shows neither year. No photos, no exact
dates, no birthplace text.

Format (`web/data/personajes.json`, about 1.1 MB, built by `python -m pipeline build personajes`):

- `meta`: `source` ("Wikidata"), `license` ("CC0 1.0"), `url`, `query_date`, `thresholds` {`deceased_min_wikipedias`, `living_min_wikipedias`,
  `living_min_age`}, `counts` {`people` (one per person), `municipalities`, `living`, `via_p131` (primary place through P131, one or two
  levels), `via_p131_two_levels`, `via_entity_code`, `several_places`, `listed_in_municipalities`, `unknown_code` (born in a code
  `simple.json` does not know, dropped), `dropped_by_rules`, `provinces`, `ccaa`}, `note` ("Personas con artículo en Wikipedia nacidas en
  el municipio según Wikidata; los vivos solo si tienen artículo en 30 Wikipedias o más"), `fame`, `fields`, `aggregate_fields`,
  `eswiki_base`, `via_p131` (how those people were assigned).
- `munis`: `{INE code: [[qid, name, birth_year | null, death_year | null, occupation | null, sitelinks, eswiki_title | null], ...]}`, up to
  10 per municipality, by `sitelinks` (ties by QID). **`sitelinks` is the number of Wikipedias** (the name is kept for the front end). `name` = Spanish
  label, else the first label of es, en, mul, ca, gl, eu, fr. `occupation` = the Spanish description of the item (e.g. "pintor barroco español"), else the first P106
  statement with a Spanish label (`null` if none). `eswiki_title` is the title of the Spanish Wikipedia article with underscores, not
  percent-encoded: URL = `meta.eswiki_base` + title; `null` = no Spanish article. A row with `death_year` null and a `birth_year`
  more than 110 years ago is a deceased person with an unknown (or imprecise) year of death; with a recent `birth_year`, a living one.
  A municipality with nobody is absent.
- `provinces` `{2 digits: top 15}`, `ccaa` `{code of simple.json: top 15}`, `national` (top 50): the same 7 fields plus the INE code of the
  municipality (8th, 5-digit string), one row per person (of several places, the best way of assignment, then the lowest code, inside
  that province or community; for Spain, over all of them).
- `check`: `meta.thresholds` equal to the owner's (the checker compares with the constants of the source, never with the file), 3,000 or
  more municipalities with a person, file under 2 MB, rows of exactly the allowed fields, no living-looking person under 30 Wikipedias,
  none under 18 or with no birth year, no deceased under 2, no death year before the birth year, lists sorted, sizes within 10 / 15 / 15 / 50,
  every code in `simple.json`, `privacy_violations` clean.

Every transparency file is built by `pipeline/build/transparency.py` and has `vintage`, `updated`, `note` and
`attribution` [{data, source, license}]. Only codes, public-body names and numbers (`check.privacy_violations` runs on
each file before it is written).

### nucleares.json (centrales nucleares de España)

Source `nucleares` (`pipeline/sources/nucleares.py`): the hand-checked `data/nucleares/centrales.yaml` (a JSON-valued YAML subset,
read by `core/miniyaml.py`) cross-checked with Wikidata (CC0, one SPARQL query by item id, cached in `data/raw/nucleares/wikidata.json`;
a coordinate more than 3 km away or another municipality code is printed as a warning, the yaml wins). Builder
`pipeline/build/nucleares.py` (needs `simple.json` and the map projection). Every fact in the yaml carries a source (`fuentes`:
title + https URL): MW (`f_mw`), start year (`f_inicio`), closure (`f_cese`) and site status (`f_estado`). A date no official
document gives would be `null` with the reason in `cese_nota`; today every date is sourced.

- `meta`: `date`, `attribution`, `rings` {`ring1_km` 10, `ring2_km` 30, `source`, `note`}: the PLABEN emergency planning zones (RD 1546/2004,
  annex: zona I = circle of 10 km, zona II = ring between 10 and 30 km; the RD is shown as repealed since 11-7-2023 by RD 524/2023 and the radii
  of the text now in force are NOT verified), `pgrr_note`, `counts` {`plants` (7 sites), `stores` (1), `operating_reactors` (7)}.
- `sources`: `{key: {titulo, url}}` for every key used by `f` and `f_estado`.
- `items[]`: `id`, `name`, `kind` ("central" | "almacen"), `estado` ("en funcionamiento" | "parada definitiva" | "en desmantelamiento" |
  "desmantelada"), `ine`, `muni` (name in simple.json), `lat`, `lon` (Wikidata P625), `x`, `y` (world map km: front page box =
  `shapes.from_world` s * x + dx), `owners` (legal entities), `nota`, `f_estado`, `mw_live` (net MW of the reactors still planned to run, else
  null), `reactors[]`: `n`, `mw` (NET, WNA/IAEA PRIS), `mw_bruta` (gross, MITECO or Enresa; null if unsourced), `inicio` (year of commercial start;
  for Vandellós I and Garoña the year the plant started, see `f.inicio`; José Cabrera 1969 per WNA, grid connection was 1968), `cese` (year it stopped, closed reactors), `previsto`
  (planned closure year, operating reactors; null when no official source gives it, with the reason in `nota`), `base` ("pgrr" = calendar of the 7th Plan General de Residuos Radiactivos, 2019 protocol ENRESA
  and owners; "autorizacion" = a newer operating authorisation; "real" = already closed), `nota`, `pgrr` ("YYYY-MM" of the PGRR table, null for closed),
  `f` {`mw`, `inicio`, `cese`}.
- Almaraz I and II: `previsto` 2030 with `base: "autorizacion"` (Orden TED/864/2026, BOE 14-8-2026: authorisation until 8-6-2030, requested by CNAT on
  30-10-2025); `pgrr` keeps the plan's 2027-11 and 2028-10. The Government says the closure of the whole fleet stays in 2035. The other five reactors
  use the PGRR table (apartado 1.5, p. 14 of the plan; the BOE of 8-1-2024 only publishes the approving resolution and says "entre 2027 y 2035").
- `near`: `{INE: [km, index into items]}` for the municipalities whose centroid is within `ring2_km` of a plant site (any status; not El Cabril):
  great-circle km, 1 decimal, 0 if the plant is inside the municipality; the nearest site wins.
- Front page: layer "Centrales nucleares" (`ly=nuclear`): marker per site (amber operating, grey otherwise), click card, PLABEN rings of the operating
  plants only with the layer on and zoom 3 or more; municipality panel line "Central nuclear de X a N km" from `near`. The WRI layer "Centrales
  eléctricas" still draws its own (older, coarser) nuclear points.
- `check`: 7 plant sites + El Cabril, file under 40 kB, 7 operating reactors each with a planned closure year and a reason, closed reactors with a
  shutdown year, every site INE code in `simple.json`, coordinates present, every fact points to a source with an https URL, rings 10/30 km
  with their source, `near` with valid distances.


### estaciones.json (estaciones de tren de Renfe)

Source `renfe_gtfs` (`pipeline/sources/renfe_gtfs.py`): the static GTFS of Renfe (CC BY 4.0), two zips cached in `data/raw/renfe_gtfs/`
(`cercanias.zip`, 15 MB, from `fomento_transit.zip`; `larga_distancia.zip`, 0.8 MB, from `google_transit.zip`). Builder
`pipeline/build/estaciones.py` (needs only the interim `renfe_gtfs`). Both feeds share their stop ids (same name and position), so a station is
one stop id. A stop is kept only if some trip calls there (`stop_times.txt`): `stops.txt` lists more stops than trains use. The Cercanías nucleus is
the first 2 digits of the `trip_id` (the rule `live/worker/src/transform.js` uses for the live trains; the 15 names are the same table as
`tools/renfe_routes.py`); a stop in the long and medium distance feed has the second service. Stops outside Spain are dropped: the 7 French stations of the TGV and border lines (Avignon, Nîmes, Montpellier, Narbonne, Perpignan, Cerbère, La Tor de Querol-Enveig) and the 5 Portuguese
ones (Porto Campanhã, Barcelos, Nine, Viana do Castelo, Valença do Minho). `in_spain` is the box of Spain minus two polygons of foreign land along the frontier
(`FRANCE`, `PORTUGAL` in the source); the check uses the same function, and a test holds the border stations (Irun, Portbou, Puigcerdà, Tui) on the Spanish side.
There are no trains in Canarias.

```jsonc
{ "meta": {"date": "2026-12-05", "attribution": "...", "license": "CC BY 4.0", "source": "https://data.renfe.com/",
           "ld_label": "Larga y Media Distancia", "counts": {"stations": 1487, "cercanias": 923, "ld": 991}},
  "nucleos": ["Asturias", "Barcelona", "..."],                  // 15 names, sorted; indexes below point here
  "items": [["Madrid-Atocha Cercanías", -3.6894, 40.4066, 1, [7]]] }
```

- `items[]`: `[name, lon, lat, ld, nucleos]` sorted by name; `lon`, `lat` 4 decimals (about 10 m); `ld` 1 if the long and medium distance feed has a
  call there; `nucleos` = indexes into `nucleos` of the Cercanías networks that call there (a few stations have 2; empty if none). Every item has
  at least one service. The front page projects `lon`, `lat` with `projection.json` (as it does for the petrol stations).
- Front page: layer "Estaciones de tren" (`ly=stations`): loaded only when the layer is turned on; 1,487 points (more than 500) are drawn on the top
  canvas, no DOM markers; tooltip = station name and service ("Cercanías de Madrid", "Larga y Media Distancia"); credit in the sources line.
- `check`: 1,000 stations or more, each with a name, a position in Spain and a service, 15 distinct nuclei, none in Canarias, file under 120 kB,
  `counts` equal to the items, licence and credit in `meta`.


### radares.json (radares de la DGT)

Source `dgt_radares` (`pipeline/sources/dgt_radares.py`): the DATEX II 1.0 file `PredefinedLocationsPublication/radares` of the DGT's National
Access Point (licence "Creative Commons Attribution" on the dataset page; terms of use at `https://www.dgt.es/contenido/aviso-legal/`), cached as
`data/raw/dgt_radares/radares.xml` (2 MB). Builder `pipeline/build/radares.py` (needs only the interim `dgt_radares`). The file has two sets:
`CabinasCinemometro` (690 fixed cameras, a point each) and `CinemometrosVelocidadMedia` (47 average-speed sections, a segment each). The road is
`roadNumber`, the kilometre point is `referencePointDistance` (metres in the file, km here), the direction is `directionNamed` (named for about 4 of
10; the rest have none and the layer says nothing about it). A section is placed at the middle of its two ends and keeps the kilometre points of
both. The DGT does not cover Cataluña or the Basque Country (they have their own traffic services): no camera there, and `meta.note` says so. 21
cameras share road, kilometre point and type with another (kept: the inventory has them as separate entries). The file's own `publicationTime`
is kept as `meta.published`; it is older than the download date.

```jsonc
{ "meta": {"date": "2026-12-05", "published": "2025-12-18", "attribution": "...", "license": "CC BY", "source": "https://nap.dgt.es/en/dataset/radares-fijos-dgt",
           "terms": "https://www.dgt.es/contenido/aviso-legal/", "note": "La DGT no cubre Cataluña ni el País Vasco (...)",
           "counts": {"total": 737, "fixed": 690, "section": 47}},
  "kinds": ["Radar fijo", "Radar de tramo"],
  "items": [["A-2", -1.9449, 41.3033, 0, 202.33, null, "Zaragoza"]] }
```

- `items[]`: `[road, lon, lat, kind, km, km_end, direction]` sorted by road, then km; `lon`, `lat` 4 decimals (about 10 m); `kind` indexes `kinds` (0 fixed,
  1 section); `km` the kilometre point (the start of a section); `km_end` the end of a section (`null` for a fixed camera); `direction` the named
  direction of travel, title-cased, or `""`. The front page projects `lon`, `lat` with `projection.json` (as it does for the stations).
- Front page: layer "Radares de la DGT" (`ly=radars`): loaded only when the layer is turned on; 737 points (more than 500) are drawn on the top
  canvas, no DOM markers (a red circle for a fixed camera, a violet diamond for a section); tooltip = road, type, kilometre point and direction;
  the credit and the coverage note (no Cataluña, no País Vasco) are in the sources line.
- `check`: 500 cameras or more, each with a road, a position in Spain, a type and a kilometre point, the two type names, `counts` equal to the items,
  file under 90 kB, licence, DGT credit, https source and the coverage note in `meta`.

### recarga.json (puntos de recarga eléctrica del MITERD)

Source `miterd_recarga` (`pipeline/sources/miterd_recarga.py`): the DATEX II 3 file `miterd/EnergyInfrastructureTablePublication/electrolineras.xml` of the DGT's
National Access Point, whose data owner is the Ministerio para la Transición Ecológica y el Reto Demográfico (MITERD); cached as
`data/raw/miterd_recarga/electrolineras.xml` (84 MB, updated every 24 h). Builder `pipeline/build/recarga.py` (needs only the interim `miterd_recarga`).
Licence and terms, as read on 05-12-2026: the NAP dataset page (`nap.dgt.es/en/dataset/puntos-de-recarga-electrica-para-vehiculos`) says "License: Creative Commons
Attribution" and "Condition for use: https://www.dgt.es/contenido/aviso-legal/" (that notice covers the DGT portal and does not restrict the data); the MITERD record of the
same dataset in the CODSI catalogue of the IDEE (`idee.es/csw-codsi-idee/srv/api/records/spaminPuntosRecarga`) says "Sin limitaciones al acceso público", "No se aplican
condiciones de acceso y uso" and "MITERD CC BY 4.0" (`https://creativecommons.org/licenses/by/4.0/`). The credit is "Puntos de recarga: MITERD, Punto de Acceso Nacional (CC BY 4.0)."
No key, no captcha, no login. The file has 12,178 `energyInfrastructureSite` (36,204 `refillPoint`, 43,415 `connector`). A site is a place: operator (`fac:operator`, always a
company or an institution: 163 names), address lines (`Dirección`, `Municipio`, `Provincia`, `Comunidad Autónoma`), a point (`coordinatesForDisplay`) and its charging points.
`process` keeps per site: position (4 decimals, about 10 m), the operator, the municipality (the INE order "Acebeda, La" is turned into "La Acebeda"), the highest
`maxPowerAtSocket` of its connectors (watts in the file, kW here), the number of charging points and the number of connectors. It keeps no site name, no street, no postcode
and no opening hours (a site name is free text). A site outside the box of Spain, with no operator, no municipality or no charging point is dropped (none today).

```jsonc
{ "meta": {"date": "2026-12-05", "published": "2026-12-05", "attribution": "...", "license": "CC BY 4.0",
           "source": "https://nap.dgt.es/en/dataset/puntos-de-recarga-electrica-para-vehiculos", "terms": "https://creativecommons.org/licenses/by/4.0/",
           "counts": {"sites": 12178, "points": 36204, "connectors": 43415}},
  "operators": ["Abb E-Mobility, S.L.U.", "..."],          // 163, sorted, unique
  "municipalities": ["Abadiño", "..."],                      // 2123, sorted, unique
  "items": [[-15.6088, 27.7514, 143, 1013, 22.2, 4, 4]] }   // [lon, lat, operator index, municipality index, kW or null, points, connectors]
```

- `items[]` sorted by latitude, then longitude; `kW` is the highest connector power of the site (a whole number when it is whole). The front page projects `lon`, `lat`
  with `projection.json` (as it does for the radars).
- Front page: layer "Puntos de recarga eléctrica" (`ly=chargers`, group "Energía" of the Capas panel, after the petrol stations): loaded only when the layer is turned on;
  12,178 points (more than 500) are drawn on the top canvas, no DOM markers, in two batches: a bright green circle for sites of 50 kW or more and a lighter one for the rest
  (each theme has its own greens, with the theme halo as outline); tooltip = operator, municipality, "hasta N kW", points and connectors; the credit is in the sources line.
- `check`: 500 sites or more, each with a position in Spain, valid operator and municipality indexes, a power or null, 1 or more points; unique non-empty names;
  `counts` equal to the items; file under 650 kB; licence, MITERD credit and an https source in `meta`.

### aguas_bano.json (zonas de aguas de baño del MITECO)

Source `miteco_aguas_bano` (`pipeline/sources/miteco_aguas_bano.py`): the census of bathing water zones 2025 of the MITECO (data of Náyade, Ministerio de Sanidad), the zip
`censoaguasbano_2025.zip` (shapefile `ProtectedAreaPoint`, INSPIRE schema, WGS84), placed by hand in `data/raw/miteco_aguas_bano/` (`fetch` only checks that it is there;
`process` writes its manifest entry with the MITECO download page as `url` and `placed_by_hand`). Builder `pipeline/build/aguas_bano.py` (needs only the interim).
The DBF has `lon` and `lat`, so the .shp is not read. 2,304 rows; 8 are not alive (`endLife` set and `wEvolution` = `deletion`) and are dropped; 0 fall outside the box of Spain with
Canarias (lon -18.5 to 4.5, lat 27.5 to 44). Name = `nameText`, or `nameTxtInt` when `nameText` has a `?` (330 rows: the source lost a character); the text is kept as the source writes it
(upper case, with the sampling point suffix `PM1`). Type from `spZoneType`: coastalBathingWater `costa`, riverBathingWater `rio`, lakeBathingWater `lago`, transitionalBathingWater `transicion`.
The file has no water quality. Licence: NOT CC BY. MITECO legal notice (`https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html`, Ley 37/2007 and RD 1495/2011): reuse is
allowed citing the source, without suggesting endorsement and keeping the date of the data.

```jsonc
{ "meta": {"date": "2026-12-08", "year": 2025, "attribution": "Zonas de baño: MITECO, censo de zonas de aguas de baño 2025 (datos de Náyade, Ministerio de Sanidad). Datos reutilizados según el aviso legal del MITECO (Ley 37/2007), citando la fuente; no es CC BY.",
           "license": "Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011)", "source": "https://nayadeciudadano.sanidad.gob.es/", "terms": "https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html",
           "counts": {"total": 2296, "costa": 1926, "rio": 164, "lago": 109, "transicion": 97, "source_rows": 2304, "not_alive": 8, "outside_spain": 0}},
  "types": ["costa", "rio", "lago", "transicion"],
  "items": [["ES512M160766", "PLAYA DE SANT FELIU PM1", 3.0312, 41.7801, 0]] }
```

- `items[]`: `[id, name, lon, lat, type]` sorted by `id` (`thematicId`, unique); `lon`, `lat` 5 decimals; `type` indexes `types`.
  The front page projects `lon`, `lat` with `projection.json` (as it does for the radars).
- `check`: 2,296 zones within 5 %, each named (no `?`), with a position in the box and a valid type; the count equals the rows the interim kept; no duplicate ids; the four types;
  `counts` equal to the items; file under 200 kB; MITECO and Náyade credit, Ley 37/2007 licence and an https source in `meta`; no em dash.

### depuradoras.json (depuradoras de aguas residuales urbanas del MITECO)

Source `miterd_edar` (`pipeline/sources/miterd_edar.py`): the urban waste water treatment plants of the MITECO, questionnaire 2023 of Directive 91/271/EEC, the zip `depuradorasq2023.zip`
(shapefile `Depuradoras_Aguas_Residuales_Urbanas_Q2023`, WGS84), placed by hand in `data/raw/miterd_edar/` (same manifest rule as above). Builder `pipeline/build/depuradoras.py`.
The DBF has no coordinates: `pipeline/core/shapefile.py::read_points` reads the Point geometry of the .shp (100-byte header; per record an 8-byte big-endian header, then int32 LE type 1 and two float64 LE
`x` = lon, `y` = lat), in DBF order. 2,357 rows: `uwwState` 1 (active) 2,322, `uwwState` 0 35 (dropped); 0 outside the box of Spain. Of the 2,322 active, 183 are placeholders of an agglomeration
without a plant (`Leyenda` "Sistemas de colectores sin depuradora", names "SIN EDAR ..."): they are not plants, so they are left out and counted in `counts.sin_depuradora`; 2,139 plants are kept. Per plant: `uwwLoadEn` (entering load, population equivalents),
`uwwCapaci` (capacity; null when empty, 17 rows), `Leyenda` as given, treatment (`mas_riguroso` if `uwwOtherT`, `uwwNRemov` or `uwwPRemov` is `true`, else `secundario` if `uwwSeconT`, else `primario` if `uwwPrimaT`, else null),
and `bad` from `uwwBadPf` (`true`, `false`, or null when empty): the plant's performance as it declared it in the 2023 questionnaire, not a measurement. Licence as for the bathing waters (MITECO legal notice, Ley 37/2007, not CC BY).

```jsonc
{ "meta": {"date": "2026-12-08", "year": 2023, "attribution": "Depuradoras: MITECO, depuradoras de aguas residuales urbanas, cuestionario 2023 de la Directiva 91/271/CEE. Datos reutilizados según el aviso legal del MITECO (Ley 37/2007), citando la fuente; no es CC BY.",
           "license": "Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011)", "source": "https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/situacion-q2023.html", "terms": "https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html", "note": "...",
           "counts": {"total": 2139, "treatment": {"primario": 26, "secundario": 778, "mas_riguroso": 1335, "none": 0}, "bad": {"true": 135, "false": 2000, "null": 4}, "source_rows": 2357, "not_active": 35, "outside_spain": 0, "sin_depuradora": 183}},
  "sizes": ["< 2.000 h.e.", "2.000-10.000 h.e.", "10.000-150.000 h.e.", "> 150.000 h.e.", "Sistemas de colectores sin depuradora", "Carga desconocida"],
  "treatments": ["primario", "secundario", "mas_riguroso"],
  "items": [["ES10030020001010E", "AGOST", -0.63584, 38.42565, 5376, 11997, 1, 2, false]] }
```

- `items[]`: `[code, name, lon, lat, load, capacity, size, treatment, bad]` sorted by `code` (`uwwCode`, unique); `size` indexes `sizes`; `treatment` indexes `treatments` or is `null`; `bad` is `true`, `false` or `null`.
  The front page projects `lon`, `lat` with `projection.json`.
- `check`: 2,139 plants within 5 %, each named, with a position in the box and valid load, capacity, size, treatment and `bad`; the count equals the rows the interim kept; no duplicate codes; `counts` equal to the items;
  file under 320 kB; MITECO credit, Directive 91/271/CEE, Ley 37/2007 licence and an https source in `meta`; no em dash.

### canales.json (canales de TV y radio con señal directa)

Source `tdtchannels` (`pipeline/sources/tdtchannels.py`): the two public lists of TDTChannels (`https://github.com/LaQuay/TDTChannels`, licence Apache-2.0),
`https://www.tdtchannels.com/lists/tv.json` and `radio.json`, cached in `data/raw/tdtchannels/` with sha256 and url in the manifest. Each list has `countries` (`Spain`, `International`),
each country `ambits` (a group: "Generalistas", "Andalucía"...), each ambit `channels` with `name`, `logo`, `web`, `epg_id` and `options` (`format` m3u8, mp3, aac, stream or youtube, `url`, `geo2`, `res`, `lang`).
`process` keeps only `Spain` (the `International` country is dropped) and only `name` and `options` (no logos, web pages or EPG). Builder `pipeline/build/canales.py`.
TV: the first option whose address is https, ends in `.m3u8` (query ignored) and has no `[placeholder]`; a channel without one is left out (267 of 468 have one). Then the addresses of `data/canales/sin_senal.json` are left out too (see below): 219 TV channels stay. Radio: the first https option in format mp3, aac,
m3u8 or `stream` (icecast), without placeholders (899 of 923). `n` counts the kept rows 1..N in list order, without gaps. The groups are the national ones of the list (Generalistas, Informativos, Deportivos, Infantiles, Eventuales, Streaming;
Populares, Musicales, Deportivas) and the 19 communities and autonomous cities; the community of a row is its INE code (`01` Andalucía ... `19` Melilla), `null` in a national group.
Ambit: the list does not separate regional from local. `Autonómica` = the public regional broadcasters, by the start of the name (whole words, case-insensitive) from the tuple `REGIONAL_PREFIXES` in the builder
(Canal Sur, Aragón TV/Radio, TV Canaria, CMM, TV3/3Cat/Catalunya Ràdio, Telemadrid/LaOtra/Onda Madrid, À Punt, Canal Extremadura, TVG/Radio Galega, IB3, TPA/RPA, ETB/EITB/Euskadi Irratia, RTVCE; `La 7` and `La 7+` of Murcia by exact name;
names ending in `(ETB On)` or `(Canal Extremadura)`), plus, only inside a community group, the territorial centres of RTVE ("La 1 Catalunya", "Radio Nacional Murcia", "Radio 5 ...", "Ràdio 4"). The rule applies in any group
(Catalunya Ràdio is listed under "Populares"). Otherwise: `Nacional` (Generalistas, Populares), `Temática` (the other national groups) or `Local` (the rest of a community: municipal, private,
institutional channels; the label means "the rest"). Navarra Televisión and Ceuta TV are not in the tuple (public ownership not checked). No logos. The TDTChannels list needs credit: `meta.source`, the README table and `sources.json` carry it.

```jsonc
{ "meta": {"source": "TDTChannels (Apache 2.0)", "source_url": "https://github.com/LaQuay/TDTChannels", "licence": "Apache-2.0", "fetched": "2026-12-08", "list_date": "2026-12-06", "no_signal_probed": "2026-12-09T20:06Z",
           "counts": {"tv": 219, "radio": 899, "tv_listed": 468, "radio_listed": 923, "tv_no_signal": 48, "tv_by_ambit": {"Nacional": 8, "Autonómica": 48, "Local": 133, "Temática": 30}, "radio_by_ambit": {}, "tv_by_group": {}, "radio_by_group": {}},
           "note": "Las señales se reproducen desde el servidor de cada cadena; esta web no aloja ni retransmite nada."},
  "groups": ["Generalistas", "Informativos", "Andalucía"],
  "tv": [[1, "La 1", 0, 0, null, "https://rtvelivestream.rtve.es/rtvesec/la1/la1_main_dvr.m3u8", null]],
  "radio": [[1, "Canal Sur Radio", 0, 1, "01", "https://example.invalid/stream.mp3"]],
  "ambits": ["Nacional", "Autonómica", "Local", "Temática"] }
```

- `tv[]`: `[n, name, group, ambit, community, hls, geo]`; `radio[]`: `[n, name, group, ambit, community, url]`. `group` indexes `groups` (shared by both lists), `ambit` indexes `ambits`, `geo` is the `geo2` of the option
  (a country code when the channel is geo-blocked) or `null`. A page reads `hls` with hls.js (it needs CORS) or natively; a radio `url` plays in a plain `<audio>`.
- No signal: `data/canales/sin_senal.json` (tracked, hand-run) = `{note, probed, origin, hls: [sorted unique addresses]}`, the TV addresses whose stream did not play from the site (state `dead` of `tools/probe_canales.py`: HTTP error,
  no connection or not a playlist). The builder drops TV rows whose address is in it BEFORE numbering (`n` stays 1..N), counts them in `meta.counts.tv_no_signal` and writes the probe date in `meta.no_signal_probed`;
  the counts by ambit and group are of the kept rows. It is keyed by ADDRESS: if TDTChannels changes a channel's address, the channel comes back by itself. Channels in state `nocors` stay (they play where HLS is native, e.g. Safari). Radio is not probed.
  Refresh: `uv run python tools/probe_canales.py --list` (probes every TV candidate of the builder, also the excluded ones, then rewrites the file) and rebuild; `--from probe.json` writes the file from a saved result.
- `check`: TV and radio counts within 30 % of 219 and 899; `tv + tv_no_signal <= tv_listed`; no `tv` address is in `sin_senal.json`; every row with its fields, a valid group and ambit; numbers 1..N without gaps; every address https without `[` `]`; every TV address an `.m3u8`;
  some `Autonómica` rows; the four ambits; `counts` equal to the rows; credit (TDTChannels, Apache-2.0, https source, note) in `meta`; file under 450 kB; no em dash.

### capas.json (counts of the layers of the map)

Builder `pipeline/build/capas.py` (`uv run python -m pipeline build capas`; reads `simple.json`, `resources.json`, `nucleares.json`, `hospitales.json`,
`estaciones.json`, `radares.json`, `recarga.json`, `aguas_bano.json` and `depuradoras.json`, so it needs no download). The "Capas" panel of `mapa.html` prints the number of elements of each layer from this file. Deterministic, under 2 kB.

```jsonc
{ "meta": {"note": "..."},
  "layers": {"airports": {"count": 42}, "ports": {"count": 30}, "heritage": {"count": 48}, "trains": {"live": true}, "planes": {"live": true},
             "weather": {}, "energy": {"count": 185}, "nuclear": {"count": 8}, "hospitals": {"count": 848}, "fuel": {}, "chargers": {"count": 12178}, "stations": {"count": 1487}, "radars": {"count": 737}, "quakes": {"live": true}, "gdacs": {"live": true}, "aire": {}, "bano": {"count": 2296}, "edar": {"count": 2139}} }
```

- Always the 14 layers of the page (`LAYER_KEYS` of `home.js`), in that order. `count` = the elements the page draws for the layer (energy: plants with a position and a known type;
  nuclear, hospitals: items with a position; airports, ports, heritage: `simple.json` `points`; stations: `estaciones.json` items; radars: `radares.json` items; chargers: `recarga.json` items; bano: `aguas_bano.json` items; edar: `depuradoras.json` items). `live: true` = trains and planes
  in the air and the quakes of the relay, no number. `{}` = the layer is fetched from a service on the day (petrol stations, weather, air quality): the page prints nothing. A number is never invented.
- `check` (FAIL level): the 14 layers in order; each is `{}`, `{live}` or `{count}` with a positive integer; the counts equal what the layer files hold now; under 2 kB.
- The page fetches it on its own, after the map has painted; if it is missing the panel shows the layers without numbers.


### buscar.json (municipality search index)

Builder `pipeline/build/buscar.py` (`uv run python -m pipeline build buscar`; reads `simple.json` only, so it needs no download). Purpose: the search box of the
sidebar. The browser loads it lazily, on the first focus of the box, so the front page does not pay for it. Deterministic, a projection of `simple.json` and nothing new.

```jsonc
{ "provinces": {"01": "Araba/Álava", "41": "Sevilla"},
  "rows": [["01001", "Alegría-Dulantzi", "01", "16", 2981], ["41091", "Sevilla", "41", "01", 700002]] }
```

- `provinces` = `simple.json` `provinces`, code -> name. `rows` = the first FIVE columns of `simple.json` `munis.rows`, same order: `[code, name, province_code, ccaa_code, population]`.
  Codes are strings; population is an integer or `null`. The search ranks by `rows[i][4]`, so the five columns do not change.
- `check` (FAIL level): the same number of rows and the same codes in the same order as `simple.json`; each row equals the first 5 columns of its `simple.json` row; every province code is in `provinces`;
  41091 is "Sevilla" with a population over 600000.

### municipios_geo.json (municipality outlines in lon/lat)

Builder `pipeline/build/municipios_geo.py` (`uv run python -m pipeline build municipios_geo`; reads the interim `gisco_lau` and `simple.json`). Purpose: the municipality layer of the MapLibre map, in plain WGS84.
Source: Eurostat GISCO LAU 2024 1:1 million, the same outlines as `silueta/` but not projected.

```jsonc
{ "type": "FeatureCollection",
  "features": [{"type": "Feature", "id": 41091, "properties": {"c": "41091"},
                "geometry": {"type": "Polygon" | "MultiPolygon", "coordinates": [[[-5.99, 37.39], ...]]}}] }
```

- One feature per municipality code of `simple.json` (8132). `id` = integer of the INE code (MapLibre feature-state needs a number); `properties.c` = the 5-digit string.
- Coordinates are lon/lat rounded to 4 decimals (about 10 m). Rings are closed (first == last); outer rings counter-clockwise, holes clockwise (RFC 7946). The interim file does not mark holes, so the builder finds them by nesting.
- Simplification: Douglas-Peucker with `EPS_DEG` degrees, 0 (none) today. A ring with fewer than 4 points after simplification is dropped, never the largest ring of a municipality. Measured (raw / gzip -9 bytes / rings dropped):

| eps (deg) | raw | gzip | rings dropped |
|---|---|---|---|
| 0 | 5057229 | 1195260 | 0 |
| 0.0002 | 4991840 | 1178956 | 0 |
| 0.0005 | 4739503 | 1109988 | 0 |
| 0.001 | 4517343 | 1049301 | 1 |

- `check` (FAIL level): the file parses; the feature count and the code set equal `simple.json` munis; every `id` equals `int(properties.c)`; every ring is closed with 4 points or more;
  every coordinate is inside Spain's bounds (lon -18.5..4.6, lat 27.4..44.0); winding is right; gzip size <= 1,300,000 bytes.
- Licence: Eurostat GISCO, (c) EuroGeographics, non-commercial use; outside the MIT licence of this project (same notice as `silueta/`).

### safety.json

```jsonc
{ "years": ["2024", "2025"],
  "typologies": [{"key": "total", "label": "...", "additive": false}],   // 19 rows
  "national": {"population": 49618585, "population_year": 2026, "2025": {"total": 0, "theft": 0}},
  "ccaa": {"AN": {"name": "...", "population": 0, "2024": {}, "2025": {}}},
  "provinces": {"41": {"name": "...", "population": 0, "2024": {}, "2025": {}}},
  "municipalities": {"41091": {"name": "...", "population": 0, "2024": {}, "2025": {}}} }  // 427 towns
```

`total` already includes every other typology (`conventional` + `cybercrime`; the rest are parts of those), so consumers
read `total` and never sum the typologies. `population` is the Censo anual 2026, not the year of the facts. A missing
count is `null`, never 0. 2024 values come from the 2025 closing (which restates 2024).

### sueldos.json

Pay of the public sector. Built by `pipeline/build/sueldos.py` (REQUIRES `ispa`) from `data/sueldos/tablas.yaml` (COMMITTED, typed
from the primary documents) and the `ispa` interim; sources `hacienda_sepg`, `gencat_mossos`, `boe_sueldos`, `ine_salarios` only download
the documents (`pipeline/sources/sueldos_docs.py`), `ispa` (`pipeline/sources/ispa.py`) also parses them. Under 60 kB (`check` fails above).
Euros are gross per year. All text is Spanish.

```jsonc
{"meta": {"sources": [{id, editor, vintage}],   // the licence texts are in sources.json, by id
           "creditos": ["Origen de los datos: Ministerio para la Transformación Digital ... Última actualización del fichero: 13-11-2026.", "..."],
           "updated": "2026-11-13", "nota"},
 "grupos": [{"id": "gobierno|policia|justicia|funcionarios|cargos_autonomicos|salario_sector", "titulo", "nota",
             "filas": [{"cuerpo", "cargo", "importe", "ano", "ccaa"?: "13", "componentes"?: {"base", "destino", "especifico"},
                        "nota"?: 3,        // index into the top-level "notas" (the same note sits on many rows)
                        "fuente": "ispa",  // an id of sources.json
                        "doc": 2,          // index into "documentos": the file the number was read in
                        "comprobado": "..."}]}],   // the literal text read in that document
 "notas": ["..."], "documentos": [{"fuente", "url"}],
 "alcaldes": {"ano": 2024, "n_con_dato": 6934, "n_sin_remitir": 1195, "mediana", "maximo", "por_dedicacion": {...}, "nota",
              "tope_por_tramo": [{"tramo", "tope", "ano": 2023, "desde"?, "hasta"?, "dedicacion"?, "fuente"}], "tope_nota"},
 "omitidas": [{"que", "motivo"}]}
```

- `ccaa` (INE code of the autonomous community, as in `states.json`) is on the rows of cargos autonómicos and of the A1 average of
  the civil servants by community, for a map of communities. `componentes` (base = base pay with the 2 extra pays, destino,
  especifico) is on the Mossos, the Guardia Civil / Policía Nacional and the Secretario de Estado rows; it adds up to `importe`.
- Guardia Civil and Policía Nacional rows are a FLOOR computed by the project (base and destino of 2026 + the general component of the
  specific of 2005 not updated; no singular, productivity or trienios), and say so in their note. Mossos rows are the Generalitat's
  `total_anual` of 2026 for the ordinary categories (the "segona activitat" rows are left out, the "a extingir" ones are labelled).
  Justice rows are base pay only. The civil-servant averages of the communities are general-administration posts without
  personal complements and exclude País Vasco and Navarra. EAES sections P and Q mix public and private employment.
- `alcaldes`: count of the town halls with data (all of them, matched or not) and without, the median (5,744.53: the average of the two
  middle values; zeros are real zeros) and the cap table of the Ley 31/2022, DA 27, labelled "tope legal 2023": the cap of the
  highest-paid member of a corporation by population band, the 2023 amounts with the 2023 budget extended (the 2026 cap may be 1.5 %
  higher: not verified). Under 1,000 inhabitants the cap depends on the dedication (75 / 50 / 25 %); ISPA only says "parcial", so there is
  no denominator. The mayor's pay per municipality is the `mayor_pay` indicator of simple.json, not here.
- `omitidas`: numbers left out and why (no data sent, no published table).
- NO personal names: ISPA files have none and none are added. A town hall has one mayor, so a municipal figure is the pay of an
  identifiable person; the project shows the official figure with its source and nothing else about the person.
- `comprobado`: a row's segments are separated by `" || "`; a segment may start with `file.ext: ` when it was read in another
  cached document. `tests/test_sueldos.py` re-reads every segment in `data/raw` when the documents are cached (and the builder prints how
  many it found). Mossos rows: the dataset columns `categoria | grup | nivell | sou | complement_de_destinaci | complement_espec_fic | total_anual`.

`ispa` interim (`data/interim/ispa.json`, git-ignored): `{"ano", "last_modified" (mayors file), "files_last_modified" ({file: ISO date}), "alcaldes": [{name, province, ccaa, dedicacion, total, code}],
"sin_remitir": [{name, province, ccaa, habitantes, code}], "ccaa_cargos": [{ccaa, cargo, n, retribucion}], "match": {alcaldes, matched, rate},
"unmatched": [...]}`. `code` is the INE code joined by normalised name + province against `gisco_lau` (accents, articles last
("Coruña, A"), the two co-official names of "Alacant/Alicante"; 13 reviewed exceptions in `ALIASES`): all 6,934 mayors and all 1,195 town
halls without data (6,934 + 1,195 + Ceuta, Melilla and Formentera = the 8,132 of gisco_lau). 99.84 % of the mayors join without an alias (11 rows need one); the
last pair, ISPA "Alfarp" = gisco_lau "Alfarb" (46026), is inferred: it is the only València row left on each side. The total is read by
column position (the Barakaldo row has an extra empty cell).

### boja.json

`{"years", "sections": [{id, name}], "by_year_section": {year: {section_id: n}}, "by_organisation": [{name, counts:
{year: n}}]}`. Counts of dispositions only; no titles. Non-public issuers are grouped as "Otros emisores".

### contracts_junta.json

`{"years", "amount_basis", "year_meaning", "thresholds_eur": [15000, 40000], "provinces": {"41": {name, year: {n, amount,
single_bidder, bidders_known, under_15k, under_40k, band_15k, band_40k}}}, "unassigned": {sin_provincia|otros: {...}},
"organs": [{name, by_year}]}`. Amounts are award amounts without VAT. The single-bidder share uses `bidders_known` as denominator.
No winners and no titles are read.

### pmp.json

Days that the public administrations take to pay their suppliers (Periodo Medio de Pago, Ministerio de Hacienda, Central de
Información). Source `hacienda_pmp` (`pipeline/sources/hacienda_pmp.py`: one xlsx per month, `.../cdi/pmp/publicacion-pmp-YYYY-MM.xlsx`,
from 2024-08; sheets "Tabla 4.1" for the 17 CCAA and "Tabla 5.2" for the local entities), builder `pipeline/build/pmp.py`
(`uv run python -m pipeline fetch hacienda_pmp`, `process hacienda_pmp`, `build pmp`). About 35 kB. Hacienda fills the newest files in place, so `fetch` always downloads the last 3 months again (older months stay cached; `--force` redownloads all).

```jsonc
{
  "meta": {"source": "Ministerio de Hacienda (Central de Información): Periodo Medio de Pago a proveedores", "attribution": "Origen de los datos: Ministerio de Hacienda, septiembre de 2026", "license", "url",
           "latest_month": "2026-09", "latest_label", "published_through": "2026-10", "legal_limit_days": 30, "unit": "días",
           "counts": {"months", "ayuntamientos", "provinciales", "ccaa"}, "unmatched": 0, "provinciales_without_figures": ["Consejo Insular de Formentera"], "note"},
  "months": ["2024-08", "...", "2026-09"],                      // ascending; one value per month in every series below
  "ayuntamientos": {"28079": {"n": "Madrid", "s": [15.53, 16.42, "..."]}},   // INE code -> INE name + days per month, null = no figure
  "provinciales": {"Diputación Prov. de Almería": [19.32, 18.19, "..."]},          // diputaciones, consejos, cabildos, as Hacienda names them
  "ccaa": {"Andalucía": [25.18, "..."]}
}
```

- Town halls: the ~106 that report every month. The plain monthly files list only these; the quarterly files (March, June,
  September, December) list all ~8,100, and this file keeps only the monthly ones (the quarter months still carry their value).
- INE code by exact normalised name + province against `gisco_lau` (Hacienda writes the article last, "Ejido (El)"; one hand-checked
  alias, Palma). A row that does not match is counted in `meta.unmatched` and left out, never guessed (0 at the last build).
- `null` = empty cell or "Sin datos", never 0. The data is published about 2 months late: the file of the newest month exists
  but is empty, so `months` ends at the newest month with a figure (`latest_month`) and `published_through` is the newest file.
- Provincial entities are keyed by name. Lanzarote's cabildo is "Cabildo Insular de Lanzarote" in 2024-08..2026-06 and "Cabildo
  Insular de Lanzarote y La Graciosa" from 2026-07 (never both in one month): `PROVINCIAL_ALIASES` in `hacienda_pmp.py` (province
  code + exact old name -> current name, hand-checked, no fuzzy match) merges them into one series under the current name.
  Formentera's consejo is listed in every file but never has a figure (all cells empty), so it is left out and named in
  `meta.provinciales_without_figures`. Cells are text with decimal commas in some files; both forms are read.
- Real values go above 400 days (Jaén 690.62 in 2024-08, Parla 432.32 in 2024-12). `check` accepts 0-1000 and notes the series above 400.
- Licence: Hacienda's aviso legal allows commercial and non-commercial reuse (Real Decreto 1495/2011) if the source is cited
  ("Origen de los datos: Ministerio de Hacienda"), the date of the last update is mentioned, the meaning is not distorted and no
  endorsement is suggested. It excludes nothing about raw data.


### deuda_viva.json

Deuda viva of every town hall at 31 December, in euros (Ministerio de Hacienda, Central de Información). Source `hacienda_deuda_viva`
(`pipeline/sources/hacienda_deuda_viva.py`: one workbook per year, sheet "Datos", amounts in miles de euros; the links change every year, so
`fetch` reads them from the index page `.../CDI/Paginas/SistemasFinanciacionDeuda/InformacionEELLs/DeudaViva.aspx`), builder
`pipeline/build/deuda_viva.py` (`fetch` also keeps each workbook's `Last-Modified` in `last_modified.json`; `meta.file_date` is the latest one, the
"date of the last update" the licence asks for, not the 31 December reference date) (`uv run python -m pipeline fetch hacienda_deuda_viva`, `process hacienda_deuda_viva`, `build deuda_viva`). About 365 kB.

```jsonc
{
  "meta": {"source", "attribution": "Origen de los datos: Ministerio de Hacienda (deuda a 31-12-2025; fichero actualizado el 30-06-2026)", "license", "url",
           "latest_year": 2025, "file_date": "2026-06-30", "latest_label", "unit": "euros", "population_basis", "counts": {"years", "ayuntamientos"}, "unmatched_codes": [], "note"},
  "years": [2021, 2022, 2023, 2024, 2025],                      // ascending, consecutive; one value per year in every `s`
  "ayuntamientos": {"28079": {"s": [1679510508, "..."], "pc": 448.8}},   // INE code -> euros per year (null = no figure) + euros per inhabitant of the latest year
  "ccaa": [{"n": "Comunidad de Madrid", "debt": 0, "pop": 0, "pc": 433.0}],   // latest year, summed over the town halls with debt and population
  "totals": {"debt": 16215456963, "n": 8132, "n_data": 8131, "n_zero": 5245}
}
```

- INE code = "Código Provincia" (2) + "Código Municipio" (3) of the file, with no cross table; a code that is not in `gisco_lau` goes to
  `meta.unmatched_codes` (0 at the last build). The rows "Diferencias de conciliacion con el Banco de España" and "TOTAL" are skipped; the
  builder checks that the municipal rows plus the conciliation row equal the file's TOTAL (to the euro, rounding aside).
- **0 is a real value** (a town hall with no debt: the panel says "Sin deuda"); an empty cell is `null`, never 0. The cells are in miles de euros with
  decimals; the file here is whole euros (`round(miles * 1000)`).
- `pc` = debt of the latest year / INE population of the same year (`ine_series`, "pop" of 2025, the Censo anual at 1 January); `null` if the town
  hall has no figure or no population.
- Years: only 2021-2025. The files of 2017-2020 are legacy `.xls` (and 2016 is a lone `.xlsx` before them), and the repository reads only `.xlsx`
  with the standard library, so the series starts at the first year of the unbroken `.xlsx` run (`FIRST_YEAR`). Reading them would need `xlrd` (a new dependency).
- Only ayuntamientos: the diputaciones, cabildos and the rest of the local entities have their own files and are not here.
- Licence: Hacienda's aviso legal (same as `pmp.json`): reuse allowed if the source is cited ("Origen de los datos: Ministerio de Hacienda"), the date of
  the last update is mentioned, the meaning is not distorted and no endorsement is suggested.


### conprel.json

Budget outturn (liquidación definitiva) of every town hall for 2024, in euros (Ministerio de Hacienda, CONPREL). Source `hacienda_conprel`
(`pipeline/sources/hacienda_conprel.py`: the zip `Liquidaciones2024.zip` of the portal `https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL`, 52 MB,
holding ONE Access file, `Liquidaciones2024.accdb`, 445 MB), builder `pipeline/build/conprel.py` (`uv run python -m pipeline fetch hacienda_conprel`,
`process hacienda_conprel` (about 2 minutes, under 1 GB of memory), `build conprel`). About 1.1 MB.

```jsonc
{
  "meta": {"source", "attribution": "Origen de los datos: Ministerio de Hacienda (liquidación de 2024; fichero actualizado el 16-12-2025)", "license", "url",
           "file_date": "2025-12-16", "year": 2024, "unit": "euros", "population_basis", "counts": {"ayuntamientos": 8132, "con_dato": 6855, "sin_dato": 1277},
           "unmatched_codes": [], "note"},
  "year": 2024,
  "ayuntamientos": {"20080": {"g": 17273759, "i": 16755236, "cd": 18621669, "gp": 1783.0, "ip": 1729.5, "ex": 92.8,
                              "ch": [443.6, 692.4, 11.5, 240.5, null, 338.2, 21.3, 4.6, 31.0]}},
  "ccaa": [{"n": "Comunidad de Madrid", "g": 0, "cd": 0, "pop": 0, "pc": 1369.2, "ex": 82.8}],
  "totals": {"g": 63343843930, "i": 68805424102, "cd": 86594550793, "ex": 73.1, "n": 8132, "n_data": 6855, "pop_data": 46073261}
}
```

- Every town hall of the map has an entry; the ones that are not in the file have every value `null` ("sin dato", never 0). In 2024: 6,855 of
  8,132 (84.3 %, 94.8 % of the population); the rest did not send their accounts (all of Álava, 234 of 272 in Navarra, small towns in every province).
- `g` = gasto liquidado = obligaciones reconocidas netas (`importer` of the file), chapters 1-9 added up; `i` = ingresos liquidados = derechos reconocidos
  netos, chapters 1-9 (a chapter can be negative: net of refunds); `cd` = créditos definitivos of the gastos (`imported`), chapters 1-9;
  `ex` = 100 * g / cd (null if `cd` is 0); `gp`, `ip` = `g`, `i` per inhabitant (INE population of 2024, `ine_series`, the Censo anual at 1 January);
  `ch` = gasto per inhabitant of each economic chapter 1-9.
- The file lists only the chapters that have a line: a chapter with no line is `null` in `ch` (not 0), and the totals add up the lines that exist. A line
  with an explicit 0 is a 0 (Madrid, chapter 5).
- INE code = `codbdgel[:5]` of `tb_inventario`; only the principal entity (`id == idente`) of the type `AA000` (ayuntamiento) or `ZZ000` (Ceuta and Melilla) counts, with no cross table.
  Figures come from `tb_economica_cons` (consolidated: the town hall plus its dependent bodies: organismos autónomos, patronatos and the like). Only the rows
  whose `cdcta` has ONE character (the chapter) are read: articles and concepts share the column and would double count. `importel` and `importec`
  (payments and pending) are not read; the programme tables are not read.
- The reader is `access-parser` 0.0.6 (pure Python, the only dependency of the repository: uv group `conprel`, installed by default by `uv run`, needed only by
  `process hacienda_conprel`). It is slow and keeps whole tables in memory, so `process` streams the 1.1 M rows into per-entity totals one at a time (never held) and
  deletes the extracted .accdb afterwards (a temporary directory). Every value of the file is a string (`'12059.'`, `'24130.00'`, text padded with spaces).
- `meta.file_date` is the date of the .accdb inside the zip: the portal states no update date and the licence asks for it.
- The year is fixed (`YEAR` in the source): the latest definitive liquidación. A newer year means changing that constant.
- Licence: Hacienda's aviso legal (same as `pmp.json`): reuse allowed if the source is cited ("Origen de los datos: Ministerio de Hacienda"), the date of
  the last update is mentioned, the meaning is not distorted and no endorsement is suggested. The data are public bodies and amounts only.

### gasto.json

What the town halls spend on, by programme (política de gasto) and economic chapter, in euros (Ministerio de Hacienda, CONPREL). Source
`hacienda_conprel_programas` (`pipeline/sources/hacienda_conprel_programas.py`: the same portal and zips as `conprel.json`, 2015-2025, one Access file per zip:
`.accdb` 2022-2025, `.mdb` 2015-2021; `fetch` links the zips already in `data/raw/conprel/` and downloads the rest), builder `pipeline/build/gasto.py`
(`fetch hacienda_conprel_programas`, `process hacienda_conprel_programas` (11 years, about 20 minutes; `CONPREL_YEARS=2024` or `2024,2025` processes only those),
`build gasto`). Under 2 MB (check limit).

```jsonc
{
  "meta": {"source", "attribution": "Origen de los datos: Ministerio de Hacienda (liquidaciones 2015-2025; ficheros actualizados el 16-12-2025 (2024), ...)", "license", "url",
           "files": {"2024": "2025-12-16"}, "estado": {"2024": "definitiva", "2025": "avance"}, "avance": ["2025"],
           "perimetro", "magnitud", "base", "clasificacion", "poblacion", "municipios_year": 2024, "unit": "euros",
           "counts": {"municipios": 6855, "sin_dato": 1277, "no_en_el_mapa": []}, "no_cuadran": {"2024": ["06136"]}, "arbol_sin_padre": [], "note"},
  "nombres": {"92": "Administración general", "920": "...", "9200": "..."},
  "sevilla": {
    "cuadre": {"year": 2024, "total": 959132941.53, "cap": {"1": 297996198.24}, "fuente": "Intervención General ..., expediente 9/2025"},
    "por_ano": {"2024": {"total": 981142395.26, "nofin": 935586190.21, "cap8": 6426300.0, "cap9": 39129905.05, "cap": {"1": 361614981.45},
                         "pol": {"92": 1234.56}, "pop": 686741, "pc": 1362.36}},
    "arbol": {"year": 2024, "areas": [{"c": "1", "nofin": 0.0, "pol": [{"c": "13", "nofin": 0.0, "cap": {"1": 0.0},
              "grupos": [{"c": "132", "nofin": 0.0, "programas": [{"c": "1320", "nofin": 0.0}]}]}]}]}
  },
  "proyectos": {...}, "centenario": {...}
}
```

### gasto_municipios.json

The per-town part of the same build (`build gasto` writes both files): gasto.html reads only `gasto.json`, so it never downloads this one. Check limit 2 MB.

```jsonc
{
  "meta": {"source", "attribution": "Origen de los datos: Ministerio de Hacienda (liquidación de 2024; fichero actualizado el 16-12-2025)", "license", "url",
           "file_date": "2025-12-16", "perimetro", "magnitud", "base", "poblacion", "year": 2024, "counts": {"municipios": 6855, "sin_dato": 1277}},
  "nombres": {"1": "...", "92": "Administración general"},
  "municipios": {"41091": {"nofin": 935586190.21, "pol": {"92": 1234.56}, "pop": 686741, "pc": 1362.36}}
}
```

- Magnitude: obligaciones reconocidas netas (`importe` of the file), euros with 2 decimals (the process keeps integer cents). Perimeter: CONSOLIDATED accounts (the
  Ayuntamiento plus its organismos autónomos); the full accounts of the sociedades mercantiles are not in it.
- `nofin` = gasto no financiero = chapters 1-7. Chapters 8 (activos financieros) and 9 (pasivos financieros) are kept apart (`cap8`, `cap9`; in `cap` and in the
  tree's `cap` they stay with their chapter number). `pol` and `municipios.*.pol` list only the políticas with a no-financial amount.
- Programme codes have 1 to 4 digits: area / política / grupo / programa (Orden EHA/3565/2008). EVERY LEVEL ADDS UP TO THE SAME TOTAL, so a level is never added to
  another: a política is the rows with a 2-digit code (`tb_funcional_cons`). `process` checks per entity that levels 1, 2 and 3 are equal (1 cent); the ones that are
  not are listed in `meta.no_cuadran` (19 of 6,861 in 2024), never an error.
- Sevilla (INE 41091): `por_ano` is the consolidated entity (2024: total 981,142,395.26, no financiero 935,586,190.21). `cuadre` is the Ayuntamiento alone
  (`tb_funcional` with `idente == id`, level 1), 959,132,941.53 in 2024, the figure of the Intervención General del Ayuntamiento de Sevilla (expediente 9/2025),
  by chapter: 1 297,996,198.24; 2 154,650,434.50; 3 11,632,864.66; 4 370,105,668.35; 6 28,698,559.17; 7 50,751,011.56; 8 6,168,300.00; 9 39,129,905.05.
  `pc` = `nofin` per inhabitant (INE population of that year, `ine_series`); no population means `pop` and `pc` null.
- `municipios` (in `gasto_municipios.json`, no longer in `gasto.json`): 2024, every town hall with programme data (6,855 of 8,132; the rest are absent, counted in `meta.counts.sin_dato`, never 0).
- 2025 is an AVANCE of the liquidación (CONPREL: "datos avance de la liquidación del ejercicio 2025 (30/11/2026)"): `meta.estado["2025"] == "avance"`. 2015-2024 are definitive.
- `nombres` (both files; `gasto_municipios.json` only area and política names, keys of 1-2 digits) come from `tb_cuentasProgramas` of the latest processed year. `meta.attribution` and `meta.files` carry the date of each Access file (the licence asks for it).
- Licence: same as `conprel.json` (Hacienda's aviso legal). Only public bodies and amounts, no persons. `pipeline check` ties Sevilla 2024 to the figures above to the cent.
- `meta.duplicados`: {year: ["INE code chapter", ...]} rows that came twice in the source; they are added up, never drop the year. `meta.no_cuadran`: town halls whose levels 1-3 differ.
- `proyectos`: {nota, items [{n, adm, importe, tipo, iva, fecha, estado, fuente, url}]}: big projects in Sevilla with an official source; multi-year amounts, never added to the annual spending.
- `centenario`: the puente del Centenario contract (14-SE-5090), only official documents (boe.es, lamoncloa.gob.es, congreso.es, contrataciondelestado.es: the PLACSP file 654204150900, fields read from its ATOM entry of 20-06-2023): `escalera` (amounts, `tipo` oficial or calculo, VAT as the source states it),
  `hitos` (dated facts), `no_consta` (what no official source publishes) and `proyecto` (its row in `proyectos`). No press, no company or person names; `pipeline check` enforces the hosts.

### terrorismo.json

Deaths by terrorism per Spanish municipality of the act and per year, all authorships (the source does not say who did it). Source
`interior_fallecidos` (`pipeline/sources/interior_fallecidos.py`: the Ministerio del Interior PDF "Fallecidos terrorismo indemnizados Ministerio
Interior", document of 2022-03-21, read from the Wayback copy pinned by SHA-1 because the ministry answers 403 to scripts), builder
`pipeline/build/terrorismo.py` (`fetch interior_fallecidos`, `process interior_fallecidos`, `build terrorismo`). Under 10 kB.

```jsonc
{
  "meta": {"titulo", "universo", "origen": "Origen de los datos: Ministerio del Interior", "url", "fecha_documento": "2022-03-21" /* PDF file date (metadata); the PDF prints no update date */,
           "elaboracion", "total": 1451, "en_espana": 0, "extranjero": 0, "umbral": 5},
  "municipios": {"28079": 400, "01001": "1-4"},        // INE code -> persons; "1-4" when fewer than `umbral`
  "anual": {"espana": {"1980": 0}, "extranjero": {"1980": 0}}   // persons by year of the act
}
```

- Counts are persons, not acts. The PDF has one row per victim (with the name); `process` counts each row and drops the name. Nothing else about a
  person, and no per-act record (date + place + count), is kept in `data/interim` or published.
- A municipality with 1 to 4 victims is the string `"1-4"`, never the exact number, anywhere public. Municipalities without victims are absent.
- `process` fails unless the parsed victims equal the `TOTAL` line printed by the PDF, every place matches a municipality (or is abroad, province
  `PAISES EXTRANJEROS`) and matched + abroad = total. Places are matched by normalised name inside the province; `data/terrorismo/lugares.yaml` holds the
  reviewed overrides ("PLACE|PROVINCE" -> INE code + note: spelling variants such as Rentería -> Errenteria, short names such as Vitoria).
- Check (`pipeline check`): yearly counts add up to `meta.total`; `en_espana` = sum of `anual.espana`; no municipal integer below 5; every key is an
  INE code of `simple.json`; no key named name, nombre, age, edad or victim; under 60 kB.
- Licence: Ley 37/2007 and the aviso legal of interior.gob.es: cite "Origen de los datos: Ministerio del Interior", mention the date of the last update
  when the document carries one (this PDF prints none; the page shows its file date as "PDF de 21-3-2022"), do not distort the meaning or suggest the ministry takes part.


### historia_votos.json

Results by province of the national referendums of 15-12-1976 (Ley para la Reforma Política), 6-12-1978 (Constitución), 12-3-1986 (permanencia en la
Alianza Atlántica) and 20-2-2005 (Tratado por el que se establece una Constitución para Europa), and of EVERY general election to the Congreso in the workbook (16: 1977, 1979, 1982, 1986, 1989, 1993, 1996, 2000, 2004, 2008, 2011, 2015, 2016, 2019-04, 2019-11 and 2023).
Source `interior_historia_votos` (`pipeline/sources/interior_historia_votos.py`: the Ministerio del Interior workbooks `Referendum.xlsx` and
`Elecciones-Congreso.xlsx` of the datos.gob.es dataset "Resultados Electorales", pinned by sha256 of the copy of 2026-11-29 because Interior publishes no
checksum), builder `pipeline/build/historia_votos.py` (`fetch interior_historia_votos`, `process interior_historia_votos`, `build historia_votos`). About 269 kB, limit 400 kB.

```jsonc
{
  "meta": {"nombre", "origen": "Origen de los datos: Ministerio del Interior ...", "licencia": "CC BY 4.0", "elaboracion", "ficha", "ficha_conjunto_actualizacion": "2026-08-21", "otros": "the fold rule below",
           "fuentes": [{"archivo", "url", "last_modified": "2026-06-26" /* HTTP header */, "ficha_actualizacion_distribucion": "2024-01-01" | null, "sha256"}],
           "provincias": {"01": "Araba/Álava"}, "grupos": {"psoe": {"nombre": "PSOE y federaciones regionales", "siglas_corta": "PSOE"}}, "grupos_regla": "...", "notas": []},
  "referendums": {"1976" | "1978" | "1986" | "2005": {"fecha", "consulta": "Interior's name of the vote", "pregunta": "the question as Interior prints it",
      "provincias": {"01": {"censo", "votantes", "si", "no", "blanco", "nulos"}}, "total": {same, as printed in the column Totales}}},
  "congreso": {"1977" | ... | "2019-04" | "2019-11" | "2023": {   // id = the year, or YYYY-MM when two elections share a year
      "fecha": "1977-06-15", "partidos": [{"siglas", "nombre", "grupo"}],      // organisations only, by national votes descending, 'otros' (if any) last; grupo = id of `meta.grupos`
      "grupos": [{"id": "psoe", "votos": 0, "escanos": 0}],    // national, by votes descending ('otros' last); added up from ALL the lists, before the 'otros' fold
      "provincias": {"01": {"censo", "votantes", "validos", "blancos", "nulos", "votos": {"UCD": 0, "otros": 0}, "escanos": {"UCD": 0}, "gana": "ucd"}},   // only values above 0; gana = group id with most votes in the province (never 'otros')
      "total": {same keys: the sum of the 52 provinces}}}
}
```

- Province keys are the INE province codes `01`..`52` (Interior's numbers 1..52 are the same; Ceuta 51, Melilla 52). Each event has all 52.
- `censo` is the plain "Electores" row (from 1986 it includes the electors abroad, CERA; the workbook's CERA rows are a breakdown and are not stored).
- Groups (`grupo`): `data/historia/congreso_grupos.yaml` maps every siglas of every election to a group id, reviewed by hand. A group is ONE organisation: the same party,
  its regional federations (PSC-PSOE, PSOE-A, PSA-PSOE, PSdeG-PSOE, PSIB-PSOE... = `psoe`), its formal coalitions headed by it (PP-PAR, PP-FORO, AP-PDP-UV = `pp`) and spelling
  variants (P.P./PP, P.S.O.E./PSOE, CiU/CIU, C's/C´s/Cs). Never an ideological bloc. A multi-party coalition keeps its own group unless it is the list of one of its members; every such
  call is a comment under its election in the yaml (CD 1979, NA+ 2019 own groups; Podemos with its confluences = `podemos-up` in 2015-2019, Sumar with its lists = `sumar` in 2023).
  Lists folded into `otros` are mapped too (those of no group of the file are `otros`), so `grupos[].votos` is complete; `grupos[]` and `gana` are computed from the lists BEFORE the fold.
  Groups are not linked across years beyond the id (`ciu`, `cdc`, `junts` and `hb`, `bildu` are separate groups; `pp` = AP, Coalición Popular and PP, `pce-iu` = PCE and IU).
  JUDGEMENT CALLS (change the id in the yaml to reverse): IC 1989/1993, IC-EV 1996, ICV-EUiA 2004-2011, ENTESA 2004, CHA-IU 2011 are `pce-iu` (the published IU totals count them);
  UPN-PP and PP-C DE G are `pp` (the published PP totals count them); CC-AP 1977 is `pp`; CC-UCD 1979 is `ucd`; PSUC-ENE 1986 is `pce-iu`.
- Oracle: the build (and `pipeline check`) compares the national seats of 2-5 groups per election with public results (`ORACLE` in the builder, 16 elections); a difference fails and names the
  siglas that make the seats. All 16 elections match.
- Counts are persons or votes. The file has no candidate names: lists are parties and coalitions as Interior names them (upper case, no accents). `siglas` are exactly as
  the workbook prints them in each election; they are NOT merged across years, nor across regional variants (PSC-PSOE, PSOE-A, "P.P." and "PP" in 2008-2011 are different
  siglas: a UI uses `grupo`). Siglas = the text after the last " - " of the row label. Lists with the same siglas (a party's list in each province)
  are one party, votes and seats added; its `nombre` is the one of its biggest list. The provincial independent candidacies of 1977 all carry `INDEP`:
  one party, "Candidaturas independientes (agrupadas)". Lists without a single vote or seat are left out of `partidos`.
- `otros` rule (also in `meta.otros`): per election, the lists with NO seat anywhere and under 1 % of the valid votes of Spain are added into `otros`
  ("Otras candidaturas (agrupadas)") in every province and in the total. Every list that won a seat is kept, whatever its votes; blank (`blancos`) and null (`nulos`) stay
  separate. `otros` never has seats and is the last entry of `partidos`.
- The Congreso workbook has no national vote totals (only the column "Total Escaños Nacional" on the seat rows), so every `congreso.<id>.total` is a sum of provinces; the
  referendum totals are the published ones.
- Interior's own rows disagree in 8 provinces (valid votes minus lists minus blank is not 0: 1993 provinces 05 -18, 10 +4, 18 -20, 20 +8, 21 -1033; 2000 provinces 19 +9, 36 +7; 2008 province 30 -3).
  They are kept as published and listed in `SOURCE_GAPS` of the builder; any other gap fails.
- Checks (the build raises, `pipeline check` repeats them), for EACH of the 16 elections: 52 provinces; the Congreso total equals the province sums (counts and per-party votes and seats);
  voters = valid + null in every province and in total; valid = list votes + blank in every province (except the known gaps); seats add up to 350 and, per party, equal the
  national seat column; every province elects at least one deputy; every party has a defined group, group seats add up to 350 and to those of their parties, group votes add up to the party votes, every province has a winning group, every seat-winning party is in `partidos`, parties in order of national votes with `otros` last, every kept
  party has a seat or at least 1 % of the valid votes; electores = CER + CERA; participation within 0-100 for every province and total; no negative count. Referendums:
  52 provinces; province sums equal the published national totals; voters = yes + no + blank + null in every province and in total; participation within 0-100.
  Whole file: exactly the 4 referendums and the 16 elections; `meta` carries name, credit to the Ministerio del Interior, licence CC BY 4.0, the `otros` rule and both source files
  with url and sha256; no private-looking key or id; under 400 kB.
- Licence: CC BY 4.0 (the datos.gob.es ficha links CC_BY_4_0). Cite "Origen de los datos: Ministerio del Interior" and the date of the last update: the ficha gives
  2024-01-01 for the Congreso distribution and none for Referéndum; the HTTP `Last-Modified` of both files is 2026-06-26; the dataset as a whole, 2026-08-21.


### historia_poblacion.json

Population of every present-day municipality at the 12 censuses 1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991, 2001 and 2011
(mapSpainHist, Vall-Prat 2026, Zenodo doi 10.5281/zenodo.23663208, v1.0.0, CC BY 4.0; built on the INE censuses and the IGN SIANE lines).
Data only, no front-end yet. Source `mapspainhist_censos` (`pipeline/sources/mapspainhist_censos.py`: `censos.csv` and the municipal layers
of the TopoJSON, both pinned by md5, about 25 MB in `data/raw/mapspainhist_censos/`), builder `pipeline/build/historia_poblacion.py`
(`uv run python -m pipeline fetch mapspainhist_censos`, `process mapspainhist_censos`, `build historia_poblacion`). About 570 kB.
Decision D4, option A: the figures are assigned to TODAY's municipalities (`gisco_lau`), so the map of the front page can be reused.

```jsonc
{
  "meta": {"source", "attribution" /* author, doi, IGN, INE and the changes made */, "license", "url", "doi", "version", "md5": {"censos.csv": "..."},
           "unit": "habitantes", "note", "crosswalk", "min_share": 0.6, "min_share_author": 0.8,
           "counts": {"municipios": 8132, "censos": 12, "con_dato": [7949, "..."], "con_sumados": [657, "..."], "con_parte_de": 222},
           "totales": {"fuente": [18830649, "..."], "asignado": ["..."]},           // per census: source total, and the part assigned to a municipality
           "unmatched": {"n": [2, "..."], "pop": [8988, "..."], "share": [0.000477, "..."], "codes": ["16907", "46522", "48531", "48535"]}},
  "years": [1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991, 2001, 2011],
  "municipios": {"28079": [575675, "... 12 values, null = did not exist"]},
  "sumados": {"15902": [2, 2, "..."]},                       // only municipalities with some: historical municipalities added into the figure, per census
  "parte_de": {"02004": {"1900": "02056", "1910": "02056"}}  // present-day code -> {census: code of the present-day municipality whose figure included it}
}
```

- **Crosswalk** (how the code of each census maps to a present-day INE code): the `cod_ine` of the file is a historical municipality. (1) A
  code that is a present-day code stays itself. (2) Any other code is a municipality that merged (the file has no table of successors):
  sample points inside its polygon in the last layer where it exists, look in which polygon of the 2001 layer they fall (same author, same
  lines); if that code is not present-day either, repeat with the GISCO polygons (same province first, any province only when none of
  the points falls there: 3 codes changed province). It is assigned only if the winner holds at least 80 % of the points inside the author's
  own lines (same author, same lines: 99 % of the matches are above 96 %, so a lower share means a divided municipality, e.g. "Zamudio Derio",
  which became Zamudio and Derio) and, in the GISCO step, at least 60 % (two authors' lines: of the 8,104 codes that never changed,
  6 fall under 60 % against their own GISCO polygon). Result: 1,518 historical codes that are not present-day codes: 1,514 assigned and
  4 unmatched (`meta.unmatched.codes`: 16907 in 1981, 46522 in 1900, 48531 in 1900, 48535 in 1930).
- **Figures**: the figure of a present-day municipality = its own figure + the figures of the historical municipalities assigned to it
  (`sumados` = how many were added). `null` = no figure (the municipality did not exist yet), never 0. `pob_serie` of the source is the
  census population (de derecho when the census has it, else de hecho). Rows `no_munic = 1` (territories that are not municipalities)
  never have a figure. Codes 35001 and 35002 appear in two rows each in the early censuses; from 1900 exactly one has a figure, and that
  one is read (two figures raise).
- **`parte_de`**: only for a present-day municipality that has no figure in that census and no polygon in that census's layer (so it was
  not yet created, or was absorbed for a while): the points of its polygon in the nearest layer where it exists (the GISCO polygon if it
  has none, e.g. created after 2001) are looked up in the layer of the census, and the winner (80 % rule inside the author's lines, 60 %
  for the GISCO polygon) is mapped to its present-day code. Of the 8,132 municipalities, 183 have no figure in 1900 (177 with a note),
  117 in 1930 (113) and 19 in 2011 (18). It is written only if that parent has a figure that census. It is a geometric inference of the
  polygons, said as "formaba parte de" in the UI; the figure of the parent already includes the child. For 2011 the 2001 layer is used.
- **Unmatched**: a historical municipality divided among several present-day ones, or without a polygon, is not assigned or split. Its
  population is in `meta.unmatched` per census (0.048 % at most) and in no municipality; `assigned + unmatched = source total` exactly
  (checked by the builder and by `check`).
- The polygons are hand-drawn approximations (the author: not for areas or distances) and are used only to match codes; none is published.
- `check`: 12 censuses exactly, one value per census in every series, whole numbers of 0 or more, known INE codes, coverage per census
  (at least 97 % of the 8,132 municipalities; 97.7 % in 1900, 99.8 % in 2011), unmatched at most 0.1 % of a census (0.048 % measured), totals add up,
  national total grows, `parte_de` consistent, attribution complete, under 1.5 MB, privacy structure clean.
- The census of 1940 is a post-war census: any comparison with 1930 needs a notice in the text and no conclusions about war deaths.

### historia_elecciones_republica.json

The general elections of 19 November 1933 and 16 February 1936 by present-day municipality, from the Electoral Atlas of the Spanish Second
Republic (Rodon, Vall-Prat and Martin Alvarez 2026, CORA, doi 10.34810/DATA3274, version 2.1, **CC BY-NC-SA 4.0**). Data only, no front-end yet.
It is the SECOND non-commercial exception of the repository (the first is GISCO): the file sits in `web/data/` with the others but keeps its own licence (README "Licencia" section and its own `meta`) and **nothing derived from the Atlas is in any other file** (`check` fails if a bloc key, the source id or the DOI
appears in another file; only the bibliography `sources.json` names the source). Source `atlas_elecciones_republica` (`pipeline/sources/atlas_republica.py`:
`dataset_muni_vote_shares_wide.csv`, Dataverse datafile 521357, 10.6 MB, pinned by the md5 `e443f234240e98789ee076955ec41889` that the Dataverse API reports
for version 2.1), builder `pipeline/build/historia_elecciones_republica.py` (`fetch`, `process atlas_elecciones_republica`, `build historia_elecciones_republica`;
it REQUIRES `mapspainhist_censos` and `gisco_lau`). About 1.06 MB, `check` fails at 1.5 MB.

```jsonc
{
  "meta": {"titulo", "licencia": "CC BY-NC-SA 4.0", "licencia_url" /* legalcode */, "aviso", "cita" /* the citation the authors ask for */, "doi", "version": "2.1",
           "md5": {"dataset_muni_vote_shares_wide.csv": "..."}, "url", "medida", "cambios": ["..."],
           "categorias": {"<Atlas key>": {"clave", "etiqueta" /* neutral Spanish */, "descripcion" /* codebook Table 4, translated */}},   // the 15 keys
           "columnas": ["estado", "componentes", "con_dato", "votos", "electores", "votantes", "primera", "sin_asignar", "..."], "estados": {"0": "sin dato", "1": "dato completo", "2": "incompleto"},
           "cobertura": {"1933": {"29": {"provincia", "municipios", "completo", "incompleto", "sin_dato", "agregado", "filas_atlas", "emparejadas"}, "_total": {}}},
           "filas": {"1933": {"atlas": 8863, "emparejadas": 8858, "sin_emparejar": 5, "con_recuento": 8709, "sin_recuento": 149, "solo_porcentaje": 87, "sin_ningun_dato": 62, "descartadas_segunda_vuelta": 0}},
           "unmatched": {"1933": {"n": 5, "codigos": [{"cod": "055012", "provincia": "Avila", "motivo": "..."}, "... + 44138 to 44141 (Teruel)"]}},
           "atribucion_mapspainhist", "notas": ["..."], "municipios": 8132},
  "elecciones": {"1933": {"fecha": "1933-11-19", "categorias": ["<Atlas key>", "... only the blocs with votes that election, Atlas order"],
                          "municipios": {"28079": [1, 14, 14, 4146977, null, null, 5, 0, 123, "... one share per category"], "02001": [0]},
                          "parte_de": {"03902": "03099"}},
                 "1936": {"...": "..."}}
}
```

- **Measure**: the Atlas's `pct_votes_sumbased`, recomputed from the counts: **100 x votes of the bloc / total votes** (candidates plus blank and null). The shares
  are integers = percent x 10, nearest rounding. They are votes, not voters: with the **limited vote** each elector could vote for up to `majority_seats` candidates
  (about 80 % of the seats), so a bloc with more candidates gets more votes by construction (the Atlas says it inflates larger lists; for blocs it also adds when
  platforms are merged, which is why it is the recommended one). Not published: `pct_votes_meanbased` (mean votes per candidate / voters: the codebook says it
  is "strongly biased" for blocs, needs `votant` that is missing in about 40 % of the rows, can pass 100), `pct_votes_original` (printed by a secondary source, unknown formula) and
  `pct_votes_combined` (mixes the two). Recomputing from the counts reproduces the Atlas `pct_votes_sumbased` in all 43,829 (1933) and 35,536 (1936) numeric values (the non-null
  shares of the municipalities that were not merged), with 0 differences.
- **Blocs** (`platform_summ`): election-specific groupings of the district platforms "with a relatively common ideological profile". 15 keys, 11 with votes in 1933
  and 6 in 1936 (`other`, `blank_and_null` and four 1936 blocs: basque_nat_coal, left_coalition, right_coalition, centrist_platforms). The Atlas's own names are kept, with Spanish labels
  that translate them literally. **No left/centre/right grouping, no mapping to present-day parties.** The same name is not guaranteed to hold the same alliances in both elections,
  and inside one election the composition of a bloc changes with the district. `other` = small platforms and candidates under 500 votes in the district. `republican_socialist_coalition`
  has votes in 1933 but is not in codebook Table 4 (labelled so).
- **Atlas variables** (codebook v2.1): `sum_votes_<bloc>` = sum of the votes of all candidates of the bloc in the municipality (NA = the bloc did not run in the district, 0 = ran and got none);
  `mean_votes_<bloc>` = `sum_votes` / candidates of the bloc; `total_votes` = candidate votes + blank and null (not the number of voters); `elect` / `votant` = registered electors / actual voters (NA if
  missing or 0); `first_platform` = plurality bloc (not published: it differs from the highest `sum_votes` in about 20 rows per election); `elect_round` = 1 first round, 2 runoff (the file has only 1);
  `total_sections`, `missing_sections` = precincts of the municipality and precincts without data; `completeness_pct` = share of precincts WITH data (the codebook prints the formula inverted as
  missing / total; the data is 100 - 100 x missing / total on every row that has it); it is NA in every row that comes from an aggregate table of a secondary source
  (`platform_data`: 2,029 rows in 1933, 956 in 1936), which means unknown, not below 100. The Atlas removes a municipality with no voting data at all, so "absent" = no data.
- **Row** of `municipios`: `[estado, componentes, con_dato, votos, electores, votantes, primera, sin_asignar, share per category]`. `estado` 0 = **sin dato** (the row is `[0]`),
  1 = **dato completo**, 2 = **incompleto**. `componentes` = municipalities of the 1930s that make today's one (its own code and the codes mapped to it, from the 1930 census file and from the Atlas);
  `con_dato` = how many have a usable row (`total_votes` > 0); `votos` = sum of their `total_votes`; `electores` / `votantes` = sums, null unless every usable component has the figure;
  `primera` = index into `categorias` of the bloc with most votes, excluding `blank_and_null`, null on a tie of the published integers or when `sin_asignar` is at least the leader's share (not the Atlas `first_platform`);
  `sin_asignar` = per mille of the votes in no bloc; a share is null when the bloc did not run in the district (NA in every component). All 8,132 municipalities of `gisco_lau` are in both elections.
- **Merging**: today's municipality adds the COUNTS of its usable components (a bloc is null only if it is NA in all of them) and divides once; percentages are never averaged.
- **States**: *incompleto* = at least one usable component and a component without row or count (the Atlas removed it), or a component with `completeness_pct` < 100, or more than 1 % of the votes in no bloc;
  *dato completo* = none of that (a component with unknown completeness, NA, is not downgraded and is counted in `cobertura.*.agregado`); *sin dato* = no usable component: not in the Atlas, `total_votes` NA or 0,
  or only a printed percentage (Albacete, a few others; parked, default sin dato). A municipality that did not exist in 1930 is sin dato and may have `parte_de` (code only, `parents` of mapSpainHist for 1930,
  written only if that parent has dato completo or incompleto). Missing is never 0.
- **Unassigned votes**: mostly in Huesca and Teruel (aggregate tables) the sums of the blocs are below `total_votes` (1933: 373 rows, Teruel 280, Huesca 92 and one of Zamora, down to 0.7 %; 1936: 30 rows, 29 of Teruel and one of Lleida, down to 94 %) and the Atlas's own `pct_votes_sumbased` has the same
  gap: the rest is published as `sin_asignar`, never hidden in a bloc.
- **Crosswalk**: reused from `mapspainhist_censos` (not reimplemented): an Atlas code that is a present-day code stays itself, otherwise `to[code]`, otherwise unmatched. The Atlas code `055012` (6 digits, Avila) matches nothing and is
  listed in `meta.unmatched` with its province in both elections. First round only (`elect_round` = 1).
  **Identity check**: the Atlas names were compared with the 1930 names of mapSpainHist for the same code (9,193 codes). About 80 differ only by a renaming or a merger and are kept. Four do not
  name the same municipality: Teruel 44138 to 44141 (each Atlas code carries the name of the next code of mapSpainHist, cyclically: a rotation). They are NOT assigned (`CODE_CONFLICTS` in the builder): they go to
  `meta.unmatched` with a `motivo`, and their present-day municipalities are sin dato (or incompleto). Names are not kept in the interim, so the list is part of the code; the Atlas's Begudà (17185, merged into Sant Joan les Fonts) is kept.
- **Constituencies**: a present-day municipality whose components voted in different electoral constituencies (different `majority_seats` or `circuns`; today Madrid, 09211 and 34005) adds their votes all the same (the merging rule),
  but the votes of the capital and of the province constituency are not in the same unit (different votes per elector and different blocs): they are listed in `meta.varias_circunscripciones` and a note says so.
- **Accounting (the build fails otherwise)**: per election Atlas rows = matched + unmatched; matched = rows with count + rows without (`solo_porcentaje` + `sin_ningun_dato`); the sum of `votos` of the municipalities = the sum of
  `total_votes` of the usable matched rows; completo + incompleto + sin dato = 8,132.
- **Coverage** is computed per province and election (`meta.cobertura`), not hard-coded: 1933 has no row of Malaga, Las Palmas and Pontevedra; 1936 has 8 rows of Pontevedra, 20 of Las Palmas and 33 of Cuenca (290 in 1933; the context page of the Atlas
  says the Cuenca and Granada results of February 1936 were annulled and repeated in May). They are sin dato, with their province counts in meta.
- **Source anomalies are not corrected**: `electores`, `votantes` and `votos` are the Atlas figures. Some pass straight through (a municipality with more voters than electors, electors far above the 1930 population,
  total votes above voters x seats, low electors in the province of Madrid); the shares are internal ratios and are not affected. Do not read `electores` or `votantes` as turnout without checking them.
- **Parked (owner option)**: the Teruel rotation could be remapped (Atlas 44138 -> 44139, 44139 -> 44140, 44140 -> 44141, 44141 -> 44138; the name of each Atlas code is the 1930 name of the next code, and electors / 1930 population by name is 0.52 to 0.64 against a national median of 0.545). Default: keep the four codes out.
- Not published: names of municipalities of the Atlas, `data_source`, the percentages of the Atlas, `mean_votes`, `elect_est`, turnout.
- `check`: meta complete; licence CC BY-NC-SA 4.0 with the legalcode URL, the DOI and the citation; under 1.5 MB; `meta.aviso` says it is CC BY-NC-SA 4.0 and not MIT; the README "Licencia" section names the file and the licence;
  no other file of `web/data` holds a bloc key, the source id or the DOI (except `sources.json`, the bibliography, which names the source and DOI but no bloc key); `sources.json` carries the NC licence; known INE codes; every row
  `[0]` or the right length with whole numbers; shares + unassigned = 1000 +- 6 for completo and at most 1006 for incompleto; unassigned at most 10 per mille for completo; leading blocs valid; counts and states agree with meta; rows = matched + unmatched; `parte_de` consistent; no name fields.

## historia.json

"La Península en la historia": the cuts (snapshots) of the history map. Produced by `pipeline/build/historia.py` (REQUIRES the
interim `ohm_historia`, `simple.json`, `projection.json`); run `uv run python -m pipeline fetch ohm_historia`, `process ohm_historia`,
`build historia`. Inputs: `data/historia/cortes.yaml` (committed: which OpenHistoricalMap relations make each cut, texts, milestones;
see its header), the OHM answer frozen in `data/raw/ohm_historia/<snapshot>/` (one Overpass request; the browser never calls OHM)
and the own-traced zones of `data/historia/gc/*.geojson` (committed; see "Civil War zones" below). After editing the yaml or the
GeoJSON run `process ohm_historia` and `build historia --force` (the GeoJSON are not in `REQUIRES`, so only `--force` sees them).
It also writes `historia_zonas.json`. Target under 800 kB, `check` fails at 1 MB.

```jsonc
{
  "meta": {"attribution": "...", "ohm_credit": "...", "licencia": "CC BY 4.0 y CC0", "licencias_usadas": ["CC-BY-4.0","CC0-1.0"],
           "ign": true, "fuente": "OpenHistoricalMap", "origen": "ohm_historia", "snapshot": "2026-11-29", "fetched": "2026-11-29",
           "aviso": "Límites aproximados", "box": {"w": 1000, "h": 0}, "cell": 0.5, "cortes_total": 35,
           "cortes_descartados": [{"corte": 0, "motivo": ""}], "descartes": [{"corte": 0, "rel": 0, "nombre": "", "motivo": ""}],
           "linajes_nombres": {"roma": "Roma"},
           "trazados": {"zonas-1936": {"titulo": "Atlas Abierto - La Guerra Civil española - 1936 - La guerra se extiende", "url": "https://commons...",
                                       "autor": "Atlasabierto", "licencia": "CC BY 4.0", "credito": "short credit", "atribucion": "full credit"}},
           "trazados_qa": [{"corte": 29, "contorno": 2860484, "diferencia": 0.00001, "solape": 0.0}], "zonas_fichero": "historia_zonas.json"},
  "linajes": {"roma": "#8e6bb0"},
  "cortes": [{"id": 1, "year": -218, "label": "218 a. C.", "fecha": "1492-01-02", "titulo": "", "texto": "", "parcial": "reason",
              "cobertura": 0.49, "cobertura_relleno": 1.0,
              "antes": {"fecha": "1491-12-31", "cobertura": 0.95, "entidades": []},
              "entidades": [{"rel": 2740133, "nombre": "Reino de Asturias", "linaje": "asturias-leon-castilla", "desde": "722", "hasta": "749",
                             "aprox": false, "relleno": false, "licencia": "CC-BY-4.0", "sustituto": 1199, "d": "M10 20 L30 40 Z"},
                            {"rel": null, "nombre": "Zona sublevada", "linaje": "zona-sublevada", "desde": null, "hasta": null, "aprox": true,
                             "relleno": false, "licencia": "CC-BY-4.0", "trazado": "zonas-1936", "ext": "zonas-1936/zona_b"}]}],
  "hitos": [{"year": 74, "label": "73/74", "titulo": "", "texto": "", "corte": 2, "debatida": true, "fuente": "https://example.org/source"}]
}
```

- `d` is an SVG path in the SAME box coordinates as `simple.json` `shapes.munis` (`shapes.from_world` applied to the projection.json
  world coordinates, Canarias out of scope), one decimal; outer rings clockwise and holes counter-clockwise on screen, so nonzero and
  even-odd both work. Shapes of a cut never overlap: each is carved by those after it in `entidades` (paint order).
- `linajes`: stable colour per lineage (roma, cartago, suevos, visigodos, bizancio, al-andalus, asturias-leon-castilla, pamplona-navarra,
  aragon, cataluna, portugal, carolingios, espana, zona-republicana, zona-sublevada, otros). `desde`/`hasta`: OHM start and end date text without year padding ("722", "1139-07-25",
  "-218-03"), null when OHM has none. `aprox` (with `sustituto` = the year whose shape is drawn) marks a shape borrowed from another year.
- `relleno: true` (rel null, nombre "Zona andalusí (límite sin fuente)"): peninsula land minus every shape of the cut, to hatch; only in the
  cuts 13-16. `cobertura` = share of the peninsula land covered by OHM shapes (no fill); `cobertura_relleno` with the fill.
- `antes` (cuts 8 and 20): the state the day before; `entidades` is the state after. `parcial`: why the cut may cover less than 90 %.
- `label` is the text to show (debated dates as ranges, "718/722"); `year` is the drawn year, a number that grows from cut to cut: it
  is also the link (`#h=<year>`) and the place on the timeline, so cuts of the same year take a decimal (1936.5, 1936.9) and the
  tick shows the whole year. A whole year in the link (`#h=1937`) opens the first cut of that year (1937.9); a decimal, the nearest cut. `hitos` are milestones without their own cut, placed at the nearest cut (`corte`). `fuente` is optional: one `https://` URL, shown as a "Fuente" link after the hito text; the check and `load_cortes` reject any other value.
- Cuts 24-35 (1812, 1833, 1873, 1931, the Civil War cuts 28-31, 1939, 1977, 1983, today; the last one has `year` 2026 and `label` "hoy") extend the map to today. Lineage `espana`
  (colour #b5483a, same as the 1716 outline) is the ONE lineage of the State of Spain and of every internal division of it (regions of 1833, autonomous
  communities of 1983 and today): same colour, only the white borders differ, so no region gets a medieval colour. The optional dates 1900, 1923, 1960 and 1975
  are milestones (`hitos`, one each, placed at the nearest cut), not cuts. Cuts 25 and 26 carry a `parcial` note (Castilla la Nueva has no OHM polygon and stays as undivided Spain);
  the coverage of the new cuts is 100 %. The Napoleonic empire relation (2696587) is not drawn: one of its ways carries the licence text "CC-BY 4.0" (not in the
  allow list of `ohm_historia.ALLOWED_LICENCES`, so it blocks the build; the filter is not relaxed).
- Land: Natural Earth 1:50m (Spain, Portugal, Andorra, France inside the window); the 3-mile maritime buffer of OHM is clipped away.
  Gibraltar (`sin_recorte`) is not clipped. Licence: the most restrictive of the ways; CC BY-SA, ODbL and unknown values stop the build.
- Checks (builder `check()`): cuts + dropped = `cortes_total`, path and colour of every entity, licences, size, coverage per cut (FAIL below 90 %
  unless `parcial`); for traced entities also their path in `historia_zonas.json`, their credit in `meta.trazados`, `aprox`, the size of
  that file (target 400 kB, FAIL at 1 MB) and `trazados_qa` (FAIL above 1 %).

### Civil War zones (`trazado` entities, `historia_zonas.json`)

Cuts 28-31 ("julio de 1936", "final de 1936", "final de 1937", "verano-otoño de 1938"; `year` 1936.5, 1936.9, 1937.9, 1938.7) are normal
cuts of the timeline: Portugal, the two zones, Gibraltar and Andorra. Canarias, Ceuta, Melilla and the Protectorate are in the GeoJSON
(zona_b) but outside the map window.

- Source of the zones: the 4 SVG maps "Atlas Abierto - La Guerra Civil española" on Wikimedia Commons (author as given on Commons:
  Atlasabierto, https://atlasabierto.org; CC BY 4.0), pinned by sha1 and revision time in `tools/gc_zonas.py`. The 1936.5, 1936.9
  and 1937.9 maps show the zones at the end of their period ("zonas aproximadas"); the 1938.7 map is the exception: it shows the Ebro
  front, late July to mid November 1938, no exact day, and its text says "durante la batalla del Ebro".
- `tools/gc_zonas.py` (build tool, run by hand; downloads into `data/raw/gc_zonas/` with `core.fetch.download(..., expect_hash=...)`,
  so a file with another checksum is never cached) georeferences the SVG with its own graticule (degree 3 polynomial, RMS 0.08 km,
  city checks under 1 km) and cuts the OHM relation 2860484 (España 1931-1939, pinned ohm_historia snapshot) with the zone clip
  polygons of the SVG. No coast, border or province line of the SVG (GISCO, Natural Earth) is copied; GISCO is not used at all. The
  1936 Granada pocket follows the 1930 province border of mapSpainHist (Vall-Prat 2026, v1.0.0, Zenodo doi:10.5281/zenodo.23663208,
  CC BY 4.0, from SIANE/IGN; `mapSpainHist_geometries_v1.0.0.topojson.gz`, layer `prov_hist_1930`, md5 pinned). Canarias: zona_b by rule.
  The 1937 hatch (north taken during 1937) counts as zona_b. The first two maps do not draw the Oviedo pocket.
- `data/historia/gc/zonas-<key>.geojson` (key 1936-07, 1936, 1937, 1938): FeatureCollection of two MultiPolygon features, `zona` =
  `zona_a` (republican zone) and `zona_b` (rebel zone), lon/lat with 4 decimals and the 3-mile OHM buffer. Properties: `licencia`
  (`CC-BY-4.0`, the most restrictive of OHM, the atlas and mapSpainHist; it must pass the allow list), `fuente` (title, Commons URL,
  file URL, `autor`, `sitio`, licence, sha1, revision), `contorno` (OHM relation, dates, licence, snapshot), `provincia_1930` (or
  null), `cambios` (what this project changed, shown on the site), QA numbers (`georref_rms_km`, `control_km`, `area_km2`, `notas`).
- cortes.yaml entity `{trazado: gc/zonas-1936.geojson, zona: zona_a, linaje: zona-republicana}` (no `nombre`). The builder
  rasterises the feature on the same grid, clips it to the same Natural Earth land mask and window as the OHM relations, carves it in
  paint order and simplifies it like the rest. Output entity: `rel` null, `nombre` = the lineage name, `desde`/`hasta` null, `aprox`
  true (drawn hatched, legend "límites aproximados"), `licencia`, `trazado` (key into `meta.trazados`) and `ext` (key into
  `historia_zonas.json` `d`); it has no `d`.
- Names and colours, written once in `LINAJE_NOMBRES` / `LINAJE_COLORS` (PROVISIONAL, the owner confirms them): `zona-republicana`
  "Zona republicana" #c9a45c (sand), `zona-sublevada` "Zona sublevada" #6f7f8f (slate); neutral, never the colours of a party.
- `historia_zonas.json` = `{"meta": {"licencia": "CC BY 4.0", "origen", "atribucion": {trazado: text}, "attribution"}, "d": {ext: path}}`
  (48 kB). The front page fetches it the first time it draws a cut with `ext` entities; historia.json stays under its 800 kB target.
- `meta.trazados[k].credito` is appended to the attribution line while that cut is shown; `atribucion` (file title, author, licence,
  changes, mapSpainHist) goes in the panel. `trazados_qa`: per cut, the share of grid cells where the union of the zones differs from
  the clipped mask of their OHM outline, and where two zones overlap before carving.
- No municipality is assigned a zone: "Tu municipio en la historia" says "zonas aproximadas, sin asignar por municipio" for these cuts,
  and nothing per municipality is computed or stored.

## Census sections (city-scale maps)

Library `pipeline/sources/ine_sections.py` (not part of the national build; helpers `pipeline/core/shapefile.py`, `pipeline/core/utm.py`). Source: INE, "Seccionado" boundaries 2026 (ETRS89 / UTM 30N shapefile, read from the zip) and the per-section tables ADRH 30824 / 30829 / 30832 and annual Census 65032 / 65031. Reuse requires citing INE.

- `load_sections(cumuns, year=2026)` returns one dict per section: `{cusec, cudis, cumun, nmun, rings}`, `rings` = every part of the polygon as `[(lon, lat), ...]` (outer rings and holes as stored; even-odd point-in-polygon works).
- `load_section_stats(cumuns)` returns `{vintage, sections, districts, match}`. `sections[cusec]` has `pop`, `foreign`, `born_abroad` (Census 2026), and `income`, `adrh_pop`, `age`, `under18_pct`, `over65_pct`, `household_size`, `single_households_pct`, `poverty60_pct` (ADRH, latest year, Sexo Total). `districts[cudis]` has the ADRH fields. A missing value or statistical secrecy is `None`, never 0.
- Section codes change between years and there is no crosswalk: a 2026 section without a row in a table is `None`. `match[table]` = `{sections_in_map, with_value, rows_without_polygon, pop_share_matched}` (share of the 2026 census population living in sections that got a value).
- Results are cached per municipality in `data/interim/ine_sections/` (git-ignored); each table is streamed once for all pending municipalities. CLI: `python -m pipeline.sources.ine_sections stats <cumun> ...`.
- Only aggregates per section / district / municipality; nothing about persons.
- The `IneSections` source class is not auto-registered (the national `sources.json` would gain an entry); register by setting `info = INFO` on the class.

### PLACSP and DIR3 (town-hall procurement lenses)

Two sources feed three lenses of group `prosperity` (`contracts_awarded_pc`, `contracts_single_bid`,
`contracts_negotiated`; built by `lenses.py`, REQUIRES `placsp`). AGGREGATES ONLY: nothing about who won a contract is read,
kept or written (no winner, no NIF of a winner, no tender title, no body name, no link).

`data/interim/dir3_eell.json` (source `dir3_eell`, DIR3 "Listado Unidades EELL", Agencia Estatal de Administracion Digital,
Ley 37/2007 with attribution): `{"by_code": {DIR3 unit code: INE}, "by_nif": {NIF: INE}, "stats"}`. Only units whose root
unit is a town hall (`L01` + 5-digit INE + 1 check character) and whose entity type is AY (ayuntamiento and its internal
units) or OA (organismo autonomo) and whose NIF is not a company, foundation or association one (first letter in
`PRIVATE_FORM_LETTERS` = A B C D E F G H J N R U V W; the official table files many companies and foundations as AY/OA);
municipal companies, foundations, consortia and entidades locales menores are left out (other legal persons). `placsp.Resolver`
applies the same NIF-letter rule to the body of a lot on every route, so `own` and `chain` do not count companies either. A NIF that points to two municipalities is dropped. Names and contacts are discarded at read time.

`data/interim/placsp.json` (source `placsp`; process after `dir3_eell`): `{"vintage": "2025", "downloaded",
"municipalities": {ine: {tenders, lots, amount_eur, lots_with_offers, lots_single_bid_all, lots_competitive, lots_single_bid,
lots_negotiated, amount_negotiated_eur, by_via: {own|chain|dir3|nif: {lots, amount_eur}}}}, "stats": {...}, "note"}`. Numbers
only. The PLACSP yearly ZIPs (perfiles del contratante and aggregated regional platforms, both without minor contracts) are
streamed without extracting. `PLACSP_SAMPLE=N` processes every k-th member (a test run; the lens builder refuses it:
`stats.members_sampled` must be `"all"`). `files` cites both ZIPs (hashes written to `data/raw/placsp/manifest.json`).

*Scope.* A body belongs to municipality X when (in this order) its own DIR3 is the town hall `L01`+X (`own`), ANY body of its
`ParentLocatedParty` chain carries such a DIR3 (`chain`: districts and organismos autonomos), its own DIR3 is a unit of X in
`dir3_eell` (`dir3`), or its NIF is a NIF of X or of one of its units in `dir3_eell` (`nif`: the only route for platforms that
publish without DIR3). Never by name. Municipal companies, foundations and consortia do not count (lens wording:
"ayuntamientos y sus organismos autonomos"). Awarded = TenderResultCode 2, 8 or 9 with AwardDate in 2025; only the latest
version of each entry; a tender on both platforms under the same (body, ContractFolderID) once; a lot once (several
TenderResult rows of a lot: the last row wins, except that an awarded last row with amount 0 or none takes the amount of the
last earlier awarded row of the same year with amount > 0; rule `lot_results` in `placsp.py`). Amounts are
`TaxExclusiveAmount`, so they are awarded amounts without VAT (a multi-year contract counts fully in the year it is awarded;
minor contracts are not in the source): the lens says "importe adjudicado", never "gasto".

*Single bid.* Denominator = lots with offers known, procedure in {1 open, 2 restricted, 4 negotiated with publicity, 5
competitive dialogue, 8 design contest, 9 simplified open, 10 innovation partnership, 13 tender with negotiation} AND
ContractingSystemCode not 3 or 4 (based on a framework agreement or on a dynamic purchasing system). Left out: procedures 7
(derived from a framework agreement), 11 (derived from an innovation partnership), 12 (based on a dynamic purchasing
system), 3 (negotiated without publicity, its own lens), 100 (own internal rules), 999 (other) and any other code; list names
`SyndicationTenderingProcessCode-2.07` and `ContractingSystemTypeCode-2.08`, meanings in the `placsp.py` docstring.
`lots_single_bid_all` / `lots_with_offers` keep the unfiltered figure only to show the artefact.

*Aggregated platforms.* Only `AwardDate` gives the award year, and no awarded row of the aggregated regional platforms ZIP
has one, so in 2025 it adds 0 lots (all come from the perfiles ZIP). Besides Navarra, this leaves out the Galician
municipalities (about 60 with lots under a formalisation-date fallback) and the Catalan and Basque feeds. The formalisation
date (`Contract/IssueDate`) is not used as a fallback: it is another date. Lens descriptions say so.

*Framework agreements.* `amount_eur` sums the awarded amount of lots that establish a framework agreement or a dynamic purchasing
system (`ContractingSystemCode` 1, 2; code 1 is about 4 % of the amount) and also of the contracts based on them (code 3, about 3.5 %).
The framework amount is usually a ceiling the call-offs spend, so the sum can count the same money twice. Not excluded; the
`contracts_awarded_pc` description and note say it.

*Coverage of fix 3 (NIF -> municipality).* Navarra: the platform's body id (`ID_OC_PLAT`) is the body's NIF and is looked up in the DIR3 table (exact match only), but its awards carry no AwardDate, so none counts as awarded in 2025: no data. Cataluna and Pais Vasco: their platforms publish bodies with only an internal id (`ID_OC_PLAT` like `24446_25084_25090`), no NIF and no DIR3, and no official table was found that maps those ids to a municipality (DIR3 EELL, datos.gob.es and the regional catalogues were tried); they stay "sin dato" and the lens descriptions say so. Names are never matched.

*Lenses.* Each municipality is spread over the hexes by area (as the INE lenses); a hex shows a value only if municipalities
with a procurement record hold at least 90 % of its population. `contracts_awarded_pc` = sum of `amount_eur` / population
(eur per inhabitant, format `eur`). `contracts_single_bid` = `lots_single_bid` / `lots_competitive`; `contracts_negotiated` =
`lots_negotiated` / `lots` (share of lots, not of amount). The two shares are null in a hex whose weighted denominator is
below `MIN_LOTS` = 10 lots. A municipality without a record is "no data", never 0. `check.procurement_lens_violations` (run by
`check_lenses` and by the tests) allows only fixed texts, a colour ramp, a numeric domain and numeric-or-null values.

## City scopes (the same map at city scale)

`python -m pipeline city <scope id>|all` (`pipeline/build/city.py`, scopes defined as data in `pipeline/scopes.py`) writes
`web/data/city/<scope id>/{world,cities,nation,lenses,states,sources,projection}.json` and `web/data/city/index.json`. It is NOT
part of `pipeline build` / `all` (the module has no `REQUIRES` / `PRODUCES` / `build()`), so the national files never change.
The hex city maps live at `estrategia.html?scope=<id>` (the strategy map). The main UI has census sections at `./#m=<code>&sec=1` for Sevilla, Madrid, Barcelona and València. Every file has the same contract as its national namesake; differences:

* **`index.json`**: `{"scopes": [{"id", "name", "kind": "municipality"|"urban_area", "city": "ES001F", "hex_km", "population", "title"}]}`.
* **Scopes**: `madrid` (municipality 28079, hex radius 0.3 km, states = 21 districts, CUDIS) and `madrid-auf` (urban area ES001F,
  about 240 municipalities, hex radius 1.2 km, states = municipalities). `counties` are census sections (CUSEC, 10 digits) in both.
* **Sea**: a scope paints sea (`water` 1/2) only when the real coastline (Natural Earth 1:50m outline of Spain, without land borders) is within
  10 km of its population centre (`city.sea_possible`); otherwise every water body is a lake (`water` 3), however the river leaves the grid.
* **Water in Andalusian scopes** (every municipality in INE province 04, 11, 14, 18, 21, 23, 29 or 41): the lattice points inside a polygon of
  the Junta de Andalucía DERA "Hidrografía" layer 03_02_MasaAgua (CC BY 4.0, IECA) count as WorldCover class 80, so narrow water such as the
  Sevilla dock stays water. The source (`dera_hidrografia`) and its attribution are added to that scope's `sources.json` and attribution.
* **Excluded cities**: `pipeline.scopes.EXCLUDED_CITIES` (Huesca) have no scope: not listed in `index.json`, not built.
* **`world.json`**: the national keys, plus `scope` = `{id, kind, name, title, hex_km, levels: {state: {one, many}, county: {one, many}},
  note, city, population (INE, sum of the sections), hex_population (sum of the hexes), sections, census_year, adrh_year}` and `pop`
  (people allocated to each hex, 2 decimals; `null` outside the scope). `insets` is `[]`, there is no Canarias frame. `owner`: index
  of the state (district or municipality) with most lattice points; `-1` water (only a lake hex outside the scope), `-2` land outside the
  scope (drawn as foreign land). `county` = the section with most lattice points in the hex. `muni_cell[k]` = the hex that holds most of
  section `k`'s allocated people (`-1` if none). `states` = `{fips: CUDIS|CUMUN, abbr, name}` sorted by code; `counties` =
  `{geoid: CUSEC, name: "<state name>, sección NNNNN", province: <state fips>}`. `elev` and `elev_max` are 0 and `relief` is 0 (flat)
  everywhere: there is no elevation source at this scale yet (said in `tables.notes`). `cover` and `pct` come from the hex's lattice
  points, including those just outside the scope.
* **Estimates**: a section's people are spread over its hexes in proportion to its built-up lattice points (ESA WorldCover class 50;
  all its points when it has fewer than 3). Nothing here is an INE count per hexagon. Conservation: the sum of `pop` equals the sum of
  the sections' census population (check fails above 0.1 %).
* **`lenses.json`**: ids `density`, `income`, `poverty`, `age`, `elderly`, `under18`, `household`, `single_households`, `foreign`,
  `born_abroad`, `tourist_share`, `tourist_places`, `forest`, `developed`; sources `ine_adrh`, `ine_census`, `ine_tourist`, `worldcover`.
  `tourist_*` come from the INE experimental tourist-dwellings table (xlsx, joined by CUSEC; census-2021 sections): a section marked
  "no tourist dwellings" is a real 0, one under statistical secrecy or absent from the file is `null`. An INE lens is `null` on a hex when the
  sections holding under 90 % of its allocated people lack the value, and on hexes without built-up land (no people). Hexes with no
  people therefore have no data for INE lenses (parks, farmland); `check` measures INE lenses against the populated land hexes.
  **Sevilla only** (scope whose municipalities are exactly `41091`) adds group `mobility` ("Movilidad") with `bike_lanes` (metres of bike lane
  per hex) and `bike_parking` (hoops, "aros", of the installed bike stands per hex), sources `ide_sevilla_carril_bici` and
  `ide_sevilla_aparcabicis` (ide.SEVILLA, Ayuntamiento de Sevilla; attribution "Ayuntamiento de Sevilla, ide.SEVILLA"; layers read with the
  reusable `pipeline/core/arcgis.py` FeatureServer reader: GeoJSON in EPSG:4326, pages of the server's `maxRecordCount` ordered by object id,
  each page and the layer description cached under `data/raw/<source>/` with their sha256 and the layer's `editingInfo` dates in the manifest;
  the number of features read must equal the layer's count). Lane length is real metres (a segment is cut into pieces of at most 2 m, each
  given to the hex that holds its midpoint, the same `HexGrid.cell_at` the scene uses); every land hex has a value, 0 where there is none.
  Licences as found on each item page: carril bici CC BY 4.0; aparcabicicletas label "CC BY 4.0" with a link to the CC BY 3.0 deed (both
  attribution-only, recorded as found). Other scopes have neither lens. The layers are a library of the city scope, not registered sources.
* **`cities.json`** = banners: districts (scope `madrid`) or municipalities of 50,000 inhabitants or more (`madrid-auf`).
  `id` = CUDIS / CUMUN, `states` = `[index into world.states]`, `counties` = its CUSEC codes, `footprint` = its hexes, `cell` = the
  owned hex nearest to the population-weighted centre (unique). `ranks` = `{"population": rank}`; `peers` = `[]`. Fields of the
  national contract without a source here (`employed`, `jobs`, `yields`, `gdp`, `growth`, `pop_series`, ...) are `null`.
* **`nation.json`**: `nation.name` = the scope title, `population` (INE), `income_per_person`, `land`; `yields` is `[]` and `industries`
  `{}` (as in F0); the rest `null`. **`states.json`**: one entry per state in `world.states` order with `population` and
  `income_per_person`; the rest `null`. **`sources.json`**: only `ine_sections`, `ine_adrh`, `ine_census` and `worldcover`.
* **`projection.json`**: the national format with `main_albers = [lat0 - 0.5, lat0 + 0.5, lat0, lon0]` centred on the scope and
  `insets: []`; `web/js/geo/projection.js` works unchanged.
* **Land cover**: `pipeline/sources/worldcover.py` `read_window(bbox)` reads the ~74 m overview (level 3 of the COG pyramid) limited to
  the TIFF tiles that touch the bbox (HTTP Range, cached in `data/raw/worldcover/city/`). If that fails the build falls back to the
  smallest overview (~600 m) and `sources.json` says so.
* **Checks** (`pipeline/check.py`, only when `web/data/city/` exists): files and keys, array lengths = grid size, index ranges,
  population conservation, lens coverage (WARN below 60 %, FAIL below 30 %), files under 3 MB, and names that are plain place names.

## Census sections inside the front page (web/data/secciones/)

Built by `pipeline/build/secciones.py` (a national builder: `uv run python -m pipeline build secciones`). It draws the census
sections of a municipality in the SAME box as `simple.json` `shapes`, so the section paths and the national shapes share one coordinate system. They do NOT coincide at city zoom: `shapes.munis[code]` is a
14-vertex integer outline (simplified, small parts such as Sevilla's south-west exclave dropped; 129 km2 against 141 km2 of sections), so the
front page draws the city edge from `outline` and draws the sections above the neighbours.
Cities drawn: `CITIES` in the builder (Sevilla 41091, Madrid 28079, Barcelona 08019, València 46250). District names come from `scopes.CITY_DISTRICTS`, else `EXTRA_DISTRICTS` in the builder (Madrid from `MADRID_DISTRICTS`, València), else "Distrito N". `EPS_BY_CITY` can raise the tolerance of one city if its file passes the size limit (empty today). Only aggregates per section, district and municipality; nothing about persons.

- `secciones/index.json`: `{"cities": [{"code": "41091", "name": "Sevilla", "file": "41091.json"}, ...]}` (one entry per city of `CITIES`). The front page lazy-loads the file of
  the selected municipality only when its code is listed.
- `secciones/<code>.json`: `{code, name, box, bbox, outline, districts, keys, sections, city, meta}`.
  - `outline`: the municipality edge (arcs owned by one section, chained into rings; same path format as a district `path`).
  - `box`: `{"w", "h"}` copied from `simple.json` `shapes`. `bbox`: `[x0, y0, x1, y1]` of the sections in box units.
  - Projection: `projection.json` (`MapProjection`, as the national build) and then `shapes.from_world`. Paths use 2 decimals
    (`M x y L x y ... Z`, one `M..Z` per ring; holes have the opposite turn). Each arc between two sections is simplified ONCE
    (Douglas-Peucker, 0.03 box units) and both sections use it, so the sections tile with no gaps.
  - `districts`: `{"01": {"name", "path", "label": [x, y]}}`, key = the district suffix of CUDIS. `path` is the dissolved outline (the
    arcs that separate two districts or touch the municipality edge). `name` from `scopes.CITY_DISTRICTS`, else "Distrito N".
    `label` = centre of the district's biggest ring (box units).
  - `keys`: `[{key, label, unit, format, year, source, higher_is, icon}]` in this order, those that exist by section: `income`, `age_mean`,
    `elderly`, `household`, `foreign`, `poverty`, `density`. Same key names, units and meaning as the indicators of `simple.json`
    (income EUR/person, age in years, percentages 0-100, people per household, hab./km2 of the section's GROSS INE polygon area, water included: riverside sections read 25-37 % below land density; deliberate, it is the
    same definition as the municipal density of `simple.json`).
  - `sections`: `[{"c": CUSEC (10 digits), "d": CUDIS (7 digits), "p": path, "pop": census population, "v": [one value per key | null]}]`.
    `null` = no value (never 0). Values are computed with the section terms of `pipeline/build/city.py` (`lens_specs`), so they mean
    what the hex city maps show: income, age and poverty are weighted by the ADRH population, household size by households, foreign
    by the census population; density = `pop` / polygon area in km2 (equal-area Albers).
  - `city`: one value per key for the whole municipality, taken from the municipal row of `simple.json` (`meta.city_from` lists the keys; a
    key missing there falls back to the population-weighted sections). Not the sections' mean: INE censors the section values (below), so
    that mean is biased (Sevilla poverty 22.53 against 22.9 municipal).
  - Censoring: INE top- and bottom-codes the section values. `meta.caps` = `{income: {min: 5828, max: 40089, n_min, n_max}, poverty: {max: 58.8,
    n_min: 0, n_max}}` with the number of sections at each cap; a section at a cap means "this value or beyond" (UI: "58,8 % o más",
    "5.828 € o menos", "40.089 € o más"). INE district figures use the true values, so district means of the sections are biased the same way.
  - `meta`: `sources` (INE Seccionado 2026, ADRH with its year, Censo anual), `adrh_year`, `census_year`, `area_km2`, `population`,
    `match` (share of the population with a value, per key), `city_from`, `caps` and `note` (Spanish: the ADRH sections are one year older than the 2026
    boundaries, no crosswalk, an unmatched section is `null`).
- Size: under 600 kB per city (Sevilla 129 kB, 523 sections; Madrid 522 kB, 2,462 sections, 21 districts; Barcelona 256 kB, 1,068 sections, 10 districts; València 145 kB, 588 sections, 19 districts; all at the default tolerance).
- **Checks** (`secciones.check`, run by `pipeline check` when `web/data/secciones/` exists): every section has one value per key, keys in order,
  sections belong to a listed district, no id-like strings, only codes and numbers in paths; the section paths cover the sections' own INE area
  (2 %) and the municipal area of `simple.json` (population / density, 2 %; 4.5 % for Barcelona, whose 102.2 km2 of sections is the real municipal area while population / density of `simple.json` gives 98.3 km2: `REF_AREA_TOLERANCE`), a deliberate replacement for 'within 2 % of the `shapes.munis` path'
  (that path is 9 % too small); the bbox lies near the simplified municipality path (coarse, 2.5 box units); values stay inside `meta.caps`; the
  outline encloses the sections' area; each
  district outline encloses the area of its sections; every key's `match` is at least 80 % (a NOTE below that); file under 600 kB.

## City report page (web/data/ciudad/)

Built by `pipeline/build/ciudad.py` (`uv run python -m pipeline build ciudad`; needs `secciones/<code>.json`, `projection.json`, `simple.json` and the raw ide.SEVILLA layers). One file per city of `CITIES` (Sevilla 41091 only); it is the data of `web/ciudad.html#c=<code>` and is read together with `secciones/<code>.json`.

- `sections`: one entry per section of `secciones/<code>.json`, SAME order: `{c, t}`. `c` = section code (repeated so a reader can check the order). `t` = `[tourist dwellings, tourist places, percentage of all dwellings of the section, implied total dwellings]` or `null` when the INE table has no row. The percentage is `null` under statistical secrecy; the implied total (`dwellings * 100 / percentage`) is `null` when dwellings or percentage are 0 or missing.
- `lanes`: bike lane axes in service, `[x0, y0, x1, y1, ...]` per polyline, in the box coordinates of `secciones` (2 decimals). `parking`: `[x, y, hoops]` per stand in service (`INSTALADO` not `NO`; hoops = `AROS`, 1 when empty).
- `districts`: per district id (as in `secciones`): `{lane_km, stands, hoops, tourist}`; `tourist` = `{dwellings, places, dwellings_total_implied, sections_used, share_pct}`. A segment or stand belongs to the district whose (simplified) path holds it.
- `city`: `lane_km` (whole network), `lane_km_districts`, `lane_km_outside`, `lane_segments`, `stands`, `stands_districts`, `stands_outside`, `hoops`, `hoops_districts`, `tourist` (same shape as in a district), `tourist_sections_with_row`, `tourist_sections_with_pct`.
- `meta`: `sources` (`{id, data, source, license}`), `dates` (`tourist` = INE period such as `2026M05`, `lanes` and `parking` = last edit of the layer), `tourist_note`, `cities_with_page` (`[{code, name}]`).
- `water` (string, SVG path in box units): DERA Hidrografía water polygons (Guadalquivir, dársena, canales), read through `dera_hidrografia.read_water_rings`, projected like the lanes, clipped to the city bbox plus 0.5 units, simplified (Douglas-Peucker 0.006) and without ponds under 0.0002 units²; one subpath per ring, fill even-odd. `barrios`: `[{name, district, path}]` sorted by name (ide.SEVILLA `Barrios_de_Sevilla` layer 0, 110 polygons merged by name into 109); `district` = the district that holds the centroid of the barrio's biggest ring. In `sections`, `b` = index into `barrios` of the barrio that holds the centre of the section (area centroid of its biggest ring; a centre in no barrio takes the nearest within 0.06 units; absent when none, counted in `city.sections_without_barrio`). Barrios are NOT a data unit: nothing is aggregated by barrio.
- `districts[d].rent`: `{year, index, rise, annual}` from INE IPVA table 59061 (`ine_ipva.parse_districts`): `index` (base 2015 = 100 in each district) and `annual` (INE "Variación anual", %) are the CSV values of the latest year every district has; `rise` = index - 100 rounded to 1 decimal ("subida desde 2015"). Each district is compared with itself in 2015: never compare levels between districts. `city` also carries `water_rings`, `barrios`, `barrio_polygons`, `sections_without_barrio`, `sections_barrio_snapped`; `meta` carries `barrio_note`, `rent_note` and `dates.barrios`, `dates.rent`.
- Tourist share = sum(tourist dwellings) / sum(implied total dwellings) over the sections that have both; NOT a mean of percentages. Sections without tourist dwellings have no implied total, so the share is an upper bound for the whole municipality.
- **Checks** (`ciudad.check`, run by `pipeline check`): the section codes and order equal those of `secciones/<code>.json`; same districts; about 205 km of lane (195 to 215); about 556 stands (540 to 570); districts plus the part outside add up to the city totals; every source has a name and a licence; tourist values in range; water rings inside the city box; 109 unique barrio names, every barrio in a district, every section with a barrio (or counted); rent present for the 11 districts and equal to table 59061.

## City bus lines (web/data/ciudad/<code>-bus.json)

Built by `pipeline/build/ciudad_bus.py` (`uv run python -m pipeline build ciudad_bus`) from the interim of the source `nap_tussam` (`uv run python -m pipeline fetch nap_tussam`, then `process`). Source: the GTFS of TUSSAM (buses and the MetroCentro tram of Sevilla) from the Punto de Acceso Nacional de Transporte Multimodal (NAP, Ministerio de Transportes y Movilidad Sostenible), dataset 1369. `fetch` calls NAP API v2 with the key in the environment variable `NAP_API_KEY` (never written anywhere; without it `fetch` stops with a clear error unless the zip is already in `data/raw/nap_tussam/TUSSAM.zip`). One file per city of `BUS_CITIES` (Sevilla 41091 only); the entry of the city in `ciudad/index.json` has `"bus": "<code>-bus.json"`, and the page asks for the file only then. Limit 200 kB.

- `families`: `[{id, name, colour}]`, the order of the groups in the page list: `circular` (C1, C2...), `linea` (numbered), `especial` (the rest: night, airport, events), `tranvia` (route type 0).
- `lines`: `{id, short, long, family, type, dirs, wk, fri, sat, sun, first, last}` sorted by `wk` descending (weekend-only lines, `wk` 0, last). `dirs` = two lists (direction 0 and 1) of indexes into `stops`: the stop sequence of the most frequent weekday trip (Monday to Thursday and Friday services) of that direction; the page joins them with straight segments, the feed has no `shapes.txt`, so it is NOT the street layout. `wk`, `fri`, `sat`, `sun` = trips (both directions) of the service that runs Monday to Thursday, only Friday, only Saturday, only Sunday and holidays (read from `calendar.txt`, not from the service ids; `parse` stops when two services map to the same kind of day, because their start and end dates are not read). `first` and `last` = earliest and latest Monday to Thursday departure from the head (first stop) of the drawn path of its direction, `HH:MM`; trips that start mid-route are left out (all weekday trips only if none starts at a head). Lines without weekday service keep the path of their most frequent weekend trip, `wk` 0 and `first`/`last` null.
- `stops`: `[name, x, y, [short names of the lines that call there]]`, `x, y` in the box coordinates of `secciones/<code>.json` (3 decimals, same projection as `ciudad.py`).
- `meta`: `source` and `attribution` ("TUSSAM, vía Punto de Acceso Nacional de Transporte Multimodal"), `license` ("Licencia de datos abiertos del Ministerio de Transportes y Movilidad Sostenible (LDA)", read on the NAP page on 2026-12-10), `license_url` (that licence page, https://nap.transportes.gob.es/licencia-datos), `dataset_url` (the dataset page), `processed` (true: the page shows processed data, "datos explotados"), `powered` and `powered_url` ("Powered by MITRAMS" and the ministry's site: the LDA asks web pages to show it with a link, and to cite the ministry as the source), `feed_start` and `feed_end` (`YYYYMMDD`, from `feed_info.txt`), `built` (date of the build), `note`.
- **Checks** (`ciudad_bus.check`, run by `pipeline check`): 50 to 90 lines, 900 to 1500 stops, unique line names with a known family and trips on some kind of day, every path made of known stops, `HH:MM` (null `first` and `last` only for weekend-only lines) times, every stop inside the city box plus 0.5 units, meta complete, no em dash, under 200 kB.

## Spain report data (web/data/informe.json)

Built by `pipeline/build/informe.py` (`uv run python -m pipeline build informe`; needs `simple.json`, `historia_votos.json`, `terrorismo.json`, `hospitales.json`, `nucleares.json`, `personajes.json`, `historia.json`, `counties.json`, `states.json` and the interims that `simple.py` reads). It carries ONLY aggregates (about 25 kB, limit 150 kB): never a municipal row or a shape. The report page loads `simple.json` for the map and this file for the rest. Deterministic: no clock, same inputs give the same bytes.

```jsonc
{
  "kpis": [{"key": "population|municipalities|income|age_mean|elderly|unemployment", "label", "value", "unit", "year", "source"}],
  "comunidades": [{"code": "01".."19", "name", "provinces": ["28"], "population", "municipalities",
                   "values": {"<indicator key of simple.json>": number | null}}],   // 19 entries, sorted by code (17 comunidades + Ceuta 18 + Melilla 19)
  "congreso2023": {"date", "total_seats": 350, "seats": 350, "groups": [{"id", "label", "name", "seats", "votes"}], "census", "voters", "valid", "blank", "null",
                   "participation", "source", "licence", "note"},     // groups as historia_votos.json groups them (same organisation, never ideological blocs); no colour here
  "terrorismo": {"total", "in_spain", "abroad", "per_year": {"spain": {"1980": 0}, "abroad": {}}, "first_year", "last_year", "source", "document_date", "licence", "note"},
  "servicios": {"hospitales": {"total", "beds", "by_ownership": [{"id": "pu|pr|ot", "label", "hospitals", "beds"}], "source", "date", "licence"},
                "nucleares": {"total", "by_kind_status": [{"kind": "central|almacen", "label", "status", "count"}], "plants", "stores", "operating_reactors",
                              "note": "El Cabril es un almacén de residuos radiactivos, no una central", "source", "date", "licence"}},
  "personajes": {"people", "municipalities", "municipalities_total", "source", "licence", "date"},   // counts only
  "historia": {"cuts", "first_year", "last_year", "attribution", "licence", "date"},
  "meta": {"dates": {block: date}, "sources": {block: text}, "licences": {block: text},
           "methods": {"<indicator>": "<method id>"}, "method_text": {"<method id>": "..."},
           "reproduction": {"<indicator>": {"computed", "nation", "status": "ok|note", "reason"?}}}
}
```

- **Comunidad values**: every indicator of `simple.json` `indicators`, computed over the municipalities of the comunidad with the SAME method `simple.py` uses for the national value, by calling `simple.aggregate`, `growth_pct`, `unemployment_rate`, `companies_rate` and `balance_rate`. Methods (`meta.methods`): `weighted_mean` (population-weighted), `density` (people over km2), `growth` (sum 2026 over sum 2021), `median` (`gini`, `mayor_pay`), `weighted_income` (`pensions_income`), `weighted_electores` (`turnout_2023`), `weighted_households` (`single_households`), `ratio_unemployed_active` (`census_unemployment`), `ratio_companies_population` (`companies`), `ratio_balance_population` (`interior_balance`) and `not_available` (`rent_change`: INE publishes the index by province and for Spain, not by comunidad; the value is `null`, never 0). Province -> comunidad comes from `simple.json` `provinces[].ccaa`; names from `states.json`.
- **Reproduction** (`meta.reproduction`): the same computation over ALL municipalities equals `simple.json` `nation[k].value` for 23 indicators (the build fails otherwise). `rent_change` (INE's own national index) and `interior_balance` (0 by definition) are `note` with their reason.
- **Privacy**: no person is named (Personajes only as counts; terrorismo only national totals, with the file's own yearly totals as they are in `terrorismo.json`, no names, no per-act detail, no municipal figure); no URL (the only absolute URL allowed in the repo is the site's own); no ideological bloc.
- **Checks** (`informe.check`, run by `pipeline check`, FAIL level): the reproduction above; every comunidad has every indicator and every indicator a method; the comunidades add up to the national population; 19 comunidades, 8132 municipalities and 52 provinces all assigned; Congreso 2023 seats add up to 350 and equal `historia_votos.json` per group; terrorismo totals and yearly counts equal `terrorismo.json`; hospitals by ownership equal `hospitales.json`; El Cabril is described as a store; no string equals or contains (as a whole word) a name of `personajes.json`; no URL or em dash; under 150 kB. NOTE lines list the two reproduction exceptions.

### flota_mapa.json

Outline of the countries around Spain for the map of the "Flota del Estado" page (`web/flota.html`). Built by `pipeline/build/flota_mapa.py`
(REQUIRES `natural_earth`; reads the raw `ne_50m_admin_0_countries.geojson` of the pinned release). Public domain, deterministic, under
200 kB (`check` fails above). Only the polygons that touch `bbox` widened by 2 degrees; coordinates at 3 decimals, rings simplified
with Douglas-Peucker at 0,02 degrees, no ring of fewer than 4 points. The page draws it (equirectangular, x scaled by cos 37 degrees)
and also names the country under a point ("sobre Francia"), so holes are kept.

```jsonc
{"version": 1,
 "bbox": [-20.5, 25.5, 21.5, 47.5],          // lon min, lat min, lon max, lat max of the drawn map
 "attribution": "Natural Earth (dominio público)",
 "countries": [{"n": "España",               // NAME_ES
                "es": true,                   // ISO_A2 == "ES"
                "p": [[[[lon, lat], ...],     // one polygon: exterior ring first, then the holes
                       [[lon, lat], ...]],
                      ...]}]}                 // MultiPolygon = several polygons
```

- **Checks** (`check_flota_mapa`, FAIL level): valid JSON, version 1, the bbox above, the attribution, exactly one country with `es`, every ring with 4 or more
  points whose coordinates are numbers (the range is not checked), under 200 kB, no em dash.

### satelite/<layer>.json

The six point layers of the satellite map (`web/satelite.html`) with real lon/lat: `heritage`, `airports`, `ports`, `stations`, `energy`, `nuclear`, one file each in `web/data/satelite/`. Built by `pipeline/build/satelite_puntos.py` (`uv run python -m pipeline build satelite_puntos`). Each layer re-reads the interim source the world map used and keeps its coordinates (never invented), and every object is matched in order to the object of `infrastructure.json`, `wonders.json`, `resources.json`, `estaciones.json` or `nucleares.json`, so the counts equal `capas.json` and the names are the web names (a mismatch stops the build). lon/lat at 5 decimals. Deterministic. The municipality figures of the card are in `satelite/cifras.json` (below).

```jsonc
{"meta": {"layer": "energy", "count": 185, "attribution": "..."},   // attribution = the credit line of the same layer on the world map
 "items": [{"name": "...", "lon": -3.57225, "lat": 40.49341, ...}]}
// extra fields per layer:
//   heritage  kind ("Cultural" | "Natural" | "Mixto"), unesco (id, string), serial (bool)
//   airports  city, icao, passengers, year
//   ports     scalerank
//   stations  ld (bool, long distance), nucleos (names of the commuter networks)
//   energy    type, mw, year, ap (1 only when the position is approximate)
//   nuclear   estado, kind ("Central" | "Almacén de residuos"), mw (operating reactors, null if none)
```

- `ap` marks the power plants whose GPPD position cannot be trusted: same coordinate as a plant with another stem name, a coordinate rounded to the minute, or reviewed by hand (`Seira Ii 3`, `Sniace`). They keep the published point; the page must say "posición aproximada". 33 today, the check fails at 40 or more.
- The nuclear attribution is the one of `nucleares.json` (same credit as `mapa.html`).
- **Checks** (`satelite_puntos.check`, FAIL level, per layer): `meta.count` equals the items and `capas.json`, every item named, lon/lat numbers inside Spain incl. Canarias (lon -18.5 to 4.5, lat 27.5 to 44), the fields above, no duplicate name + position, attribution present, no em dash; energy: 1 to 39 plants with `ap`.

### satelite/cifras.json

The three figures that the municipality card of the satellite map shows (population, density, income), so the page does not download the whole `simple.json`. Built by `pipeline/build/satelite_puntos.py` from `simple.json` (`munis.rows`, columns `population`, `density`, `income`). Deterministic.

```jsonc
{"meta": {"pop_year": 2026, "density_year": 2026, "income_year": 2024,   // meta.years.population, indicators[key=density].year, meta.years.income
          "sources": {"population": "...", "density": "...", "income": "..."}},
 "m": {"01001": [2981, 149, 17698], ...}}                                // INE code -> [population, density (hab./km2), net income per person (EUR)]
```

- One entry per municipality of `simple.json` (8,132 today); a figure `simple.json` does not have is `null` (80 municipalities have no income, 1 has no population), never 0 or invented.
- **Checks** (`satelite_puntos.check_cifras`, FAIL level): the three years, a source text per figure, as many entries as `simple.json` rows, 5-digit keys, each value a triple of numbers >= 0 or null, no em dash.
